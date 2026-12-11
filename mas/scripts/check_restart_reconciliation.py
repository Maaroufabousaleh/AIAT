"""Restart-reconciliation proof for a durable worker-run runtime binding.

Starts a throwaway stack (pinned ``pgvector/pgvector:pg16`` and
``redis:7.2-alpine`` images from the Level-A compose profile, on disjoint
high ports under a unique container prefix), migrates Postgres with the real
Alembic chain, then runs a WorkerRun through ``WorkerRunController`` with a
deterministic file worker whose session record is durable on disk:

1. Phase 1 (subprocess): registers a fixture worker and calls
   ``WorkerRunController.execute``.  The adapter accepts the run with a
   persistent ``runtime_run_id``, the controller persists the durable
   ``worker_run_runtime_bindings`` row (status RUNNING), and the external
   runtime record (session file + artifact files) is written and fsynced.
   The consuming process then hangs mid-collection, exactly where a killed
   orchestrator would strand the run.
2. The parent observes the RUNNING binding in Postgres, then SIGKILLs the
   phase-1 process (``kill -9`` equivalent; no cleanup handlers run).
3. Phase 2 (fresh subprocess): a brand-new ``AgentStorage``,
   ``WorkerRunController``, and adapter instance (empty in-memory maps)
   query the binding from storage, call ``controller.reconcile`` (which
   prefers the durable binding over legacy transition metadata and records
   the observation on the binding without mutating canonical state), then
   settle the canonical run exactly once from the reconciled session
   record.  A second reconcile + a repeated settlement attempt must be
   no-ops: no duplicate execution, no duplicate terminal transition.

Assertions cover: binding queried from storage with the phase-1
``runtime_run_id``, reconciled terminal status, exactly one binding row,
exactly one RUNNING->SUCCEEDED transition, session execution count still 1,
session/artifact bytes unchanged across the restart, and artifact refs in
the settled result matching the session record.  Containers and the
throwaway workdir are removed in a ``finally`` block (cleanup verified by
container-name filter); only the evidence JSON is retained.  Nothing
attaches to ``mas_*`` volumes or networks, and no production code is
modified.  Output is secret-safe: the disposable DSN/password never enter
the evidence report.  Exit codes: 0 pass, 1 fail, 2 blocked.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
import uuid
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

MAS_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = MAS_ROOT / "packages" / "mas-core"
if str(CORE_ROOT) not in sys.path:
    sys.path.insert(0, str(CORE_ROOT))

from mas_core.worker_contract.adapters import BaseWorkerAdapter  # noqa: E402
from mas_core.worker_contract.models import (  # noqa: E402
    ArtifactKind,
    WorkerArtifact,
    WorkerResult,
    WorkerRunRequest,
    WorkerRuntimeStatus,
    WorkerUsage,
)

SCHEMA_VERSION = "aiat.worker-restart-reconciliation.v1"
PG_IMAGE = "pgvector/pgvector:pg16@sha256:a36250871de0833b8757561c72f2477ef1ddd1101afa4e617fb552e0de514c6b"
REDIS_IMAGE = "redis:7.2-alpine@sha256:05a97a479bc73de66f087dc05b569010772880f778cc8671fa6b8aadee32e5c6"
DEFAULT_EVIDENCE = MAS_ROOT / "docs" / "provenance" / "worker_restart_reconciliation.json"
WORKER_NAME = "aiat-restart-reconciliation-fixture"


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _docker() -> list[str]:
    return [os.environ.get("AIAT_RESTART_RECON_DOCKER", "docker")]


def _run(cmd: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def _docker_ok() -> tuple[bool, str]:
    try:
        r = _run(_docker() + ["info", "--format", "{{.ServerVersion}}"], timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"docker unavailable: {type(exc).__name__}"
    if r.returncode != 0:
        return False, "docker daemon unavailable"
    return True, (r.stdout or "").strip()

def _cleanup_containers(prefix: str, names: list[str]) -> dict[str, Any]:
    for name in names:
        with suppress(Exception):
            _run(_docker() + ["rm", "-f", name], timeout=60)
    leftovers: list[str] = []
    r = _run(
        _docker() + ["ps", "-a", "--filter", f"name={prefix}", "--format", "{{.Names}}"],
        timeout=60,
    )
    if r.returncode == 0:
        leftovers = [line.strip() for line in (r.stdout or "").splitlines() if line.strip()]
    return {"prefix": prefix, "leftover_containers": leftovers, "cleanup_verified": not leftovers}

def _append_event(path: Path | None, record: dict[str, Any]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _read_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            events.append(value)
    return events


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _artifact_specs(runtime_run_id: str) -> list[tuple[str, str, bytes]]:
    return [
        (
            "report.json",
            "application/json",
            json.dumps(
                {"runtime_run_id": runtime_run_id, "outcome": "SUCCEEDED", "fixture": True},
                sort_keys=True,
            ).encode("utf-8"),
        ),
        (
            "worker.log",
            "text/plain",
            f"deterministic file worker log for {runtime_run_id}\n".encode("utf-8"),
        ),
    ]


def _artifact_refs(runtime_run_id: str) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    for name, mime_type, content in _artifact_specs(runtime_run_id):
        refs.append(
            {
                "kind": ArtifactKind.REPORT.value if name.endswith(".json") else ArtifactKind.LOG.value,
                "name": name,
                "uri": f"file-session://{runtime_run_id}/{name}",
                "sha256": hashlib.sha256(content).hexdigest(),
                "size_bytes": len(content),
                "mime_type": mime_type,
            }
        )
    return refs


class DeterministicFileWorkerAdapter(BaseWorkerAdapter):
    """File-backed stand-in for a durable external runtime (e.g. OpenCode).

    The session record is the external runtime's durable state: it survives
    the consuming process.  ``reconcile`` mirrors the OpenCode adapter's
    shape (``worker_registry/runtime_adapters.py``): consult the process-local
    base state first, then perform a durable lookup keyed by the persisted
    ``runtime_run_id`` supplied by the controller.
    """

    runtime_type = "deterministic-file"
    runtime_version = "fixture-v1"

    def __init__(self, *, worker_id: str, session_root: Path, hang_after_session: bool) -> None:
        super().__init__(worker_id=worker_id, runtime_version=self.runtime_version)
        self.session_root = session_root
        self.hang_after_session = hang_after_session
        self.execute_invocations = 0

    def _acceptance_runtime_run_id(self, request: WorkerRunRequest) -> str:
        return f"file-session-{request.run_id}"

    def _session_path(self, runtime_run_id: str) -> Path:
        return self.session_root / f"{runtime_run_id}.json"

    async def _execute(self, request: WorkerRunRequest) -> WorkerResult:
        self.execute_invocations += 1
        runtime_run_id = f"file-session-{request.run_id}"
        artifact_root = self.session_root / "artifacts" / str(request.run_id)
        artifact_root.mkdir(parents=True, exist_ok=True)
        for name, _mime_type, content in _artifact_specs(runtime_run_id):
            target = artifact_root / name
            with target.open("wb") as fh:
                fh.write(content)
                fh.flush()
                os.fsync(fh.fileno())
        session_path = self._session_path(runtime_run_id)
        execution_count = 0
        if session_path.exists():
            with suppress(Exception):
                execution_count = int(json.loads(session_path.read_text(encoding="utf-8")).get("execution_count") or 0)
        record = {
            "runtime_run_id": runtime_run_id,
            "run_id": str(request.run_id),
            "status": "SUCCEEDED",
            "terminal": True,
            "execution_count": execution_count + 1,
            "artifact_refs": _artifact_refs(runtime_run_id),
            "output": {"outcome": "SUCCEEDED", "fixture": True},
        }
        tmp_path = session_path.with_suffix(".json.tmp")
        with tmp_path.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True, indent=2) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        tmp_path.replace(session_path)
        if self.hang_after_session:
            # The external runtime has finished; the consuming process hangs
            # collecting results.  This is the strand point the parent kills.
            await asyncio.Event().wait()
        return _result_from_session(
            request=request,
            worker_id=self.worker_id,
            record=record,
        )

    async def reconcile(
        self,
        run_id: UUID,
        *,
        runtime_run_id: str | None = None,
    ) -> WorkerRuntimeStatus:
        local = await super().reconcile(run_id, runtime_run_id=runtime_run_id)
        session_id = runtime_run_id or local.runtime_run_id
        if not session_id:
            return local
        session_path = self._session_path(str(session_id))
        if not session_path.exists():
            # Fresh-process instances (the restart case) have empty base maps,
            # so ``local`` is UNKNOWN here and the durable lookup below is the
            # only source.  A live in-process adapter keeps its local answer.
            if local.status != "UNKNOWN":
                return local
            return WorkerRuntimeStatus(
                run_id=run_id,
                status="UNKNOWN",
                runtime_run_id=str(session_id),
                details={"source": "file_session", "session_present": False},
            )
        record = json.loads(session_path.read_text(encoding="utf-8"))
        status = str(record.get("status") or "UNKNOWN").upper()
        return WorkerRuntimeStatus(
            run_id=run_id,
            status=status,
            terminal=bool(record.get("terminal")),
            runtime_run_id=str(session_id),
            details={
                "source": "file_session",
                "session_present": True,
                "execution_count": int(record.get("execution_count") or 0),
                "artifact_refs": record.get("artifact_refs") or [],
                "output": record.get("output") or {},
            },
        )


def _result_from_session(*, request: WorkerRunRequest, worker_id: str, record: dict[str, Any]) -> WorkerResult:
    return WorkerResult(
        run_id=request.run_id,
        worker_id=worker_id,
        success=True,
        output=record.get("output") or {},
        artifacts=[
            WorkerArtifact(
                kind=ArtifactKind(str(ref.get("kind") or "other")),
                name=str(ref["name"]),
                uri=str(ref["uri"]),
                sha256=str(ref["sha256"]),
                size_bytes=int(ref["size_bytes"]),
                mime_type=str(ref.get("mime_type") or "application/octet-stream"),
            )
            for ref in (record.get("artifact_refs") or [])
        ],
        usage=WorkerUsage(prompt_tokens=0, completion_tokens=0, duration_ms=1),
        completion_criteria={"criterion": "restart-reconciliation"},
    )


# ---------------------------------------------------------------------------
# Phase workers (subprocesses)
# ---------------------------------------------------------------------------


async def _phase1(args: argparse.Namespace) -> int:
    from mas_core.memory.storage import AgentStorage
    from mas_core.worker_contract.controller import WorkerRunController

    result_file = Path(args.result_file)
    session_root = Path(args.session_root)
    run_id = UUID(args.run_id)
    storage = AgentStorage(args.dsn)
    await storage.connect()
    try:
        registered = await storage.register_worker(
            name=f"{WORKER_NAME}-{args.run_id[:8]}",
            worker_id=UUID(args.worker_registry_id),
            adapter_type="native",
            adapter_config={"fixture": "restart-reconciliation"},
            sandbox_profile="standard",
            status="ACTIVE",
            version="fixture-v1",
            source_repo="internal-fixture",
            source_revision="restart-reconciliation-v1",
            version_pin="fixture-v1",
            evaluation_status="fixture-only",
            adapter_entrypoint="DeterministicFileWorkerAdapter",
            isolation_mode="native",
            model_mode="aiat_gateway",
        )
        canonical_worker_id = UUID(str(registered["id"]))
        _append_event(
            result_file,
            {"stage": "registered", "worker_registry_id": str(canonical_worker_id)},
        )
        request = WorkerRunRequest(
            run_id=run_id,
            idempotency_key=f"restart-reconciliation-{run_id}",
            worker_id=str(canonical_worker_id),
            task_type="restart_reconciliation_fixture",
            task_input={"operation": "restart-reconciliation"},
            trace_id=f"restart-reconciliation-{run_id}",
            span_id=f"restart-reconciliation-{run_id}-span",
            timeout_seconds=3600,
        )
        adapter = DeterministicFileWorkerAdapter(
            worker_id=str(canonical_worker_id),
            session_root=session_root,
            hang_after_session=True,
        )

        async def _mark_when_session_ready() -> None:
            session_path = session_root / f"file-session-{run_id}.json"
            while not session_path.exists():
                await asyncio.sleep(0.05)
            _append_event(
                result_file,
                {
                    "stage": "session_ready",
                    "runtime_run_id": f"file-session-{run_id}",
                    "execute_invocations": adapter.execute_invocations,
                },
            )

        watcher = asyncio.create_task(_mark_when_session_ready())
        try:
            await WorkerRunController(storage=storage).execute(
                request,
                adapter,
                worker_registry_id=canonical_worker_id,
            )
        finally:
            watcher.cancel()
            with suppress(Exception):
                await watcher
    finally:
        with suppress(Exception):
            await storage.close()
    return 0


async def _phase2(args: argparse.Namespace) -> int:
    from mas_core.memory.storage import AgentStorage
    from mas_core.worker_contract.controller import WorkerRunController

    result_file = Path(args.result_file)
    session_root = Path(args.session_root)
    run_id = UUID(args.run_id)
    worker_registry_id = UUID(args.worker_registry_id)
    storage = AgentStorage(args.dsn)
    await storage.connect()
    try:
        controller = WorkerRunController(storage=storage)
        adapter = DeterministicFileWorkerAdapter(
            worker_id=str(worker_registry_id),
            session_root=session_root,
            hang_after_session=False,
        )
        binding = await storage.get_worker_runtime_binding(run_id)
        runtime_run_id = str(binding["runtime_run_id"]) if binding and binding.get("runtime_run_id") else None
        observed = await controller.reconcile(run_id, adapter)
        row_after_reconcile = await controller.get_run(run_id)
        binding_after_reconcile = await storage.get_worker_runtime_binding(run_id)
        outcome: dict[str, Any] = {
            "binding_runtime_run_id": runtime_run_id,
            "binding_status_before_settle_lookup": str(binding_after_reconcile.get("status") or "") if binding_after_reconcile else None,
            "observed_status": observed.status,
            "observed_terminal": observed.terminal,
            "observed_runtime_run_id": observed.runtime_run_id,
            "observed_details": observed.details,
            "canonical_state_after_reconcile": str((row_after_reconcile or {}).get("state") or "UNKNOWN"),
            "adapter_execute_invocations": adapter.execute_invocations,
        }
        settled_state = None
        if observed.terminal and observed.status == "SUCCEEDED" and runtime_run_id is not None:
            session_record = json.loads(
                (session_root / f"{runtime_run_id}.json").read_text(encoding="utf-8")
            )
            request = WorkerRunRequest(
                run_id=run_id,
                idempotency_key=f"restart-reconciliation-{run_id}",
                worker_id=str(worker_registry_id),
                task_type="restart_reconciliation_fixture",
                task_input={"operation": "restart-reconciliation"},
            )
            result = _result_from_session(
                request=request,
                worker_id=str(worker_registry_id),
                record=session_record,
            )
            settled = await controller.transition(
                run_id,
                "SUCCEEDED",
                expected="RUNNING",
                result=result.model_dump(mode="json"),
                reason="restart reconciliation: durable session reported terminal success",
                actor="restart-reconciliation-harness",
            )
            settled_state = str((settled or {}).get("state") or None) if settled else None
            # Exactly-once probe: repeating the settlement must be a no-op.
            repeat = await controller.transition(
                run_id,
                "SUCCEEDED",
                expected="RUNNING",
                result=result.model_dump(mode="json"),
                reason="restart reconciliation repeat probe",
                actor="restart-reconciliation-harness",
            )
            outcome["settlement_repeat_returned_none"] = repeat is None
        outcome["settled_state"] = settled_state
        observed_again = await controller.reconcile(run_id, adapter)
        outcome["second_reconcile_status"] = observed_again.status
        outcome["second_reconcile_runtime_run_id"] = observed_again.runtime_run_id
        outcome["adapter_execute_invocations_after"] = adapter.execute_invocations
        _append_event(result_file, {"stage": "phase2_done", **outcome})
    finally:
        with suppress(Exception):
            await storage.close()
    return 0


# ---------------------------------------------------------------------------
# Parent harness
# ---------------------------------------------------------------------------


class RestartReconciliation:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.prefix = f"aiat-restart-recon-{uuid.uuid4().hex[:10]}"
        self.pg_name = f"{self.prefix}-pg"
        self.redis_name = f"{self.prefix}-redis"
        self.pg_port = _free_port()
        self.redis_port = _free_port()
        self.pg_password = secrets.token_urlsafe(18)
        self.dsn = (
            f"postgresql+asyncpg://recon:{self.pg_password}"
            f"@127.0.0.1:{self.pg_port}/recondb"
        )
        self.run_id = uuid.uuid4()
        self.worker_registry_id = uuid.uuid4()
        self.runtime_run_id = f"file-session-{self.run_id}"
        self.workdir = MAS_ROOT / ".restart-reconciliation-tmp"
        self.session_root = self.workdir / "sessions"
        self.defects: list[str] = []
        self.scenario: dict[str, Any] = {}

    def _scrub(self, text: str) -> str:
        return text.replace(self.pg_password, "***").replace(self.dsn, "***")

    def start_containers(self) -> None:
        docker = _docker()
        r = _run(
            docker
            + [
                "run", "-d", "--rm", "--name", self.pg_name,
                "-p", f"127.0.0.1:{self.pg_port}:5432",
                "-e", "POSTGRES_USER=recon", "-e", f"POSTGRES_PASSWORD={self.pg_password}",
                "-e", "POSTGRES_DB=recondb",
                PG_IMAGE,
            ],
            timeout=120,
        )
        if r.returncode != 0:
            raise RuntimeError(f"postgres start failed: {(r.stderr or r.stdout).strip()[:400]}")
        r = _run(
            docker
            + [
                "run", "-d", "--rm", "--name", self.redis_name,
                "-p", f"127.0.0.1:{self.redis_port}:6379",
                REDIS_IMAGE, "redis-server", "--save", "", "--appendonly", "no",
            ],
            timeout=120,
        )
        if r.returncode != 0:
            raise RuntimeError(f"redis start failed: {(r.stderr or r.stdout).strip()[:400]}")
        deadline = time.time() + 90
        while time.time() < deadline:
            r = _run(_docker() + ["exec", self.pg_name, "pg_isready", "-U", "recon", "-d", "recondb"], timeout=15)
            if r.returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("postgres did not become ready in 90s")
        deadline = time.time() + 60
        while time.time() < deadline:
            r = _run(_docker() + ["exec", self.redis_name, "redis-cli", "ping"], timeout=15)
            if "PONG" in (r.stdout or ""):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("redis did not become ready in 60s")

    def migrate(self) -> str | None:
        env = dict(os.environ)
        env["PGBOUNCER_DSN"] = self.dsn
        env["PYTHONPATH"] = str(CORE_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        r = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(MAS_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        if r.returncode != 0:
            tail = ((r.stderr or "") + (r.stdout or ""))[-2000:]
            raise RuntimeError(f"alembic upgrade head failed: {tail}")
        return None

    def _worker_cmd(self, mode: str, result_file: Path) -> list[str]:
        return [
            sys.executable,
            str(Path(__file__).resolve()),
            mode,
            "--dsn",
            self.dsn,
            "--run-id",
            str(self.run_id),
            "--worker-registry-id",
            str(self.worker_registry_id),
            "--session-root",
            str(self.session_root),
            "--result-file",
            str(result_file),
        ]

    def _wait_for_stage(self, path: Path, stage: str, timeout: float = 120.0) -> list[dict[str, Any]]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = _read_events(path)
            if any(e.get("stage") == stage for e in events):
                return events
            time.sleep(0.1)
        raise TimeoutError(f"worker never reached stage {stage!r}; events={_read_events(path)}")

    async def _storage(self):
        from mas_core.memory.storage import AgentStorage

        storage = AgentStorage(self.dsn)
        await storage.connect()
        return storage
    async def _await_running_binding(self, storage: Any, timeout: float = 120.0) -> dict[str, Any] | None:
        deadline = time.time() + timeout
        last: dict[str, Any] | None = None
        while time.time() < deadline:
            last = await storage.get_worker_runtime_binding(self.run_id)
            if last is not None and str(last.get("status") or "") == "RUNNING":
                return last
            time.sleep(0.25)
        return last

    async def run_scenario(self) -> None:
        import sqlalchemy as sa

        phase1_file = self.workdir / "phase1-events.jsonl"
        phase2_file = self.workdir / "phase2-events.jsonl"
        storage = await self._storage()
        try:
            migration_version: str | None = None
            async with storage.engine.connect() as connection:
                with suppress(Exception):
                    migration_version = await connection.scalar(
                        sa.text("SELECT version_num FROM alembic_version")
                    )
            self.scenario["migration_version"] = migration_version

            proc = subprocess.Popen(
                self._worker_cmd("--phase1-worker", phase1_file),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            session_sha_before: str | None = None
            artifact_shas_before: dict[str, str] = {}
            binding_before_kill: dict[str, Any] | None = None
            kill_info: dict[str, Any] = {}
            try:
                events_before_kill = self._wait_for_stage(phase1_file, "session_ready")
                binding_before_kill = await self._await_running_binding(storage)
                session_path = self.session_root / f"{self.runtime_run_id}.json"
                if session_path.exists():
                    session_sha_before = _sha256_file(session_path)
                    for ref in json.loads(session_path.read_text(encoding="utf-8")).get("artifact_refs") or []:
                        artifact_path = (
                            self.session_root / "artifacts" / str(self.run_id) / str(ref.get("name"))
                        )
                        if artifact_path.exists():
                            artifact_shas_before[str(ref["uri"])] = _sha256_file(artifact_path)
                proc.send_signal(signal.SIGKILL)
                rc = proc.wait(timeout=30)
                tail = ""
                if proc.stdout is not None:
                    with suppress(Exception):
                        tail = proc.stdout.read() or ""
                kill_info = {
                    "worker_pid": proc.pid,
                    "kill_signal": "SIGKILL",
                    "worker_exit_code": rc,
                    "events_before_kill": events_before_kill,
                    "worker_output_tail": self._scrub(tail[-500:]),
                }
            except Exception:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=30)
                raise

            run_before_restart = await storage.get_worker_run(self.run_id)
            events_before_restart = await storage.list_worker_events(self.run_id)
            transitions_before_restart = await storage.list_worker_run_transitions(self.run_id)
            self.scenario.update(
                {
                    "run_id": str(self.run_id),
                    "runtime_run_id": self.runtime_run_id,
                    "kill": kill_info,
                    "binding_before_kill": {
                        "status": str(binding_before_kill.get("status") or "") if binding_before_kill else None,
                        "runtime_run_id": str(binding_before_kill.get("runtime_run_id") or "") if binding_before_kill else None,
                        "attempt_count": int(binding_before_kill.get("attempt_count") or 0) if binding_before_kill else None,
                        "runtime_type": str(binding_before_kill.get("runtime_type") or "") if binding_before_kill else None,
                    },
                    "canonical_state_before_restart": str((run_before_restart or {}).get("state") or "UNKNOWN"),
                    "event_count_before_restart": len(events_before_restart),
                    "transition_count_before_restart": len(transitions_before_restart),
                    "session_sha256_before_kill": session_sha_before,
                    "artifact_sha256_before_kill": artifact_shas_before,
                }
            )
            if binding_before_kill is None or str(binding_before_kill.get("runtime_run_id") or "") != self.runtime_run_id:
                self.defects.append(
                    "durable binding missing/mismatched before kill "
                    f"(mas_core/memory/storage.py get_worker_runtime_binding): {binding_before_kill!r:.200}"
                )
            if str((run_before_restart or {}).get("state") or "") != "RUNNING":
                self.defects.append(
                    f"canonical run not RUNNING before restart: {(run_before_restart or {}).get('state')!r}"
                )

            # --- Restart: fresh subprocess, fresh controller/adapter ---
            r = _run(self._worker_cmd("--phase2-worker", phase2_file), timeout=180)
            phase2_events = _read_events(phase2_file)
            phase2_done = next(
                (e for e in phase2_events if e.get("stage") == "phase2_done"), {}
            )
            self.scenario["phase2"] = {
                "exit_code": r.returncode,
                "events": phase2_events,
                "output_tail": self._scrub(((r.stdout or "") + (r.stderr or ""))[-500:]),
            }
            if r.returncode != 0:
                self.defects.append(f"phase2 restart worker exited {r.returncode}: {self._scrub((r.stderr or '')[-400:])}")
            if not phase2_done:
                self.defects.append("phase2 restart worker produced no phase2_done event")

            final_run = await storage.get_worker_run(self.run_id)
            final_binding = await storage.get_worker_runtime_binding(self.run_id)
            final_transitions = await storage.list_worker_run_transitions(self.run_id)
            final_events = await storage.list_worker_events(self.run_id)
            async with storage.engine.connect() as connection:
                binding_row_count = await connection.scalar(
                    sa.text("SELECT count(*) FROM worker_run_runtime_bindings WHERE run_id = :run_id"),
                    {"run_id": self.run_id},
                )
            terminal_transitions = [
                t
                for t in final_transitions
                if str(t.get("from_state") or "") == "RUNNING" and str(t.get("to_state") or "") == "SUCCEEDED"
            ]
            session_path = self.session_root / f"{self.runtime_run_id}.json"
            session_record = (
                json.loads(session_path.read_text(encoding="utf-8")) if session_path.exists() else {}
            )
            session_sha_after = _sha256_file(session_path) if session_path.exists() else None
            result_json = (final_run or {}).get("result_json") or {}
            result_artifact_uris = sorted(
                str(a.get("uri") or "") for a in (result_json.get("artifacts") or [])
            )
            session_artifact_uris = sorted(
                str(ref.get("uri") or "") for ref in (session_record.get("artifact_refs") or [])
            )
            artifact_shas_after: dict[str, str] = {}
            for ref in session_record.get("artifact_refs") or []:
                artifact_path = self.session_root / "artifacts" / str(self.run_id) / str(ref.get("name"))
                if artifact_path.exists():
                    artifact_shas_after[str(ref["uri"])] = _sha256_file(artifact_path)
            self.scenario["final"] = {
                "canonical_state": str((final_run or {}).get("state") or "UNKNOWN"),
                "binding_status": str((final_binding or {}).get("status") or "") if final_binding else None,
                "binding_runtime_run_id": str((final_binding or {}).get("runtime_run_id") or "") if final_binding else None,
                "binding_row_count": int(binding_row_count or 0),
                "terminal_transition_count_running_to_succeeded": len(terminal_transitions),
                "event_count": len(final_events),
                "transition_count": len(final_transitions),
                "session_execution_count": int(session_record.get("execution_count") or 0),
                "session_sha256_after_phase2": session_sha_after,
                "artifact_sha256_after_phase2": artifact_shas_after,
                "result_artifact_uris": result_artifact_uris,
                "session_artifact_uris": session_artifact_uris,
            }

            # --- Assertions ---
            if phase2_done.get("binding_runtime_run_id") != self.runtime_run_id:
                self.defects.append(
                    "phase2 did not query the durable binding runtime_run_id from storage "
                    f"(mas_core/worker_contract/controller.py:561 reconcile binding reader): {phase2_done.get('binding_runtime_run_id')!r}"
                )
            if phase2_done.get("observed_status") != "SUCCEEDED" or not phase2_done.get("observed_terminal"):
                self.defects.append(
                    f"reconcile after restart did not observe terminal SUCCEEDED: {phase2_done.get('observed_status')!r}"
                )
            if phase2_done.get("observed_runtime_run_id") != self.runtime_run_id:
                self.defects.append(
                    f"reconcile used wrong runtime_run_id: {phase2_done.get('observed_runtime_run_id')!r} != {self.runtime_run_id!r}"
                )
            if phase2_done.get("canonical_state_after_reconcile") != "RUNNING":
                self.defects.append(
                    "controller.reconcile mutated canonical state (expected read-only observation, "
                    f"controller.py:537-548): {phase2_done.get('canonical_state_after_reconcile')!r}"
                )
            if phase2_done.get("binding_status_before_settle_lookup") != "SUCCEEDED":
                self.defects.append(
                    "binding status was not recorded as SUCCEEDED by reconcile observation "
                    f"(controller.py:628 / storage.py record_worker_runtime_observation): {phase2_done.get('binding_status_before_settle_lookup')!r}"
                )
            if int(phase2_done.get("adapter_execute_invocations") or 0) != 0 or int(
                phase2_done.get("adapter_execute_invocations_after") or 0
            ) != 0:
                self.defects.append("duplicate execution: phase2 adapter _execute was invoked after restart")
            if int(session_record.get("execution_count") or 0) != 1:
                self.defects.append(
                    f"duplicate execution: session execution_count={session_record.get('execution_count')!r} != 1"
                )
            if phase2_done.get("settlement_repeat_returned_none") is not True:
                self.defects.append("repeated settlement attempt was not an exactly-once no-op")
            if phase2_done.get("settled_state") != "SUCCEEDED":
                self.defects.append(f"settlement did not reach SUCCEEDED: {phase2_done.get('settled_state')!r}")
            if phase2_done.get("second_reconcile_status") != "SUCCEEDED":
                self.defects.append(
                    f"second reconcile changed observed status: {phase2_done.get('second_reconcile_status')!r}"
                )
            if str((final_run or {}).get("state") or "") != "SUCCEEDED":
                self.defects.append(f"canonical run not SUCCEEDED after settlement: {(final_run or {}).get('state')!r}")
            if int(binding_row_count or 0) != 1:
                self.defects.append(f"expected exactly 1 durable binding row, found {binding_row_count!r}")
            if len(terminal_transitions) != 1:
                self.defects.append(
                    f"expected exactly 1 RUNNING->SUCCEEDED transition, found {len(terminal_transitions)}"
                )
            if len(final_events) != len(events_before_restart):
                self.defects.append(
                    f"event count changed across restart ({len(events_before_restart)} -> {len(final_events)}); possible duplicate execution"
                )
            if session_sha_before is None or session_sha_after != session_sha_before:
                self.defects.append("session record bytes changed across restart (possible re-execution)")
            if artifact_shas_before != artifact_shas_after:
                self.defects.append("artifact bytes changed across restart")
            if result_artifact_uris != session_artifact_uris or not session_artifact_uris:
                self.defects.append(
                    f"artifact refs lost/mismatched: result={result_artifact_uris} session={session_artifact_uris}"
                )
            if final_binding is None or str(final_binding.get("status") or "") != "SUCCEEDED":
                self.defects.append(f"final binding status not SUCCEEDED: {(final_binding or {}).get('status')!r}")
        finally:
            with suppress(Exception):
                await storage.close()

    def execute(self) -> dict[str, Any]:
        report: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "started_at": _now(),
            "status": "blocked",
            "reason": None,
            "prefix": self.prefix,
            "containers": {
                "postgres": self.pg_name,
                "redis": self.redis_name,
                "postgres_image": PG_IMAGE,
                "redis_image": REDIS_IMAGE,
                "ports": {"postgres": self.pg_port, "redis": self.redis_port},
            },
            "boundaries": {
                "reconcile_semantics": (
                    "WorkerRunController.reconcile (controller.py:537) is a read-only runtime "
                    "observation: it queries the durable binding, calls adapter.reconcile, records "
                    "the observation on the binding, and never transitions canonical state. "
                    "Canonical settlement after restart is an explicit orchestrator decision; "
                    "this harness performs it once via controller.transition(expected=RUNNING) "
                    "and probes that a repeat is a no-op."
                ),
                "redis_role": "stack parity with the Level-A compose profile; not on the controller/storage path",
                "external_runtime_model": "deterministic file worker session record (durable runtime analogue)",
            },
            "scenario": {},
            "defects": [],
            "cleanup": None,
        }
        ok, why = _docker_ok()
        if not ok:
            report["reason"] = why
            return report
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.session_root.mkdir(parents=True, exist_ok=True)
        try:
            self.start_containers()
            self.migrate()
            asyncio.run(self.run_scenario())
            report["scenario"] = self.scenario
            report["defects"] = self.defects
            report["status"] = "fail" if self.defects else "pass"
            if self.defects:
                report["reason"] = "; ".join(self.defects)
        except Exception as exc:
            report["status"] = "blocked"
            report["reason"] = self._scrub(f"{type(exc).__name__}: {exc}")[:1000]
            report["scenario"] = self.scenario
            report["defects"] = self.defects
        finally:
            if self.args.keep_containers:
                report["cleanup"] = {"skipped": True, "reason": "--keep-containers", "workdir": str(self.workdir)}
            else:
                report["cleanup"] = _cleanup_containers(
                    self.prefix, [self.pg_name, self.redis_name]
                )
                import shutil

                shutil.rmtree(self.workdir, ignore_errors=True)
                report["cleanup"]["workdir_removed"] = not self.workdir.exists()
            report["finished_at"] = _now()
            if (
                report["cleanup"]
                and not report["cleanup"].get("cleanup_verified", False)
                and not self.args.keep_containers
                and report["status"] == "pass"
            ):
                report["status"] = "fail"
                report["defects"] = [*self.defects, "container cleanup not verified"]
                report["reason"] = "container cleanup not verified"
        return report


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", action="store_true", help="emit the full report as JSON")
    p.add_argument("--evidence", default=str(DEFAULT_EVIDENCE), help="evidence JSON path")
    p.add_argument("--keep-containers", action="store_true", help="debug: do not tear down containers")
    # Worker modes (internal subprocess harness).
    p.add_argument("--phase1-worker", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--phase2-worker", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--dsn", default=None, help=argparse.SUPPRESS)
    p.add_argument("--run-id", default=None, help=argparse.SUPPRESS)
    p.add_argument("--worker-registry-id", default=None, help=argparse.SUPPRESS)
    p.add_argument("--session-root", default=None, help=argparse.SUPPRESS)
    p.add_argument("--result-file", default=None, help=argparse.SUPPRESS)
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.phase1_worker:
        return asyncio.run(_phase1(args))
    if args.phase2_worker:
        return asyncio.run(_phase2(args))
    report = RestartReconciliation(args).execute()
    evidence = Path(args.evidence)
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    elif report["status"] == "blocked":
        print(f"worker-restart-reconciliation: BLOCKED — {report.get('reason')}")
    else:
        print(
            f"worker-restart-reconciliation: {report['status'].upper()} "
            f"defects={len(report.get('defects', []))} evidence={evidence}"
        )
        for d in report.get("defects", []):
            print(f"  DEFECT: {d}")
    return {"pass": 0, "fail": 1, "blocked": 2}[str(report["status"])]


if __name__ == "__main__":
    raise SystemExit(main())
