"""Server-owned configuration for the restricted sandbox executor."""

from __future__ import annotations

import base64
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

_IMMUTABLE_IMAGE_RE = re.compile(
    r"^(?:(?:[a-z0-9][a-z0-9._/-]*@)?sha256:[0-9a-f]{64}|"
    r"[a-z0-9][a-z0-9._/-]*(?::[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64})$"
)
_VOLUME_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")

DEFAULT_ALLOWED_COMMAND_PREFIXES: tuple[tuple[str, ...], ...] = (
    ("pytest",),
    ("python", "-m", "pytest"),
    ("python3", "-m", "pytest"),
    ("python", "-m", "compileall"),
    ("python3", "-m", "compileall"),
    ("ruff", "check"),
    ("semgrep", "scan"),
    ("semgrep", "ci"),
    ("opentofu", "plan"),
    ("tofu", "plan"),
    ("npm", "test"),
    ("npm", "run", "test"),
    ("npx", "playwright", "test"),
    ("sh", "-lc"),
)


class SandboxExecutorConfigError(ValueError):
    """Executor configuration failed closed."""


def _parse_public_keys(raw: str) -> dict[str, Ed25519PublicKey]:
    if not raw.strip():
        raise SandboxExecutorConfigError(
            "SANDBOX_EXECUTOR_PUBLIC_KEYS_JSON must configure at least one signed client"
        )
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SandboxExecutorConfigError(
            "SANDBOX_EXECUTOR_PUBLIC_KEYS_JSON must be valid JSON"
        ) from exc
    if not isinstance(value, dict) or not value:
        raise SandboxExecutorConfigError(
            "SANDBOX_EXECUTOR_PUBLIC_KEYS_JSON must map client ids to Ed25519 public keys"
        )
    keys: dict[str, Ed25519PublicKey] = {}
    for client_id, encoded in value.items():
        if not isinstance(client_id, str) or not client_id.strip():
            raise SandboxExecutorConfigError("sandbox executor client id is invalid")
        if not isinstance(encoded, str) or not encoded.strip():
            raise SandboxExecutorConfigError(
                f"sandbox executor public key is missing for {client_id!r}"
            )
        try:
            raw_key = base64.b64decode(encoded, validate=True)
            if len(raw_key) != 32:
                raise ValueError
            keys[client_id.strip()] = Ed25519PublicKey.from_public_bytes(raw_key)
        except Exception as exc:  # noqa: BLE001 - normalize malformed key input
            raise SandboxExecutorConfigError(
                f"sandbox executor public key is malformed for {client_id!r}"
            ) from exc
    return keys


def _parse_command_prefixes(raw: str) -> tuple[tuple[str, ...], ...]:
    if not raw.strip():
        return DEFAULT_ALLOWED_COMMAND_PREFIXES
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SandboxExecutorConfigError(
            "AIAT_SANDBOX_ALLOWED_COMMAND_PREFIXES_JSON must be valid JSON"
        ) from exc
    if not isinstance(value, list) or not value:
        raise SandboxExecutorConfigError(
            "AIAT_SANDBOX_ALLOWED_COMMAND_PREFIXES_JSON must be a non-empty list"
        )
    prefixes: list[tuple[str, ...]] = []
    for item in value:
        if (
            not isinstance(item, list)
            or not item
            or not all(isinstance(part, str) and part and "\x00" not in part for part in item)
        ):
            raise SandboxExecutorConfigError("sandbox command prefix is invalid")
        prefixes.append(tuple(item))
    return tuple(prefixes)


def _bounded_int(raw: str, *, name: str, minimum: int, maximum: int, default: int) -> int:
    value = raw.strip()
    if not value:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise SandboxExecutorConfigError(f"{name} must be an integer") from exc
    if not minimum <= parsed <= maximum:
        raise SandboxExecutorConfigError(f"{name} must be between {minimum} and {maximum}")
    return parsed


def _bounded_float(raw: str, *, name: str, minimum: float, maximum: float, default: float) -> float:
    value = raw.strip()
    if not value:
        return default
    try:
        parsed = float(value)
    except ValueError as exc:
        raise SandboxExecutorConfigError(f"{name} must be a number") from exc
    if not minimum <= parsed <= maximum:
        raise SandboxExecutorConfigError(f"{name} must be between {minimum:g} and {maximum:g}")
    return parsed


class SandboxExecutorSettings:
    """Immutable settings resolved once at service startup."""

    def __init__(
        self,
        *,
        public_keys: dict[str, Ed25519PublicKey],
        image: str,
        workspace_volume: str,
        evidence_dir: Path,
        profile: str,
        docker_binary: str,
        allowed_command_prefixes: tuple[tuple[str, ...], ...],
        max_timeout_seconds: int,
        max_output_bytes: int,
        max_concurrency: int,
        memory_mb: int,
        cpus: float,
        pids_limit: int,
    ) -> None:
        self.public_keys = public_keys
        self.image = image
        self.workspace_volume = workspace_volume
        self.evidence_dir = evidence_dir
        self.profile = profile
        self.docker_binary = docker_binary
        self.allowed_command_prefixes = allowed_command_prefixes
        self.max_timeout_seconds = max_timeout_seconds
        self.max_output_bytes = max_output_bytes
        self.max_concurrency = max_concurrency
        self.memory_mb = memory_mb
        self.cpus = cpus
        self.pids_limit = pids_limit

    @property
    def runtime(self) -> str:
        return "runsc" if self.profile == "sandboxed" else "kata"

    @classmethod
    def from_environment(cls, env: dict[str, str] | None = None) -> SandboxExecutorSettings:
        source = os.environ if env is None else env
        image = str(source.get("AIAT_SANDBOX_IMAGE", "")).strip()
        if not _IMMUTABLE_IMAGE_RE.fullmatch(image):
            raise SandboxExecutorConfigError(
                "AIAT_SANDBOX_IMAGE must be an immutable image ID or @sha256 digest"
            )
        volume = str(source.get("AIAT_SANDBOX_WORKSPACE_VOLUME", "")).strip()
        if not _VOLUME_NAME_RE.fullmatch(volume):
            raise SandboxExecutorConfigError(
                "AIAT_SANDBOX_WORKSPACE_VOLUME must be an explicit Docker volume name"
            )
        profile = str(source.get("AIAT_SANDBOX_PROFILE", "sandboxed")).strip().lower()
        if profile not in {"sandboxed", "vm_isolated"}:
            raise SandboxExecutorConfigError(
                "AIAT_SANDBOX_PROFILE must be sandboxed or vm_isolated"
            )
        evidence_dir = Path(
            str(source.get("AIAT_SANDBOX_EVIDENCE_DIR", "/var/lib/aiat/sandbox-evidence"))
        )
        docker_binary = str(source.get("AIAT_SANDBOX_DOCKER_BINARY", "docker")).strip() or "docker"
        return cls(
            public_keys=_parse_public_keys(
                str(source.get("SANDBOX_EXECUTOR_PUBLIC_KEYS_JSON", ""))
            ),
            image=image,
            workspace_volume=volume,
            evidence_dir=evidence_dir,
            profile=profile,
            docker_binary=docker_binary,
            allowed_command_prefixes=_parse_command_prefixes(
                str(source.get("AIAT_SANDBOX_ALLOWED_COMMAND_PREFIXES_JSON", ""))
            ),
            max_timeout_seconds=_bounded_int(
                str(source.get("AIAT_SANDBOX_MAX_TIMEOUT_SECONDS", "")),
                name="AIAT_SANDBOX_MAX_TIMEOUT_SECONDS",
                minimum=1,
                maximum=900,
                default=120,
            ),
            max_output_bytes=_bounded_int(
                str(source.get("AIAT_SANDBOX_MAX_OUTPUT_BYTES", "")),
                name="AIAT_SANDBOX_MAX_OUTPUT_BYTES",
                minimum=1_024,
                maximum=2_000_000,
                default=512_000,
            ),
            max_concurrency=_bounded_int(
                str(source.get("AIAT_SANDBOX_MAX_CONCURRENCY", "")),
                name="AIAT_SANDBOX_MAX_CONCURRENCY",
                minimum=1,
                maximum=16,
                default=2,
            ),
            memory_mb=_bounded_int(
                str(source.get("AIAT_SANDBOX_MEMORY_MB", "")),
                name="AIAT_SANDBOX_MEMORY_MB",
                minimum=128,
                maximum=4_096,
                default=512,
            ),
            cpus=_bounded_float(
                str(source.get("AIAT_SANDBOX_CPUS", "")),
                name="AIAT_SANDBOX_CPUS",
                minimum=0.1,
                maximum=8.0,
                default=0.5,
            ),
            pids_limit=_bounded_int(
                str(source.get("AIAT_SANDBOX_PIDS_LIMIT", "")),
                name="AIAT_SANDBOX_PIDS_LIMIT",
                minimum=32,
                maximum=2_048,
                default=256,
            ),
        )


@lru_cache(maxsize=1)
def get_settings() -> SandboxExecutorSettings:
    return SandboxExecutorSettings.from_environment()


def image_is_immutable(value: str) -> bool:
    """Expose the immutable-reference predicate for tests and config checks."""
    return bool(_IMMUTABLE_IMAGE_RE.fullmatch(str(value).strip()))
