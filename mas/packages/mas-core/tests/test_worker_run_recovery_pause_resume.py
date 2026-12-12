"""Kill-during-pause/resume restart persistence on disposable Postgres.

Each case drives a run to RUNNING with a durable checkpoint, starts
``pause()``/``resume()``, kills the controller task after the transitional
state (PAUSING / RESUMING) is committed but before the adapter
acknowledges, then drops the controller and its storage.  A brand-new
controller + storage against the same database must re-read the
transitional phase and the checkpoint cursor, must refuse to blindly
re-issue pause/resume side effects (explicit safe failure), and must
settle to exactly one terminal outcome under an explicit operator cancel.

The Postgres container is spawned by this module (pinned pgvector image,
free localhost port, random name/password) and removed in the fixture
finalizer on all paths.  The live deployment database is never touched;
without a working docker daemon the module skips rather than falling
back to any shared DSN.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import socket
import subprocess
import time
from contextlib import suppress
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mas_core.memory import models as t
from mas_core.memory.storage import AgentStorage
from mas_core.worker_contract import (
    NativeWorkerAdapter,
    WorkerRunController,
    WorkerRunError,
    WorkerRunRequest,
)

PG_IMAGE = "pgvector/pgvector:pg16@sha256:a36250871de0833b8757561c72f2477ef1ddd1101afa4e617fb552e0de514c6b"
TERMINAL_STATES = {"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"}
CHECKPOINT_SEQUENCE = 7
CHECKPOINT_STATE = {"cursor": CHECKPOINT_SEQUENCE, "next_step": "step-8"}


def _docker() -> str:
    return os.environ.get("AIAT_FAULT_DOCKER", "docker")


def _run(cmd: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def disposable_pg_dsn():
    docker = _docker()
    try:
        probe = _run([docker, "info", "--format", "{{.ServerVersion}}"], timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        pytest.skip(f"docker unavailable for disposable PG: {exc}")
    if probe.returncode != 0:
        pytest.skip(
            "docker daemon unavailable for disposable PG: "
            f"{(probe.stderr or probe.stdout).strip()[:300]}"
        )
    name = f"aiat-pause-recovery-{uuid4().hex[:10]}-pg"
    port = _free_port()
    password = secrets.token_urlsafe(18)
    started = _run(
        [
            docker, "run", "-d", "--rm", "--name", name,
            "-p", f"127.0.0.1:{port}:5432",
            "-e", "POSTGRES_USER=pausefault", "-e", f"POSTGRES_PASSWORD={password}",
            "-e", "POSTGRES_DB=pausefaultdb",
            PG_IMAGE,
        ],
        timeout=120,
    )
    if started.returncode != 0:
        _run([docker, "rm", "-f", "-v", name], timeout=60)
        pytest.skip(
            "disposable postgres failed to start: "
            f"{(started.stderr or started.stdout).strip()[:400]}"
        )
    try:
        deadline = time.time() + 90
        while time.time() < deadline:
            ready = _run(
                [docker, "exec", name, "pg_isready", "-U", "pausefault", "-d", "pausefaultdb"],
                timeout=15,
            )
            if ready.returncode == 0:
                break
            time.sleep(0.5)
        else:
            pytest.skip("disposable postgres did not become ready in 90s")
        # pg_isready also answers on the entrypoint's temporary init server,
        # which is then replaced; only the post-init server is stable.
        deadline = time.time() + 90
        while time.time() < deadline:
            logs = _run([docker, "logs", name], timeout=15)
            if "ready for start up" in (logs.stdout or "") + (logs.stderr or ""):
                break
            time.sleep(0.5)
        else:
            pytest.skip("disposable postgres never finished initdb in 90s")
        deadline = time.time() + 60
        while time.time() < deadline:
            probe_db = _run(
                [
                    docker, "exec", name, "psql", "-U", "pausefault",
                    "-d", "pausefaultdb", "-Atc", "SELECT 1",
                ],
                timeout=15,
            )
            if probe_db.returncode == 0 and (probe_db.stdout or "").strip() == "1":
                break
            time.sleep(0.5)
        else:
            pytest.skip("disposable postgres did not answer SQL in 60s")
        yield (
            f"postgresql+asyncpg://pausefault:{password}"
            f"@127.0.0.1:{port}/pausefaultdb"
        )
    finally:
        _run([docker, "rm", "-f", "-v", name], timeout=60)
        for _ in range(10):
            leftovers = _run(
                [docker, "ps", "-a", "--filter", f"name={name}", "--format", "{{.Names}}"],
                timeout=30,
            )
            if not [ln for ln in (leftovers.stdout or "").splitlines() if ln.strip()]:
                break
            time.sleep(0.5)
            _run([docker, "rm", "-f", "-v", name], timeout=60)


# ---------------------------------------------------------------------------
# minimal real schema: real worker tables, stub parents for their FKs
# ---------------------------------------------------------------------------

_STUB_PARENTS = (
    "CREATE TABLE projects (id UUID PRIMARY KEY)",
    "CREATE TABLE flows (id UUID PRIMARY KEY)",
    "CREATE TABLE flow_instances (id UUID PRIMARY KEY)",
    "CREATE TABLE flow_node_executions (id BIGINT PRIMARY KEY)",
    "CREATE TABLE worker_shell_versions (id UUID PRIMARY KEY)",
    "CREATE TABLE runtime_adapters (id UUID PRIMARY KEY)",
    "CREATE TABLE skill_bundles (id UUID PRIMARY KEY, worker_id UUID, steward_id UUID)",
    "CREATE TABLE steward_agents (id UUID PRIMARY KEY)",
    "CREATE TABLE model_resolution_snapshots (id UUID PRIMARY KEY)",
    "CREATE TABLE artifacts (id BIGINT PRIMARY KEY)",
)

_DROP_TABLES = (
    "worker_run_transitions", "worker_checkpoints", "worker_run_runtime_bindings",
    "worker_runs", "worker_registry", "skill_bundles", "runtime_adapters",
    "worker_shell_versions", "flow_node_executions", "flow_instances", "flows",
    "projects", "steward_agents", "model_resolution_snapshots", "artifacts",
)


async def _reset_schema(dsn: str) -> None:
    engine = create_async_engine(dsn)
    try:
        async with engine.begin() as conn:
            for name in _DROP_TABLES:
                await conn.execute(sa.text(f"DROP TABLE IF EXISTS {name} CASCADE"))

            def _create(sync_conn) -> None:
                for ddl in _STUB_PARENTS:
                    sync_conn.execute(sa.text(ddl))
                for table in (
                    t.worker_registry,
                    t.worker_runs,
                    t.worker_run_transitions,
                    t.worker_checkpoints,
                    t.worker_run_runtime_bindings,
                ):
                    table.create(sync_conn, checkfirst=True)

            await conn.run_sync(_create)
    finally:
        await engine.dispose()


class _CountingAdapter(NativeWorkerAdapter):
    """Pause/resume adapter that can hang at the ack point to simulate a kill."""

    def __init__(self, *, hang_pause: bool = False, hang_resume: bool = False) -> None:
        async def _worker(_request: Any, _adapter: Any) -> Any:  # never dispatched
            raise AssertionError("fixture adapter is never dispatched")

        super().__init__(_worker, worker_id="pause-recovery-worker")
        self.hang_pause = hang_pause
        self.hang_resume = hang_resume
        self.pause_calls = 0
        self.resume_calls = 0
        self.cancel_calls = 0
        self.pause_entered = asyncio.Event()
        self.resume_entered = asyncio.Event()
        self.resume_checkpoint_ids: list[UUID | None] = []

    async def pause(self, request: Any) -> None:
        self.pause_calls += 1
        self.pause_entered.set()
        if self.hang_pause:
            await asyncio.Event().wait()

    async def resume(self, request: Any) -> None:
        self.resume_calls += 1
        self.resume_checkpoint_ids.append(request.checkpoint_id)
        self.resume_entered.set()
        if self.hang_resume:
            await asyncio.Event().wait()

    async def cancel(self, request: Any) -> None:
        # Pre-receipt acknowledgement path: controller settlement proceeds
        # idempotently against the observed state.
        self.cancel_calls += 1
        return None


async def _wait_for_state(controller: WorkerRunController, run_id: UUID, state: str) -> dict[str, Any]:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        row = await controller.get_run(run_id)
        if row is not None and row.get("state") == state:
            return row
        await asyncio.sleep(0.02)
    raise AssertionError(f"run did not reach {state} within 10s")


async def _kill_task(task: asyncio.Task) -> None:
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


async def _running_run_with_checkpoint(
    dsn: str, *, label: str
) -> tuple[AgentStorage, WorkerRunController, UUID, UUID, dict[str, Any]]:
    """Create a RUNNING run with one durable checkpoint; returns the live stack."""
    storage = AgentStorage(dsn)
    await storage.connect()
    worker_id = uuid4()
    async with storage.engine.begin() as conn:
        await conn.execute(
            t.worker_registry.insert().values(
                id=worker_id, name=f"pause-recovery-{label}", adapter_type="native"
            )
        )
    controller = WorkerRunController(storage=storage)
    request = WorkerRunRequest(
        idempotency_key=f"pause-recovery-{label}-{uuid4().hex[:8]}",
        worker_id="pause-recovery-worker",
        task_type="pause-recovery",
    )
    created = await controller.create_run(request, worker_registry_id=worker_id)
    assert created["state"] == "CREATED"
    checkpoint = await storage.create_worker_checkpoint(
        run_id=request.run_id,
        sequence=CHECKPOINT_SEQUENCE,
        state=dict(CHECKPOINT_STATE),
        resumable=True,
    )
    for expected, target in (
        ("CREATED", "QUEUED"),
        ("QUEUED", "VALIDATING"),
        ("VALIDATING", "READY"),
        ("READY", "DISPATCHING"),
        ("DISPATCHING", "RUNNING"),
    ):
        moved = await controller.transition(request.run_id, target, expected=expected)
        assert moved is not None and moved["state"] == target
    assert (await _wait_for_state(controller, request.run_id, "RUNNING"))["state"] == "RUNNING"
    return storage, controller, worker_id, request.run_id, checkpoint


async def _reopen(
    dsn: str,
) -> tuple[AgentStorage, WorkerRunController]:
    """Fresh storage + controller over the same DB, as after a process restart."""
    storage = AgentStorage(dsn)
    await storage.connect()
    return storage, WorkerRunController(storage=storage)


async def _assert_reopen_safe_failure_then_single_terminal(
    *,
    dsn: str,
    first_storage: AgentStorage,
    run_id: UUID,
    checkpoint_id: UUID,
    stuck_state: str,
    forbidden_after: str,
) -> None:
    """Drop the pre-kill stack, reopen cold, and prove the safe-failure contract."""
    await first_storage.close()
    storage, reopened = await _reopen(dsn)
    adapter = _CountingAdapter()
    try:
        # Phase + checkpoint cursor are re-read from Postgres, not memory.
        row = await reopened.get_run(run_id)
        assert row is not None and row["state"] == stuck_state

        checkpoints = await storage.list_worker_checkpoints(run_id)
        assert len(checkpoints) == 1
        assert checkpoints[0]["id"] == checkpoint_id
        assert checkpoints[0]["sequence"] == CHECKPOINT_SEQUENCE
        assert checkpoints[0]["state_json"] == CHECKPOINT_STATE
        assert checkpoints[0]["resumable"] is True

        # No blind re-issue of protected effects on a transitional phase:
        # explicit safe failures, and the new adapter is never invoked.
        with pytest.raises(WorkerRunError) as resume_exc:
            await reopened.resume(
                run_id, adapter, requested_by="recovery-test", checkpoint_id=checkpoint_id
            )
        assert resume_exc.value.code == "RUN_NOT_RESUMABLE"
        assert resume_exc.value.details.get("state") == stuck_state

        with pytest.raises(WorkerRunError) as pause_exc:
            await reopened.pause(
                run_id, adapter, reason="recovery re-pause", requested_by="recovery-test"
            )
        assert pause_exc.value.code == "RUN_NOT_PAUSABLE"
        assert pause_exc.value.details.get("state") == stuck_state

        assert adapter.pause_calls == 0
        assert adapter.resume_calls == 0
        assert adapter.cancel_calls == 0
        assert (await reopened.get_run(run_id))["state"] == stuck_state  # type: ignore[index]

        # One explicit operator decision settles exactly one terminal outcome.
        settled = await reopened.cancel(
            run_id,
            adapter,
            reason="operator settles run interrupted mid-transition",
            requested_by="recovery-test",
            force=True,
        )
        assert settled is not None and settled["state"] == "CANCELLED"
        assert adapter.cancel_calls == 1

        # Idempotent: a duplicate cancel observes the terminal row as-is.
        again = await reopened.cancel(
            run_id,
            adapter,
            reason="duplicate operator cancel",
            requested_by="recovery-test",
            force=True,
        )
        assert again is not None and again["state"] == "CANCELLED"
        assert adapter.cancel_calls == 1

        transitions = await storage.list_worker_run_transitions(run_id)
        visited = [tr["to_state"] for tr in transitions]
        assert visited[-1] == "CANCELLED"
        assert sum(1 for s in visited if s in TERMINAL_STATES) == 1
        assert forbidden_after not in visited[visited.index(stuck_state):]
        # Failed safe-failure attempts wrote no extra checkpoints/effects.
        assert len(await storage.list_worker_checkpoints(run_id)) == 1
    finally:
        await storage.close()


@pytest.mark.asyncio
async def test_kill_during_pausing_reopens_pausing_and_settles_once(disposable_pg_dsn: str) -> None:
    await _reset_schema(disposable_pg_dsn)
    storage, controller, _worker_id, run_id, checkpoint = await _running_run_with_checkpoint(
        disposable_pg_dsn, label="pausing"
    )

    hanging = _CountingAdapter(hang_pause=True)
    pause_task = asyncio.create_task(
        controller.pause(run_id, hanging, reason="fixture pause", requested_by="fixture")
    )
    await asyncio.wait_for(hanging.pause_entered.wait(), timeout=10)
    assert (await _wait_for_state(controller, run_id, "PAUSING"))["state"] == "PAUSING"
    assert hanging.pause_calls == 1

    # Simulate kill: cancel the in-flight pause, drop controller + storage.
    await _kill_task(pause_task)
    del controller, hanging

    await _assert_reopen_safe_failure_then_single_terminal(
        dsn=disposable_pg_dsn,
        first_storage=storage,
        run_id=run_id,
        checkpoint_id=checkpoint["id"],
        stuck_state="PAUSING",
        forbidden_after="PAUSED",
    )


@pytest.mark.asyncio
async def test_kill_during_resuming_reopens_resuming_and_settles_once(disposable_pg_dsn: str) -> None:
    await _reset_schema(disposable_pg_dsn)
    storage, controller, _worker_id, run_id, checkpoint = await _running_run_with_checkpoint(
        disposable_pg_dsn, label="resuming"
    )

    # Reach PAUSED through the normal acknowledged path first.
    pausing_adapter = _CountingAdapter()
    paused = await controller.pause(
        run_id, pausing_adapter, reason="fixture pause", requested_by="fixture"
    )
    assert paused is not None and paused["state"] == "PAUSED"
    assert pausing_adapter.pause_calls == 1

    hanging = _CountingAdapter(hang_resume=True)
    resume_task = asyncio.create_task(
        controller.resume(
            run_id,
            hanging,
            requested_by="fixture",
            checkpoint_id=checkpoint["id"],
        )
    )
    await asyncio.wait_for(hanging.resume_entered.wait(), timeout=10)
    assert (await _wait_for_state(controller, run_id, "RESUMING"))["state"] == "RESUMING"
    assert hanging.resume_calls == 1
    assert hanging.resume_checkpoint_ids == [checkpoint["id"]]

    # Simulate kill: cancel the in-flight resume, drop controller + storage.
    await _kill_task(resume_task)
    del controller, hanging, pausing_adapter

    await _assert_reopen_safe_failure_then_single_terminal(
        dsn=disposable_pg_dsn,
        first_storage=storage,
        run_id=run_id,
        checkpoint_id=checkpoint["id"],
        stuck_state="RESUMING",
        forbidden_after="RUNNING",
    )
