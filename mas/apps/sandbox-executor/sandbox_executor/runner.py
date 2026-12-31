"""Server-controlled Docker/gVisor execution and durable evidence storage."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import anyio

from .config import SandboxExecutorSettings
from .schemas import SandboxJobRequest

EVIDENCE_SCHEMA_VERSION = "aiat.sandbox-evidence.v1"
_SANDBOX_UID = "10001:10001"
_TEST_COUNT_NAMES = ("passed", "failed", "skipped", "xfailed", "xpassed", "deselected")


class JobConflictError(ValueError):
    """The same job id was submitted with a different canonical request."""


class EvidenceIntegrityError(RuntimeError):
    """Durable evidence exists but its digest does not match its content."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def request_sha256(job: SandboxJobRequest) -> str:
    return hashlib.sha256(canonical_json(job.model_dump(mode="json")).encode("utf-8")).hexdigest()


def parse_pytest_counts(output: str) -> dict[str, int]:
    counts = {name: 0 for name in _TEST_COUNT_NAMES}
    for name in _TEST_COUNT_NAMES:
        match = re.search(rf"\b(\d+)\s+{name}\b", output)
        if match:
            counts[name] = int(match.group(1))
    errors = 0
    for match in re.finditer(r"\b(\d+)\s+errors?\b", output):
        errors = max(errors, int(match.group(1)))
    counts["errors"] = errors
    counts["collected"] = sum(
        counts[name]
        for name in ("passed", "failed", "skipped", "xfailed", "xpassed", "errors")
    )
    return counts


def pytest_certification_status(
    *,
    available: bool,
    returncode: int | None,
    timed_out: bool,
    counts: dict[str, int],
) -> str:
    if not available:
        return "SANDBOX_UNAVAILABLE"
    if counts.get("collected", 0) == 0 or returncode == 5:
        return "NO_TESTS_COLLECTED"
    if (
        not timed_out
        and returncode == 0
        and counts.get("passed", 0) > 0
        and counts.get("failed", 0) == 0
        and counts.get("errors", 0) == 0
    ):
        return "PASSED"
    return "FAILED"


def command_succeeded(*, available: bool, returncode: int | None, timed_out: bool) -> bool:
    return bool(available and not timed_out and returncode == 0)


def _bounded_reason_prefix(runtime: str) -> str:
    return "kata" if runtime.startswith("kata") else "gvisor"


class SandboxRunner:
    """Execute validated jobs with fixed Docker flags and persist evidence."""

    def __init__(self, settings: SandboxExecutorSettings) -> None:
        self.settings = settings
        self._job_locks: dict[str, anyio.Lock] = {}
        self._lock_guard = anyio.Lock()
        self.settings.evidence_dir.mkdir(parents=True, exist_ok=True)

    # ── Durable evidence ───────────────────────────────────────────────────
    def _evidence_path(self, job_id: UUID) -> Path:
        return self.settings.evidence_dir / f"{job_id}.json"

    def _evidence_digest(self, evidence: dict[str, Any]) -> str:
        payload = {key: value for key, value in evidence.items() if key != "evidence_sha256"}
        return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()

    def _load_evidence(self, job_id: UUID) -> dict[str, Any] | None:
        path = self._evidence_path(job_id)
        if not path.exists():
            return None
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise EvidenceIntegrityError("sandbox evidence file is unreadable") from exc
        if not isinstance(stored, dict):
            raise EvidenceIntegrityError("sandbox evidence file is invalid")
        expected = stored.get("evidence_sha256")
        if not isinstance(expected, str) or expected != self._evidence_digest(stored):
            raise EvidenceIntegrityError("sandbox evidence digest mismatch")
        return stored

    def _save_evidence(self, job_id: UUID, evidence: dict[str, Any]) -> dict[str, Any]:
        stored = dict(evidence)
        stored["evidence_sha256"] = self._evidence_digest(stored)
        path = self._evidence_path(job_id)
        fd, temp_name = tempfile.mkstemp(dir=str(self.settings.evidence_dir), prefix=f".{job_id}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(canonical_json(stored))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
        return stored

    async def get_evidence(self, job_id: UUID) -> dict[str, Any] | None:
        return self._load_evidence(job_id)

    async def _lock_for_job(self, job_id: UUID) -> anyio.Lock:
        key = str(job_id)
        async with self._lock_guard:
            lock = self._job_locks.get(key)
            if lock is None:
                lock = anyio.Lock()
                self._job_locks[key] = lock
            return lock

    # ── Runtime and command construction ───────────────────────────────────
    def _probe_runtime(self, docker_binary: str) -> tuple[bool, str]:
        runtime_name = self.settings.runtime
        prefix = _bounded_reason_prefix(runtime_name)
        try:
            probe = subprocess.run(
                [docker_binary, "info", "--format", "{{json .Runtimes}}"],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except subprocess.TimeoutExpired:
            return False, f"{prefix}_runtime_probe_timeout"
        except OSError:
            return False, f"{prefix}_runtime_probe_failed"
        if probe.returncode != 0:
            return False, f"{prefix}_runtime_probe_failed"
        try:
            runtimes = json.loads(probe.stdout)
        except json.JSONDecodeError:
            return False, f"{prefix}_runtime_probe_invalid_response"
        if not isinstance(runtimes, dict):
            return False, f"{prefix}_runtime_probe_invalid_response"
        if runtime_name not in runtimes:
            suffix = "runsc_runtime_not_available" if runtime_name == "runsc" else "runtime_not_available"
            return False, f"{prefix}_{suffix}"
        return True, ""

    def runtime_ready(self) -> tuple[bool, str]:
        docker = shutil.which(self.settings.docker_binary)
        if docker is None:
            return False, f"{_bounded_reason_prefix(self.settings.runtime)}_docker_cli_not_available"
        return self._probe_runtime(docker)

    def _command_allowed(self, argv: list[str]) -> bool:
        candidate = tuple(argv)
        return any(
            candidate[: len(prefix)] == prefix
            for prefix in self.settings.allowed_command_prefixes
        )

    def _build_argv(self, job: SandboxJobRequest) -> list[str]:
        if job.kind == "pytest":
            assert job.test_path is not None
            return [
                "python",
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                "-q",
                "--tb=short",
                job.test_path,
            ]
        assert job.argv is not None
        if not self._command_allowed(job.argv):
            raise ValueError("command is not allowlisted by the sandbox executor")
        return list(job.argv)

    def build_container_command(
        self,
        job: SandboxJobRequest,
        *,
        docker_binary: str,
        container_name: str,
        argv: list[str],
    ) -> list[str]:
        settings = self.settings
        workdir = "/workspace"
        if job.kind == "command" and job.cwd_rel != ".":
            workdir = f"/workspace/{job.cwd_rel}"
        mount = (
            f"type=volume,src={settings.workspace_volume},dst=/workspace,"
            f"volume-subpath={job.workspace_subpath()},readonly"
        )
        return [
            docker_binary,
            "run",
            "--rm",
            "--name",
            container_name,
            f"--runtime={settings.runtime}",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            f"--pids-limit={settings.pids_limit}",
            f"--memory={settings.memory_mb}m",
            f"--cpus={settings.cpus:g}",
            f"--user={_SANDBOX_UID}",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=128m",
            "--env",
            "HOME=/tmp",
            "--env",
            "XDG_CONFIG_HOME=/tmp/.config",
            "--env",
            "XDG_CACHE_HOME=/tmp/.cache",
            "--env",
            "PATH=/usr/local/bin:/usr/local/sbin:/usr/bin:/usr/sbin:/bin:/sbin",
            "--env",
            "PYTHONNOUSERSITE=1",
            "--env",
            "PYTHONDONTWRITEBYTECODE=1",
            "--env",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
            "--env",
            "SEMGREP_SETTINGS_FILE=/tmp/.semgrep/settings.yml",
            "--mount",
            mount,
            "--workdir",
            workdir,
            settings.image,
            *argv,
        ]

    # ── Execution ──────────────────────────────────────────────────────────
    def _unavailable_evidence(
        self,
        job: SandboxJobRequest,
        *,
        client_id: str,
        request_hash: str,
        started: datetime,
        reason: str,
        duration_ms: float = 0.0,
    ) -> dict[str, Any]:
        return {
            "schema_version": EVIDENCE_SCHEMA_VERSION,
            "job_id": str(job.job_id),
            "request_sha256": request_hash,
            "client_id": client_id,
            "kind": job.kind,
            "scope": job.scope.model_dump(mode="json"),
            "workspace": job.workspace.model_dump(mode="json") if job.workspace else None,
            "profile": self.settings.profile,
            "sandbox_profile": self.settings.profile,
            "sandbox_class": self.settings.profile,
            "runtime": self.settings.runtime,
            "sandbox_runtime": self.settings.runtime,
            "image": self.settings.image,
            "network_mode": "egress-deny-all",
            "docker_network_mode": "none",
            "limits": {
                "memory_mb": self.settings.memory_mb,
                "cpus": self.settings.cpus,
                "pids_limit": self.settings.pids_limit,
                "timeout_seconds": job.timeout_seconds,
                "max_output_bytes": job.max_output_bytes,
                "workspace_read_only": True,
            },
            "available": False,
            "reason": reason,
            "returncode": None,
            "timed_out": False,
            "duration_ms": round(duration_ms, 2),
            "stdout": "",
            "stderr": "",
            "stdout_truncated": False,
            "stderr_truncated": False,
            "stdout_sha256": hashlib.sha256(b"").hexdigest(),
            "stderr_sha256": hashlib.sha256(b"").hexdigest(),
            "tests": None,
            "certification_status": "SANDBOX_UNAVAILABLE",
            "verification_blocker": "SANDBOX_UNAVAILABLE",
            "cleanup": "no_container_launched",
            "created_at": started.isoformat(),
            "completed_at": datetime.now(tz=UTC).isoformat(),
        }

    def _execute_blocking(
        self,
        job: SandboxJobRequest,
        *,
        client_id: str,
        request_hash: str,
    ) -> dict[str, Any]:
        started_at = datetime.now(tz=UTC)
        started = time.monotonic()
        if job.timeout_seconds > self.settings.max_timeout_seconds:
            return self._unavailable_evidence(
                job,
                client_id=client_id,
                request_hash=request_hash,
                started=started_at,
                reason="sandbox_timeout_exceeds_server_limit",
                duration_ms=(time.monotonic() - started) * 1000,
            )
        if job.max_output_bytes > self.settings.max_output_bytes:
            return self._unavailable_evidence(
                job,
                client_id=client_id,
                request_hash=request_hash,
                started=started_at,
                reason="sandbox_output_limit_exceeds_server_limit",
                duration_ms=(time.monotonic() - started) * 1000,
            )
        try:
            argv = self._build_argv(job)
        except ValueError:
            return self._unavailable_evidence(
                job,
                client_id=client_id,
                request_hash=request_hash,
                started=started_at,
                reason="sandbox_command_not_allowlisted",
                duration_ms=(time.monotonic() - started) * 1000,
            )
        docker = shutil.which(self.settings.docker_binary)
        if docker is None:
            return self._unavailable_evidence(
                job,
                client_id=client_id,
                request_hash=request_hash,
                started=started_at,
                reason=f"{_bounded_reason_prefix(self.settings.runtime)}_docker_cli_not_available",
                duration_ms=(time.monotonic() - started) * 1000,
            )
        runtime_available, runtime_reason = self._probe_runtime(docker)
        if not runtime_available:
            return self._unavailable_evidence(
                job,
                client_id=client_id,
                request_hash=request_hash,
                started=started_at,
                reason=runtime_reason,
                duration_ms=(time.monotonic() - started) * 1000,
            )
        container_name = f"aiat-sbx-{job.job_id.hex}"
        command = self.build_container_command(
            job,
            docker_binary=docker,
            container_name=container_name,
            argv=argv,
        )
        output_limit = min(job.max_output_bytes, self.settings.max_output_bytes)
        timeout = min(job.timeout_seconds, self.settings.max_timeout_seconds)
        cleanup = "container_removed_by_rm"
        try:
            with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
                try:
                    process = subprocess.Popen(command, stdout=stdout_file, stderr=stderr_file)
                except OSError:
                    return self._unavailable_evidence(
                        job,
                        client_id=client_id,
                        request_hash=request_hash,
                        started=started_at,
                        reason=f"{_bounded_reason_prefix(self.settings.runtime)}_container_launch_failed",
                        duration_ms=(time.monotonic() - started) * 1000,
                    )
                try:
                    returncode: int | None = process.wait(timeout=timeout)
                    timed_out = False
                except subprocess.TimeoutExpired:
                    timed_out = True
                    returncode = None
                    cleanup = "container_force_removed_on_timeout"
                    process.kill()
                    with suppress(Exception):
                        process.wait(timeout=5)
                    subprocess.run(
                        [docker, "rm", "--force", container_name],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=10,
                    )
                stdout_size = stdout_file.tell()
                stderr_size = stderr_file.tell()
                stdout_file.seek(0)
                stderr_file.seek(0)
                stdout_bytes = stdout_file.read(output_limit)
                stderr_bytes = stderr_file.read(output_limit)
        except Exception:  # noqa: BLE001 - fail closed on local runtime errors
            return self._unavailable_evidence(
                job,
                client_id=client_id,
                request_hash=request_hash,
                started=started_at,
                reason="sandbox_runtime_error",
                duration_ms=(time.monotonic() - started) * 1000,
            )

        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")
        duration_ms = round((time.monotonic() - started) * 1000, 2)
        tests: dict[str, int] | None = None
        certification_status: str
        verification_blocker: str | None = None
        if job.kind == "pytest":
            tests = parse_pytest_counts("\n".join((stdout, stderr)))
            certification_status = pytest_certification_status(
                available=True,
                returncode=returncode,
                timed_out=timed_out,
                counts=tests,
            )
            if certification_status == "NO_TESTS_COLLECTED":
                verification_blocker = "NO_TESTS_COLLECTED"
            elif certification_status != "PASSED":
                verification_blocker = "TESTS_FAILED"
        else:
            certification_status = (
                "PASSED"
                if command_succeeded(available=True, returncode=returncode, timed_out=timed_out)
                else "FAILED"
            )
        evidence = {
            "schema_version": EVIDENCE_SCHEMA_VERSION,
            "job_id": str(job.job_id),
            "request_sha256": request_hash,
            "client_id": client_id,
            "kind": job.kind,
            "scope": job.scope.model_dump(mode="json"),
            "workspace": job.workspace.model_dump(mode="json") if job.workspace else None,
            "profile": self.settings.profile,
            "sandbox_profile": self.settings.profile,
            "sandbox_class": self.settings.profile,
            "runtime": self.settings.runtime,
            "sandbox_runtime": self.settings.runtime,
            "image": self.settings.image,
            "network_mode": "egress-deny-all",
            "docker_network_mode": "none",
            "limits": {
                "memory_mb": self.settings.memory_mb,
                "cpus": self.settings.cpus,
                "pids_limit": self.settings.pids_limit,
                "timeout_seconds": timeout,
                "max_output_bytes": output_limit,
                "workspace_read_only": True,
            },
            "available": True,
            "reason": None,
            "returncode": returncode,
            "timed_out": timed_out,
            "duration_ms": duration_ms,
            "stdout": stdout,
            "stderr": stderr,
            "stdout_truncated": stdout_size > output_limit,
            "stderr_truncated": stderr_size > output_limit,
            "stdout_sha256": hashlib.sha256(stdout_bytes).hexdigest(),
            "stderr_sha256": hashlib.sha256(stderr_bytes).hexdigest(),
            "tests": tests,
            "certification_status": certification_status,
            "verification_blocker": verification_blocker,
            "cleanup": cleanup,
            "created_at": started_at.isoformat(),
            "completed_at": datetime.now(tz=UTC).isoformat(),
        }
        return evidence

    async def execute_job(self, job: SandboxJobRequest, *, client_id: str) -> dict[str, Any]:
        request_hash = request_sha256(job)
        lock = await self._lock_for_job(job.job_id)
        async with lock:
            existing = self._load_evidence(job.job_id)
            if existing is not None:
                if existing.get("request_sha256") != request_hash:
                    raise JobConflictError("job_id was already used for a different request")
                return existing
            evidence = await anyio.to_thread.run_sync(
                lambda: self._execute_blocking(
                    job,
                    client_id=client_id,
                    request_hash=request_hash,
                )
            )
            return self._save_evidence(job.job_id, evidence)
