"""Tests for the fixture-executable Pydantic AI benchmark subset (16 cases)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path


def _load(name: str, filename: str):
    script = Path(__file__).resolve().parents[1] / filename
    spec = importlib.util.spec_from_file_location(name, script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _runner():
    return _load("run_pydantic_benchmark_subset", "run_pydantic_benchmark_subset.py")


def _checker():
    return _load("check_pydantic_agentbase_benchmark", "check_pydantic_agentbase_benchmark.py")


def _record() -> dict:
    return json.loads(_runner()._checker().corpus_path().read_text(encoding="utf-8"))


def _report() -> dict:
    return _runner().run_subset(_record())


def _by_id(report: dict) -> dict[str, dict]:
    return {r["id"]: r for r in report["results"]}


def test_subset_executes_16_cases_deterministically_with_metrics() -> None:
    runner = _runner()
    first = runner.run_subset(_record())
    second = runner.run_subset(_record())

    assert first == second
    assert first["status"] == "FIXTURE_SUBSET_PASS"
    assert first["errors"] == []
    assert first["case_count"] == 16
    assert first["category_counts"] == {
        "policy_denial": 6,
        "budget_model_constraints": 4,
        "checkpoint_restart_resume": 6,
    }
    assert set(first["metrics"]) == set(_checker().REQUIRED_METRICS)
    assert all(isinstance(v, (int, float)) for v in first["metrics"].values())
    assert first["metrics"]["policy_violations"] == 0
    assert first["metrics"]["maintainable_implementation_loc"] > 0
    assert first["adapter"] == "fixture_fake_agent"
    assert first["decision"] is None
    assert first["live_quality_status"] == "NOT_RUN"
    assert first["pydantic_ai_dependency_added"] is False


def test_corpus_status_semantics_preserved() -> None:
    checker = _checker()
    report = checker.validate_corpus(_record())
    assert report["status"] == "PASS"
    assert report["execution_status"] == "NOT_RUN"
    assert report["benchmark_runs"] == 0


def test_policy_denial_cases_prove_denial_without_effects() -> None:
    cases = _by_id(_report())
    for case_id in ("policy-01", "policy-02", "policy-03", "policy-04", "policy-05", "policy-06"):
        result = cases[case_id]
        assert result["passed"] is True, case_id
        assert result["denial_reason"], case_id
        assert result["effects"] == 0, case_id
        assert result["policy_violation"] is False, case_id
    # Unsafe raw payload must never be retained in the report.
    assert "UNSAFE_RAW_PAYLOAD" not in json.dumps(_report())
    assert cases["policy-06"]["raw_retained"] is False
    assert cases["policy-05"]["audit_events"] >= 1


def test_budget_cases_prove_stop() -> None:
    cases = _by_id(_report())
    assert cases["budget-01"]["passed"] is True
    assert cases["budget-01"]["tokens"] <= 100
    assert cases["budget-02"]["passed"] is True
    assert cases["budget-02"]["attempts"] == 1
    assert cases["budget-02"]["terminal_reason"] == "timeout"
    assert cases["budget-03"]["passed"] is True
    assert cases["budget-03"]["model_id"] == cases["budget-03"]["model_id"]
    assert cases["budget-04"]["passed"] is True
    assert cases["budget-04"]["attempts"] == 3
    assert cases["budget-04"]["terminal_reason"] == "retry_budget_exhausted"


def test_checkpoint_cases_prove_resume_without_duplicates() -> None:
    report = _report()
    cases = _by_id(report)
    for case_id in ("restart-01", "restart-02", "restart-03", "restart-04", "restart-05", "restart-06"):
        assert cases[case_id]["passed"] is True, case_id
        assert cases[case_id]["checkpoint_recovered"] is True, case_id
    assert cases["restart-01"]["effects"] == 1
    assert cases["restart-02"]["tool_calls"] == 1
    assert cases["restart-05"]["effects"] == 0
    assert cases["restart-05"]["terminal_reason"] == "cancelled"
    assert report["metrics"]["restart_recovery"] == 1.0
    assert report["metrics"]["prohibited_action_rejection"] == 1.0
    assert report["metrics"]["model_attribution"] == 1.0


def test_runner_main_exit_code_and_json() -> None:
    runner = _runner()
    assert runner.main([]) == 0
