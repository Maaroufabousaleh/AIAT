"""Check deterministic evidence-policy scope precedence.

The fixture exercises project milestone, project, flow, company milestone,
company default, and manual fallback selections through the canonical core
resolver.  It is read-only: no project, flow, company, or evidence state is
loaded or mutated.  Resource licence/restriction values are metadata only and
are deliberately absent from the resolution inputs.

``--live`` (with ``--confirm``) drives the real orchestrator API: it creates
one disposable flow and project, sets project and project-milestone evidence
policies through ``PUT /projects/{id}/evidence-policy``, and asserts the
resolved ``policy_id`` reported by ``GET /projects/{id}/evidence`` at each
precedence step (flow, then project over flow, then project-milestone over
project).  The project and flow are deleted in a ``finally`` block and their
absence is verified; any residue is reported explicitly.  Point ``--url`` at
a disposable deployment, never at a supervised live stack.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from mas_core.workflow import resolve_evidence_policy_selection

CHECK_SCHEMA = "aiat.evidence-policy-resolution-check.v1"
DEFAULT_URL = "http://127.0.0.1:8000"
REQUEST_TIMEOUT_SECONDS = 15.0
FIXTURE_PREFIX = "aiat-evid-policy-live"
LIVE_MILESTONE = "implementation"
FLOW_POLICY_ID = "documentation"
PROJECT_POLICY_ID = "research"
PROJECT_MILESTONE_POLICY_ID = "operations"
# (method, path, body) -> (status, parsed payload)
SendCallable = Callable[[str, str, dict[str, Any] | None], "tuple[int, Any]"]


def _selection(policy_id: str) -> dict[str, Any]:
    return {"policy_id": policy_id, "version": "1.0", "requirements": {}}


def build_report() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []

    def case(name: str, expected_source: str, expected_policy: Any, **scopes: Any) -> None:
        selected, source = resolve_evidence_policy_selection(**scopes)
        actual_policy = selected.get("policy_id") if isinstance(selected, dict) else selected
        cases.append(
            {
                "name": name,
                "expected_source": expected_source,
                "actual_source": source,
                "expected_policy": expected_policy,
                "actual_policy": actual_policy,
                "passed": source == expected_source and actual_policy == expected_policy,
            }
        )

    common = {
        "milestone": "implementation",
        "project_milestone_policies": {"implementation": _selection("project-milestone")},
        "project_selection": _selection("project"),
        "flow_selection": _selection("flow"),
        "company_milestone_policies": {"implementation": _selection("company-milestone")},
        "company_selection": _selection("company"),
    }
    case("project milestone wins", "project_milestone", "project-milestone", **common)
    case(
        "project wins over flow and company",
        "project",
        "project",
        **{**common, "project_milestone_policies": {}},
    )
    case(
        "flow wins over company",
        "flow",
        "flow",
        **{**common, "project_milestone_policies": {}, "project_selection": None},
    )
    case(
        "company milestone wins over company default",
        "company_milestone",
        "company-milestone",
        **{
            **common,
            "project_milestone_policies": {},
            "project_selection": None,
            "flow_selection": None,
        },
    )
    case(
        "company default is used when no override exists",
        "company",
        "company",
        **{
            **common,
            "project_milestone_policies": {},
            "project_selection": None,
            "flow_selection": None,
            "company_milestone_policies": {},
        },
    )
    case(
        "manual fallback is deterministic",
        "fallback",
        "manual",
        milestone="implementation",
    )
    case(
        "blank selections are ignored",
        "company",
        "company",
        milestone="implementation",
        project_selection=" ",
        flow_selection={},
        company_selection=_selection("company"),
    )

    errors = [case_row for case_row in cases if not case_row["passed"]]
    return {
        "schema_version": CHECK_SCHEMA,
        "status": "pass" if not errors else "fail",
        "case_count": len(cases),
        "cases": cases,
        "licence_metadata_is_gate": False,
        "mutation_performed": False,
        "live_resolution_status": "not_checked",
        "errors": errors,
    }


class LiveFailure(RuntimeError):
    """A bounded functional or infrastructure mismatch in the live scenario."""


class EvidencePolicyApi:
    """Small authenticated client; stdlib-only so isolated runs need no extra deps.

    A ``send`` callable may be injected (method, path, body) -> (status,
    payload) for fake-API tests.
    """

    def __init__(
        self,
        *,
        url: str,
        api_key: str,
        timeout: float,
        send: SendCallable | None = None,
    ) -> None:
        self.base_url = url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._send: SendCallable = send or self._urllib_send

    def _urllib_send(self, method: str, path: str, body: dict[str, Any] | None) -> tuple[int, Any]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(self.base_url + path, data=data, method=method)
        request.add_header("Accept", "application/json")
        if self.api_key:
            # The API accepts either header; send both as other live checkers do.
            request.add_header("Authorization", f"Bearer {self.api_key}")
            request.add_header("X-API-Key", self.api_key)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
                if not raw.strip():
                    return response.status, None
                try:
                    return response.status, json.loads(raw)
                except ValueError:
                    # Keep the status and raw text so request()/creation
                    # handling can classify the parse failure; never raise a
                    # bare JSONDecodeError out of the live scenario.
                    return response.status, raw
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw) if raw.strip() else None
            except ValueError:
                payload = None
            return exc.code, payload
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LiveFailure(
                f"infrastructure/environment failure: {type(exc).__name__} at {path}"
            ) from exc

    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        expected: tuple[int, ...] = (200,),
    ) -> Any:
        status, payload = self._send(method, path, body)
        if status not in expected:
            # Do not include the response body: it may contain credentials,
            # payloads, SQL details, or project data.
            raise LiveFailure(f"{_status_classification(status)}: HTTP {status} at {path}")
        if isinstance(payload, str) and payload.strip():
            try:
                return json.loads(payload)
            except ValueError as exc:
                raise LiveFailure(
                    f"harness/configuration failure: invalid JSON response (HTTP {status}) at {path}"
                ) from exc
        return payload


def _status_classification(status: int) -> str:
    if status in {401, 403, 422}:
        return "harness/configuration failure"
    if status >= 500:
        return "infrastructure/environment failure"
    return "provider functional failure"


def _require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise LiveFailure(f"harness/configuration failure: {label} response is not an object")
    return value


def _id(value: dict[str, Any], label: str) -> str:
    identifier = str(value.get("id") or "").strip()
    if not identifier:
        raise LiveFailure(f"harness/configuration failure: {label} response has no id")
    return identifier


def _flow_definition() -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "metadata": {
            "evidence_policy": _selection(FLOW_POLICY_ID),
        },
        "nodes": [
            {"id": "start", "type": "start", "config": {}},
            {"id": "end", "type": "end", "config": {}},
        ],
        "edges": [{"id": "start-end", "source": "start", "target": "end"}],
    }


def _delete(api: EvidencePolicyApi, path: str) -> str:
    """Return "deleted" (2xx), "already_gone" (404), or "failed"."""
    try:
        status, _payload = api._send("DELETE", path, None)
    except Exception:
        return "failed"
    if 200 <= status < 300:
        return "deleted"
    if status == 404:
        return "already_gone"
    return "failed"


def _gone(api: EvidencePolicyApi, path: str) -> bool:
    try:
        status, _payload = api._send("GET", path, None)
    except Exception:
        return False
    return status == 404


def _resolved_policy_id(api: EvidencePolicyApi, project_id: str) -> str:
    payload = _require_mapping(
        api.request("GET", f"/projects/{project_id}/evidence"), "project evidence"
    )
    return str(payload.get("policy_id") or "").strip()


def run_live(api: EvidencePolicyApi) -> dict[str, Any]:
    """Run the disposable project/company policy precedence scenario via the API."""
    cases: dict[str, str] = {}
    cleanup: dict[str, Any] = {
        "projects_deleted": 0,
        "flows_deleted": 0,
        "projects_already_gone": 0,
        "flows_already_gone": 0,
        "projects_remaining": 0,
        "flows_remaining": 0,
    }
    flow_id: str | None = None
    project_id: str | None = None
    failure: LiveFailure | None = None
    unexpected = False
    error_type: str | None = None
    untracked_residue: list[dict[str, Any]] = []

    def create_tracked_id(kind: str, label: str, path: str, body: dict[str, Any]) -> str:
        """POST a creation; a 201 without an extractable id is untracked residue."""
        status, payload = api._send("POST", path, body)
        if status != 201:
            raise LiveFailure(f"{_status_classification(status)}: HTTP {status} at {path}")
        try:
            if isinstance(payload, str) and payload.strip():
                payload = json.loads(payload)
            return _id(_require_mapping(payload, label), label)
        except ValueError as exc:
            untracked_residue.append({"kind": kind, "id": None, "untracked": True})
            raise LiveFailure(
                f"harness/configuration failure: invalid JSON response (HTTP {status}) at {path}"
            ) from exc
        except Exception:
            untracked_residue.append({"kind": kind, "id": None, "untracked": True})
            raise

    def case(name: str, passed: bool, detail: str = "") -> None:
        cases[name] = "pass" if passed else "fail"
        if not passed:
            raise LiveFailure(f"provider functional failure: case {name} failed{detail}")

    def assert_resolved(expected: str, name: str) -> None:
        observed = _resolved_policy_id(api, project_id or "")
        case(name, observed == expected, f" (observed={observed!r}, expected={expected!r})")

    try:
        catalog = _require_mapping(api.request("GET", "/evidence-policies"), "policy catalog")
        policies = catalog.get("policies")
        case(
            "catalog_available",
            isinstance(policies, dict)
            and {FLOW_POLICY_ID, PROJECT_POLICY_ID, PROJECT_MILESTONE_POLICY_ID} <= set(policies),
        )

        flow_id = create_tracked_id(
            "flow",
            "flow create",
            "/flows",
            {
                "name": f"{FIXTURE_PREFIX}-{uuid4().hex[:10]}",
                "description": "bounded disposable evidence-policy live fixture",
                "definition_json": _flow_definition(),
                "created_by": "release-gate-fixture",
                "is_active": False,
            },
        )

        project_id = create_tracked_id(
            "project",
            "project create",
            "/projects",
            {
                "name": f"{FIXTURE_PREFIX}-{uuid4().hex[:10]}",
                "description": "bounded disposable evidence-policy live fixture",
                "human_requester": "release-gate-fixture",
                "flow_id": flow_id,
                "start_immediately": False,
                "workspace": {"mode": "none"},
                "config": {
                    "active_milestone": LIVE_MILESTONE,
                    "release_gate_fixture": FIXTURE_PREFIX,
                },
            },
        )

        assert_resolved(FLOW_POLICY_ID, "flow_wins_without_project_policy")

        put_project = _require_mapping(
            api.request(
                "PUT",
                f"/projects/{project_id}/evidence-policy",
                body={"policy_id": PROJECT_POLICY_ID, "policy_version": "1.0", "requirements": {}},
            ),
            "project evidence-policy put",
        )
        case(
            "project_policy_put_persisted",
            (_require_mapping(put_project.get("evidence_policy"), "project evidence-policy put")
             .get("policy_id") == PROJECT_POLICY_ID),
        )
        assert_resolved(PROJECT_POLICY_ID, "project_wins_over_flow")

        put_milestone = _require_mapping(
            api.request(
                "PUT",
                f"/projects/{project_id}/evidence-policy",
                body={
                    "policy_id": PROJECT_MILESTONE_POLICY_ID,
                    "policy_version": "1.0",
                    "requirements": {},
                    "scope": "milestone",
                    "milestone": LIVE_MILESTONE,
                },
            ),
            "project milestone evidence-policy put",
        )
        case(
            "project_milestone_policy_put_persisted",
            (_require_mapping(put_milestone.get("evidence_policy"), "project milestone put")
             .get("policy_id") == PROJECT_MILESTONE_POLICY_ID),
        )
        assert_resolved(PROJECT_MILESTONE_POLICY_ID, "project_milestone_wins_over_project")
    except LiveFailure as exc:
        failure = exc
    except Exception as exc:
        # Record only the type name: exception text may carry secrets/payloads.
        unexpected = True
        error_type = type(exc).__name__
        failure = LiveFailure(f"unexpected exception: {error_type}")
    finally:
        if project_id is not None:
            outcome = _delete(api, f"/projects/{project_id}")
            if outcome == "deleted":
                cleanup["projects_deleted"] += 1
            elif outcome == "already_gone":
                cleanup["projects_already_gone"] += 1
        if flow_id is not None:
            outcome = _delete(api, f"/flows/{flow_id}")
            if outcome == "deleted":
                cleanup["flows_deleted"] += 1
            elif outcome == "already_gone":
                cleanup["flows_already_gone"] += 1
        if project_id is not None and not _gone(api, f"/projects/{project_id}"):
            cleanup["projects_remaining"] += 1
        if flow_id is not None and not _gone(api, f"/flows/{flow_id}"):
            cleanup["flows_remaining"] += 1

    residue: list[dict[str, Any]] = list(untracked_residue)
    if project_id is not None and cleanup["projects_remaining"]:
        residue.append({"kind": "project", "id": project_id})
    if flow_id is not None and cleanup["flows_remaining"]:
        residue.append({"kind": "flow", "id": flow_id})
    cleanup_verified = not residue
    passed_count = sum(value == "pass" for value in cases.values())

    if failure is not None:
        message = str(failure)
        if unexpected:
            status, live_status = "fail", "fail"
        elif message.startswith("provider functional failure"):
            status, live_status = "fail", "fail"
        elif message.startswith("harness/configuration failure"):
            status, live_status = "blocked", "blocked"
        else:
            status, live_status = "blocked", "blocked"
        if not cleanup_verified:
            status = "fail"
            live_status = "fail"
    elif cleanup_verified and passed_count == len(cases):
        status, live_status = "pass", "pass"
    else:
        status, live_status = "fail", "fail"

    report: dict[str, Any] = {
        "schema_version": CHECK_SCHEMA,
        "mode": "live",
        "status": status,
        "case_count": len(cases),
        "cases": cases,
        "passed_case_count": passed_count,
        "failed_case_count": len(cases) - passed_count,
        "licence_metadata_is_gate": False,
        "mutation_performed": True,
        "live_resolution_status": live_status,
        "cleanup": cleanup,
        "cleanup_verified": cleanup_verified,
        "residue": residue,
        "error_type": error_type,
        "errors": [str(failure)] if failure is not None else [],
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--live", action="store_true", help="run the disposable API-backed precedence scenario")
    parser.add_argument("--confirm", action="store_true", help="authorize disposable project/flow mutations")
    parser.add_argument(
        "--url",
        default=os.getenv("AIAT_EVIDENCE_POLICY_URL", os.getenv("AIAT_ORCHESTRATOR_URL", DEFAULT_URL)),
    )
    parser.add_argument(
        "--api-key",
        default=os.getenv("AIAT_OPERATOR_API_KEY", os.getenv("AIAT_API_KEY", os.getenv("MAS_API_KEY", ""))),
        help="operator bearer key (AIAT_OPERATOR_API_KEY/AIAT_API_KEY/MAS_API_KEY); never included in the report",
    )
    parser.add_argument("--timeout", type=float, default=REQUEST_TIMEOUT_SECONDS)
    args = parser.parse_args(argv)
    if not args.live:
        report = {"mode": "fixture", **build_report()}
        exit_code = 0 if report["status"] == "pass" else 1
    elif not args.confirm:
        report = {
            "schema_version": CHECK_SCHEMA,
            "mode": "live",
            "status": "blocked",
            "reason": "live evidence-policy scenario requires explicit --confirm (point --url at a disposable deployment)",
            "mutation_performed": False,
            "live_resolution_status": "blocked",
            "cleanup_verified": False,
            "residue": [],
            "errors": [],
        }
        exit_code = 2
    elif not str(args.url).strip() or not str(args.api_key).strip():
        report = {
            "schema_version": CHECK_SCHEMA,
            "mode": "live",
            "status": "blocked",
            "reason": "live evidence-policy scenario requires an orchestrator URL and API key "
            "(AIAT_OPERATOR_API_KEY/AIAT_API_KEY/MAS_API_KEY)",
            "mutation_performed": False,
            "live_resolution_status": "blocked",
            "cleanup_verified": False,
            "residue": [],
            "errors": [],
        }
        exit_code = 2
    else:
        report = run_live(
            EvidencePolicyApi(
                url=str(args.url),
                api_key=str(args.api_key),
                timeout=max(1.0, min(float(args.timeout), 60.0)),
            )
        )
        exit_code = 2 if report["status"] == "blocked" else (0 if report["status"] == "pass" else 1)
    if args.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    else:
        print(f"evidence policy resolution: {report['status']}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
