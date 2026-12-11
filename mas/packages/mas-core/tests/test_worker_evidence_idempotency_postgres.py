"""Postgres-backed idempotency coverage for worker evidence appends.

Opt-in: set ``AIAT_WORKER_EVIDENCE_TEST_DSN`` to a disposable database
(the tests drop and recreate the evidence tables there).  Skipped when
unset, matching the repo's other live-Postgres checks.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mas_core.memory import models as t
from mas_core.memory.storage import AgentStorage

DSN = os.getenv("AIAT_WORKER_EVIDENCE_TEST_DSN")

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        not DSN, reason="AIAT_WORKER_EVIDENCE_TEST_DSN is not set (disposable PG)"
    ),
]

MAS_ROOT = Path(__file__).resolve().parents[3]
MIGRATION_PATH = (
    MAS_ROOT / "migrations" / "versions" / "0049_worker_evidence_idempotency.py"
)

_TABLES = (
    "worker_usage_records",
    "worker_artifacts",
    "worker_usage_duplicate_archive",
    "worker_artifacts_duplicate_archive",
    "artifacts",
    "worker_runs",
    "native_trace_spans",
)


async def _drop_evidence_tables(engine) -> None:
    async with engine.begin() as conn:
        for name in _TABLES:
            await conn.execute(sa.text(f"DROP TABLE IF EXISTS {name} CASCADE"))


async def _create_storage_tables(engine) -> None:
    """Stub parents plus the real evidence tables (models carry the unique
    constraints, matching the post-0049 schema)."""

    def _create(sync_conn) -> None:
        sync_conn.execute(sa.text("CREATE TABLE worker_runs (id UUID PRIMARY KEY)"))
        sync_conn.execute(sa.text("CREATE TABLE artifacts (id BIGINT PRIMARY KEY)"))
        t.native_trace_spans.create(sync_conn, checkfirst=True)
        t.worker_artifacts.create(sync_conn, checkfirst=True)
        t.worker_usage_records.create(sync_conn, checkfirst=True)

    async with engine.begin() as conn:
        await conn.run_sync(_create)


def _load_migration():
    spec = importlib.util.spec_from_file_location(
        "migration_0049_worker_evidence_idempotency", MIGRATION_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_idempotent_inserts_replay_and_concurrent_single_row() -> None:
    assert DSN is not None
    engine = create_async_engine(DSN)
    storage = AgentStorage(DSN)
    try:
        await _drop_evidence_tables(engine)
        await _create_storage_tables(engine)
        run_id = uuid4()
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO worker_runs (id) VALUES (:id)"), {"id": run_id}
            )
        await storage.connect()

        sha = "a" * 64
        kwargs = dict(
            run_id=run_id,
            artifact_id=None,
            kind="report",
            uri="file:///out/a.txt",
            sha256=sha,
            size_bytes=10,
        )
        first, second = await asyncio.gather(
            storage.create_worker_artifact_idempotent(**kwargs),
            storage.create_worker_artifact_idempotent(**kwargs),
        )
        assert first["id"] == second["id"]
        replay = await storage.create_worker_artifact_idempotent(
            **{**kwargs, "size_bytes": 999}
        )
        assert replay["id"] == first["id"]
        assert replay["size_bytes"] == 10
        artifacts = await storage.list_worker_artifacts(run_id)
        assert len(artifacts) == 1
        assert artifacts[0]["sha256"] == sha

        usage = {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7}
        u_first, u_second = await asyncio.gather(
            storage.create_worker_usage_idempotent(run_id=run_id, usage=dict(usage)),
            storage.create_worker_usage_idempotent(run_id=run_id, usage=dict(usage)),
        )
        assert u_first["id"] == u_second["id"]
        u_replay = await storage.create_worker_usage_idempotent(
            run_id=run_id, usage={**usage, "total_tokens": 700}
        )
        assert u_replay["id"] == u_first["id"]
        assert int(u_replay["total_tokens"]) == 7
        assert len(await storage.list_worker_usage(run_id)) == 1

        # A distinct declared artifact (same digest, different URI) is not
        # collapsed by the (run_id, uri, sha256) identity.
        other = await storage.create_worker_artifact_idempotent(
            **{**kwargs, "uri": "file:///out/copy.txt"}
        )
        assert other["id"] != first["id"]
        assert len(await storage.list_worker_artifacts(run_id)) == 2
    finally:
        await storage.close()
        await _drop_evidence_tables(engine)
        await engine.dispose()


async def test_migration_0049_archives_duplicates_and_toggles_uniqueness() -> None:
    assert DSN is not None
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    migration = _load_migration()
    assert migration.revision == "0049_worker_evidence_idempotency"
    assert migration.down_revision == "0048_worker_run_retry_lineage"

    engine = create_async_engine(DSN)
    run_id = uuid4()
    other_run_id = uuid4()
    base = datetime(2026, 12, 10, tzinfo=UTC)
    keep_artifact, dup_artifact = uuid4(), uuid4()
    distinct_artifact = uuid4()
    keep_usage, dup_usage = uuid4(), uuid4()
    try:
        await _drop_evidence_tables(engine)
        async with engine.begin() as conn:
            await conn.execute(
                sa.text(
                    """
                    CREATE TABLE worker_artifacts (
                        id UUID PRIMARY KEY, run_id UUID NOT NULL,
                        artifact_id BIGINT, kind TEXT NOT NULL DEFAULT 'other',
                        uri TEXT NOT NULL, sha256 TEXT NOT NULL,
                        size_bytes BIGINT, metadata JSONB NOT NULL DEFAULT '{}',
                        trace_id TEXT, span_id TEXT,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
                    )
                    """
                )
            )
            await conn.execute(
                sa.text(
                    """
                    CREATE TABLE worker_usage_records (
                        id UUID PRIMARY KEY, run_id UUID NOT NULL,
                        prompt_tokens INTEGER NOT NULL DEFAULT 0,
                        completion_tokens INTEGER NOT NULL DEFAULT 0,
                        total_tokens INTEGER NOT NULL DEFAULT 0,
                        cost_usd NUMERIC(14, 8) NOT NULL DEFAULT 0,
                        duration_ms NUMERIC(14, 3) NOT NULL DEFAULT 0,
                        resource_json JSONB NOT NULL DEFAULT '{}',
                        provider_id TEXT, exact_model_id TEXT,
                        trace_id TEXT, span_id TEXT,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
                    )
                    """
                )
            )
            for row_id, created_at in (
                (keep_artifact, base),
                (dup_artifact, base + timedelta(minutes=1)),
            ):
                await conn.execute(
                    sa.text(
                        "INSERT INTO worker_artifacts (id, run_id, uri, sha256, created_at)"
                        " VALUES (:id, :run, 'file:///out/a.txt', :sha, :ts)"
                    ),
                    {"id": row_id, "run": run_id, "sha": "a" * 64, "ts": created_at},
                )
            await conn.execute(
                sa.text(
                    "INSERT INTO worker_artifacts (id, run_id, uri, sha256, created_at)"
                    " VALUES (:id, :run, 'file:///out/b.txt', :sha, :ts)"
                ),
                {
                    "id": distinct_artifact,
                    "run": run_id,
                    "sha": "a" * 64,
                    "ts": base,
                },
            )
            for row_id, created_at in (
                (keep_usage, base),
                (dup_usage, base + timedelta(minutes=1)),
            ):
                await conn.execute(
                    sa.text(
                        "INSERT INTO worker_usage_records (id, run_id, total_tokens, created_at)"
                        " VALUES (:id, :run, 7, :ts)"
                    ),
                    {"id": row_id, "run": run_id, "ts": created_at},
                )
            await conn.execute(
                sa.text(
                    "INSERT INTO worker_usage_records (id, run_id, total_tokens, created_at)"
                    " VALUES (:id, :run, 1, :ts)"
                ),
                {"id": uuid4(), "run": other_run_id, "ts": base},
            )

        def _upgrade(sync_conn) -> None:
            ctx = MigrationContext.configure(sync_conn)
            with Operations.context(ctx):
                migration.upgrade()

        def _downgrade(sync_conn) -> None:
            ctx = MigrationContext.configure(sync_conn)
            with Operations.context(ctx):
                migration.downgrade()

        async with engine.begin() as conn:
            await conn.run_sync(_upgrade)

        async with engine.connect() as conn:
            kept = (
                (
                    await conn.execute(
                        sa.text("SELECT id FROM worker_artifacts ORDER BY created_at")
                    )
                )
                .mappings()
                .all()
            )
            assert {row["id"] for row in kept} == {keep_artifact, distinct_artifact}
            archived_artifacts = (
                await conn.execute(
                    sa.text("SELECT id FROM worker_artifacts_duplicate_archive")
                )
            ).mappings().all()
            assert [row["id"] for row in archived_artifacts] == [dup_artifact]
            kept_usage = (
                await conn.execute(
                    sa.text(
                        "SELECT id FROM worker_usage_records WHERE run_id = :run"
                    ),
                    {"run": run_id},
                )
            ).mappings().all()
            assert [row["id"] for row in kept_usage] == [keep_usage]
            archived_usage = (
                await conn.execute(
                    sa.text("SELECT id FROM worker_usage_duplicate_archive")
                )
            ).mappings().all()
            assert [row["id"] for row in archived_usage] == [dup_usage]
            constraints = (
                await conn.execute(
                    sa.text(
                        "SELECT conname FROM pg_constraint"
                        " WHERE conname IN ('uq_worker_artifact_run_uri_sha256',"
                        " 'uq_worker_usage_run_id')"
                    )
                )
            ).mappings().all()
            assert {row["conname"] for row in constraints} == {
                "uq_worker_artifact_run_uri_sha256",
                "uq_worker_usage_run_id",
            }

        async with engine.begin() as conn:
            await conn.run_sync(_downgrade)

        async with engine.connect() as conn:
            constraints = (
                await conn.execute(
                    sa.text(
                        "SELECT conname FROM pg_constraint"
                        " WHERE conname IN ('uq_worker_artifact_run_uri_sha256',"
                        " 'uq_worker_usage_run_id')"
                    )
                )
            ).mappings().all()
            assert constraints == []
            # Archive tables survive downgrade: the duplicate record remains.
            archived = (
                await conn.execute(
                    sa.text("SELECT count(*) AS n FROM worker_artifacts_duplicate_archive")
                )
            ).mappings().first()
            assert archived is not None and archived["n"] == 1
    finally:
        await _drop_evidence_tables(engine)
        await engine.dispose()
