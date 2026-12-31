"""Static and read-only live worker inventory reconciliation checks."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import yaml


def test_checked_in_worker_inventory_reconciles() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        [sys.executable, "scripts/check_worker_reconciliation.py", "--json"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    report = json.loads(result.stdout)

    assert report["status"] == "pass"
    assert report["worker_count"] >= 39
    assert set(report["runtime_counts"]) >= {"builtin", "crewai", "external", "langgraph"}
    assert set(report["transport_counts"]) >= {"human", "opencode", "process"}
    pending = {row["worker"]: row for row in report["pending_evidence"]}
    assert set(pending) == {
        "aiat_deterministic_file_worker",
        "coding_worker",
        "research_worker",
        "tester",
    }
    research = pending["research_worker"]
    assert research["evidence"] == "security_scan_status"
    assert research["status"] == "pending"
    for worker_id in ("coding_worker", "tester"):
        row = pending[worker_id]
        assert row["status"] == "findings_review_required"
        assert row["evidence_status"] == "passed"
        assert row["security_scan_evidence_ref"].endswith(
            "#opencode-1.19.6-semgrep-2026-12-29"
        )
        assert row["finding_count"] == 326
        assert row.get("finding_count_status") != "unavailable_no_retained_raw_evidence"
    candidate = pending["aiat_deterministic_file_worker"]
    assert candidate["evidence"] == "security_scan_status"
    assert candidate["status"] == "pending"


def _load_checker():
    repo_root = Path(__file__).resolve().parents[3]
    path = repo_root / "scripts" / "check_worker_reconciliation.py"
    spec = importlib.util.spec_from_file_location("worker_reconciliation_checker", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, repo_root


def test_live_worker_binding_reconciliation_is_read_only_and_complete(monkeypatch) -> None:
    module, repo_root = _load_checker()
    rows = []
    for path in sorted((repo_root / "workers").glob("*.yaml")):
        manifest = module.WorkerManifest.model_validate(module._load_yaml(path))
        rows.append(
            {
                "name": manifest.metadata.id,
                "adapter_type": manifest.runtime.transport,
                "adapter_entrypoint": manifest.integration.adapter_entrypoint,
                "isolation_mode": manifest.integration.isolation_mode,
                "sandbox_profile": manifest.sandbox.profile,
                "team_id": module._manifest_team_id(manifest),
                "source_repo": (
                    None
                    if manifest.metadata.source_repo == "local"
                    else manifest.metadata.source_repo
                ),
                "source_revision": manifest.metadata.source_revision,
                "version_pin": manifest.metadata.version_pin,
                "model_mode": manifest.model_mode,
                "model_profile_id": manifest.model_profile_id,
                "capability_names": [cap.name for cap in manifest.capabilities],
                "status": "INACTIVE",
            }
        )

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return rows

    monkeypatch.setattr(module.httpx, "get", lambda *args, **kwargs: Response())
    report = module._live_reconcile(
        workers_dir=repo_root / "workers",
        url="http://orchestrator.invalid",
        api_key="secret-value",
        timeout=1,
    )
    assert report["status"] == "pass"
    assert report["matched_count"] == report["default_worker_count"] >= 39
    assert report["licence_metadata_is_gate"] is False
    assert "secret-value" not in json.dumps(report)


def test_live_worker_binding_reconciliation_requires_immutable_active_records(monkeypatch) -> None:
    module, repo_root = _load_checker()
    manifest = module.WorkerManifest.model_validate(
        module._load_yaml(repo_root / "workers" / "coding_worker.yaml")
    )
    row = {
        "name": manifest.metadata.id,
        "adapter_type": manifest.runtime.transport,
        "adapter_entrypoint": manifest.integration.adapter_entrypoint,
        "isolation_mode": manifest.integration.isolation_mode,
        "sandbox_profile": manifest.sandbox.profile,
        "team_id": module._manifest_team_id(manifest),
        "source_repo": manifest.metadata.source_repo,
        "source_revision": manifest.metadata.source_revision,
        "version_pin": manifest.metadata.version_pin,
        "model_mode": manifest.model_mode,
        "model_profile_id": manifest.model_profile_id,
        "capability_names": [cap.name for cap in manifest.capabilities],
        "status": "ACTIVE",
    }

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return [row]

    monkeypatch.setattr(module.httpx, "get", lambda *args, **kwargs: Response())
    report = module._live_reconcile(
        workers_dir=repo_root / "workers",
        url="http://orchestrator.invalid",
        api_key="secret-value",
        timeout=1,
    )
    assert report["status"] == "fail"
    assert report["mismatch_count"] == 1
    assert any("active_adapter_id" in error for error in report["errors"])


def test_live_binding_reconciliation_canonicalizes_legacy_sandbox_alias(monkeypatch) -> None:
    module, repo_root = _load_checker()
    manifest = module.WorkerManifest.model_validate(
        {
            "metadata": {
                "id": "legacy-worker",
                "name": "Legacy worker",
                "source_repo": "https://example.invalid/worker",
            },
            "runtime_tier": "external",
            "sandbox": {"profile": "firecracker"},
        }
    )
    row = {
        "name": manifest.metadata.id,
        "adapter_type": manifest.runtime.transport,
        "adapter_entrypoint": manifest.integration.adapter_entrypoint,
        "isolation_mode": manifest.integration.isolation_mode,
        "sandbox_profile": "vm_isolated",
        "team_id": module._manifest_team_id(manifest),
        "source_repo": manifest.metadata.source_repo,
        "source_revision": manifest.metadata.source_revision,
        "version_pin": manifest.metadata.version_pin,
        "model_mode": manifest.model_mode,
        "model_profile_id": manifest.model_profile_id,
        "capability_names": [],
        "status": "INACTIVE",
    }

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return [row]

    monkeypatch.setattr(module.httpx, "get", lambda *args, **kwargs: Response())
    report = module._live_reconcile(
        workers_dir=repo_root / "workers",
        url="http://orchestrator.invalid",
        api_key="secret-value",
        timeout=1,
    )

    # The fixture is intentionally not a complete default inventory; the
    # assertion targets the alias comparison rather than the overall count.
    assert not any("legacy-worker" in error and "sandbox_profile" in error for error in report["errors"])


def test_security_evidence_accepts_scanner_without_file_count_metric(tmp_path) -> None:
    module, _ = _load_checker()
    path = tmp_path / "security-scan-evidence.json"
    path.write_text(
        json.dumps(
            {
                "policy": {
                    "security_scan_is_technical_gate": True,
                    "licence_metadata_is_gate": False,
                },
                "scans": [
                    {
                        "id": "scanner-without-count",
                        "scanner": "example-scanner",
                        "scanner_version": "1.2.3",
                        "source_repo": "https://example.invalid/source",
                        "source_revision": "v1.2.3",
                        "target_workers": ["coding_worker"],
                        "status": "findings_review_required",
                        "scanned_file_count": None,
                        "scanned_file_count_status": "not_reported_by_scanner",
                        "source_snapshot_file_count": 12,
                        "source_snapshot_retained": True,
                        "raw_findings_retained": True,
                        "finding_count": 1,
                        "engine_warning_count": 0,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    errors = []

    indexed = module._security_evidence_index(path, errors)

    assert "scanner-without-count" in indexed
    assert errors == []


def test_security_evidence_accepts_retained_normalized_findings(tmp_path) -> None:
    module, _ = _load_checker()
    path = tmp_path / "security-scan-evidence.json"
    path.write_text(
        json.dumps(
            {
                "policy": {
                    "security_scan_is_technical_gate": True,
                    "licence_metadata_is_gate": False,
                },
                "scans": [
                    {
                        "id": "normalized-scanner",
                        "scanner": "example-scanner",
                        "scanner_version": "1.2.3",
                        "source_repo": "https://example.invalid/source",
                        "source_revision": "v1.2.3",
                        "target_workers": ["coding_worker"],
                        "status": "findings_review_required",
                        "scanned_file_count": 12,
                        "scanned_file_count_status": "reported_by_scanner",
                        "source_snapshot_file_count": 12,
                        "source_snapshot_retained": True,
                        "raw_findings_retained": False,
                        "normalized_result_retained": True,
                        "finding_count": 3,
                        "engine_warning_count": 0,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    errors = []

    indexed = module._security_evidence_index(path, errors)

    assert "normalized-scanner" in indexed
    assert errors == []


def test_unreproducible_historical_scan_cannot_supply_ghost_counts(tmp_path) -> None:
    module, repo_root = _load_checker()
    evidence = module._load_yaml(repo_root / "docs" / "provenance" / "security_scan_evidence.yaml")
    historical = next(row for row in evidence["scans"] if row.get("historical_only") is True)
    historical["finding_count"] = 316
    path = tmp_path / "security-scan-evidence.yaml"
    path.write_text(yaml.safe_dump(evidence, sort_keys=False), encoding="utf-8")
    errors = []

    module._security_evidence_index(path, errors)

    assert any("unreproducible historical evidence must not supply finding_count" in error for error in errors)


def _fixture_manifest(worker_id: str, *, source_repo: str, runtime_tier: str, execution=None) -> dict:
    commit = "a" * 40
    manifest = {
        "metadata": {
            "id": worker_id,
            "name": worker_id,
            "version": "1.0",
            "source_repo": source_repo,
            "source_revision": commit,
            "version_pin": f"1.0+{commit}",
            "tags": ["worker", "dept_production"],
            "update_policy": "manual",
            "evaluation_status": "approved",
        },
        "runtime": {
            "transport": "process",
            "adapter_config": {"entrypoint": "WorkerAgent"},
        },
        "integration": {"adapter_entrypoint": "WorkerAgent", "isolation_mode": "native"},
        "runtime_tier": runtime_tier,
        "model_mode": "none",
        "sandbox": {"profile": "trusted"},
        "capabilities": [{"name": "fixture.run", "description": "Fixture capability."}],
        "source_provenance": {
            "source_provider": "github",
            "commit_sha": commit,
            "exact_release": f"1.0+{commit}",
            "transport_type": "process",
            "security_scan_status": "pending",
        },
    }
    if execution is not None:
        manifest["execution"] = execution
    return manifest


def _reconcile_fixture(tmp_path, manifest: dict) -> dict:
    module, repo_root = _load_checker()
    workers_dir = tmp_path / "workers"
    workers_dir.mkdir()
    (workers_dir / f"{manifest['metadata']['id']}.yaml").write_text(
        yaml.safe_dump(manifest), encoding="utf-8"
    )
    company = tmp_path / "company.yaml"
    company.write_text("{}\n", encoding="utf-8")
    compose = tmp_path / "compose.yaml"
    compose.write_text("services: {}\n", encoding="utf-8")
    images = tmp_path / "images.yaml"
    images.write_text("images: []\n", encoding="utf-8")
    return module.reconcile(
        workers_dir=workers_dir,
        company_manifest=company,
        provenance_path=repo_root / "docs" / "provenance" / "third_party_components.yaml",
        image_provenance_path=images,
        compose_path=compose,
        security_evidence_path=tmp_path / "missing-security-evidence.yaml",
        notices_path=repo_root.parent / "THIRD_PARTY_NOTICES.md",
    )


def test_builtin_canonical_aiat_worker_is_first_party_in_reconciliation(tmp_path) -> None:
    report = _reconcile_fixture(
        tmp_path,
        _fixture_manifest(
            "fixture-canonical-builtin",
            source_repo="https://github.com/Maaroufabousaleh/AIAT",
            runtime_tier="builtin",
        ),
    )

    assert report["status"] == "pass"
    assert report["errors"] == []


def test_external_canonical_aiat_worker_remains_gated_in_reconciliation(tmp_path) -> None:
    report = _reconcile_fixture(
        tmp_path,
        _fixture_manifest(
            "fixture-canonical-external",
            source_repo="https://github.com/Maaroufabousaleh/AIAT",
            runtime_tier="external",
            execution={"trust": "trusted", "minimum_isolation": "trusted"},
        ),
    )

    errors = report["errors"]
    assert any("cannot select trusted/runc" in error for error in errors)
    assert any("no hardened isolation floor" in error for error in errors)
    assert any("absent from third-party provenance inventory" in error for error in errors)


def test_builtin_non_aiat_worker_remains_gated_in_reconciliation(tmp_path) -> None:
    report = _reconcile_fixture(
        tmp_path,
        _fixture_manifest(
            "fixture-non-aiat-builtin",
            source_repo="https://example.invalid/worker",
            runtime_tier="builtin",
            execution={"trust": "trusted", "minimum_isolation": "trusted"},
        ),
    )

    errors = report["errors"]
    assert any("cannot select trusted/runc" in error for error in errors)
    assert any("no hardened isolation floor" in error for error in errors)
    assert any("absent from third-party provenance inventory" in error for error in errors)
