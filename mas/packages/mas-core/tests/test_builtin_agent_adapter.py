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
from mas_core.llm_gateway.client import LLMGatewayError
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


class _ControllerStorage(_SnapshotStorage):
    """Snapshot lookup delegating run/event persistence to the controller's
    in-memory store, so tests can drive the real ``execute`` path (including
    its ERROR-event -> result reconstruction) without a database."""

    def __init__(self) -> None:
        self.controller: WorkerRunController | None = None

    async def get_worker_run(self, run_id: UUID) -> dict[str, Any] | None:
        assert self.controller is not None
        return self.controller._memory_runs.get(run_id)

    async def transition_worker_run(
        self,
        run_id: UUID,
        *,
        new_state: str,
        expected_state: str | None = None,
        result: dict[str, Any] | None = None,
        error: dict[str, Any] | None = None,
        negotiation: dict[str, Any] | None = None,
        replay_metadata: dict[str, Any] | None = None,
        **_kwargs: Any,
    ) -> dict[str, Any] | None:
        assert self.controller is not None
        row = self.controller._memory_runs.get(run_id)
        if row is None:
            return None
        if expected_state is not None and row["state"] != expected_state:
            return None
        row["state"] = new_state
        if result is not None:
            row["result_json"] = result
        if error is not None:
            row["error_json"] = error
        if negotiation is not None:
            row["negotiation_json"] = negotiation
        if replay_metadata is not None:
            row["replay_metadata"] = replay_metadata
        return row

    async def append_worker_event(self, **_kwargs: Any) -> dict[str, Any]:
        return {}

    async def create_worker_usage(self, **_kwargs: Any) -> dict[str, Any]:
        return {}


async def _execute_builtin(request: WorkerRunRequest) -> Any:
    storage = _ControllerStorage()
    controller = WorkerRunController(storage=storage)
    storage.controller = controller
    adapter = adapter_for_transport(
        "process",
        worker_id="research-worker",
        config={"entrypoint": "WorkerAgent"},
        context=AdapterContext(),
    )
    try:
        return await controller.execute(
            request,
            adapter,
            model_resolution_snapshot_id=SNAPSHOT_ID,
        )
    finally:
        await adapter.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("site", "exc", "retryable"),
    [
        ("think-gateway-429", LLMGatewayError(429, "rate limited"), True),
        ("think-gateway-400", LLMGatewayError(400, "bad request"), False),
        ("think-runtime", RuntimeError("provider boom"), True),
        ("construct-gateway-503", LLMGatewayError(503, "unavailable"), True),
        ("post-think-shape", AttributeError("malformed messages"), True),
    ],
)
async def test_builtin_agent_failure_sites_keep_snapshot_attribution_through_controller(
    monkeypatch: pytest.MonkeyPatch,
    site: str,
    exc: Exception,
    retryable: bool,
) -> None:
    """Every builtin failure site yields an attributed FAILED result that
    passes the controller's snapshot validation in the real execute path
    (regression: LLMGatewayError from think() was caught by the adapter but
    its usage was dropped downstream, failing with
    MODEL_USAGE_ATTRIBUTION_MISMATCH observed_provider_id=null)."""
    if site == "construct-gateway-503":

        def exploding_init(self: Any, *args: Any, **kwargs: Any) -> None:
            raise exc

        monkeypatch.setattr(WorkerAgent, "__init__", exploding_init)
    elif site == "post-think-shape":

        async def malformed_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
            return [object()]  # no .get -> post-think parse failure

        monkeypatch.setattr(WorkerAgent, "think", malformed_think)
    else:

        async def failing_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
            raise exc

        monkeypatch.setattr(WorkerAgent, "think", failing_think)
    monkeypatch.delenv("TOOL_SERVICE_URL", raising=False)

    outcome = await _execute_builtin(_request(tool_grants=[]))

    assert outcome.state == "FAILED"
    assert outcome.result is not None
    assert outcome.result.success is False
    assert outcome.result.error is not None
    assert outcome.result.error.code == "MODEL_PROVIDER_ERROR"
    assert outcome.result.error.retryable is retryable
    assert outcome.result.error.cause_type == type(exc).__name__
    assert outcome.result.usage.provider == PROVIDER
    assert outcome.result.usage.exact_model_id == EXACT_MODEL
    assert outcome.result.usage.total_tokens == 0
