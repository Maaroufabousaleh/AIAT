"""Add idempotency uniqueness for worker artifacts and usage records.

Revision ID: 0049_worker_evidence_idempotency
Revises: 0048_worker_run_retry_lineage

Natural identities (there is no surrogate idempotency-key column on either
table, and replayed writes carry the same declared values):

* ``worker_artifacts``: ``(run_id, uri, sha256)`` -- one declared artifact of
  one run.  Same content at a different URI, or a changed digest at the same
  URI, stays a distinct row; only an exact replay conflicts.
* ``worker_usage_records``: ``(run_id)`` -- the controller and the atomic
  terminal writer each record exactly one usage row per run, and the
  settlement reconciler treats any recorded row as complete.  The table has
  no kind/source column, so the run is the usage source identity.

Pre-existing duplicates are never silently dropped.  Before the unique
constraints are created, every non-kept duplicate row is copied into
``worker_artifacts_duplicate_archive`` / ``worker_usage_duplicate_archive``
(with an ``archived_at`` timestamp, so the rows archived by this migration
run are countable) and only then deleted.  The kept row per identity is the
earliest by ``(created_at, id)`` -- deterministic even on timestamp ties.

Downgrade removes only the two unique constraints.  The archive tables are
deliberately retained so the duplicate record survives a downgrade /
re-upgrade cycle; this migration reuses them with ``IF NOT EXISTS``.
"""

from __future__ import annotations

from alembic import op

revision = "0049_worker_evidence_idempotency"
down_revision = "0048_worker_run_retry_lineage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS worker_artifacts_duplicate_archive (
            id UUID,
            run_id UUID,
            artifact_id BIGINT,
            kind TEXT,
            uri TEXT,
            sha256 TEXT,
            size_bytes BIGINT,
            metadata JSONB,
            trace_id TEXT,
            span_id TEXT,
            created_at TIMESTAMP WITH TIME ZONE,
            archived_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS worker_usage_duplicate_archive (
            id UUID,
            run_id UUID,
            prompt_tokens INTEGER,
            completion_tokens INTEGER,
            total_tokens INTEGER,
            cost_usd NUMERIC(14, 8),
            duration_ms NUMERIC(14, 3),
            resource_json JSONB,
            provider_id TEXT,
            exact_model_id TEXT,
            trace_id TEXT,
            span_id TEXT,
            created_at TIMESTAMP WITH TIME ZONE,
            archived_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
        )
        """
    )

    # Archive-then-delete every duplicate past the earliest row per identity.
    # The archive insert is the record of what was removed: its row count for
    # this run equals the number of duplicates dropped.
    op.execute(
        """
        INSERT INTO worker_artifacts_duplicate_archive (
            id, run_id, artifact_id, kind, uri, sha256, size_bytes,
            metadata, trace_id, span_id, created_at
        )
        SELECT id, run_id, artifact_id, kind, uri, sha256, size_bytes,
               metadata, trace_id, span_id, created_at
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY run_id, uri, sha256
                       ORDER BY created_at ASC, id ASC
                   ) AS rn
            FROM worker_artifacts
        ) ranked
        WHERE rn > 1
        """
    )
    op.execute(
        """
        DELETE FROM worker_artifacts
        WHERE id IN (
            SELECT id FROM (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY run_id, uri, sha256
                           ORDER BY created_at ASC, id ASC
                       ) AS rn
                FROM worker_artifacts
            ) ranked
            WHERE rn > 1
        )
        """
    )
    op.execute(
        """
        INSERT INTO worker_usage_duplicate_archive (
            id, run_id, prompt_tokens, completion_tokens, total_tokens,
            cost_usd, duration_ms, resource_json, provider_id,
            exact_model_id, trace_id, span_id, created_at
        )
        SELECT id, run_id, prompt_tokens, completion_tokens, total_tokens,
               cost_usd, duration_ms, resource_json, provider_id,
               exact_model_id, trace_id, span_id, created_at
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY run_id
                       ORDER BY created_at ASC, id ASC
                   ) AS rn
            FROM worker_usage_records
        ) ranked
        WHERE rn > 1
        """
    )
    op.execute(
        """
        DELETE FROM worker_usage_records
        WHERE id IN (
            SELECT id FROM (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY run_id
                           ORDER BY created_at ASC, id ASC
                       ) AS rn
                FROM worker_usage_records
            ) ranked
            WHERE rn > 1
        )
        """
    )

    op.create_unique_constraint(
        "uq_worker_artifact_run_uri_sha256",
        "worker_artifacts",
        ["run_id", "uri", "sha256"],
    )
    op.create_unique_constraint(
        "uq_worker_usage_run_id",
        "worker_usage_records",
        ["run_id"],
    )


def downgrade() -> None:
    # Archive tables are retained on purpose: they hold the only record of
    # the duplicate rows this migration removed.
    op.drop_constraint(
        "uq_worker_usage_run_id", "worker_usage_records", type_="unique"
    )
    op.drop_constraint(
        "uq_worker_artifact_run_uri_sha256", "worker_artifacts", type_="unique"
    )
