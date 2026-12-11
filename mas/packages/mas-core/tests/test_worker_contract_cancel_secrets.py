"""Wave-2 hardening: typed cancel receipts and secret-lease narrowing."""

from __future__ import annotations

import asyncio
import dataclasses
from datetime import UTC, datetime, timedelta

import pytest

from mas_core.worker_contract.adapters import (
    AdapterContext,
    BaseWorkerAdapter,
    CancelReceipt,
    SecretLeaseRef,
    cancel_idempotency_key,
    normalize_cancel_receipt,
)
from mas_core.worker_contract.controller import WorkerRunController
from mas_core.worker_contract.models import (
    WorkerCancellation,
    WorkerCancellationReceipt,
    WorkerResult,
    WorkerRunRequest,
)


class _BlockingAdapter(BaseWorkerAdapter):
    runtime_type = "cancel-secrets-test"

    def __init__(self, worker_id: str = "cancel-secrets-worker") -> None:
        super().__init__(worker_id=worker_id)
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def _execute(self, request: WorkerRunRequest) -> WorkerResult:
        self.started.set()
        await self.release.wait()
        return WorkerResult(run_id=request.run_id, worker_id=request.worker_id, success=True)


def _request(worker_id: str = "cancel-secrets-worker") -> WorkerRunRequest:
    return WorkerRunRequest(worker_id=worker_id, task_type="test", idempotency_key=f"keys-{worker_id}")


@pytest.mark.asyncio
async def test_force_cancel_returns_typed_receipt_with_stable_idempotency_key() -> None:
    adapter = _BlockingAdapter()
    request = _request()
    try:
        await adapter.start(request)
        await asyncio.wait_for(adapter.started.wait(), timeout=1)
        cancellation = WorkerCancellation(
            run_id=request.run_id, reason="stop", requested_by="operator", force=True
        )
        receipt = await adapter.cancel(cancellation)

        assert isinstance(receipt, CancelReceipt)
        assert isinstance(receipt, WorkerCancellationReceipt)
        assert receipt.run_id == request.run_id
        assert receipt.adapter_id == "cancel-secrets-worker"
        assert receipt.requested_at == cancellation.requested_at
        assert receipt.acknowledged is True
        assert receipt.accepted is True
        assert receipt.terminal is True
        assert receipt.terminal_state == "CANCELLED"
        assert receipt.terminal_reason
        assert receipt.idempotency_key == cancel_idempotency_key(request.run_id)
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_cancel_unknown_run_returns_acknowledged_receipt_instead_of_raising() -> None:
    adapter = _BlockingAdapter()
    try:
        receipt = await adapter.cancel(
            WorkerCancellation(run_id=_request().run_id, reason="stop", requested_by="operator")
        )
    finally:
        await adapter.close()

    assert isinstance(receipt, CancelReceipt)
    assert receipt.acknowledged is True
    assert receipt.terminal is False
    assert receipt.runtime_status == "UNKNOWN"
    assert receipt.terminal_reason == "runtime task is not present in this adapter process"
    assert receipt.idempotency_key.startswith("worker-cancel:")


@pytest.mark.asyncio
async def test_cancel_already_terminal_run_returns_acknowledged_terminal_receipt() -> None:
    adapter = _BlockingAdapter()
    request = _request()
    try:
        await adapter.start(request)
        await asyncio.wait_for(adapter.started.wait(), timeout=1)
        first = await adapter.cancel(
            WorkerCancellation(run_id=request.run_id, reason="stop", requested_by="operator", force=True)
        )
        assert first.terminal_state == "CANCELLED"

        again = await adapter.cancel(
            WorkerCancellation(run_id=request.run_id, reason="stop again", requested_by="operator", force=True)
        )
        assert again.acknowledged is True
        assert again.terminal is True
        assert again.terminal_state == "CANCELLED"
        assert again.terminal_reason == "runtime already terminal"
        assert again.idempotency_key == first.idempotency_key
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_controller_settles_terminal_cancel_idempotently() -> None:
    controller = WorkerRunController()
    request = _request("controller-cancel-worker")
    await controller.create_run(request)
    for target in ("VALIDATING", "READY", "DISPATCHING", "RUNNING"):
        current = str((await controller.get_run(request.run_id))["state"])
        await controller.transition(request.run_id, target, expected=current)

    class TerminalAdapter:
        capabilities = _BlockingAdapter("x").capabilities
        worker_id = "controller-cancel-worker"

        async def cancel(self, cancellation: WorkerCancellation) -> CancelReceipt:
            return CancelReceipt(
                run_id=cancellation.run_id,
                accepted=True,
                terminal=True,
                runtime_status="CANCELLED",
                adapter_id=self.worker_id,
                requested_at=cancellation.requested_at,
                idempotency_key=cancel_idempotency_key(cancellation.run_id),
                terminal_state="CANCELLED",
                terminal_reason="runtime terminated",
            )

    first = await controller.cancel(
        request.run_id, TerminalAdapter(), reason="stop", requested_by="operator"  # type: ignore[arg-type]
    )
    duplicate = await controller.cancel(
        request.run_id, TerminalAdapter(), reason="stop again", requested_by="operator"  # type: ignore[arg-type]
    )

    assert first is not None and first["state"] == "CANCELLED"
    assert duplicate is not None and duplicate["state"] == "CANCELLED"
    assert (await controller.get_run(request.run_id))["state"] == "CANCELLED"


@pytest.mark.asyncio
async def test_controller_normalizes_legacy_receipt_and_dict_results() -> None:
    legacy = WorkerCancellationReceipt(
        run_id=_request().run_id, accepted=True, terminal=True, runtime_status="CANCELLED"
    )
    upgraded = normalize_cancel_receipt(
        legacy, adapter_id="adapter-1", requested_at=legacy.acknowledged_at, idempotency_key="k"
    )
    assert isinstance(upgraded, CancelReceipt)
    assert upgraded is not None and upgraded.adapter_id == "adapter-1"
    assert upgraded.terminal_state == "CANCELLED"

    from_dict = normalize_cancel_receipt({"run_id": str(legacy.run_id), "accepted": True, "terminal": True, "runtime_status": "CANCELLED"})
    assert from_dict is not None and from_dict.acknowledged is True
    assert normalize_cancel_receipt(None) is None


def test_context_carries_lease_refs_only_no_raw_secret_values() -> None:
    lease = SecretLeaseRef(
        lease_id="lease/provider-key",
        purpose="llm.provider_key",
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    context = AdapterContext(
        secret_leases=[lease],
        secret_resolver=lambda ref: "canary-raw-secret-value",
    )

    assert context.secrets == {}
    assert context.secret_leases == (lease,)
    assert "canary-raw-secret-value" not in repr(context)
    for dataclass_field in dataclasses.fields(context):
        value = getattr(context, dataclass_field.name)
        if dataclass_field.name == "secret_resolver":
            continue
        assert "canary-raw-secret-value" not in repr(value)


@pytest.mark.asyncio
async def test_secret_value_resolves_only_at_execution_boundary() -> None:
    lease = SecretLeaseRef(lease_id="lease/tool", purpose="tool.signing_secret")
    context = AdapterContext(secret_leases=(lease,), secret_resolver=lambda ref: "resolved-value")

    assert await context.resolve_secret("tool.signing_secret") == "resolved-value"
    assert context.secret_lease("lease/tool") == lease

    expired = SecretLeaseRef(
        lease_id="lease/old", purpose="old", expires_at=datetime.now(UTC) - timedelta(seconds=1)
    )
    expired_context = AdapterContext(secret_leases=(expired,), secret_resolver=lambda ref: "x")
    with pytest.raises(ValueError, match="expired"):
        await expired_context.resolve_secret(expired)

    with pytest.raises(ValueError):
        SecretLeaseRef(lease_id="has whitespace", purpose="p")
    with pytest.raises(ValueError):
        SecretLeaseRef(lease_id="lease/x", purpose=" ")


def test_deprecated_raw_secrets_still_construct_with_warning() -> None:
    with pytest.warns(DeprecationWarning, match="secrets is deprecated"):
        context = AdapterContext(secrets={"k": "v"})
    assert context.secrets == {"k": "v"}
    assert "v" not in repr(context)
