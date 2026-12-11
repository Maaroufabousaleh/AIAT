"""Generic (v3) source-bound scan validation for externally-backed workers."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from mas_core.worker_registry.source_bound_security_scan import (
    FIRST_PARTY_SEMGREP_CONFIG_SHA256,
    FIRST_PARTY_WORKER_ID,
    GENERIC_SOURCE_BOUND_SCAN_SCHEMA,
    PINNED_SCANNERS,
    finalize_source_bound_scan_report,
    generic_worker_identity_is_valid,
    source_bound_security_scan_is_valid,
    source_bound_security_scan_report_integrity_is_valid,
    source_bound_security_scan_required,
    source_snapshot_sha256,
    worker_source_scan_eligible,
)

WORKER_ID = "11111111-1111-4111-8111-111111111111"
REPO = "https://github.com/anomalyco/opencode"
MANIFEST_SHA = "a" * 64


def _worker(**overrides):
    worker = {
        "id": WORKER_ID,
        "name": "coding_worker",
        "source_repo": REPO,
        "version_pin": "1.17.13",
    }
    worker.update(overrides)
    return worker


def _provenance(report=None, **overrides):
    provenance = {
        "canonical_source_repository": REPO,
        "source_provider": "github",
        "exact_release": "1.17.13",
        "transport_type": "opencode",
        "security_scan_status": "passed",
    }
    if report is not None:
        provenance["source_bound_security_scan"] = report
    provenance.update(overrides)
    return provenance


def _report(worker_id: str = WORKER_ID, **overrides):
    source_dir = "/tmp/aiat-worker-security-scan-test/source"
    config_path = "/tmp/aiat-worker-security-scan-test/semgrep-default.yml"
    semgrep = PINNED_SCANNERS["semgrep"]
    trufflehog = PINNED_SCANNERS["trufflehog"]
    scanners = [
        {
            "name": "semgrep",
            "version": semgrep["version"],
            "version_argv": [semgrep["executable"], "--version"],
            "version_output_sha256": "a" * 64,
            "argv": [
                semgrep["executable"],
                "scan",
                "--config",
                config_path,
                "--json",
                "--metrics=off",
                "--disable-version-check",
                "--no-git-ignore",
                "--quiet",
                source_dir,
            ],
            "exit_code": 0,
            "status": "pass",
            "finding_count": 0,
            "scanner_error_count": 0,
            "scanner_errors": [],
            "findings": [],
            "stdout_bytes": 0,
            "stderr_bytes": 0,
            "result_sha256": "b" * 64,
            "stderr_sha256": "c" * 64,
        },
        {
            "name": "trufflehog",
            "version": trufflehog["version"],
            "version_argv": [trufflehog["executable"], "--version"],
            "version_output_sha256": "d" * 64,
            "argv": [
                trufflehog["executable"],
                "filesystem",
                "--json",
                "--no-update",
                "--no-verification",
                "--log-level=-1",
                source_dir,
            ],
            "exit_code": 0,
            "status": "pass",
            "finding_count": 0,
            "scanner_error_count": 0,
            "scanner_errors": [],
            "findings": [],
            "stdout_bytes": 0,
            "stderr_bytes": 0,
            "result_sha256": "e" * 64,
            "stderr_sha256": "f" * 64,
        },
    ]
    source_files = [{"path": "workers/coding_worker.yaml", "sha256": MANIFEST_SHA}]
    candidate = {
        "worker_registry_id": worker_id,
        "manifest_worker_id": "coding_worker",
        "source_repository": REPO,
        "version_pin": "1.17.13",
        "source_snapshot_sha256": source_snapshot_sha256(source_files),
    }
    payload = {
        "schema_version": GENERIC_SOURCE_BOUND_SCAN_SCHEMA,
        "status": "passed",
        "finding_review_status": "not_required",
        "worker_registry_id": worker_id,
        "candidate": candidate,
        "manifest_sha256": MANIFEST_SHA,
        "source_files": source_files,
        "semgrep_config_path": config_path,
        "semgrep_config_source_path": "/app/semgrep-default.yml",
        "semgrep_config_sha256": FIRST_PARTY_SEMGREP_CONFIG_SHA256,
        "semgrep_config_snapshot_mode": "0444",
        "scanner_network_isolation": "not_enforced_by_scanner_process",
        "scan_started_at": "2026-12-10T00:00:00+00:00",
        "scan_completed_at": "2026-12-10T00:00:01+00:00",
        "scanner_source_dir": source_dir,
        "scanners": scanners,
        "finding_count": 0,
        "scanner_error_count": 0,
    }
    payload.update(overrides)
    return finalize_source_bound_scan_report(payload)


def test_valid_generic_report_passes_full_gate():
    report = _report()
    assert source_bound_security_scan_is_valid(
        report,
        expected_worker_id=WORKER_ID,
        provenance=_provenance(report),
        current_worker=_worker(),
    )


def test_generic_report_replay_against_other_worker_fails():
    report = _report()
    other = "22222222-2222-4222-8222-222222222222"
    assert not source_bound_security_scan_is_valid(
        report,
        expected_worker_id=other,
        provenance=_provenance(report),
        current_worker=_worker(id=other),
    )
    assert not generic_worker_identity_is_valid(
        _worker(id=other), report, expected_worker_id=other
    )


def test_generic_report_rejects_first_party_identity():
    report = _report()
    report["candidate"] = {
        **report["candidate"],
        "manifest_worker_id": FIRST_PARTY_WORKER_ID,
    }
    report = finalize_source_bound_scan_report(report)
    assert not source_bound_security_scan_report_integrity_is_valid(
        report,
        expected_worker_id=WORKER_ID,
        provenance=_provenance(report),
        current_worker=_worker(),
    )


def test_generic_report_snapshot_tamper_fails_integrity():
    report = _report()
    report["source_files"] = [
        {"path": "workers/coding_worker.yaml", "sha256": "b" * 64}
    ]
    report = finalize_source_bound_scan_report(report)
    assert not source_bound_security_scan_report_integrity_is_valid(
        report,
        expected_worker_id=WORKER_ID,
        provenance=_provenance(report),
        current_worker=_worker(),
    )


def test_generic_findings_report_is_integrity_valid_but_not_passing():
    report = _report()
    semgrep_row = {**report["scanners"][0]}
    semgrep_row["status"] = "findings_review_required"
    semgrep_row["exit_code"] = 1
    semgrep_row["finding_count"] = 1
    semgrep_row["total"] = 1
    semgrep_row["findings"] = [
        {
            "finding_id": "c" * 64,
            "path": "workers/coding_worker.yaml",
            "rule_id": "example.rule",
            "line": 3,
            "severity": "WARNING",
        }
    ]
    report = finalize_source_bound_scan_report(
        {
            **report,
            "status": "findings_review_required",
            "finding_review_status": "requires_human_review",
            "finding_count": 1,
            "scanners": [semgrep_row, report["scanners"][1]],
        }
    )
    assert source_bound_security_scan_report_integrity_is_valid(
        report,
        expected_worker_id=WORKER_ID,
        provenance=_provenance(report),
        current_worker=_worker(),
    )
    assert not source_bound_security_scan_is_valid(
        report,
        expected_worker_id=WORKER_ID,
        provenance=_provenance(report),
        current_worker=_worker(),
    )


def test_eligibility_and_required_predicates():
    assert worker_source_scan_eligible(_worker(), _provenance())
    assert source_bound_security_scan_required(_provenance(), worker=_worker())
    # No exact pin -> not eligible, no scan requirement imposed.
    unpinned = _provenance(
        exact_release=None, commit_sha=None, package_version=None, oci_image_digest=None
    )
    assert not worker_source_scan_eligible(_worker(), unpinned)
    assert not source_bound_security_scan_required(unpinned, worker=_worker())
    # Deterministic worker never downgrades to the generic schema.
    first_party = _worker(name=FIRST_PARTY_WORKER_ID)
    assert not worker_source_scan_eligible(first_party, _provenance())
    assert source_bound_security_scan_required(_provenance(), worker=first_party)


@pytest.mark.parametrize("worker", [_worker(name=""), _worker(name="../evil")])
def test_eligibility_rejects_unsafe_names(worker):
    assert not worker_source_scan_eligible(worker, _provenance())


def test_pinned_semgrep_config_covers_generic_snapshots():
    """Regression: Python-only rules never target YAML snapshots.

    Semgrep reported ``paths.scanned == []`` for workers/coding_worker.yaml,
    so the generic runner produced a blocked report that persistence
    rejected as SECURITY_SCAN_REPORT_INVALID. The pinned config must carry
    generic-language rules (which target every file) and its hash must
    match the FIRST_PARTY_SEMGREP_CONFIG_SHA256 pin exactly.
    """
    config_path = (
        Path(__file__).resolve().parents[3]
        / "apps/tool-service/tool_service/semgrep-default.yml"
    )
    payload = config_path.read_bytes()
    assert hashlib.sha256(payload).hexdigest() == FIRST_PARTY_SEMGREP_CONFIG_SHA256
    assert b"- generic" in payload
