"""Adapter SDK for the universal worker contract.

Adapters translate a runtime into contract events. They do not write flow or
worker-run state; callers consume the event stream and let the controller make
authoritative transitions.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import warnings
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from pydantic import Field as PydanticField
from pydantic import model_validator

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from uuid import UUID

from .models import (
    ADAPTER_API_VERSION,
    CONTRACT_VERSION,
    EventType,
    ProtocolVersion,
    WorkerAuditEvent,
    WorkerCancellation,
    WorkerCancellationReceipt,
    WorkerCapabilities,
    WorkerError,
    WorkerEvent,
    WorkerHealth,
    WorkerPause,
    WorkerReadiness,
    WorkerResult,
    WorkerResume,
    WorkerRunAccepted,
    WorkerRunRequest,
    WorkerRuntimeStatus,
    WorkerToolRequest,
    WorkerToolResponse,
)


class WorkerStartCancelled(RuntimeError):
    """Raised when a pending cancellation prevents adapter acceptance."""


class WorkerToolResponseTimeout(TimeoutError):
    """Raised when a governed tool request receives no controller response."""


class WorkerToolResponseCancelled(RuntimeError):
    """Raised when cancellation interrupts a worker waiting for tool mediation."""


logger = logging.getLogger(__name__)

@dataclass(frozen=True, slots=True)
class SecretLeaseRef:
    """Opaque reference to a governed secret lease.

    Carries no secret value: ``lease_id`` identifies the lease held by the
    control plane, ``purpose`` names what the value may be used for, and
    ``expires_at`` bounds its validity.  The raw value is resolved only
    inside the adapter execution boundary via
    :meth:`AdapterContext.resolve_secret`.
    """

    lease_id: str
    purpose: str
    expires_at: datetime | None = None

    def __post_init__(self) -> None:
        lease_id = self.lease_id.strip()
        purpose = self.purpose.strip()
        if not lease_id or any(char.isspace() for char in lease_id):
            raise ValueError("secret lease_id must be a non-blank opaque reference without whitespace")
        if not purpose:
            raise ValueError("secret lease purpose must not be blank")
        if self.expires_at is not None and self.expires_at.tzinfo is None:
            raise ValueError("secret lease expires_at must be timezone-aware")
        object.__setattr__(self, "lease_id", lease_id)
        object.__setattr__(self, "purpose", purpose)

    def is_expired(self, *, now: datetime | None = None) -> bool:
        if self.expires_at is None:
            return False
        return self.expires_at <= (now or datetime.now(UTC))


class CancelReceipt(WorkerCancellationReceipt):
    """Typed acknowledgement returned by ``WorkerAdapter.cancel``.

    ``acknowledged`` (alias of the legacy ``accepted``) means the adapter
    received the request; it does not by itself prove the runtime stopped.
    ``terminal``/``terminal_state``/``terminal_reason`` carry that proof
    when the runtime is known to have reached a terminal state.  Unknown
    and already-terminal runs return an acknowledged receipt describing
    the terminal state instead of raising.
    """

    adapter_id: str = ""
    requested_at: datetime = PydanticField(default_factory=lambda: datetime.now(UTC))
    idempotency_key: str = ""
    terminal_state: str | None = None
    terminal_reason: str | None = None

    @property
    def acknowledged(self) -> bool:
        return self.accepted

    @model_validator(mode="after")
    def _fill_terminal_fields(self) -> "CancelReceipt":
        if self.terminal:
            if not self.terminal_state:
                self.terminal_state = self.runtime_status
            else:
                self.terminal_state = self.terminal_state.strip().upper() or None
            if not self.terminal_reason:
                reason = self.details.get("reason") if isinstance(self.details, dict) else None
                self.terminal_reason = str(reason) if reason else None
        return self


def cancel_idempotency_key(run_id: "UUID") -> str:
    """Stable per-run cancellation key shared by adapter and controller."""

    return f"worker-cancel:{run_id}"


def normalize_cancel_receipt(
    raw: Any,
    *,
    adapter_id: str = "",
    requested_at: datetime | None = None,
    idempotency_key: str = "",
) -> CancelReceipt | None:
    """Upgrade any adapter cancel result to :class:`CancelReceipt`.

    ``None`` (pre-receipt adapters) passes through so the controller can
    keep its historical acknowledgement-only settlement path.
    """

    if raw is None:
        return None
    if isinstance(raw, CancelReceipt):
        receipt = raw
    elif isinstance(raw, WorkerCancellationReceipt):
        receipt = CancelReceipt(
            run_id=raw.run_id,
            accepted=raw.accepted,
            terminal=raw.terminal,
            runtime_status=raw.runtime_status,
            details=dict(raw.details),
            acknowledged_at=raw.acknowledged_at,
            terminal_state=raw.runtime_status if raw.terminal else None,
        )
    elif isinstance(raw, dict):
        receipt = CancelReceipt.model_validate(raw)
    else:
        raise TypeError(f"unsupported cancellation receipt type: {type(raw).__name__}")
    if adapter_id and not receipt.adapter_id:
        receipt.adapter_id = adapter_id
    if requested_at is not None:
        receipt.requested_at = requested_at
    if idempotency_key and not receipt.idempotency_key:
        receipt.idempotency_key = idempotency_key
    return receipt


@dataclass(slots=True)
class AdapterContext:
    """Dependencies an adapter may use after AIAT has authorized a run.

    Secret material crosses this boundary only as opaque
    :class:`SecretLeaseRef` values in ``secret_leases`` (plus legacy
    ``secret_refs`` names); raw values are resolved at the governed
    execution boundary through :meth:`resolve_secret` and are never
    copied into a child process environment by this contract.

    .. deprecated::
        ``secrets`` is retained only as a compatibility accessor for
        in-repo adapters/tests that still bootstrap runtime-specific
        credentials from a raw mapping.  It is hidden from the dataclass
        representation; new integrations must use ``secret_leases``.
    """

    tool_dispatcher: Callable[[Any], Awaitable[Any]] | None = None
    artifact_registrar: Callable[..., Awaitable[Any]] | None = None
    audit_sink: Callable[[WorkerAuditEvent], Awaitable[None]] | None = None
    workspace_path: str | None = None
    secrets: dict[str, str] = field(default_factory=dict, repr=False)
    secret_refs: dict[str, str] = field(default_factory=dict)
    secret_leases: tuple[SecretLeaseRef, ...] = ()
    secret_resolver: Callable[[SecretLeaseRef], Awaitable[str] | str] | None = field(default=None, repr=False)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.secret_leases, tuple):
            self.secret_leases = tuple(self.secret_leases)
        if self.secrets:
            warnings.warn(
                "AdapterContext.secrets is deprecated; pass SecretLeaseRef values via secret_leases instead",
                DeprecationWarning,
                stacklevel=2,
            )

    def secret_lease(self, lease_id_or_purpose: str) -> SecretLeaseRef | None:
        """Return the non-expired lease matching a lease ID or purpose."""

        for lease in self.secret_leases:
            if lease.lease_id == lease_id_or_purpose or lease.purpose == lease_id_or_purpose:
                return lease
        return None

    async def resolve_secret(self, lease_id_or_purpose: str | SecretLeaseRef) -> str:
        """Resolve a lease value inside the adapter execution boundary.

        Adapters call this only while executing authorized work; the
        generic context carried to constructors, events, and diagnostics
        holds refs only.
        """

        lease = (
            lease_id_or_purpose
            if isinstance(lease_id_or_purpose, SecretLeaseRef)
            else self.secret_lease(lease_id_or_purpose)
        )
        if lease is None:
            raise KeyError(f"no secret lease for {lease_id_or_purpose!r}")
        if lease.is_expired():
            raise ValueError(f"secret lease {lease.lease_id!r} has expired")
        if self.secret_resolver is None:
            raise RuntimeError("AdapterContext has no secret resolver configured")
        value = self.secret_resolver(lease)
        if inspect.isawaitable(value):
            value = await value
        return str(value)


@runtime_checkable
class WorkerAdapter(Protocol):
    """Runtime-neutral adapter surface consumed by WorkerRunController."""

    adapter_api_version: str
    runtime_type: str
    capabilities: WorkerCapabilities

    async def health(self) -> WorkerHealth: ...

    async def readiness(self, request: WorkerRunRequest | None = None) -> WorkerReadiness: ...

    async def start(self, request: WorkerRunRequest) -> WorkerRunAccepted: ...

    def events(self, run_id: UUID) -> AsyncIterator[WorkerEvent]: ...

    async def cancel(self, request: WorkerCancellation) -> CancelReceipt: ...

    async def reconcile(
        self,
        run_id: UUID,
        *,
        runtime_run_id: str | None = None,
    ) -> WorkerRuntimeStatus: ...

    async def pause(self, request: WorkerPause) -> None: ...

    async def resume(self, request: WorkerResume) -> None: ...

    async def deliver_tool_response(self, response: WorkerToolResponse) -> None: ...

    async def request_tool(
        self,
        request: WorkerToolRequest,
        *,
        timeout_seconds: float = 30.0,
    ) -> WorkerToolResponse: ...

    async def close(self) -> None: ...


class BaseWorkerAdapter:
    """Common idempotency, event ordering, and health behavior."""

    adapter_api_version = ADAPTER_API_VERSION
    runtime_type = "unknown"

    def __init__(
        self,
        *,
        worker_id: str,
        capabilities: WorkerCapabilities | None = None,
        context: AdapterContext | None = None,
        runtime_version: str | None = None,
    ) -> None:
        self.worker_id = worker_id
        self.capabilities = capabilities or WorkerCapabilities()
        self.context = context or AdapterContext()
        self.runtime_version = runtime_version
        self._queues: dict[UUID, asyncio.Queue[WorkerEvent | None]] = defaultdict(asyncio.Queue)
        self._sequence: dict[UUID, int] = defaultdict(int)
        self._accepted_by_key: dict[str, WorkerRunAccepted] = {}
        self._active_tasks: dict[UUID, asyncio.Task[Any]] = {}
        self._cancel_requested: set[UUID] = set()
        self._stream_closed: set[UUID] = set()
        self._terminal_status: dict[UUID, str] = {}
        self._execution_claim_fence_by_run: dict[UUID, dict[str, Any]] = {}
        self._runtime_run_id_by_run: dict[UUID, str] = {}
        self._tool_response_waiters: dict[tuple[UUID, UUID], asyncio.Future[WorkerToolResponse]] = {}
        self._tool_request_names: dict[tuple[UUID, UUID], str] = {}
        self._closed = False

    @staticmethod
    def _normalized_claim_fence(fence: dict[str, Any] | None) -> tuple[str | None, int]:
        value = fence or {}
        owner = value.get("claim_owner")
        try:
            attempt_count = int(value.get("attempt_count") or 0)
        except (TypeError, ValueError):
            attempt_count = -1
        return (str(owner) if owner is not None else None, attempt_count)

    def _cancellation_matches_active_attempt(self, request: WorkerCancellation) -> bool:
        """Reject stale cancellation before any adapter-specific side effect."""

        active_fence = self._execution_claim_fence_by_run.get(request.run_id)
        if active_fence is not None and self._normalized_claim_fence(active_fence) != self._normalized_claim_fence(
            request.execution_claim_fence
        ):
            return False
        active_runtime_id = self._runtime_run_id_by_run.get(request.run_id)
        if active_runtime_id is None:
            return True
        if request.runtime_run_id is not None:
            return request.runtime_run_id == active_runtime_id
        # A live adapter with the matching private attempt fence owns the
        # runtime reference and may cancel that attempt without exposing the
        # runtime ID to its caller. Rehydrated adapters have no active fence,
        # so their controller must supply the exact durable runtime ID.
        return active_fence is not None

    def _protocol(self) -> ProtocolVersion:
        return ProtocolVersion(
            contract_version=CONTRACT_VERSION,
            adapter_api_version=self.adapter_api_version,
            runtime_api_version=self.runtime_version,
        )

    async def health(self) -> WorkerHealth:
        return WorkerHealth(
            worker_id=self.worker_id,
            healthy=not self._closed,
            status="closed" if self._closed else "healthy",
            runtime_version=self.runtime_version,
            adapter_version=self.adapter_api_version,
        )

    async def readiness(self, request: WorkerRunRequest | None = None) -> WorkerReadiness:
        blockers: list[str] = []
        if self._closed:
            blockers.append("adapter is closed")
        if request is not None:
            offered = self.capabilities.capability_names
            required = {item.name for item in request.capability_requirements if item.required}
            missing = sorted(required - set(offered))
            blockers.extend(f"missing capability: {name}" for name in missing)
        return WorkerReadiness(
            worker_id=self.worker_id,
            ready=not blockers,
            checks={"adapter_open": not self._closed},
            blockers=blockers,
        )

    async def start(self, request: WorkerRunRequest) -> WorkerRunAccepted:
        if self._closed:
            raise RuntimeError("adapter is closed")
        if request.run_id in self._cancel_requested or self._terminal_status.get(request.run_id) == "CANCELLED":
            raise WorkerStartCancelled("worker run was cancelled before adapter acceptance")
        existing = self._accepted_by_key.get(request.idempotency_key)
        if existing is not None:
            accepted_fence = self._execution_claim_fence_by_run.get(request.run_id)
            if (
                accepted_fence is not None
                and self._normalized_claim_fence(accepted_fence)
                != self._normalized_claim_fence(request.execution_claim_fence)
            ):
                raise RuntimeError("idempotent WorkerRun acceptance belongs to a different claim attempt")
            return existing
        active_task = self._active_tasks.get(request.run_id)
        active_fence = self._execution_claim_fence_by_run.get(request.run_id)
        if (
            active_task is not None
            and not active_task.done()
            and active_fence is not None
            and self._normalized_claim_fence(active_fence)
            != self._normalized_claim_fence(request.execution_claim_fence)
        ):
            raise RuntimeError("previous WorkerRun attempt is still active")
        readiness = await self.readiness(request)
        if not readiness.ready:
            raise RuntimeError("; ".join(readiness.blockers))
        if request.run_id in self._cancel_requested or self._terminal_status.get(request.run_id) == "CANCELLED":
            raise WorkerStartCancelled("worker run was cancelled during adapter readiness")
        accepted = WorkerRunAccepted(
            protocol=self._protocol(),
            run_id=request.run_id,
            idempotency_key=request.idempotency_key,
            worker_id=request.worker_id,
            runtime_run_id=self._acceptance_runtime_run_id(request),
            negotiated_capabilities=self.capabilities,
            metadata=self._acceptance_metadata(request),
        )
        self._execution_claim_fence_by_run[request.run_id] = request.execution_claim_fence
        if accepted.runtime_run_id:
            self._runtime_run_id_by_run[request.run_id] = str(accepted.runtime_run_id)
        self._accepted_by_key[request.idempotency_key] = accepted
        await self._emit(WorkerEvent(
            protocol=self._protocol(),
            run_id=request.run_id,
            worker_id=self.worker_id,
            event_type=EventType.ACCEPTED,
            idempotency_key=request.idempotency_key,
        ))
        # Cancellation can arrive while the acceptance event is being
        # persisted. Do not create a runtime task after observing it.
        if request.run_id in self._cancel_requested:
            await self._emit_cancelled(request.run_id, "worker run was cancelled before runtime startup")
            return accepted
        task = asyncio.create_task(self._run_and_emit(request), name=f"worker-run-{request.run_id}")
        self._active_tasks[request.run_id] = task
        return accepted

    def _acceptance_runtime_run_id(self, request: WorkerRunRequest) -> str | None:
        """Return the runtime-owned identifier that is safe to expose at accept."""

        return None

    def _acceptance_metadata(self, request: WorkerRunRequest) -> dict[str, Any]:
        """Return immutable adapter metadata attached to the accept event."""

        return {}

    async def _run_and_emit(self, request: WorkerRunRequest) -> None:
        try:
            if request.run_id in self._cancel_requested:
                result = WorkerResult(
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    success=False,
                    error=WorkerError(
                        code="CANCELLED",
                        message="worker run was cancelled before runtime startup",
                        retryable=False,
                        terminal=True,
                        category="cancellation",
                    ),
                )
            else:
                result = await self._execute(request)
            if not isinstance(result, WorkerResult):
                result = self._coerce_result(request, result)
            if not result.success and result.error is not None and result.error.code == "CANCELLED":
                self._terminal_status[request.run_id] = "CANCELLED"
                await self._emit(WorkerEvent(
                    protocol=self._protocol(),
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    event_type=EventType.CANCELLED,
                    error=result.error,
                ))
                return
            self._terminal_status[request.run_id] = "SUCCEEDED" if result.success else "FAILED"
            await self._emit(WorkerEvent(
                protocol=self._protocol(),
                run_id=request.run_id,
                worker_id=self.worker_id,
                event_type=EventType.RESULT if result.success else EventType.ERROR,
                result=result if result.success else None,
                error=result.error if not result.success else None,
                usage=result.usage,
            ))
        except WorkerToolResponseTimeout as exc:
            self._terminal_status[request.run_id] = "FAILED"
            error = WorkerError(
                code="TOOL_RESPONSE_TIMEOUT",
                message=str(exc),
                retryable=True,
                category="tool_mediation",
                cause_type=type(exc).__name__,
            )
            await self._emit(WorkerEvent(
                protocol=self._protocol(),
                run_id=request.run_id,
                worker_id=self.worker_id,
                event_type=EventType.ERROR,
                error=error,
            ))
        except WorkerToolResponseCancelled as exc:
            self._terminal_status[request.run_id] = "CANCELLED"
            error = WorkerError(
                code="CANCELLED",
                message=str(exc),
                retryable=False,
                terminal=True,
                category="cancellation",
            )
            await self._emit(WorkerEvent(
                protocol=self._protocol(),
                run_id=request.run_id,
                worker_id=self.worker_id,
                event_type=EventType.CANCELLED,
                error=error,
            ))
        except asyncio.CancelledError:
            self._terminal_status[request.run_id] = "CANCELLED"
            error = WorkerError(
                code="CANCELLED",
                message="adapter task was forcefully cancelled",
                retryable=True,
                terminal=True,
                category="cancellation",
            )
            await self._emit(WorkerEvent(
                protocol=self._protocol(),
                run_id=request.run_id,
                worker_id=self.worker_id,
                event_type=EventType.CANCELLED,
                error=error,
            ))
        except Exception as exc:  # adapters must normalize runtime failures
            self._terminal_status[request.run_id] = "FAILED"
            logger.exception("Worker adapter execution failed for %s", self.worker_id)
            error = WorkerError(
                code="RUNTIME_ERROR",
                message=str(exc),
                retryable=True,
                category="runtime",
                cause_type=type(exc).__name__,
            )
            await self._emit(WorkerEvent(
                protocol=self._protocol(),
                run_id=request.run_id,
                worker_id=self.worker_id,
                event_type=EventType.ERROR,
                error=error,
            ))
        finally:
            self._active_tasks.pop(request.run_id, None)
            await self._close_queue(request.run_id)

    async def _execute(self, request: WorkerRunRequest) -> WorkerResult | Any:
        raise NotImplementedError

    async def _emit_cancelled(self, run_id: UUID, message: str) -> None:
        """Record a terminal runtime cancellation without starting work."""
        self._terminal_status[run_id] = "CANCELLED"
        await self._emit(WorkerEvent(
            protocol=self._protocol(),
            run_id=run_id,
            worker_id=self.worker_id,
            event_type=EventType.CANCELLED,
            error=WorkerError(
                code="CANCELLED",
                message=message,
                retryable=False,
                terminal=True,
                category="cancellation",
            ),
        ))
        await self._close_queue(run_id)

    def _coerce_result(self, request: WorkerRunRequest, result: Any) -> WorkerResult:
        if isinstance(result, dict) and "success" in result:
            return WorkerResult.model_validate({"run_id": request.run_id, "worker_id": self.worker_id, **result})
        return WorkerResult(
            run_id=request.run_id,
            worker_id=self.worker_id,
            success=True,
            output=result,
        )

    async def _emit(self, event: WorkerEvent) -> None:
        sequence = self._sequence[event.run_id]
        self._sequence[event.run_id] = sequence + 1
        event.sequence = sequence
        await self._queues[event.run_id].put(event)

    async def _close_queue(self, run_id: UUID) -> None:
        self._stream_closed.add(run_id)
        await self._queues[run_id].put(None)

    async def emit_progress(self, run_id: UUID, message: str, *, percent: float | None = None, phase: str | None = None) -> None:
        await self._emit(WorkerEvent(
            protocol=self._protocol(),
            run_id=run_id,
            worker_id=self.worker_id,
            event_type=EventType.PROGRESS,
            progress={"message": message, "percent": percent, "phase": phase},
        ))

    async def emit_audit(self, run_id: UUID, action: str, *, actor: str = "adapter", details: dict[str, Any] | None = None) -> None:
        audit = WorkerAuditEvent(run_id=run_id, worker_id=self.worker_id, action=action, actor=actor, details=details or {})
        await self._emit(WorkerEvent(
            protocol=self._protocol(),
            run_id=run_id,
            worker_id=self.worker_id,
            event_type=EventType.AUDIT,
            audit=audit,
        ))
        if self.context.audit_sink is not None:
            await self.context.audit_sink(audit)

    async def events(self, run_id: UUID) -> AsyncIterator[WorkerEvent]:
        queue = self._queues[run_id]
        while True:
            event = await queue.get()
            if event is None:
                # A controller may be finishing an AIAT-mediated tool
                # response while the runtime task exits. Drain any response
                # queued in that hand-off before declaring the stream closed.
                await asyncio.sleep(0)
                if queue.empty():
                    break
                continue
            yield event
            if run_id in self._stream_closed and queue.empty():
                break

    def _cancel_receipt(
        self,
        request: WorkerCancellation,
        *,
        accepted: bool,
        terminal: bool,
        runtime_status: str,
        reason: str,
        details: dict[str, Any] | None = None,
    ) -> CancelReceipt:
        return CancelReceipt(
            run_id=request.run_id,
            accepted=accepted,
            terminal=terminal,
            runtime_status=runtime_status,
            details={"reason": reason, **(details or {})},
            adapter_id=self.worker_id,
            requested_at=request.requested_at,
            idempotency_key=cancel_idempotency_key(request.run_id),
            terminal_state=runtime_status if terminal else None,
            terminal_reason=reason,
        )

    async def cancel(self, request: WorkerCancellation) -> CancelReceipt:
        if not self._cancellation_matches_active_attempt(request):
            return self._cancel_receipt(
                request,
                accepted=False,
                terminal=False,
                runtime_status="RUNNING",
                reason="stale attempt cancellation ignored",
            )
        terminal_status = self._terminal_status.get(request.run_id)
        if terminal_status is not None:
            return self._cancel_receipt(
                request,
                accepted=True,
                terminal=True,
                runtime_status=terminal_status,
                reason="runtime already terminal",
            )
        self._cancel_requested.add(request.run_id)
        self._wake_tool_response_waiters(request.run_id)
        task = self._active_tasks.get(request.run_id)
        if task is None:
            return self._cancel_receipt(
                request,
                accepted=True,
                terminal=False,
                runtime_status="UNKNOWN",
                reason="runtime task is not present in this adapter process",
            )
        if request.force and task is not None:
            # Give a freshly-created task one scheduling turn before forcing
            # cancellation.  Without this yield asyncio may cancel the task
            # before ``_run_and_emit`` starts, which skips its cancellation
            # handler/finally block and leaves the event stream open.
            await asyncio.sleep(0)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            self._active_tasks.pop(request.run_id, None)
            if request.run_id not in self._terminal_status:
                # A task cancelled before its coroutine ever entered still
                # needs a terminal contract event for the controller and
                # stream consumer.  This is a subordinate runtime event; the
                # controller remains responsible for canonical state.
                self._terminal_status[request.run_id] = "CANCELLED"
                await self._emit(WorkerEvent(
                    protocol=self._protocol(),
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    event_type=EventType.CANCELLED,
                    error=WorkerError(
                        code="CANCELLED",
                        message="adapter task was forcefully cancelled before it started",
                        retryable=True,
                        terminal=True,
                        category="cancellation",
                    ),
                ))
                await self._close_queue(request.run_id)
            terminal_status = self._terminal_status.get(request.run_id, "CANCELLED")
            return self._cancel_receipt(
                request,
                accepted=True,
                terminal=True,
                runtime_status=terminal_status,
                reason="runtime terminated after force cancellation",
                details={"force": True},
            )
        else:
            await self._emit(WorkerEvent(
                protocol=self._protocol(),
                run_id=request.run_id,
                worker_id=self.worker_id,
                event_type=EventType.CANCEL_REQUESTED,
                error=WorkerError(code="CANCEL_REQUESTED", message=request.reason, category="cancellation"),
            ))
        return self._cancel_receipt(
            request,
            accepted=True,
            terminal=False,
            runtime_status="CANCELLATION_REQUESTED",
            reason="cancellation requested; runtime has not reported a terminal state",
            details={"force": request.force},
        )

    async def reconcile(
        self,
        run_id: UUID,
        *,
        runtime_run_id: str | None = None,
    ) -> WorkerRuntimeStatus:
        """Report local runtime knowledge without changing AIAT state.

        The base adapter intentionally cannot recover work from a fresh
        process: its acceptance/task maps are process-local.  Returning
        ``UNKNOWN`` in that case makes the limitation explicit and gives
        external adapters a stable hook for a durable runtime lookup.
        """

        terminal_status = self._terminal_status.get(run_id)
        if terminal_status is not None:
            return WorkerRuntimeStatus(
                run_id=run_id,
                status=terminal_status,
                terminal=True,
                runtime_run_id=runtime_run_id,
            )
        task = self._active_tasks.get(run_id)
        if task is not None and not task.done():
            status = "CANCELLATION_REQUESTED" if run_id in self._cancel_requested else "RUNNING"
            accepted = next(
                (item for item in self._accepted_by_key.values() if item.run_id == run_id),
                None,
            )
            return WorkerRuntimeStatus(
                run_id=run_id,
                status=status,
                runtime_run_id=runtime_run_id or (accepted.runtime_run_id if accepted else None),
            )
        if run_id in self._stream_closed:
            return WorkerRuntimeStatus(
                run_id=run_id,
                status="UNKNOWN",
                terminal=False,
                runtime_run_id=runtime_run_id,
                details={"reason": "stream closed without retained terminal status"},
            )
        accepted = next(
            (item for item in self._accepted_by_key.values() if item.run_id == run_id),
            None,
        )
        if accepted is not None:
            return WorkerRuntimeStatus(
                run_id=run_id,
                status="ACCEPTED",
                runtime_run_id=runtime_run_id or accepted.runtime_run_id,
            )
        return WorkerRuntimeStatus(
            run_id=run_id,
            status="UNKNOWN",
            runtime_run_id=runtime_run_id,
            details={"reason": "run is not known to this adapter process"},
        )

    async def pause(self, request: WorkerPause) -> None:
        await self._emit(WorkerEvent(
            protocol=self._protocol(),
            run_id=request.run_id,
            worker_id=self.worker_id,
            event_type=EventType.PAUSED,
            extensions={"reason": request.reason, "requested_by": request.requested_by},
        ))

    async def resume(self, request: WorkerResume) -> None:
        await self._emit(WorkerEvent(
            protocol=self._protocol(),
            run_id=request.run_id,
            worker_id=self.worker_id,
            event_type=EventType.RESUMED,
            extensions={"checkpoint_id": str(request.checkpoint_id) if request.checkpoint_id else None},
        ))

    async def deliver_tool_response(self, response: WorkerToolResponse) -> None:
        """Persist a mediated tool response into the normalized event stream.

        Runtime-specific adapters can override this hook to resume a blocked
        native/MCP session.  The base implementation deliberately exposes the
        response only as a contract event rather than granting direct tool
        access to a worker.
        """
        await self._emit(WorkerEvent(
            protocol=self._protocol(),
            run_id=response.run_id,
            worker_id=self.worker_id,
            event_type=EventType.TOOL_RESPONSE,
            tool_response=response,
        ))
        key = (response.run_id, response.request_id)
        waiter = self._tool_response_waiters.get(key)
        expected_tool = self._tool_request_names.get(key)
        if waiter is not None and not waiter.done() and expected_tool == response.tool_name:
            waiter.set_result(response)

    async def request_tool(
        self,
        request: WorkerToolRequest,
        *,
        timeout_seconds: float = 30.0,
    ) -> WorkerToolResponse:
        """Emit a governed request and await the controller's durable response.

        The controller remains responsible for grant checks, durable effect
        records, approvals, and Tool Service dispatch. This method only
        correlates the response with the active native worker task.
        """

        if self._closed:
            raise RuntimeError("adapter is closed")
        if isinstance(timeout_seconds, bool) or not 0 < float(timeout_seconds) <= 120:
            raise ValueError("tool response timeout must be greater than zero and at most 120 seconds")
        run_id = request.run_id
        if run_id in self._cancel_requested:
            raise WorkerToolResponseCancelled("worker run was cancelled before tool mediation")
        active_task = self._active_tasks.get(run_id)
        if active_task is None or active_task is not asyncio.current_task():
            raise RuntimeError("tool requests may only be emitted by the active worker task")
        key = (run_id, request.request_id)
        if key in self._tool_response_waiters:
            raise RuntimeError("tool request ID is already waiting for a response")

        future = asyncio.get_running_loop().create_future()
        self._tool_response_waiters[key] = future
        self._tool_request_names[key] = request.tool_name
        try:
            await self._emit(WorkerEvent(
                protocol=self._protocol(),
                run_id=run_id,
                worker_id=self.worker_id,
                event_type=EventType.TOOL_REQUEST,
                tool_request=request,
            ))
            try:
                return await asyncio.wait_for(future, timeout=float(timeout_seconds))
            except TimeoutError as exc:
                raise WorkerToolResponseTimeout(
                    "AIAT did not return a mediated tool response before timeout"
                ) from exc
        finally:
            self._tool_response_waiters.pop(key, None)
            self._tool_request_names.pop(key, None)
            if not future.done():
                future.cancel()

    def _wake_tool_response_waiters(self, run_id: UUID) -> None:
        for (waiting_run_id, _request_id), waiter in list(self._tool_response_waiters.items()):
            if waiting_run_id == run_id and not waiter.done():
                waiter.set_exception(
                    WorkerToolResponseCancelled("worker run was cancelled while awaiting tool mediation")
                )

    async def close(self) -> None:
        self._closed = True
        tasks = list(self._active_tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


class NativeWorkerAdapter(BaseWorkerAdapter):
    """Adapter for an AIAT-owned callable worker.

    The callable may return a result, a JSON-compatible value, or an async
    iterator of contract events followed by a result. Tool dispatch remains an
    injected AIAT service and is never supplied as raw runtime credentials.
    """

    runtime_type = "native"

    def __init__(
        self,
        worker: Callable[[WorkerRunRequest, NativeWorkerAdapter], Awaitable[Any] | Any],
        *,
        worker_id: str,
        capabilities: WorkerCapabilities | None = None,
        context: AdapterContext | None = None,
        runtime_version: str | None = None,
    ) -> None:
        super().__init__(
            worker_id=worker_id,
            capabilities=capabilities or WorkerCapabilities(
                checkpoint_mode="wrapper",
                cancellation_mode="cooperative",
                streaming_mode="event_stream",
                tool_mode="aiat_mediated",
                model_mode="aiat_gateway",
            ),
            context=context,
            runtime_version=runtime_version,
        )
        self._worker = worker

    async def _execute(self, request: WorkerRunRequest) -> Any:
        result = self._worker(request, self)
        if inspect.isawaitable(result):
            result = await result
        if hasattr(result, "__aiter__"):
            final: Any = None
            async for item in result:
                if isinstance(item, WorkerEvent):
                    await self._emit(item)
                    if item.result is not None:
                        final = item.result
                else:
                    final = item
            return final
        return result
