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

from mas_core.agent_runtime.config import AgentConfig
from mas_core.agent_runtime.worker import WorkerAgent
from mas_core.llm_gateway.client import LLMGatewayError
from mas_core.llm_gateway.models import (
    ChatMessage,
    ChatResponse,
    ToolCall,
    ToolCallFunction,
    UsageStats,
)
from mas_core.protocols.enums import AgentRole
from mas_core.worker_contract import (
    AdapterContext,
    ConformanceRunner,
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


@pytest.mark.asyncio
async def test_builtin_agent_offers_only_granted_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dispatch runs keep the default iteration bound, but the model is
    offered (and told about) only the tools granted to the run; every other
    catalog tool would be denied at mediation."""
    seen: list[dict[str, Any]] = []

    async def fake_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        seen.append(
            {
                "tools": [tool.function.name for tool in (tools or [])],
                "system": messages[0]["content"] if messages else "",
                "max_think_iterations": self.config.max_think_iterations,
            }
        )
        return [{"role": "assistant", "content": "done"}]

    monkeypatch.setattr(WorkerAgent, "think", fake_think)
    monkeypatch.delenv("TOOL_SERVICE_URL", raising=False)

    request = _request()  # grants ["web_search"], task research.collect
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

    assert seen[0]["tools"] == ["web_search"]
    assert "`web_search`" in seen[0]["system"]
    assert "`file_write`" not in seen[0]["system"]
    assert seen[0]["max_think_iterations"] == 20
    result_events = [e for e in events if e.event_type == EventType.RESULT]
    assert len(result_events) == 1
    assert result_events[0].result is not None
    assert result_events[0].result.success is True


@pytest.mark.asyncio
async def test_conformance_probe_offers_no_tools_and_bounds_think_iterations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The universal conformance probe grants no tools, so the probe agent
    must be offered none (no catalog in the prompt either) and its think
    loop bounded to 2 iterations, instead of thrashing denied tool calls
    until the probe timeout."""
    seen: list[dict[str, Any]] = []

    async def fake_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        seen.append(
            {
                "tools": [tool.function.name for tool in (tools or [])],
                "system": messages[0]["content"] if messages else "",
                "max_think_iterations": self.config.max_think_iterations,
            }
        )
        return [{"role": "assistant", "content": "ok"}]

    monkeypatch.setattr(WorkerAgent, "think", fake_think)
    monkeypatch.delenv("TOOL_SERVICE_URL", raising=False)

    adapter = adapter_for_transport(
        "process",
        worker_id="research-worker",
        config={"entrypoint": "WorkerAgent"},
        context=AdapterContext(),
    )
    try:
        report = await ConformanceRunner(timeout_seconds=10.0).run(
            adapter, worker_id="research-worker"
        )
    finally:
        await adapter.close()

    assert report.passed, report.as_dict()
    assert seen[0]["tools"] == []
    assert seen[0]["max_think_iterations"] == 2
    assert "Runtime Tool Catalog" not in seen[0]["system"]
    assert "web_search" not in seen[0]["system"]
    assert "No tools are granted" in seen[0]["system"]


class _AlwaysToolCallLLM:
    """LLM stub that insists on a tool call on every completion."""

    def __init__(self) -> None:
        self.calls = 0

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def chat_completion(self, messages: Any, **kwargs: Any) -> ChatResponse:
        self.calls += 1
        tool_call = ToolCall(
            id=f"call-{self.calls}",
            function=ToolCallFunction(name="web_search", arguments='{"query": "x"}'),
        )
        return ChatResponse(
            message=ChatMessage(role="assistant", content=None, tool_calls=[tool_call]),
            tool_calls=[tool_call],
            usage=UsageStats(prompt_tokens=10, completion_tokens=5),
            model="test-model",
            finish_reason="tool_calls",
        )

    async def chat_completion_with_fallback(self, messages: Any, **kwargs: Any) -> ChatResponse:
        return await self.chat_completion(messages, **kwargs)


@pytest.mark.asyncio
async def test_think_loop_stops_at_iteration_bound_under_persistent_denied_tool_calls() -> None:
    """With the probe bound (max_think_iterations=2, as the adapter sets for
    conformance), the real think loop terminates after 2 completions even
    when every tool call is denied, instead of looping to the default 20."""

    async def denied_executor(tool_name: str, tool_kwargs: dict[str, Any]) -> Any:
        return {
            "error": f"Tool {tool_name!r} is not granted to this Worker Run",
            "error_code": "TOOL_NOT_GRANTED",
        }

    llm = _AlwaysToolCallLLM()
    agent = WorkerAgent(
        AgentConfig(
            agent_id="probe-worker",
            team_id="dept_test",
            agent_role=AgentRole.WORKER,
            agent_secret="secret",
            llm_model="test-model",
            llm_use_fallback=False,
            max_think_iterations=2,
        ),
        llm_client=llm,  # type: ignore[arg-type]
        tool_executor=denied_executor,
    )
    messages = await agent.think(
        messages=[
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "probe"},
        ],
        tools=[],
    )

    assert llm.calls == 2
    tool_messages = [m for m in messages if m.get("role") == "tool"]
    assert len(tool_messages) == 2
    assert "TOOL_NOT_GRANTED" in str(tool_messages[0]["content"])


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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reply_messages",
    [
        [],  # loop never produced an assistant reply
        [{"role": "assistant", "content": None}, {"role": "tool", "content": "{}"}],
        [{"role": "assistant", "content": "  \n "}],  # whitespace-only final text
    ],
)
async def test_builtin_agent_empty_output_fails_output_empty(
    monkeypatch: pytest.MonkeyPatch,
    reply_messages: list[dict[str, Any]],
) -> None:
    """A think loop exhausted on tool calls with no final text must not
    report an empty SUCCEEDED (regression: run e85329fd persisted
    SUCCEEDED with output="" after 19 empty web_search results)."""

    async def empty_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        return reply_messages

    monkeypatch.setattr(WorkerAgent, "think", empty_think)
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

    assert [e for e in events if e.event_type == EventType.RESULT] == []
    error_events = [e for e in events if e.event_type == EventType.ERROR]
    assert len(error_events) == 1
    event = error_events[0]
    assert event.error is not None
    assert event.error.code == "OUTPUT_EMPTY"
    assert event.error.retryable is True
    assert event.usage.provider == PROVIDER
    assert event.usage.exact_model_id == EXACT_MODEL


@pytest.mark.asyncio
async def test_builtin_agent_empty_output_fails_through_controller(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The persisted run state is FAILED (not SUCCEEDED) for empty output,
    with snapshot attribution intact on the failure."""

    async def empty_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        return []

    monkeypatch.setattr(WorkerAgent, "think", empty_think)
    monkeypatch.delenv("TOOL_SERVICE_URL", raising=False)

    outcome = await _execute_builtin(_request(tool_grants=[]))

    assert outcome.state == "FAILED"
    assert outcome.result is not None
    assert outcome.result.success is False
    assert outcome.result.error is not None
    assert outcome.result.error.code == "OUTPUT_EMPTY"
    assert outcome.result.error.retryable is True
    assert outcome.result.usage.provider == PROVIDER
    assert outcome.result.usage.exact_model_id == EXACT_MODEL


@pytest.mark.asyncio
async def test_builtin_agent_empty_text_with_file_write_stays_succeeded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Coding-style runs whose evidence is a mediated file_write keep
    their success even when the final assistant text is empty."""

    async def dispatcher(tool_request: Any) -> WorkerToolResponse:
        return WorkerToolResponse(
            request_id=tool_request.request_id,
            run_id=tool_request.run_id,
            tool_name=tool_request.tool_name,
            success=True,
            result={"success": True, "path": "report.md", "bytes_written": 5},
        )

    monkeypatch.setenv("TOOL_SERVICE_URL", "http://tool-service.invalid")

    async def writing_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        result = await self.execute_tool(
            "file_write", {"path": "report.md", "content": "hello"}
        )
        assert result["bytes_written"] == 5
        return [{"role": "assistant", "content": ""}]

    monkeypatch.setattr(WorkerAgent, "think", writing_think)

    request = _request(tool_grants=["file_write"])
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

    result_events = [e for e in events if e.event_type == EventType.RESULT]
    assert len(result_events) == 1
    assert result_events[0].result is not None
    assert result_events[0].result.success is True
