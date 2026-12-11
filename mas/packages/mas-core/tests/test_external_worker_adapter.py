"""Focused tests for the generic external-worker router boundary."""

from __future__ import annotations

import warnings
from pathlib import Path
from types import SimpleNamespace

import pytest

from mas_core.agent_runtime.config import AgentConfig
from mas_core.protocols.worker_manifest import WorkerManifest
from mas_core.worker_registry.adapter_factory import (
    ExternalWorkerAdapter,
    ForkedWorkerAdapter,
    _load_external_class,
    create_adapter,
)


def _manifest(mode: str = "wrapper", entrypoint: str = "ExternalWorker") -> WorkerManifest:
    return WorkerManifest.model_validate(
        {
            "metadata": {
                "id": "external-test-worker",
                "name": "External Test Worker",
                "evaluation_status": "approved",
            },
            "integration": {
                "adapter_entrypoint": entrypoint,
                "isolation_mode": mode,
                "wrapper_config": {},
            },
            "runtime_tier": "external",
        }
    )


def _config() -> AgentConfig:
    return AgentConfig.model_construct(
        agent_id="external-test-worker",
        team_id="team-test",
        agent_role="worker",
        agent_secret="secret",
    )


class _ExternalWorker:
    def __init__(self, **_: object) -> None:
        pass


def _external_adapter(**kwargs: object) -> ExternalWorkerAdapter:
    with pytest.warns(DeprecationWarning, match="ExternalWorkerAdapter is deprecated"):
        return ExternalWorkerAdapter(
            manifest=_manifest(),
            config=_config(),
            external_class=_ExternalWorker,
            mirror_path=SimpleNamespace(),  # type: ignore[arg-type]
            **kwargs,
        )


@pytest.mark.asyncio
async def test_external_adapter_publishes_through_injected_router() -> None:
    published: list[object] = []

    class Router:
        async def publish(self, envelope: object) -> str:
            published.append(envelope)
            return "stream-entry-1"

    adapter = _external_adapter(router=Router())
    envelope = object()

    assert await adapter.publish(envelope) == "stream-entry-1"
    assert published == [envelope]


@pytest.mark.asyncio
async def test_external_adapter_fails_closed_without_router() -> None:
    adapter = _external_adapter()

    with pytest.raises(RuntimeError, match="requires a router"):
        await adapter.publish(object())


@pytest.mark.asyncio
async def test_external_adapter_rejects_non_string_router_result() -> None:
    class Router:
        async def publish(self, _: object) -> int:
            return 7

    adapter = _external_adapter(router=Router())

    with pytest.raises(RuntimeError, match="non-string entry id"):
        await adapter.publish(object())


def test_forked_adapter_warns_on_construction(tmp_path: Path) -> None:
    with pytest.warns(DeprecationWarning, match="ForkedWorkerAdapter is deprecated"):
        adapter = ForkedWorkerAdapter(
            manifest=_manifest(mode="fork"),
            config=_config(),
            external_class=_ExternalWorker,
            mirror_path=tmp_path,
            patch_config={},
        )
    assert isinstance(adapter, ExternalWorkerAdapter)


def test_load_external_class_warns_and_loads(tmp_path: Path) -> None:
    (tmp_path / "extmod.py").write_text(
        "class ExternalWorker:\n    def __init__(self, **kwargs):\n        pass\n",
        encoding="utf-8",
    )
    with pytest.warns(DeprecationWarning, match="_load_external_class is deprecated"):
        cls = _load_external_class("extmod.ExternalWorker", tmp_path)
    assert cls.__name__ == "ExternalWorker"


def test_create_adapter_wrapper_warns_and_still_constructs(tmp_path: Path) -> None:
    (tmp_path / "extmod.py").write_text(
        "class ExternalWorker:\n    def __init__(self, **kwargs):\n        pass\n",
        encoding="utf-8",
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        adapter = create_adapter(
            _manifest(entrypoint="extmod.ExternalWorker"),
            _config(),
            mirror_path=tmp_path,
        )

    # No behavior change during the deprecation window: wrapper mode constructs.
    assert isinstance(adapter, ExternalWorkerAdapter)
    messages = [str(item.message) for item in caught if issubclass(item.category, DeprecationWarning)]
    assert any("create_adapter is deprecated" in m and "zero-caller AST" in m for m in messages)
    assert any("_load_external_class is deprecated" in m for m in messages)
    assert any("ExternalWorkerAdapter is deprecated" in m for m in messages)
