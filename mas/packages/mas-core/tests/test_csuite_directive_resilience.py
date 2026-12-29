"""Directive stall (text-only think) and infra-error propagation tests."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from mas_core.agent_runtime import CSuiteAgent
from mas_core.agent_runtime.config import AgentConfig
from mas_core.protocols import AgentRole, MessageEnvelope, MessageType


def _make_agent() -> CSuiteAgent:
    config = AgentConfig.model_construct(
        agent_id="ceo",
        team_id="exec_ceo",
        agent_role=AgentRole.ORCHESTRATOR,
        agent_secret="secret123",
        router_url="http://fake-router:8000",
    )
    return CSuiteAgent(config, specialization="CEO", llm_client=object())


def _make_envelope() -> MessageEnvelope:
    return MessageEnvelope(
        msg_type=MessageType.DIRECTIVE,
        sender_id="orchestrator",
        sender_role=AgentRole.ORCHESTRATOR,
        sender_team="exec_ceo",
        recipient_team="exec_ceo",
        project_id="proj-feas",
        payload={"action": "START_FEASIBILITY", "description": "assess"},
    )


class _FakeThink:
    """Records kwargs; appends scripted messages per call (tool or text)."""

    def __init__(self, effects: list[bool]) -> None:
        self.effects = effects
        self.kwargs: list[dict[str, Any]] = []

    async def __call__(self, *, messages, **kwargs):
        self.kwargs.append(kwargs)
        effect = self.effects[len(self.kwargs) - 1]
        if effect:
            messages.append({"role": "tool", "tool_call_id": "1", "content": "{}"})
        else:
            messages.append({"role": "assistant", "content": "looks feasible"})
        return messages


def _wire(agent: CSuiteAgent, effects: list[bool], events: list[str]):
    think = _FakeThink(effects)
    agent.think = think  # type: ignore[method-assign]
    agent._recover_directive_progress = AsyncMock(return_value=None)

    async def _execute(tool_name, tool_kwargs):
        events.append(f"tool:{tool_name}:{tool_kwargs.get('event', '')}")
        return {"ok": True}

    async def _delete_checkpoint():
        events.append("checkpoint_deleted")

    agent.execute_tool = _execute  # type: ignore[method-assign]
    agent.delete_checkpoint = _delete_checkpoint  # type: ignore[method-assign]
    return think


@pytest.mark.asyncio
async def test_text_only_think_retries_required_then_fails_once():
    agent = _make_agent()
    events: list[str] = []
    think = _wire(agent, [False, False], events)

    await agent._directive_think(_make_envelope(), "START_FEASIBILITY")

    assert len(think.kwargs) == 2
    assert think.kwargs[1].get("tool_choice") == "required"
    assert events == [
        "tool:project.transition:unrecoverable_error",
        "checkpoint_deleted",
    ]


@pytest.mark.asyncio
async def test_text_only_then_tool_effect_recovers_without_failure():
    agent = _make_agent()
    events: list[str] = []
    think = _wire(agent, [False, True], events)

    await agent._directive_think(_make_envelope(), "START_FEASIBILITY")

    assert len(think.kwargs) == 2
    assert think.kwargs[1].get("tool_choice") == "required"
    assert events == []


@pytest.mark.asyncio
async def test_tool_call_think_skips_retry_and_failure():
    agent = _make_agent()
    events: list[str] = []
    think = _wire(agent, [True], events)

    await agent._directive_think(_make_envelope(), "START_FEASIBILITY")

    assert len(think.kwargs) == 1
    assert events == []


@pytest.mark.asyncio
async def test_directive_infra_error_propagates_for_nack():
    agent = _make_agent()
    agent._directive_think = AsyncMock(side_effect=RuntimeError("client closed"))  # type: ignore[method-assign]

    with pytest.raises(RuntimeError):
        await agent._handle_directive(_make_envelope())


@pytest.mark.asyncio
async def test_directive_httpx_error_propagates_for_nack():
    agent = _make_agent()
    agent._directive_think = AsyncMock(side_effect=httpx.ConnectError("down"))  # type: ignore[method-assign]

    with pytest.raises(httpx.HTTPError):
        await agent._handle_directive(_make_envelope())


@pytest.mark.asyncio
async def test_directive_domain_error_swallowed():
    agent = _make_agent()
    agent._directive_think = AsyncMock(side_effect=ValueError("bad payload"))  # type: ignore[method-assign]

    await agent._handle_directive(_make_envelope())  # ACK path: no raise


@pytest.mark.asyncio
async def test_feasibility_recovery_creates_missing_report():
    agent = _make_agent()
    calls: list[tuple[str, dict]] = []

    async def fake_execute_tool(tool_name, tool_kwargs):
        calls.append((tool_name, tool_kwargs))
        if tool_name == "project.status":
            return {"state": "FEASIBILITY_CHECK", "name": "Proj"}
        if tool_name == "document.get_latest":
            return {"error": "not found"}
        if tool_name == "document.create_draft":
            return {"document": {"id": "doc-1"}}
        return {}

    agent.execute_tool = fake_execute_tool  # type: ignore[method-assign]
    envelope = _make_envelope()
    envelope.payload["verdict"] = "APPROVED"

    await agent._recover_directive_progress(envelope, "START_FEASIBILITY")

    creates = [kwargs for name, kwargs in calls if name == "document.create_draft"]
    assert len(creates) == 1
    assert creates[0]["doc_type"] == "FEASIBILITY_REPORT"
    assert creates[0]["project_id"] == "proj-feas"
    assert "Verdict: APPROVED" in creates[0]["content"]
    assert "assess" in creates[0]["content"]


@pytest.mark.asyncio
async def test_feasibility_recovery_noop_when_report_exists():
    agent = _make_agent()
    calls: list[str] = []

    async def fake_execute_tool(tool_name, tool_kwargs):
        calls.append(tool_name)
        if tool_name == "project.status":
            return {"state": "FEASIBILITY_CHECK", "name": "Proj"}
        if tool_name == "document.get_latest":
            return {"id": "doc-9", "doc_type": "FEASIBILITY_REPORT"}
        return {}

    agent.execute_tool = fake_execute_tool  # type: ignore[method-assign]

    await agent._recover_directive_progress(_make_envelope(), "START_FEASIBILITY")

    assert "document.create_draft" not in calls
