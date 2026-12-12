"""Unit and seeded-tree tests for check_adapter_factory_removal.py.

The seeded trees live entirely under ``tmp_path``; no test scans the real
repository (the full-tree run is the operator's proof command).
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "check_adapter_factory_removal.py"
PROD_PATH = "mas/apps/demo/service.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_adapter_factory_removal", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mod = _load()

FACTORY_SOURCE = (
    "def create_adapter(manifest, config):\n"
    "    return _load_external_class('x', None)\n"
    "\n"
    "def _load_external_class(module_path, mirror_path):\n"
    "    return object\n"
    "\n"
    "class ExternalWorkerAdapter:\n"
    "    pass\n"
    "\n"
    "class ForkedWorkerAdapter(ExternalWorkerAdapter):\n"
    "    pass\n"
)


def _kinds(source: str, rel_path: str = PROD_PATH) -> list[tuple[str, tuple[str, ...]]]:
    return [
        (site["kind"], tuple(site["entrypoints"]))
        for site in mod.scan_python_source(source, rel_path)
    ]


def _write(repo: Path, rel: str, text: str) -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    # F3: a missing configured scan root is an error, so seeded trees
    # must materialise every default root (empty dirs included).
    for root in mod.DEFAULT_SCAN_ROOTS:
        (repo / root).mkdir(parents=True, exist_ok=True)
    _write(repo, mod.FACTORY_PATH, FACTORY_SOURCE)
    _write(repo, PROD_PATH, "VALUE = 42\n")
    return repo


# --- AST unit cases -------------------------------------------------------


def test_static_import_and_aliased_call() -> None:
    kinds = _kinds(
        "from mas_core.worker_registry.adapter_factory import create_adapter as make\n"
        "make(manifest, config)\n"
    )
    assert ("static_import", ("create_adapter",)) in kinds
    assert ("static_call", ("create_adapter",)) in kinds


def test_module_attribute_call() -> None:
    kinds = _kinds(
        "import mas_core.worker_registry.adapter_factory as af\n"
        "af.ExternalWorkerAdapter(manifest)\n"
    )
    assert ("static_import", ("adapter_factory",)) in kinds
    assert ("static_call", ("ExternalWorkerAdapter",)) in kinds


def test_bare_call_without_import_is_flagged() -> None:
    kinds = _kinds("create_adapter(manifest, config)\n")
    assert ("static_call", ("create_adapter",)) in kinds


def test_dynamic_import_string_is_flagged() -> None:
    kinds = _kinds(
        "import importlib\n"
        "importlib.import_module('mas_core.worker_registry.adapter_factory')\n"
    )
    assert ("dynamic_import", ("adapter_factory",)) in kinds
    # The import string must not be double-counted as a plain reference.
    assert ("string_reference", ("adapter_factory",)) not in kinds


def test_dunder_import_string_is_flagged() -> None:
    kinds = _kinds("__import__('mas_core.worker_registry.adapter_factory')\n")
    assert ("dynamic_import", ("adapter_factory",)) in kinds


def test_getattr_string_dispatch_is_flagged_once() -> None:
    kinds = _kinds("getattr(module, 'ForkedWorkerAdapter')\n")
    assert kinds.count(("string_dispatch", ("ForkedWorkerAdapter",))) == 1
    assert ("string_reference", ("ForkedWorkerAdapter",)) not in kinds


def test_plain_string_reference_is_flagged() -> None:
    kinds = _kinds("name = '_load_external_class'\n")
    assert ("string_reference", ("_load_external_class",)) in kinds


def test_unrelated_code_has_no_sites() -> None:
    assert _kinds("import importlib\nimportlib.import_module('letta')\nVALUE = 1\n") == []


def test_unparseable_python_falls_back_to_line_scan() -> None:
    kinds = _kinds("def broken(:\n    create_adapter(\n")
    assert kinds  # never silently clean


def test_split_literal_getattr_dispatch_is_flagged() -> None:
    kinds = _kinds("getattr(module, 'create_' + 'adapter')\n")
    assert kinds.count(("string_dispatch", ("create_adapter",))) == 1


def test_split_literal_dynamic_import_is_flagged() -> None:
    kinds = _kinds(
        "import importlib\n"
        "importlib.import_module('mas_core.worker_registry.adapter_' + 'factory')\n"
    )
    assert ("dynamic_import", ("adapter_factory",)) in kinds


def test_percent_formatted_getattr_dispatch_is_flagged() -> None:
    kinds = _kinds("getattr(module, 'create_%s' % 'adapter')\n")
    assert ("string_dispatch", ("create_adapter",)) in kinds
    kinds_tuple = _kinds("getattr(module, '%s%s' % ('create_', 'adapter'))\n")
    assert ("string_dispatch", ("create_adapter",)) in kinds_tuple


def test_variable_held_string_dispatch_is_flagged() -> None:
    kinds = _kinds("name = 'create_adapter'\ngetattr(module, name)\n")
    assert ("string_dispatch", ("create_adapter",)) in kinds
    split = _kinds("name = 'create_' + 'adapter'\nimportlib.import_module(name)\n")
    assert ("dynamic_import", ("create_adapter",)) in split


def test_exec_split_literal_dispatch_is_flagged() -> None:
    kinds = _kinds("exec('create_' + 'adapter(manifest)')\n")
    assert ("string_dispatch", ("create_adapter",)) in kinds


# --- Seeded-tree integration ----------------------------------------------


def test_clean_tree_passes_and_reports_provenance(tmp_path: Path) -> None:
    report = mod.build_report(repo_root=_repo(tmp_path))
    assert report["ok"] is True
    assert report["counts"]["unapproved"] == 0
    assert report["factory"]["missing_entrypoints"] == []
    lines = {row["symbol"]: row["line"] for row in report["factory"]["entrypoints"]}
    assert lines == {
        "create_adapter": 1,
        "_load_external_class": 4,
        "ExternalWorkerAdapter": 7,
        "ForkedWorkerAdapter": 10,
    }
    assert report["removal_decision"] == "not_evaluated_operator_gate"


def test_seeded_production_caller_fails(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(
        repo,
        PROD_PATH,
        "from mas_core.worker_registry.adapter_factory import create_adapter\n"
        "create_adapter(manifest, config)\n",
    )
    report = mod.build_report(repo_root=repo)
    assert report["ok"] is False
    unapproved = {(s["path"], s["kind"]) for s in report["unapproved_sites"]}
    assert (PROD_PATH, "static_call") in unapproved
    assert (PROD_PATH, "static_import") in unapproved


def test_seeded_dynamic_import_and_config_reference_fail(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(
        repo,
        PROD_PATH,
        "import importlib\n"
        "importlib.import_module('mas_core.worker_registry.adapter_factory')\n",
    )
    _write(repo, "mas/infra/adapter.yaml", "entrypoint: create_adapter\n")
    report = mod.build_report(repo_root=repo)
    kinds = {s["kind"] for s in report["unapproved_sites"]}
    assert "dynamic_import" in kinds
    assert "config_reference" in kinds
    assert report["ok"] is False


def test_allowlisted_test_and_documentation_sites_do_not_fail(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(
        repo,
        "mas/packages/mas-core/tests/test_external_worker_adapter.py",
        "from mas_core.worker_registry.adapter_factory import ExternalWorkerAdapter\n"
        "ExternalWorkerAdapter(manifest)\n",
    )
    _write(repo, "mas/docs/notes.md", "The create_adapter entrypoint is deprecated.\n")
    report = mod.build_report(repo_root=repo)
    assert report["ok"] is True
    assert report["counts"]["unapproved"] == 0


def test_custom_allowlist_file_approves_seeded_caller(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(
        repo,
        PROD_PATH,
        "from mas_core.worker_registry.adapter_factory import create_adapter\n"
        "create_adapter(manifest, config)\n",
    )
    allowlist_path = _write(
        repo,
        "extra_allowlist.json",
        json.dumps([{"path": PROD_PATH, "justification": "seeded fixture justification"}]),
    )
    entries = mod.DEFAULT_ALLOWLIST + mod.load_allowlist_file(allowlist_path)
    report = mod.build_report(repo_root=repo, allowlist=entries)
    assert report["ok"] is True


def test_split_literal_caller_in_seeded_tree_fails_despite_prefilter(tmp_path: Path) -> None:
    # No intact entrypoint/factory token anywhere in the file: only the
    # relaxed dynamic-token prefilter + constant folding can catch this.
    repo = _repo(tmp_path)
    _write(
        repo,
        PROD_PATH,
        "import importlib\n"
        "getattr(module, 'create_' + 'adapter')\n"
        "importlib.import_module('mas_core.worker_registry.adapter_' + 'factory')\n",
    )
    report = mod.build_report(repo_root=repo)
    assert report["ok"] is False
    kinds = {(s["path"], s["kind"]) for s in report["unapproved_sites"]}
    assert (PROD_PATH, "string_dispatch") in kinds
    assert (PROD_PATH, "dynamic_import") in kinds


def test_docstring_only_allowlist_narrowing_rejects_seeded_call(tmp_path: Path) -> None:
    init_path = "mas/packages/mas-core/mas_core/worker_registry/__init__.py"
    entry = next(e for e in mod.DEFAULT_ALLOWLIST if e["path"] == init_path)
    assert entry.get("kinds") == ["docstring_reference"]

    repo = _repo(tmp_path)
    _write(repo, init_path, '"""Lists the adapter_factory sub-module descriptively."""\n')
    clean = mod.build_report(repo_root=repo)
    assert clean["ok"] is True

    _write(
        repo,
        init_path,
        '"""Lists the adapter_factory sub-module descriptively."""\n'
        "from mas_core.worker_registry.adapter_factory import create_adapter\n"
        "create_adapter(manifest, config)\n",
    )
    report = mod.build_report(repo_root=repo)
    assert report["ok"] is False
    unapproved = {(s["path"], s["kind"]) for s in report["unapproved_sites"]}
    assert (init_path, "static_import") in unapproved
    assert (init_path, "static_call") in unapproved


def test_narrow_shape_allowlist_entries_have_kinds() -> None:
    by_path = {e["path"]: e for e in mod.DEFAULT_ALLOWLIST}
    assert by_path[
        "mas/packages/mas-core/tests/test_architecture_adapter_inventory.py"
    ].get("kinds") == ["string_reference"]
    assert by_path["mas/scripts/check_runtime_adapter_inventory.py"].get("kinds") == [
        "string_reference"
    ]


def test_factory_construction_test_entries_are_kind_narrowed(tmp_path: Path) -> None:
    paths = [
        "mas/packages/mas-core/tests/test_letta_adapter.py",
        "mas/packages/mas-core/tests/test_microsoft_agent_framework_adapter.py",
    ]
    by_path = {e["path"]: e for e in mod.DEFAULT_ALLOWLIST}
    for path in paths:
        entry = by_path[path]
        assert entry.get("kinds") == ["static_import", "static_call", "string_reference"]
        assert "PR-G factory-construction characterization" in entry["justification"]

    source = (
        "from mas_core.worker_registry.adapter_factory import create_adapter\n"
        "MSG = 'create_adapter is deprecated'\n"
        "create_adapter(manifest, config)\n"
    )
    repo = _repo(tmp_path)
    for path in paths:
        _write(repo, path, source)
    assert mod.build_report(repo_root=repo)["ok"] is True

    # Narrowing holds: a dispatch kind outside the entry stays unapproved.
    _write(repo, paths[0], source + "getattr(module, 'create_adapter')\n")
    report = mod.build_report(repo_root=repo)
    assert report["ok"] is False
    unapproved = {(s["path"], s["kind"]) for s in report["unapproved_sites"]}
    assert (paths[0], "string_dispatch") in unapproved


def test_empty_repo_root_is_usage_error_not_ok(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    report = mod.build_report(repo_root=empty)
    assert report["ok"] is False
    assert report["scanned_files"] == 0
    assert report["errors"]
    assert any("factory module missing" in e for e in report["errors"])
    assert any("scan root missing" in e for e in report["errors"])


def test_missing_scan_root_and_missing_factory_are_errors(tmp_path: Path) -> None:
    repo = tmp_path / "partial"
    (repo / "mas/apps").mkdir(parents=True)
    _write(repo, PROD_PATH, "VALUE = 42\n")  # no factory, other roots absent
    report = mod.build_report(repo_root=repo)
    assert report["ok"] is False
    assert any("factory module missing" in e for e in report["errors"])
    assert any("scan root missing" in e for e in report["errors"])


def test_cli_exit_code_two_on_empty_repo(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    exit_code = mod.main(["--repo-root", str(empty), "--json", "--check"])
    report = json.loads(capsys.readouterr().out)
    assert exit_code == 2
    assert report["ok"] is False
    assert report["errors"]


def test_skipped_files_are_counted_with_reasons(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    link = repo / "mas/apps/demo/linked.py"
    try:
        link.symlink_to(repo / PROD_PATH)
    except OSError:
        pytest.skip("symlinks unavailable")
    report = mod.build_report(repo_root=repo)
    assert report["skipped_files"] >= 1
    assert report["skipped_files_by_reason"]["symlink"] == 1
    assert report["counts"]["skipped_files"] == report["skipped_files"]


def test_allowlist_entry_without_justification_is_rejected(tmp_path: Path) -> None:
    bad = _write(tmp_path, "bad.json", json.dumps([{"path": PROD_PATH}]))
    with pytest.raises(ValueError, match="justification"):
        mod.load_allowlist_file(bad)


def test_report_is_deterministic(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(repo, PROD_PATH, "create_adapter(manifest, config)\n")
    first = mod.build_report(repo_root=repo)
    second = mod.build_report(repo_root=repo)
    assert first == second


def test_window_start_constant_enables_elapsed_math_only(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(
        repo,
        mod.FACTORY_PATH,
        'FACTORY_DEPRECATION_WINDOW_START = "2026-01-01"\n' + FACTORY_SOURCE,
    )
    report = mod.build_report(repo_root=repo)
    window = report["deprecation_window"]
    assert window["window_start"] == "2026-01-01"
    assert isinstance(window["elapsed_days"], int) and window["elapsed_days"] >= 0
    # Even with window math, the prover never declares removal approved.
    assert report["removal_decision"] == "not_evaluated_operator_gate"


def test_no_window_constant_reports_null_math(tmp_path: Path) -> None:
    report = mod.build_report(repo_root=_repo(tmp_path))
    assert report["deprecation_window"]["window_start"] is None
    assert report["deprecation_window"]["elapsed_days"] is None


def test_cli_json_and_exit_code_on_seeded_tree(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _repo(tmp_path)
    _write(repo, PROD_PATH, "create_adapter(manifest, config)\n")
    exit_code = mod.main(["--repo-root", str(repo), "--json", "--check"])
    report = json.loads(capsys.readouterr().out)
    assert exit_code == 1
    assert report["ok"] is False
    assert report["counts"]["unapproved"] >= 1
