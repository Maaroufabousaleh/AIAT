"""Generate a deterministic inventory of dashboard BFF route handlers.

Scans ``apps/mas-dashboard/app/api/**/route.ts`` (and ``route.tsx``), extracts
the HTTP methods each Next.js route handler exports, and emits a canonical
JSON inventory.  The dashboard BFF is part of the public HTTP surface but was
previously covered by no contract artifact, so route/method drift was
invisible to ``check_api_contract.py``.

Path derivation follows the Next.js app router: the directory relative to
``app/`` becomes the URL path (``[param]``/``[...rest]``/``[[...rest]]``
segments are kept verbatim), route groups ``(group)`` contribute no segment,
and private folders (``_name``) are not routable and are skipped.

``--write`` is an explicit developer/release action.  CI runs ``--check``
(the default) and fails when the checked-in inventory is stale.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

MAS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_API_ROOT = MAS_ROOT / "apps" / "mas-dashboard" / "app" / "api"
DEFAULT_OUTPUT = MAS_ROOT / "schemas" / "http" / "dashboard-bff.json"
HTTP_METHODS = ("DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT", "TRACE")
_METHOD_SET = frozenset(HTTP_METHODS)

_FUNCTION_RE = re.compile(
    r"\bexport\s+(?:async\s+)?function\s+(%s)\s*(?:\(|<)" % "|".join(HTTP_METHODS)
)
_CONST_RE = re.compile(
    r"\bexport\s+(?:const|let|var)\s+(%s)\b\s*(?::[^=;]+)?=" % "|".join(HTTP_METHODS)
)
_EXPORT_BLOCK_RE = re.compile(r"\bexport\s*\{([^}]*)\}")


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode(
        "utf-8"
    )


def sha256_of(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


_REGEX_PREV_WORDS = frozenset(
    {"return", "typeof", "case", "delete", "void", "in", "of", "new", "yield", "await", "do", "else"}
)
# Deliberately excludes braces: a "}" closing a template interpolation is
# far more often followed by a division slash than a regex literal.
_REGEX_PREV_CHARS = frozenset("(,=:[!&|?;+-*%<>^~")


def _looks_like_regex_literal(out: list[str]) -> bool:
    joined = "".join(out).rstrip()
    if not joined:
        return True
    prev = joined[-1]
    if prev in _REGEX_PREV_CHARS:
        return True
    word = ""
    for c in reversed(joined):
        if c.isalnum() or c in "_$":
            word = c + word
        else:
            break
    return word in _REGEX_PREV_WORDS


def _strip_comments_and_strings(text: str) -> str:
    """Blank out comments and string contents so export regexes cannot match
    inside them.  Template-literal ``${...}`` nesting is approximated: a
    backtick string ends at the next unescaped backtick.  Regex literals are
    handled minimally (previous-token heuristic plus character classes), so a
    ``//`` or quote inside ``/.../`` cannot swallow following exports."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt not in ("/", "*") and _looks_like_regex_literal(out):
            out.append("/")
            i += 1
            in_class = False
            while i < n:
                c = text[i]
                if c == "\\":
                    out.append("  ")
                    i += 2
                    continue
                if c == "\n":
                    break
                if c == "[":
                    in_class = True
                elif c == "]":
                    in_class = False
                elif c == "/" and not in_class:
                    out.append("/")
                    i += 1
                    break
                out.append(" ")
                i += 1
            while i < n and (text[i].isalpha()):
                out.append(" ")
                i += 1
        elif ch == "/" and nxt == "/":
            end = text.find("\n", i)
            i = n if end == -1 else end
            out.append(" ")
        elif ch == "/" and nxt == "*":
            end = text.find("*/", i + 2)
            segment = text[i : n if end == -1 else end + 2]
            out.append("".join("\n" if c == "\n" else " " for c in segment))
            i = n if end == -1 else end + 2
        elif ch in ("'", '"', "`"):
            quote = ch
            out.append(quote)
            i += 1
            while i < n:
                c = text[i]
                if c == "\\":
                    out.append("  ")
                    i += 2
                    continue
                if c == quote:
                    out.append(quote)
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _methods_from_text(cleaned: str) -> list[str]:
    methods: set[str] = set(_FUNCTION_RE.findall(cleaned))
    methods.update(_CONST_RE.findall(cleaned))
    for block in _EXPORT_BLOCK_RE.findall(cleaned):
        for entry in block.split(","):
            entry = entry.strip()
            if not entry:
                continue
            exported = entry.rsplit(" as ", 1)[-1].strip()
            if exported in _METHOD_SET:
                methods.add(exported)
    return sorted(methods)


def extract_methods(source: str) -> list[str]:
    """Return the sorted HTTP methods exported by one route module."""
    return _methods_from_text(_strip_comments_and_strings(source))


def _raw_extract_methods(source: str) -> list[str]:
    """Fallback scan of unstripped source (may match inside strings)."""
    return _methods_from_text(source)


def _route_path(route_file: Path, app_root: Path) -> str | None:
    """Derive the URL path for a route file; None when not routable."""
    rel_dir = route_file.parent.relative_to(app_root)
    segments: list[str] = []
    for segment in rel_dir.parts:
        if segment.startswith("_"):
            return None
        if segment.startswith("(") and segment.endswith(")"):
            continue
        segments.append(segment)
    return "/" + "/".join(segments) if segments else "/"


def _params_for(path: str) -> list[str]:
    params: list[str] = []
    for segment in path.split("/"):
        if segment.startswith("["):
            name = segment.strip("[]")
            if name.startswith("..."):
                name = name[3:]
            if name:
                params.append(name)
    return params


def build_inventory(
    api_root: Path = DEFAULT_API_ROOT, *, mas_root: Path = MAS_ROOT
) -> dict[str, Any]:
    """Scan route handlers under ``api_root`` and build the inventory object."""
    app_root = api_root.parent
    routes: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    route_files: list[Path] = []
    for pattern in ("route.ts", "route.tsx", "route.js", "route.jsx"):
        route_files.extend(api_root.rglob(pattern))
    files = sorted(
        route_files,
        key=lambda p: p.relative_to(mas_root).as_posix() if p.is_relative_to(mas_root) else p.as_posix(),
    )
    seen_paths: dict[str, str] = {}
    for route_file in files:
        path = _route_path(route_file, app_root)
        if path is None:
            continue
        source_rel = (
            route_file.relative_to(mas_root).as_posix()
            if route_file.is_relative_to(mas_root)
            else route_file.as_posix()
        )
        if path in seen_paths:
            raise ValueError(
                f"duplicate BFF path {path}: {seen_paths[path]} and {source_rel}"
            )
        seen_paths[path] = source_rel
        source_text = route_file.read_text(encoding="utf-8")
        methods = extract_methods(source_text)
        warning: str | None = None
        if not methods:
            # Fail closed: a stripped scan that finds nothing while the raw
            # text plainly exports handlers likely had its exports masked
            # (e.g. by a regex literal).  Trust the raw scan and flag it --
            # never silently emit an empty route.
            raw_methods = _raw_extract_methods(source_text)
            if raw_methods:
                methods = raw_methods
                warning = "raw-scan-fallback: stripped scan found no methods"
                warnings.append(
                    {"path": path, "source": source_rel, "warning": warning}
                )
        route_entry: dict[str, Any] = {
            "methods": methods,
            "params": _params_for(path),
            "path": path,
            "source": source_rel,
        }
        if warning is not None:
            route_entry["warning"] = warning
        routes.append(route_entry)
    routes.sort(key=lambda r: r["path"])
    inventory: dict[str, Any] = {
        "generator": "scripts/bff_spec_gen.py",
        "operation_count": sum(len(r["methods"]) for r in routes),
        "route_count": len(routes),
        "routes": routes,
        "schema_version": "1",
    }
    if warnings:
        inventory["warnings"] = sorted(warnings, key=lambda w: (w["path"], w["source"]))
    return inventory


def render(inventory: dict[str, Any]) -> bytes:
    return (json.dumps(inventory, indent=2, sort_keys=True) + "\n").encode("utf-8")


def verify_file(path: Path, inventory: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    try:
        existing = path.read_bytes()
    except OSError as exc:
        return [f"{path}: unable to read BFF inventory artifact: {exc}"]
    if existing != render(inventory):
        errors.append(f"{path}: BFF inventory does not match regenerated content")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-root", type=Path, default=DEFAULT_API_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--write", action="store_true", help="write the generated inventory")
    parser.add_argument("--check", action="store_true", help="fail when output differs from generated content")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    args = parser.parse_args(argv)

    try:
        inventory = build_inventory(args.api_root)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"bff-spec: unable to generate inventory: {exc}", file=sys.stderr)
        return 1

    errors: list[str] = []
    if args.write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(render(inventory))
    else:
        # Default, --check, and --json all verify the artifact on disk.
        errors.extend(verify_file(args.output, inventory))

    report = {
        "artifact": str(args.output.relative_to(MAS_ROOT)) if args.output.is_relative_to(MAS_ROOT) else str(args.output),
        "errors": errors,
        "operation_count": inventory["operation_count"],
        "route_count": inventory["route_count"],
        "sha256": sha256_of(inventory),
        "status": "fail" if errors else "pass",
    }
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print(
            f"bff-spec: {report['status']}; {inventory['route_count']} routes, "
            f"{inventory['operation_count']} operations"
        )
        for error in errors:
            print(f"bff-spec: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
