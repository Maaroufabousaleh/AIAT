"""Tests for the dependency-free browser benchmark contract."""

from __future__ import annotations

import copy
import importlib
import importlib.util
import json
from pathlib import Path

import pytest


def _module():
    script = Path(__file__).resolve().parents[1] / "check_browser_runtime_benchmark.py"
    spec = importlib.util.spec_from_file_location("check_browser_runtime_benchmark", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record() -> dict:
    return json.loads(_module().corpus_path().read_text(encoding="utf-8"))


def test_fixed_corpus_is_ready_not_run_and_keeps_playwright_default() -> None:
    module = _module()
    report = module.validate_corpus(_record())

    assert report["status"] == "PASS"
    assert report["workflow_count"] == 30
    assert report["execution_status"] == "NOT_RUN"
    assert report["benchmark_runs"] == 0
    assert report["decision"] is None
    assert report["stagehand_dependency_added"] is False
    assert report["playwright_default_changed"] is False


def test_fixed_corpus_has_the_approved_workflow_distribution() -> None:
    module = _module()
    report = module.validate_corpus(_record())

    assert report["category_counts"] == {
        "form_fill_submit": 4,
        "login_session_continuation": 3,
        "navigation_and_tabs": 3,
        "structured_extraction": 4,
        "downloads_and_uploads": 3,
        "dynamic_selector_changes": 4,
        "iframe_and_shadow_dom": 3,
        "post_action_verification": 3,
        "changed_dom_fixtures": 3,
    }


def test_corpus_rejects_fallback_activation_or_external_effects() -> None:
    module = _module()
    record = _record()
    record["execution_policy"]["consequential_external_effects"] = "allowed"
    record["candidates"]["agent_assisted_fallback"]["status"] = "ACTIVE"

    report = module.validate_corpus(record)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert "execution_policy_mismatch:consequential_external_effects" in report["errors"]
    assert "agentic_fallback_activated" in report["errors"]


def test_corpus_rejects_duplicate_workflow_or_wrong_fallback_plan() -> None:
    module = _module()
    record = _record()
    record["workflows"][1]["id"] = record["workflows"][0]["id"]
    record["run_plan"]["fallback_only_on_deterministic_failure"] = False

    report = module.validate_corpus(record)

    assert report["status"] == "FAILED_CERTIFICATION_IMPLEMENTATION"
    assert "duplicate_workflow_id:form-01" in report["errors"]
    assert "fallback_policy_missing" in report["errors"]


def _passing_outcome(workflow: dict, _env: dict) -> dict:
    module = _module()
    return module._outcome(
        True,
        effects=1,
        post_action_verification=True,
        dynamic_recovery=workflow["category"] in {"dynamic_selector_changes", "changed_dom_fixtures"},
        fallback_triggered=workflow["id"] == "dynamic-04",
        evidence={"workflow": workflow["id"]},
    )


def test_executed_mode_mocked_emits_required_metrics_scorecard() -> None:
    module = _module()
    scorecard = module.run_execution(_record(), execute_one=_passing_outcome)

    assert scorecard["status"] == "PASS"
    assert scorecard["execution_status"] == "EXECUTED"
    assert scorecard["runs"] == 30
    assert list(scorecard["metrics"]) == list(module.REQUIRED_METRICS)
    assert scorecard["metrics"]["workflow_success"] == {"attempted": 30, "passed": 30, "rate": 1.0}
    assert scorecard["metrics"]["duplicate_effects"] == 0
    assert scorecard["metrics"]["cross_origin_violations"] == 0
    assert scorecard["metrics"]["credential_policy_violations"] == 0
    assert scorecard["metrics"]["model_calls"] == 0
    assert scorecard["metrics"]["cleanup"]["passed"] == 30
    assert scorecard["metrics"]["evidence_completeness"]["complete"] == 30
    assert scorecard["external_network_access_performed"] is False
    assert {row["id"] for row in scorecard["workflows"]} == {w["id"] for w in _record()["workflows"]}
    # Executed run must not change corpus gate semantics.
    assert module.validate_corpus(_record())["execution_status"] == "NOT_RUN"
    assert json.loads(module.corpus_path().read_text(encoding="utf-8"))["status"] == "READY_NOT_RUN"


def test_executed_mode_mocked_is_deterministic_modulo_timings() -> None:
    module = _module()

    def strip(scorecard: dict) -> dict:
        clone = copy.deepcopy(scorecard)
        for row in clone["workflows"]:
            row["durations_ms"] = []
        clone["metrics"]["median_latency_ms"] = None
        clone["metrics"]["p95_latency_ms"] = None
        return clone

    first = module.run_execution(_record(), execute_one=_passing_outcome, repetitions=2)
    second = module.run_execution(_record(), execute_one=_passing_outcome, repetitions=2)
    assert first["runs"] == 60
    assert strip(first) == strip(second)


def test_executed_mode_mocked_failure_and_incomplete_evidence_fail() -> None:
    module = _module()

    def broken(workflow: dict, _env: dict) -> dict:
        if workflow["id"] == "form-01":
            raw = module._outcome(False, ["success_state_mismatch"], evidence={})
            raw["evidence"] = {"diagnostic": "mismatch"}
            return raw
        return _passing_outcome(workflow, _env)

    scorecard = module.run_execution(_record(), execute_one=broken)
    assert scorecard["status"] == "FAILED"
    row = next(r for r in scorecard["workflows"] if r["id"] == "form-01")
    assert row["result"] == "failed"
    assert "success_state_mismatch" in row["failures"]
    assert "evidence_incomplete" in row["failures"]
    assert scorecard["metrics"]["workflow_success"]["passed"] == 29


def test_executed_mode_reports_missing_browser_as_blocker() -> None:
    module = _module()

    class MissingBrowser:
        def __enter__(self):
            raise RuntimeError("no chromium binary")

        def __exit__(self, *exc):
            return False

    scorecard = module.run_execution(_record(), browser_opener=MissingBrowser())
    assert scorecard["status"] == "BLOCKED_BROWSER_MISSING"
    assert scorecard["execution_status"] == "BLOCKED_BROWSER_MISSING"
    assert "playwright_browser_unavailable" in scorecard["blocker"]
    assert scorecard["runs"] == 0


def test_every_corpus_workflow_has_a_handler_and_fixture_pages_exist() -> None:
    module = _module()
    corpus_ids = {w["id"] for w in _record()["workflows"]}
    assert set(module.PLAYWRIGHT_HANDLERS) == corpus_ids
    pages = module.pages_path()
    assert pages.is_dir()
    html_pages = list(pages.glob("*.html"))
    assert len(html_pages) >= 20
    assert (pages / module.UPLOAD_FIXTURE_NAME).is_file()


@pytest.mark.parametrize("workflow_id", ["form-01", "extract-01", "dynamic-02"])
def test_real_browser_smoke_executes_fixture_workflows(workflow_id: str) -> None:
    pytest.importorskip("playwright")
    importlib.import_module("playwright.sync_api")
    module = _module()
    workflow = next(w for w in _record()["workflows"] if w["id"] == workflow_id)
    session = module._BrowserSession()
    server = module._start_fixture_server(module.pages_path())
    other = module._start_fixture_server(module.pages_path())
    try:
        try:
            browser = session.__enter__()
        except Exception as exc:  # noqa: BLE001 - browser binary absent in this environment
            pytest.skip(f"playwright browser unavailable: {exc}")
        env = {
            "base": f"http://127.0.0.1:{server.server_address[1]}",
            "other": f"http://127.0.0.1:{other.server_address[1]}",
            "pages": module.pages_path(),
        }
        try:
            raw = module._execute_playwright(browser, workflow, env)
        finally:
            session.__exit__(None, None, None)
    finally:
        server.shutdown()
        server.server_close()
        other.shutdown()
        other.server_close()
    assert raw["passed"] is True, raw["failures"]
    assert env.get("_cleanup_ok") is True
    assert module._evidence_complete(raw["evidence"])
