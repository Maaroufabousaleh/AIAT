from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest

from mas_core.protocols.worker_manifest import WorkerManifest
from mas_core.worker_contract import (
    EventType,
    NativeWorkerAdapter,
    WorkerCapabilities,
    WorkerRunRequest,
)
from mas_core.worker_registry.autogen_adapter import AutoGenAdapter, AutoGenCapabilities


def _manifest(
    *,
    runtime_config: dict | None = None,
) -> WorkerManifest:
    return WorkerManifest.model_validate(
        {
            "metadata": {"id": "autogen-fixture", "name": "AutoGen fixture"},
            "runtime_tier": "autogen",
            "runtime_config": runtime_config
            if runtime_config is not None
            else {"group_chat_config": {"agents": []}},
            "integration": {"isolation_mode": "autogen"},
        }
    )


def _missing_autogen_packages(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import_module = importlib.import_module

    def fake_import_module(name: str, *args: object, **kwargs: object) -> object:
        if name.startswith("autogen"):
            raise ImportError("fixture package missing")
        return real_import_module(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(importlib, "import_module", fake_import_module)


@pytest.mark.asyncio
async def test_legacy_send_task_reports_unavailable_without_packages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _missing_autogen_packages(monkeypatch)

    result = await AutoGenAdapter(_manifest()).send_task(
        SimpleNamespace(payload={"task": "fixture", "context": "bounded"})
    )

    assert result["status"] == "unavailable"
    assert result["runtime"] == "autogen"
    assert result["worker_id"] == "autogen-fixture"
    assert result["input"] == {"task": "fixture", "context": "bounded"}
    assert result["reason"] == "autogen-agentchat/autogen-core packages are not installed"


@pytest.mark.asyncio
async def test_missing_group_chat_config_is_reported_after_package_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_import_module = importlib.import_module

    def fake_import_module(name: str, *args: object, **kwargs: object) -> object:
        if name.startswith("autogen"):
            return SimpleNamespace()
        return real_import_module(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(importlib, "import_module", fake_import_module)

    result = await AutoGenAdapter(_manifest(runtime_config={})).send_task(
        SimpleNamespace(payload={"task": "fixture"})
    )

    assert result["status"] == "unavailable"
    assert result["reason"] == "group_chat_config is required for an executable AutoGen worker"


@pytest.mark.asyncio
async def test_explicit_capabilities_keep_factory_constructor_surface(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _missing_autogen_packages(monkeypatch)
    capabilities = AutoGenCapabilities(group_chat_config={"agents": []})

    adapter = AutoGenAdapter(_manifest(), capabilities=capabilities)

    assert adapter.capabilities is not capabilities
    assert isinstance(adapter.capabilities, WorkerCapabilities)
    result = await adapter.send_task(SimpleNamespace(payload={"task": "fixture"}))
    assert result["status"] == "unavailable"


@pytest.mark.asyncio
async def test_canonical_worker_adapter_lifecycle_reports_compatibility_only() -> None:
    adapter = AutoGenAdapter(_manifest())
    assert isinstance(adapter, NativeWorkerAdapter)
    assert adapter.runtime_type == "autogen"
    assert adapter.worker_id == "autogen-fixture"

    health = await adapter.health()
    assert health.healthy is True
    assert health.worker_id == "autogen-fixture"

    request = WorkerRunRequest(
        idempotency_key="autogen-compatibility-test",
        worker_id="autogen-fixture",
        task_type="autogen_task",
        task_input={"task": "fixture"},
    )
    accepted = await adapter.start(request)
    assert accepted.run_id == request.run_id

    terminal_error = None
    async for event in adapter.events(request.run_id):
        if event.event_type is EventType.ERROR:
            terminal_error = event.error
            break
        if event.event_type is EventType.RESULT:
            break

    assert terminal_error is not None
    assert terminal_error.code == "COMPATIBILITY_ONLY"


@pytest.mark.asyncio
async def test_legacy_health_check_and_shutdown_surface_is_preserved() -> None:
    adapter = AutoGenAdapter(_manifest())

    assert await adapter.health_check() is False
    await adapter.shutdown()
    assert await adapter.health_check() is False
