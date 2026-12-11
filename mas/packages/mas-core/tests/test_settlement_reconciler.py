from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID

import pytest

if TYPE_CHECKING:
    from mas_core.worker_registry.run_host_binding import RunHostBindingIdentity
from mas_core.worker_registry.host_reservations import ReservationRejected
from mas_core.worker_registry.settlement_reconciler import (
    SETTLEMENT_RECONCILER_SCHEMA,
    SettlementAction,
    SettlementClassification,
    SettlementReconciler,
    classify_settlement,
)

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
OWNER = "dispatcher"
_seq = 0


def _uuid() -> UUID:
    global _seq
    _seq += 1
    return UUID(f"00000000-0000-4000-a000-{_seq:012d}")


class FakeSettlementStorage:
    """In-memory SettlementStoragePort mirroring the real services' semantics:
    binding commit/release settle both rows, release is fenced by identity,
    and per-reservation expiry is generation-fenced and only touches
    RESERVED rows past their lease."""

    def __init__(self) -> None:
        self.now = NOW
        self.runs: dict[UUID, dict[str, Any]] = {}
        self.reservations: dict[UUID, dict[str, Any]] = {}
        self.bindings: dict[UUID, dict[str, Any]] = {}
        self.artifacts: dict[UUID, list[dict[str, Any]]] = {}
        self.usage: dict[UUID, list[dict[str, Any]]] = {}
        self.calls: list[tuple[Any, ...]] = []

    # -- setup helpers ------------------------------------------------------
    def add_run(self, *, state: str, result: dict[str, Any] | None = None) -> UUID:
        run_id = _uuid()
        self.runs[run_id] = {
            "id": run_id,
            "state": state,
            "result_json": result,
            "worker_id": _uuid(),
        }
        return run_id

    def add_reservation(
        self,
        *,
        state: str = "RESERVED",
        lease_expires_at: datetime | None = None,
        metadata: dict[str, Any] | None = None,
        owner: str = OWNER,
    ) -> UUID:
        reservation_id = _uuid()
        self.reservations[reservation_id] = {
            "id": reservation_id,
            "host_uuid": _uuid(),
            "host_id": "worker-host-a",
            "host_lease_generation": 1,
            "reservation_key": f"reservation-{reservation_id}",
            "owner": owner,
            "state": state,
            "lease_expires_at": lease_expires_at,
            "lease_valid": (lease_expires_at or NOW) > self.now
            if state == "RESERVED"
            else None,
            "metadata": dict(metadata or {}),
            "created_at": NOW,
        }
        return reservation_id

    def add_binding(
        self,
        run_id: UUID,
        reservation_id: UUID,
        *,
        state: str = "ASSIGNED",
        generation: int = 1,
        current_generation: int | None = None,
        current_host_lease_valid: bool | None = True,
        owner: str = OWNER,
    ) -> UUID:
        binding_id = _uuid()
        reservation = self.reservations[reservation_id]
        self.bindings[binding_id] = {
            "id": binding_id,
            "run_id": run_id,
            "worker_id": _uuid(),
            "host_uuid": reservation["host_uuid"],
            "host_id": reservation["host_uuid"],
            "reservation_id": reservation_id,
            "host_lease_generation": generation,
            "current_host_lease_generation": (
                generation if current_generation is None else current_generation
            ),
            "current_host_lease_valid": current_host_lease_valid,
            "assignment_key": f"assign-{binding_id}",
            "owner": owner,
            "state": state,
            "created_at": NOW,
        }
        return binding_id

    def add_pair(
        self,
        *,
        run_state: str = "QUEUED",
        result: dict[str, Any] | None = None,
        binding_state: str = "ASSIGNED",
        reservation_state: str = "RESERVED",
        lease_expires_at: datetime | None = None,
        **binding_kwargs: Any,
    ) -> tuple[UUID, UUID, UUID]:
        run_id = self.add_run(state=run_state, result=result)
        reservation_id = self.add_reservation(
            state=reservation_state, lease_expires_at=lease_expires_at
        )
        binding_id = self.add_binding(
            run_id, reservation_id, state=binding_state, **binding_kwargs
        )
        return run_id, binding_id, reservation_id

    def record_evidence(
        self,
        run_id: UUID,
        *,
        artifact_shas: tuple[str, ...] = (),
        usage_rows: int = 0,
    ) -> None:
        self.artifacts[run_id] = [
            {"sha256": sha, "uri": f"file:///out/{sha}.txt"} for sha in artifact_shas
        ]
        self.usage[run_id] = [{"total_tokens": 7} for _ in range(usage_rows)]

    def snapshot(self) -> Any:
        return copy.deepcopy(
            (self.runs, self.reservations, self.bindings, self.artifacts, self.usage)
        )

    # -- port ---------------------------------------------------------------
    async def list_pending_bindings(self, *, limit: int) -> list[dict[str, Any]]:
        rows = [
            dict(b)
            for b in self.bindings.values()
            if b["state"] in {"ASSIGNED", "COMMITTED"}
        ]
        return rows[:limit]

    async def list_pending_reservations(
        self, *, limit: int
    ) -> list[dict[str, Any]]:
        bound = {b["reservation_id"] for b in self.bindings.values()}
        rows = [
            dict(r)
            for r in self.reservations.values()
            if r["state"] in {"RESERVED", "COMMITTED"} and r["id"] not in bound
        ]
        return rows[:limit]

    async def get_worker_run(self, run_id: UUID) -> dict[str, Any] | None:
        row = self.runs.get(run_id)
        return dict(row) if row else None

    async def list_worker_artifacts(
        self, run_id: UUID, *, limit: int
    ) -> list[dict[str, Any]]:
        return [dict(a) for a in self.artifacts.get(run_id, [])[:limit]]

    async def list_worker_usage(
        self, run_id: UUID, *, limit: int
    ) -> list[dict[str, Any]]:
        return [dict(u) for u in self.usage.get(run_id, [])[:limit]]

    async def create_worker_artifact_idempotent(
        self,
        *,
        run_id: UUID,
        artifact_id: int | None,
        kind: str,
        uri: str,
        sha256: str,
        size_bytes: int | None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.calls.append(("create_worker_artifact_idempotent", run_id, sha256))
        rows = self.artifacts.setdefault(run_id, [])
        for row in rows:
            if row.get("uri") == uri and row.get("sha256") == sha256:
                return dict(row)
        stored = {
            "sha256": sha256,
            "uri": uri,
            "kind": kind,
            "size_bytes": size_bytes,
            "metadata": dict(metadata or {}),
            "artifact_id": artifact_id,
        }
        rows.append(stored)
        return dict(stored)

    async def create_worker_usage_idempotent(
        self, *, run_id: UUID, usage: dict[str, Any]
    ) -> dict[str, Any]:
        self.calls.append(("create_worker_usage_idempotent", run_id))
        rows = self.usage.setdefault(run_id, [])
        if rows:
            return dict(rows[0])
        stored = dict(usage)
        rows.append(stored)
        return dict(stored)

    async def get_reservation(
        self, reservation_id: UUID
    ) -> dict[str, Any] | None:
        row = self.reservations.get(reservation_id)
        return dict(row) if row else None

    async def commit_binding(
        self, run_id: UUID, *, owner: str
    ) -> dict[str, Any]:
        self.calls.append(("commit_binding", run_id))
        binding = self._binding_for_run(run_id, owner)
        reservation = self.reservations[binding["reservation_id"]]
        reservation["state"] = "COMMITTED"
        reservation["lease_expires_at"] = None
        binding["state"] = "COMMITTED"
        return dict(binding)

    async def release_binding(
        self,
        run_id: UUID,
        *,
        owner: str,
        identity: RunHostBindingIdentity,
    ) -> dict[str, Any]:
        self.calls.append(("release_binding", run_id))
        binding = self._binding_for_run(run_id, owner)
        if not identity.matches(binding):
            raise RuntimeError("run_host_binding_release_fence_mismatch")
        reservation = self.reservations[binding["reservation_id"]]
        if reservation["state"] in {"RESERVED", "COMMITTED"}:
            reservation["state"] = "RELEASED"
        binding["state"] = "RELEASED"
        return dict(binding)

    async def release_reservation(
        self, reservation_id: UUID, *, owner: str
    ) -> dict[str, Any]:
        self.calls.append(("release_reservation", reservation_id))
        reservation = self.reservations[reservation_id]
        assert reservation["owner"] == owner
        if reservation["state"] in {"RESERVED", "COMMITTED"}:
            reservation["state"] = "RELEASED"
        return dict(reservation)

    async def expire_reservation(
        self,
        reservation_id: UUID,
        *,
        owner: str,
        expected_host_lease_generation: int | None = None,
    ) -> dict[str, Any]:
        self.calls.append(("expire_reservation", reservation_id))
        reservation = self.reservations.get(reservation_id)
        if reservation is None:
            raise ReservationRejected("reservation_not_found")
        if reservation["owner"] != owner:
            raise PermissionError("reservation owner mismatch")
        stored_generation = int(reservation.get("host_lease_generation") or 1)
        if (
            expected_host_lease_generation is not None
            and expected_host_lease_generation != stored_generation
        ):
            raise ReservationRejected("host_lease_generation_mismatch")
        if reservation["state"] == "EXPIRED":
            return dict(reservation)
        if reservation["state"] == "RELEASED":
            raise ReservationRejected("reservation_not_transitionable")
        lease_dead = (
            reservation["state"] == "RESERVED"
            and reservation["lease_expires_at"] is not None
            and reservation["lease_expires_at"] <= self.now
        )
        if not lease_dead:
            raise ReservationRejected(
                "reservation_lease_not_expired"
                if reservation["state"] == "RESERVED"
                else "reservation_not_transitionable"
            )
        reservation["state"] = "EXPIRED"
        reservation["lease_expires_at"] = None
        return dict(reservation)

    def _binding_for_run(self, run_id: UUID, owner: str) -> dict[str, Any]:
        for binding in self.bindings.values():
            if binding["run_id"] == run_id:
                assert binding["owner"] == owner
                return binding
        raise AssertionError("binding not found")


def _reconciler(storage: FakeSettlementStorage) -> SettlementReconciler:
    return SettlementReconciler(storage, now_provider=lambda: NOW)


def _result(*, shas: tuple[str, ...] = (), usage: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {
        "artifacts": [
            {"sha256": sha, "uri": f"file:///out/{sha}.txt"} for sha in shas
        ]
    }
    if usage:
        result["usage"] = {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7}
    return result


async def test_consistent_active_pair_is_settled_without_action() -> None:
    storage = FakeSettlementStorage()
    storage.add_pair(
        run_state="RUNNING",
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    report = await _reconciler(storage).reconcile(apply=True)

    assert report.counts["settled"] == 1
    assert report.findings[0].action is SettlementAction.NONE
    assert report.applied_count == 0
    assert storage.calls == []


async def test_split_commit_is_repaired_then_idempotent() -> None:
    storage = FakeSettlementStorage()
    _, binding_id, reservation_id = storage.add_pair(
        run_state="QUEUED",
        binding_state="ASSIGNED",
        reservation_state="COMMITTED",
    )
    reconciler = _reconciler(storage)

    first = await reconciler.reconcile(apply=True)
    finding = first.findings[0]
    assert finding.classification is SettlementClassification.SETTLED
    assert finding.action is SettlementAction.COMMIT_BINDING
    assert finding.applied is True
    assert storage.bindings[binding_id]["state"] == "COMMITTED"
    assert storage.reservations[reservation_id]["state"] == "COMMITTED"

    calls_after_first = list(storage.calls)
    second = await reconciler.reconcile(apply=True)
    assert second.applied_count == 0
    assert second.findings[0].action is SettlementAction.NONE
    assert storage.calls == calls_after_first


async def test_terminal_run_with_complete_evidence_releases_binding() -> None:
    storage = FakeSettlementStorage()
    run_id, binding_id, reservation_id = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(shas=("a" * 64,), usage=True),
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(run_id, artifact_shas=("a" * 64,), usage_rows=1)

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.SETTLED
    assert finding.action is SettlementAction.RELEASE_BINDING
    assert finding.applied is True
    assert storage.bindings[binding_id]["state"] == "RELEASED"
    assert storage.reservations[reservation_id]["state"] == "RELEASED"


async def test_missing_declared_artifact_is_appended_then_settled_next_pass() -> None:
    storage = FakeSettlementStorage()
    run_id, binding_id, reservation_id = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(shas=("a" * 64, "b" * 64), usage=True),
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(run_id, artifact_shas=("a" * 64,), usage_rows=1)
    reconciler = _reconciler(storage)

    report = await reconciler.reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.PARTIAL_ARTIFACT_MISSING
    assert finding.action is SettlementAction.APPEND_EVIDENCE
    assert finding.applied is True
    assert finding.missing_artifact_refs == ("b" * 64,)
    assert finding.expected_artifacts == 2
    assert finding.recorded_artifacts == 1
    # Only the declared missing ref was appended; capacity is not freed
    # over the gap in the same pass.
    assert [a["sha256"] for a in storage.artifacts[run_id]] == ["a" * 64, "b" * 64]
    assert storage.bindings[binding_id]["state"] == "COMMITTED"
    assert storage.reservations[reservation_id]["state"] == "COMMITTED"
    assert storage.calls == [
        ("create_worker_artifact_idempotent", run_id, "b" * 64)
    ]

    second = await reconciler.reconcile(apply=True)
    assert second.findings[0].action is SettlementAction.RELEASE_BINDING
    assert second.findings[0].applied is True
    assert storage.bindings[binding_id]["state"] == "RELEASED"
    assert storage.reservations[reservation_id]["state"] == "RELEASED"


async def test_unrecorded_usage_is_appended_then_settled_next_pass() -> None:
    storage = FakeSettlementStorage()
    run_id, binding_id, _ = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(shas=("a" * 64,), usage=True),
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(run_id, artifact_shas=("a" * 64,), usage_rows=0)
    reconciler = _reconciler(storage)

    report = await reconciler.reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.USAGE_UNRECORDED
    assert finding.action is SettlementAction.APPEND_EVIDENCE
    assert finding.applied is True
    assert finding.usage_expected is True
    assert finding.usage_recorded is False
    # The declared usage -- and nothing else -- was appended; settlement
    # is deferred to a later pass.
    assert len(storage.usage[run_id]) == 1
    assert storage.usage[run_id][0]["prompt_tokens"] == 3
    assert storage.usage[run_id][0]["completion_tokens"] == 4
    assert storage.usage[run_id][0]["total_tokens"] == 7
    assert storage.bindings[binding_id]["state"] == "COMMITTED"
    assert storage.calls == [("create_worker_usage_idempotent", run_id)]

    second = await reconciler.reconcile(apply=True)
    assert second.findings[0].action is SettlementAction.RELEASE_BINDING
    assert second.findings[0].applied is True
    assert storage.bindings[binding_id]["state"] == "RELEASED"


async def test_binding_for_missing_run_is_orphaned_and_released() -> None:
    storage = FakeSettlementStorage()
    run_id, binding_id, reservation_id = storage.add_pair(
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    del storage.runs[run_id]

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.ORPHANED_BINDING
    assert finding.reason_code == "binding_run_missing"
    assert finding.action is SettlementAction.RELEASE_BINDING
    assert finding.applied is True
    assert storage.bindings[binding_id]["state"] == "RELEASED"
    assert storage.reservations[reservation_id]["state"] == "RELEASED"


async def test_unbound_committed_reservation_for_terminal_run_is_released() -> None:
    storage = FakeSettlementStorage()
    run_id = storage.add_run(state="SUCCEEDED", result={})
    reservation_id = storage.add_reservation(
        state="COMMITTED", metadata={"run_id": str(run_id)}
    )

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.ORPHANED_BINDING
    assert finding.action is SettlementAction.RELEASE_RESERVATION
    assert finding.applied is True
    assert storage.reservations[reservation_id]["state"] == "RELEASED"


async def test_unbound_valid_reservation_is_reported_not_released() -> None:
    storage = FakeSettlementStorage()
    reservation_id = storage.add_reservation(
        state="RESERVED", lease_expires_at=NOW + timedelta(minutes=5)
    )

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.ORPHANED_BINDING
    assert finding.action is SettlementAction.NONE
    assert storage.reservations[reservation_id]["state"] == "RESERVED"
    assert storage.calls == []


async def test_expired_lease_expires_reservation_then_releases_binding() -> None:
    storage = FakeSettlementStorage()
    _, binding_id, reservation_id = storage.add_pair(
        run_state="QUEUED",
        binding_state="ASSIGNED",
        reservation_state="RESERVED",
        lease_expires_at=NOW - timedelta(seconds=1),
    )

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.EXPIRED_LEASE
    assert finding.action is SettlementAction.EXPIRE_AND_RELEASE_BINDING
    assert finding.applied is True
    assert storage.reservations[reservation_id]["state"] == "EXPIRED"
    assert storage.bindings[binding_id]["state"] == "RELEASED"


async def test_unbound_expired_reservation_is_expired() -> None:
    storage = FakeSettlementStorage()
    reservation_id = storage.add_reservation(
        state="RESERVED", lease_expires_at=NOW - timedelta(seconds=1)
    )

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.EXPIRED_LEASE
    assert finding.action is SettlementAction.EXPIRE_RESERVATION
    assert finding.applied is True
    assert storage.reservations[reservation_id]["state"] == "EXPIRED"


async def test_generation_mismatch_is_expired_lease_report_only() -> None:
    storage = FakeSettlementStorage()
    _, binding_id, _ = storage.add_pair(
        run_state="QUEUED",
        binding_state="ASSIGNED",
        reservation_state="RESERVED",
        lease_expires_at=NOW + timedelta(minutes=5),
        generation=3,
        current_generation=4,
    )

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.EXPIRED_LEASE
    assert finding.reason_code == "host_lease_generation_mismatch"
    assert finding.action is SettlementAction.NONE
    assert storage.bindings[binding_id]["state"] == "ASSIGNED"
    assert storage.calls == []


async def test_binding_with_missing_reservation_is_orphaned_report_only() -> None:
    storage = FakeSettlementStorage()
    run_id = storage.add_run(state="QUEUED")
    missing_reservation_id = _uuid()
    host_uuid = _uuid()
    storage.reservations[missing_reservation_id] = {
        "id": missing_reservation_id,
        "host_uuid": host_uuid,
        "host_id": "worker-host-a",
        "state": "RESERVED",
        "lease_expires_at": NOW + timedelta(minutes=5),
        "lease_valid": True,
        "owner": OWNER,
        "metadata": {},
        "created_at": NOW,
    }
    storage.add_binding(run_id, missing_reservation_id, state="ASSIGNED")
    del storage.reservations[missing_reservation_id]

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.ORPHANED_BINDING
    assert finding.reason_code == "binding_reservation_missing"
    assert finding.action is SettlementAction.NONE
    assert storage.calls == []


async def test_dry_run_mutates_nothing() -> None:
    storage = FakeSettlementStorage()
    run_id, _, _ = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(shas=("a" * 64,), usage=True),
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(run_id, artifact_shas=("a" * 64,), usage_rows=1)
    storage.add_pair(
        run_state="QUEUED",
        binding_state="ASSIGNED",
        reservation_state="RESERVED",
        lease_expires_at=NOW - timedelta(seconds=1),
    )
    before = storage.snapshot()

    report = await _reconciler(storage).reconcile()  # dry-run is the default

    assert report.dry_run is True
    assert report.settleable_count == 2
    assert report.applied_count == 0
    assert storage.calls == []
    assert storage.snapshot() == before


async def test_apply_is_idempotent_across_mixed_batch() -> None:
    storage = FakeSettlementStorage()
    terminal_run, _, _ = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(shas=("a" * 64,), usage=True),
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(terminal_run, artifact_shas=("a" * 64,), usage_rows=1)
    storage.add_pair(
        run_state="QUEUED",
        binding_state="ASSIGNED",
        reservation_state="COMMITTED",
    )
    storage.add_pair(
        run_state="QUEUED",
        binding_state="ASSIGNED",
        reservation_state="RESERVED",
        lease_expires_at=NOW - timedelta(seconds=1),
    )
    orphan_run, _, _ = storage.add_pair(
        binding_state="COMMITTED", reservation_state="COMMITTED"
    )
    del storage.runs[orphan_run]
    blocked_run, _, _ = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(shas=("b" * 64,), usage=False),
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(blocked_run, artifact_shas=(), usage_rows=0)
    reconciler = _reconciler(storage)

    first = await reconciler.reconcile(apply=True)
    # Four settlements plus the evidence append for the blocked unit.
    assert first.applied_count == 5
    assert first.counts[SettlementClassification.PARTIAL_ARTIFACT_MISSING.value] == 1
    assert [a["sha256"] for a in storage.artifacts[blocked_run]] == ["b" * 64]

    # Second pass: evidence is complete, so the formerly blocked unit is
    # settled by the terminal-run release and nothing is appended again.
    second = await reconciler.reconcile(apply=True)
    assert second.applied_count == 1
    assert second.counts[SettlementClassification.PARTIAL_ARTIFACT_MISSING.value] == 0
    calls_after_second = list(storage.calls)

    third = await reconciler.reconcile(apply=True)
    assert third.applied_count == 0
    assert third.settleable_count == 0
    assert storage.calls == calls_after_second


async def test_batch_is_bounded_and_validated() -> None:
    storage = FakeSettlementStorage()
    for _ in range(3):
        storage.add_pair(run_state="QUEUED")
    reconciler = _reconciler(storage)

    report = await reconciler.reconcile(batch_size=2)
    assert report.scanned_bindings == 2
    assert report.batch_size == 2

    for bad in (0, 1001, True, "10"):
        with pytest.raises(ValueError, match="batch_size"):
            await reconciler.reconcile(batch_size=bad)  # type: ignore[arg-type]


async def test_report_shape_is_typed_and_payload_free() -> None:
    storage = FakeSettlementStorage()
    run_id, binding_id, reservation_id = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(shas=("a" * 64,), usage=True),
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(run_id, artifact_shas=("a" * 64,), usage_rows=1)

    report = await _reconciler(storage).reconcile()

    payload = report.to_dict()
    assert payload["schema_version"] == SETTLEMENT_RECONCILER_SCHEMA
    assert payload["counts"] == {
        "settled": 1,
        "partial-artifact-missing": 0,
        "usage-unrecorded": 0,
        "orphaned-binding": 0,
        "expired-lease": 0,
    }
    finding = payload["findings"][0]
    assert finding["run_id"] == str(run_id)
    assert finding["binding_id"] == str(binding_id)
    assert finding["reservation_id"] == str(reservation_id)
    assert "result_json" not in str(payload)
    assert "usage" not in finding or finding["usage_expected"] is True


async def test_classify_terminal_pair_is_defensive_settled() -> None:
    finding = classify_settlement(
        binding={"id": _uuid(), "state": "RELEASED", "reservation_id": _uuid()},
        reservation={"id": _uuid(), "state": "RELEASED"},
        run={"id": _uuid(), "state": "SUCCEEDED", "result_json": {}},
        now=NOW,
    )
    assert finding.classification is SettlementClassification.SETTLED
    assert finding.action is SettlementAction.NONE


async def test_expire_generation_mismatch_surfaces_per_finding_and_batch_continues() -> None:
    class _GenMutatingStorage(FakeSettlementStorage):
        async def get_worker_run(self, run_id: UUID) -> dict[str, Any] | None:
            # Simulate a competing writer rotating the stored generation
            # after the scan snapshot was taken.
            for reservation in self.reservations.values():
                reservation["host_lease_generation"] = 99
            return await super().get_worker_run(run_id)

    storage = _GenMutatingStorage()
    _, expired_binding_id, expired_reservation_id = storage.add_pair(
        run_state="QUEUED",
        binding_state="ASSIGNED",
        reservation_state="RESERVED",
        lease_expires_at=NOW - timedelta(seconds=1),
    )
    _, released_binding_id, _ = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(),
        binding_state="ASSIGNED",
        reservation_state="RESERVED",
        lease_expires_at=NOW + timedelta(minutes=5),
    )

    report = await _reconciler(storage).reconcile(apply=True)

    first, second = report.findings
    assert first.action is SettlementAction.EXPIRE_AND_RELEASE_BINDING
    assert first.applied is False
    assert "host_lease_generation_mismatch" in first.detail
    assert storage.reservations[expired_reservation_id]["state"] == "RESERVED"
    assert storage.bindings[expired_binding_id]["state"] == "ASSIGNED"
    assert second.applied is True
    assert storage.bindings[released_binding_id]["state"] == "RELEASED"


async def test_missing_evidence_dry_run_appends_nothing() -> None:
    storage = FakeSettlementStorage()
    run_id, binding_id, _ = storage.add_pair(
        run_state="SUCCEEDED",
        result=_result(shas=("a" * 64,), usage=True),
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(run_id, artifact_shas=(), usage_rows=0)
    before = storage.snapshot()

    report = await _reconciler(storage).reconcile()  # dry-run is the default

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.PARTIAL_ARTIFACT_MISSING
    assert finding.action is SettlementAction.APPEND_EVIDENCE
    assert finding.applied is False
    assert report.settleable_count == 1
    assert storage.calls == []
    assert storage.snapshot() == before
    assert storage.bindings[binding_id]["state"] == "COMMITTED"


async def test_unbackfillable_declared_artifact_stays_report_only() -> None:
    storage = FakeSettlementStorage()
    run_id, binding_id, _ = storage.add_pair(
        run_state="SUCCEEDED",
        result={"artifacts": [{"sha256": "not-a-digest", "uri": "file:///out/x.txt"}]},
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(run_id, artifact_shas=(), usage_rows=0)

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.classification is SettlementClassification.PARTIAL_ARTIFACT_MISSING
    assert finding.action is SettlementAction.NONE
    assert finding.applied is False
    assert "sha256" in finding.detail
    # Nothing invented, nothing settled.
    assert storage.artifacts[run_id] == []
    assert storage.bindings[binding_id]["state"] == "COMMITTED"
    assert storage.calls == []


async def test_backfill_copies_only_declared_values() -> None:
    storage = FakeSettlementStorage()
    declared_artifact = {
        "sha256": "C" * 64,
        "uri": "file:///out/report.txt",
        "kind": "report",
        "size_bytes": 123,
        "metadata": {"source": "fixture"},
    }
    run_id, _, _ = storage.add_pair(
        run_state="SUCCEEDED",
        result={
            "artifacts": [declared_artifact],
            "usage": {
                "prompt_tokens": 5,
                "completion_tokens": 6,
                "total_tokens": 11,
                "provider": "fixture-provider",
                "exact_model_id": "fixture-model",
                "cpu_seconds": 1.5,
            },
        },
        binding_state="COMMITTED",
        reservation_state="COMMITTED",
    )
    storage.record_evidence(run_id, artifact_shas=(), usage_rows=0)

    report = await _reconciler(storage).reconcile(apply=True)

    finding = report.findings[0]
    assert finding.action is SettlementAction.APPEND_EVIDENCE
    assert finding.applied is True
    (stored_artifact,) = storage.artifacts[run_id]
    # sha matches the declared digest (normalized to the stored lower-case
    # form); kind/size/metadata pass through exactly as declared.
    assert stored_artifact["sha256"] == "c" * 64
    assert stored_artifact["uri"] == "file:///out/report.txt"
    assert stored_artifact["kind"] == "report"
    assert stored_artifact["size_bytes"] == 123
    assert stored_artifact["metadata"] == {"source": "fixture"}
    (stored_usage,) = storage.usage[run_id]
    assert stored_usage["provider_id"] == "fixture-provider"
    assert stored_usage["exact_model_id"] == "fixture-model"
    assert stored_usage["resource_json"] == {"cpu_seconds": 1.5}
    assert stored_usage["total_tokens"] == 11
