"""Tests for the security-finding review register contract."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "check_security_scan_review.py"
SCAN = SCRIPT.parents[1] / "docs" / "provenance" / "security_scan_evidence.yaml"
REVIEW = SCRIPT.parents[1] / "docs" / "provenance" / "security_scan_review.yaml"


def _load_module():
    spec = importlib.util.spec_from_file_location("check_security_scan_review", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_current_review_register_reflects_operator_acceptance_without_waiver() -> None:
    module = _load_module()
    report = module.inspect(SCAN, REVIEW)

    assert report["status"] == "pass", report["errors"]
    assert report["scan_count"] == 19
    assert report["active_scan_count"] == 8
    assert report["historical_scan_count"] == 11
    assert report["finding_count"] == 415
    assert "historical_finding_count" not in report
    assert report["engine_warning_count"] == 12
    assert report["review_required_count"] == 0
    assert report["technical_gate_status"] == "passed"
    assert report["licence_metadata_is_gate"] is False
    assert report["reviews"][0]["status"] == "resolved"
    assert report["latest_reproduction"]["finding_count"] == 415
    assert report["latest_reproduction"]["scanner_error_count"] == 12
    assert report["latest_reproduction"]["technical_gate_status"] == "blocked"


def test_operator_acceptance_artifact_is_linked_and_preserves_no_release_boundary() -> None:
    module = _load_module()
    report = module.inspect(SCAN, REVIEW)
    review_document = yaml.safe_load(REVIEW.read_text(encoding="utf-8"))
    review = next(
        row
        for row in review_document["reviews"]
        if row["id"] == "opencode-1.19.6-semgrep-2026-12-29-review"
    )
    artifact_path = module.REPO_ROOT / review["finding_review_ref"]
    artifact = artifact_path.read_text(encoding="utf-8")

    assert report["status"] == "pass", report["errors"]
    assert report["technical_gate_status"] == "passed"
    assert report["latest_reproduction"]["technical_gate_status"] == "blocked"
    assert review["status"] == "resolved"
    assert review["gate_status"] == "passed"
    assert review["finding_disposition"] == "accepted_by_operator"
    assert "accept residual risk" in artifact
    assert "NO-RELEASE unchanged" in artifact
    assert "2027-03-31" in artifact


def test_finding_review_artifact_hash_is_enforced(tmp_path: Path) -> None:
    module = _load_module()
    review_document = yaml.safe_load(REVIEW.read_text(encoding="utf-8"))
    review = next(
        row
        for row in review_document["reviews"]
        if row["id"] == "opencode-1.19.6-semgrep-2026-12-29-review"
    )
    review["finding_review_sha256"] = "0" * 64
    review_path = tmp_path / "review.yaml"
    review_path.write_text(yaml.safe_dump(review_document, sort_keys=False), encoding="utf-8")

    report = module.inspect(SCAN, review_path)

    assert report["status"] == "fail"
    assert any("finding_review_sha256 does not match" in error for error in report["errors"])


def test_zero_finding_scanner_has_explicit_passed_review() -> None:
    module = _load_module()
    scan_document = yaml.safe_load(SCAN.read_text(encoding="utf-8"))
    review_document = yaml.safe_load(REVIEW.read_text(encoding="utf-8"))
    scan = next(
        row
        for row in scan_document["scans"]
        if row["scanner"] == "skillspector"
        and row.get("remediation_input") is not False
        and row.get("finding_count") == 0
    )
    review = next(row for row in review_document["reviews"] if row["scan_ref"].endswith("#" + scan["id"]))

    assert scan["status"] == "passed"
    assert scan["finding_count"] == 0
    assert scan["rule_counts"] == {}
    assert review["status"] == "resolved"
    assert review["gate_status"] == "passed"
    assert review["finding_disposition"] == "no_findings"
    assert review["rule_groups"] == []
    assert module.inspect(SCAN, REVIEW)["status"] == "pass"


def test_unreproducible_historical_scan_rejects_scalar_counts(tmp_path: Path) -> None:
    module = _load_module()
    scans = yaml.safe_load(SCAN.read_text(encoding="utf-8"))
    historical = next(row for row in scans["scans"] if row.get("historical_only") is True)
    historical["finding_count"] = 316
    scan_path = tmp_path / "security-scan-evidence.yaml"
    scan_path.write_text(yaml.safe_dump(scans, sort_keys=False), encoding="utf-8")

    report = module.inspect(scan_path, REVIEW)

    assert report["status"] == "fail"
    assert any(
        "unreproducible historical evidence must not supply finding_count" in error
        for error in report["errors"]
    )


def test_review_register_requires_latest_reproduction(tmp_path: Path) -> None:
    module = _load_module()
    review = yaml.safe_load(REVIEW.read_text(encoding="utf-8"))
    review.pop("latest_reproduction", None)
    review_path = tmp_path / "review.yaml"
    review_path.write_text(yaml.safe_dump(review, sort_keys=False), encoding="utf-8")

    report = module.inspect(SCAN, review_path)

    assert report["status"] == "fail"
    assert any("latest_reproduction" in error for error in report["errors"])


def test_review_register_rejects_unassigned_rule(tmp_path: Path) -> None:
    module = _load_module()
    review = yaml.safe_load(REVIEW.read_text(encoding="utf-8"))
    review["reviews"][0]["rule_groups"][0]["rules"] = []
    review_path = tmp_path / "review.yaml"
    review_path.write_text(yaml.safe_dump(review, sort_keys=False), encoding="utf-8")

    report = module.inspect(SCAN, review_path)

    assert report["status"] == "fail"
    assert any("rules must be a non-empty list" in error for error in report["errors"])


def test_review_register_rejects_finding_count_drift(tmp_path: Path) -> None:
    module = _load_module()
    review = yaml.safe_load(REVIEW.read_text(encoding="utf-8"))
    review["reviews"][0]["rule_groups"][0]["finding_count"] = 260
    review_path = tmp_path / "review.yaml"
    review_path.write_text(yaml.safe_dump(review, sort_keys=False), encoding="utf-8")

    report = module.inspect(SCAN, review_path)

    assert report["status"] == "fail"
    assert any("disagrees with mapped rules" in error for error in report["errors"])
