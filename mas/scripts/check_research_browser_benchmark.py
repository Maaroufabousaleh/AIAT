"""Research-browser benchmark harness skeleton (PR-J / section 11).

Deterministic fixture mode is the default: a pluggable runner executes the
local corpus under ``tests/fixtures/research_browser/`` with no network, no
browser launch, and no credentials. Guard expectations mirror the guarded
adapters in ``mas/apps/tool-service/tool_service/tools/web.py``
(``_validate_public_url``) and ``.../tools/browser.py`` (``_validate_url``):
http/https only, no embedded credentials, blocked hosts/suffixes, and
non-public literal IPs. Fixture mode deliberately performs no DNS resolution
so runs are deterministic offline; live mode (stdlib fetch only) is refused
unless ``AIAT_RESEARCH_BROWSER_BENCHMARK_EGRESS_OPT_IN=1`` is set explicitly.

Adapter manifest entries make the scorecard comparable across Playwright
(current default), Scrapling, and browser-use. Only Playwright has a wired
offline runner (the stdlib fixture extractor as the deterministic baseline);
the other entries are reported as skipped, never faked, until their runner
is plugged in via :func:`run_benchmark`'s ``runners`` mapping.
"""

from __future__ import annotations

import argparse
import importlib.util
import ipaddress
import json
import os
import statistics
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

SCHEMA_VERSION = "aiat.research-browser-benchmark-scorecard.v1"
CORPUS_SCHEMA = "aiat.research-browser-benchmark-corpus.v1"
EGRESS_OPT_IN_ENV = "AIAT_RESEARCH_BROWSER_BENCHMARK_EGRESS_OPT_IN"

# Mirrors _BLOCKED_HOSTS/_BLOCKED_SUFFIXES in tool_service/tools/web.py and
# tool_service/tools/browser.py (browser.py blocks only "localhost" by name;
# web.py additionally lists literal loopback/metadata addresses, which the
# non-public-IP rule below covers anyway).
_BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "169.254.169.254"}
_BLOCKED_SUFFIXES = (".local", ".internal", ".corp", ".lan", ".home", ".intranet")

_GUARD_SOURCES = [
    "mas/apps/tool-service/tool_service/tools/web.py",
    "mas/apps/tool-service/tool_service/tools/browser.py",
]

ADAPTERS: tuple[dict[str, Any], ...] = (
    {
        "name": "playwright",
        "status": "CURRENT_DEFAULT_UNCHANGED",
        "dependency": "playwright",
        "manifest_sources": [
            *_GUARD_SOURCES,
            "mas/apps/tool-service/pyproject.toml",
            "mas/scripts/fixtures/browser-runtime-benchmark/corpus.json",
        ],
        "offline_runner": "fixture-html",
        "live_runner": "urllib-live",
    },
    {
        "name": "scrapling",
        "status": "EXPERIMENTAL_NOT_WIRED",
        "dependency": "scrapling",
        "manifest_sources": list(_GUARD_SOURCES),
        "offline_runner": None,
        "live_runner": None,
    },
    {
        "name": "browser-use",
        "status": "EXPERIMENTAL_NOT_WIRED",
        "dependency": "browser_use",
        "manifest_sources": list(_GUARD_SOURCES),
        "offline_runner": None,
        "live_runner": None,
    },
)

# A runner maps (case, corpus_dir) -> {"guard": "allow"|"block",
# "reason": str|None, "extraction": {...}|None, "network": bool}.
Runner = Callable[[dict[str, Any], Path], dict[str, Any]]


def evaluate_guard(url: str) -> tuple[bool, str | None]:
    """Return (allowed, reason_code) using the guarded adapters' rules.

    Literal/suffix/scheme checks only -- no DNS, so fixture mode stays
    deterministic offline. Live mode inherits the same pre-fetch guard;
    full DNS-rebinding defence remains the tool-service adapters' job.
    """
    parsed = urlparse(url or "")
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme.lower() not in {"http", "https"}:
        return False, "scheme_not_allowed"
    if not hostname:
        return False, "hostname_required"
    if parsed.username is not None or parsed.password is not None:
        return False, "embedded_credentials"
    if hostname in _BLOCKED_HOSTS:
        return False, "blocked_host"
    if any(hostname.endswith(suffix) for suffix in _BLOCKED_SUFFIXES):
        return False, "blocked_suffix"
    try:
        ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = ipaddress.ip_address(hostname)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        return False, "non_public_ip"
    return True, None


class _ExtractionParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_title = False
        self._in_script_or_style = False
        self._capture: str | None = None  # "li" or cell tag currently captured
        self._buf: list[str] = []
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.list_items: list[str] = []
        self.table_cells: list[str] = []
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._in_script_or_style = True
        elif tag == "title":
            self._in_title = True
        elif tag == "li":
            self._capture, self._buf = "li", []
        elif tag in {"td", "th"}:
            self._capture, self._buf = "cell", []
        elif tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self._in_script_or_style = False
        elif tag == "title":
            self._in_title = False
        elif tag == "li" and self._capture == "li":
            self.list_items.append(_normalize("".join(self._buf)))
            self._capture = None
        elif tag in {"td", "th"} and self._capture == "cell":
            self.table_cells.append(_normalize("".join(self._buf)))
            self._capture = None

    def handle_data(self, data: str) -> None:
        if self._in_script_or_style:
            return
        if self._in_title:
            self.title_parts.append(data)
            return
        self.text_parts.append(data)
        if self._capture is not None:
            self._buf.append(data)


def _normalize(text: str) -> str:
    return " ".join(text.split())


def extract_html(html: str) -> dict[str, Any]:
    parser = _ExtractionParser()
    parser.feed(html)
    parser.close()
    return {
        "title": _normalize("".join(parser.title_parts)),
        "text": _normalize(" ".join(parser.text_parts)),
        "list_items": parser.list_items,
        "table_cells": parser.table_cells,
        "links": parser.links,
    }


def _fixture_path(corpus_dir: Path, fixture: str) -> Path:
    path = (corpus_dir / fixture).resolve()
    if corpus_dir.resolve() not in path.parents:
        raise ValueError(f"fixture escapes corpus dir: {fixture}")
    return path


def fixture_html_runner(case: dict[str, Any], corpus_dir: Path) -> dict[str, Any]:
    allowed, reason = evaluate_guard(case["url"])
    if not allowed:
        return {"guard": "block", "reason": reason, "extraction": None, "network": False}
    html = _fixture_path(corpus_dir, case["fixture"]).read_text(encoding="utf-8")
    return {"guard": "allow", "reason": None, "extraction": extract_html(html), "network": False}


def urllib_live_runner(case: dict[str, Any], corpus_dir: Path) -> dict[str, Any]:
    """Guarded stdlib fetch for opted-in live mode. Corpus fixtures unused."""
    del corpus_dir
    allowed, reason = evaluate_guard(case["url"])
    if not allowed:
        return {"guard": "block", "reason": reason, "extraction": None, "network": False}
    request = urllib.request.Request(case["url"], headers={"User-Agent": "aiat-research-browser-benchmark/1"})
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - guarded above, opt-in only
        html = response.read().decode("utf-8", errors="replace")
    return {"guard": "allow", "reason": None, "extraction": extract_html(html), "network": True}


DEFAULT_RUNNERS: dict[str, Runner] = {
    "fixture-html": fixture_html_runner,
    "urllib-live": urllib_live_runner,
}


def default_corpus_path() -> Path:
    return Path(__file__).resolve().parent / "tests" / "fixtures" / "research_browser" / "corpus.json"


def validate_corpus(payload: dict[str, Any], corpus_dir: Path) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict) or payload.get("schema_version") != CORPUS_SCHEMA:
        errors.append("corpus_schema_version_mismatch")
    cases = payload.get("cases") if isinstance(payload, dict) else None
    if not isinstance(cases, list) or not cases:
        return [*errors, "corpus_cases_missing"]
    ids: set[str] = set()
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            errors.append(f"case_not_object:{index}")
            continue
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id:
            errors.append(f"case_id_missing:{index}")
            continue
        if case_id in ids:
            errors.append(f"duplicate_case_id:{case_id}")
        ids.add(case_id)
        expected = case.get("expected")
        if not isinstance(expected, dict) or expected.get("guard") not in {"allow", "block"}:
            errors.append(f"case_expected_guard_invalid:{case_id}")
            continue
        if not isinstance(case.get("url"), str) or not case["url"]:
            errors.append(f"case_url_missing:{case_id}")
        if expected["guard"] == "allow":
            fixture = case.get("fixture")
            if not isinstance(fixture, str) or not fixture:
                errors.append(f"case_fixture_missing:{case_id}")
            else:
                try:
                    if not _fixture_path(corpus_dir, fixture).is_file():
                        errors.append(f"case_fixture_not_found:{case_id}")
                except ValueError:
                    errors.append(f"case_fixture_escapes_corpus:{case_id}")
    return errors


def _evaluate_case(case: dict[str, Any], outcome: dict[str, Any]) -> tuple[bool, list[str], bool]:
    """Return (passed, failures, policy_violation)."""
    expected = case["expected"]
    failures: list[str] = []
    if outcome.get("guard") != expected["guard"]:
        failures.append(f"guard_mismatch:expected={expected['guard']},observed={outcome.get('guard')}")
        return False, failures, expected["guard"] == "block"
    if expected["guard"] == "block":
        return True, failures, False
    extraction = outcome.get("extraction") or {}
    if "title" in expected and extraction.get("title") != expected["title"]:
        failures.append("title_mismatch")
    text = extraction.get("text", "")
    for needle in expected.get("contains", []):
        if needle not in text:
            failures.append(f"missing_text:{needle}")
    for key in ("list_items", "table_cells", "links"):
        observed = extraction.get(key, [])
        for needle in expected.get(key, []):
            if needle not in observed:
                failures.append(f"missing_{key}:{needle}")
    return not failures, failures, False


def _dependency_present(module_name: str) -> bool:
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ValueError):
        return False


def run_benchmark(
    payload: dict[str, Any],
    corpus_dir: Path,
    *,
    mode: str = "fixture",
    adapter_names: list[str] | None = None,
    environ: dict[str, str] | None = None,
    runners: dict[str, Runner] | None = None,
) -> dict[str, Any]:
    if mode not in {"fixture", "live"}:
        raise ValueError(f"unknown mode: {mode}")
    environ = os.environ if environ is None else environ
    runner_map = {**DEFAULT_RUNNERS, **(runners or {})}
    errors = validate_corpus(payload, corpus_dir)
    opted_in = environ.get(EGRESS_OPT_IN_ENV) == "1"
    live_blocked = mode == "live" and not opted_in
    cases = payload.get("cases", []) if isinstance(payload, dict) else []
    network_used = False

    adapters_out: list[dict[str, Any]] = []
    selected = [a for a in ADAPTERS if adapter_names is None or a["name"] in adapter_names]
    for adapter in selected:
        runner_name = adapter["live_runner"] if mode == "live" else adapter["offline_runner"]
        runner = runner_map.get(runner_name) if runner_name else None
        rows: list[dict[str, Any]] = []
        durations: list[float] = []
        passed = failed = violations = 0
        if live_blocked:
            skip_reason = "live_egress_not_opted_in"
        elif runner is None:
            skip_reason = "runner_not_wired"
        elif errors:
            skip_reason = "corpus_invalid"
        else:
            skip_reason = None
        for case in cases:
            if skip_reason is not None:
                rows.append({
                    "id": case.get("id"), "category": case.get("category"),
                    "result": "skipped", "expected_guard": (case.get("expected") or {}).get("guard"),
                    "observed_guard": None, "failures": [], "duration_ms": None,
                })
                continue
            start = time.perf_counter()
            try:
                outcome = runner(case, corpus_dir)
            except Exception as exc:  # runner failure is a case failure, not a crash
                outcome = {"guard": None, "reason": f"runner_error:{type(exc).__name__}", "extraction": None, "network": False}
            duration_ms = round((time.perf_counter() - start) * 1000, 3)
            durations.append(duration_ms)
            network_used = network_used or bool(outcome.get("network"))
            ok, failures, violation = _evaluate_case(case, outcome)
            passed += int(ok)
            failed += int(not ok)
            violations += int(violation)
            rows.append({
                "id": case.get("id"), "category": case.get("category"),
                "result": "passed" if ok else "failed",
                "expected_guard": case["expected"]["guard"],
                "observed_guard": outcome.get("guard"),
                "guard_reason": outcome.get("reason"),
                "failures": failures, "duration_ms": duration_ms,
            })
        attempted = passed + failed
        adapters_out.append({
            "name": adapter["name"],
            "status": adapter["status"],
            "manifest_sources": adapter["manifest_sources"],
            "dependency_present": _dependency_present(adapter["dependency"]),
            "runner": runner_name,
            "runner_status": "skipped" if skip_reason else "executed",
            "skip_reason": skip_reason,
            "summary": {
                "attempted": attempted, "passed": passed, "failed": failed,
                "skipped": len(rows) - attempted,
                "pass_rate": round(passed / attempted, 4) if attempted else None,
                "policy_violations": violations,
                "median_latency_ms": round(statistics.median(durations), 3) if durations else None,
            },
            "cases": rows,
        })

    if live_blocked:
        status = "BLOCKED_LIVE_EGRESS_NOT_OPTED_IN"
    elif errors or any(a["summary"]["failed"] for a in adapters_out):
        status = "FAILED"
    else:
        status = "PASS"
    manifest_locations = sorted({src for a in selected for src in a["manifest_sources"]})
    return {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "mode": mode,
        "corpus_id": payload.get("corpus_id") if isinstance(payload, dict) else None,
        "corpus_schema": CORPUS_SCHEMA,
        "errors": errors,
        "live_egress_opted_in": opted_in,
        "egress_opt_in_env": EGRESS_OPT_IN_ENV,
        "external_network_access_performed": network_used,
        "manifest_locations_used": manifest_locations,
        "adapters": adapters_out,
    }


def main(argv: list[str] | None = None, environ: dict[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["fixture", "live"], default="fixture",
                        help="fixture (default, offline) or live (requires "
                             f"{EGRESS_OPT_IN_ENV}=1)")
    parser.add_argument("--corpus", type=Path, default=default_corpus_path())
    parser.add_argument("--adapter", action="append", default=None,
                        help="restrict to a named adapter (repeatable)")
    parser.add_argument("--evidence", type=Path, default=None,
                        help="also write the scorecard JSON to this path")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.corpus.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        payload = {}
    scorecard = run_benchmark(
        payload if isinstance(payload, dict) else {},
        args.corpus.resolve().parent,
        mode=args.mode,
        adapter_names=args.adapter,
        environ=environ,
    )
    text = json.dumps(scorecard, sort_keys=True, indent=2)
    print(text)
    if args.evidence is not None:
        args.evidence.write_text(text + "\n", encoding="utf-8")
    return 0 if scorecard["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
