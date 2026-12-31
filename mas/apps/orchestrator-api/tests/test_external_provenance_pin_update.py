"""Operator-only, evidence-bound external provenance pin updates."""

from __future__ import annotations

import hashlib
import json
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest

WORKER_ID = UUID("00000000-0000-4000-a000-0000000000c1")
REPO = "https://github.com/anomalyco/opencode"
OLD_PIN = "1.17.13"
NEW_PIN = "1.19.6"
COMMIT_SHA = "b" * 40
MANIFEST_SHA = "a" * 64


def _worker(**overrides):
    worker = {
        "id": WORKER_ID,
        "name": "coding_worker",
        "status": "INACTIVE",
        "source_repo": REPO,
        "version_pin": NEW_PIN,
        "adapter_config": {},
    }
    worker.update(overrides)
    return worker


def _provenance(**overrides):
    provenance = {
        "id": uuid4(),
        "worker_id": WORKER_ID,
        "canonical_source_repository": REPO,
        "source_provider": "github",
        "exact_release": OLD_PIN,
        "commit_sha": None,
        "package_version": "1.17.13",
        "oci_image_digest": None,
        "dependency_lock_hash": "old-lock",
        "protocol_api_version": "aiat.worker.v1",
        "adapter_version": "1.0.0",
        "transport_type": "opencode",
        "runtime_fingerprint": "old-runtime",
        "license_id": "MIT",
        "redistribution_status": "approved",
        "security_scan_status": "findings_review_required",
        "provenance_hash": "a" * 64,
    }
    provenance.update(overrides)
    return provenance


def _steward(**overrides):
    steward = {
        "id": uuid4(),
        "worker_id": WORKER_ID,
        "status": "READY",
        "metadata": {
            "seeded_from_manifest": "coding_worker",
            "source_repository": REPO,
            "version_pin": OLD_PIN,
            "source_provenance_extra": {
                "source_bound_security_scan": {
                    "schema_version": "aiat.worker-source-security-scan.v3",
                    "status": "findings_review_required",
                },
                "source_bound_security_scan_status": "findings_review_required",
                "source_bound_security_scan_history": [{"status": "findings_review_required"}],
                "security_scan_evidence_ref": "old-ref",
                "future_metadata": "preserved",
            },
        },
    }
    steward.update(overrides)
    return steward


def _storage(*, worker=None, provenance=None, steward=None):
    worker = worker if worker is not None else _worker()
    provenance = provenance if provenance is not None else _provenance()
    steward = steward if steward is not None else _steward()
    storage = MagicMock()
    storage.get_worker = AsyncMock(return_value=worker)
    storage.get_external_provenance_by_worker = AsyncMock(return_value=provenance)
    storage.get_steward_by_worker = AsyncMock(return_value=steward)
    storage.update_worker_status = AsyncMock()
    storage.update_worker_config = AsyncMock()

    async def create_external_provenance(*, worker_id, provenance, provenance_hash):
        return {
            **provenance,
            "id": provenance.get("id") or uuid4(),
            "worker_id": worker_id,
            "provenance_hash": provenance_hash,
        }

    async def update_steward(steward_id, *, metadata=None):
        if metadata is not None:
            steward["metadata"] = metadata
        return {**steward, "id": steward_id}

    storage.create_external_provenance = AsyncMock(side_effect=create_external_provenance)
    storage.update_steward = AsyncMock(side_effect=update_steward)
    return storage, worker, provenance, steward


@pytest.mark.anyio
async def test_operator_re_pins_inactive_external_worker_and_resets_scan(
    client, monkeypatch
) -> None:
    from orchestrator_api import main

    storage, _worker_row, _provenance_row, steward = _storage()
    monkeypatch.setattr(main, "_storage", lambda: storage)
    cached = object()
    main._worker_steward_runtimes[str(WORKER_ID)] = cached
    try:
        response = await client.post(
            f"/capabilities/workers/{WORKER_ID}/steward/provenance",
            headers={"X-API-Key": "test-operator-key"},
            json={
                "source_repo": REPO,
                "exact_release": NEW_PIN,
                "commit_sha": COMMIT_SHA,
                "security_scan_status": "passed",
            },
        )
    finally:
        main._worker_steward_runtimes.pop(str(WORKER_ID), None)

    assert response.status_code == 200
    payload = response.json()
    provenance = payload["provenance"]
    assert provenance["canonical_source_repository"] == REPO
    assert provenance["exact_release"] == NEW_PIN
    assert provenance["commit_sha"] == COMMIT_SHA
    # Old-pin identity evidence must not be carried into the new release.
    assert provenance["package_version"] is None
    assert provenance["dependency_lock_hash"] is None
    assert provenance["runtime_fingerprint"] is None
    assert provenance["security_scan_status"] == "pending"
    assert payload["security_scan_status"] == "pending"
    assert payload["scan_evidence_cleared"] is True
    assert payload["provenance_hash"] == provenance["provenance_hash"]
    assert payload["provenance_hash"] != _provenance_row["provenance_hash"]
    assert str(WORKER_ID) not in main._worker_steward_runtimes

    storage.create_external_provenance.assert_awaited_once()
    stored_kwargs = storage.create_external_provenance.await_args.kwargs
    assert stored_kwargs["worker_id"] == WORKER_ID
    assert stored_kwargs["provenance"]["exact_release"] == NEW_PIN
    assert stored_kwargs["provenance"]["security_scan_status"] == "pending"
    canonical = json.dumps(
        stored_kwargs["provenance"], sort_keys=True, separators=(",", ":")
    ).encode()
    assert stored_kwargs["provenance_hash"] == hashlib.sha256(canonical).hexdigest()

    storage.update_steward.assert_awaited_once()
    metadata = steward["metadata"]
    assert metadata["version_pin"] == NEW_PIN
    assert metadata["source_repository"] == REPO
    extra = metadata["source_provenance_extra"]
    assert "source_bound_security_scan" not in extra
    assert "source_bound_security_scan_status" not in extra
    assert "source_bound_security_scan_history" not in extra
    assert "security_scan_evidence_ref" not in extra
    assert extra["future_metadata"] == "preserved"
    storage.update_worker_status.assert_not_awaited()
    storage.update_worker_config.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("env_name", "api_key"),
    [
        ("AIAT_WORKER_API_KEY", "test-worker-key"),
        ("AIAT_CEO_API_KEY", "test-ceo-key"),
    ],
)
async def test_re_pin_rejects_non_operator_credentials(
    client, monkeypatch, env_name, api_key
) -> None:
    from orchestrator_api import main

    monkeypatch.setenv(env_name, api_key)
    storage, _worker_row, _provenance_row, _steward_row = _storage()
    monkeypatch.setattr(main, "_storage", lambda: storage)

    response = await client.post(
        f"/capabilities/workers/{WORKER_ID}/steward/provenance",
        headers={"X-API-Key": api_key},
        json={"exact_release": NEW_PIN, "commit_sha": COMMIT_SHA},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "canonical mutation requires an operator credential"
    storage.get_worker.assert_not_awaited()
    storage.update_steward.assert_not_awaited()
    storage.create_external_provenance.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize("status", ["ACTIVE", "DRAINING"])
async def test_re_pin_requires_inactive_worker(client, monkeypatch, status) -> None:
    from orchestrator_api import main

    storage, _worker_row, _provenance_row, _steward_row = _storage(worker=_worker(status=status))
    monkeypatch.setattr(main, "_storage", lambda: storage)

    response = await client.post(
        f"/capabilities/workers/{WORKER_ID}/steward/provenance",
        headers={"X-API-Key": "test-operator-key"},
        json={"exact_release": NEW_PIN, "commit_sha": COMMIT_SHA},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "PIN_CHANGE_REQUIRES_INACTIVE_WORKER"
    storage.update_steward.assert_not_awaited()
    storage.create_external_provenance.assert_not_awaited()


@pytest.mark.anyio
async def test_re_pin_refuses_repository_change(client, monkeypatch) -> None:
    from orchestrator_api import main

    storage, _worker_row, _provenance_row, _steward_row = _storage()
    monkeypatch.setattr(main, "_storage", lambda: storage)

    response = await client.post(
        f"/capabilities/workers/{WORKER_ID}/steward/provenance",
        headers={"X-API-Key": "test-operator-key"},
        json={
            "source_repo": "https://github.com/other/worker",
            "exact_release": NEW_PIN,
            "commit_sha": COMMIT_SHA,
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "SOURCE_REPOSITORY_CHANGE_REQUIRES_REHIRE"
    storage.update_steward.assert_not_awaited()
    storage.create_external_provenance.assert_not_awaited()


@pytest.mark.anyio
async def test_re_pin_refuses_pin_mismatch_with_worker_row(client, monkeypatch) -> None:
    from orchestrator_api import main

    storage, _worker_row, _provenance_row, _steward_row = _storage(
        worker=_worker(version_pin=NEW_PIN)
    )
    monkeypatch.setattr(main, "_storage", lambda: storage)

    response = await client.post(
        f"/capabilities/workers/{WORKER_ID}/steward/provenance",
        headers={"X-API-Key": "test-operator-key"},
        json={"exact_release": "1.19.7", "commit_sha": COMMIT_SHA},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "PIN_MISMATCH_WORKER_ROW"
    storage.update_steward.assert_not_awaited()
    storage.create_external_provenance.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("provenance", "steward"),
    [
        (None, _steward()),
        (_provenance(), None),
    ],
)
async def test_re_pin_requires_persisted_provenance_and_steward(
    client, monkeypatch, provenance, steward
) -> None:
    from orchestrator_api import main

    storage = MagicMock()
    storage.get_worker = AsyncMock(return_value=_worker())
    storage.get_external_provenance_by_worker = AsyncMock(return_value=provenance)
    storage.get_steward_by_worker = AsyncMock(return_value=steward)
    storage.update_steward = AsyncMock()
    storage.create_external_provenance = AsyncMock()
    monkeypatch.setattr(main, "_storage", lambda: storage)

    response = await client.post(
        f"/capabilities/workers/{WORKER_ID}/steward/provenance",
        headers={"X-API-Key": "test-operator-key"},
        json={"exact_release": NEW_PIN, "commit_sha": COMMIT_SHA},
    )

    assert response.status_code == 409
    storage.update_steward.assert_not_awaited()
    storage.create_external_provenance.assert_not_awaited()


@pytest.mark.anyio
async def test_re_pin_missing_worker_is_404(client, monkeypatch) -> None:
    from orchestrator_api import main

    storage = MagicMock()
    storage.get_worker = AsyncMock(return_value=None)
    monkeypatch.setattr(main, "_storage", lambda: storage)

    response = await client.post(
        f"/capabilities/workers/{WORKER_ID}/steward/provenance",
        headers={"X-API-Key": "test-operator-key"},
        json={"exact_release": NEW_PIN, "commit_sha": COMMIT_SHA},
    )

    assert response.status_code == 404


@pytest.mark.anyio
async def test_re_pin_updated_provenance_binds_fresh_scan_report(client, monkeypatch) -> None:
    from orchestrator_api import main

    from mas_core.worker_registry.source_bound_security_scan import (
        FIRST_PARTY_SEMGREP_CONFIG_SHA256,
        GENERIC_SOURCE_BOUND_SCAN_SCHEMA,
        PINNED_SCANNERS,
        finalize_source_bound_scan_report,
        source_bound_security_scan_is_valid,
        source_bound_security_scan_required,
        source_snapshot_sha256,
    )

    worker = _worker()
    storage, _worker_row, _provenance_row, _steward_row = _storage(worker=worker)
    monkeypatch.setattr(main, "_storage", lambda: storage)

    response = await client.post(
        f"/capabilities/workers/{WORKER_ID}/steward/provenance",
        headers={"X-API-Key": "test-operator-key"},
        json={"exact_release": NEW_PIN, "commit_sha": COMMIT_SHA},
    )
    assert response.status_code == 200
    updated = response.json()["provenance"]
    assert source_bound_security_scan_required(updated, worker=worker) is True

    source_dir = "/tmp/aiat-worker-security-scan-test/source"
    config_path = "/tmp/aiat-worker-security-scan-test/semgrep-default.yml"
    source_files = [{"path": "workers/coding_worker.yaml", "sha256": MANIFEST_SHA}]
    scanners = []
    for name, digest in (("semgrep", "a"), ("trufflehog", "d")):
        pin = PINNED_SCANNERS[name]
        argv = (
            [
                pin["executable"],
                "scan",
                "--config",
                config_path,
                "--json",
                "--metrics=off",
                "--disable-version-check",
                "--no-git-ignore",
                "--quiet",
                source_dir,
            ]
            if name == "semgrep"
            else [
                pin["executable"],
                "filesystem",
                "--json",
                "--no-update",
                "--no-verification",
                "--log-level=-1",
                source_dir,
            ]
        )
        scanners.append(
            {
                "name": name,
                "version": pin["version"],
                "version_argv": [pin["executable"], "--version"],
                "version_output_sha256": digest * 64,
                "argv": argv,
                "exit_code": 0,
                "status": "pass",
                "finding_count": 0,
                "scanner_error_count": 0,
                "scanner_errors": [],
                "findings": [],
                "stdout_bytes": 0,
                "stderr_bytes": 0,
                "result_sha256": digest * 64,
                "stderr_sha256": digest * 64,
            }
        )
    report = finalize_source_bound_scan_report(
        {
            "schema_version": GENERIC_SOURCE_BOUND_SCAN_SCHEMA,
            "status": "passed",
            "finding_review_status": "not_required",
            "worker_registry_id": str(WORKER_ID),
            "candidate": {
                "worker_registry_id": str(WORKER_ID),
                "manifest_worker_id": "coding_worker",
                "source_repository": REPO,
                "version_pin": NEW_PIN,
                "source_snapshot_sha256": source_snapshot_sha256(source_files),
            },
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
    )
    assert source_bound_security_scan_is_valid(
        report,
        expected_worker_id=str(WORKER_ID),
        provenance={**updated, "source_bound_security_scan": report},
        current_worker=worker,
    )
