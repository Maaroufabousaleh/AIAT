"""Certified runtime adapters for external worker transports.

The adapters in this module only translate transport behavior into universal
worker events. They never update worker, flow, project, or approval state.
Runtime configuration is treated as untrusted input and commands are executed
without a shell.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import inspect
import json
import logging
import math
import os
import re
import shutil
import time
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import httpx

from mas_core.sandbox_policy import (
    canonical_sandbox_class,
    required_runtime_for_sandbox,
    runtime_implements_sandbox,
)
from mas_core.worker_contract import (
    AdapterContext,
    BaseWorkerAdapter,
    CancellationMode,
    CancelReceipt,
    CheckpointMode,
    EventType,
    MemoryMode,
    ModelMode,
    NativeWorkerAdapter,
    SecretLeaseRef,
    StreamingMode,
    ToolMode,
    WorkerCancellation,
    WorkerCapabilities,
    WorkerError,
    WorkerEvent,
    WorkerHealth,
    WorkerReadiness,
    WorkerResult,
    WorkerRunRequest,
    WorkerRuntimeStatus,
    WorkerStartCancelled,
    WorkerToolRequest,
    WorkerToolResponse,
    WorkerUsage,
    cancel_idempotency_key,
    issue_opencode_tool_grant,
)
from mas_core.worker_registry.firecracker import FirecrackerLaunchSpec

logger = logging.getLogger(__name__)

_OPENHANDS_CANONICAL_REPORT_DIR = Path("docs/provenance/openhands-candidate")


def _resolve_openhands_interface_report(report_ref: str | Path) -> Path:
    """Resolve a committed OpenHands report in source or the API image.

    Source manifests use ``mas/docs/...`` while the orchestrator image copies
    the canonical candidate evidence under ``/app/docs/...``. Both forms are
    accepted only inside that exact provenance directory; arbitrary paths and
    inline approval claims remain invalid.
    """

    raw = Path(str(report_ref))
    if any(part == ".." for part in raw.parts):
        raise ValueError("OpenHands interface verification ref must not contain parent traversal")
    roots: list[Path] = []
    configured_root = os.getenv("AIAT_REPOSITORY_ROOT", "").strip()
    if configured_root:
        roots.append(Path(configured_root))
    roots.extend((Path(__file__).resolve().parents[5], Path("/app")))
    seen: set[Path] = set()
    for root in roots:
        root = root.resolve()
        if root in seen:
            continue
        seen.add(root)
        relative_options = [raw]
        if not raw.is_absolute() and raw.parts[:2] == ("mas", "docs"):
            relative_options.append(Path(*raw.parts[1:]))
        for relative in relative_options:
            candidate = relative if relative.is_absolute() else root / relative
            try:
                resolved = candidate.resolve()
            except (OSError, ValueError):
                continue
            if resolved.name != "interface-verification.json" or not resolved.is_file():
                continue
            for canonical_root in (
                (root / "mas/docs/provenance/openhands-candidate").resolve(),
                (root / _OPENHANDS_CANONICAL_REPORT_DIR).resolve(),
            ):
                try:
                    resolved.relative_to(canonical_root)
                except ValueError:
                    continue
                return resolved
    raise ValueError(
        "OpenHands interface verification must use the canonical candidate provenance directory"
    )

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from uuid import UUID


def _sanitize_openapi_value(value: Any, key: str = "") -> Any:
    if re.search(r"(?:password|secret|token|authorization|cookie|api[_-]?key|private[_-]?key)", key, re.I):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): _sanitize_openapi_value(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_openapi_value(item, key) for item in value]
    return value


def _external_capabilities(
    *,
    checkpoint_mode: CheckpointMode = CheckpointMode.UNSUPPORTED,
    cancellation_mode: CancellationMode = CancellationMode.COOPERATIVE,
    streaming_mode: StreamingMode = StreamingMode.EVENT_STREAM,
    memory_mode: MemoryMode = MemoryMode.AIAT,
    workspace_mode: str = "isolated",
    model_mode: ModelMode = ModelMode.AIAT_GATEWAY,
    capability_names: list[str] | None = None,
) -> WorkerCapabilities:
    return WorkerCapabilities(
        checkpoint_mode=checkpoint_mode,
        cancellation_mode=cancellation_mode,
        streaming_mode=streaming_mode,
        tool_mode=ToolMode.AIAT_MEDIATED,
        memory_mode=memory_mode,
        workspace_mode=workspace_mode,
        model_mode=model_mode,
        capability_names=capability_names or [],
    )


_PROCESS_SECRET_KEY_RE = re.compile(
    r"(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credential|authorization|cookie)",
    re.IGNORECASE,
)
_REDACTED_PROCESS_VALUE = "[REDACTED]"
_PROCESS_TOOL_PROTOCOL_MAX_MESSAGE_BYTES = 1_048_576


def _copy_explicit_process_environment(
    environment: Mapping[str, str] | None,
) -> dict[str, str]:
    """Validate and copy the explicit environment allowed for a child.

    ``None`` means an intentionally empty environment.  In particular, it
    does not mean ``os.environ``.  A process worker must receive every
    required value through its worker configuration or sandbox launcher so
    that service credentials cannot cross the adapter boundary implicitly.
    """

    if environment is None:
        return {}
    if not isinstance(environment, Mapping):
        raise TypeError("process environment must be a string mapping")
    for key, value in environment.items():
        if (
            not isinstance(key, str)
            or not key
            or "=" in key
            or "\x00" in key
            or not isinstance(value, str)
            or "\x00" in value
        ):
            raise ValueError("process environment keys and values must be valid strings")
    return dict(environment)

def _secret_lease_for(context: AdapterContext, *names: str) -> SecretLeaseRef | None:
    for name in names:
        lease = context.secret_lease(name)
        if lease is not None:
            return lease
    return None


async def _resolve_context_secret(
    context: AdapterContext, *names: str, default: str = ""
) -> str:
    """Resolve the first matching lease at the execution boundary."""

    lease = _secret_lease_for(context, *names)
    if lease is None:
        return default
    return await context.resolve_secret(lease)


def _resolve_context_secret_sync(
    context: AdapterContext, *names: str
) -> str | None:
    """Best-effort synchronous lease resolution for sync constructors.

    Returns ``None`` when no lease exists, no resolver is configured, or
    the resolver is asynchronous (callers must then resolve lazily in an
    async execution-boundary method).
    """

    lease = _secret_lease_for(context, *names)
    if lease is None or lease.is_expired() or context.secret_resolver is None:
        return None
    value = context.secret_resolver(lease)
    if inspect.isawaitable(value):
        close = getattr(value, "close", None)
        if callable(close):
            close()
        return None
    return str(value)


def _stale_cancel_receipt(adapter: BaseWorkerAdapter, request: WorkerCancellation) -> CancelReceipt:
    return CancelReceipt(
        run_id=request.run_id,
        accepted=False,
        terminal=False,
        runtime_status="RUNNING",
        adapter_id=adapter.worker_id,
        requested_at=request.requested_at,
        idempotency_key=cancel_idempotency_key(request.run_id),
        details={"reason": "stale attempt cancellation ignored"},
    )


async def _process_secret_values(
    environment: Mapping[str, str],
    context: AdapterContext,
) -> tuple[str, ...]:
    """Return known secret values that must not re-enter worker output."""

    values = {
        value
        for key, value in environment.items()
        if value and _PROCESS_SECRET_KEY_RE.search(key)
    }
    # ProcessAdapter never copies lease values into the child environment,
    # but scrub resolved lease values if a runtime echoes one back.
    for lease in context.secret_leases:
        try:
            value = await context.resolve_secret(lease)
        except Exception:
            continue
        if value:
            values.add(value)
    return tuple(sorted(values, key=len, reverse=True))


def _redact_process_value(value: Any, secret_values: tuple[str, ...]) -> Any:
    """Redact known secret values from process responses and diagnostics."""

    if isinstance(value, str):
        redacted = value
        for secret in secret_values:
            redacted = redacted.replace(secret, _REDACTED_PROCESS_VALUE)
        return redacted
    if isinstance(value, dict):
        return {
            key: _redact_process_value(item, secret_values)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_process_value(item, secret_values) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_process_value(item, secret_values) for item in value)
    return value


class ProcessAdapter(BaseWorkerAdapter):
    """Adapter for a certified process/stdio worker.

    The command is a list of arguments and is never passed through a shell.
    A runtime must emit JSON lines for normalized events or a final JSON result;
    non-JSON stdout is retained as output text and does not become authority.
    The opt-in bidirectional tool protocol keeps stdin open after the initial
    request. A child emits a normal ``WorkerEvent`` with ``event_type`` set to
    ``tool_request`` and waits for a line shaped as
    ``{"message_type":"WorkerToolResponse","payload":...}``. Only the
    controller can deliver that response after normal grant checks and tool
    mediation. The default remains the legacy one-request/one-result mode.
    ``environment`` is an explicit child-environment allowlist.  It is never
    merged with the parent environment or resolved secret leases.
    """

    runtime_type = "process"

    def __init__(
        self,
        command: list[str],
        *,
        worker_id: str,
        cwd: str | None = None,
        environment: dict[str, str] | None = None,
        capabilities: WorkerCapabilities | None = None,
        context: AdapterContext | None = None,
        runner: Callable[..., Awaitable[Any]] | None = None,
        runtime_version: str | None = None,
        bidirectional_tool_protocol: bool = False,
        tool_response_timeout_seconds: float = 30.0,
    ) -> None:
        if not command or any(not isinstance(part, str) or not part for part in command):
            raise ValueError("process adapter command must be a non-empty argument list")
        super().__init__(
            worker_id=worker_id,
            capabilities=capabilities or _external_capabilities(),
            context=context,
            runtime_version=runtime_version,
        )
        self.command = list(command)
        self.cwd = cwd
        self.environment = _copy_explicit_process_environment(environment)
        self._runner = runner
        self._processes: dict[UUID, asyncio.subprocess.Process] = {}
        self._force_cancel_requested: set[UUID] = set()
        if not isinstance(bidirectional_tool_protocol, bool):
            raise ValueError("bidirectional_tool_protocol must be a boolean opt-in")
        if isinstance(tool_response_timeout_seconds, bool) or not (
            0 < float(tool_response_timeout_seconds) <= 120
        ):
            raise ValueError("process tool response timeout must be greater than zero and at most 120 seconds")
        self.bidirectional_tool_protocol = bidirectional_tool_protocol
        self.tool_response_timeout_seconds = float(tool_response_timeout_seconds)
        self._pending_process_tool_requests: dict[tuple[UUID, UUID], str] = {}
        self._process_tool_timeout_tasks: dict[tuple[UUID, UUID], asyncio.Task[None]] = {}
        self._process_tool_timed_out_runs: set[UUID] = set()
        self._process_tool_protocol_errors: dict[UUID, tuple[str, str]] = {}
        if self.bidirectional_tool_protocol and self._runner is not None:
            raise ValueError("bidirectional tool protocol requires a real child process")

    def _track_process_tool_request(
        self,
        request: WorkerRunRequest,
        tool_request: WorkerToolRequest | None,
        process: asyncio.subprocess.Process,
    ) -> None:
        if not self.bidirectional_tool_protocol:
            return
        if tool_request is None or tool_request.run_id != request.run_id:
            raise ValueError("process tool request must be scoped to the active WorkerRun")
        key = (request.run_id, tool_request.request_id)
        if key in self._pending_process_tool_requests:
            raise ValueError("process tool request ID is already pending")
        self._pending_process_tool_requests[key] = tool_request.tool_name
        self._process_tool_timeout_tasks[key] = asyncio.create_task(
            self._expire_process_tool_request(key, process)
        )

    async def _expire_process_tool_request(
        self,
        key: tuple[UUID, UUID],
        process: asyncio.subprocess.Process,
    ) -> None:
        try:
            await asyncio.sleep(self.tool_response_timeout_seconds)
            if key not in self._pending_process_tool_requests:
                return
            self._pending_process_tool_requests.pop(key, None)
            self._process_tool_timed_out_runs.add(key[0])
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    process.kill()
        except asyncio.CancelledError:
            raise
        finally:
            if self._process_tool_timeout_tasks.get(key) is asyncio.current_task():
                self._process_tool_timeout_tasks.pop(key, None)

    async def _clear_process_tool_requests(self, run_id: UUID) -> None:
        tasks: list[asyncio.Task[None]] = []
        for key in [key for key in self._pending_process_tool_requests if key[0] == run_id]:
            self._pending_process_tool_requests.pop(key, None)
        for key in [key for key in self._process_tool_timeout_tasks if key[0] == run_id]:
            task = self._process_tool_timeout_tasks.pop(key, None)
            if task is not None and task is not asyncio.current_task():
                task.cancel()
                tasks.append(task)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _abort_process_tool_protocol(
        self,
        run_id: UUID,
        process: asyncio.subprocess.Process,
        *,
        code: str,
        message: str,
    ) -> None:
        self._process_tool_protocol_errors[run_id] = (code, message)
        await self._clear_process_tool_requests(run_id)
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()

    async def _execute(self, request: WorkerRunRequest) -> Any:
        if self._runner is not None:
            return await self._runner(request, self)
        process = await asyncio.create_subprocess_exec(
            *self.command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=self.cwd,
            env=dict(self.environment),
        )
        self._processes[request.run_id] = process
        secret_values = await _process_secret_values(self.environment, self.context)
        payload = json.dumps(request.model_dump(mode="json"), separators=(",", ":")) + "\n"
        cancellation_requested = request.run_id in self._cancel_requested
        if cancellation_requested:
            # Cancellation can race the subprocess creation.  The caller may
            # have requested cancellation before create_subprocess_exec()
            # populated _processes; never hand the request to a process that
            # was already cancelled.
            if request.run_id in self._force_cancel_requested:
                process.kill()
            else:
                process.terminate()
        else:
            assert process.stdin is not None
            try:
                process.stdin.write(payload.encode())
                await process.stdin.drain()
            except (BrokenPipeError, ConnectionResetError):
                if request.run_id not in self._cancel_requested:
                    raise
            finally:
                if not self.bidirectional_tool_protocol:
                    process.stdin.close()
        outputs: list[str] = []
        final: WorkerResult | None = None
        assert process.stdout is not None
        assert process.stderr is not None
        # Drain stderr while stdout is being consumed. A verbose but valid
        # worker must not deadlock once the OS stderr pipe buffer fills.
        stderr_task = asyncio.create_task(process.stderr.read())
        try:
            async for raw_line in process.stdout:
                if (
                    self.bidirectional_tool_protocol
                    and len(raw_line) > _PROCESS_TOOL_PROTOCOL_MAX_MESSAGE_BYTES
                ):
                    await self._abort_process_tool_protocol(
                        request.run_id,
                        process,
                        code="PROCESS_PROTOCOL_MESSAGE_TOO_LARGE",
                        message="process worker emitted a JSON line larger than the 1 MiB protocol limit",
                    )
                    break
                line = raw_line.decode(errors="replace").rstrip("\n")
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    outputs.append(_redact_process_value(line, secret_values))
                    continue
                data = _redact_process_value(data, secret_values)
                if isinstance(data, dict) and "event_type" in data:
                    event = WorkerEvent.model_validate({
                        "run_id": request.run_id,
                        "worker_id": self.worker_id,
                        **data,
                    })
                    if event.event_type == EventType.TOOL_REQUEST:
                        self._track_process_tool_request(request, event.tool_request, process)
                    await self._emit(event)
                    if event.result is not None:
                        final = event.result
                elif isinstance(data, dict) and "success" in data:
                    final = WorkerResult.model_validate({
                        "run_id": request.run_id,
                        "worker_id": self.worker_id,
                        **data,
                    })
                else:
                    outputs.append(json.dumps(data, sort_keys=True))
            await process.wait()
            stderr = _redact_process_value(
                (await stderr_task).decode(errors="replace")[-4000:],
                secret_values,
            )
            # A normal ProcessAdapter termination is the expected result of
            # an AIAT cancellation request, not a transport failure.  The
            # cancellation marker is set before the OS signal is sent so the
            # process-exit path is deterministic even when terminate() races
            # with stdout draining.
            if request.run_id in self._cancel_requested:
                return WorkerResult(
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    success=False,
                    error=WorkerError(
                        code="CANCELLED",
                        message="process terminated by cancellation request",
                        retryable=False,
                        terminal=True,
                        category="cancellation",
                    ),
                )
            if request.run_id in self._process_tool_timed_out_runs:
                return WorkerResult(
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    success=False,
                    error=WorkerError(
                        code="TOOL_RESPONSE_TIMEOUT",
                        message="process worker did not complete the bounded tool response protocol",
                        retryable=False,
                        terminal=True,
                        category="tool_mediation",
                    ),
                )
            protocol_error = self._process_tool_protocol_errors.get(request.run_id)
            if protocol_error is not None:
                return WorkerResult(
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    success=False,
                    error=WorkerError(
                        code=protocol_error[0],
                        message=protocol_error[1],
                        retryable=False,
                        terminal=True,
                        category="transport",
                    ),
                )
            if any(key[0] == request.run_id for key in self._pending_process_tool_requests):
                return WorkerResult(
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    success=False,
                    error=WorkerError(
                        code="TOOL_RESPONSE_UNDELIVERED",
                        message="process worker exited with an unresolved mediated tool request",
                        retryable=False,
                        terminal=True,
                        category="tool_mediation",
                    ),
                )
            if final is not None:
                return final
            if process.returncode:
                return WorkerResult(
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    success=False,
                    error=WorkerError(
                        code="PROCESS_EXIT",
                        message=stderr or f"process exited with code {process.returncode}",
                        retryable=True,
                        category="transport",
                        details={"returncode": process.returncode},
                    ),
                )
            return {"success": True, "output": "\n".join(outputs)}
        finally:
            if not stderr_task.done():
                stderr_task.cancel()
                await asyncio.gather(stderr_task, return_exceptions=True)
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=0.5)
                except TimeoutError:
                    with suppress(ProcessLookupError):
                        process.kill()
                    await process.wait()
            await self._clear_process_tool_requests(request.run_id)
            self._processes.pop(request.run_id, None)
            self._cancel_requested.discard(request.run_id)
            self._force_cancel_requested.discard(request.run_id)
            self._process_tool_timed_out_runs.discard(request.run_id)
            self._process_tool_protocol_errors.pop(request.run_id, None)

    async def deliver_tool_response(self, response: WorkerToolResponse) -> None:
        """Return a controller-mediated tool result to an opted-in child."""

        if not self.bidirectional_tool_protocol:
            await super().deliver_tool_response(response)
            return
        key = (response.run_id, response.request_id)
        expected_tool = self._pending_process_tool_requests.get(key)
        process = self._processes.get(response.run_id)
        if expected_tool is None or expected_tool != response.tool_name:
            if process is not None and any(
                pending_run_id == response.run_id
                for pending_run_id, _request_id in self._pending_process_tool_requests
            ):
                await self._abort_process_tool_protocol(
                    response.run_id,
                    process,
                    code="PROCESS_TOOL_RESPONSE_CORRELATION_MISMATCH",
                    message="controller tool response did not match the pending child request",
                )
            raise RuntimeError("process tool response does not match a pending request")
        if process is None or process.returncode is not None or process.stdin is None or process.stdin.is_closing():
            raise RuntimeError("process worker is no longer available for the tool response")
        payload = json.dumps(
            {
                "message_type": "WorkerToolResponse",
                "payload": response.model_dump(mode="json"),
            },
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
        if len(payload) > _PROCESS_TOOL_PROTOCOL_MAX_MESSAGE_BYTES:
            await self._abort_process_tool_protocol(
                response.run_id,
                process,
                code="PROCESS_TOOL_RESPONSE_TOO_LARGE",
                message="mediated tool response exceeds the 1 MiB protocol limit",
            )
            raise ValueError("process tool response exceeds the 1 MiB protocol limit")
        try:
            process.stdin.write(payload)
            await asyncio.wait_for(
                process.stdin.drain(),
                timeout=self.tool_response_timeout_seconds,
            )
        except (BrokenPipeError, ConnectionResetError, TimeoutError) as exc:
            await self._abort_process_tool_protocol(
                response.run_id,
                process,
                code="PROCESS_TOOL_RESPONSE_DELIVERY_FAILED",
                message="process worker did not accept the mediated tool response",
            )
            raise RuntimeError("process worker did not accept the mediated tool response") from exc
        if self._pending_process_tool_requests.get(key) != expected_tool:
            raise RuntimeError("process tool response timed out before delivery completed")
        self._pending_process_tool_requests.pop(key, None)
        timeout_task = self._process_tool_timeout_tasks.pop(key, None)
        if timeout_task is not None:
            timeout_task.cancel()
            await asyncio.gather(timeout_task, return_exceptions=True)
        await super().deliver_tool_response(response)

    async def cancel(self, request: WorkerCancellation) -> CancelReceipt:
        if not self._cancellation_matches_active_attempt(request):
            return _stale_cancel_receipt(self, request)
        # Record intent before looking up the process.  This closes the
        # start/cancel race where the adapter has accepted a run but the
        # subprocess has not yet been created.
        self._cancel_requested.add(request.run_id)
        if request.force:
            self._force_cancel_requested.add(request.run_id)
        process = self._processes.get(request.run_id)
        await self._clear_process_tool_requests(request.run_id)
        if process is not None:
            # Record the intent before signalling the child so an expected
            # non-zero process exit is normalized as cancellation below.
            if request.force:
                process.kill()
            else:
                process.terminate()
        receipt = await super().cancel(request)
        if not request.force and process is not None:
            # A graceful termination request is initially only an
            # acknowledgement.  If the child has already exited, waiting for
            # it here proves the terminal runtime fact and lets the controller
            # settle cancellation immediately.  A child that ignores SIGTERM
            # remains non-terminal and is handled by the normal event/recovery
            # path rather than being falsely reported as stopped.
            try:
                await asyncio.wait_for(asyncio.shield(process.wait()), timeout=1.0)
            except TimeoutError:
                return receipt
            return CancelReceipt(
                run_id=request.run_id,
                accepted=True,
                terminal=True,
                runtime_status="CANCELLED",
                adapter_id=self.worker_id,
                requested_at=request.requested_at,
                idempotency_key=cancel_idempotency_key(request.run_id),
                terminal_state="CANCELLED",
                details={"signal": "TERM", "process_returncode": process.returncode},
            )
        return receipt


class WasmtimeAdapter(ProcessAdapter):
    """Run an immutable WASM module through a host-certified Wasmtime binary.

    WASM is a format-specific execution path, not a universal replacement for
    OCI/Linux workers.  The module is digest-pinned at construction and the
    command exposes no WASI directory or inherited environment by default.
    Host certification remains responsible for pinning and validating the
    Wasmtime binary itself.
    """

    runtime_type = "wasmtime"

    def __init__(
        self,
        module_path: str,
        *,
        module_sha256: str,
        worker_id: str,
        wasmtime_binary: str = "wasmtime",
        arguments: list[str] | tuple[str, ...] = (),
        cwd: str | None = None,
        environment: dict[str, str] | None = None,
        context: AdapterContext | None = None,
        runtime_version: str | None = None,
    ) -> None:
        path = Path(module_path).expanduser().resolve()
        digest = str(module_sha256 or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("WASM workers require a 64-character module SHA-256 digest")
        if not path.is_file():
            raise ValueError("WASM module path must point to a regular file")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError("WASM module digest does not match the declared immutable digest")
        if not wasmtime_binary or any(not isinstance(value, str) or not value for value in arguments):
            raise ValueError("Wasmtime command configuration is invalid")
        command = [wasmtime_binary, "run", *arguments, str(path)]
        super().__init__(
            command,
            worker_id=worker_id,
            cwd=cwd,
            environment=environment,
            context=context,
            capabilities=_external_capabilities(),
            runtime_version=runtime_version,
        )
        self.module_path = path
        self.module_sha256 = digest
        self.wasmtime_binary = wasmtime_binary

    async def readiness(self, request: WorkerRunRequest | None = None) -> WorkerReadiness:
        readiness = await super().readiness(request)
        blockers = list(readiness.blockers)
        binary_available = bool(
            shutil.which(self.wasmtime_binary) or Path(self.wasmtime_binary).is_file()
        )
        try:
            module_digest_valid = (
                hashlib.sha256(self.module_path.read_bytes()).hexdigest()
                == self.module_sha256
            )
        except OSError:
            module_digest_valid = False
        if not binary_available:
            blockers.append("wasmtime binary is unavailable")
        if not module_digest_valid:
            blockers.append("WASM module digest changed after adapter construction")
        return WorkerReadiness(
            worker_id=self.worker_id,
            ready=not blockers,
            checks={**readiness.checks, "wasmtime_binary": binary_available, "module_digest": module_digest_valid},
            blockers=blockers,
        )


class HTTPAdapter(BaseWorkerAdapter):
    """Adapter for a certified HTTP worker service."""

    runtime_type = "http"

    def __init__(
        self,
        base_url: str,
        *,
        worker_id: str,
        endpoints: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        capabilities: WorkerCapabilities | None = None,
        context: AdapterContext | None = None,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 60.0,
        runtime_version: str | None = None,
    ) -> None:
        super().__init__(
            worker_id=worker_id,
            capabilities=capabilities or _external_capabilities(),
            context=context,
            runtime_version=runtime_version,
        )
        self.base_url = base_url.rstrip("/")
        self.endpoints = {
            "health": "/health",
            "readiness": "/readiness",
            "run": "/runs",
            "cancel": "/runs/{run_id}/cancel",
            **(endpoints or {}),
        }
        self.headers = dict(headers or {})
        self._client = client
        self.timeout_seconds = timeout_seconds
        self._owned_client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client
        if self._owned_client is None:
            self._owned_client = httpx.AsyncClient(
                base_url=self.base_url,
                headers=self.headers,
                timeout=self.timeout_seconds,
            )
        return self._owned_client

    async def health(self) -> WorkerHealth:
        try:
            client = await self._get_client()
            response = await client.get(self.endpoints["health"])
            response.raise_for_status()
            data = response.json() if response.content else {}
            return WorkerHealth(
                worker_id=self.worker_id,
                healthy=bool(data.get("healthy", True)),
                status=str(data.get("status", "healthy")),
                runtime_version=data.get("version") or self.runtime_version,
                adapter_version=self.adapter_api_version,
                details=data if isinstance(data, dict) else {},
            )
        except Exception as exc:
            return WorkerHealth(
                worker_id=self.worker_id,
                healthy=False,
                status="unreachable",
                runtime_version=self.runtime_version,
                adapter_version=self.adapter_api_version,
                details={"error": str(exc)},
            )

    async def readiness(self, request: WorkerRunRequest | None = None) -> WorkerReadiness:
        local = await super().readiness(request)
        if not local.ready:
            return local
        try:
            client = await self._get_client()
            response = await client.get(self.endpoints["readiness"])
            response.raise_for_status()
            data = response.json() if response.content else {}
            remote_ready = bool(data.get("ready", data.get("status") in {None, "ready", "healthy"}))
            blockers = list(data.get("blockers") or []) if isinstance(data, dict) else []
            return WorkerReadiness(
                worker_id=self.worker_id,
                ready=remote_ready and not blockers,
                checks={"adapter_open": True, "runtime_ready": remote_ready},
                blockers=[str(blocker) for blocker in blockers],
            )
        except Exception as exc:
            return WorkerReadiness(
                worker_id=self.worker_id,
                ready=False,
                checks={"adapter_open": True, "runtime_ready": False},
                blockers=[f"runtime readiness failed: {exc}"],
            )

    async def _execute(self, request: WorkerRunRequest) -> Any:
        client = await self._get_client()
        response = await client.post(self.endpoints["run"], json=request.model_dump(mode="json"))
        response.raise_for_status()
        data = response.json() if response.content else {}
        if isinstance(data, dict) and isinstance(data.get("events"), list):
            final: WorkerResult | None = None
            for raw in data["events"]:
                event = WorkerEvent.model_validate({
                    "run_id": request.run_id,
                    "worker_id": self.worker_id,
                    **raw,
                })
                await self._emit(event)
                final = event.result or final
            if final is not None:
                return final
        if isinstance(data, dict) and "success" in data:
            return WorkerResult.model_validate({
                "run_id": request.run_id,
                "worker_id": self.worker_id,
                **data,
            })
        return {"success": True, "output": data}

    async def cancel(self, request: WorkerCancellation) -> CancelReceipt:
        if not self._cancellation_matches_active_attempt(request):
            return _stale_cancel_receipt(self, request)
        client = await self._get_client()
        endpoint = self.endpoints["cancel"].format(run_id=request.run_id)
        try:
            response = await client.post(endpoint, json=request.model_dump(mode="json"))
            response.raise_for_status()
        except Exception:
            await super().cancel(request)
            raise
        return await super().cancel(request)

    async def close(self) -> None:
        await super().close()
        if self._owned_client is not None:
            await self._owned_client.aclose()
            self._owned_client = None


class MCPClient(Protocol):
    async def health(self) -> dict[str, Any]: ...
    async def run(self, request: dict[str, Any]) -> Any: ...
    async def cancel(self, request: dict[str, Any]) -> Any: ...


class MCPAdapter(BaseWorkerAdapter):
    """Adapter for a certified MCP server client supplied by tool-service."""

    runtime_type = "mcp"

    def __init__(
        self,
        client: MCPClient,
        *,
        worker_id: str,
        capabilities: WorkerCapabilities | None = None,
        context: AdapterContext | None = None,
        runtime_version: str | None = None,
    ) -> None:
        super().__init__(
            worker_id=worker_id,
            capabilities=capabilities or _external_capabilities(
                checkpoint_mode=CheckpointMode.RESTART_ONLY,
                cancellation_mode=CancellationMode.AFTER_CURRENT_STEP,
                streaming_mode=StreamingMode.POLLING,
            ),
            context=context,
            runtime_version=runtime_version,
        )
        self.client = client

    async def health(self) -> WorkerHealth:
        try:
            data = await self.client.health()
            return WorkerHealth(
                worker_id=self.worker_id,
                healthy=bool(data.get("healthy", True)),
                status=str(data.get("status", "healthy")),
                runtime_version=data.get("version") or self.runtime_version,
                adapter_version=self.adapter_api_version,
                details=data,
            )
        except Exception as exc:
            return WorkerHealth(worker_id=self.worker_id, healthy=False, status="unreachable", details={"error": str(exc)})

    async def _execute(self, request: WorkerRunRequest) -> Any:
        result = await self.client.run(request.model_dump(mode="json"))
        if isinstance(result, dict) and "events" in result:
            final: WorkerResult | None = None
            for raw in result["events"]:
                event = WorkerEvent.model_validate({"run_id": request.run_id, "worker_id": self.worker_id, **raw})
                await self._emit(event)
                final = event.result or final
            return final or {"success": True, "output": result}
        return result

    async def cancel(self, request: WorkerCancellation) -> CancelReceipt:
        if not self._cancellation_matches_active_attempt(request):
            return _stale_cancel_receipt(self, request)
        await self.client.cancel(request.model_dump(mode="json"))
        return await super().cancel(request)

    async def close(self) -> None:
        await super().close()
        close = getattr(self.client, "aclose", None)
        if close is not None:
            await close()


class MCPHTTPClient:
    """A small, explicit HTTP bridge for a certified MCP server surface.

    Endpoint paths and the MCP tool name are part of the immutable adapter
    configuration.  This intentionally does not try to guess a server's MCP
    transport or expose its tools directly to a worker.
    """

    def __init__(self, *, base_url: str, endpoints: dict[str, str], headers: dict[str, str] | None = None) -> None:
        required = {"health", "run", "cancel"}
        missing = required - set(endpoints)
        if missing:
            raise ValueError(f"MCP adapter endpoints missing: {', '.join(sorted(missing))}")
        self.endpoints = endpoints
        self.client = httpx.AsyncClient(base_url=base_url.rstrip("/"), headers=headers or {}, timeout=60.0)

    async def health(self) -> dict[str, Any]:
        response = await self.client.get(self.endpoints["health"])
        response.raise_for_status()
        payload = response.json() if response.content else {}
        return payload if isinstance(payload, dict) else {"healthy": True}

    async def run(self, request: dict[str, Any]) -> Any:
        response = await self.client.post(self.endpoints["run"], json=request)
        response.raise_for_status()
        return response.json() if response.content else {"success": True}

    async def cancel(self, request: dict[str, Any]) -> Any:
        response = await self.client.post(self.endpoints["cancel"], json=request)
        response.raise_for_status()
        return response.json() if response.content else {}

    async def aclose(self) -> None:
        await self.client.aclose()


class LangGraphCapabilities:
    """Configuration retained for the compatibility-facing LangGraph API."""

    def __init__(
        self,
        state_schema: dict[str, Any] | None = None,
        checkpointer: str = "memory",
        threads_per_worker: int = 10,
        interrupt_before: list[str] | None = None,
        interrupt_after: list[str] | None = None,
        graph_definition: dict[str, Any] | None = None,
    ) -> None:
        self.state_schema = state_schema or {}
        self.checkpointer = checkpointer
        self.threads_per_worker = threads_per_worker
        self.interrupt_before = interrupt_before or []
        self.interrupt_after = interrupt_after or []
        self.graph_definition = graph_definition or {}

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> LangGraphCapabilities:
        return cls(
            state_schema=config.get("state_schema"),
            checkpointer=config.get("checkpointer", "memory"),
            threads_per_worker=config.get("threads_per_worker", 10),
            interrupt_before=config.get("interrupt_before", []),
            interrupt_after=config.get("interrupt_after", []),
            graph_definition=config.get("graph_definition", {}),
        )


class CrewAICapabilities:
    """Configuration retained for the compatibility-facing CrewAI API."""

    def __init__(
        self,
        crew_config: dict[str, Any] | None = None,
        agents: list[str] | None = None,
        tasks: list[str] | None = None,
        process: str = "sequential",
        memory_enabled: bool = False,
        shared_memory: bool = False,
    ) -> None:
        self.crew_config = crew_config or {}
        self.agents = agents or []
        self.tasks = tasks or []
        self.process = process
        self.memory_enabled = memory_enabled
        self.shared_memory = shared_memory

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> CrewAICapabilities:
        return cls(
            crew_config=config.get("crew_config", {}),
            agents=config.get("agents", []),
            tasks=config.get("tasks", []),
            process=config.get("process", "sequential"),
            memory_enabled=config.get("memory_enabled", False),
            shared_memory=config.get("shared_memory", False),
        )


def _manifest_id(manifest: Any) -> str:
    metadata = getattr(manifest, "metadata", None)
    return str(getattr(metadata, "id", "framework-worker"))


class LangGraphAdapter(NativeWorkerAdapter):
    """Canonical LangGraph adapter with a compatibility manifest surface.

    The normal AIAT path supplies a governed callable and uses the universal
    ``WorkerAdapter`` lifecycle.  The legacy manifest constructor remains
    supported for the bounded conformance probe and old factory callers, but
    its framework-specific ``send_task`` surface is deliberately kept as a
    compatibility mode rather than a second adapter implementation.
    """

    runtime_type = "langgraph"

    def __init__(
        self,
        runner: Any | None = None,
        capabilities: LangGraphCapabilities | None = None,
        *,
        manifest: Any | None = None,
        worker_id: str | None = None,
        context: AdapterContext | None = None,
        runtime_version: str | None = None,
    ) -> None:
        if manifest is None and runner is not None and worker_id is None and hasattr(runner, "metadata"):
            manifest, runner = runner, None
        self._framework_compatibility_mode = manifest is not None
        if self._framework_compatibility_mode:
            self.manifest = manifest
            self._framework_capabilities = capabilities or LangGraphCapabilities.from_config(
                getattr(manifest, "runtime_config", {}) or {}
            )
            self._graph: Any | None = None
            self._framework_initialized = False
            self._availability_reason: str | None = None

            async def unavailable_worker(_request: WorkerRunRequest, _adapter: NativeWorkerAdapter) -> dict[str, Any]:
                return {"success": False, "error": {"code": "COMPATIBILITY_ONLY", "message": "use send_task()"}}

            super().__init__(
                unavailable_worker,
                worker_id=_manifest_id(manifest),
                context=context,
                runtime_version=runtime_version,
            )
            return
        if runner is None or worker_id is None:
            raise TypeError("LangGraphAdapter requires a callable runner and worker_id")
        super().__init__(
            runner,
            worker_id=worker_id,
            context=context,
            runtime_version=runtime_version,
        )

    async def initialize(self) -> None:
        """Load the configured graph for the compatibility constructor."""
        if not self._framework_compatibility_mode:
            return
        if self._framework_initialized:
            return
        try:
            graph_def = self._framework_capabilities.graph_definition
            if not graph_def:
                self._availability_reason = "graph_definition is required for an executable LangGraph worker"
                logger.warning("LangGraphAdapter %s unavailable: %s", _manifest_id(self.manifest), self._availability_reason)
                return
            importlib.import_module("langgraph")
            graph_type = graph_def.get("type", "StateGraph")
            state_schema = graph_def.get("state_schema", {"messages": list})
            if graph_type == "StateGraph":
                from langgraph.checkpoint.memory import MemorySaver
                from langgraph.graph import StateGraph

                builder = StateGraph(state_schema)
                for node_name, node_config in graph_def.get("nodes", {}).items():
                    handler = node_config.get("handler", node_name)
                    builder.add_node(node_name, handler)
                for from_node, to_node in graph_def.get("edges", []):
                    builder.add_edge(from_node, to_node)
                if "entry" in graph_def:
                    builder.set_entry_point(graph_def["entry"])
                if "finish" in graph_def:
                    builder.set_finish_point(graph_def["finish"])
                checkpointer = MemorySaver() if self._framework_capabilities.checkpointer == "memory" else None
                self._graph = builder.compile(checkpointer=checkpointer)
            if self._graph is None:
                self._availability_reason = f"unsupported LangGraph graph type: {graph_type}"
                return
            self._framework_initialized = True
            logger.info(
                "LangGraphAdapter %s initialized with checkpointer=%s",
                _manifest_id(self.manifest),
                self._framework_capabilities.checkpointer,
            )
        except ImportError:
            self._availability_reason = "langgraph package is not installed"
            logger.warning("LangGraphAdapter %s unavailable: %s", _manifest_id(self.manifest), self._availability_reason)
        except Exception as exc:
            self._availability_reason = f"LangGraph graph initialization failed: {exc}"
            logger.exception("LangGraphAdapter %s initialization failed", _manifest_id(self.manifest))

    async def send_task(self, envelope: Any) -> dict[str, Any]:
        """Run a compatibility-mode graph through its bounded translation API."""
        if not self._framework_compatibility_mode:
            raise RuntimeError("send_task() is available only for the manifest compatibility constructor")
        await self.initialize()
        task_input = self._translate_framework_input(envelope)
        if self._graph is None:
            return {
                "status": "unavailable",
                "input": task_input,
                "output": None,
                "runtime": "langgraph",
                "worker_id": _manifest_id(self.manifest),
                "reason": self._availability_reason or "runtime is not initialized",
            }
        try:
            result = await self._graph.ainvoke(task_input)
            return {
                "status": "completed",
                "input": task_input,
                "output": result,
                "runtime": "langgraph",
                "worker_id": _manifest_id(self.manifest),
            }
        except Exception as exc:
            logger.error("LangGraph execution failed for %s: %s", _manifest_id(self.manifest), exc)
            return {
                "status": "error",
                "input": task_input,
                "error": str(exc),
                "runtime": "langgraph",
                "worker_id": _manifest_id(self.manifest),
            }

    async def health_check(self) -> bool:
        if not self._framework_compatibility_mode:
            return (await self.health()).healthy
        return self._framework_initialized

    async def shutdown(self) -> None:
        if self._framework_compatibility_mode:
            self._graph = None
            self._framework_initialized = False
            self._availability_reason = None

    def _translate_framework_input(self, envelope: Any) -> dict[str, Any]:
        payload = getattr(envelope, "payload", {}) or {}
        project_id = getattr(envelope, "project_id", None)
        return {
            "task": payload.get("task", ""),
            "context": payload.get("context", ""),
            "project_id": str(project_id) if project_id else None,
            "messages": payload.get("messages", []),
        }

    _translate_input = _translate_framework_input


class CrewAIAdapter(NativeWorkerAdapter):
    """Canonical CrewAI adapter with the same compatibility surface as LangGraph."""

    runtime_type = "crewai"

    def __init__(
        self,
        runner: Any | None = None,
        capabilities: CrewAICapabilities | None = None,
        *,
        manifest: Any | None = None,
        worker_id: str | None = None,
        context: AdapterContext | None = None,
        runtime_version: str | None = None,
    ) -> None:
        if manifest is None and runner is not None and worker_id is None and hasattr(runner, "metadata"):
            manifest, runner = runner, None
        self._framework_compatibility_mode = manifest is not None
        if self._framework_compatibility_mode:
            self.manifest = manifest
            self._framework_capabilities = capabilities or CrewAICapabilities.from_config(
                getattr(manifest, "runtime_config", {}) or {}
            )
            self._crew: Any | None = None
            self._framework_initialized = False
            self._availability_reason: str | None = None

            async def unavailable_worker(_request: WorkerRunRequest, _adapter: NativeWorkerAdapter) -> dict[str, Any]:
                return {"success": False, "error": {"code": "COMPATIBILITY_ONLY", "message": "use send_task()"}}

            super().__init__(
                unavailable_worker,
                worker_id=_manifest_id(manifest),
                context=context,
                runtime_version=runtime_version,
            )
            return
        if runner is None or worker_id is None:
            raise TypeError("CrewAIAdapter requires a callable runner and worker_id")
        super().__init__(
            runner,
            worker_id=worker_id,
            context=context,
            runtime_version=runtime_version,
        )

    async def initialize(self) -> None:
        """Instantiate the configured crew for the compatibility constructor."""
        if not self._framework_compatibility_mode:
            return
        if self._framework_initialized:
            return
        try:
            importlib.import_module("crewai")
        except ImportError:
            self._availability_reason = "crewai package is not installed"
            logger.warning("CrewAIAdapter %s unavailable: %s", _manifest_id(self.manifest), self._availability_reason)
            return
        crew_cfg = self._framework_capabilities.crew_config
        if not crew_cfg:
            self._availability_reason = "crew_config is required for an executable CrewAI worker"
            logger.warning("CrewAIAdapter %s unavailable: %s", _manifest_id(self.manifest), self._availability_reason)
            return
        try:
            from crewai import Agent, Crew, Task

            agents: list[Any] = []
            for agent_cfg in crew_cfg.get("agents", []):
                if isinstance(agent_cfg, dict):
                    agents.append(
                        Agent(
                            role=str(agent_cfg.get("role") or "worker"),
                            goal=str(agent_cfg.get("goal") or ""),
                            backstory=str(agent_cfg.get("backstory") or ""),
                        )
                    )
            tasks: list[Any] = []
            for task_cfg in crew_cfg.get("tasks", []):
                if isinstance(task_cfg, dict):
                    agent_idx = task_cfg.get("agent_index")
                    task_agent = agents[agent_idx] if isinstance(agent_idx, int) and 0 <= agent_idx < len(agents) else None
                    tasks.append(
                        Task(
                            description=str(task_cfg.get("description") or ""),
                            expected_output=str(task_cfg.get("expected_output") or ""),
                            agent=task_agent,
                        )
                    )
            crew_kwargs: dict[str, Any] = {
                "agents": agents,
                "tasks": tasks,
                "process": self._framework_capabilities.process,
            }
            if self._framework_capabilities.memory_enabled:
                crew_kwargs["memory"] = True
            self._crew = Crew(**crew_kwargs)
            if not agents or not tasks:
                self._availability_reason = "crew_config must declare at least one agent and task"
                return
            self._framework_initialized = True
            logger.info(
                "CrewAIAdapter %s initialized: %d agents, %d tasks, process=%s",
                _manifest_id(self.manifest), len(agents), len(tasks), self._framework_capabilities.process,
            )
        except Exception as exc:
            self._availability_reason = f"CrewAI initialization failed: {exc}"
            logger.exception("Failed to initialize CrewAI crew for %s", _manifest_id(self.manifest))

    async def send_task(self, envelope: Any) -> dict[str, Any]:
        """Run a compatibility-mode crew through its bounded translation API."""
        if not self._framework_compatibility_mode:
            raise RuntimeError("send_task() is available only for the manifest compatibility constructor")
        await self.initialize()
        task_input = self._translate_framework_input(envelope)
        if self._crew is None:
            return {
                "status": "unavailable",
                "input": task_input,
                "output": None,
                "runtime": "crewai",
                "worker_id": _manifest_id(self.manifest),
                "reason": self._availability_reason or "runtime is not initialized",
            }
        try:
            result = self._crew.kickoff(inputs=task_input)
            return {
                "status": "completed",
                "input": task_input,
                "output": str(result),
                "runtime": "crewai",
                "worker_id": _manifest_id(self.manifest),
            }
        except Exception as exc:
            logger.error("CrewAI execution failed for %s: %s", _manifest_id(self.manifest), exc)
            return {
                "status": "error",
                "input": task_input,
                "error": str(exc),
                "runtime": "crewai",
                "worker_id": _manifest_id(self.manifest),
            }

    async def health_check(self) -> bool:
        if not self._framework_compatibility_mode:
            return (await self.health()).healthy
        return self._framework_initialized

    async def shutdown(self) -> None:
        if self._framework_compatibility_mode:
            self._crew = None
            self._framework_initialized = False
            self._availability_reason = None

    def _translate_framework_input(self, envelope: Any) -> dict[str, Any]:
        payload = getattr(envelope, "payload", {}) or {}
        project_id = getattr(envelope, "project_id", None)
        return {
            "task": payload.get("task", ""),
            "context": payload.get("context", ""),
            "project_id": str(project_id) if project_id else None,
            "messages": payload.get("messages", []),
        }

    _translate_input = _translate_framework_input


class GatewayWorkerAdapter(NativeWorkerAdapter):
    """Run a bounded model-backed worker through AIAT's gateway.

    The adapter owns no provider credentials and never selects a model on its
    own.  The controller supplies an immutable ``resolved_model_profile``;
    readiness rejects requests without an exact model ID, and the normalized
    result records the adapter's configured provider identity for the
    controller's snapshot-attribution check.  A real gateway client may be
    injected for tests or a host-certified deployment; the default client is
    created from an AIAT-owned ``LLMConfig``.
    """

    runtime_type = "aiat_gateway"
    _MAX_GATEWAY_MESSAGES = 64
    _MAX_GATEWAY_CONTENT_CHARS = 32_000

    def __init__(
        self,
        *,
        worker_id: str,
        provider_id: str = "litellm",
        gateway_client: Any | None = None,
        gateway_config: Any | None = None,
        capabilities: WorkerCapabilities | None = None,
        context: AdapterContext | None = None,
        runtime_version: str | None = None,
        max_provider_retries: int = 0,
        retry_min_wait_s: float = 0.0,
        retry_max_wait_s: float = 1.0,
    ) -> None:
        from mas_core.llm_gateway.client import LLMGatewayClient
        from mas_core.llm_gateway.models import LLMConfig

        normalized_provider = str(provider_id).strip()
        if not normalized_provider:
            raise ValueError("gateway worker provider_id must not be blank")
        if not 0 <= int(max_provider_retries) <= 3:
            raise ValueError("max_provider_retries must be between 0 and 3")
        if not 0 <= float(retry_min_wait_s) <= 30:
            raise ValueError("retry_min_wait_s must be between 0 and 30 seconds")
        if not 0 <= float(retry_max_wait_s) <= 60:
            raise ValueError("retry_max_wait_s must be between 0 and 60 seconds")
        if float(retry_max_wait_s) < float(retry_min_wait_s):
            raise ValueError("retry_max_wait_s must be at least retry_min_wait_s")
        owns_gateway_client = gateway_client is None
        if gateway_client is None:
            if gateway_config is None:
                gateway_config = LLMConfig()
            elif isinstance(gateway_config, dict):
                gateway_config = LLMConfig(**gateway_config)
            gateway_client = LLMGatewayClient(gateway_config)
        self.gateway_client = gateway_client
        self.provider_id = normalized_provider
        self._owns_gateway_client = owns_gateway_client
        self._gateway_started = False
        self.max_provider_retries = int(max_provider_retries)
        self.retry_min_wait_s = float(retry_min_wait_s)
        self.retry_max_wait_s = float(retry_max_wait_s)

        async def runner(request: WorkerRunRequest, _adapter: NativeWorkerAdapter) -> WorkerResult:
            return await self._run_gateway(request)

        super().__init__(
            runner,
            worker_id=worker_id,
            capabilities=capabilities
            or _external_capabilities(
                checkpoint_mode=CheckpointMode.UNSUPPORTED,
                model_mode=ModelMode.AIAT_GATEWAY,
                capability_names=["model.chat"],
            ),
            context=context,
            runtime_version=runtime_version,
        )

    async def start(self, request: WorkerRunRequest) -> Any:
        """Start an owned gateway client before accepting the worker run."""

        # Resolve the gateway credential at the execution boundary when the
        # factory could not (async resolver); sync resolvers already
        # populated the config at construction.
        if self.context is not None and _secret_lease_for(
            self.context, "llm_api_key", "LLM_API_KEY", "environment:llm_api_key", "environment:LLM_API_KEY"
        ) is not None:
            api_key = await _resolve_context_secret(
                self.context, "llm_api_key", "LLM_API_KEY", "environment:llm_api_key", "environment:LLM_API_KEY"
            )
            config = getattr(self.gateway_client, "_config", None)
            if config is not None and api_key:
                config.api_key = api_key
        if self._owns_gateway_client and not self._gateway_started:
            starter = getattr(self.gateway_client, "start", None)
            if callable(starter):
                await starter()
            self._gateway_started = True
        return await super().start(request)

    async def readiness(self, request: WorkerRunRequest | None = None) -> WorkerReadiness:
        local = await super().readiness(request)
        blockers = list(local.blockers)
        checks = dict(local.checks)
        checks["gateway_client_configured"] = self.gateway_client is not None
        checks["resolved_model_profile"] = False
        if request is None or request.resolved_model_profile is None:
            blockers.append("AIAT gateway worker requires a resolved Model Profile")
        else:
            model_id = str(request.resolved_model_profile.exact_model_id or "").strip()
            if not model_id or model_id.lower() == "auto":
                blockers.append("AIAT gateway worker requires an exact resolved model ID")
            else:
                checks["resolved_model_profile"] = True
        return WorkerReadiness(
            worker_id=self.worker_id,
            ready=not blockers,
            checks=checks,
            blockers=blockers,
        )

    @staticmethod
    def _messages_from_request(request: WorkerRunRequest) -> list[dict[str, str]]:
        task_input = request.task_input if isinstance(request.task_input, dict) else {}
        raw_messages = task_input.get("messages")
        if raw_messages is None:
            prompt = task_input.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("task_input requires a non-empty prompt or messages list")
            content = prompt.strip()
            if len(content) > GatewayWorkerAdapter._MAX_GATEWAY_CONTENT_CHARS:
                raise ValueError("task_input.prompt exceeds the gateway content limit")
            return [{"role": "user", "content": content}]
        if not isinstance(raw_messages, list) or not raw_messages:
            raise ValueError("task_input.messages must be a non-empty list")
        if len(raw_messages) > GatewayWorkerAdapter._MAX_GATEWAY_MESSAGES:
            raise ValueError("task_input.messages exceeds the gateway message limit")
        messages: list[dict[str, str]] = []
        for item in raw_messages:
            if not isinstance(item, dict):
                raise ValueError("each task_input message must be an object")
            role = str(item.get("role") or "").strip()
            content = item.get("content")
            if not role or not isinstance(content, str) or not content.strip():
                raise ValueError("each task_input message requires role and content")
            normalized_content = content.strip()
            if len(normalized_content) > GatewayWorkerAdapter._MAX_GATEWAY_CONTENT_CHARS:
                raise ValueError("task_input message content exceeds the gateway content limit")
            messages.append({"role": role, "content": normalized_content})
        return messages

    @staticmethod
    def _bounded_generation_options(request: WorkerRunRequest) -> tuple[int, float]:
        task_input = request.task_input if isinstance(request.task_input, dict) else {}
        try:
            max_tokens = int(task_input.get("max_tokens", 256))
            temperature = float(task_input.get("temperature", 0.2))
        except (TypeError, ValueError) as exc:
            raise ValueError("max_tokens and temperature must be numeric") from exc
        if not 1 <= max_tokens <= 4096:
            raise ValueError("max_tokens must be between 1 and 4096")
        if not math.isfinite(temperature) or not 0 <= temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")
        return max_tokens, temperature

    async def _run_gateway(self, request: WorkerRunRequest) -> WorkerResult:
        profile = request.resolved_model_profile
        model_id = str(profile.exact_model_id or "").strip() if profile is not None else ""
        # FAILED results carry the same provider/model attribution as the
        # success path (tokens 0) so a resolved snapshot validates cleanly
        # instead of failing with MODEL_USAGE_ATTRIBUTION_MISMATCH. Without
        # a resolved model there is no attribution to report; the
        # controller skips its snapshot check in that case.
        failure_usage = (
            WorkerUsage(provider=self.provider_id, exact_model_id=model_id)
            if model_id
            else WorkerUsage()
        )
        try:
            messages = self._messages_from_request(request)
            max_tokens, temperature = self._bounded_generation_options(request)
        except ValueError as exc:
            return WorkerResult(
                run_id=request.run_id,
                worker_id=self.worker_id,
                success=False,
                usage=failure_usage,
                error=WorkerError(
                    code="MODEL_GATEWAY_INPUT_REJECTED",
                    message="AIAT model gateway input was rejected before dispatch",
                    retryable=False,
                    terminal=True,
                    category="validation",
                    details={"cause_type": type(exc).__name__},
                ),
            )
        from mas_core.llm_gateway.client import (
            RETRYABLE_LLM_STATUS_CODES,
            LLMGatewayError,
        )

        provider_attempts = 0
        last_error: Exception | None = None
        response: Any | None = None
        for attempt in range(self.max_provider_retries + 1):
            provider_attempts = attempt + 1
            try:
                response = await self.gateway_client.chat_completion(
                    messages=messages,
                    model=model_id,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                break
            except Exception as exc:
                last_error = exc
                if isinstance(exc, LLMGatewayError):
                    status_code = int(exc.status_code)
                    retryable = status_code in RETRYABLE_LLM_STATUS_CODES or status_code == 0
                else:
                    status_code = 0
                    retryable = True
                if not retryable or attempt >= self.max_provider_retries:
                    break
                wait_s = min(
                    self.retry_max_wait_s,
                    self.retry_min_wait_s * (2**attempt),
                )
                if wait_s > 0:
                    await asyncio.sleep(wait_s)

        if response is None:
            exc = last_error or RuntimeError("gateway dispatch returned no response")
            if isinstance(exc, LLMGatewayError):
                status_code = int(exc.status_code)
                retryable = status_code in RETRYABLE_LLM_STATUS_CODES or status_code == 0
                return WorkerResult(
                    run_id=request.run_id,
                    worker_id=self.worker_id,
                    success=False,
                    usage=failure_usage,
                    error=WorkerError(
                        code=(
                            "MODEL_GATEWAY_TRANSIENT_FAILURE"
                            if retryable
                            else "MODEL_GATEWAY_REQUEST_REJECTED"
                        ),
                        message=(
                            "AIAT model gateway transient failure"
                            if retryable
                            else "AIAT model gateway request was rejected"
                        ),
                        retryable=retryable,
                        terminal=not retryable,
                        category="provider",
                        details={
                            "status_code": status_code,
                            "provider_attempts": provider_attempts,
                            "provider_retry_count": max(0, provider_attempts - 1),
                        },
                        cause_type=type(exc).__name__,
                    ),
                )
            return WorkerResult(
                run_id=request.run_id,
                worker_id=self.worker_id,
                success=False,
                usage=failure_usage,
                error=WorkerError(
                    code="MODEL_GATEWAY_DISPATCH_FAILED",
                    message="AIAT model gateway dispatch failed",
                    retryable=True,
                    category="provider",
                    details={
                        "cause_type": type(exc).__name__,
                        "provider_attempts": provider_attempts,
                        "provider_retry_count": max(0, provider_attempts - 1),
                    },
                ),
            )
        usage = getattr(response, "usage", None)
        return WorkerResult(
            run_id=request.run_id,
            worker_id=self.worker_id,
            success=True,
            output={
                "text": str(getattr(response, "text", "") or ""),
                "finish_reason": str(getattr(response, "finish_reason", "stop") or "stop"),
            },
            usage=WorkerUsage(
                prompt_tokens=max(0, int(getattr(usage, "prompt_tokens", 0) or 0)),
                completion_tokens=max(0, int(getattr(usage, "completion_tokens", 0) or 0)),
                total_tokens=max(0, int(getattr(usage, "total_tokens", 0) or 0)),
                cost_usd=max(0.0, float(getattr(usage, "estimated_cost_usd", 0.0) or 0.0)),
                provider=self.provider_id,
                exact_model_id=model_id,
            ),
            replay_metadata={
                "adapter_type": self.runtime_type,
                "gateway_backend": str(getattr(getattr(self.gateway_client, "_config", None), "backend", "unknown")),
                "provider_attempts": provider_attempts,
                "provider_retry_count": max(0, provider_attempts - 1),
            },
        )

    async def close(self) -> None:
        await super().close()
        if self._owns_gateway_client and self._gateway_started:
            stop = getattr(self.gateway_client, "stop", None)
            if callable(stop):
                await stop()
            self._gateway_started = False


def _load_certified_callable(reference: str) -> Callable[..., Any]:
    module_name, separator, attribute = reference.partition(":")
    if not separator or not module_name or not attribute or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", module_name) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", attribute):
        raise ValueError("framework adapters require implementation_ref in module:callable form")
    candidate = getattr(importlib.import_module(module_name), attribute, None)
    if not callable(candidate):
        raise ValueError("framework implementation_ref does not resolve to a callable")
    return candidate


def _framework_runner(callable_worker: Callable[..., Any], *, call_style: str) -> Callable[..., Any]:
    async def runner(request: WorkerRunRequest, adapter: NativeWorkerAdapter) -> Any:
        if call_style == "task_input":
            result = callable_worker(request.task_input)
        elif call_style == "request":
            result = callable_worker(request)
        else:
            result = callable_worker(request, adapter)
        if hasattr(result, "__await__"):
            result = await result
        return result

    return runner


class OCIAdapter(ProcessAdapter):
    """OCI adapter using a pinned image digest and a certified runtime.

    ``trusted`` maps to Docker's ``runc`` runtime only when the caller
    explicitly attests that this is a trusted worker. ``sandboxed`` maps to
    gVisor ``runsc`` and ``vm_isolated`` maps to a Kata runtime registered on
    the worker host. The adapter never weakens a hardened profile to runc and
    never treats the direct Firecracker launcher as a substitute for Kata.
    """

    runtime_type = "oci"

    def __init__(
        self,
        image: str,
        *,
        worker_id: str,
        launcher: str = "docker",
        sandbox_profile: str | None = None,
        sandbox_runtime: str | None = None,
        trusted_worker: bool = False,
        memory_limit: str = "512m",
        cpu_limit: str = "1.0",
        pids_limit: int = 256,
        **kwargs: Any,
    ) -> None:
        if "@sha256:" not in image:
            raise ValueError("OCI workers must use an immutable image digest")
        raw_profile = str(sandbox_profile or "").strip().lower()
        try:
            sandbox_class = canonical_sandbox_class(raw_profile)
        except ValueError as exc:
            raise ValueError(
                "OCI workers require an explicit sandbox profile: trusted, sandboxed, or vm_isolated"
            ) from exc
        if sandbox_class == "trusted" and trusted_worker is not True:
            raise ValueError("trusted OCI execution requires an explicit trusted worker policy")
        if sandbox_class != "trusted" and trusted_worker is not False:
            raise ValueError("trusted_worker may only be set for the trusted OCI profile")
        if not isinstance(trusted_worker, bool):
            raise ValueError("trusted_worker must be a boolean")
        if launcher != "docker":
            raise ValueError("AIAT OCI execution currently requires the certified Docker launcher")
        sandbox_runtime = str(
            sandbox_runtime or required_runtime_for_sandbox(sandbox_class)
        ).strip().lower()
        required_runtime = required_runtime_for_sandbox(sandbox_class)
        if not runtime_implements_sandbox(sandbox_runtime, sandbox_class):
            raise ValueError(
                f"{sandbox_class} OCI execution requires the {required_runtime} runtime"
            )
        if pids_limit <= 0:
            raise ValueError("OCI pids_limit must be positive")
        command = [
            launcher,
            "run",
            "--rm",
            "-i",
            "--runtime",
            sandbox_runtime,
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--pids-limit",
            str(pids_limit),
            "--memory",
            memory_limit,
            "--cpus",
            cpu_limit,
            image,
        ]
        super().__init__(
            command,
            worker_id=worker_id,
            bidirectional_tool_protocol=kwargs.pop("bidirectional_tool_protocol", False),
            tool_response_timeout_seconds=float(kwargs.pop("tool_response_timeout_seconds", 30.0)),
            **kwargs,
        )
        self.image = image
        self.sandbox_profile = sandbox_class
        self.sandbox_class = sandbox_class
        self.sandbox_runtime = sandbox_runtime
        self._launcher_name = launcher
        self._launcher_resolved = False

    async def _execute(self, request: WorkerRunRequest) -> Any:
        """Resolve the fixed Docker executable immediately before execution.

        Adapter hydration and readiness inspection must not depend on a local
        Docker CLI being installed. Actual execution still fails closed before
        process creation when the certified launcher is unavailable.
        """

        if not self._launcher_resolved:
            resolved_launcher = shutil.which(self._launcher_name)
            if not resolved_launcher:
                raise RuntimeError("certified Docker launcher is unavailable on this host")
            try:
                launcher_path = Path(resolved_launcher).resolve(strict=True)
            except (OSError, RuntimeError) as exc:
                raise RuntimeError("certified Docker launcher path is unavailable on this host") from exc
            if not launcher_path.is_file() or not os.access(launcher_path, os.X_OK):
                raise RuntimeError("certified Docker launcher is not an executable file")
            self.command[0] = str(launcher_path)
            self._launcher_resolved = True
        return await super()._execute(request)


class FirecrackerAdapter(ProcessAdapter):
    """Retain the historical direct Firecracker launcher compatibility path.

    The adapter only constructs a validated argv and delegates execution to a
    launcher supplied by the host profile. It is not an AIAT sandbox class:
    callers must opt into this legacy path explicitly, while the canonical
    ``vm_isolated`` provider is Kata. It never accepts secret values or falls
    back to Docker/runc when the launcher is unavailable.
    """

    runtime_type = "firecracker"

    def __init__(
        self,
        *,
        worker_id: str,
        kernel_path: str,
        kernel_sha256: str,
        rootfs_path: str,
        rootfs_sha256: str,
        artifact_dir: str,
        launcher: str = "aiat-firecracker-launcher",
        network_mode: str = "egress-deny-all",
        egress_allowlist: tuple[str, ...] | list[str] = (),
        vcpu_count: int = 1,
        memory_mib: int = 512,
        pids_limit: int = 256,
        disk_limit_mb: int = 1024,
        output_limit_bytes: int = 4 * 1024 * 1024,
        wall_clock_seconds: int = 300,
        secret_refs: tuple[str, ...] | list[str] = (),
        context: AdapterContext | None = None,
        runtime_version: str | None = None,
    ) -> None:
        spec = FirecrackerLaunchSpec(
            launcher=launcher,
            kernel_path=kernel_path,
            kernel_sha256=kernel_sha256,
            rootfs_path=rootfs_path,
            rootfs_sha256=rootfs_sha256,
            artifact_dir=artifact_dir,
            network_mode=network_mode,  # type: ignore[arg-type]
            egress_allowlist=tuple(egress_allowlist),
            vcpu_count=vcpu_count,
            memory_mib=memory_mib,
            pids_limit=pids_limit,
            disk_limit_mb=disk_limit_mb,
            output_limit_bytes=output_limit_bytes,
            wall_clock_seconds=wall_clock_seconds,
            secret_refs=tuple(secret_refs),
        )
        super().__init__(
            spec.argv(),
            worker_id=worker_id,
            context=context,
            runtime_version=runtime_version,
        )
        self.launch_spec = spec
        self.sandbox_profile = "vm_isolated"
        self.sandbox_class = "vm_isolated"


@dataclass(frozen=True, slots=True)
class OpenCodeInterfaceVerification:
    """Committed evidence required before an OpenCode adapter can run."""

    release: str
    commit_sha: str
    report_version: str
    approved: bool
    openapi_sha256: str | None = None
    config_schema_sha256: str | None = None
    auth_mode: str = "aiat_gateway"
    checkpoint_mode: CheckpointMode = CheckpointMode.RESTART_ONLY
    cancellation_mode: CancellationMode = CancellationMode.COOPERATIVE
    streaming_mode: StreamingMode = StreamingMode.EVENT_STREAM
    supported_model_pattern: str = r"^[^/\s]+/[^/\s]+$"
    endpoints: dict[str, str] = None  # type: ignore[assignment]
    evidence: dict[str, Any] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if not self.release or not self.commit_sha:
            raise ValueError("OpenCode verification requires pinned release and commit")
        if self.auth_mode != "aiat_gateway":
            raise ValueError("OpenCode must use AIAT gateway credentials unless separately certified")
        required_endpoints = {
            "health", "openapi", "project_current", "session_list", "session_create", "session_get",
            "session_delete", "session_status", "messages", "prompt_async", "events",
            "abort", "diff", "permission_reply", "mcp_add", "mcp_status",
        }
        if self.endpoints is None:
            object.__setattr__(self, "endpoints", {})
        if self.approved and required_endpoints <= set(self.endpoints):
            for name, digest in (("openapi_sha256", self.openapi_sha256), ("config_schema_sha256", self.config_schema_sha256)):
                if not digest or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                    raise ValueError(f"approved OpenCode verification requires a 64-character {name}")
        if self.approved and required_endpoints - set(self.endpoints):
            raise ValueError("approved OpenCode verification requires the complete pinned session endpoint manifest")
        if self.evidence is None:
            object.__setattr__(self, "evidence", {})

    @classmethod
    def from_report(cls, configured: dict[str, Any]) -> OpenCodeInterfaceVerification:
        """Load only a committed Phase 0B report, never an inline claim.

        ``approved`` is controlled by the reviewed report fixture.  Runtime
        configuration may select a report ID but cannot override its release,
        commit, authentication boundary, endpoint set, or approval decision.
        """
        report_id = str(configured.get("report_id") or "").strip()
        if not report_id or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", report_id):
            raise ValueError("OpenCode requires a committed interface_verification.report_id")
        fixture = Path(__file__).with_name("fixtures") / f"{report_id}.json"
        try:
            report = json.loads(fixture.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ValueError(f"OpenCode interface report {report_id!r} is not committed") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"OpenCode interface report {report_id!r} is invalid JSON") from exc
        if report.get("report_id") != report_id:
            raise ValueError("OpenCode interface report ID does not match its fixture")
        if configured.get("release") and configured["release"] != report.get("release"):
            raise ValueError("OpenCode release must match the approved interface report")
        if configured.get("commit_sha") and configured["commit_sha"] != report.get("commit_sha"):
            raise ValueError("OpenCode commit must match the approved interface report")
        fixture_hashes: dict[str, Any] = {}
        approval_ready = bool(report.get("approved")) and report.get("approval_status") == "APPROVED"
        if approval_ready:
            required_evidence = {
                "approval_record_id",
                "config_schema_sha256",
                "openapi_sha256",
                "fixture_refs",
                "fixture_sha256",
            }
            missing = sorted(key for key in required_evidence if not report.get(key))
            if missing:
                raise ValueError(f"OpenCode interface report is missing required evidence: {', '.join(missing)}")
            required_sanitized_fixtures = {
                "event-fixtures/live-event-summary.json",
                "request-response-fixtures/live-interface-summary.json",
            }
            fixture_refs = set(report.get("fixture_refs") or ())
            raw_fixture_hashes = report.get("fixture_sha256")
            if not required_sanitized_fixtures <= fixture_refs or not isinstance(raw_fixture_hashes, dict):
                raise ValueError("OpenCode interface report is missing required sanitized live fixtures")
            invalid_fixture_hashes = sorted(
                reference
                for reference in required_sanitized_fixtures
                if not isinstance(raw_fixture_hashes.get(reference), str)
                or not re.fullmatch(r"[0-9a-fA-F]{64}", raw_fixture_hashes[reference])
            )
            if invalid_fixture_hashes:
                raise ValueError(
                    "OpenCode interface report has invalid sanitized fixture hashes: "
                    + ", ".join(invalid_fixture_hashes)
                )
            fixture_hashes = dict(raw_fixture_hashes)
        raw_endpoints = dict(report.get("endpoints") or {})
        endpoints = {
            key: (value.get("path") if isinstance(value, dict) else value)
            for key, value in raw_endpoints.items()
            if isinstance(value, (str, dict)) and (isinstance(value, str) or isinstance(value.get("path"), str))
        }
        return cls(
            release=str(report["release"]),
            commit_sha=str(report["commit_sha"]),
            report_version=str(report.get("report_version") or "1"),
            approved=bool(report.get("approved")) and report.get("approval_status") == "APPROVED",
            openapi_sha256=str(report["openapi_sha256"]),
            config_schema_sha256=str(report["config_schema_sha256"]),
            auth_mode=str(report.get("auth_mode") or ""),
            checkpoint_mode=CheckpointMode(str(report.get("checkpoint_mode") or "unsupported")),
            cancellation_mode=CancellationMode(str(report.get("cancellation_mode") or "cooperative")),
            streaming_mode=StreamingMode(str(report.get("streaming_mode") or "final_only")),
            supported_model_pattern=str(report.get("supported_model_pattern") or r"^[^/\s]+/[^/\s]+$"),
            endpoints=endpoints,
            evidence={
                "report_id": report_id,
                "approval_record_id": report["approval_record_id"],
                "fixture_refs": list(report["fixture_refs"]),
                "fixture_sha256": dict(fixture_hashes),
            },
        )

    def validate_model_id(self, model_id: str) -> bool:
        return bool(re.fullmatch(self.supported_model_pattern, model_id))


class OpenCodeAdapter(HTTPAdapter):
    """Certified session-oriented OpenCode adapter.

    OpenCode is deliberately treated as a remote runtime, not as an AIAT
    authority.  One WorkerRun owns one server session.  The operational paths,
    request shapes, and schema digest come from the committed Phase 0B report;
    worker configuration can only select that report and a base URL.
    """

    runtime_type = "opencode"
    _MCP_BRIDGE_URL = "http://tool-service:8002/opencode/mcp"
    _MCP_GRANT_TTL_SECONDS = 300
    _MCP_GRANT_REFRESH_LEEWAY_SECONDS = 30
    _MCP_GRANT_REFRESH_RETRY_SECONDS = 5
    _MAX_ARTIFACT_COUNT = 1_000
    _MAX_ARTIFACT_BYTES = 10 * 1024 * 1024
    _MAX_TOTAL_ARTIFACT_BYTES = 100 * 1024 * 1024

    def __init__(
        self,
        verification: OpenCodeInterfaceVerification,
        *,
        base_url: str,
        worker_id: str,
        provider_id: str = "litellm",
        model_mapper: Callable[[str], str] | None = None,
        endpoints: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> None:
        if not verification.approved:
            raise ValueError("OpenCode adapter requires an approved interface verification report")
        if endpoints is not None and endpoints != verification.endpoints:
            raise ValueError("OpenCode endpoint paths must exactly match the approved interface verification report")
        capabilities = kwargs.pop("capabilities", None) or _external_capabilities(
            checkpoint_mode=verification.checkpoint_mode,
            cancellation_mode=verification.cancellation_mode,
            streaming_mode=verification.streaming_mode,
            model_mode=ModelMode.AIAT_GATEWAY,
            capability_names=["opencode.session", "opencode.events", "opencode.artifacts"],
        )
        context = kwargs.pop("context", None) or AdapterContext()
        if not context.workspace_path:
            # Compose mounts the shared volume at /workspace in both the
            # orchestrator and OpenCode runtime. Tool Service exposes that
            # volume as /opencode-workspace, but its MCP grant maps run UUIDs
            # there independently.
            context.workspace_path = "/workspace"
        context.metadata.setdefault("opencode_runtime_workspace_root", "/workspace")
        # A literal password in adapter configuration is never accepted.  A
        # deployment injects this value through the secret boundary into the
        # AdapterContext as a lease; it is resolved here (sync resolver) or
        # lazily in _get_client at the execution boundary.
        if _secret_lease_for(context, "opencode_password") is None:
            raise ValueError("OpenCode requires a password from the AIAT secret boundary")
        username = _resolve_context_secret_sync(context, "opencode_username") or "opencode"
        password = _resolve_context_secret_sync(context, "opencode_password") or ""
        self._auth_username = username
        self._auth_password = password
        normalized_provider = str(provider_id).strip()
        if not normalized_provider:
            raise ValueError("OpenCode provider_id must not be blank")
        self.provider_id = normalized_provider
        self._session_by_run: dict[UUID, str] = {}
        self._session_by_key: dict[str, str] = {}
        self._submitted: set[UUID] = set()
        self._seen_runtime_events: set[str] = set()
        self._cancelled: set[UUID] = set()
        self._event_tasks: dict[UUID, asyncio.Task[Any]] = {}
        self._last_messages: dict[UUID, list[dict[str, Any]]] = {}
        self._session_announced: set[UUID] = set()
        self._permission_request_ids: dict[tuple[UUID, str], UUID] = {}
        self._permission_by_run: dict[UUID, tuple[str, str]] = {}
        self._permission_by_request: dict[UUID, tuple[str, str]] = {}
        self._idle: dict[UUID, bool] = {}
        self._terminal_error: dict[UUID, bool] = {}
        self._stop_events: dict[UUID, bool] = {}
        self._mcp_by_run: dict[UUID, str] = {}
        self._mcp_grant_expires_at: dict[UUID, float] = {}
        self._mcp_refresh_tasks: dict[UUID, asyncio.Task[None]] = {}
        self._mcp_locks: dict[UUID, asyncio.Lock] = {}
        super().__init__(
            base_url,
            worker_id=worker_id,
            endpoints=verification.endpoints,
            capabilities=capabilities,
            context=context,
            runtime_version=verification.release,
            headers={"Accept": "application/json"},
            timeout_seconds=float(kwargs.pop("timeout_seconds", 60.0)),
            **kwargs,
        )
        if self._client is not None and self._auth_password:
            # Even an injected transport (used by certification tests) must
            # carry the same native Basic Auth boundary as the owned client.
            self._client.auth = httpx.BasicAuth(self._auth_username, self._auth_password)
        self.verification = verification
        self.model_mapper = model_mapper or (lambda model_id: model_id)

    @staticmethod
    def _redact(value: str) -> str:
        return "[REDACTED]" if value else ""

    async def _get_client(self) -> httpx.AsyncClient:
        username = await _resolve_context_secret(
            self.context, "opencode_username", default=self._auth_username or "opencode"
        )
        password = await _resolve_context_secret(
            self.context, "opencode_password", default=self._auth_password
        )
        self._auth_username, self._auth_password = username, password
        if self._client is not None:
            self._client.auth = httpx.BasicAuth(username, password)
        if self._client is None and self._owned_client is None:
            self._owned_client = httpx.AsyncClient(
                base_url=self.base_url,
                auth=httpx.BasicAuth(username, password),
                headers=self.headers,
                timeout=httpx.Timeout(self.timeout_seconds, connect=min(self.timeout_seconds, 10.0)),
                follow_redirects=False,
            )
        return await super()._get_client()

    def _query(self, request: WorkerRunRequest) -> dict[str, str]:
        # The orchestrator and OpenCode runtime see the shared volume under
        # /workspace; Tool Service uses /opencode-workspace for the same
        # volume. OpenCode sessions use the existing runtime root, while the
        # signed tool grant confines file effects to the run UUID directory.
        # A task payload can never redirect the runtime.
        if not self.context.workspace_path:
            return {}
        runtime_root = str(
            self.context.metadata.get("opencode_runtime_workspace_root") or "/workspace"
        ).rstrip("/")
        return {"directory": runtime_root}

    def _endpoint(self, key: str) -> str:
        try:
            return self.verification.endpoints[key]
        except KeyError as exc:
            raise RuntimeError(f"OpenCode certified manifest has no {key!r} endpoint") from exc

    def _resolved_runtime_model_id(self, exact_model_id: str) -> str | None:
        """Map one governed model identity to OpenCode's provider/model form.

        The AIAT Model Profile may name a gateway alias without a provider
        prefix (for example, a LiteLLM deployment alias).  OpenCode requires
        a provider-qualified runtime ID.  Only the explicit mapper supplied
        by the control plane may translate between those namespaces; an
        unmapped alias must remain unavailable rather than guessing a
        provider from the current runtime configuration.
        """
        try:
            mapped = self.model_mapper(exact_model_id)
        except Exception:
            return None
        if not isinstance(mapped, str):
            return None
        provider, separator, model = mapped.partition("/")
        if (
            not separator
            or not provider.strip()
            or not model.strip()
            or not self.verification.validate_model_id(mapped)
        ):
            return None
        return mapped

    def _acceptance_runtime_run_id(self, request: WorkerRunRequest) -> str | None:
        return self._session_by_run.get(request.run_id)

    def _acceptance_metadata(self, request: WorkerRunRequest) -> dict[str, Any]:
        session_id = self._session_by_run.get(request.run_id)
        return {
            "opencode_session_id": session_id,
            "checkpoint_mode": self.verification.checkpoint_mode.value,
        } if session_id else {}

    async def health(self) -> WorkerHealth:
        try:
            client = await self._get_client()
            response = await client.get(self._endpoint("health"))
            response.raise_for_status()
            data = response.json() if response.content else {}
            return WorkerHealth(
                worker_id=self.worker_id,
                healthy=True,
                status=str(data.get("status", "healthy")) if isinstance(data, dict) else "healthy",
                runtime_version=self.runtime_version,
                adapter_version=self.adapter_api_version,
                details={"auth": "basic", "schema_sha256": self.verification.openapi_sha256},
            )
        except Exception as exc:
            return WorkerHealth(
                worker_id=self.worker_id,
                healthy=False,
                status="unreachable",
                runtime_version=self.runtime_version,
                adapter_version=self.adapter_api_version,
                details={"error": type(exc).__name__},
            )

    async def _schema_matches(self) -> bool:
        client = await self._get_client()
        response = await client.get(self._endpoint("openapi"))
        response.raise_for_status()
        document = response.json()
        if not isinstance(document, dict) or not isinstance(document.get("paths"), dict):
            return False
        canonical = json.dumps(_sanitize_openapi_value(document), sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(canonical).hexdigest() == self.verification.openapi_sha256

    async def readiness(self, request: WorkerRunRequest | None = None) -> WorkerReadiness:
        local = await BaseWorkerAdapter.readiness(self, request)
        if not local.ready:
            return local
        health = await self.health()
        blockers = list(local.blockers)
        if not health.healthy:
            blockers.append("OpenCode authenticated health check failed")
        try:
            schema_matches = await self._schema_matches()
        except Exception:
            schema_matches = False
        if not schema_matches:
            blockers.append("OpenCode live OpenAPI schema does not match the certified digest")
        if request is not None:
            if request.resolved_model_profile is None:
                blockers.append("OpenCode requires an AIAT-resolved ModelProfile")
            else:
                model_id = request.resolved_model_profile.exact_model_id
                if not model_id:
                    blockers.append("OpenCode requires an exact provider-qualified model ID")
                elif self._resolved_runtime_model_id(model_id) is None:
                    blockers.append(
                        "OpenCode requires a control-plane-resolved provider/model mapping"
                    )
        return WorkerReadiness(
            worker_id=self.worker_id,
            ready=not blockers,
            checks={"adapter_open": True, "authenticated_health": health.healthy, "schema_pinned": schema_matches},
            blockers=blockers,
        )

    async def _create_session(self, request: WorkerRunRequest) -> str:
        if request.run_id in self._cancel_requested:
            raise WorkerStartCancelled("OpenCode run was cancelled before session creation")
        existing = self._session_by_key.get(request.idempotency_key)
        if existing:
            return existing
        bridge_name = await self._configure_tool_bridge(request)
        client = await self._get_client()
        if request.run_id in self._cancel_requested:
            raise WorkerStartCancelled("OpenCode run was cancelled before session creation")
        # A persisted session ID may only come from the control-plane adapter
        # context (for restart reconciliation), never from task JSON or user
        # supplied runtime extensions.
        persisted = self.context.metadata.get("opencode_session_id")
        persisted_run_id = self.context.metadata.get("opencode_session_run_id")
        if persisted_run_id is not None and str(persisted_run_id) != str(request.run_id):
            persisted = None
        if isinstance(persisted, str) and re.fullmatch(r"ses[a-zA-Z0-9_-]+", persisted):
            path = self._endpoint("session_get").replace("{sessionID}", persisted)
            response = await client.get(path, params=self._query(request))
            if response.status_code == 200:
                self._session_by_key[request.idempotency_key] = persisted
                self._session_by_run[request.run_id] = persisted
                self._runtime_run_id_by_run[request.run_id] = persisted
                return persisted
        title = f"AIAT {request.task_type} {request.run_id} [{request.idempotency_key}]"
        # Reconcile a timed-out create response before issuing another POST.
        # The idempotency key is carried in the title and metadata because the
        # 1.17.13 session API has no idempotency header of its own.
        try:
            listed = await client.get(self._endpoint("session_list"), params=self._query(request))
            if listed.status_code == 200 and isinstance(listed.json(), list):
                for candidate in listed.json():
                    if isinstance(candidate, dict) and candidate.get("title") == title and str(candidate.get("id", "")).startswith("ses"):
                        session_id = str(candidate["id"])
                        self._session_by_key[request.idempotency_key] = session_id
                        self._session_by_run[request.run_id] = session_id
                        self._runtime_run_id_by_run[request.run_id] = session_id
                        return session_id
        except (httpx.HTTPError, ValueError):
            pass
        if request.run_id in self._cancel_requested:
            raise WorkerStartCancelled("OpenCode run was cancelled before session creation")
        payload: dict[str, Any] = {
            "title": title,
            "metadata": {
                "aiat_worker_run_id": str(request.run_id),
                "aiat_idempotency_key": request.idempotency_key,
                "aiat_worker_id": self.worker_id,
            },
            # OpenCode's native filesystem/shell/web tools are not an AIAT
            # tool bridge.  Start every session deny-by-default; a certified
            # run-scoped MCP bridge may be added by the immutable runtime
            # config and will still surface permission requests to AIAT.
            # OpenCode resolves the last matching permission rule.  Native
            # tools remain denied while the single run-scoped MCP facade is
            # explicitly allowed.
            "permission": [
                {"permission": "*", "pattern": "*", "action": "deny"},
                {
                    "permission": f"{bridge_name}_aiat_tool",
                    "pattern": "*",
                    "action": "allow",
                },
            ],
        }
        model_id = request.resolved_model_profile.exact_model_id if request.resolved_model_profile else None
        if model_id:
            mapped = self._resolved_runtime_model_id(model_id)
            if mapped is None:
                raise ValueError(
                    "OpenCode requires a control-plane-resolved provider/model mapping"
                )
            provider, separator, model = mapped.partition("/")
            payload["model"] = {"providerID": provider, "id": model, "variant": request.resolved_model_profile.version or ""}
        response = await client.post(self._endpoint("session_create"), params=self._query(request), json=payload)
        response.raise_for_status()
        data = response.json()
        session_id = str(data.get("id") or "") if isinstance(data, dict) else ""
        if not session_id.startswith("ses"):
            raise RuntimeError("OpenCode session.create returned no valid session ID")
        self._session_by_key[request.idempotency_key] = session_id
        self._session_by_run[request.run_id] = session_id
        self._runtime_run_id_by_run[request.run_id] = session_id
        return session_id

    async def _configure_tool_bridge(
        self,
        request: WorkerRunRequest,
        *,
        force_refresh: bool = False,
    ) -> str:
        """Install the fixed endpoint with a short-lived run capability.

        The runtime configuration cannot supply either the endpoint or the
        bearer token.  The latter remains in the server-side request only and
        never reaches task input, adapter configuration, events, or evidence.
        """
        lock = self._mcp_locks.setdefault(request.run_id, asyncio.Lock())
        async with lock:
            name = self._mcp_by_run.get(request.run_id)
            expires_at = self._mcp_grant_expires_at.get(request.run_id, 0)
            if (
                name is not None
                and not force_refresh
                and time.time() < expires_at - self._MCP_GRANT_REFRESH_LEEWAY_SECONDS
            ):
                return name

            if any(str(name).strip() for name in request.tool_grants):
                claim_fence = request.execution_claim_fence
                if not claim_fence.get("claim_owner") or int(
                    claim_fence.get("attempt_count") or 0
                ) < 1:
                    raise RuntimeError(
                        "OpenCode tool bridge requires a claimed Worker Run attempt: "
                        "tool grants were requested without an execution claim fence"
                    )

            # Re-posting the same MCP server name replaces its connection in
            # OpenCode, so its next request carries the newly issued grant
            # without changing the permission name pinned into the session.
            issued_at = int(time.time())
            signing_secret = await _resolve_context_secret(self.context, "tool_secret")
            execution_claim_fence = request.execution_claim_fence
            raw_company_id = request.extensions.get("company_id") if isinstance(request.extensions, dict) else None
            grant = issue_opencode_tool_grant(
                signing_secret,
                worker_id=self.worker_id,
                run_id=request.run_id,
                project_id=request.project_id,
                tool_names=request.tool_grants,
                claim_owner=execution_claim_fence.get("claim_owner"),
                attempt_count=int(execution_claim_fence.get("attempt_count") or 0),
                ttl_seconds=self._MCP_GRANT_TTL_SECONDS,
                now=issued_at,
                company_id=str(raw_company_id) if raw_company_id else None,
            )
            name = name or f"aiat-{request.run_id.hex}"
            client = await self._get_client()
            response = await client.post(
                self._endpoint("mcp_add"),
                params=self._query(request),
                json={
                    "name": name,
                    "config": {
                        "type": "remote",
                        "url": self._MCP_BRIDGE_URL,
                        "headers": {"X-AIAT-OpenCode-Grant": grant},
                        "oauth": False,
                        "enabled": True,
                        "timeout": 60_000,
                    },
                },
            )
            response.raise_for_status()
            for _ in range(60):
                status_response = await client.get(
                    self._endpoint("mcp_status"),
                    params=self._query(request),
                )
                status_response.raise_for_status()
                states = status_response.json()
                state = states.get(name) if isinstance(states, dict) else None
                if isinstance(state, dict) and state.get("status") == "connected":
                    break
                await asyncio.sleep(0.25)
            else:
                raise RuntimeError("OpenCode run-scoped MCP bridge did not connect")
            self._mcp_by_run[request.run_id] = name
            self._mcp_grant_expires_at[request.run_id] = float(
                issued_at + self._MCP_GRANT_TTL_SECONDS
            )
            return name

    def _ensure_mcp_grant_refresher(self, request: WorkerRunRequest) -> None:
        task = self._mcp_refresh_tasks.get(request.run_id)
        if task is None or task.done():
            self._mcp_refresh_tasks[request.run_id] = asyncio.create_task(
                self._refresh_mcp_grant(request),
                name=f"opencode-mcp-grant-{request.run_id}",
            )

    async def _refresh_mcp_grant(self, request: WorkerRunRequest) -> None:
        """Replace the OpenCode MCP connection before its grant can expire."""
        try:
            while request.run_id in self._mcp_by_run:
                expires_at = self._mcp_grant_expires_at.get(request.run_id)
                if expires_at is None:
                    return
                delay = max(
                    0.0,
                    expires_at - time.time() - self._MCP_GRANT_REFRESH_LEEWAY_SECONDS,
                )
                await asyncio.sleep(delay)
                await self._configure_tool_bridge(request, force_refresh=True)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Never log the token; retrying preserves a still-valid grant when
            # a transient OpenCode connection refresh fails.
            logger.warning(
                "opencode_mcp_grant_refresh_failed",
                extra={"run_id": str(request.run_id), "worker_id": self.worker_id},
            )
            await asyncio.sleep(self._MCP_GRANT_REFRESH_RETRY_SECONDS)
            if request.run_id in self._mcp_by_run:
                self._mcp_refresh_tasks[request.run_id] = asyncio.create_task(
                    self._refresh_mcp_grant(request),
                    name=f"opencode-mcp-grant-{request.run_id}",
                )

    async def _stop_mcp_grant_refresher(self, run_id: UUID) -> None:
        task = self._mcp_refresh_tasks.pop(run_id, None)
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self._mcp_by_run.pop(run_id, None)
        self._mcp_grant_expires_at.pop(run_id, None)
        self._mcp_locks.pop(run_id, None)

    async def start(self, request: WorkerRunRequest) -> Any:
        if request.run_id in self._cancel_requested or request.run_id in self._cancelled:
            raise WorkerStartCancelled("OpenCode run was cancelled before startup")
        existing = self._accepted_by_key.get(request.idempotency_key)
        if existing is not None:
            # Reuse the base acceptance path so the stored attempt fence is
            # checked before returning an earlier session for this run key.
            return await BaseWorkerAdapter.start(self, request)
        readiness = await self.readiness(request)
        if not readiness.ready:
            raise RuntimeError("; ".join(readiness.blockers))
        try:
            session_id = await self._create_session(request)
        except Exception:
            await self._stop_mcp_grant_refresher(request.run_id)
            raise
        if request.run_id in self._cancel_requested or request.run_id in self._cancelled:
            try:
                await self._discard_unaccepted_session(request, session_id)
            finally:
                await self._stop_mcp_grant_refresher(request.run_id)
            raise WorkerStartCancelled("OpenCode run was cancelled while creating its session")
        # BaseWorkerAdapter.start creates the task after emitting ACCEPTED;
        # the session map above lets the base hook include the runtime ID in
        # that first authoritative acceptance event.
        try:
            result = await BaseWorkerAdapter.start(self, request)
        except WorkerStartCancelled:
            try:
                await self._discard_unaccepted_session(request, session_id)
            finally:
                await self._stop_mcp_grant_refresher(request.run_id)
            raise
        except Exception:
            await self._stop_mcp_grant_refresher(request.run_id)
            raise
        self._accepted_by_key[request.idempotency_key] = result
        return result

    # Argument hints mirror the declared execute() kwargs of the governed
    # tool-service tools (tool_service/tools/opencode_workspace.py); names
    # without a hint fall back to "use the tool's declared arguments".
    _TOOL_ARGUMENT_HINTS = {
        "opencode.workspace_read": 'arguments: {"path": "<relative path>"}',
        "opencode.workspace_write": 'arguments: {"path": "<relative path>", "content": "<file content>"}',
        "opencode.workspace_pytest": 'arguments: {"path": "<relative Python test file>"}',
    }

    @classmethod
    def _tool_catalog_text(
        cls,
        tool_grants: list[str],
        *,
        mcp_tool_name: str = "aiat_tool",
    ) -> str:
        granted = list(dict.fromkeys(name.strip() for name in tool_grants if name and name.strip()))
        if not granted:
            return ""
        lines = [
            f"AIAT governed tools: to use a tool, call the MCP tool `{mcp_tool_name}` with "
            "`tool_name` set EXACTLY to one of these granted names and `arguments` set to "
            "a JSON object (not a string) matching the declared arguments; do not invent "
            "tool names.",
        ]
        for name in granted:
            hint = cls._TOOL_ARGUMENT_HINTS.get(name, "use the tool's declared arguments")
            lines.append(f"- `{name}` — {hint}")
        return "\n".join(lines)

    @classmethod
    def _prompt_text(cls, request: WorkerRunRequest) -> str:
        raw = request.task_input.get("prompt") or request.task_input.get("task")
        if isinstance(raw, str) and raw.strip():
            text = raw.strip()
        else:
            blocked = {"model", "model_id", "provider", "credentials", "api_key", "token", "secret", "password", "workspace_path"}

            def safe(value: Any, key: str = "") -> Any:
                if key.lower() in blocked or any(marker in key.lower() for marker in ("password", "secret", "token", "credential", "api_key")):
                    return "[REDACTED]"
                if isinstance(value, dict):
                    return {str(child_key): safe(child_value, str(child_key)) for child_key, child_value in value.items() if str(child_key).lower() not in blocked}
                if isinstance(value, list):
                    return [safe(item, key) for item in value]
                return value

            text = json.dumps(safe(request.task_input), sort_keys=True)
        catalog = cls._tool_catalog_text(
            request.tool_grants,
            mcp_tool_name=f"aiat-{request.run_id.hex}_aiat_tool",
        )
        return f"{text}\n\n{catalog}" if catalog else text

    async def _submit(self, request: WorkerRunRequest, session_id: str) -> bool:
        if request.run_id in self._cancel_requested or request.run_id in self._cancelled:
            return False
        if request.run_id in self._submitted:
            return True
        model_id = request.resolved_model_profile.exact_model_id if request.resolved_model_profile else ""
        mapped = self._resolved_runtime_model_id(model_id)
        if mapped is None:
            raise WorkerError(
                code="INVALID_MODEL_ID",
                message="OpenCode requires a control-plane-resolved provider/model mapping",
                category="policy",
            )
        provider, _, model = mapped.partition("/")
        body: dict[str, Any] = {
            "parts": [{"type": "text", "text": self._prompt_text(request)}],
            "model": {"providerID": provider, "modelID": model},
            "noReply": bool(request.task_input.get("no_reply", False)),
        }
        # Agent selection is part of the immutable adapter/run configuration;
        # task JSON cannot switch to an unreviewed OpenCode agent.
        agent = self.context.metadata.get("opencode_agent")
        if isinstance(agent, str) and agent.strip():
            body["agent"] = agent.strip()
        client = await self._get_client()
        # Keep the cancellation check after all setup awaits and immediately
        # before the only operation that can trigger model/provider work.
        if request.run_id in self._cancel_requested or request.run_id in self._cancelled:
            return False
        # Path parameters are immutable manifest paths; the only substitution
        # permitted is the server-issued session ID.
        path = self._endpoint("prompt_async").replace("{sessionID}", session_id)
        response = await client.post(path, params=self._query(request), json=body)
        if response.status_code not in {200, 204}:
            response.raise_for_status()
        self._submitted.add(request.run_id)
        return True

    @staticmethod
    def _event_key(raw: dict[str, Any]) -> str:
        event_id = raw.get("id")
        if event_id:
            return str(event_id)
        return hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    async def _emit_runtime_event(self, request: WorkerRunRequest, raw: dict[str, Any]) -> None:
        key = f"{request.run_id}:{self._event_key(raw)}"
        if key in self._seen_runtime_events:
            return
        self._seen_runtime_events.add(key)
        payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else raw
        event_type = str(payload.get("type") or "")
        props = payload.get("properties") if isinstance(payload.get("properties"), dict) else {}
        event_session_id = ""
        for key in ("sessionID", "sessionId", "session_id"):
            raw_session_id = props.get(key)
            if isinstance(raw_session_id, str) and raw_session_id.strip():
                event_session_id = raw_session_id.strip()
                break
        run_session_id = str(self._session_by_run.get(request.run_id) or "")
        # OpenCode's global event stream carries internal/auxiliary sessions
        # and other concurrent runs.  Their idle/error/permission events must
        # never drive this run's lifecycle.
        if event_session_id and run_session_id and event_session_id != run_session_id:
            return
        extensions = {"namespace": "opencode", "runtime_event_id": raw.get("id"), "event_type": event_type, "properties": props}
        if event_type == "permission.asked":
            permission_id = str(props.get("id") or "")
            permission = str(props.get("permission") or "opencode.permission")
            tool = WorkerToolRequest(
                run_id=request.run_id,
                tool_name=f"opencode.permission.{permission}",
                arguments={"permission_id": permission_id, "patterns": props.get("patterns", []), "metadata": props.get("metadata", {})},
                permission_scope=[permission],
                approval_required=True,
                idempotency_key=f"{request.idempotency_key}:permission:{permission_id}",
            )
            self._permission_by_run[request.run_id] = (str(props.get("sessionID") or self._session_by_run.get(request.run_id) or ""), permission_id)
            self._permission_by_request[tool.request_id] = self._permission_by_run[request.run_id]
            self._permission_request_ids[(request.run_id, permission_id)] = tool.request_id
            await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.TOOL_REQUEST, tool_request=tool, extensions=extensions))
        elif event_type == "permission.replied":
            permission_id = str(props.get("id") or props.get("permissionID") or "")
            request_id = self._permission_request_ids.get((request.run_id, permission_id))
            if request_id is not None:
                response_value = str(props.get("response") or props.get("action") or "reject")
                response = WorkerToolResponse(
                    request_id=request_id,
                    run_id=request.run_id,
                    tool_name=f"opencode.permission.{props.get('permission') or 'unknown'}",
                    success=response_value in {"once", "always", "allow", "approved"},
                    result=props,
                )
                await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.TOOL_RESPONSE, tool_response=response, extensions=extensions))
            else:
                await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.PROGRESS, progress={"message": "permission reply without a matching request", "phase": "permission"}, extensions=extensions))
        elif event_type == "session.error":
            if not run_session_id or event_session_id == run_session_id:
                message = props.get("error") if isinstance(props.get("error"), dict) else props
                await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.ERROR, error=WorkerError(code="OPENCODE_SESSION_ERROR", message=str(message)[:2000], retryable=True, category="runtime"), extensions=extensions))
                self._terminal_error[request.run_id] = True
        elif event_type == "session.idle":
            if run_session_id and event_session_id == run_session_id:
                self._idle[request.run_id] = True
                await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.PROGRESS, progress={"message": "OpenCode session idle", "phase": "idle"}, extensions=extensions))
        elif event_type in {"message.updated", "message.part.updated", "message.part.delta"}:
            self._idle[request.run_id] = False
            await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.PROGRESS, progress={"message": event_type, "phase": "message"}, extensions=extensions))
        elif event_type == "file.edited":
            self._idle[request.run_id] = False
            await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.PROGRESS, progress={"message": f"edited {props.get('file', '')}", "phase": "artifact"}, extensions=extensions))
        else:
            await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.PROGRESS, progress={"message": event_type or "unknown OpenCode event", "phase": "runtime"}, extensions=extensions))

    async def _consume_events(self, request: WorkerRunRequest) -> None:
        client = await self._get_client()
        endpoint = self._endpoint("events")
        while not self._stop_events.get(request.run_id, False):
            try:
                async with client.stream("GET", endpoint, headers={"Accept": "text/event-stream"}) as response:
                    response.raise_for_status()
                    data_lines: list[str] = []
                    async for line in response.aiter_lines():
                        if self._stop_events.get(request.run_id, False):
                            break
                        if line.startswith("data:"):
                            data_lines.append(line[5:].strip())
                        elif not line and data_lines:
                            try:
                                raw = json.loads("\n".join(data_lines))
                                if isinstance(raw, dict):
                                    await self._emit_runtime_event(request, raw)
                            except json.JSONDecodeError:
                                await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.AUDIT, audit={"action": "opencode.malformed_event", "actor": "adapter", "outcome": "rejected"}))
                            data_lines = []
                    if data_lines and not self._stop_events.get(request.run_id, False):
                        try:
                            raw = json.loads("\n".join(data_lines))
                            if isinstance(raw, dict):
                                await self._emit_runtime_event(request, raw)
                        except json.JSONDecodeError:
                            await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.AUDIT, audit={"action": "opencode.malformed_event", "actor": "adapter", "outcome": "rejected"}))
            except (httpx.HTTPError, asyncio.CancelledError):
                if self._stop_events.get(request.run_id, False):
                    break
                await asyncio.sleep(0.25)
            except Exception:
                if self._stop_events.get(request.run_id, False):
                    break
                await asyncio.sleep(0.25)
            # A closed HTTP response (especially a test transport) can
            # complete without yielding control.  Bound reconnect cadence so
            # the run poller and cancellation path cannot be starved.
            await asyncio.sleep(0.05)

    async def _messages(self, request: WorkerRunRequest, session_id: str) -> list[dict[str, Any]]:
        client = await self._get_client()
        path = self._endpoint("messages").replace("{sessionID}", session_id)
        response = await client.get(path, params=self._query(request))
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, list) else []

    async def _session_status(self, request: WorkerRunRequest, session_id: str) -> dict[str, Any] | None:
        client = await self._get_client()
        response = await client.get(self._endpoint("session_status"), params=self._query(request))
        if response.status_code >= 400:
            return None
        payload = response.json()
        status = payload.get(session_id) if isinstance(payload, dict) else None
        return status if isinstance(status, dict) else None

    async def reconcile(
        self,
        run_id: UUID,
        *,
        runtime_run_id: str | None = None,
    ) -> WorkerRuntimeStatus:
        """Look up an OpenCode session after the adapter process restarted.

        OpenCode exposes session existence and a bounded status map, but its
        REST ``idle`` state does not by itself prove that the AIAT result has
        been durably collected.  The reconciliation result therefore reports
        ``ACCEPTED`` for an idle session and never invents terminal success
        from that observation.  AIAT remains responsible for result/evidence
        settlement.
        """

        local = await BaseWorkerAdapter.reconcile(
            self,
            run_id,
            runtime_run_id=runtime_run_id,
        )
        session_id = runtime_run_id or local.runtime_run_id or self._session_by_run.get(run_id)
        if not session_id:
            return local
        if not re.fullmatch(r"ses[a-zA-Z0-9_-]+", str(session_id)):
            return WorkerRuntimeStatus(
                run_id=run_id,
                status="UNKNOWN",
                runtime_run_id=str(session_id),
                details={"reason": "invalid OpenCode session reference"},
            )

        session_id = str(session_id)
        self._session_by_run[run_id] = session_id
        self._runtime_run_id_by_run[run_id] = session_id
        request = WorkerRunRequest(
            run_id=run_id,
            idempotency_key=f"aiat-reconcile:{run_id}",
            worker_id=self.worker_id,
            task_type="runtime.reconcile",
        )
        try:
            client = await self._get_client()
            session_response = await client.get(
                self._endpoint("session_get").replace("{sessionID}", session_id),
                params=self._query(request),
            )
            if session_response.status_code == 404:
                return WorkerRuntimeStatus(
                    run_id=run_id,
                    status="UNKNOWN",
                    runtime_run_id=session_id,
                    details={"reason": "OpenCode session was not found", "session_present": False},
                )
            session_response.raise_for_status()
            session_payload = session_response.json() if session_response.content else {}
            status_payload = await self._session_status(request, session_id)
            native_status = ""
            status_source = "session_get"
            if isinstance(status_payload, dict):
                native_status = str(
                    status_payload.get("type")
                    or status_payload.get("status")
                    or ""
                ).strip().lower()
                if native_status:
                    status_source = "session_status"
            if not native_status and isinstance(session_payload, dict):
                native_status = str(
                    session_payload.get("type")
                    or session_payload.get("status")
                    or ""
                ).strip().lower()

            if native_status in {"busy", "working", "running", "retry", "pending", "queued"}:
                normalized = "RUNNING"
                terminal = False
            elif native_status in {"paused", "pausing"}:
                normalized = "PAUSED"
                terminal = False
            elif native_status in {"cancelled", "canceled", "aborted"}:
                normalized = "CANCELLED"
                terminal = True
            elif native_status in {"error", "failed", "failure"}:
                normalized = "FAILED"
                terminal = True
            elif native_status in {"idle", "completed", "complete", "done", "finished"}:
                normalized = "ACCEPTED"
                terminal = False
            else:
                normalized = "UNKNOWN"
                terminal = False

            details = {
                "source": status_source,
                "session_present": True,
                "native_status": native_status or None,
            }
            if normalized == "ACCEPTED":
                details["terminality"] = "not_proven_by_session_status"
            return WorkerRuntimeStatus(
                run_id=run_id,
                status=normalized,
                terminal=terminal,
                runtime_run_id=session_id,
                details=details,
            )
        except Exception as exc:
            return WorkerRuntimeStatus(
                run_id=run_id,
                status="UNKNOWN",
                runtime_run_id=session_id,
                details={"reason": "OpenCode runtime lookup failed", "error_type": type(exc).__name__},
            )

    async def _artifacts(self, request: WorkerRunRequest, session_id: str) -> list[Any]:
        artifacts = []
        workspace_root = self.context.workspace_path
        if not workspace_root:
            return artifacts
        root = Path(str(workspace_root)).resolve()
        run_root = (root / str(request.run_id)).resolve()
        try:
            run_root.relative_to(root)
        except ValueError:
            return artifacts
        from mas_core.worker_contract import ArtifactKind, WorkerArtifact
        if not run_root.is_dir():
            return artifacts

        # The run-scoped MCP tool writes through tool-service, outside
        # OpenCode's own process.  Its VCS diff can therefore omit those
        # files (and may report paths relative to /workspace), so enumerate
        # only this run's shared-volume directory.  Keep collection bounded
        # and reject symlinks/escapes before reading file contents.
        candidates: list[Path] = []
        for directory, child_directories, files in os.walk(run_root, followlinks=False):
            current = Path(directory)
            child_directories[:] = sorted(
                name for name in child_directories if not (current / name).is_symlink()
            )
            for name in sorted(files):
                candidate = current / name
                if candidate.is_symlink():
                    continue
                try:
                    resolved = candidate.resolve()
                    resolved.relative_to(run_root)
                except (OSError, ValueError):
                    continue
                if resolved.is_file():
                    candidates.append(resolved)
                    if len(candidates) > self._MAX_ARTIFACT_COUNT:
                        raise RuntimeError("OpenCode run exceeded the artifact count limit")

        total_bytes = 0
        for candidate in candidates:
            size_bytes = candidate.stat().st_size
            if size_bytes > self._MAX_ARTIFACT_BYTES:
                raise RuntimeError("OpenCode run produced an artifact over the size limit")
            total_bytes += size_bytes
            if total_bytes > self._MAX_TOTAL_ARTIFACT_BYTES:
                raise RuntimeError("OpenCode run exceeded the total artifact size limit")
            relative_path = candidate.relative_to(run_root)
            content = candidate.read_bytes()
            normalized_rel = relative_path.as_posix()
            artifact = WorkerArtifact(
                kind=ArtifactKind.FILE,
                name=normalized_rel,
                uri=normalized_rel,
                sha256=hashlib.sha256(content).hexdigest(),
                size_bytes=size_bytes,
                metadata={
                    "opencode_session_id": session_id,
                    "worker_run_id": str(request.run_id),
                },
            )
            artifacts.append(artifact)
            if self.context.artifact_registrar is not None:
                await self.context.artifact_registrar(
                    artifact,
                    claim_fence=request.execution_claim_fence,
                )
        return artifacts

    async def _cleanup_session(self, request: WorkerRunRequest, session_id: str) -> None:
        if not self.context.metadata.get("opencode_cleanup_sessions"):
            return
        client = await self._get_client()
        path = self._endpoint("session_delete").replace("{sessionID}", session_id)
        response = await client.delete(path, params=self._query(request))
        if response.status_code not in {200, 404}:
            response.raise_for_status()

    async def _discard_unaccepted_session(
        self,
        request: WorkerRunRequest,
        session_id: str,
    ) -> None:
        """Stop and remove a session that never crossed adapter acceptance."""
        abort_error: Exception | None = None
        try:
            await self._abort_cancelled_session(request, session_id)
        except Exception as exc:
            abort_error = exc
        try:
            client = await self._get_client()
            path = self._endpoint("session_delete").replace("{sessionID}", session_id)
            response = await client.delete(path, params=self._query(request))
            if response.status_code not in {200, 204, 404}:
                response.raise_for_status()
        except Exception as exc:
            if abort_error is not None:
                raise exc from abort_error
            raise
        if self._session_by_run.get(request.run_id) == session_id:
            self._session_by_run.pop(request.run_id, None)
        if self._session_by_key.get(request.idempotency_key) == session_id:
            self._session_by_key.pop(request.idempotency_key, None)
        self._session_announced.discard(request.run_id)
        self._permission_by_run.pop(request.run_id, None)

    async def _execute(self, request: WorkerRunRequest) -> Any:
        if request.run_id in self._cancel_requested or request.run_id in self._cancelled:
            return self._cancelled_result(request)
        try:
            session_id = self._session_by_run.get(request.run_id) or await self._create_session(request)
        except WorkerStartCancelled:
            return self._cancelled_result(request)
        if request.run_id in self._cancel_requested or request.run_id in self._cancelled:
            await self._abort_cancelled_session(request, session_id)
            await self._stop_mcp_grant_refresher(request.run_id)
            await self._cleanup_session(request, session_id)
            return self._cancelled_result(request, session_id)
        # A restart/retry may reuse a known session.  Ensure that path also
        # recreates the refresher if the previous task was interrupted.
        try:
            await self._configure_tool_bridge(request)
        except Exception:
            await self._stop_mcp_grant_refresher(request.run_id)
            raise
        if request.run_id in self._cancel_requested or request.run_id in self._cancelled:
            await self._abort_cancelled_session(request, session_id)
            await self._stop_mcp_grant_refresher(request.run_id)
            await self._cleanup_session(request, session_id)
            return self._cancelled_result(request, session_id)
        self._ensure_mcp_grant_refresher(request)
        self._idle[request.run_id] = False
        self._terminal_error[request.run_id] = False
        self._stop_events[request.run_id] = False
        self._permission_by_run.setdefault(request.run_id, (session_id, ""))
        await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.STARTED, extensions={"namespace": "opencode", "session_id": session_id}))
        if request.run_id not in self._session_announced:
            self._session_announced.add(request.run_id)
            await self._emit(WorkerEvent(protocol=self._protocol(), run_id=request.run_id, worker_id=self.worker_id, event_type=EventType.PROGRESS, progress={"message": "OpenCode session created", "phase": "session"}, extensions={"namespace": "opencode", "session_id": session_id, "event_type": "session.created"}))
        self._event_tasks[request.run_id] = asyncio.create_task(self._consume_events(request), name=f"opencode-events-{request.run_id}")
        started = time.monotonic()
        idle_since: float | None = None
        try:
            submitted = await self._submit(request, session_id)
            if not submitted:
                await self._abort_cancelled_session(request, session_id)
                return self._cancelled_result(request, session_id)
            while True:
                if request.run_id in self._cancelled or request.run_id in self._cancel_requested:
                    return WorkerResult(run_id=request.run_id, worker_id=self.worker_id, success=False, error=WorkerError(code="CANCELLED", message="OpenCode session aborted by AIAT", retryable=False, terminal=True, category="cancellation"), replay_metadata={"opencode_session_id": session_id, "checkpoint_mode": self.verification.checkpoint_mode.value})
                if self._terminal_error.get(request.run_id):
                    return WorkerResult(run_id=request.run_id, worker_id=self.worker_id, success=False, error=WorkerError(code="OPENCODE_SESSION_ERROR", message="OpenCode reported a session error", retryable=True, category="runtime"), replay_metadata={"opencode_session_id": session_id, "checkpoint_mode": self.verification.checkpoint_mode.value})
                messages = await self._messages(request, session_id)
                self._last_messages[request.run_id] = messages
                status = await self._session_status(request, session_id)
                status_type = (
                    str(status.get("type") or status.get("status") or "").strip().lower()
                    if isinstance(status, dict)
                    else ""
                )
                if status is not None:
                    self._idle[request.run_id] = status_type == "idle"
                idle_confirmed = status_type == "idle" or (
                    status is None and self._idle.get(request.run_id) is True
                )
                if idle_confirmed:
                    if idle_since is None:
                        idle_since = time.monotonic()
                else:
                    idle_since = None
                if (
                    idle_confirmed
                    and idle_since is not None
                    and time.monotonic() - idle_since >= 0.5
                    and time.monotonic() - started >= 0.5
                ):
                    output_parts: list[str] = []
                    prompt_tokens = completion_tokens = total_tokens = 0
                    cost_usd = 0.0
                    for item in messages:
                        info = item.get("info") if isinstance(item, dict) else {}
                        if isinstance(info, dict) and info.get("role") == "assistant":
                            tokens = info.get("tokens") if isinstance(info.get("tokens"), dict) else {}
                            prompt_tokens += int(tokens.get("input") or tokens.get("prompt") or info.get("prompt_tokens") or 0)
                            completion_tokens += int(tokens.get("output") or tokens.get("completion") or info.get("completion_tokens") or 0)
                            total_tokens += int(tokens.get("total") or info.get("total_tokens") or 0)
                            cost_usd += float(info.get("cost") or info.get("cost_usd") or 0)
                            for part in item.get("parts") or []:
                                if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                                    output_parts.append(part["text"])
                    artifacts = await self._artifacts(request, session_id)
                    return WorkerResult(run_id=request.run_id, worker_id=self.worker_id, success=True, output="\n".join(output_parts), artifacts=artifacts, usage=WorkerUsage(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=total_tokens, cost_usd=cost_usd, exact_model_id=request.resolved_model_profile.exact_model_id if request.resolved_model_profile else None, provider=(
                        request.resolved_model_profile.exact_model_id.split("/", 1)[0]
                        if request.resolved_model_profile
                        and request.resolved_model_profile.exact_model_id
                        and "/" in request.resolved_model_profile.exact_model_id
                        else (self.provider_id if request.resolved_model_profile and request.resolved_model_profile.exact_model_id else None)
                    ), duration_ms=(time.monotonic() - started) * 1000), replay_metadata={"opencode_session_id": session_id, "opencode_release": self.verification.release, "schema_sha256": self.verification.openapi_sha256, "checkpoint_mode": self.verification.checkpoint_mode.value})
                if request.timeout_seconds and time.monotonic() - started > request.timeout_seconds:
                    raise TimeoutError("OpenCode run exceeded adapter timeout")
                await asyncio.sleep(0.5)
        finally:
            self._stop_events[request.run_id] = True
            task = self._event_tasks.pop(request.run_id, None)
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            await self._stop_mcp_grant_refresher(request.run_id)
            await self._cleanup_session(request, session_id)

    def _cancelled_result(
        self,
        request: WorkerRunRequest,
        session_id: str | None = None,
    ) -> WorkerResult:
        replay_metadata: dict[str, Any] = {
            "checkpoint_mode": self.verification.checkpoint_mode.value,
        }
        if session_id:
            replay_metadata["opencode_session_id"] = session_id
        return WorkerResult(
            run_id=request.run_id,
            worker_id=self.worker_id,
            success=False,
            error=WorkerError(
                code="CANCELLED",
                message="OpenCode session aborted by AIAT",
                retryable=False,
                terminal=True,
                category="cancellation",
            ),
            replay_metadata=replay_metadata,
        )

    async def _abort_cancelled_session(
        self,
        request: WorkerRunRequest,
        session_id: str,
    ) -> None:
        client = await self._get_client()
        path = self._endpoint("abort").replace("{sessionID}", session_id)
        response = await client.post(path, params=self._query(request))
        if response.status_code not in {200, 204, 404}:
            response.raise_for_status()

    async def cancel(self, request: WorkerCancellation) -> CancelReceipt:
        if not self._cancellation_matches_active_attempt(request):
            return _stale_cancel_receipt(self, request)
        if self._terminal_status.get(request.run_id) is not None:
            return await BaseWorkerAdapter.cancel(self, request)
        # Publish cancellation intent before any network await so session
        # creation/bridge setup cannot race ahead into prompt submission.
        self._cancel_requested.add(request.run_id)
        self._cancelled.add(request.run_id)
        session_id = self._session_by_run.get(request.run_id) or request.runtime_run_id
        if session_id is not None and not re.fullmatch(r"ses[a-zA-Z0-9_-]+", session_id):
            return CancelReceipt(
                run_id=request.run_id,
                accepted=False,
                terminal=False,
                runtime_status="UNKNOWN",
                adapter_id=self.worker_id,
                requested_at=request.requested_at,
                idempotency_key=cancel_idempotency_key(request.run_id),
                details={"reason": "invalid OpenCode runtime binding for cancellation"},
            )
        if session_id:
            request._runtime_run_id = session_id
            self._session_by_run[request.run_id] = session_id
            self._runtime_run_id_by_run[request.run_id] = session_id
            client = await self._get_client()
            path = self._endpoint("abort").replace("{sessionID}", session_id)
            try:
                response = await client.post(path, params=self._query(WorkerRunRequest(run_id=request.run_id, idempotency_key="cancel", worker_id=self.worker_id, task_type="cancel")))
                response.raise_for_status()
            except httpx.HTTPError:
                if not request.force:
                    raise
            await self._stop_mcp_grant_refresher(request.run_id)
        return await BaseWorkerAdapter.cancel(self, request)

    async def deliver_tool_response(self, response: Any) -> None:
        await super().deliver_tool_response(response)
        session_id, permission_id = self._permission_by_request.get(
            response.request_id,
            self._permission_by_run.get(response.run_id, ("", "")),
        )
        if not session_id or not permission_id:
            return
        client = await self._get_client()
        path = self._endpoint("permission_reply").replace("{sessionID}", session_id).replace("{permissionID}", permission_id)
        await client.post(path, json={"response": "once" if response.success else "reject"})

    async def close(self) -> None:
        self._stop_events.update({run_id: True for run_id in self._event_tasks})
        await asyncio.gather(
            *(self._stop_mcp_grant_refresher(run_id) for run_id in list(self._mcp_refresh_tasks)),
            return_exceptions=True,
        )
        await super().close()
        if self._owned_client is not None:
            await self._owned_client.aclose()
            self._owned_client = None


# Builtin first-party agent classes that declare themselves as a process
# transport "entrypoint" in worker manifests (e.g. research_worker:
# WorkerAgent). They are in-process team-runner agents, not executables:
# exec'ing the bare class name can never work. Such workers are executed
# in-process by NativeWorkerAdapter instead — explicitly, never as a
# silent conformance skip: the agent's real think loop runs, with tools
# mediated by the tool service when one is configured.
_BUILTIN_AGENT_ENTRYPOINTS: dict[str, tuple[str, str]] = {
    "WorkerAgent": ("mas_core.agent_runtime.worker", "worker"),
    "AdminAgent": ("mas_core.agent_runtime.admin", "admin"),
}


def _builtin_agent_adapter(
    entrypoint: str,
    *,
    worker_id: str,
    config: dict[str, Any],
    context: AdapterContext | None,
) -> NativeWorkerAdapter:
    module_name, role_value = _BUILTIN_AGENT_ENTRYPOINTS[entrypoint]
    agent_class = _load_certified_callable(f"{module_name}:{entrypoint}")

    async def _run_builtin_agent(request: WorkerRunRequest, _adapter: NativeWorkerAdapter) -> Any:
        from uuid import NAMESPACE_URL, uuid5

        from mas_core.agent_runtime.config import AgentConfig
        from mas_core.protocols.enums import AgentRole
        from mas_core.worker_contract.adapters import (
            WorkerToolResponseCancelled,
            WorkerToolResponseTimeout,
        )

        # Tools are executed only through the controller-mediated path used
        # by the other native adapters: ``adapter.request_tool`` emits a
        # WorkerToolRequest, the controller checks grants/claim fence and
        # the effect ledger, then invokes ``context.tool_dispatcher`` (which
        # builds the tool-service ``_aiat_context`` claim). A bare direct
        # ToolServiceClient carries no worker-run claim and is rejected.
        # Offline/fixture runs without a configured tool service (and no
        # dispatcher) keep the graceful executor-absent behaviour.
        tool_url = str(
            config.get("tool_service_url") or os.environ.get("TOOL_SERVICE_URL") or ""
        ).strip()
        dispatcher = getattr(context, "tool_dispatcher", None) if context is not None else None
        tool_executor = None
        tool_call_counter = [0]
        # A successful mediated file_write is provisional artifact evidence:
        # the controller re-verifies integrity and promotes it into
        # result.artifacts, and its OUTPUT_EMPTY gate backstops any write
        # that does not survive promotion. Tracking it here only keeps this
        # adapter from failing a coding run whose evidence is the written
        # file rather than final reply text.
        artifact_tool_succeeded = [False]
        if tool_url or dispatcher is not None:

            async def _mediated_tool_execute(tool_name: str, tool_kwargs: dict[str, Any]) -> Any:
                tool_call_counter[0] += 1
                tool_request = WorkerToolRequest(
                    run_id=request.run_id,
                    tool_name=tool_name,
                    arguments=dict(tool_kwargs),
                    permission_scope=[tool_name],
                    approval_required=False,
                    idempotency_key=str(
                        uuid5(
                            NAMESPACE_URL,
                            f"aiat:builtin:{worker_id}:{request.run_id}:{tool_name}:"
                            f"{tool_call_counter[0]}:"
                            f"{json.dumps(tool_kwargs, sort_keys=True, default=str)}",
                        )
                    ),
                )
                tool_request._execution_claim_fence = dict(request.execution_claim_fence)
                try:
                    response = await _adapter.request_tool(
                        tool_request,
                        timeout_seconds=30.0,
                    )
                except WorkerToolResponseTimeout:
                    return {
                        "error": "AIAT did not return a mediated tool response before timeout",
                        "error_code": "TOOL_RESPONSE_TIMEOUT",
                    }
                if response.success:
                    if tool_name == "file_write":
                        artifact_tool_succeeded[0] = True
                    return response.result
                error = response.error
                return {
                    "error": error.message if error is not None else "tool mediation failed",
                    "error_code": error.code if error is not None else "TOOL_MEDIATION_FAILED",
                }

            tool_executor = _mediated_tool_execute
        # Derive snapshot attribution up front: every failure below (secret
        # resolution, agent construction, think(), post-think parsing) must
        # return a FAILED result carrying this usage, or the controller
        # rejects it with MODEL_USAGE_ATTRIBUTION_MISMATCH (observed null)
        # instead of the provider error. The snapshot identity comes from
        # the request's resolved model profile -- the same reference the
        # controller validates against its resolution snapshot.
        resolved_model = getattr(request, "resolved_model_profile", None)
        exact_model = (
            str(getattr(resolved_model, "exact_model_id", "") or "")
            if resolved_model is not None
            else ""
        )
        provider_id = (
            str(getattr(resolved_model, "provider_id", "") or "")
            if resolved_model is not None
            else ""
        ) or "litellm"
        usage = {
            "provider": provider_id,
            "exact_model_id": exact_model or "omniroute-coding",
        }

        def _attributed_failure(exc: Exception) -> dict[str, Any]:
            from mas_core.llm_gateway.client import (
                RETRYABLE_LLM_STATUS_CODES,
                LLMGatewayError,
            )

            if isinstance(exc, LLMGatewayError):
                status_code = int(exc.status_code)
                retryable = status_code in RETRYABLE_LLM_STATUS_CODES or status_code == 0
            else:
                retryable = True
            return {
                "success": False,
                "output": "",
                "usage": usage,
                "error": {
                    "code": "MODEL_PROVIDER_ERROR",
                    "message": str(exc) or type(exc).__name__,
                    "retryable": retryable,
                    "category": "provider",
                    "cause_type": type(exc).__name__,
                },
            }

        def _log_failure(exc: Exception) -> None:
            logger.info(
                "builtin_agent_execution_failed worker_id=%s cause_type=%s",
                worker_id,
                type(exc).__name__,
            )

        try:
            agent_secret = (
                _resolve_context_secret_sync(
                    context,
                    "agent_secret",
                    "AGENT_TOKEN_SECRET",
                    "environment:agent_secret",
                    "environment:AGENT_TOKEN_SECRET",
                )
                or os.environ.get("AGENT_TOKEN_SECRET", "")
                or "builtin-worker"
            )
        except (asyncio.CancelledError, WorkerToolResponseCancelled):
            raise
        except Exception as exc:
            _log_failure(exc)
            return _attributed_failure(exc)
        try:
            # Conformance/certification probes exercise the adapter contract
            # (health/readiness/accept/execute/terminal event), not research
            # capability. Bound their think loop to the probe shape -- one
            # direct reply for the universal echo, one granted tool round
            # plus a reply for a versioned case -- so a slow model cannot
            # burn the whole probe timeout retrying denied tools. Normal
            # dispatch keeps the AgentConfig default.
            is_conformance_probe = request.task_type == "conformance.echo" or bool(
                (getattr(context, "metadata", None) or {}).get("certification")
            )
            agent_config = AgentConfig(
                agent_id=str(config.get("agent_id") or worker_id),
                team_id=str(config.get("team_id") or os.environ.get("AIAT_TEAM_ID") or ""),
                agent_role=AgentRole(role_value),
                agent_secret=agent_secret,
                tool_names=[str(item) for item in (request.tool_grants or ())],
                llm_model=exact_model or str(config.get("default_model") or config.get("llm_model") or "auto"),
                **({"max_think_iterations": 2} if is_conformance_probe else {}),
            )
            agent = agent_class(agent_config, tool_executor=tool_executor)
            # Offer only tools granted to this run. ``tool_names`` above is
            # merely an additive catalog hint: AgentBase still exposes the
            # full manifest/policy catalog (dozens of tools), but mediation
            # denies every ungranted call (TOOL_NOT_GRANTED in dispatch,
            # CONFORMANCE_TOOL_DENIED in the probe), so offering them only
            # invites denied retries that each cost a full LLM completion.
            # The system-prompt catalog is rebuilt to match, otherwise the
            # prompt still advertises tools this run may not call.
            granted_tool_names = {str(item) for item in (request.tool_grants or ())}
            offered_tools = [
                definition
                for definition in agent.available_tool_definitions()
                if definition.function.name in granted_tool_names
            ]
            system_prompt = str(getattr(agent, "_system_prompt", "") or "")
            base_system_prompt = system_prompt.split("\n\n## Runtime Tool Catalog", 1)[0]
            if offered_tools:
                from mas_core.agent_runtime.tool_catalog import tool_catalog_prompt

                system_prompt = (
                    f"{base_system_prompt.rstrip()}\n\n{tool_catalog_prompt(offered_tools)}"
                )
            else:
                system_prompt = (
                    f"{base_system_prompt.rstrip()}\n\n"
                    "No tools are granted for this run; answer directly without tool calls."
                )
            task_input = request.task_input if isinstance(request.task_input, Mapping) else {}
            prompt_parts = [
                str(task_input.get("prompt") or task_input.get("task") or task_input.get("query") or ""),
                str(task_input.get("instructions") or ""),
            ]
            prompt = "\n".join(part for part in prompt_parts if part) or json.dumps(
                dict(task_input), sort_keys=True
            )
        except (asyncio.CancelledError, WorkerToolResponseCancelled):
            raise
        except Exception as exc:
            _log_failure(exc)
            return _attributed_failure(exc)
        logger.info(
            "builtin_agent_in_process_execution worker_id=%s entrypoint=%s task_type=%s",
            worker_id,
            entrypoint,
            request.task_type,
        )
        try:
            messages = await agent.think(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                tools=offered_tools,
            )
        except (asyncio.CancelledError, WorkerToolResponseCancelled):
            raise
        except Exception as exc:
            _log_failure(exc)
            return _attributed_failure(exc)
        output = ""
        try:
            for message in reversed(messages):
                if message.get("role") == "assistant" and message.get("content"):
                    output = str(message["content"])
                    break
        except (asyncio.CancelledError, WorkerToolResponseCancelled):
            raise
        except Exception as exc:
            _log_failure(exc)
            return _attributed_failure(exc)
        # An exhausted think loop can end with no assistant text at all
        # (every iteration spent on tool calls that returned nothing
        # usable). That is not a completed task: report a retryable
        # OUTPUT_EMPTY failure instead of an empty success. A mediated
        # file_write exempts the run provisionally (see above); the
        # controller's gate makes the final call once artifacts attach.
        if not output.strip() and not artifact_tool_succeeded[0]:
            return {
                "success": False,
                "output": output,
                "usage": usage,
                "error": {
                    "code": "OUTPUT_EMPTY",
                    "message": "worker completed with empty output and no artifacts",
                    "retryable": True,
                    "category": "output",
                },
            }
        return {
            "success": True,
            "output": output,
            "usage": usage,
        }

    return NativeWorkerAdapter(
        _run_builtin_agent,
        worker_id=worker_id,
        context=context,
        runtime_version=config.get("runtime_version"),
    )


def adapter_for_transport(
    transport: str,
    *,
    worker_id: str,
    config: dict[str, Any],
    context: AdapterContext | None = None,
) -> BaseWorkerAdapter:
    """Construct only a certified transport adapter from explicit config."""

    normalized = transport.lower()
    if normalized == "process":
        if not config.get("command"):
            entrypoint = str(config.get("entrypoint") or "")
            if entrypoint in _BUILTIN_AGENT_ENTRYPOINTS:
                return _builtin_agent_adapter(
                    entrypoint, worker_id=worker_id, config=config, context=context
                )
        return ProcessAdapter(config.get("command") or [config.get("entrypoint", "worker")], worker_id=worker_id, context=context, cwd=config.get("cwd"), environment=config.get("environment"))
    if normalized in {"wasmtime", "wasm"}:
        return WasmtimeAdapter(
            str(config["module_path"]),
            module_sha256=str(config["module_sha256"]),
            worker_id=worker_id,
            wasmtime_binary=str(config.get("wasmtime_binary") or "wasmtime"),
            arguments=tuple(config.get("arguments") or ()),
            cwd=config.get("cwd"),
            environment=config.get("environment"),
            context=context,
            runtime_version=config.get("runtime_version"),
        )
    if normalized == "http":
        return HTTPAdapter(config["base_url"], worker_id=worker_id, context=context, endpoints=config.get("endpoints"), headers=config.get("headers"))
    if normalized == "mcp":
        mcp = MCPHTTPClient(
            base_url=config["base_url"],
            endpoints=dict(config.get("endpoints") or {}),
            headers=config.get("headers"),
        )
        return MCPAdapter(mcp, worker_id=worker_id, context=context)
    if normalized == "oci":
        raw_profile = str(config.get("sandbox_profile") or "").strip().lower()
        if raw_profile == "firecracker" and bool(config.get("legacy_direct_firecracker", False)):
            return FirecrackerAdapter(
                worker_id=worker_id,
                context=context,
                launcher=str(config.get("launcher") or "aiat-firecracker-launcher"),
                kernel_path=str(config["kernel_path"]),
                kernel_sha256=str(config["kernel_sha256"]),
                rootfs_path=str(config["rootfs_path"]),
                rootfs_sha256=str(config["rootfs_sha256"]),
                artifact_dir=str(config["artifact_dir"]),
                network_mode=str(config.get("network_mode") or "egress-deny-all"),
                egress_allowlist=tuple(config.get("egress_allowlist") or ()),
                vcpu_count=int(config.get("vcpu_count", 1)),
                memory_mib=int(config.get("memory_mib", 512)),
                pids_limit=int(config.get("pids_limit", 256)),
                disk_limit_mb=int(config.get("disk_limit_mb", 1024)),
                output_limit_bytes=int(config.get("output_limit_bytes", 4 * 1024 * 1024)),
                wall_clock_seconds=int(config.get("wall_clock_seconds", 300)),
                secret_refs=tuple(config.get("secret_refs") or ()),
                runtime_version=config.get("runtime_version"),
            )
        sandbox_class = canonical_sandbox_class(raw_profile)
        # ``firecracker`` is a read-compatible historical alias for the
        # canonical vm_isolated policy class.  Direct launcher execution is
        # available only through the explicit legacy compatibility switch.
        canonical_profile = "vm_isolated" if raw_profile == "firecracker" else sandbox_class
        execution_policy = config.get("execution_policy")
        trusted_worker = (
            isinstance(execution_policy, Mapping)
            and execution_policy.get("trust") == "trusted"
            and execution_policy.get("minimum_isolation") in {None, "trusted"}
        )
        if canonical_profile == "trusted" and not trusted_worker:
            raise ValueError(
                "trusted OCI execution requires an immutable trusted execution policy"
            )
        sandbox_runtime = str(
            config.get("sandbox_runtime")
            or required_runtime_for_sandbox(canonical_profile)
        )
        return OCIAdapter(
            config["image"],
            worker_id=worker_id,
            context=context,
            launcher=config.get("launcher", "docker"),
            sandbox_profile=canonical_profile,
            sandbox_runtime=sandbox_runtime,
            trusted_worker=trusted_worker,
            memory_limit=config.get("memory_limit", "512m"),
            cpu_limit=config.get("cpu_limit", "1.0"),
            pids_limit=int(config.get("pids_limit", 256)),
            cwd=config.get("cwd"),
            environment=config.get("environment"),
            bidirectional_tool_protocol=config.get("bidirectional_tool_protocol", False),
            tool_response_timeout_seconds=float(config.get("tool_response_timeout_seconds", 30.0)),
            runtime_version=config.get("runtime_version"),
        )
    if normalized in {"aiat_gateway", "gateway"}:
        from mas_core.llm_gateway.models import LLMConfig

        api_key = ""
        if context is not None:
            # Sync fast path; async resolvers defer to GatewayWorkerAdapter.start.
            api_key = _resolve_context_secret_sync(
                context, "llm_api_key", "LLM_API_KEY", "environment:llm_api_key", "environment:LLM_API_KEY"
            ) or ""
        gateway_config = LLMConfig(
            gateway_url=str(config.get("gateway_url") or "http://litellm:4000"),
            default_model=str(config.get("default_model") or "auto"),
            api_key=str(api_key),
            backend=str(config.get("backend") or "litellm"),
            timeout_s=float(config.get("timeout_s", 120.0)),
            max_retries=int(config.get("max_retries", 3)),
        )
        return GatewayWorkerAdapter(
            worker_id=worker_id,
            provider_id=str(config.get("provider_id") or "litellm"),
            gateway_config=gateway_config,
            context=context,
            runtime_version=config.get("runtime_version"),
        )
    if normalized in {"openhands", "openhands_agent_server"}:
        from mas_core.worker_registry.openhands_agent_server_adapter import (
            OpenHandsAgentServerAdapter,
            OpenHandsInterfaceVerification,
        )

        report = config.get("interface_verification")
        report_ref = config.get("interface_verification_ref")
        # Unlike the isolated certification factory, the normal runtime path
        # is activation-scoped.  An inline mapping is caller-controlled data
        # and could simply set ``approved=true`` without a steward record.  A
        # production adapter may therefore consume only the repository's
        # canonical, committed interface-verification report.  This mirrors
        # the OpenCode adapter's committed-fixture rule and keeps approval
        # evidence outside ordinary worker request/configuration input.
        if report is not None:
            raise ValueError(
                "OpenHands transport requires interface_verification_ref; inline approval claims are not trusted"
            )
        if not report_ref:
            raise ValueError("OpenHands transport requires pinned interface verification evidence")
        report = _resolve_openhands_interface_report(report_ref)
        verification = OpenHandsInterfaceVerification.from_report(report)
        return OpenHandsAgentServerAdapter(
            verification,
            base_url=str(config.get("base_url") or ""),
            worker_id=worker_id,
            context=context,
            timeout_seconds=float(config.get("timeout_seconds", 60.0)),
        )
    if normalized in {"native", "langgraph", "crewai"}:
        reference = str(config.get("implementation_ref") or config.get("entrypoint") or "")
        worker = _framework_runner(
            _load_certified_callable(reference),
            call_style=str(config.get("call_style") or "request_adapter"),
        )
        adapter_type = {
            "native": NativeWorkerAdapter,
            "langgraph": LangGraphAdapter,
            "crewai": CrewAIAdapter,
        }[normalized]
        return adapter_type(worker, worker_id=worker_id, context=context)
    raise ValueError(f"transport {transport!r} requires a runtime-specific certified client")
