"""Durable bounded implementation → independent QA → correction cycles.

The orchestrator owns cycle state, worker selection, workspace seeding, budget
ceilings, QA report validation, and escalation.  Coding and tester workers
never approve their own deliverables: a cycle is ACCEPTED only when an
independent tester run succeeds against the exact implementation artifact
revision and returns a valid PASS review.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import shutil
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

logger = logging.getLogger("aiat.delivery_cycles")

IMPLEMENTATION_WORKER_NAME = "coding_worker"
QA_REVIEW_WORKER_NAME = "tester"
TERMINAL_RUN_STATES = frozenset({"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"})
ACTIVE_CYCLE_STATUSES = frozenset({"PENDING", "IMPLEMENTING", "REVIEWING"})
MAX_SNAPSHOT_FILES = 1_000
MAX_SNAPSHOT_FILE_BYTES = 10 * 1024 * 1024
MAX_SNAPSHOT_TOTAL_BYTES = 100 * 1024 * 1024
QA_REVIEW_SCHEMA_VERSION = "aiat.qa-review.v1"
WORKSPACE_UID = 10001
WORKSPACE_GID = 10001

DispatchCallback = Callable[..., Awaitable[dict[str, Any]]]


class DeliveryCycleError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 409,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class WorkspaceSeedError(DeliveryCycleError):
    """The reviewed workspace could not be snapshotted or seeded safely."""


_cycle_locks: dict[str, asyncio.Lock] = {}


def _lock_for_cycle(cycle_id: UUID) -> asyncio.Lock:
    key = str(cycle_id)
    lock = _cycle_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _cycle_locks[key] = lock
    return lock


def shared_workspace_root() -> Path:
    return Path(os.getenv("AIAT_SHARED_WORKSPACE_PATH", "/workspace")).resolve()


def _utcnow() -> datetime:
    return datetime.now(tz=UTC)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def manifest_sha256(manifest: list[dict[str, Any]]) -> str:
    normalized = sorted(
        (
            {
                "path": str(item.get("path") or ""),
                "sha256": str(item.get("sha256") or "").lower(),
                "size_bytes": item.get("size_bytes"),
            }
            for item in manifest
        ),
        key=lambda item: item["path"],
    )
    return hashlib.sha256(_canonical_json(normalized).encode("utf-8")).hexdigest()


def _normalize_manifest_entries(entries: Any) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise WorkspaceSeedError(
                "WORKSPACE_MANIFEST_INVALID", "artifact manifest entry is invalid"
            )
        path = str(entry.get("path") or "").strip()
        sha = str(entry.get("sha256") or "").strip().lower()
        if not path or path.startswith("/") or ".." in path.split("/") or not sha:
            raise WorkspaceSeedError(
                "WORKSPACE_MANIFEST_INVALID", "artifact manifest path or digest is invalid"
            )
        normalized.append(
            {
                "path": path,
                "sha256": sha,
                "size_bytes": entry.get("size_bytes"),
            }
        )
    return sorted(normalized, key=lambda item: item["path"])


def _workspace_tree_snapshot(run_root: Path) -> list[dict[str, Any]]:
    """Snapshot regular files under one run workspace, rejecting symlinks."""
    if not run_root.is_dir() or run_root.is_symlink():
        raise WorkspaceSeedError(
            "WORKSPACE_UNAVAILABLE", "run workspace is missing or is a symlink"
        )
    manifest: list[dict[str, Any]] = []
    total_bytes = 0
    for directory, _child_dirs, files in os.walk(run_root, followlinks=False):
        current = Path(directory)
        if current.is_symlink():
            raise WorkspaceSeedError(
                "WORKSPACE_SYMLINK_DENIED", "run workspace contains a symlink directory"
            )
        for child in list(_child_dirs):
            if (current / child).is_symlink():
                raise WorkspaceSeedError(
                    "WORKSPACE_SYMLINK_DENIED", "run workspace contains a symlink directory"
                )
        for name in sorted(files):
            candidate = current / name
            if candidate.is_symlink():
                raise WorkspaceSeedError(
                    "WORKSPACE_SYMLINK_DENIED", "run workspace contains a symlink file"
                )
            try:
                resolved = candidate.resolve(strict=True)
                resolved.relative_to(run_root)
            except (OSError, ValueError) as exc:
                raise WorkspaceSeedError(
                    "WORKSPACE_PATH_INVALID", "run workspace file escaped its root"
                ) from exc
            if not resolved.is_file():
                continue
            size_bytes = resolved.stat().st_size
            if size_bytes > MAX_SNAPSHOT_FILE_BYTES:
                raise WorkspaceSeedError(
                    "WORKSPACE_FILE_TOO_LARGE", "run workspace file exceeds the size limit"
                )
            total_bytes += size_bytes
            if total_bytes > MAX_SNAPSHOT_TOTAL_BYTES:
                raise WorkspaceSeedError(
                    "WORKSPACE_TOO_LARGE", "run workspace exceeds the total size limit"
                )
            relative = resolved.relative_to(run_root).as_posix()
            content = resolved.read_bytes()
            manifest.append(
                {
                    "path": relative,
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "size_bytes": size_bytes,
                }
            )
            if len(manifest) > MAX_SNAPSHOT_FILES:
                raise WorkspaceSeedError(
                    "WORKSPACE_TOO_MANY_FILES", "run workspace exceeds the file count limit"
                )
    return sorted(manifest, key=lambda item: item["path"])


def _set_workspace_ownership(path: Path) -> None:
    if os.geteuid() != 0:
        return
    with suppress(OSError):
        os.chown(path, WORKSPACE_UID, WORKSPACE_GID)


def _read_workspace_text(run_root: Path, relative_path: str, *, max_bytes: int = 1_048_576) -> str:
    if (
        not relative_path
        or relative_path.startswith("/")
        or "\\" in relative_path
        or "\x00" in relative_path
        or any(part in {"", ".", ".."} for part in relative_path.split("/"))
    ):
        raise WorkspaceSeedError(
            "WORKSPACE_PATH_INVALID", "workspace file path is invalid"
        )
    current = run_root
    for part in relative_path.split("/"):
        current = current / part
        if current.is_symlink():
            raise WorkspaceSeedError(
                "WORKSPACE_SYMLINK_DENIED", "workspace file path crosses a symlink"
            )
    try:
        resolved = current.resolve(strict=True)
        resolved.relative_to(run_root.resolve())
    except (OSError, ValueError) as exc:
        raise WorkspaceSeedError(
            "WORKSPACE_PATH_INVALID", "workspace file is missing or escaped its root"
        ) from exc
    if not resolved.is_file():
        raise WorkspaceSeedError("WORKSPACE_PATH_INVALID", "workspace file is not regular")
    if resolved.stat().st_size > max_bytes:
        raise WorkspaceSeedError("WORKSPACE_FILE_TOO_LARGE", "workspace file exceeds read limit")
    try:
        return resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise WorkspaceSeedError(
            "WORKSPACE_FILE_UNREADABLE", "workspace file could not be decoded"
        ) from exc


async def resolve_delivery_worker(
    storage: Any,
    *,
    project: dict[str, Any],
    role: str,
) -> dict[str, Any]:
    """Resolve the canonical server-owned worker for a delivery role."""
    expected_name = (
        IMPLEMENTATION_WORKER_NAME if role == "implementation" else QA_REVIEW_WORKER_NAME
    )
    list_workers = getattr(storage, "list_workers", None)
    if not callable(list_workers):
        raise DeliveryCycleError(
            "WORKER_REGISTRY_UNAVAILABLE",
            "worker registry storage is unavailable",
        )
    workers = await list_workers()
    candidates = [
        worker
        for worker in workers
        if str(worker.get("name") or "").strip() == expected_name
        and str(worker.get("status") or "").upper() == "ACTIVE"
    ]
    if not candidates:
        code = (
            "QA_REVIEW_WORKER_UNAVAILABLE"
            if role == "qa_review"
            else "IMPLEMENTATION_WORKER_UNAVAILABLE"
        )
        raise DeliveryCycleError(
            code,
            f"required delivery worker {expected_name!r} is not ACTIVE",
        )
    worker = sorted(candidates, key=lambda item: str(item.get("id") or ""))[0]
    company_id = project.get("company_id")
    if company_id:
        list_assignments = getattr(storage, "list_company_worker_assignments", None)
        if callable(list_assignments):
            assignments = await list_assignments(UUID(str(company_id)))
            assignment = next(
                (
                    item
                    for item in assignments
                    if str(item.get("worker_id") or "") == str(worker.get("id") or "")
                ),
                None,
            )
            if assignment is None or str(assignment.get("status") or "").upper() != "ACTIVE":
                raise DeliveryCycleError(
                    "COMPANY_ASSIGNMENT_REQUIRED",
                    f"worker {expected_name!r} has no active company assignment",
                )
            if bool(assignment.get("approval_required")):
                raise DeliveryCycleError(
                    "COMPANY_ASSIGNMENT_APPROVAL_REQUIRED",
                    f"worker {expected_name!r} assignment requires approval",
                )
    return worker


async def validate_delivery_cycle_workers(
    storage: Any,
    *,
    project: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    implementation = await resolve_delivery_worker(
        storage, project=project, role="implementation"
    )
    review = await resolve_delivery_worker(storage, project=project, role="qa_review")
    return implementation, review


async def seed_workspace_from_run(
    storage: Any,
    *,
    workspace_root: Path,
    project_id: UUID,
    source_run_id: UUID,
    new_run_id: UUID,
) -> list[dict[str, Any]]:
    """Copy a terminal successful run workspace into a new isolated run root."""
    if source_run_id == new_run_id:
        raise WorkspaceSeedError(
            "WORKSPACE_SEED_SELF_REFERENCE", "a run cannot seed its own workspace"
        )
    get_run = getattr(storage, "get_worker_run", None)
    if not callable(get_run):
        raise WorkspaceSeedError(
            "WORKSPACE_SEED_SOURCE_UNAVAILABLE", "worker run storage is unavailable"
        )
    source_run = await get_run(source_run_id)
    if source_run is None:
        raise WorkspaceSeedError("WORKSPACE_SEED_SOURCE_NOT_FOUND", "source run does not exist")
    if str(source_run.get("project_id") or "") != str(project_id):
        raise WorkspaceSeedError(
            "WORKSPACE_SEED_PROJECT_MISMATCH", "source run belongs to a different project"
        )
    if str(source_run.get("state") or "").upper() != "SUCCEEDED":
        raise WorkspaceSeedError(
            "WORKSPACE_SEED_SOURCE_NOT_SUCCEEDED",
            "only a technically verified successful run can seed a review or correction workspace",
        )
    root = workspace_root.resolve()
    source_root = (root / str(source_run_id)).resolve()
    try:
        source_root.relative_to(root)
    except ValueError as exc:
        raise WorkspaceSeedError(
            "WORKSPACE_SEED_SOURCE_INVALID", "source run workspace is outside the shared root"
        ) from exc
    if source_root.is_symlink():
        raise WorkspaceSeedError("WORKSPACE_SYMLINK_DENIED", "source run workspace is a symlink")
    manifest = _workspace_tree_snapshot(source_root)
    if not manifest:
        raise WorkspaceSeedError(
            "WORKSPACE_SEED_EMPTY", "source run workspace contains no artifacts"
        )
    target_root = root / str(new_run_id)
    if target_root.exists() or target_root.is_symlink():
        raise WorkspaceSeedError(
            "WORKSPACE_SEED_TARGET_EXISTS", "target run workspace already exists"
        )
    target_root.mkdir(parents=True, mode=0o755)
    _set_workspace_ownership(target_root)
    try:
        for directory, _child_dirs, files in os.walk(source_root, followlinks=False):
            current = Path(directory)
            relative_dir = current.relative_to(source_root)
            target_dir = target_root / relative_dir
            target_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
            _set_workspace_ownership(target_dir)
            for name in sorted(files):
                source_file = current / name
                if source_file.is_symlink():
                    raise WorkspaceSeedError(
                        "WORKSPACE_SYMLINK_DENIED", "source workspace contains a symlink"
                    )
                target_file = target_dir / name
                shutil.copyfile(source_file, target_file)
                os.chmod(target_file, 0o644)
                _set_workspace_ownership(target_file)
    except Exception:
        shutil.rmtree(target_root, ignore_errors=True)
        raise
    return manifest


def snapshot_run_workspace(workspace_root: Path, run_id: UUID) -> list[dict[str, Any]]:
    root = workspace_root.resolve()
    run_root = (root / str(run_id)).resolve()
    try:
        run_root.relative_to(root)
    except ValueError as exc:
        raise WorkspaceSeedError(
            "WORKSPACE_PATH_INVALID", "run workspace is outside the shared root"
        ) from exc
    if run_root.is_symlink():
        raise WorkspaceSeedError("WORKSPACE_SYMLINK_DENIED", "run workspace is a symlink")
    return _workspace_tree_snapshot(run_root)


def artifact_manifest_from_run_result(run: dict[str, Any]) -> list[dict[str, Any]]:
    result = run.get("result_json")
    if not isinstance(result, dict):
        result = {}
    artifacts = result.get("artifacts")
    if not isinstance(artifacts, list):
        return []
    entries: list[dict[str, Any]] = []
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            continue
        path = str(artifact.get("uri") or artifact.get("name") or "").strip()
        sha = str(artifact.get("sha256") or "").strip().lower()
        if not path or not sha:
            continue
        entries.append(
            {
                "path": path,
                "sha256": sha,
                "size_bytes": artifact.get("size_bytes"),
            }
        )
    return _normalize_manifest_entries(entries)


def _implementation_prompt(
    cycle: dict[str, Any],
    *,
    previous_manifest: list[dict[str, Any]] | None = None,
    findings: list[dict[str, Any]] | None = None,
) -> str:
    objective = str(cycle.get("objective") or "").strip()
    requirements = [str(item) for item in cycle.get("requirements") or []]
    deliverable_name = str(cycle.get("deliverable_name") or "software deliverable")
    lines = [
        f"You are the implementation engineer for {deliverable_name}.",
        "Build a complete, executable, multi-file software deliverable in the current run workspace.",
        "Use the granted AIAT workspace tools only: write every source/test/documentation file with the exact tool names shown in the tool catalog (for example file_write or opencode.workspace_write).",
        "Use file_write with JSON arguments {\"path\": \"relative/path\", \"content\": \"file text\"} or opencode.workspace_write with {\"path\": \"relative/path\", \"content\": \"file text\"}; AIAT injects workspace_run_id. Never pass shell commands, paths outside the workspace, or unrelated keys.",
        "Run the automated tests with the granted opencode.workspace_pytest tool using JSON arguments {\"path\": \"tests/test_file.py\"} before finishing.",
        "A run without non-empty artifacts, backed by write-tool evidence, and a passing pytest execution over meaningful collected tests is rejected by AIAT.",
        "Do not place file contents only in chat output; every deliverable must be written to files. Complete all required files before finishing; do not stop after planning or writing only part of the deliverable.",
        "Do not create scratch files (such as test.txt, simple.py, or test.html); only create the requested source, test, data, and documentation files.",
        f"Objective:\n{objective}",
    ]
    if requirements:
        lines.append("Requirements:")
        lines.extend(f"- {requirement}" for requirement in requirements)
    if previous_manifest:
        lines.append("Existing verified revision files in this workspace:")
        for item in previous_manifest[:100]:
            lines.append(f"- {item['path']} sha256={item['sha256']}")
        lines.append(
            "You are correcting the existing revision in this seeded workspace. Preserve all "
            "existing files unless a QA finding requires a change; do not delete required files."
        )
    if findings:
        lines.append("Independent QA findings that must be corrected:")
        lines.append(json.dumps(findings[:50], indent=2, sort_keys=True))
        lines.append(
            "Fix every blocking finding, add or update tests covering the regression, rerun "
            "opencode.workspace_pytest, and finish only after the corrected tests pass."
        )
    lines.append(
        "Required completion: complete source, persistent data/storage setup, validation, "
        "automated tests, and concise run/install instructions where applicable."
    )
    return "\n".join(lines)


def _qa_prompt(
    cycle: dict[str, Any],
    *,
    implementation_run_id: UUID,
    manifest: list[dict[str, Any]],
    cycle_number: int,
) -> str:
    objective = str(cycle.get("objective") or "").strip()
    requirements = [str(item) for item in cycle.get("requirements") or []]
    schema = {
        "schema_version": QA_REVIEW_SCHEMA_VERSION,
        "verdict": "PASS or FAIL",
        "reviewed_run_id": str(implementation_run_id),
        "artifact_manifest": [
            {"path": item["path"], "sha256": item["sha256"]} for item in manifest
        ],
        "requirements": [
            {"id": "R1", "status": "passed|failed|unverified", "evidence": "..."}
        ],
        "tests": {"executed": True, "passed": 0, "failed": 0, "collected": 0},
        "findings": [
            {
                "id": "F1",
                "severity": "high|medium|low",
                "summary": "defect summary",
                "expected": "expected behavior",
                "observed": "observed behavior",
                "remediation": "specific correction required",
            }
        ],
    }
    lines = [
        f"You are the independent QA reviewer for cycle {cycle_number} of this deliverable.",
        "Review the seeded implementation revision in the current run workspace. Do NOT modify or delete any existing implementation file; you may add new independent test files (for example tests/test_qa_*.py).",
        "Use the granted AIAT tools only. Inspect files, write additional tests if useful, and execute tests with opencode.workspace_pytest.",
        f"Reviewed implementation run id: {implementation_run_id}",
        f"Reviewed artifact revision manifest sha256: {manifest_sha256(manifest)}",
        "Exact reviewed file manifest (path + sha256):",
        json.dumps(manifest[:100], indent=2, sort_keys=True),
        f"Objective:\n{objective}",
    ]
    if requirements:
        lines.append("Requirements to verify:")
        lines.extend(f"- {requirement}" for requirement in requirements)
    lines.extend(
        [
            "Write a structured qa_review.json file at the workspace root using the granted write tool. It must be valid UTF-8 JSON matching this exact schema:",
            json.dumps(schema, indent=2, sort_keys=True),
            "Set reviewed_run_id to the exact implementation run id above and artifact_manifest to the exact reviewed file manifest paths and sha256 values above.",
            "Verdict rules: PASS only when every requirement is verified and the executed tests pass with meaningful collected tests; if any defect or missing requirement exists, set verdict FAIL and include at least one actionable finding with remediation.",
            "Do not mark PASS when tests are missing, zero tests were collected, or verified tests fail.",
            "Use file_write with JSON arguments {\"path\": \"relative/path\", \"content\": \"file text\"} or opencode.workspace_write with {\"path\": \"relative/path\", \"content\": \"file text\"}; AIAT injects workspace_run_id. Never pass shell commands or unrelated keys.",
            "Finish after writing qa_review.json and reporting the verdict; AIAT will independently validate your report and test evidence.",
        ]
    )
    return "\n".join(lines)


def _review_report_from_workspace(
    workspace_root: Path,
    review_run_id: UUID,
    *,
    implementation_run_id: UUID,
    expected_manifest: list[dict[str, Any]],
) -> dict[str, Any]:
    review_root = workspace_root.resolve() / str(review_run_id)
    try:
        raw = _read_workspace_text(review_root, "qa_review.json")
    except WorkspaceSeedError as exc:
        raise DeliveryCycleError(
            "QA_REPORT_MISSING",
            "QA review did not produce a readable qa_review.json artifact",
            details={"cause": exc.code},
        ) from exc
    try:
        report = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DeliveryCycleError(
            "QA_REPORT_INVALID", "qa_review.json is not valid JSON"
        ) from exc
    if not isinstance(report, dict):
        raise DeliveryCycleError("QA_REPORT_INVALID", "qa_review.json must be a JSON object")
    if report.get("schema_version") != QA_REVIEW_SCHEMA_VERSION:
        raise DeliveryCycleError(
            "QA_REPORT_INVALID", "qa_review.json schema_version is invalid"
        )
    verdict = str(report.get("verdict") or "").strip().upper()
    if verdict not in {"PASS", "FAIL"}:
        raise DeliveryCycleError("QA_REPORT_INVALID", "qa_review.json verdict must be PASS or FAIL")
    if str(report.get("reviewed_run_id") or "").strip() != str(implementation_run_id):
        raise DeliveryCycleError(
            "QA_REVIEW_REVISION_MISMATCH",
            "qa_review.json reviewed_run_id does not match the implementation revision",
        )
    raw_manifest = report.get("artifact_manifest")
    reported: dict[str, str] = {}
    if isinstance(raw_manifest, dict):
        for path, sha in raw_manifest.items():
            if isinstance(path, str) and isinstance(sha, str):
                reported[path] = sha.lower()
    elif isinstance(raw_manifest, list):
        for entry in raw_manifest:
            if (
                isinstance(entry, dict)
                and isinstance(entry.get("path"), str)
                and isinstance(entry.get("sha256"), str)
            ):
                reported[entry["path"]] = entry["sha256"].lower()
            else:
                raise DeliveryCycleError(
                    "QA_REPORT_INVALID", "qa_review.json artifact_manifest entry is invalid"
                )
    else:
        raise DeliveryCycleError(
            "QA_REPORT_INVALID", "qa_review.json artifact_manifest must be a list or object"
        )
    expected = {item["path"]: item["sha256"] for item in expected_manifest}
    if reported != expected:
        raise DeliveryCycleError(
            "QA_REVIEW_REVISION_MISMATCH",
            "qa_review.json artifact_manifest does not match the verified implementation revision",
        )
    findings_value = report.get("findings", [])
    if not isinstance(findings_value, list):
        raise DeliveryCycleError("QA_REPORT_INVALID", "qa_review.json findings must be a list")
    findings: list[dict[str, Any]] = []
    for item in findings_value[:100]:
        if not isinstance(item, dict):
            raise DeliveryCycleError(
                "QA_REPORT_INVALID", "qa_review.json finding must be an object"
            )
        summary = str(item.get("summary") or "").strip()
        if not summary:
            raise DeliveryCycleError(
                "QA_REPORT_INVALID", "qa_review.json finding requires a summary"
            )
        findings.append(
            {
                "id": str(item.get("id") or f"finding-{len(findings) + 1}"),
                "severity": str(item.get("severity") or "medium").lower(),
                "summary": summary,
                "expected": item.get("expected"),
                "observed": item.get("observed"),
                "remediation": item.get("remediation"),
            }
        )
    if verdict == "FAIL" and not findings:
        raise DeliveryCycleError(
            "QA_REPORT_INVALID", "QA verdict FAIL requires at least one actionable finding"
        )
    return {
        "schema_version": QA_REVIEW_SCHEMA_VERSION,
        "verdict": verdict,
        "reviewed_run_id": str(implementation_run_id),
        "artifact_manifest": expected_manifest,
        "requirements": report.get("requirements") if isinstance(report.get("requirements"), list) else [],
        "tests": report.get("tests") if isinstance(report.get("tests"), dict) else {},
        "findings": findings,
    }


def _run_state(run: dict[str, Any]) -> str:
    return str(run.get("state") or "").upper()


def _run_result(run: dict[str, Any]) -> dict[str, Any]:
    result = run.get("result_json")
    return result if isinstance(result, dict) else {}


def _run_error(run: dict[str, Any]) -> dict[str, Any]:
    error = run.get("error_json")
    return error if isinstance(error, dict) else {}


def _run_cost(run: dict[str, Any]) -> float:
    result = _run_result(run)
    usage = result.get("usage")
    if not isinstance(usage, dict):
        return 0.0
    try:
        return max(0.0, float(usage.get("cost_usd") or 0.0))
    except (TypeError, ValueError):
        return 0.0


def _accumulate_run_cost(
    cycle: dict[str, Any],
    run: dict[str, Any],
) -> tuple[float, list[dict[str, Any]]]:
    history = [dict(item) for item in (cycle.get("correction_history") or []) if isinstance(item, dict)]
    run_id = str(run.get("id") or "")
    if run_id and any(
        item.get("event") == "run_usage" and item.get("run_id") == run_id for item in history
    ):
        return float(cycle.get("cost_usd") or 0.0), history
    cost = _run_cost(run)
    if run_id:
        history.append(
            {
                "event": "run_usage",
                "run_id": run_id,
                "state": _run_state(run),
                "cost_usd": cost,
                "recorded_at": _utcnow().isoformat(),
            }
        )
    total = float(cycle.get("cost_usd") or 0.0) + cost
    return total, history


def _append_history(history: list[dict[str, Any]], event: dict[str, Any]) -> list[dict[str, Any]]:
    return [*history, {**event, "recorded_at": _utcnow().isoformat()}]


def _remaining_budget(cycle: dict[str, Any], total_cost: float | None = None) -> float | None:
    maximum = cycle.get("max_cost_usd")
    if maximum is None:
        return None
    current = float(cycle.get("cost_usd") or 0.0) if total_cost is None else total_cost
    return float(maximum) - current


def _error_findings(run: dict[str, Any]) -> list[dict[str, Any]]:
    error = _run_error(run)
    findings: list[dict[str, Any]] = []
    details = error.get("details") if isinstance(error.get("details"), dict) else {}
    blockers = details.get("blockers")
    if isinstance(blockers, list):
        for blocker in blockers:
            if not isinstance(blocker, dict):
                continue
            findings.append(
                {
                    "id": str(blocker.get("code") or "blocker"),
                    "severity": "blocking",
                    "summary": str(blocker.get("message") or blocker.get("code") or "verification blocker"),
                    "code": blocker.get("code"),
                    "details": blocker.get("details") or {},
                }
            )
    if not findings:
        findings.append(
            {
                "id": str(error.get("code") or "run_failed"),
                "severity": "blocking",
                "summary": str(error.get("message") or "worker run failed before delivery"),
                "code": error.get("code"),
            }
        )
    return findings


def _verification_status(run: dict[str, Any]) -> str:
    result = _run_result(run)
    criteria = result.get("completion_criteria")
    if not isinstance(criteria, dict):
        return ""
    verification = criteria.get("software_verification")
    if not isinstance(verification, dict):
        return ""
    return str(verification.get("status") or "").upper()


async def _escalate_cycle(
    storage: Any,
    cycle: dict[str, Any],
    *,
    reason: str,
    update_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    status = str(cycle.get("status") or "PENDING").upper()
    fields = {
        "status": "ESCALATED",
        "escalation_reason": reason,
        "completed_at": _utcnow(),
        **(update_fields or {}),
    }
    updated = await storage.update_delivery_cycle(
        UUID(str(cycle["id"])),
        expected_status=status,
        **fields,
    )
    return updated or await storage.get_delivery_cycle(UUID(str(cycle["id"]))) or cycle


async def tick_delivery_cycle(
    storage: Any,
    cycle_id: UUID,
    *,
    dispatch_worker_run: DispatchCallback,
    workspace_root: Path | None = None,
) -> dict[str, Any] | None:
    """Advance one durable delivery cycle; safe to call repeatedly/idempotently."""
    lock = _lock_for_cycle(cycle_id)
    async with lock:
        cycle = await storage.get_delivery_cycle(cycle_id)
        if cycle is None:
            return None
        status = str(cycle.get("status") or "PENDING").upper()
        if status not in ACTIVE_CYCLE_STATUSES:
            return cycle
        root = (workspace_root or shared_workspace_root()).resolve()
        try:
            project_id = UUID(str(cycle["project_id"]))
            project = await storage.get_project(project_id) if hasattr(storage, "get_project") else None
            if not isinstance(project, dict):
                return await _escalate_cycle(storage, cycle, reason="project_not_found")
        except Exception:
            logger.exception("delivery_cycle_project_lookup_failed", extra={"cycle_id": str(cycle_id)})
            return await _escalate_cycle(storage, cycle, reason="project_lookup_failed")

        if status == "PENDING":
            try:
                implementation_worker, review_worker = await validate_delivery_cycle_workers(
                    storage, project=project
                )
            except DeliveryCycleError as exc:
                return await _escalate_cycle(storage, cycle, reason=f"{exc.code}: {exc.message}")
            try:
                prompt = _implementation_prompt(cycle)
                seed_from_run_id = cycle.get("seed_from_run_id")
                pending_extensions: dict[str, Any] = {
                    "source": "delivery_cycle",
                    "delivery_cycle": {
                        "cycle_id": str(cycle_id),
                        "role": "implementation",
                        "cycle_number": 1,
                        "seeded_from_run_id": (
                            str(seed_from_run_id) if seed_from_run_id else None
                        ),
                    },
                }
                if seed_from_run_id:
                    pending_extensions["workspace_seed_from_run_id"] = str(seed_from_run_id)
                dispatched = await dispatch_worker_run(
                    worker_id=UUID(str(implementation_worker["id"])),
                    idempotency_key=f"delivery:{cycle_id}:implementation:1",
                    task_type="qa.code_implement",
                    task_input={
                        "prompt": prompt,
                        "delivery_cycle_id": str(cycle_id),
                        "role": "implementation",
                        "cycle_number": 1,
                        "objective": cycle.get("objective"),
                    },
                    project_id=project_id,
                    budget_usd=_remaining_budget(cycle),
                    runtime_extensions=pending_extensions,
                )
            except Exception as exc:
                return await _escalate_cycle(
                    storage, cycle, reason=f"implementation_dispatch_failed: {type(exc).__name__}"
                )
            run_id = str(dispatched.get("run_id") or "").strip()
            if not run_id:
                return await _escalate_cycle(storage, cycle, reason="implementation_dispatch_missing_run_id")
            history = _append_history(
                list(cycle.get("correction_history") or []),
                {
                    "event": "implementation_dispatched",
                    "cycle_number": 1,
                    "run_id": run_id,
                    "worker_id": str(implementation_worker["id"]),
                },
            )
            updated = await storage.update_delivery_cycle(
                cycle_id,
                expected_status="PENDING",
                status="IMPLEMENTING",
                cycle_number=1,
                implementation_worker_id=UUID(str(implementation_worker["id"])),
                review_worker_id=UUID(str(review_worker["id"])),
                current_implementation_run_id=UUID(run_id),
                current_review_run_id=None,
                started_at=_utcnow(),
                correction_history=history,
            )
            return updated or await storage.get_delivery_cycle(cycle_id)

        if status == "IMPLEMENTING":
            run_id_raw = cycle.get("current_implementation_run_id")
            if not run_id_raw:
                return await _escalate_cycle(storage, cycle, reason="implementation_run_missing")
            try:
                run = await storage.get_worker_run(UUID(str(run_id_raw)))
            except Exception:
                logger.exception("delivery_cycle_implementation_run_read_failed", extra={"cycle_id": str(cycle_id)})
                return cycle
            if not isinstance(run, dict):
                return await _escalate_cycle(storage, cycle, reason="implementation_run_not_found")
            state = _run_state(run)
            if state not in TERMINAL_RUN_STATES:
                return cycle
            total_cost, history = _accumulate_run_cost(cycle, run)
            error = _run_error(run)
            failed = state != "SUCCEEDED"
            verification_status = _verification_status(run)
            if not failed and verification_status != "PASSED":
                failed = True
                error = {
                    "code": "VERIFICATION_NOT_PASSED",
                    "message": "implementation run lacks a passed software verification gate",
                }
            if failed:
                findings = _error_findings(run)
                history = _append_history(
                    history,
                    {
                        "event": "implementation_failed",
                        "run_id": str(run_id_raw),
                        "state": state,
                        "error_code": error.get("code"),
                    },
                )
                blocker_codes = {str(item.get("code") or "") for item in findings}
                if "SANDBOX_UNAVAILABLE" in blocker_codes:
                    return await _escalate_cycle(
                        storage,
                        cycle,
                        reason="sandbox_unavailable: required isolated verification was unavailable",
                        update_fields={
                            "cost_usd": total_cost,
                            "correction_history": history,
                            "findings": findings,
                            "completed_at": _utcnow(),
                        },
                    )
                attempt = int(cycle.get("cycle_number") or 1)
                remaining = _remaining_budget(cycle, total_cost)
                if attempt >= int(cycle.get("max_cycles") or 1) or (
                    remaining is not None and remaining <= 0
                ):
                    reason = (
                        "max_cycles_exhausted_without_verified_implementation"
                        if attempt >= int(cycle.get("max_cycles") or 1)
                        else "budget_exhausted_without_verified_implementation"
                    )
                    return await _escalate_cycle(
                        storage,
                        cycle,
                        reason=reason,
                        update_fields={
                            "cost_usd": total_cost,
                            "correction_history": history,
                            "findings": findings,
                            "completed_at": _utcnow(),
                        },
                    )
                try:
                    implementation_worker = await resolve_delivery_worker(
                        storage, project=project, role="implementation"
                    )
                    next_attempt = attempt + 1
                    prompt = _implementation_prompt(cycle, findings=findings)
                    dispatched = await dispatch_worker_run(
                        worker_id=UUID(str(implementation_worker["id"])),
                        idempotency_key=f"delivery:{cycle_id}:implementation:{next_attempt}",
                        task_type="qa.code_implement",
                        task_input={
                            "prompt": prompt,
                            "delivery_cycle_id": str(cycle_id),
                            "role": "implementation",
                            "cycle_number": next_attempt,
                            "findings": findings,
                        },
                        project_id=project_id,
                        budget_usd=remaining,
                        runtime_extensions={
                            "source": "delivery_cycle",
                            "delivery_cycle": {
                                "cycle_id": str(cycle_id),
                                "role": "implementation",
                                "cycle_number": next_attempt,
                                "correction": True,
                            },
                        },
                    )
                except Exception as exc:
                    return await _escalate_cycle(
                        storage,
                        cycle,
                        reason=f"correction_dispatch_failed: {type(exc).__name__}",
                        update_fields={
                            "cost_usd": total_cost,
                            "correction_history": history,
                            "findings": findings,
                            "completed_at": _utcnow(),
                        },
                    )
                new_run_id = str(dispatched.get("run_id") or "").strip()
                if not new_run_id:
                    return await _escalate_cycle(
                        storage,
                        cycle,
                        reason="correction_dispatch_missing_run_id",
                        update_fields={
                            "cost_usd": total_cost,
                            "correction_history": history,
                            "findings": findings,
                            "completed_at": _utcnow(),
                        },
                    )
                history = _append_history(
                    history,
                    {
                        "event": "correction_dispatched",
                        "cycle_number": next_attempt,
                        "run_id": new_run_id,
                        "previous_run_id": str(run_id_raw),
                    },
                )
                updated = await storage.update_delivery_cycle(
                    cycle_id,
                    expected_status="IMPLEMENTING",
                    status="IMPLEMENTING",
                    cycle_number=next_attempt,
                    current_implementation_run_id=UUID(new_run_id),
                    current_review_run_id=None,
                    findings=findings,
                    cost_usd=total_cost,
                    correction_history=history,
                )
                return updated or await storage.get_delivery_cycle(cycle_id)

            # Implementation succeeded and passed technical verification.
            try:
                manifest = snapshot_run_workspace(root, UUID(str(run_id_raw)))
            except WorkspaceSeedError:
                manifest = artifact_manifest_from_run_result(run)
            if not manifest:
                findings = [
                    {
                        "id": "artifact_missing",
                        "severity": "blocking",
                        "summary": "verified implementation produced no snapshot-able artifacts",
                    }
                ]
                return await _escalate_cycle(
                    storage,
                    cycle,
                    reason="implementation_artifacts_missing",
                    update_fields={
                        "cost_usd": total_cost,
                        "correction_history": history,
                        "findings": findings,
                        "completed_at": _utcnow(),
                    },
                )
            revision = {
                "implementation_run_id": str(run_id_raw),
                "manifest": manifest,
                "manifest_sha256": manifest_sha256(manifest),
                "artifact_count": len(manifest),
            }
            remaining = _remaining_budget(cycle, total_cost)
            if remaining is not None and remaining <= 0:
                return await _escalate_cycle(
                    storage,
                    cycle,
                    reason="budget_exhausted_before_independent_qa",
                    update_fields={
                        "cost_usd": total_cost,
                        "correction_history": history,
                        "artifact_revision": revision,
                        "completed_at": _utcnow(),
                    },
                )
            try:
                review_worker = await resolve_delivery_worker(
                    storage, project=project, role="qa_review"
                )
                next_attempt = int(cycle.get("cycle_number") or 1)
                qa_prompt = _qa_prompt(
                    cycle,
                    implementation_run_id=UUID(str(run_id_raw)),
                    manifest=manifest,
                    cycle_number=next_attempt,
                )
                dispatched = await dispatch_worker_run(
                    worker_id=UUID(str(review_worker["id"])),
                    idempotency_key=f"delivery:{cycle_id}:qa:{next_attempt}:{run_id_raw}",
                    task_type="qa.test_execute",
                    task_input={
                        "prompt": qa_prompt,
                        "delivery_cycle_id": str(cycle_id),
                        "role": "qa_review",
                        "cycle_number": next_attempt,
                        "reviewed_run_id": str(run_id_raw),
                        "reviewed_manifest_sha256": revision["manifest_sha256"],
                    },
                    project_id=project_id,
                    budget_usd=remaining,
                    runtime_extensions={
                        "source": "delivery_cycle",
                        "delivery_cycle": {
                            "cycle_id": str(cycle_id),
                            "role": "qa_review",
                            "cycle_number": next_attempt,
                            "implementation_run_id": str(run_id_raw),
                        },
                        "workspace_seed_from_run_id": str(run_id_raw),
                    },
                )
            except Exception as exc:
                return await _escalate_cycle(
                    storage,
                    cycle,
                    reason=f"qa_dispatch_failed: {type(exc).__name__}",
                    update_fields={
                        "cost_usd": total_cost,
                        "correction_history": history,
                        "artifact_revision": revision,
                        "completed_at": _utcnow(),
                    },
                )
            review_run_id = str(dispatched.get("run_id") or "").strip()
            if not review_run_id:
                return await _escalate_cycle(
                    storage,
                    cycle,
                    reason="qa_dispatch_missing_run_id",
                    update_fields={
                        "cost_usd": total_cost,
                        "correction_history": history,
                        "artifact_revision": revision,
                        "completed_at": _utcnow(),
                    },
                )
            history = _append_history(
                history,
                {
                    "event": "qa_review_dispatched",
                    "cycle_number": next_attempt,
                    "run_id": review_run_id,
                    "implementation_run_id": str(run_id_raw),
                    "review_worker_id": str(review_worker["id"]),
                },
            )
            updated = await storage.update_delivery_cycle(
                cycle_id,
                expected_status="IMPLEMENTING",
                status="REVIEWING",
                review_worker_id=UUID(str(review_worker["id"])),
                current_review_run_id=UUID(review_run_id),
                artifact_revision=revision,
                cost_usd=total_cost,
                correction_history=history,
                verification={
                    "implementation_run_id": str(run_id_raw),
                    "implementation_state": state,
                    "technical_verification": verification_status,
                    "artifact_revision": revision,
                },
            )
            return updated or await storage.get_delivery_cycle(cycle_id)

        # REVIEWING
        review_run_raw = cycle.get("current_review_run_id")
        implementation_run_raw = cycle.get("current_implementation_run_id")
        if not review_run_raw or not implementation_run_raw:
            return await _escalate_cycle(storage, cycle, reason="qa_review_binding_missing")
        try:
            review_run = await storage.get_worker_run(UUID(str(review_run_raw)))
        except Exception:
            logger.exception("delivery_cycle_qa_run_read_failed", extra={"cycle_id": str(cycle_id)})
            return cycle
        if not isinstance(review_run, dict):
            return await _escalate_cycle(storage, cycle, reason="qa_run_not_found")
        review_state = _run_state(review_run)
        if review_state not in TERMINAL_RUN_STATES:
            return cycle
        total_cost, history = _accumulate_run_cost(cycle, review_run)
        revision = cycle.get("artifact_revision") if isinstance(cycle.get("artifact_revision"), dict) else {}
        manifest = revision.get("manifest") if isinstance(revision.get("manifest"), list) else []
        history = _append_history(
            history,
            {
                "event": "qa_review_completed",
                "run_id": str(review_run_raw),
                "state": review_state,
                "cycle_number": int(cycle.get("cycle_number") or 1),
            },
        )
        if review_state != "SUCCEEDED":
            error = _run_error(review_run)
            findings = _error_findings(review_run)
            return await _escalate_cycle(
                storage,
                cycle,
                reason=f"qa_run_failed: {error.get('code') or review_state}",
                update_fields={
                    "cost_usd": total_cost,
                    "correction_history": history,
                    "findings": findings,
                    "qa_review": {"error": error, "state": review_state},
                    "verification": {
                        **(cycle.get("verification") if isinstance(cycle.get("verification"), dict) else {}),
                        "qa_state": review_state,
                        "qa_error": error,
                    },
                    "completed_at": _utcnow(),
                },
            )
        if _verification_status(review_run) != "PASSED":
            return await _escalate_cycle(
                storage,
                cycle,
                reason="qa_verification_gate_not_passed",
                update_fields={
                    "cost_usd": total_cost,
                    "correction_history": history,
                    "completed_at": _utcnow(),
                },
            )
        review_root = root / str(review_run_raw)
        try:
            review_manifest = _workspace_tree_snapshot(review_root)
            review_by_path = {item["path"]: item for item in review_manifest}
            for item in manifest:
                reviewed = review_by_path.get(item["path"])
                if reviewed is None or reviewed["sha256"] != item["sha256"]:
                    raise DeliveryCycleError(
                        "QA_REVIEW_ARTIFACT_MISMATCH",
                        "independent QA workspace does not match the verified implementation revision",
                    )
            report = _review_report_from_workspace(
                root,
                UUID(str(review_run_raw)),
                implementation_run_id=UUID(str(implementation_run_raw)),
                expected_manifest=manifest,
            )
        except DeliveryCycleError as exc:
            return await _escalate_cycle(
                storage,
                cycle,
                reason=f"{exc.code}: {exc.message}",
                update_fields={
                    "cost_usd": total_cost,
                    "correction_history": history,
                    "completed_at": _utcnow(),
                },
            )
        criteria = _run_result(review_run).get("completion_criteria") or {}
        verification = criteria.get("software_verification") if isinstance(criteria, dict) else {}
        tests = verification.get("tests") if isinstance(verification, dict) else {}
        if report["verdict"] == "PASS" and str(tests.get("status") or "").upper() != "PASSED":
            return await _escalate_cycle(
                storage,
                cycle,
                reason="qa_report_inconsistent: PASS requires passing executed tests",
                update_fields={
                    "cost_usd": total_cost,
                    "correction_history": history,
                    "qa_review": report,
                    "completed_at": _utcnow(),
                },
            )
        if report["verdict"] == "PASS":
            history = _append_history(
                history,
                {
                    "event": "delivery_accepted",
                    "implementation_run_id": str(implementation_run_raw),
                    "qa_run_id": str(review_run_raw),
                    "artifact_revision_sha256": revision.get("manifest_sha256"),
                },
            )
            updated = await storage.update_delivery_cycle(
                cycle_id,
                expected_status="REVIEWING",
                status="ACCEPTED",
                last_accepted_run_id=UUID(str(implementation_run_raw)),
                last_review_run_id=UUID(str(review_run_raw)),
                qa_review=report,
                findings=report.get("findings") or [],
                cost_usd=total_cost,
                correction_history=history,
                verification={
                    **(cycle.get("verification") if isinstance(cycle.get("verification"), dict) else {}),
                    "independent_review": "PASSED",
                    "final_acceptance": "ACCEPTED",
                    "qa_review_run_id": str(review_run_raw),
                    "qa_verification": verification,
                },
                completed_at=_utcnow(),
            )
            return updated or await storage.get_delivery_cycle(cycle_id)

        # Valid QA FAIL report → bounded correction.
        attempt = int(cycle.get("cycle_number") or 1)
        remaining = _remaining_budget(cycle, total_cost)
        if attempt >= int(cycle.get("max_cycles") or 1):
            return await _escalate_cycle(
                storage,
                cycle,
                reason="max_cycles_exhausted_with_open_qa_findings",
                update_fields={
                    "cost_usd": total_cost,
                    "correction_history": history,
                    "qa_review": report,
                    "findings": report["findings"],
                    "last_review_run_id": UUID(str(review_run_raw)),
                    "completed_at": _utcnow(),
                },
            )
        if remaining is not None and remaining <= 0:
            return await _escalate_cycle(
                storage,
                cycle,
                reason="budget_exhausted_with_open_qa_findings",
                update_fields={
                    "cost_usd": total_cost,
                    "correction_history": history,
                    "qa_review": report,
                    "findings": report["findings"],
                    "last_review_run_id": UUID(str(review_run_raw)),
                    "completed_at": _utcnow(),
                },
            )
        try:
            implementation_worker = await resolve_delivery_worker(
                storage, project=project, role="implementation"
            )
            next_attempt = attempt + 1
            prompt = _implementation_prompt(
                cycle,
                previous_manifest=manifest,
                findings=report["findings"],
            )
            dispatched = await dispatch_worker_run(
                worker_id=UUID(str(implementation_worker["id"])),
                idempotency_key=f"delivery:{cycle_id}:implementation:{next_attempt}",
                task_type="qa.code_implement",
                task_input={
                    "prompt": prompt,
                    "delivery_cycle_id": str(cycle_id),
                    "role": "implementation",
                    "cycle_number": next_attempt,
                    "findings": report["findings"],
                    "previous_run_id": str(implementation_run_raw),
                },
                project_id=project_id,
                budget_usd=remaining,
                runtime_extensions={
                    "source": "delivery_cycle",
                    "delivery_cycle": {
                        "cycle_id": str(cycle_id),
                        "role": "implementation",
                        "cycle_number": next_attempt,
                        "correction": True,
                        "previous_run_id": str(implementation_run_raw),
                    },
                    "workspace_seed_from_run_id": str(implementation_run_raw),
                },
            )
        except Exception as exc:
            return await _escalate_cycle(
                storage,
                cycle,
                reason=f"qa_correction_dispatch_failed: {type(exc).__name__}",
                update_fields={
                    "cost_usd": total_cost,
                    "correction_history": history,
                    "qa_review": report,
                    "findings": report["findings"],
                    "last_review_run_id": UUID(str(review_run_raw)),
                    "completed_at": _utcnow(),
                },
            )
        new_run_id = str(dispatched.get("run_id") or "").strip()
        if not new_run_id:
            return await _escalate_cycle(
                storage,
                cycle,
                reason="qa_correction_dispatch_missing_run_id",
                update_fields={
                    "cost_usd": total_cost,
                    "correction_history": history,
                    "qa_review": report,
                    "findings": report["findings"],
                    "last_review_run_id": UUID(str(review_run_raw)),
                    "completed_at": _utcnow(),
                },
            )
        history = _append_history(
            history,
            {
                "event": "correction_dispatched_from_qa",
                "cycle_number": next_attempt,
                "run_id": new_run_id,
                "previous_implementation_run_id": str(implementation_run_raw),
                "qa_review_run_id": str(review_run_raw),
                "finding_count": len(report["findings"]),
            },
        )
        updated = await storage.update_delivery_cycle(
            cycle_id,
            expected_status="REVIEWING",
            status="IMPLEMENTING",
            cycle_number=next_attempt,
            current_implementation_run_id=UUID(new_run_id),
            current_review_run_id=None,
            last_review_run_id=UUID(str(review_run_raw)),
            qa_review=report,
            findings=report["findings"],
            cost_usd=total_cost,
            correction_history=history,
            verification={
                **(cycle.get("verification") if isinstance(cycle.get("verification"), dict) else {}),
                "independent_review": "FAILED",
                "qa_review_run_id": str(review_run_raw),
                "qa_verification": verification,
                "next_correction_run_id": new_run_id,
            },
        )
        return updated or await storage.get_delivery_cycle(cycle_id)
