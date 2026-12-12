"""Export and verify deterministic AIAT API/protocol contract artifacts.

The orchestrator's OpenAPI document is generated from the running FastAPI
application, canonicalized, and checked against the committed JSON artifact
and its provenance record.  The existing protocol JSON Schema is checked in
the same invocation so API and worker-message contracts cannot drift silently.  The dashboard BFF route inventory
(``schemas/http/dashboard-bff.json``) and the streaming/SSE endpoint
registry (``schemas/http/stream-registry.json``) are regenerated and
checked the same way, so dashboard proxy and stream drift is visible too.

``--write`` is intentionally an explicit developer/release action.  CI runs
the default verification mode and fails when the generated contract changes
without a deliberate artifact/provenance update.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import yaml

MAS_ROOT = Path(__file__).resolve().parents[1]
OPENAPI_PATH = MAS_ROOT / "schemas" / "http" / "orchestrator.openapi.json"
PROVENANCE_PATH = MAS_ROOT / "docs" / "provenance" / "api_contract.yaml"
PROTOCOL_SCHEMA_PATH = MAS_ROOT / "packages" / "mas-core" / "schemas" / "protocol" / "aiat.v1.schema.json"
TYPESCRIPT_PATH = MAS_ROOT / "apps" / "mas-dashboard" / "lib" / "generated" / "orchestrator-api.ts"
PYTHON_SDK_PATH = MAS_ROOT / "packages" / "mas-api-sdk" / "mas_api_sdk" / "generated.py"
BFF_PATH = MAS_ROOT / "schemas" / "http" / "dashboard-bff.json"
STREAM_PATH = MAS_ROOT / "schemas" / "http" / "stream-registry.json"


def _canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode(
        "utf-8"
    )


def _openapi_schema() -> dict[str, Any]:
    from orchestrator_api.main import app

    schema = app.openapi()
    if not isinstance(schema, dict):
        raise TypeError("orchestrator OpenAPI export must be a JSON object")
    return schema


def _protocol_schema() -> dict[str, Any]:
    from mas_core.protocols import protocol_schema_bundle

    bundle = protocol_schema_bundle()
    if not isinstance(bundle, dict):
        raise TypeError("AIAT protocol schema bundle must be a JSON object")
    return bundle


def _int_or(value: Any, fallback: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return fallback


def _provenance_int(
    record: dict[str, Any], key: str, errors: list[str], label: str
) -> int:
    """Parse a provenance integer, reporting bad values instead of raising."""
    raw = record.get(key, -1)
    try:
        return int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        errors.append(f"{label}.{key} is not an integer: {raw!r}")
        return -1


def _read_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a mapping")
    return value


def _verify_artifact(
    path: Path, expected: dict[str, Any], artifact: dict[str, Any] | None = None
) -> list[str]:
    errors: list[str] = []
    if artifact is None:
        try:
            artifact = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return [f"{path}: unable to read JSON artifact: {exc}"]
    if not isinstance(artifact, dict):
        return [f"{path}: JSON artifact must be an object"]
    actual_hash = hashlib.sha256(_canonical_bytes(artifact)).hexdigest()
    if actual_hash != str(expected.get("sha256", "")):
        errors.append(f"{path}: sha256 mismatch (expected {expected.get('sha256')}, got {actual_hash})")
    expected_paths = _provenance_int(expected, "path_count", errors, str(path))
    actual_paths = len(artifact.get("paths") or {})
    if expected_paths != actual_paths:
        errors.append(f"{path}: path_count mismatch (expected {expected_paths}, got {actual_paths})")
    if artifact.get("openapi") != expected.get("openapi_version"):
        errors.append(
            f"{path}: OpenAPI version mismatch (expected {expected.get('openapi_version')}, got {artifact.get('openapi')})"
        )
    return errors


def verify(*, write: bool = False) -> tuple[dict[str, Any], list[str]]:
    openapi = _openapi_schema()
    protocol = _protocol_schema()
    openapi_hash = hashlib.sha256(_canonical_bytes(openapi)).hexdigest()
    protocol_hash = hashlib.sha256(_canonical_bytes(protocol)).hexdigest()

    # --write is atomic across the JSON artifacts: nothing is written
    # until the OpenAPI, BFF, and stream artifacts have all generated.
    pending_writes: list[tuple[Path, bytes]] = []
    if write:
        pending_writes.append(
            (
                OPENAPI_PATH,
                (json.dumps(openapi, indent=2, sort_keys=True) + "\n").encode("utf-8"),
            )
        )

    errors: list[str] = []
    try:
        provenance = _read_yaml(PROVENANCE_PATH)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        provenance = {}
        errors.append(f"API contract provenance could not be read: {exc}")

    if provenance.get("schema_version") != "1":
        errors.append("API contract provenance schema_version must be '1'")
    openapi_record = provenance.get("openapi") or {}
    protocol_record = provenance.get("protocol") or {}
    typescript_record = provenance.get("typescript") or {}
    python_record = provenance.get("python_sdk") or {}
    bff_record = provenance.get("dashboard_bff") or {}
    stream_record = provenance.get("stream_registry") or {}
    if (
        not isinstance(openapi_record, dict)
        or not isinstance(protocol_record, dict)
        or not isinstance(typescript_record, dict)
        or not isinstance(python_record, dict)
        or not isinstance(bff_record, dict)
        or not isinstance(stream_record, dict)
    ):
        errors.append(
            "API contract provenance must contain openapi, protocol, typescript, python_sdk, "
            "dashboard_bff, and stream_registry mappings"
        )
        openapi_record = openapi_record if isinstance(openapi_record, dict) else {}
        protocol_record = protocol_record if isinstance(protocol_record, dict) else {}
        typescript_record = typescript_record if isinstance(typescript_record, dict) else {}
        python_record = python_record if isinstance(python_record, dict) else {}
        bff_record = bff_record if isinstance(bff_record, dict) else {}
        stream_record = stream_record if isinstance(stream_record, dict) else {}

    errors.extend(
        _verify_artifact(OPENAPI_PATH, openapi_record, artifact=openapi if write else None)
    )
    if write:
        checked_openapi = openapi
    else:
        try:
            checked_openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            checked_openapi = None
            errors.append(f"OpenAPI artifact could not be loaded for runtime comparison: {exc}")
    if checked_openapi is not None and checked_openapi != openapi:
        errors.append("checked-in OpenAPI artifact does not match runtime app.openapi()")
    if openapi_record.get("artifact") != str(OPENAPI_PATH.relative_to(MAS_ROOT)):
        errors.append("API contract provenance openapi.artifact does not match the committed artifact")

    protocol_text = PROTOCOL_SCHEMA_PATH.read_bytes() if PROTOCOL_SCHEMA_PATH.exists() else b""
    if not protocol_text:
        errors.append(f"missing protocol schema artifact: {PROTOCOL_SCHEMA_PATH}")
    else:
        try:
            checked_protocol = json.loads(protocol_text)
        except json.JSONDecodeError as exc:
            errors.append(f"protocol schema artifact is invalid JSON: {exc}")
        else:
            if checked_protocol != protocol:
                errors.append("checked-in protocol schema does not match runtime protocol_schema_bundle()")
            checked_hash = hashlib.sha256(_canonical_bytes(checked_protocol)).hexdigest()
            if checked_hash != str(protocol_record.get("sha256", "")):
                errors.append(
                    f"protocol schema sha256 mismatch (expected {protocol_record.get('sha256')}, got {checked_hash})"
                )
    if protocol_record.get("artifact") != str(PROTOCOL_SCHEMA_PATH.relative_to(MAS_ROOT.parent)):
        errors.append("API contract provenance protocol.artifact does not match the protocol schema path")
    if protocol_record.get("protocol_version") != protocol.get("protocol_version"):
        errors.append("API contract provenance protocol_version does not match runtime protocol schema")

    try:
        from generate_typescript_api import generate

        generated_typescript = generate(openapi)
        checked_typescript = TYPESCRIPT_PATH.read_text(encoding="utf-8")
    except (ImportError, OSError, TypeError, ValueError) as exc:
        generated_typescript = ""
        checked_typescript = ""
        errors.append(f"dashboard TypeScript contract could not be generated: {exc}")
    if generated_typescript != checked_typescript:
        errors.append("checked-in dashboard TypeScript contract does not match the OpenAPI artifact")
    typescript_hash = hashlib.sha256(checked_typescript.encode("utf-8")).hexdigest()
    if typescript_hash != str(typescript_record.get("sha256", "")):
        errors.append(
            f"dashboard TypeScript sha256 mismatch (expected {typescript_record.get('sha256')}, got {typescript_hash})"
        )
    if typescript_record.get("artifact") != str(TYPESCRIPT_PATH.relative_to(MAS_ROOT)):
        errors.append("API contract provenance typescript.artifact does not match the generated dashboard file")
    model_count = len((openapi.get("components") or {}).get("schemas") or {})
    operation_count = sum(
        1
        for item in (openapi.get("paths") or {}).values()
        for method in ("delete", "get", "head", "options", "patch", "post", "put", "trace")
        if isinstance(item, dict) and isinstance(item.get(method), dict)
    )
    if _provenance_int(typescript_record, "model_count", errors, "typescript") != model_count:
        errors.append("API contract provenance typescript.model_count does not match OpenAPI")
    if _provenance_int(typescript_record, "operation_count", errors, "typescript") != operation_count:
        errors.append("API contract provenance typescript.operation_count does not match OpenAPI")

    try:
        from generate_python_api import generate as generate_python

        generated_python = generate_python(openapi)
        checked_python = PYTHON_SDK_PATH.read_text(encoding="utf-8")
    except (ImportError, OSError, TypeError, ValueError) as exc:
        generated_python = ""
        checked_python = ""
        errors.append(f"Python SDK contract could not be generated: {exc}")
    if generated_python != checked_python:
        errors.append("checked-in Python SDK contract does not match the OpenAPI artifact")
    python_hash = hashlib.sha256(checked_python.encode("utf-8")).hexdigest()
    if python_hash != str(python_record.get("sha256", "")):
        errors.append(
            f"Python SDK sha256 mismatch (expected {python_record.get('sha256')}, got {python_hash})"
        )
    if python_record.get("artifact") != str(PYTHON_SDK_PATH.relative_to(MAS_ROOT)):
        errors.append("API contract provenance python_sdk.artifact does not match the generated SDK file")
    if _provenance_int(python_record, "model_count", errors, "python_sdk") != model_count:
        errors.append("API contract provenance python_sdk.model_count does not match OpenAPI")
    if _provenance_int(python_record, "operation_count", errors, "python_sdk") != operation_count:
        errors.append("API contract provenance python_sdk.operation_count does not match OpenAPI")

    generated_bff: dict[str, Any] = {}
    checked_bff: dict[str, Any] | None = None
    bff_hash = ""
    bff_ok = False
    try:
        from bff_spec_gen import build_inventory, render as render_bff

        generated_bff = build_inventory()
        bff_ok = True
        if write:
            pending_writes.append((BFF_PATH, render_bff(generated_bff)))
            checked_bff = generated_bff
        else:
            checked_bff = json.loads(BFF_PATH.read_text(encoding="utf-8"))
        if not isinstance(checked_bff, dict):
            raise ValueError("dashboard BFF inventory artifact must be a JSON object")
    except (ImportError, OSError, TypeError, ValueError) as exc:
        checked_bff = None
        bff_ok = False
        errors.append(f"dashboard BFF inventory could not be generated: {exc}")
    if checked_bff is not None:
        if checked_bff != generated_bff:
            errors.append("checked-in dashboard BFF inventory does not match the scanned route handlers")
        bff_hash = hashlib.sha256(_canonical_bytes(checked_bff)).hexdigest()
        if bff_hash != str(bff_record.get("sha256", "")):
            errors.append(
                f"dashboard BFF inventory sha256 mismatch (expected {bff_record.get('sha256')}, got {bff_hash})"
            )
        if _provenance_int(bff_record, "route_count", errors, "dashboard_bff") != _int_or(
            generated_bff.get("route_count"), -2
        ):
            errors.append("API contract provenance dashboard_bff.route_count does not match scanned routes")
        if _provenance_int(bff_record, "operation_count", errors, "dashboard_bff") != _int_or(
            generated_bff.get("operation_count"), -2
        ):
            errors.append("API contract provenance dashboard_bff.operation_count does not match scanned routes")
    if bff_record.get("artifact") != str(BFF_PATH.relative_to(MAS_ROOT)):
        errors.append("API contract provenance dashboard_bff.artifact does not match the BFF inventory path")

    generated_streams: dict[str, Any] = {}
    checked_streams: dict[str, Any] | None = None
    stream_hash = ""
    stream_ok = False
    try:
        from stream_spec_registry import build_registry, render as render_streams

        generated_streams = build_registry(openapi, inventory=generated_bff or None)
        stream_ok = True
        if write:
            pending_writes.append((STREAM_PATH, render_streams(generated_streams)))
            checked_streams = generated_streams
        else:
            checked_streams = json.loads(STREAM_PATH.read_text(encoding="utf-8"))
        if not isinstance(checked_streams, dict):
            raise ValueError("stream registry artifact must be a JSON object")
    except (ImportError, OSError, TypeError, ValueError) as exc:
        checked_streams = None
        stream_ok = False
        errors.append(f"stream registry could not be generated: {exc}")
    if checked_streams is not None:
        if checked_streams != generated_streams:
            errors.append("checked-in stream registry does not match the OpenAPI/dashboard stream scan")
        stream_hash = hashlib.sha256(_canonical_bytes(checked_streams)).hexdigest()
        if stream_hash != str(stream_record.get("sha256", "")):
            errors.append(
                f"stream registry sha256 mismatch (expected {stream_record.get('sha256')}, got {stream_hash})"
            )
        for count_key in ("endpoint_count", "orchestrator_count", "dashboard_count"):
            if _provenance_int(stream_record, count_key, errors, "stream_registry") != _int_or(
                generated_streams.get(count_key), -2
            ):
                errors.append(f"API contract provenance stream_registry.{count_key} does not match scanned streams")
    if stream_record.get("artifact") != str(STREAM_PATH.relative_to(MAS_ROOT)):
        errors.append("API contract provenance stream_registry.artifact does not match the stream registry path")

    if write:
        if bff_ok and stream_ok:
            for pending_path, pending_content in pending_writes:
                pending_path.parent.mkdir(parents=True, exist_ok=True)
                pending_path.write_bytes(pending_content)
        else:
            errors.append(
                "api-contract --write aborted: BFF/stream generation failed, no artifacts written"
            )

    report = {
        "openapi": {
            "artifact": str(OPENAPI_PATH.relative_to(MAS_ROOT)),
            "openapi_version": openapi.get("openapi"),
            "path_count": len(openapi.get("paths") or {}),
            "sha256": openapi_hash,
        },
        "protocol": {
            "artifact": str(PROTOCOL_SCHEMA_PATH.relative_to(MAS_ROOT.parent)),
            "protocol_version": protocol.get("protocol_version"),
            "sha256": protocol_hash,
        },
        "typescript": {
            "artifact": str(TYPESCRIPT_PATH.relative_to(MAS_ROOT)),
            "model_count": model_count,
            "operation_count": operation_count,
            "sha256": typescript_hash,
        },
        "python_sdk": {
            "artifact": str(PYTHON_SDK_PATH.relative_to(MAS_ROOT)),
            "model_count": model_count,
            "operation_count": operation_count,
            "sha256": python_hash,
        },
        "dashboard_bff": {
            "artifact": str(BFF_PATH.relative_to(MAS_ROOT)),
            "operation_count": _int_or(generated_bff.get("operation_count"), 0),
            "route_count": _int_or(generated_bff.get("route_count"), 0),
            "sha256": bff_hash,
        },
        "stream_registry": {
            "artifact": str(STREAM_PATH.relative_to(MAS_ROOT)),
            "dashboard_count": _int_or(generated_streams.get("dashboard_count"), 0),
            "endpoint_count": _int_or(generated_streams.get("endpoint_count"), 0),
            "orchestrator_count": _int_or(generated_streams.get("orchestrator_count"), 0),
            "sha256": stream_hash,
        },
        "status": "fail" if errors else "pass",
    }
    return report, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the generated OpenAPI artifact")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    args = parser.parse_args(argv)

    try:
        report, errors = verify(write=args.write)
    except (ImportError, OSError, TypeError, ValueError) as exc:
        print(f"api-contract: unable to generate contract: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({**report, "errors": errors}, sort_keys=True))
    else:
        print(f"api-contract: {report['status']}")
        print(
            f"api-contract: OpenAPI {report['openapi']['path_count']} paths, "
            f"sha256={report['openapi']['sha256']}"
        )
        print(
            f"api-contract: protocol {report['protocol']['protocol_version']}, "
            f"sha256={report['protocol']['sha256']}"
        )
        print(
            f"api-contract: dashboard BFF {report['dashboard_bff']['route_count']} routes, "
            f"{report['dashboard_bff']['operation_count']} operations, "
            f"sha256={report['dashboard_bff']['sha256']}"
        )
        print(
            f"api-contract: streams {report['stream_registry']['endpoint_count']} endpoints, "
            f"sha256={report['stream_registry']['sha256']}"
        )
        for error in errors:
            print(f"api-contract: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
