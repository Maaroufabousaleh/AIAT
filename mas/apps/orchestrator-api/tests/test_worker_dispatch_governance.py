"""Company grant and budget-settlement coverage for worker dispatch."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

WORKER_ID = UUID("00000000-0000-4000-a000-000000000701")
PROJECT_ID = UUID("00000000-0000-4000-a000-000000000702")
COMPANY_ID = UUID("00000000-0000-4000-a000-000000000703")


def _lineaged_shell(worker_id, adapter_id, transport, config, *, shell_id=None, status="active"):
    from mas_core.worker_registry.execution_lineage import (
        SHELL_EXECUTION_LINEAGE_KEY,
        build_worker_execution_config_snapshot,
        worker_execution_config_snapshot_sha256,
        worker_shell_content_hash,
    )

    shell_id = shell_id or uuid4()
    snapshot = build_worker_execution_config_snapshot(transport, config)
    shell = {
        "id": shell_id,
        "worker_id": worker_id,
        "version": "fixture-shell-v1",
        "identity_json": {"worker_id": str(worker_id)},
        "capabilities_json": {},
        "permissions_json": {},
        "model_mode": "none",
        "status": status,
        "provenance_json": {
            "runtime_adapter_id": str(adapter_id),
            "runtime_adapter": {
                "id": str(adapter_id),
                "version": "fixture-adapter-v1",
                "adapter_type": transport,
                "transport_type": transport,
                "runtime_api_version": None,
                "implementation_ref": config.get("implementation_ref"),
                "content_hash": "fixture-adapter-content-hash",
            },
            SHELL_EXECUTION_LINEAGE_KEY: {
                "sha256": worker_execution_config_snapshot_sha256(snapshot),
                "snapshot": snapshot,
            },
        },
    }
    shell["content_hash"] = worker_shell_content_hash(shell)
    return shell


@pytest.mark.anyio
async def test_worker_heartbeat_requires_and_forwards_attempt_fence(monkeypatch) -> None:
    import orchestrator_api.main as main

    run_id = uuid4()
    storage = SimpleNamespace(
        heartbeat_worker_run=AsyncMock(return_value={"id": run_id, "state": "RUNNING"})
    )
    monkeypatch.setattr(main, "_storage", lambda: storage)
    service_request = SimpleNamespace(state=SimpleNamespace(aiat_auth_principal="service"))

    result = await main.heartbeat_worker_run(
        run_id,
        {"owner": "executor-a", "attempt_count": 3, "lease_seconds": 45},
        service_request,
    )

    assert result["state"] == "RUNNING"
    storage.heartbeat_worker_run.assert_awaited_once_with(
        run_id,
        owner="executor-a",
        attempt_count=3,
        lease_seconds=45,
    )

    with pytest.raises(main.HTTPException) as missing_fence:
        await main.heartbeat_worker_run(
            run_id,
            {"owner": "executor-a"},
            service_request,
        )
    assert missing_fence.value.status_code == 422

    with pytest.raises(main.HTTPException) as denied_worker:
        await main.heartbeat_worker_run(
            run_id,
            {"owner": "executor-a", "attempt_count": 3},
            SimpleNamespace(state=SimpleNamespace(aiat_auth_principal="worker")),
        )
    assert denied_worker.value.status_code == 403
    storage.heartbeat_worker_run.assert_awaited_once()


@pytest.mark.anyio
async def test_worker_tool_dispatch_forwards_only_controller_owned_claim_fence(monkeypatch) -> None:
    import orchestrator_api.main as main

    from mas_core.worker_contract import WorkerToolRequest

    run_id = uuid4()
    worker_id = uuid4()
    storage = SimpleNamespace(
        get_worker_run=AsyncMock(
            return_value={
                "id": run_id,
                "project_id": PROJECT_ID,
                "request_json": {"budget": {"max_cost_usd": 0.25}},
            }
        )
    )
    captured: dict[str, object] = {}

    class ToolService:
        async def request(self, method, path, body, *, timeout):
            captured.update({"method": method, "path": path, "body": body, "timeout": timeout})
            return {"success": True, "result": {"ok": True}}

    monkeypatch.setattr(main, "_tool_service_client", lambda: ToolService())
    tool_request = WorkerToolRequest(
        run_id=run_id,
        tool_name="workspace.read_file",
        arguments={"path": "README.md"},
        permission_scope=["workspace.read"],
        idempotency_key="read-readme",
    )
    tool_request._execution_claim_fence = {
        "claim_owner": "host-a",
        "attempt_count": 5,
    }

    response = await main._worker_tool_dispatcher(
        storage,
        {"id": worker_id, "team_id": "engineering"},
    )(tool_request)

    body = captured["body"]
    assert response.success is True
    assert isinstance(body, dict)
    assert body["claim_owner"] == "host-a"
    assert body["claim_attempt_count"] == 5
    assert "execution_claim_fence" not in body


@pytest.mark.asyncio
async def test_queued_run_stops_adapter_when_attempt_heartbeat_is_lost(monkeypatch) -> None:
    import asyncio

    import orchestrator_api.main as main

    run_id = uuid4()
    cancelled = asyncio.Event()
    cancellation_requests = []

    async def mark_cancelled(request):
        cancellation_requests.append(request)
        cancelled.set()

    adapter = SimpleNamespace(cancel=AsyncMock(side_effect=mark_cancelled))

    class Controller:
        async def execute(self, *_args, **_kwargs):
            await asyncio.wait_for(cancelled.wait(), timeout=1)
            return SimpleNamespace(state="CANCELLED", result=None)

    storage = SimpleNamespace(
        heartbeat_worker_run=AsyncMock(return_value=None),
        get_worker_run=AsyncMock(return_value={"id": run_id, "state": "RUNNING"}),
    )
    original_sleep = asyncio.sleep

    async def immediate_sleep(_delay):
        await original_sleep(0)

    monkeypatch.setattr(main.asyncio, "sleep", immediate_sleep)
    monkeypatch.setattr(main.app.state, "worker_run_tasks", set(), raising=False)

    await main._execute_queued_worker_run(
        controller=Controller(),
        request=SimpleNamespace(),
        adapter=adapter,
        worker={"id": uuid4()},
        storage=storage,
        model_resolution_snapshot_id=None,
        lease_seconds=30,
        canonical_run_id=run_id,
        attempt_count=4,
    )

    adapter.cancel.assert_awaited_once()
    assert cancellation_requests[0].execution_claim_fence == {
        "claim_owner": f"orchestrator-background:{run_id}",
        "attempt_count": 4,
    }
    storage.heartbeat_worker_run.assert_awaited_once_with(
        run_id,
        owner=f"orchestrator-background:{run_id}",
        attempt_count=4,
        lease_seconds=30,
    )


class _InlineClaimStorage:
    """Minimal dispatch storage (defined before _DispatchStorage below)."""

    def __init__(self) -> None:
        self.fail_at = None
        self.reservations: list[dict[str, object]] = []
        self.settlements: list[dict[str, object]] = []
        self.snapshots: list[dict[str, object]] = []
        self.created_run_ids: set[object] = set()
        self.attach_calls: list[dict[str, object]] = []
        self.runs: dict[object, dict[str, object]] = {}
        self.claim_calls: list[dict[str, object]] = []
        self.heartbeat_calls: list[dict[str, object]] = []

    async def get_worker(self, worker_id):
        if worker_id != WORKER_ID:
            return None
        return {"id": WORKER_ID, "status": "ACTIVE", "model_mode": "none", "adapter_config": {}}

    async def create_model_resolution_snapshot(self, **kwargs):
        self.snapshots.append(kwargs)
        return None

    async def reserve_budget(self, **kwargs):
        reservation = {"id": uuid4(), **kwargs}
        self.reservations.append(reservation)
        return reservation

    async def attach_budget_reservations_to_run(self, reservation_ids, *, run_id):
        self.attach_calls.append({"reservation_ids": list(reservation_ids), "run_id": run_id})

    async def settle_budget_reservation(self, reservation_id, *, state, amount=None, metadata=None):
        self.settlements.append(
            {"reservation_id": reservation_id, "state": state, "amount": amount, "metadata": metadata}
        )

    async def create_worker_run(self, **kwargs):
        if self.fail_at == "create":
            raise RuntimeError("create failed")
        self.created_run_ids.add(kwargs["run_id"])
        result = {"id": kwargs["run_id"], "state": "QUEUED"}
        row: dict[str, object] = {
            "id": kwargs["run_id"],
            "state": kwargs.get("state", "CREATED"),
            "attempt_count": 0,
            "claim_owner": None,
            "lease_expires_at": None,
        }
        self.runs[kwargs["run_id"]] = row
        return {**result, "state": row["state"]}

    async def claim_worker_run(self, *, owner, lease_seconds=300, run_id=None):
        self.claim_calls.append({"owner": owner, "lease_seconds": lease_seconds, "run_id": run_id})
        row = self.runs[run_id]
        row.update(
            state="CLAIMED",
            claim_owner=owner,
            attempt_count=int(row["attempt_count"]) + 1,  # type: ignore[arg-type]
            lease_expires_at=datetime.now(UTC) + timedelta(seconds=lease_seconds),
        )
        return dict(row)

    async def get_worker_run(self, run_id):
        row = self.runs.get(run_id)
        return dict(row) if row is not None else None

    async def heartbeat_worker_run(self, run_id, *, owner, attempt_count, lease_seconds=300):
        self.heartbeat_calls.append(
            {"run_id": run_id, "owner": owner, "attempt_count": attempt_count}
        )
        return await self.get_worker_run(run_id)


def _inline_recording_controller(captured: dict[str, object]):
    import mas_core.worker_contract as worker_contract

    class RecordingController:
        def __init__(self, *, storage) -> None:
            self.storage = storage

        async def execute(self, request, _adapter, **_kwargs):
            captured["request"] = request
            captured["row"] = await self.storage.get_worker_run(request.run_id)
            return worker_contract.WorkerRunOutcome(
                run_id=request.run_id,
                state="SUCCEEDED",
                result=worker_contract.WorkerResult(
                    run_id=request.run_id,
                    worker_id=request.worker_id,
                    success=True,
                ),
            )

    return RecordingController


@pytest.mark.asyncio
async def test_inline_dispatch_with_tool_grants_claims_run_before_execute(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    storage = _InlineClaimStorage()
    _patch_storage(storage)
    captured: dict[str, object] = {}
    monkeypatch.setattr(worker_contract, "WorkerRunController", _inline_recording_controller(captured))
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="inline-claim-with-grants",
            task_type="test.run",
            tool_grants=["repo.read"],
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    assert result["dispatch_mode"] == "inline"
    assert len(storage.claim_calls) == 1
    assert storage.claim_calls[0]["owner"].startswith("orchestrator-inline:")
    row = captured["row"]
    assert isinstance(row, dict)
    assert row["attempt_count"] >= 1
    assert str(row["claim_owner"]).startswith("orchestrator-inline:")
    assert row["lease_expires_at"] is not None


@pytest.mark.anyio
async def test_inline_dispatch_without_tool_grants_does_not_claim(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    storage = _InlineClaimStorage()
    _patch_storage(storage)
    captured: dict[str, object] = {}
    monkeypatch.setattr(worker_contract, "WorkerRunController", _inline_recording_controller(captured))
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="inline-no-grants-no-claim",
            task_type="test.run",
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    assert storage.claim_calls == []
    assert storage.runs == {}


class _DeclaredToolsInlineClaimStorage(_InlineClaimStorage):
    """Inline-claim storage whose worker declares tools via capabilities.

    Mirrors a flow-dispatched builtin worker (e.g. research.collect): the
    dispatch request carries no tool_grants, but the worker's capability
    declares required_tools seeded from its manifest.
    """

    def __init__(self, required_tools: list[str]) -> None:
        super().__init__()
        self.capability_id = uuid4()
        self.required_tools = required_tools

    async def get_worker(self, worker_id):
        if worker_id != WORKER_ID:
            return None
        return {
            "id": WORKER_ID,
            "status": "ACTIVE",
            "model_mode": "none",
            "adapter_config": {},
            "capability_ids": [self.capability_id],
        }

    async def get_capability(self, capability_id):
        if capability_id != self.capability_id:
            return None
        return {"id": capability_id, "required_tools": list(self.required_tools)}

    async def list_capabilities(self):
        return [
            {
                "id": self.capability_id,
                "name": "research.fetch",
                "required_tools": list(self.required_tools),
                "input_schema": None,
            }
        ]


@pytest.mark.asyncio
async def test_flow_style_inline_dispatch_with_declared_tools_claims_before_execute(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    storage = _DeclaredToolsInlineClaimStorage(["web_search"])
    _patch_storage(storage)
    captured: dict[str, object] = {}
    monkeypatch.setattr(worker_contract, "WorkerRunController", _inline_recording_controller(captured))
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="flow-inline-declared-tools",
            task_type="research.collect",
            flow_id=uuid4(),
            flow_instance_id=uuid4(),
            flow_node_execution_id=1,
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    assert result["dispatch_mode"] == "inline"
    assert len(storage.claim_calls) == 1
    assert storage.claim_calls[0]["owner"].startswith("orchestrator-inline:")
    row = captured["row"]
    assert isinstance(row, dict)
    # Durable COMPLETED tool-effect completion requires a non-empty claim
    # owner and attempt_count >= 1 (storage.complete_worker_tool_effect);
    # both must already hold while the worker executes.
    assert row["attempt_count"] >= 1
    assert str(row["claim_owner"]).startswith("orchestrator-inline:")
    assert row["lease_expires_at"] is not None


@pytest.mark.asyncio
async def test_inline_dispatch_with_tool_free_capabilities_does_not_claim(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    storage = _DeclaredToolsInlineClaimStorage([])
    _patch_storage(storage)
    captured: dict[str, object] = {}
    monkeypatch.setattr(worker_contract, "WorkerRunController", _inline_recording_controller(captured))
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="inline-declared-no-tools",
            task_type="test.run",
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    assert storage.claim_calls == []
    assert storage.runs == {}


@pytest.mark.asyncio
async def test_flow_style_dispatch_unions_declared_web_tools_into_executed_request(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    # research_worker.yaml declares these required_tools; a flow task node
    # carries no policy grants (TaskNodePolicy.tool_grants defaults to ()),
    # so the executed request must gain them from the capability manifest.
    declared = ["web_search", "web_fetch", "document.get_latest", "blob.upload"]
    storage = _DeclaredToolsInlineClaimStorage(declared)
    _patch_storage(storage)
    captured: dict[str, object] = {}
    monkeypatch.setattr(worker_contract, "WorkerRunController", _inline_recording_controller(captured))
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="flow-declared-web-grants",
            task_type="research.collect",
            flow_id=uuid4(),
            flow_instance_id=uuid4(),
            flow_node_execution_id=1,
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    assert len(storage.claim_calls) == 1
    executed = captured["request"]
    assert {"web_search", "web_fetch"} <= set(executed.tool_grants)
    assert set(executed.tool_grants) == set(declared)


@pytest.mark.asyncio
async def test_report_style_dispatch_grants_stay_within_declared_tools(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    # coding_worker.yaml (opencode-phase0b-coding) declares these
    # required_tools, including file_write (the research template report
    # node's mediated artifact write); document.create_draft is not among
    # them.  An explicit policy grant is preserved alongside -- never
    # instead of -- the declared set.
    declared = [
        "opencode.workspace_read",
        "opencode.workspace_write",
        "opencode.workspace_pytest",
        "blob.upload",
        "file_write",
    ]
    explicit = ["file_write"]
    storage = _DeclaredToolsInlineClaimStorage(declared)
    _patch_storage(storage)
    captured: dict[str, object] = {}
    monkeypatch.setattr(worker_contract, "WorkerRunController", _inline_recording_controller(captured))
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="report-declared-grants",
            task_type="research.report",
            tool_grants=explicit,
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    executed = captured["request"]
    effective = set(executed.tool_grants)
    assert effective == set(declared) | set(explicit)
    assert effective - set(explicit) <= set(declared)
    assert "blob.upload" in effective
    assert "document.create_draft" not in effective


@pytest.mark.asyncio
async def test_shipped_coding_manifest_declares_file_write_for_report_dispatch(monkeypatch) -> None:
    """The research template's report node writes via mediated file_write.

    The report worker in that flow is the coding worker.  Dispatch unions
    explicit grants with capability-declared tools, and the tool service
    provisions per-worker grants from the same declared set at activation,
    so file_write must be declared on the coding capability -- an explicit
    flow-node grant alone fails the tool-service registry gate.  The
    research (collect) worker's output contract is inline flow context, so
    it deliberately does not declare file_write.
    """
    import orchestrator_api.main as main
    import yaml

    import mas_core.worker_contract as worker_contract

    workers_dir = Path(__file__).resolve().parents[3] / "workers"

    def declared_tools(manifest_name: str) -> set[str]:
        manifest = yaml.safe_load((workers_dir / manifest_name).read_text())
        assert isinstance(manifest, dict)
        tools: set[str] = set()
        for capability in manifest.get("capabilities") or []:
            tools.update(str(tool) for tool in capability.get("required_tools") or [])
        return tools

    coding_declared = declared_tools("coding_worker.yaml")
    assert "file_write" in coding_declared
    # Registration-time role policy admits the declared grant for a worker.
    main._validate_worker_tool_grants(
        sorted(coding_declared), role_value="worker", team_id="dept_qa"
    )
    assert "file_write" not in declared_tools("research_worker.yaml")

    storage = _DeclaredToolsInlineClaimStorage(sorted(coding_declared))
    _patch_storage(storage)
    captured: dict[str, object] = {}
    monkeypatch.setattr(worker_contract, "WorkerRunController", _inline_recording_controller(captured))
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    # Flow-node dispatch shape: template policy carries no tool_grants.
    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="report-declared-file-write",
            task_type="document.write",
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    executed = captured["request"]
    assert "file_write" in set(executed.tool_grants)


@pytest.mark.asyncio
async def test_dispatch_without_declared_web_tools_grants_no_web_tools(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    storage = _DeclaredToolsInlineClaimStorage(["time_now"])
    _patch_storage(storage)
    captured: dict[str, object] = {}
    monkeypatch.setattr(worker_contract, "WorkerRunController", _inline_recording_controller(captured))
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="declared-no-web-tools",
            task_type="research.collect",
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    executed = captured["request"]
    # Unioning never invents grants: only the declared tool is granted, so
    # an undeclared web_search call still fails the controller gate.
    assert set(executed.tool_grants) == {"time_now"}
    assert "web_search" not in executed.tool_grants
    assert "web_fetch" not in executed.tool_grants


@pytest.mark.asyncio
async def test_inline_claimed_run_cancels_execution_when_heartbeat_lost(monkeypatch) -> None:
    import asyncio

    import orchestrator_api.main as main

    run_id = uuid4()
    interrupted = asyncio.Event()
    adapter = SimpleNamespace(cancel=AsyncMock())

    class Controller:
        async def execute(self, *_args, **_kwargs):
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                interrupted.set()
                raise
            return SimpleNamespace(state="SUCCEEDED", result=None)  # pragma: no cover

    storage = SimpleNamespace(
        heartbeat_worker_run=AsyncMock(return_value=None),
        get_worker_run=AsyncMock(return_value={"id": run_id, "state": "RUNNING"}),
    )
    original_sleep = asyncio.sleep

    async def immediate_sleep(_delay):
        await original_sleep(0)

    monkeypatch.setattr(main.asyncio, "sleep", immediate_sleep)

    outcome = await main._execute_inline_claimed_worker_run(
        controller=Controller(),
        request=SimpleNamespace(worker_id=str(WORKER_ID)),
        adapter=adapter,
        worker={"id": WORKER_ID},
        storage=storage,
        model_resolution_snapshot_id=None,
        lease_seconds=30,
        canonical_run_id=run_id,
        attempt_count=2,
    )

    assert interrupted.is_set()
    assert outcome.state == "RUNNING"
    adapter.cancel.assert_awaited_once()
    assert adapter.cancel.await_args.args[0].execution_claim_fence == {
        "claim_owner": f"orchestrator-inline:{run_id}",
        "attempt_count": 2,
    }
    storage.heartbeat_worker_run.assert_awaited_once_with(
        run_id,
        owner=f"orchestrator-inline:{run_id}",
        attempt_count=2,
        lease_seconds=30,
    )


def test_model_override_expiry_normalizes_serialized_values_and_fails_closed() -> None:
    import orchestrator_api.main as main

    reference = datetime(2026, 1, 1, tzinfo=UTC)
    assert main._model_override_is_expired(None, now=reference) is False
    assert main._model_override_is_expired(reference - timedelta(seconds=1), now=reference) is True
    assert main._model_override_is_expired("2025-12-31T23:59:59Z", now=reference) is True
    assert main._model_override_is_expired("2026-01-01T00:00:01+00:00", now=reference) is False
    assert main._model_override_is_expired("not-a-timestamp", now=reference) is True
    assert main._model_override_is_expired(object(), now=reference) is True


def test_opencode_model_identity_uses_only_catalogued_gateway_aliases() -> None:
    import orchestrator_api.main as main

    assert main._governed_opencode_model_mapper("omniroute-coding") == "aiat/omniroute-coding"
    assert main._governed_opencode_model_mapper("unknown-unqualified-alias") is None


@pytest.mark.anyio
async def test_certified_opencode_adapter_receives_catalogue_model_mapper(monkeypatch) -> None:
    import orchestrator_api.main as main

    from mas_core.worker_registry import runtime_adapters

    worker_id = uuid4()
    adapter_id = uuid4()
    shell_id = uuid4()
    runtime_config = {
        "base_url": "http://opencode-runtime:4096",
        "interface_verification": {"report_id": "test"},
        "auth_password_env": "AIAT_TEST_OPENCODE_PASSWORD",
    }

    class Storage:
        async def get_runtime_adapter(self, requested_id):
            assert requested_id == adapter_id
            return {
                "id": adapter_id,
                "worker_id": worker_id,
                "version": "fixture-adapter-v1",
                "adapter_type": "opencode",
                "status": "active",
                "conformance_status": "passed",
                "transport_type": "opencode",
                "runtime_api_version": None,
                "implementation_ref": None,
                "content_hash": "fixture-adapter-content-hash",
                "capabilities_json": {},
            }

        async def get_worker_shell_version(self, requested_id):
            assert requested_id == shell_id
            return _lineaged_shell(worker_id, adapter_id, "opencode", runtime_config, shell_id=shell_id)

    class CapturingOpenCodeAdapter:
        def __init__(self, _verification, *, model_mapper, **_kwargs):
            self.model_mapper = model_mapper

    monkeypatch.setattr(
        runtime_adapters.OpenCodeInterfaceVerification,
        "from_report",
        staticmethod(lambda _configured: object()),
    )
    monkeypatch.setattr(runtime_adapters, "OpenCodeAdapter", CapturingOpenCodeAdapter)
    monkeypatch.setattr(main, "_worker_adapter_runtimes", {})
    monkeypatch.setenv("AIAT_TEST_OPENCODE_PASSWORD", "test-runtime-password")
    monkeypatch.setenv("TOOL_SECRET", "test-tool-secret")

    adapter = await main._certified_worker_adapter(
        Storage(),
        {
            "id": worker_id,
            "active_adapter_id": adapter_id,
            "active_shell_version_id": shell_id,
            "adapter_config": runtime_config,
        },
    )

    assert adapter is not None
    assert adapter.model_mapper("omniroute-coding") == "aiat/omniroute-coding"
    assert adapter.model_mapper("unknown-unqualified-alias") is None


@pytest.mark.anyio
async def test_candidate_shell_values_accept_persisted_row_shape() -> None:
    """Regression: certify passes the raw skill_bundle_candidates row.

    The shell builder compared the DB adapter row against a top-level
    ``adapter`` dict that persisted rows do not carry (identity lives in
    ``evidence_json.candidate_record.adapter``), so every non-first-party
    certification failed with "identity changed before shell certification".
    """
    import orchestrator_api.main as main

    worker_id = uuid4()
    adapter_id = uuid4()
    bundle_id = uuid4()
    candidate_id = uuid4()
    content_hash = "c" * 64
    adapter_row = {
        "id": adapter_id,
        "worker_id": worker_id,
        "version": "1.0.0",
        "adapter_type": "external_worker",
        "transport_type": "opencode",
        "runtime_api_version": None,
        "implementation_ref": "opencode",
        "content_hash": content_hash,
        "capabilities_json": {},
    }

    class Storage:
        async def get_runtime_adapter(self, requested_id):
            return adapter_row

        async def get_skill_bundle(self, requested_id):
            return {"id": bundle_id, "worker_id": worker_id}

        async def get_external_provenance_by_worker(self, requested_id):
            from datetime import UTC, datetime

            return {
                "id": uuid4(),
                "worker_id": worker_id,
                "canonical_source_repository": "https://github.com/anomalyco/opencode",
                "created_at": datetime.now(UTC),
            }

    candidate_row = {
        "id": candidate_id,
        "worker_id": worker_id,
        "skill_bundle_id": bundle_id,
        "adapter_id": adapter_id,
        "evidence_json": {
            "candidate_record": {
                "candidate_id": str(candidate_id),
                "adapter": {
                    "adapter_id": str(adapter_id),
                    "version": "1.0.0",
                    "transport_type": "opencode",
                    "implementation_ref": "opencode",
                    "content_hash": content_hash,
                },
                "bundle": {"bundle_id": str(bundle_id)},
            }
        },
    }
    values = await main._candidate_worker_shell_values(
        Storage(),
        worker={
            "id": worker_id,
            "name": "coding_worker",
            "adapter_config": {},
            "sandbox_profile": "sandboxed",
            "model_mode": "aiat_gateway",
        },
        candidate=candidate_row,
        execution_config_snapshot={"transport_type": "opencode"},
    )

    assert values["provenance_json"]["candidate_id"] == str(candidate_id)
    assert values["provenance_json"]["skill_bundle_id"] == str(bundle_id)
    assert values["provenance_json"]["runtime_adapter"]["content_hash"] == content_hash
    external = values["provenance_json"]["external_provenance"]
    assert isinstance(external["id"], str)
    assert isinstance(external["created_at"], str)


@pytest.mark.anyio
async def test_certified_adapter_uses_superseded_run_shell_snapshot_not_current_worker_config(
    monkeypatch,
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_registry.runtime_adapters as runtime_adapters

    worker_id = uuid4()
    adapter_id = uuid4()
    shell_id = uuid4()
    pinned_config = {"implementation_ref": "pinned.module:worker", "workspace_path": "/pinned"}
    captured: dict[str, object] = {}

    class CapturedAdapter:
        runtime_type = "native"

        def close(self):
            return None

    class Storage:
        async def get_runtime_adapter(self, requested_id):
            assert requested_id == adapter_id
            return {
                "id": adapter_id,
                "worker_id": worker_id,
                "version": "fixture-adapter-v1",
                "adapter_type": "native",
                "status": "superseded",
                "conformance_status": "passed",
                "transport_type": "native",
                "runtime_api_version": None,
                "implementation_ref": pinned_config["implementation_ref"],
                "content_hash": "fixture-adapter-content-hash",
                "capabilities_json": {},
            }

        async def get_worker_shell_version(self, requested_id):
            assert requested_id == shell_id
            return _lineaged_shell(
                worker_id,
                adapter_id,
                "native",
                pinned_config,
                shell_id=shell_id,
                status="superseded",
            )

    def adapter_factory(transport, *, worker_id, config, context):
        captured.update({"transport": transport, "worker_id": worker_id, "config": config})
        return CapturedAdapter()

    monkeypatch.setattr(runtime_adapters, "adapter_for_transport", adapter_factory)
    monkeypatch.setattr(main, "_worker_adapter_runtimes", {})

    adapter = await main._certified_worker_adapter(
        Storage(),
        {
            "id": worker_id,
            "active_adapter_id": uuid4(),
            "active_shell_version_id": uuid4(),
            "adapter_config": {
                "implementation_ref": "mutable.current:worker",
                "workspace_path": "/current",
            },
        },
        adapter_id=adapter_id,
        shell_version_id=shell_id,
        allow_retired=True,
    )

    assert isinstance(adapter, CapturedAdapter)
    assert captured["transport"] == "native"
    assert captured["config"]["implementation_ref"] == "pinned.module:worker"
    assert captured["config"]["workspace_path"] == "/pinned"
    assert adapter._aiat_adapter_id == str(adapter_id)
    assert adapter._aiat_shell_version_id == str(shell_id)


@pytest.mark.anyio
async def test_certified_adapter_fails_closed_when_historical_shell_config_is_missing(
    monkeypatch,
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_registry.runtime_adapters as runtime_adapters
    from mas_core.worker_registry.execution_lineage import WorkerExecutionLineageError

    worker_id = uuid4()
    adapter_id = uuid4()
    shell_id = uuid4()
    factory_calls: list[str] = []
    shell = {
        "id": shell_id,
        "worker_id": worker_id,
        "version": "legacy-shell",
        "identity_json": {},
        "capabilities_json": {},
        "permissions_json": {},
        "model_mode": "none",
        "status": "superseded",
        "provenance_json": {"runtime_adapter_id": str(adapter_id)},
    }
    shell["content_hash"] = "legacy-no-lineage"

    class Storage:
        async def get_runtime_adapter(self, requested_id):
            assert requested_id == adapter_id
            return {
                "id": adapter_id,
                "worker_id": worker_id,
                "version": "fixture-adapter-v1",
                "adapter_type": "native",
                "status": "superseded",
                "conformance_status": "passed",
                "transport_type": "native",
                "runtime_api_version": None,
                "implementation_ref": None,
                "content_hash": "fixture-adapter-content-hash",
                "capabilities_json": {},
            }

        async def get_worker_shell_version(self, requested_id):
            assert requested_id == shell_id
            return shell

    def adapter_factory(*_args, **_kwargs):
        factory_calls.append("called")
        return object()

    monkeypatch.setattr(runtime_adapters, "adapter_for_transport", adapter_factory)
    monkeypatch.setattr(main, "_worker_adapter_runtimes", {})

    with pytest.raises(WorkerExecutionLineageError) as exc_info:
        await main._certified_worker_adapter(
            Storage(),
            {"id": worker_id, "adapter_config": {"implementation_ref": "new.module:worker"}},
            adapter_id=adapter_id,
            shell_version_id=shell_id,
            allow_retired=True,
        )

    assert exc_info.value.reason_code == "worker_runtime_lineage_unavailable"
    assert factory_calls == []


@pytest.mark.anyio
async def test_certified_adapter_cache_keeps_current_and_superseded_shells_separate(
    monkeypatch,
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_registry.runtime_adapters as runtime_adapters

    worker_id = uuid4()
    adapter_id = uuid4()
    old_shell_id = uuid4()
    current_shell_id = uuid4()
    old_config = {"implementation_ref": "shared.module:worker", "workspace_path": "/old"}
    current_config = {"implementation_ref": "shared.module:worker", "workspace_path": "/current"}
    shells = {
        old_shell_id: _lineaged_shell(
            worker_id,
            adapter_id,
            "native",
            old_config,
            shell_id=old_shell_id,
            status="superseded",
        ),
        current_shell_id: _lineaged_shell(
            worker_id,
            adapter_id,
            "native",
            current_config,
            shell_id=current_shell_id,
        ),
    }
    constructed: list[str] = []

    class CapturedAdapter:
        runtime_type = "native"

        def __init__(self, config):
            self.config = config

    class Storage:
        async def get_runtime_adapter(self, requested_id):
            assert requested_id == adapter_id
            return {
                "id": adapter_id,
                "worker_id": worker_id,
                "version": "fixture-adapter-v1",
                "adapter_type": "native",
                "status": "active",
                "conformance_status": "passed",
                "transport_type": "native",
                "runtime_api_version": None,
                "implementation_ref": "shared.module:worker",
                "content_hash": "fixture-adapter-content-hash",
                "capabilities_json": {},
            }

        async def get_worker_shell_version(self, requested_id):
            return shells[requested_id]

    def adapter_factory(_transport, *, config, **_kwargs):
        constructed.append(config["implementation_ref"])
        return CapturedAdapter(config)

    monkeypatch.setattr(runtime_adapters, "adapter_for_transport", adapter_factory)
    monkeypatch.setattr(main, "_worker_adapter_runtimes", {})
    storage = Storage()
    worker = {
        "id": worker_id,
        "active_adapter_id": adapter_id,
        "active_shell_version_id": current_shell_id,
        "adapter_config": {"implementation_ref": "mutable.current:worker"},
    }

    old_adapter = await main._certified_worker_adapter(
        storage,
        worker,
        adapter_id=adapter_id,
        shell_version_id=old_shell_id,
        allow_retired=True,
    )
    current_adapter = await main._certified_worker_adapter(
        storage,
        worker,
        adapter_id=adapter_id,
        shell_version_id=current_shell_id,
    )

    assert old_adapter.config["workspace_path"] == "/old"
    assert current_adapter.config["workspace_path"] == "/current"
    assert old_adapter is not current_adapter
    assert constructed == ["shared.module:worker", "shared.module:worker"]
    assert len(main._worker_adapter_runtimes) == 2


class _Adapter:
    def __init__(self) -> None:
        from mas_core.worker_contract import WorkerCapabilities

        self.capabilities = WorkerCapabilities()


class _DispatchStorage:
    def __init__(self, *, fail_at: str | None = None) -> None:
        self.fail_at = fail_at
        self.reservations: list[dict[str, object]] = []
        self.settlements: list[dict[str, object]] = []
        self.snapshots: list[dict[str, object]] = []
        self.created_run_ids: set[object] = set()
        self.attach_calls: list[dict[str, object]] = []

    async def get_worker(self, worker_id: UUID):
        if worker_id != WORKER_ID:
            return None
        return {
            "id": WORKER_ID,
            "status": "ACTIVE",
            "model_mode": "none",
            "adapter_config": {},
        }

    async def create_model_resolution_snapshot(self, **kwargs):
        self.snapshots.append(kwargs)
        return None

    async def reserve_budget(self, **kwargs):
        # Simulate budget_reservations.run_id FK: the run row must exist
        # before a reservation may reference it.
        if kwargs.get("run_id") is not None and kwargs["run_id"] not in self.created_run_ids:
            raise RuntimeError(
                'insert or update on table "budget_reservations" violates '
                'foreign key constraint "budget_reservations_run_id_fkey"'
            )
        reservation = {"id": uuid4(), **kwargs}
        self.reservations.append(reservation)
        return reservation

    async def attach_budget_reservations_to_run(self, reservation_ids, *, run_id):
        self.attach_calls.append({"reservation_ids": list(reservation_ids), "run_id": run_id})
        for reservation in self.reservations:
            if reservation["id"] in reservation_ids:
                reservation["run_id"] = run_id

    async def settle_budget_reservation(
        self, reservation_id, *, state, amount=None, metadata=None
    ):
        self.settlements.append(
            {
                "reservation_id": reservation_id,
                "state": state,
                "amount": amount,
                "metadata": metadata,
            }
        )

    async def create_worker_run(self, **kwargs):
        if self.fail_at == "create":
            raise RuntimeError("create failed")
        self.created_run_ids.add(kwargs["run_id"])
        return {"id": kwargs["run_id"], "state": "QUEUED"}

    async def claim_worker_run(self, **_kwargs):
        if self.fail_at == "claim":
            raise RuntimeError("claim failed")
        return None


@pytest.mark.anyio
async def test_cost_reservation_requires_positive_per_run_budget() -> None:
    import orchestrator_api.main as main

    async def reserve_for(budget_usd):
        storage = _DispatchStorage()
        request = SimpleNamespace(
            budget_usd=budget_usd,
            budget={},
            idempotency_key="per-run-budget-boundary",
            run_id=uuid4(),
            task_type="test.run",
        )
        await main._reserve_worker_run_budgets(
            storage=storage,
            request=request,
            worker_id=WORKER_ID,
            project_id=None,
            company_id=COMPANY_ID,
        )
        return [(row["budget_key"], row["amount"]) for row in storage.reservations]

    omitted_budget = await reserve_for(None)
    zero_budget = await reserve_for(Decimal("0"))
    positive_budget = await reserve_for(Decimal("1.25"))

    assert omitted_budget == zero_budget == [
        ("max_concurrent_runs", Decimal("1")),
    ]
    assert positive_budget == [
        ("max_cost_usd", Decimal("1.25")),
        ("max_concurrent_runs", Decimal("1")),
    ]


def _patch_storage(storage) -> None:
    from orchestrator_api.main import app

    app.state.storage = storage


@pytest.mark.anyio
async def test_selected_worker_capability_schema_validates_task_input_before_admission(
    client, monkeypatch
) -> None:
    import orchestrator_api.main as main

    capability_id = uuid4()

    class CapabilitySchemaStorage(_DispatchStorage):
        def __init__(self) -> None:
            super().__init__()
            self.created_runs: list[dict[str, object]] = []

        async def get_worker(self, worker_id):
            worker = await super().get_worker(worker_id)
            if worker is not None:
                worker["capability_ids"] = [capability_id]
            return worker

        async def list_capabilities(self):
            return [
                {
                    "id": capability_id,
                    "name": "research.collect",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "minLength": 1},
                            "limit": {"type": "integer", "minimum": 1, "maximum": 5},
                        },
                        "required": ["query"],
                        "additionalProperties": False,
                    },
                }
            ]

        async def create_worker_run(self, **kwargs):
            self.created_runs.append(kwargs)
            return await super().create_worker_run(**kwargs)

    storage = CapabilitySchemaStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    invalid = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "invalid-research-input",
            "task_type": "research.collect",
            "task_input": {"query": 7, "unexpected": True},
            "dispatch_mode": "queued",
        },
    )

    assert invalid.status_code == 422, invalid.text
    assert invalid.json()["detail"]["code"] == "WORKER_TASK_INPUT_SCHEMA_MISMATCH"
    assert storage.created_runs == []
    assert storage.snapshots == []
    assert storage.reservations == []
    adapter_factory.assert_not_awaited()

    valid = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "valid-research-input",
            "task_type": "research.collect",
            "task_input": {"query": "AIAT project evidence", "limit": 3},
            "dispatch_mode": "queued",
        },
    )

    assert valid.status_code == 202, valid.text
    assert storage.created_runs[0]["request"]["task_input"] == {  # type: ignore[index]
        "query": "AIAT project evidence",
        "limit": 3,
    }
    adapter_factory.assert_awaited_once()



@pytest.mark.anyio
async def test_queued_submission_reserves_budgets_before_run_row_exists(
    client, monkeypatch
) -> None:
    """Regression: budget reservations must not FK-reference the run row
    before dispatch creates it (budget_reservations_run_id_fkey)."""
    import orchestrator_api.main as main

    storage = _DispatchStorage()
    _patch_storage(storage)
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "budget-fk-ordering",
            "task_type": "research.collect",
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 202, response.text
    run_id = storage.created_run_ids.pop()
    assert storage.attach_calls == [
        {
            "reservation_ids": [row["id"] for row in storage.reservations],
            "run_id": run_id,
        }
    ]
    assert all(row["run_id"] == run_id for row in storage.reservations)

@pytest.mark.anyio
@pytest.mark.parametrize("reference_keyword", ["$ref", "$dynamicRef", "$recursiveRef"])
async def test_worker_input_schema_rejects_remote_references_before_admission(
    client, monkeypatch, reference_keyword: str
) -> None:
    import orchestrator_api.main as main

    capability_id = uuid4()

    class RemoteSchemaStorage(_DispatchStorage):
        async def get_worker(self, worker_id):
            worker = await super().get_worker(worker_id)
            if worker is not None:
                worker["capability_ids"] = [capability_id]
            return worker

        async def list_capabilities(self):
            return [
                {
                    "id": capability_id,
                    "name": "research.collect",
                    "input_schema": {
                        "type": "object",
                        "properties": {"query": {reference_keyword: "https://schemas.example/query"}},
                    },
                }
            ]

    storage = RemoteSchemaStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": f"remote-schema-{reference_keyword}",
            "task_type": "research.collect",
            "task_input": {"query": "bounded"},
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "WORKER_TASK_INPUT_SCHEMA_INVALID"
    assert storage.reservations == []
    adapter_factory.assert_not_awaited()


@pytest.mark.anyio
async def test_worker_input_schema_reader_unavailable_fails_closed_before_admission(
    client, monkeypatch
) -> None:
    import orchestrator_api.main as main

    class MissingCapabilityReaderStorage(_DispatchStorage):
        async def get_worker(self, worker_id):
            worker = await super().get_worker(worker_id)
            if worker is not None:
                worker["capability_ids"] = [uuid4()]
            return worker

    storage = MissingCapabilityReaderStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "missing-capability-schema-reader",
            "task_type": "research.collect",
            "task_input": {"query": "bounded"},
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "WORKER_CAPABILITY_SCHEMA_UNAVAILABLE"
    assert storage.reservations == []
    adapter_factory.assert_not_awaited()


@pytest.mark.anyio
async def test_non_llm_dispatch_keeps_policy_snapshot_out_of_model_attribution(
    monkeypatch,
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    class ProjectDispatchStorage(_DispatchStorage):
        async def get_project(self, project_id):
            return {"id": project_id, "state": "IN_PROGRESS", "company_id": None}

        async def list_company_worker_assignments(self, _company_id):
            return []

    storage = ProjectDispatchStorage()
    _patch_storage(storage)
    captured: dict[str, object] = {}

    class RecordingController:
        def __init__(self, *, storage) -> None:
            self.storage = storage

        async def execute(self, request, _adapter, **kwargs):
            captured["request"] = request
            captured["kwargs"] = kwargs
            return worker_contract.WorkerRunOutcome(
                run_id=request.run_id,
                state="SUCCEEDED",
                result=worker_contract.WorkerResult(
                    run_id=request.run_id,
                    worker_id=request.worker_id,
                    success=True,
                ),
            )

    monkeypatch.setattr(worker_contract, "WorkerRunController", RecordingController)
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="non-llm-policy-only",
            task_type="deterministic.test",
            project_id=PROJECT_ID,
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    assert len(storage.snapshots) == 1
    assert storage.snapshots[0]["project_id"] == PROJECT_ID
    assert captured["kwargs"]["model_resolution_snapshot_id"] is None  # type: ignore[index]
    request = captured["request"]
    assert request.resolved_model_profile is None  # type: ignore[union-attr]
    assert request.extensions["policy_snapshot_id"] == str(
        storage.snapshots[0]["snapshot"]["snapshot_id"]  # type: ignore[index]
    )


@pytest.mark.anyio
async def test_trusted_internal_process_adapter_remains_dispatchable(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    storage = _DispatchStorage()
    _patch_storage(storage)
    adapter = _Adapter()
    adapter.runtime_type = "process"
    executions: list[UUID] = []

    class RecordingController:
        def __init__(self, *, storage) -> None:
            self.storage = storage

        async def execute(self, request, _adapter, **_kwargs):
            executions.append(request.run_id)
            return worker_contract.WorkerRunOutcome(
                run_id=request.run_id,
                state="SUCCEEDED",
                result=worker_contract.WorkerResult(
                    run_id=request.run_id,
                    worker_id=request.worker_id,
                    success=True,
                ),
            )

    monkeypatch.setattr(worker_contract, "WorkerRunController", RecordingController)
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=adapter))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="trusted-internal-process",
            task_type="deterministic.test",
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    assert len(executions) == 1


@pytest.mark.anyio
async def test_external_opencode_dispatch_with_approved_interface_report_executes(monkeypatch) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    class ExternalOpenCodeStorage(_DispatchStorage):
        async def get_worker(self, worker_id: UUID):
            worker = await super().get_worker(worker_id)
            if worker is None:
                return None
            return {
                **worker,
                "source_repo": "https://example.invalid/worker",
                "runtime_tier": "external",
                "sandbox_profile": "sandboxed",
                "adapter_config": {
                    "interface_verification": {"report_id": "opencode-phase0b-1.17.13"}
                },
            }

    storage = ExternalOpenCodeStorage()
    _patch_storage(storage)
    adapter = _Adapter()
    adapter.runtime_type = "opencode"
    executions: list[UUID] = []

    class RecordingController:
        def __init__(self, *, storage) -> None:
            self.storage = storage

        async def execute(self, request, _adapter, **_kwargs):
            executions.append(request.run_id)
            return worker_contract.WorkerRunOutcome(
                run_id=request.run_id,
                state="SUCCEEDED",
                result=worker_contract.WorkerResult(
                    run_id=request.run_id,
                    worker_id=request.worker_id,
                    success=True,
                ),
            )

    monkeypatch.setattr(worker_contract, "WorkerRunController", RecordingController)
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=adapter))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="external-opencode-approved-interface",
            task_type="test.run",
            budget_usd=Decimal("1"),
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    assert len(executions) == 1


@pytest.mark.anyio
@pytest.mark.parametrize("dispatch_mode", ["inline", "queued"])
async def test_external_process_dispatch_is_blocked_before_run_or_budget_writes(
    monkeypatch, dispatch_mode: str
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    class ExternalProcessStorage(_DispatchStorage):
        def __init__(self) -> None:
            super().__init__()
            self.run_creations: list[dict[str, object]] = []

        async def get_worker(self, worker_id: UUID):
            worker = await super().get_worker(worker_id)
            if worker is None:
                return None
            return {
                **worker,
                "source_repo": "https://example.invalid/worker",
                "runtime_tier": "external",
                "sandbox_profile": "trusted",
            }

        async def create_worker_run(self, **kwargs):
            self.run_creations.append(kwargs)
            return {"id": kwargs["run_id"], "state": "QUEUED"}

    controller_instances: list[object] = []

    class ForbiddenController:
        def __init__(self, *, storage) -> None:
            controller_instances.append(storage)

        async def execute(self, *_args, **_kwargs):
            pytest.fail("a rejected external process adapter reached execution")

    storage = ExternalProcessStorage()
    _patch_storage(storage)
    adapter = _Adapter()
    adapter.runtime_type = "process"
    adapter_factory = AsyncMock(return_value=adapter)
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)
    monkeypatch.setattr(worker_contract, "WorkerRunController", ForbiddenController)

    with pytest.raises(main.HTTPException) as rejected:
        await main.dispatch_worker_run(
            main.WorkerRunDispatchRequest(
                worker_id=WORKER_ID,
                idempotency_key=f"external-process-{dispatch_mode}",
                task_type="test.run",
                budget_usd=Decimal("1"),
                dispatch_mode=dispatch_mode,
            )
        )

    assert rejected.value.status_code == 409
    assert rejected.value.detail["code"] == "WORKER_SANDBOX_PROCESS_TRANSPORT_UNSUPPORTED"
    adapter_factory.assert_awaited_once()
    assert storage.snapshots == []
    assert storage.reservations == []
    assert storage.run_creations == []
    assert controller_instances == []


@pytest.mark.anyio
@pytest.mark.parametrize("dispatch_mode", ["inline", "queued"])
@pytest.mark.parametrize(
    "transport",
    [
        "http",
        "mcp",
        "opencode",
        "openhands_agent_server",
        "firecracker",
        "native",
        "langgraph",
        "crewai",
        "aiat_gateway",
    ],
)
async def test_external_unverified_transport_is_blocked_before_run_or_budget_writes(
    monkeypatch, dispatch_mode: str, transport: str
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    class ExternalTransportStorage(_DispatchStorage):
        def __init__(self) -> None:
            super().__init__()
            self.run_creations: list[dict[str, object]] = []

        async def get_worker(self, worker_id: UUID):
            worker = await super().get_worker(worker_id)
            if worker is None:
                return None
            return {
                **worker,
                "source_repo": "https://example.invalid/worker",
                "runtime_tier": "external",
                "sandbox_profile": "trusted",
            }

        async def create_worker_run(self, **kwargs):
            self.run_creations.append(kwargs)
            return {"id": kwargs["run_id"], "state": "QUEUED"}

    controller_instances: list[object] = []

    class ForbiddenController:
        def __init__(self, *, storage) -> None:
            controller_instances.append(storage)

        async def execute(self, *_args, **_kwargs):
            pytest.fail("an unverified external transport reached execution")

    storage = ExternalTransportStorage()
    _patch_storage(storage)
    adapter = _Adapter()
    adapter.runtime_type = transport
    adapter_factory = AsyncMock(return_value=adapter)
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)
    monkeypatch.setattr(worker_contract, "WorkerRunController", ForbiddenController)

    with pytest.raises(main.HTTPException) as rejected:
        await main.dispatch_worker_run(
            main.WorkerRunDispatchRequest(
                worker_id=WORKER_ID,
                idempotency_key=f"external-{transport}-{dispatch_mode}",
                task_type="test.run",
                budget_usd=Decimal("1"),
                dispatch_mode=dispatch_mode,
            )
        )

    assert rejected.value.status_code == 409
    assert rejected.value.detail["code"] == "WORKER_SANDBOX_TRANSPORT_UNVERIFIED"
    adapter_factory.assert_awaited_once()
    assert storage.snapshots == []
    assert storage.reservations == []
    assert storage.run_creations == []
    assert controller_instances == []


@pytest.mark.anyio
@pytest.mark.parametrize("project_state", ["COMPLETED", "FAILED", "ARCHIVED"])
async def test_terminal_project_cannot_create_worker_run(
    client, monkeypatch, project_state: str
) -> None:
    import orchestrator_api.main as main

    class TerminalProjectStorage(_DispatchStorage):
        async def get_project(self, project_id):
            return {"id": project_id, "state": project_state, "company_id": None}

    storage = TerminalProjectStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": f"terminal-project-{project_state.lower()}",
            "task_type": "test.run",
            "project_id": str(PROJECT_ID),
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == {
        "code": "PROJECT_TERMINAL",
        "message": "Worker Runs cannot be dispatched for a terminal project",
        "project_id": str(PROJECT_ID),
        "state": project_state,
    }
    assert storage.snapshots == []
    assert storage.reservations == []
    adapter_factory.assert_not_awaited()


@pytest.mark.anyio
async def test_non_dispatchable_project_cannot_create_worker_run(client, monkeypatch) -> None:
    import orchestrator_api.main as main

    class NonDispatchableProjectStorage(_DispatchStorage):
        async def get_project(self, project_id):
            return {"id": project_id, "state": "SECURITY_BLOCKED", "company_id": None}

    storage = NonDispatchableProjectStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "security-blocked-project",
            "task_type": "test.run",
            "project_id": str(PROJECT_ID),
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == {
        "code": "PROJECT_NOT_DISPATCHABLE",
        "message": "The selected project is not in a dispatchable workflow state",
        "project_id": str(PROJECT_ID),
        "state": "SECURITY_BLOCKED",
    }
    assert storage.snapshots == []
    assert storage.reservations == []
    adapter_factory.assert_not_awaited()


@pytest.mark.anyio
async def test_missing_selected_project_cannot_create_worker_run(client, monkeypatch) -> None:
    import orchestrator_api.main as main

    class MissingProjectStorage(_DispatchStorage):
        async def get_project(self, _project_id):
            return None

    storage = MissingProjectStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "missing-selected-project",
            "task_type": "test.run",
            "project_id": str(PROJECT_ID),
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == {
        "code": "PROJECT_NOT_FOUND",
        "message": "The selected project does not exist",
        "project_id": str(PROJECT_ID),
    }
    assert storage.snapshots == []
    assert storage.reservations == []
    adapter_factory.assert_not_awaited()


@pytest.mark.anyio
async def test_draining_worker_cannot_accept_a_new_worker_run(client, monkeypatch) -> None:
    import orchestrator_api.main as main

    class DrainingWorkerStorage(_DispatchStorage):
        def __init__(self):
            super().__init__()
            self.created_runs = []

        async def get_worker(self, worker_id):
            worker = await super().get_worker(worker_id)
            if worker is not None:
                worker["status"] = "DRAINING"
            return worker

        async def create_worker_run(self, **kwargs):
            self.created_runs.append(kwargs)
            return await super().create_worker_run(**kwargs)

    storage = DrainingWorkerStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "draining-worker-new-run",
            "task_type": "test.run",
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Worker is not active"
    assert storage.created_runs == []
    assert storage.snapshots == []
    assert storage.reservations == []
    adapter_factory.assert_not_awaited()


@pytest.mark.anyio
async def test_company_dispatch_rejects_grants_outside_active_assignment(
    client, monkeypatch
) -> None:
    class CompanyStorage(_DispatchStorage):
        async def get_project(self, project_id):
            assert project_id == PROJECT_ID
            return {"id": project_id, "state": "IN_PROGRESS", "company_id": COMPANY_ID}

        async def list_company_worker_assignments(self, company_id):
            assert company_id == COMPANY_ID
            return [
                {
                    "worker_id": WORKER_ID,
                    "status": "ACTIVE",
                    "tool_grants": ["repo.read"],
                    "permission_grants": ["artifact.read"],
                }
            ]

    storage = CompanyStorage()
    _patch_storage(storage)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "company-grant-rejection",
            "task_type": "test.run",
            "project_id": str(PROJECT_ID),
            "tool_grants": ["repo.read", "repo.write"],
            "permission_requirements": ["artifact.delete"],
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == {
        "code": "COMPANY_ASSIGNMENT_GRANT_EXCEEDED",
        "message": "Worker Run grants exceed the active company manifest assignment",
        "unapproved_tool_grants": ["repo.write"],
        "unapproved_permission_requirements": ["artifact.delete"],
    }
    assert storage.reservations == []


@pytest.mark.anyio
async def test_company_dispatch_rejects_assignment_pending_approval(client, monkeypatch) -> None:
    import orchestrator_api.main as main

    class CompanyStorage(_DispatchStorage):
        def __init__(self):
            super().__init__()
            self.created_runs: list[dict[str, object]] = []

        async def get_project(self, project_id):
            assert project_id == PROJECT_ID
            return {"id": project_id, "state": "IN_PROGRESS", "company_id": COMPANY_ID}

        async def list_company_worker_assignments(self, company_id):
            assert company_id == COMPANY_ID
            return [
                {
                    "worker_id": WORKER_ID,
                    "status": "ACTIVE",
                    "approval_required": True,
                    "tool_grants": [],
                    "permission_grants": [],
                }
            ]

        async def create_worker_run(self, **kwargs):
            self.created_runs.append(kwargs)
            return {"id": kwargs["run_id"], "state": "QUEUED"}

    storage = CompanyStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "company-assignment-approval-required",
            "task_type": "test.run",
            "project_id": str(PROJECT_ID),
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == {
        "code": "COMPANY_ASSIGNMENT_APPROVAL_REQUIRED",
        "message": "Worker assignment requires approval before dispatch",
    }
    assert storage.created_runs == []
    assert storage.reservations == []
    assert storage.snapshots == []
    adapter_factory.assert_not_awaited()


@pytest.mark.anyio
async def test_company_dispatch_accepts_active_assignment_without_pending_approval(
    client, monkeypatch
) -> None:
    import orchestrator_api.main as main

    class CompanyStorage(_DispatchStorage):
        def __init__(self):
            super().__init__()
            self.created_runs: list[dict[str, object]] = []

        async def get_project(self, project_id):
            assert project_id == PROJECT_ID
            return {"id": project_id, "state": "IN_PROGRESS", "company_id": COMPANY_ID}

        async def list_company_worker_assignments(self, company_id):
            assert company_id == COMPANY_ID
            return [
                {
                    "worker_id": WORKER_ID,
                    "status": "ACTIVE",
                    "approval_required": False,
                    "tool_grants": [],
                    "permission_grants": [],
                }
            ]

        async def create_worker_run(self, **kwargs):
            self.created_runs.append(kwargs)
            return {"id": kwargs["run_id"], "state": "QUEUED"}

    storage = CompanyStorage()
    _patch_storage(storage)
    adapter_factory = AsyncMock(return_value=_Adapter())
    monkeypatch.setattr(main, "_certified_worker_adapter", adapter_factory)

    response = await client.post(
        "/workers/runs",
        json={
            "worker_id": str(WORKER_ID),
            "idempotency_key": "company-assignment-approved",
            "task_type": "test.run",
            "project_id": str(PROJECT_ID),
            "dispatch_mode": "queued",
        },
    )

    assert response.status_code == 202
    assert response.json()["state"] == "QUEUED"
    assert response.json()["dispatch_mode"] == "queued"
    assert len(storage.created_runs) == 1
    adapter_factory.assert_awaited_once()


@pytest.mark.anyio
async def test_successful_dispatch_commits_actual_cost_and_releases_concurrency(
    monkeypatch,
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    class SuccessfulController:
        def __init__(self, *, storage) -> None:
            self.storage = storage

        async def execute(self, request, _adapter, **_kwargs):
            result = worker_contract.WorkerResult(
                run_id=request.run_id,
                worker_id=request.worker_id,
                success=True,
                usage=worker_contract.WorkerUsage(cost_usd=0.01),
            )
            return worker_contract.WorkerRunOutcome(
                run_id=request.run_id,
                state="SUCCEEDED",
                result=result,
            )

    storage = _DispatchStorage()
    _patch_storage(storage)
    monkeypatch.setattr(worker_contract, "WorkerRunController", SuccessfulController)
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="actual-cost",
            task_type="test.run",
            budget_usd=10,
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "SUCCEEDED"
    cost_reservation = next(
        item for item in storage.reservations if item["budget_key"] == "max_cost_usd"
    )
    concurrency_reservation = next(
        item
        for item in storage.reservations
        if item["budget_key"] == "max_concurrent_runs"
    )
    assert {
        "reservation_id": cost_reservation["id"],
        "state": "COMMITTED",
        "amount": Decimal("0.01"),
        "metadata": None,
    } in storage.settlements
    assert {
        "reservation_id": concurrency_reservation["id"],
        "state": "RELEASED",
        "amount": None,
        "metadata": None,
    } in storage.settlements


@pytest.mark.anyio
async def test_failed_dispatch_commits_reported_billed_cost_and_releases_concurrency(
    monkeypatch,
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    class FailedController:
        def __init__(self, *, storage) -> None:
            self.storage = storage

        async def execute(self, request, _adapter, **_kwargs):
            result = worker_contract.WorkerResult(
                run_id=request.run_id,
                worker_id=request.worker_id,
                success=False,
                usage=worker_contract.WorkerUsage(cost_usd=0.25),
                error=worker_contract.WorkerError(
                    code="PROVIDER_ERROR",
                    message="provider failed after billing",
                ),
            )
            return worker_contract.WorkerRunOutcome(
                run_id=request.run_id,
                state="FAILED",
                result=result,
            )

    storage = _DispatchStorage()
    _patch_storage(storage)
    monkeypatch.setattr(worker_contract, "WorkerRunController", FailedController)
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))

    result = await main.dispatch_worker_run(
        main.WorkerRunDispatchRequest(
            worker_id=WORKER_ID,
            idempotency_key="failed-billed-cost",
            task_type="test.run",
            budget_usd=10,
            dispatch_mode="inline",
        )
    )

    assert result["state"] == "FAILED"
    cost_reservation = next(
        item for item in storage.reservations if item["budget_key"] == "max_cost_usd"
    )
    concurrency_reservation = next(
        item
        for item in storage.reservations
        if item["budget_key"] == "max_concurrent_runs"
    )
    assert {
        "reservation_id": cost_reservation["id"],
        "state": "COMMITTED",
        "amount": Decimal("0.25"),
        "metadata": {"settlement_reason": "failed_run_billed_usage"},
    } in storage.settlements
    assert {
        "reservation_id": concurrency_reservation["id"],
        "state": "RELEASED",
        "amount": None,
        "metadata": None,
    } in storage.settlements


@pytest.mark.anyio
@pytest.mark.parametrize("fail_at", ["create", "claim", "inline"])
async def test_dispatch_setup_failures_release_all_reservations(
    monkeypatch, fail_at: str
) -> None:
    import orchestrator_api.main as main

    import mas_core.worker_contract as worker_contract

    class FailingController:
        def __init__(self, *, storage) -> None:
            self.storage = storage

        async def execute(self, *_args, **_kwargs):
            raise RuntimeError("inline failed")

    storage = _DispatchStorage(fail_at=fail_at)
    _patch_storage(storage)
    monkeypatch.setattr(worker_contract, "WorkerRunController", FailingController)
    monkeypatch.setattr(main, "_certified_worker_adapter", AsyncMock(return_value=_Adapter()))
    dispatch_mode = "inline" if fail_at == "inline" else "queued"

    with pytest.raises(RuntimeError, match=f"{fail_at} failed"):
        await main.dispatch_worker_run(
            main.WorkerRunDispatchRequest(
                worker_id=WORKER_ID,
                idempotency_key=f"release-{fail_at}",
                task_type="test.run",
                budget_usd=10,
                dispatch_mode=dispatch_mode,
            )
        )

    assert len(storage.reservations) == 2
    assert len(storage.settlements) == 2
    assert {item["state"] for item in storage.settlements} == {"RELEASED"}
    assert {item["reservation_id"] for item in storage.settlements} == {
        item["id"] for item in storage.reservations
    }


@pytest.mark.asyncio
async def test_retiring_adapter_with_active_task_defers_close_until_task_finishes() -> None:
    import asyncio

    import orchestrator_api.main as main

    gate = asyncio.Event()
    started = asyncio.Event()
    adapter = SimpleNamespace(_active_tasks={}, closed=False, close_cancelled_active=False)

    async def fake_close() -> None:
        adapter.closed = True
        for task in list(adapter._active_tasks.values()):
            if not task.done():
                adapter.close_cancelled_active = True
                task.cancel()

    adapter.close = fake_close

    async def active_run() -> None:
        started.set()
        await gate.wait()

    task = asyncio.create_task(active_run())
    await started.wait()
    adapter._active_tasks[uuid4()] = task

    await main._retire_worker_adapter_runtime(
        adapter,
        warning_event="retire_test_failed",
    )

    assert adapter.closed is False
    assert task.cancelled() is False

    gate.set()
    await asyncio.gather(task)
    for _ in range(50):
        if adapter.closed:
            break
        await asyncio.sleep(0)

    assert adapter.closed is True
    assert adapter.close_cancelled_active is False
