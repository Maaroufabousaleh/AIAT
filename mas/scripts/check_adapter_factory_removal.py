#!/usr/bin/env python3
"""Zero-caller AST/config proof for removing the legacy adapter factory.

Proof artifact only -- this script never declares removal approved.  The
elapsed deprecation window and the deletion/rollback decision remain an
operator/human gate.

Entrypoints under proof (defined in
``mas/packages/mas-core/mas_core/worker_registry/adapter_factory.py``):
``create_adapter``, ``ExternalWorkerAdapter``, ``ForkedWorkerAdapter`` and
``_load_external_class``.  The scan walks the checked-in source trees
(``mas/apps``, ``mas/packages``, ``mas/scripts``, ``mas/infra``, ``mas/docs``)
and classifies every reachable reference:

* Python (AST): static imports (incl. ``as`` aliases), calls reached via a
  bare entrypoint name, an imported alias, or ``module.<entrypoint>``,
  non-call name/attribute references, dynamic imports
  (``importlib.import_module`` / ``__import__`` with a factory string),
  ``getattr``/``setattr`` string dispatch, ``exec``/``eval`` string
  dispatch, and any other string constant naming an entrypoint or the
  factory module.  Dynamic-dispatch string arguments are constant-folded
  where trivial: ``BinOp(Add)`` of literals (``'create_' + 'adapter'``),
  ``%``-formatting of literals, f-string literal pieces, and simple
  same-file ``name = <literal/folded>`` assignments (best-effort: no scope
  or flow analysis, so a name reassigned or built non-literally elsewhere
  may be missed).  Unparseable Python falls back to a line scan so it can
  never silently pass.  Files containing a dynamic-dispatch token
  (``importlib``, ``__import__``, ``exec(``, ``eval(``, ``getattr(``,
  ``setattr(``) are AST-scanned even when no intact entrypoint token
  appears, so split literals cannot hide behind the token pre-filter.
* Config/manifests (YAML/JSON/TOML): line-level string mentions.
* Documentation (Markdown/text): line-level mentions, non-reachable.

Opaque dynamic imports whose target is not a literal string (for example
``import_module(module_name)`` for third-party optional dependencies) carry
no factory token and are not attributable sites.

A site is *approved* when its classification is non-reachable by
construction (the factory definition itself, this prover, documentation) or
when it matches an allowlist entry -- the embedded ``DEFAULT_ALLOWLIST``
below or an extra ``--allowlist`` JSON file whose entries must carry a
non-empty ``justification``.  Allowlist entries may optionally narrow by
``entrypoints`` and/or ``kinds``; entries without ``kinds`` keep
whole-file behaviour.  Exit status is 0 iff there are zero unapproved
sites and no usage/environment errors; it is 1 for unapproved sites and
2 when the factory module is missing, a configured scan root is missing,
or no files were scanned (a vacuous scan never passes).  The site
inventory is deterministic (sites sorted by path, line, kind,
entrypoints; no timestamps in site rows); the ``deprecation_window``
date fields (``today``/``elapsed_days``) do vary by calendar day and are
excluded from the site inventory.

Deprecation-window math is reported only when a window-start ISO-date
constant exists in the factory module; otherwise the fields are null.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import stat
import sys
from datetime import date
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "aiat.adapter-factory-removal-proof.v1"
MAS_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = MAS_ROOT.parent
PROVER_REL = "mas/scripts/check_adapter_factory_removal.py"

FACTORY_PATH = "mas/packages/mas-core/mas_core/worker_registry/adapter_factory.py"
FACTORY_MODULE = "mas_core.worker_registry.adapter_factory"
FACTORY_MODULE_TOKEN = "adapter_factory"
ENTRYPOINTS = (
    "create_adapter",
    "ExternalWorkerAdapter",
    "ForkedWorkerAdapter",
    "_load_external_class",
)

DEFAULT_SCAN_ROOTS = (
    "mas/apps",
    "mas/packages",
    "mas/scripts",
    "mas/infra",
    "mas/docs",
)
_TEXT_SUFFIXES = frozenset(
    {".py", ".yaml", ".yml", ".json", ".toml", ".md", ".txt", ".rst",
     ".sh", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs"}
)
_CONFIG_SUFFIXES = frozenset({".yaml", ".yml", ".json", ".toml"})
_DOC_SUFFIXES = frozenset({".md", ".txt", ".rst"})
_IGNORED_PARTS = frozenset(
    {".git", ".mypy_cache", ".pytest_cache", ".ruff_cache", "__pycache__",
     "node_modules", ".next", "dist", "build", "coverage", ".venv", "venv"}
)
_MAX_SCANNED_FILE_BYTES = 2 * 1024 * 1024
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Files containing any of these are AST-scanned even without an intact
# entrypoint/factory token (split-literal dispatch hides behind the
# plain token pre-filter without them).
_DYNAMIC_SCAN_TOKENS = ("importlib", "__import__", "exec(", "eval(", "getattr(", "setattr(")

# Allowlist rationale (each entry is file-scoped; an entry may optionally
# narrow by entrypoint/kind -- narrowed entries no longer approve call or
# import sites in the same file):
# * factory definition + package ``__init__``: the definition itself and a
#   docstring-only descriptive mention; neither is an external caller.
#   The ``__init__`` entry is narrowed to ``docstring_reference``.
# * ``test_external_worker_adapter.py``: deprecation-characterization tests
#   that exercise the entrypoints until deletion; test-only, not shipped.
# * ``test_letta_adapter.py`` / ``test_microsoft_agent_framework_adapter.py``:
#   PR-G factory-construction characterization tests (``capabilities=``
#   kwarg surface); narrowed to the static import/call and deprecation
#   string-reference sites those tests contain; test-only.
# * ``test_architecture_adapter_inventory.py``: names entrypoints as
#   strings/paths to assert zero production callers; never calls them.
#   Narrowed to ``string_reference``.
# * ``check_runtime_adapter_inventory.py``: the earlier inventory tool
#   enumerates the entrypoints as data; it does not call them.
#   Narrowed to ``string_reference``.
# * this prover and its tests: must name the tokens to prove their absence
#   elsewhere; the tests seed fake callers only under ``tmp_path``.
DEFAULT_ALLOWLIST: tuple[dict[str, Any], ...] = (
    {
        "path": FACTORY_PATH,
        "justification": (
            "Factory definition module: entrypoint definitions and internal "
            "cross-calls are the thing being proven removable, not callers."
        ),
    },
    {
        "path": "mas/packages/mas-core/mas_core/worker_registry/__init__.py",
        "kinds": ["docstring_reference"],
        "justification": (
            "Package docstring descriptively lists the adapter_factory "
            "sub-module; no import or call of any entrypoint."
        ),
    },
    {
        "path": "mas/packages/mas-core/tests/test_external_worker_adapter.py",
        "justification": (
            "Deprecation-window characterization tests exercise "
            "create_adapter/ExternalWorkerAdapter/ForkedWorkerAdapter/"
            "_load_external_class until deletion; test-only, not shipped "
            "service code."
        ),
    },
    {
        "path": "mas/packages/mas-core/tests/test_letta_adapter.py",
        "kinds": ["static_import", "static_call", "string_reference"],
        "justification": (
            "PR-G factory-construction characterization tests "
            "(capabilities= kwarg surface); test-only, no production "
            "reachability."
        ),
    },
    {
        "path": "mas/packages/mas-core/tests/test_microsoft_agent_framework_adapter.py",
        "kinds": ["static_import", "static_call", "string_reference"],
        "justification": (
            "PR-G factory-construction characterization tests "
            "(capabilities= kwarg surface); test-only, no production "
            "reachability."
        ),
    },
    {
        "path": "mas/packages/mas-core/tests/test_architecture_adapter_inventory.py",
        "kinds": ["string_reference"],
        "justification": (
            "Characterization test names entrypoints as strings/paths to "
            "assert zero production callers; it never imports or calls them."
        ),
    },
    {
        "path": "mas/scripts/check_runtime_adapter_inventory.py",
        "kinds": ["string_reference"],
        "justification": (
            "Earlier runtime-adapter inventory tool enumerates the "
            "entrypoints as declarative data; it does not call them."
        ),
    },
    {
        "path": PROVER_REL,
        "justification": (
            "This prover: must name the entrypoint/module tokens to scan "
            "for them everywhere else."
        ),
    },
    {
        "path": "mas/scripts/tests/test_check_adapter_factory_removal.py",
        "justification": (
            "Prover tests: name the tokens and seed fake callers only in "
            "tmp_path trees; never a real caller."
        ),
    },
)


def _matched_entrypoints(text: str) -> list[str]:
    matched = [symbol for symbol in ENTRYPOINTS if symbol in text]
    if FACTORY_MODULE_TOKEN in text:
        matched.append(FACTORY_MODULE_TOKEN)
    return sorted(matched)


def _dotted_name(node: ast.AST) -> str | None:
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


def _strings_in(node: ast.AST) -> list[ast.Constant]:
    return [
        child
        for child in ast.walk(node)
        if isinstance(child, ast.Constant) and isinstance(child.value, str)
    ]


def _fold_string(node: ast.AST, var_map: dict[str, str]) -> str | None:
    """Best-effort constant-fold of a string expression, else ``None``.

    Handles literals, same-file ``Name`` assignments recorded in
    ``var_map``, ``BinOp(Add)`` concatenation, ``BinOp(Mod)``
    ``%``-formatting of literals, and f-strings whose pieces all fold.
    No scope/flow analysis: a reassigned name keeps its last folded
    assignment seen by the fixed-point pass in ``scan_python_source``.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return var_map.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _fold_string(node.left, var_map)
        right = _fold_string(node.right, var_map)
        if left is not None and right is not None:
            return left + right
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        left = _fold_string(node.left, var_map)
        if left is None:
            return None
        operand: Any = None
        if isinstance(node.right, ast.Tuple):
            parts = [_fold_string(elt, var_map) for elt in node.right.elts]
            if any(part is None for part in parts):
                return None
            operand = tuple(parts)
        else:
            single = _fold_string(node.right, var_map)
            if single is None:
                return None
            operand = single
        try:
            return left % operand
        except (TypeError, ValueError, KeyError):
            return None
    if isinstance(node, ast.JoinedStr):
        pieces: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                pieces.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                folded = _fold_string(value.value, var_map)
                if folded is None:
                    return None
                pieces.append(folded)
            else:
                folded = _fold_string(value, var_map)
                if folded is None:
                    return None
                pieces.append(folded)
        return "".join(pieces)
    return None


def _dynamic_hits(
    arg: ast.AST, var_map: dict[str, str], *, entrypoints_only: bool
) -> tuple[list[str], str | None]:
    """Matched tokens for a dynamic-dispatch argument expression.

    Prefers the constant-folded string; falls back to per-literal
    scanning when folding fails (e.g. one side is not a literal).
    """
    folded = _fold_string(arg, var_map)
    if folded is not None:
        hits = _matched_entrypoints(folded)
        if entrypoints_only:
            hits = [h for h in hits if h in ENTRYPOINTS]
        return hits, folded
    hits = []
    for const in _strings_in(arg):
        for hit in _matched_entrypoints(const.value):
            if entrypoints_only and hit not in ENTRYPOINTS:
                continue
            if hit not in hits:
                hits.append(hit)
    return sorted(hits), None


def _is_dynamic_call_name(dotted: str, func: ast.AST) -> tuple[bool, bool, bool]:
    """Return (is_import, is_getattr_setattr, is_exec_eval) for a call."""
    last = dotted.rsplit(".", 1)[-1] if dotted else ""
    is_import = (isinstance(func, ast.Name) and func.id == "__import__") or last == "import_module"
    is_gs = last in ("getattr", "setattr")
    is_exec = last in ("exec", "eval")
    return is_import, is_gs, is_exec


def _site(rel_path: str, line: int, kind: str, entrypoints: list[str], detail: str = "") -> dict[str, Any]:
    return {
        "path": rel_path,
        "line": line,
        "kind": kind,
        "entrypoints": sorted(set(entrypoints)),
        "detail": detail.strip()[:240],
    }


def scan_python_source(source: str, rel_path: str) -> list[dict[str, Any]]:
    """AST-scan one Python source text; never raises on bad syntax."""
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError:
        return scan_text_source(source, rel_path, kind="string_reference")

    # First pass: import bindings (local name -> canonical entrypoint/module)
    # and node-id sets used to avoid double-counting call targets / dynamic
    # string arguments / docstrings.
    alias_map: dict[str, str] = {}
    func_node_ids: set[int] = set()
    dynamic_string_ids: set[int] = set()
    docstring_ids: set[int] = set()
    # Best-effort same-file string bindings for folded dispatch args:
    # ``name = 'create_' + 'adapter'`` then ``getattr(m, name)``.
    var_map: dict[str, str] = {}
    _assigns: list[tuple[int, str, ast.AST]] = []
    for _node in ast.walk(tree):
        if isinstance(_node, ast.Assign) and len(_node.targets) == 1 and isinstance(_node.targets[0], ast.Name):
            _assigns.append((getattr(_node, "lineno", 0), _node.targets[0].id, _node.value))
        elif isinstance(_node, ast.AnnAssign) and isinstance(_node.target, ast.Name) and _node.value is not None:
            _assigns.append((getattr(_node, "lineno", 0), _node.target.id, _node.value))
    _assigns.sort(key=lambda item: item[0])
    for _ in range(len(_assigns) + 1):
        _changed = False
        for _lineno, _name, _value in _assigns:
            _folded = _fold_string(_value, var_map)
            if _folded is not None and var_map.get(_name) != _folded:
                var_map[_name] = _folded
                _changed = True
        if not _changed:
            break

    def _is_factory_module(module: str, level: int) -> bool:
        if module:
            return (
                module == FACTORY_MODULE
                or module.endswith(f".{FACTORY_MODULE_TOKEN}")
                or module == FACTORY_MODULE_TOKEN
                or module.endswith(".worker_registry")
                or module == "worker_registry"
            )
        return level > 0  # relative `from . import adapter_factory` handled by alias names

    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                docstring_ids.add(id(node.body[0].value))
        if isinstance(node, ast.Call):
            for child in ast.walk(node.func):
                func_node_ids.add(id(child))
            dotted = _dotted_name(node.func) or ""
            _is_import, _is_gs, _is_exec = _is_dynamic_call_name(dotted, node.func)
            if _is_import or _is_gs or _is_exec:
                for arg in list(node.args) + [kw.value for kw in node.keywords]:
                    for const in _strings_in(arg):
                        dynamic_string_ids.add(id(const))
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            factory_mod = _is_factory_module(module, node.level)
            for alias in node.names:
                if alias.name in ENTRYPOINTS and (factory_mod or module):
                    # Only trust the binding when the module plausibly is the
                    # factory; a same-named symbol from an unrelated module is
                    # still recorded when the module path mentions the factory.
                    if factory_mod:
                        alias_map[alias.asname or alias.name] = alias.name
                elif alias.name == FACTORY_MODULE_TOKEN and factory_mod:
                    alias_map[alias.asname or alias.name] = FACTORY_MODULE_TOKEN
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == FACTORY_MODULE or alias.name.endswith(f".{FACTORY_MODULE_TOKEN}"):
                    alias_map[alias.asname or alias.name.split(".")[0]] = FACTORY_MODULE_TOKEN

    sites: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if _is_factory_module(module, node.level):
                for alias in node.names:
                    if alias.name in ENTRYPOINTS:
                        sites.append(_site(rel_path, node.lineno, "static_import", [alias.name],
                                           f"from {module or '.'} import {alias.name}"
                                           + (f" as {alias.asname}" if alias.asname else "")))
                    elif alias.name == FACTORY_MODULE_TOKEN:
                        sites.append(_site(rel_path, node.lineno, "static_import", [FACTORY_MODULE_TOKEN],
                                           f"from {module or '.'} import {alias.name}"))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == FACTORY_MODULE or alias.name.endswith(f".{FACTORY_MODULE_TOKEN}"):
                    sites.append(_site(rel_path, node.lineno, "static_import", [FACTORY_MODULE_TOKEN],
                                       f"import {alias.name}"))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if rel_path == FACTORY_PATH and node.name in ENTRYPOINTS:
                sites.append(_site(rel_path, getattr(node, "lineno", 1), "definition", [node.name],
                                   f"{type(node).__name__} {node.name}"))
        elif isinstance(node, ast.Call):
            dotted = _dotted_name(node.func) or ""
            last = dotted.rsplit(".", 1)[-1] if dotted else ""
            _is_import, _is_gs, _is_exec = _is_dynamic_call_name(dotted, node.func)
            if _is_import:
                for arg in node.args[:1]:
                    hits, folded = _dynamic_hits(arg, var_map, entrypoints_only=False)
                    if hits:
                        shown = folded if folded is not None else arg
                        sites.append(_site(rel_path, node.lineno, "dynamic_import", hits,
                                           f"{dotted or '__import__'}({shown!r})"))
            elif _is_gs and node.args:
                arg = node.args[1] if len(node.args) > 1 else node.args[0]
                hits, folded = _dynamic_hits(arg, var_map, entrypoints_only=True)
                if hits:
                    shown = folded if folded is not None else arg
                    sites.append(_site(rel_path, node.lineno, "string_dispatch", hits,
                                       f"{last}(..., {shown!r})"))
            elif _is_exec and node.args:
                hits, folded = _dynamic_hits(node.args[0], var_map, entrypoints_only=False)
                if hits:
                    shown = folded if folded is not None else node.args[0]
                    sites.append(_site(rel_path, node.lineno, "string_dispatch", hits,
                                       f"{last}({shown!r})"))
            else:
                canonical: str | None = None
                if isinstance(node.func, ast.Name):
                    if node.func.id in alias_map:
                        canonical = alias_map[node.func.id]
                    elif node.func.id in ENTRYPOINTS:
                        canonical = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    if node.func.attr in ENTRYPOINTS:
                        canonical = node.func.attr
                    elif node.func.attr in alias_map:
                        canonical = alias_map[node.func.attr]
                if canonical:
                    sites.append(_site(rel_path, node.lineno, "static_call", [canonical],
                                       f"call to {dotted or canonical}"))
        elif isinstance(node, ast.Attribute) and id(node) not in func_node_ids:
            if node.attr in ENTRYPOINTS:
                sites.append(_site(rel_path, node.lineno, "static_reference", [node.attr],
                                   f"attribute .{node.attr}"))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and id(node) not in func_node_ids:
            if node.id in alias_map:
                sites.append(_site(rel_path, node.lineno, "static_reference", [alias_map[node.id]],
                                   f"name {node.id}"))
            elif node.id in ENTRYPOINTS:
                sites.append(_site(rel_path, node.lineno, "static_reference", [node.id],
                                   f"name {node.id}"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in dynamic_string_ids:
                continue  # already emitted as dynamic_import/string_dispatch
            hits = _matched_entrypoints(node.value)
            if hits:
                kind = "docstring_reference" if id(node) in docstring_ids else "string_reference"
                sites.append(_site(rel_path, node.lineno, kind, hits, repr(node.value)[:200]))
    return sites


def scan_text_source(source: str, rel_path: str, *, kind: str | None = None) -> list[dict[str, Any]]:
    suffix = Path(rel_path).suffix.lower()
    if kind is None:
        if suffix in _CONFIG_SUFFIXES:
            kind = "config_reference"
        elif suffix in _DOC_SUFFIXES:
            kind = "documentation_reference"
        else:
            kind = "string_reference"
    sites: list[dict[str, Any]] = []
    for lineno, line in enumerate(source.splitlines(), 1):
        hits = _matched_entrypoints(line)
        if hits:
            sites.append(_site(rel_path, lineno, kind, hits, line))
    return sites


def _classify(rel_path: str) -> str:
    if rel_path == FACTORY_PATH:
        return "definition"
    if rel_path == PROVER_REL:
        return "self_prover"
    suffix = Path(rel_path).suffix.lower()
    if suffix in _DOC_SUFFIXES:
        return "documentation"
    parts = rel_path.split("/")
    if "tests" in parts or parts[-1].startswith("test_") or parts[-1].endswith("_test.py"):
        return "test"
    if suffix in _CONFIG_SUFFIXES:
        return "config"
    if rel_path.startswith("mas/scripts/"):
        return "tooling"
    if suffix == ".py":
        return "production"
    return "other"


def _allowlist_match(site: dict[str, Any], entries: tuple[dict[str, Any], ...]) -> dict[str, Any] | None:
    for entry in entries:
        if site["path"] != entry["path"]:
            continue
        entrypoints = entry.get("entrypoints")
        if entrypoints and not (set(entrypoints) & set(site["entrypoints"])):
            continue
        kinds = entry.get("kinds")
        if kinds and site["kind"] not in kinds:
            continue
        return entry
    return None


def _apply_approval(site: dict[str, Any], allowlist: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    classification = _classify(site["path"])
    entry = _allowlist_match(site, allowlist)
    if classification in ("definition", "self_prover", "documentation"):
        approved = True
        basis = (
            "factory definition module"
            if classification == "definition"
            else "this prover naming its own search tokens"
            if classification == "self_prover"
            else "documentation is not reachable code"
        )
    elif entry is not None:
        approved = True
        basis = f"allowlisted: {entry.get('justification', '')}"
    else:
        approved = False
        basis = ""
    return {**site, "classification": classification, "approved": approved, "approval_basis": basis}


def load_allowlist_file(path: Path) -> tuple[dict[str, Any], ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data.get("allowlist") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise ValueError(f"allowlist file {path} must be a JSON list or object with an 'allowlist' list")
    normalized: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("path") or not str(entry.get("justification", "")).strip():
            raise ValueError(f"allowlist entry in {path} needs non-empty 'path' and 'justification': {entry!r}")
        item = dict(entry)
        for key in ("entrypoints", "kinds"):
            if key in item and item[key] is not None:
                value = item[key]
                if not isinstance(value, (list, tuple)) or not value or not all(isinstance(v, str) and v for v in value):
                    raise ValueError(f"allowlist entry in {path} needs non-empty string list for '{key}': {entry!r}")
                item[key] = list(value)
        normalized.append(item)
    return tuple(normalized)


def _factory_provenance(repo_root: Path) -> dict[str, Any]:
    factory_file = repo_root / FACTORY_PATH
    info: dict[str, Any] = {
        "path": FACTORY_PATH,
        "module": FACTORY_MODULE,
        "exists": factory_file.is_file(),
        "entrypoints": [],
        "missing_entrypoints": [],
    }
    if not info["exists"]:
        info["missing_entrypoints"] = list(ENTRYPOINTS)
        return info
    try:
        tree = ast.parse(factory_file.read_text(encoding="utf-8", errors="replace"), filename=FACTORY_PATH)
    except SyntaxError:
        info["missing_entrypoints"] = list(ENTRYPOINTS)
        return info
    found: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in ENTRYPOINTS:
            found.setdefault(node.name, getattr(node, "lineno", 1))
    for symbol in ENTRYPOINTS:
        if symbol in found:
            info["entrypoints"].append({"symbol": symbol, "path": FACTORY_PATH, "line": found[symbol]})
        else:
            info["missing_entrypoints"].append(symbol)
    return info


def _deprecation_window(repo_root: Path) -> dict[str, Any]:
    """Report window math only if an ISO-date window-start constant exists."""
    today = date.today().isoformat()
    result: dict[str, Any] = {
        "today": today,
        "window_start": None,
        "window_start_provenance": None,
        "elapsed_days": None,
        "note": (
            "No window-start ISO-date constant found in the factory module; "
            "elapsed-window judgement is an operator/human gate and is not "
            "declared by this prover."
        ),
    }
    factory_file = repo_root / FACTORY_PATH
    if not factory_file.is_file():
        return result
    try:
        tree = ast.parse(factory_file.read_text(encoding="utf-8", errors="replace"), filename=FACTORY_PATH)
    except SyntaxError:
        return result
    for node in ast.walk(tree):
        targets: list[ast.expr] = []
        value: ast.AST | None = None
        if isinstance(node, ast.Assign):
            targets, value = list(node.targets), node.value
        elif isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
            continue
        if not _ISO_DATE_RE.match(value.value):
            continue
        for target in targets:
            name = target.id if isinstance(target, ast.Name) else ""
            upper = name.upper()
            if ("WINDOW" in upper and ("START" in upper or "BEGIN" in upper or "OPEN" in upper)) or (
                "DEPRECAT" in upper and "DATE" in upper
            ):
                try:
                    start = date.fromisoformat(value.value)
                except ValueError:
                    continue
                result["window_start"] = value.value
                result["window_start_provenance"] = f"{FACTORY_PATH}:{getattr(node, 'lineno', 1)}"
                result["elapsed_days"] = (date.today() - start).days
                result["note"] = "Window-start constant found in factory module; math only, approval is an operator/human gate."
                return result
    return result


def _iter_files(repo_root: Path, roots: list[str]) -> tuple[list[Path], dict[str, int]]:
    """Enumerate scannable files plus a skipped-reason breakdown.

    Only candidate text-suffix files are counted as skipped (symlink,
    too_large, not_regular, stat_error); unsupported suffixes and
    ignored directory trees are out of scope, not skips.
    """
    files: set[Path] = set()
    skipped: dict[str, int] = {}

    def _skip(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    for rel in roots:
        root = repo_root / rel
        if root.is_file():
            if root.suffix.lower() in _TEXT_SUFFIXES:
                if root.is_symlink():
                    _skip("symlink")
                else:
                    files.add(root)
            continue
        if not root.is_dir():
            continue
        for directory, child_dirs, child_files in os.walk(root, followlinks=False):
            child_dirs[:] = sorted(
                name for name in child_dirs
                if name not in _IGNORED_PARTS and not name.startswith(".tmp")
            )
            for name in child_files:
                path = Path(directory) / name
                if path.suffix.lower() not in _TEXT_SUFFIXES:
                    continue
                if path.is_symlink():
                    _skip("symlink")
                    continue
                try:
                    file_stat = path.stat()
                except OSError:
                    _skip("stat_error")
                    continue
                if not stat.S_ISREG(file_stat.st_mode):
                    _skip("not_regular")
                    continue
                if file_stat.st_size > _MAX_SCANNED_FILE_BYTES:
                    _skip("too_large")
                    continue
                files.add(path)
    return sorted(files), skipped


def build_report(
    *,
    repo_root: Path | None = None,
    scan_roots: list[str] | None = None,
    allowlist: tuple[dict[str, Any], ...] | None = None,
) -> dict[str, Any]:
    root = (repo_root or REPOSITORY_ROOT).resolve()
    roots = list(scan_roots or DEFAULT_SCAN_ROOTS)
    entries = tuple(DEFAULT_ALLOWLIST if allowlist is None else allowlist)
    files, skipped_by_reason = _iter_files(root, roots)
    factory_info = _factory_provenance(root)
    # Vacuous-pass gate: a missing factory, a missing configured scan
    # root, or an empty scan is a usage/environment error, never a pass.
    errors: list[str] = []
    if not factory_info["exists"]:
        errors.append(f"factory module missing: {FACTORY_PATH}")
    for rel in roots:
        if not (root / rel).exists():
            errors.append(f"scan root missing: {rel}")
    if not files:
        errors.append("no files scanned: configured scan roots yielded zero files")

    def _rel(path: Path) -> str:
        try:
            return path.resolve().relative_to(root).as_posix()
        except ValueError:
            return path.as_posix()

    sites: list[dict[str, Any]] = []
    unparseable_python_files = 0
    for path in files:
        rel_path = _rel(path)
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            skipped_by_reason["read_error"] = skipped_by_reason.get("read_error", 0) + 1
            continue
        # Cheap token pre-filter: most files never name the factory, so skip
        # the AST parse entirely for them (keeps the full-tree scan fast).
        # Files with a dynamic-dispatch token are still AST-scanned even
        # without an intact entrypoint token: split literals such as
        # 'create_' + 'adapter' contain no intact token to match.
        if not any(token in source for token in (*ENTRYPOINTS, FACTORY_MODULE_TOKEN)) and not any(
            token in source for token in _DYNAMIC_SCAN_TOKENS
        ):
            continue
        if path.suffix.lower() == ".py":
            try:
                ast.parse(source, filename=rel_path)
            except SyntaxError:
                unparseable_python_files += 1
            raw = scan_python_source(source, rel_path)
        else:
            raw = scan_text_source(source, rel_path)
        sites.extend(_apply_approval(site, entries) for site in raw)

    sites.sort(key=lambda s: (s["path"], s["line"], s["kind"], tuple(s["entrypoints"])))
    unapproved = [site for site in sites if not site["approved"]]

    by_classification: dict[str, int] = {}
    by_kind: dict[str, int] = {}
    for site in sites:
        by_classification[site["classification"]] = by_classification.get(site["classification"], 0) + 1
        by_kind[site["kind"]] = by_kind.get(site["kind"], 0) + 1

    allowlist_report = []
    for entry in entries:
        matched = sum(1 for site in sites if _allowlist_match(site, (entry,)) is not None)
        allowlist_report.append({**entry, "matched_sites": matched})

    skipped_sorted = dict(sorted(skipped_by_reason.items()))
    skipped_total = sum(skipped_sorted.values())
    return {
        "schema_version": SCHEMA_VERSION,
        "prover": PROVER_REL,
        "factory": factory_info,
        "scope_roots": sorted(roots),
        "scanned_files": len(files),
        "skipped_files": skipped_total,
        "skipped_files_by_reason": skipped_sorted,
        "skipped_breakdown": skipped_sorted,
        "unparseable_python_files": unparseable_python_files,
        "errors": errors,
        "sites": sites,
        "unapproved_sites": unapproved,
        "counts": {
            "sites": len(sites),
            "approved": len(sites) - len(unapproved),
            "unapproved": len(unapproved),
            "skipped_files": skipped_total,
            "by_classification": dict(sorted(by_classification.items())),
            "by_kind": dict(sorted(by_kind.items())),
        },
        "allowlist": allowlist_report,
        "deprecation_window": _deprecation_window(root),
        # Deliberately never "approved": deletion needs the elapsed-window
        # and rollback judgements, which are operator/human gates.
        "removal_decision": "not_evaluated_operator_gate",
        "ok": not unapproved and not errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit the deterministic JSON report")
    parser.add_argument("--check", action="store_true",
                        help="gate mode (default): exit 1 when any unapproved site exists")
    parser.add_argument("--repo-root", type=Path, default=None,
                        help="repository root to scan (default: inferred from this file)")
    parser.add_argument("--allowlist", type=Path, default=None,
                        help="extra JSON allowlist file; entries need path + justification")
    args = parser.parse_args(argv)

    allowlist = DEFAULT_ALLOWLIST
    if args.allowlist is not None:
        try:
            allowlist = DEFAULT_ALLOWLIST + load_allowlist_file(args.allowlist)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"check_adapter_factory_removal: invalid --allowlist: {exc}", file=sys.stderr)
            return 2

    report = build_report(repo_root=args.repo_root, allowlist=allowlist)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        counts = report["counts"]
        print(f"factory: {report['factory']['path']} "
              f"({len(report['factory']['entrypoints'])}/{len(ENTRYPOINTS)} entrypoints present)")
        for entrypoint in report["factory"]["entrypoints"]:
            print(f"  {entrypoint['symbol']} at {entrypoint['path']}:{entrypoint['line']}")
        print(f"scanned_files={report['scanned_files']} skipped_files={report['skipped_files']} sites={counts['sites']} "
              f"approved={counts['approved']} unapproved={counts['unapproved']}")
        print(f"by_classification={counts['by_classification']}")
        print(f"by_kind={counts['by_kind']}")
        for error in report["errors"]:
            print(f"ERROR {error}", file=sys.stderr)
        for site in report["unapproved_sites"]:
            print(f"FAIL unapproved {site['kind']} {site['path']}:{site['line']} "
                  f"entrypoints={','.join(site['entrypoints'])}")
        print("removal_decision=not_evaluated_operator_gate (proof artifact only)")
        if report["errors"]:
            print("FAIL: usage/environment error (see errors)")
        else:
            print("ok" if report["ok"] else "FAIL: unapproved factory callers remain")
    if report["errors"]:
        return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
