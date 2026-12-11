"""Fault-injection proof for the project-transition outbox drain path.

Starts throwaway Postgres (pinned ``pgvector/pgvector:pg16`` digest) and
Redis (pinned ``redis:7.2-alpine`` digest) containers under a unique name
prefix on disjoint high ports, migrates Postgres with the real Alembic
chain, then commits ``project_transition_outbox`` rows through the real
``AgentStorage.transition_project`` API. A restartable drainer subprocess
(mirroring ``drain_project_transition_outbox`` in orchestrator-api: list ->
claim -> publish with the stable outbox id as the message id -> mark) is
SIGKILLed mid-flight at three points and restarted:

* after publish, before mark PUBLISHED (replay must dedupe, not duplicate);
* after claim, before publish (recovery must deliver exactly once);
* with Redis paused (row must return to PENDING, then deliver once Redis
  is back).

Stale PROCESSING rows are recovered through the real
``recover_stale_project_transition_outbox`` after the harness backdates
``claimed_at`` past the lease (recorded in evidence). Containers are
removed in a ``finally`` block; only the evidence JSON is retained.
Nothing here attaches to ``mas_*`` volumes or networks, and no production
storage / router file is modified.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MAS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_ROOT = MAS_ROOT / "packages" / "mas-core"
ROUTER_ROOT = MAS_ROOT / "apps" / "message-router"
for _p in (str(CORE_ROOT), str(ROUTER_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

SCHEMA_VERSION = "aiat.project-transition-outbox-faults.v1"
PG_IMAGE = "pgvector/pgvector:pg16@sha256:a36250871de0833b8757561c72f2477ef1ddd1101afa4e617fb552e0de514c6b"
REDIS_IMAGE = "redis:7.2-alpine@sha256:05a97a479bc73de66f087dc05b569010772880f778cc8671fa6b8aadee32e5c6"
DEFAULT_EVIDENCE = MAS_ROOT / "docs" / "provenance" / "project_transition_outbox_faults.json"
LEASE_BACKDATE_SECONDS = 61
RECOVER_LEASE_SECONDS = 30


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _docker() -> list[str]:
    return [os.environ.get("AIAT_FAULT_DOCKER", "docker")]


def _run(cmd: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def _docker_ok() -> tuple[bool, str]:
    try:
        r = _run(_docker() + ["info", "--format", "{{.ServerVersion}}"], timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"docker unavailable: {exc}"
    if r.returncode != 0:
        return False, f"docker daemon unavailable: {(r.stderr or r.stdout).strip()[:300]}"
    return True, (r.stdout or "").strip()


def _cleanup_containers(prefix: str, names: list[str]) -> dict[str, Any]:
    for name in names:
        _run(_docker() + ["rm", "-f", name], timeout=60)
    leftovers: list[str] = []
    for _ in range(10):
        r = _run(_docker() + ["ps", "-a", "--filter", f"name={prefix}", "--format", "{{.Names}}"], timeout=30)
        leftovers = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
        if not leftovers:
            break
        time.sleep(0.5)
    return {"prefix": prefix, "leftover_containers": leftovers, "cleanup_verified": not leftovers}


# ---------------------------------------------------------------------------
# Drainer worker (subprocess harness; killed with SIGKILL by the parent)
# ---------------------------------------------------------------------------

def _worker_append(path: str | None, record: dict[str, Any]) -> None:
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


async def _drain_worker(args: argparse.Namespace) -> int:
    from mas_core.memory.storage import AgentStorage
    from message_router.redis_client import atomic_publish_message
    from redis.asyncio import Redis

    storage = AgentStorage(args.dsn)
    await storage.connect()
    redis = Redis.from_url(
        args.redis_url, decode_responses=True,
        socket_connect_timeout=3, socket_timeout=5, retry_on_timeout=False,
    )
    try:
        candidates = await storage.list_project_transition_outbox(limit=100)
        target = [c for c in candidates if str(c["id"]) == args.outbox_id]
        if not target:
            _worker_append(args.result_file, {"stage": "not_found", "outbox_id": args.outbox_id})
            return 3
        outbox = await storage.claim_project_transition_outbox(uuid.UUID(args.outbox_id))
        if outbox is None:
            _worker_append(args.result_file, {"stage": "claim_failed", "outbox_id": args.outbox_id})
            return 3
        _worker_append(
            args.result_file,
            {"stage": "claimed", "outbox_id": args.outbox_id, "attempts": outbox.get("attempts")},
        )
        if args.kill_point == "after-claim":
            _hang_forever()
        fields = {
            "message_id": str(outbox["id"]),
            "event_id": str(outbox["id"]),
            "project_id": str(outbox["project_id"]),
            "from_state": str(outbox.get("from_state") or ""),
            "to_state": str(outbox["to_state"]),
            "event": str(outbox["event"]),
        }
        try:
            entry_id, deduplicated = await atomic_publish_message(
                args.team_id, fields, message_id=str(outbox["id"]), redis=redis
            )
        except Exception as exc:  # redis down etc: return row to PENDING
            error = f"{type(exc).__name__}: {exc}"
            await storage.mark_project_transition_outbox(
                outbox["id"], status="PENDING", error=error
            )
            _worker_append(
                args.result_file,
                {"stage": "publish_failed", "outbox_id": args.outbox_id, "error": error[:300]},
            )
            return 0
        _worker_append(
            args.result_file,
            {
                "stage": "published",
                "outbox_id": args.outbox_id,
                "entry_id": entry_id,
                "deduplicated": deduplicated,
            },
        )
        if args.kill_point == "after-publish":
            _hang_forever()
        await storage.mark_project_transition_outbox(outbox["id"], status="PUBLISHED")
        _worker_append(
            args.result_file, {"stage": "marked_published", "outbox_id": args.outbox_id}
        )
        return 0
    finally:
        await redis.aclose()
        await storage.close()


def _hang_forever() -> None:
    while True:
        time.sleep(3600)


# ---------------------------------------------------------------------------
# Parent harness
# ---------------------------------------------------------------------------

class Faults:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.prefix = f"aiat-fault-outbox-{uuid.uuid4().hex[:10]}"
        self.pg_name = f"{self.prefix}-pg"
        self.redis_name = f"{self.prefix}-redis"
        self.team_id = f"fault-outbox-{uuid.uuid4().hex[:8]}"
        self.pg_port = _free_port()
        self.redis_port = _free_port()
        self.pg_password = secrets.token_urlsafe(18)
        self.dsn = (
            f"postgresql+asyncpg://fault:{self.pg_password}"
            f"@127.0.0.1:{self.pg_port}/faultdb"
        )
        self.redis_url = f"redis://127.0.0.1:{self.redis_port}/0"
        self.defects: list[str] = []
        self.scenarios: dict[str, Any] = {}
        self.workdir = MAS_ROOT / ".fault-outbox-tmp"
        self.containers_started = False

    # -- container plumbing --------------------------------------------
    def start_containers(self) -> None:
        docker = _docker()
        r = _run(docker + [
            "run", "-d", "--rm", "--name", self.pg_name,
            "-p", f"127.0.0.1:{self.pg_port}:5432",
            "-e", "POSTGRES_USER=fault", "-e", f"POSTGRES_PASSWORD={self.pg_password}",
            "-e", "POSTGRES_DB=faultdb",
            PG_IMAGE,
        ], timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"postgres start failed: {(r.stderr or r.stdout).strip()[:400]}")
        r = _run(docker + [
            "run", "-d", "--rm", "--name", self.redis_name,
            "-p", f"127.0.0.1:{self.redis_port}:6379",
            REDIS_IMAGE, "redis-server", "--save", "", "--appendonly", "no",
        ], timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"redis start failed: {(r.stderr or r.stdout).strip()[:400]}")
        self.containers_started = True
        # Wait for Postgres readiness inside the container.
        deadline = time.time() + 90
        while time.time() < deadline:
            r = _run(docker + ["exec", self.pg_name, "pg_isready", "-U", "fault", "-d", "faultdb"], timeout=15)
            if r.returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("postgres did not become ready in 90s")
        deadline = time.time() + 60
        while time.time() < deadline:
            r = _run(docker + ["exec", self.redis_name, "redis-cli", "ping"], timeout=15)
            if "PONG" in (r.stdout or ""):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("redis did not become ready in 60s")

    def migrate(self) -> None:
        env = dict(os.environ)
        env["PGBOUNCER_DSN"] = self.dsn
        env["PYTHONPATH"] = str(CORE_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        r = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(MAS_ROOT), env=env, capture_output=True, text=True,
            timeout=600, check=False,
        )
        if r.returncode != 0:
            tail = ((r.stderr or "") + (r.stdout or ""))[-2000:]
            raise RuntimeError(f"alembic upgrade head failed: {tail}")

    # -- drainer subprocess plumbing ------------------------------------
    def _worker_cmd(self, outbox_id: str, kill_point: str, result_file: Path) -> list[str]:
        return [
            sys.executable, str(Path(__file__).resolve()),
            "--drain-worker", "--dsn", self.dsn, "--redis-url", self.redis_url,
            "--team-id", self.team_id, "--outbox-id", outbox_id,
            "--kill-point", kill_point, "--result-file", str(result_file),
        ]

    def _read_events(self, path: Path) -> list[dict[str, Any]]:
        if not path.exists():
            return []
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def _wait_for_stage(self, path: Path, stage: str, timeout: float = 60.0) -> list[dict[str, Any]]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = self._read_events(path)
            if any(e.get("stage") == stage for e in events):
                return events
            time.sleep(0.1)
        raise TimeoutError(f"worker never reached stage {stage!r}; events={self._read_events(path)}")

    def spawn_and_kill(self, label: str, outbox_id: str, kill_point: str, result_file: Path) -> dict[str, Any]:
        proc = subprocess.Popen(
            self._worker_cmd(outbox_id, kill_point, result_file),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        try:
            stage = "claimed" if kill_point == "after-claim" else "published"
            events = self._wait_for_stage(result_file, stage, timeout=90)
            proc.send_signal(signal.SIGKILL)
            rc = proc.wait(timeout=30)
            tail = ""
            if proc.stdout is not None:
                try:
                    tail = proc.stdout.read() or ""
                except Exception:
                    tail = ""
            return {"worker_pid": proc.pid, "kill_signal": "SIGKILL",
                    "worker_exit_code": rc, "events_before_kill": events,
                    "worker_output_tail": self._scrub(tail[-500:])}
        except Exception:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=30)
            raise

    def _scrub(self, text: str) -> str:
        return text.replace(self.pg_password, "***").replace(self.dsn, "***")

    def run_worker(self, outbox_id: str, result_file: Path, per_run: str) -> dict[str, Any]:
        path = result_file.with_name(f"{result_file.stem}-{per_run}{result_file.suffix}")
        try:
            r = _run(self._worker_cmd(outbox_id, "none", path), timeout=120)
        except subprocess.TimeoutExpired:
            return {"exit_code": None, "timeout": True, "events": self._read_events(path),
                    "output_tail": "worker timed out (killed by harness timeout)"}
        return {"exit_code": r.returncode, "events": self._read_events(path),
                "output_tail": self._scrub(((r.stdout or "") + (r.stderr or ""))[-500:])}

    # -- assertions ------------------------------------------------------
    async def _storage(self):
        from mas_core.memory.storage import AgentStorage

        storage = AgentStorage(self.dsn)
        await storage.connect()
        return storage

    async def _stream_entries_for(self, redis: Any, message_id: str) -> list[tuple[str, dict[str, str]]]:
        from message_router.redis_client import stream_key

        entries = await redis.xrange(stream_key(self.team_id), "-", "+")
        return [(str(eid), dict(fields)) for eid, fields in entries
                if fields.get("message_id") == message_id]

    async def _recover(self, storage: Any, outbox_id: uuid.UUID) -> int:
        import sqlalchemy as sa

        async with storage.engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "UPDATE project_transition_outbox "
                    f"SET claimed_at = now() - interval '{LEASE_BACKDATE_SECONDS} seconds' "
                    "WHERE id = :id"
                ).bindparams(sa.bindparam("id", outbox_id)),
            )
        return await storage.recover_stale_project_transition_outbox(
            lease_seconds=RECOVER_LEASE_SECONDS
        )

    async def run_scenarios(self) -> None:
        from redis.asyncio import Redis

        storage = await self._storage()
        redis = Redis.from_url(self.redis_url, decode_responses=True)
        try:
            project = await storage.create_project(
                name="fault-outbox-fixture", created_by="fault-injection",
                state="INIT",
            )
            project_id = uuid.UUID(str(project["id"]))
            ids: dict[str, uuid.UUID] = {}
            for label in ("kill_after_publish", "kill_after_claim", "redis_down"):
                tid = uuid.uuid4()
                ids[label] = tid
                updated = await storage.transition_project(
                    project_id, new_state="IN_PROGRESS",
                    event=f"fault_{label}", triggered_by="fault-injection",
                    payload={"scenario": label}, transition_id=tid,
                    expected_state="INIT" if label == "kill_after_publish" else None,
                )
                # Subsequent transitions have no CAS guard; state stays valid.
                assert updated is not None, f"transition_project returned None for {label}"
                # Rewind state label churn is unnecessary; rows are committed.
            # Confirm the three outbox rows exist and are PENDING.
            pending = await storage.list_project_transition_outbox(limit=100)
            pending_ids = {str(r["id"]) for r in pending}
            for label, tid in ids.items():
                assert str(tid) in pending_ids, f"outbox row missing for {label}"

            # --- Scenario A: SIGKILL after publish, before mark ---------
            a_id = ids["kill_after_publish"]
            a_file = self.workdir / "a-events.jsonl"
            a_kill = self.spawn_and_kill("A", str(a_id), "after-publish", a_file)
            a_first = [e for e in a_kill["events_before_kill"] if e.get("stage") == "published"]
            a_stream_after_kill = await self._stream_entries_for(redis, str(a_id))
            recovered_a = await self._recover(storage, a_id)
            a_run = self.run_worker(str(a_id), a_file, "restart")
            a_stream_final = await self._stream_entries_for(redis, str(a_id))
            a_rows = await storage.list_project_transition_outbox(status="PUBLISHED", limit=100)
            a_row = next((r for r in a_rows if str(r["id"]) == str(a_id)), None)
            a_entry_ids = {eid for eid, _ in a_stream_final}
            first_entry = a_first[-1]["entry_id"] if a_first else None
            second_pub = [e for e in a_run["events"] if e.get("stage") == "published"]
            self.scenarios["kill_after_publish"] = {
                "outbox_id": str(a_id), "kill": a_kill,
                "stream_entries_after_kill": len(a_stream_after_kill),
                "recovered_stale_rows": recovered_a,
                "restart_run": a_run,
                "stream_entries_final": len(a_stream_final),
                "distinct_entry_ids_final": sorted(a_entry_ids),
                "first_entry_id": first_entry,
                "restart_published_event": second_pub[-1] if second_pub else None,
                "final_row_status": str(a_row["status"]) if a_row else None,
                "final_row_attempts": int(a_row["attempts"]) if a_row else None,
            }
            if len(a_stream_final) != 1:
                self.defects.append(f"A duplicate/lost delivery: {len(a_stream_final)} stream entries for one outbox id")
            if first_entry is not None and a_entry_ids != {first_entry}:
                self.defects.append(f"A replay produced a different entry id: first={first_entry} final={a_entry_ids}")
            if a_row is None:
                self.defects.append("A row not PUBLISHED after restart drain")

            # --- Scenario B: SIGKILL after claim, before publish -------
            b_id = ids["kill_after_claim"]
            b_file = self.workdir / "b-events.jsonl"
            b_kill = self.spawn_and_kill("B", str(b_id), "after-claim", b_file)
            b_stream_after_kill = await self._stream_entries_for(redis, str(b_id))
            recovered_b = await self._recover(storage, b_id)
            b_run = self.run_worker(str(b_id), b_file, "restart")
            b_stream_final = await self._stream_entries_for(redis, str(b_id))
            b_rows = await storage.list_project_transition_outbox(status="PUBLISHED", limit=100)
            b_row = next((r for r in b_rows if str(r["id"]) == str(b_id)), None)
            self.scenarios["kill_after_claim"] = {
                "outbox_id": str(b_id), "kill": b_kill,
                "stream_entries_after_kill": len(b_stream_after_kill),
                "recovered_stale_rows": recovered_b,
                "restart_run": b_run,
                "stream_entries_final": len(b_stream_final),
                "final_row_status": str(b_row["status"]) if b_row else None,
                "final_row_attempts": int(b_row["attempts"]) if b_row else None,
            }
            if len(b_stream_after_kill) != 0:
                self.defects.append("B published before claim-kill marker (unexpected)")
            if len(b_stream_final) != 1 or b_row is None:
                self.defects.append(f"B not delivered exactly once after recovery: entries={len(b_stream_final)} row={b_row}")

            # --- Scenario C: Redis-down window --------------------------
            c_id = ids["redis_down"]
            c_file = self.workdir / "c-events.jsonl"
            docker = _docker()
            r = _run(docker + ["pause", self.redis_name], timeout=60)
            if r.returncode != 0:
                raise RuntimeError(f"docker pause redis failed: {(r.stderr or r.stdout).strip()[:300]}")
            try:
                c_down_run = self.run_worker(str(c_id), c_file, "redis-down")
            finally:
                r2 = _run(docker + ["unpause", self.redis_name], timeout=60)
                if r2.returncode != 0:
                    raise RuntimeError(f"docker unpause redis failed: {(r2.stderr or r2.stdout).strip()[:300]}")
            # Make the retry due immediately (backoff would otherwise delay it).
            import sqlalchemy as sa
            async with storage.engine.begin() as conn:
                await conn.execute(
                    sa.text("UPDATE project_transition_outbox SET next_attempt_at = now() WHERE id = :id")
                    .bindparams(sa.bindparam("id", c_id))
                )
            c_rows_pending = await storage.list_project_transition_outbox(status="PENDING", limit=100)
            c_pending_row = next((r for r in c_rows_pending if str(r["id"]) == str(c_id)), None)
            # Row state captured above is post-reset; last_error proves the down-window attempt.
            c_run = self.run_worker(str(c_id), c_file, "restart")
            c_stream_final = await self._stream_entries_for(redis, str(c_id))
            c_rows = await storage.list_project_transition_outbox(status="PUBLISHED", limit=100)
            c_row = next((r for r in c_rows if str(r["id"]) == str(c_id)), None)
            self.scenarios["redis_down"] = {
                "outbox_id": str(c_id),
                "redis_down_run": c_down_run,
                "pending_after_down_attempt_present": c_pending_row is not None,
                "restart_run": c_run,
                "stream_entries_final": len(c_stream_final),
                "final_row_status": str(c_row["status"]) if c_row else None,
                "final_row_attempts": int(c_row["attempts"]) if c_row else None,
            }
            c_events = c_down_run["events"]
            if not any(e.get("stage") == "publish_failed" for e in c_events):
                self.defects.append(f"C redis-down attempt did not record publish_failed: {c_events}")
            if len(c_stream_final) != 1 or c_row is None:
                self.defects.append(f"C not delivered exactly once after redis returned: entries={len(c_stream_final)} row={c_row}")

            # --- Totals ---------------------------------------------------
            from message_router.redis_client import stream_key

            total = await redis.xlen(stream_key(self.team_id))
            remaining_pending = await storage.list_project_transition_outbox(limit=100)
            remaining_ids = {str(r["id"]) for r in remaining_pending} & {str(v) for v in ids.values()}
            self.scenarios["totals"] = {
                "stream_length": int(total),
                "expected_stream_length": 3,
                "rows_not_published": sorted(remaining_ids),
            }
            if int(total) != 3:
                self.defects.append(f"total stream length {total} != 3 (one per outbox row)")
            if remaining_ids:
                self.defects.append(f"rows left unpublished: {sorted(remaining_ids)}")
        finally:
            await redis.aclose()
            await storage.close()

    def execute(self) -> dict[str, Any]:
        report: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "started_at": _now(),
            "status": "blocked",
            "reason": None,
            "prefix": self.prefix,
            "containers": {"postgres": self.pg_name, "redis": self.redis_name,
                           "postgres_image": PG_IMAGE, "redis_image": REDIS_IMAGE,
                           "ports": {"postgres": self.pg_port, "redis": self.redis_port}},
            "harness": {
                "lease_backdate_seconds": LEASE_BACKDATE_SECONDS,
                "recover_lease_seconds": RECOVER_LEASE_SECONDS,
                "note": "claimed_at backdated by harness so recover_stale (storage API) reclaims PROCESSING rows without a 300s wait",
            },
            "scenarios": {},
            "defects": [],
            "cleanup": None,
        }
        ok, why = _docker_ok()
        if not ok:
            report["reason"] = why
            return report
        self.workdir.mkdir(parents=True, exist_ok=True)
        try:
            self.start_containers()
            self.migrate()
            asyncio.run(self.run_scenarios())
            report["scenarios"] = self.scenarios
            report["defects"] = self.defects
            report["status"] = "fail" if self.defects else "pass"
            if self.defects:
                report["reason"] = "; ".join(self.defects)
        except Exception as exc:
            report["status"] = "blocked"
            report["reason"] = self._scrub(f"{type(exc).__name__}: {exc}")[:1000]
            report["scenarios"] = self.scenarios
            report["defects"] = self.defects
        finally:
            if self.args.keep_containers:
                report["cleanup"] = {"skipped": True, "reason": "--keep-containers"}
            else:
                report["cleanup"] = _cleanup_containers(
                    self.prefix, [self.pg_name, self.redis_name]
                )
            import shutil
            shutil.rmtree(self.workdir, ignore_errors=True)
            report["finished_at"] = _now()
            if report["cleanup"] and not report["cleanup"].get("cleanup_verified", False) \
                    and not self.args.keep_containers and report["status"] == "pass":
                report["status"] = "fail"
                report["defects"] = [*self.defects, "container cleanup not verified"]
                report["reason"] = "container cleanup not verified"
        return report


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", action="store_true", help="emit the full report as JSON")
    p.add_argument("--evidence", default=str(DEFAULT_EVIDENCE), help="evidence JSON path")
    p.add_argument("--keep-containers", action="store_true", help="debug: do not tear down containers")
    # Worker mode (internal subprocess harness).
    p.add_argument("--drain-worker", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--dsn", default=None, help=argparse.SUPPRESS)
    p.add_argument("--redis-url", default=None, help=argparse.SUPPRESS)
    p.add_argument("--team-id", default=None, help=argparse.SUPPRESS)
    p.add_argument("--outbox-id", default=None, help=argparse.SUPPRESS)
    p.add_argument("--kill-point", default="none",
                   choices=["none", "after-claim", "after-publish"], help=argparse.SUPPRESS)
    p.add_argument("--result-file", default=None, help=argparse.SUPPRESS)
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.drain_worker:
        return asyncio.run(_drain_worker(args))
    report = Faults(args).execute()
    evidence = Path(args.evidence)
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    elif report["status"] == "blocked":
        print(f"project-transition-outbox-faults: BLOCKED — {report.get('reason')}")
    else:
        print(
            f"project-transition-outbox-faults: {report['status'].upper()} "
            f"scenarios={list(report.get('scenarios', {}))} "
            f"defects={len(report.get('defects', []))} evidence={evidence}"
        )
        for d in report.get("defects", []):
            print(f"  DEFECT: {d}")
    return {"pass": 0, "fail": 1, "blocked": 2}[str(report["status"])]


if __name__ == "__main__":
    raise SystemExit(main())
