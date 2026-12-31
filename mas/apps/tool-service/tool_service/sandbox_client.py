"""Signed client for the dedicated AIAT sandbox-executor service.

The tool-service never receives a Docker socket.  Every sandbox request is a
structured, signed HTTP job to the executor, which owns the daemon socket and
applies server-side profiles, images, mounts, and limits.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

SIGNATURE_VERSION = "aiat.sandbox.v1"
EXECUTE_PATH = "/v1/jobs/execute"


class SandboxClientConfigurationError(RuntimeError):
    """The executor client is not configured with a valid signed identity."""


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _load_client() -> tuple[str, str, Ed25519PrivateKey]:
    raw_url = os.getenv("SANDBOX_EXECUTOR_URL", "").strip()
    if not raw_url:
        raise SandboxClientConfigurationError("sandbox_executor_not_configured")
    parsed = urlsplit(raw_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise SandboxClientConfigurationError("sandbox_executor_url_invalid")
    client_id = os.getenv("AIAT_SANDBOX_EXECUTOR_CLIENT_ID", "tool-service").strip()
    encoded = os.getenv("AIAT_SANDBOX_EXECUTOR_PRIVATE_KEY", "").strip()
    if not client_id or not encoded:
        raise SandboxClientConfigurationError("sandbox_executor_credentials_missing")
    try:
        raw_key = base64.b64decode(encoded, validate=True)
        if len(raw_key) != 32:
            raise ValueError
        private_key = Ed25519PrivateKey.from_private_bytes(raw_key)
    except Exception as exc:  # noqa: BLE001 - normalize malformed credentials
        raise SandboxClientConfigurationError("sandbox_executor_credentials_invalid") from exc
    return raw_url.rstrip("/"), client_id, private_key


def signed_executor_headers(
    *,
    private_key: Any,
    client_id: str,
    method: str,
    path: str,
    body: bytes,
    timestamp: int | None = None,
    nonce: str | None = None,
) -> dict[str, str]:
    stamp = int(time.time()) if timestamp is None else int(timestamp)
    request_nonce = uuid4().hex if nonce is None else nonce
    canonical = "\n".join(
        (
            SIGNATURE_VERSION,
            method.upper(),
            path,
            str(stamp),
            request_nonce,
            hashlib.sha256(body).hexdigest(),
        )
    ).encode()
    return {
        "Content-Type": "application/json",
        "X-AIAT-Signature-Version": SIGNATURE_VERSION,
        "X-AIAT-Client-ID": client_id,
        "X-AIAT-Timestamp": str(stamp),
        "X-AIAT-Nonce": request_nonce,
        "X-AIAT-Signature": base64.b64encode(private_key.sign(canonical)).decode(),
    }


def _unavailable(reason: str, *, status_code: int | None = None) -> dict[str, Any]:
    return {
        "available": False,
        "configured": True,
        "backend": "sandbox_executor",
        "reason": reason,
        "certification_status": "SANDBOX_UNAVAILABLE",
        "verification_blocker": "SANDBOX_UNAVAILABLE",
        "sandbox_profile": "sandboxed",
        "sandbox_class": "sandboxed",
        "sandbox_runtime": "runsc",
        "network_mode": "egress-deny-all",
        "http_status": status_code,
    }


async def execute_sandbox_job(payload: dict[str, Any], *, request_timeout: float) -> dict[str, Any]:
    """Submit one signed execution job; every failure returns fail-closed unavailable."""
    try:
        base_url, client_id, private_key = _load_client()
    except SandboxClientConfigurationError as exc:
        return _unavailable(str(exc))
    body = _canonical_json(payload).encode("utf-8")
    headers = signed_executor_headers(
        private_key=private_key,
        client_id=client_id,
        method="POST",
        path=EXECUTE_PATH,
        body=body,
    )
    timeout = max(5.0, min(float(request_timeout) + 15.0, 300.0))
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            response = await client.post(f"{base_url}{EXECUTE_PATH}", content=body, headers=headers)
    except httpx.TimeoutException:
        return _unavailable("sandbox_executor_timeout")
    except httpx.HTTPError:
        return _unavailable("sandbox_executor_unavailable")
    if response.status_code != 200:
        return _unavailable(
            f"sandbox_executor_http_{response.status_code}",
            status_code=response.status_code,
        )
    try:
        result = response.json()
    except ValueError:
        return _unavailable("sandbox_executor_invalid_json", status_code=response.status_code)
    if not isinstance(result, dict):
        return _unavailable("sandbox_executor_invalid_response")
    if str(result.get("job_id") or "") != str(payload.get("job_id") or ""):
        return _unavailable("sandbox_executor_job_mismatch")
    result = dict(result)
    result["configured"] = True
    result["backend"] = "sandbox_executor"
    result["executor_verified"] = bool(result.get("available")) and bool(
        result.get("evidence_sha256")
    )
    return result
