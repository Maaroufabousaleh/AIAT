"""Cold-recovery smoke test for check_workflow_watchdog_recovery.py.

Runs the checker's ``--cold-recovery`` mode end to end (disposable Postgres
container only, never a live DB) when docker is available; skips cleanly
otherwise.  Also covers the ``--cold-phase`` loopback DSN guard, which must
refuse any non-loopback target so an operator mistake can never point a
phase at a live database.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from check_workflow_watchdog_recovery import _validate_loopback_dsn

SCRIPT = Path(__file__).resolve().parents[1] / "check_workflow_watchdog_recovery.py"


def _docker_bin() -> str:
    return os.environ.get("AIAT_WATCHDOG_DOCKER", "docker")


def _docker_available() -> bool:
    if shutil.which(_docker_bin()) is None:
        return False
    try:
        r = subprocess.run(
            [_docker_bin(), "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql+asyncpg://watchdog:secret@127.0.0.1:54321/watchdogdb",
        "postgresql+asyncpg://watchdog:secret@localhost:54321/watchdogdb",
        "postgresql+asyncpg://watchdog:secret@[::1]:54321/watchdogdb",
    ],
)
def test_cold_phase_dsn_guard_accepts_loopback(dsn: str) -> None:
    assert _validate_loopback_dsn(dsn) in {"127.0.0.1", "localhost", "::1"}


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql+asyncpg://watchdog:secret@db.example.com:5432/watchdogdb",
        "postgresql+asyncpg://watchdog:secret@10.0.0.5:5432/watchdogdb",
        "postgresql+asyncpg://watchdog:secret@172.17.0.2:5432/watchdogdb",
        "postgresql+asyncpg://watchdog:secret@/watchdogdb",
        "postgresql+asyncpg://watchdog:secret@127.0.0.1:5432/watchdogdb?host=db.example.com",
        "",
    ],
)
def test_cold_phase_dsn_guard_refuses_non_loopback(dsn: str) -> None:
    with pytest.raises(ValueError):
        _validate_loopback_dsn(dsn)


def test_cold_recovery_smoke() -> None:
    if not _docker_available():
        pytest.skip("docker unavailable; cold-recovery smoke requires a docker daemon")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--cold-recovery", "--json"],
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    assert result.returncode == 0, (
        f"checker exited {result.returncode}\nstdout tail:\n{result.stdout[-2000:]}"
        f"\nstderr tail:\n{result.stderr[-2000:]}"
    )
    report = json.loads(result.stdout)
    assert report["status"] == "pass", json.dumps(report.get("checks"), indent=2)
    assert report["container_teardown_verified"] is True
    assert report["migration_version"]
    checks = {c["name"]: c["status"] for c in report["checks"]}
    assert checks["container_teardown_verified"] == "pass"
    assert checks["alembic_upgrade_head"] == "pass"
    assert all(status == "pass" for status in checks.values())
