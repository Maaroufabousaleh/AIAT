"""Governed candidate certification pins the builtin worker's profile model.

Normal dispatch resolves the worker's Model Profile into the request and
the builtin adapter takes ``llm_model`` from it. Certification must do the
same: the process execution-config snapshot carries no ``default_model``,
so an unpinned probe silently ran on the gateway ``auto`` route.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from mas_core.agent_runtime.worker import WorkerAgent
from mas_core.worker_contract import ConformanceRunner

PINNED_MODEL = "omniroute-coding"
PROFILE_ID = "profile-coding"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _profile_row() -> dict[str, Any]:
    return {
        "logical_profile_id": PROFILE_ID,
        "purpose": "coding",
        "status": "approved",
        "approved_provider_ids": ["litellm"],
        "required_capabilities": [],
        "fallback_profile_ids": [],
        "owner": "aiat",
        "versions": [
            {
                "version": "v1",
                "provider_id": "litellm",
                "exact_model_id": PINNED_MODEL,
                "status": "approved",
                "capabilities": [],
                "constraints_json": {},
            }
        ],
    }


class _Storage:
    def __init__(self, row: dict[str, Any] | None) -> None:
        self._row = row

    async def get_model_profile(self, profile_id: str) -> dict[str, Any] | None:
        assert profile_id == PROFILE_ID
        return self._row


def _candidate() -> Any:
    return SimpleNamespace(
        adapter=SimpleNamespace(transport_type="process"),
        bundle=SimpleNamespace(verified_capabilities=None),
    )


def _worker(*, model_profile_id: str | None) -> dict[str, Any]:
    worker: dict[str, Any] = {
        "id": uuid4(),
        "adapter_config": {
            "entrypoint": "WorkerAgent",
            "default_model": "auto",
            "llm_model": "auto",
        },
        "sandbox_profile": None,
    }
    if model_profile_id is not None:
        worker["model_profile_id"] = model_profile_id
    return worker


def _capture_think(seen: list[str]) -> Any:
    async def fake_think(self: Any, messages: Any = None, tools: Any = None, **kwargs: Any) -> Any:
        seen.append(str(self.config.llm_model))
        return [{"role": "assistant", "content": "ok"}]

    return fake_think


@pytest.mark.anyio
async def test_builtin_candidate_build_pins_profile_model_for_conformance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import orchestrator_api.main as main

    monkeypatch.delenv("TOOL_SERVICE_URL", raising=False)
    seen: list[str] = []
    monkeypatch.setattr(WorkerAgent, "think", _capture_think(seen))

    adapter, resolved, snapshot, transport = await main._build_governed_candidate_adapter(
        _Storage(_profile_row()),  # type: ignore[arg-type]
        worker=_worker(model_profile_id=PROFILE_ID),
        candidate=_candidate(),
    )
    try:
        assert transport == "process"
        assert resolved is not None
        assert resolved.profile_id == PROFILE_ID
        assert resolved.exact_model_id == PINNED_MODEL
        # The pin travels on the request, not the execution-config snapshot:
        # the process allowlist still carries no model key.
        assert "default_model" not in snapshot["config"]
        assert "llm_model" not in snapshot["config"]

        report = await ConformanceRunner(timeout_seconds=10.0).run(
            adapter,
            worker_id="builtin-pin-worker",
            resolved_model_profile=resolved,
        )
    finally:
        await adapter.close()

    assert report.passed
    assert seen == [PINNED_MODEL]


@pytest.mark.anyio
async def test_builtin_candidate_without_profile_falls_back_to_auto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import orchestrator_api.main as main

    monkeypatch.delenv("TOOL_SERVICE_URL", raising=False)
    seen: list[str] = []
    monkeypatch.setattr(WorkerAgent, "think", _capture_think(seen))

    adapter, resolved, _snapshot, _transport = await main._build_governed_candidate_adapter(
        _Storage(None),  # type: ignore[arg-type]
        worker=_worker(model_profile_id=None),
        candidate=_candidate(),
    )
    try:
        assert resolved is None
        report = await ConformanceRunner(timeout_seconds=10.0).run(
            adapter,
            worker_id="builtin-unpinned-worker",
            resolved_model_profile=resolved,
        )
    finally:
        await adapter.close()

    assert report.passed
    assert seen == ["auto"]


@pytest.mark.anyio
async def test_builtin_candidate_with_missing_profile_row_is_rejected() -> None:
    import orchestrator_api.main as main

    with pytest.raises(ValueError, match="persisted Model Profile"):
        await main._build_governed_candidate_adapter(
            _Storage(None),  # type: ignore[arg-type]
            worker=_worker(model_profile_id=PROFILE_ID),
            candidate=_candidate(),
        )
