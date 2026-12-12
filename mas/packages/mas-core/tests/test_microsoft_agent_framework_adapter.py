from __future__ import annotations

import sys
import types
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
from mas_core.worker_registry.maf_compatibility import MAFCompatibilityReport
from mas_core.worker_registry.microsoft_agent_framework_adapter import (
    MicrosoftAgentFrameworkAdapter,
)


def _manifest(*, instructions: str = "Return a bounded result") -> WorkerManifest:
    return WorkerManifest.model_validate(
        {
            "metadata": {"id": "maf-fixture", "name": "MAF fixture"},
            "runtime_tier": "microsoft_agent_framework",
            "runtime_config": {
                "agent_name": "maf-fixture-agent",
                "instructions": instructions,
            },
            "integration": {"isolation_mode": "microsoft_agent_framework"},
        }
    )


@pytest.mark.anyio
async def test_microsoft_agent_framework_adapter_runs_behind_bounded_boundary(monkeypatch):
    class FakeAgent:
        def __init__(self, *, name: str, instructions: str) -> None:
            self.name = name
            self.instructions = instructions
            self.closed = False

        async def run(self, task):
            return {"agent": self.name, "task": task}

        async def close(self):
            self.closed = True

    monkeypatch.setitem(sys.modules, "agent_framework", types.SimpleNamespace(Agent=FakeAgent))
    monkeypatch.setattr(
        "mas_core.worker_registry.microsoft_agent_framework_adapter.evaluate_microsoft_agent_framework_compatibility",
        lambda: MAFCompatibilityReport(
            status="ready", package_version="1.13.0", mcp_version="1.27.0"
        ),
    )
    adapter = MicrosoftAgentFrameworkAdapter(_manifest())

    await adapter.initialize()
    assert await adapter.health_check() is True
    result = await adapter.send_task(SimpleNamespace(payload={"task": "fixture-task"}))
    assert result["status"] == "completed"
    assert result["runtime"] == "microsoft_agent_framework"
    assert result["output"] == {"agent": "maf-fixture-agent", "task": "fixture-task"}

    await adapter.shutdown()
    assert await adapter.health_check() is False


@pytest.mark.anyio
async def test_microsoft_agent_framework_adapter_injects_client_and_normalises_response(monkeypatch):
    class FakeResponse:
        text = "bounded-client-result"

    class FakeAgent:
        def __init__(self, client, *, name: str, instructions: str) -> None:
            self.client = client
            self.name = name
            self.instructions = instructions

        async def run(self, task):
            return FakeResponse()

    client = object()
    monkeypatch.setitem(sys.modules, "agent_framework", types.SimpleNamespace(Agent=FakeAgent))
    monkeypatch.setattr(
        "mas_core.worker_registry.microsoft_agent_framework_adapter.evaluate_microsoft_agent_framework_compatibility",
        lambda: MAFCompatibilityReport(
            status="ready", package_version="1.13.0", mcp_version="1.29.0"
        ),
    )
    adapter = MicrosoftAgentFrameworkAdapter(_manifest(), client=client)

    await adapter.initialize()
    result = await adapter.send_task(SimpleNamespace(payload={"task": "fixture-task"}))

    assert result["status"] == "completed"
    assert result["output"] == "bounded-client-result"
    assert adapter._agent.client is client


@pytest.mark.anyio
async def test_microsoft_agent_framework_adapter_fails_closed_without_instructions(monkeypatch):
    class FakeAgent:
        def __init__(self, **_kwargs):
            raise AssertionError("agent construction must not happen without instructions")

    monkeypatch.setitem(sys.modules, "agent_framework", types.SimpleNamespace(Agent=FakeAgent))
    monkeypatch.setattr(
        "mas_core.worker_registry.microsoft_agent_framework_adapter.evaluate_microsoft_agent_framework_compatibility",
        lambda: MAFCompatibilityReport(
            status="ready", package_version="1.13.0", mcp_version="1.27.0"
        ),
    )
    adapter = MicrosoftAgentFrameworkAdapter(_manifest(instructions=""))

    await adapter.initialize()
    result = await adapter.send_task(SimpleNamespace(payload={"input": "fixture-task"}))
    assert result["status"] == "unavailable"
    assert "instructions" in result["reason"]


@pytest.mark.anyio
async def test_microsoft_agent_framework_adapter_reports_missing_package(monkeypatch):
    real_import = __import__("importlib").import_module

    def missing(name: str):
        if name == "agent_framework":
            raise ImportError("fixture package missing")
        return real_import(name)

    monkeypatch.setattr(
        "mas_core.worker_registry.microsoft_agent_framework_adapter.importlib.import_module",
        missing,
    )
    adapter = MicrosoftAgentFrameworkAdapter(_manifest())

    await adapter.initialize()
    result = await adapter.send_task(SimpleNamespace(payload={"task": "fixture-task"}))
    assert result["status"] == "unavailable"
    assert "not installed" in result["reason"]


@pytest.mark.anyio
async def test_microsoft_agent_framework_adapter_fails_closed_without_real_client(monkeypatch):
    class RealShapeAgent:
        def __init__(self, client, *, name: str, instructions: str) -> None:
            del client, name, instructions

        async def run(self, _task):
            return "unexpected"

    monkeypatch.setitem(sys.modules, "agent_framework", types.SimpleNamespace(Agent=RealShapeAgent))
    monkeypatch.setattr(
        "mas_core.worker_registry.microsoft_agent_framework_adapter.evaluate_microsoft_agent_framework_compatibility",
        lambda: MAFCompatibilityReport(
            status="ready", package_version="1.13.0", mcp_version="1.29.0"
        ),
    )
    adapter = MicrosoftAgentFrameworkAdapter(_manifest())

    await adapter.initialize()
    result = await adapter.send_task(SimpleNamespace(payload={"task": "fixture-task"}))

    assert result["status"] == "unavailable"
    assert "client boundary" in result["reason"]


@pytest.mark.anyio
async def test_explicit_capabilities_keep_factory_constructor_surface(monkeypatch):
    real_import = __import__("importlib").import_module

    def missing(name: str):
        if name == "agent_framework":
            raise ImportError("fixture package missing")
        return real_import(name)

    monkeypatch.setattr(
        "mas_core.worker_registry.microsoft_agent_framework_adapter.importlib.import_module",
        missing,
    )
    capabilities = {
        "agent_name": "maf-fixture-agent",
        "instructions": "Return a bounded result",
    }

    adapter = MicrosoftAgentFrameworkAdapter(_manifest(), capabilities=capabilities)

    assert adapter.capabilities is not capabilities
    assert isinstance(adapter.capabilities, WorkerCapabilities)
    result = await adapter.send_task(SimpleNamespace(payload={"task": "fixture"}))
    assert result["status"] == "unavailable"


@pytest.mark.asyncio
async def test_canonical_worker_adapter_lifecycle_reports_compatibility_only() -> None:
    adapter = MicrosoftAgentFrameworkAdapter(_manifest())
    assert isinstance(adapter, NativeWorkerAdapter)
    assert adapter.runtime_type == "microsoft_agent_framework"
    assert adapter.worker_id == "maf-fixture"

    health = await adapter.health()
    assert health.healthy is True
    assert health.worker_id == "maf-fixture"

    request = WorkerRunRequest(
        idempotency_key="maf-compatibility-test",
        worker_id="maf-fixture",
        task_type="maf_task",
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
    adapter = MicrosoftAgentFrameworkAdapter(_manifest())

    assert await adapter.health_check() is False
    await adapter.shutdown()
    assert await adapter.health_check() is False


def _initialized_maf_adapter(monkeypatch) -> MicrosoftAgentFrameworkAdapter:
    class FakeAgent:
        def __init__(self, *, name: str, instructions: str) -> None:
            self.name = name
            self.instructions = instructions

        async def run(self, task):
            return {"agent": self.name, "task": task}

        async def close(self):
            pass

    monkeypatch.setitem(sys.modules, "agent_framework", types.SimpleNamespace(Agent=FakeAgent))
    monkeypatch.setattr(
        "mas_core.worker_registry.microsoft_agent_framework_adapter.evaluate_microsoft_agent_framework_compatibility",
        lambda: MAFCompatibilityReport(
            status="ready", package_version="1.13.0", mcp_version="1.27.0"
        ),
    )
    return MicrosoftAgentFrameworkAdapter(_manifest())


@pytest.mark.asyncio
async def test_legacy_shutdown_does_not_close_canonical_lifecycle_pinned(monkeypatch) -> None:
    # Pinned inherited dual-lifecycle boundary: legacy shutdown() never
    # calls base close() (which sets _closed), so canonical health()/start()
    # remain open after legacy shutdown. Bounded because the canonical
    # worker only reports COMPATIBILITY_ONLY.
    adapter = _initialized_maf_adapter(monkeypatch)
    await adapter.initialize()
    assert await adapter.health_check() is True

    await adapter.shutdown()
    assert await adapter.health_check() is False

    health = await adapter.health()
    assert health.healthy is True
    assert health.worker_id == "maf-fixture"

    request = WorkerRunRequest(
        idempotency_key="maf-cross-lifecycle-test",
        worker_id="maf-fixture",
        task_type="maf_task",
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
async def test_canonical_close_does_not_clear_legacy_initialized_pinned(monkeypatch) -> None:
    # Pinned inherited dual-lifecycle boundary: canonical close() sets only
    # _closed and never clears legacy _initialized/_agent, so legacy
    # health_check() stays True while canonical health() reports closed.
    adapter = _initialized_maf_adapter(monkeypatch)
    await adapter.initialize()
    assert await adapter.health_check() is True

    await adapter.close()

    assert (await adapter.health()).healthy is False
    assert await adapter.health_check() is True


def test_create_adapter_factory_constructs_maf_via_capabilities_kwarg() -> None:
    config = AgentConfig.model_construct(
        agent_id="maf-fixture",
        team_id="team-test",
        agent_role="worker",
        agent_secret="secret",
    )

    with pytest.warns(DeprecationWarning, match="create_adapter is deprecated"):
        adapter = create_adapter(_manifest(), config)

    assert isinstance(adapter, MicrosoftAgentFrameworkAdapter)
    assert adapter.runtime_type == "microsoft_agent_framework"
    assert adapter.worker_id == "maf-fixture"
    assert adapter._framework_capabilities["instructions"] == "Return a bounded result"
    assert adapter._framework_capabilities["agent_name"] == "maf-fixture-agent"
