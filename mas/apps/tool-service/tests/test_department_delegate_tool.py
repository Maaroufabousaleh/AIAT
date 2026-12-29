"""department.delegate tool: role pinning + CEO principal forwarding."""

from __future__ import annotations

from typing import Any

import httpx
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
    assert captured["body"]["steps"] == [{
        "step_id": "s1", "team_id": "dept_production",
        "task_type": "research.fetch", "prompt": "go",
    }]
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


_PROJECT_ID = "00000000-0000-4000-a000-000000000802"
_STEP_KEYS = {
    "step_id", "team_id", "task_type", "prompt",
    "budget_usd", "depends_on", "expected_output",
}


def _capture_post(monkeypatch, captured):
    async def fake_post(path, body, *, context=None, principal="service"):
        captured.update({"path": path, "body": body, "principal": principal})
        return {"delegation_id": body["delegation_id"], "state": "QUEUED"}

    monkeypatch.setattr(project_tools, "orch_post", fake_post)


@pytest.mark.parametrize(
    "kwargs,expected_steps",
    [
        (
            {
                "steps": [{
                    "team_id": "dept_production", "task": "Research X",
                    "worker_id": "must-not-forward", "junk": 1,
                }],
            },
            [{
                "step_id": "s1", "team_id": "dept_production",
                "task_type": "delegate.execute", "prompt": "Research X",
            }],
        ),
        (
            {
                "steps": {
                    "step_id": "plan-step", "team_id": "dept_production",
                    "task_type": "research.fetch", "objective": "Objective text",
                    "budget_usd": 12.5, "extra": "drop",
                    "expected_output": {"doc_type": "report", "bogus": "drop"},
                },
            },
            [{
                "step_id": "plan-step", "team_id": "dept_production",
                "task_type": "research.fetch", "prompt": "Objective text",
                "budget_usd": 12.5, "expected_output": {"doc_type": "report"},
            }],
        ),
        (
            {"team_id": "dept_production", "description": "Top-level task"},
            [{
                "step_id": "s1", "team_id": "dept_production",
                "task_type": "delegate.execute", "prompt": "Top-level task",
            }],
        ),
        (
            # Colloquial stem + free-form task_type: stem resolves via the
            # canonical registry, unknown task_type defaults.
            {
                "steps": [{
                    "team_id": "production", "task_type": "research_mulching",
                    "prompt": "Research mulching",
                }],
            },
            [{
                "step_id": "s1", "team_id": "dept_production",
                "task_type": "delegate.execute", "prompt": "Research mulching",
            }],
        ),
        (
            {
                "steps": [{
                    "team_id": "Production Department",
                    "task_type": "research.collect", "prompt": "Research X",
                }],
            },
            [{
                "step_id": "s1", "team_id": "dept_production",
                "task_type": "research.collect", "prompt": "Research X",
            }],
        ),
        (
            {
                "steps": [{
                    "team_id": "quality", "task_type": "qa.review",
                    "prompt": "Review X",
                }],
            },
            [{
                "step_id": "s1", "team_id": "dept_qa",
                "task_type": "qa.review", "prompt": "Review X",
            }],
        ),
        (
            # Unknown team passes through unchanged (normalized) so the
            # orchestrator rejects it honestly instead of guessing here.
            {
                "steps": [{
                    "team_id": "wizards", "task_type": "delegate.execute",
                    "prompt": "Research X",
                }],
            },
            [{
                "step_id": "s1", "team_id": "wizards",
                "task_type": "delegate.execute", "prompt": "Research X",
            }],
        ),
    ],
)
@pytest.mark.anyio
async def test_delegate_tool_normalizes_freeform_llm_steps(monkeypatch, kwargs, expected_steps):
    captured: dict[str, Any] = {}
    _capture_post(monkeypatch, captured)
    await project_tools.DepartmentDelegateTool().execute(
        project_id=_PROJECT_ID, delegation_id="plan-1", **kwargs,
    )
    assert captured["body"]["steps"] == expected_steps
    for step in captured["body"]["steps"]:
        assert set(step) <= _STEP_KEYS
        assert {"step_id", "team_id", "task_type", "prompt"} <= set(step)


@pytest.mark.anyio
async def test_delegate_tool_surfaces_orchestrator_422_detail(monkeypatch):
    request = httpx.Request(
        "POST", f"http://orchestrator-api:8000/projects/{_PROJECT_ID}/delegations"
    )
    response = httpx.Response(
        422,
        json={"detail": [{
            "loc": ["body", "steps", 0, "prompt"], "msg": "Field required",
            "type": "missing",
        }]},
        request=request,
    )

    async def fake_post(*args: Any, **kwargs: Any):
        raise httpx.HTTPStatusError("422 Unprocessable Entity", request=request, response=response)

    monkeypatch.setattr(project_tools, "orch_post", fake_post)
    result = await project_tools.DepartmentDelegateTool().execute(
        project_id=_PROJECT_ID,
        delegation_id="plan-1",
        steps=[{"team_id": "dept_production", "prompt": "go"}],
    )
    assert result["error_code"] == "TOOL_ERROR"
    assert result["status_code"] == 422
    assert "Field required" in result["detail"]
    assert "prompt" in result["detail"]


@pytest.mark.anyio
async def test_delegate_tool_propagates_orchestrator_5xx(monkeypatch):
    request = httpx.Request(
        "POST", f"http://orchestrator-api:8000/projects/{_PROJECT_ID}/delegations"
    )
    response = httpx.Response(503, text="unavailable", request=request)

    async def fake_post(*args: Any, **kwargs: Any):
        raise httpx.HTTPStatusError("503 Unavailable", request=request, response=response)

    monkeypatch.setattr(project_tools, "orch_post", fake_post)
    with pytest.raises(httpx.HTTPStatusError):
        await project_tools.DepartmentDelegateTool().execute(
            project_id=_PROJECT_ID,
            delegation_id="plan-1",
            steps=[{"team_id": "dept_production", "prompt": "go"}],
        )


@pytest.mark.anyio
async def test_delegate_status_tool_behavior_unchanged(monkeypatch):
    captured: dict[str, Any] = {}

    async def fake_get(path, *, context=None, principal="service"):
        captured.update({"path": path, "principal": principal})
        return {"id": "plan-1", "state": "QUEUED"}

    monkeypatch.setattr(project_tools, "orch_get", fake_get)
    result = await project_tools.DepartmentDelegateStatusTool().execute(
        project_id=_PROJECT_ID, delegation_id="plan-1",
    )
    assert captured == {
        "path": f"/projects/{_PROJECT_ID}/delegations/plan-1",
        "principal": "ceo",
    }
    assert result["state"] == "QUEUED"
