"""CEO chat delegation: deterministic command + RESULT surfacing (fake e2e)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from mas_core.agent_runtime import AgentConfig
from mas_core.agent_runtime.csuite import CSuiteAgent
from mas_core.llm_gateway.models import (
    ChatMessage,
    ChatResponse,
    ToolCall,
    ToolCallFunction,
    ToolDefinition,
    ToolFunction,
)
from mas_core.protocols.enums import AgentRole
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


class _DelegateGateway:
    """Fake LLM gateway: one department.delegate call, then final text.

    The tool arguments deliberately omit project_id: the envelope context
    (csuite _handle_human_directive reads envelope.project_id) must be
    injected into the tool call by _run_human_directive_turn. The second
    response is the LLM's text after seeing the tool result fed back.
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def chat_completion(
        self, _messages: list[dict[str, Any]], **kwargs: Any
    ) -> ChatResponse:
        self.calls.append(kwargs)
        if len(self.calls) > 1:
            return ChatResponse(
                model="fake-model",
                message=ChatMessage(
                    role="assistant",
                    content="Delegation delegate-1 is queued for dept_production.",
                ),
            )
        return ChatResponse(
            model="fake-model",
            message=ChatMessage(role="assistant", content=None),
            tool_calls=[
                ToolCall(
                    id="call-1",
                    function=ToolCallFunction(
                        name="department.delegate",
                        arguments=json.dumps(
                            {
                                "delegation_id": "delegate-1",
                                "steps": [
                                    {
                                        "step_id": "s1",
                                        "team_id": "dept_production",
                                        "task_type": "delegate.execute",
                                        "prompt": (
                                            "Research mulching options for "
                                            "dry-climate vegetable gardens"
                                        ),
                                    }
                                ],
                            }
                        ),
                    ),
                )
            ],
        )


@pytest.mark.anyio
async def test_conversational_task_with_project_context_calls_department_delegate_once():
    """A "have the department research ..." directive (no delegat* verb, no
    UUID in the text) with project context on the envelope must reach the
    exec-CEO LLM turn and call department.delegate exactly once."""
    gateway = _DelegateGateway()
    agent = CSuiteAgent(
        AgentConfig(
            agent_id="ceo-delegate-probe",
            team_id="exec_ceo",
            agent_role=AgentRole.ORCHESTRATOR,
            agent_secret="test-secret",
            router_url="http://router.test",
            llm_model="fake-model",
            llm_use_fallback=False,
            max_think_iterations=1,
        ),
        specialization="CEO",
        llm_client=gateway,  # type: ignore[arg-type]
    )
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        return {"delegation_id": kwargs["delegation_id"], "state": "QUEUED"}

    published: list[Any] = []

    async def fake_publish(envelope: Any) -> None:
        published.append(envelope)

    agent.execute_tool = fake_execute_tool  # type: ignore[method-assign]
    agent.publish = fake_publish  # type: ignore[method-assign]
    agent.available_tool_definitions = lambda: [  # type: ignore[method-assign]
        ToolDefinition(function=ToolFunction(name=name))
        for name in (
            "department.delegate",
            "department.delegate_status",
            "project.status",
            "project.list",
            "project.create",
        )
    ]

    envelope = MessageEnvelope(
        msg_type=MessageType.TASK,
        sender_id="human_operator",
        sender_role="orchestrator",
        sender_team="exec_ceo",
        recipient_team="exec_ceo",
        project_id=PROJECT_ID,
        correlation_id="00000000-0000-4000-a000-000000000803",
        payload={
            "action": "HUMAN_DIRECTIVE",
            "instruction": (
                "Please have the production department research mulching "
                "options for dry-climate vegetable gardens and report back "
                "with sources."
            ),
            "source": "ceo_chat",
        },
    )

    await agent._handle_human_directive(envelope)

    # Round 1: delegate tool call; round 2: LLM text after the tool result.
    assert len(gateway.calls) == 2
    advertised = {tool.function.name for tool in gateway.calls[0]["tools"]}
    assert advertised == {
        "department.delegate",
        "department.delegate_status",
        "project.status",
        "project.list",
    }
    assert len(calls) == 1
    tool_name, kwargs = calls[0]
    assert tool_name == "department.delegate"
    assert kwargs["project_id"] == PROJECT_ID
    assert kwargs["steps"][0]["team_id"] == "dept_production"
    assert len(published) == 1
    assert published[0].msg_type == MessageType.RESPONSE
    assert published[0].payload["response"] == (
        "Delegation delegate-1 is queued for dept_production."
    )
    assert "department.delegate result" not in published[0].payload["response"]


class _SequenceGateway:
    """Fake LLM gateway driven by ``responder(call_index)`` per round."""

    def __init__(self, responder: Any) -> None:
        self._responder = responder
        self.calls: list[dict[str, Any]] = []
        self.histories: list[list[dict[str, Any]]] = []

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def chat_completion(
        self, messages: list[dict[str, Any]], **kwargs: Any
    ) -> ChatResponse:
        self.calls.append(kwargs)
        self.histories.append([dict(message) for message in messages])
        return self._responder(len(self.calls) - 1)


def _tool_response(call_id: str, name: str, args: dict[str, Any]) -> ChatResponse:
    return ChatResponse(
        model="fake-model",
        message=ChatMessage(role="assistant", content=None),
        tool_calls=[
            ToolCall(
                id=call_id,
                function=ToolCallFunction(name=name, arguments=json.dumps(args)),
            )
        ],
    )


def _text_response(text: str) -> ChatResponse:
    return ChatResponse(
        model="fake-model",
        message=ChatMessage(role="assistant", content=text),
    )


def _chat_agent(gateway: _SequenceGateway, fake_execute_tool: Any) -> tuple[Any, list[Any]]:
    agent = CSuiteAgent(
        AgentConfig(
            agent_id="ceo-chat-loop-probe",
            team_id="exec_ceo",
            agent_role=AgentRole.ORCHESTRATOR,
            agent_secret="test-secret",
            router_url="http://router.test",
            llm_model="fake-model",
            llm_use_fallback=False,
            max_think_iterations=1,
        ),
        specialization="CEO",
        llm_client=gateway,  # type: ignore[arg-type]
    )
    published: list[Any] = []

    async def fake_publish(envelope: Any) -> None:
        published.append(envelope)

    agent.execute_tool = fake_execute_tool  # type: ignore[method-assign]
    agent.publish = fake_publish  # type: ignore[method-assign]
    agent.available_tool_definitions = lambda: [  # type: ignore[method-assign]
        ToolDefinition(function=ToolFunction(name=name))
        for name in (
            "department.delegate",
            "department.delegate_status",
            "project.status",
            "project.list",
            "project.create",
        )
    ]
    return agent, published


def _directive_envelope(instruction: str, project_id: str = PROJECT_ID) -> MessageEnvelope:
    return MessageEnvelope(
        msg_type=MessageType.TASK,
        sender_id="human_operator",
        sender_role="orchestrator",
        sender_team="exec_ceo",
        recipient_team="exec_ceo",
        project_id=project_id,
        correlation_id="00000000-0000-4000-a000-000000000900",
        payload={
            "action": "HUMAN_DIRECTIVE",
            "instruction": instruction,
            "source": "ceo_chat",
        },
    )


def _tool_messages(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [message for message in history if message.get("role") == "tool"]


@pytest.mark.anyio
async def test_human_directive_status_then_delegate_loops_to_final_text():
    """Round 1 project.status -> round 2 department.delegate -> round 3 text.

    The RESPONSE must be the final LLM text, with each tool result fed back
    as a ``role: "tool"`` message, and project.list advertised for discovery.
    """

    def responder(index: int) -> ChatResponse:
        if index == 0:
            return _tool_response("call-1", "project.status", {"project_id": PROJECT_ID})
        if index == 1:
            return _tool_response(
                "call-2",
                "department.delegate",
                {
                    "delegation_id": "delegate-2",
                    "steps": [
                        {
                            "step_id": "s1",
                            "team_id": "dept_production",
                            "task_type": "delegate.execute",
                            "prompt": "Keep researching mulching options",
                        }
                    ],
                },
            )
        return _text_response(
            "The project is in FEASIBILITY_CHECK and I have queued the "
            "follow-up research with the production department."
        )

    gateway = _SequenceGateway(responder)
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        if tool_name == "project.status":
            return {"id": kwargs["project_id"], "name": "Mulching Research", "state": "FEASIBILITY_CHECK"}
        if tool_name == "department.delegate":
            return {"delegation_id": kwargs["delegation_id"], "state": "QUEUED"}
        return {"error": "unexpected_tool"}

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(
        _directive_envelope(
            "Please check on the mulching research effort and have the "
            "production department keep researching mulching options."
        )
    )

    assert len(gateway.calls) == 3
    advertised = {tool.function.name for tool in gateway.calls[0]["tools"]}
    assert "project.list" in advertised
    assert [name for name, _ in calls] == ["project.status", "department.delegate"]
    assert calls[1][1]["project_id"] == PROJECT_ID
    status_feedback = _tool_messages(gateway.histories[1])
    assert status_feedback[0]["name"] == "project.status"
    assert "FEASIBILITY_CHECK" in status_feedback[0]["content"]
    delegate_feedback = _tool_messages(gateway.histories[2])
    assert delegate_feedback[-1]["name"] == "department.delegate"
    assert "QUEUED" in delegate_feedback[-1]["content"]
    assert len(published) == 1
    assert published[0].payload["response"] == (
        "The project is in FEASIBILITY_CHECK and I have queued the "
        "follow-up research with the production department."
    )
    assert "result:" not in published[0].payload["response"]


@pytest.mark.anyio
async def test_human_directive_delegate_without_project_gets_clarifying_question():
    """A delegate attempt with no project (operator-direct: no injection)
    surfaces the tool error to the LLM, whose clarifying question — not a
    raw 422 dump — becomes the RESPONSE."""

    def responder(index: int) -> ChatResponse:
        if index == 0:
            return _tool_response(
                "call-1",
                "department.delegate",
                {
                    "delegation_id": "delegate-3",
                    "steps": [
                        {
                            "step_id": "s1",
                            "team_id": "dept_production",
                            "task_type": "delegate.execute",
                            "prompt": "Research composting options",
                        }
                    ],
                },
            )
        return _text_response(
            "Which project should that go to? Please confirm the project "
            "by name and I will delegate it right away."
        )

    gateway = _SequenceGateway(responder)
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        return {"error": "project_id_required", "detail": "project_id is required (HTTP 422)"}

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(
        _directive_envelope(
            "Please have the production department research composting "
            "options and report back.",
            project_id="operator-direct",
        )
    )

    assert len(gateway.calls) == 2
    assert [name for name, _ in calls] == ["department.delegate"]
    assert "project_id" not in calls[0][1]
    feedback = _tool_messages(gateway.histories[1])
    assert "project_id_required" in feedback[0]["content"]
    assert len(published) == 1
    response = published[0].payload["response"]
    assert "Which project should that go to?" in response
    assert "422" not in response


@pytest.mark.anyio
async def test_human_directive_perpetual_tool_calls_stop_at_cap():
    """An LLM that always asks for tools stops at the bounded round cap and
    the accumulated tool summaries become the RESPONSE (no infinite loop)."""
    gateway = _SequenceGateway(
        lambda index: _tool_response(
            f"call-{index}", "project.status", {"project_id": PROJECT_ID}
        )
    )
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        return {"id": PROJECT_ID, "name": "Mulching Research", "state": "FEASIBILITY_CHECK"}

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(
        _directive_envelope("Please look into the mulching research effort and keep me posted.")
    )

    assert len(gateway.calls) == 3
    assert [name for name, _ in calls] == ["project.status"] * 3
    assert len(published) == 1
    assert "project.status result:" in published[0].payload["response"]
    assert "FEASIBILITY_CHECK" in published[0].payload["response"]


@pytest.mark.anyio
async def test_human_directive_text_only_turn_is_single_round():
    """A text-only first response ends the turn after one LLM call."""
    gateway = _SequenceGateway(lambda _index: _text_response("The capital of France is Paris."))
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        return {"error": "unexpected_tool"}

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(_directive_envelope("What is the capital of France?"))

    assert len(gateway.calls) == 1
    assert calls == []
    assert len(published) == 1
    assert published[0].payload["response"] == "The capital of France is Paris."


def _delegate_args(**extra: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "delegation_id": "delegate-bind",
        "steps": [
            {
                "step_id": "s1",
                "team_id": "dept_production",
                "task_type": "delegate.execute",
                "prompt": "Research mulching options",
            }
        ],
    }
    args.update(extra)
    return args


@pytest.mark.anyio
async def test_human_directive_delegate_binds_uuid_from_prose_when_arg_omitted():
    """Operator-direct envelope, UUID only in the operator's prose: the LLM
    omits project_id, so the turn injects the prose UUID and the final text
    (not raw tool summaries) becomes the RESPONSE."""

    def responder(index: int) -> ChatResponse:
        if index == 0:
            return _tool_response("call-1", "department.delegate", _delegate_args())
        return _text_response("Delegation delegate-bind is queued for dept_production.")

    gateway = _SequenceGateway(responder)
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        return {"delegation_id": kwargs["delegation_id"], "state": "QUEUED"}

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(
        _directive_envelope(
            "Please have the production department research mulching options "
            f"on project {PROJECT_ID} and report back.",
            project_id="operator-direct",
        )
    )

    assert len(calls) == 1
    assert calls[0][0] == "department.delegate"
    assert calls[0][1]["project_id"] == PROJECT_ID
    assert published[0].payload["response"] == (
        "Delegation delegate-bind is queued for dept_production."
    )
    assert "result:" not in published[0].payload["response"]


@pytest.mark.anyio
async def test_human_directive_delegate_sentinel_arg_is_replaced_by_prose_uuid():
    """The LLM copies the "operator-direct" sentinel from context into the
    delegate args; the turn must overwrite it with the prose UUID instead of
    letting the tool POST /projects/operator-direct/delegations."""

    def responder(index: int) -> ChatResponse:
        if index == 0:
            return _tool_response(
                "call-1",
                "department.delegate",
                _delegate_args(project_id="operator-direct"),
            )
        return _text_response("Delegation delegate-bind is queued for dept_production.")

    gateway = _SequenceGateway(responder)
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        return {"delegation_id": kwargs["delegation_id"], "state": "QUEUED"}

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(
        _directive_envelope(
            "Please have the production department research mulching options "
            f"on project {PROJECT_ID} and report back.",
            project_id="operator-direct",
        )
    )

    assert len(calls) == 1
    assert calls[0][1]["project_id"] == PROJECT_ID
    assert published[0].payload["response"] == (
        "Delegation delegate-bind is queued for dept_production."
    )


@pytest.mark.anyio
async def test_human_directive_delegate_binds_project_from_prior_status_args():
    """No UUID in the prose and an operator-direct envelope: round 1 the LLM
    names the project in project.status args, round 2 it omits project_id on
    department.delegate — the status-args UUID (the LLM's own choice) binds."""

    def responder(index: int) -> ChatResponse:
        if index == 0:
            return _tool_response("call-1", "project.status", {"project_id": PROJECT_ID})
        if index == 1:
            return _tool_response("call-2", "department.delegate", _delegate_args())
        return _text_response("I queued the follow-up research with dept_production.")

    gateway = _SequenceGateway(responder)
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        if tool_name == "project.status":
            return {"id": kwargs["project_id"], "name": "Mulching Research", "state": "ACTIVE"}
        return {"delegation_id": kwargs["delegation_id"], "state": "QUEUED"}

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(
        _directive_envelope(
            "Please check the mulching effort and have the production "
            "department keep researching mulching options.",
            project_id="operator-direct",
        )
    )

    assert [name for name, _ in calls] == ["project.status", "department.delegate"]
    assert calls[1][1]["project_id"] == PROJECT_ID
    assert published[0].payload["response"] == (
        "I queued the follow-up research with dept_production."
    )


@pytest.mark.anyio
async def test_human_directive_delegate_without_any_project_asks_clarifying_question():
    """No UUID anywhere and the LLM keeps delegating without a project: at
    the round cap the RESPONSE is the clarifying question — never the raw
    project_id_required summary or a 422 dump — and no sentinel is injected."""

    gateway = _SequenceGateway(
        lambda index: _tool_response(
            f"call-{index}", "department.delegate", _delegate_args()
        )
    )
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        return {
            "error": "project_id_required",
            "error_code": "project_id_required",
            "detail": "project_id is required and must be a UUID",
        }

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(
        _directive_envelope(
            "Please have the production department research composting "
            "options and report back.",
            project_id="operator-direct",
        )
    )

    assert len(gateway.calls) == 3
    assert [name for name, _ in calls] == ["department.delegate"] * 3
    assert all(kwargs.get("project_id") != "operator-direct" for _, kwargs in calls)
    assert all("project_id" not in kwargs for _, kwargs in calls)
    response = published[0].payload["response"]
    assert response == (
        "Which project should I delegate this to? Please name the project or its ID."
    )
    assert "422" not in response
    assert "project_id_required" not in response


@pytest.mark.parametrize(
    "instruction,expected_team_id",
    [
        (
            "Please have the production department research mulching "
            "options and report back.",
            "dept_production",
        ),
        (
            "Please have dept_qa look over the mulching research "
            "and report back.",
            "dept_qa",
        ),
        (
            "Please research mulching options and report back.",
            None,
        ),
    ],
)
@pytest.mark.anyio
async def test_human_directive_delegate_binds_team_from_instruction(
    instruction, expected_team_id
):
    """The LLM omits team_id on the delegate step: the turn injects the team
    named in the operator's own words (stem phrase or direct token), and
    leaves the step untouched when no team is named."""

    def responder(index: int) -> ChatResponse:
        if index == 0:
            args = _delegate_args()
            del args["steps"][0]["team_id"]
            return _tool_response("call-1", "department.delegate", args)
        return _text_response("Delegation delegate-bind is queued.")

    gateway = _SequenceGateway(responder)
    calls: list[tuple[str, dict[str, Any]]] = []

    async def fake_execute_tool(tool_name: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        calls.append((tool_name, kwargs))
        return {"delegation_id": kwargs["delegation_id"], "state": "QUEUED"}

    agent, published = _chat_agent(gateway, fake_execute_tool)
    await agent._handle_human_directive(_directive_envelope(instruction))

    assert len(calls) == 1
    assert calls[0][0] == "department.delegate"
    if expected_team_id is None:
        assert "team_id" not in calls[0][1]["steps"][0]
    else:
        assert calls[0][1]["steps"][0]["team_id"] == expected_team_id
    assert published[0].payload["response"] == "Delegation delegate-bind is queued."
