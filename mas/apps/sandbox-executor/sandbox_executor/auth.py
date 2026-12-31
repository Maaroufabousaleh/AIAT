"""Ed25519 request verification for the internal sandbox-executor API."""

from __future__ import annotations

import base64
import hashlib
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import HTTPException, Request

SIGNATURE_VERSION = "aiat.sandbox.v1"
MAX_SKEW_SECONDS = 300


async def verify_signed_request(
    request: Request,
    public_keys: dict[str, Ed25519PublicKey],
    *,
    now: float | None = None,
) -> str:
    """Verify the service-to-service signature and reject nonce replays."""
    if request.headers.get("X-AIAT-Signature-Version") != SIGNATURE_VERSION:
        raise HTTPException(401, "Sandbox request signature version is required")
    client_id = request.headers.get("X-AIAT-Client-ID", "")
    key = public_keys.get(client_id)
    if key is None:
        raise HTTPException(403, "Unknown signed sandbox client")
    try:
        timestamp = int(request.headers.get("X-AIAT-Timestamp", ""))
        nonce = request.headers["X-AIAT-Nonce"]
        signature = base64.b64decode(request.headers["X-AIAT-Signature"], validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(401, "Malformed signed sandbox request") from exc
    current = time.time() if now is None else now
    if abs(current - timestamp) > MAX_SKEW_SECONDS:
        raise HTTPException(401, "Expired signed sandbox request")
    if not nonce or len(nonce) > 200:
        raise HTTPException(401, "Invalid signed sandbox request nonce")
    body = await request.body()
    canonical = "\n".join(
        (
            SIGNATURE_VERSION,
            request.method.upper(),
            request.url.path,
            str(timestamp),
            nonce,
            hashlib.sha256(body).hexdigest(),
        )
    ).encode()
    try:
        key.verify(signature, canonical)
    except Exception as exc:  # noqa: BLE001 - normalize signature verification failure
        raise HTTPException(403, "Invalid signed sandbox request") from exc

    now_monotonic = time.monotonic()
    nonces: dict[str, float] = getattr(request.app.state, "sandbox_signature_nonces", {})
    for stale, expires_at in list(nonces.items()):
        if expires_at <= now_monotonic:
            nonces.pop(stale, None)
    nonce_key = f"{client_id}:{nonce}"
    if nonce_key in nonces:
        raise HTTPException(409, "Replayed signed sandbox request")
    nonces[nonce_key] = now_monotonic + MAX_SKEW_SECONDS
    request.app.state.sandbox_signature_nonces = nonces
    return client_id


def sign_headers(
    *,
    private_key: Any,
    client_id: str,
    method: str,
    path: str,
    body: bytes,
    timestamp: int | None = None,
    nonce: str | None = None,
) -> dict[str, str]:
    """Small helper used by tests and signed clients to build headers."""
    from uuid import uuid4

    stamp = int(time.time()) if timestamp is None else int(timestamp)
    request_nonce = uuid4().hex if nonce is None else nonce
    payload = "\n".join(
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
        "X-AIAT-Signature-Version": SIGNATURE_VERSION,
        "X-AIAT-Client-ID": client_id,
        "X-AIAT-Timestamp": str(stamp),
        "X-AIAT-Nonce": request_nonce,
        "X-AIAT-Signature": base64.b64encode(private_key.sign(payload)).decode(),
    }
