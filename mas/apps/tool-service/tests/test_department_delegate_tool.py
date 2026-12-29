"""department.delegate tool: role pinning + CEO principal forwarding."""

from __future__ import annotations

from typing import Any

import pytest
from tool_service.tools import project as project_tools

from mas_core.protocols.enums import AgentRole


def test_delegate_tool_roles_pinned():
    tool = project_tools.DepartmentDelegateTool()
    assert tool.name == "department.delegate"
    assert set(tool.allowed_roles) == {AgentRole.ORCHESTRATOR, AgentRole.EXECUTIVE}
    assert AgentRole.WORKER in tool.blocked_roles
    status = project_tools.DepartmentDelegateStatusTool()
    assert set(status.allowed_roles) == {AgentRole.ORCHESTRATOR, AgentRole.EXECUTIVE}
    assert AgentRole.WORKER in status.blocked_roles


@pytest.mark.anyio
async def test_delegate_tool_forwards_intent_only_with_ceo_principal(monkeypatch):
    captured = {}

    async def fake_post(path, body, *, context=None, principal="service"):
        captured.update({"path": path, "body": body, "principal": principal})
        return {"delegation_id": body["delegation_id"], "state": "QUEUED"}

    monkeypatch.setattr(project_tools, "orch_post", fake_post)
    result = await project_tools.DepartmentDelegateTool().execute(
        project_id="00000000-0000-4000-a000-000000000802",
        delegation_id="plan-1",
        steps=[{
            "step_id": "s1", "team_id": "dept_production",
            "task_type": "research.fetch", "prompt": "go",
            "worker_id": "must-not-forward",
        }],
        _aiat_context={"caller_role": "orchestrator", "caller_id": "ceo"},
    )
    assert captured["path"] == "/projects/00000000-0000-4000-a000-000000000802/delegations"
    assert captured["principal"] == "ceo"
    assert captured["body"]["delegation_id"] == "plan-1"
    assert result["state"] == "QUEUED"


@pytest.mark.parametrize("project_id", ["", "operator-direct", "not-a-uuid", None])
@pytest.mark.anyio
async def test_delegate_tool_rejects_non_uuid_project_id_without_posting(
    monkeypatch, project_id
):
    posted: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    async def fake_post(*args: Any, **kwargs: Any) -> dict[str, Any]:
        posted.append((args, kwargs))
        return {}

    monkeypatch.setattr(project_tools, "orch_post", fake_post)
    kwargs: dict[str, Any] = (
        {} if project_id is None else {"project_id": project_id}
    )
    result = await project_tools.DepartmentDelegateTool().execute(
        delegation_id="plan-1",
        steps=[{
            "step_id": "s1", "team_id": "dept_production",
            "task_type": "research.fetch", "prompt": "go",
        }],
        **kwargs,
    )

    assert result["error"] == "project_id_required"
    assert result["error_code"] == "project_id_required"
    assert posted == []
