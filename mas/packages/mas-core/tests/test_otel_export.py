"""OTel export boundary: redaction, correlation, telemetry-loss, opt-in.

The native span remains the canonical evidence record.  These tests prove
the OTLP-shaped projection is payload-free and secret-free, preserves
correlation identifiers, is default-off, and that exporter failure or
loss never escapes into the caller path or alters evidence state.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mas_core.memory.storage import AgentStorage
from mas_core.observability.native_spans import build_native_trace_span
from mas_core.observability.otel_export import (
    OTEL_EXPORT_ENABLED_ENV,
    FireAndForgetOtelExporter,
    OtelExportConfig,
    build_otlp_payload,
    export_native_span_safely,
    project_native_span_to_otel,
    project_native_spans_to_otel,
)

START = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
TRACE_HEX = "0123456789abcdef0123456789abcdef"
SPAN_HEX = "0123456789abcdef"
PARENT_HEX = "fedcba9876543210"


def _raw_span(**overrides: Any) -> dict[str, Any]:
    span: dict[str, Any] = {
        "trace_id": TRACE_HEX,
        "span_id": SPAN_HEX,
        "parent_span_id": PARENT_HEX,
        "source_kind": "tool",
        "operation": "clock.now",
        "service": "tool_service",
        "status": "success",
        "started_at": START,
        "ended_at": START + timedelta(milliseconds=12),
        "duration_ms": 12.0,
        "sampled": True,
        "attributes": {"tool": "clock.now", "attempts": 2},
    }
    span.update(overrides)
    return span


def _attributes(span: dict[str, Any]) -> dict[str, Any]:
    return {
        item["key"]: next(iter(item["value"].values()))
        for item in span["attributes"]
    }


class RecordingExporter:
    def __init__(self) -> None:
        self.batches: list[list[dict[str, Any]]] = []

    def export_spans(self, spans) -> None:  # type: ignore[no-untyped-def]
        self.batches.append([dict(span) for span in spans])


class ExplodingExporter:
    def export_spans(self, spans) -> None:  # type: ignore[no-untyped-def]
        raise RuntimeError("backend down sk-live-should-not-leak")


# --- redaction ---------------------------------------------------------


def test_key_sensitive_attributes_never_cross_from_raw_input() -> None:
    span = _raw_span(
        attributes={
            "tool": "clock.now",
            "token": "planted-token-value",
            "password": "planted-password-value",
            "authorization": "planted-auth-value",
            "cookie": "planted-cookie-value",
            "request_body": "planted-body-value",
            "payload": "planted-payload-value",
            "provider_id": "planted-provider-value",
            "correlation_id": "planted-correlation-value",
            "nested": {"x": "planted-nested-value"},
        }
    )
    projected = project_native_span_to_otel(span)
    blob = json.dumps(projected)
    for planted in (
        "planted-token-value",
        "planted-password-value",
        "planted-auth-value",
        "planted-cookie-value",
        "planted-body-value",
        "planted-payload-value",
        "planted-provider-value",
        "planted-correlation-value",
        "planted-nested-value",
        "token",
        "password",
    ):
        assert planted not in blob
    assert _attributes(projected)["tool"] == "clock.now"


def test_secret_shaped_values_drop_even_under_safe_keys() -> None:
    span = _raw_span(
        attributes={
            "tool": "clock.now",
            "api_key": "sk-live-plantedsecretvalue123",
            "note": "Bearer plantedbearerheader999",
            "db_target": "postgres://svc:planteddbpass@db.internal/app",
            "auth_material": "eyJhbGciOiJIUzI1NiJ9.plantedpayloadpart.plantedsignaturepart",
            "pem_like": "-----BEGIN PRIVATE KEY----- planted",
            "inline": "password=plantedinlinevalue",
        }
    )
    projected = project_native_span_to_otel(span)
    blob = json.dumps(projected)
    for planted in (
        "sk-live-plantedsecretvalue123",
        "plantedbearerheader999",
        "planteddbpass",
        "plantedpayloadpart",
        "plantedsignaturepart",
        "plantedinlinevalue",
        "PRIVATE KEY",
    ):
        assert planted not in blob
    attrs = _attributes(projected)
    assert attrs["tool"] == "clock.now"
    for dropped_key in ("api_key", "note", "db_target", "auth_material", "pem_like", "inline"):
        assert dropped_key not in attrs


def test_builder_output_strips_secrets_before_projection() -> None:
    span = build_native_trace_span(
        trace_id=TRACE_HEX,
        span_id=SPAN_HEX,
        source_kind="model",
        operation="llm.chat",
        service="llm_gateway",
        started_at=START,
        attributes={"model": "m1", "token": "planted", "prompt_tokens": 11},
    )
    projected = project_native_span_to_otel(span)
    blob = json.dumps(projected)
    assert "planted" not in blob
    attrs = _attributes(projected)
    assert attrs["model"] == "m1"
    assert attrs["prompt_tokens"] == "11"  # intValue is stringified in OTLP JSON


def test_non_attribute_payload_fields_never_cross() -> None:
    span = _raw_span(
        id="11111111-1111-1111-1111-111111111111",
        retention_until=START + timedelta(days=30),
        payload="planted-raw-payload",
        error_text="planted-error-text",
        schema_version="aiat.native-trace-span.v1",
    )
    projected = project_native_span_to_otel(span)
    blob = json.dumps(projected)
    assert "planted-raw-payload" not in blob
    assert "planted-error-text" not in blob
    assert "11111111-1111-1111-1111-111111111111" not in blob
    assert set(projected) == {
        "traceId",
        "spanId",
        "parentSpanId",
        "traceState",
        "name",
        "kind",
        "startTimeUnixNano",
        "endTimeUnixNano",
        "attributes",
        "status",
        "traceFlags",
    }


# --- correlation & mapping --------------------------------------------


def test_hex_correlation_ids_preserved_top_level() -> None:
    projected = project_native_span_to_otel(
        _raw_span(), project_id="proj-123", company_id="company-9"
    )
    assert projected["traceId"] == TRACE_HEX
    assert projected["spanId"] == SPAN_HEX
    assert projected["parentSpanId"] == PARENT_HEX
    attrs = _attributes(projected)
    assert attrs["aiat.trace_id"] == TRACE_HEX
    assert attrs["aiat.span_id"] == SPAN_HEX
    assert attrs["aiat.parent_span_id"] == PARENT_HEX
    assert attrs["aiat.project_id"] == "proj-123"
    assert attrs["aiat.company_id"] == "company-9"


def test_non_hex_native_ids_preserved_in_attributes() -> None:
    projected = project_native_span_to_otel(
        _raw_span(trace_id="trace-1", span_id="span-1", parent_span_id="span-0")
    )
    assert projected["traceId"] == ""
    assert projected["spanId"] == ""
    assert projected["parentSpanId"] == ""
    attrs = _attributes(projected)
    assert attrs["aiat.trace_id"] == "trace-1"
    assert attrs["aiat.span_id"] == "span-1"
    assert attrs["aiat.parent_span_id"] == "span-0"


def test_project_company_correlation_from_safe_attributes() -> None:
    span = _raw_span(
        attributes={"project_id": "proj-attr-1", "company_id": "co-attr-1"}
    )
    attrs = _attributes(project_native_span_to_otel(span))
    assert attrs["aiat.project_id"] == "proj-attr-1"
    assert attrs["aiat.company_id"] == "co-attr-1"
    # Emitted once, under the aiat.* keys — not duplicated plain.
    assert "project_id" not in attrs
    assert "company_id" not in attrs


def test_explicit_correlation_wins_and_unsafe_correlation_dropped() -> None:
    span = _raw_span(attributes={"project_id": "proj-attr-1"})
    attrs = _attributes(
        project_native_span_to_otel(span, project_id="proj-explicit-1")
    )
    assert attrs["aiat.project_id"] == "proj-explicit-1"

    attrs = _attributes(
        project_native_span_to_otel(
            _raw_span(), project_id="bad id with spaces!", company_id=""
        )
    )
    assert "aiat.project_id" not in attrs
    assert "aiat.company_id" not in attrs


def test_status_kind_and_time_mapping() -> None:
    ok = project_native_span_to_otel(_raw_span(status="success", source_kind="transport"))
    assert ok["status"] == {"code": 1}
    assert ok["kind"] == 2  # SERVER
    assert ok["name"] == "clock.now"
    assert int(ok["endTimeUnixNano"]) - int(ok["startTimeUnixNano"]) == 12_000_000

    failed = project_native_span_to_otel(_raw_span(status="failure", source_kind="tool"))
    assert failed["status"] == {"code": 2}
    assert failed["kind"] == 3  # CLIENT
    assert "message" not in failed["status"]

    unknown = project_native_span_to_otel(
        _raw_span(status="unknown", sampled=False, ended_at=None, duration_ms=5.0)
    )
    assert unknown["status"] == {"code": 0}
    assert unknown["traceFlags"] == "00"
    assert int(unknown["endTimeUnixNano"]) - int(unknown["startTimeUnixNano"]) == 5_000_000


def test_projection_requires_trace_and_span_ids() -> None:
    with pytest.raises(ValueError):
        project_native_span_to_otel({"operation": "x"})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        project_native_span_to_otel(None)  # type: ignore[arg-type]


def test_batch_projection_drops_unprojectable_rows() -> None:
    projected = project_native_spans_to_otel([_raw_span(), {"bad": True}, None])  # type: ignore[list-item]
    assert len(projected) == 1


def test_otlp_payload_shape() -> None:
    payload = build_otlp_payload([_raw_span()])
    resource_span = payload["resourceSpans"][0]
    assert resource_span["resource"]["attributes"] == [
        {"key": "service.name", "value": {"stringValue": "tool_service"}}
    ]
    scope_span = resource_span["scopeSpans"][0]
    assert scope_span["scope"] == {"name": "aiat.native-spans", "version": "1"}
    assert scope_span["spans"][0]["traceId"] == TRACE_HEX


# --- opt-in default off -------------------------------------------------


def test_default_config_is_disabled_and_never_calls_exporter() -> None:
    recorder = RecordingExporter()
    config = OtelExportConfig()  # exporter=None, enabled=False
    assert config.enabled is False
    assert config.active is False

    result = export_native_span_safely(_raw_span(), config=config)
    assert result.status == "disabled"
    assert recorder.batches == []

    wrapper = FireAndForgetOtelExporter(OtelExportConfig(exporter=recorder))
    result = wrapper.export_native_span(_raw_span())
    assert result.status == "disabled"
    assert recorder.batches == []
    assert wrapper.dropped_count == 1


def test_no_exporter_supplied_stays_disabled_even_when_enabled() -> None:
    result = export_native_span_safely(
        _raw_span(), config=OtelExportConfig(enabled=True)
    )
    assert result.status == "disabled"
    result = export_native_span_safely(_raw_span())
    assert result.status == "disabled"


def test_from_env_opt_in_parsing_default_off() -> None:
    assert OtelExportConfig.from_env({}).enabled is False
    assert OtelExportConfig.from_env({"OTEL_SDK_DISABLED": "false"}).enabled is False
    assert (
        OtelExportConfig.from_env({OTEL_EXPORT_ENABLED_ENV: "true"}).enabled
        is True
    )
    assert (
        OtelExportConfig.from_env({OTEL_EXPORT_ENABLED_ENV: "1"}).enabled is True
    )
    assert (
        OtelExportConfig.from_env({OTEL_EXPORT_ENABLED_ENV: "off"}).enabled
        is False
    )
    # Env alone constructs no exporter.
    assert OtelExportConfig.from_env({OTEL_EXPORT_ENABLED_ENV: "true"}).exporter is None


def test_enabled_with_exporter_exports_projected_span() -> None:
    recorder = RecordingExporter()
    wrapper = FireAndForgetOtelExporter(
        OtelExportConfig(enabled=True, exporter=recorder)
    )
    result = wrapper.export_native_span(
        _raw_span(), project_id="proj-1", company_id="co-1"
    )
    assert result.status == "exported"
    assert result.span_count == 1
    assert wrapper.exported_count == 1
    sent = recorder.batches[0][0]
    assert sent["traceId"] == TRACE_HEX
    assert _attributes(sent)["aiat.project_id"] == "proj-1"


# --- telemetry loss -----------------------------------------------------


def test_exporter_exception_never_escapes_and_evidence_unchanged() -> None:
    # Fake canonical evidence store: the caller persists first, then
    # attempts the fire-and-forget export on the same path.
    evidence: dict[str, Any] = {"row": _raw_span()}
    before = copy.deepcopy(evidence)

    def caller_path() -> str:
        result = export_native_span_safely(_raw_span(), ExplodingExporter())
        evidence["export_attempted"] = True  # caller keeps running
        return result.status

    status = caller_path()  # must not raise
    assert status == "failed"
    assert evidence["row"] == before["row"]

    result = export_native_span_safely(_raw_span(), ExplodingExporter())
    assert result.error_type == "RuntimeError"
    assert "sk-live" not in str(result)  # exception message never surfaced
    assert "backend down" not in str(result)


def test_malformed_span_dropped_without_calling_exporter() -> None:
    recorder = RecordingExporter()
    wrapper = FireAndForgetOtelExporter(
        OtelExportConfig(enabled=True, exporter=recorder)
    )
    result = wrapper.export_native_span({"operation": "x"})  # type: ignore[arg-type]
    assert result.status == "dropped"
    assert recorder.batches == []
    assert wrapper.dropped_count == 1

    result = wrapper.export_native_span(None)  # type: ignore[arg-type]
    assert result.status == "dropped"


def test_silent_drop_exporter_is_harmless_to_caller() -> None:
    class DroppingExporter:
        def export_spans(self, spans) -> None:  # type: ignore[no-untyped-def]
            return None  # silently loses telemetry

    evidence = [_raw_span()]
    result = export_native_span_safely(evidence[0], DroppingExporter())
    assert result.status == "exported"  # boundary succeeded; loss is contained
    assert len(evidence) == 1


def test_wrapper_counts_failures() -> None:
    wrapper = FireAndForgetOtelExporter(
        OtelExportConfig(enabled=True, exporter=ExplodingExporter())
    )
    result = wrapper.export_native_spans([_raw_span(), _raw_span()])
    assert result.status == "failed"
    assert result.span_count == 2
    assert wrapper.failed_count == 2
    assert wrapper.exported_count == 0


# --- storage wiring (post-commit hook in AgentStorage) ----------------------


def _make_storage_with_mock_engine(
    **kwargs: Any,
) -> tuple[AgentStorage, MagicMock, AsyncMock]:
    """Real AgentStorage (real ``__init__``/config seam) over a mock engine."""

    storage = AgentStorage(
        "postgresql+asyncpg://test:test@localhost/test", **kwargs
    )
    engine = MagicMock()
    conn = AsyncMock()
    conn.execute = AsyncMock()
    begin_cm = AsyncMock()
    begin_cm.__aenter__ = AsyncMock(return_value=conn)
    begin_cm.__aexit__ = AsyncMock(return_value=False)
    engine.begin.return_value = begin_cm
    storage._engine = engine
    return storage, engine, conn


async def _create_storage_span(storage: AgentStorage) -> dict[str, Any]:
    return await storage.create_native_trace_span(
        trace_id=TRACE_HEX,
        span_id=SPAN_HEX,
        source_kind="tool",
        operation="clock.now",
        service="tool_service",
        status="success",
        duration_ms=12,
        started_at=START,
        ended_at=START + timedelta(milliseconds=12),
        attributes={"tool": "clock.now", "project_id": "proj-1"},
    )


@pytest.mark.asyncio
async def test_storage_export_disabled_by_default_makes_zero_sink_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(OTEL_EXPORT_ENABLED_ENV, raising=False)
    recorder = RecordingExporter()
    # Env unset + spy injected through the config seam: gate stays off.
    config = OtelExportConfig.from_env({}, exporter=recorder)
    assert config.enabled is False
    storage, _engine, conn = _make_storage_with_mock_engine(
        otel_export_config=config
    )

    # A default-constructed storage (no config seam) is likewise off.
    default_storage, _default_engine, _default_conn = (
        _make_storage_with_mock_engine()
    )
    assert default_storage._get_otel_exporter().config.enabled is False
    assert default_storage._get_otel_exporter().config.exporter is None

    span = await _create_storage_span(storage)
    assert span["trace_id"] == TRACE_HEX
    assert span["span_id"] == SPAN_HEX
    assert span["attributes_json"] == {"tool": "clock.now", "project_id": "proj-1"}
    assert conn.execute.await_count == 1
    assert recorder.batches == []


@pytest.mark.asyncio
async def test_storage_enabled_spy_receives_persisted_span_after_commit() -> None:
    events: list[str] = []

    class _OrderRecordingExporter(RecordingExporter):
        def export_spans(self, spans) -> None:  # type: ignore[no-untyped-def]
            events.append("export")
            super().export_spans(spans)

    ordered_recorder = _OrderRecordingExporter()
    storage, _engine, conn = _make_storage_with_mock_engine(
        otel_export_config=OtelExportConfig(
            enabled=True, exporter=ordered_recorder
        )
    )

    async def _insert(*args: Any, **kwargs: Any) -> None:
        events.append("insert")

    async def _commit(*args: Any, **kwargs: Any) -> bool:
        events.append("commit")
        return False

    conn.execute = AsyncMock(side_effect=_insert)
    # ``begin()`` exiting is the commit point for the evidence transaction.
    _engine.begin.return_value.__aexit__ = AsyncMock(side_effect=_commit)

    span = await _create_storage_span(storage)

    # Export ran strictly after the transaction committed, never inside it.
    assert events == ["insert", "commit", "export"]
    assert len(ordered_recorder.batches) == 1
    assert len(ordered_recorder.batches[0]) == 1
    sent = ordered_recorder.batches[0][0]
    expected = project_native_span_to_otel(
        {**span, "attributes": span["attributes_json"]}
    )
    assert sent == expected
    assert sent["traceId"] == TRACE_HEX
    assert sent["spanId"] == SPAN_HEX
    assert sent["name"] == "clock.now"
    assert _attributes(sent)["aiat.project_id"] == "proj-1"


@pytest.mark.asyncio
async def test_storage_exploding_sink_leaves_row_and_caller_unaffected() -> None:
    storage, _engine, conn = _make_storage_with_mock_engine(
        otel_export_config=OtelExportConfig(
            enabled=True, exporter=ExplodingExporter()
        )
    )

    span = await _create_storage_span(storage)  # must not raise

    assert conn.execute.await_count == 1
    assert span["trace_id"] == TRACE_HEX
    assert span["span_id"] == SPAN_HEX
    assert span["attributes_json"] == {"tool": "clock.now", "project_id": "proj-1"}
    assert "sk-live" not in json.dumps(span, default=str)
