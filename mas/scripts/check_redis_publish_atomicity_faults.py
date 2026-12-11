"""Fault-injection proof for message-router Redis publish atomicity.

Starts a throwaway Redis (pinned ``redis:7.2-alpine`` digest, unique name,
disjoint high port, no volume) and exercises the production Lua paths in
``message_router.redis_client`` (``atomic_publish_message`` /
``atomic_requeue_message`` / ``reclaim_idle_messages``):

* concurrent publishers racing one idempotency key (exactly one stream
  entry, one winner, every loser deduplicated to the same entry id);
* concurrent publishers with distinct keys (no loss);
* a publisher subprocess SIGKILLed mid-loop (no duplicate per key, at most
  the single in-flight publication unlogged, retry converges to one entry);
* reclaim/requeue of a stuck PEL entry, including a concurrent double
  requeue and a lost-response replay (exactly one replacement, old entry
  gone, XPENDING drained to zero — no stuck lease).

The container is removed in a ``finally`` block; only the evidence JSON is
retained. Nothing here attaches to ``mas_*`` volumes/networks, and no
production file is modified.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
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
ROUTER_ROOT = MAS_ROOT / "apps" / "message-router"
if str(ROUTER_ROOT) not in sys.path:
    sys.path.insert(0, str(ROUTER_ROOT))

# Small reclaim idle so the stuck-lease scenario does not wait 120s.
os.environ.setdefault("RECLAIM_IDLE_MS", "200")

SCHEMA_VERSION = "aiat.redis-publish-atomicity-faults.v1"
REDIS_IMAGE = "redis:7.2-alpine@sha256:05a97a479bc73de66f087dc05b569010772880f778cc8671fa6b8aadee32e5c6"
DEFAULT_EVIDENCE = MAS_ROOT / "docs" / "provenance" / "redis_publish_atomicity_faults.json"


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


def _cleanup_container(prefix: str, name: str) -> dict[str, Any]:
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
# Publisher worker (subprocess; SIGKILLed by the parent mid-loop)
# ---------------------------------------------------------------------------

async def _publish_worker(args: argparse.Namespace) -> int:
    from message_router.redis_client import atomic_publish_message
    from redis.asyncio import Redis

    redis = Redis.from_url(args.redis_url, decode_responses=True)
    log = open(args.log_file, "a", encoding="utf-8")
    try:
        for i in range(args.count):
            hot_id, hot_dup = await atomic_publish_message(
                args.team_id,
                {"message_id": args.hot_id, "seq": str(i), "origin": "publish-worker"},
                message_id=args.hot_id, redis=redis,
            )
            entry_id, dup = await atomic_publish_message(
                args.team_id,
                {"message_id": f"{args.hot_id}-{i}", "seq": str(i), "origin": "publish-worker"},
                message_id=f"{args.hot_id}-{i}", redis=redis,
            )
            log.write(json.dumps({
                "i": i, "entry_id": entry_id, "deduplicated": dup,
                "hot_entry_id": hot_id, "hot_deduplicated": hot_dup,
            }) + "\n")
            log.flush()
            os.fsync(log.fileno())
    finally:
        log.close()
        await redis.aclose()
    return 0


# ---------------------------------------------------------------------------
# Parent harness
# ---------------------------------------------------------------------------

class Faults:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.prefix = f"aiat-fault-redis-{uuid.uuid4().hex[:10]}"
        self.name = f"{self.prefix}-redis"
        self.team_id = f"fault-atomic-{uuid.uuid4().hex[:8]}"
        self.port = _free_port()
        self.redis_url = f"redis://127.0.0.1:{self.port}/0"
        self.defects: list[str] = []
        self.scenarios: dict[str, Any] = {}
        self.workdir = MAS_ROOT / ".fault-redis-tmp"

    def start_container(self) -> None:
        r = _run(_docker() + [
            "run", "-d", "--rm", "--name", self.name,
            "-p", f"127.0.0.1:{self.port}:6379",
            REDIS_IMAGE, "redis-server", "--save", "", "--appendonly", "no",
        ], timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"redis start failed: {(r.stderr or r.stdout).strip()[:400]}")
        deadline = time.time() + 60
        while time.time() < deadline:
            r = _run(_docker() + ["exec", self.name, "redis-cli", "ping"], timeout=15)
            if "PONG" in (r.stdout or ""):
                return
            time.sleep(0.5)
        raise RuntimeError("redis did not become ready in 60s")

    async def _entries_by_message(self, redis: Any) -> dict[str, list[str]]:
        from message_router.redis_client import stream_key

        grouped: dict[str, list[str]] = {}
        for eid, fields in await redis.xrange(stream_key(self.team_id), "-", "+"):
            grouped.setdefault(str(fields.get("message_id")), []).append(str(eid))
        return grouped

    async def run_scenarios(self) -> None:
        from message_router.redis_client import (
            atomic_publish_message,
            atomic_requeue_message,
            ensure_consumer_group,
            group_name,
            reclaim_idle_messages,
            stream_key,
        )
        from redis.asyncio import Redis

        run_tag = uuid.uuid4().hex[:8]
        redis = Redis.from_url(self.redis_url, decode_responses=True)
        try:
            await ensure_consumer_group(self.team_id, redis=redis)

            # --- 1. Concurrent publishers, one idempotency key ---------
            hot_key = f"race-{run_tag}"
            n_race = 16

            async def race_publish() -> tuple[str, bool]:
                client = Redis.from_url(self.redis_url, decode_responses=True)
                try:
                    return await atomic_publish_message(
                        self.team_id,
                        {"message_id": hot_key, "origin": "race"},
                        message_id=hot_key, redis=client,
                    )
                finally:
                    await client.aclose()

            race_results = await asyncio.gather(*(race_publish() for _ in range(n_race)))
            race_entry_ids = {eid for eid, _ in race_results}
            race_winners = sum(1 for _, dup in race_results if not dup)
            grouped = await self._entries_by_message(redis)
            self.scenarios["concurrent_same_key"] = {
                "publishers": n_race,
                "distinct_entry_ids_returned": sorted(race_entry_ids),
                "winners": race_winners,
                "stream_entries_for_key": len(grouped.get(hot_key, [])),
            }
            if len(grouped.get(hot_key, [])) != 1:
                self.defects.append(f"concurrent same-key: {len(grouped.get(hot_key, []))} stream entries, expected 1")
            if race_winners != 1 or len(race_entry_ids) != 1:
                self.defects.append(f"concurrent same-key: winners={race_winners} distinct_ids={len(race_entry_ids)}, expected 1/1")

            # --- 2. Concurrent publishers, distinct keys ----------------
            n_distinct = 32

            async def distinct_publish(i: int) -> tuple[str, bool]:
                client = Redis.from_url(self.redis_url, decode_responses=True)
                try:
                    return await atomic_publish_message(
                        self.team_id,
                        {"message_id": f"distinct-{run_tag}-{i}", "seq": str(i)},
                        message_id=f"distinct-{run_tag}-{i}", redis=client,
                    )
                finally:
                    await client.aclose()

            distinct_results = await asyncio.gather(*(distinct_publish(i) for i in range(n_distinct)))
            grouped = await self._entries_by_message(redis)
            distinct_present = sum(
                1 for i in range(n_distinct) if len(grouped.get(f"distinct-{run_tag}-{i}", [])) == 1
            )
            self.scenarios["concurrent_distinct_keys"] = {
                "publishers": n_distinct,
                "exactly_one_entry_each": distinct_present,
                "all_returned_new": all(not dup for _, dup in distinct_results),
            }
            if distinct_present != n_distinct:
                self.defects.append(f"concurrent distinct keys: {distinct_present}/{n_distinct} have exactly one entry")

            # --- 3. SIGKILL a publisher mid-loop -------------------------
            hot_worker_id = f"killmid-{run_tag}"
            log_path = self.workdir / "publish-worker.jsonl"
            log_path.write_text("", encoding="utf-8")
            env = dict(os.environ)
            env["RECLAIM_IDLE_MS"] = "200"
            proc = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()),
                 "--publish-worker", "--redis-url", self.redis_url,
                 "--team-id", self.team_id, "--hot-id", hot_worker_id,
                 "--count", "2000", "--log-file", str(log_path)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
            )
            logged_lines = 0
            try:
                deadline = time.time() + 120
                while time.time() < deadline:
                    if log_path.exists():
                        logged_lines = sum(1 for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip())
                    if logged_lines >= 20:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.05)
                proc.send_signal(signal.SIGKILL)
                worker_rc = proc.wait(timeout=30)
            except Exception:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=30)
                raise
            logged = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            logged_hot_ids = {r["hot_entry_id"] for r in logged}
            logged_entry_ids = {r["entry_id"] for r in logged}
            grouped = await self._entries_by_message(redis)
            worker_keys = {k: v for k, v in grouped.items() if k.startswith(hot_worker_id)}
            duplicate_keys = {k: v for k, v in worker_keys.items() if len(v) > 1}
            hot_entries = worker_keys.get(hot_worker_id, [])
            # Entries the worker published but (being killed) never logged:
            # at most the single in-flight iteration (hot + its distinct id).
            stream_entry_ids = {eid for ids in worker_keys.values() for eid in ids}
            unlogged_entry_ids = stream_entry_ids - logged_entry_ids - logged_hot_ids
            self.scenarios["kill_mid_publish"] = {
                "worker_pid": proc.pid, "worker_exit_code": worker_rc,
                "logged_iterations": len(logged),
                "worker_keys_in_stream": len(worker_keys),
                "duplicate_keys": {k: len(v) for k, v in duplicate_keys.items()},
                "hot_key_entries": len(hot_entries),
                "distinct_hot_entry_ids_logged": sorted(logged_hot_ids),
                "unlogged_stream_entries": len(unlogged_entry_ids),
            }
            if duplicate_keys:
                self.defects.append(f"kill-mid-publish duplicates: { {k: len(v) for k, v in duplicate_keys.items()} }")
            if len(hot_entries) != 1:
                self.defects.append(f"kill-mid-publish hot key entries={len(hot_entries)}, expected 1")
            if len(logged_hot_ids) > 1:
                self.defects.append(f"kill-mid-publish hot key returned multiple entry ids: {sorted(logged_hot_ids)}")
            if len(unlogged_entry_ids) > 2:
                self.defects.append(
                    f"kill-mid-publish left {len(unlogged_entry_ids)} entries the worker never logged (>1 in-flight iteration)"
                )
            # Retry after the kill converges to the same single entry.
            retry_id, retry_dup = await atomic_publish_message(
                self.team_id, {"message_id": hot_worker_id, "origin": "retry"},
                message_id=hot_worker_id, redis=redis,
            )
            grouped = await self._entries_by_message(redis)
            self.scenarios["kill_mid_publish"]["retry_after_kill"] = {
                "entry_id": retry_id, "deduplicated": retry_dup,
                "stream_entries_for_hot_key": len(grouped.get(hot_worker_id, [])),
            }
            if len(grouped.get(hot_worker_id, [])) != 1 or not retry_dup:
                self.defects.append("kill-mid-publish retry did not converge to the single existing entry")

            # --- 4. Reclaim / requeue leaves no stuck lease -------------
            # Drain/ack every earlier undelivered entry first so the stuck
            # fixture is the only unread message on this stream.
            async def drain_and_ack(consumer: str) -> None:
                for _ in range(100):
                    batch = await redis.xreadgroup(
                        group_name(self.team_id), consumer,
                        {stream_key(self.team_id): ">"}, count=100, block=200,
                    )
                    entries = [eid for _, msgs in batch for eid, _ in msgs]
                    if not entries:
                        return
                    await redis.xack(stream_key(self.team_id), group_name(self.team_id), *entries)

            await drain_and_ack("janitor")
            stuck_key = f"stuck-{run_tag}"
            stuck_entry, _ = await atomic_publish_message(
                self.team_id, {"message_id": stuck_key, "origin": "stuck"},
                message_id=stuck_key, redis=redis,
            )
            delivered = await redis.xreadgroup(
                group_name(self.team_id), "dead-consumer",
                {stream_key(self.team_id): ">"}, count=1, block=2000,
            )
            assert delivered and delivered[0][1], "stuck fixture message was not delivered"
            assert str(delivered[0][1][0][0]) == stuck_entry, "delivered entry is not the stuck fixture"
            # Let the PEL entry go idle past RECLAIM_IDLE_MS (200ms env).
            await asyncio.sleep(0.5)
            reclaimed = await reclaim_idle_messages(
                self.team_id, consumer_id="reclaimer", redis=redis
            )
            reclaimed_ids = [eid for eid, _ in reclaimed]
            pending_before = await redis.xpending(stream_key(self.team_id), group_name(self.team_id))

            replacement_id, repl_dup = await atomic_requeue_message(
                self.team_id, stuck_entry, {"message_id": stuck_key, "origin": "requeued"},
                redis=redis,
            )
            # Lost-response replay: same call again must return the same replacement.
            replay_id, replay_dup = await atomic_requeue_message(
                self.team_id, stuck_entry, {"message_id": stuck_key, "origin": "requeued"},
                redis=redis,
            )
            grouped = await self._entries_by_message(redis)
            # The replacement carries the same message_id, so the key now has
            # exactly one entry (the replacement); the old entry is deleted.
            stuck_entries = grouped.get(stuck_key, [])
            pending_after_requeue = await redis.xpending(
                stream_key(self.team_id), group_name(self.team_id)
            )
            # Drain the replacement and ack it so the PEL ends empty.
            drained = await redis.xreadgroup(
                group_name(self.team_id), "reclaimer",
                {stream_key(self.team_id): ">"}, count=10, block=2000,
            )
            drained_ids = [eid for _, msgs in drained for eid, _ in msgs]
            for eid in drained_ids:
                await redis.xack(stream_key(self.team_id), group_name(self.team_id), eid)
            pending_final = await redis.xpending(
                stream_key(self.team_id), group_name(self.team_id)
            )
            self.scenarios["reclaim_requeue"] = {
                "stuck_entry_id": stuck_entry,
                "reclaimed_entry_ids": reclaimed_ids,
                "pending_before_requeue": int(pending_before["pending"]) if isinstance(pending_before, dict) else str(pending_before),
                "replacement_entry_id": replacement_id,
                "first_call_deduplicated": repl_dup,
                "replay_entry_id": replay_id,
                "replay_deduplicated": replay_dup,
                "stream_entries_for_key_after": stuck_entries,
                "pending_after_requeue": int(pending_after_requeue["pending"]) if isinstance(pending_after_requeue, dict) else str(pending_after_requeue),
                "drained_entry_ids": drained_ids,
                "pending_final": int(pending_final["pending"]) if isinstance(pending_final, dict) else str(pending_final),
            }
            if stuck_entry not in reclaimed_ids:
                self.defects.append(f"reclaim did not return the stuck entry {stuck_entry}; got {reclaimed_ids}")
            if replay_id != replacement_id or not replay_dup:
                self.defects.append("requeue replay did not return the original replacement as deduplicated")
            if stuck_entries != [replacement_id]:
                self.defects.append(f"after requeue stream entries for key = {stuck_entries}, expected [{replacement_id}]")
            if int(pending_final["pending"]) != 0:
                self.defects.append(f"stuck PEL lease remains: pending_final={pending_final}")

            # --- 5. Concurrent double requeue ---------------------------
            await drain_and_ack("janitor")
            race_key = f"stuck-race-{run_tag}"
            race_entry, _ = await atomic_publish_message(
                self.team_id, {"message_id": race_key, "origin": "stuck-race"},
                message_id=race_key, redis=redis,
            )
            await redis.xreadgroup(
                group_name(self.team_id), "dead-consumer-2",
                {stream_key(self.team_id): ">"}, count=1, block=2000,
            )
            await asyncio.sleep(0.5)
            await reclaim_idle_messages(self.team_id, consumer_id="reclaimer", redis=redis)

            async def requeue_once() -> tuple[str, bool]:
                client = Redis.from_url(self.redis_url, decode_responses=True)
                try:
                    return await atomic_requeue_message(
                        self.team_id, race_entry,
                        {"message_id": race_key, "origin": "requeued-race"},
                        redis=client,
                    )
                finally:
                    await client.aclose()

            requeue_results = await asyncio.gather(*(requeue_once() for _ in range(8)))
            requeue_entry_ids = {eid for eid, _ in requeue_results}
            requeue_winners = sum(1 for _, dup in requeue_results if not dup)
            grouped = await self._entries_by_message(redis)
            race_entries = grouped.get(race_key, [])
            pending_at_end = await redis.xpending(
                stream_key(self.team_id), group_name(self.team_id)
            )
            self.scenarios["concurrent_requeue"] = {
                "stuck_entry_id": race_entry,
                "distinct_replacement_ids": sorted(requeue_entry_ids),
                "winners": requeue_winners,
                "stream_entries_for_key": race_entries,
                "pending_at_end": int(pending_at_end["pending"]) if isinstance(pending_at_end, dict) else str(pending_at_end),
            }
            if len(requeue_entry_ids) != 1 or requeue_winners != 1:
                self.defects.append(
                    f"concurrent requeue: distinct={len(requeue_entry_ids)} winners={requeue_winners}, expected 1/1"
                )
            if race_entries != sorted(requeue_entry_ids):
                self.defects.append(f"concurrent requeue stream entries {race_entries} != replacement {sorted(requeue_entry_ids)}")

            # --- Totals ---------------------------------------------------
            total = await redis.xlen(stream_key(self.team_id))
            self.scenarios["totals"] = {"stream_length": int(total)}
        finally:
            await redis.aclose()

    def execute(self) -> dict[str, Any]:
        report: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "started_at": _now(),
            "status": "blocked",
            "reason": None,
            "prefix": self.prefix,
            "container": {"name": self.name, "image": REDIS_IMAGE, "port": self.port},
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
            self.start_container()
            asyncio.run(self.run_scenarios())
            report["scenarios"] = self.scenarios
            report["defects"] = self.defects
            report["status"] = "fail" if self.defects else "pass"
            if self.defects:
                report["reason"] = "; ".join(self.defects)
        except Exception as exc:
            report["status"] = "blocked"
            report["reason"] = f"{type(exc).__name__}: {exc}"[:1000]
            report["scenarios"] = self.scenarios
            report["defects"] = self.defects
        finally:
            if self.args.keep_containers:
                report["cleanup"] = {"skipped": True, "reason": "--keep-containers"}
            else:
                report["cleanup"] = _cleanup_container(self.prefix, self.name)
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
    p.add_argument("--publish-worker", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--redis-url", default=None, help=argparse.SUPPRESS)
    p.add_argument("--team-id", default=None, help=argparse.SUPPRESS)
    p.add_argument("--hot-id", default=None, help=argparse.SUPPRESS)
    p.add_argument("--count", type=int, default=0, help=argparse.SUPPRESS)
    p.add_argument("--log-file", default=None, help=argparse.SUPPRESS)
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.publish_worker:
        return asyncio.run(_publish_worker(args))
    report = Faults(args).execute()
    evidence = Path(args.evidence)
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    elif report["status"] == "blocked":
        print(f"redis-publish-atomicity-faults: BLOCKED — {report.get('reason')}")
    else:
        print(
            f"redis-publish-atomicity-faults: {report['status'].upper()} "
            f"scenarios={list(report.get('scenarios', {}))} "
            f"defects={len(report.get('defects', []))} evidence={evidence}"
        )
        for d in report.get("defects", []):
            print(f"  DEFECT: {d}")
    return {"pass": 0, "fail": 1, "blocked": 2}[str(report["status"])]


if __name__ == "__main__":
    raise SystemExit(main())
