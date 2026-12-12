"""OTLP-shaped, opt-in export projection for native trace spans.

This is a *lossy projection boundary*, not a second span authority.  The
native span (see :mod:`mas_core.observability.native_spans`) remains the
canonical, durable evidence record; projecting it to OpenTelemetry-shaped
data must never change evidence/audit rows, and losing telemetry must never
fail the caller.  Export is therefore default-off, behind an explicit
config object, and fire-and-forget: every failure is contained here and
reported only as a bounded result (status + exception type name, never the
exception message, which may itself carry sensitive data).

No OpenTelemetry SDK is required or constructed by this module.  Spans are
projected to plain dicts in OTLP/JSON shape behind the small
:class:`OtelSpanExporter` protocol, so a real SDK adapter can be supplied
by the caller later without touching projection sites.

Redaction reuses the native-span attribute filter
(:func:`mas_core.observability.native_spans._safe_attributes`) instead of
inventing a second key-based redactor, and adds a conservative
value-level scrub at this boundary so secret-shaped values planted under
innocuous keys in raw (non-builder) input still never cross.  Only scalar
attributes surviving both checks, bounded `operation`/`service`, and the
correlation identifiers below are emitted.  Request/tool payloads, error
text, retention metadata, and the native record UUID are never copied.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol, runtime_checkable

from mas_core.observability.native_spans import NativeTraceSpan, _safe_attributes

OTEL_EXPORT_SCHEMA = "aiat.otel-export.v1"
OTEL_SCOPE_NAME = "aiat.native-spans"
OTEL_EXPORT_ENABLED_ENV = "AIAT_OTEL_EXPORT_ENABLED"

# OTLP Span.SpanKind (proto enum numbers).
_SPAN_KIND_UNSPECIFIED = 0
_SPAN_KIND_INTERNAL = 1
_SPAN_KIND_SERVER = 2
_SPAN_KIND_CLIENT = 3
_SPAN_KIND_BY_SOURCE_KIND = {
    "transport": _SPAN_KIND_SERVER,
    "model": _SPAN_KIND_CLIENT,
    "tool": _SPAN_KIND_CLIENT,
    "integration": _SPAN_KIND_CLIENT,
    "mail": _SPAN_KIND_INTERNAL,
    "audit": _SPAN_KIND_INTERNAL,
    "worker": _SPAN_KIND_INTERNAL,
}
# OTLP Status.StatusCode (proto enum numbers).
_STATUS_CODE_UNSET = 0
_STATUS_CODE_OK = 1
_STATUS_CODE_ERROR = 2
_STATUS_CODE_BY_NATIVE_STATUS = {
    "success": _STATUS_CODE_OK,
    "failure": _STATUS_CODE_ERROR,
    "unknown": _STATUS_CODE_UNSET,
}

_TRACE_ID_HEX_RE = re.compile(r"^[0-9a-f]{32}$")
_SPAN_ID_HEX_RE = re.compile(r"^[0-9a-f]{16}$")
_CORRELATION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")

# Conservative value-level scrub: a value matching any of these well-known
# secret shapes is dropped wholesale, even under a non-sensitive key.  This
# complements (does not replace) the reused key-based `_safe_attributes`.
_SECRET_SHAPED_VALUE_RES = (
    re.compile(r"sk-(?:live|test|proj|antapi)?[-_]?[A-Za-z0-9_-]{8,}", re.IGNORECASE),
    re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{8,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{8,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[bpars]-[A-Za-z0-9-]{8,}"),
    re.compile(r"Bearer\s+\S{8,}", re.IGNORECASE),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    re.compile(
        r"(?:password|passwd|secret|api[_-]?key|access[_-]?token|client[_-]?secret)\s*[:=]\s*\S+",
        re.IGNORECASE,
    ),
    re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@"),
)

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_CORRELATION_ATTRIBUTE_KEYS = ("project_id", "company_id")

ExportStatus = Literal["disabled", "exported", "failed", "dropped"]


@runtime_checkable
class OtelSpanExporter(Protocol):
    """Sink for OTLP-shaped span dicts produced by this module.

    Implementations (e.g. a future OpenTelemetry SDK adapter) own any
    queuing, bounding, and network behaviour; this module only guarantees
    that exceptions they raise never escape the export boundary.
    """

    def export_spans(self, spans: Sequence[Mapping[str, Any]]) -> None:
        """Export already-projected OTLP-shaped span dicts. May raise."""
        ...


@dataclass(frozen=True)
class OtelExportConfig:
    """Explicit opt-in gate for OTel export.  Default: fully disabled.

    ``enabled=False`` (the default) means no exporter is ever invoked,
    even if one is supplied.  Enabled without a supplied exporter is also
    inert: this module constructs no SDK exporter on its own.  A real
    exporter object is injected by the caller via ``exporter=``.
    """

    enabled: bool = False
    exporter: OtelSpanExporter | None = field(
        default=None, repr=False, compare=False
    )

    @property
    def active(self) -> bool:
        """True only when explicitly enabled *and* an exporter is supplied."""

        return bool(self.enabled and self.exporter is not None)

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        exporter: OtelSpanExporter | None = None,
    ) -> OtelExportConfig:
        """Build config from ``AIAT_OTEL_EXPORT_ENABLED`` (default off).

        Truthy values are ``1``/``true``/``yes``/``on`` (case-insensitive).
        The environment alone never constructs an exporter; the caller
        still injects one via ``exporter=``.
        """

        env = os.environ if environ is None else environ
        raw = str(env.get(OTEL_EXPORT_ENABLED_ENV, "")).strip().lower()
        return cls(enabled=raw in {"1", "true", "yes", "on"}, exporter=exporter)


@dataclass(frozen=True)
class OtelExportResult:
    """Bounded outcome of one fire-and-forget export attempt.

    Carries only the status, the projected span count, and the exception
    *type name* on failure — never the exception message.
    """

    status: ExportStatus
    span_count: int = 0
    error_type: str | None = None


def _is_secret_shaped_value(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    return any(pattern.search(value) for pattern in _SECRET_SHAPED_VALUE_RES)


def _bounded_text(value: Any, *, max_length: int) -> str:
    return str(value or "").strip()[:max_length]


def _correlation_id(value: Any) -> str | None:
    text = _bounded_text(value, max_length=128)
    if not text or _CORRELATION_ID_RE.fullmatch(text) is None:
        return None
    if _is_secret_shaped_value(text):
        return None
    return text


def _span_field(span: Any, name: str) -> Any:
    if isinstance(span, Mapping):
        return span.get(name)
    return getattr(span, name, None)


def _parse_datetime(value: Any) -> datetime | None:
    candidate = value if isinstance(value, datetime) else None
    if candidate is None and isinstance(value, str) and value.strip():
        try:
            candidate = datetime.fromisoformat(
                value.strip().replace("Z", "+00:00")
            )
        except ValueError:
            candidate = None
    if candidate is None:
        return None
    if candidate.tzinfo is None:
        return candidate.replace(tzinfo=UTC)
    return candidate.astimezone(UTC)


def _unix_nano(moment: datetime) -> int:
    delta = moment - _EPOCH
    return (
        (delta.days * 86_400 + delta.seconds) * 1_000_000_000
        + delta.microseconds * 1_000
    )


def _duration_ms(value: Any) -> float:
    try:
        duration = float(value)
    except (TypeError, ValueError):
        return 0.0
    if duration != duration or abs(duration) == float("inf") or duration < 0:
        return 0.0
    return min(duration, 86_400_000.0)


def _otlp_attribute_value(value: bool | float | int | str) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": value}


def _project_attributes(
    span: Any,
    *,
    project_id: str | None,
    company_id: str | None,
) -> list[dict[str, Any]]:
    raw_attributes = _span_field(span, "attributes")
    safe = (
        _safe_attributes(raw_attributes)
        if isinstance(raw_attributes, Mapping)
        else {}
    )
    attributes: dict[str, bool | float | int | str] = {}
    for key, value in safe.items():
        if key in _CORRELATION_ATTRIBUTE_KEYS:
            continue  # re-emitted below under the aiat.* correlation keys
        if _is_secret_shaped_value(value):
            continue
        attributes[key] = value

    trace_id = _bounded_text(_span_field(span, "trace_id"), max_length=128)
    span_id = _bounded_text(_span_field(span, "span_id"), max_length=128)
    parent_span_id = _bounded_text(
        _span_field(span, "parent_span_id"), max_length=128
    )
    if trace_id:
        attributes["aiat.trace_id"] = trace_id
    if span_id:
        attributes["aiat.span_id"] = span_id
    if parent_span_id:
        attributes["aiat.parent_span_id"] = parent_span_id

    source_kind = _bounded_text(
        _span_field(span, "source_kind"), max_length=32
    ).lower()
    if source_kind:
        attributes["aiat.source_kind"] = source_kind
    native_status = _bounded_text(
        _span_field(span, "status"), max_length=32
    ).lower()
    if native_status:
        attributes["aiat.status"] = native_status

    # Correlation: explicit arguments win, then safe span attributes,
    # then None (the attribute is simply omitted, never fabricated).
    correlation = {
        "aiat.project_id": _correlation_id(project_id)
        or _correlation_id(safe.get("project_id")),
        "aiat.company_id": _correlation_id(company_id)
        or _correlation_id(safe.get("company_id")),
    }
    for key, value in correlation.items():
        if value is not None:
            attributes[key] = value

    return [
        {"key": key, "value": _otlp_attribute_value(attributes[key])}
        for key in sorted(attributes)
    ]


def project_native_span_to_otel(
    span: NativeTraceSpan | Mapping[str, Any],
    *,
    project_id: str | None = None,
    company_id: str | None = None,
) -> dict[str, Any]:
    """Project one native span to a lossy OTLP/JSON-shaped span dict.

    Accepts a :class:`NativeTraceSpan` or a plain mapping (e.g. the dict
    returned by ``build_native_trace_span``).  Raises ``ValueError`` when
    the trace or span identifier is missing — callers on a live path
    should use :func:`export_native_span_safely`, which contains that.

    Lossy by design: top-level ``traceId``/``spanId``/``parentSpanId``
    carry the identifiers only when they are valid OTel hex (32/16
    lowercase hex); non-hex native identifiers are preserved verbatim in
    the ``aiat.trace_id``/``aiat.span_id``/``aiat.parent_span_id``
    attributes so correlation is never lost.  No payloads, error text,
    nested attributes, or retention/record metadata cross the boundary.
    """

    trace_id = _bounded_text(_span_field(span, "trace_id"), max_length=128)
    span_id = _bounded_text(_span_field(span, "span_id"), max_length=128)
    if not trace_id or not span_id:
        raise ValueError("native span requires trace_id and span_id")

    parent_span_id = _bounded_text(
        _span_field(span, "parent_span_id"), max_length=128
    )
    operation = _bounded_text(_span_field(span, "operation"), max_length=160)
    source_kind = _bounded_text(
        _span_field(span, "source_kind"), max_length=32
    ).lower()
    native_status = _bounded_text(
        _span_field(span, "status"), max_length=32
    ).lower()

    started_at = _parse_datetime(_span_field(span, "started_at")) or _parse_datetime(
        _span_field(span, "created_at")
    )
    ended_at = _parse_datetime(_span_field(span, "ended_at"))
    duration_ms = _duration_ms(_span_field(span, "duration_ms"))
    if started_at is None:
        start_nano = 0
        end_nano = 0
    else:
        if ended_at is None and duration_ms > 0:
            ended_at = started_at + timedelta(milliseconds=duration_ms)
        start_nano = _unix_nano(started_at)
        end_nano = _unix_nano(ended_at) if ended_at is not None else start_nano
        if end_nano < start_nano:
            end_nano = start_nano

    return {
        "traceId": trace_id.lower()
        if _TRACE_ID_HEX_RE.fullmatch(trace_id.lower())
        else "",
        "spanId": span_id.lower()
        if _SPAN_ID_HEX_RE.fullmatch(span_id.lower())
        else "",
        "parentSpanId": parent_span_id.lower()
        if parent_span_id and _SPAN_ID_HEX_RE.fullmatch(parent_span_id.lower())
        else "",
        "traceState": "",
        "name": operation or "unknown",
        "kind": _SPAN_KIND_BY_SOURCE_KIND.get(
            source_kind, _SPAN_KIND_INTERNAL
        ),
        "startTimeUnixNano": str(start_nano),
        "endTimeUnixNano": str(end_nano),
        "attributes": _project_attributes(
            span, project_id=project_id, company_id=company_id
        ),
        "status": {
            "code": _STATUS_CODE_BY_NATIVE_STATUS.get(
                native_status, _STATUS_CODE_UNSET
            )
        },
        "traceFlags": "00" if _span_field(span, "sampled") is False else "01",
    }


def project_native_spans_to_otel(
    spans: Sequence[NativeTraceSpan | Mapping[str, Any]],
    *,
    project_id: str | None = None,
    company_id: str | None = None,
) -> list[dict[str, Any]]:
    """Project a sequence of native spans; unprojectable rows are dropped."""

    projected: list[dict[str, Any]] = []
    for span in spans or []:
        try:
            projected.append(
                project_native_span_to_otel(
                    span, project_id=project_id, company_id=company_id
                )
            )
        except Exception:  # noqa: BLE001 - projection must never fail a batch
            continue
    return projected


def build_otlp_payload(
    spans: Sequence[NativeTraceSpan | Mapping[str, Any]],
    *,
    project_id: str | None = None,
    company_id: str | None = None,
    resource_service_name: str | None = None,
) -> dict[str, Any]:
    """Wrap projected spans in an OTLP/JSON ``resourceSpans`` payload."""

    service = _bounded_text(resource_service_name, max_length=96)
    if not service:
        for span in spans or []:
            service = _bounded_text(_span_field(span, "service"), max_length=96)
            if service:
                break
    projected = project_native_spans_to_otel(
        spans, project_id=project_id, company_id=company_id
    )
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {
                            "key": "service.name",
                            "value": {"stringValue": service or "aiat"},
                        }
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": OTEL_SCOPE_NAME, "version": "1"},
                        "spans": projected,
                    }
                ],
            }
        ]
    }


class FireAndForgetOtelExporter:
    """Opt-in, exception-isolating exporter over an injected sink.

    Wraps one :class:`OtelSpanExporter` plus its :class:`OtelExportConfig`
    gate.  Every call returns an :class:`OtelExportResult` and never
    raises: exporter exceptions, malformed spans, and a disabled config
    are counted (``failed``/``dropped``/``exported``) and otherwise
    ignored, so telemetry loss can never alter the caller's path or any
    canonical evidence/audit state.
    """

    def __init__(self, config: OtelExportConfig) -> None:
        self._config = config
        self.exported_count = 0
        self.failed_count = 0
        self.dropped_count = 0

    @property
    def config(self) -> OtelExportConfig:
        return self._config

    def export_native_span(
        self,
        span: NativeTraceSpan | Mapping[str, Any],
        *,
        project_id: str | None = None,
        company_id: str | None = None,
    ) -> OtelExportResult:
        return self._export([span], project_id=project_id, company_id=company_id)

    def export_native_spans(
        self,
        spans: Sequence[NativeTraceSpan | Mapping[str, Any]],
        *,
        project_id: str | None = None,
        company_id: str | None = None,
    ) -> OtelExportResult:
        return self._export(
            list(spans or []), project_id=project_id, company_id=company_id
        )

    def _export(
        self,
        spans: Sequence[NativeTraceSpan | Mapping[str, Any]],
        *,
        project_id: str | None,
        company_id: str | None,
    ) -> OtelExportResult:
        exporter = self._config.exporter
        if not self._config.enabled or exporter is None:
            self.dropped_count += len(spans)
            return OtelExportResult(status="disabled")
        try:
            projected = project_native_spans_to_otel(
                spans, project_id=project_id, company_id=company_id
            )
        except Exception as exc:  # noqa: BLE001 - boundary must not raise
            self.failed_count += 1
            return OtelExportResult(
                status="failed", error_type=type(exc).__name__
            )
        if not projected:
            self.dropped_count += len(spans)
            return OtelExportResult(status="dropped")
        try:
            exporter.export_spans(projected)
        except Exception as exc:  # noqa: BLE001 - telemetry loss is not fatal
            self.failed_count += len(projected)
            return OtelExportResult(
                status="failed",
                span_count=len(projected),
                error_type=type(exc).__name__,
            )
        self.exported_count += len(projected)
        return OtelExportResult(status="exported", span_count=len(projected))


def export_native_span_safely(
    span: NativeTraceSpan | Mapping[str, Any],
    exporter: OtelSpanExporter | None = None,
    *,
    config: OtelExportConfig | None = None,
    project_id: str | None = None,
    company_id: str | None = None,
) -> OtelExportResult:
    """Fire-and-forget export of one span; never raises.

    Disabled unless ``config.enabled`` is true *and* an exporter is
    supplied (via ``config`` or the ``exporter`` argument).  On any
    failure the result reports ``failed``/``dropped`` and the caller —
    including any canonical evidence write it already made — is
    unaffected.
    """

    if config is None:
        # A bare exporter argument is an explicit opt-in by construction;
        # no exporter at all stays disabled.
        effective = OtelExportConfig(
            enabled=exporter is not None, exporter=exporter
        )
    else:
        effective = config
    return FireAndForgetOtelExporter(effective).export_native_span(
        span, project_id=project_id, company_id=company_id
    )


__all__ = [
    "OTEL_EXPORT_ENABLED_ENV",
    "OTEL_EXPORT_SCHEMA",
    "OTEL_SCOPE_NAME",
    "FireAndForgetOtelExporter",
    "OtelExportConfig",
    "OtelExportResult",
    "OtelSpanExporter",
    "build_otlp_payload",
    "export_native_span_safely",
    "project_native_span_to_otel",
    "project_native_spans_to_otel",
]
