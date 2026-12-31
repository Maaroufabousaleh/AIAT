from __future__ import annotations

import base64
import hashlib
import json
from uuid import uuid4

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
from tool_service.sandbox_client import execute_sandbox_job, signed_executor_headers
from tool_service.tools.opencode_workspace import OpenCodeWorkspacePytestTool


def _private_key() -> tuple[Ed25519PrivateKey, str, str]:
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return key, base64.b64encode(raw).decode(), base64.b64encode(public).decode()


def test_signed_executor_headers_bind_method_path_body_and_nonce() -> None:
    key, _, _ = _private_key()
    body = b'{"job_id":"abc"}'
    headers = signed_executor_headers(
        private_key=key,
        client_id="tool-service",
        method="POST",
        path="/v1/jobs/execute",
        body=body,
        timestamp=1700000000,
        nonce="nonce-1",
    )
    assert headers["X-AIAT-Signature-Version"] == "aiat.sandbox.v1"
    assert headers["X-AIAT-Client-ID"] == "tool-service"
    assert headers["X-AIAT-Nonce"] == "nonce-1"
    canonical = "\n".join(
        (
            "aiat.sandbox.v1",
            "POST",
            "/v1/jobs/execute",
            "1700000000",
            "nonce-1",
            hashlib.sha256(body).hexdigest(),
        )
    ).encode()
    key.public_key().verify(base64.b64decode(headers["X-AIAT-Signature"]), canonical)


@pytest.mark.anyio
async def test_executor_client_returns_fail_closed_unavailable_on_http_error(monkeypatch) -> None:
    _, private_b64, _ = _private_key()
    monkeypatch.setenv("SANDBOX_EXECUTOR_URL", "http://sandbox-executor:8003")
    monkeypatch.setenv("AIAT_SANDBOX_EXECUTOR_PRIVATE_KEY", private_b64)
    payload = {"job_id": str(uuid4()), "kind": "pytest"}

    class BrokenClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            raise httpx.ConnectError("down")

    monkeypatch.setattr("tool_service.sandbox_client.httpx.AsyncClient", BrokenClient)
    result = await execute_sandbox_job(payload, request_timeout=30)
    assert result["available"] is False
    assert result["reason"] == "sandbox_executor_unavailable"
    assert result["certification_status"] == "SANDBOX_UNAVAILABLE"
    assert result["verification_blocker"] == "SANDBOX_UNAVAILABLE"


@pytest.mark.anyio
async def test_invalid_scope_identifier_fails_closed_before_executor_call(monkeypatch, tmp_path) -> None:
    from tool_service.tools.adapters import _run_sandboxed_process

    monkeypatch.setenv("SANDBOX_EXECUTOR_URL", "http://sandbox-executor:8003")
    monkeypatch.setenv("AIAT_SANDBOX_EXECUTOR_PRIVATE_KEY", "a" * 43 + "=")
    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))

    async def fail_if_called(*args, **kwargs):
        raise AssertionError("executor must not be called with an invalid scope id")

    monkeypatch.setattr("tool_service.tools.adapters.execute_sandbox_job", fail_if_called)
    result = await _run_sandboxed_process(
        ["python", "-m", "pytest", "-q", "tests/test_app.py"],
        cwd=tmp_path,
        timeout=30,
        max_output_bytes=64_000,
        workspace_root=tmp_path,
        scope_context={"project_id": "not-a-uuid", "caller_id": str(uuid4())},
        job_kind="pytest",
        workspace_kind="run",
        workspace_id=str(uuid4()),
        test_path="tests/test_app.py",
    )
    assert result["available"] is False
    assert result["reason"] == "sandbox_scope_invalid"
    assert result["certification_status"] == "SANDBOX_UNAVAILABLE"
    assert result["verification_blocker"] == "SANDBOX_UNAVAILABLE"


@pytest.mark.anyio
async def test_opencode_pytest_uses_signed_executor_job_with_scope_and_evidence(monkeypatch, tmp_path) -> None:
    _, private_b64, _ = _private_key()
    monkeypatch.setenv("SANDBOX_EXECUTOR_URL", "http://sandbox-executor:8003")
    monkeypatch.setenv("AIAT_SANDBOX_EXECUTOR_PRIVATE_KEY", private_b64)
    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))
    # A configured local adapter must not be used when the executor is present.
    monkeypatch.setenv("TOOL_SANDBOX_COMMAND", "/bin/false")
    project_id = uuid4()
    worker_id = uuid4()
    run_id = uuid4()
    company_id = uuid4()
    run_root = tmp_path / str(run_id)
    (run_root / "tests").mkdir(parents=True)
    (run_root / "tests" / "test_app.py").write_text("def test_ok(): assert 1 + 1 == 2\n", encoding="utf-8")
    captured: dict[str, object] = {}

    class FakeResponse:
        status_code = 200

        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, content=None, headers=None):
            payload = json.loads(content)
            captured["url"] = url
            captured["payload"] = payload
            captured["headers"] = headers
            return FakeResponse(
                {
                    "schema_version": "aiat.sandbox-evidence.v1",
                    "job_id": payload["job_id"],
                    "available": True,
                    "returncode": 0,
                    "timed_out": False,
                    "duration_ms": 12.5,
                    "stdout": "..\\n2 passed in 0.01s\\n",
                    "stderr": "",
                    "sandbox_profile": "sandboxed",
                    "sandbox_class": "sandboxed",
                    "sandbox_runtime": "runsc",
                    "network_mode": "egress-deny-all",
                    "certification_status": "PASSED",
                    "verification_blocker": None,
                    "tests": {"passed": 2, "failed": 0, "skipped": 0, "errors": 0, "xfailed": 0, "xpassed": 0, "collected": 2},
                    "evidence_sha256": "a" * 64,
                }
            )

    monkeypatch.setattr("tool_service.sandbox_client.httpx.AsyncClient", FakeClient)
    result = await OpenCodeWorkspacePytestTool().execute(
        workspace_run_id=str(run_id),
        path="tests/test_app.py",
        _aiat_context={
            "caller_id": str(worker_id),
            "project_id": str(project_id),
            "worker_run_id": str(run_id),
            "company_id": str(company_id),
            "idempotency_key": "key-1",
        },
    )
    assert result["certification_status"] == "PASSED"
    assert result["verification_blocker"] is None
    assert result["passed"] == 2
    assert result["collected"] == 2
    assert result["evidence_sha256"] == "a" * 64
    assert result["executor_verified"] is True
    assert result["sandbox_runtime"] == "runsc"

    payload = captured["payload"]
    assert captured["url"] == "http://sandbox-executor:8003/v1/jobs/execute"
    assert payload["schema_version"] == "aiat.sandbox-execution.v1"
    assert payload["kind"] == "pytest"
    assert payload["test_path"] == "tests/test_app.py"
    assert payload["scope"] == {
        "company_id": str(company_id),
        "project_id": str(project_id),
        "worker_id": str(worker_id),
        "run_id": str(run_id),
    }
    assert payload["workspace"] == {"kind": "run", "id": str(run_id)}
    for forbidden in ("image", "runtime", "profile", "network_mode", "mounts", "privileged"):
        assert forbidden not in payload
    headers = captured["headers"]
    assert headers["X-AIAT-Signature-Version"] == "aiat.sandbox.v1"
    assert headers["X-AIAT-Client-ID"] == "tool-service"
    assert headers["X-AIAT-Signature"]
