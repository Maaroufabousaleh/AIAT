"""Governed CEO delegation: principal gate, dept resolution, ceiling,
budget clamp, idempotency keys, flow-mode compile, read projection."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import pytest

WORKER_ID = UUID("00000000-0000-4000-a000-000000000801")
DEPT_ID = uuid4()
PROJECT_ID = UUID("00000000-0000-4000-a000-000000000802")
COMPANY_ID = UUID("00000000-0000-4000-a000-000000000803")
CAP_ID = uuid4()


def _request(principal="ceo", team_header="exec_ceo"):
    headers = {}
    if team_header is not None:
        headers["x-aiat-team-id"] = team_header
    return SimpleNamespace(
        state=SimpleNamespace(aiat_auth_principal=principal), headers=headers
    )


def _storage(*, assignment_grants=("web_search", "blob.upload"), budget=2.0,
             project_state="IN_PROGRESS", with_company=True):
    worker = {
        "id": WORKER_ID, "name": "research_worker", "status": "ACTIVE",
        "team_id": "dept_production", "capability_ids": [CAP_ID],
        "model_mode": "aiat_gateway", "model_profile_id": "research-profile",
        "active_adapter_id": uuid4(), "active_shell_version_id": uuid4(),
    }
    assignment = {
        "id": uuid4(), "company_id": COMPANY_ID, "worker_id": WORKER_ID,
        "department_id": DEPT_ID, "status": "ACTIVE",
        "tool_grants": list(assignment_grants), "permission_grants": [],
        "budget": {"max_cost_usd": budget}, "approval_required": False,
    }
    project = {
        "id": PROJECT_ID, "state": project_state,
        "company_id": COMPANY_ID if with_company else None,
    }
    return SimpleNamespace(
        get_project=AsyncMock(return_value=project),
        list_company_departments=AsyncMock(return_value=[
            {"id": DEPT_ID, "department_key": "dept_production", "status": "ACTIVE"},
        ]),
        list_company_worker_assignments=AsyncMock(return_value=[assignment]),
        get_worker=AsyncMock(return_value=worker),
        get_capability=AsyncMock(return_value={
            "id": CAP_ID, "required_tools": ["web_search", "blob.upload"],
        }),
        list_workers=AsyncMock(return_value=[worker]),
        get_flow_instance_by_project=AsyncMock(return_value=None),
        create_task_log=AsyncMock(return_value=None),
        list_worker_runs=AsyncMock(return_value=[]),
    )


def _req(**step_overrides):
    import orchestrator_api.main as main

    step = {
        "step_id": "s1", "team_id": "dept_production",
        "task_type": "research.fetch", "prompt": "Research X",
    }
    step.update(step_overrides)
    return main.DelegationRequest(delegation_id="plan-1", steps=[step])


@pytest.mark.anyio
async def test_delegation_dispatches_resolved_worker_with_governed_keys(monkeypatch):
    import orchestrator_api.main as main

    captured = {}

    async def fake_dispatch(req):
        captured["req"] = req
        return {"run_id": str(uuid4()), "state": "QUEUED"}

    monkeypatch.setattr(main, "_storage", lambda: _storage())
    monkeypatch.setattr(main, "_dispatch_worker_run", fake_dispatch)

    result = await main.create_project_delegation(PROJECT_ID, _req(), _request())

    assert result["mode"] == "worker_runs"
    assert result["steps"][0]["worker_id"] == str(WORKER_ID)
    req = captured["req"]
    assert req.worker_id == WORKER_ID
    assert req.idempotency_key == "delegation:plan-1:s1"
    assert req.project_id == PROJECT_ID
    assert req.tool_grants == [] and req.permission_requirements == []
    assert req.resolved_model_profile is None
    assert req.requested_model_profile is None
    ext = req.runtime_extensions["delegation"]
    assert ext["team_id"] == "dept_production"
    assert ext["requested_by_principal"] == "ceo"
    assert result["steps"][0]["budget_usd"] == 2.0  # assignment cap fills default


@pytest.mark.anyio
async def test_delegation_budget_clamped_to_assignment_cap(monkeypatch):
    import orchestrator_api.main as main

    captured = {}

    async def fake_dispatch(req):
        captured["req"] = req
        return {"run_id": str(uuid4()), "state": "QUEUED"}

    monkeypatch.setattr(main, "_storage", lambda: _storage(budget=1.5))
    monkeypatch.setattr(main, "_dispatch_worker_run", fake_dispatch)

    result = await main.create_project_delegation(
        PROJECT_ID, _req(budget_usd=9.0), _request()
    )
    assert result["steps"][0]["budget_clamped"] is True
    assert captured["req"].budget_usd == 1.5


@pytest.mark.anyio
async def test_worker_principal_denied_403(monkeypatch):
    import orchestrator_api.main as main

    monkeypatch.setattr(main, "_storage", lambda: _storage())
    with pytest.raises(main.HTTPException) as exc:
        await main.create_project_delegation(
            PROJECT_ID, _req(), _request(principal="worker", team_header="dept_production")
        )
    assert exc.value.status_code == 403


@pytest.mark.anyio
async def test_ceo_principal_without_team_header_denied(monkeypatch):
    import orchestrator_api.main as main

    monkeypatch.setattr(main, "_storage", lambda: _storage())
    with pytest.raises(main.HTTPException) as exc:
        await main.create_project_delegation(
            PROJECT_ID, _req(), _request(team_header=None)
        )
    assert exc.value.status_code == 403


@pytest.mark.anyio
async def test_ceiling_exceed_denied(monkeypatch):
    import orchestrator_api.main as main

    async def fail_dispatch(req):  # must never be reached
        raise AssertionError("dispatch attempted despite ceiling excess")

    monkeypatch.setattr(main, "_storage", lambda: _storage(assignment_grants=("web_search",)))
    monkeypatch.setattr(main, "_dispatch_worker_run", fail_dispatch)
    with pytest.raises(main.HTTPException) as exc:
        await main.create_project_delegation(PROJECT_ID, _req(), _request())
    assert exc.value.status_code == 403
    assert "blob.upload" in str(exc.value.detail)


@pytest.mark.anyio
async def test_cross_company_assignment_denied(monkeypatch):
    import orchestrator_api.main as main

    storage = _storage()
    storage.list_company_worker_assignments = AsyncMock(return_value=[])  # other-company project
    monkeypatch.setattr(main, "_storage", lambda: storage)
    with pytest.raises(main.HTTPException) as exc:
        await main.create_project_delegation(PROJECT_ID, _req(), _request())
    assert exc.value.status_code == 403


@pytest.mark.anyio
async def test_terminal_project_denied(monkeypatch):
    import orchestrator_api.main as main

    monkeypatch.setattr(main, "_storage", lambda: _storage(project_state="COMPLETED"))
    with pytest.raises(main.HTTPException) as exc:
        await main.create_project_delegation(PROJECT_ID, _req(), _request())
    assert exc.value.status_code == 409


@pytest.mark.anyio
async def test_forbidden_execution_fields_rejected_by_schema():
    import orchestrator_api.main as main
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        main.DelegationRequest(delegation_id="x", steps=[{
            "step_id": "s1", "team_id": "dept_production", "task_type": "t",
            "prompt": "p", "worker_id": str(uuid4()),
        }])


@pytest.mark.anyio
async def test_dependent_plan_compiles_flow(monkeypatch):
    import orchestrator_api.main as main

    seen = {}

    async def fake_create_flow(req):
        seen["definition"] = req.definition_json
        return {"id": str(uuid4())}

    async def fake_create_instance(req):
        seen["instance_flow_id"] = req.flow_id
        return {"id": str(uuid4())}

    async def fake_flow_action(instance_id, req):
        seen["start_action"] = req.action
        return {"id": str(instance_id), "status": "RUNNING"}

    async def fake_node_action(instance_id, req):
        seen["first_node"] = (req.node_id, req.action)
        return {"id": str(instance_id), "status": "RUNNING"}

    base_storage = _storage()
    qa_dept_id = uuid4()
    base_storage.list_company_departments = AsyncMock(return_value=[
        {"id": DEPT_ID, "department_key": "dept_production", "status": "ACTIVE"},
        {"id": qa_dept_id, "department_key": "dept_qa", "status": "ACTIVE"},
    ])
    base_storage.list_company_worker_assignments = AsyncMock(return_value=[
        {"id": uuid4(), "company_id": COMPANY_ID, "worker_id": WORKER_ID,
         "department_id": DEPT_ID, "status": "ACTIVE",
         "tool_grants": ["web_search", "blob.upload"], "permission_grants": [],
         "budget": {"max_cost_usd": 2.0}, "approval_required": False},
        {"id": uuid4(), "company_id": COMPANY_ID, "worker_id": WORKER_ID,
         "department_id": qa_dept_id, "status": "ACTIVE",
         "tool_grants": ["web_search", "blob.upload"], "permission_grants": [],
         "budget": {"max_cost_usd": 2.0}, "approval_required": False},
    ])
    monkeypatch.setattr(main, "_storage", lambda: base_storage)
    monkeypatch.setattr(main, "create_flow", fake_create_flow)
    monkeypatch.setattr(main, "create_flow_instance", fake_create_instance)
    monkeypatch.setattr(main, "flow_instance_action", fake_flow_action)
    monkeypatch.setattr(main, "_apply_flow_node_action", fake_node_action)

    req = main.DelegationRequest(delegation_id="plan-flow", steps=[
        {"step_id": "research", "team_id": "dept_production",
         "task_type": "research.fetch", "prompt": "collect"},
        {"step_id": "qa", "team_id": "dept_qa", "task_type": "qa.review",
         "prompt": "review", "depends_on": ["research"]},
    ])
    # dept_qa has no company department row in the fake: resolver falls to
    # assignment scan (no dept row -> any ACTIVE assignment matches), so the
    # same worker resolves; compilation is what is under test here.
    result = await main.create_project_delegation(PROJECT_ID, req, _request())

    assert result["mode"] == "flow"
    edges = {(e["source"], e["target"]) for e in seen["definition"]["edges"]}
    assert ("research", "qa") in edges
    assert ("start", "research") in edges
    assert seen["first_node"] == ("start", "complete")
    nodes = {n["id"]: n for n in seen["definition"]["nodes"]}
    assert nodes["research"]["config"]["worker_id"] == str(WORKER_ID)
    assert "model_resolution_snapshot_id" not in str(seen["definition"])


@pytest.mark.anyio
async def test_delegation_read_projection(monkeypatch):
    import orchestrator_api.main as main

    run = {
        "id": uuid4(), "project_id": PROJECT_ID, "worker_id": WORKER_ID,
        "state": "SUCCEEDED", "task_type": "research.fetch",
        "flow_instance_id": None, "flow_node_execution_id": None,
        "created_at": "2026-12-29T00:00:00Z",
        "request_json": {"extensions": {"delegation": {
            "delegation_id": "plan-1", "step_id": "s1",
            "team_id": "dept_production", "depends_on": [],
            "requested_by_principal": "ceo", "expected_output": None,
        }}},
    }
    storage = _storage()
    storage.list_worker_runs = AsyncMock(return_value=[run])
    monkeypatch.setattr(main, "_storage", lambda: storage)
    monkeypatch.setattr(main, "_publish_router_envelope", AsyncMock(return_value=True))
    main._delegation_completion_notified.clear()

    plans = await main.list_project_delegations(PROJECT_ID, _request(principal="service", team_header=None))
    assert plans[0]["delegation_id"] == "plan-1"
    assert plans[0]["state"] == "SUCCEEDED"
    assert plans[0]["steps"][0]["run_id"] == str(run["id"])


def test_chat_delegation_predicate_routes_deterministic_only():
    import orchestrator_api.main as main

    # Deterministic command (team token + project UUID): API-owned, so the
    # orchestrator handler runs it and exec-CEO skips the envelope.
    assert main._ceo_operator_intent_is_api_owned(
        f"Delegate to dept_production {PROJECT_ID}: Research pricing"
    ) is True
    assert main._ceo_operator_intent_is_api_owned(
        f"delegate the launch brief to office_cfo for project {PROJECT_ID}"
    ) is True
    # Conversational delegation (no team token / no UUID): not API-owned;
    # falls through to the exec-CEO LLM turn with department.delegate.
    assert main._ceo_operator_intent_is_api_owned(
        "Please delegate the pricing research to the production department"
    ) is False
    assert main._ceo_operator_intent_is_api_owned(
        "delegate the pricing research to dept_production"
    ) is False
    assert main._ceo_operator_intent_is_api_owned(
        f"delegate the pricing research for project {PROJECT_ID}"
    ) is False


def test_conversational_task_without_delegate_verb_is_not_api_owned():
    import orchestrator_api.main as main

    # Live misroute shape: no "delegat*" verb, so the deterministic
    # delegation branch never fires; the department token alone used to
    # make this api-owned and return the company_overview dump.
    assert main._ceo_operator_intent_is_api_owned(
        "Please have the production department research mulching options "
        "for dry-climate vegetable gardens and report back with sources."
    ) is False
    assert main._ceo_operator_intent_is_api_owned(
        "Ask the finance department to investigate pricing trends for the company"
    ) is False
    assert main._ceo_operator_intent_is_api_owned(
        "Have the production department produce a summary of mulching options"
    ) is False
    # Pure company-overview queries stay api-owned (unchanged).
    assert main._ceo_operator_intent_is_api_owned("Show company overview.") is True
    assert (
        main._ceo_operator_intent_is_api_owned(
            "How many departments and workers are there?"
        )
        is True
    )
    assert main._ceo_operator_intent_is_api_owned("What is the company org graph?") is True


@pytest.mark.anyio
async def test_ceo_chat_delegate_creates_one_delegation_idempotently(monkeypatch):
    import orchestrator_api.main as main

    runs_by_key: dict[str, dict] = {}
    dispatched: list = []

    async def fake_dispatch(req):
        dispatched.append(req)
        # Mirror _dispatch_worker_run idempotency: same key, same run.
        if req.idempotency_key not in runs_by_key:
            runs_by_key[req.idempotency_key] = {
                "run_id": str(uuid4()), "state": "QUEUED",
            }
        return runs_by_key[req.idempotency_key]

    monkeypatch.setattr(main, "_storage", lambda: _storage())
    monkeypatch.setattr(main, "_dispatch_worker_run", fake_dispatch)

    instruction = f"Delegate to dept_production {PROJECT_ID}: Research pricing"
    action = await main._handle_ceo_operator_intent(
        instruction,
        principal="operator",
        project_create_idempotency_key="chat-msg-1",
    )
    retry = await main._handle_ceo_operator_intent(
        instruction,
        principal="operator",
        project_create_idempotency_key="chat-msg-1",
    )

    expected_id = str(uuid5(NAMESPACE_URL, "aiat:ceo-chat-delegation:chat-msg-1"))
    assert action["type"] == "department_delegation"
    assert action["status"] == "delegated"
    assert action["delegation_id"] == expected_id
    assert retry["delegation_id"] == expected_id
    assert f"Delegated to dept_production on project {PROJECT_ID}" in action["response"]
    # Exactly one logical delegation/worker run despite the retry.
    assert list(runs_by_key) == [f"delegation:{expected_id}:s1"]
    req = dispatched[0]
    assert req.project_id == PROJECT_ID
    assert req.task_input["prompt"] == "Research pricing"
    ext = req.runtime_extensions["delegation"]
    assert ext["requested_by_principal"] == "operator"
    assert ext["chat_correlation_id"] == "chat-msg-1"
    assert ext["team_id"] == "dept_production"


@pytest.mark.anyio
async def test_ceo_chat_delegate_rejection_reports_without_dispatch(monkeypatch):
    import orchestrator_api.main as main

    async def fail_dispatch(req):  # must never be reached
        raise AssertionError("dispatch attempted for a rejected delegation")

    monkeypatch.setattr(
        main, "_storage", lambda: _storage(project_state="COMPLETED"),
    )
    monkeypatch.setattr(main, "_dispatch_worker_run", fail_dispatch)

    action = await main._handle_ceo_delegation_intent(
        f"Delegate to dept_production {PROJECT_ID}: Research pricing",
        principal="operator",
        chat_correlation_id="chat-msg-2",
    )

    assert action["status"] == "not_delegated"
    assert "Nothing was dispatched" in action["response"]
