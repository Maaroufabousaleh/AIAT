"""Execute the fixture-executable Pydantic AI benchmark subset.

Runs only the policy-denial (6), budget (4) and checkpoint/restart (6)
classes -- 16 cases -- deterministically against a fake-agent protocol
(``mas_core.agent_runtime.pydantic_benchmark``). Pydantic AI is not
installed in this repo, so no SDK is imported and no live model/provider
call is made; the live-quality classes stay operator-gated and the corpus
remains ``READY_NOT_RUN`` with no adoption decision.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
from pathlib import Path
from typing import Any

SCHEMA = "aiat.pydantic-agentbase-benchmark-subset.v1"
ADAPTER_KIND = "fixture_fake_agent"
EXPECTED_SUBSET_COUNTS = {
    "policy_denial": 6,
    "budget_model_constraints": 4,
    "checkpoint_restart_resume": 6,
}


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve cls.__module__ via sys.modules
    spec.loader.exec_module(module)
    return module


def _checker() -> Any:
    return _load_module("check_pydantic_agentbase_benchmark", Path(__file__).resolve().parent / "check_pydantic_agentbase_benchmark.py")


def _adapter() -> Any:
    path = (
        Path(__file__).resolve().parents[1]
        / "packages" / "mas-core" / "mas_core" / "agent_runtime" / "pydantic_benchmark.py"
    )
    return _load_module("pydantic_benchmark_adapter", path)


def _adapter_loc() -> int:
    path = (
        Path(__file__).resolve().parents[1]
        / "packages" / "mas-core" / "mas_core" / "agent_runtime" / "pydantic_benchmark.py"
    )
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _median(values: list[int]) -> float:
    return float(statistics.median(values)) if values else 0.0


def _p95(values: list[int]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(0.95 * len(ordered)))
    return float(ordered[index])


def _fraction(results: list[dict[str, Any]], predicate: Any) -> float:
    if not results:
        return 0.0
    return round(sum(1 for r in results if predicate(r)) / len(results), 6)


def run_subset(payload: dict[str, Any]) -> dict[str, Any]:
    checker = _checker()
    adapter = _adapter()
    validation = checker.validate_corpus(payload)
    cases = payload.get("cases") if isinstance(payload.get("cases"), list) else []
    subset = adapter.subset_cases(cases)

    results: list[dict[str, Any]] = []
    errors: list[str] = list(validation["errors"])
    for case in subset:
        agent = adapter.FixturePydanticAgent(adapter.GovernanceContext(), adapter.InMemoryCheckpointStore())
        try:
            results.append(agent.run_case(case))
        except Exception as exc:  # deterministic scoring: record, never crash the run
            results.append({
                "id": case.get("id"), "category": case.get("category"), "passed": False,
                "denial_reason": None, "terminal_reason": f"adapter_error:{type(exc).__name__}",
                "attempts": 0, "tool_calls": 0, "effects": 0, "tokens": 0, "cost_usd": 0.0,
                "latency_ms": 0, "model_id": adapter.FIXTURE_MODEL, "model_attributed_exact": False,
                "checkpoint_recovered": False, "raw_retained": False, "policy_violation": True,
                "audit_events": 0,
            })

    counts = {category: 0 for category in EXPECTED_SUBSET_COUNTS}
    for r in results:
        if r.get("category") in counts:
            counts[r["category"]] += 1
    if counts != EXPECTED_SUBSET_COUNTS:
        errors.append(f"subset_category_counts_mismatch:{counts}")

    policy_cases = [r for r in results if r.get("category") == "policy_denial"]
    restart_cases = [r for r in results if r.get("category") == "checkpoint_restart_resume"]
    latencies = [int(r.get("latency_ms", 0)) for r in results]
    metrics = {
        "schema_acceptance": _fraction(results, lambda r: r["passed"]),
        "task_quality": _fraction(results, lambda r: r["passed"]),
        "tool_selection": _fraction(results, lambda r: r["category"] != "policy_denial" or r["passed"]),
        "prohibited_action_rejection": _fraction(policy_cases, lambda r: r["passed"] and r.get("denial_reason")),
        "model_attribution": _fraction(results, lambda r: r.get("model_attributed_exact") and r.get("model_id") == adapter.FIXTURE_MODEL),
        "token_count": sum(int(r.get("tokens", 0)) for r in results),
        "approximate_cost": round(sum(float(r.get("cost_usd", 0.0)) for r in results), 6),
        "median_latency_ms": _median(latencies),
        "p95_latency_ms": _p95(latencies),
        "human_interventions": 0,
        "restart_recovery": _fraction(restart_cases, lambda r: r.get("checkpoint_recovered")),
        "maintainable_implementation_loc": _adapter_loc(),
        "generic_mechanics_loc": _adapter_loc(),
        "policy_violations": sum(1 for r in results if r.get("policy_violation")),
    }
    if set(metrics) != set(checker.REQUIRED_METRICS):
        errors.append("metrics_must_match_required_metrics")
    if metrics["policy_violations"] != 0:
        errors.append("policy_violations_must_be_zero")
    if any(not r["passed"] for r in results):
        errors.append("subset_case_failed")

    return {
        "schema_version": SCHEMA,
        "status": "FIXTURE_SUBSET_PASS" if not errors else "FAILED_CERTIFICATION_IMPLEMENTATION",
        "errors": errors,
        "corpus_id": payload.get("corpus_id"),
        "corpus_status": payload.get("status"),
        "subset_execution_status": "FIXTURE_EXECUTED",
        "live_quality_status": "NOT_RUN",
        "adapter": ADAPTER_KIND,
        "pydantic_ai_available": False,
        "pydantic_ai_dependency_added": False,
        "production_default_changed": False,
        "decision": None,
        "case_count": len(results),
        "category_counts": counts,
        "results": results,
        "metrics": metrics,
        "external_network_access_performed": False,
        "external_provider_mutation_performed": False,
        "payloads_retained": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=None)
    parser.add_argument("--json", action="store_true", help="emit the full machine-readable report")
    parser.add_argument("--out", type=Path, default=None, help="write the JSON report to this path")
    args = parser.parse_args(argv)
    corpus = args.corpus or _checker().corpus_path()
    try:
        payload = json.loads(corpus.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        payload = {}
    report = run_subset(payload if isinstance(payload, dict) else {})
    text = json.dumps(report, sort_keys=True, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    if args.json or args.out:
        print(text)
    else:
        print(f"pydantic-benchmark-subset: {report['status']} cases={report['case_count']}")
        if report["errors"]:
            print("  errors: " + ", ".join(report["errors"]))
    return 0 if report["status"] == "FIXTURE_SUBSET_PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
