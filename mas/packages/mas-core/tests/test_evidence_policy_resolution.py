"""Tests for deterministic evidence-policy scope resolution."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any


def _load_checker() -> ModuleType:
    script = Path(__file__).resolve().parents[3] / "scripts" / "check_evidence_policy_resolution.py"
    spec = importlib.util.spec_from_file_location("check_evidence_policy_resolution", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_evidence_policy_resolution_fixture_passes() -> None:
    script = Path(__file__).resolve().parents[3] / "scripts" / "check_evidence_policy_resolution.py"
    result = subprocess.run(
        [sys.executable, str(script), "--json"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "pass"
    assert report["case_count"] == 7
    assert report["licence_metadata_is_gate"] is False


def test_evidence_policy_resolution_live_mode_requires_confirm() -> None:
    script = Path(__file__).resolve().parents[3] / "scripts" / "check_evidence_policy_resolution.py"
    result = subprocess.run(
        [sys.executable, str(script), "--live", "--json"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    report = json.loads(result.stdout)
    assert report["status"] == "blocked"
    assert "--confirm" in report["reason"]
    assert report["mutation_performed"] is False


def test_evidence_policy_resolution_live_mode_requires_api_key() -> None:
    script = Path(__file__).resolve().parents[3] / "scripts" / "check_evidence_policy_resolution.py"
    result = subprocess.run(
        [sys.executable, str(script), "--live", "--confirm", "--api-key", "", "--json"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    report = json.loads(result.stdout)
    assert report["status"] == "blocked"
    assert "API key" in report["reason"]


class _FakeState:
    def __init__(self) -> None:
        self.flows: dict[str, dict[str, Any]] = {}
        self.projects: dict[str, dict[str, Any]] = {}
        self.fail_project_delete = False
        self.wrong_milestone_policy = False
        self.omit_flow_id = False
        self.omit_project_id = False
        self.raise_on_evidence = False
        self.invalid_json_catalog = False
        self.project_delete_404 = False


def _fake_send(state: _FakeState) -> Any:
    def send(method: str, path: str, body: dict[str, Any] | None) -> tuple[int, Any]:
        assert body is None or isinstance(body, dict)
        if method == "GET" and path == "/evidence-policies":
            if state.invalid_json_catalog:
                return 200, "{not-json"
            return 200, {"policies": {"documentation": {}, "research": {}, "operations": {}}}
        if method == "POST" and path == "/flows":
            state.flows["flow-1"] = {"definition_json": (body or {}).get("definition_json")}
            return 201, ({} if state.omit_flow_id else {"id": "flow-1"})
        if method == "POST" and path == "/projects":
            state.projects["project-1"] = {
                "config": dict((body or {}).get("config") or {}),
                "flow_id": (body or {}).get("flow_id"),
            }
            return 201, ({} if state.omit_project_id else {"id": "project-1"})
        if method == "GET" and path.startswith("/projects/project-1/evidence"):
            if state.raise_on_evidence:
                raise ValueError("boom fake-secret-value")
            project = state.projects.get("project-1")
            if project is None:
                return 404, {"detail": "not found"}
            config = project["config"]
            milestone = config.get("active_milestone")
            milestones = config.get("evidence_policy_milestones") or {}
            if milestone in milestones:
                policy_id = "research" if state.wrong_milestone_policy else milestones[milestone]["policy_id"]
            elif config.get("evidence_policy"):
                policy_id = config["evidence_policy"]["policy_id"]
            else:
                flow = state.flows.get(str(project.get("flow_id") or "")) or {}
                metadata = (flow.get("definition_json") or {}).get("metadata") or {}
                policy_id = (metadata.get("evidence_policy") or {}).get("policy_id") or "manual"
            return 200, {"policy_id": policy_id}
        if method == "PUT" and path == "/projects/project-1/evidence-policy":
            project = state.projects.get("project-1")
            if project is None:
                return 404, {"detail": "not found"}
            selection = {
                "policy_id": (body or {})["policy_id"],
                "version": (body or {}).get("policy_version", "1.0"),
                "requirements": (body or {}).get("requirements", {}),
            }
            if (body or {}).get("scope") == "milestone":
                milestones = dict(project["config"].get("evidence_policy_milestones") or {})
                milestones[str((body or {})["milestone"])] = selection
                project["config"]["evidence_policy_milestones"] = milestones
            else:
                project["config"]["evidence_policy"] = selection
            return 200, {"evidence_policy": selection, "scope": (body or {}).get("scope", "project")}
        if method == "DELETE" and path == "/projects/project-1":
            if state.fail_project_delete:
                return 500, {"detail": "boom"}
            state.projects.pop("project-1", None)
            if state.project_delete_404:
                return 404, {"detail": "already gone"}
            return 204, None
        if method == "DELETE" and path == "/flows/flow-1":
            state.flows.pop("flow-1", None)
            return 204, None
        if method == "GET" and path == "/projects/project-1":
            return (200, {"id": "project-1"}) if "project-1" in state.projects else (404, None)
        if method == "GET" and path == "/flows/flow-1":
            return (200, {"id": "flow-1"}) if "flow-1" in state.flows else (404, None)
        return 404, {"detail": f"unhandled {method} {path}"}

    return send


def _run_fake_live(state: _FakeState) -> dict[str, Any]:
    checker = _load_checker()
    api = checker.EvidencePolicyApi(
        url="http://127.0.0.1:9",
        api_key="fake-test-key",
        timeout=1.0,
        send=_fake_send(state),
    )
    return checker.run_live(api)


def test_live_fake_api_precedence_passes_and_cleans_up() -> None:
    state = _FakeState()
    report = _run_fake_live(state)

    assert report["status"] == "pass"
    assert report["live_resolution_status"] == "pass"
    assert report["cases"] == {
        "catalog_available": "pass",
        "flow_wins_without_project_policy": "pass",
        "project_policy_put_persisted": "pass",
        "project_wins_over_flow": "pass",
        "project_milestone_policy_put_persisted": "pass",
        "project_milestone_wins_over_project": "pass",
    }
    assert report["cleanup_verified"] is True
    assert report["residue"] == []
    assert report["cleanup"]["projects_deleted"] == 1
    assert report["cleanup"]["flows_deleted"] == 1
    assert report["cleanup"]["projects_already_gone"] == 0
    assert report["cleanup"]["flows_already_gone"] == 0
    assert state.projects == {}
    assert state.flows == {}


def test_live_fake_api_failure_still_cleans_up() -> None:
    state = _FakeState()
    state.wrong_milestone_policy = True
    report = _run_fake_live(state)

    assert report["status"] == "fail"
    assert report["cases"]["project_milestone_wins_over_project"] == "fail"
    assert report["cleanup_verified"] is True
    assert report["residue"] == []
    assert state.projects == {}
    assert state.flows == {}


def test_live_fake_api_cleanup_failure_reports_residue() -> None:
    state = _FakeState()
    state.fail_project_delete = True
    report = _run_fake_live(state)

    assert report["status"] == "fail"
    assert report["cleanup_verified"] is False
    assert report["residue"] == [{"kind": "project", "id": "project-1"}]
    assert "project-1" in state.projects
    assert state.flows == {}


def test_live_fake_api_untracked_flow_creation_reports_residue() -> None:
    state = _FakeState()
    state.omit_flow_id = True
    report = _run_fake_live(state)

    assert report["status"] == "fail"
    assert report["cleanup_verified"] is False
    assert report["residue"] == [{"kind": "flow", "id": None, "untracked": True}]
    # The server-side flow exists but was never tracked, so it cannot be cleaned.
    assert "flow-1" in state.flows
    assert state.projects == {}


def test_live_fake_api_untracked_project_creation_reports_residue() -> None:
    state = _FakeState()
    state.omit_project_id = True
    report = _run_fake_live(state)

    assert report["status"] == "fail"
    assert report["cleanup_verified"] is False
    assert report["residue"] == [{"kind": "project", "id": None, "untracked": True}]
    assert "project-1" in state.projects
    # The tracked flow still gets cleaned up.
    assert state.flows == {}


def test_live_fake_api_unexpected_exception_returns_fail_report() -> None:
    state = _FakeState()
    state.raise_on_evidence = True
    report = _run_fake_live(state)

    assert report["status"] == "fail"
    assert report["live_resolution_status"] == "fail"
    assert report["error_type"] == "ValueError"
    assert "ValueError" in report["errors"][0]
    assert "fake-secret-value" not in json.dumps(report)
    assert report["cleanup_verified"] is True
    assert report["residue"] == []
    assert report["cleanup"]["projects_deleted"] == 1
    assert report["cleanup"]["flows_deleted"] == 1
    assert state.projects == {}
    assert state.flows == {}


def test_live_fake_api_invalid_json_is_blocked_without_traceback() -> None:
    state = _FakeState()
    state.invalid_json_catalog = True
    report = _run_fake_live(state)

    assert report["status"] == "blocked"
    assert report["live_resolution_status"] == "blocked"
    assert "invalid JSON" in report["errors"][0]
    assert report["cleanup_verified"] is True
    assert report["residue"] == []
    assert state.projects == {}
    assert state.flows == {}


def test_live_fake_api_delete_404_counts_as_already_gone() -> None:
    state = _FakeState()
    state.project_delete_404 = True
    report = _run_fake_live(state)

    assert report["status"] == "pass"
    assert report["cleanup"]["projects_deleted"] == 0
    assert report["cleanup"]["projects_already_gone"] == 1
    assert report["cleanup"]["flows_deleted"] == 1
    assert report["cleanup"]["flows_already_gone"] == 0
    assert report["cleanup_verified"] is True
    assert report["residue"] == []
    assert state.projects == {}
    assert state.flows == {}
