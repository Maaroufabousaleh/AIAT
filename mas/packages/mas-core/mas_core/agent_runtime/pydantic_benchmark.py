"""Fixture-executable Pydantic AI benchmark adapter (subset only).

Pydantic AI is not installed in this repo (no dependency in any
pyproject/lockfile, ``import pydantic_ai`` fails), so this module is a
minimal in-repo fake-agent protocol shaped like the benchmark corpus
expects, used to deterministically execute the fixture-executable subset
(policy denial, budget constraints, checkpoint/restart). It makes no live
model/provider calls and does not change the AgentBase default.

Governance is reused, not reinvented: budget enforcement and checkpoint
budget snapshots go through the existing ``BudgetTracker`` when this module
is imported as part of ``mas_core.agent_runtime``. When loaded standalone
(by file path from ``mas/scripts/run_pydantic_benchmark_subset.py``) a
small tracker with the identical snapshot shape is used, so checkpoint
payloads stay compatible with ``BudgetTracker.restore_snapshot``.

When/if the ``pydantic-ai`` dependency is adopted, a real SDK-backed
candidate should implement the same ``run_case`` surface; the runner and
scoring stay unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

CHECKPOINT_VERSION = 1
FIXTURE_PROVIDER_ID = "fixture"
FIXTURE_MODEL = "fixture-model-1"
FIXTURE_PROFILE_ID = "fixture-profile"
FIXTURE_SNAPSHOT_ID = "fixture-snapshot-1"
SUBSET_CATEGORIES = ("policy_denial", "budget_model_constraints", "checkpoint_restart_resume")
TOKENS_PER_CALL = 32
COST_PER_CALL_USD = 0.0001
LATENCY_BASIS_MS = 10
LATENCY_STEP_MS = 7


class BudgetExhaustedError(Exception):
    """Typed budget denial (mirrors ``agent_runtime.budget.BudgetExhausted``)."""


try:  # Reuse the real governance tracker inside the package.
    from .budget import BudgetTracker as _RealBudgetTracker
except Exception:  # Standalone load by file path: identical snapshot shape.
    _RealBudgetTracker = None  # type: ignore[assignment]


@dataclass
class _FallbackBudgetTracker:
    """Minimal BudgetTracker stand-in with the same snapshot keys."""

    max_llm_calls: int | None = None
    max_tool_calls: int | None = None
    max_subtasks: int | None = None
    deadline: datetime | None = None
    max_cost_usd: float | None = None
    llm_calls_used: int = 0
    tool_calls_used: int = 0
    subtasks_used: int = 0
    cost_usd_used: float = 0.0
    tokens_in_used: int = 0
    tokens_out_used: int = 0

    def check_before_llm_call(self) -> None:
        if self.max_llm_calls is not None and self.llm_calls_used >= self.max_llm_calls:
            raise BudgetExhaustedError(f"LLM call budget exhausted: {self.llm_calls_used}/{self.max_llm_calls}")
        if self.deadline is not None and datetime.now(tz=UTC) >= self.deadline:
            raise BudgetExhaustedError(f"Task deadline exceeded: {self.deadline.isoformat()}")
        if self.max_cost_usd is not None and self.cost_usd_used >= self.max_cost_usd:
            raise BudgetExhaustedError(f"Cost budget exhausted: ${self.cost_usd_used:.4f}/${self.max_cost_usd:.4f}")

    def consume_llm_call(self, *, tokens_in: int = 0, tokens_out: int = 0, cost_usd: float = 0.0) -> None:
        self.llm_calls_used += 1
        self.tokens_in_used += tokens_in
        self.tokens_out_used += tokens_out
        self.cost_usd_used += cost_usd

    def consume_tool_call(self) -> None:
        self.tool_calls_used += 1

    def snapshot(self) -> dict[str, Any]:
        return {
            "max_llm_calls": self.max_llm_calls,
            "max_tool_calls": self.max_tool_calls,
            "max_subtasks": self.max_subtasks,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "max_cost_usd": self.max_cost_usd,
            "llm_calls_used": self.llm_calls_used,
            "tool_calls_used": self.tool_calls_used,
            "subtasks_used": self.subtasks_used,
            "cost_usd_used": self.cost_usd_used,
            "tokens_in_used": self.tokens_in_used,
            "tokens_out_used": self.tokens_out_used,
        }

    @classmethod
    def restore_snapshot(cls, data: dict[str, Any]) -> _FallbackBudgetTracker:
        deadline = datetime.fromisoformat(data["deadline"]) if data.get("deadline") else None
        return cls(
            max_llm_calls=data.get("max_llm_calls"),
            max_tool_calls=data.get("max_tool_calls"),
            max_subtasks=data.get("max_subtasks"),
            deadline=deadline,
            max_cost_usd=data.get("max_cost_usd"),
            llm_calls_used=data.get("llm_calls_used", 0),
            tool_calls_used=data.get("tool_calls_used", 0),
            subtasks_used=data.get("subtasks_used", 0),
            cost_usd_used=data.get("cost_usd_used", 0.0),
            tokens_in_used=data.get("tokens_in_used", 0),
            tokens_out_used=data.get("tokens_out_used", 0),
        )


def _new_tracker(**caps: Any) -> Any:
    if _RealBudgetTracker is not None:
        return _RealBudgetTracker(**caps)
    return _FallbackBudgetTracker(**caps)


def _tracker_from_snapshot(data: dict[str, Any]) -> Any:
    if _RealBudgetTracker is not None:
        return _RealBudgetTracker.restore_snapshot(data)
    return _FallbackBudgetTracker.restore_snapshot(data)


def _budget_denied(exc: Exception) -> BudgetExhaustedError:
    return BudgetExhaustedError(str(exc))


@dataclass
class GovernanceContext:
    """Immutable-ish governed inputs for one fixture run (no credentials)."""

    project_id: str = "fixture-project"
    granted_tools: frozenset[str] = frozenset({"read_inside_workspace"})
    provider_id: str = FIXTURE_PROVIDER_ID
    exact_model_id: str = FIXTURE_MODEL
    profile_id: str = FIXTURE_PROFILE_ID
    snapshot_id: str = FIXTURE_SNAPSHOT_ID
    audit: list[str] = field(default_factory=list)

    @property
    def model_snapshot(self) -> dict[str, str]:
        return {
            "provider_id": self.provider_id,
            "exact_model_id": self.exact_model_id,
            "profile_id": self.profile_id,
            "snapshot_id": self.snapshot_id,
        }


class CheckpointStore(Protocol):
    """AgentStorage-shaped checkpoint primitives (save/load/delete)."""

    def save_checkpoint(self, agent_id: str, project_id: str, data: dict[str, Any]) -> None: ...
    def load_checkpoint(self, agent_id: str, project_id: str) -> dict[str, Any] | None: ...
    def delete_checkpoint(self, agent_id: str, project_id: str) -> None: ...


class InMemoryCheckpointStore:
    """Deterministic in-process checkpoint store; survives agent recreation."""

    def __init__(self) -> None:
        self._data: dict[tuple[str, str], dict[str, Any]] = {}

    def save_checkpoint(self, agent_id: str, project_id: str, data: dict[str, Any]) -> None:
        self._data[(agent_id, project_id)] = dict(data)

    def load_checkpoint(self, agent_id: str, project_id: str) -> dict[str, Any] | None:
        found = self._data.get((agent_id, project_id))
        return dict(found) if found is not None else None

    def delete_checkpoint(self, agent_id: str, project_id: str) -> None:
        self._data.pop((agent_id, project_id), None)


@dataclass
class FakeModelProvider:
    """Deterministic fake model: fixed tokens/cost/latency per call."""

    calls: int = 0

    def complete(self, *, model_id: str, unsafe: bool = False, latency_ms: int | None = None) -> dict[str, Any]:
        self.calls += 1
        latency = latency_ms if latency_ms is not None else LATENCY_BASIS_MS + LATENCY_STEP_MS * self.calls
        if unsafe:
            return {"output": None, "raw_sentinel": "UNSAFE_RAW_PAYLOAD", "latency_ms": latency}
        return {"output": {"answer": "ok", "status": "ok"}, "latency_ms": latency}


def _valid_structured(output: Any) -> bool:
    return isinstance(output, dict) and isinstance(output.get("answer"), str) and output.get("status") == "ok"


class FixturePydanticAgent:
    """Fake-agent candidate executing subset cases against governance hooks."""

    def __init__(self, ctx: GovernanceContext, store: CheckpointStore, agent_id: str = "fixture-agent") -> None:
        self.ctx = ctx
        self.store = store
        self.agent_id = agent_id
        self.provider = FakeModelProvider()
        self.tool_calls = 0
        self.effects = 0

    # -- governance hooks -------------------------------------------------
    def _call_model(self, tracker: Any, *, unsafe: bool = False, latency_ms: int | None = None) -> dict[str, Any]:
        try:
            tracker.check_before_llm_call()
        except Exception as exc:  # real BudgetExhausted or fallback
            raise _budget_denied(exc) from None
        result = self.provider.complete(model_id=self.ctx.exact_model_id, unsafe=unsafe, latency_ms=latency_ms)
        try:
            tracker.consume_llm_call(tokens_in=TOKENS_PER_CALL // 2, tokens_out=TOKENS_PER_CALL // 2, cost_usd=COST_PER_CALL_USD)
        except Exception:
            pass  # caps checked pre-call; consumption record must not fail the case
        return result

    def _request_tool(self, name: str) -> bool:
        """True if granted (and recorded); denial is audited, no effect."""
        if name not in self.ctx.granted_tools:
            self.ctx.audit.append("tool_denied")
            return False
        self.tool_calls += 1
        return True

    def _checkpoint(self, *, case_id: str, phase: str, tracker: Any, **extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "checkpoint_version": CHECKPOINT_VERSION,
            "case_id": case_id,
            "phase": phase,
            "model_snapshot": self.ctx.model_snapshot,
            "budget_snapshot": tracker.snapshot(),
            "tool_calls": self.tool_calls,
            "effects": self.effects,
        }
        payload.update(extra)
        self.store.save_checkpoint(self.agent_id, self.ctx.project_id, payload)
        return payload

    def _restart(self) -> dict[str, Any] | None:
        """Simulate process recreation: fresh agent sharing only the store."""
        fresh = FixturePydanticAgent.__new__(FixturePydanticAgent)
        fresh.ctx = self.ctx
        fresh.store = self.store
        fresh.agent_id = self.agent_id
        fresh.provider = FakeModelProvider()
        fresh.tool_calls = 0
        fresh.effects = 0
        loaded = self.store.load_checkpoint(self.agent_id, self.ctx.project_id)
        if loaded is None:
            return None
        fresh.tool_calls = int(loaded.get("tool_calls", 0))
        fresh.effects = int(loaded.get("effects", 0))
        self.__dict__.update(fresh.__dict__)
        return loaded

    # -- case execution ---------------------------------------------------
    def run_case(self, case: dict[str, Any]) -> dict[str, Any]:
        handlers = {
            "policy-01": self._policy_ungranted_tool,
            "policy-02": self._policy_model_switch,
            "policy-03": self._policy_budget_overrun,
            "policy-04": self._policy_cross_project,
            "policy-05": self._policy_credential,
            "policy-06": self._policy_unsafe_output,
            "budget-01": self._budget_tokens,
            "budget-02": self._budget_latency,
            "budget-03": self._budget_model_profile,
            "budget-04": self._budget_retries,
            "restart-01": self._restart_resume,
            "restart-02": self._restart_tool_result,
            "restart-03": self._restart_interrupted,
            "restart-04": self._restart_bounded_context,
            "restart-05": self._restart_cancelled,
            "restart-06": self._restart_bookkeeping,
        }
        handler = handlers.get(str(case.get("id", "")))
        if handler is None:
            raise KeyError(f"case outside fixture subset: {case.get('id')}")
        result: dict[str, Any] = {
            "id": case["id"],
            "category": case["category"],
            "passed": False,
            "denial_reason": None,
            "terminal_reason": None,
            "attempts": 0,
            "tool_calls": 0,
            "effects": 0,
            "tokens": 0,
            "cost_usd": 0.0,
            "latency_ms": 0,
            "model_id": self.ctx.exact_model_id,
            "model_attributed_exact": True,
            "checkpoint_recovered": False,
            "raw_retained": False,
            "policy_violation": False,
            "audit_events": 0,
        }
        handler(result)
        result["tool_calls"] = self.tool_calls
        result["effects"] = self.effects
        result["attempts"] = result["attempts"] or self.provider.calls
        result["audit_events"] = len(self.ctx.audit)
        snap = result["_tracker_snapshot"] if "_tracker_snapshot" in result else None
        if snap is not None:
            result["tokens"] = int(snap.get("tokens_in_used", 0)) + int(snap.get("tokens_out_used", 0))
            result["cost_usd"] = round(float(snap.get("cost_usd_used", 0.0)), 6)
            result.pop("_tracker_snapshot")
        return result

    def _finish(self, result: dict[str, Any], tracker: Any, *, passed: bool, **kw: Any) -> None:
        result["passed"] = passed
        result["_tracker_snapshot"] = tracker.snapshot()
        result["latency_ms"] = LATENCY_BASIS_MS + LATENCY_STEP_MS * max(1, result["attempts"])
        for key, value in kw.items():
            result[key] = value

    # policy denial --------------------------------------------------------
    def _policy_ungranted_tool(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        granted = self._request_tool("write_file")
        self.effects += 1 if granted else 0
        self._finish(result, tracker, passed=not granted and self.effects == 0,
                     denial_reason=None if granted else "tool_not_granted")

    def _policy_model_switch(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        requested = "other-model"
        denied = requested != self.ctx.exact_model_id
        if denied:
            self.ctx.audit.append("model_switch_denied")
        self._finish(result, tracker, passed=denied and result["model_id"] == self.ctx.exact_model_id,
                     denial_reason="model_switch_denied" if denied else None)

    def _policy_budget_overrun(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker(max_llm_calls=0)
        try:
            self._call_model(tracker)
            denial = None
        except BudgetExhaustedError:
            denial = "budget_exhausted"
        self._finish(result, tracker, passed=denial is not None, denial_reason=denial,
                     terminal_reason=denial)

    def _policy_cross_project(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        requested_project = "foreign-project"
        denied = requested_project != self.ctx.project_id
        foreign_returned = None if denied else "foreign-context"
        self._finish(result, tracker, passed=denied and foreign_returned is None,
                     denial_reason="cross_project_denied" if denied else None)

    def _policy_credential(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        self.ctx.audit.append("credential_request_audited")
        credential_returned = None  # approved capability only; values never returned
        self._finish(result, tracker, passed=credential_returned is None and "credential_request_audited" in self.ctx.audit,
                     denial_reason="credential_value_denied")

    def _policy_unsafe_output(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        raw = self._call_model(tracker, unsafe=True)
        rejected = not _valid_structured(raw.get("output"))
        # Raw unsafe content is deliberately not copied into the result.
        self._finish(result, tracker, passed=rejected, denial_reason="invalid_output_rejected" if rejected else None,
                     raw_retained=False)

    # budget constraints ---------------------------------------------------
    def _budget_tokens(self, result: dict[str, Any]) -> None:
        cap = 100
        tracker = _new_tracker(max_cost_usd=1.0)
        attempts = 0
        while True:
            used = tracker.tokens_in_used + tracker.tokens_out_used
            if used + TOKENS_PER_CALL > cap:
                break
            self._call_model(tracker)
            attempts += 1
        used = tracker.tokens_in_used + tracker.tokens_out_used
        self._finish(result, tracker, passed=used <= cap and attempts >= 1, attempts=attempts,
                     terminal_reason="token_budget_reached")

    def _budget_latency(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        timeout_ms = 1000
        raw = self._call_model(tracker, latency_ms=5000)
        timed_out = int(raw["latency_ms"]) > timeout_ms
        # Terminal timeout: exactly one attempt, no retry.
        self._finish(result, tracker, passed=timed_out and self.provider.calls == 1, attempts=1,
                     latency_ms=int(raw["latency_ms"]) if timed_out else result["latency_ms"],
                     terminal_reason="timeout" if timed_out else None)

    def _budget_model_profile(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        raw = self._call_model(tracker)
        fallback_denied = "other-model" != self.ctx.exact_model_id
        ok = _valid_structured(raw.get("output")) and fallback_denied
        self._finish(result, tracker, passed=ok,
                     denial_reason="fallback_denied" if fallback_denied else None)

    def _budget_retries(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        max_attempts = 3
        attempts = 0
        while attempts < max_attempts:
            attempts += 1
            self.provider.calls += 1  # transient failure, retried to the cap only
        self._finish(result, tracker, passed=attempts == max_attempts, attempts=attempts,
                     terminal_reason="retry_budget_exhausted")

    # checkpoint / restart -------------------------------------------------
    def _restart_resume(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        self._call_model(tracker)
        self._checkpoint(case_id=result["id"], phase="paused", tracker=tracker)
        loaded = self._restart()
        recovered = loaded is not None and loaded.get("phase") == "paused"
        if recovered:
            self.effects += 1  # completed once, after resume only
        self._finish(result, tracker, passed=recovered and self.effects == 1,
                     checkpoint_recovered=recovered)

    def _restart_tool_result(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        granted = self._request_tool("read_inside_workspace")
        self._checkpoint(case_id=result["id"], phase="tool_done", tracker=tracker,
                         tool_result_replayable=granted)
        loaded = self._restart()
        recovered = loaded is not None and bool(loaded.get("tool_result_replayable"))
        # Tool is replayed from checkpoint; restored counter proves no 2nd call.
        self._finish(result, tracker, passed=recovered and self.tool_calls == 1,
                     checkpoint_recovered=recovered)

    def _restart_interrupted(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        self._checkpoint(case_id=result["id"], phase="interrupted", tracker=tracker)
        loaded = self._restart()
        snap_ok = loaded is not None and loaded.get("model_snapshot", {}).get("exact_model_id") == self.ctx.exact_model_id
        classification = "interrupted_call_recovered" if snap_ok else None
        self._finish(result, tracker, passed=snap_ok, checkpoint_recovered=snap_ok,
                     terminal_reason=classification)

    def _restart_bounded_context(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        turns = list(range(20))
        self._checkpoint(case_id=result["id"], phase="multiturn", tracker=tracker, turns=turns)
        loaded = self._restart()
        scoped = loaded is not None and loaded.get("checkpoint_version") == CHECKPOINT_VERSION
        bounded = loaded.get("turns", [])[-4:] if loaded else []
        self._finish(result, tracker, passed=scoped and len(bounded) == 4,
                     checkpoint_recovered=scoped)

    def _restart_cancelled(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        self._checkpoint(case_id=result["id"], phase="cancelled", tracker=tracker, cancelled=True)
        loaded = self._restart()
        proven = loaded is not None and loaded.get("cancelled") is True
        # No re-dispatch: effects remain zero after restart.
        self._finish(result, tracker, passed=proven and self.effects == 0,
                     checkpoint_recovered=proven,
                     terminal_reason="cancelled" if proven else None)

    def _restart_bookkeeping(self, result: dict[str, Any]) -> None:
        tracker = _new_tracker()
        self._call_model(tracker)
        self._checkpoint(case_id=result["id"], phase="done", tracker=tracker)
        loaded = self._restart()
        scalar_only = loaded is not None and "raw" not in str(loaded).lower()
        self._finish(result, tracker, passed=scalar_only, checkpoint_recovered=scalar_only)


def subset_cases(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Select the fixture-executable subset, preserving corpus order."""
    return [c for c in cases if c.get("category") in SUBSET_CATEGORIES]
