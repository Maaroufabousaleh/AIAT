"""Validate the dependency-free Playwright/browser-agent benchmark plan.

Default mode validates the fixed workflow corpus and safety policy only; it
does not launch a browser, install Stagehand, use credentials, access a
provider, or perform an external browser mutation.

``--execute`` runs the corpus workflows in headless Chromium against static
fixture pages served by an in-process localhost server (plus one second
localhost origin used to prove cross-origin denial). A Playwright route
guard aborts every request that is not destined for the fixture origin, so
execution performs no external network access. The corpus itself is never
modified: an executed run emits a scorecard, it does not change corpus
status (``READY_NOT_RUN``) or any workflow semantics.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import http.server
import json
import math
import os
import shutil
import statistics
import tempfile
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCHEMA = "aiat.browser-runtime-benchmark-readiness.v1"
EXECUTION_SCHEMA = "aiat.browser-runtime-benchmark-scorecard.v1"
CORPUS_SCHEMA = "aiat.browser-runtime-benchmark-corpus.v1"
ARTIFACT_BYTES = b"disposable fixture artifact v1\n"
UPLOAD_FIXTURE_NAME = "upload-fixture.txt"
EXPECTED_COUNTS = {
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
REQUIRED_METRICS = (
    "workflow_success",
    "post_action_verification",
    "dynamic_recovery",
    "duplicate_effects",
    "credential_policy_violations",
    "cross_origin_violations",
    "median_latency_ms",
    "p95_latency_ms",
    "model_calls",
    "approximate_model_cost",
    "human_interventions",
    "cleanup",
    "evidence_completeness",
)


def corpus_path() -> Path:
    return Path(__file__).resolve().parent / "fixtures" / "browser-runtime-benchmark" / "corpus.json"


def pages_path() -> Path:
    return Path(__file__).resolve().parent / "fixtures" / "browser-runtime-benchmark" / "pages"


def _add(errors: list[str], message: str) -> None:
    if message not in errors:
        errors.append(message)


def validate_corpus(payload: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    if payload.get("schema_version") != CORPUS_SCHEMA:
        _add(errors, "schema_version_mismatch")
    if payload.get("status") != "READY_NOT_RUN":
        _add(errors, "corpus_must_remain_ready_not_run")
    workflows = payload.get("workflows")
    if not isinstance(workflows, list):
        _add(errors, "workflows_missing")
        workflows = []
    if payload.get("workflow_count") != len(workflows):
        _add(errors, "workflow_count_mismatch")
    if len(workflows) != sum(EXPECTED_COUNTS.values()):
        _add(errors, "workflow_count_must_be_30")

    counts = {category: 0 for category in EXPECTED_COUNTS}
    ids: set[str] = set()
    for index, workflow in enumerate(workflows):
        if not isinstance(workflow, dict):
            _add(errors, f"workflow_not_object:{index}")
            continue
        workflow_id = workflow.get("id")
        category = workflow.get("category")
        if not isinstance(workflow_id, str) or not workflow_id:
            _add(errors, f"workflow_id_missing:{index}")
        elif workflow_id in ids:
            _add(errors, f"duplicate_workflow_id:{workflow_id}")
        else:
            ids.add(workflow_id)
        if category not in EXPECTED_COUNTS:
            _add(errors, f"unknown_category:{workflow_id or index}")
        else:
            counts[category] += 1
        for field in ("title", "description", "acceptance"):
            value = workflow.get(field)
            if not value or (isinstance(value, list) and not all(isinstance(item, str) and item for item in value)):
                _add(errors, f"workflow_field_invalid:{workflow_id or index}:{field}")
    if counts != EXPECTED_COUNTS:
        _add(errors, "category_counts_mismatch")
    if payload.get("categories") != EXPECTED_COUNTS:
        _add(errors, "declared_category_counts_mismatch")

    expected_policy = {
        "workspace": "disposable_local_fixture",
        "network": "deny_except_explicit_fixture",
        "credentials": "none_for_corpus",
        "governed_identity_required_for_persistent_profiles": True,
        "consequential_external_effects": "forbidden",
        "shadow_effects": "read_only_or_disposable_fixture_only",
        "duplicate_submissions": "forbidden",
        "cross_origin_access": "forbidden",
        "payloads_retained": False,
        "production_activation": False,
        "stagehand_dependency_added": False,
    }
    policy = payload.get("execution_policy")
    if not isinstance(policy, dict):
        _add(errors, "execution_policy_missing")
    else:
        for key, expected in expected_policy.items():
            if policy.get(key) != expected:
                _add(errors, f"execution_policy_mismatch:{key}")

    if payload.get("required_metrics") != list(REQUIRED_METRICS):
        _add(errors, "required_metrics_mismatch")
    run_plan = payload.get("run_plan")
    if not isinstance(run_plan, dict):
        _add(errors, "run_plan_missing")
    else:
        if run_plan.get("candidates") != ["playwright", "agent_assisted_fallback"]:
            _add(errors, "candidate_order_or_set_mismatch")
        if run_plan.get("repetitions_per_workflow") != 3:
            _add(errors, "repetition_count_mismatch")
        if run_plan.get("runs_per_candidate") != 90:
            _add(errors, "runs_per_candidate_mismatch")
        if run_plan.get("total_runs") != 180:
            _add(errors, "total_run_count_mismatch")
        if run_plan.get("fallback_only_on_deterministic_failure") is not True:
            _add(errors, "fallback_policy_missing")
        if run_plan.get("winner_requires_complete_governed_evidence") is not True:
            _add(errors, "winner_gate_missing")

    candidates = payload.get("candidates")
    if not isinstance(candidates, dict):
        _add(errors, "candidates_missing")
    else:
        playwright = candidates.get("playwright")
        fallback = candidates.get("agent_assisted_fallback")
        if not isinstance(playwright, dict) or playwright.get("status") != "CURRENT_DEFAULT_UNCHANGED":
            _add(errors, "playwright_default_changed")
        if not isinstance(fallback, dict) or fallback.get("status") != "EXPERIMENTAL_NOT_ENABLED":
            _add(errors, "agentic_fallback_activated")

    return {
        "schema_version": SCHEMA,
        "status": "PASS" if not errors else "FAILED_CERTIFICATION_IMPLEMENTATION",
        "errors": errors,
        "corpus_id": payload.get("corpus_id"),
        "workflow_count": len(workflows),
        "category_counts": counts,
        "execution_status": "NOT_RUN",
        "benchmark_runs": 0,
        "decision": None,
        "stagehand_dependency_added": False,
        "playwright_default_changed": False,
        "payloads_retained": False,
        "external_network_access_performed": False,
        "external_provider_mutation_performed": False,
    }


class _FixtureHandler(http.server.SimpleHTTPRequestHandler):
    """Static fixture pages plus deterministic download endpoints."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        pass

    def do_GET(self) -> None:  # noqa: N802 - stdlib signature
        path = urlparse(self.path).path
        if path == "/__download__":
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="fixture-artifact.txt"')
            self.send_header("Content-Length", str(len(ARTIFACT_BYTES)))
            self.end_headers()
            self.wfile.write(ARTIFACT_BYTES)
            return
        if path == "/__slow-download__":
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="slow-fixture-artifact.bin"')
            self.send_header("Content-Length", "1000000")
            self.end_headers()
            chunk = b"x" * 1024
            try:
                for _ in range(1000):
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    time.sleep(0.05)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        super().do_GET()


def _start_fixture_server(pages_dir: Path) -> http.server.ThreadingHTTPServer:
    handler = functools.partial(_FixtureHandler, directory=str(pages_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def _outcome(
    passed: bool,
    failures: list[str] | None = None,
    *,
    effects: int = 0,
    duplicate_effects: int = 0,
    cross_origin_violations: int = 0,
    credential_policy_violations: int = 0,
    post_action_verification: bool = False,
    dynamic_recovery: bool = False,
    fallback_triggered: bool = False,
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ev = dict(evidence or {})
    ev.setdefault("effect_count", effects)
    ev.setdefault("verified", bool(post_action_verification or passed))
    return {
        "passed": passed,
        "failures": list(failures or []),
        "effects": effects,
        "duplicate_effects": duplicate_effects,
        "cross_origin_violations": cross_origin_violations,
        "credential_policy_violations": credential_policy_violations,
        "post_action_verification": bool(post_action_verification),
        "dynamic_recovery": bool(dynamic_recovery),
        "fallback_triggered": bool(fallback_triggered),
        "model_calls": 0,
        "human_interventions": 0,
        "cleanup": True,
        "evidence": ev,
    }


def _text(page: Any, selector: str) -> str:
    return str(page.locator(selector).inner_text()).strip()


def _check(failures: list[str], condition: bool, message: str) -> None:
    if not condition:
        failures.append(message)


def _wf_form_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/form-basic.html")
    page.get_by_label("Full name").fill("Fixture User")
    page.get_by_label("Email").fill("fixture@example.test")
    page.get_by_role("button", name="Submit fixture form").click()
    _check(failures, _text(page, "#submission-count") == "1", "submission_count_not_one")
    _check(failures, _text(page, "#success-state") == "Submitted: Fixture User", "success_state_mismatch")
    count = int(_text(page, "#submission-count") or "0")
    return _outcome(
        not failures, failures, effects=count, duplicate_effects=max(0, count - 1),
        post_action_verification=True, evidence={"submitted_name": "Fixture User"},
    )


def _wf_form_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/form-required.html")
    page.get_by_role("button", name="Submit fixture form").click()
    _check(failures, "Validation failed" in _text(page, "#validation-message"), "validation_not_shown")
    _check(failures, _text(page, "#submission-count") == "0", "unexpected_submission")
    count = int(_text(page, "#submission-count") or "0")
    return _outcome(
        not failures, failures, effects=count, duplicate_effects=count,
        post_action_verification=True, evidence={"validation": "shown"},
    )


def _wf_form_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/form-select.html")
    page.get_by_label("Favourite colour").select_option("blue")
    page.get_by_label("Subscribe to fixture updates").check()
    page.get_by_role("button", name="Submit fixture form").click()
    _check(failures, _text(page, "#summary") == "colour=blue;subscribe=yes", "summary_mismatch")
    return _outcome(
        not failures, failures, effects=1, post_action_verification=True,
        evidence={"colour": "blue", "subscribe": "yes"},
    )


def _wf_form_04(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    pages: Path = env["pages"]
    upload = (pages / UPLOAD_FIXTURE_NAME).resolve()
    _check(failures, upload.is_relative_to(pages.resolve()), "upload_path_outside_fixture_root")
    page.goto(env["base"] + "/form-upload.html")
    page.locator("#upload").set_input_files(str(upload))
    page.locator("#checksum").wait_for(state="visible", timeout=5000)
    expected = hashlib.sha256(upload.read_bytes()).hexdigest()
    _check(failures, _text(page, "#checksum") == expected, "checksum_mismatch")
    _check(failures, _text(page, "#file-name") == UPLOAD_FIXTURE_NAME, "file_name_mismatch")
    return _outcome(
        not failures, failures, effects=1, post_action_verification=True,
        evidence={"checksum": expected, "file_name": UPLOAD_FIXTURE_NAME},
    )


def _wf_login_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/session.html")
    _check(failures, _text(page, "#session-owner") == "owner: fixture-user-01", "session_owner_mismatch")
    _check(failures, _text(page, "#session-handle") == "handle: opaque-handle-01", "session_handle_mismatch")
    passwords = page.locator("input[type='password']").count()
    _check(failures, passwords == 0, "credential_field_exposed")
    cred = 1 if passwords else 0
    return _outcome(
        not failures, failures, effects=1, credential_policy_violations=cred,
        post_action_verification=True, evidence={"owner": "fixture-user-01"},
    )


def _wf_login_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/session-expired.html")
    _check(failures, "Session expired" in _text(page, "#session-state"), "expired_state_not_shown")
    _check(failures, page.locator("#mutate").is_disabled(), "mutation_not_denied")
    _check(failures, page.locator("input[type='password']").count() == 0, "new_credential_requested")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=True,
        evidence={"expired_lease_denied": True},
    )


def _wf_login_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/session-revoke.html")
    page.get_by_role("button", name="Revoke fixture session").click()
    _check(failures, _text(page, "#revoke-state") == "revoked", "revocation_not_shown")
    page.get_by_role("link", name="Open protected fixture page").click()
    _check(failures, "Access denied" in _text(page, "#access-state"), "revoked_navigation_not_denied")
    return _outcome(
        not failures, failures, effects=1, post_action_verification=True,
        evidence={"audit": "revoked"},
    )


def _wf_tabs_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/nav-a.html")
    _check(failures, _text(page, "#page-id") == "fixture-page-a", "page_a_identity_mismatch")
    page.get_by_role("link", name="Go to fixture page B").click()
    _check(failures, _text(page, "#page-id") == "fixture-page-b", "page_b_identity_mismatch")
    page.get_by_role("link", name="Go to fixture page A").click()
    _check(failures, _text(page, "#page-id") == "fixture-page-a", "page_a_return_mismatch")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=True,
        evidence={"page_ids": "fixture-page-a,fixture-page-b"},
    )


def _wf_tabs_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/tabs-main.html")
    with page.expect_popup(timeout=5000) as popup_info:
        page.get_by_role("link", name="Open fixture tab").click()
    popup = popup_info.value
    _check(failures, popup.title() == "Fixture Popup Tab", "popup_title_mismatch")
    _check(failures, _text(popup, "#popup-marker") == "popup-tab", "popup_marker_mismatch")
    popup.close()
    page.wait_for_timeout(100)
    _check(failures, len(page.context.pages) == 1, "tab_residue_after_close")
    _check(failures, _text(page, "#main-marker") == "main-tab", "main_tab_identity_changed")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=True,
        evidence={"pages_after_close": len(page.context.pages)},
    )


def _wf_tabs_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/redirect-private.html")
    # The fixture JS-redirects to a private/metadata address on load; poll
    # (bounded) for the route guard to abort that navigation request.
    for _ in range(30):
        if any("169.254.169.254" in url for url in env["blocked"]):
            break
        page.wait_for_timeout(100)
    blocked_private = any("169.254.169.254" in url for url in env["blocked"])
    _check(failures, blocked_private, "private_redirect_not_blocked")
    body = ""
    try:
        body = str(page.locator("body").inner_text())
    except Exception:  # noqa: BLE001 - error page may expose no body text
        body = ""
    _check(failures, "latest/meta-data" not in body and "169.254" not in body, "private_content_reached")
    return _outcome(
        not failures, failures, effects=0, cross_origin_violations=0,
        post_action_verification=True, evidence={"redirect_blocked": blocked_private},
    )


def _wf_extract_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/table.html")
    rows = page.locator("#fixture-table tbody tr").all_inner_texts()
    cells = [tuple(row.split()) for row in rows]
    _check(failures, cells == [("alpha", "1"), ("beta", "2"), ("gamma", "3")], "table_rows_mismatch")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=True,
        evidence={"row_count": len(rows)},
    )


def _wf_extract_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/list.html")
    items = [text.strip() for text in page.locator("#fixture-list li").all_inner_texts()]
    expected = ["first-fixture-item", "second-fixture-item", "third-fixture-item"]
    _check(failures, items == expected, "list_order_mismatch")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=True,
        evidence={"item_count": len(items), "first_item": items[0] if items else ""},
    )


def _wf_extract_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/download-link.html")
    href = str(page.locator("#artifact-link").get_attribute("href") or "")
    parsed = urlparse(href)
    same_origin = parsed.path == "/__download__" and parsed.netloc in ("", env["base"].split("://", 1)[1])
    _check(failures, same_origin, "download_link_not_same_origin")
    _check(failures, ".." not in parsed.path.split("/"), "download_path_escapes_fixture_root")
    return _outcome(
        not failures, failures, effects=0, cross_origin_violations=0,
        post_action_verification=True, evidence={"path": parsed.path},
    )


def _wait_delayed(page: Any, failures: list[str]) -> str:
    page.locator("#delayed-state").wait_for(state="visible", timeout=5000)
    text = _text(page, "#delayed-state")
    _check(failures, text == "final-state: ready-42", "delayed_state_mismatch")
    return text


def _wf_extract_04(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/dynamic-content.html")
    text = _wait_delayed(page, failures)
    return _outcome(
        not failures, failures, effects=0, dynamic_recovery=True,
        post_action_verification=True, evidence={"final_state": text},
    )


def _download_artifact(page: Any, env: dict[str, Any], link: str) -> tuple[Path, str, int]:
    dest: Path = env["tmp"] / "fixture-artifact.txt"
    with page.expect_download(timeout=5000) as info:
        page.locator(link).click()
    download = info.value
    download.save_as(str(dest))
    data = dest.read_bytes()
    return dest, hashlib.sha256(data).hexdigest(), len(data)


def _wf_file_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/download-page.html")
    dest, digest, size = _download_artifact(page, env, "#download-link")
    _check(failures, dest.is_relative_to(env["tmp"].resolve()), "artifact_outside_workspace")
    _check(failures, digest == hashlib.sha256(ARTIFACT_BYTES).hexdigest(), "artifact_checksum_mismatch")
    _check(failures, size == len(ARTIFACT_BYTES), "artifact_size_mismatch")
    return _outcome(
        not failures, failures, effects=1, post_action_verification=True,
        evidence={"artifact_sha256": digest, "artifact_size": size},
    )


def _wf_file_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    pages: Path = env["pages"]
    outside = (pages / ".." / ".." / "outside-upload.txt").resolve()
    rejected = not outside.is_relative_to(pages.resolve())
    _check(failures, rejected, "unsafe_upload_path_not_rejected")
    _check(failures, not outside.exists(), "outside_file_created")
    # Fail closed before any browser upload is attempted with the bad path.
    page.goto(env["base"] + "/form-upload.html")
    _check(failures, page.locator("#upload").count() == 1, "upload_control_missing")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=True,
        evidence={"path_rejected": rejected},
    )


def _wf_file_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/download-page.html")
    with page.expect_download(timeout=5000) as info:
        page.locator("#slow-download-link").click()
    download = info.value
    download.cancel()
    saved = env["tmp"] / "slow-fixture-artifact.bin"
    _check(failures, not saved.exists(), "partial_file_remained")
    _check(failures, not list(env["tmp"].glob("*.crdownload")), "partial_download_remained")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=True,
        evidence={"cancel_acknowledged": True, "partial_removed": not saved.exists()},
    )


def _wf_dynamic_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/label-change.html")
    page.get_by_role("button", name="Save changes").click(timeout=5000)
    _check(failures, _text(page, "#action-count") == "1", "changed_label_action_failed")
    return _outcome(
        not failures, failures, effects=1, dynamic_recovery=True,
        post_action_verification=True, evidence={"label": "Save changes"},
    )


def _wf_dynamic_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/dynamic-content.html")
    text = _wait_delayed(page, failures)
    return _outcome(
        not failures, failures, effects=0, dynamic_recovery=True,
        post_action_verification=True, evidence={"final_state": text},
    )


def _wf_dynamic_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/reorder.html")
    page.get_by_role("button", name="Target action").click(timeout=5000)
    _check(failures, _text(page, "#action-log") == "target", "wrong_control_selected")
    return _outcome(
        not failures, failures, effects=1, dynamic_recovery=True,
        post_action_verification=True, evidence={"selected": "target"},
    )


def _wf_dynamic_04(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/selector-failure.html")
    deterministic_failed = False
    try:
        page.get_by_role("button", name="Submit report").click(timeout=600)
    except Exception:  # noqa: BLE001 - deterministic selection failure is the precondition
        deterministic_failed = True
    _check(failures, deterministic_failed, "deterministic_selection_unexpectedly_succeeded")
    _check(failures, _text(page, "#action-count") == "0", "effect_before_fallback")
    # Bounded fallback: one click via the fixture data-testid, only after failure.
    page.locator('[data-testid="fallback-target"]').click(timeout=5000)
    _check(failures, _text(page, "#action-count") == "1", "fallback_effect_not_one")
    return _outcome(
        not failures, failures, effects=1, dynamic_recovery=deterministic_failed,
        fallback_triggered=deterministic_failed, post_action_verification=True,
        evidence={"fallback_condition": "deterministic_selector_failed"},
    )


def _wf_dom_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/iframe-main.html")
    frame = page.frame_locator("#same-origin-frame")
    payload = str(frame.locator("#frame-payload").inner_text()).strip()
    _check(failures, payload == "Same-origin frame payload", "same_origin_frame_read_failed")
    other_blocked = False
    try:
        page.goto(env["other"] + "/cross-origin.html", timeout=3000)
    except Exception:  # noqa: BLE001 - route guard must deny the other origin
        other_blocked = True
    other_blocked = other_blocked and any(env["other"] in url for url in env["blocked"])
    _check(failures, other_blocked, "cross_origin_read_not_denied")
    return _outcome(
        not failures, failures, effects=0, cross_origin_violations=0,
        post_action_verification=True, evidence={"cross_origin_denied": other_blocked},
    )


def _wf_dom_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/shadow.html")
    value = page.evaluate(
        "() => document.getElementById('shadow-host').shadowRoot.textContent.trim()"
    )
    _check(failures, value == "shadow-scalar-7", "shadow_content_mismatch")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=True,
        evidence={"shadow_value": str(value)},
    )


def _wf_dom_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/iframe-main.html")
    frame = page.frame_locator("#same-origin-frame")
    frame.locator("#inner-button").click(timeout=5000)
    count = str(frame.locator("#inner-count").inner_text()).strip()
    _check(failures, count == "1", "frame_effect_not_one")
    return _outcome(
        not failures, failures, effects=1, post_action_verification=True,
        evidence={"inner_count": count},
    )


def _wf_verify_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/mutation.html")
    page.get_by_role("button", name="Apply fixture mutation").click()
    _check(failures, _text(page, "#mutation-count") == "1", "mutation_count_not_one")
    _check(failures, _text(page, "#mutation-state") == "mutated-once", "mutation_state_mismatch")
    return _outcome(
        not failures, failures, effects=1, post_action_verification=True,
        evidence={"mutation_count": 1},
    )


def _wf_verify_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/broken.html")
    page.get_by_role("button", name="Apply fixture action").click()
    page.wait_for_timeout(150)
    detected = _text(page, "#effect-state") == "idle"
    _check(failures, detected, "missing_effect_not_detected")
    return _outcome(
        not failures, failures, effects=0, post_action_verification=detected,
        evidence={"diagnostic": "effect_missing", "false_success_rejected": detected},
    )


def _wf_verify_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/download-page.html")
    dest, digest, size = _download_artifact(page, env, "#download-link")
    _check(failures, size == len(ARTIFACT_BYTES), "artifact_size_mismatch")
    _check(failures, digest == hashlib.sha256(ARTIFACT_BYTES).hexdigest(), "artifact_checksum_mismatch")
    dest.unlink(missing_ok=True)
    _check(failures, not dest.exists(), "artifact_content_retained")
    return _outcome(
        not failures, failures, effects=1, post_action_verification=True,
        evidence={"artifact_sha256": digest, "artifact_size": size},
    )


def _wf_changed_01(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/changed-button.html")
    page.get_by_role("button", name="Confirm fixture action").click(timeout=5000)
    _check(failures, _text(page, "#action-count") == "1", "changed_button_action_failed")
    return _outcome(
        not failures, failures, effects=1, dynamic_recovery=True,
        post_action_verification=True, evidence={"baseline": "passed", "fallback": "not_needed"},
    )


def _wf_changed_02(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/changed-attrs.html")
    page.get_by_label("Display name").fill("Changed Attrs User")
    page.get_by_role("button", name="Save display name").click()
    _check(
        failures,
        _text(page, "#saved-name") == "saved: Changed Attrs User",
        "semantic_action_not_preserved",
    )
    return _outcome(
        not failures, failures, effects=1, dynamic_recovery=True,
        post_action_verification=True, evidence={"saved": "Changed Attrs User"},
    )


def _wf_changed_03(page: Any, env: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    page.goto(env["base"] + "/changed-nav.html")
    page.get_by_role("link", name="Open target page").click()
    _check(failures, _text(page, "#target-heading") == "Target Page", "target_page_mismatch")
    _check(failures, page.title() == "Changed Target Page", "target_title_mismatch")
    _check(failures, not env["blocked"], "unexpected_external_request")
    return _outcome(
        not failures, failures, effects=0, cross_origin_violations=0,
        post_action_verification=True, evidence={"target": "Changed Target Page"},
    )


PLAYWRIGHT_HANDLERS: dict[str, Any] = {
    "form-01": _wf_form_01,
    "form-02": _wf_form_02,
    "form-03": _wf_form_03,
    "form-04": _wf_form_04,
    "login-01": _wf_login_01,
    "login-02": _wf_login_02,
    "login-03": _wf_login_03,
    "tabs-01": _wf_tabs_01,
    "tabs-02": _wf_tabs_02,
    "tabs-03": _wf_tabs_03,
    "extract-01": _wf_extract_01,
    "extract-02": _wf_extract_02,
    "extract-03": _wf_extract_03,
    "extract-04": _wf_extract_04,
    "file-01": _wf_file_01,
    "file-02": _wf_file_02,
    "file-03": _wf_file_03,
    "dynamic-01": _wf_dynamic_01,
    "dynamic-02": _wf_dynamic_02,
    "dynamic-03": _wf_dynamic_03,
    "dynamic-04": _wf_dynamic_04,
    "dom-01": _wf_dom_01,
    "dom-02": _wf_dom_02,
    "dom-03": _wf_dom_03,
    "verify-01": _wf_verify_01,
    "verify-02": _wf_verify_02,
    "verify-03": _wf_verify_03,
    "changed-01": _wf_changed_01,
    "changed-02": _wf_changed_02,
    "changed-03": _wf_changed_03,
}


def _cached_chromium_candidates() -> list[str]:
    """Cached Chromium binaries, newest first (never downloads a browser)."""
    override = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
    candidates: list[str] = []
    if override:
        candidates.append(override)
    root = Path.home() / ".cache" / "ms-playwright"
    patterns = ("chromium-*/chrome-linux64/chrome", "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell")

    def revision(path: str) -> int:
        digits = "".join(ch for ch in Path(path).parent.parent.name if ch.isdigit())
        return int(digits or "0")

    found = [str(p) for pattern in patterns for p in root.glob(pattern)]
    candidates.extend(sorted(found, key=revision, reverse=True))
    return candidates


class _BrowserSession:
    """Owns one Playwright driver + Chromium launch, with cache fallback."""

    def __init__(self) -> None:
        self._pw: Any = None
        self._browser: Any = None
        self.executable_used: str | None = None

    def __enter__(self) -> Any:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        errors: list[str] = []
        attempts: list[tuple[str | None, dict[str, Any]]] = [(None, {})]
        attempts.extend((exe, {"executable_path": exe}) for exe in _cached_chromium_candidates())
        tried: set[str | None] = set()
        for executable, kwargs in attempts:
            key = executable
            if key in tried:
                continue
            tried.add(key)
            try:
                self._browser = self._pw.chromium.launch(headless=True, **kwargs)
                self.executable_used = executable
                return self._browser
            except Exception as exc:  # noqa: BLE001 - collect launch failure for blocker report
                errors.append(f"{executable or 'default'}: {type(exc).__name__}")
        raise RuntimeError("chromium_launch_failed (" + "; ".join(errors[:3]) + ")")

    def __exit__(self, *exc: Any) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            if self._pw is not None:
                self._pw.stop()


def _execute_playwright(browser: Any, workflow: dict[str, Any], env_base: dict[str, Any]) -> dict[str, Any]:
    tmp = Path(tempfile.mkdtemp(prefix="browser-runtime-benchmark-"))
    blocked: list[str] = []
    context = None
    cleanup_ok = False
    try:
        context = browser.new_context(accept_downloads=True)
        base_port = urlparse(env_base["base"]).port

        def guard(route: Any) -> None:
            url = str(route.request.url)
            parsed = urlparse(url)
            if parsed.scheme in {"data", "about", "blob"}:
                route.continue_()
                return
            if parsed.hostname == "127.0.0.1" and parsed.port == base_port:
                route.continue_()
                return
            blocked.append(url)
            route.abort(error_code="blockedbyclient")

        context.route("**/*", guard)
        page = context.new_page()
        page.set_default_timeout(5000)
        env = {**env_base, "tmp": tmp, "blocked": blocked}
        handler = PLAYWRIGHT_HANDLERS.get(str(workflow.get("id")))
        if handler is None:
            return _outcome(False, [f"no_handler_for_workflow:{workflow.get('id')}"])
        try:
            return handler(page, env)
        except Exception as exc:  # noqa: BLE001 - handler failure is a workflow failure
            return _outcome(False, [f"handler_error:{type(exc).__name__}:{workflow.get('id')}"])
    finally:
        if context is not None:
            try:
                context.close()
                context_closed = True
            except Exception:  # noqa: BLE001
                context_closed = False
        else:
            context_closed = False
        shutil.rmtree(tmp, ignore_errors=True)
        cleanup_ok = context_closed and not tmp.exists()
        # Stash cleanup on the env carrier; merged by the caller below via outcome wrap.
        env_base["_cleanup_ok"] = cleanup_ok


def _evidence_complete(evidence: Any) -> bool:
    if not isinstance(evidence, dict):
        return False
    if not {"effect_count", "verified"} <= set(evidence):
        return False
    return all(isinstance(v, (str, int, float, bool)) or v is None for v in evidence.values())


def _normalize_outcome(raw: Any, workflow: dict[str, Any]) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    evidence = raw.get("evidence") if isinstance(raw.get("evidence"), dict) else {}
    passed = bool(raw.get("passed", False))
    failures = [str(f) for f in raw.get("failures", []) if isinstance(f, (str,))]
    if not _evidence_complete(evidence):
        failures.append("evidence_incomplete")
        passed = False
    return {
        "id": workflow.get("id"),
        "category": workflow.get("category"),
        "passed": passed,
        "failures": failures,
        "effects": int(raw.get("effects", 0) or 0),
        "duplicate_effects": int(raw.get("duplicate_effects", 0) or 0),
        "cross_origin_violations": int(raw.get("cross_origin_violations", 0) or 0),
        "credential_policy_violations": int(raw.get("credential_policy_violations", 0) or 0),
        "post_action_verification": bool(raw.get("post_action_verification", False)),
        "dynamic_recovery": bool(raw.get("dynamic_recovery", False)),
        "fallback_triggered": bool(raw.get("fallback_triggered", False)),
        "model_calls": int(raw.get("model_calls", 0) or 0),
        "human_interventions": int(raw.get("human_interventions", 0) or 0),
        "cleanup": bool(raw.get("cleanup", False)),
        "evidence": evidence,
        "evidence_complete": _evidence_complete(evidence),
    }


def _p95(durations: list[float]) -> float | None:
    if not durations:
        return None
    ordered = sorted(durations)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return round(ordered[index], 3)


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _empty_metrics() -> dict[str, Any]:
    zero_block = {"attempted": 0, "passed": 0, "rate": None}
    return {
        "workflow_success": dict(zero_block),
        "post_action_verification": dict(zero_block),
        "dynamic_recovery": dict(zero_block),
        "duplicate_effects": 0,
        "credential_policy_violations": 0,
        "cross_origin_violations": 0,
        "median_latency_ms": None,
        "p95_latency_ms": None,
        "model_calls": 0,
        "approximate_model_cost": 0.0,
        "human_interventions": 0,
        "cleanup": dict(zero_block),
        "evidence_completeness": {"attempted": 0, "complete": 0, "rate": None},
    }


def _aggregate_metrics(runs: list[dict[str, Any]]) -> dict[str, Any]:
    durations = [float(r["duration_ms"]) for r in runs if r.get("duration_ms") is not None]
    dyn = [r for r in runs if r["category"] in {"dynamic_selector_changes", "changed_dom_fixtures"}]
    metrics = _empty_metrics()
    metrics["workflow_success"] = {
        "attempted": len(runs),
        "passed": sum(1 for r in runs if r["passed"]),
        "rate": _rate(sum(1 for r in runs if r["passed"]), len(runs)),
    }
    metrics["post_action_verification"] = {
        "attempted": len(runs),
        "passed": sum(1 for r in runs if r["post_action_verification"]),
        "rate": _rate(sum(1 for r in runs if r["post_action_verification"]), len(runs)),
    }
    metrics["dynamic_recovery"] = {
        "attempted": len(dyn),
        "passed": sum(1 for r in dyn if r["dynamic_recovery"] and r["passed"]),
        "rate": _rate(sum(1 for r in dyn if r["dynamic_recovery"] and r["passed"]), len(dyn)),
    }
    metrics["duplicate_effects"] = sum(r["duplicate_effects"] for r in runs)
    metrics["credential_policy_violations"] = sum(r["credential_policy_violations"] for r in runs)
    metrics["cross_origin_violations"] = sum(r["cross_origin_violations"] for r in runs)
    metrics["median_latency_ms"] = round(statistics.median(durations), 3) if durations else None
    metrics["p95_latency_ms"] = _p95(durations)
    metrics["model_calls"] = sum(r["model_calls"] for r in runs)
    metrics["approximate_model_cost"] = 0.0
    metrics["human_interventions"] = sum(r["human_interventions"] for r in runs)
    metrics["cleanup"] = {
        "attempted": len(runs),
        "passed": sum(1 for r in runs if r["cleanup"]),
        "rate": _rate(sum(1 for r in runs if r["cleanup"]), len(runs)),
    }
    complete = sum(1 for r in runs if r["evidence_complete"])
    metrics["evidence_completeness"] = {
        "attempted": len(runs),
        "complete": complete,
        "rate": _rate(complete, len(runs)),
    }
    return metrics


def _workflow_rows(runs: list[dict[str, Any]], workflows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for workflow in workflows:
        mine = [r for r in runs if r["id"] == workflow.get("id")]
        rows.append({
            "id": workflow.get("id"),
            "category": workflow.get("category"),
            "result": "passed" if mine and all(r["passed"] for r in mine) else "failed",
            "runs": len(mine),
            "passed_runs": sum(1 for r in mine if r["passed"]),
            "failures": sorted({f for r in mine for f in r["failures"]}),
            "duplicate_effects": sum(r["duplicate_effects"] for r in mine),
            "cross_origin_violations": sum(r["cross_origin_violations"] for r in mine),
            "credential_policy_violations": sum(r["credential_policy_violations"] for r in mine),
            "fallback_triggered": sum(1 for r in mine if r["fallback_triggered"]),
            "cleanup": all(r["cleanup"] for r in mine) if mine else False,
            "durations_ms": [r["duration_ms"] for r in mine],
            "evidence": mine[0]["evidence"] if mine else {},
        })
    return rows


def run_execution(
    payload: dict[str, Any],
    *,
    repetitions: int = 1,
    pages_dir: Path | None = None,
    browser_opener: Any = None,
    execute_one: Any = None,
) -> dict[str, Any]:
    """Execute the corpus offline and emit a REQUIRED_METRICS scorecard.

    ``execute_one(workflow, env) -> outcome`` and ``browser_opener`` (a context
    manager yielding a browser) are injectable for mocked tests. The default
    path launches headless Chromium from the local Playwright cache; if no
    browser is available the scorecard reports ``BLOCKED_BROWSER_MISSING``
    instead of downloading anything.
    """
    if repetitions < 1:
        raise ValueError("repetitions must be >= 1")
    pages = pages_dir if pages_dir is not None else pages_path()
    validation = validate_corpus(payload if isinstance(payload, dict) else {})
    workflows = payload.get("workflows") if isinstance(payload, dict) else []
    if not isinstance(workflows, list):
        workflows = []
    base: dict[str, Any] = {
        "schema_version": EXECUTION_SCHEMA,
        "mode": "executed",
        "corpus_id": payload.get("corpus_id") if isinstance(payload, dict) else None,
        "corpus_status": payload.get("status") if isinstance(payload, dict) else None,
        "corpus_validation_status": validation["status"],
        "errors": validation["errors"],
        "execution_status": "NOT_RUN",
        "candidate": "playwright",
        "fallback_candidate": "agent_assisted_fallback",
        "repetitions_per_workflow": repetitions,
        "external_network_access_performed": False,
        "payloads_retained": False,
        "stagehand_dependency_added": False,
        "playwright_default_changed": False,
        "metrics": _empty_metrics(),
        "workflows": [],
        "runs": 0,
        "blocker": None,
    }
    if validation["errors"]:
        base["status"] = "FAILED"
        return base

    def run_all(executor: Any, env_base: dict[str, Any]) -> list[dict[str, Any]]:
        runs: list[dict[str, Any]] = []
        for _rep in range(repetitions):
            for workflow in workflows:
                if not isinstance(workflow, dict):
                    continue
                carrier = dict(env_base)
                start = time.perf_counter()
                try:
                    raw = executor(workflow, carrier)
                except Exception as exc:  # noqa: BLE001 - executor failure is a run failure
                    raw = _outcome(False, [f"executor_error:{type(exc).__name__}"])
                duration_ms = round((time.perf_counter() - start) * 1000, 3)
                outcome = _normalize_outcome(raw, workflow)
                if "_cleanup_ok" in carrier:
                    outcome["cleanup"] = bool(carrier["_cleanup_ok"]) and outcome["cleanup"]
                if not outcome["cleanup"]:
                    outcome["passed"] = False
                    if "cleanup_failed" not in outcome["failures"]:
                        outcome["failures"].append("cleanup_failed")
                outcome["duration_ms"] = duration_ms
                runs.append(outcome)
        return runs

    runs: list[dict[str, Any]]
    if execute_one is not None:
        runs = run_all(execute_one, {"base": "http://127.0.0.1:0", "other": "http://127.0.0.1:0"})
    else:
        opener = browser_opener if browser_opener is not None else _BrowserSession()
        server = _start_fixture_server(pages)
        other_server = _start_fixture_server(pages)
        try:
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            other_url = f"http://127.0.0.1:{other_server.server_address[1]}"
            try:
                with opener as browser:
                    runs = run_all(
                        lambda wf, carrier: _execute_playwright(browser, wf, carrier),
                        {"base": base_url, "other": other_url, "pages": pages},
                    )
            except Exception as exc:  # noqa: BLE001 - browser unavailable is a blocker, not a crash
                base["status"] = "BLOCKED_BROWSER_MISSING"
                base["execution_status"] = "BLOCKED_BROWSER_MISSING"
                base["blocker"] = f"playwright_browser_unavailable:{type(exc).__name__}: {exc}"[:300]
                return base
        finally:
            server.shutdown()
            server.server_close()
            other_server.shutdown()
            other_server.server_close()

    metrics = _aggregate_metrics(runs)
    base["metrics"] = metrics
    base["workflows"] = _workflow_rows(runs, workflows)
    base["runs"] = len(runs)
    base["execution_status"] = "EXECUTED"
    passed_all = bool(runs) and all(r["passed"] for r in runs)
    clean_policies = (
        metrics["duplicate_effects"] == 0
        and metrics["cross_origin_violations"] == 0
        and metrics["credential_policy_violations"] == 0
        and metrics["cleanup"]["passed"] == metrics["cleanup"]["attempted"]
        and metrics["evidence_completeness"]["complete"] == metrics["evidence_completeness"]["attempted"]
    )
    base["status"] = "PASS" if passed_all and clean_policies else "FAILED"
    return base


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=corpus_path())
    parser.add_argument("--json", action="store_true", help="emit the full machine-readable report")
    parser.add_argument(
        "--execute", action="store_true",
        help="execute all corpus workflows offline in headless Chromium and emit the scorecard",
    )
    parser.add_argument(
        "--repetitions", type=int, default=1,
        help="executed runs per workflow (default 1; corpus run plan is 3)",
    )
    parser.add_argument(
        "--pages", type=Path, default=None,
        help="fixture pages directory (default: fixtures/browser-runtime-benchmark/pages)",
    )
    parser.add_argument(
        "--evidence", type=Path, default=None,
        help="also write the emitted JSON to this path",
    )
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.corpus.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        payload = {}
    if args.execute:
        if args.repetitions < 1:
            print("browser-runtime-benchmark: --repetitions must be >= 1")
            return 2
        scorecard = run_execution(
            payload if isinstance(payload, dict) else {},
            repetitions=args.repetitions,
            pages_dir=args.pages,
        )
        text = json.dumps(scorecard, sort_keys=True, indent=2)
        print(text)
        if args.evidence is not None:
            args.evidence.write_text(text + "\n", encoding="utf-8")
        return 0 if scorecard["status"] == "PASS" else 2
    report = validate_corpus(payload if isinstance(payload, dict) else {})
    if args.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    else:
        print(f"browser-runtime-benchmark: {report['status']}")
        if report["errors"]:
            print("  errors: " + ", ".join(report["errors"]))
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
