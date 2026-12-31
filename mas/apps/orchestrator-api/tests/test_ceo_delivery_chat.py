"""Natural CEO chat delivery/QA cycle, project resolution, and follow-up tests."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from orchestrator_api import main


class ChatStorage:
    def __init__(self) -> None:
        self.company_id = uuid4()
        self.projects: dict[str, dict[str, Any]] = {}
        self.workers = [
            {"id": uuid4(), "name": "coding_worker", "status": "ACTIVE", "team_id": "dept_qa"},
            {"id": uuid4(), "name": "tester", "status": "ACTIVE", "team_id": "dept_qa"},
        ]
        self.assignments = {
            self.company_id: [
                {
                    "worker_id": str(self.workers[0]["id"]),
                    "status": "ACTIVE",
                    "approval_required": False,
                    "department_id": "dept_qa",
                },
                {
                    "worker_id": str(self.workers[1]["id"]),
                    "status": "ACTIVE",
                    "approval_required": False,
                    "department_id": "dept_qa",
                },
            ]
        }
        self.config: dict[str, str] = {}
        self.cycles: list[dict[str, Any]] = []
        self.runs: dict[str, dict[str, Any]] = {}
        self.task_logs: list[dict[str, Any]] = []

    def add_project(self, name: str, *, state: str = "INIT") -> dict[str, Any]:
        project = {
            "id": uuid4(),
            "name": name,
            "state": state,
            "company_id": self.company_id,
        }
        self.projects[str(project["id"])] = project
        return project

    def add_cycle(self, project: dict[str, Any], **overrides: Any) -> dict[str, Any]:
        cycle = {
            "id": uuid4(),
            "project_id": project["id"],
            "company_id": self.company_id,
            "deliverable_name": project["name"],
            "objective": "Build the application",
            "requirements": ["CRUD API", "tests"],
            "status": "ACCEPTED",
            "cycle_number": 1,
            "max_cycles": 2,
            "max_cost_usd": 5.0,
            "cost_usd": 0.5,
            "implementation_worker_id": self.workers[0]["id"],
            "review_worker_id": self.workers[1]["id"],
            "current_implementation_run_id": None,
            "current_review_run_id": None,
            "last_accepted_run_id": None,
            "last_review_run_id": None,
            "seed_from_run_id": None,
            "artifact_revision": {},
            "qa_review": {},
            "findings": [],
            "verification": {},
            "correction_history": [],
            "escalation_reason": None,
            "created_by": "operator",
            "idempotency_key": f"cycle-{uuid4()}",
            "started_at": None,
            "completed_at": None,
            "created_at": datetime.now(tz=UTC),
            "updated_at": datetime.now(tz=UTC),
        }
        cycle.update(overrides)
        self.cycles.insert(0, cycle)
        return cycle

    async def get_config(self, key: str) -> str | None:
        return self.config.get(key)

    async def set_config(self, key: str, value: str) -> None:
        self.config[key] = value

    async def get_project(self, project_id: UUID) -> dict[str, Any] | None:
        project = self.projects.get(str(project_id))
        return dict(project) if project else None

    async def list_projects(self, *, limit: int = 100, **kwargs: Any) -> list[dict[str, Any]]:
        return [dict(project) for project in self.projects.values()][:limit]

    async def list_workers(self, **kwargs: Any) -> list[dict[str, Any]]:
        return [dict(worker) for worker in self.workers]

    async def list_company_worker_assignments(self, company_id: UUID) -> list[dict[str, Any]]:
        return [dict(row) for row in self.assignments.get(company_id, [])]

    async def list_delivery_cycles(
        self, *, project_id: UUID | None = None, limit: int = 100, **kwargs: Any
    ) -> list[dict[str, Any]]:
        rows = [
            dict(cycle)
            for cycle in self.cycles
            if project_id is None or str(cycle["project_id"]) == str(project_id)
        ]
        return rows[:limit]

    async def get_delivery_cycle(self, cycle_id: UUID) -> dict[str, Any] | None:
        for cycle in self.cycles:
            if str(cycle["id"]) == str(cycle_id):
                return dict(cycle)
        return None

    async def get_worker_run(self, run_id: UUID) -> dict[str, Any] | None:
        run = self.runs.get(str(run_id))
        return dict(run) if run else None

    async def list_worker_runs(self, **kwargs: Any) -> list[dict[str, Any]]:
        return []

    async def create_task_log(self, **kwargs: Any) -> None:
        self.task_logs.append(kwargs)


@pytest.mark.asyncio
async def test_natural_build_request_resolves_project_by_name_and_starts_delivery_cycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = ChatStorage()
    project = storage.add_project("Research Opportunity Tracker")
    captured: dict[str, Any] = {}

    async def fake_create_core(storage_arg, project_id, **kwargs):
        captured["project_id"] = project_id
        captured.update(kwargs)
        cycle = {
            "id": uuid4(),
            "project_id": project_id,
            "deliverable_name": kwargs.get("deliverable_name"),
            "objective": kwargs["objective"],
            "requirements": kwargs["requirements"],
            "status": "IMPLEMENTING",
            "cycle_number": 1,
            "max_cycles": kwargs["max_cycles"],
            "max_cost_usd": kwargs["max_cost_usd"],
            "cost_usd": 0.0,
            "current_implementation_run_id": uuid4(),
            "current_review_run_id": None,
            "last_accepted_run_id": None,
            "last_review_run_id": None,
            "artifact_revision": {},
            "qa_review": {},
            "findings": [],
            "verification": {},
            "correction_history": [],
            "escalation_reason": None,
        }
        return {"cycle": cycle, "created": True, "project": project}

    monkeypatch.setattr(main, "_storage", lambda: storage)
    monkeypatch.setattr(main, "_create_delivery_cycle_core", fake_create_core)

    instruction = (
        "Build the Research Opportunity Tracker application with a frontend, backend API, "
        "persistent database, CRUD opportunities, search, filters, status tracking, deadlines, "
        "validation, automated tests, and README. Use max 2 cycles with budget $4."
    )
    action = await main._handle_ceo_delivery_intent(
        instruction, principal="operator", chat_correlation_id="chat-request-1"
    )
    assert action is not None
    assert action["type"] == "delivery_cycle"
    assert action["status"] == "started"
    assert action["project"]["id"] == str(project["id"])
    assert captured["project_id"] == project["id"]
    assert captured["max_cycles"] == 2
    assert captured["max_cost_usd"] == pytest.approx(4.0)
    assert captured["idempotency_key"] == "ceo-delivery:chat-request-1"
    assert captured["deliverable_name"] == "Research Opportunity Tracker"
    assert "Research Opportunity Tracker" in captured["objective"]
    assert any("CRUD opportunities" in item for item in captured["requirements"])
    assert "Started bounded delivery cycle" in action["response"]
    assert {"kind": "project", "id": str(project["id"])} in main._ceo_response_evidence(action)["refs"]
    assert any(
        ref["kind"] == "delivery_cycle" and ref["id"] == str(action["delivery_cycle"]["id"])
        for ref in main._ceo_response_evidence(action)["refs"]
    )
    # The target project becomes the active chat context for follow-ups.
    context_key = f"{main._CEO_ACTIVE_PROJECT_CONFIG_PREFIX}operator"
    assert project["id"].hex in UUID(
        __import__("json").loads(storage.config[context_key])["project_id"]
    ).hex


@pytest.mark.asyncio
async def test_ambiguous_project_switch_asks_without_guessing(monkeypatch) -> None:
    storage = ChatStorage()
    storage.add_project("Alpha Tracker")
    storage.add_project("Beta Tracker")
    monkeypatch.setattr(main, "_storage", lambda: storage)

    action = await main._handle_ceo_delivery_intent(
        "switch to project Tracker", principal="operator"
    )
    assert action is not None
    assert action["type"] == "delivery_project_switch"
    assert action["status"] == "ambiguous_project"
    assert "More than one project matches" in action["response"]
    assert "Alpha Tracker" in action["response"]
    assert "Beta Tracker" in action["response"]
    assert not storage.config


@pytest.mark.asyncio
async def test_switch_and_status_followups_use_active_project_context(monkeypatch) -> None:
    storage = ChatStorage()
    alpha = storage.add_project("Alpha Tracker")
    beta = storage.add_project("Beta Tracker")
    beta_cycle = storage.add_cycle(
        beta,
        status="ACCEPTED",
        cycle_number=2,
        max_cycles=2,
        last_accepted_run_id=uuid4(),
        last_review_run_id=uuid4(),
        artifact_revision={
            "implementation_run_id": str(uuid4()),
            "manifest_sha256": "a" * 64,
            "artifact_count": 7,
        },
        qa_review={
            "verdict": "PASS",
            "findings": [],
        },
        verification={
            "independent_review": "PASSED",
            "final_acceptance": "ACCEPTED",
        },
    )
    monkeypatch.setattr(main, "_storage", lambda: storage)

    switched = await main._handle_ceo_delivery_intent(
        "switch to project Beta Tracker", principal="operator"
    )
    assert switched["status"] == "switched"
    assert switched["project"]["id"] == str(beta["id"])
    assert "Final acceptance: ACCEPTED" in switched["response"]
    assert "7 files" in switched["response"]

    # A bare follow-up status has no project name but uses the active context.
    status = await main._handle_ceo_delivery_intent("status", principal="operator")
    assert status["type"] == "delivery_cycle"
    assert status["status"] == "read"
    assert status["project"]["id"] == str(beta["id"])
    assert status["delivery_cycle"]["id"] == str(beta_cycle["id"])
    assert "Final acceptance: ACCEPTED" in status["response"]
    assert "Independent QA" in status["response"] or "independent QA" in status["response"]
    # Switching to Alpha changes the context for the next bare follow-up.
    await main._handle_ceo_delivery_intent("switch to project Alpha Tracker", principal="operator")
    alpha_status = await main._handle_ceo_delivery_intent("status", principal="operator")
    assert alpha_status["project"]["id"] == str(alpha["id"])
    assert "no delivery cycle yet" in alpha_status["response"]


@pytest.mark.asyncio
async def test_status_reports_escalated_verification_blocker_honestly(monkeypatch) -> None:
    storage = ChatStorage()
    project = storage.add_project("Broken Sandbox Project")
    storage.add_cycle(
        project,
        status="ESCALATED",
        escalation_reason="sandbox_unavailable: required isolated verification was unavailable",
        findings=[
            {
                "id": "SANDBOX_UNAVAILABLE",
                "severity": "blocking",
                "summary": "gVisor runtime unavailable",
                "code": "SANDBOX_UNAVAILABLE",
            }
        ],
        verification={"qa_verification": {"tests": {"status": "SANDBOX_UNAVAILABLE"}}},
        completed_at=datetime.now(tz=UTC),
    )
    monkeypatch.setattr(main, "_storage", lambda: storage)

    action = await main._handle_ceo_delivery_intent(
        "show verification blockers for project Broken Sandbox Project", principal="operator"
    )
    assert action is not None
    assert action["status"] == "read"
    assert "Final acceptance: NOT ACCEPTED" in action["response"]
    assert "SANDBOX_UNAVAILABLE" in action["response"]
    assert "sandbox_unavailable" in action["response"]
    assert "NOT ACCEPTED" in action["response"]


@pytest.mark.asyncio
async def test_correction_followup_creates_seeded_new_cycle(monkeypatch) -> None:
    storage = ChatStorage()
    project = storage.add_project("Expense Tracker")
    accepted_run_id = uuid4()
    storage.runs[str(accepted_run_id)] = {
        "id": accepted_run_id,
        "project_id": project["id"],
        "state": "SUCCEEDED",
        "result_json": {"success": True},
    }
    storage.add_cycle(
        project,
        idempotency_key="old-cycle",
        objective="Build an expense tracker",
        requirements=["CSV upload"],
        status="ACCEPTED",
        last_accepted_run_id=accepted_run_id,
        findings=[],
    )
    captured: dict[str, Any] = {}

    async def fake_create_core(storage_arg, project_id, **kwargs):
        captured.update(kwargs)
        cycle = {
            "id": uuid4(),
            "project_id": project_id,
            "status": "IMPLEMENTING",
            "cycle_number": 1,
            "max_cycles": kwargs["max_cycles"],
            "current_implementation_run_id": uuid4(),
            "artifact_revision": {},
            "qa_review": {},
            "findings": [],
            "verification": {},
            "correction_history": [],
            "escalation_reason": None,
        }
        return {"cycle": cycle, "created": True, "project": project}

    monkeypatch.setattr(main, "_storage", lambda: storage)
    monkeypatch.setattr(main, "_create_delivery_cycle_core", fake_create_core)

    action = await main._handle_ceo_delivery_intent(
        "revise it to add category filters and a monthly report",
        principal="operator",
        chat_correlation_id="chat-correction-1",
    )
    assert action is not None
    assert action["status"] == "started"
    assert captured["seed_from_run_id"] == accepted_run_id
    assert "Build an expense tracker" in captured["objective"]
    assert "revise it to add category filters" in captured["objective"]
    assert captured["idempotency_key"] == "ceo-delivery:chat-correction-1"
    assert "CSV upload" in captured["requirements"]


@pytest.mark.asyncio
async def test_active_cycle_followup_advances_without_duplicate_cycle(monkeypatch) -> None:
    storage = ChatStorage()
    project = storage.add_project("Active Project")
    cycle = storage.add_cycle(
        project,
        status="REVIEWING",
        current_implementation_run_id=uuid4(),
        current_review_run_id=uuid4(),
    )
    ticked: list[UUID] = []

    async def fake_tick(storage_arg, cycle_id):
        ticked.append(cycle_id)
        return cycle

    async def fail_create_core(*args, **kwargs):
        raise AssertionError("must not dispatch a duplicate cycle while active")

    monkeypatch.setattr(main, "_storage", lambda: storage)
    monkeypatch.setattr(main, "_tick_delivery_cycle_and_log", fake_tick)
    monkeypatch.setattr(main, "_create_delivery_cycle_core", fail_create_core)

    action = await main._handle_ceo_delivery_intent(
        "continue delivery cycle for Active Project", principal="operator"
    )
    assert action is not None
    assert action["status"] == "active"
    assert ticked == [cycle["id"]]
    assert "already active" in action["response"]


@pytest.mark.asyncio
async def test_project_creation_request_is_not_stolen_by_delivery_handler(monkeypatch) -> None:
    storage = ChatStorage()
    monkeypatch.setattr(main, "_storage", lambda: storage)
    action = await main._handle_ceo_delivery_intent(
        "Create a project named New Tracker for a CRUD app",
        principal="operator",
    )
    assert action is None


def test_delivery_chat_predicate_keeps_existing_control_plane_routes() -> None:
    assert main._is_ceo_delivery_chat_intent("Build the tracker application for project X") is True
    assert main._is_ceo_delivery_chat_intent("switch to project Beta Tracker") is True
    assert main._is_ceo_delivery_chat_intent("status") is True
    assert main._is_ceo_delivery_chat_intent("Create a password for the test account") is False
    assert main._is_ceo_delivery_chat_intent("Show company overview.") is False
    assert main._ceo_operator_intent_is_api_owned("Create a password for the test account") is False


def test_project_creation_with_new_project_wording_is_not_delivery_intent() -> None:
    instruction = (
        "Initialize a new project named 'Research Opportunity Tracker' with "
        "description 'Track research opportunities with deadlines and status.'"
    )
    assert main._is_ceo_delivery_chat_intent(instruction) is False


@pytest.mark.asyncio
async def test_project_creation_with_new_project_wording_returns_no_delivery_action(monkeypatch) -> None:
    storage = ChatStorage()
    monkeypatch.setattr(main, "_storage", lambda: storage)
    action = await main._handle_ceo_delivery_intent(
        "Initialize a new project named 'Research Opportunity Tracker' with "
        "description 'Track research opportunities with deadlines and status.'",
        principal="operator",
    )
    assert action is None
