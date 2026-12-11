"""Partial-settlement reconciler for host reservations, run-host bindings,
and their worker-run evidence (OSS plan section 8).

Settlement authority stays where it already lives: binding commit/release is
owned by :class:`WorkerRunHostBindingService`, reservation transitions by
:class:`HostCapacityReservationLedger`.  This module adds no new authority.  It
scans one bounded batch of non-terminal reservations/bindings, classifies each
pair (or unbound reservation), emits a typed report, and -- only when
``apply=True`` -- performs the settlements that are already idempotent and
backed by durable evidence:

* split commits repaired through ``commit_binding``;
* bindings whose worker run is terminal (or gone) released through
  ``release_binding`` with the exact fenced identity;
* expired ``RESERVED`` leases expired through the fenced per-reservation
  expiry, then their ``ASSIGNED`` bindings released.

Missing declared evidence is backfilled, never invented: when a terminal
run's persisted result declares artifacts/usage that are not recorded, the
``apply`` path appends exactly those declared refs through the idempotent
``create_worker_artifact_idempotent``/``create_worker_usage_idempotent``
inserts (unique on ``(run_id, uri, sha256)`` / ``(run_id)``), and the
binding/reservation settlement is deferred to a later pass once a fresh
scan sees the evidence complete.  A declared ref without a valid sha256
and URI cannot be backfilled without inventing content, so it stays
report-only.  Dry-run is the default; ``apply=False`` mutates nothing.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol
from uuid import UUID

from .host_reservations import HostCapacityReservationLedger
from .run_host_binding import RunHostBindingIdentity, WorkerRunHostBindingService

if TYPE_CHECKING:
    from ..memory.storage import AgentStorage

SETTLEMENT_RECONCILER_SCHEMA = "aiat.worker-settlement-reconciliation.v1"

#: Hard upper bound for one scan/apply batch.  There is deliberately no
#: unbounded scan: callers page by re-running the reconciler.
MAX_BATCH_SIZE = 1_000
DEFAULT_BATCH_SIZE = 100

_BINDING_ACTIVE_STATES = ("ASSIGNED", "COMMITTED")
_RESERVATION_TERMINAL_STATES = frozenset({"RELEASED", "EXPIRED"})
_RUN_TERMINAL_STATES = frozenset({"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"})
#: Runs whose result evidence the controller persists before terminal state.
_EVIDENCE_RUN_STATES = frozenset({"SUCCEEDED", "FAILED"})


class SettlementClassification(StrEnum):
    """Typed outcome for one scanned reservation/binding unit."""

    SETTLED = "settled"
    PARTIAL_ARTIFACT_MISSING = "partial-artifact-missing"
    USAGE_UNRECORDED = "usage-unrecorded"
    ORPHANED_BINDING = "orphaned-binding"
    EXPIRED_LEASE = "expired-lease"


class SettlementAction(StrEnum):
    """The only mutations the reconciler may apply, all through existing APIs."""

    NONE = "none"
    COMMIT_BINDING = "commit-binding"
    RELEASE_BINDING = "release-binding"
    RELEASE_RESERVATION = "release-reservation"
    EXPIRE_RESERVATION = "expire-reservation"
    EXPIRE_AND_RELEASE_BINDING = "expire-and-release-binding"
    APPEND_EVIDENCE = "append-evidence"


@dataclass(frozen=True, slots=True)
class ReconciliationFinding:
    """One classified unit.  Carries identity/state only -- never payloads."""

    classification: SettlementClassification
    reason_code: str
    action: SettlementAction
    run_id: UUID | None = None
    binding_id: UUID | None = None
    reservation_id: UUID | None = None
    binding_state: str | None = None
    reservation_state: str | None = None
    run_state: str | None = None
    host_lease_generation: int | None = None
    expected_artifacts: int = 0
    recorded_artifacts: int = 0
    missing_artifact_refs: tuple[str, ...] = ()
    usage_expected: bool = False
    usage_recorded: bool = False
    applied: bool = False
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "classification": self.classification.value,
            "reason_code": self.reason_code,
            "action": self.action.value,
            "applied": self.applied,
            "run_id": str(self.run_id) if self.run_id is not None else None,
            "binding_id": str(self.binding_id) if self.binding_id is not None else None,
            "reservation_id": (
                str(self.reservation_id) if self.reservation_id is not None else None
            ),
            "binding_state": self.binding_state,
            "reservation_state": self.reservation_state,
            "run_state": self.run_state,
            "host_lease_generation": self.host_lease_generation,
            "expected_artifacts": self.expected_artifacts,
            "recorded_artifacts": self.recorded_artifacts,
            "missing_artifact_refs": list(self.missing_artifact_refs),
            "usage_expected": self.usage_expected,
            "usage_recorded": self.usage_recorded,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class SettlementReconciliationReport:
    """Bounded result of one scan (and, when applied, its settlements)."""

    dry_run: bool
    generated_at: datetime
    batch_size: int
    scanned_bindings: int = 0
    scanned_reservations: int = 0
    truncated: bool = False
    findings: tuple[ReconciliationFinding, ...] = field(default_factory=tuple)

    @property
    def counts(self) -> dict[str, int]:
        tally: dict[str, int] = {item.value: 0 for item in SettlementClassification}
        for finding in self.findings:
            tally[finding.classification.value] += 1
        return tally

    @property
    def settleable_count(self) -> int:
        return sum(1 for f in self.findings if f.action is not SettlementAction.NONE)

    @property
    def applied_count(self) -> int:
        return sum(1 for f in self.findings if f.applied)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SETTLEMENT_RECONCILER_SCHEMA,
            "dry_run": self.dry_run,
            "generated_at": self.generated_at.isoformat(),
            "batch_size": self.batch_size,
            "scanned_bindings": self.scanned_bindings,
            "scanned_reservations": self.scanned_reservations,
            "truncated": self.truncated,
            "counts": self.counts,
            "settleable_count": self.settleable_count,
            "applied_count": self.applied_count,
            "findings": [finding.to_dict() for finding in self.findings],
        }


class SettlementStoragePort(Protocol):
    """Storage surface the reconciler needs.  ``AgentStorageSettlementPort``
    implements it over the real services; tests implement it in memory.

    Row shapes are the existing payload-free projections
    (``public_reservation`` / ``public_run_host_binding``), optionally carrying
    the raw ``lease_expires_at`` timestamp.  ``list_pending_reservations``
    returns only *unbound* reservations (not referenced by any binding), so a
    truncated binding batch can never make a bound reservation look orphaned.
    ``expire_reservation`` is fenced by the generation observed at scan
    time; a mismatch raises a typed error the reconciler surfaces per
    finding without aborting the batch.
    """

    async def list_pending_bindings(
        self, *, limit: int
    ) -> list[Mapping[str, Any]]: ...

    async def list_pending_reservations(
        self, *, limit: int
    ) -> list[Mapping[str, Any]]: ...

    async def get_worker_run(self, run_id: UUID) -> Mapping[str, Any] | None: ...

    async def list_worker_artifacts(
        self, run_id: UUID, *, limit: int
    ) -> list[Mapping[str, Any]]: ...

    async def list_worker_usage(
        self, run_id: UUID, *, limit: int
    ) -> list[Mapping[str, Any]]: ...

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
    ) -> Mapping[str, Any]: ...

    async def create_worker_usage_idempotent(
        self, *, run_id: UUID, usage: dict[str, Any]
    ) -> Mapping[str, Any]: ...

    async def get_reservation(
        self, reservation_id: UUID
    ) -> Mapping[str, Any] | None: ...

    async def commit_binding(
        self, run_id: UUID, *, owner: str
    ) -> Mapping[str, Any]: ...

    async def release_binding(
        self,
        run_id: UUID,
        *,
        owner: str,
        identity: RunHostBindingIdentity,
    ) -> Mapping[str, Any]: ...

    async def release_reservation(
        self, reservation_id: UUID, *, owner: str
    ) -> Mapping[str, Any]: ...

    async def expire_reservation(
        self,
        reservation_id: UUID,
        *,
        owner: str,
        expected_host_lease_generation: int | None = None,
    ) -> Mapping[str, Any]: ...


def _as_uuid(value: Any) -> UUID | None:
    if isinstance(value, UUID):
        return value
    if value is None:
        return None
    try:
        return UUID(str(value))
    except (TypeError, ValueError):
        return None


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return None


def _as_generation(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        generation = int(value)
    except (TypeError, ValueError):
        return None
    return generation if generation >= 1 else None


def _lease_expired(row: Mapping[str, Any], *, now: datetime) -> bool:
    """True only on positive evidence of expiry (timestamp or explicit flag)."""
    expires_at = _as_datetime(row.get("lease_expires_at"))
    if expires_at is not None:
        return expires_at <= now
    return row.get("lease_valid") is False


def _generation_mismatch(binding: Mapping[str, Any]) -> bool:
    bound = binding.get("host_lease_generation")
    current = binding.get("current_host_lease_generation")
    if bound is None or current is None or bound == current:
        return False
    try:
        return int(bound) != int(current)
    except (TypeError, ValueError):
        return False


def _evidence_snapshot(
    run: Mapping[str, Any] | None,
    artifacts: list[Mapping[str, Any]],
    usage: list[Mapping[str, Any]],
) -> tuple[int, int, tuple[str, ...], bool, bool, tuple[Mapping[str, Any], ...]]:
    """Compare result-declared evidence with durable rows.  Read-only.

    Also returns the declared artifact entries that are missing durable
    rows, so classification can tell backfillable refs (valid sha256 +
    URI) from refs that could only be appended by inventing content.
    """
    if run is None or str(run.get("state") or "") not in _EVIDENCE_RUN_STATES:
        return 0, 0, (), False, False, ()
    result = run.get("result_json")
    if not isinstance(result, Mapping):
        return 0, 0, (), False, False, ()
    recorded_shas = {
        str(row.get("sha256") or "").strip().lower()
        for row in artifacts
        if str(row.get("sha256") or "").strip()
    }
    recorded_uris = {
        str(row.get("uri") or "").strip() for row in artifacts if str(row.get("uri") or "").strip()
    }
    declared = result.get("artifacts")
    expected = [a for a in declared if isinstance(a, Mapping)] if isinstance(declared, list) else []
    missing: list[str] = []
    missing_declared: list[Mapping[str, Any]] = []
    matched = 0
    for artifact in expected:
        sha = str(artifact.get("sha256") or "").strip().lower()
        uri = str(artifact.get("uri") or "").strip()
        if (sha and sha in recorded_shas) or (uri and uri in recorded_uris):
            matched += 1
        else:
            missing.append(sha or uri or "unidentified")
            missing_declared.append(artifact)
    usage_declared = result.get("usage")
    usage_expected = isinstance(usage_declared, Mapping) and bool(usage_declared)
    return (
        len(expected),
        matched,
        tuple(missing),
        usage_expected,
        len(usage) > 0,
        tuple(missing_declared),
    )


_SHA256_RE = re.compile(r"[0-9a-f]{64}")


def _normalized_declared_artifact(
    declared: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Declared ref ready for an idempotent append, or ``None`` when the
    ref carries no usable identity.  Only declared values pass through:
    sha256 must be a 64-hex digest (normalized lower-case, matching the
    stored form) and the URI must be present -- ``worker_artifacts``
    requires both, and neither may be invented here.
    """
    sha = str(declared.get("sha256") or "").strip().lower()
    uri = str(declared.get("uri") or "").strip()
    if not _SHA256_RE.fullmatch(sha) or not uri:
        return None
    size = declared.get("size_bytes")
    metadata = declared.get("metadata")
    artifact_id = declared.get("artifact_id")
    return {
        "artifact_id": (
            artifact_id
            if isinstance(artifact_id, int) and not isinstance(artifact_id, bool)
            else None
        ),
        "kind": str(declared.get("kind") or "other"),
        "uri": uri,
        "sha256": sha,
        "size_bytes": (
            size
            if isinstance(size, int) and not isinstance(size, bool) and size >= 0
            else None
        ),
        "metadata": dict(metadata) if isinstance(metadata, Mapping) else {},
    }


def _declared_usage_row(declared: Mapping[str, Any]) -> dict[str, Any]:
    """Translate a result-declared usage mapping to a storage usage row.

    ``WorkerResult.usage`` names the provider ``provider`` and carries
    cpu/memory flat; the durable row uses ``provider_id`` and nests them
    in ``resource_json`` (the same translation the controller applies).
    """
    resource = declared.get("resource_json")
    if isinstance(resource, Mapping):
        resource_json = dict(resource)
    else:
        resource_json = {
            key: declared[key]
            for key in ("cpu_seconds", "memory_bytes")
            if declared.get(key) is not None
        }
    row: dict[str, Any] = {
        "prompt_tokens": declared.get("prompt_tokens", 0),
        "completion_tokens": declared.get("completion_tokens", 0),
        "total_tokens": declared.get("total_tokens", 0),
        "cost_usd": declared.get("cost_usd", 0),
        "duration_ms": declared.get("duration_ms", 0),
        "resource_json": resource_json,
        "provider_id": declared.get("provider_id") or declared.get("provider"),
        "exact_model_id": declared.get("exact_model_id"),
    }
    for key in ("trace_id", "span_id"):
        if declared.get(key):
            row[key] = declared[key]
    return row


def classify_settlement(
    *,
    binding: Mapping[str, Any] | None,
    reservation: Mapping[str, Any] | None,
    run: Mapping[str, Any] | None,
    artifacts: list[Mapping[str, Any]] | None = None,
    usage: list[Mapping[str, Any]] | None = None,
    now: datetime,
) -> ReconciliationFinding:
    """Classify one unit.  Pure: no I/O, no mutation, no invented evidence.

    Precedence (first match wins): reservation-missing orphan, expired lease,
    run-missing orphan, missing declared evidence (artifacts before usage),
    terminal-run release, split-commit repair, consistent active pair.
    Evidence problems always outrank release: capacity is not freed over a
    run whose declared artifacts/usage were never durably recorded.
    """
    artifacts = artifacts or []
    usage = usage or []
    binding_state = str(binding.get("state") or "") if binding else None
    reservation_state = str(reservation.get("state") or "") if reservation else None
    run_state = str(run.get("state") or "") if run else None
    run_id = _as_uuid(binding.get("run_id") if binding else None) or _as_uuid(
        (run or {}).get("id")
    )
    if run_id is None and reservation is not None:
        metadata = reservation.get("metadata")
        if isinstance(metadata, Mapping):
            run_id = _as_uuid(metadata.get("run_id"))
    (
        expected,
        recorded,
        missing_refs,
        usage_expected,
        usage_recorded,
        missing_declared,
    ) = _evidence_snapshot(run, artifacts, usage)
    evidence = {
        "expected_artifacts": expected,
        "recorded_artifacts": recorded,
        "missing_artifact_refs": missing_refs,
        "usage_expected": usage_expected,
        "usage_recorded": usage_recorded,
    }

    def finding(
        classification: SettlementClassification,
        reason: str,
        action: SettlementAction,
        detail: str,
    ) -> ReconciliationFinding:
        stored_generation = _as_generation(
            (reservation or binding or {}).get("host_lease_generation")
        )
        return ReconciliationFinding(
            classification=classification,
            reason_code=reason,
            action=action,
            run_id=run_id,
            binding_id=_as_uuid(binding.get("id")) if binding else None,
            reservation_id=_as_uuid(
                reservation.get("id") if reservation else binding.get("reservation_id")
            )
            if (reservation or binding)
            else None,
            binding_state=binding_state,
            reservation_state=reservation_state,
            run_state=run_state,
            host_lease_generation=stored_generation,
            detail=detail,
            **evidence,
        )

    def evidence_block() -> ReconciliationFinding | None:
        if missing_refs:
            backfillable = all(
                _normalized_declared_artifact(declared) is not None
                for declared in missing_declared
            )
            if backfillable:
                return finding(
                    SettlementClassification.PARTIAL_ARTIFACT_MISSING,
                    "declared_artifacts_not_recorded",
                    SettlementAction.APPEND_EVIDENCE,
                    "result declares artifacts with no durable worker_artifacts row; "
                    "apply appends the declared refs idempotently and defers "
                    "settlement to a later pass (never invents content)",
                )
            return finding(
                SettlementClassification.PARTIAL_ARTIFACT_MISSING,
                "declared_artifacts_not_recorded",
                SettlementAction.NONE,
                "result declares artifacts without a usable sha256/URI and no "
                "durable worker_artifacts row; refusing to settle or invent evidence",
            )
        if usage_expected and not usage_recorded:
            return finding(
                SettlementClassification.USAGE_UNRECORDED,
                "declared_usage_not_recorded",
                SettlementAction.APPEND_EVIDENCE,
                "result declares usage with no durable worker_usage_records row; "
                "apply appends the declared usage idempotently and defers "
                "settlement to a later pass (never invents usage)",
            )
        return None

    # --- unbound reservation -------------------------------------------------
    if binding is None:
        if reservation is None:
            return finding(
                SettlementClassification.SETTLED,
                "empty_unit",
                SettlementAction.NONE,
                "no binding or reservation to classify",
            )
        if reservation_state in _RESERVATION_TERMINAL_STATES:
            return finding(
                SettlementClassification.SETTLED,
                "reservation_terminal",
                SettlementAction.NONE,
                "reservation already terminal",
            )
        if reservation_state == "RESERVED" and _lease_expired(reservation, now=now):
            return finding(
                SettlementClassification.EXPIRED_LEASE,
                "reservation_lease_expired",
                SettlementAction.EXPIRE_RESERVATION,
                "unbound RESERVED reservation past its lease",
            )
        blocked = evidence_block()
        if blocked is not None:
            return blocked
        run_missing_hint = run_id is not None and run is None
        if run_state in _RUN_TERMINAL_STATES or (
            run_missing_hint and reservation_state == "COMMITTED"
        ):
            return finding(
                SettlementClassification.ORPHANED_BINDING,
                "reservation_without_binding"
                if not run_missing_hint
                else "reservation_run_missing",
                SettlementAction.RELEASE_RESERVATION,
                "committed/stranded reservation whose run is terminal or missing",
            )
        return finding(
            SettlementClassification.ORPHANED_BINDING,
            "reservation_without_binding",
            SettlementAction.NONE,
            "no binding references this reservation; left for lease expiry "
            "because a scheduler-to-binding insert may still be in flight",
        )

    # --- bound unit ------------------------------------------------------------
    if reservation is None:
        return finding(
            SettlementClassification.ORPHANED_BINDING,
            "binding_reservation_missing",
            SettlementAction.NONE,
            "binding references a reservation that does not exist; "
            "no existing API can settle the binding alone",
        )
    if binding_state == "RELEASED" and reservation_state in _RESERVATION_TERMINAL_STATES:
        return finding(
            SettlementClassification.SETTLED,
            "terminal_pair",
            SettlementAction.NONE,
            "binding and reservation both terminal",
        )

    generation_mismatch = _generation_mismatch(binding)
    host_lease_invalid = binding.get("current_host_lease_valid") is False
    reservation_lease_dead = reservation_state == "RESERVED" and _lease_expired(
        reservation, now=now
    )
    if generation_mismatch:
        return finding(
            SettlementClassification.EXPIRED_LEASE,
            "host_lease_generation_mismatch",
            SettlementAction.NONE,
            "binding generation was fenced by a newer host lease; "
            "host recovery owns reassignment and no expire-by-generation API exists",
        )
    if reservation_lease_dead:
        if binding_state == "ASSIGNED":
            return finding(
                SettlementClassification.EXPIRED_LEASE,
                "reservation_lease_expired",
                SettlementAction.EXPIRE_AND_RELEASE_BINDING,
                "ASSIGNED binding on an expired RESERVED lease",
            )
        # COMMITTED binding on a dead-time reservation: expiry leaves the
        # reassignable audit pointer host recovery expects, unless the run is
        # already done, in which case the binding can be released outright.
        if run_state in _RUN_TERMINAL_STATES:
            blocked = evidence_block()
            if blocked is not None:
                return blocked
            return finding(
                SettlementClassification.EXPIRED_LEASE,
                "reservation_lease_expired",
                SettlementAction.EXPIRE_AND_RELEASE_BINDING,
                "terminal run on an expired RESERVED lease",
            )
        return finding(
            SettlementClassification.EXPIRED_LEASE,
            "reservation_lease_expired",
            SettlementAction.EXPIRE_RESERVATION,
            "expired reservation under a COMMITTED binding left for "
            "host-loss reassignment",
        )
    if host_lease_invalid and reservation_state == "COMMITTED":
        return finding(
            SettlementClassification.EXPIRED_LEASE,
            "host_lease_expired",
            SettlementAction.NONE,
            "committed placement on a host whose lease is no longer valid; "
            "host recovery owns fencing/reassignment",
        )
    if reservation_state == "EXPIRED" and binding_state == "COMMITTED":
        # The documented host-loss end state (fenced reservation, committed
        # binding as audit pointer).  Only a finished run may be released.
        if run_state in _RUN_TERMINAL_STATES:
            blocked = evidence_block()
            if blocked is not None:
                return blocked
            return finding(
                SettlementClassification.SETTLED,
                "expired_reservation_terminal_run",
                SettlementAction.RELEASE_BINDING,
                "terminal run whose reservation host recovery already expired",
            )
        if run is None:
            return finding(
                SettlementClassification.ORPHANED_BINDING,
                "binding_run_missing",
                SettlementAction.RELEASE_BINDING,
                "binding references a run that does not exist",
            )
        return finding(
            SettlementClassification.EXPIRED_LEASE,
            "host_lease_expired",
            SettlementAction.NONE,
            "fenced reservation awaiting host-loss reassignment",
        )

    if run is None:
        return finding(
            SettlementClassification.ORPHANED_BINDING,
            "binding_run_missing",
            SettlementAction.RELEASE_BINDING,
            "binding references a run that does not exist",
        )

    blocked = evidence_block()
    if blocked is not None:
        return blocked

    if run_state in _RUN_TERMINAL_STATES:
        return finding(
            SettlementClassification.SETTLED,
            "terminal_run_binding_active",
            SettlementAction.RELEASE_BINDING,
            "run is terminal with evidence complete; executor release "
            "never landed (crash window)",
        )

    split_commit = (binding_state == "ASSIGNED" and reservation_state == "COMMITTED") or (
        binding_state == "COMMITTED" and reservation_state == "RESERVED"
    )
    if split_commit:
        return finding(
            SettlementClassification.SETTLED,
            "split_commit_repair",
            SettlementAction.COMMIT_BINDING,
            "exactly one side settled; commit_binding repairs atomically",
        )
    if reservation_state == "RELEASED" and binding_state in _BINDING_ACTIVE_STATES:
        return finding(
            SettlementClassification.SETTLED,
            "split_release_repair",
            SettlementAction.RELEASE_BINDING,
            "reservation released but binding still active; "
            "release_binding repairs the binding side",
        )
    return finding(
        SettlementClassification.SETTLED,
        "consistent_active_pair",
        SettlementAction.NONE,
        "binding/reservation consistent and run not terminal",
    )


class SettlementReconciler:
    """Scan one bounded batch, classify, report, and optionally settle."""

    def __init__(
        self,
        storage: SettlementStoragePort,
        *,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self._storage = storage
        self._now_provider = now_provider or (lambda: datetime.now(tz=UTC))

    async def reconcile(
        self,
        *,
        apply: bool = False,
        batch_size: int = DEFAULT_BATCH_SIZE,
    ) -> SettlementReconciliationReport:
        """Dry-run by default.  ``apply=True`` performs only the idempotent,
        evidence-backed actions classified above, in batch order."""
        if isinstance(batch_size, bool) or not isinstance(batch_size, int):
            raise ValueError("batch_size must be an integer between 1 and 1000")
        if batch_size < 1 or batch_size > MAX_BATCH_SIZE:
            raise ValueError("batch_size must be between 1 and 1000")
        now = self._now_provider()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)

        bindings = await self._storage.list_pending_bindings(limit=batch_size)
        reservations = await self._storage.list_pending_reservations(limit=batch_size)
        truncated = len(bindings) > batch_size or len(reservations) > batch_size
        bindings = list(bindings[:batch_size])
        reservations = list(reservations[:batch_size])

        findings: list[ReconciliationFinding] = []
        snapshots: list[
            tuple[
                Mapping[str, Any] | None,
                Mapping[str, Any] | None,
                Mapping[str, Any] | None,
            ]
        ] = []
        for binding in bindings:
            reservation_id = _as_uuid(binding.get("reservation_id"))
            reservation = (
                await self._storage.get_reservation(reservation_id)
                if reservation_id is not None
                else None
            )
            finding, run = await self._classify(binding, reservation, now=now)
            findings.append(finding)
            snapshots.append((binding, reservation, run))
        for reservation in reservations:
            finding, run = await self._classify(None, reservation, now=now)
            findings.append(finding)
            snapshots.append((None, reservation, run))

        if apply:
            findings = await self._apply(findings, snapshots)

        return SettlementReconciliationReport(
            dry_run=not apply,
            generated_at=now,
            batch_size=batch_size,
            scanned_bindings=len(bindings),
            scanned_reservations=len(reservations),
            truncated=truncated,
            findings=tuple(findings),
        )

    async def _classify(
        self,
        binding: Mapping[str, Any] | None,
        reservation: Mapping[str, Any] | None,
        *,
        now: datetime,
    ) -> tuple[ReconciliationFinding, Mapping[str, Any] | None]:
        run_id: UUID | None = None
        if binding is not None:
            run_id = _as_uuid(binding.get("run_id"))
        elif reservation is not None:
            metadata = reservation.get("metadata")
            if isinstance(metadata, Mapping):
                run_id = _as_uuid(metadata.get("run_id"))
        run = await self._storage.get_worker_run(run_id) if run_id is not None else None
        artifacts: list[Mapping[str, Any]] = []
        usage: list[Mapping[str, Any]] = []
        if run is not None and run_id is not None:
            artifacts = await self._storage.list_worker_artifacts(run_id, limit=MAX_BATCH_SIZE)
            usage = await self._storage.list_worker_usage(run_id, limit=MAX_BATCH_SIZE)
        return (
            classify_settlement(
                binding=binding,
                reservation=reservation,
                run=run,
                artifacts=list(artifacts),
                usage=list(usage),
                now=now,
            ),
            run,
        )

    async def _apply(
        self,
        findings: list[ReconciliationFinding],
        snapshots: list[
            tuple[
                Mapping[str, Any] | None,
                Mapping[str, Any] | None,
                Mapping[str, Any] | None,
            ]
        ],
    ) -> list[ReconciliationFinding]:
        # Expiry is per-reservation and fenced inside _apply_one, so each
        # finding settles (or fails) independently in batch order.
        settled: list[ReconciliationFinding] = []
        for finding, (binding, reservation, run) in zip(findings, snapshots, strict=True):
            settled.append(await self._apply_one(finding, binding, reservation, run))
        return settled

    async def _apply_one(
        self,
        finding: ReconciliationFinding,
        binding: Mapping[str, Any] | None,
        reservation: Mapping[str, Any] | None,
        run: Mapping[str, Any] | None = None,
    ) -> ReconciliationFinding:
        action = finding.action
        if action is SettlementAction.NONE:
            return finding
        try:
            if action is SettlementAction.APPEND_EVIDENCE:
                if finding.run_id is None or run is None:
                    return _with_detail(finding, "missing run for evidence append")
                result = run.get("result_json")
                if not isinstance(result, Mapping):
                    return _with_detail(finding, "missing declared result for evidence append")
                missing_refs = set(finding.missing_artifact_refs)
                declared = result.get("artifacts")
                if isinstance(declared, list) and missing_refs:
                    for entry in declared:
                        if not isinstance(entry, Mapping):
                            continue
                        ref = str(entry.get("sha256") or "").strip().lower() or str(
                            entry.get("uri") or ""
                        ).strip()
                        if ref not in missing_refs:
                            continue
                        normalized = _normalized_declared_artifact(entry)
                        if normalized is None:
                            return _with_detail(
                                finding,
                                "declared artifact lacks a usable sha256/URI; "
                                "refusing to invent evidence",
                            )
                        await self._storage.create_worker_artifact_idempotent(
                            run_id=finding.run_id,
                            artifact_id=normalized["artifact_id"],
                            kind=normalized["kind"],
                            uri=normalized["uri"],
                            sha256=normalized["sha256"],
                            size_bytes=normalized["size_bytes"],
                            metadata=normalized["metadata"],
                        )
                if finding.usage_expected and not finding.usage_recorded:
                    usage_declared = result.get("usage")
                    if not isinstance(usage_declared, Mapping) or not usage_declared:
                        return _with_detail(
                            finding, "missing declared usage for evidence append"
                        )
                    await self._storage.create_worker_usage_idempotent(
                        run_id=finding.run_id,
                        usage=_declared_usage_row(usage_declared),
                    )
            elif action is SettlementAction.COMMIT_BINDING:
                owner = _owner(binding)
                if finding.run_id is None or owner is None:
                    return _with_detail(finding, "missing binding owner/run for commit")
                await self._storage.commit_binding(finding.run_id, owner=owner)
            elif action is SettlementAction.RELEASE_BINDING:
                owner = _owner(binding)
                if finding.run_id is None or owner is None or binding is None:
                    return _with_detail(finding, "missing binding owner/run for release")
                identity = RunHostBindingIdentity.from_binding(binding)
                await self._storage.release_binding(
                    finding.run_id, owner=owner, identity=identity
                )
            elif action is SettlementAction.RELEASE_RESERVATION:
                owner = _owner(reservation) or _owner(binding)
                if finding.reservation_id is None or owner is None:
                    return _with_detail(finding, "missing reservation owner/id for release")
                await self._storage.release_reservation(
                    finding.reservation_id, owner=owner
                )
            elif action is SettlementAction.EXPIRE_RESERVATION:
                owner = _owner(reservation) or _owner(binding)
                if finding.reservation_id is None or owner is None:
                    return _with_detail(
                        finding, "missing reservation owner/id for expiry"
                    )
                await self._storage.expire_reservation(
                    finding.reservation_id,
                    owner=owner,
                    expected_host_lease_generation=finding.host_lease_generation,
                )
            elif action is SettlementAction.EXPIRE_AND_RELEASE_BINDING:
                owner = _owner(binding)
                reservation_owner = _owner(reservation) or owner
                if (
                    finding.run_id is None
                    or owner is None
                    or reservation_owner is None
                    or binding is None
                    or finding.reservation_id is None
                ):
                    return _with_detail(
                        finding, "missing binding owner/run for expiry+release"
                    )
                expired = await self._storage.expire_reservation(
                    finding.reservation_id,
                    owner=reservation_owner,
                    expected_host_lease_generation=finding.host_lease_generation,
                )
                if str(expired.get("state") or "") != "EXPIRED":
                    return _with_detail(
                        finding, "reservation not expired; release deferred"
                    )
                identity = RunHostBindingIdentity.from_binding(binding)
                await self._storage.release_binding(
                    finding.run_id, owner=owner, identity=identity
                )
        except Exception as exc:  # noqa: BLE001 - one finding must not abort the batch
            return _with_detail(finding, f"apply failed ({_error_code(exc)})")
        return replace(finding, applied=True)


def _owner(row: Mapping[str, Any] | None) -> str | None:
    if row is None:
        return None
    owner = str(row.get("owner") or "").strip()
    return owner or None


def _error_code(exc: BaseException) -> str:
    reason = getattr(exc, "reason_code", None)
    return str(reason) if reason else type(exc).__name__


def _with_detail(finding: ReconciliationFinding, detail: str) -> ReconciliationFinding:
    return replace(finding, applied=False, detail=detail)


class AgentStorageSettlementPort:
    """Real ``SettlementStoragePort`` over ``AgentStorage``.

    Scans and settlements delegate to the binding service and reservation
    ledger, which own the canonical bounded pending-list and fenced
    per-reservation expiry queries.
    """

    def __init__(self, storage: AgentStorage) -> None:
        self._storage = storage
        self._bindings = WorkerRunHostBindingService(storage)
        self._ledger = HostCapacityReservationLedger(storage)

    async def list_pending_bindings(
        self, *, limit: int
    ) -> list[Mapping[str, Any]]:
        return await self._bindings.list_pending_bindings(limit)

    async def list_pending_reservations(
        self, *, limit: int
    ) -> list[Mapping[str, Any]]:
        return await self._ledger.list_pending_reservations(limit)

    async def get_worker_run(self, run_id: UUID) -> Mapping[str, Any] | None:
        return await self._storage.get_worker_run(run_id)

    async def list_worker_artifacts(
        self, run_id: UUID, *, limit: int
    ) -> list[Mapping[str, Any]]:
        return await self._storage.list_worker_artifacts(run_id, limit=limit)

    async def list_worker_usage(
        self, run_id: UUID, *, limit: int
    ) -> list[Mapping[str, Any]]:
        return await self._storage.list_worker_usage(run_id, limit=limit)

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
    ) -> Mapping[str, Any]:
        return await self._storage.create_worker_artifact_idempotent(
            run_id=run_id,
            artifact_id=artifact_id,
            kind=kind,
            uri=uri,
            sha256=sha256,
            size_bytes=size_bytes,
            metadata=metadata,
        )

    async def create_worker_usage_idempotent(
        self, *, run_id: UUID, usage: dict[str, Any]
    ) -> Mapping[str, Any]:
        return await self._storage.create_worker_usage_idempotent(
            run_id=run_id, usage=usage
        )

    async def get_reservation(
        self, reservation_id: UUID
    ) -> Mapping[str, Any] | None:
        projected = await self._ledger.get(reservation_id)
        if projected is None:
            return None
        # public_reservation omits the raw timestamp; the reconciler also
        # accepts its lease_valid flag, which the projection carries.
        return projected

    async def commit_binding(
        self, run_id: UUID, *, owner: str
    ) -> Mapping[str, Any]:
        return await self._bindings.commit(run_id, owner=owner)

    async def release_binding(
        self,
        run_id: UUID,
        *,
        owner: str,
        identity: RunHostBindingIdentity,
    ) -> Mapping[str, Any]:
        return await self._bindings.release(
            run_id, owner=owner, expected_identity=identity
        )

    async def release_reservation(
        self, reservation_id: UUID, *, owner: str
    ) -> Mapping[str, Any]:
        return await self._ledger.release(reservation_id, owner=owner)

    async def expire_reservation(
        self,
        reservation_id: UUID,
        *,
        owner: str,
        expected_host_lease_generation: int | None = None,
    ) -> Mapping[str, Any]:
        return await self._ledger.expire_reservation(
            reservation_id,
            owner=owner,
            expected_host_lease_generation=expected_host_lease_generation,
        )


__all__ = [
    "DEFAULT_BATCH_SIZE",
    "MAX_BATCH_SIZE",
    "SETTLEMENT_RECONCILER_SCHEMA",
    "AgentStorageSettlementPort",
    "ReconciliationFinding",
    "SettlementAction",
    "SettlementClassification",
    "SettlementReconciliationReport",
    "SettlementReconciler",
    "SettlementStoragePort",
    "classify_settlement",
]
