"""Umbrella drift check for every AIAT HTTP contract artifact.

Runs, in sequence:

* ``check_api_contract.py`` -- orchestrator OpenAPI, protocol schema, and
  the generated TypeScript/Python SDKs (plus the BFF/stream sections it
  shares provenance with);
* ``bff_spec_gen.py --check`` -- dashboard BFF route inventory;
* ``stream_spec_registry.py --check`` -- streaming/SSE endpoint registry.

Prints one JSON report aggregating all three; exits nonzero when any check
fails.  Runnable from the repository root or from ``mas/`` with plain
``python3 mas/scripts/check_api_contract_drift.py`` (in the project
environment, as with ``check_api_contract.py`` itself): every script path
is resolved relative to this file, never to the caller's cwd.

``--write`` regenerates every artifact first, then re-runs the checks, so
the report always describes the post-write tree.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
_CHECKS: tuple[tuple[str, str], ...] = (
    ("api_contract", "check_api_contract.py"),
    ("dashboard_bff", "bff_spec_gen.py"),
    ("stream_registry", "stream_spec_registry.py"),
)


def _run(script_name: str, *, write: bool) -> dict[str, Any]:
    script = SCRIPTS_DIR / script_name
    argv = [sys.executable, str(script)]
    if write:
        argv.append("--write")
    else:
        argv.append("--check")
    argv.append("--json")
    # check_api_contract.py has no --check flag (verification is its default
    # mode); --write is honoured there too.
    if script_name == "check_api_contract.py" and not write:
        argv.remove("--check")
    try:
        result = subprocess.run(argv, check=False, capture_output=True, text=True)
    except OSError as exc:
        return {"errors": [f"{script_name}: unable to run: {exc}"], "exit_code": 1, "status": "fail"}
    try:
        report = json.loads(result.stdout)
        if not isinstance(report, dict):
            raise ValueError("report is not a JSON object")
    except (json.JSONDecodeError, ValueError) as exc:
        tail = (result.stderr or result.stdout or "").strip().splitlines()[-1:] or [""]
        return {
            "errors": [f"{script_name}: unable to parse JSON report: {exc}; {tail[0]}"],
            "exit_code": result.returncode or 1,
            "status": "fail",
        }
    report["exit_code"] = result.returncode
    if result.returncode != 0 and report.get("status") != "fail":
        report["status"] = "fail"
        report.setdefault("errors", []).append(f"{script_name}: exited {result.returncode}")
    return report


def run(*, write: bool = False) -> tuple[dict[str, Any], list[str]]:
    checks: dict[str, Any] = {}
    errors: list[str] = []
    for name, script_name in _CHECKS:
        report = _run(script_name, write=write)
        checks[name] = report
        if report.get("status") != "pass" or report.get("exit_code") != 0:
            for error in report.get("errors") or []:
                errors.append(f"{name}: {error}")
            if not report.get("errors"):
                errors.append(f"{name}: {script_name} failed (exit {report.get('exit_code')})")
    return {"checks": checks, "status": "fail" if errors else "pass"}, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate artifacts, then verify")
    parser.add_argument("--check", action="store_true", help="verify only (the default)")
    parser.add_argument("--json", action="store_true", help="emit a JSON report (the default output)")
    args = parser.parse_args(argv)

    report, errors = run(write=args.write)
    print(json.dumps({**report, "errors": errors}, sort_keys=True))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
