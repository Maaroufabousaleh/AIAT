from __future__ import annotations

from types import SimpleNamespace

import pytest

from mas_core.agent_runtime.config import AgentConfig
from mas_core.protocols.worker_manifest import WorkerManifest
from mas_core.worker_contract import (
    EventType,
    NativeWorkerAdapter,
    WorkerCapabilities,
    WorkerRunRequest,
)
from mas_core.worker_registry.adapter_factory import create_adapter
from mas_core.worker_registry.letta_adapter import LettaAdapter, LettaCapabilities


def _manifest(*, persona: str = "bounded persona") -> WorkerManifest:
    return WorkerManifest.model_validate(
        {
            "metadata": {"id": "letta-fixture", "name": "Letta fixture"},
            "runtime_tier": "letta",
            "runtime_config": {"persona": persona},
            "integration": {"isolation_mode": "letta"},
        }
    )


@pytest.mark.anyio
async def test_unavailable_result_contains_only_bounded_input_metadata(monkeypatch) -> None:
    monkeypatch.setattr(
        "mas_core.worker_registry.letta_adapter.importlib.import_module",
        lambda _name: (_ for _ in ()).throw(ImportError("fixture package missing")),
    )
    secret_task = "private-task-value"
    secret_context = "private-context-value"

    result = await LettaAdapter(_manifest()).send_task(
        SimpleNamespace(payload={"task": secret_task, "context": secret_context})
    )

    assert result["status"] == "unavailable"
    assert result["reason"] == "letta package is not installed"
    assert result["input_summary"] == {
        "task_present": True,
        "context_present": True,
        "task_chars": len(secret_task),
        "context_chars": len(secret_context),
    }
    serialized = str(result)
    assert secret_task not in serialized
    assert secret_context not in serialized
    assert "input" not in result
    assert "output" not in result


@pytest.mark.anyio
async def test_import_failure_uses_stable_reason_without_raw_exception(monkeypatch) -> None:
    def fail_import(_name: str):
        raise RuntimeError("secret import detail")

    monkeypatch.setattr(
        "mas_core.worker_registry.letta_adapter.importlib.import_module", fail_import
    )

    result = await LettaAdapter(_manifest()).send_task(SimpleNamespace(payload={"task": "fixture"}))

    assert result["status"] == "unavailable"
    assert result["reason"] == "letta_import_failed"
    assert "secret import detail" not in str(result)


@pytest.mark.anyio
async def test_explicit_capabilities_keep_factory_constructor_surface(monkeypatch) -> None:
    monkeypatch.setattr(
        "mas_core.worker_registry.letta_adapter.importlib.import_module",
        lambda _name: (_ for _ in ()).throw(ImportError("fixture package missing")),
    )
    capabilities = LettaCapabilities(persona="bounded persona")

    adapter = LettaAdapter(_manifest(), capabilities=capabilities)

    assert adapter.capabilities is not capabilities
    assert isinstance(adapter.capabilities, WorkerCapabilities)
    result = await adapter.send_task(SimpleNamespace(payload={"task": "fixture"}))
    assert result["status"] == "unavailable"


@pytest.mark.asyncio
async def test_canonical_worker_adapter_lifecycle_reports_compatibility_only() -> None:
    adapter = LettaAdapter(_manifest())
    assert isinstance(adapter, NativeWorkerAdapter)
    assert adapter.runtime_type == "letta"
    assert adapter.worker_id == "letta-fixture"

    health = await adapter.health()
    assert health.healthy is True
    assert health.worker_id == "letta-fixture"

    request = WorkerRunRequest(
        idempotency_key="letta-compatibility-test",
        worker_id="letta-fixture",
        task_type="letta_task",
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


@pytest.mark.anyio
async def test_legacy_health_check_and_shutdown_surface_is_preserved() -> None:
    adapter = LettaAdapter(_manifest())

    assert await adapter.health_check() is False
    await adapter.shutdown()
    assert await adapter.health_check() is False


@pytest.mark.asyncio
async def test_legacy_shutdown_does_not_close_canonical_lifecycle_pinned(monkeypatch) -> None:
    # Pinned inherited dual-lifecycle boundary: legacy shutdown() never
    # calls base close() (which sets _closed), so canonical health()/start()
    # remain open after legacy shutdown. Bounded because the canonical
    # worker only reports COMPATIBILITY_ONLY.
    monkeypatch.setattr(
        "mas_core.worker_registry.letta_adapter.importlib.import_module",
        lambda _name: SimpleNamespace(),
    )
    adapter = LettaAdapter(_manifest())

    await adapter.initialize()
    await adapter.shutdown()
    assert await adapter.health_check() is False

    health = await adapter.health()
    assert health.healthy is True
    assert health.worker_id == "letta-fixture"

    request = WorkerRunRequest(
        idempotency_key="letta-cross-lifecycle-test",
        worker_id="letta-fixture",
        task_type="letta_task",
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


@pytest.mark.anyio
async def test_canonical_close_does_not_clear_legacy_initialized_pinned() -> None:
    # Pinned inherited dual-lifecycle boundary: canonical close() sets only
    # _closed and never clears legacy _initialized, so health_check() stays
    # True. Truth note: LettaAdapter.initialize() never sets _initialized in
    # current code, so the legacy flag is driven directly to pin the
    # mechanism close() leaves untouched.
    adapter = LettaAdapter(_manifest())
    adapter._initialized = True
    assert await adapter.health_check() is True

    await adapter.close()

    assert (await adapter.health()).healthy is False
    assert await adapter.health_check() is True


def test_create_adapter_factory_constructs_letta_via_capabilities_kwarg() -> None:
    config = AgentConfig.model_construct(
        agent_id="letta-fixture",
        team_id="team-test",
        agent_role="worker",
        agent_secret="secret",
    )

    with pytest.warns(DeprecationWarning, match="create_adapter is deprecated"):
        adapter = create_adapter(_manifest(), config)

    assert isinstance(adapter, LettaAdapter)
    assert adapter.runtime_type == "letta"
    assert adapter.worker_id == "letta-fixture"
    assert adapter._framework_capabilities.persona == "bounded persona"
