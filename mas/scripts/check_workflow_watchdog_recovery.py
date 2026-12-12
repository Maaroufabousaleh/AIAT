"""Verify deterministic watchdog timeout and safe-retry semantics.

Default (fixture) mode drives the real schedule-aware watchdog helpers and
the pure workflow controller without storage, workers, network calls, or
state mutation.  It proves boot grace, downtime-aware elapsed time, watchdog
failure transition, restoration to a recorded safe state, and terminal-state
exclusion.

``--cold-recovery`` proves the storage path against a disposable Postgres
docker container only (never a live DB): the real ``watchdog_loop`` fires for
a stuck project in one process, that process dies abruptly, a fresh process
reopens the DB, re-derives state from ``project_state_history`` /
``failed_from_state``, and resumes exactly once via the persisted safe state.
Resource licence/restriction metadata is not a predicate.
"""

from __future__ import annotations

import argparse
import asyncio
from contextlib import suppress
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import parse_qs, urlparse
from uuid import UUID

SCHEMA_VERSION = "aiat.workflow-watchdog-recovery.v1"

MAS_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = MAS_ROOT / "packages" / "mas-core"
APP_ROOT = MAS_ROOT / "apps" / "orchestrator-api"
for _p in (str(CORE_ROOT), str(APP_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mas_core.workflow import (
    InvalidTransitionError,
    WatchdogConfig,
    WorkflowController,
    WorkflowEvent,
    is_terminal_state,
    should_watchdog_fire,
)
from mas_core.workflow.states import ProjectState

# Pinned to the postgres service image in mas/infra/compose/docker-compose.yml
# (same disposable-container pattern as check_project_transition_outbox_faults.py
# and check_restart_reconciliation.py).
PG_IMAGE = "pgvector/pgvector:pg16@sha256:a36250871de0833b8757561c72f2477ef1ddd1101afa4e617fb552e0de514c6b"
PG_USER = "watchdog"
PG_DB = "watchdogdb"
COMPANY_ID = UUID("00000000-0000-4000-a000-000000000e31")
PROJECT_ID = UUID("00000000-0000-4000-a000-000000000e32")


def _check(name: str, passed: bool, reason: str) -> dict[str, Any]:
    return {"name": name, "status": "pass" if passed else "fail", "reason": reason}


async def _controller_checks() -> dict[str, Any]:
    controller = WorkflowController()
    watchdog_result = await controller.transition(
        project_id="fixture-project",
        current_state=ProjectState.IN_PROGRESS,
        event=WorkflowEvent.WATCHDOG_TIMEOUT,
        actor_id="watchdog",
        context={"reason": "fixture timeout"},
    )
    retry_result = await controller.transition(
        project_id="fixture-project",
        current_state=ProjectState.FAILED,
        event=WorkflowEvent.RETRY,
        actor_id="operator",
        context={"last_safe_state": ProjectState.IN_PROGRESS.value},
    )
    cancellation_result = await controller.transition(
        project_id="fixture-project",
        current_state=ProjectState.HUMAN_APPROVAL,
        event=WorkflowEvent.HUMAN_CANCELLED,
        actor_id="operator",
        context={"reason": "fixture cancellation"},
    )
    escalation_result = await controller.transition(
        project_id="fixture-project",
        current_state=ProjectState.PDR_REVIEW,
        event=WorkflowEvent.REVIEW_CIRCUIT_OPEN,
        actor_id="review-circuit",
        context={"reason": "fixture review timeout escalation"},
    )
    timeout_result = await controller.transition(
        project_id="fixture-project",
        current_state=ProjectState.CDR_CREATION,
        event=WorkflowEvent.WATCHDOG_TIMEOUT,
        actor_id="watchdog",
        context={"reason": "fixture node timeout"},
    )
    try:
        controller.next_state(ProjectState.INIT, WorkflowEvent.KPI_SAVED)
    except InvalidTransitionError:
        invalid_transition_blocked = True
    else:
        invalid_transition_blocked = False

    return {
        "watchdog": {
            "prior_state": str(watchdog_result.prior_state),
            "next_state": str(watchdog_result.next_state),
            "event": watchdog_result.event.value,
        },
        "retry": {
            "prior_state": str(retry_result.prior_state),
            "next_state": str(retry_result.next_state),
            "event": retry_result.event.value,
        },
        "cancellation": {
            "prior_state": str(cancellation_result.prior_state),
            "next_state": str(cancellation_result.next_state),
            "event": cancellation_result.event.value,
        },
        "escalation": {
            "prior_state": str(escalation_result.prior_state),
            "next_state": str(escalation_result.next_state),
            "event": escalation_result.event.value,
        },
        "timeout": {
            "prior_state": str(timeout_result.prior_state),
            "next_state": str(timeout_result.next_state),
            "event": timeout_result.event.value,
        },
        "invalid_transition_blocked": invalid_transition_blocked,
    }


def build_report() -> dict[str, Any]:
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    boot_at = now - timedelta(seconds=120)
    stale_project = now - timedelta(hours=2)
    config = WatchdogConfig(timeout_seconds=3600, grace_seconds_after_boot=300)

    during_grace = should_watchdog_fire(
        now=now,
        project_updated_at=stale_project,
        boot_at=boot_at,
        config=config,
    )
    after_grace_before_timeout = should_watchdog_fire(
        now=boot_at + timedelta(seconds=3599),
        project_updated_at=stale_project,
        boot_at=boot_at,
        config=config,
    )
    at_timeout = should_watchdog_fire(
        now=boot_at + timedelta(seconds=3600 + 301),
        project_updated_at=stale_project,
        boot_at=boot_at,
        config=config,
    )
    controller_results = asyncio.run(_controller_checks())
    watchdog_result = controller_results["watchdog"]
    retry_result = controller_results["retry"]

    checks = [
        _check(
            "boot_grace_suppresses_timeout",
            during_grace is False,
            "stale projects are not timed out during the post-boot grace window",
        ),
        _check(
            "downtime_aware_elapsed_time",
            after_grace_before_timeout is False and at_timeout is True,
            "elapsed time starts at max(project.updated_at, boot_at) and fires at the configured boundary",
        ),
        _check(
            "watchdog_transitions_to_failed",
            watchdog_result == {
                "prior_state": ProjectState.IN_PROGRESS.value,
                "next_state": ProjectState.FAILED.value,
                "event": WorkflowEvent.WATCHDOG_TIMEOUT.value,
            },
            "watchdog timeout uses the universal workflow failure transition",
        ),
        _check(
            "retry_restores_last_safe_state",
            retry_result == {
                "prior_state": ProjectState.FAILED.value,
                "next_state": ProjectState.IN_PROGRESS.value,
                "event": WorkflowEvent.RETRY.value,
            },
            "explicit retry restores the recorded safe state rather than guessing a new stage",
        ),
        _check(
            "terminal_states_are_excluded",
            all(is_terminal_state(state) for state in (ProjectState.FAILED, ProjectState.COMPLETED, ProjectState.ARCHIVED)),
            "terminal project states are not automatically re-entered by the watchdog",
        ),
        _check(
            "explicit_human_cancellation",
            controller_results["cancellation"]
            == {
                "prior_state": ProjectState.HUMAN_APPROVAL.value,
                "next_state": ProjectState.ARCHIVED.value,
                "event": WorkflowEvent.HUMAN_CANCELLED.value,
            },
            "human cancellation reaches the terminal archived state through the controller",
        ),
        _check(
            "review_circuit_escalation",
            controller_results["escalation"]
            == {
                "prior_state": ProjectState.PDR_REVIEW.value,
                "next_state": ProjectState.FAILED.value,
                "event": WorkflowEvent.REVIEW_CIRCUIT_OPEN.value,
            },
            "review-circuit escalation uses the universal failure transition",
        ),
        _check(
            "node_timeout_failure",
            controller_results["timeout"]
            == {
                "prior_state": ProjectState.CDR_CREATION.value,
                "next_state": ProjectState.FAILED.value,
                "event": WorkflowEvent.WATCHDOG_TIMEOUT.value,
            },
            "node timeout reaches failure without guessing a recovery state",
        ),
        _check(
            "invalid_transition_fails_closed",
            controller_results["invalid_transition_blocked"] is True,
            "events not present in the transition table are rejected",
        ),
    ]
    status = "pass" if all(item["status"] == "pass" for item in checks) else "fail"
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "fixture",
        "status": status,
        "checks": checks,
        "transition_cases": controller_results,
        "controller": {"storage": False, "worker_dispatch": False, "mutation": False},
        "live": {"status": "not_checked", "reason": "native watchdog and cold-recovery proof remains an operator gate"},
        "licence_metadata": {
            "recorded": False,
            "affects_discovery_install_activation_or_execution": False,
        },
    }


# ---------------------------------------------------------------------------
# Cold-recovery mode (--cold-recovery): disposable Postgres, process death,
# reopen, re-derive, exactly-once safe-state retry.  Never touches a live DB:
# the database is a throwaway docker container removed on every path.
# ---------------------------------------------------------------------------


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _docker() -> list[str]:
    return [os.environ.get("AIAT_WATCHDOG_DOCKER", "docker")]


def _run(cmd: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def _docker_ok() -> tuple[bool, str]:
    try:
        r = _run(_docker() + ["info", "--format", "{{.ServerVersion}}"], timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, type(exc).__name__
    if r.returncode != 0:
        return False, (r.stderr or "").strip()[:200]
    return True, (r.stdout or "").strip()


def _history_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "from_state": str(r.get("from_state") or ""),
            "to_state": str(r.get("to_state") or ""),
            "event": str(r.get("event") or ""),
            "triggered_by": str(r.get("triggered_by") or ""),
        }
        for r in rows
    ]


def _write_result(path: Path, payload: dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, sort_keys=True)
        fh.flush()
        os.fsync(fh.fileno())


_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _validate_loopback_dsn(dsn: str) -> str:
    """Return the DSN host if it is loopback, else raise ``ValueError``.

    The hidden ``--cold-phase`` entrypoint must never target a live DB by
    operator mistake, so only loopback hosts are accepted.  The DSN itself
    (which carries a password) is never included in the error.
    """
    parsed = urlparse(dsn)
    host = (parsed.hostname or "").lower()
    if host not in _LOOPBACK_HOSTS:
        raise ValueError("refusing non-loopback DSN host for --cold-phase")
    query_host = parse_qs(parsed.query).get("host", [None])[0]
    if query_host is not None and query_host.lower() not in _LOOPBACK_HOSTS:
        raise ValueError("refusing non-loopback DSN host for --cold-phase")
    return host


def _phase_fail(result_file: Path, stage: str, exc: BaseException) -> NoReturn:
    """Record a phase failure and die with a nonzero exit code.

    Writes an error result payload (best-effort), prints the traceback to
    stderr for the parent to surface, then exits 3 via ``os._exit`` — the
    abrupt-death simulation means the failing phase cannot rely on graceful
    cleanup, and a 0 exit must only ever follow a successfully written
    result file.
    """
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


async def _phase_watchdog(dsn: str, result_file: Path) -> None:
    """Phase 1 (own process): seed a stuck project, fire the real watchdog
    loop, record the outcome, then die abruptly (os._exit, no graceful
    storage close) to simulate process death."""
    import sqlalchemy as sa

    from mas_core.memory import models as t
    from mas_core.memory.storage import AgentStorage
    from mas_core.workflow import WatchdogConfig, WorkflowController

    import orchestrator_api.main as main_module

    main_module.WATCHDOG_INTERVAL_S = 0
    storage = AgentStorage(dsn)
    try:
        await storage.connect()
        async with storage.engine.begin() as conn:
            await conn.execute(
                t.companies.insert().values(
                    id=COMPANY_ID,
                    slug="aiat-watchdog-recovery-v1",
                    name="AIAT Watchdog Recovery Fixture",
                    created_by="watchdog-recovery-fixture",
                )
            )
        await storage.create_project(
            name="aiat-watchdog-recovery-v1",
            description="bounded watchdog cold-recovery fixture",
            state="IN_PROGRESS",
            created_by="watchdog-recovery-fixture",
            company_id=COMPANY_ID,
            project_id=PROJECT_ID,
        )
        stale_at = datetime.now(tz=UTC) - timedelta(hours=2)
        async with storage.engine.begin() as conn:
            await conn.execute(
                t.projects.update().where(t.projects.c.id == PROJECT_ID).values(updated_at=stale_at)
            )
        await storage.set_config("system_state", "RUNNING")
        config = WatchdogConfig(timeout_seconds=3600, grace_seconds_after_boot=60)
        boot_at = datetime.now(tz=UTC) - timedelta(hours=3)
        # Deliberately pass a storage-less controller, as legacy callers do:
        # watchdog_loop must upgrade it so the firing persists.
        controller = WorkflowController(storage=None)
        await main_module.watchdog_loop(
            storage, controller, config, boot_at, asyncio.Event(), max_iterations=1
        )
        project = await storage.get_project(PROJECT_ID) or {}
        history = await storage.get_project_history(PROJECT_ID)
        _write_result(
            result_file,
            {
                "stage": "watchdog_fired",
                "state": str(project.get("state") or ""),
                "failed_from_state": str(project.get("failed_from_state") or ""),
                "history": _history_summary(history),
            },
        )
    except BaseException as exc:
        _phase_fail(result_file, "watchdog", exc)
    # Abrupt death (exit 0 only reached after the result file above was
    # written successfully): committed transactions are already durable in
    # Postgres; skipping graceful close proves no in-memory state is needed
    # for recovery.
    os._exit(0)


async def _phase_recover(dsn: str, result_file: Path) -> None:
    """Phase 2 (fresh process): reopen the DB, re-derive watchdog state,
    resume exactly once via the persisted safe state, and prove a duplicate
    resume is rejected by the storage CAS guard without a second history row."""
    from mas_core.memory.storage import AgentStorage
    from mas_core.workflow import WatchdogConfig, WorkflowController, WorkflowEvent

    import orchestrator_api.main as main_module

    main_module.WATCHDOG_INTERVAL_S = 0
    storage = AgentStorage(dsn)
    try:
        await storage.connect()
        controller = WorkflowController(storage=storage)
        reopened_project = await storage.get_project(PROJECT_ID) or {}
        history_on_reopen = await storage.get_project_history(PROJECT_ID)

        # Watchdog re-derivation: FAILED is terminal, so a fresh sweep must
        # not fire a second watchdog_timeout for this project.
        config = WatchdogConfig(timeout_seconds=3600, grace_seconds_after_boot=60)
        boot_at = datetime.now(tz=UTC) - timedelta(hours=3)
        await main_module.watchdog_loop(
            storage, controller, config, boot_at, asyncio.Event(), max_iterations=1
        )
        history_after_sweep = await storage.get_project_history(PROJECT_ID)

        # Safe-state retry: no context supplied — the last safe state must be
        # re-derived from the persisted failed_from_state.
        retry = await controller.transition(
            project_id=str(PROJECT_ID),
            current_state=ProjectState.FAILED,
            event=WorkflowEvent.RETRY,
            actor_id="operator",
            context={},
        )
        # Duplicate resume (e.g. a second recovered process racing): the
        # storage CAS guard (expected_state=FAILED) must reject it.
        duplicate_rejected = False
        try:
            await controller.transition(
                project_id=str(PROJECT_ID),
                current_state=ProjectState.FAILED,
                event=WorkflowEvent.RETRY,
                actor_id="operator",
                context={},
            )
        except ValueError:
            duplicate_rejected = True

        final_project = await storage.get_project(PROJECT_ID) or {}
        final_history = await storage.get_project_history(PROJECT_ID)
        _write_result(
            result_file,
            {
                "stage": "recovered",
                "state_on_reopen": str(reopened_project.get("state") or ""),
                "failed_from_state_on_reopen": str(reopened_project.get("failed_from_state") or ""),
                "history_on_reopen": _history_summary(history_on_reopen),
                "history_after_sweep": _history_summary(history_after_sweep),
                "retry_next_state": str(retry.next_state),
                "duplicate_retry_rejected": duplicate_rejected,
                "final_state": str(final_project.get("state") or ""),
                "final_history": _history_summary(final_history),
            },
        )
    except BaseException as exc:
        _phase_fail(result_file, "recover", exc)
    # Exit 0 only reached after the result file above was written
    # successfully; any earlier failure exits 3 via _phase_fail.
    os._exit(0)


def _run_cold_recovery() -> dict[str, Any]:
    ok, detail = _docker_ok()
    if not ok:
        return {
            "schema_version": SCHEMA_VERSION,
            "mode": "cold-recovery-postgres",
            "status": "blocked",
            "reason": f"docker unavailable: {detail[:200]}",
            "controller": {"storage": False, "worker_dispatch": False, "mutation": False},
            "live": {"status": "not_checked", "reason": "--live against real stacks remains reserved"},
        }
    container = f"aiat-watchdog-recovery-{secrets.token_hex(5)}"
    port = _free_port()
    password = secrets.token_urlsafe(18)
    dsn = f"postgresql+asyncpg://{PG_USER}:{password}@127.0.0.1:{port}/{PG_DB}"
    workdir = Path(tempfile.mkdtemp(prefix="aiat-watchdog-recovery-"))
    checks: list[dict[str, Any]] = []
    phase1: dict[str, Any] = {}
    phase2: dict[str, Any] = {}
    migration_version: str | None = None
    teardown_verified = False
    error: str | None = None

    def _scrub(text: str) -> str:
        return text.replace(password, "***").replace(dsn, "***")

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
        # Wire migration_version to the revision actually recorded in the
        # disposable DB after `alembic upgrade head` (never a dead None on
        # the success path).
        r = _run(
            _docker()
            + [
                "exec", container, "psql", "-U", PG_USER, "-d", PG_DB,
                "-At", "-c", "SELECT version_num FROM alembic_version;",
            ],
            timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError(
                f"alembic_version query failed: {_scrub((r.stderr or '').strip()[:400])}"
            )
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

        for phase, result in (("watchdog", phase1), ("recover", phase2)):
            result_file = workdir / f"{phase}.json"
            r = _run(
                [
                    sys.executable, str(Path(__file__).resolve()),
                    "--cold-phase", phase, "--dsn", dsn,
                    "--result-file", str(result_file),
                ],
                timeout=240,
            )
            if result_file.exists():
                loaded = json.loads(result_file.read_text(encoding="utf-8"))
                # Scrub any DSN/password an error payload may have captured
                # before it lands in the report.
                loaded = json.loads(_scrub(json.dumps(loaded)))
                result.update(loaded)
            if r.returncode != 0:
                # Surface the phase's stderr (and stdout) so a failed phase
                # is diagnosable from the report's error field alone.
                detail = _scrub(((r.stderr or "") + "\n" + (r.stdout or ""))[-2000:])
                phase_error = result.get("error")
                suffix = f" | phase error: {_scrub(str(phase_error))[:500]}" if phase_error else ""
                raise RuntimeError(f"cold phase {phase} exited {r.returncode}: {detail}{suffix}")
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
                    # Only a no-such-object/container reply proves the
                    # container is gone; daemon/CLI errors must not be
                    # mistaken for verified teardown.
                    detail = ((r.stderr or "") + (r.stdout or "")).lower()
                    teardown_verified = "no such object" in detail or "no such container" in detail
        finally:
            # Result JSON was already loaded into the report above; the
            # temp workdir itself is disposable.
            shutil.rmtree(workdir, ignore_errors=True)

    def _count(rows: list[dict[str, Any]], event: str) -> int:
        return sum(1 for row in rows if row.get("event") == event)

    hist1 = phase1.get("history") or []
    hist2 = phase2.get("final_history") or []
    checks.extend(
        [
            _check(
                "watchdog_transition_persisted",
                phase1.get("state") == "FAILED"
                and phase1.get("failed_from_state") == "IN_PROGRESS"
                and _count(hist1, "watchdog_timeout") == 1
                and any(
                    row.get("from_state") == "IN_PROGRESS"
                    and row.get("to_state") == "FAILED"
                    and row.get("triggered_by") == "watchdog"
                    for row in hist1
                ),
                "watchdog firing persisted state + failed_from_state + one history row via AgentStorage.transition_project",
            ),
            _check(
                "transitions_visible_after_reopen",
                phase2.get("state_on_reopen") == "FAILED"
                and phase2.get("failed_from_state_on_reopen") == "IN_PROGRESS"
                and _count(phase2.get("history_on_reopen") or [], "watchdog_timeout") == 1,
                "fresh process re-read FAILED state, failed_from_state, and watchdog history row from Postgres",
            ),
            _check(
                "watchdog_exactly_once_after_reopen",
                _count(phase2.get("history_after_sweep") or [], "watchdog_timeout") == 1,
                "re-derived watchdog sweep adds no second watchdog_timeout row (FAILED is terminal)",
            ),
            _check(
                "safe_state_retry_exactly_once",
                phase2.get("retry_next_state") == "IN_PROGRESS"
                and phase2.get("final_state") == "IN_PROGRESS"
                and _count(hist2, "retry") == 1
                and phase2.get("duplicate_retry_rejected") is True,
                "retry restored persisted IN_PROGRESS safe state once; duplicate resume rejected by CAS with no extra history row",
            ),
            _check(
                "container_teardown_verified",
                teardown_verified,
                "disposable Postgres container removed (docker inspect fails) on every path",
            ),
        ]
    )
    status = "pass" if error is None and all(c["status"] == "pass" for c in checks) else "fail"
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "cold-recovery-postgres",
        "status": status,
        "error": error,
        "checks": checks,
        "phase_watchdog": phase1,
        "phase_recover": phase2,
        "migration_version": migration_version,
        "container": container,
        "container_teardown_verified": teardown_verified,
        "controller": {"storage": True, "worker_dispatch": False, "mutation": True},
        "live": {"status": "not_checked", "reason": "--live against real stacks remains reserved"},
        "licence_metadata": {
            "recorded": False,
            "affects_discovery_install_activation_or_execution": False,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit the complete report as JSON")
    parser.add_argument("--live", action="store_true", help="reserved; native live evidence is not claimed (real stacks; cold-recovery uses disposable Postgres)")
    parser.add_argument(
        "--cold-recovery",
        action="store_true",
        help="run the disposable-Postgres cold-recovery proof (docker only; never a live DB)",
    )
    # Internal subprocess phases for --cold-recovery (fresh processes so the
    # watchdog phase can die abruptly and recovery re-derives from Postgres).
    parser.add_argument("--cold-phase", choices=("watchdog", "recover"), default=None, help=argparse.SUPPRESS)
    parser.add_argument("--dsn", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--result-file", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.cold_phase is not None:
        if not args.dsn or not args.result_file:
            parser.error("--dsn and --result-file are required with --cold-phase")
        try:
            _validate_loopback_dsn(args.dsn)
        except ValueError as exc:
            print(f"check_workflow_watchdog_recovery: {exc}", file=sys.stderr)
            return 2
        phase = _phase_watchdog if args.cold_phase == "watchdog" else _phase_recover
        asyncio.run(phase(args.dsn, Path(args.result_file)))
        return 0
    if args.cold_recovery:
        report = _run_cold_recovery()
    elif args.live:
        report = {
            "schema_version": SCHEMA_VERSION,
            "mode": "live",
            "status": "blocked",
            "reason": "native watchdog/cold-recovery evidence requires an explicitly selected operator window",
            "controller": {"storage": False, "worker_dispatch": False, "mutation": False},
            "licence_metadata": {
                "recorded": False,
                "affects_discovery_install_activation_or_execution": False,
            },
        }
    else:
        report = build_report()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"workflow watchdog/recovery: {report['status']}")
    return 2 if report["status"] == "blocked" else (0 if report["status"] == "pass" else 1)


if __name__ == "__main__":
    sys.exit(main())
