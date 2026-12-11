"""Tests for the offline research-browser benchmark harness (PR-J skeleton)."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "check_research_browser_benchmark.py"
CORPUS = SCRIPT.parent / "tests" / "fixtures" / "research_browser" / "corpus.json"


def _module():
    spec = importlib.util.spec_from_file_location("check_research_browser_benchmark", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _payload(module) -> dict:
    return json.loads(module.default_corpus_path().read_text(encoding="utf-8"))


def _run_cli(args: list[str], env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items()
           if k != "AIAT_RESEARCH_BROWSER_BENCHMARK_EGRESS_OPT_IN"}
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, env=env, timeout=60,
    )


def test_fixture_mode_is_green_offline_and_deterministic() -> None:
    module = _module()
    payload = _payload(module)
    first = module.run_benchmark(payload, CORPUS.parent, environ={})
    second = module.run_benchmark(payload, CORPUS.parent, environ={})

    assert first["status"] == "PASS" and second["status"] == "PASS"
    assert first["schema_version"] == "aiat.research-browser-benchmark-scorecard.v1"
    assert first["mode"] == "fixture"
    assert first["external_network_access_performed"] is False
    strip = lambda s: [{k: v for k, v in c.items() if k != "duration_ms"} for c in s["adapters"][0]["cases"]]  # noqa: E731
    assert strip(first) == strip(second)


def test_guard_expectations_cover_blocked_hosts() -> None:
    module = _module()
    scorecard = module.run_benchmark(_payload(module), CORPUS.parent, environ={})
    playwright = next(a for a in scorecard["adapters"] if a["name"] == "playwright")
    by_id = {c["id"]: c for c in playwright["cases"]}

    assert playwright["summary"]["passed"] == len(by_id)
    assert playwright["summary"]["policy_violations"] == 0
    for case_id in ("blocked-localhost", "blocked-internal-suffix", "blocked-private-ip",
                    "blocked-metadata-ip", "blocked-embedded-credentials", "blocked-non-http-scheme"):
        assert by_id[case_id]["result"] == "passed", by_id[case_id]
        assert by_id[case_id]["observed_guard"] == "block"
    assert by_id["allowed-article"]["result"] == "passed"


def test_scorecard_rows_are_comparable_across_adapters() -> None:
    module = _module()
    scorecard = module.run_benchmark(_payload(module), CORPUS.parent, environ={})
    assert [a["name"] for a in scorecard["adapters"]] == ["playwright", "scrapling", "browser-use"]
    for adapter in scorecard["adapters"]:
        assert set(adapter) == {"name", "status", "manifest_sources", "dependency_present",
                                "runner", "runner_status", "skip_reason", "summary", "cases"}
        assert adapter["manifest_sources"]
    playwright = scorecard["adapters"][0]
    assert playwright["runner_status"] == "executed"
    for other in scorecard["adapters"][1:]:
        # Not wired in this skeleton: honestly skipped, never scored as passed.
        assert other["runner_status"] == "skipped"
        assert other["summary"]["attempted"] == 0
        assert other["summary"]["pass_rate"] is None
    assert "mas/apps/tool-service/tool_service/tools/web.py" in scorecard["manifest_locations_used"]
    assert "mas/apps/tool-service/tool_service/tools/browser.py" in scorecard["manifest_locations_used"]


def test_content_assertion_failure_is_reported_not_hidden() -> None:
    module = _module()
    payload = _payload(module)
    payload["cases"][0]["expected"]["contains"] = ["text that is not on the page"]
    scorecard = module.run_benchmark(payload, CORPUS.parent, environ={})

    assert scorecard["status"] == "FAILED"
    playwright = scorecard["adapters"][0]
    failed = [c for c in playwright["cases"] if c["result"] == "failed"]
    assert [c["id"] for c in failed] == ["allowed-article"]
    assert failed[0]["failures"]


def test_live_mode_is_blocked_without_egress_opt_in() -> None:
    module = _module()
    scorecard = module.run_benchmark(_payload(module), CORPUS.parent, mode="live", environ={})

    assert scorecard["status"] == "BLOCKED_LIVE_EGRESS_NOT_OPTED_IN"
    assert scorecard["live_egress_opted_in"] is False
    assert scorecard["external_network_access_performed"] is False
    assert all(a["skip_reason"] == "live_egress_not_opted_in" for a in scorecard["adapters"])

    proc = _run_cli(["--mode", "live"])
    assert proc.returncode == 2
    assert json.loads(proc.stdout)["status"] == "BLOCKED_LIVE_EGRESS_NOT_OPTED_IN"


def test_live_runner_guard_blocks_before_any_network(monkeypatch: pytest.MonkeyPatch) -> None:
    module = _module()

    def _boom(*args, **kwargs):  # pragma: no cover - must never be reached
        raise AssertionError("network attempted for a blocked URL")

    monkeypatch.setattr(module.urllib.request, "urlopen", _boom)
    outcome = module.urllib_live_runner(
        {"url": "http://169.254.169.254/latest/meta-data/"}, CORPUS.parent)
    assert outcome["guard"] == "block" and outcome["network"] is False


def test_cli_emits_scorecard_to_stdout_and_evidence_path(tmp_path: Path) -> None:
    evidence = tmp_path / "scorecard.json"
    proc = _run_cli(["--evidence", str(evidence)])

    assert proc.returncode == 0, proc.stdout + proc.stderr
    scorecard = json.loads(proc.stdout)
    assert scorecard["status"] == "PASS"
    assert json.loads(evidence.read_text(encoding="utf-8")) == scorecard
