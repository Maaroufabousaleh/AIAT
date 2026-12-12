#!/usr/bin/env python3
"""Backup restore drill: restore a pg_dump into a disposable Postgres container.

Restores a custom-format pg_dump (``pg_restore`` format) into a throwaway
Postgres container that publishes no host ports and touches no named volume,
verifies ``alembic_version`` and the ``projects`` row count, then always
removes the container.  The live database is never contacted.

Default target is the 2026-12-11 pre-deploy backup
``/home/maaro/aiat-deploy-backups/20261211-201111/mas-predeploy.dump``
(alembic ``0048_worker_run_retry_lineage``, 21 projects — see that
directory's ``STATE.md``).  Expectations are overridable via flags so the
drill can be re-pointed at newer backups.

Usage:
    python3 mas/scripts/check_backup_restore_drill.py [--json]
    python3 mas/scripts/check_backup_restore_drill.py \
        --dump /path/to/other.dump --expect-alembic <rev> --expect-projects <n>

Exit 0 only when restore succeeds and both checks match expectations.
The disposable container is removed on every path (success, restore
failure, query failure, interruption).
"""

from __future__ import annotations

import argparse
import json
import secrets
import subprocess
import sys
import time
import uuid
from pathlib import Path

DEFAULT_DUMP = Path("/home/maaro/aiat-deploy-backups/20261211-201111/mas-predeploy.dump")
DEFAULT_EXPECT_ALEMBIC = "0048_worker_run_retry_lineage"
DEFAULT_EXPECT_PROJECTS = 21
# Pinned to the postgres service image in mas/infra/compose/docker-compose.yml.
DEFAULT_IMAGE = (
    "pgvector/pgvector:pg16@sha256:"
    "a36250871de0833b8757561c72f2477ef1ddd1101afa4e617fb552e0de514c6b"
)
DB_NAME = "mas"
DB_USER = "mas_user"


class DrillError(RuntimeError):
    pass


def run_docker(args: list[str], timeout: int | None = None) -> subprocess.CompletedProcess[str]:
    """Run the docker CLI; isolated here so tests can substitute a fake."""
    try:
        return subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DrillError(
            f"docker {' '.join(args[:2])} timed out after {timeout}s"
        ) from exc


def _must(result: subprocess.CompletedProcess[str], what: str) -> str:
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise DrillError(f"{what} failed (exit {result.returncode}): {detail[:2000]}")
    return result.stdout


def wait_ready(container: str, timeout: int, *, _sleep=time.sleep, _monotonic=time.monotonic) -> None:
    deadline = _monotonic() + timeout
    while _monotonic() < deadline:
        r = run_docker(["exec", container, "pg_isready", "-U", DB_USER, "-d", DB_NAME], timeout=30)
        if r.returncode == 0:
            return
        _sleep(2)
    raise DrillError(f"postgres in {container} not ready within {timeout}s")


def restore_dump(container: str, dump: Path) -> None:
    _must(
        run_docker(
            [
                "exec", container,
                "pg_restore", "-U", DB_USER, "-d", DB_NAME,
                "--no-owner", "--no-privileges", "--exit-on-error",
                "/tmp/restore-drill.dump",
            ],
            timeout=900,
        ),
        "pg_restore",
    )


def query_scalar(container: str, sql: str) -> str:
    out = _must(
        run_docker(["exec", container, "psql", "-U", DB_USER, "-d", DB_NAME, "-At", "-c", sql], timeout=120),
        f"query {sql!r}",
    )
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if len(lines) != 1:
        raise DrillError(f"query {sql!r} expected exactly one row, got {lines!r}")
    return lines[0]


def cleanup(container: str) -> None:
    # Best-effort on every path; never mask the original outcome.
    try:
        run_docker(["rm", "-f", "-v", container], timeout=120)
    except Exception:
        pass


def run_drill(
    dump: Path,
    *,
    expect_alembic: str,
    expect_projects: int,
    image: str = DEFAULT_IMAGE,
    timeout: int = 180,
    container: str | None = None,
) -> dict:
    if not dump.is_file():
        raise DrillError(f"dump not found: {dump}")
    container = container or f"aiat-restore-drill-{uuid.uuid4().hex[:12]}"
    password = secrets.token_urlsafe(32)
    failures: list[str] = []
    alembic: str | None = None
    projects: int | None = None
    try:
        # No published ports, no named volumes: all state lives in the
        # container's writable layer and dies with `docker rm -v`.
        _must(
            run_docker(
                [
                    "run", "-d", "--name", container, "--network", "none",
                    "-e", f"POSTGRES_DB={DB_NAME}",
                    "-e", f"POSTGRES_USER={DB_USER}",
                    "-e", f"POSTGRES_PASSWORD={password}",
                    "-v", f"{dump.resolve()}:/tmp/restore-drill.dump:ro",
                    image,
                ],
                timeout=300,
            ),
            "docker run (disposable postgres)",
        )
        wait_ready(container, timeout)
        restore_dump(container, dump)
        alembic = query_scalar(container, "SELECT version_num FROM alembic_version;")
        raw_projects = query_scalar(container, "SELECT count(*) FROM projects;")
        try:
            projects = int(raw_projects)
        except ValueError:
            failures.append(f"projects count is not an integer: {raw_projects!r}")
        if alembic != expect_alembic:
            failures.append(f"alembic_version {alembic!r} != expected {expect_alembic!r}")
        if projects is not None and projects != expect_projects:
            failures.append(f"projects count {projects} != expected {expect_projects}")
    except subprocess.TimeoutExpired as exc:
        raise DrillError(f"docker operation timed out: {exc}") from exc
    finally:
        cleanup(container)
    report = {
        "ok": not failures,
        "dump": str(dump),
        "container": container,
        "alembic_version": alembic,
        "expected_alembic_version": expect_alembic,
        "projects": projects,
        "expected_projects": expect_projects,
        "failures": failures,
    }
    return report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dump", type=Path, default=DEFAULT_DUMP, help="pg_dump custom-format file")
    p.add_argument("--expect-alembic", default=DEFAULT_EXPECT_ALEMBIC)
    p.add_argument("--expect-projects", type=int, default=DEFAULT_EXPECT_PROJECTS)
    p.add_argument("--image", default=DEFAULT_IMAGE)
    p.add_argument("--timeout", type=int, default=180, help="seconds to wait for postgres readiness")
    p.add_argument("--json", action="store_true", help="emit a single JSON report")
    args = p.parse_args(argv)

    try:
        report = run_drill(
            args.dump,
            expect_alembic=args.expect_alembic,
            expect_projects=args.expect_projects,
            image=args.image,
            timeout=args.timeout,
        )
    except DrillError as exc:
        report = {"ok": False, "dump": str(args.dump), "error": str(exc), "failures": [str(exc)]}
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    elif report["ok"]:
        print(
            f"restore drill OK: alembic_version={report['alembic_version']} "
            f"projects={report['projects']} dump={report['dump']} "
            f"(disposable container {report['container']} removed)"
        )
    else:
        print(f"restore drill FAILED: {report['failures']}", file=sys.stderr)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
