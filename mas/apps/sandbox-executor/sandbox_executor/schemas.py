"""Strict, server-validated job contract for the sandbox executor."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

JOB_SCHEMA_VERSION = "aiat.sandbox-execution.v1"


def _validate_relative_path(value: str, *, suffix: str | None = None, allow_dot: bool = False) -> str:
    if not isinstance(value, str) or not value or "\x00" in value or "\\" in value:
        raise ValueError("path must be a non-empty POSIX relative path")
    if value.startswith("/"):
        raise ValueError("absolute paths are denied")
    if len(value) > 300:
        raise ValueError("path is too long")
    path = PurePosixPath(value)
    if any(part in {"", ".."} for part in path.parts) or path.is_absolute():
        raise ValueError("path traversal is denied")
    if not allow_dot and value == ".":
        raise ValueError("path must name a file")
    if suffix is not None and path.suffix != suffix:
        raise ValueError(f"path must have suffix {suffix}")
    return value


class JobScope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_id: UUID | None = None
    project_id: UUID | None = None
    worker_id: UUID | None = None
    run_id: UUID | None = None

    def model_post_init(self, __context: object) -> None:
        if self.run_id is not None and self.project_id is None:
            raise ValueError("run_id requires project_id scope")


class WorkspaceTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["run", "project"]
    id: UUID


class SandboxJobRequest(BaseModel):
    """A structured job; clients cannot choose images, mounts, runtimes, or limits."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["aiat.sandbox-execution.v1"] = JOB_SCHEMA_VERSION
    job_id: UUID
    kind: Literal["pytest", "command"]
    scope: JobScope
    workspace: WorkspaceTarget | None = None
    test_path: str | None = None
    argv: list[Annotated[str, Field(min_length=1, max_length=512)]] | None = None
    cwd_rel: str = "."
    timeout_seconds: int = Field(default=30, ge=1)
    max_output_bytes: int = Field(default=64_000, ge=1_024)

    @field_validator("test_path")
    @classmethod
    def _validate_test_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_relative_path(value, suffix=".py")

    @field_validator("cwd_rel")
    @classmethod
    def _validate_cwd(cls, value: str) -> str:
        if value == ".":
            return value
        return _validate_relative_path(value, allow_dot=True)

    @field_validator("argv")
    @classmethod
    def _validate_argv(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not 1 <= len(value) <= 32:
            raise ValueError("argv must contain between 1 and 32 elements")
        if any("\x00" in part for part in value):
            raise ValueError("argv must not contain NUL bytes")
        return value

    @model_validator(mode="after")
    def _validate_kind_fields(self) -> "SandboxJobRequest":
        if self.kind == "pytest":
            if not self.test_path:
                raise ValueError("pytest jobs require test_path")
            if self.argv is not None:
                raise ValueError("pytest jobs must not supply argv")
            if self.workspace is not None and (
                self.workspace.kind != "run" or self.workspace.id != self.scope.run_id
            ):
                raise ValueError("pytest jobs only run against the scoped run workspace")
            if (
                self.scope.project_id is None
                or self.scope.worker_id is None
                or self.scope.run_id is None
            ):
                raise ValueError("pytest jobs require project_id, worker_id, and run_id scope")
            self.workspace = WorkspaceTarget(kind="run", id=self.scope.run_id)
        elif self.kind == "command":
            if not self.argv:
                raise ValueError("command jobs require argv")
            if self.test_path is not None:
                raise ValueError("command jobs must not supply test_path")
            if self.workspace is None:
                if self.scope.run_id is not None:
                    self.workspace = WorkspaceTarget(kind="run", id=self.scope.run_id)
                elif self.scope.project_id is not None:
                    self.workspace = WorkspaceTarget(kind="project", id=self.scope.project_id)
                else:
                    raise ValueError("command jobs require an explicit workspace target")
            if self.scope.project_id is None:
                raise ValueError("command jobs require project_id scope")
            if self.workspace.kind == "run":
                if self.scope.run_id is None or self.workspace.id != self.scope.run_id:
                    raise ValueError("run workspace target must match scope.run_id")
            elif self.workspace.id != self.scope.project_id:
                raise ValueError("project workspace target must match scope.project_id")
        return self

    def command_prefix(self) -> tuple[str, ...]:
        return tuple(self.argv or [])

    def workspace_subpath(self) -> str:
        if self.kind == "pytest":
            return str(self.scope.run_id)
        assert self.workspace is not None
        if self.workspace.kind == "run":
            return str(self.workspace.id)
        return f"projects/{self.workspace.id}"
