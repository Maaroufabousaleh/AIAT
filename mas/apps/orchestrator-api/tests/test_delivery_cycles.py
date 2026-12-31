"""End-to-end delivery cycle state-machine tests with durable-style fake storage."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from orchestrator_api import delivery_cycles as dc


def _sha(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


class FakeStorage:
    def __init__(self, *, workspace_root: Path) -> None:
        self.workspace_root = workspace_root
        self.project_id = uuid4()
        self.company_id = uuid4()
        self.projects = {
            str(self.project_id): {
                "id": self.project_id,
                "company_id": self.company_id,
                "state": "EXECUTING",
            }
        }
        self.workers = [
            {
                "id": uuid4(),
                "name": "coding_worker",
                "status": "ACTIVE",
                "team_id": "dept_qa",
            },
            {
                "id": uuid4(),
                "name": "tester",
                "status": "ACTIVE",
                "team_id": "dept_qa",
            },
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
        self.runs: dict[str, dict[str, Any]] = {}
        self.cycles: dict[str, dict[str, Any]] = {}
        self.task_logs: list[dict[str, Any]] = []

    async def get_project(self, project_id: UUID) -> dict[str, Any] | None:
        return self.projects.get(str(project_id))

    async def list_workers(self, **kwargs: Any) -> list[dict[str, Any]]:
        return [dict(worker) for worker in self.workers]

    async def list_company_worker_assignments(self, company_id: UUID) -> list[dict[str, Any]]:
        return [dict(row) for row in self.assignments.get(company_id, [])]

    async def get_worker_run(self, run_id: UUID) -> dict[str, Any] | None:
        row = self.runs.get(str(run_id))
        return dict(row) if row else None

    async def create_delivery_cycle(self, **kwargs: Any) -> tuple[dict[str, Any], bool]:
        for row in self.cycles.values():
            if (
                row["project_id"] == kwargs["project_id"]
                and row["idempotency_key"] == kwargs["idempotency_key"]
            ):
                return dict(row), False
        now = datetime.now(tz=UTC)
        row = {
            "id": uuid4(),
            "project_id": kwargs["project_id"],
            "company_id": kwargs["company_id"],
            "deliverable_name": kwargs.get("deliverable_name"),
            "objective": kwargs["objective"],
            "requirements": list(kwargs["requirements"]),
            "status": "PENDING",
            "cycle_number": 1,
            "max_cycles": kwargs["max_cycles"],
            "max_cost_usd": kwargs["max_cost_usd"],
            "cost_usd": 0.0,
            "implementation_worker_id": None,
            "review_worker_id": None,
            "current_implementation_run_id": None,
            "current_review_run_id": None,
            "last_accepted_run_id": None,
            "last_review_run_id": None,
            "seed_from_run_id": kwargs.get("seed_from_run_id"),
            "artifact_revision": {},
            "qa_review": {},
            "findings": [],
            "verification": {},
            "correction_history": [],
            "escalation_reason": None,
            "created_by": kwargs.get("created_by"),
            "idempotency_key": kwargs["idempotency_key"],
            "started_at": None,
            "completed_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.cycles[str(row["id"])] = row
        return dict(row), True

    async def get_delivery_cycle(self, cycle_id: UUID) -> dict[str, Any] | None:
        row = self.cycles.get(str(cycle_id))
        return dict(row) if row else None

    async def list_delivery_cycles(self, **kwargs: Any) -> list[dict[str, Any]]:
        rows = list(self.cycles.values())
        if kwargs.get("project_id") is not None:
            rows = [r for r in rows if r["project_id"] == kwargs["project_id"]]
        if kwargs.get("status"):
            rows = [r for r in rows if r["status"] == kwargs["status"]]
        return [dict(row) for row in rows[: kwargs.get("limit", 100)]]

    async def list_active_delivery_cycles(self, **kwargs: Any) -> list[dict[str, Any]]:
        return [
            dict(row)
            for row in self.cycles.values()
            if row["status"] in dc.ACTIVE_CYCLE_STATUSES
        ][: kwargs.get("limit", 100)]

    async def update_delivery_cycle(
        self,
        cycle_id: UUID,
        *,
        expected_status: str | None = None,
        **fields: Any,
    ) -> dict[str, Any] | None:
        row = self.cycles.get(str(cycle_id))
        if row is None:
            return None
        if expected_status is not None and row["status"] != expected_status:
            return None
        for key, value in fields.items():
            row[key] = value
        row["updated_at"] = datetime.now(tz=UTC)
        return dict(row)

    async def create_task_log(self, **kwargs: Any) -> None:
        self.task_logs.append(kwargs)


class FakeDispatcher:
    def __init__(self, storage: FakeStorage) -> None:
        self.storage = storage
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(
            {
                **kwargs,
                "runtime_extensions": dict(kwargs.get("runtime_extensions") or {}),
                "task_input": dict(kwargs.get("task_input") or {}),
            }
        )
        run_id = uuid4()
        seed_raw = self.calls[-1]["runtime_extensions"].get("workspace_seed_from_run_id")
        if seed_raw:
            await dc.seed_workspace_from_run(
                self.storage,
                workspace_root=self.storage.workspace_root,
                project_id=kwargs["project_id"],
                source_run_id=UUID(str(seed_raw)),
                new_run_id=run_id,
            )
        self.storage.runs[str(run_id)] = {
            "id": run_id,
            "project_id": kwargs["project_id"],
            "worker_id": kwargs["worker_id"],
            "state": "QUEUED",
            "task_type": kwargs["task_type"],
            "result_json": None,
            "error_json": None,
            "request_json": {
                "extensions": self.calls[-1]["runtime_extensions"],
            },
        }
        return {"run_id": str(run_id), "state": "QUEUED"}


def _write_files(root: Path, files: dict[str, str]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for relative, content in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def _complete_implementation(
    storage: FakeStorage,
    run_id: str,
    files: dict[str, str],
    *,
    state: str = "SUCCEEDED",
    verification: str = "PASSED",
    error: dict[str, Any] | None = None,
    cost: float = 0.25,
) -> None:
    run_root = storage.workspace_root / run_id
    _write_files(run_root, files)
    manifest = [
        {"path": path, "sha256": _sha(content), "size_bytes": len(content.encode())}
        for path, content in sorted(files.items())
    ]
    run = storage.runs.get(run_id)
    if run is None:
        run = {
            "id": UUID(run_id),
            "project_id": storage.project_id,
            "worker_id": storage.workers[0]["id"],
            "state": "QUEUED",
            "task_type": "qa.code_implement",
            "result_json": None,
            "error_json": None,
            "request_json": {},
        }
        storage.runs[run_id] = run
    run["state"] = state
    run["result_json"] = {
        "success": state == "SUCCEEDED" and verification == "PASSED",
        "usage": {"cost_usd": cost},
        "artifacts": [
            {"uri": item["path"], "sha256": item["sha256"], "size_bytes": item["size_bytes"]}
            for item in manifest
        ],
        "completion_criteria": {
            "software_verification": {
                "status": verification,
                "tests": {
                    "status": "PASSED" if verification == "PASSED" else "FAILED",
                    "passed": 2 if verification == "PASSED" else 0,
                    "failed": 0,
                    "collected": 2,
                    "evidence_sha256": "c" * 64,
                },
            }
        },
    }
    run["error_json"] = error


def _complete_qa(
    storage: FakeStorage,
    review_run_id: str,
    implementation_run_id: str,
    *,
    verdict: str,
    test_status: str = "PASSED",
    findings: list[dict[str, Any]] | None = None,
    report_override: dict[str, Any] | None = None,
    extra_files: dict[str, str] | None = None,
    cost: float = 0.2,
) -> None:
    review_root = storage.workspace_root / review_run_id
    manifest = dc.snapshot_run_workspace(storage.workspace_root, UUID(implementation_run_id))
    report = report_override or {
        "schema_version": dc.QA_REVIEW_SCHEMA_VERSION,
        "verdict": verdict,
        "reviewed_run_id": implementation_run_id,
        "artifact_manifest": [
            {"path": item["path"], "sha256": item["sha256"]} for item in manifest
        ],
        "requirements": [{"id": "R1", "status": "passed" if verdict == "PASS" else "failed"}],
        "tests": {"executed": True, "passed": 2, "failed": 0, "collected": 2},
        "findings": findings or [],
    }
    _write_files(review_root, {"qa_review.json": json.dumps(report)})
    if extra_files:
        _write_files(review_root, extra_files)
    run = storage.runs[review_run_id]
    run["state"] = "SUCCEEDED"
    run["result_json"] = {
        "success": True,
        "usage": {"cost_usd": cost},
        "completion_criteria": {
            "software_verification": {
                "status": "PASSED",
                "tests": {
                    "status": test_status,
                    "passed": 2 if test_status == "PASSED" else 1,
                    "failed": 0 if test_status == "PASSED" else 1,
                    "collected": 2,
                    "evidence_sha256": "d" * 64,
                },
            },
            "completion_stages": {
                "technical_verification": "PASSED",
                "independent_review": "COMPLETED",
                "final_acceptance": "PENDING_ORCHESTRATOR_DECISION",
            },
        },
    }
    run["error_json"] = None


async def _new_cycle(
    storage: FakeStorage,
    *,
    max_cycles: int = 3,
    max_cost_usd: float | None = None,
) -> dict[str, Any]:
    cycle, created = await storage.create_delivery_cycle(
        project_id=storage.project_id,
        company_id=storage.company_id,
        objective="Build a small persistent task tracker with tests and documentation.",
        requirements=["CRUD API", "automated tests", "README"],
        max_cycles=max_cycles,
        max_cost_usd=max_cost_usd,
        idempotency_key=f"cycle-{uuid4()}",
        created_by="operator",
        deliverable_name="Task Tracker",
    )
    assert created is True
    return cycle


@pytest.mark.asyncio
async def test_delivery_cycle_accepts_only_after_independent_qa_on_exact_revision(
    tmp_path: Path,
) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    dispatcher = FakeDispatcher(storage)
    cycle = await _new_cycle(storage)
    cycle_id = UUID(str(cycle["id"]))

    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "IMPLEMENTING"
    assert cycle["cycle_number"] == 1
    assert len(dispatcher.calls) == 1
    first_call = dispatcher.calls[0]
    assert first_call["task_type"] == "qa.code_implement"
    assert first_call["worker_id"] == storage.workers[0]["id"]
    assert "persistent task tracker" in first_call["task_input"]["prompt"]
    impl_run_id = str(cycle["current_implementation_run_id"])

    files = {
        "app.py": "def add(a, b):\n    return a + b\n",
        "tests/test_app.py": "from app import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        "README.md": "# Tracker\nRun pytest.\n",
    }
    _complete_implementation(storage, impl_run_id, files)

    # Still IMPLEMENTING before tick sees the terminal implementation run? Tick
    # itself observes it, snapshots the revision and dispatches QA.
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "REVIEWING"
    assert len(dispatcher.calls) == 2
    qa_call = dispatcher.calls[1]
    assert qa_call["task_type"] == "qa.test_execute"
    assert qa_call["worker_id"] == storage.workers[1]["id"]
    assert qa_call["runtime_extensions"]["workspace_seed_from_run_id"] == impl_run_id
    assert qa_call["runtime_extensions"]["source"] == "delivery_cycle"
    expected_manifest = [
        {"path": path, "sha256": _sha(content), "size_bytes": len(content.encode())}
        for path, content in sorted(files.items())
    ]
    assert cycle["artifact_revision"]["manifest"] == expected_manifest
    assert cycle["artifact_revision"]["manifest_sha256"] == dc.manifest_sha256(expected_manifest)
    review_run_id = str(cycle["current_review_run_id"])
    assert (storage.workspace_root / review_run_id / "app.py").read_text() == files["app.py"]
    assert (storage.workspace_root / review_run_id / "README.md").read_text() == files["README.md"]

    _complete_qa(
        storage,
        review_run_id,
        impl_run_id,
        verdict="PASS",
        extra_files={"tests/test_qa_independent.py": "def test_qa():\n    assert True\n"},
    )
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "ACCEPTED"
    assert str(cycle["last_accepted_run_id"]) == impl_run_id
    assert str(cycle["last_review_run_id"]) == review_run_id
    assert cycle["qa_review"]["verdict"] == "PASS"
    assert cycle["qa_review"]["artifact_manifest"] == expected_manifest
    assert cycle["verification"]["independent_review"] == "PASSED"
    assert cycle["verification"]["final_acceptance"] == "ACCEPTED"
    assert cycle["cost_usd"] == pytest.approx(0.45)
    assert cycle["completed_at"] is not None
    events = [entry["event"] for entry in cycle["correction_history"]]
    assert "delivery_accepted" in events
    assert len(dispatcher.calls) == 2


@pytest.mark.asyncio
async def test_qa_fail_triggers_seeded_correction_cycle_then_acceptance(tmp_path: Path) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    dispatcher = FakeDispatcher(storage)
    cycle = await _new_cycle(storage)
    cycle_id = UUID(str(cycle["id"]))
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    impl1 = str(cycle["current_implementation_run_id"])
    _complete_implementation(
        storage,
        impl1,
        {"app.py": "def total(rows):\n    return sum(row['amount'] for row in rows)\n"},
    )
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    qa1 = str(cycle["current_review_run_id"])
    findings = [
        {
            "id": "F1",
            "severity": "high",
            "summary": "total() crashes on a missing amount field",
            "expected": "raise a validation error with a message",
            "observed": "KeyError",
            "remediation": "validate rows and raise ValueError",
        }
    ]
    _complete_qa(
        storage,
        qa1,
        impl1,
        verdict="FAIL",
        test_status="FAILED_OBSERVED",
        findings=findings,
    )
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "IMPLEMENTING"
    assert cycle["cycle_number"] == 2
    assert len(dispatcher.calls) == 3
    correction_call = dispatcher.calls[2]
    assert correction_call["runtime_extensions"]["workspace_seed_from_run_id"] == impl1
    assert "missing amount field" in correction_call["task_input"]["prompt"]
    assert correction_call["runtime_extensions"]["delivery_cycle"]["correction"] is True
    impl2 = str(cycle["current_implementation_run_id"])
    assert (storage.workspace_root / impl2 / "app.py").read_text() == (
        "def total(rows):\n    return sum(row['amount'] for row in rows)\n"
    )
    assert cycle["findings"] == findings

    corrected = "def total(rows):\n    out = 0\n    for row in rows:\n        if 'amount' not in row:\n            raise ValueError('amount required')\n        out += row['amount']\n    return out\n"
    _complete_implementation(storage, impl2, {"app.py": corrected}, cost=0.3)
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "REVIEWING"
    qa2 = str(cycle["current_review_run_id"])
    assert dispatcher.calls[-1]["runtime_extensions"]["workspace_seed_from_run_id"] == impl2
    _complete_qa(storage, qa2, impl2, verdict="PASS")
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "ACCEPTED"
    assert str(cycle["last_accepted_run_id"]) == impl2
    assert cycle["cycle_number"] == 2
    events = [entry["event"] for entry in cycle["correction_history"]]
    assert "correction_dispatched_from_qa" in events
    assert "delivery_accepted" in events


@pytest.mark.asyncio
async def test_qa_fail_at_max_cycles_escalates_without_dispatch(tmp_path: Path) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    dispatcher = FakeDispatcher(storage)
    cycle = await _new_cycle(storage, max_cycles=1)
    cycle_id = UUID(str(cycle["id"]))
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    impl1 = str(cycle["current_implementation_run_id"])
    _complete_implementation(storage, impl1, {"app.py": "def f():\n    return 1\n"})
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    _complete_qa(
        storage,
        str(cycle["current_review_run_id"]),
        impl1,
        verdict="FAIL",
        test_status="FAILED_OBSERVED",
        findings=[{"id": "F1", "severity": "high", "summary": "wrong result"}],
    )
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "ESCALATED"
    assert cycle["escalation_reason"] == "max_cycles_exhausted_with_open_qa_findings"
    assert len(dispatcher.calls) == 2
    assert cycle["qa_review"]["verdict"] == "FAIL"
    assert cycle["findings"][0]["summary"] == "wrong result"


@pytest.mark.asyncio
async def test_sandbox_unavailable_escalates_honestly_without_retry(tmp_path: Path) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    dispatcher = FakeDispatcher(storage)
    cycle = await _new_cycle(storage, max_cycles=3)
    cycle_id = UUID(str(cycle["id"]))
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    impl1 = str(cycle["current_implementation_run_id"])
    _complete_implementation(
        storage,
        impl1,
        {"app.py": "def f():\n    return 1\n"},
        state="FAILED",
        verification="BLOCKED",
        error={
            "code": "VERIFICATION_BLOCKED",
            "message": "sandbox unavailable",
            "details": {
                "verification_blocker": "SANDBOX_UNAVAILABLE",
                "blockers": [
                    {
                        "code": "SANDBOX_UNAVAILABLE",
                        "message": "gVisor runtime unavailable",
                    }
                ],
            },
        },
    )
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "ESCALATED"
    assert cycle["escalation_reason"].startswith("sandbox_unavailable")
    assert cycle["verification"] == {}
    assert len(dispatcher.calls) == 1


@pytest.mark.asyncio
async def test_invalid_or_inconsistent_qa_report_never_accepts(tmp_path: Path) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    dispatcher = FakeDispatcher(storage)
    cycle = await _new_cycle(storage, max_cycles=3)
    cycle_id = UUID(str(cycle["id"]))
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    impl1 = str(cycle["current_implementation_run_id"])
    _complete_implementation(storage, impl1, {"app.py": "def f():\n    return 1\n"})
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    qa1 = str(cycle["current_review_run_id"])
    manifest = dc.snapshot_run_workspace(storage.workspace_root, UUID(impl1))
    mismatched = {
        "schema_version": dc.QA_REVIEW_SCHEMA_VERSION,
        "verdict": "PASS",
        "reviewed_run_id": impl1,
        "artifact_manifest": [
            {"path": manifest[0]["path"], "sha256": "0" * 64},
        ],
        "findings": [],
    }
    _complete_qa(storage, qa1, impl1, verdict="PASS", report_override=mismatched)
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "ESCALATED"
    assert cycle["escalation_reason"].startswith("QA_REVIEW_REVISION_MISMATCH")
    assert len(dispatcher.calls) == 2


@pytest.mark.asyncio
async def test_pass_verdict_with_failed_observed_tests_is_rejected(tmp_path: Path) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    dispatcher = FakeDispatcher(storage)
    cycle = await _new_cycle(storage)
    cycle_id = UUID(str(cycle["id"]))
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    impl1 = str(cycle["current_implementation_run_id"])
    _complete_implementation(storage, impl1, {"app.py": "def f():\n    return 1\n"})
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    qa1 = str(cycle["current_review_run_id"])
    _complete_qa(storage, qa1, impl1, verdict="PASS", test_status="FAILED_OBSERVED")
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "ESCALATED"
    assert cycle["escalation_reason"].startswith("qa_report_inconsistent")
    assert cycle["last_accepted_run_id"] is None


@pytest.mark.asyncio
async def test_workspace_seed_rejects_symlinks_cross_project_and_unverified_source(
    tmp_path: Path,
) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    source_id = uuid4()
    _complete_implementation(storage, str(source_id), {"app.py": "print('ok')\n"})
    new_id = uuid4()
    manifest = await dc.seed_workspace_from_run(
        storage,
        workspace_root=storage.workspace_root,
        project_id=storage.project_id,
        source_run_id=source_id,
        new_run_id=new_id,
    )
    assert manifest == [
        {"path": "app.py", "sha256": _sha("print('ok')\n"), "size_bytes": 12}
    ]
    assert (storage.workspace_root / str(new_id) / "app.py").read_text() == "print('ok')\n"

    with pytest.raises(dc.WorkspaceSeedError) as exc:
        await dc.seed_workspace_from_run(
            storage,
            workspace_root=storage.workspace_root,
            project_id=storage.project_id,
            source_run_id=source_id,
            new_run_id=new_id,
        )
    assert exc.value.code == "WORKSPACE_SEED_TARGET_EXISTS"

    with pytest.raises(dc.WorkspaceSeedError) as exc:
        await dc.seed_workspace_from_run(
            storage,
            workspace_root=storage.workspace_root,
            project_id=uuid4(),
            source_run_id=source_id,
            new_run_id=uuid4(),
        )
    assert exc.value.code == "WORKSPACE_SEED_PROJECT_MISMATCH"

    running_id = uuid4()
    storage.runs[str(running_id)] = {
        "id": running_id,
        "project_id": storage.project_id,
        "state": "RUNNING",
        "result_json": None,
    }
    _write_files(storage.workspace_root / str(running_id), {"app.py": "x = 1\n"})
    with pytest.raises(dc.WorkspaceSeedError) as exc:
        await dc.seed_workspace_from_run(
            storage,
            workspace_root=storage.workspace_root,
            project_id=storage.project_id,
            source_run_id=running_id,
            new_run_id=uuid4(),
        )
    assert exc.value.code == "WORKSPACE_SEED_SOURCE_NOT_SUCCEEDED"

    symlink_id = uuid4()
    _complete_implementation(storage, str(symlink_id), {"app.py": "safe\n"})
    (storage.workspace_root / str(symlink_id) / "link").symlink_to(
        storage.workspace_root / str(source_id) / "app.py"
    )
    with pytest.raises(dc.WorkspaceSeedError) as exc:
        await dc.seed_workspace_from_run(
            storage,
            workspace_root=storage.workspace_root,
            project_id=storage.project_id,
            source_run_id=symlink_id,
            new_run_id=uuid4(),
        )
    assert exc.value.code == "WORKSPACE_SYMLINK_DENIED"


@pytest.mark.asyncio
async def test_missing_tester_worker_blocks_cycle_creation_validation(tmp_path: Path) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    storage.workers = [worker for worker in storage.workers if worker["name"] != "tester"]
    project = await storage.get_project(storage.project_id)
    with pytest.raises(dc.DeliveryCycleError) as exc:
        await dc.validate_delivery_cycle_workers(storage, project=project)
    assert exc.value.code == "QA_REVIEW_WORKER_UNAVAILABLE"


@pytest.mark.asyncio
async def test_budget_exhaustion_before_qa_escalates(tmp_path: Path) -> None:
    storage = FakeStorage(workspace_root=tmp_path / "workspace")
    dispatcher = FakeDispatcher(storage)
    cycle = await _new_cycle(storage, max_cost_usd=0.2)
    cycle_id = UUID(str(cycle["id"]))
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    impl1 = str(cycle["current_implementation_run_id"])
    _complete_implementation(
        storage, impl1, {"app.py": "def f():\n    return 1\n"}, cost=0.25
    )
    cycle = await dc.tick_delivery_cycle(
        storage, cycle_id, dispatch_worker_run=dispatcher, workspace_root=storage.workspace_root
    )
    assert cycle["status"] == "ESCALATED"
    assert cycle["escalation_reason"] == "budget_exhausted_before_independent_qa"
    assert len(dispatcher.calls) == 1
    assert cycle["artifact_revision"]["artifact_count"] == 1
