"""Atomic steward candidate generation: one transaction or none."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from mas_core.memory import models as t
from mas_core.memory.storage import AgentStorage


class _Result:
    def __init__(self, row=None):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


def _prepared():
    from mas_core.worker_registry.steward import (
        ExternalProvenance,
        ExternalWorkerSteward,
    )

    worker_id = uuid4()
    steward = ExternalWorkerSteward(
        worker_id=str(worker_id),
        provenance=ExternalProvenance(
            canonical_source_repository="https://github.com/example/worker",
            exact_release="1.0.0",
            transport_type="process",
            security_scan_status="passed",
        ),
    )
    candidate = steward.generate_candidate(
        semantic_version="1.0.0",
        adapter_version="1.0.0",
        upstream_compatibility_range="==1.0.0",
        implementation_ref="adapter@candidate",
    )
    bundle = {
        "id": candidate.bundle.bundle_id,
        "worker_id": worker_id,
        "steward_id": steward.steward_id,
        "semantic_version": "1.0.0",
        "format_version": "1.0",
        "upstream_compatibility_range": "==1.0.0",
        "provenance_json": candidate.bundle.source_provenance.model_dump(mode="json"),
        "bundle_json": candidate.bundle.model_dump(mode="json"),
        "content_hash": candidate.bundle.content_hash,
        "status": "DRAFT",
    }
    adapter = {
        "id": candidate.adapter.adapter_id,
        "worker_id": worker_id,
        "version": "1.0.0",
        "adapter_type": "external_worker",
        "transport_type": candidate.adapter.transport_type,
        "runtime_api_version": None,
        "implementation_ref": "adapter@candidate",
        "content_hash": candidate.adapter.content_hash,
        "capabilities_json": {},
        "conformance_status": "pending",
        "conformance_json": None,
        "status": "candidate",
    }
    candidate_values = {
        "candidate_id": candidate.candidate_id,
        "skill_bundle_id": candidate.bundle.bundle_id,
        "adapter_id": candidate.adapter.adapter_id,
        "worker_id": worker_id,
        "intake_status": candidate.intake_status.value,
        "diff": candidate.diff,
        "evidence": candidate.evidence,
        "candidate_json": candidate.model_dump(mode="json"),
    }
    return {
        "worker_id": worker_id,
        "steward_id": steward.steward_id,
        "bundle": bundle,
        "adapter": adapter,
        "candidate": candidate_values,
        "steward_row": {"id": steward.steward_id, "worker_id": worker_id},
    }


def _storage(results):
    conn = MagicMock()
    conn.execute = AsyncMock(side_effect=list(results))
    transaction = MagicMock()
    transaction.__aenter__ = AsyncMock(return_value=conn)
    transaction.__aexit__ = AsyncMock(return_value=False)
    engine = MagicMock()
    engine.begin.return_value = transaction
    storage = AgentStorage("postgresql+asyncpg://localhost/unused")
    storage._engine = engine
    return storage, conn, engine


def _inserts(conn, table):
    return [
        call
        for call in conn.execute.await_args_list
        if call.args[0].is_insert and call.args[0].table is table
    ]


async def _generate(storage, state):
    return await storage.create_steward_candidate_atomically(
        bundle=state["bundle"],
        adapter=state["adapter"],
        candidate=state["candidate"],
    )


@pytest.mark.anyio
async def test_fresh_candidate_inserts_bundle_adapter_candidate_in_one_transaction():
    state = _prepared()
    storage, conn, engine = _storage(
        [
            _Result(state["steward_row"]),
            _Result(None),  # no existing bundle
            _Result(None),  # no existing adapter
            _Result(),
            _Result(),
            _Result(),
        ]
    )

    result = await _generate(storage, state)

    assert result["idempotent"] is False
    assert result["candidate"]["skill_bundle_id"] == state["bundle"]["id"]
    assert result["candidate"]["adapter_id"] == state["adapter"]["id"]
    record = result["candidate"]["evidence_json"]["candidate_record"]
    assert record["bundle"]["bundle_id"] == str(state["bundle"]["id"])
    assert record["adapter"]["adapter_id"] == str(state["adapter"]["id"])
    assert len(_inserts(conn, t.skill_bundles)) == 1
    assert len(_inserts(conn, t.runtime_adapters)) == 1
    assert len(_inserts(conn, t.skill_bundle_candidates)) == 1
    assert engine.begin.call_count == 1


@pytest.mark.anyio
async def test_duplicate_generation_returns_existing_candidate_without_inserts():
    state = _prepared()
    existing_candidate_id = uuid4()
    existing_bundle = {**state["bundle"]}
    existing_adapter = {**state["adapter"]}
    existing_candidate = {
        "id": existing_candidate_id,
        "skill_bundle_id": state["bundle"]["id"],
        "adapter_id": state["adapter"]["id"],
        "worker_id": state["worker_id"],
        "intake_status": "DISCOVERED",
        "evidence_json": {
            "candidate_record": state["candidate"]["candidate_json"]
        },
    }
    storage, conn, _engine = _storage(
        [
            _Result(state["steward_row"]),
            _Result(existing_bundle),
            _Result(existing_candidate),
            _Result(existing_adapter),
        ]
    )

    result = await _generate(storage, state)

    assert result["idempotent"] is True
    assert result["candidate"]["id"] == existing_candidate_id
    assert _inserts(conn, t.skill_bundles) == []
    assert _inserts(conn, t.runtime_adapters) == []
    assert _inserts(conn, t.skill_bundle_candidates) == []


@pytest.mark.anyio
async def test_bundle_version_conflict_inserts_nothing():
    state = _prepared()
    conflicting_bundle = {**state["bundle"], "content_hash": "f" * 64}
    storage, conn, _engine = _storage(
        [_Result(state["steward_row"]), _Result(conflicting_bundle)]
    )

    with pytest.raises(ValueError, match="different immutable content"):
        await _generate(storage, state)

    assert _inserts(conn, t.skill_bundles) == []
    assert _inserts(conn, t.runtime_adapters) == []
    assert _inserts(conn, t.skill_bundle_candidates) == []


@pytest.mark.anyio
async def test_adapter_version_conflict_inserts_no_partial_bundle():
    state = _prepared()
    conflicting_adapter = {**state["adapter"], "content_hash": "e" * 64}
    storage, conn, _engine = _storage(
        [
            _Result(state["steward_row"]),
            _Result(None),  # no existing bundle
            _Result(conflicting_adapter),
        ]
    )

    with pytest.raises(ValueError, match="different immutable content"):
        await _generate(storage, state)

    assert _inserts(conn, t.skill_bundles) == []
    assert _inserts(conn, t.skill_bundle_candidates) == []


@pytest.mark.anyio
async def test_legacy_partial_rows_are_reused_and_only_candidate_inserted():
    state = _prepared()
    existing_bundle_id = uuid4()
    existing_adapter_id = uuid4()
    existing_bundle = {**state["bundle"], "id": existing_bundle_id}
    existing_adapter = {**state["adapter"], "id": existing_adapter_id}
    storage, conn, _engine = _storage(
        [
            _Result(state["steward_row"]),
            _Result(existing_bundle),
            _Result(None),  # no candidate persisted yet
            _Result(existing_adapter),
            _Result(),  # candidate insert
        ]
    )

    result = await _generate(storage, state)

    assert result["idempotent"] is False
    assert result["bundle"]["id"] == existing_bundle_id
    assert result["adapter"]["id"] == existing_adapter_id
    assert result["candidate"]["skill_bundle_id"] == existing_bundle_id
    assert result["candidate"]["adapter_id"] == existing_adapter_id
    record = result["candidate"]["evidence_json"]["candidate_record"]
    assert record["bundle"]["bundle_id"] == str(existing_bundle_id)
    assert record["adapter"]["adapter_id"] == str(existing_adapter_id)
    assert _inserts(conn, t.skill_bundles) == []
    assert _inserts(conn, t.runtime_adapters) == []
    assert len(_inserts(conn, t.skill_bundle_candidates)) == 1
