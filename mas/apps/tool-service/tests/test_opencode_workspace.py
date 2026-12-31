from __future__ import annotations

import sys
from uuid import uuid4

import pytest
from tool_service.tools.opencode_workspace import (
    OpenCodeWorkspacePytestTool,
    OpenCodeWorkspaceReadTool,
    OpenCodeWorkspaceWriteTool,
)


@pytest.mark.anyio
async def test_opencode_workspace_is_run_scoped(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))
    first_run = uuid4()
    second_run = uuid4()
    writer = OpenCodeWorkspaceWriteTool()
    reader = OpenCodeWorkspaceReadTool()

    result = await writer.execute(
        workspace_run_id=str(first_run),
        path="src/result.py",
        content="VALUE = 42\n",
    )

    assert result == {
        "path": "src/result.py",
        "bytes_written": 11,
        "sha256": __import__("hashlib").sha256(b"VALUE = 42\n").hexdigest(),
    }
    assert await reader.execute(workspace_run_id=str(first_run), path="src/result.py") == {
        "path": "src/result.py",
        "content": "VALUE = 42\n",
        "size_bytes": 11,
    }
    assert not (tmp_path / str(second_run) / "src" / "result.py").exists()


@pytest.mark.anyio
@pytest.mark.parametrize("path", ["../escape", "nested/../../escape"])
async def test_opencode_workspace_rejects_traversal(monkeypatch, tmp_path, path) -> None:
    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))

    with pytest.raises(ValueError, match="traversal denied"):
        await OpenCodeWorkspaceWriteTool().execute(
            workspace_run_id=str(uuid4()),
            path=path,
            content="blocked",
        )


@pytest.mark.anyio
async def test_opencode_workspace_rejects_absolute_paths(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))

    with pytest.raises(ValueError, match="traversal denied"):
        await OpenCodeWorkspaceWriteTool().execute(
            workspace_run_id=str(uuid4()),
            path=str(tmp_path / "escape"),
            content="blocked",
        )


@pytest.mark.anyio
async def test_opencode_workspace_rejects_symlinks(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))
    run_id = uuid4()
    run_root = tmp_path / str(run_id)
    run_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = run_root / "link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation is not available for this test user")

    with pytest.raises(ValueError, match="symlinks are denied"):
        await OpenCodeWorkspaceWriteTool().execute(
            workspace_run_id=str(run_id),
            path="link/escape",
            content="blocked",
        )


@pytest.mark.anyio
async def test_opencode_workspace_runs_bounded_pytest(monkeypatch, tmp_path) -> None:
    captured = {}

    async def fake_run_sandboxed_process(argv, **kwargs):
        captured["argv"] = argv
        captured.update(kwargs)
        return {
            "available": True,
            "returncode": 0,
            "stdout": "..                                                                       [100%]\n2 passed in 0.01s\n",
            "stderr": "",
        }

    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setattr(
        "tool_service.tools.opencode_workspace._run_sandboxed_process",
        fake_run_sandboxed_process,
    )
    run_id = uuid4()
    run_root = tmp_path / str(run_id)
    run_root.mkdir()
    (run_root / "test_solution.py").write_text(
        "def test_one():\n    assert 1 + 1 == 2\n\n"
        "def test_two():\n    assert 'aiat'.upper() == 'AIAT'\n",
        encoding="utf-8",
    )

    result = await OpenCodeWorkspacePytestTool().execute(
        workspace_run_id=str(run_id),
        path="test_solution.py",
    )

    assert result["path"] == "test_solution.py"
    assert result["exit_code"] == 0
    assert result["certification_status"] == "PASSED"
    assert result["verification_blocker"] is None
    assert result["passed"] == 2
    assert result["failed"] == 0
    assert result["skipped"] == 0
    assert result["errors"] == 0
    assert result["collected"] == 2
    assert result["sandbox_profile"] == "sandboxed"
    assert result["network_mode"] == "egress-deny-all"
    assert captured["argv"] == [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-q",
        "test_solution.py",
    ]
    assert captured["cwd"] == run_root
    assert captured["workspace_root"] == run_root
    assert captured["workspace_read_only"] is True
    assert captured["timeout"] == 30
    assert captured["max_output_bytes"] == 64_000
    assert not (run_root / ".pytest_cache").exists()
    assert not (run_root / "__pycache__").exists()


@pytest.mark.anyio
async def test_opencode_workspace_pytest_fails_closed_without_sandbox(monkeypatch, tmp_path) -> None:
    async def unavailable_sandbox(*_args, **_kwargs):
        return {
            "available": False,
            "reason": "gvisor_runsc_runtime_not_available",
            "sandbox_profile": "sandboxed",
        }

    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setattr(
        "tool_service.tools.opencode_workspace._run_sandboxed_process",
        unavailable_sandbox,
    )
    run_id = uuid4()
    run_root = tmp_path / str(run_id)
    run_root.mkdir()
    (run_root / "test_solution.py").write_text("def test_one():\n    assert True\n", encoding="utf-8")

    result = await OpenCodeWorkspacePytestTool().execute(
        workspace_run_id=str(run_id),
        path="test_solution.py",
    )

    assert result["path"] == "test_solution.py"
    assert result["exit_code"] is None
    assert result["certification_status"] == "SANDBOX_UNAVAILABLE"
    assert result["verification_blocker"] == "SANDBOX_UNAVAILABLE"
    assert result["passed"] == 0
    assert result["failed"] == 0
    assert result["skipped"] == 0
    assert result["sandbox_profile"] == "sandboxed"
    assert result["reason"] == "gvisor_runsc_runtime_not_available"


@pytest.mark.anyio
async def test_opencode_workspace_pytest_zero_collected_is_not_passed(monkeypatch, tmp_path) -> None:
    async def fake_run_sandboxed_process(argv, **kwargs):
        return {
            "available": True,
            "returncode": 5,
            "stdout": "no tests ran in 0.01s\n",
            "stderr": "",
            "sandbox_profile": "sandboxed",
            "sandbox_runtime": "runsc",
            "job_id": "job-zero",
            "evidence_sha256": "evidence-zero",
            "executor_verified": True,
        }

    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setattr(
        "tool_service.tools.opencode_workspace._run_sandboxed_process",
        fake_run_sandboxed_process,
    )
    run_id = uuid4()
    run_root = tmp_path / str(run_id)
    run_root.mkdir()
    (run_root / "test_empty.py").write_text("VALUE = 1\n", encoding="utf-8")

    result = await OpenCodeWorkspacePytestTool().execute(
        workspace_run_id=str(run_id),
        path="test_empty.py",
    )

    assert result["certification_status"] == "NO_TESTS_COLLECTED"
    assert result["verification_blocker"] == "NO_TESTS_COLLECTED"
    assert result["collected"] == 0
    assert result["evidence_sha256"] == "evidence-zero"


@pytest.mark.anyio
async def test_opencode_workspace_pytest_failed_tests_are_not_passed(monkeypatch, tmp_path) -> None:
    async def fake_run_sandboxed_process(argv, **kwargs):
        return {
            "available": True,
            "returncode": 1,
            "stdout": "1 failed, 2 passed in 0.03s\n",
            "stderr": "",
            "sandbox_profile": "sandboxed",
        }

    monkeypatch.setenv("OPENCODE_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setattr(
        "tool_service.tools.opencode_workspace._run_sandboxed_process",
        fake_run_sandboxed_process,
    )
    run_id = uuid4()
    run_root = tmp_path / str(run_id)
    run_root.mkdir()
    (run_root / "test_fail.py").write_text("def test_fail(): assert False\n", encoding="utf-8")

    result = await OpenCodeWorkspacePytestTool().execute(
        workspace_run_id=str(run_id),
        path="test_fail.py",
    )

    assert result["certification_status"] == "FAILED"
    assert result["verification_blocker"] == "TESTS_FAILED"
    assert result["failed"] == 1
    assert result["passed"] == 2
    assert result["collected"] == 3


@pytest.mark.anyio
async def test_workspace_write_shell_style_args_fail_validation_not_ambiguous(make_registry) -> None:
    from uuid import uuid4

    from mas_core.protocols.enums import AgentRole
    from mas_core.protocols.tool import ToolRequest

    run_id = uuid4()
    project_id = uuid4()
    registry = make_registry()
    registry.grant_tool("coding-worker", "opencode.workspace_write")
    response = await registry.execute(
        ToolRequest(
            caller_id="coding-worker",
            caller_role=AgentRole.WORKER,
            project_id=str(project_id),
            worker_run_id=run_id,
            idempotency_key=uuid4(),
            tool_name="opencode.workspace_write",
            kwargs={"workspace_run_id": str(run_id), "command": "echo hi"},
        )
    )

    assert response.success is False
    assert response.error_code == "VALIDATION_ERROR"
