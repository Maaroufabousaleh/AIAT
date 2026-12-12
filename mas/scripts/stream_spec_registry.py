"""Build a deterministic registry of streaming/SSE endpoints.

Two surfaces stream HTTP responses and were previously absent from every
contract artifact:

* orchestrator endpoints whose OpenAPI operation advertises a stream
  (streaming media type or stream/SSE wording in path/summary/description),
  enriched by a static scan of the orchestrator source for
  ``StreamingResponse(media_type=...)`` handlers -- FastAPI records those as
  ``application/json`` in OpenAPI, so OpenAPI alone under-describes them;
* dashboard BFF proxy routes under ``app/api/streams/**`` plus any other BFF
  route that statically emits ``text/event-stream``.

Output is canonical JSON under ``schemas/http/`` (not YAML): the registry is
hashed and compared byte-for-byte like the sibling OpenAPI artifact, and
JSON rendering here is already canonicalized by ``sort_keys``.

``--write`` is an explicit developer/release action.  CI runs ``--check``
(the default) and fails when the checked-in registry is stale.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from bff_spec_gen import build_inventory, canonical_bytes

MAS_ROOT = Path(__file__).resolve().parents[1]
OPENAPI_PATH = MAS_ROOT / "schemas" / "http" / "orchestrator.openapi.json"
ORCHESTRATOR_SOURCE_ROOT = MAS_ROOT / "apps" / "orchestrator-api" / "orchestrator_api"
DEFAULT_OUTPUT = MAS_ROOT / "schemas" / "http" / "stream-registry.json"
HTTP_METHODS = ("delete", "get", "head", "options", "patch", "post", "put", "trace")
_STREAM_WORDS = frozenset({"stream", "streams", "streaming", "sse"})
# Binary downloads are byte streams but not event/SSE streams; excluded.
_EXCLUDED_MEDIA = frozenset({"application/octet-stream"})
_WORD_RE = re.compile(r"[a-z]+")
_SSE_WORD_RE = re.compile(r"\bsse\b", re.IGNORECASE)
_STREAM_MEDIA_TYPES = frozenset({"application/x-ndjson", "application/jsonl"})
_CONTENT_TYPE_RE = re.compile(r'"Content-Type"\s*:\s*"([^"]+)"')


def _is_stream_media_type(media_type: str) -> bool:
    return (
        media_type in _STREAM_MEDIA_TYPES
        or "event-stream" in media_type
        or media_type.endswith("stream")
        or media_type.endswith("ndjson")
    )


def sha256_of(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _is_stream_operation(path: str, operation: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Return (media_types, derivations) from one OpenAPI operation."""
    media: set[str] = set()
    derivations: set[str] = set()
    for response in (operation.get("responses") or {}).values():
        if not isinstance(response, dict):
            continue
        for media_type in (response.get("content") or {}):
            if media_type in _EXCLUDED_MEDIA:
                continue
            media.add(media_type)
            if _is_stream_media_type(media_type):
                derivations.add("openapi:stream-media-type")

    # Wording in the path/summary, or an explicit SSE phrase in the
    # description.  Bare "stream" in prose is too loose: the dead-letter
    # replay endpoint promises to re-inject into a "target stream".
    heading = f"{path} {operation.get('summary') or ''}".lower()
    description = str(operation.get("description") or "")
    if (
        _STREAM_WORDS.intersection(_WORD_RE.findall(heading))
        or "server-sent" in description.lower()
        or _SSE_WORD_RE.search(description)
    ):
        derivations.add("openapi:stream-wording")
    return media, derivations


def _request_stream_flag(openapi: dict[str, Any], operation: dict[str, Any]) -> bool:
    ref = (
        (((operation.get("requestBody") or {}).get("content") or {}).get("application/json") or {})
        .get("schema") or {}
    ).get("$ref", "")
    if not (isinstance(ref, str) and ref.startswith("#/components/schemas/")):
        return False
    schema = ((openapi.get("components") or {}).get("schemas") or {}).get(ref.rsplit("/", 1)[-1]) or {}
    props = schema.get("properties") or {}
    prop = props.get("stream") or {}
    return isinstance(prop, dict) and (
        prop.get("type") == "boolean" or "boolean" in str(prop.get("anyOf") or "")
    )


def _orchestrator_openapi_entries(openapi: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    entries: dict[tuple[str, str], dict[str, Any]] = {}
    for path in sorted(openapi.get("paths") or {}):
        item = openapi["paths"][path]
        if not isinstance(item, dict):
            continue
        for method in HTTP_METHODS:
            operation = item.get(method)
            if not isinstance(operation, dict):
                continue
            media, derivations = _is_stream_operation(path, operation)
            if not derivations:
                continue
            if _request_stream_flag(openapi, operation):
                derivations.add("openapi:request-stream-flag")
            # Only keep streaming media types as effective media when the
            # operation is a stream; OpenAPI also lists its JSON fallback.
            stream_media = sorted(m for m in media if _is_stream_media_type(m))
            entries[(path, method.upper())] = {
                "dashboard_path": None,
                "derivations": sorted(derivations),
                "media_types": stream_media,
                "methods": [method.upper()],
                "openapi_media_types": sorted(media),
                "operation_id": operation.get("operationId"),
                "origin": "orchestrator",
                "path": path,
                "source": "schemas/http/orchestrator.openapi.json",
            }
    return entries


def _dotted_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


def _last_name(node: ast.AST) -> str | None:
    dotted = _dotted_name(node)
    return dotted.rsplit(".", 1)[-1] if dotted else None


def _const_str(node: ast.AST | None, constants: dict[str, str]) -> str | None:
    """Resolve a statically-known string: literal, name, or concatenation."""
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return constants.get(node.id)
    if isinstance(node, ast.Attribute):
        return constants.get(_dotted_name(node) or "")
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            part = _const_str(value, constants)
            if part is None:
                return None
            parts.append(part)
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _const_str(node.left, constants)
        right = _const_str(node.right, constants)
        return left + right if left is not None and right is not None else None
    return None


def _assignments_in(tree: ast.AST) -> list[ast.AST]:
    nodes = [
        n
        for n in ast.walk(tree)
        if isinstance(n, (ast.Assign, ast.AnnAssign))
    ]
    return sorted(nodes, key=lambda n: (n.lineno, n.col_offset))


def _target_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Assign):
        targets: list[ast.AST] = list(node.targets)
    elif isinstance(node, ast.AnnAssign):
        targets = [node.target]
    else:
        return []
    names: list[str] = []
    for target in targets:
        dotted = _dotted_name(target)
        if dotted:
            names.append(dotted)
    return names


def _assignment_value(node: ast.AST) -> ast.AST | None:
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        return node.value
    return None


def _call_last_name(call: ast.Call) -> str | None:
    return _last_name(call.func)


def _keyword(call: ast.Call, name: str) -> ast.AST | None:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def _streaming_media(call: ast.Call, constants: dict[str, str]) -> str | None:
    """Known media type for a StreamingResponse call, else None (unknown)."""
    media_node = _keyword(call, "media_type")
    if media_node is not None:
        return _const_str(media_node, constants)
    headers = _keyword(call, "headers")
    if isinstance(headers, ast.Dict):
        for key_node, value_node in zip(headers.keys, headers.values):
            key = _const_str(key_node, constants) if key_node is not None else None
            if key is not None and key.lower() == "content-type":
                return _const_str(value_node, constants)
    return None


def _orchestrator_source_entries(
    source_root: Path = ORCHESTRATOR_SOURCE_ROOT,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Find streaming handlers statically in Python source via ``ast``.

    Attribution is decorator-driven: a ``StreamingResponse`` (or websocket
    route) counts for exactly the handler whose decorator attaches it,
    wherever helper functions sit in the file.  Helpers called by a handler
    in the same file are scanned transitively.  ``APIRouter(prefix=...)``
    kwargs are honoured in any position, simple string constants are
    resolved, and ``include_router(..., prefix=...)`` prefixes are applied
    both within a file and across files (best effort, via import aliases).
    """
    found: dict[tuple[str, str], dict[str, Any]] = {}
    if not source_root.is_dir():
        return found
    py_files = sorted(source_root.rglob("*.py"))
    file_set = set(py_files)
    infos: list[dict[str, Any]] = []

    for py_file in py_files:
        try:
            tree = ast.parse(
                py_file.read_text(encoding="utf-8", errors="replace"),
                filename=str(py_file),
            )
        except SyntaxError:
            continue
        constants: dict[str, str] = {}
        for node in _assignments_in(tree):
            value = _assignment_value(node)
            resolved = _const_str(value, constants) if value is not None else None
            if resolved is None:
                continue
            for name in _target_names(node):
                constants[name] = resolved
        routers: dict[str, str] = {}
        for node in _assignments_in(tree):
            value = _assignment_value(node)
            if not isinstance(value, ast.Call):
                continue
            kind = _call_last_name(value)
            if kind not in ("APIRouter", "FastAPI"):
                continue
            for name in _target_names(node):
                var = name.rsplit(".", 1)[-1]
                if kind == "FastAPI":
                    routers[var] = ""
                    continue
                prefix = _const_str(_keyword(value, "prefix"), constants)
                if prefix is None and value.args:
                    prefix = _const_str(value.args[0], constants)
                routers[var] = prefix or ""
        import_alias: dict[str, tuple[str, int, str]] = {}
        functions_by_name: dict[str, list[ast.AST]] = {}
        includes_raw: list[tuple[ast.AST, ast.AST, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    local = alias.asname or alias.name
                    import_alias[local] = (node.module or "", node.level, alias.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions_by_name.setdefault(node.name, []).append(node)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "include_router" and node.args:
                    prefix = _const_str(_keyword(node, "prefix"), constants) or ""
                    includes_raw.append((node.args[0], node.func.value, prefix))
        infos.append(
            {
                "path": py_file,
                "tree": tree,
                "constants": constants,
                "routers": routers,
                "import_alias": import_alias,
                "functions_by_name": functions_by_name,
                "includes_raw": includes_raw,
            }
        )

    def _module_file(module: str, level: int, from_file: Path) -> Path | None:
        if level:
            try:
                rel_parent = from_file.parent.relative_to(source_root)
                parts = list(rel_parent.parts)
            except ValueError:
                parts = []
            keep = max(len(parts) - (level - 1), 0)
            mod_parts = parts[:keep] + (module.split(".") if module else [])
        else:
            mod_parts = module.split(".") if module else []
        if mod_parts:
            candidates = [
                source_root.joinpath(*mod_parts).with_suffix(".py"),
                source_root.joinpath(*mod_parts, "__init__.py"),
            ]
            for candidate in candidates:
                if candidate in file_set:
                    return candidate
            by_stem = [p for p in py_files if p.stem == mod_parts[-1]]
            if len(by_stem) == 1:
                return by_stem[0]
        return None

    def _resolve(expr: ast.AST, info: dict[str, Any]) -> tuple[Path | None, str]:
        last = _last_name(expr) or ""
        if isinstance(expr, ast.Name):
            if expr.id in info["routers"]:
                return (info["path"], expr.id)
            alias = info["import_alias"].get(expr.id)
            if alias is not None:
                module, level, orig = alias
                return (_module_file(module, level, info["path"]), orig)
            return (info["path"], expr.id)
        # Attribute chains (self.router, module.router, ...): name fallback.
        base = _dotted_name(expr) or ""
        first = base.split(".", 1)[0]
        alias = info["import_alias"].get(first)
        if alias is not None:
            module, level, _orig = alias
            return (_module_file(module, level, info["path"]), last)
        return (None, last)

    # Include edges: included router key -> [(includer key, include prefix)].
    edges: dict[tuple[Path | None, str], list[tuple[tuple[Path | None, str], str]]] = {}
    infos_by_path = {i["path"]: i for i in infos}

    def _expand(key: tuple[Path | None, str]) -> list[tuple[Path | None, str]]:
        if key[0] is not None:
            return [key]
        matches = [
            (i["path"], key[1])
            for i in infos
            if key[1] in i["routers"]
        ]
        return matches or [key]

    for info in infos:
        for included_expr, includer_expr, prefix in info["includes_raw"]:
            included_key = _resolve(included_expr, info)
            includer_key = _resolve(includer_expr, info)
            for concrete in _expand(included_key):
                edges.setdefault(concrete, []).append((includer_key, prefix))

    def _own_prefixes(key: tuple[Path | None, str]) -> set[str]:
        path, name = key
        if path is not None and path in infos_by_path:
            routers = infos_by_path[path]["routers"]
            if name in routers:
                return {routers[name]}
        collected = {
            i["routers"][name] for i in infos if name in i["routers"]
        }
        if collected:
            return collected
        return {""}

    def _full_prefixes(
        key: tuple[Path | None, str], visited: frozenset = frozenset()
    ) -> set[str]:
        own = _own_prefixes(key)
        includers = edges.get(key) or []
        if not includers or key in visited:
            return set(own)
        result: set[str] = set()
        for includer_key, inc_prefix in includers:
            if includer_key == key:
                bases = _own_prefixes(includer_key)
            else:
                bases = _full_prefixes(includer_key, visited | {key})
            for base in bases:
                for own_prefix in own:
                    result.add(base + inc_prefix + own_prefix)
        return result or set(own)

    def _scan_handler(
        func: ast.AST, info: dict[str, Any]
    ) -> tuple[set[str], bool]:
        constants = dict(info["constants"])
        for node in _assignments_in(func):
            value = _assignment_value(node)
            resolved = _const_str(value, constants) if value is not None else None
            if resolved is not None:
                for name in _target_names(node):
                    constants[name] = resolved
        media: set[str] = set()
        unknown = False
        seen: set[int] = {id(func)}
        queue: list[ast.AST] = [func]
        while queue:
            current = queue.pop(0)
            for node in ast.walk(current):
                if not isinstance(node, ast.Call):
                    continue
                callee = _call_last_name(node)
                if callee == "StreamingResponse":
                    found_media = _streaming_media(node, constants)
                    if found_media is not None:
                        media.add(found_media)
                    else:
                        unknown = True
                elif callee is not None:
                    for helper in info["functions_by_name"].get(callee, []):
                        if id(helper) not in seen:
                            seen.add(id(helper))
                            queue.append(helper)
        return media, unknown

    for info in infos:
        py_file = info["path"]
        source_rel = (
            py_file.relative_to(MAS_ROOT).as_posix()
            if py_file.is_relative_to(MAS_ROOT)
            else py_file.as_posix()
        )
        for func in ast.walk(info["tree"]):
            if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in func.decorator_list:
                if not isinstance(decorator, ast.Call):
                    continue
                if not isinstance(decorator.func, ast.Attribute):
                    continue
                attr = decorator.func.attr
                is_websocket = attr == "websocket"
                if not is_websocket and attr not in HTTP_METHODS:
                    continue
                route_path = (
                    _const_str(decorator.args[0], info["constants"])
                    if decorator.args
                    else ""
                )
                if route_path is None:
                    continue
                media, unknown = _scan_handler(func, info)
                if not is_websocket and not media and not unknown:
                    continue
                router_key = _resolve(decorator.func.value, info)
                method = "WEBSOCKET" if is_websocket else attr.upper()
                for base in sorted(_full_prefixes(router_key)):
                    full_path = base + route_path
                    hit: dict[str, Any] = {
                        "media_types": sorted(media),
                        "source": source_rel,
                    }
                    if not media:
                        hit["media_type"] = None
                        hit["stream_evidence"] = (
                            "websocket-route"
                            if is_websocket
                            else "StreamingResponse-no-media-type"
                        )
                    key = (full_path, method)
                    existing = found.get(key)
                    if existing is None:
                        found[key] = hit
                        continue
                    merged_media = sorted(set(existing["media_types"]) | set(hit["media_types"]))
                    existing["media_types"] = merged_media
                    if merged_media:
                        existing.pop("stream_evidence", None)
                        existing.pop("media_type", None)
                    elif "stream_evidence" not in existing and "stream_evidence" in hit:
                        existing["stream_evidence"] = hit["stream_evidence"]
                        existing["media_type"] = None
    return found


def _dashboard_entries(
    inventory: dict[str, Any], *, mas_root: Path = MAS_ROOT
) -> dict[tuple[str, str], dict[str, Any]]:
    entries: dict[tuple[str, str], dict[str, Any]] = {}
    for route in inventory["routes"]:
        source_path = mas_root / route["source"]
        try:
            text = source_path.read_text(encoding="utf-8")
        except OSError:
            continue
        in_streams_dir = route["path"].startswith("/api/streams/")
        media_types = sorted(set(_CONTENT_TYPE_RE.findall(text)))
        stream_media = [m for m in media_types if "event-stream" in m]
        if not in_streams_dir and not stream_media and "text/event-stream" not in text:
            continue
        derivations = {"dashboard:route-source"}
        if in_streams_dir:
            derivations.add("dashboard:streams-proxy-route")
        if stream_media or "text/event-stream" in text:
            derivations.add("bff:source-text/event-stream")
        for method in route["methods"]:
            entries[(route["path"], method)] = {
                "dashboard_path": route["path"],
                "derivations": sorted(derivations),
                "media_types": sorted(set(stream_media) | ({"text/event-stream"} if "text/event-stream" in text else set())),
                "methods": [method],
                "openapi_media_types": [],
                "operation_id": None,
                "origin": "dashboard-bff",
                "path": route["path"],
                "source": route["source"],
            }
    return entries


def build_registry(
    openapi: dict[str, Any],
    *,
    inventory: dict[str, Any] | None = None,
    source_root: Path = ORCHESTRATOR_SOURCE_ROOT,
    mas_root: Path = MAS_ROOT,
) -> dict[str, Any]:
    """Merge OpenAPI, orchestrator-source, and dashboard stream evidence."""
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}

    def _add(entry: dict[str, Any]) -> None:
        key = (entry["origin"], entry["path"], entry["methods"][0])
        if key not in merged:
            merged[key] = entry
            return
        existing = merged[key]
        existing["derivations"] = sorted(set(existing["derivations"]) | set(entry["derivations"]))
        existing["media_types"] = sorted(set(existing["media_types"]) | set(entry["media_types"]))
        if existing["media_types"]:
            existing.pop("stream_evidence", None)
            existing.pop("media_type", None)
        elif "stream_evidence" in entry:
            existing["stream_evidence"] = entry["stream_evidence"]
            existing["media_type"] = None
        existing["openapi_media_types"] = sorted(
            set(existing["openapi_media_types"]) | set(entry["openapi_media_types"])
        )
        if existing["operation_id"] is None:
            existing["operation_id"] = entry["operation_id"]
        if existing["source"] == "schemas/http/orchestrator.openapi.json" and entry["source"].endswith(".py"):
            existing["source"] = entry["source"]

    for entry in _orchestrator_openapi_entries(openapi).values():
        _add(entry)
    for (path, method), hit in sorted(_orchestrator_source_entries(source_root).items()):
        if hit.get("stream_evidence") == "websocket-route":
            source_derivations = ["source:websocket-route"]
        else:
            source_derivations = ["source:StreamingResponse"]
        openapi_op = ((openapi.get("paths") or {}).get(path) or {}).get(method.lower()) or {}
        if isinstance(openapi_op, dict) and _request_stream_flag(openapi, openapi_op):
            source_derivations.append("openapi:request-stream-flag")
        source_entry: dict[str, Any] = {
            "dashboard_path": None,
            "derivations": source_derivations,
            "media_types": hit["media_types"],
            "methods": [method],
            "openapi_media_types": [],
            "operation_id": None,
            "origin": "orchestrator",
            "path": path,
            "source": hit["source"],
        }
        if "stream_evidence" in hit:
            source_entry["stream_evidence"] = hit["stream_evidence"]
            source_entry["media_type"] = None
        _add(source_entry)
    for entry in _dashboard_entries(inventory or build_inventory(mas_root=mas_root), mas_root=mas_root).values():
        _add(entry)

    endpoints = sorted(
        merged.values(), key=lambda e: (e["origin"], e["path"], e["methods"][0])
    )
    return {
        "dashboard_count": sum(1 for e in endpoints if e["origin"] == "dashboard-bff"),
        "endpoint_count": len(endpoints),
        "endpoints": endpoints,
        "generator": "scripts/stream_spec_registry.py",
        "orchestrator_count": sum(1 for e in endpoints if e["origin"] == "orchestrator"),
        "schema_version": "1",
    }


def render(registry: dict[str, Any]) -> bytes:
    return (json.dumps(registry, indent=2, sort_keys=True) + "\n").encode("utf-8")


def verify_file(path: Path, registry: dict[str, Any]) -> list[str]:
    try:
        existing = path.read_bytes()
    except OSError as exc:
        return [f"{path}: unable to read stream registry artifact: {exc}"]
    if existing != render(registry):
        return [f"{path}: stream registry does not match regenerated content"]
    return []


def _load_openapi(openapi_path: Path | None) -> dict[str, Any]:
    if openapi_path is not None:
        value = json.loads(openapi_path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise TypeError("OpenAPI export must be a JSON object")
        return value
    try:
        from orchestrator_api.main import app

        schema = app.openapi()
        if not isinstance(schema, dict):
            raise TypeError("orchestrator OpenAPI export must be a JSON object")
        return schema
    except ImportError:
        # Plain-python CI without the project venv: the checked-in artifact
        # is contract-checked against the runtime app by check_api_contract.
        value = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise TypeError("orchestrator OpenAPI export must be a JSON object")
        return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openapi", type=Path, default=None, help="OpenAPI JSON to read instead of the runtime app")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--write", action="store_true", help="write the generated registry")
    parser.add_argument("--check", action="store_true", help="fail when output differs from generated content")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    args = parser.parse_args(argv)

    try:
        registry = build_registry(_load_openapi(args.openapi))
    except (ImportError, OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"stream-registry: unable to generate registry: {exc}", file=sys.stderr)
        return 1

    errors: list[str] = []
    if args.write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(render(registry))
    elif not args.write:
        errors.extend(verify_file(args.output, registry))

    report = {
        "artifact": str(args.output.relative_to(MAS_ROOT)) if args.output.is_relative_to(MAS_ROOT) else str(args.output),
        "dashboard_count": registry["dashboard_count"],
        "endpoint_count": registry["endpoint_count"],
        "errors": errors,
        "orchestrator_count": registry["orchestrator_count"],
        "sha256": sha256_of(registry),
        "status": "fail" if errors else "pass",
    }
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print(
            f"stream-registry: {report['status']}; {registry['endpoint_count']} endpoints "
            f"({registry['orchestrator_count']} orchestrator, {registry['dashboard_count']} dashboard)"
        )
        for error in errors:
            print(f"stream-registry: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
