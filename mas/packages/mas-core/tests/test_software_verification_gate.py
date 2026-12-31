"""Regression tests for software completion semantics and false-success prevention."""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import uuid4

import pytest

from mas_core.worker_contract import (
    ArtifactKind,
    WorkerArtifact,
    WorkerResult,
    WorkerRunController,
    WorkerRunRequest,
    WorkerUsage,
)


class _Adapter:
    def __init__(self, runtime_type: str = "opencode") -> None:
        self.runtime_type = runtime_type


class _Storage:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows

    async def list_worker_tool_effects_for_verification(self, run_id, *, limit=1000):
        return [dict(row) for row in self.rows]


def _sha(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def _artifact(path: str, content: str) -> WorkerArtifact:
    return WorkerArtifact(
        kind=ArtifactKind.FILE,
        name=path,
        uri=path,
        sha256=_sha(content),
        size_bytes=len(content.encode()),
    )


def _write_row(path: str, content: str, *, tool: str = "opencode.workspace_write") -> dict[str, Any]:
    return {
        "tool_name": tool,
        "state": "COMPLETED",
        "request_json": {"tool_name": tool, "arguments": {"path": path}},
        "response_json": {
            "success": True,
            "result": {
                "path": path,
                "bytes_written": len(content.encode()),
                "sha256": _sha(content),
            },
        },
    }


def _pytest_row(
    *,
    status: str = "PASSED",
    passed: int = 2,
    failed: int = 0,
    errors: int = 0,
    collected: int = 2,
    exit_code: int = 0,
    executor_verified: bool = True,
    evidence_sha: str | None = "a" * 64,
    blocker: str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    return {
        "tool_name": "opencode.workspace_pytest",
        "state": "COMPLETED",
        "request_json": {"tool_name": "opencode.workspace_pytest", "arguments": {"path": "test_app.py"}},
        "response_json": {
            "success": True,
            "result": {
                "path": "test_app.py",
                "exit_code": exit_code,
                "certification_status": status,
                "verification_blocker": blocker,
                "passed": passed,
                "failed": failed,
                "skipped": 0,
                "errors": errors,
                "collected": collected,
                "sandbox_profile": "sandboxed",
                "sandbox_runtime": "runsc",
                "network_mode": "egress-deny-all",
                "job_id": str(uuid4()),
                "evidence_sha256": evidence_sha,
                "executor_verified": executor_verified,
                "reason": reason,
            },
        },
    }


def _request(**overrides: Any) -> WorkerRunRequest:
    data: dict[str, Any] = {
        "idempotency_key": f"test-{uuid4()}",
        "worker_id": str(uuid4()),
        "task_type": "qa.code_implement",
        "project_id": uuid4(),
        "task_input": {"prompt": "build app"},
    }
    data.update(overrides)
    return WorkerRunRequest(**data)


def _result(artifacts: list[WorkerArtifact], **overrides: Any) -> WorkerResult:
    data: dict[str, Any] = {
        "run_id": uuid4(),
        "worker_id": str(uuid4()),
        "success": True,
        "output": "implemented",
        "artifacts": artifacts,
        "usage": WorkerUsage(prompt_tokens=1, completion_tokens=1, cost_usd=0.01),
    }
    data.update(overrides)
    return WorkerResult(**data)


async def _evaluate(request: WorkerRunRequest, result: WorkerResult, rows: list[dict[str, Any]], *, runtime_type: str = "opencode"):
    result = result.model_copy(update={"run_id": request.run_id, "worker_id": request.worker_id})
    controller = WorkerRunController(storage=_Storage(rows))
    return await controller._apply_software_verification_gate(
        request,
        result,
        _Adapter(runtime_type),
    )


@pytest.mark.anyio
async def test_valid_software_run_passes_gate_with_distinct_completion_stages() -> None:
    request = _request()
    content = "def app():\n    return 42\n"
    result = _result([_artifact("app.py", content)])
    evaluated = await _evaluate(
        request,
        result,
        [_write_row("app.py", content), _pytest_row()],
    )
    assert evaluated.success is True
    criteria = evaluated.completion_criteria
    verification = criteria["software_verification"]
    assert verification["status"] == "PASSED"
    assert verification["tests"]["passed"] == 2
    assert verification["tests"]["evidence_sha256"] == "a" * 64
    assert verification["checks"]["test_evidence_verified"] is True
    assert verification["artifact_revision"]["artifact_count"] == 1
    assert criteria["completion_stages"] == {
        "model_execution": "COMPLETED",
        "tool_execution": "COMPLETED",
        "artifact_generation": "COMPLETED",
        "technical_verification": "PASSED",
        "independent_review": "NOT_PERFORMED",
        "final_acceptance": "PENDING_INDEPENDENT_REVIEW",
    }


@pytest.mark.anyio
async def test_sandbox_unavailable_blocks_success_with_explicit_blocker() -> None:
    content = "def app():\n    return 1\n"
    request = _request()
    evaluated = await _evaluate(
        request,
        _result([_artifact("app.py", content)]),
        [
            _write_row("app.py", content),
            _pytest_row(
                status="SANDBOX_UNAVAILABLE",
                passed=0,
                collected=0,
                exit_code=None,
                executor_verified=False,
                evidence_sha=None,
                blocker="SANDBOX_UNAVAILABLE",
                reason="gvisor_runsc_runtime_not_available",
            ),
        ],
    )
    assert evaluated.success is False
    assert evaluated.error is not None
    assert evaluated.error.code == "VERIFICATION_BLOCKED"
    assert evaluated.error.category == "verification"
    assert evaluated.error.details["verification_blocker"] == "SANDBOX_UNAVAILABLE"
    assert evaluated.completion_criteria["completion_stages"]["technical_verification"] == "BLOCKED"
    assert evaluated.completion_criteria["completion_stages"]["final_acceptance"] == "NOT_ACCEPTED"


@pytest.mark.anyio
async def test_zero_collected_tests_never_pass() -> None:
    content = "def app():\n    return 1\n"
    request = _request()
    evaluated = await _evaluate(
        request,
        _result([_artifact("app.py", content)]),
        [
            _write_row("app.py", content),
            _pytest_row(status="NO_TESTS_COLLECTED", passed=0, collected=0, exit_code=5),
        ],
    )
    assert evaluated.success is False
    codes = [b["code"] for b in evaluated.error.details["blockers"]]
    assert "NO_TESTS_COLLECTED" in codes


@pytest.mark.anyio
async def test_failed_tests_block_implementation_delivery() -> None:
    content = "def app():\n    return 1\n"
    request = _request()
    evaluated = await _evaluate(
        request,
        _result([_artifact("app.py", content)]),
        [
            _write_row("app.py", content),
            _pytest_row(status="FAILED", passed=1, failed=1, collected=2, exit_code=1),
        ],
    )
    assert evaluated.success is False
    assert any(b["code"] == "TESTS_FAILED" for b in evaluated.error.details["blockers"])


@pytest.mark.anyio
async def test_missing_test_execution_and_unverified_evidence_block_success() -> None:
    content = "def app():\n    return 1\n"
    request = _request()
    evaluated = await _evaluate(
        request,
        _result([_artifact("app.py", content)]),
        [_write_row("app.py", content)],
    )
    assert evaluated.success is False
    assert any(b["code"] == "TESTS_NOT_EXECUTED" for b in evaluated.error.details["blockers"])

    evaluated_unverified = await _evaluate(
        request,
        _result([_artifact("app.py", content)]),
        [
            _write_row("app.py", content),
            _pytest_row(executor_verified=False, evidence_sha=None),
        ],
    )
    assert evaluated_unverified.success is False
    assert any(
        b["code"] == "EVIDENCE_UNVERIFIED"
        for b in evaluated_unverified.error.details["blockers"]
    )


@pytest.mark.anyio
async def test_stale_tests_after_later_write_block_success() -> None:
    content = "def app():\n    return 1\n"
    changed = "def app():\n    return 2\n"
    request = _request()
    evaluated = await _evaluate(
        request,
        _result([_artifact("app.py", changed)]),
        [
            _write_row("app.py", content),
            _pytest_row(),
            _write_row("app.py", changed),
        ],
    )
    assert evaluated.success is False
    assert any(b["code"] == "STALE_TEST_EVIDENCE" for b in evaluated.error.details["blockers"])


@pytest.mark.anyio
async def test_missing_artifact_and_provenance_mismatch_block_success() -> None:
    content = "def app():\n    return 1\n"
    request = _request()
    evaluated_missing = await _evaluate(request, _result([]), [_pytest_row()])
    assert evaluated_missing.success is False
    assert any(b["code"] == "ARTIFACTS_MISSING" for b in evaluated_missing.error.details["blockers"])

    evaluated_unbacked = await _evaluate(
        request,
        _result([_artifact("app.py", content)]),
        [_pytest_row()],
    )
    assert evaluated_unbacked.success is False
    assert any(
        b["code"] == "ARTIFACT_PROVENANCE_INVALID"
        for b in evaluated_unbacked.error.details["blockers"]
    )

    evaluated_mismatch = await _evaluate(
        request,
        _result([_artifact("app.py", content)]),
        [_write_row("app.py", "different"), _pytest_row()],
    )
    assert evaluated_mismatch.success is False
    assert any(
        b["code"] == "ARTIFACT_PROVENANCE_INVALID"
        for b in evaluated_mismatch.error.details["blockers"]
    )


@pytest.mark.anyio
async def test_non_software_research_task_is_not_subject_to_software_gate() -> None:
    request = _request(task_type="research.collect")
    result = _result([], output={"findings": ["public source"]})
    evaluated = await _evaluate(request, result, [], runtime_type="process")
    assert evaluated.success is True
    assert evaluated.completion_criteria == {}
    assert evaluated.error is None


@pytest.mark.anyio
async def test_qa_review_records_failed_tests_with_valid_report_without_mutating_input() -> None:
    impl = "def app():\n    return 1\n"
    review_report = '{"verdict":"FAIL","reviewed_run_id":"impl-run"}'
    request = _request(
        task_type="qa.test_execute",
        extensions={
            "verification_policy": {"role": "qa_review", "required_artifacts": ["qa_review.json"]},
            "input_snapshot": {"app.py": _sha(impl)},
        },
    )
    evaluated = await _evaluate(
        request,
        _result([_artifact("app.py", impl), _artifact("qa_review.json", review_report)]),
        [
            _pytest_row(status="FAILED", passed=1, failed=1, collected=2, exit_code=1),
            _write_row("qa_review.json", review_report),
        ],
    )
    assert evaluated.success is True
    criteria = evaluated.completion_criteria
    assert criteria["software_verification"]["status"] == "PASSED"
    assert criteria["software_verification"]["tests"]["status"] == "FAILED_OBSERVED"
    assert criteria["completion_stages"]["independent_review"] == "COMPLETED"
    assert criteria["completion_stages"]["final_acceptance"] == "PENDING_ORCHESTRATOR_DECISION"


@pytest.mark.anyio
async def test_qa_review_mutating_implementation_or_missing_report_blocks() -> None:
    impl = "def app():\n    return 1\n"
    mutated = "def app():\n    return 2\n"
    report = '{"verdict":"PASS"}'
    base_request = _request(
        task_type="qa.test_execute",
        extensions={
            "verification_policy": {"role": "qa_review", "required_artifacts": ["qa_review.json"]},
            "input_snapshot": {"app.py": _sha(impl)},
        },
    )
    evaluated = await _evaluate(
        base_request,
        _result([_artifact("app.py", mutated), _artifact("qa_review.json", report)]),
        [_write_row("app.py", mutated), _pytest_row(), _write_row("qa_review.json", report)],
    )
    assert evaluated.success is False
    codes = [b["code"] for b in evaluated.error.details["blockers"]]
    assert "INPUT_ARTIFACT_MUTATED" in codes

    evaluated_missing_report = await _evaluate(
        base_request,
        _result([_artifact("app.py", impl)]),
        [_pytest_row(), _write_row("app.py", impl)],
    )
    assert evaluated_missing_report.success is False
    codes = [b["code"] for b in evaluated_missing_report.error.details["blockers"]]
    assert "REQUIRED_ARTIFACT_MISSING" in codes
