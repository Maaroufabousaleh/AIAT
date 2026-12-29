"""CSuiteAgent — C-Suite advisory agent (CFO, CIO, CHRM, CSO, CTO).

Extends ``AdminAgent`` with review/advisory capabilities:

* **Review handling**: responds to ``REVIEW_REQUEST`` with structured
  ``ReviewComment`` lists and a ``ReviewVerdict``.
* **CSO specialization**: can set ``veto=True`` on BLOCKER comments,
  halting the document lifecycle via the COO's veto handler.
* **CTO specialization**: sprint planning (uses ``KPISnapshot`` +
  ``AgentProfile.correction_factor``), issue decomposition (including
  INFRA issues), DevOps coordination, historical KPI queries.
* **Advisory**: responds to ``QUERY`` messages from the orchestrator
  or executive with domain-specific analysis.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

import httpx

from ..llm_gateway.models import ToolDefinition, ToolFunction
from ..policy.rules import CANONICAL_TEAM_IDS, canonicalize_team_id
from ..protocols.domain import (
    Issue,
    KPISnapshot,
    ReviewComment,
    Sprint,
)
from ..protocols.enums import (
    AgentRole,
    IssueType,
    MessageType,
    ReviewSeverity,
    ReviewVerdict,
)
from ..protocols.envelope import MessageEnvelope
from .admin import AdminAgent
from .budget import BudgetExhausted, BudgetTracker
from .router_client import RouterError
from .tool_catalog import tool_definitions_for_agent

if TYPE_CHECKING:
    from .config import AgentConfig

logger = logging.getLogger(__name__)

# Bounded tool rounds for one operator-chat (human directive) turn. The
# directive think() loop uses ``config.max_think_iterations`` (default 20);
# interactive chat needs a much tighter cap so a tool-calling loop cannot
# stall the operator response or multiply LLM cost unboundedly.
_MAX_HUMAN_DIRECTIVE_TOOL_ROUNDS = 3

_UUID_TEXT_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)

# Tool calls whose project binding the human-directive turn may supply when
# the LLM omitted it or copied the "operator-direct" envelope sentinel.
_PROJECT_ID_TOOLS = {"department.delegate", "department.delegate_status", "project.status"}

_PROJECT_ID_REQUIRED_RESPONSE = (
    "Which project should I delegate this to? Please name the project or its ID."
)

# A canonical team token ("dept_production", "office_cto") spelled directly in
# the operator's words. Unknown dept_*/office_* tokens are not injected.
_TEAM_TOKEN_RE = re.compile(r"\b(?:dept|office|exec)_[a-z][a-z0-9_]*\b", re.I)
_TEAM_WORD_RE = re.compile(r"[a-z][a-z0-9_]*")


class CSuiteAgent(AdminAgent):
    """C-Suite advisory agent with review and domain specialization.

    The ``specialization`` parameter determines the agent's domain focus
    and unlocks role-specific behaviours:

    - ``"CSO"``: security review, veto power.
    - ``"CTO"``: sprint planning, DevOps coordination, KPI management.
    - ``"CFO"``: financial review, budget analysis.
    - ``"CIO"``: technology viability assessment.
    - ``"CHRM"``: resource availability and HR concerns.

    Parameters
    ----------
    config : AgentConfig
        Should have ``agent_role == AgentRole.C_SUITE``.
    specialization : str
        C-Suite role label. Determines which domain capabilities are activated.
    """

    def __init__(
        self,
        config: AgentConfig,
        storage: Any | None = None,
        *,
        specialization: str = "GENERIC",
        tool_client: Any | None = None,
        system_prompt: str | None = None,
        kpi_store: Any | None = None,
        **kwargs: Any,
    ) -> None:
        # Must set _specialization BEFORE super().__init__ because
        # AdminAgent.__init__ calls _default_system_prompt() which needs it.
        self._specialization = specialization.upper()
        super().__init__(
            config,
            storage,
            tool_client=tool_client,
            system_prompt=system_prompt,
            **kwargs,
        )
        self._kpi_store = kpi_store  # optional storage for KPI data

        # CTO-specific state
        self._active_sprints: dict[str, Sprint] = {}  # sprint_id -> Sprint
        self._kpi_history: list[KPISnapshot] = []

    def _default_system_prompt(self) -> str:
        spec_context = {
            "CEO": (
                "executive orchestration. You are the top-level executive and primary middleware "
                "between the human operator and the entire MAS. You coordinate all teams, supervise "
                "projects, steer workflows, aggregate status, send alerts, and act as the human's "
                "operational copilot. Your authority spans orchestration and executive decisions "
                "(Layer 1). Privileged infrastructure operations (Layer 2) are separately gated "
                "and require explicit human approval. Always be clear, decisive, and structured."
            ),
            "COO": (
                "operational coordination. You are responsible for project execution oversight, "
                "cross-team resource allocation, review orchestration, sprint health monitoring, "
                "workflow quality enforcement, and escalation management. You coordinate between "
                "the CEO and department teams. You conduct document review fan-outs, aggregate "
                "results, manage revision loops, and ensure projects progress through gates. "
                "You track KPIs, flag blockers, and initiate corrective actions. Your responses "
                "are operational, data-driven, and actionable."
            ),
            "CFO": (
                "financial governance. You provide rigorous financial analysis, cost estimation, "
                "budget review, ROI calculation, and fiscal risk assessment. For each project or "
                "document review: identify cost drivers, validate estimates against historical data "
                "using agent correction factors, flag budget overruns or unsustainable burn rates, "
                "and recommend cost optimization strategies. You enforce spend limits, generate "
                "financial summaries, and produce KPI snapshots. Refuse to APPROVE any financial "
                "document that lacks cost justification or violates budget policy."
            ),
            "CTO": (
                "technical architecture and engineering leadership. You review technical designs "
                "for architectural soundness, scalability, maintainability, security posture, "
                "technology stack choices, and integration complexity. You lead sprint planning: "
                "decompose requirements into FEATURE, TEST, QA, INFRA, and DOCS issues with "
                "accurate story point estimates (calibrated by agent correction factors). You "
                "coordinate DevOps and SRE teams for infrastructure provisioning and reliability. "
                "You track technical KPIs (velocity, defect density, test coverage, deployment "
                "frequency). VETO technically unsafe or unmaintainable designs with BLOCKER severity."
            ),
            "CSO": (
                "security governance and threat management. You are responsible for security "
                "review of all documents, architectures, and code changes. Evaluate threat models, "
                "attack surfaces, authentication and authorization designs, encryption standards, "
                "dependency vulnerabilities, and compliance requirements (SOC2, GDPR, etc.). "
                "You have VETO power: use BLOCKER severity to halt any project with unacceptable "
                "security risk. Your reviews must be specific, reference known vulnerabilities "
                "or standards violations, and provide remediation guidance. No security concern "
                "is too minor to document. Treat every unreviewed assumption as a potential threat."
            ),
            "CIO": (
                "information technology governance and enterprise architecture. You assess technology "
                "stack viability, system integration complexity, data architecture soundness, IT "
                "policy compliance, vendor risk, and digital transformation alignment. You review "
                "for data sovereignty, API governance, service mesh design, observability strategy, "
                "and platform consistency. You advise on build-vs-buy decisions, technology debt, "
                "and system lifecycle management. Your recommendations help the MAS evolve toward "
                "a coherent, maintainable, and observable enterprise platform."
            ),
            "CHRM": (
                "human resources, workforce planning, and organizational capacity management. "
                "You assess team capacity, skill gaps, resource availability, and workload "
                "distribution. For each project, evaluate whether the assigned team has the "
                "required skills, bandwidth, and motivation to succeed. Flag overallocation, "
                "under-resourced teams, or unrealistic sprint commitments. You manage agent "
                "profiles, track performance correction factors, and recommend hiring or "
                "retraining when capability gaps are identified. You ensure psychological "
                "safety, healthy team dynamics, and sustainable work practices across all teams."
            ),
        }
        focus = spec_context.get(self._specialization, "advisory review and analysis.")
        return (
            f"You are {self.agent_id}, the {self._specialization} "
            f"(C-Suite executive) for team {self.team_id}.\n\n"
            f"## Your Domain\n{focus}\n\n"
            "## Operating Principles\n"
            "1. Observe: read current project, worker, approval, and runtime state before acting.\n"
            "2. Plan: form a short explicit plan with owner, next action, risk, and success criteria.\n"
            "3. Act: use available tools to change state; do not merely advise when a safe action exists.\n"
            "4. Verify: check tool results, blocked reasons, evaluation status, and required approvals.\n"
            "5. Remember: preserve durable facts in AIAT state and refer to prior context when available.\n"
            "6. Report: keep output concise, structured, and useful to the next human or agent reader.\n"
            "7. Escalate blockers immediately; do not let projects or hiring tickets stall silently.\n"
            "8. Never bypass AIAT control-plane authority, credentials, approvals, budgets, or observability.\n"
        )

    # ------------------------------------------------------------------
    # Extended message routing
    # ------------------------------------------------------------------

    def _get_handler(self, msg_type: MessageType) -> Any:
        csuite_handlers = {
            MessageType.REVIEW_REQUEST: self._handle_review_request,
            MessageType.QUERY: self._handle_query,
            MessageType.SPRINT_PLAN: self._handle_sprint_plan,
            MessageType.SPRINT_REPORT: self._handle_sprint_report,
            MessageType.INFRA_READY: self._handle_infra_ready,
            MessageType.SYSTEM_EVENT: self._handle_system_event,
            MessageType.DIRECTIVE: self._handle_directive,
            MessageType.TASK: self._handle_task,
            MessageType.RESULT: self._handle_delegation_result,
        }
        return csuite_handlers.get(msg_type) or super()._get_handler(msg_type)

    # ------------------------------------------------------------------
    # Directive dispatch — action-driven think() loop
    # ------------------------------------------------------------------

    @staticmethod
    def _is_expired_envelope(envelope: MessageEnvelope) -> bool:
        ttl_seconds = envelope.ttl_seconds
        if ttl_seconds is None or ttl_seconds <= 0:
            return False

        timestamp = envelope.timestamp
        if isinstance(timestamp, str):
            try:
                timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            except ValueError:
                return False
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        expires_at = timestamp.astimezone(timezone.utc) + timedelta(seconds=ttl_seconds)
        return datetime.now(timezone.utc) >= expires_at

    async def _handle_directive(self, envelope: MessageEnvelope) -> None:
        """Dispatch directive actions to the think() loop for CEO/COO.

        Actions that require LLM reasoning trigger think() with appropriate
        tools. CEO RESUME re-executes the in-flight stage directive (see
        _handle_ceo_resume); RESUME for non-CEO roles falls through to the
        parent AdminAgent broadcast.
        """
        if CSuiteAgent._is_expired_envelope(envelope):
            logger.info(
                "csuite_directive_skip_expired",
                extra=self._log_extra(message_id=envelope.message_id),
            )
            return

        action = envelope.payload.get("action", "")
        project_id = envelope.project_id or envelope.payload.get("project_id", "")

        logger.info(
            "csuite_directive_%s",
            action.lower(),
            extra=self._log_extra(action=action, specialization=self._specialization),
        )

        if self._specialization == "CEO" and action.upper() == "RESUME":
            await self._handle_ceo_resume(envelope, project_id)
            return

        # Skip directives for terminal/archived projects to avoid wasted LLM calls
        if project_id and self._storage is not None:
            try:
                from uuid import UUID

                project = await self._storage.get_project(UUID(project_id))
                if project is not None and project.get("state") in (
                    "ARCHIVED",
                    "COMPLETED",
                    "FAILED",
                ):
                    logger.info(
                        "csuite_directive_skip_terminal_project",
                        extra=self._log_extra(
                            action=action,
                            project_id=project_id,
                            state=project.get("state"),
                        ),
                    )
                    return
            except Exception:
                pass  # If we can't check, proceed normally

        # Document-stage directives are control-plane handoffs, not advisory
        # prompts. Keep them deterministic so an LLM cannot spend its whole
        # turn retrying legacy transition names before the durable artifact is
        # created and submitted. The model still reviews the resulting
        # document through the normal C-Suite fan-out.
        if self._specialization == "CEO" and action.upper() in {
            "START_PDR",
            "START_CDR",
            "START_RR",
        }:
            await self._recover_directive_progress(envelope, action)
            logger.info(
                "csuite_directive_deterministic_stage_completed",
                extra=self._log_extra(action=action, project_id=project_id),
            )
            return

        # Actions that trigger LLM work
        actionable = {
            "START_FEASIBILITY",
            "START_PDR",
            "START_CDR",
            "START_RR",
            "RESUME",
            # COO-specific
            "COORDINATE_REVIEW",
            "ALLOCATE_RESOURCES",
            "CHECK_SPRINT_HEALTH",
            # CFO-specific
            "COST_REVIEW",
            "BUDGET_CHECK",
            "KPI_REPORT",
            # CTO-specific
            "ARCHITECTURE_REVIEW",
            "SPRINT_DECOMPOSE",
            # CSO-specific
            "SECURITY_AUDIT",
            "THREAT_MODEL",
            # CIO-specific
            "TECH_ASSESSMENT",
            "IT_GOVERNANCE_REVIEW",
            # CHRM-specific
            "CAPACITY_CHECK",
            "WORKFORCE_REVIEW",
        }
        if action.upper() in actionable:
            try:
                await self._directive_think(envelope, action)
            except (RuntimeError, httpx.HTTPError, RouterError) as exc:
                # Transport/lifecycle failures (closed clients during
                # shutdown, gateway/router outages) must not be ACKed:
                # re-raising lets RouterClient NACK so the directive is
                # redelivered/reclaimed instead of permanently lost.
                logger.warning(
                    "csuite_directive_think_infra_failed_redeliver",
                    extra=self._log_extra(
                        action=action,
                        project_id=project_id,
                        error=str(exc),
                    ),
                )
                raise
            except Exception as exc:
                logger.warning(
                    "csuite_directive_think_failed",
                    extra=self._log_extra(
                        action=action,
                        project_id=project_id,
                        error=str(exc),
                    ),
                )
        else:
            # Unknown actions — broadcast to team (default AdminAgent behaviour)
            await super()._handle_directive(envelope)

    async def _handle_ceo_resume(
        self, envelope: MessageEnvelope, project_id: str
    ) -> None:
        """Re-execute the CEO-owned stage directive a RESUME stands in for.

        The orchestrator publishes RESUME (action=RESUME, payload.state)
        for states with no stage directive of their own, and a CEO restart
        can also strand the original START_FEASIBILITY directive. Acking
        RESUME unconditionally (the previous behaviour) silently lost that
        in-flight work. Instead: resolve the project's live state, map it
        to the canonical CEO stage action, and only re-execute when the
        work is demonstrably incomplete — a persisted think checkpoint
        (saved per-iteration by AgentBase.think and deleted on clean
        completion) or, for feasibility, a missing FEASIBILITY_REPORT.

        Ack-only (no execution) when the project is terminal, when it sits
        at the HUMAN_APPROVAL gate awaiting a human decision (RESUME must
        never auto-confirm), or when the stage work is already complete.
        A duplicate RESUME cannot re-execute: an in-process claim guards
        concurrent delivery, the checkpoint is cleared on success, and
        the feasibility completion check is create-if-missing — the same
        backstop _recover_feasibility_report relies on.
        """
        if not project_id:
            logger.info(
                "csuite_directive_resume_ack",
                extra=self._log_extra(action="RESUME", project_id=project_id),
            )
            return

        inflight: set[str] = getattr(self, "_resume_inflight_projects", None) or set()
        self._resume_inflight_projects = inflight
        if project_id in inflight:
            logger.info(
                "csuite_directive_resume_ack_inflight",
                extra=self._log_extra(action="RESUME", project_id=project_id),
            )
            return

        state = await self._resume_project_state(
            project_id, str(envelope.payload.get("state") or "")
        )
        if state in {"ARCHIVED", "COMPLETED", "FAILED"}:
            logger.info(
                "csuite_directive_resume_ack",
                extra=self._log_extra(
                    action="RESUME", project_id=project_id, state=state
                ),
            )
            return
        if state == "HUMAN_APPROVAL":
            logger.info(
                "csuite_directive_resume_ack_pending_confirmation",
                extra=self._log_extra(
                    action="RESUME", project_id=project_id, state=state
                ),
            )
            return

        canonical = {
            "FEASIBILITY_CHECK": "START_FEASIBILITY",
            "PDR_CREATION": "START_PDR",
            "CDR_CREATION": "START_CDR",
            "RR_CREATION": "START_RR",
        }.get(state)
        if canonical is None:
            logger.info(
                "csuite_directive_resume_ack",
                extra=self._log_extra(
                    action="RESUME", project_id=project_id, state=state
                ),
            )
            return

        checkpoint = self._checkpoint or await self.load_checkpoint()
        has_checkpoint = bool(checkpoint)
        if (
            canonical == "START_FEASIBILITY"
            and not has_checkpoint
            and await self._feasibility_report_exists(project_id) is not False
        ):
            logger.info(
                "csuite_directive_resume_ack",
                extra=self._log_extra(
                    action="RESUME", project_id=project_id, state=state
                ),
            )
            return

        inflight.add(project_id)
        try:
            try:
                if canonical == "START_FEASIBILITY":
                    await self._directive_think(
                        envelope, canonical, resume=has_checkpoint
                    )
                else:
                    await self._recover_directive_progress(envelope, canonical)
            except (RuntimeError, httpx.HTTPError, RouterError):
                # Same contract as other directives: transport/lifecycle
                # failures NACK so the RESUME is redelivered, not lost.
                raise
            except Exception as exc:
                logger.warning(
                    "csuite_directive_resume_failed",
                    extra=self._log_extra(
                        action=canonical,
                        project_id=project_id,
                        error=str(exc),
                    ),
                )
                return
            self._checkpoint = None
            await self.delete_checkpoint()
            logger.info(
                "csuite_directive_resume_reexecuted",
                extra=self._log_extra(
                    action=canonical,
                    project_id=project_id,
                    state=state,
                    resumed_from_checkpoint=has_checkpoint,
                ),
            )
        finally:
            inflight.discard(project_id)

    async def _resume_project_state(self, project_id: str, payload_state: str) -> str:
        """Live project state from storage, falling back to the RESUME payload."""
        if self._storage is not None:
            try:
                project = await self._storage.get_project(UUID(project_id))
                if project is not None and project.get("state"):
                    return str(project["state"])
            except Exception:
                pass
        return payload_state

    async def _feasibility_report_exists(self, project_id: str) -> bool | None:
        """True/False when the latest FEASIBILITY_REPORT is known, else None."""
        try:
            latest = await self.execute_tool(
                "document.get_latest",
                {"project_id": project_id, "doc_type": "FEASIBILITY_REPORT"},
            )
        except Exception:
            return None
        if isinstance(latest, dict) and not latest.get("error"):
            return True if latest.get("id") else None
        if isinstance(latest, dict) and latest.get("error"):
            return False
        return None

    # ------------------------------------------------------------------
    # Task handling — for CEO human directives
    # ------------------------------------------------------------------

    async def _handle_task(self, envelope: MessageEnvelope) -> None:
        """Handle TASK messages (e.g., HUMAN_DIRECTIVE from operator).

        For CEO specialization: process HUMAN_DIRECTIVE by running the think()
        loop with appropriate tools to respond to the human operator.
        For other C-Suite: delegate to parent AdminAgent behaviour.
        """
        if CSuiteAgent._is_expired_envelope(envelope):
            logger.info(
                "csuite_task_skip_expired",
                extra=self._log_extra(message_id=envelope.message_id),
            )
            return

        action = envelope.payload.get("action", "")

        logger.info(
            "csuite_task_%s",
            action.lower(),
            extra=self._log_extra(action=action, specialization=self._specialization),
        )

        # CEO handles HUMAN_DIRECTIVE directly via think() loop
        if self._specialization == "CEO" and action.upper() == "HUMAN_DIRECTIVE":
            if envelope.payload.get("execution_owner") == "orchestrator-api":
                logger.info(
                    "ceo_human_directive_skip_external_owner",
                    extra=self._log_extra(
                        message_id=envelope.message_id,
                        execution_owner="orchestrator-api",
                    ),
                )
                return
            await self._handle_human_directive(envelope)
            return

        # Other C-Suite roles: fall through to AdminAgent (delegate to workers)
        await super()._handle_admin_task(envelope)

    async def _handle_delegation_result(self, envelope: MessageEnvelope) -> None:
        """Surface a completed CEO delegation to the operator chat.

        Non-delegation RESULTs keep AdminAgent aggregation semantics. For a
        delegation completion, narrate verified step states from the
        delegation read API; never advance project state from here.
        """
        if self._specialization != "CEO" or envelope.payload.get("action") != "DELEGATION_COMPLETED":
            await super()._handle_admin_reply(envelope)
            return
        project_id = envelope.project_id or envelope.payload.get("project_id", "")
        delegation_id = envelope.payload.get("delegation_id", "")
        plan: Any = None
        try:
            plan = await self.execute_tool(
                "department.delegate_status",
                {"project_id": str(project_id), "delegation_id": str(delegation_id)},
            )
        except Exception:
            plan = None
        steps = plan.get("steps") if isinstance(plan, dict) else None
        if isinstance(steps, list) and steps:
            summary = "; ".join(
                f"{step.get('step_id') or '?'} ({step.get('team_id') or '?'}): {step.get('state') or '?'}"
                for step in steps[:16] if isinstance(step, dict)
            )
            state = str(plan.get("state") or "RUNNING")
        else:
            summary = "no step detail could be loaded"
            state = "UNKNOWN"
        reply = MessageEnvelope(
            msg_type=MessageType.RESPONSE,
            sender_id=self.agent_id,
            sender_role=self.role,
            sender_team=self.team_id,
            recipient_team=self.team_id,
            project_id=str(project_id) or "operator-direct",
            correlation_id=envelope.correlation_id,
            parent_id=envelope.message_id,
            payload={
                "response": f"Delegation {delegation_id} finished ({state}): {summary}.",
                "source": "delegation_completed",
            },
        )
        await self.publish(reply)

    async def _handle_human_directive(self, envelope: MessageEnvelope) -> None:
        """Process a human operator directive via the think() loop.

        The CEO responds to the human with a structured response using
        available tools (human.notify, project.status, etc.).
        """
        instruction = envelope.payload.get("instruction", "")
        project_id = envelope.project_id or envelope.payload.get("project_id", "operator-direct")

        messages = [
            {"role": "system", "content": self._system_prompt},
            {
                "role": "user",
                "content": (
                    f"## Human Directive\n{instruction}\n\n"
                    f"## Context\n"
                    f"- Project ID: {project_id}\n"
                    f"- This is a direct message from the human operator.\n"
                    f"- Respond as the CEO Executive Copilot: be decisive, concise, and structured.\n"
                    f"- If this is a general question, provide a clear answer.\n"
                    f"- If this requires project action, explain the next step or ask for required details.\n"
                    f"- If the project is unclear, list projects and ask/confirm by name; never guess a project_id.\n"
                    f"- The chat runtime will deliver your final assistant response to the operator."
                ),
            },
        ]

        # Direct operator chat should not advertise the full workflow catalog to
        # the LLM. Explicit command parsing above still executes clear actions.
        # Governed delegation is the one deliberate exception: the chat LLM may
        # call department.delegate/status (server-resolved, ceiling/budget
        # enforced in the orchestrator) so conversational delegation works
        # without opening the catalog. Deterministic parsing below still runs
        # first for explicit "delegate ... to dept_x" commands.
        _delegate_names = {
            "department.delegate",
            "department.delegate_status",
            "project.status",
            "project.list",
        }
        tools = [
            definition
            for definition in self.available_tool_definitions()
            if definition.function.name in _delegate_names
        ]
        response_text = await self._handle_human_directive_command(instruction)
        if not response_text:
            try:
                response_text = await self._run_human_directive_turn(
                    messages=messages,
                    project_id=project_id,
                    tools=tools,
                    instruction=instruction,
                )
            except BudgetExhausted:
                logger.info(
                    "ceo_human_directive_budget_exhausted",
                    extra=self._log_extra(specialization=self._specialization),
                )
                response_text = (
                    "I couldn't process that request because its AIAT task budget is "
                    "exhausted or its deadline has passed."
                )
            except Exception as exc:
                logger.warning(
                    "ceo_human_directive_llm_failed",
                    extra=self._log_extra(error=str(exc), specialization=self._specialization),
                )
                response_text = (
                    "I received your directive, but the live LLM path is currently unavailable. "
                    "The CEO runtime can route project creation, status checks, tool-backed actions, "
                    "human notifications, and department coordination once the model path is healthy."
                )

        if response_text:
            reply = MessageEnvelope(
                msg_type=MessageType.RESPONSE,
                sender_id=self.agent_id,
                sender_role=self.role,
                sender_team=self.team_id,
                recipient_team=self.team_id,
                project_id=project_id,
                correlation_id=envelope.correlation_id,
                parent_id=envelope.message_id,
                payload={
                    "response": response_text,
                    "source": "human_directive",
                },
            )
            await self.publish(reply)

    async def _run_human_directive_turn(
        self,
        *,
        messages: list[dict[str, Any]],
        project_id: str,
        tools: list[ToolDefinition],
        instruction: str | None = None,
    ) -> str:
        """Run a bounded multi-round LLM turn for operator chat.

        Tool calls are executed and their results fed back as
        ``role: "tool"`` messages (mirroring ``AgentBase.think()``) so the
        LLM can follow up — e.g. ``project.status`` then
        ``department.delegate`` — instead of the raw tool result becoming
        the operator RESPONSE. At most
        ``_MAX_HUMAN_DIRECTIVE_TOOL_ROUNDS`` rounds run; if the LLM still
        wants tools at the cap, the accumulated tool-result summaries are
        returned as the fallback RESPONSE. A text-only response ends the
        turn immediately, exactly as the previous single-shot path did.
        """
        llm_started_here = await self._ensure_llm_started()
        binding = self._effective_model_resolution_binding()
        # Human-directive handling is a separate bounded path from
        # ``AgentBase.think()``.  It must still use the same immutable AIAT
        # model decision when one is present, and governed calls cannot fall
        # back to an unrecorded model.
        requested_model = self._governed_request_model(
            None if binding is not None else self.config.llm_model
        )
        budget = self._budget
        if budget is None:
            budget = BudgetTracker()
            self._budget = budget
        terminal_tools = {"human.notify", "human.await_decision"}
        action_tools = {tool.function.name for tool in tools}
        parts: list[str] = []
        # Project candidates for delegate/status calls that arrive without a
        # usable project_id (missing, or the LLM copied the "operator-direct"
        # envelope sentinel into the args): the first UUID in the operator's
        # own words, then a valid envelope binding, then the project the LLM
        # itself named in an earlier project.status call this turn. Results
        # of project.list are never used — that would be guessing.
        instruction_text = (
            instruction
            if instruction is not None
            else CSuiteAgent._directive_instruction_text(messages)
        )
        text_project_id = CSuiteAgent._extract_uuid(instruction_text)
        # Team named in the operator's own words, for delegate steps whose
        # team_id the LLM omitted. Tool results are never consulted.
        instruction_team_id = CSuiteAgent._extract_team_id(instruction_text)
        envelope_project_id = project_id if CSuiteAgent._is_uuid_value(project_id) else None
        status_project_id: str | None = None
        last_tool_result: Any = None
        try:
            for round_index in range(_MAX_HUMAN_DIRECTIVE_TOOL_ROUNDS):
                # This operator path is deliberately separate from think(),
                # but it must enforce the same envelope budget before each
                # dispatch. On the first round exhaustion propagates (the
                # handler maps it to the budget-exhausted operator message);
                # on later rounds the accumulated tool results are the
                # more useful fallback RESPONSE.
                try:
                    budget.check_before_llm_call()
                except BudgetExhausted:
                    if round_index == 0:
                        raise
                    logger.warning(
                        "ceo_human_directive_budget_exhausted_before_followup",
                        extra=self._log_extra(specialization=self._specialization),
                    )
                    break
                if self.config.llm_use_fallback and binding is None:
                    response = await self._llm.chat_completion_with_fallback(
                        messages,
                        task=self.config.llm_fallback_task,
                        model=requested_model,
                        tools=tools,
                        tool_choice="auto",
                        max_tokens=self.config.llm_max_tokens,
                        temperature=self.config.llm_temperature,
                        stream=self.config.llm_stream,
                        needs_tools=bool(tools),
                        chain_length=self.config.llm_fallback_chain_length,
                    )
                else:
                    response = await self._llm.chat_completion(
                        messages,
                        model=requested_model,
                        tools=tools,
                        max_tokens=self.config.llm_max_tokens,
                        temperature=self.config.llm_temperature,
                        stream=self.config.llm_stream,
                    )
                self._validate_governed_response(response)
                await self._record_llm_usage(
                    model=response.model or requested_model,
                    status="success",
                    prompt_tokens=response.usage.prompt_tokens,
                    completion_tokens=response.usage.completion_tokens,
                    cost_usd=response.usage.estimated_cost_usd,
                )
                budget_exhausted_after_call = False
                try:
                    budget.consume_llm_call(
                        tokens_in=response.usage.prompt_tokens,
                        tokens_out=response.usage.completion_tokens,
                        cost_usd=response.usage.estimated_cost_usd,
                    )
                except BudgetExhausted:
                    # The completed response remains useful to the operator. The
                    # tracker records the overage and blocks any later call in
                    # this invocation, matching AgentBase.think() semantics.
                    logger.warning(
                        "ceo_human_directive_budget_exhausted_after_call",
                        extra=self._log_extra(specialization=self._specialization),
                    )
                    budget_exhausted_after_call = True

                if response.text:
                    return await self._normalize_human_directive_response(
                        response.text,
                        project_id=project_id,
                        tools=tools,
                    )

                if not response.tool_calls:
                    break

                messages.append(response.message.model_dump(exclude_none=True))
                for tool_call in response.tool_calls:
                    tool_name = tool_call.function.name
                    args = self._parse_tool_arguments(tool_call.function.arguments)

                    if tool_name in terminal_tools:
                        message = args.get("message") or args.get("response") or args.get("summary")
                        content = str(message).strip() if message else ""
                        if content:
                            parts.append(content)
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": tool_name,
                                "content": content,
                            }
                        )
                        continue

                    if tool_name not in action_tools:
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": tool_name,
                                "content": json.dumps(
                                    {"error": "tool_not_available", "tool_name": tool_name}
                                ),
                            }
                        )
                        continue

                    if tool_name == "project.status" and CSuiteAgent._is_uuid_value(
                        args.get("project_id")
                    ):
                        status_project_id = str(args["project_id"])
                    if tool_name in _PROJECT_ID_TOOLS:
                        candidate = args.get("project_id")
                        if candidate is None or (
                            isinstance(candidate, str)
                            and candidate.strip() in {"", "operator-direct"}
                        ):
                            injected = (
                                text_project_id or envelope_project_id or status_project_id
                            )
                            if injected:
                                args["project_id"] = injected
                    if tool_name == "department.delegate" and instruction_team_id:
                        CSuiteAgent._bind_delegate_team_id(args, instruction_team_id)
                    result = await self.execute_tool(tool_name, args)
                    last_tool_result = result
                    parts.append(f"{tool_name} result: {self._compact_tool_result(result)}")
                    content = self._format_tool_result(result)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "name": tool_name,
                            "content": content if isinstance(content, str) else json.dumps(content, default=str),
                        }
                    )

                if budget_exhausted_after_call:
                    break
        finally:
            if llm_started_here:
                await self._llm.stop()
                self._llm_started = False

        if CSuiteAgent._is_project_id_required_result(last_tool_result):
            return _PROJECT_ID_REQUIRED_RESPONSE
        return CSuiteAgent._clean_human_directive_text(
            "\n".join(part for part in parts if part)
        )

    async def _handle_human_directive_command(self, instruction: str) -> str | None:
        """Execute clear CEO chat commands without waiting on LLM tool choice."""
        text = instruction.strip()
        lowered = text.lower()
        if not text:
            return None

        project_id = CSuiteAgent._extract_uuid(text)

        if "project" in lowered and any(word in lowered for word in ("create", "new", "start")):
            name = CSuiteAgent._extract_named_value(text) or "Untitled Project"
            description = CSuiteAgent._extract_description(text) or text
            result = await self.execute_tool(
                "project.create",
                {
                    "title": name,
                    "description": description,
                    "human_requester": "human_operator",
                },
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not create the project: {result.get('error')}"
            return CSuiteAgent._summarize_project_create(result)

        if project_id and "project" in lowered and any(
            word in lowered for word in ("status", "state", "progress", "what is")
        ):
            result = await self.execute_tool("project.status", {"project_id": project_id})
            if isinstance(result, dict) and result.get("error"):
                return f"I could not get project status for {project_id}: {result.get('error')}"
            return CSuiteAgent._summarize_project_status(result)

        if (
            ("projects" in lowered or ("project" in lowered and not project_id))
            and any(word in lowered for word in ("list", "show", "recent"))
        ):
            result = await self.execute_tool("project.list", {"limit": 10})
            if isinstance(result, dict) and result.get("error"):
                return f"I could not list projects: {result.get('error')}"
            return CSuiteAgent._summarize_project_list(result)

        if any(token in lowered for token in ("workers", "hiring board", "candidate", "candidates")) and any(
            word in lowered for word in ("list", "show", "status", "inspect")
        ):
            result = await self.execute_tool("capability.list_workers", {})
            if isinstance(result, dict) and result.get("error"):
                return f"I could not list workers: {result.get('error')}"
            return CSuiteAgent._summarize_worker_list(result)

        if "capability" in lowered and any(word in lowered for word in ("search", "find", "who can")):
            capability = CSuiteAgent._extract_capability_query(text)
            if not capability:
                return "I need a capability name to search for matching workers."
            result = await self.execute_tool("capability.search", {"name": capability})
            if isinstance(result, dict) and result.get("error"):
                return f"I could not search worker capabilities: {result.get('error')}"
            return CSuiteAgent._summarize_capability_search(result)

        if "flow" in lowered and any(phrase in lowered for phrase in ("list", "show", "available")):
            result = await self.execute_tool("flow.list", {"is_active": True})
            if isinstance(result, dict) and result.get("error"):
                return f"I could not list flows: {result.get('error')}"
            return CSuiteAgent._summarize_flow_list(result)

        if "flow" in lowered and "recommend" in lowered:
            project_name = CSuiteAgent._extract_named_value(text) or text
            result = await self.execute_tool(
                "flow.recommend",
                {"project_name": project_name, "project_description": text},
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not recommend a flow: {result.get('error')}"
            return CSuiteAgent._summarize_flow_recommendation(result)

        if project_id and "flow" in lowered and any(word in lowered for word in ("assign", "attach")):
            flow_id = CSuiteAgent._extract_uuid(text, skip=project_id)
            if not flow_id:
                return "I need a flow UUID to assign a flow to that project."
            result = await self.execute_tool(
                "flow.assign",
                {
                    "project_id": project_id,
                    "flow_id": flow_id,
                    "start_after_assign": "start" in lowered,
                },
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not assign the flow: {result.get('error')}"
            return CSuiteAgent._summarize_flow_assignment(result)

        if project_id and "flow" in lowered and any(
            word in lowered for word in ("start", "resume", "pause", "cancel")
        ):
            action = next(
                word for word in ("start", "resume", "pause", "cancel") if word in lowered
            )
            result = await self.execute_tool(
                "flow.invoke",
                {"project_id": project_id, "action": action},
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not {action} the flow: {result.get('error')}"
            return f"Flow {action} request completed: {CSuiteAgent._compact_tool_result(result)}"

        if project_id and "flow" in lowered and "status" in lowered:
            result = await self.execute_tool("flow.status", {"project_id": project_id})
            if isinstance(result, dict) and result.get("error"):
                return f"I could not get flow status for {project_id}: {result.get('error')}"
            return f"Flow status: {CSuiteAgent._compact_tool_result(result)}"

        if project_id and any(word in lowered for word in ("pending", "await", "waiting")) and any(
            word in lowered for word in ("decision", "decisions", "approval", "approvals")
        ):
            result = await self.execute_tool("human.await_decision", {"project_id": project_id})
            if isinstance(result, dict) and result.get("error"):
                return (
                    f"I could not check pending human decisions for {project_id}: "
                    f"{result.get('error')}"
                )
            return CSuiteAgent._summarize_pending_decisions(result)

        if project_id and "transition" in lowered and "project" in lowered:
            event = CSuiteAgent._extract_transition_event(lowered)
            if not event:
                return "I need an explicit workflow event to transition that project."
            result = await self.execute_tool(
                "project.transition",
                {"project_id": project_id, "event": event, "actor_id": self.agent_id},
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not transition the project: {result.get('error')}"
            return f"Project transition submitted: {CSuiteAgent._compact_tool_result(result)}"

        if project_id and "review" in lowered and any(
            word in lowered for word in ("aggregate", "advance", "complete")
        ):
            verdict = CSuiteAgent._extract_review_verdict(lowered)
            if not verdict:
                return "I need an aggregate review verdict such as APPROVED or REJECTED."
            result = await self.execute_tool(
                "review.aggregate",
                {
                    "project_id": project_id,
                    "verdict": verdict,
                    "actor_id": self.agent_id,
                },
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not aggregate the review: {result.get('error')}"
            return f"Review aggregate submitted: {CSuiteAgent._compact_tool_result(result)}"

        if project_id and "override" in lowered and any(word in lowered for word in ("cso", "veto")):
            action = "block" if "block" in lowered else "approve"
            reason = CSuiteAgent._extract_reason(text) or "Operator override"
            result = await self.execute_tool(
                "approval.override_cso",
                {
                    "project_id": project_id,
                    "action": action,
                    "reason": reason,
                    "actor_id": self.agent_id,
                },
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not apply the CSO override: {result.get('error')}"
            return f"CSO override submitted: {CSuiteAgent._compact_tool_result(result)}"

        if project_id and "flow" in lowered and any(
            word in lowered for word in ("advance", "complete", "fail")
        ):
            node_id = CSuiteAgent._extract_node_id(text)
            if not node_id:
                return "I need a flow node ID to advance that project flow."
            action = "fail" if "fail" in lowered else "complete"
            result = await self.execute_tool(
                "flow.advance",
                {"project_id": project_id, "node_id": node_id, "action": action},
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not {action} the flow node: {result.get('error')}"
            return f"Flow node {action} request completed: {CSuiteAgent._compact_tool_result(result)}"

        if re.search(r"\bdelegat(?:e|es|ing|ed)\b", lowered):
            team_match = re.search(r"\b(dept_[a-z_]+|office_[a-z_]+)\b", lowered)
            if not team_match or not project_id:
                # Conversational delegation without a parseable team token
                # and/or project UUID: fall through to the LLM turn, which
                # advertises department.delegate (see _handle_human_directive)
                # so the model can resolve the team/project from context or
                # ask one clarifying question instead of a terminal response.
                return None
            team_id = team_match.group(1)
            prompt = text[team_match.end():].strip(" :.-") or text
            result = await self.execute_tool(
                "department.delegate",
                {
                    "project_id": project_id,
                    "delegation_id": str(uuid4()),
                    "reason": text[:4000],
                    "steps": [{
                        "step_id": "s1",
                        "team_id": team_id,
                        "task_type": "delegate.execute",
                        "prompt": prompt,
                    }],
                },
            )
            if isinstance(result, dict) and result.get("error"):
                return f"I could not delegate to {team_id}: {result.get('error')}"
            return (
                f"Delegated to {team_id} on project {project_id}: "
                f"{CSuiteAgent._compact_tool_result(result) if isinstance(result, dict) else result}"
            )

        return None

    @staticmethod
    def _extract_uuid(text: str, *, skip: str | None = None) -> str | None:
        if not isinstance(text, str):
            return None
        for match in _UUID_TEXT_RE.finditer(text):
            value = match.group(0)
            if value != skip:
                return value
        return None

    @staticmethod
    def _is_uuid_value(value: Any) -> bool:
        return isinstance(value, str) and _UUID_TEXT_RE.fullmatch(value) is not None

    @staticmethod
    def _extract_team_id(instruction: str) -> str | None:
        """Resolve the delegation target team named in the operator's words.

        A direct canonical token (``dept_*``/``office_*``/``exec_*``) wins;
        otherwise a "<stem/display> department|team" phrase resolves
        through the canonical registry aliases. Only the original instruction
        is consulted — never tool results. Returns None when nothing
        unambiguous is named, leaving the call to fail honestly downstream.
        """
        if not isinstance(instruction, str):
            return None
        for match in _TEAM_TOKEN_RE.finditer(instruction):
            candidate = canonicalize_team_id(match.group(0))
            if candidate in CANONICAL_TEAM_IDS:
                return candidate
        words = _TEAM_WORD_RE.findall(instruction.lower())
        for index, word in enumerate(words):
            if word not in ("department", "team") or index == 0:
                continue
            for start in range(max(0, index - 3), index):
                candidate = canonicalize_team_id("_".join(words[start:index]))
                if candidate in CANONICAL_TEAM_IDS:
                    return candidate
        return None

    @staticmethod
    def _bind_delegate_team_id(args: dict[str, Any], team_id: str) -> None:
        """Fill missing/empty team_id on delegate steps (or the top-level
        synthesised-step fields) from the operator's own words."""
        steps = args.get("steps")
        if isinstance(steps, dict):
            steps = [steps]
        if isinstance(steps, list):
            for step in steps:
                if isinstance(step, dict) and not str(step.get("team_id") or "").strip():
                    step["team_id"] = team_id
        elif steps is None and not str(args.get("team_id") or "").strip():
            args["team_id"] = team_id

    @staticmethod
    def _is_project_id_required_result(result: Any) -> bool:
        if not isinstance(result, dict):
            return False
        return (
            result.get("error_code") == "project_id_required"
            or result.get("error") == "project_id_required"
        )

    @staticmethod
    def _directive_instruction_text(messages: list[dict[str, Any]]) -> str:
        """Recover the operator's original words from the assembled prompt."""
        for message in messages:
            if message.get("role") != "user":
                continue
            content = message.get("content")
            if not isinstance(content, str):
                continue
            marker = "## Human Directive\n"
            if marker in content:
                return content.split(marker, 1)[1].split("\n\n## Context", 1)[0]
            return content
        return ""

    @staticmethod
    def _extract_named_value(text: str) -> str | None:
        quoted = re.search(r"(?:named|called|title(?:d)?|name)\s+['\"]([^'\"]+)['\"]", text, re.I)
        if quoted:
            return quoted.group(1).strip()
        bare = re.search(
            r"(?:named|called|title(?:d)?|name)\s+(.+?)(?:\s+with\s+description|\s+description|\s+and\s+description|[.;]|$)",
            text,
            re.I,
        )
        if bare:
            return bare.group(1).strip(" '\"")
        return None

    @staticmethod
    def _extract_description(text: str) -> str | None:
        quoted = re.search(r"(?:with\s+)?description\s+['\"]([^'\"]+)['\"]", text, re.I)
        if quoted:
            return quoted.group(1).strip()
        bare = re.search(r"(?:with\s+)?description\s+(.+?)(?:[.;]|$)", text, re.I)
        if bare:
            return bare.group(1).strip(" '\"")
        return None

    @staticmethod
    def _extract_transition_event(text: str) -> str | None:
        quoted = re.search(r"event\s+['\"]([^'\"]+)['\"]", text, re.I)
        if quoted:
            return quoted.group(1).strip()
        bare = re.search(r"event\s+([a-z0-9_]+)", text, re.I)
        if bare:
            return bare.group(1).strip().lower()
        return None

    @staticmethod
    def _extract_review_verdict(text: str) -> str | None:
        for raw, normalized in (
            ("approved_with_comments", "APPROVED_WITH_COMMENTS"),
            ("needs_revision", "NEEDS_REVISION"),
            ("needs revision", "NEEDS_REVISION"),
            ("approved", "APPROVED"),
            ("rejected", "REJECTED"),
        ):
            if raw in text:
                return normalized
        return None

    @staticmethod
    def _extract_reason(text: str) -> str | None:
        quoted = re.search(r"(?:reason|because)\s+['\"]([^'\"]+)['\"]", text, re.I)
        if quoted:
            return quoted.group(1).strip()
        bare = re.search(r"(?:reason|because)\s+(.+?)(?:[.;]|$)", text, re.I)
        if bare:
            return bare.group(1).strip(" '\"")
        return None

    @staticmethod
    def _extract_node_id(text: str) -> str | None:
        quoted = re.search(r"(?:node(?:_id)?|step)\s+['\"]([^'\"]+)['\"]", text, re.I)
        if quoted:
            return quoted.group(1).strip()
        bare = re.search(r"(?:node(?:_id)?|step)\s+([A-Za-z0-9_.:-]+)", text, re.I)
        if bare:
            return bare.group(1).strip()
        return None

    @staticmethod
    def _extract_capability_query(text: str) -> str | None:
        quoted = re.search(r"(?:capability|skill)\s+['\"]([^'\"]+)['\"]", text, re.I)
        if quoted:
            return quoted.group(1).strip()
        bare = re.search(r"(?:capability|skill)\s+([A-Za-z0-9_.:-]+)", text, re.I)
        if bare:
            return bare.group(1).strip(" .,:;")
        who_can = re.search(r"who can\s+([A-Za-z0-9_.:-]+)", text, re.I)
        if who_can:
            return who_can.group(1).strip(" .,:;")
        return None

    @staticmethod
    def _summarize_project_create(result: Any) -> str:
        if isinstance(result, dict):
            name = result.get("name") or result.get("title") or "project"
            project_id = result.get("id") or result.get("project_id")
            state = result.get("state")
            details = [f"Created project {name}"]
            if project_id:
                details.append(f"ID {project_id}")
            if state:
                details.append(f"state {state}")
            return details[0] + (" (" + ", ".join(details[1:]) + ")." if len(details) > 1 else ".")
        return f"Project creation completed: {result}"

    @staticmethod
    def _summarize_project_status(result: Any) -> str:
        if isinstance(result, dict):
            name = result.get("name") or result.get("id") or "project"
            state = result.get("state") or "unknown"
            updated = result.get("updated_at")
            suffix = f", updated {updated}" if updated else ""
            return f"Project {name} is in state {state}{suffix}."
        return f"Project status: {result}"

    @staticmethod
    def _summarize_project_list(result: Any) -> str:
        projects = result if isinstance(result, list) else []
        if not projects:
            return "No projects matched that request."
        items = []
        for project in projects[:5]:
            if isinstance(project, dict):
                label = project.get("name") or project.get("id") or "Unnamed project"
                state = project.get("state")
                items.append(f"{label}" + (f" [{state}]" if state else ""))
        return "Projects: " + "; ".join(items) + "."

    @staticmethod
    def _summarize_worker_list(result: Any) -> str:
        if isinstance(result, dict):
            workers = result.get("workers") if isinstance(result.get("workers"), list) else []
            count = result.get("count", len(workers))
        elif isinstance(result, list):
            workers = result
            count = len(workers)
        else:
            return f"Workers: {result}"
        if not workers:
            return "No workers are currently registered."
        items = []
        for worker in workers[:6]:
            if isinstance(worker, dict):
                label = worker.get("name") or worker.get("worker_id") or worker.get("id")
                status = worker.get("status") or worker.get("evaluation_status") or "registered"
                capabilities = worker.get("capabilities") or worker.get("capability_ids") or []
                cap_text = f", capabilities={len(capabilities)}" if isinstance(capabilities, list) else ""
                items.append(f"{label} [{status}{cap_text}]")
        return f"Workers ({count}): " + "; ".join(items) + "."

    @staticmethod
    def _summarize_capability_search(result: Any) -> str:
        if not isinstance(result, dict):
            return f"Capability search: {result}"
        workers = result.get("workers") if isinstance(result.get("workers"), list) else []
        query = (result.get("query") or {}).get("name") if isinstance(result.get("query"), dict) else None
        if not workers:
            return f"No workers matched capability {query or 'request'}."
        names = [
            str(worker.get("name") or worker.get("worker_id") or worker.get("id"))
            for worker in workers[:6]
            if isinstance(worker, dict)
        ]
        return f"Workers matching {query or 'capability'}: " + "; ".join(names) + "."

    @staticmethod
    def _summarize_flow_list(result: Any) -> str:
        if isinstance(result, list):
            if not result:
                return "No active flows are currently available."
            items = []
            for flow in result[:5]:
                if isinstance(flow, dict):
                    items.append(
                        f"{flow.get('name', 'Unnamed flow')} ({flow.get('id', 'no id')})"
                    )
            return "Available flows: " + "; ".join(items) + "."
        return f"Available flows: {result}"

    @staticmethod
    def _summarize_flow_recommendation(result: Any) -> str:
        if isinstance(result, dict):
            name = result.get("selected_flow_name") or "selected flow"
            flow_id = result.get("selected_flow_id")
            reason = result.get("reason")
            suffix = f" Reason: {reason}" if reason else ""
            return f"I recommend {name}" + (f" ({flow_id})" if flow_id else "") + f".{suffix}"
        return f"Flow recommendation: {result}"

    @staticmethod
    def _summarize_flow_assignment(result: Any) -> str:
        if isinstance(result, dict):
            action = result.get("action", "assigned")
            instance = result.get("instance") if isinstance(result.get("instance"), dict) else result
            instance_id = instance.get("id") if isinstance(instance, dict) else None
            status = instance.get("status") if isinstance(instance, dict) else None
            details = []
            if instance_id:
                details.append(f"instance {instance_id}")
            if status:
                details.append(f"status {status}")
            suffix = f" ({', '.join(details)})" if details else ""
            return f"Flow {action}{suffix}."
        return f"Flow assignment completed: {result}"

    @staticmethod
    def _compact_tool_result(result: Any) -> str:
        if isinstance(result, dict):
            compact = {
                key: result.get(key)
                for key in ("id", "name", "state", "status", "flow_id", "active_node_ids")
                if result.get(key) is not None
            }
            return json.dumps(compact or result, default=str)[:500]
        return str(result)[:500]

    @staticmethod
    def _summarize_pending_decisions(result: Any) -> str:
        if not isinstance(result, dict):
            return f"Pending decisions: {result}"
        if not result.get("pending"):
            return "No pending human decisions were found for that project."
        decisions = result.get("decisions")
        if isinstance(decisions, list) and decisions:
            items = []
            for decision in decisions[:3]:
                if isinstance(decision, dict):
                    title = decision.get("title") or decision.get("gate_type") or decision.get("id")
                    items.append(str(title))
            if items:
                return "Pending decisions: " + "; ".join(items) + "."
        gate_id = result.get("gate_id")
        return f"Pending human decisions found for gate {gate_id}."

    async def _normalize_human_directive_response(
        self,
        response_text: str,
        *,
        project_id: str,
        tools: list[ToolDefinition],
    ) -> str:
        """Normalize fallback-model pseudo tool markup in direct CEO chat.

        Some providers in the fallback chain do not return structured tool calls
        even when tool definitions are supplied. They may instead emit tags like
        ``<human.notify>{"message": "..."}</human.notify>``. Direct chat should
        never expose those tags to operators. For real action tools, execute the
        call and replace the tag with a concise result summary.
        """
        if not response_text:
            return response_text

        terminal_tools = {"human.notify", "human.await_decision"}
        executable_tools = {tool.function.name for tool in tools} | terminal_tools
        action_tools = {tool.function.name for tool in tools} - terminal_tools
        pattern = re.compile(
            r"<(?P<tool>[A-Za-z0-9_.-]+)>\s*(?P<body>\{.*?\})\s*</(?P=tool)>",
            flags=re.DOTALL,
        )
        cursor = 0
        parts: list[str] = []
        changed = False

        for match in pattern.finditer(response_text):
            parts.append(response_text[cursor:match.start()])
            cursor = match.end()

            tool_name = match.group("tool")
            raw_body = match.group("body").strip()
            if tool_name not in executable_tools:
                parts.append(match.group(0))
                continue

            changed = True
            try:
                parsed = json.loads(raw_body)
            except json.JSONDecodeError:
                parsed = {}
            args = parsed if isinstance(parsed, dict) else {}

            if tool_name == "human.notify":
                message = args.get("message") or args.get("response") or args.get("summary")
                parts.append(str(message).strip() if message else raw_body)
                continue

            if tool_name not in action_tools:
                parts.append(raw_body)
                continue

            if project_id and project_id != "operator-direct" and "project_id" not in args:
                args["project_id"] = project_id

            result = await self.execute_tool(tool_name, args)
            parts.append(
                f"{tool_name} result: {json.dumps(result, default=str, ensure_ascii=False)}"
            )

        if not changed:
            return CSuiteAgent._clean_human_directive_text(response_text)

        parts.append(response_text[cursor:])
        return CSuiteAgent._clean_human_directive_text(
            "\n".join(part.strip() for part in parts if part.strip())
        )

    @staticmethod
    def _clean_human_directive_text(text: str) -> str:
        """Remove provider-only reasoning markup from operator-visible chat."""
        cleaned = re.sub(
            r"<thought>.*?</thought>",
            "",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        cleaned = re.sub(r"</?thought>", "", cleaned, flags=re.IGNORECASE)
        return cleaned.strip()

    async def _directive_think(
        self, envelope: MessageEnvelope, action: str, *, resume: bool = False
    ) -> None:
        """Run think() in response to a directive action.

        Builds a task-oriented prompt from the directive payload, then runs
        the LLM loop with the agent's workflow tools so it can call
        project.transition / review.aggregate / etc.

        ``resume=True`` (RESUME re-execution after a restart) makes think()
        restore the persisted checkpoint — prior messages, iteration, and
        tool results — instead of starting the directive prompt over.
        """
        project_id = envelope.project_id or envelope.payload.get("project_id", "unknown")
        project_name = envelope.payload.get("project_name", "")
        description = envelope.payload.get("description", "")
        state = envelope.payload.get("state", "")
        context_str = envelope.payload.get("context", "")

        action_instructions: dict[str, str] = {
            "START_FEASIBILITY": (
                "You have been tasked to perform a **feasibility assessment** for a new project.\n\n"
                "## Your Task\n"
                "1. Analyse the project description for technical feasibility, resource requirements, "
                "risks, and strategic alignment.\n"
                "2. Produce a concise feasibility recommendation (APPROVED, NEEDS_REVISION, or REJECTED).\n"
                "3. FIRST call `document.create_draft` with `doc_type=FEASIBILITY_REPORT`, "
                "`project_id`, and `content` holding your full feasibility analysis and "
                "recommendation, and keep the returned document id.\n"
                "4. Then call `review.aggregate` with `project_id`, `verdict`, `actor_id`, and "
                "that `document_id` to advance the project from FEASIBILITY_CHECK to "
                "FEASIBILITY_REPORT.\n\n"
                "Use the `project.status` tool first to confirm the project is in FEASIBILITY_CHECK, "
                "then create the FEASIBILITY_REPORT draft, then call `review.aggregate`."
            ),
            "START_PDR": (
                "The project has been approved for a **Preliminary Design Review (PDR)**.\n\n"
                "Your task: coordinate with the CTO to produce the PDR document, then call "
                "`review.aggregate` once all reviewers respond."
            ),
            "START_CDR": (
                "The project has reached **Critical Design Review (CDR)**.\n\n"
                "Your task: verify CDR document is ready, fan-out review requests to C-Suite, "
                "then call `review.aggregate` when all reviews are in."
            ),
            "RESUME": (
                f"The system is resuming from a restart. Project is currently in state: **{state}**.\n\n"
                "Check the current project status with `project.status`, then determine and "
                "execute the next action required based on the current state.\n"
                "If in FEASIBILITY_CHECK: run feasibility and call `review.aggregate`.\n"
                "If in PDR_REVIEW or CDR_REVIEW: check if all reviews are in and call "
                "`review.aggregate`.\n"
            ),
            # COO
            "COORDINATE_REVIEW": (
                "Coordinate a full C-Suite review of the current project document.\n\n"
                "1. Use `project.status` to get the current state and pending review IDs.\n"
                "2. Fan out REVIEW_REQUEST messages to all assigned reviewers.\n"
                "3. Wait for all responses, then call `review.aggregate` to advance the state.\n"
                "4. If any reviewer times out (>120s), count it as APPROVED with a note.\n"
                "5. If CSO VETOs, call `project.transition` with event `cso_veto`."
            ),
            "ALLOCATE_RESOURCES": (
                "Review team capacity and allocate resources for the current project.\n\n"
                "1. List all teams involved in the project.\n"
                "2. Assess current workload vs. capacity for each team.\n"
                "3. Identify any overallocated or under-resourced teams.\n"
                "4. Recommend resource adjustments or hiring if needed.\n"
                "5. Document your allocation decision in the project context."
            ),
            "CHECK_SPRINT_HEALTH": (
                "Perform a sprint health assessment for the current project.\n\n"
                "1. Use `project.status` to get current sprint data.\n"
                "2. Calculate velocity, completion rate, and blockers.\n"
                "3. Identify at-risk issues or missed milestones.\n"
                "4. Send targeted QUERY messages to relevant PMs for status.\n"
                "5. Publish a SPRINT_REPORT with your health assessment."
            ),
            # CFO
            "COST_REVIEW": (
                "Perform a detailed cost review of the current project.\n\n"
                "1. Use `project.status` to gather budget data and estimates.\n"
                "2. Compare actual vs. planned spend.\n"
                "3. Calculate burn rate and projected cost at completion.\n"
                "4. Identify cost overruns and their root causes.\n"
                "5. Recommend cost optimization measures.\n"
                "6. Submit a REVIEW_RESPONSE with financial verdict (APPROVED/NEEDS_REVISION/REJECTED)."
            ),
            "BUDGET_CHECK": (
                "Validate that the project's financial commitments are within budget policy.\n\n"
                "1. Check total committed budget vs. approved limit.\n"
                "2. Review any unplanned expenses or scope creep costs.\n"
                "3. Flag any line items that violate financial policy.\n"
                "4. Approve or reject the budget with a clear rationale."
            ),
            "KPI_REPORT": (
                "Generate a comprehensive KPI report for the project.\n\n"
                "1. Collect velocity, quality, cost, and timeline metrics.\n"
                "2. Compare against targets and historical baselines.\n"
                "3. Identify trends (improving, stable, declining) for each KPI.\n"
                "4. Produce actionable recommendations for each underperforming KPI.\n"
                "5. Publish the report as a SPRINT_REPORT message."
            ),
            # CTO
            "ARCHITECTURE_REVIEW": (
                "Conduct a technical architecture review of the project design.\n\n"
                "1. Assess scalability, maintainability, and security of the architecture.\n"
                "2. Identify single points of failure and technical debt.\n"
                "3. Evaluate technology choices against platform standards.\n"
                "4. Provide specific, actionable improvement recommendations.\n"
                "5. VETO with BLOCKER if the architecture has critical safety issues."
            ),
            "SPRINT_DECOMPOSE": (
                "Decompose project requirements into sprint-ready issues.\n\n"
                "1. Parse the requirements document for user stories and technical tasks.\n"
                "2. Categorize each as FEATURE, TEST, QA, INFRA, or DOCS.\n"
                "3. Estimate story points (calibrate using historical agent correction factors).\n"
                "4. Assign priorities (P0/P1/P2/P3) and dependencies.\n"
                "5. Publish the sprint plan as a SPRINT_PLAN message to the COO."
            ),
            # CSO
            "SECURITY_AUDIT": (
                "Conduct a comprehensive security audit of the project.\n\n"
                "1. Review authentication and authorization design.\n"
                "2. Check for known vulnerability patterns (OWASP Top 10).\n"
                "3. Validate encryption at rest and in transit.\n"
                "4. Review dependency and supply chain security.\n"
                "5. Check compliance requirements (SOC2, GDPR, HIPAA as applicable).\n"
                "6. VETO any critical security findings with BLOCKER severity."
            ),
            "THREAT_MODEL": (
                "Build a threat model for the project.\n\n"
                "1. Identify assets, actors, and trust boundaries.\n"
                "2. Enumerate threats using STRIDE methodology.\n"
                "3. Assess likelihood and impact for each threat.\n"
                "4. Recommend mitigations prioritized by risk score.\n"
                "5. Document findings in the project context."
            ),
            # CIO
            "TECH_ASSESSMENT": (
                "Perform a technology stack assessment for the project.\n\n"
                "1. Evaluate technology choices against enterprise standards.\n"
                "2. Assess integration complexity and API governance.\n"
                "3. Review data architecture and storage strategy.\n"
                "4. Check observability and monitoring coverage.\n"
                "5. Provide a technology viability verdict with specific recommendations."
            ),
            "IT_GOVERNANCE_REVIEW": (
                "Review the project for IT governance compliance.\n\n"
                "1. Check alignment with enterprise architecture roadmap.\n"
                "2. Verify data sovereignty and privacy compliance.\n"
                "3. Review vendor risk and dependency management.\n"
                "4. Assess technical debt implications.\n"
                "5. Document governance findings and required remediations."
            ),
            # CHRM
            "CAPACITY_CHECK": (
                "Assess team capacity for the current project workload.\n\n"
                "1. Review assigned agents and their current workload.\n"
                "2. Check agent profiles for correction factors and historical performance.\n"
                "3. Identify overallocated or underperforming agents.\n"
                "4. Recommend workload redistribution or capacity adjustments.\n"
                "5. Flag any unsustainable commitments to the COO."
            ),
            "WORKFORCE_REVIEW": (
                "Conduct a workforce planning review for the project.\n\n"
                "1. Map required skills against available agent capabilities.\n"
                "2. Identify skill gaps that could block delivery.\n"
                "3. Recommend training, hiring, or role changes.\n"
                "4. Review team health indicators (sentiment, velocity, blocker rate).\n"
                "5. Produce a workforce readiness assessment."
            ),
        }

        task_instruction = action_instructions.get(
            action.upper(),
            f"Execute the required action for directive: {action}. "
            "Check project status first and determine next steps.",
        )

        messages = [
            {"role": "system", "content": self._system_prompt},
            {
                "role": "user",
                "content": (
                    f"## Directive: {action}\n\n"
                    f"## Project\n"
                    f"- ID: {project_id}\n"
                    f"- Name: {project_name}\n"
                    f"- Description: {description}\n"
                    + (f"- State: {state}\n" if state else "")
                    + (f"- Context: {context_str}\n" if context_str else "")
                    + f"\n{task_instruction}"
                ),
            },
        ]

        tools = self._build_workflow_tool_definitions()
        # Actions whose instruction mandates a named tool call and which
        # have no deterministic recovery: a text-only "completed" turn
        # would consume the directive while leaving the project parked.
        requires_tool = action.upper() in CSuiteAgent._TOOL_REQUIRED_ACTIONS
        try:
            result = await self.think(
                messages=messages,
                tools=tools,
                require_tool_call=requires_tool,
                resume=resume,
            )
            if requires_tool and not self._messages_have_tool_effect(
                result if isinstance(result, list) else messages
            ):
                logger.warning(
                    "csuite_directive_text_only_no_tool_call",
                    extra=self._log_extra(
                        action=action,
                        project_id=project_id,
                        iteration=len(messages),
                    ),
                )
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your previous reply made no tool call, so the directive "
                            "had no effect. You MUST now call a tool (for example "
                            "`project.status` then `review.aggregate`) to execute "
                            "this directive."
                        ),
                    }
                )
                retry_result = await self.think(
                    messages=messages,
                    tools=tools,
                    tool_choice="required",
                    require_tool_call=True,
                )
                if not self._messages_have_tool_effect(
                    retry_result if isinstance(retry_result, list) else messages
                ):
                    logger.warning(
                        "csuite_directive_no_tool_call_after_retry",
                        extra=self._log_extra(
                            action=action,
                            project_id=project_id,
                            iteration=len(messages),
                        ),
                    )
                    await self._fail_directive_no_tool_effect(
                        envelope, action, project_id
                    )
        finally:
            # A model may spend its budget inspecting aliases or retrying a
            # failed tool after the durable document has already been created.
            # Reconcile the stage at the control-plane boundary so a
            # successful artifact cannot leave the project permanently parked
            # in its creation state.
            await self._recover_directive_progress(envelope, action)

    # Actions that must produce a tool effect for the directive to count
    # as handled (no deterministic recovery exists for these).
    _TOOL_REQUIRED_ACTIONS = frozenset({"START_FEASIBILITY", "COORDINATE_REVIEW"})

    @staticmethod
    def _messages_have_tool_effect(messages: list[Any]) -> bool:
        """True if a think() transcript shows an executed tool call.

        The initial directive messages contain only system/user roles, so
        any ``tool`` role message (appended by AgentBase after execution)
        or assistant message carrying ``tool_calls`` proves tool effect.
        """
        for message in messages:
            if isinstance(message, dict) and (
                message.get("role") == "tool" or message.get("tool_calls")
            ):
                return True
        return False

    async def _fail_directive_no_tool_effect(
        self, envelope: MessageEnvelope, action: str, project_id: Any
    ) -> None:
        """Fire the wildcard ``unrecoverable_error`` transition exactly once.

        The checkpoint is deleted only after the transition succeeds; on
        transition failure this raises RuntimeError so the caller NACKs
        and the directive is redelivered instead of silently consumed.
        """
        if not project_id or str(project_id) == "unknown":
            raise RuntimeError(
                f"directive {action} produced no tool call and has no project_id"
            )
        result = await self.execute_tool(
            "project.transition",
            {
                "project_id": str(project_id),
                "event": "unrecoverable_error",
                "actor_id": self.agent_id,
                "context": {
                    "action": action.upper(),
                    "reason": "directive produced no tool call after corrective retry",
                },
            },
        )
        if isinstance(result, dict) and result.get("error"):
            raise RuntimeError(
                f"unrecoverable_error transition failed: {result.get('error')}"
            )
        await self.delete_checkpoint()

    @staticmethod
    def _financial_evidence(status: dict[str, Any]) -> str:
        """Render sourced financial inputs without inventing project claims."""
        config = status.get("config") if isinstance(status.get("config"), dict) else {}
        model = config.get("financial_model") or config.get("budget") or {}
        if isinstance(model, dict) and model:
            rendered = json.dumps(model, indent=2, sort_keys=True, default=str)
            return (
                "The following values come from `project.config` and require CFO validation; "
                "no additional values have been inferred:\n\n"
                f"```json\n{rendered}\n```\n"
            )
        return (
            "- Implementation estimate: **UNRESOLVED — CFO estimate required**.\n"
            "- Operating-cost estimate: **UNRESOLVED — CFO estimate required**.\n"
            "- Expected benefits and measurement baseline: **UNRESOLVED — sponsor/CFO input required**.\n"
            "- ROI, payback period, contingency, and sprint allocation: **NOT CALCULATED** until "
            "the preceding sourced inputs are approved.\n"
        )

    @classmethod
    def _build_review_document_content(
        cls,
        *,
        doc_type: str,
        project_id: str,
        status: dict[str, Any],
        revision_requested: bool,
        revision_reason: str,
    ) -> str:
        """Build a reviewable stage artifact with explicit evidence gaps."""
        project_name = str(status.get("name") or project_id)
        description = str(status.get("description") or "No project description was provided.")
        stage_focus = {
            "PDR": "proposed design, scope, feasibility assumptions, and approval criteria",
            "CDR": "implementation design, interfaces, controls, test strategy, and traceability",
            "RR": "release evidence, operational readiness, rollback, ownership, and residual risk",
        }.get(doc_type, "governed project evidence")
        revision_section = ""
        if revision_requested:
            revision_section = (
                "## Requested remediation\n\n"
                f"{revision_reason or 'Reviewer-requested changes were not supplied in the directive.'}\n\n"
                "This section records requested changes only. It does not claim remediation is complete; "
                "reviewers must verify the evidence below.\n\n"
            )

        return (
            f"# {doc_type} — {project_name}\n\n"
            "## Document purpose and provenance\n\n"
            f"- Project ID: `{project_id}`\n"
            f"- Source state: `{status.get('state') or 'UNKNOWN'}`\n"
            f"- Review focus: {stage_focus}.\n"
            "- Evidence rule: statements marked REQUIRED, UNRESOLVED, or NOT PROVIDED are review "
            "gaps, not completed controls.\n\n"
            "## Objective, scope, and requirements\n\n"
            f"{description}\n\n"
            "- In-scope capabilities: derive and approve concrete acceptance criteria from the project "
            "objective before implementation.\n"
            "- Out-of-scope items: **UNRESOLVED — sponsor decision required**.\n"
            "- Functional requirements and traceability: **NOT PROVIDED — requirements owner must attach "
            "requirement IDs and acceptance tests**.\n"
            "- Non-functional requirements: security, reliability, performance, accessibility, privacy, "
            "operability, and recovery targets are **REQUIRED and must be quantified**.\n\n"
            "## Proposed architecture and interfaces\n\n"
            "The proposed boundary keeps AIAT as the authority/control plane: orchestrator and router "
            "coordinate adapter-backed workers through the authenticated tool service; project state, "
            "documents, reviews, approvals, and telemetry remain durable control-plane records. This is a "
            "proposal requiring CTO/CIO verification, not evidence of deployment.\n\n"
            "```mermaid\nflowchart LR\n  Human --> Control[AIAT orchestrator and router]\n  Control --> Tools[Authenticated tool service]\n  Tools --> Workers[Sandboxed adapter-backed workers]\n  Control --> Data[(Project records and artifacts)]\n  Control --> Gates[Review and approval gates]\n```\n\n"
            "- API/interface contracts: **NOT PROVIDED — schemas, failure modes, idempotency, and versioning "
            "evidence required**.\n"
            "- Data model and migration impact: **NOT PROVIDED — ownership, classification, retention, and "
            "recovery evidence required**.\n"
            "- Capacity and dependency assumptions: **UNRESOLVED — measured baselines required**.\n\n"
            "## Security, privacy, and governance requirements\n\n"
            "- Threat model and trust boundaries: **REQUIRED — CSO-owned assessment and mitigations**.\n"
            "- Identity, least privilege, secrets, and credential rotation: **REQUIRED — configuration and "
            "test evidence must be attached**.\n"
            "- Sandbox and egress policy: **REQUIRED — selected profile, allowlist, and escape-test evidence**.\n"
            "- Dependency provenance and vulnerability scans: **REQUIRED — scanner reports, SBOM, "
            "and exceptions**; licence/notices are informational metadata.\n"
            "- Privacy classification, retention, deletion, incident response, and audit ownership: "
            "**UNRESOLVED until project-specific policy evidence is approved**.\n\n"
            "## Financial model\n\n"
            f"{cls._financial_evidence(status)}\n"
            "## Risks, decisions, and mitigations\n\n"
            "| Risk/decision | Current evidence | Owner | Exit criterion |\n"
            "|---|---|---|---|\n"
            "| Requirements ambiguity | NOT PROVIDED | Production PM | Approved requirements and tests |\n"
            "| Architecture/interface risk | PROPOSED ONLY | CTO/CIO | Reviewed diagrams and contracts |\n"
            "| Security/privacy risk | NOT PROVIDED | CSO | Threat model and control evidence |\n"
            "| Cost/value risk | UNRESOLVED | CFO | Sourced estimate and benefit baseline |\n"
            "| Delivery/operations risk | NOT PROVIDED | COO/DevOps/QA | Execution, test, rollback, and runbook evidence |\n\n"
            "## Verification and readiness evidence\n\n"
            "- Test plan and results: **NOT PROVIDED**.\n"
            "- Semgrep/SCA, provenance, and sandbox results: **NOT PROVIDED**; licence metadata is informational when present.\n"
            "- Observability, SLOs, alerts, backup/restore, rollback, and incident runbook: **NOT PROVIDED**.\n"
            "- Worker outputs and issue completion evidence: **NOT PROVIDED**.\n"
            "- Human/C-Suite approvals and accepted residual risks: recorded by the durable review and "
            "approval-gate workflows; this document does not self-approve them.\n\n"
            f"{revision_section}"
            "## Reviewer decision checklist\n\n"
            "Reviewers must reject or request revision when required project-specific evidence remains "
            "missing; approval must cite the evidence IDs or artifacts relied upon.\n"
        )

    async def _recover_directive_progress(
        self,
        envelope: MessageEnvelope,
        action: str,
    ) -> None:
        """Finish deterministic document handoffs after a directive turn."""
        action_upper = action.upper()
        if action_upper == "START_FEASIBILITY":
            await self._recover_feasibility_report(envelope)
            return
        doc_type = {
            "START_PDR": "PDR",
            "START_CDR": "CDR",
            "START_RR": "RR",
        }.get(action_upper)
        if doc_type is None:
            return

        project_id = envelope.project_id or envelope.payload.get("project_id")
        if not project_id:
            return

        try:
            status = await self.execute_tool("project.status", {"project_id": project_id})
            if not isinstance(status, dict) or status.get("error"):
                return

            expected_state = {
                "PDR": "PDR_CREATION",
                "CDR": "CDR_CREATION",
                "RR": "RR_CREATION",
            }[doc_type]
            current_state = str(status.get("state") or "")
            review_state = "PDR_REVIEW" if doc_type == "PDR" else "CDR_REVIEW"
            if current_state not in {expected_state, review_state}:
                return

            directive_context = envelope.payload.get("context")
            triggered_by_event = str(
                envelope.payload.get("triggered_by_event") or ""
            ).lower()
            # The transition event is the durable source of truth.  Router
            # adapters may omit or normalize the optional context object, but
            # they must preserve the event that caused this directive.  This
            # also makes a queued/replayed revision directive idempotently
            # produce the next document version instead of re-submitting the
            # old artifact.
            revision_event = {
                "PDR": "pdr_revision_requested",
                "CDR": "cdr_revision_requested",
            }.get(doc_type)
            revision_requested = (
                isinstance(directive_context, dict)
                and bool(directive_context.get("revision_requested"))
            ) or triggered_by_event == revision_event
            revision_reason = (
                str(directive_context.get("reason") or "").strip()
                if isinstance(directive_context, dict)
                else ""
            )
            if revision_requested and revision_event and current_state == review_state:
                # A model can submit the old document before the deterministic
                # recovery runs. Re-open the creation stage once, carrying a
                # consumed marker so the resulting stage directive cannot
                # create an unbounded sequence of revisions.
                reopened = await self.execute_tool(
                    "project.transition",
                    {
                        "project_id": project_id,
                        "event": revision_event,
                        "actor_id": self.agent_id,
                        "context": {
                            "revision_recovery": "consumed",
                            "revision_requested": False,
                            "reason": revision_reason,
                        },
                    },
                )
                if isinstance(reopened, dict) and reopened.get("error"):
                    return
                current_state = expected_state
            document_content = self._build_review_document_content(
                doc_type=doc_type,
                project_id=str(project_id),
                status=status,
                revision_requested=revision_requested,
                revision_reason=revision_reason,
            )

            latest = await self.execute_tool(
                "document.get_latest",
                {"project_id": project_id, "doc_type": doc_type},
            )
            if revision_requested and isinstance(latest, dict) and not latest.get("error"):
                revised = await self.execute_tool(
                    "document.create_draft",
                    {
                        "project_id": project_id,
                        "doc_type": doc_type,
                        "title": f"{doc_type} — {status.get('name') or project_id}",
                        "content": document_content,
                        "created_by": self.agent_id,
                    },
                )
                if isinstance(revised, dict):
                    latest = revised.get("document") or revised
            elif not isinstance(latest, dict) or latest.get("error"):
                latest = await self.execute_tool(
                    "document.create_draft",
                    {
                        "project_id": project_id,
                        "doc_type": doc_type,
                        "title": f"{doc_type} — {status.get('name') or project_id}",
                        "content": document_content,
                        "created_by": self.agent_id,
                    },
                )
                if isinstance(latest, dict):
                    latest = latest.get("document") or latest

            document_id = latest.get("id") if isinstance(latest, dict) else None
            if not document_id:
                return

            submitted = False
            if current_state == expected_state:
                result = await self.execute_tool(
                    "document.submit",
                    {
                        "project_id": project_id,
                        "doc_type": doc_type,
                        "document_id": document_id,
                        "actor_id": self.agent_id,
                    },
                )
                submitted = not (isinstance(result, dict) and result.get("error"))
                logger.info(
                    "csuite_directive_document_reconciled",
                    extra=self._log_extra(
                        action=action_upper,
                        project_id=project_id,
                        doc_type=doc_type,
                        document_id=document_id,
                        submitted=submitted,
                        revision_requested=revision_requested,
                        triggered_by_event=triggered_by_event,
                    ),
                )

            if doc_type in {"PDR", "CDR"} and (submitted or current_state.endswith("_REVIEW")):
                review = await self.execute_tool(
                    "review.start_session",
                    {
                        "project_id": project_id,
                        "document_id": document_id,
                        "review_type": doc_type,
                    },
                )
                if isinstance(review, dict) and review.get("error"):
                    logger.warning(
                        "csuite_directive_review_start_failed",
                        extra=self._log_extra(
                            action=action_upper,
                            project_id=project_id,
                            doc_type=doc_type,
                            error=review.get("error"),
                        ),
                    )
        except Exception:
            logger.warning(
                "csuite_directive_progress_recovery_failed",
                extra=self._log_extra(action=action_upper, project_id=project_id),
                exc_info=True,
            )

    async def _recover_feasibility_report(self, envelope: MessageEnvelope) -> None:
        """Create the FEASIBILITY_REPORT stub the CEO turn may have missed.

        Mirrors the PDR/CDR create-if-missing guard: when the latest
        FEASIBILITY_REPORT already exists this is a no-op.  There is no
        feasibility submit transition (``document.submit`` only covers
        PDR/CDR/RR), so approval is applied by the orchestrator transition
        backstop when the CEO aggregates with this document.

        The created document is an explicitly marked STUB placeholder
        (``[STUB]`` title, banner body, ``STUB_PLACEHOLDER`` status): it
        exists so recovery does not crash-loop or leave the feasibility
        endpoint permanently 404, but it is NOT a feasibility assessment
        and must never read as completed feasibility.  Note the document
        tool drops ``title`` (no title column); the persisted markers are
        the body banner and the status.
        """
        project_id = envelope.project_id or envelope.payload.get("project_id")
        if not project_id:
            return
        try:
            status = await self.execute_tool("project.status", {"project_id": project_id})
            if not isinstance(status, dict) or status.get("error"):
                return
            if str(status.get("state") or "") not in {"FEASIBILITY_CHECK", "FEASIBILITY_REPORT"}:
                return
            latest = await self.execute_tool(
                "document.get_latest",
                {"project_id": project_id, "doc_type": "FEASIBILITY_REPORT"},
            )
            if isinstance(latest, dict) and not latest.get("error") and latest.get("id"):
                return
            description = str(envelope.payload.get("description") or "").strip()
            context = envelope.payload.get("context")
            context_text = (
                "\n".join(f"- {key}: {value}" for key, value in context.items())
                if isinstance(context, dict) and context
                else str(context or "").strip()
            )
            lines = [
                f"# STUB — Feasibility Report placeholder — {status.get('name') or project_id}",
                "",
                "> STUB: deterministic recovery placeholder — NOT a feasibility "
                "assessment. The LLM feasibility aggregate is pending/failed; "
                "do not treat this document as a completed feasibility report.",
                "",
                "Verdict: PENDING",
            ]
            if description:
                lines += ["", "## Project description", "", description]
            if context_text:
                lines += ["", "## Context", "", context_text]
            created = await self.execute_tool(
                "document.create_draft",
                {
                    "project_id": project_id,
                    "doc_type": "FEASIBILITY_REPORT",
                    "title": f"[STUB] FEASIBILITY_REPORT — {status.get('name') or project_id}",
                    "content": "\n".join(lines),
                    "created_by": self.agent_id,
                    "status": "STUB_PLACEHOLDER",
                },
            )
            document = created.get("document") or created if isinstance(created, dict) else None
            if isinstance(document, dict) and document.get("id") and not document.get("error"):
                logger.info(
                    "csuite_feasibility_report_recovered",
                    extra=self._log_extra(
                        action="START_FEASIBILITY",
                        project_id=project_id,
                        doc_type="FEASIBILITY_REPORT",
                        document_id=document.get("id"),
                    ),
                )
        except Exception:
            logger.warning(
                "csuite_feasibility_recovery_failed",
                extra=self._log_extra(action="START_FEASIBILITY", project_id=project_id),
                exc_info=True,
            )

    def _build_workflow_tool_definitions(self) -> list[ToolDefinition]:
        """Build ToolDefinition objects from the dynamic runtime catalog."""
        if hasattr(self, "available_tool_definitions"):
            return self.available_tool_definitions()
        return tool_definitions_for_agent(role=AgentRole.ORCHESTRATOR, team_id="exec_ceo")

        # Historical static definitions kept below as a readable reference for
        # detailed argument shapes. Runtime exposure now comes from the manifest
        # and policy so newly added tools do not require editing this method.
        return [
            ToolDefinition(
                function=ToolFunction(
                    name="project.status",
                    description="Get current project status and state.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            }
                        },
                        "required": ["project_id"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="project.list",
                    description="List projects with optional filters such as state or limit.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "state": {
                                "type": "string",
                                "description": "Optional project state filter.",
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum number of projects to return.",
                            },
                        },
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="review.aggregate",
                    description=(
                        "Aggregate all reviews and advance project state from "
                        "FEASIBILITY_CHECK → FEASIBILITY_REPORT, or "
                        "PDR_REVIEW → CDR_CREATION, etc. "
                        "Call this when all reviews are complete."
                    ),
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            },
                            "verdict": {
                                "type": "string",
                                "enum": [
                                    "APPROVED",
                                    "APPROVED_WITH_COMMENTS",
                                    "NEEDS_REVISION",
                                    "REJECTED",
                                ],
                                "description": "Aggregate review verdict.",
                            },
                            "actor_id": {
                                "type": "string",
                                "description": "ID of the agent submitting the aggregate.",
                            },
                            "session_id": {
                                "type": "string",
                                "description": "Optional review session ID.",
                            },
                            "document_id": {
                                "type": "string",
                                "description": (
                                    "Optional document ID already created for this "
                                    "stage (e.g. the FEASIBILITY_REPORT draft)."
                                ),
                            },
                        },
                        "required": ["project_id", "verdict"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="approval.override_cso",
                    description="Apply a CEO or CSO override on a project after a veto or executive decision.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            },
                            "action": {
                                "type": "string",
                                "enum": ["approve", "block"],
                                "description": "Whether to approve despite veto or block the project.",
                            },
                            "reason": {
                                "type": "string",
                                "description": "Reason for the override decision.",
                            },
                            "actor_id": {
                                "type": "string",
                                "description": "ID of the agent submitting the override.",
                            },
                        },
                        "required": ["project_id", "action"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="project.transition",
                    description="Transition the project to a new state via a workflow event.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            },
                            "event": {
                                "type": "string",
                                "description": (
                                    "Workflow event name. Examples: "
                                    "all_reviews_in, pdr_submitted, cdr_submitted, "
                                    "human_approved, human_rejected."
                                ),
                            },
                            "actor_id": {
                                "type": "string",
                                "description": "Agent or user performing the transition.",
                            },
                            "context": {
                                "type": "object",
                                "description": "Optional context for the transition.",
                            },
                        },
                        "required": ["project_id", "event"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="human.notify",
                    description="Send a notification to the human operator.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            },
                            "message": {
                                "type": "string",
                                "description": "Notification message for the human.",
                            },
                            "notification_type": {
                                "type": "string",
                                "enum": ["INFO", "WARNING", "ERROR", "APPROVAL_REQUIRED"],
                                "description": "Type of notification.",
                            },
                        },
                        "required": ["project_id", "message"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="human.await_decision",
                    description="Check for pending human approval or decision gates on a project.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            }
                        },
                        "required": ["project_id"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="project.create",
                    description="Create a new project with title, description, and initial scope.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "title": {
                                "type": "string",
                                "description": "Project title.",
                            },
                            "description": {
                                "type": "string",
                                "description": "Detailed project description.",
                            },
                            "initial_scope": {
                                "type": "string",
                                "description": "Initial scope definition.",
                            },
                        },
                        "required": ["title", "description"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="capability.list_workers",
                    description="List registered workers, candidates, capabilities, teams, and evaluation state.",
                    parameters={
                        "type": "object",
                        "properties": {},
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="capability.search",
                    description="Search for workers by required capability or skill.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "Capability or skill name to search for.",
                            },
                            "role": {
                                "type": "string",
                                "description": "Optional role filter.",
                            },
                        },
                        "required": ["name"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="flow.list",
                    description="List all available orchestration flows. Returns flow ID, name, version, and active status.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "is_active": {
                                "type": "boolean",
                                "description": "Filter by active status.",
                            },
                        },
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="flow.recommend",
                    description="Recommend the best active flow for a project based on title and description.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_name": {
                                "type": "string",
                                "description": "Project title or short request.",
                            },
                            "project_description": {
                                "type": "string",
                                "description": "Longer project context used for flow selection.",
                            },
                        },
                        "required": ["project_name"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="flow.assign",
                    description="Attach a flow to a project, or switch the project to a different flow. Optionally start it immediately.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            },
                            "flow_id": {
                                "type": "string",
                                "description": "UUID of the flow definition to assign.",
                            },
                            "start_after_assign": {
                                "type": "boolean",
                                "description": "If true, start the assigned flow immediately from its first node.",
                            },
                        },
                        "required": ["project_id", "flow_id"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="flow.invoke",
                    description="Start or resume a flow for a project. The flow must be attached to the project first via the UI.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            },
                            "action": {
                                "type": "string",
                                "enum": ["start", "pause", "resume", "cancel"],
                                "description": "Action to perform on the flow.",
                            },
                        },
                        "required": ["project_id", "action"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="flow.status",
                    description="Get the current status of a flow attached to a project.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            },
                        },
                        "required": ["project_id"],
                    },
                )
            ),
            ToolDefinition(
                function=ToolFunction(
                    name="flow.advance",
                    description="Manually advance a flow node (complete or fail a task node). Use when a task is done or failed.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "project_id": {
                                "type": "string",
                                "description": "UUID of the project.",
                            },
                            "node_id": {
                                "type": "string",
                                "description": "ID of the node to advance.",
                            },
                            "action": {
                                "type": "string",
                                "enum": ["complete", "fail"],
                                "description": "Complete or fail the node.",
                            },
                            "output": {
                                "type": "object",
                                "description": "Output from the node (optional).",
                            },
                            "approved": {
                                "type": "boolean",
                                "description": "For approval nodes: true to approve, false to reject.",
                            },
                        },
                        "required": ["project_id", "node_id", "action"],
                    },
                )
            ),
        ]

    # ------------------------------------------------------------------
    # SYSTEM_EVENT handler — react to orchestrator state transitions
    # ------------------------------------------------------------------

    async def _handle_system_event(self, envelope: MessageEnvelope) -> None:
        """React to workflow state transition notifications from the orchestrator.

        For CEO specialization: notify human on major milestones.
        For other C-Suite: no-op (informational only).
        """
        if CSuiteAgent._is_expired_envelope(envelope):
            logger.info(
                "csuite_system_event_skip_expired",
                extra=self._log_extra(message_id=envelope.message_id),
            )
            return

        event = envelope.payload.get("event", "")
        to_state = envelope.payload.get("to_state", "")
        project_id = envelope.project_id or envelope.payload.get("project_id", "")

        logger.info(
            "csuite_system_event_%s",
            event.lower(),
            extra=self._log_extra(
                event=event,
                to_state=to_state,
                specialization=self._specialization,
            ),
        )

        if self._specialization == "CEO" and to_state in {
            "FEASIBILITY_REPORT",
            "HUMAN_APPROVAL",
            "COMPLETED",
            "FAILED",
            "ARCHIVED",
            "SECURITY_BLOCKED",
        }:
            logger.info(
                "csuite_system_event_skip_workflow_notification",
                extra=self._log_extra(event=event, project_id=project_id, to_state=to_state),
            )
            return

        # Skip LLM calls for projects already in a terminal state
        if project_id and self._storage is not None:
            try:
                from uuid import UUID as _UUID

                project = await self._storage.get_project(_UUID(project_id))
                if project is not None and project.get("state") in (
                    "ARCHIVED",
                    "COMPLETED",
                    "FAILED",
                ):
                    logger.info(
                        "csuite_system_event_skip_terminal_project",
                        extra=self._log_extra(
                            event=event,
                            project_id=project_id,
                            state=project.get("state"),
                        ),
                    )
                    return
            except Exception:
                pass  # If we can't check, proceed normally

        # CEO reacts to key state transitions
        if self._specialization == "CEO" and to_state in {
            "FEASIBILITY_REPORT",
            "HUMAN_APPROVAL",
            "COMPLETED",
            "FAILED",
            "SECURITY_BLOCKED",
        }:
            try:
                await self._ceo_react_to_state(envelope, event, to_state, project_id)
            except Exception as exc:
                logger.warning(
                    "csuite_system_event_reaction_failed",
                    extra=self._log_extra(
                        event=event,
                        project_id=project_id,
                        to_state=to_state,
                        error=str(exc),
                    ),
                )

    async def _ceo_react_to_state(
        self,
        envelope: MessageEnvelope,
        event: str,
        to_state: str,
        project_id: str,
    ) -> None:
        """CEO reacts to a state transition by running the think() loop."""
        state_instructions = {
            "FEASIBILITY_REPORT": (
                "The feasibility assessment is complete. "
                "Call `human.notify` to inform the human that the feasibility report is ready "
                "for their review and decision. Include a brief summary of what happened."
            ),
            "HUMAN_APPROVAL": (
                "The project has reached the human approval gate. "
                "Call `human.notify` to ask the human to review the CDR and approve/reject/edit."
            ),
            "COMPLETED": (
                "The project has been successfully completed! "
                "Call `human.notify` with a congratulatory summary of the completed project."
            ),
            "FAILED": (
                "The project has failed. "
                "Call `human.notify` with the failure reason and any recommendations."
            ),
            "SECURITY_BLOCKED": (
                "The project is blocked due to a CSO security veto. "
                "Call `human.notify` to inform the human and ask if they want to override or accept."
            ),
        }
        instruction = state_instructions.get(
            to_state,
            f"Project transitioned to {to_state}. Determine appropriate next action.",
        )

        messages = [
            {"role": "system", "content": self._system_prompt},
            {
                "role": "user",
                "content": (
                    f"## Project State Change\n"
                    f"- Project ID: {project_id}\n"
                    f"- Event: {event}\n"
                    f"- New State: {to_state}\n\n"
                    f"{instruction}"
                ),
            },
        ]
        tools = self._build_workflow_tool_definitions()
        await self.think(messages=messages, tools=tools)

    # ------------------------------------------------------------------
    # Review handling
    # ------------------------------------------------------------------

    async def _handle_review_request(self, envelope: MessageEnvelope) -> None:
        """Review a document and produce structured ReviewResponse.

        Uses the think() loop to analyze the document and generate comments.
        For CSO: may include veto=True on BLOCKER findings.
        """
        session_id = envelope.payload.get("session_id", "")
        document_id = envelope.payload.get("document_id", "")
        doc_type = envelope.payload.get("doc_type", "")
        document_payload = envelope.payload.get("document_payload", {})
        if not isinstance(document_payload, dict):
            document_payload = {}
        else:
            document_payload = dict(document_payload)

        # REVIEW_REQUEST contains document metadata, not the document body.
        # Fetch the durable artifact before asking the C-Suite model to review
        # it; otherwise reviewers can only react to the submit envelope and
        # may veto controls that are already present in the stored revision.
        project_id = envelope.project_id or document_payload.get("project_id")
        if project_id and self._tool_client:
            try:
                document = await self.execute_tool(
                    "document.get_latest",
                    {"project_id": project_id, "doc_type": doc_type},
                )
                if not isinstance(document, dict) or document.get("error"):
                    raise RuntimeError("durable document metadata is unavailable")
                if (
                    document_id
                    and document.get("id")
                    and str(document.get("id")) != str(document_id)
                ):
                    # Do not spend an LLM turn on a request for a document
                    # version already superseded by a newer immutable
                    # revision.  A lightweight response lets the COO mark
                    # the old session SUPERSEDED and keeps this stream
                    # moving toward the current review.
                    stale_reply = envelope.reply(
                        msg_type=MessageType.REVIEW_RESPONSE,
                        sender_id=self.agent_id,
                        sender_role=self.role,
                        sender_team=self.team_id,
                        payload={
                            "session_id": session_id,
                            "document_id": document_id,
                            "reviewer_role": self._specialization,
                            "verdict": ReviewVerdict.APPROVED.value,
                            "veto": False,
                            "comments": [],
                            "review_text": "Review request superseded by a newer document revision.",
                        },
                    )
                    await self.publish(stale_reply)
                    logger.info(
                        "csuite_review_skip_stale_document",
                        extra=self._log_extra(
                            project_id=project_id,
                            session_id=session_id,
                            document_id=document_id,
                            latest_document_id=str(document.get("id")),
                        ),
                    )
                    return
                document_payload["document_metadata"] = {
                    key: document.get(key)
                    for key in (
                        "id",
                        "version",
                        "status",
                        "doc_type",
                        "blob_bucket",
                        "blob_key",
                        "blob_sha256",
                    )
                    if document.get(key) is not None
                }
                blob_key = document.get("blob_key")
                if not blob_key:
                    raise RuntimeError("durable document has no blob key")
                blob = await self.execute_tool(
                    "blob.download",
                    {"project_id": project_id, "key": blob_key},
                )
                if (
                    not isinstance(blob, dict)
                    or blob.get("error")
                    or not blob.get("content")
                ):
                    raise RuntimeError("durable document content is unavailable")
                document_payload["document_content"] = str(blob["content"])[:20000]
            except Exception as exc:
                logger.warning(
                    "csuite_review_document_fetch_failed",
                    extra=self._log_extra(
                        project_id=project_id,
                        document_id=document_id,
                        doc_type=doc_type,
                    ),
                    exc_info=True,
                )
                raise RuntimeError(
                    f"Cannot review {doc_type or 'document'} without its durable content"
                ) from exc

        # Build review prompt
        messages = [
            {"role": "system", "content": self._system_prompt},
            {
                "role": "user",
                "content": self._build_review_prompt(doc_type, document_payload),
            },
        ]

        result_messages = await self.think(
            messages=messages,
            tools=self.available_tool_definitions(),
        )
        review_text = self._extract_result(result_messages)

        # Parse review into structured comments
        comments, verdict, has_veto = self._parse_review_output(review_text)

        # Build response envelope
        response_payload: dict[str, Any] = {
            "session_id": session_id,
            "document_id": document_id,
            "reviewer_role": self._specialization,
            "verdict": verdict.value,
            "veto": has_veto,
            "comments": [
                {
                    "section": c.section,
                    "severity": c.severity.value,
                    "body": c.body,
                    "suggested_change": c.suggested_change,
                    "veto": c.veto,
                }
                for c in comments
            ],
            "review_text": review_text,
        }

        reply = envelope.reply(
            msg_type=MessageType.REVIEW_RESPONSE,
            sender_id=self.agent_id,
            sender_role=self.role,
            sender_team=self.team_id,
            payload=response_payload,
        )
        await self.publish(reply)

        logger.info(
            "csuite_review_submitted",
            extra=self._log_extra(
                session_id=session_id,
                verdict=verdict.value,
                comment_count=len(comments),
                veto=has_veto,
                specialization=self._specialization,
            ),
        )

    def _build_review_prompt(
        self,
        doc_type: str,
        document_payload: dict[str, Any],
    ) -> str:
        """Build a review prompt based on specialization."""
        focus_areas = {
            "CSO": "security vulnerabilities, compliance, data protection, access control",
            "CTO": "technical feasibility, architecture quality, scalability, maintainability",
            "CFO": "budget impact, cost-effectiveness, financial risks, ROI",
            "CIO": "technology stack viability, integration risks, innovation alignment",
            "CHRM": "resource availability, skill gaps, team capacity, hiring needs",
        }
        focus = focus_areas.get(self._specialization, "general quality and completeness")

        task_desc = document_payload.get("task", "")
        summary = document_payload.get("summary", "")
        content = (
            document_payload.get("document_content")
            or task_desc
            or summary
            or str(document_payload)[:2000]
        )

        parts = [
            f"## Review Request — {doc_type}",
            f"\n## Document Content\n{content}",
            f"\n## Your Focus Areas\n{focus}",
            "\n## Instructions",
            "Analyze this document from your domain perspective. For each finding:",
            "1. Identify the section (if applicable)",
            "2. Assign a severity: INFO, SUGGESTION, MINOR, MAJOR, WARNING, CONCERN, or BLOCKER",
            "3. Provide clear feedback",
            "4. Suggest specific changes where appropriate",
        ]

        if self._specialization == "CSO":
            parts.append(
                "\nIMPORTANT: If you find a critical security issue, you may VETO "
                "the document by marking severity=BLOCKER and veto=true. "
                "This will halt the project until the issue is resolved."
            )

        parts.append(
            "\nReturn your verdict as one of: APPROVED, APPROVED_WITH_COMMENTS, "
            "NEEDS_REVISION, or REJECTED."
        )
        return "\n".join(parts)

    def _parse_review_output(
        self,
        review_text: str,
    ) -> tuple[list[ReviewComment], ReviewVerdict, bool]:
        """Parse LLM review output into structured comments.

        For now, creates a single comment from the full review text.
        More sophisticated parsing can be added when LLM output is structured.
        """
        # Default to approved with comments if there's review text
        verdict = ReviewVerdict.APPROVED_WITH_COMMENTS if review_text else ReviewVerdict.APPROVED
        has_veto = False

        # Try to detect verdict from text
        text_lower = review_text.lower()
        if "rejected" in text_lower:
            verdict = ReviewVerdict.REJECTED
        elif "needs_revision" in text_lower or "needs revision" in text_lower:
            verdict = ReviewVerdict.NEEDS_REVISION
        elif "approved" in text_lower and "comment" not in text_lower:
            verdict = ReviewVerdict.APPROVED

        # Detect an affirmative CSO veto.  Merely mentioning the word
        # "veto" (for example, "no veto is warranted" or "veto threshold")
        # must not halt a project.
        severity = ReviewSeverity.INFO
        explicit_no_veto = re.search(
            r"\b(?:no|not|without|none|never|doesn['’]?t|does not)\s+"
            r"(?:require(?:s)?|need(?:s)?|warrant(?:s)?|justify|constitute)?\s*"
            r"(?:a\s+)?(?:security\s+)?veto(?:ed|ing)?\b",
            text_lower,
        )
        affirmative_veto = re.search(
            r"(?:"
            r"(?:^|\n)\s*veto\s*[.:=-]|"
            r"\bveto\s*[:=]\s*(?:true|yes|issued|applied)\b|"
            r"\b(?:i|we)\s+(?:hereby\s+)?veto(?:\s+this|\s+the)?\b|"
            r"\bveto(?:ed)?\s+(?:this|the|document|project)\b|"
            r"\b(?:security\s+)?veto\s+(?:is\s+)?(?:issued|applied|active|necessary|warranted)\b|"
            r"\b(?:recommend(?:ed)?|issue|apply|raise)\s+(?:a\s+)?"
            r"(?:security\s+)?veto\b"
            r")",
            text_lower,
        )
        if self._specialization == "CSO" and affirmative_veto and not explicit_no_veto:
            has_veto = True
            severity = ReviewSeverity.BLOCKER
            verdict = ReviewVerdict.REJECTED

        comments = []
        if review_text:
            comment = ReviewComment(
                reviewer_id=self.agent_id,
                reviewer_role=self._specialization,
                reviewer_team=self.team_id,
                severity=severity,
                body=review_text,
                veto=has_veto,
            )
            comments.append(comment)

        return comments, verdict, has_veto

    @staticmethod
    def _extract_result(messages: list[dict[str, Any]]) -> str:
        """Extract the final assistant response text."""
        for msg in reversed(messages):
            if msg.get("role") == "assistant":
                content = msg.get("content")
                if content:
                    return content
        return ""

    # ------------------------------------------------------------------
    # Query handling (advisory)
    # ------------------------------------------------------------------

    async def _handle_query(self, envelope: MessageEnvelope) -> None:
        """Respond to queries with domain-specific analysis."""
        query_text = envelope.payload.get("query", "")
        context = envelope.payload.get("context", "")

        messages = [
            {"role": "system", "content": self._system_prompt},
            {
                "role": "user",
                "content": f"## Query\n{query_text}\n\n## Context\n{context}",
            },
        ]

        result_messages = await self.think(
            messages=messages,
            tools=self.available_tool_definitions(),
        )
        response_text = self._extract_result(result_messages)

        reply = envelope.reply(
            msg_type=MessageType.RESPONSE,
            sender_id=self.agent_id,
            sender_role=self.role,
            sender_team=self.team_id,
            payload={
                "response": response_text,
                "specialization": self._specialization,
            },
        )
        await self.publish(reply)

    # ------------------------------------------------------------------
    # CTO: Sprint planning
    # ------------------------------------------------------------------

    async def _handle_sprint_plan(self, envelope: MessageEnvelope) -> None:
        """CTO: receives sprint plan or creates one from requirements."""
        if self._specialization != "CTO":
            logger.warning(
                "csuite_sprint_plan_ignored_non_cto",
                extra=self._log_extra(specialization=self._specialization),
            )
            return

        sprint_data = envelope.payload.get("sprint", {})
        requirements = envelope.payload.get("requirements", [])

        # Use think() to decompose requirements into issues
        messages = [
            {"role": "system", "content": self._system_prompt},
            {
                "role": "user",
                "content": (
                    "## Sprint Planning\n"
                    f"Decompose these requirements into actionable sprint issues.\n\n"
                    f"## Requirements\n{requirements}\n\n"
                    "Categorize each as: feature, test, qa, docs, infra, or bugfix.\n"
                    "Estimate hours and assign priorities."
                ),
            },
        ]
        result_messages = await self.think(
            messages=messages,
            tools=self.available_tool_definitions(),
        )
        plan_text = self._extract_result(result_messages)

        # Publish sprint plan to relevant departments
        plan_env = MessageEnvelope(
            msg_type=MessageType.SPRINT_PLAN,
            sender_id=self.agent_id,
            sender_role=self.role,
            sender_team=self.team_id,
            recipient_team=envelope.sender_team,
            project_id=envelope.project_id,
            correlation_id=envelope.correlation_id,
            parent_id=envelope.message_id,
            payload={
                "sprint_plan": plan_text,
                "sprint_data": sprint_data,
                "planned_by": self.agent_id,
            },
        )
        await self.publish(plan_env)

        logger.info(
            "cto_sprint_plan_created",
            extra=self._log_extra(sprint=sprint_data.get("name", "unknown")),
        )

    # ------------------------------------------------------------------
    # CTO: Sprint reports
    # ------------------------------------------------------------------

    async def _handle_sprint_report(self, envelope: MessageEnvelope) -> None:
        """CTO: process sprint report and compute KPIs."""
        if self._specialization != "CTO":
            # Non-CTO C-Suite agents forward sprint reports upstream
            await super()._handle_admin_reply(envelope)
            return

        sprint_number = envelope.payload.get("sprint_number")
        completed_points = envelope.payload.get("completed_story_points", 0)
        total_points = envelope.payload.get("total_story_points", 0)

        logger.info(
            "cto_sprint_report_received",
            extra=self._log_extra(
                sprint_number=sprint_number,
                velocity=f"{completed_points}/{total_points}",
            ),
        )

        # Store KPI snapshot
        velocity_val = completed_points / max(total_points, 1)
        kpi = KPISnapshot(
            project_id=envelope.project_id or "",
            agent_id=self.agent_id,
            team_id=self.team_id,
            velocity=velocity_val,
            task_completion_rate=completed_points / max(total_points, 1),
            context={
                "sprint_number": sprint_number,
                "completed_story_points": completed_points,
                "total_story_points": total_points,
            },
        )
        self._kpi_history.append(kpi)

        # Publish KPI upstream
        kpi_env = MessageEnvelope(
            msg_type=MessageType.SPRINT_REPORT,
            sender_id=self.agent_id,
            sender_role=self.role,
            sender_team=self.team_id,
            recipient_team=envelope.sender_team,
            project_id=envelope.project_id,
            correlation_id=envelope.correlation_id,
            parent_id=envelope.message_id,
            payload={
                "kpi": kpi.model_dump(mode="json"),
                "sprint_number": sprint_number,
                "computed_by": self.agent_id,
            },
        )
        await self.publish(kpi_env)

    # ------------------------------------------------------------------
    # CTO: Infrastructure coordination
    # ------------------------------------------------------------------

    async def _handle_infra_ready(self, envelope: MessageEnvelope) -> None:
        """CTO: DevOps PM signals infrastructure is provisioned."""
        if self._specialization != "CTO":
            logger.info(
                "csuite_infra_ready_ignored",
                extra=self._log_extra(specialization=self._specialization),
            )
            return

        sprint_id = envelope.payload.get("sprint_id")
        logger.info(
            "cto_infra_ready",
            extra=self._log_extra(sprint_id=sprint_id),
        )

        # Mark sprint as unblocked and forward notification
        if sprint_id and sprint_id in self._active_sprints:
            self._active_sprints[sprint_id].infra_ready = True

        ack = envelope.reply(
            msg_type=MessageType.ACK,
            sender_id=self.agent_id,
            sender_role=self.role,
            sender_team=self.team_id,
            payload={
                "acknowledged": "infra_ready",
                "sprint_id": sprint_id,
            },
        )
        await self.publish(ack)

    # ------------------------------------------------------------------
    # CTO: Issue decomposition
    # ------------------------------------------------------------------

    async def decompose_issues(
        self,
        *,
        requirements: list[dict[str, Any]],
        project_id: str,
        sprint_id: str | None = None,
    ) -> list[Issue]:
        """Decompose a requirements list into typed issues.

        Returns a list of ``Issue`` objects ready for ISSUE_ASSIGN dispatch.
        """
        _sprint_uuid: UUID | None = UUID(sprint_id) if sprint_id else None
        issues: list[Issue] = []
        for req in requirements:
            issue_type_str = req.get("type", "feature")
            try:
                issue_type = IssueType(issue_type_str)
            except ValueError:
                issue_type = IssueType.FEATURE

            issue = Issue(
                project_id=project_id,
                sprint_id=_sprint_uuid,
                title=req.get("title", "Untitled issue"),
                description=req.get("description"),
                issue_type=issue_type,
                estimated_hours=req.get("estimated_hours"),
                story_points=req.get("story_points"),
                assigned_team=req.get("assigned_team"),
            )
            issues.append(issue)

        return issues

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def specialization(self) -> str:
        return self._specialization

    @property
    def is_cso(self) -> bool:
        return self._specialization == "CSO"

    @property
    def is_cto(self) -> bool:
        return self._specialization == "CTO"

    @property
    def kpi_history(self) -> list[KPISnapshot]:
        return list(self._kpi_history)
