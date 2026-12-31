"""Run-bound filesystem tools for governed OpenCode coding workers."""

from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from mas_core.protocols.enums import AgentRole
from mas_tools_sdk.base import BaseTool
from mas_tools_sdk.groups import ToolGroup

from .adapters import _run_sandboxed_process

_ALLOWED_ROLES = [AgentRole.WORKER]


def _run_path(workspace_run_id: str, relative_path: str) -> Path:
    run_id = UUID(str(workspace_run_id))
    if not relative_path or "\x00" in relative_path:
        raise ValueError("relative_path is required")
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("OpenCode workspace path traversal denied")
    root = Path(os.getenv("OPENCODE_WORKSPACE_ROOT", "/opencode-workspace")).resolve()
    run_root = (root / str(run_id)).resolve()
    try:
        run_root.relative_to(root)
    except ValueError as exc:
        raise ValueError("OpenCode run workspace is outside the configured root") from exc
    current = run_root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("OpenCode workspace symlinks are denied")
    resolved = (run_root / relative).resolve(strict=False)
    try:
        resolved.relative_to(run_root)
    except ValueError as exc:
        raise ValueError("OpenCode workspace path traversal denied") from exc
    return resolved


def _run_root(workspace_run_id: str) -> Path:
    run_id = UUID(str(workspace_run_id))
    root = Path(os.getenv("OPENCODE_WORKSPACE_ROOT", "/opencode-workspace")).resolve()
    run_root = (root / str(run_id)).resolve()
    try:
        run_root.relative_to(root)
    except ValueError as exc:
        raise ValueError("OpenCode run workspace is outside the configured root") from exc
    return run_root


class _WorkspaceReadInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_run_id: UUID
    path: str = Field(min_length=1)


class _WorkspaceWriteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_run_id: UUID
    path: str = Field(min_length=1)
    content: str


class _WorkspacePytestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_run_id: UUID
    path: str = Field(default="test_solution.py", min_length=1)


class OpenCodeWorkspaceReadTool(BaseTool):
    name = "opencode.workspace_read"
    group = ToolGroup.KPI_UTILITY
    description = "Read one UTF-8 file inside the current governed OpenCode run workspace."
    allowed_roles = _ALLOWED_ROLES
    input_model = _WorkspaceReadInput
    side_effect = False
    cache_ttl_seconds = 0
    max_concurrency = 10

    async def execute(self, **kwargs: Any) -> Any:
        path = _run_path(str(kwargs.get("workspace_run_id") or ""), str(kwargs.get("path") or ""))
        content = path.read_text(encoding="utf-8")
        return {"path": str(kwargs.get("path")), "content": content, "size_bytes": len(content.encode())}


class OpenCodeWorkspaceWriteTool(BaseTool):
    name = "opencode.workspace_write"
    group = ToolGroup.KPI_UTILITY
    description = "Write one UTF-8 file inside the current governed OpenCode run workspace."
    allowed_roles = _ALLOWED_ROLES
    input_model = _WorkspaceWriteInput
    cache_ttl_seconds = 0
    idempotent = False
    max_concurrency = 5

    async def execute(self, **kwargs: Any) -> Any:
        path = _run_path(str(kwargs.get("workspace_run_id") or ""), str(kwargs.get("path") or ""))
        content = str(kwargs.get("content") or "")
        if len(content.encode("utf-8")) > 256_000:
            raise ValueError("OpenCode workspace write exceeds 256000 bytes")
        path.parent.mkdir(parents=True, exist_ok=True)
        encoded = content.encode("utf-8")
        path.write_bytes(encoded)
        return {
            "path": str(kwargs.get("path")),
            "bytes_written": len(encoded),
            "sha256": hashlib.sha256(encoded).hexdigest(),
        }


class OpenCodeWorkspacePytestTool(BaseTool):
    name = "opencode.workspace_pytest"
    group = ToolGroup.KPI_UTILITY
    description = "Run bounded pytest against one test file inside the current governed OpenCode run workspace."
    allowed_roles = _ALLOWED_ROLES
    input_model = _WorkspacePytestInput
    cache_ttl_seconds = 0
    idempotent = False
    max_concurrency = 2

    async def execute(self, **kwargs: Any) -> Any:
        test_path = _run_path(
            str(kwargs.get("workspace_run_id") or ""),
            str(kwargs.get("path") or "test_solution.py"),
        )
        run_id = str(kwargs.get("workspace_run_id") or "")
        run_root = _run_root(run_id)
        if not test_path.is_file() or test_path.suffix != ".py":
            raise ValueError("OpenCode pytest target must be an existing Python file")
        relative_test_path = test_path.relative_to(run_root).as_posix()

        completed = await _run_sandboxed_process(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", relative_test_path],
            cwd=run_root,
            workspace_root=run_root,
            workspace_read_only=True,
            timeout=30,
            max_output_bytes=64_000,
            scope_context=kwargs.get("_aiat_context"),
            job_kind="pytest",
            workspace_kind="run",
            workspace_id=run_id,
            test_path=relative_test_path,
        )
        evidence_fields = {
            "job_id": completed.get("job_id"),
            "evidence_sha256": completed.get("evidence_sha256"),
            "executor_verified": bool(completed.get("executor_verified")),
            "sandbox_runtime": completed.get("sandbox_runtime"),
        }
        if not completed.get("available"):
            return {
                "path": relative_test_path,
                "exit_code": None,
                "certification_status": "SANDBOX_UNAVAILABLE",
                "verification_blocker": "SANDBOX_UNAVAILABLE",
                "passed": 0,
                "failed": 0,
                "skipped": 0,
                "errors": 0,
                "collected": 0,
                "sandbox_profile": "sandboxed",
                "reason": str(completed.get("reason") or completed.get("error") or "sandbox unavailable"),
                **evidence_fields,
            }
        output = "\n".join(
            value
            for value in (completed.get("stdout"), completed.get("stderr"))
            if isinstance(value, str)
        )
        provided_counts = completed.get("tests")
        if isinstance(provided_counts, dict):
            counts = {
                name: int(provided_counts.get(name) or 0)
                for name in ("passed", "failed", "skipped", "errors", "xfailed", "xpassed")
            }
        else:
            counts = {
                name: int(match.group(1)) if (match := re.search(rf"\b(\d+)\s+{name}\b", output)) else 0
                for name in ("passed", "failed", "skipped", "xfailed", "xpassed")
            }
            counts["errors"] = max(
                [int(match.group(1)) for match in re.finditer(r"\b(\d+)\s+errors?\b", output)]
                or [0]
            )
        collected = sum(
            counts[name]
            for name in ("passed", "failed", "skipped", "errors", "xfailed", "xpassed")
        )
        exit_code = completed.get("returncode")
        timed_out = bool(completed.get("timed_out"))
        if collected == 0 or exit_code == 5:
            certification_status = "NO_TESTS_COLLECTED"
            verification_blocker: str | None = "NO_TESTS_COLLECTED"
        elif (
            not timed_out
            and exit_code == 0
            and counts["passed"] > 0
            and counts["failed"] == 0
            and counts["errors"] == 0
        ):
            certification_status = "PASSED"
            verification_blocker = None
        else:
            certification_status = "FAILED"
            verification_blocker = "TESTS_FAILED"
        return {
            "path": relative_test_path,
            "exit_code": exit_code,
            "certification_status": certification_status,
            "verification_blocker": verification_blocker,
            **counts,
            "collected": collected,
            "sandbox_profile": str(completed.get("sandbox_profile") or "sandboxed"),
            "network_mode": str(completed.get("network_mode") or "egress-deny-all"),
            **evidence_fields,
        }
