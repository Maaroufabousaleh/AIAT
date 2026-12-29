"""Builtin (in-process WorkerAgent/AdminAgent) adapter mediation + attribution.

The builtin adapter must execute tools through the controller-mediated
``NativeWorkerAdapter.request_tool`` path (which reaches
``AdapterContext.tool_dispatcher`` with the claim fence), never through a
bare direct ``ToolServiceClient``. LLM failures must return a FAILED result
carrying the resolved snapshot attribution instead of raising into an
unattributed ERROR event (MODEL_USAGE_ATTRIBUTION_MISMATCH).
"""

from __future__ import annotations

import sys
import types
from typing import Any
from uuid import UUID, uuid4

import pytest

from mas_core.agent_runtime.worker import WorkerAgent
from mas_core.worker_contract import (
    AdapterContext,
    EventType,
    ModelProfileReference,
    WorkerResult,
    WorkerRunController,
    WorkerRunRequest,
    WorkerToolResponse,
    WorkerUsage,
)
from mas_core.worker_registry.runtime_adapters import adapter_for_transport

SNAPSHOT_ID = UUID("00000000-0000-4000-a000-000000000902")
PROVIDER = "prov-x"
EXACT_MODEL = "model-x"


def _request(*, tool_grants: list[str] | None = None) -> WorkerRunRequest:
    request = WorkerRunRequest(
        run_id=uuid4(),
        idempotency_key="builtin-adapter-test",
        worker_id="research-worker",
        task_type="research.collect",
        task_input={"prompt": "search the web"},
        tool_grants=tool_grants or ["web_search"],
        resolved_model_profile=ModelProfileReference(
            profile_id="profile-v1",
            version="v1",
            exact_model_id=EXACT_MODEL,
            resolution_snapshot_id=SNAPSHOT_ID,
            provider_id=PROVIDER,
        ),
    )
    request._execution_claim_fence = {"claim_owner": "executor-test", "attempt_count": 2}
    return request


class _SnapshotStorage:
    async def get_model_resolution_snapshot(
        self, snapshot_id: UUID, *, project_id: UUID | None = None
    ) -> dict[str, object] | None:
        if snapshot_id != SNAPSHOT_ID:
            return None
        return {"provider_id": PROVIDER, "exact_model_id": EXACT_MODEL}


async def _collect(adapter: Any, request: WorkerRunRequest, *, mediate: bool) -> list[Any]:
    """Drive the adapter, optionally playing the controller's dispatcher role."""
    events = []
    async for event in adapter.events(request.run_id):
        events.append(event)
        if mediate and event.event_type == EventType.TOOL_REQUEST and event.tool_request is not None:
            tool_request = event.tool_request
            fence = dict(tool_request.execution_claim_fence)
            # Mirror controller mediation: the dispatcher receives the
            # claim-fenced request and builds the tool-service context
            # (worker_run_id + claim owner/attempt) from it.
            response = await adapter.context.tool_dispatcher(tool_request)
            assert response.run_id == request.run_id
            assert fence["attempt_count"] >= 1
            await adapter.deliver_tool_response(response)
    return events


@pytest.mark.asyncio
async def test_builtin_agent_tools_run_through_mediated_dispatcher(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatched: list[Any] = []
    aiat_contexts: list[dict[str, Any]] = []

    async def dispatcher(tool_request: Any) -> WorkerToolResponse:
        dispatched.append(tool_request)
        fence = tool_request.execution_claim_fence
        aiat_contexts.append(
            {
                "worker_run_id": str(tool_request.run_id),
                "claim_owner": fence.get("claim_owner"),
                "claim_attempt_count": int(fence.get("attempt_count") or 0),
            }
        )
        return WorkerToolResponse(
            request_id=tool_request.request_id,
            run_id=tool_request.run_id,
            tool_name=tool_request.tool_name,
            success=True,
            result={"hits": ["mediated-result"]},
        )

    # A bare direct ToolServiceClient must never be constructed.
    client_calls: list[Any] = []

    class _ExplodingClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            client_calls.append((args, kwargs))
            raise AssertionError("bare ToolServiceClient constructed")

    fake_sdk = types.ModuleType("mas_tools_sdk")
    fake_client_module = types.ModuleType("mas_tools_sdk.client")
    fake_client_module.ToolServiceClient = _ExplodingClient  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "mas_tools_sdk", fake_sdk)
    monkeypatch.setitem(sys.modules, "mas_tools_sdk.client", fake_client_module)
    monkeypatch.setenv("TOOL_SERVICE_URL", "http://tool-service.invalid")

    seen_tool_results: list[Any] = []

    async def fake_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        result = await self.execute_tool("web_search", {"query": "aiat"})
        seen_tool_results.append(result)
        return [{"role": "assistant", "content": f"done: {result}"}]

    monkeypatch.setattr(WorkerAgent, "think", fake_think)

    request = _request()
    adapter = adapter_for_transport(
        "process",
        worker_id="research-worker",
        config={"entrypoint": "WorkerAgent"},
        context=AdapterContext(tool_dispatcher=dispatcher),
    )
    try:
        await adapter.start(request)
        events = await _collect(adapter, request, mediate=True)
    finally:
        await adapter.close()

    assert client_calls == []
    assert len(dispatched) == 1
    assert dispatched[0].tool_name == "web_search"
    assert dispatched[0].arguments == {"query": "aiat"}
    assert aiat_contexts == [
        {
            "worker_run_id": str(request.run_id),
            "claim_owner": "executor-test",
            "claim_attempt_count": 2,
        }
    ]
    assert seen_tool_results == [{"hits": ["mediated-result"]}]
    result_events = [e for e in events if e.event_type == EventType.RESULT]
    assert len(result_events) == 1
    assert result_events[0].result is not None
    assert result_events[0].result.success is True
    assert result_events[0].result.usage.provider == PROVIDER
    assert result_events[0].result.usage.exact_model_id == EXACT_MODEL


@pytest.mark.asyncio
async def test_builtin_agent_llm_failure_keeps_snapshot_attribution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        raise RuntimeError("HTTP 429: provider rate limited")

    monkeypatch.setattr(WorkerAgent, "think", failing_think)
    monkeypatch.delenv("TOOL_SERVICE_URL", raising=False)

    request = _request(tool_grants=[])
    adapter = adapter_for_transport(
        "process",
        worker_id="research-worker",
        config={"entrypoint": "WorkerAgent"},
        context=AdapterContext(),
    )
    try:
        await adapter.start(request)
        events = await _collect(adapter, request, mediate=False)
    finally:
        await adapter.close()

    error_events = [e for e in events if e.event_type == EventType.ERROR]
    assert len(error_events) == 1
    event = error_events[0]
    assert event.error is not None
    assert event.error.code == "MODEL_PROVIDER_ERROR"
    assert event.usage.provider == PROVIDER
    assert event.usage.exact_model_id == EXACT_MODEL
    assert event.usage.total_tokens == 0

    # The controller's snapshot check must accept this FAILED result
    # instead of failing it with MODEL_USAGE_ATTRIBUTION_MISMATCH.
    result = WorkerResult(
        run_id=request.run_id,
        worker_id=request.worker_id,
        success=False,
        error=event.error,
        usage=WorkerUsage(
            provider=event.usage.provider,
            exact_model_id=event.usage.exact_model_id,
        ),
    )
    controller = WorkerRunController(storage=_SnapshotStorage())
    await controller._validate_result_model_attribution(request, result, SNAPSHOT_ID)


@pytest.mark.asyncio
async def test_builtin_agent_offline_without_tool_service_stays_graceful(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Any] = []

    async def fake_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        seen.append(await self.execute_tool("web_search", {"query": "aiat"}))
        return [{"role": "assistant", "content": "offline done"}]

    monkeypatch.setattr(WorkerAgent, "think", fake_think)
    monkeypatch.delenv("TOOL_SERVICE_URL", raising=False)

    request = _request()
    adapter = adapter_for_transport(
        "process",
        worker_id="research-worker",
        config={"entrypoint": "WorkerAgent"},
        context=AdapterContext(),
    )
    try:
        await adapter.start(request)
        events = await _collect(adapter, request, mediate=False)
    finally:
        await adapter.close()

    assert seen == [{"error": "tool_executor_not_configured", "tool_name": "web_search"}]
    result_events = [e for e in events if e.event_type == EventType.RESULT]
    assert len(result_events) == 1
    assert result_events[0].result is not None
    assert result_events[0].result.success is True
