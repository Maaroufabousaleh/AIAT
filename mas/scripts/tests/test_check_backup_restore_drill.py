"""Unit tests for check_backup_restore_drill.py with a fake docker CLI.

Covers: happy path (alembic + projects verified, container removed),
expectation mismatch (fails, still removed), restore failure (fails, still
removed).  The fake matches docker subcommands by argv shape, never by
container name, so the tests stay independent of the random suffix.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "check_backup_restore_drill.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_backup_restore_drill", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mod = _load()


def _cp(rc=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr=stderr)


class FakeDocker:
    def __init__(self, *, alembic="0048_worker_run_retry_lineage", projects="21", restore_rc=0, restore_timeout=False):
        self.calls: list[list[str]] = []
        self.alembic = alembic
        self.projects = projects
        self.restore_rc = restore_rc
        self.restore_timeout = restore_timeout

    def __call__(self, args, timeout=None):
        self.calls.append(list(args))
        if args[:1] == ["run"]:
            # Disposable container must publish no ports/volumes, use no network, and be time-bounded.
            assert "-p" not in args and "--publish" not in args
            assert "--network" in args and args[args.index("--network") + 1] == "none"
            assert timeout is not None and timeout > 0
            assert any(a.endswith(":/tmp/restore-drill.dump:ro") for a in args)
            return _cp()
        if args[:2] == ["exec", args[1]] and "pg_isready" in args:
            return _cp()
        if "pg_restore" in args:
            if self.restore_timeout:
                raise subprocess.TimeoutExpired(cmd=args, timeout=timeout)
            return _cp(rc=self.restore_rc, stderr="boom" if self.restore_rc else "")
        if "psql" in args:
            sql = args[-1]
            if "alembic_version" in sql:
                return _cp(stdout=self.alembic + "\n")
            if "FROM projects" in sql:
                return _cp(stdout=self.projects + "\n")
        if args[:1] == ["rm"]:
            return _cp()
        raise AssertionError(f"unexpected docker args: {args}")

    @property
    def removed(self):
        return any(c[:1] == ["rm"] and "-f" in c and "-v" in c for c in self.calls)


@pytest.fixture
def dump(tmp_path):
    p = tmp_path / "seed.dump"
    p.write_bytes(b"PGDMP")
    return p


def _run(monkeypatch, fake, dump, **kw):
    monkeypatch.setattr(mod, "run_docker", fake)
    return mod.run_drill(
        dump,
        expect_alembic=kw.pop("expect_alembic", "0048_worker_run_retry_lineage"),
        expect_projects=kw.pop("expect_projects", 21),
        **kw,
    )


def test_happy_path_verifies_and_cleans_up(monkeypatch, dump):
    fake = FakeDocker()
    report = _run(monkeypatch, fake, dump)
    assert report["ok"] is True
    assert report["alembic_version"] == "0048_worker_run_retry_lineage"
    assert report["projects"] == 21
    assert report["failures"] == []
    assert fake.removed


def test_expectation_mismatch_fails_and_cleans_up(monkeypatch, dump):
    fake = FakeDocker(alembic="9999_other", projects="3")
    report = _run(monkeypatch, fake, dump)
    assert report["ok"] is False
    assert any("alembic_version" in f for f in report["failures"])
    assert any("projects" in f for f in report["failures"])
    assert fake.removed


def test_restore_failure_fails_and_cleans_up(monkeypatch, dump):
    fake = FakeDocker(restore_rc=1)
    monkeypatch.setattr(mod, "run_docker", fake)
    with pytest.raises(mod.DrillError, match="pg_restore"):
        mod.run_drill(
            dump,
            expect_alembic="0048_worker_run_retry_lineage",
            expect_projects=21,
        )
    assert fake.removed


def test_restore_timeout_becomes_drill_error_and_cleans_up(monkeypatch, dump):
    fake = FakeDocker(restore_timeout=True)
    monkeypatch.setattr(mod, "run_docker", fake)
    with pytest.raises(mod.DrillError, match="timed out"):
        mod.run_drill(dump, expect_alembic="0048_worker_run_retry_lineage", expect_projects=21)
    assert fake.removed


def test_restore_timeout_main_emits_json_report(monkeypatch, dump, capsys):
    fake = FakeDocker(restore_timeout=True)
    monkeypatch.setattr(mod, "run_docker", fake)
    rc = mod.main(["--json", "--dump", str(dump)])
    assert rc == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False and "timed out" in report["error"]
    assert fake.removed


def test_missing_dump_fails_before_docker(monkeypatch, tmp_path):
    fake = FakeDocker()
    monkeypatch.setattr(mod, "run_docker", fake)
    with pytest.raises(mod.DrillError, match="dump not found"):
        mod.run_drill(
            tmp_path / "nope.dump",
            expect_alembic="0048_worker_run_retry_lineage",
            expect_projects=21,
        )
    assert fake.calls == []
