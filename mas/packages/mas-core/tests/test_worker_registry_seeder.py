"""Startup manifest reconciliation must not alter governed lifecycle state."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from mas_core.worker_registry.seeder import seed_workers_from_directory


class _SeedStorage:
    def __init__(self) -> None:
        self.worker_id = uuid4()
        self.register_kwargs: dict[str, object] | None = None

    async def get_worker_by_name(self, name: str):
        assert name == "governed-worker"
        return {
            "id": self.worker_id,
            "name": name,
            "status": "ACTIVE",
            "evaluation_status": "approved",
            "active_shell_version_id": uuid4(),
            "active_adapter_id": uuid4(),
            "active_skill_bundle_id": uuid4(),
        }

    async def register_worker(self, **kwargs):
        self.register_kwargs = kwargs
        return {"id": self.worker_id, "status": kwargs["status"]}


@pytest.mark.anyio
async def test_reseed_preserves_an_existing_governed_worker_lifecycle(tmp_path) -> None:
    (tmp_path / "governed-worker.yaml").write_text(
        """
metadata:
  id: governed-worker
  name: Governed Worker
  version: "1.0.0"
  source_repo: local
runtime:
  transport: process
integration:
  isolation_mode: native
model_mode: none
sandbox:
  profile: standard
""".strip()
        + "\n",
        encoding="utf-8",
    )
    storage = _SeedStorage()

    result = await seed_workers_from_directory(storage, workers_dir=tmp_path)

    assert result[0].action == "updated"
    assert storage.register_kwargs is not None
    assert storage.register_kwargs["status"] == "ACTIVE"
    assert storage.register_kwargs["evaluation_status"] == "approved"


class _CapabilityStorage:
    """In-memory capability catalog recording reconciliation updates."""

    def __init__(self) -> None:
        self.worker_id = uuid4()
        self.capabilities: dict[str, dict[str, object]] = {}
        self.update_calls: list[tuple[object, dict[str, object]]] = []
        self.register_kwargs: dict[str, object] | None = None

    async def get_worker_by_name(self, name: str):
        return None

    async def get_capability_by_name(self, name: str):
        row = self.capabilities.get(name)
        return dict(row) if row else None

    async def create_capability(self, **kwargs):
        row = {"id": uuid4(), **kwargs}
        self.capabilities[str(kwargs["name"])] = row
        return dict(row)

    async def update_capability(self, capability_id, **kwargs):
        recorded = {
            field: list(value) if field == "required_tools" and value is not None else value
            for field, value in kwargs.items()
        }
        self.update_calls.append((capability_id, recorded))
        for row in self.capabilities.values():
            if row["id"] == capability_id:
                row.update(recorded)
                return dict(row)
        return None

    async def register_worker(self, **kwargs):
        self.register_kwargs = kwargs
        return {"id": self.worker_id, "status": kwargs["status"]}


def _capability_manifest(required_tools: list[str]) -> str:
    tools = ", ".join(required_tools)
    return f"""
metadata:
  id: governed-worker
  name: Governed Worker
  version: "1.0.0"
  source_repo: local
runtime:
  transport: process
integration:
  isolation_mode: native
model_mode: none
sandbox:
  profile: standard
capabilities:
  - name: qa.code_implement
    description: Perform bounded coding work.
    required_tools: [{tools}]
""".lstrip()


@pytest.mark.anyio
async def test_reseed_reconciles_required_tools_on_existing_capability(tmp_path) -> None:
    manifest_path = tmp_path / "governed-worker.yaml"
    storage = _CapabilityStorage()
    base_tools = ["opencode.workspace_read", "opencode.workspace_write"]

    manifest_path.write_text(_capability_manifest(base_tools), encoding="utf-8")
    await seed_workers_from_directory(storage, workers_dir=tmp_path)
    capability_id = storage.capabilities["qa.code_implement"]["id"]
    assert storage.capabilities["qa.code_implement"]["required_tools"] == base_tools
    assert storage.update_calls == []

    # Shipped YAML gains a tool: re-seeding must update the persisted row
    # in place (same ID), not leave the stale tool set behind.
    extended_tools = [*base_tools, "file_write"]
    manifest_path.write_text(_capability_manifest(extended_tools), encoding="utf-8")
    await seed_workers_from_directory(storage, workers_dir=tmp_path)

    assert storage.capabilities["qa.code_implement"]["id"] == capability_id
    assert storage.capabilities["qa.code_implement"]["required_tools"] == extended_tools
    assert storage.update_calls == [(capability_id, {"required_tools": extended_tools})]
    assert storage.register_kwargs is not None
    assert storage.register_kwargs["capability_ids"] == [capability_id]
    declared_tools = {
        tool
        for cap_id in storage.register_kwargs["capability_ids"]
        for row in storage.capabilities.values()
        if row["id"] == cap_id
        for tool in row["required_tools"]
    }
    assert "file_write" in declared_tools

    # Idempotent: an unchanged re-seed performs no further write.
    await seed_workers_from_directory(storage, workers_dir=tmp_path)
    assert storage.update_calls == [(capability_id, {"required_tools": extended_tools})]


def _capability_manifest_fields(capability_block: str) -> str:
    return f"""
metadata:
  id: governed-worker
  name: Governed Worker
  version: "1.0.0"
  source_repo: local
runtime:
  transport: process
integration:
  isolation_mode: native
model_mode: none
sandbox:
  profile: standard
capabilities:
  - name: qa.code_implement
{capability_block}
""".lstrip()


@pytest.mark.anyio
async def test_reseed_reconciles_declared_capability_fields_on_existing_row(tmp_path) -> None:
    manifest_path = tmp_path / "governed-worker.yaml"
    storage = _CapabilityStorage()

    manifest_path.write_text(
        _capability_manifest_fields(
            """    version: "1.0"
    description: First declaration.
    risk_level: low
    input_schema: {type: object, properties: {path: {type: string}}}
    required_role: worker
    required_tools: [file_read]"""
        ),
        encoding="utf-8",
    )
    await seed_workers_from_directory(storage, workers_dir=tmp_path)
    capability_id = storage.capabilities["qa.code_implement"]["id"]
    assert storage.update_calls == []

    # Every manifest-declared catalog field changes: re-seeding must update
    # the persisted row in place (same ID, one write) rather than leaving
    # the stale declaration behind, exactly as for required_tools.
    manifest_path.write_text(
        _capability_manifest_fields(
            """    version: "2.0"
    description: Second declaration.
    risk_level: high
    input_schema: {type: object, properties: {path: {type: string}, mode: {type: string}}}
    output_schema: {type: object, properties: {ok: {type: boolean}}}
    cost_model: {unit: invocation, amount: 3}
    required_role: executive
    required_tools: [file_read]"""
        ),
        encoding="utf-8",
    )
    await seed_workers_from_directory(storage, workers_dir=tmp_path)

    row = storage.capabilities["qa.code_implement"]
    assert row["id"] == capability_id
    assert row["version"] == "2.0"
    assert row["description"] == "Second declaration."
    assert row["risk_level"] == "high"
    assert row["input_schema"] == {
        "type": "object",
        "properties": {"path": {"type": "string"}, "mode": {"type": "string"}},
    }
    assert row["output_schema"] == {"type": "object", "properties": {"ok": {"type": "boolean"}}}
    assert row["cost_model"] == {"unit": "invocation", "amount": 3}
    assert row["required_role"] == "executive"
    assert row["required_tools"] == ["file_read"]
    assert storage.update_calls == [
        (
            capability_id,
            {
                "version": "2.0",
                "description": "Second declaration.",
                "input_schema": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}, "mode": {"type": "string"}},
                },
                "output_schema": {"type": "object", "properties": {"ok": {"type": "boolean"}}},
                "risk_level": "high",
                "cost_model": {"unit": "invocation", "amount": 3},
                "required_role": "executive",
            },
        )
    ]

    # Idempotent: an unchanged re-seed performs no further write.
    await seed_workers_from_directory(storage, workers_dir=tmp_path)
    assert len(storage.update_calls) == 1


@pytest.mark.anyio
async def test_reseed_clears_capability_fields_dropped_from_manifest(tmp_path) -> None:
    manifest_path = tmp_path / "governed-worker.yaml"
    storage = _CapabilityStorage()

    manifest_path.write_text(
        _capability_manifest_fields(
            """    version: "2.0"
    description: Declared.
    risk_level: high
    output_schema: {type: object}
    cost_model: {unit: invocation}
    required_role: executive
    required_tools: [file_read]"""
        ),
        encoding="utf-8",
    )
    await seed_workers_from_directory(storage, workers_dir=tmp_path)
    capability_id = storage.capabilities["qa.code_implement"]["id"]

    # Dropping the optional declarations reconciles the row back to the
    # manifest-model defaults (the same values the create path would write).
    manifest_path.write_text(
        _capability_manifest_fields(
            """    description: Declared.
    required_tools: [file_read]"""
        ),
        encoding="utf-8",
    )
    await seed_workers_from_directory(storage, workers_dir=tmp_path)

    row = storage.capabilities["qa.code_implement"]
    assert row["id"] == capability_id
    assert row["version"] == "1.0"
    assert row["risk_level"] == "low"
    assert row["output_schema"] is None
    assert row["cost_model"] is None
    assert row["required_role"] is None
    assert len(storage.update_calls) == 1
    assert storage.update_calls[0][0] == capability_id


@pytest.mark.anyio
@pytest.mark.parametrize("dry_run", [False, True])
async def test_external_manifest_cannot_assert_scalar_security_scan_pass(tmp_path, dry_run) -> None:
    (tmp_path / "unverified-worker.yaml").write_text(
        """
metadata:
  id: unverified-worker
  name: Unverified Worker
  version: "1.0.0"
  source_repo: https://github.com/example/unverified-worker
  version_pin: "1.0.0"
runtime:
  transport: process
integration:
  isolation_mode: wrapper
sandbox:
  profile: sandboxed
runtime_tier: external
source_provenance:
  security_scan_status: passed
""".strip()
        + "\n",
        encoding="utf-8",
    )
    storage = MagicMock()
    storage.get_worker_by_name = AsyncMock()
    storage.register_worker = AsyncMock()
    storage.create_capability = AsyncMock()

    results = await seed_workers_from_directory(
        storage,
        workers_dir=tmp_path,
        dry_run=dry_run,
    )

    assert len(results) == 1
    assert results[0].action == "error"
    assert results[0].details.startswith("SECURITY_SCAN_EVIDENCE_REQUIRED:")
    storage.get_worker_by_name.assert_not_awaited()
    storage.register_worker.assert_not_awaited()
    storage.create_capability.assert_not_awaited()


@pytest.mark.anyio
async def test_manifest_scan_report_extra_is_never_seeded_as_server_attestation() -> None:
    from mas_core.worker_registry.seeder import _bootstrap_external_steward
    from mas_core.worker_registry.source_bound_security_scan import (
        source_bound_security_scan_is_valid,
    )

    worker_id = uuid4()
    forged_report = {
        "schema_version": "aiat.first-party-worker-source-security-scan.v1",
        "status": "passed",
        "report_sha256": "0" * 64,
    }

    class Storage:
        steward_metadata = None
        persisted_provenance = None

        async def get_steward_by_worker(self, _worker_id):
            return None

        async def get_external_provenance_by_worker(self, _worker_id):
            return None

        async def create_external_provenance(self, *, worker_id, provenance, provenance_hash):
            self.persisted_provenance = provenance
            return {"id": uuid4()}

        async def create_steward(self, **kwargs):
            self.steward_metadata = kwargs["metadata"]
            return {"id": uuid4()}

        async def list_update_monitoring_jobs(self, **_kwargs):
            return []

        async def create_update_monitoring_job(self, **_kwargs):
            return None

        async def update_worker_config(self, *_args, **_kwargs):
            return None

    manifest = SimpleNamespace(
        metadata=SimpleNamespace(
            id="aiat_deterministic_file_worker",
            source_repo="https://github.com/Maaroufabousaleh/AIAT",
            version_pin="0.1.1+sha256.d08a7379f2242a3f7cd9d41ecef2b99c4c381402fd694a0285b8edcdf3c90815",
            version="0.1.1",
        ),
        source_provenance={
            "canonical_source_repository": "https://github.com/Maaroufabousaleh/AIAT",
            "source_provider": "aiat",
            "exact_release": "0.1.1",
            "commit_sha": "1855a75fb17243d8298b84468372e7a6e496da46",
            "oci_image_digest": "sha256:d08a7379f2242a3f7cd9d41ecef2b99c4c381402fd694a0285b8edcdf3c90815",
            "runtime_fingerprint": "sha256:3b75bea1aa232ac5362d46b448cdc789a55f6e87e955ce4053a7d849ac858784",
            "transport_type": "oci",
            "security_scan_status": "pending",
            "source_bound_security_scan": forged_report,
        },
        runtime=SimpleNamespace(transport="oci"),
        integration=SimpleNamespace(certified_adapter_version="0.1.1", contract_version="1.0"),
    )
    storage = Storage()

    await _bootstrap_external_steward(
        storage,
        {"id": worker_id, "adapter_config": {}},
        manifest,
    )

    assert storage.persisted_provenance is not None
    assert "source_bound_security_scan" not in storage.persisted_provenance
    assert "source_bound_security_scan" not in (storage.steward_metadata or {}).get(
        "source_provenance_extra", {}
    )
    assert not source_bound_security_scan_is_valid(
        (storage.steward_metadata or {}).get("source_provenance_extra", {}).get(
            "source_bound_security_scan"
        ),
        expected_worker_id=str(worker_id),
        provenance=storage.persisted_provenance,
    )
