"""Before-commit process-death characterization for project transitions.

OSS §13 row 1 gap: the existing outbox fault checker
(``check_project_transition_outbox_faults.py``) kills the drainer after
publish and after claim — both *after* the transition transaction has
committed. Nothing proved what happens when the process dies *before*
commit: is the state change + history row + outbox row atomic, or can a
partial commit become visible?

Technique (honest seam, subprocess-local only):

* ``AgentStorage.transition_project`` performs the project UPDATE, the
  ``project_state_history`` INSERT and the ``project_transition_outbox``
  INSERT inside one ``engine.begin()`` transaction, then calls
  ``_enqueue_project_projections_tx`` as its final step before commit.
* The kill phase runs in its own subprocess and replaces that final hook
  (class attribute, that process only) with a pause: it writes an fsynced
  signal file and then hangs forever, still inside the open transaction.
  The real ``WorkflowController.transition`` ->
  ``AgentStorage.transition_project`` writes before the hook are
  unmodified production code; the patched hook never returns, so the
  transaction can only end by the process dying.
* The parent, while the child is demonstrably mid-transaction, proves
  pre-commit invisibility from a fresh connection (project state/revision
  unchanged, no new history/outbox rows visible) and proves the open
  transaction by observing the project row lock (``FOR UPDATE NOWAIT``
  fails). It then SIGKILLs the child.
* After the kill the parent reopens the DB and asserts the transition
  rolled back atomically: state, revision, history count and outbox count
  all equal the pre-kill baseline. Finally the same transition is retried
  from a fresh unpatched subprocess and must commit exactly once
  (history +1, outbox +1, revision +1).

Mirrors the disposable-Postgres cold-recovery pattern in
``check_workflow_watchdog_recovery.py`` --cold-recovery: pinned
``pgvector/pgvector:pg16`` digest, loopback-only DSN, real Alembic
migration, phase subprocesses, container removed and removal verified on
every path. Never touches a live DB. If a partial commit is visible after
the kill the checker reports ``fail`` with the verbatim snapshots; it does
not fix anything.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import parse_qs, urlparse
from uuid import UUID

MAS_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = MAS_ROOT / "packages" / "mas-core"
for _p in (str(CORE_ROOT),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

SCHEMA_VERSION = "aiat.transition-before-commit-kill.v1"
# Pinned to the postgres service image in mas/infra/compose/docker-compose.yml
# (same disposable-container pattern as check_workflow_watchdog_recovery.py
# --cold-recovery and check_project_transition_outbox_faults.py).
PG_IMAGE = "pgvector/pgvector:pg16@sha256:a36250871de0833b8757561c72f2477ef1ddd1101afa4e617fb552e0de514c6b"
PG_USER = "beforekill"
PG_DB = "beforekilldb"
ACTOR = "before-commit-kill-fixture"
EXPECTED_FROM = "INIT"
EXPECTED_TO = "FEASIBILITY_CHECK"
EXPECTED_EVENT = "project_created"


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


def _check(name: str, passed: bool, reason: str) -> dict[str, Any]:
    return {"name": name, "status": "pass" if passed else "fail", "reason": reason}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _docker() -> list[str]:
    return [os.environ.get("AIAT_BEFORE_COMMIT_DOCKER", "docker")]


def _run(cmd: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def _docker_ok() -> tuple[bool, str]:
    try:
        r = _run(_docker() + ["info", "--format", "{{.ServerVersion}}"], timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"docker unavailable: {type(exc).__name__}: {exc}"
    if r.returncode != 0:
        return False, f"docker daemon unavailable: {(r.stderr or r.stdout).strip()[:300]}"
    return True, (r.stdout or "").strip()


_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _validate_loopback_dsn(dsn: str) -> str:
    """Return the DSN host if it is loopback, else raise ``ValueError``.

    The hidden ``--phase`` entrypoint must never target a live DB by
    operator mistake, so only loopback hosts are accepted.  The DSN itself
    (which carries a password) is never included in the error.
    """
    parsed = urlparse(dsn)
    host = (parsed.hostname or "").lower()
    if host not in _LOOPBACK_HOSTS:
        raise ValueError("refusing non-loopback DSN host for --phase")
    query_host = parse_qs(parsed.query).get("host", [None])[0]
    if query_host is not None and query_host.lower() not in _LOOPBACK_HOSTS:
        raise ValueError("refusing non-loopback DSN host for --phase")
    return host


def _write_result(path: Path, payload: dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, sort_keys=True)
        fh.flush()
        os.fsync(fh.fileno())


def _phase_fail(result_file: Path, stage: str, exc: BaseException) -> NoReturn:
    """Record a phase failure and die abruptly (mirrors the watchdog
    cold-recovery phases: a 0 exit only ever follows a written result)."""
    with suppress(Exception):
        _write_result(
            result_file,
            {
                "stage": "error",
                "phase": stage,
                "error": f"{type(exc).__name__}: {exc}"[:1000],
            },
        )
    traceback.print_exc()
    os._exit(3)


# ---------------------------------------------------------------------------
# Subprocess phases (fresh processes; the kill phase dies by SIGKILL)
# ---------------------------------------------------------------------------

async def _phase_seed(dsn: str, result_file: Path) -> None:
    """Create the INIT fixture project and record its id."""
    from mas_core.memory.storage import AgentStorage

    storage = AgentStorage(dsn)
    try:
        await storage.connect()
        project = await storage.create_project(
            name="aiat-before-commit-kill-fixture",
            description="before-commit SIGKILL characterization fixture",
            state=EXPECTED_FROM,
            created_by=ACTOR,
        )
        _write_result(
            result_file,
            {
                "stage": "seeded",
                "project_id": str(project["id"]),
                "state": str(project.get("state") or ""),
            },
        )
    except BaseException as exc:
        _phase_fail(result_file, "seed", exc)
    with suppress(Exception):
        await storage.close()
    os._exit(0)


async def _phase_kill(dsn: str, project_id: UUID, result_file: Path, signal_file: Path) -> None:
    """Begin the real transition, pause inside its open transaction, hang.

    The pause hook replaces ``AgentStorage._enqueue_project_projections_tx``
    in this process only. In ``transition_project`` that hook runs after
    the project UPDATE and the history + outbox INSERTs, still inside the
    ``engine.begin()`` transaction and before commit. It fsyncs the signal
    file (the parent's cue that the transaction is demonstrably open with
    writes already issued) and then hangs forever; the parent SIGKILLs
    this process, so the transaction can never commit.
    """
    from mas_core.memory.storage import AgentStorage
    from mas_core.workflow import WorkflowController, WorkflowEvent
    from mas_core.workflow.states import ProjectState

    storage = AgentStorage(dsn)
    try:
        await storage.connect()

        async def _pause_inside_tx(self: Any, conn: Any, project: dict[str, Any]) -> list[Any]:
            _write_result(
                signal_file,
                {
                    "stage": "inside_tx_before_commit",
                    "pid": os.getpid(),
                    "project_id": str(project_id),
                    "project_state_in_tx": str(project.get("state") or ""),
                },
            )
            while True:
                await asyncio.sleep(3600)

        AgentStorage._enqueue_project_projections_tx = _pause_inside_tx  # type: ignore[method-assign]
        controller = WorkflowController(storage=storage)
        await controller.transition(
            project_id=str(project_id),
            current_state=ProjectState.INIT,
            event=WorkflowEvent.PROJECT_CREATED,
            actor_id=ACTOR,
            context={"scenario": "before_commit_kill"},
        )
        # Only reachable if the seam stopped firing (production code
        # changed shape): fail loudly instead of pretending a kill happened.
        _write_result(
            result_file,
            {"stage": "error", "phase": "kill", "error": "transition returned without the in-transaction pause seam firing"},
        )
        os._exit(4)
    except BaseException as exc:
        _phase_fail(result_file, "kill", exc)


async def _phase_retry(dsn: str, project_id: UUID, result_file: Path) -> None:
    """Retry the identical transition from a fresh, unpatched process."""
    from mas_core.memory.storage import AgentStorage
    from mas_core.workflow import WorkflowController, WorkflowEvent
    from mas_core.workflow.states import ProjectState

    storage = AgentStorage(dsn)
    try:
        await storage.connect()
        controller = WorkflowController(storage=storage)
        result = await controller.transition(
            project_id=str(project_id),
            current_state=ProjectState.INIT,
            event=WorkflowEvent.PROJECT_CREATED,
            actor_id=ACTOR,
            context={"scenario": "before_commit_kill"},
        )
        _write_result(
            result_file,
            {
                "stage": "retried",
                "next_state": str(result.next_state),
                "transition_id": str(result.transition_id) if result.transition_id else None,
            },
        )
    except BaseException as exc:
        _phase_fail(result_file, "retry", exc)
    with suppress(Exception):
        await storage.close()
    os._exit(0)


# ---------------------------------------------------------------------------
# Parent-side snapshots (fresh AgentStorage per call; parent never patches)
# ---------------------------------------------------------------------------

async def _snapshot(dsn: str, project_id: UUID) -> dict[str, Any]:
    import sqlalchemy as sa

    from mas_core.memory import models as t
    from mas_core.memory.storage import AgentStorage

    storage = AgentStorage(dsn)
    try:
        await storage.connect()
        project = await storage.get_project(project_id) or {}
        history = await storage.get_project_history(project_id) or []
        async with storage.engine.connect() as conn:
            outbox_count = (
                await conn.execute(
                    sa.select(sa.func.count())
                    .select_from(t.project_transition_outbox)
                    .where(t.project_transition_outbox.c.project_id == project_id)
                )
            ).scalar_one()
            outbox_ids = (
                await conn.execute(
                    sa.select(t.project_transition_outbox.c.id)
                    .where(t.project_transition_outbox.c.project_id == project_id)
                    .order_by(t.project_transition_outbox.c.created_at)
                )
            ).scalars().all()
        return {
            "state": str(project.get("state") or ""),
            "revision": project.get("revision"),
            "history_count": len(history),
            "history_events": [
                {
                    "from_state": str(r.get("from_state") or ""),
                    "to_state": str(r.get("to_state") or ""),
                    "event": str(r.get("event") or ""),
                }
                for r in history
            ],
            "outbox_count": int(outbox_count),
            "outbox_ids": [str(i) for i in outbox_ids],
        }
    finally:
        await storage.close()


async def _row_locked(dsn: str, project_id: UUID) -> bool:
    """True if the project row is locked by another transaction (NOWAIT)."""
    from mas_core.memory import models as t
    from mas_core.memory.storage import AgentStorage

    storage = AgentStorage(dsn)
    try:
        await storage.connect()
        try:
            async with storage.engine.begin() as conn:
                await conn.execute(
                    t.projects.select()
                    .where(t.projects.c.id == project_id)
                    .with_for_update(nowait=True)
                )
        except Exception as exc:  # lock-not-available (55P03) proves an open tx
            text = f"{type(exc).__name__}: {exc}".lower()
            if "could not obtain lock" in text or "55p03" in text or "lock_not_available" in text:
                return True
            raise
        return False
    finally:
        await storage.close()


def _same_snapshot(a: dict[str, Any], b: dict[str, Any]) -> bool:
    keys = ("state", "revision", "history_count", "outbox_count", "outbox_ids")
    return all(a.get(k) == b.get(k) for k in keys)


# ---------------------------------------------------------------------------
# Parent harness: disposable Postgres, kill orchestration, assertions
# ---------------------------------------------------------------------------

def _run_parent() -> dict[str, Any]:
    ok, detail = _docker_ok()
    if not ok:
        return {
            "schema_version": SCHEMA_VERSION,
            "mode": "before-commit-kill-postgres",
            "status": "blocked",
            "reason": f"docker unavailable: {detail[:200]}",
            "started_at": _now(),
        }
    container = f"aiat-before-commit-kill-{secrets.token_hex(5)}"
    port = _free_port()
    password = secrets.token_urlsafe(18)
    dsn = f"postgresql+asyncpg://{PG_USER}:{password}@127.0.0.1:{port}/{PG_DB}"
    workdir = Path(tempfile.mkdtemp(prefix="aiat-before-commit-kill-"))
    checks: list[dict[str, Any]] = []
    evidence: dict[str, Any] = {"container": container, "postgres_image": PG_IMAGE}
    migration_version: str | None = None
    teardown_verified = False
    error: str | None = None
    defect: str | None = None

    def _scrub(text: str) -> str:
        return text.replace(password, "***").replace(dsn, "***")

    def _phase_cmd(phase: str, *extra: str) -> list[str]:
        return [
            sys.executable, str(Path(__file__).resolve()),
            "--phase", phase, "--dsn", dsn, *extra,
        ]

    def _run_phase(phase: str, result_file: Path, *extra: str) -> dict[str, Any]:
        r = _run(_phase_cmd(phase, "--result-file", str(result_file), *extra), timeout=240)
        payload: dict[str, Any] = {}
        if result_file.exists():
            payload = json.loads(_scrub(result_file.read_text(encoding="utf-8")))
        if r.returncode != 0:
            tail = _scrub(((r.stderr or "") + "\n" + (r.stdout or ""))[-2000:])
            suffix = f" | phase error: {_scrub(str(payload.get('error')))[:500]}" if payload.get("error") else ""
            raise RuntimeError(f"phase {phase} exited {r.returncode}: {tail}{suffix}")
        return payload

    try:
        r = _run(
            _docker()
            + [
                "run", "-d", "--rm", "--name", container,
                "-p", f"127.0.0.1:{port}:5432",
                "-e", f"POSTGRES_USER={PG_USER}",
                "-e", f"POSTGRES_PASSWORD={password}",
                "-e", f"POSTGRES_DB={PG_DB}",
                PG_IMAGE,
            ],
            timeout=120,
        )
        if r.returncode != 0:
            raise RuntimeError(f"postgres start failed: {_scrub((r.stderr or '').strip()[:400])}")
        deadline = time.time() + 90
        while time.time() < deadline:
            r = _run(_docker() + ["exec", container, "pg_isready", "-U", PG_USER, "-d", PG_DB], timeout=15)
            if r.returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("postgres did not become ready in 90s")

        env = dict(os.environ)
        env["PGBOUNCER_DSN"] = dsn
        env["PYTHONPATH"] = str(CORE_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        r = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(MAS_ROOT), env=env, capture_output=True, text=True, timeout=600, check=False,
        )
        if r.returncode != 0:
            tail = _scrub(((r.stderr or "") + (r.stdout or ""))[-2000:])
            raise RuntimeError(f"alembic upgrade head failed: {tail}")
        r = _run(
            _docker()
            + [
                "exec", container, "psql", "-U", PG_USER, "-d", PG_DB,
                "-At", "-c", "SELECT version_num FROM alembic_version;",
            ],
            timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError(f"alembic_version query failed: {_scrub((r.stderr or '').strip()[:400])}")
        version_lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
        if len(version_lines) != 1:
            raise RuntimeError(f"alembic_version query returned {len(version_lines)} rows")
        migration_version = version_lines[0]
        checks.append(
            _check(
                "alembic_upgrade_head",
                bool(migration_version),
                f"disposable schema migrated to head ({migration_version})",
            )
        )

        # --- seed + baseline -------------------------------------------
        seed = _run_phase("seed", workdir / "seed.json")
        project_id = UUID(str(seed["project_id"]))
        evidence["project_id"] = str(project_id)
        baseline = asyncio.run(_snapshot(dsn, project_id))
        evidence["baseline"] = baseline
        checks.append(
            _check(
                "seed_project",
                seed.get("state") == EXPECTED_FROM and baseline["state"] == EXPECTED_FROM,
                f"fixture project seeded in {EXPECTED_FROM} (baseline history={baseline['history_count']}, outbox={baseline['outbox_count']})",
            )
        )

        # --- kill phase: pause inside the open transaction -------------
        signal_file = workdir / "inside-tx-signal.json"
        kill_result_file = workdir / "kill.json"
        proc = subprocess.Popen(
            _phase_cmd(
                "kill",
                "--result-file", str(kill_result_file),
                "--project-id", str(project_id),
                "--signal-file", str(signal_file),
            ),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        kill_exit: int | None = None
        try:
            deadline = time.time() + 120
            while time.time() < deadline:
                if signal_file.exists():
                    break
                if proc.poll() is not None:
                    tail = ""
                    if proc.stdout is not None:
                        with suppress(Exception):
                            tail = proc.stdout.read() or ""
                    raise RuntimeError(
                        f"kill phase exited {proc.returncode} before signalling inside-tx: {_scrub(tail[-1000:])}"
                    )
                time.sleep(0.1)
            else:
                raise TimeoutError("kill phase never signalled inside-transaction pause")
            evidence["inside_tx_signal"] = json.loads(signal_file.read_text(encoding="utf-8"))

            # Pre-commit proof while the child hangs mid-transaction:
            # fresh-connection snapshot must equal baseline and the row
            # lock must be held by the child's open transaction.
            pre_kill = asyncio.run(_snapshot(dsn, project_id))
            evidence["pre_kill_snapshot"] = pre_kill
            checks.append(
                _check(
                    "mid_transaction_uncommitted_invisible",
                    _same_snapshot(pre_kill, baseline),
                    "while the child is paused inside the transaction, a fresh connection still sees baseline state/revision and no new history/outbox rows",
                )
            )
            locked = asyncio.run(_row_locked(dsn, project_id))
            evidence["row_locked_mid_tx"] = locked
            checks.append(
                _check(
                    "mid_transaction_row_locked",
                    locked,
                    "SELECT ... FOR UPDATE NOWAIT fails mid-transaction, proving the child's transaction is open with writes issued and uncommitted",
                )
            )
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGKILL)
            try:
                out, _ = proc.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, _ = proc.communicate(timeout=30)
            kill_exit = proc.returncode
            evidence["kill_exit_code"] = kill_exit
            evidence["kill_output_tail"] = _scrub((out or "")[-500:])
        checks.append(
            _check(
                "sigkill_terminated_child",
                kill_exit == -signal.SIGKILL,
                f"child terminated by SIGKILL (exit={kill_exit}); no graceful close or commit path ran",
            )
        )

        # --- post-kill: atomic rollback --------------------------------
        # Postgres rolls the dead transaction back when it notices the
        # dropped connection; poll briefly for the lock to clear.
        after_kill: dict[str, Any] | None = None
        deadline = time.time() + 60
        while time.time() < deadline:
            after_kill = asyncio.run(_snapshot(dsn, project_id))
            if _same_snapshot(after_kill, baseline) and not asyncio.run(_row_locked(dsn, project_id)):
                break
            time.sleep(0.5)
        evidence["after_kill_snapshot"] = after_kill
        rolled_back = after_kill is not None and _same_snapshot(after_kill, baseline)
        checks.append(
            _check(
                "rollback_atomic_after_kill",
                rolled_back,
                "after SIGKILL + reopen: state, revision, history count and outbox count all equal baseline (no partial commit visible)"
                if rolled_back
                else f"DEFECT partial commit visible after kill: baseline={baseline} after_kill={after_kill}",
            )
        )
        if not rolled_back:
            defect = (
                "partial commit visible after before-commit SIGKILL "
                f"(baseline state={baseline['state']} revision={baseline['revision']} "
                f"history={baseline['history_count']} outbox={baseline['outbox_count']}; "
                f"after_kill state={after_kill and after_kill['state']} "
                f"revision={after_kill and after_kill['revision']} "
                f"history={after_kill and after_kill['history_count']} "
                f"outbox={after_kill and after_kill['outbox_count']}) — retry NOT attempted"
            )

        # --- retry: exactly once ---------------------------------------
        if defect is None:
            retry = _run_phase(
                "retry", workdir / "retry.json", "--project-id", str(project_id)
            )
            evidence["retry_phase"] = retry
            after_retry = asyncio.run(_snapshot(dsn, project_id))
            evidence["after_retry_snapshot"] = after_retry
            rev_ok = (
                isinstance(baseline.get("revision"), int)
                and isinstance(after_retry.get("revision"), int)
                and after_retry["revision"] == baseline["revision"] + 1
            )
            new_history = [
                h for h in after_retry["history_events"]
                if h["event"] == EXPECTED_EVENT
                and h["from_state"] == EXPECTED_FROM
                and h["to_state"] == EXPECTED_TO
            ]
            base_new_history = sum(
                1 for h in baseline["history_events"]
                if h["event"] == EXPECTED_EVENT
                and h["from_state"] == EXPECTED_FROM
                and h["to_state"] == EXPECTED_TO
            )
            retry_ok = (
                retry.get("next_state") == EXPECTED_TO
                and after_retry["state"] == EXPECTED_TO
                and rev_ok
                and after_retry["history_count"] == baseline["history_count"] + 1
                and after_retry["outbox_count"] == baseline["outbox_count"] + 1
                and len(new_history) == base_new_history + 1
                and retry.get("transition_id") in after_retry["outbox_ids"]
            )
            checks.append(
                _check(
                    "retry_commits_exactly_once",
                    retry_ok,
                    "retry of the same INIT --project_created--> FEASIBILITY_CHECK transition commits state+history+outbox exactly once (history +1, outbox +1 with the retry transition_id, revision +1)",
                )
            )
        else:
            checks.append(
                _check(
                    "retry_commits_exactly_once",
                    False,
                    "not attempted: partial commit visible after kill (see rollback_atomic_after_kill)",
                )
            )
    except Exception as exc:  # report as fail, container still removed below
        error = _scrub(str(exc))[:1000]
    finally:
        try:
            with suppress(Exception):
                _run(_docker() + ["rm", "-f", "-v", container], timeout=60)
            try:
                r = _run(_docker() + ["inspect", container], timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                teardown_verified = False
            else:
                if r.returncode == 0:
                    teardown_verified = False
                else:
                    detail = ((r.stderr or "") + (r.stdout or "")).lower()
                    teardown_verified = "no such object" in detail or "no such container" in detail
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    checks.append(
        _check(
            "container_teardown_verified",
            teardown_verified,
            "disposable Postgres container removed (docker inspect fails) on every path",
        )
    )
    status = "pass" if error is None and defect is None and all(c["status"] == "pass" for c in checks) else "fail"
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "before-commit-kill-postgres",
        "status": status,
        "error": error,
        "defect": defect,
        "reason": defect or error,
        "checks": checks,
        "evidence": evidence,
        "migration_version": migration_version,
        "container": container,
        "container_teardown_verified": teardown_verified,
        "technique": (
            "kill subprocess pauses via a subprocess-local replacement of "
            "AgentStorage._enqueue_project_projections_tx — the final hook inside "
            "transition_project's transaction, after the project UPDATE + history "
            "INSERT + outbox INSERT and before commit — signals the parent via an "
            "fsynced file, then hangs; parent proves uncommitted invisibility + row "
            "lock, SIGKILLs, asserts atomic rollback, then retries exactly once from "
            "a fresh unpatched subprocess. No production files modified."
        ),
        "started_at": evidence.get("started_at"),
        "finished_at": _now(),
        "live": {"status": "not_checked", "reason": "disposable Postgres only; never a live DB"},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit the complete report as JSON")
    # Internal subprocess phases (fresh processes so the kill phase can
    # die by SIGKILL mid-transaction).
    parser.add_argument("--phase", choices=("seed", "kill", "retry"), default=None, help=argparse.SUPPRESS)
    parser.add_argument("--dsn", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--result-file", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--project-id", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--signal-file", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.phase is not None:
        if not args.dsn or not args.result_file:
            parser.error("--dsn and --result-file are required with --phase")
        if args.phase in ("kill", "retry") and not args.project_id:
            parser.error(f"--project-id is required with --phase {args.phase}")
        if args.phase == "kill" and not args.signal_file:
            parser.error("--signal-file is required with --phase kill")
        try:
            _validate_loopback_dsn(args.dsn)
        except ValueError as exc:
            print(f"check_transition_before_commit_kill: {exc}", file=sys.stderr)
            return 2
        if args.phase == "seed":
            asyncio.run(_phase_seed(args.dsn, Path(args.result_file)))
        elif args.phase == "kill":
            asyncio.run(
                _phase_kill(
                    args.dsn, UUID(str(args.project_id)),
                    Path(args.result_file), Path(args.signal_file),
                )
            )
        else:
            asyncio.run(_phase_retry(args.dsn, UUID(str(args.project_id)), Path(args.result_file)))
        return 0
    report = _run_parent()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"transition before-commit kill: {report['status']}")
        for c in report.get("checks", []):
            print(f"  {c['status']}: {c['name']} — {c['reason']}")
        if report.get("reason"):
            print(f"  reason: {report['reason']}")
    return 2 if report["status"] == "blocked" else (0 if report["status"] == "pass" else 1)


if __name__ == "__main__":
    sys.exit(main())
