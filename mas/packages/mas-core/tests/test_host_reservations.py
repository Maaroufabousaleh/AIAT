from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from sqlalchemy.dialects import postgresql

from mas_core.worker_registry.host_reservations import (
    HostCapacityReservationLedger,
    ReservationRejected,
    normalize_resources,
    public_reservation,
)

RESERVATION_ID = UUID("00000000-0000-4000-a000-000000000061")
HOST_UUID = UUID("00000000-0000-4000-a000-000000000062")


def _row(**overrides: object) -> dict[str, object]:
    now = datetime.now(tz=UTC)
    values: dict[str, object] = {
        "id": "reservation-row",
        "host_id": "host-row",
        "host_lease_generation": 4,
        "reservation_key": "run-1",
        "owner": "scheduler",
        "resource_json": {"slots": 1, "memory_bytes": 1024, "gpu_count": 1},
        "state": "RESERVED",
        "lease_expires_at": now + timedelta(minutes=1),
        "created_at": now,
        "metadata": {"fixture": True},
    }
    values.update(overrides)
    return values


def test_resources_are_normalized_and_slots_are_required() -> None:
    assert normalize_resources({"slots": "2", "memory_bytes": 10}) == {
        "slots": 2,
        "memory_bytes": 10,
        "gpu_count": 0,
    }
    with pytest.raises(ValueError, match="slots"):
        normalize_resources({"slots": 0})


def test_public_reservation_is_bounded_and_replay_is_explicit() -> None:
    row = public_reservation(_row(), host_key="host-a", idempotent_replay=True)

    assert row["host_id"] == "host-a"
    assert row["lease_valid"] is True
    assert row["idempotent_replay"] is True
    assert row["resources"]["gpu_count"] == 1
    assert row["host_lease_generation"] == 4
    assert "auth_token_sha256" not in row


def test_expired_reservation_is_not_lease_valid() -> None:
    row = public_reservation(
        _row(lease_expires_at=datetime.now(tz=UTC) - timedelta(seconds=1))
    )

    assert row["state"] == "RESERVED"
    assert row["lease_valid"] is False
    assert HostCapacityReservationLedger is not None


class _FirstMappingResult:
    def __init__(self, row: dict[str, object] | None = None) -> None:
        self.row = row

    def mappings(self) -> _FirstMappingResult:
        return self

    def first(self) -> dict[str, object] | None:
        return self.row


class _AllMappingResult:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows

    def mappings(self) -> _AllMappingResult:
        return self

    def all(self) -> list[dict[str, object]]:
        return self.rows


def _stored_row(**overrides: object) -> dict[str, object]:
    now = datetime.now(tz=UTC)
    values: dict[str, object] = {
        "id": RESERVATION_ID,
        "host_id": HOST_UUID,
        "host_key": "host-a",
        "current_lease_generation": 3,
        "host_lease_generation": 3,
        "reservation_key": "rk-1",
        "owner": "scheduler",
        "resource_json": {"slots": 1, "memory_bytes": 1024, "gpu_count": 0},
        "state": "RESERVED",
        "lease_expires_at": now - timedelta(minutes=1),
        "created_at": now,
        "committed_at": None,
        "released_at": None,
        "metadata": {},
    }
    values.update(overrides)
    return values


def _ledger_for(connection: MagicMock) -> tuple[HostCapacityReservationLedger, MagicMock]:
    transaction = MagicMock()
    transaction.__aenter__ = AsyncMock(return_value=connection)
    transaction.__aexit__ = AsyncMock(return_value=False)
    engine = MagicMock()
    engine.begin.return_value = transaction
    engine.connect.return_value = transaction
    ledger = HostCapacityReservationLedger(SimpleNamespace(engine=engine))  # type: ignore[arg-type]
    return ledger, connection


def _compiled(statement: object) -> tuple[str, dict[str, object]]:
    compiled = statement.compile(dialect=postgresql.dialect())  # type: ignore[attr-defined]
    return " ".join(str(compiled).replace('"', "").split()), compiled.params


@pytest.mark.asyncio
async def test_list_pending_reservations_is_unbound_active_bounded_and_ordered() -> None:
    now = datetime.now(tz=UTC)
    rows = [
        _stored_row(lease_expires_at=now + timedelta(minutes=1)),
        _stored_row(
            id=UUID("00000000-0000-4000-a000-000000000063"),
            state="COMMITTED",
            lease_expires_at=None,
        ),
    ]
    connection = MagicMock()
    connection.execute = AsyncMock(return_value=_AllMappingResult(rows))
    ledger, _ = _ledger_for(connection)

    result = await ledger.list_pending_reservations(7)

    assert [row["state"] for row in result] == ["RESERVED", "COMMITTED"]
    assert result[0]["lease_valid"] is True
    assert result[0]["lease_expires_at"] == now + timedelta(minutes=1)
    assert result[1]["lease_expires_at"] is None
    sql, params = _compiled(connection.execute.await_args.args[0])
    assert "ORDER BY worker_host_reservations.created_at ASC, worker_host_reservations.id ASC" in sql
    assert "LIMIT" in sql
    assert "EXISTS" in sql
    assert "worker_run_host_bindings.reservation_id = worker_host_reservations.id" in sql
    assert 7 in params.values()
    assert params["state_1"] == ["RESERVED", "COMMITTED"]


@pytest.mark.asyncio
async def test_list_pending_reservations_states_narrows_to_reserved_only() -> None:
    connection = MagicMock()
    connection.execute = AsyncMock(return_value=_AllMappingResult([]))
    ledger, _ = _ledger_for(connection)

    await ledger.list_pending_reservations(limit=3, states=["reserved"])

    _, params = _compiled(connection.execute.await_args.args[0])
    assert params["state_1"] == ["RESERVED"]
    assert 3 in params.values()


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", [0, 1001, True, "7"])
async def test_list_pending_reservations_rejects_unbounded_limit(limit: object) -> None:
    ledger = HostCapacityReservationLedger(SimpleNamespace())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="limit"):
        await ledger.list_pending_reservations(limit)  # type: ignore[arg-type]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "states",
    [["RELEASED"], ["EXPIRED"], ["BOGUS"], [], ["RESERVED", "RELEASED"]],
)
async def test_list_pending_reservations_rejects_terminal_or_unknown_states(
    states: list[str],
) -> None:
    ledger = HostCapacityReservationLedger(SimpleNamespace())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="states"):
        await ledger.list_pending_reservations(10, states=states)


@pytest.mark.asyncio
async def test_expire_reservation_expires_past_lease_with_matching_generation() -> None:
    found = _stored_row()
    updated = _stored_row(state="EXPIRED", lease_expires_at=None)
    connection = MagicMock()
    connection.execute = AsyncMock(
        side_effect=[_FirstMappingResult(found), MagicMock(), _FirstMappingResult(updated)]
    )
    ledger, _ = _ledger_for(connection)

    result = await ledger.expire_reservation(
        RESERVATION_ID, "scheduler", expected_host_lease_generation=3
    )

    assert result["state"] == "EXPIRED"
    assert result["idempotent_replay"] is False
    assert connection.execute.await_count == 3
    update_sql, update_params = _compiled(connection.execute.await_args_list[1].args[0])
    assert "UPDATE worker_host_reservations" in update_sql
    assert update_params["state"] == "EXPIRED"


@pytest.mark.asyncio
async def test_expire_reservation_expires_generation_fenced_committed_row() -> None:
    found = _stored_row(
        state="COMMITTED",
        lease_expires_at=None,
        current_lease_generation=4,
    )
    updated = _stored_row(state="EXPIRED", lease_expires_at=None, current_lease_generation=4)
    connection = MagicMock()
    connection.execute = AsyncMock(
        side_effect=[_FirstMappingResult(found), MagicMock(), _FirstMappingResult(updated)]
    )
    ledger, _ = _ledger_for(connection)

    result = await ledger.expire_reservation(
        RESERVATION_ID, owner="scheduler", expected_host_lease_generation=3
    )

    assert result["state"] == "EXPIRED"
    assert connection.execute.await_count == 3


@pytest.mark.asyncio
async def test_expire_reservation_generation_mismatch_mutates_nothing() -> None:
    connection = MagicMock()
    connection.execute = AsyncMock(return_value=_FirstMappingResult(_stored_row()))
    ledger, _ = _ledger_for(connection)

    with pytest.raises(ReservationRejected, match="host_lease_generation_mismatch"):
        await ledger.expire_reservation(
            RESERVATION_ID, owner="scheduler", expected_host_lease_generation=99
        )

    connection.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_expire_reservation_rejects_live_lease_without_mutation() -> None:
    connection = MagicMock()
    connection.execute = AsyncMock(
        return_value=_FirstMappingResult(
            _stored_row(lease_expires_at=datetime.now(tz=UTC) + timedelta(minutes=5))
        )
    )
    ledger, _ = _ledger_for(connection)

    with pytest.raises(ReservationRejected, match="reservation_lease_not_expired"):
        await ledger.expire_reservation(RESERVATION_ID, owner="scheduler")

    connection.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_expire_reservation_replays_expired_and_rejects_released() -> None:
    expired_connection = MagicMock()
    expired_connection.execute = AsyncMock(
        return_value=_FirstMappingResult(_stored_row(state="EXPIRED", lease_expires_at=None))
    )
    ledger, _ = _ledger_for(expired_connection)
    replay = await ledger.expire_reservation(RESERVATION_ID, owner="scheduler")
    assert replay["state"] == "EXPIRED"
    assert replay["idempotent_replay"] is True
    expired_connection.execute.assert_awaited_once()

    released_connection = MagicMock()
    released_connection.execute = AsyncMock(
        return_value=_FirstMappingResult(_stored_row(state="RELEASED", lease_expires_at=None))
    )
    ledger, _ = _ledger_for(released_connection)
    with pytest.raises(ReservationRejected, match="reservation_not_transitionable"):
        await ledger.expire_reservation(RESERVATION_ID, owner="scheduler")
    released_connection.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_expire_reservation_not_found_and_owner_mismatch_mutate_nothing() -> None:
    connection = MagicMock()
    connection.execute = AsyncMock(return_value=_FirstMappingResult(None))
    ledger, _ = _ledger_for(connection)
    with pytest.raises(ReservationRejected, match="reservation_not_found"):
        await ledger.expire_reservation(RESERVATION_ID, owner="scheduler")
    connection.execute.assert_awaited_once()

    connection = MagicMock()
    connection.execute = AsyncMock(return_value=_FirstMappingResult(_stored_row()))
    ledger, _ = _ledger_for(connection)
    with pytest.raises(PermissionError, match="owner mismatch"):
        await ledger.expire_reservation(RESERVATION_ID, owner="someone-else")
    connection.execute.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("generation", [0, -1, True])
async def test_expire_reservation_rejects_invalid_expected_generation(
    generation: int,
) -> None:
    ledger = HostCapacityReservationLedger(SimpleNamespace())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="expected_host_lease_generation"):
        await ledger.expire_reservation(
            RESERVATION_ID,
            owner="scheduler",
            expected_host_lease_generation=generation,
        )
