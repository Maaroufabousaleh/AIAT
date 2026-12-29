"""CEO chat delegation: deterministic command + RESULT surfacing (fake e2e)."""

from __future__ import annotations

from typing import Any

import pytest

from mas_core.agent_runtime.csuite import CSuiteAgent
from mas_core.protocols.envelope import MessageEnvelope, MessageType

PROJECT_ID = "00000000-0000-4000-a000-000000000802"


class FakeCeo:
    agent_id = "ceo"
    role = "orchestrator"
    team_id = "exec_ceo"
    _specialization = "CEO"

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.published: list[Any] = []

    async def execute_tool(self, tool_name: str, tool_kwargs: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool_name, tool_kwargs))
        if tool_name == "department.delegate":
            return {
                "delegation_id": tool_kwargs["delegation_id"],
                "mode": "worker_runs",
                "steps": [{"step_id": "s1", "state": "QUEUED"}],
            }
        if tool_name == "department.delegate_status":
            return {
                "state": "SUCCEEDED",
                "steps": [
                    {"step_id": "s1", "team_id": "dept_production", "state": "SUCCEEDED"}
                ],
            }
        return {"error": "unexpected_tool"}

    async def publish(self, envelope: Any) -> None:
        self.published.append(envelope)


@pytest.mark.anyio
async def test_human_directive_delegate_command_calls_department_delegate():
    fake = FakeCeo()
    text = await CSuiteAgent._handle_human_directive_command(
        fake,
        f"delegate research on pricing to dept_production for project {PROJECT_ID}",
    )
    assert text is not None and "Delegated to dept_production" in text
    assert len(fake.calls) == 1
    tool_name, kwargs = fake.calls[0]
    assert tool_name == "department.delegate"
    assert kwargs["project_id"] == PROJECT_ID
    assert kwargs["steps"][0]["team_id"] == "dept_production"
    assert kwargs["steps"][0]["step_id"] == "s1"
    assert "worker_id" not in kwargs and "worker_id" not in kwargs["steps"][0]


@pytest.mark.anyio
async def test_delegation_result_publishes_ceo_response():
    fake = FakeCeo()
    envelope = MessageEnvelope(
        msg_type=MessageType.RESULT,
        sender_id="orchestrator",
        sender_role="orchestrator",
        sender_team="exec_ceo",
        recipient_team="exec_ceo",
        project_id=PROJECT_ID,
        correlation_id="00000000-0000-4000-a000-000000000899",
        payload={
            "action": "DELEGATION_COMPLETED",
            "delegation_id": "plan-1",
            "project_id": PROJECT_ID,
        },
    )
    await CSuiteAgent._handle_delegation_result(fake, envelope)
    assert fake.calls[0][0] == "department.delegate_status"
    assert len(fake.published) == 1
    reply = fake.published[0]
    assert reply.msg_type == MessageType.RESPONSE
    assert "Delegation plan-1 finished (SUCCEEDED)" in reply.payload["response"]
    assert "SUCCEEDED" in reply.payload["response"]


@pytest.mark.parametrize(
    "instruction",
    [
        # No team token and no project UUID: conversational delegation.
        "Please delegate the pricing research to the production department",
        # Team token but no project UUID.
        "delegate the pricing research to dept_production",
        # Project UUID but no team token.
        f"delegate the pricing research for project {PROJECT_ID}",
        # Gerund form without tokens.
        "I'm delegating the pricing research to the production team",
    ],
)
@pytest.mark.anyio
async def test_conversational_delegate_falls_through_to_llm_turn(instruction):
    """Delegate-ish text the deterministic parser cannot resolve must not
    get a terminal hard response; returning None lets the LLM turn (which
    advertises department.delegate) resolve the team/project or ask."""
    fake = FakeCeo()

    text = await CSuiteAgent._handle_human_directive_command(fake, instruction)

    assert text is None
    assert fake.calls == []
