from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from sandbox_executor.app import create_app
from sandbox_executor.auth import sign_headers
from sandbox_executor.config import SandboxExecutorConfigError, SandboxExecutorSettings, image_is_immutable
from sandbox_executor.runner import (
    EvidenceIntegrityError,
    JobConflictError,
    SandboxRunner,
    parse_pytest_counts,
    pytest_certification_status,
    request_sha256,
)
from sandbox_executor.schemas import SandboxJobRequest


def _keypair() -> tuple[Ed25519PrivateKey, dict[str, str]]:
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return private, {"tool-service": base64.b64encode(public).decode()}


def _settings(tmp_path: Path, public_keys: dict[str, str]) -> SandboxExecutorSettings:
    return SandboxExecutorSettings.from_environment(
        {
            "SANDBOX_EXECUTOR_PUBLIC_KEYS_JSON": json.dumps(public_keys),
            "AIAT_SANDBOX_IMAGE": "sha256:" + "a" * 64,
            "AIAT_SANDBOX_WORKSPACE_VOLUME": "mas_opencode_workspace",
            "AIAT_SANDBOX_EVIDENCE_DIR": str(tmp_path / "evidence"),
        }
    )


def _pytest_job(**overrides):
    project_id = uuid4()
    worker_id = uuid4()
    run_id = uuid4()
    payload = {
        "schema_version": "aiat.sandbox-execution.v1",
        "job_id": str(uuid4()),
        "kind": "pytest",
        "scope": {
            "company_id": str(uuid4()),
            "project_id": str(project_id),
            "worker_id": str(worker_id),
            "run_id": str(run_id),
        },
        "workspace": {"kind": "run", "id": str(run_id)},
        "test_path": "tests/test_app.py",
        "timeout_seconds": 30,
        "max_output_bytes": 64000,
    }
    payload.update(overrides)
    return payload


def test_config_requires_immutable_image_and_explicit_volume(tmp_path) -> None:
    _, keys = _keypair()
    with pytest.raises(SandboxExecutorConfigError):
        SandboxExecutorSettings.from_environment(
            {
                "SANDBOX_EXECUTOR_PUBLIC_KEYS_JSON": json.dumps(keys),
                "AIAT_SANDBOX_IMAGE": "mas/tool-service:dev",
                "AIAT_SANDBOX_WORKSPACE_VOLUME": "mas_opencode_workspace",
                "AIAT_SANDBOX_EVIDENCE_DIR": str(tmp_path),
            }
        )
    assert image_is_immutable("sha256:" + "b" * 64)
    assert image_is_immutable("registry.example/mas/tool-service@sha256:" + "c" * 64)
    assert not image_is_immutable("mas/tool-service:dev")


def test_schema_rejects_client_controlled_runtime_image_mount_and_limits() -> None:
    job = _pytest_job()
    SandboxJobRequest.model_validate(job)
    for forbidden in ("image", "runtime", "profile", "network_mode", "mounts", "privileged"):
        bad = {**job, forbidden: "client-value"}
        with pytest.raises(ValueError):
            SandboxJobRequest.model_validate(bad)
    bad_scope = {**job, "scope": {**job["scope"], "run_id": str(uuid4())}, "workspace": {"kind": "run", "id": job["scope"]["run_id"]}}
    with pytest.raises(ValueError):
        SandboxJobRequest.model_validate(bad_scope)
    traversal = {**job, "test_path": "../escape.py"}
    with pytest.raises(ValueError):
        SandboxJobRequest.model_validate(traversal)
    with pytest.raises(ValueError):
        SandboxJobRequest.model_validate({**job, "timeout_seconds": 0})


def test_container_command_is_server_controlled(tmp_path) -> None:
    _, keys = _keypair()
    settings = _settings(tmp_path, keys)
    runner = SandboxRunner(settings)
    job = SandboxJobRequest.model_validate(_pytest_job())
    command = runner.build_container_command(
        job,
        docker_binary="/usr/bin/docker",
        container_name="aiat-sbx-test",
        argv=["python", "-m", "pytest", "-q", job.test_path or ""],
    )
    rendered = " ".join(command)
    assert "--runtime=runsc" in command
    assert "--network=none" in command
    assert "--read-only" in command
    assert "--cap-drop=ALL" in command
    assert "--security-opt=no-new-privileges" in command
    assert "--pids-limit=256" in command
    assert "--memory=512m" in command
    assert "--cpus=0.5" in command
    assert "--user=10001:10001" in command
    assert f"type=volume,src=mas_opencode_workspace,dst=/workspace,volume-subpath={job.scope.run_id},readonly" in command
    assert command[-1] == "tests/test_app.py"
    assert "docker.sock" not in rendered


def test_pytest_counts_and_zero_test_status() -> None:
    output = "1 failed, 3 passed, 1 skipped, 1 error in 0.12s"
    counts = parse_pytest_counts(output)
    assert counts == {
        "passed": 3,
        "failed": 1,
        "skipped": 1,
        "xfailed": 0,
        "xpassed": 0,
        "deselected": 0,
        "errors": 1,
        "collected": 6,
    }
    assert pytest_certification_status(
        available=True, returncode=0, timed_out=False,
        counts={"passed": 0, "failed": 0, "errors": 0, "collected": 0},
    ) == "NO_TESTS_COLLECTED"
    assert pytest_certification_status(
        available=True, returncode=0, timed_out=False,
        counts={"passed": 2, "failed": 0, "errors": 0, "collected": 2},
    ) == "PASSED"
    assert pytest_certification_status(
        available=True, returncode=5, timed_out=False,
        counts={"passed": 0, "failed": 0, "errors": 0, "collected": 0},
    ) == "NO_TESTS_COLLECTED"
    assert pytest_certification_status(
        available=False, returncode=None, timed_out=False,
        counts={"passed": 2, "failed": 0, "errors": 0, "collected": 2},
    ) == "SANDBOX_UNAVAILABLE"


@pytest.mark.anyio
async def test_runner_executes_with_runsc_and_persists_evidence(monkeypatch, tmp_path) -> None:
    _, keys = _keypair()
    settings = _settings(tmp_path, keys)
    runner = SandboxRunner(settings)
    job = SandboxJobRequest.model_validate(_pytest_job())

    monkeypatch.setattr(runner, "_probe_runtime", lambda docker: (True, ""))

    class FakePopen:
        def __init__(self, command, stdout=None, stderr=None):
            self.command = command
            self.stdout = stdout
            self.stderr = stderr

        def wait(self, timeout=None):
            self.stdout.write(b"..\n2 passed in 0.01s\n")
            self.stdout.flush()
            return 0

        def kill(self):
            return None

    monkeypatch.setattr(subprocess, "Popen", FakePopen)
    monkeypatch.setattr("sandbox_executor.runner.shutil.which", lambda name: "/usr/bin/docker")
    result = await runner.execute_job(job, client_id="tool-service")
    assert result["available"] is True
    assert result["returncode"] == 0
    assert result["certification_status"] == "PASSED"
    assert result["tests"]["passed"] == 2
    assert result["tests"]["collected"] == 2
    assert result["evidence_sha256"]
    assert result["sandbox_runtime"] == "runsc"
    assert result["network_mode"] == "egress-deny-all"
    loaded = await runner.get_evidence(job.job_id)
    assert loaded is not None and loaded["evidence_sha256"] == result["evidence_sha256"]

    replay = await runner.execute_job(job, client_id="tool-service")
    assert replay["evidence_sha256"] == result["evidence_sha256"]

    changed = SandboxJobRequest.model_validate({**job.model_dump(mode="json"), "timeout_seconds": 31})
    assert request_sha256(changed) != request_sha256(job)
    with pytest.raises(JobConflictError):
        await runner.execute_job(changed, client_id="tool-service")


@pytest.mark.anyio
async def test_runner_fails_closed_when_runtime_unavailable(monkeypatch, tmp_path) -> None:
    _, keys = _keypair()
    settings = _settings(tmp_path, keys)
    runner = SandboxRunner(settings)
    job = SandboxJobRequest.model_validate(_pytest_job())
    monkeypatch.setattr("sandbox_executor.runner.shutil.which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(runner, "_probe_runtime", lambda docker: (False, "gvisor_runsc_runtime_not_available"))
    result = await runner.execute_job(job, client_id="tool-service")
    assert result["available"] is False
    assert result["certification_status"] == "SANDBOX_UNAVAILABLE"
    assert result["verification_blocker"] == "SANDBOX_UNAVAILABLE"
    assert result["reason"] == "gvisor_runsc_runtime_not_available"


@pytest.mark.anyio
async def test_runner_timeout_force_removes_container(monkeypatch, tmp_path) -> None:
    _, keys = _keypair()
    settings = _settings(tmp_path, keys)
    runner = SandboxRunner(settings)
    job = SandboxJobRequest.model_validate(_pytest_job(timeout_seconds=1))
    monkeypatch.setattr(runner, "_probe_runtime", lambda docker: (True, ""))
    monkeypatch.setattr("sandbox_executor.runner.shutil.which", lambda name: "/usr/bin/docker")
    calls: list[list[str]] = []

    class TimeoutPopen:
        def __init__(self, command, stdout=None, stderr=None):
            self.command = command

        def wait(self, timeout=None):
            raise subprocess.TimeoutExpired(self.command, timeout)

        def kill(self):
            calls.append(["kill"])

    def fake_run(command, **kwargs):
        calls.append(list(command))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "Popen", TimeoutPopen)
    monkeypatch.setattr(subprocess, "run", fake_run)
    result = await runner.execute_job(job, client_id="tool-service")
    assert result["timed_out"] is True
    assert result["certification_status"] != "PASSED"
    assert any(call[:2] == ["/usr/bin/docker", "rm"] and "--force" in call for call in calls)


def test_auth_and_http_endpoints(tmp_path, monkeypatch) -> None:
    private, keys = _keypair()
    settings = _settings(tmp_path, keys)
    app = create_app(settings)
    client = TestClient(app)
    job = _pytest_job()
    body = json.dumps(job, sort_keys=True, separators=(",", ":")).encode()
    headers = sign_headers(
        private_key=private,
        client_id="tool-service",
        method="POST",
        path="/v1/jobs/execute",
        body=body,
        nonce="nonce-1",
    )
    # Unknown client is rejected before execution.
    bad_headers = dict(headers, **{"X-AIAT-Client-ID": "other"})
    assert client.post("/v1/jobs/execute", content=body, headers=bad_headers).status_code == 403
    # Replayed nonce is rejected.
    monkeypatch.setattr(app.state.sandbox_runner, "execute_job", lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not execute")))
    # First use consumes a nonce only after successful signature verification.
    fake_ok = {"job_id": job["job_id"], "available": False, "evidence_sha256": "x"}
    async def fake_execute(job_obj, *, client_id):
        return {**fake_ok, "client": client_id}
    monkeypatch.setattr(app.state.sandbox_runner, "execute_job", fake_execute)
    first = client.post("/v1/jobs/execute", content=body, headers=headers)
    assert first.status_code == 200
    assert first.json()["client"] == "tool-service"
    replay = client.post("/v1/jobs/execute", content=body, headers=headers)
    assert replay.status_code == 409


def test_evidence_tampering_fails_closed(tmp_path) -> None:
    _, keys = _keypair()
    settings = _settings(tmp_path, keys)
    runner = SandboxRunner(settings)
    job_id = uuid4()
    path = settings.evidence_dir / f"{job_id}.json"
    path.write_text(json.dumps({"available": True, "evidence_sha256": "bad"}), encoding="utf-8")
    with pytest.raises(EvidenceIntegrityError):
        runner._load_evidence(job_id)
