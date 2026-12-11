"""Bind durable Worker Runs to AIAT-owned worker-host reservations.

The host scheduler already selects a worker-plane host and creates a durable
capacity reservation.  This service adds the missing authority edge: one
Worker Run is bound to that reservation, with the host lease generation copied
into a separate immutable assignment record. Assignment settlement is
idempotent; executor release is additionally bound to the exact observed
assignment. The service does not invoke a worker runtime or a provider; live
execution remains a later dispatch boundary.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

import sqlalchemy as sa

from .host_reservations import MAX_LIST_LIMIT, HostCapacityReservationLedger
from .host_scheduler import HostScheduler, HostScheduleRequest

if TYPE_CHECKING:
    from ..memory.storage import AgentStorage
    from .placement import WorkerPlacementRequest


RUN_HOST_BINDING_SCHEMA = "aiat.worker-run-host-binding.v1"
RUN_HOST_BINDING_STATES = frozenset({"ASSIGNED", "COMMITTED", "RELEASED"})
ACTIVE_BINDING_STATES = ("ASSIGNED", "COMMITTED")
RUN_HOST_RECOVERY_SCHEMA = "aiat.worker-run-host-recovery.v1"


class RunHostBindingRejected(RuntimeError):
    """Raised when a run cannot be assigned or settled safely."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code


class RunHostBindingRecoveryRejected(RuntimeError):
    """Raised when a committed binding cannot be safely reassigned."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code


@dataclass(frozen=True, slots=True)
class RunHostBindingIdentity:
    """Immutable assignment identity used to fence host-side settlement."""

    binding_id: UUID
    reservation_id: UUID
    host_uuid: UUID
    host_lease_generation: int

    @classmethod
    def from_binding(cls, binding: Mapping[str, Any]) -> RunHostBindingIdentity:
        """Capture the exact assignment fields needed for a release CAS."""

        try:
            binding_id = UUID(str(binding.get("id")))
            reservation_id = UUID(str(binding.get("reservation_id")))
            host_uuid = UUID(str(binding.get("host_uuid", binding.get("host_id"))))
            generation_value = binding.get("host_lease_generation")
            if isinstance(generation_value, bool):
                raise ValueError
            generation = int(generation_value)
        except (AttributeError, TypeError, ValueError) as exc:
            raise RunHostBindingRejected("run_host_binding_release_fence_invalid") from exc
        if generation < 1:
            raise RunHostBindingRejected("run_host_binding_release_fence_invalid")
        return cls(
            binding_id=binding_id,
            reservation_id=reservation_id,
            host_uuid=host_uuid,
            host_lease_generation=generation,
        )

    def matches(self, binding: Mapping[str, Any]) -> bool:
        try:
            return self.from_binding(binding) == self
        except RunHostBindingRejected:
            return False


@dataclass(frozen=True, slots=True)
class RunHostBindingRequest:
    """Explicit identity and placement inputs for one run assignment."""

    run_id: UUID | str
    worker_id: UUID | str
    assignment_key: str
    owner: str
    placement: WorkerPlacementRequest
    lease_seconds: int = 300
    metadata: Mapping[str, Any] | None = None
    reservation_id: UUID | None = None

    def validate(self) -> tuple[UUID, UUID, str, str]:
        try:
            run_id = self.run_id if isinstance(self.run_id, UUID) else UUID(str(self.run_id))
            worker_id = self.worker_id if isinstance(self.worker_id, UUID) else UUID(str(self.worker_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("run_id and worker_id must be UUIDs") from exc
        assignment_key = str(self.assignment_key or "").strip()
        owner = str(self.owner or "").strip()
        if not assignment_key:
            raise ValueError("assignment_key is required")
        if not owner:
            raise ValueError("owner is required")
        if int(self.lease_seconds) < 1 or int(self.lease_seconds) > 86_400:
            raise ValueError("lease_seconds must be between 1 and 86400")
        if self.metadata is not None and not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping")
        if self.placement.invalid():
            raise ValueError("placement request is invalid")
        return run_id, worker_id, assignment_key, owner


def public_run_host_binding(
    row: Mapping[str, Any],
    *,
    host_key: str | None = None,
    reservation_state: str | None = None,
    reservation_lease_valid: bool | None = None,
    idempotent_replay: bool = False,
) -> dict[str, Any]:
    """Project a binding without task input, result, or credential material."""

    return {
        "schema_version": RUN_HOST_BINDING_SCHEMA,
        "id": row.get("id"),
        "run_id": row.get("run_id"),
        "worker_id": row.get("worker_id"),
        "host_uuid": row.get("host_id"),
        "host_id": host_key if host_key is not None else row.get("host_key"),
        "host_plane": str(row.get("host_plane") or ""),
        "host_status": str(row.get("host_status") or ""),
        "reservation_id": row.get("reservation_id"),
        "host_lease_generation": int(row.get("host_lease_generation") or 1),
        "current_host_lease_generation": int(
            row.get("current_host_lease_generation")
            or row.get("host_lease_generation")
            or 1
        ),
        "assignment_key": str(row.get("assignment_key") or ""),
        "owner": str(row.get("owner") or ""),
        "state": str(row.get("state") or ""),
        "reservation_state": reservation_state
        if reservation_state is not None
        else row.get("reservation_state"),
        "reservation_lease_valid": reservation_lease_valid
        if reservation_lease_valid is not None
        else row.get("reservation_lease_valid"),
        "current_host_lease_valid": row.get("current_host_lease_valid"),
        "metadata": dict(row.get("metadata") or {}),
        "created_at": row.get("created_at"),
        "committed_at": row.get("committed_at"),
        "released_at": row.get("released_at"),
        "idempotent_replay": bool(idempotent_replay),
    }


class WorkerRunHostBindingService:
    """Durable run-to-host assignment authority layered on AgentStorage."""

    def __init__(self, storage: AgentStorage) -> None:
        self._storage = storage
        self._scheduler = HostScheduler(storage)
        self._ledger = HostCapacityReservationLedger(storage)

    @staticmethod
    def _now() -> datetime:
        return datetime.now(tz=UTC)

    async def _fetch(
        self,
        connection: Any,
        *,
        run_id: UUID | None = None,
        assignment_key: str | None = None,
        for_update: bool = False,
    ) -> Mapping[str, Any] | None:
        from ..memory import models as t

        query = (
            sa.select(
                t.worker_run_host_bindings,
                t.worker_hosts.c.host_id.label("host_key"),
                t.worker_hosts.c.host_plane,
                t.worker_hosts.c.status.label("host_status"),
                t.worker_hosts.c.lease_generation.label("current_host_lease_generation"),
                t.worker_hosts.c.lease_expires_at.label("current_host_lease_expires_at"),
                t.worker_host_reservations.c.state.label("reservation_state"),
                t.worker_host_reservations.c.lease_expires_at.label("reservation_lease_expires_at"),
            )
            .select_from(
                t.worker_run_host_bindings.join(
                    t.worker_hosts,
                    t.worker_hosts.c.id == t.worker_run_host_bindings.c.host_id,
                ).join(
                    t.worker_host_reservations,
                    t.worker_host_reservations.c.id == t.worker_run_host_bindings.c.reservation_id,
                )
            )
        )
        if run_id is not None:
            query = query.where(t.worker_run_host_bindings.c.run_id == run_id)
        if assignment_key is not None:
            query = query.where(t.worker_run_host_bindings.c.assignment_key == assignment_key)
        if for_update:
            query = query.with_for_update(of=t.worker_run_host_bindings)
        row = (await connection.execute(query)).mappings().first()
        if row is None:
            return None
        values = dict(row)
        expires_at = values.get("reservation_lease_expires_at")
        host_expires_at = values.get("current_host_lease_expires_at")
        if isinstance(expires_at, datetime) and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if isinstance(host_expires_at, datetime) and host_expires_at.tzinfo is None:
            host_expires_at = host_expires_at.replace(tzinfo=UTC)
        values["reservation_lease_valid"] = (
            values.get("reservation_state") == "RESERVED"
            and isinstance(expires_at, datetime)
            and expires_at > self._now()
        )
        values["current_host_lease_valid"] = (
            values.get("host_status") == "READY"
            and isinstance(host_expires_at, datetime)
            and host_expires_at > self._now()
        )
        return values

    async def _run_worker_id(self, run_id: UUID) -> UUID | None:
        from ..memory import models as t

        async with self._storage.engine.connect() as connection:
            return await connection.scalar(
                sa.select(t.worker_runs.c.worker_id).where(t.worker_runs.c.id == run_id)
            )

    async def get(self, run_id: UUID | str) -> dict[str, Any] | None:
        try:
            normalized = run_id if isinstance(run_id, UUID) else UUID(str(run_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("run_id must be a UUID") from exc
        async with self._storage.engine.connect() as connection:
            row = await self._fetch(connection, run_id=normalized)
        return public_run_host_binding(row) if row else None

    async def list_pending_bindings(
        self, limit: int = 100
    ) -> list[dict[str, Any]]:
        """List non-terminal bindings for settlement scans.

        Only ``ASSIGNED``/``COMMITTED`` bindings are returned (``RELEASED``
        is terminal), ordered by ``created_at, id`` and bounded by ``limit``
        (1..1000).  Each row is the ``public_run_host_binding`` projection
        plus the reservation's raw ``lease_expires_at`` timestamp (possibly
        ``None``), matching the shape settlement scans already consume.
        """

        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit < 1
            or limit > MAX_LIST_LIMIT
        ):
            raise ValueError("limit must be between 1 and 1000")

        from ..memory import models as t

        now = self._now()
        query = (
            sa.select(
                t.worker_run_host_bindings,
                t.worker_hosts.c.host_id.label("host_key"),
                t.worker_hosts.c.host_plane,
                t.worker_hosts.c.status.label("host_status"),
                t.worker_hosts.c.lease_generation.label("current_host_lease_generation"),
                t.worker_hosts.c.lease_expires_at.label("current_host_lease_expires_at"),
                t.worker_host_reservations.c.state.label("reservation_state"),
                t.worker_host_reservations.c.lease_expires_at.label("reservation_lease_expires_at"),
            )
            .select_from(
                t.worker_run_host_bindings.join(
                    t.worker_hosts,
                    t.worker_hosts.c.id == t.worker_run_host_bindings.c.host_id,
                ).join(
                    t.worker_host_reservations,
                    t.worker_host_reservations.c.id == t.worker_run_host_bindings.c.reservation_id,
                )
            )
            .where(t.worker_run_host_bindings.c.state.in_(ACTIVE_BINDING_STATES))
            .order_by(
                t.worker_run_host_bindings.c.created_at.asc(),
                t.worker_run_host_bindings.c.id.asc(),
            )
            .limit(limit)
        )
        async with self._storage.engine.connect() as connection:
            rows = (await connection.execute(query)).mappings().all()
        results: list[dict[str, Any]] = []
        for row in rows:
            values = dict(row)
            reservation_expires_at = values.get("reservation_lease_expires_at")
            host_expires_at = values.get("current_host_lease_expires_at")
            if isinstance(reservation_expires_at, datetime) and reservation_expires_at.tzinfo is None:
                reservation_expires_at = reservation_expires_at.replace(tzinfo=UTC)
            if isinstance(host_expires_at, datetime) and host_expires_at.tzinfo is None:
                host_expires_at = host_expires_at.replace(tzinfo=UTC)
            values["reservation_lease_valid"] = (
                values.get("reservation_state") == "RESERVED"
                and isinstance(reservation_expires_at, datetime)
                and reservation_expires_at > now
            )
            values["current_host_lease_valid"] = (
                values.get("host_status") == "READY"
                and isinstance(host_expires_at, datetime)
                and host_expires_at > now
            )
            projected = public_run_host_binding(values)
            projected["lease_expires_at"] = values.get("reservation_lease_expires_at")
            results.append(projected)
        return results

    async def list_queued_committed_for_host(
        self,
        host_id: str,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List payload-free queued bindings eligible for one exact host.

        This is a host-consumer read boundary: callers receive run and binding
        identity, never the Worker Run request or result payload.  The SQL
        predicate rechecks the current host lease and generation so a stale
        host process cannot discover work after fencing.
        """

        host_key = str(host_id or "").strip()
        if not host_key:
            raise ValueError("host_id is required")
        if isinstance(limit, bool):
            raise ValueError("limit must be between 1 and 1000")
        try:
            bounded_limit = int(limit)
        except (TypeError, ValueError) as exc:
            raise ValueError("limit must be between 1 and 1000") from exc
        if bounded_limit < 1 or bounded_limit > 1000:
            raise ValueError("limit must be between 1 and 1000")

        from ..memory import models as t

        now = self._now()
        query = (
            sa.select(
                t.worker_run_host_bindings.c.id,
                t.worker_run_host_bindings.c.run_id,
                t.worker_run_host_bindings.c.worker_id,
                t.worker_run_host_bindings.c.host_id,
                t.worker_run_host_bindings.c.reservation_id,
                t.worker_run_host_bindings.c.host_lease_generation,
                t.worker_run_host_bindings.c.assignment_key,
                t.worker_run_host_bindings.c.owner,
                t.worker_run_host_bindings.c.state,
                t.worker_run_host_bindings.c.created_at,
                t.worker_run_host_bindings.c.committed_at,
                t.worker_run_host_bindings.c.released_at,
                t.worker_hosts.c.host_id.label("host_key"),
                t.worker_hosts.c.host_plane,
                t.worker_hosts.c.status.label("host_status"),
                t.worker_hosts.c.lease_generation.label("current_host_lease_generation"),
                t.worker_hosts.c.lease_expires_at.label("current_host_lease_expires_at"),
                t.worker_host_reservations.c.state.label("reservation_state"),
            )
            .select_from(
                t.worker_run_host_bindings.join(
                    t.worker_hosts,
                    t.worker_hosts.c.id == t.worker_run_host_bindings.c.host_id,
                )
                .join(
                    t.worker_host_reservations,
                    t.worker_host_reservations.c.id
                    == t.worker_run_host_bindings.c.reservation_id,
                )
                .join(
                    t.worker_runs,
                    t.worker_runs.c.id == t.worker_run_host_bindings.c.run_id,
                )
            )
            .where(
                sa.and_(
                    t.worker_hosts.c.host_id == host_key,
                    t.worker_hosts.c.host_plane == "worker",
                    t.worker_hosts.c.status == "READY",
                    t.worker_hosts.c.lease_expires_at.is_not(None),
                    t.worker_hosts.c.lease_expires_at > now,
                    t.worker_run_host_bindings.c.host_lease_generation
                    == t.worker_hosts.c.lease_generation,
                    t.worker_run_host_bindings.c.state == "COMMITTED",
                    t.worker_host_reservations.c.state == "COMMITTED",
                    t.worker_runs.c.state == "QUEUED",
                )
            )
            .order_by(
                t.worker_run_host_bindings.c.created_at.asc(),
                t.worker_run_host_bindings.c.id.asc(),
            )
            .limit(bounded_limit)
        )
        async with self._storage.engine.connect() as connection:
            rows = (await connection.execute(query)).mappings().all()
        results: list[dict[str, Any]] = []
        for row in rows:
            values = dict(row)
            lease_expires_at = values.get("current_host_lease_expires_at")
            if isinstance(lease_expires_at, datetime) and lease_expires_at.tzinfo is None:
                lease_expires_at = lease_expires_at.replace(tzinfo=UTC)
            values["current_host_lease_valid"] = (
                values.get("host_status") == "READY"
                and isinstance(lease_expires_at, datetime)
                and lease_expires_at > now
            )
            values["reservation_lease_valid"] = None
            # Binding metadata is caller supplied and is not part of the host
            # queue contract. The query omits it and the projection rejects it
            # defensively if a test double or future query adds it back.
            values.pop("metadata", None)
            results.append(public_run_host_binding(values))
        return results

    async def assign(self, request: RunHostBindingRequest) -> dict[str, Any]:
        run_id, worker_id, assignment_key, owner = request.validate()
        existing = await self.get(run_id)
        if existing is not None:
            if (
                str(existing.get("worker_id")) != str(worker_id)
                or str(existing.get("assignment_key")) != assignment_key
                or str(existing.get("owner")) != owner
            ):
                raise RunHostBindingRejected("run_host_binding_conflict")
            if existing.get("state") == "RELEASED":
                raise RunHostBindingRejected("run_host_binding_released")
            return {**existing, "idempotent_replay": True}

        run_worker_id = await self._run_worker_id(run_id)
        if run_worker_id is None:
            raise RunHostBindingRejected("run_not_found")
        if str(run_worker_id) != str(worker_id):
            raise RunHostBindingRejected("run_worker_mismatch")

        schedule = await self._scheduler.schedule(
            HostScheduleRequest(
                schedule_key=assignment_key,
                owner=owner,
                placement=request.placement,
                lease_seconds=request.lease_seconds,
                metadata={
                    **dict(request.metadata or {}),
                    "run_id": str(run_id),
                    "binding_schema": RUN_HOST_BINDING_SCHEMA,
                },
                reservation_id=request.reservation_id,
            )
        )
        reservation = schedule.get("reservation")
        if schedule.get("status") not in {"RESERVED", "REPLAYED"} or not isinstance(reservation, Mapping):
            raise RunHostBindingRejected("host_reservation_unavailable")
        reservation_was_created = (
            schedule.get("status") == "RESERVED"
            and not bool(reservation.get("idempotent_replay"))
        )
        reservation_id: UUID | None = None
        try:
            host_uuid = reservation.get("host_uuid")
            reservation_id_value = reservation.get("id")
            host_lease_generation = int(reservation.get("host_lease_generation") or 1)
            if host_uuid is None or reservation_id_value is None:
                raise ValueError
            host_uuid = host_uuid if isinstance(host_uuid, UUID) else UUID(str(host_uuid))
            reservation_id = (
                reservation_id_value
                if isinstance(reservation_id_value, UUID)
                else UUID(str(reservation_id_value))
            )
        except (TypeError, ValueError) as exc:
            raise RunHostBindingRejected("reservation_projection_invalid") from exc

        from ..memory import models as t

        binding_id = uuid4()
        now = self._now()
        try:
            async with self._storage.engine.begin() as connection:
                run_row = (
                    await connection.execute(
                        sa.select(t.worker_runs.c.worker_id)
                        .where(t.worker_runs.c.id == run_id)
                        .with_for_update()
                    )
                ).mappings().first()
                if run_row is None:
                    raise RunHostBindingRejected("run_not_found")
                if str(run_row["worker_id"]) != str(worker_id):
                    raise RunHostBindingRejected("run_worker_mismatch")
                await connection.execute(
                    t.worker_run_host_bindings.insert().values(
                        id=binding_id,
                        run_id=run_id,
                        worker_id=worker_id,
                        host_id=host_uuid,
                        reservation_id=reservation_id,
                        host_lease_generation=host_lease_generation,
                        assignment_key=assignment_key,
                        owner=owner,
                        state="ASSIGNED",
                        metadata=dict(request.metadata or {}),
                        created_at=now,
                    )
                )
        except Exception as exc:
            # Scheduling and binding intentionally remain separate authority
            # boundaries, but a failed binding must not strand a newly-created
            # reservation.  A replayed reservation belongs to the existing
            # scheduler record and must not be released here.
            if reservation_was_created and reservation_id is not None:
                try:
                    await self._ledger.release(reservation_id, owner=owner)
                except Exception as cleanup_exc:
                    raise RunHostBindingRejected(
                        "run_host_binding_reservation_cleanup_failed"
                    ) from cleanup_exc
            if not isinstance(exc, sa.exc.IntegrityError):
                raise
            replay = await self.get(run_id)
            if replay is not None and str(replay.get("assignment_key")) == assignment_key:
                return {**replay, "idempotent_replay": True}
            raise RunHostBindingRejected("run_host_binding_persistence_conflict") from exc
        result = await self.get(run_id)
        if result is None:
            raise RunHostBindingRejected("run_host_binding_not_readable")
        return result

    async def _settle(self, run_id: UUID | str, *, owner: str, target: str) -> dict[str, Any]:
        if target != "COMMITTED":
            raise ValueError("unsupported run-host binding transition")
        try:
            normalized_run_id = run_id if isinstance(run_id, UUID) else UUID(str(run_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("run_id must be a UUID") from exc
        actor = str(owner or "").strip()
        if not actor:
            raise ValueError("owner is required")
        existing = await self.get(normalized_run_id)
        if existing is None:
            raise RunHostBindingRejected("run_host_binding_not_found")
        if str(existing.get("owner")) != actor:
            raise PermissionError("run-host binding owner mismatch")
        state = str(existing.get("state") or "")
        reservation_state = str(existing.get("reservation_state") or "")
        reservation_settled = reservation_state == target
        if state == target and reservation_settled:
            return {**existing, "idempotent_replay": True}
        transitionable = state == "ASSIGNED" or state == target
        if not transitionable:
            raise RunHostBindingRejected("run_host_binding_not_transitionable")
        reservation_id = existing.get("reservation_id")
        if not isinstance(reservation_id, UUID):
            reservation_id = UUID(str(reservation_id))
        from ..memory import models as t

        now = self._now()
        async with self._storage.engine.begin() as connection:
            # Reservation and binding settlement share this transaction.  If
            # an earlier process committed only one side, this retry repairs
            # the owner-bound assignment instead of leaving it split.
            await self._ledger.transition_in_transaction(
                connection,
                reservation_id,
                owner=actor,
                target=target,
                now=now,
            )
            locked = await self._fetch(
                connection,
                run_id=normalized_run_id,
                for_update=True,
            )
            if locked is None:
                raise RunHostBindingRejected("run_host_binding_not_found")
            if str(locked.get("owner")) != actor:
                raise PermissionError("run-host binding owner mismatch")
            locked_state = str(locked.get("state") or "")
            if locked_state == target:
                idempotent_replay = True
            else:
                if locked_state != "ASSIGNED":
                    raise RunHostBindingRejected("run_host_binding_not_transitionable")
                result = await connection.execute(
                    t.worker_run_host_bindings.update()
                    .where(
                        sa.and_(
                            t.worker_run_host_bindings.c.run_id == normalized_run_id,
                            t.worker_run_host_bindings.c.owner == actor,
                            t.worker_run_host_bindings.c.state == "ASSIGNED",
                        )
                    )
                    .values(
                        state=target,
                        committed_at=now,
                    )
                )
                if result.rowcount != 1:
                    raise RunHostBindingRejected("run_host_binding_settlement_conflict")
                idempotent_replay = False
        result = await self.get(normalized_run_id)
        if result is None:
            raise RunHostBindingRejected("run_host_binding_not_readable")
        return {**result, "idempotent_replay": idempotent_replay}

    async def commit(self, run_id: UUID | str, *, owner: str) -> dict[str, Any]:
        return await self._settle(run_id, owner=owner, target="COMMITTED")

    async def release(
        self,
        run_id: UUID | str,
        *,
        owner: str,
        expected_identity: RunHostBindingIdentity,
        expected_claim_owner: str | None = None,
        expected_attempt_count: int | None = None,
    ) -> dict[str, Any]:
        """Release only the exact assignment observed by its executor.

        Host-loss reassignment updates a binding row in place and may preserve
        its owner.  Binding ID alone is therefore insufficient: the
        reservation, host, and generation are all compared under the binding
        row lock before touching either durable record.
        """

        try:
            normalized_run_id = run_id if isinstance(run_id, UUID) else UUID(str(run_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("run_id must be a UUID") from exc
        actor = str(owner or "").strip()
        if not actor:
            raise ValueError("owner is required")
        if not isinstance(expected_identity, RunHostBindingIdentity):
            raise RunHostBindingRejected("run_host_binding_release_fence_invalid")
        if (expected_claim_owner is None) != (expected_attempt_count is None):
            raise RunHostBindingRejected("run_host_binding_execution_fence_invalid")
        claim_owner = str(expected_claim_owner or "").strip()
        fenced_attempt_count: int | None = None
        if expected_claim_owner is not None:
            if not claim_owner or isinstance(expected_attempt_count, bool):
                raise RunHostBindingRejected("run_host_binding_execution_fence_invalid")
            try:
                fenced_attempt_count = int(expected_attempt_count or 0)
            except (TypeError, ValueError) as exc:
                raise RunHostBindingRejected(
                    "run_host_binding_execution_fence_invalid"
                ) from exc
            if fenced_attempt_count < 1:
                raise RunHostBindingRejected("run_host_binding_execution_fence_invalid")

        from ..memory import models as t

        now = self._now()
        async with self._storage.engine.begin() as connection:
            locked = await self._fetch(
                connection,
                run_id=normalized_run_id,
                for_update=True,
            )
            if locked is None:
                raise RunHostBindingRejected("run_host_binding_not_found")
            if str(locked.get("owner")) != actor:
                raise PermissionError("run-host binding owner mismatch")
            if not expected_identity.matches(locked):
                raise RunHostBindingRejected("run_host_binding_release_fence_mismatch")
            if expected_claim_owner is not None:
                execution = (
                    await connection.execute(
                        sa.select(
                            t.worker_runs.c.claim_owner,
                            t.worker_runs.c.attempt_count,
                        )
                        .where(t.worker_runs.c.id == normalized_run_id)
                        .with_for_update()
                    )
                ).mappings().first()
                if (
                    execution is None
                    or str(execution.get("claim_owner") or "") != claim_owner
                    or int(execution.get("attempt_count") or 0)
                    != fenced_attempt_count
                ):
                    raise RunHostBindingRejected(
                        "run_host_binding_execution_fence_mismatch"
                    )

            locked_state = str(locked.get("state") or "")
            reservation_state = str(locked.get("reservation_state") or "")
            reservation_settled = reservation_state in {"RELEASED", "EXPIRED"}
            if locked_state == "RELEASED" and reservation_settled:
                idempotent_replay = True
            else:
                if locked_state not in {"ASSIGNED", "COMMITTED", "RELEASED"}:
                    raise RunHostBindingRejected("run_host_binding_not_transitionable")

                # Verify the exact locked binding before this call so a stale
                # executor cannot release a replacement reservation that
                # reused the same run and owner.
                await self._ledger.transition_in_transaction(
                    connection,
                    expected_identity.reservation_id,
                    owner=actor,
                    target="RELEASED",
                    now=now,
                )
                if locked_state == "RELEASED":
                    # Repair a one-sided prior settlement without changing the
                    # already-released binding row.
                    idempotent_replay = True
                else:
                    result = await connection.execute(
                        t.worker_run_host_bindings.update()
                        .where(
                            sa.and_(
                                t.worker_run_host_bindings.c.id
                                == expected_identity.binding_id,
                                t.worker_run_host_bindings.c.run_id
                                == normalized_run_id,
                                t.worker_run_host_bindings.c.owner == actor,
                                t.worker_run_host_bindings.c.reservation_id
                                == expected_identity.reservation_id,
                                t.worker_run_host_bindings.c.host_id
                                == expected_identity.host_uuid,
                                t.worker_run_host_bindings.c.host_lease_generation
                                == expected_identity.host_lease_generation,
                                t.worker_run_host_bindings.c.state.in_(
                                    ("ASSIGNED", "COMMITTED")
                                ),
                            )
                        )
                        .values(state="RELEASED", released_at=now)
                    )
                    if result.rowcount != 1:
                        raise RunHostBindingRejected(
                            "run_host_binding_settlement_conflict"
                        )
                    idempotent_replay = False

        result = await self.get(normalized_run_id)
        if result is None:
            raise RunHostBindingRejected("run_host_binding_not_readable")
        return {**result, "idempotent_replay": idempotent_replay}

    async def reassign_after_host_loss(
        self,
        request: RunHostBindingRequest,
        *,
        recovery_reason: str = "host_lease_expired",
    ) -> dict[str, Any]:
        """Move a queued run from an expired binding to a fresh reservation.

        Host lease recovery expires the old reservation and leaves the binding
        as a durable audit pointer.  This method is the explicit queue-recovery
        edge: it only accepts that fenced state, requires the canonical run to
        be queued again, reserves a new eligible host, replaces the current
        binding in one row-locked update, and commits the new reservation.  It
        never dispatches a worker or contacts a provider.
        """

        run_id, worker_id, assignment_key, owner = request.validate()
        reason = str(recovery_reason or "").strip()
        if not reason or len(reason) > 200:
            raise ValueError("recovery_reason must be between 1 and 200 characters")
        existing = await self.get(run_id)
        if existing is None:
            raise RunHostBindingRecoveryRejected("run_host_binding_not_found")
        if str(existing.get("worker_id")) != str(worker_id):
            raise RunHostBindingRecoveryRejected("run_host_binding_worker_mismatch")
        if str(existing.get("owner") or "") != owner:
            raise PermissionError("run-host binding owner mismatch")
        if str(existing.get("state") or "") != "COMMITTED":
            raise RunHostBindingRecoveryRejected("run_host_binding_not_committed")
        if str(existing.get("assignment_key") or "") == assignment_key:
            raise RunHostBindingRecoveryRejected("run_host_recovery_assignment_key_reused")
        if str(existing.get("reservation_state") or "") != "EXPIRED":
            raise RunHostBindingRecoveryRejected("run_host_recovery_reservation_not_expired")
        if existing.get("current_host_lease_valid") is not False:
            raise RunHostBindingRecoveryRejected("run_host_recovery_host_lease_not_fenced")
        run = await self._storage.get_worker_run(run_id)
        if run is None:
            raise RunHostBindingRecoveryRejected("run_not_found")
        if str(run.get("state") or "") != "QUEUED":
            raise RunHostBindingRecoveryRejected("run_not_queued_for_host_recovery")

        old_host_id = str(existing.get("host_id") or "")
        old_reservation_id = str(existing.get("reservation_id") or "")
        old_generation = int(existing.get("host_lease_generation") or 1)
        schedule = await self._scheduler.schedule(
            HostScheduleRequest(
                schedule_key=assignment_key,
                owner=owner,
                placement=request.placement,
                lease_seconds=request.lease_seconds,
                metadata={
                    **dict(request.metadata or {}),
                    "run_id": str(run_id),
                    "binding_schema": RUN_HOST_BINDING_SCHEMA,
                    "recovery_schema": RUN_HOST_RECOVERY_SCHEMA,
                    "recovery_reason": reason,
                    "recovered_from_host_id": old_host_id,
                    "recovered_from_reservation_id": old_reservation_id,
                    "recovered_from_lease_generation": old_generation,
                },
                reservation_id=request.reservation_id,
            )
        )
        reservation = schedule.get("reservation")
        if schedule.get("status") not in {"RESERVED", "REPLAYED"} or not isinstance(
            reservation, Mapping
        ):
            raise RunHostBindingRecoveryRejected("host_recovery_reservation_unavailable")
        reservation_was_created = (
            schedule.get("status") == "RESERVED"
            and not bool(reservation.get("idempotent_replay"))
        )
        reservation_id: UUID | None = None
        try:
            host_uuid = reservation.get("host_uuid")
            reservation_id_value = reservation.get("id")
            host_lease_generation = int(reservation.get("host_lease_generation") or 1)
            if host_uuid is None or reservation_id_value is None:
                raise ValueError
            host_uuid = host_uuid if isinstance(host_uuid, UUID) else UUID(str(host_uuid))
            reservation_id = (
                reservation_id_value
                if isinstance(reservation_id_value, UUID)
                else UUID(str(reservation_id_value))
            )
        except (TypeError, ValueError) as exc:
            raise RunHostBindingRecoveryRejected("reservation_projection_invalid") from exc
        if str(reservation_id) == old_reservation_id or str(reservation.get("host_id") or "") == old_host_id:
            if reservation_was_created and reservation_id is not None:
                try:
                    await self._ledger.release(reservation_id, owner=owner)
                except Exception as cleanup_exc:
                    raise RunHostBindingRecoveryRejected(
                        "host_recovery_reservation_cleanup_failed"
                    ) from cleanup_exc
            raise RunHostBindingRecoveryRejected("host_recovery_same_host_selected")

        from ..memory import models as t

        metadata = {
            **dict(existing.get("metadata") or {}),
            **dict(request.metadata or {}),
            "recovery_schema": RUN_HOST_RECOVERY_SCHEMA,
            "recovery_reason": reason,
            "recovered_from_host_id": old_host_id,
            "recovered_from_reservation_id": old_reservation_id,
            "recovered_from_lease_generation": old_generation,
        }
        now = self._now()
        try:
            async with self._storage.engine.begin() as connection:
                row = (
                    await connection.execute(
                        t.worker_run_host_bindings.select()
                        .where(t.worker_run_host_bindings.c.run_id == run_id)
                        .with_for_update()
                    )
                ).mappings().first()
                if row is None or str(row.get("state") or "") != "COMMITTED":
                    raise RunHostBindingRecoveryRejected(
                        "run_host_binding_changed_during_recovery"
                    )
                replacement = await connection.execute(
                    t.worker_run_host_bindings.update()
                    .where(
                        sa.and_(
                            t.worker_run_host_bindings.c.run_id == run_id,
                            t.worker_run_host_bindings.c.state == "COMMITTED",
                        )
                    )
                    .values(
                        host_id=host_uuid,
                        reservation_id=reservation_id,
                        host_lease_generation=host_lease_generation,
                        assignment_key=assignment_key,
                        owner=owner,
                        state="ASSIGNED",
                        metadata=metadata,
                        committed_at=None,
                        released_at=None,
                    )
                )
                if replacement.rowcount != 1:
                    raise RunHostBindingRecoveryRejected(
                        "run_host_binding_replacement_conflict"
                    )
                await self._ledger.transition_in_transaction(
                    connection,
                    reservation_id,
                    owner=owner,
                    target="COMMITTED",
                    now=now,
                )
                settled = await connection.execute(
                    t.worker_run_host_bindings.update()
                    .where(
                        sa.and_(
                            t.worker_run_host_bindings.c.run_id == run_id,
                            t.worker_run_host_bindings.c.state == "ASSIGNED",
                            t.worker_run_host_bindings.c.reservation_id == reservation_id,
                        )
                    )
                    .values(state="COMMITTED", committed_at=now, released_at=None)
                )
                if settled.rowcount != 1:
                    raise RunHostBindingRecoveryRejected(
                        "run_host_binding_settlement_conflict"
                    )
        except Exception:
            if reservation_was_created and reservation_id is not None:
                try:
                    await self._ledger.release(reservation_id, owner=owner)
                except Exception as cleanup_exc:
                    raise RunHostBindingRecoveryRejected(
                        "host_recovery_reservation_cleanup_failed"
                    ) from cleanup_exc
            raise
        result = await self.get(run_id)
        if result is None:
            raise RunHostBindingRecoveryRejected("run_host_binding_not_readable")
        return result
