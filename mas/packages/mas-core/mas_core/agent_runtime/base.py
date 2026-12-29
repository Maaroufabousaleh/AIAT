"""AgentBase — abstract foundation for all MAS agent types.

Architecture overview
---------------------
- Connects to the message-router via ``RouterClient`` (HTTP for publish,
  WebSocket for subscribe).
- Maintains a 1 000-entry LRU set of recently processed ``message_id`` values
  for consume-side idempotency (guards against XAUTOCLAIM re-delivery races).
- Exposes a shared ``think()`` loop for task-executing subclasses. The loop:
    1. Restores checkpoint state when resuming.
    2. Calls the LLM gateway with budget/deadline enforcement.
    3. Executes tool calls (if any) with tool-budget tracking.
    4. Saves checkpoint snapshots during execution and clears them on success.
- Checkpoint save/restore is wired to the ``AgentStorage`` layer (injected
  at construction time, optional — if None, checkpoints are disabled).

Subclasses must implement
--------------------------
``handle_message(envelope: MessageEnvelope) -> None``
    The per-message async handler. For task-executing agents this is where the
    ``think()`` loop lives; for routing/admin agents it's the dispatch logic.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
from abc import ABC, abstractmethod
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from contextlib import suppress
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any
from uuid import UUID

from ..llm_gateway.client import LLMGatewayClient
from ..llm_gateway.models import ToolDefinition
from ..observability.metrics import MAS_BUDGET_EXHAUSTED_TOTAL, MAS_LLM_CALLS_TOTAL
from ..observability.tracing import bind_trace_id, clear_trace_context
from .attachment_manager import TempAttachmentManager
from .budget import BudgetExhausted, BudgetTracker
from .config import AgentConfig, GovernanceModelBinding
from .router_client import RouterClient
from .tool_catalog import tool_catalog_prompt, tool_definitions_for_agent

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from ..protocols.enums import AgentRole
    from ..protocols.envelope import MessageEnvelope
    from ..protocols.ws import WSMessageFrame

ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[Any] | Any]


class ModelProvenanceError(RuntimeError):
    """Raised when a governed AgentBase call cannot prove model attribution."""

    code = "MODEL_PROVENANCE_MISMATCH"


# ---------------------------------------------------------------------------
# Simple LRU set (ordered dict used as ordered set)
# ---------------------------------------------------------------------------


class _LRUSet:
    """Fixed-capacity LRU set.  ``add`` evicts the oldest entry when full."""

    def __init__(self, capacity: int) -> None:
        self._capacity = capacity
        self._data: OrderedDict[str, None] = OrderedDict()

    def __contains__(self, item: str) -> bool:
        return item in self._data

    def add(self, item: str) -> None:
        if item in self._data:
            self._data.move_to_end(item)
            return
        self._data[item] = None
        if len(self._data) > self._capacity:
            self._data.popitem(last=False)

    def __len__(self) -> int:
        return len(self._data)


# ---------------------------------------------------------------------------
# AgentBase
# ---------------------------------------------------------------------------


class AgentBase(ABC):
    """Abstract base class for all MAS agents.

    Parameters
    ----------
    config:
        Per-agent settings (id, role, team, router URL, secret, budgets, …).
    storage:
        Optional async storage object.  Must implement:
        - ``save_checkpoint(agent_id, project_id, data) -> None``
        - ``load_checkpoint(agent_id, project_id) -> dict | None``
        - ``delete_checkpoint(agent_id, project_id) -> None``
        If ``None``, checkpoint functionality is disabled (safe for tests).
    """

    def __init__(
        self,
        config: AgentConfig,
        storage: Any | None = None,
        *,
        llm_client: LLMGatewayClient | None = None,
        tool_executor: ToolExecutor | None = None,
    ) -> None:
        self.config = config
        self.agent_id: str = config.agent_id
        self.team_id: str = config.team_id
        self.role: AgentRole = config.agent_role
        self._storage = storage

        # Consume-side idempotency
        self._processed_lru: _LRUSet = _LRUSet(config.lru_size)

        # RouterClient — created lazily by start()
        self._router: RouterClient = RouterClient(
            router_url=config.router_url,
            agent_id=config.agent_id,
            agent_secret=config.agent_secret,
        )

        # Shutdown flag — set by team-runner on SIGTERM / SHUTDOWN message
        self._shutting_down: asyncio.Event = asyncio.Event()

        # Currently active budget tracker (set when processing a task)
        self._budget: BudgetTracker | None = None

        # Currently active envelope (set when processing a message)
        self._current_envelope: MessageEnvelope | None = None

        # Per-dispatch governance model binding.  A context variable keeps an
        # envelope's binding local to the task that is processing it and avoids
        # mutating the long-lived AgentConfig when TeamRunner handles another
        # message for the same agent.
        self._invocation_model_binding: ContextVar[
            GovernanceModelBinding | None
        ] = ContextVar(
            f"aiat_agent_model_binding_{self.agent_id}",
            default=None,
        )

        # Checkpoint restored from Postgres (set by restore_from_checkpoint)
        self._checkpoint: dict[str, Any] | None = None
        self._llm: LLMGatewayClient = llm_client or LLMGatewayClient()
        self._llm_started: bool = False
        self._tool_executor = tool_executor

    def available_tool_definitions(self) -> list[ToolDefinition]:
        """Return the runtime-discovered tool definitions for this agent."""
        if self.config.tool_definitions:
            return [ToolDefinition.model_validate(item) for item in self.config.tool_definitions]
        return tool_definitions_for_agent(
            role=self.role,
            team_id=self.team_id,
            configured_tools=self.config.tool_names,
        )

    def with_runtime_tool_catalog(self, prompt: str) -> str:
        """Append the current runtime tool catalog to a static system prompt."""
        catalog = tool_catalog_prompt(self.available_tool_definitions())
        if not catalog:
            return prompt
        return f"{prompt.rstrip()}\n\n{catalog}"

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start the HTTP client.  Call before using publish/subscribe."""
        await self._router.start()
        if not self._llm_started:
            await self._llm.start()
            self._llm_started = True

    async def stop(self) -> None:
        """Signal shutdown and close the HTTP client."""
        self._shutting_down.set()
        await self._router.stop()
        if self._llm_started:
            await self._llm.stop()
            self._llm_started = False

    # ------------------------------------------------------------------
    # Abstract interface — subclasses must implement
    # ------------------------------------------------------------------

    @abstractmethod
    async def handle_message(self, envelope: MessageEnvelope) -> None:
        """Process one incoming message.

        Subclasses implement all domain logic here (task dispatch, routing,
        delegation, think() loops, etc.).

        The base class handles LRU dedup, checkpoint save/restore, and error
        logging around this call.  Do NOT call ``super().handle_message()`` —
        it is intentionally abstract.
        """

    # ------------------------------------------------------------------
    # Main subscribe loop
    # ------------------------------------------------------------------

    async def run(self) -> None:
        """Start the subscribe loop.  Runs until ``_shutting_down`` is set.

        Designed to be the ``asyncio.Task`` created by the team-runner.
        """
        await self._router.subscribe(
            team_id=self.team_id,
            handler=self._dispatch,
            stop_event=self._shutting_down,
        )

    # ------------------------------------------------------------------
    # Internal dispatch — called for every WSMessageFrame from the router
    # ------------------------------------------------------------------

    async def _dispatch(
        self,
        frame: WSMessageFrame,
        *,
        model_resolution_binding: GovernanceModelBinding | None = None,
    ) -> None:
        """LRU check → delegate to handle_message → checkpoint lifecycle.

        This method is the ``handler`` passed to ``RouterClient.subscribe``.
        The router's WS loop calls it and automatically sends ACK on success
        or NACK on exception.

        Idempotency: if ``message_id`` is in the LRU set (already processed
        in this process lifetime) we skip processing and return immediately.
        The router will still ACK the entry (the subscribe loop does that
        after this function returns without raising).
        """
        envelope = frame.envelope
        msg_id_str = str(envelope.message_id)

        if msg_id_str in self._processed_lru:
            logger.debug(
                "Skipping duplicate message %s (LRU hit)",
                msg_id_str,
                extra=self._log_extra(),
            )
            return

        self._current_envelope = envelope
        binding_token = None
        try:
            effective_binding = model_resolution_binding
            if effective_binding is None:
                effective_binding = await self._resolve_dispatch_model_binding(envelope)
            elif envelope.model_resolution_snapshot_id not in (
                None,
                effective_binding.resolution_snapshot_id,
            ):
                raise ModelProvenanceError(
                    "governance-agent dispatch binding does not match its envelope snapshot"
                )
            binding_token = self._invocation_model_binding.set(effective_binding)
            bind_trace_id(
                str(envelope.correlation_id or envelope.message_id),
                span_id=str(envelope.message_id),
            )
            task_budget = (
                envelope.budget if envelope.budget is not None else self.config.budget_defaults
            )
            self._budget = BudgetTracker.from_task_budget(task_budget)
            await self.handle_message(envelope)
        except BudgetExhausted as exc:
            logger.warning(
                "Budget exhausted for message %s: %s",
                msg_id_str,
                exc,
                extra=self._log_extra(),
            )
            self._current_envelope = None
            raise
        except Exception as exc:
            logger.error(
                "Unhandled exception in handle_message for %s: %s",
                msg_id_str,
                exc,
                extra=self._log_extra(),
            )
            self._current_envelope = None
            raise
        else:
            self._processed_lru.add(msg_id_str)
            self._current_envelope = None
        finally:
            if binding_token is not None:
                self._invocation_model_binding.reset(binding_token)
            self._current_envelope = None
            clear_trace_context()

    async def _resolve_dispatch_model_binding(
        self,
        envelope: MessageEnvelope,
    ) -> GovernanceModelBinding | None:
        """Resolve a snapshot-bearing direct dispatch through governed storage.

        TeamRunner normally supplies this projection explicitly.  The fallback
        covers the older direct ``AgentBase.run``/checkpoint-resume entrypoint
        without allowing a snapshot-bearing message to silently fall back to a
        different model.  An unbound message remains compatible and is tracked
        as unresolved by the existing governance path.
        """
        snapshot_id = envelope.model_resolution_snapshot_id
        if snapshot_id is None:
            return None

        getter = getattr(self._storage, "get_model_resolution_snapshot", None)
        if not callable(getter):
            raise ModelProvenanceError(
                "governance-agent snapshot-bearing dispatch requires scoped model storage"
            )

        project_id: UUID | None = None
        raw_project_id = envelope.project_id
        if raw_project_id is not None and str(raw_project_id) != "operator-direct":
            try:
                project_id = UUID(str(raw_project_id))
            except (TypeError, ValueError) as exc:
                raise ModelProvenanceError(
                    "governance-agent snapshot scope must be a UUID or operator-direct"
                ) from exc

        snapshot = await getter(snapshot_id, project_id=project_id)
        if snapshot is None:
            raise ModelProvenanceError(
                "governance-agent model-resolution snapshot is missing or out of scope"
            )
        stored_project_id = snapshot.get("project_id")
        if stored_project_id is not None:
            try:
                stored_project_uuid = UUID(str(stored_project_id))
            except (TypeError, ValueError) as exc:
                raise ModelProvenanceError(
                    "governance-agent model-resolution snapshot has invalid project scope"
                ) from exc
            if project_id is None or stored_project_uuid != project_id:
                raise ModelProvenanceError(
                    "governance-agent model-resolution snapshot is out of scope"
                )

        try:
            return GovernanceModelBinding.from_snapshot(snapshot_id, snapshot)
        except (TypeError, ValueError) as exc:
            raise ModelProvenanceError(
                "governance-agent snapshot is not an authorized exact-model decision"
            ) from exc

    # ------------------------------------------------------------------
    # Checkpoint helpers — used by concrete subclasses during think() loops
    # ------------------------------------------------------------------

    async def save_checkpoint(self, data: dict[str, Any]) -> None:
        """Persist a checkpoint to Postgres.

        ``data`` should contain everything needed to resume the think() loop:
        messages list, iteration count, accumulated tool results, and a
        ``budget_snapshot`` from ``self._budget.snapshot()``.

        No-op if storage is not configured.
        """
        if self._storage is None or self._current_envelope is None:
            return
        project_id = self._current_envelope.project_id or "none"
        checkpoint_data = dict(data)
        snapshot_id = getattr(self._current_envelope, "model_resolution_snapshot_id", None)
        if snapshot_id is not None:
            checkpoint_data.setdefault("model_resolution_snapshot_id", str(snapshot_id))
        try:
            await self._storage.save_checkpoint(self.agent_id, project_id, checkpoint_data)
        except Exception as exc:
            logger.error("Failed to save checkpoint: %s", exc, extra=self._log_extra())

    async def load_checkpoint(self) -> dict[str, Any] | None:
        """Load a previously saved checkpoint from Postgres.

        Returns None if no checkpoint exists or storage is not configured.
        """
        if self._storage is None or self._current_envelope is None:
            return None
        project_id = self._current_envelope.project_id or "none"
        try:
            return await self._storage.load_checkpoint(self.agent_id, project_id)
        except Exception as exc:
            logger.error("Failed to load checkpoint: %s", exc, extra=self._log_extra())
            return None

    async def delete_checkpoint(self) -> None:
        """Delete the checkpoint after successful task completion.

        No-op if storage is not configured.
        """
        if self._storage is None or self._current_envelope is None:
            return
        project_id = self._current_envelope.project_id or "none"
        try:
            await self._storage.delete_checkpoint(self.agent_id, project_id)
        except Exception as exc:
            logger.error("Failed to delete checkpoint: %s", exc, extra=self._log_extra())

    def restore_from_checkpoint(self, checkpoint: dict[str, Any]) -> None:
        """Restore in-memory state from a loaded checkpoint dict.

        Sets ``self._checkpoint`` so that the think() loop can detect it and
        skip already-completed iterations.
        """
        self._checkpoint = checkpoint
        if self._budget is not None and "budget_snapshot" in checkpoint:
            self._budget = BudgetTracker.restore_snapshot(checkpoint["budget_snapshot"])

    # ------------------------------------------------------------------
    # Publish helpers
    # ------------------------------------------------------------------

    def _bind_outgoing_model_provenance(self, envelope: MessageEnvelope) -> MessageEnvelope:
        """Carry the current governed decision across an agent message boundary.

        TeamRunner supplies a model-resolution binding for one inbound
        governance invocation.  All messages emitted while handling that
        invocation are part of the same governed decision unless a caller has
        already supplied the exact same snapshot.  A different snapshot would
        be an un-authorized model decision, while a message for another
        project cannot safely reuse a project-scoped snapshot.

        System-scoped messages without project context remain unbound.  The
        control plane is still responsible for creating and validating the
        snapshot; AgentBase only carries the immutable reference.
        """
        binding = self._effective_model_resolution_binding()
        if binding is None:
            return envelope

        explicit_snapshot_id = envelope.model_resolution_snapshot_id
        if explicit_snapshot_id is not None:
            if explicit_snapshot_id != binding.resolution_snapshot_id:
                raise ModelProvenanceError(
                    "governance-agent outgoing message uses a different model-resolution binding"
                )
            return envelope

        current = self._current_envelope
        if envelope.project_id is None:
            return envelope
        if current is None or current.project_id is None:
            raise ModelProvenanceError(
                "governance-agent cannot attach a project-scoped model binding without project context"
            )
        if envelope.project_id != current.project_id:
            raise ModelProvenanceError(
                "governance-agent cannot reuse a model-resolution binding across projects"
            )
        return envelope.model_copy(
            update={"model_resolution_snapshot_id": binding.resolution_snapshot_id}
        )

    async def publish(self, envelope: MessageEnvelope) -> str:
        """Publish a message via the router with scoped provenance."""
        return await self._router.publish(self._bind_outgoing_model_provenance(envelope))

    async def broadcast(self, envelope: MessageEnvelope) -> dict[str, Any]:
        """Broadcast a message to all 11 team streams with scoped provenance."""
        return await self._router.broadcast(self._bind_outgoing_model_provenance(envelope))

    # ------------------------------------------------------------------
    # LLM + tool helpers
    # ------------------------------------------------------------------

    def _log_extra(self, **extra: Any) -> dict[str, Any]:
        """Build structured log fields required by the runtime plan."""
        env = self._current_envelope
        payload: dict[str, Any] = {
            "trace_id": str(env.correlation_id) if env else None,
            "span_id": str(env.message_id) if env else None,
            "agent_id": self.agent_id,
            "team_id": self.team_id,
        }
        if env and env.project_id is not None:
            payload["project_id"] = env.project_id
        payload.update(extra)
        return payload

    async def _ensure_llm_started(self) -> bool:
        """Ensure the LLM client is started. Returns True if started here."""
        if self._llm_started:
            return False
        await self._llm.start()
        self._llm_started = True
        return True

    @staticmethod
    def _parse_tool_arguments(raw: str) -> dict[str, Any]:
        """Parse JSON function arguments emitted by the LLM."""
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {"_raw": raw}
        if isinstance(parsed, dict):
            return parsed
        return {"_value": parsed}

    @staticmethod
    def _format_tool_result(
        result: Any,
        attachment_mgr: TempAttachmentManager | None = None,
    ) -> str | list[dict[str, Any]]:
        """Convert a tool result to OpenAI 'tool' message content.

        When *attachment_mgr* is provided the result is inspected for
        embedded files (base64 data-URLs, raw bytes).  Detected files
        are saved to a temp staging directory and an OpenAI multipart
        ``content`` array is returned instead of a plain string.
        """
        if attachment_mgr is not None:
            processed = attachment_mgr.process_tool_result(result)
            if isinstance(processed, list):
                return processed  # multipart content array
            return processed  # plain string (no files found)
        if isinstance(result, str):
            return result
        return json.dumps(result, default=str)

    async def execute_tool(self, tool_name: str, tool_kwargs: dict[str, Any]) -> Any:
        """Execute a tool call (overridden or injected by concrete agents)."""
        if self._tool_executor is None:
            return {
                "error": "tool_executor_not_configured",
                "tool_name": tool_name,
            }
        result = self._tool_executor(tool_name, tool_kwargs)
        if inspect.isawaitable(result):
            return await result
        return result

    # ------------------------------------------------------------------
    # think() loop
    # ------------------------------------------------------------------

    async def _record_llm_usage(
        self,
        *,
        model: str,
        status: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cost_usd: float = 0.0,
        error: Exception | None = None,
        iteration: int | None = None,
    ) -> None:
        """Persist one project-scoped LLM attempt without masking execution."""
        usage_writer = getattr(self._storage, "record_project_usage", None)
        envelope = self._current_envelope
        if usage_writer is None or envelope is None or not envelope.project_id:
            return
        try:
            project_id = UUID(str(envelope.project_id))
        except (TypeError, ValueError):
            logger.warning(
                "Skipping LLM usage with invalid project_id",
                extra=self._log_extra(iteration=iteration, project_id=envelope.project_id),
            )
            return

        details: dict[str, Any] = self._model_provenance_details()
        if error is not None:
            details.update(
                {
                    "error_type": type(error).__name__,
                    "error": str(error)[:1000],
                }
            )
        try:
            usage_result = usage_writer(
                project_id=project_id,
                event_type="llm",
                agent_id=self.agent_id,
                team_id=self.team_id,
                model=model,
                status=status,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_usd=cost_usd,
                trace_id=(
                    str(envelope.correlation_id) if envelope.correlation_id is not None else None
                ),
                span_id=str(envelope.message_id),
                details=details,
            )
            if inspect.isawaitable(usage_result):
                await usage_result
        except Exception:
            logger.exception(
                "Failed to persist project LLM usage",
                extra=self._log_extra(iteration=iteration),
            )

    def _model_provenance_details(self) -> dict[str, Any]:
        """Return safe provenance metadata for governance-agent usage records."""
        binding = self._effective_model_resolution_binding()
        if binding is None:
            return {
                "provenance_status": "unresolved",
                "runtime_plane": "governance_agent",
                "reason": "AgentBase direct gateway path has no model-resolution binding",
            }
        return {
            "provenance_status": "bound",
            "runtime_plane": "governance_agent",
            "resolution_snapshot_id": str(binding.resolution_snapshot_id),
            "profile_id": binding.profile_id,
            "profile_version": binding.profile_version,
            "provider_id": binding.provider_id,
            "exact_model_id": binding.exact_model_id,
        }

    def _effective_model_resolution_binding(self) -> GovernanceModelBinding | None:
        """Return the per-dispatch binding, or the static test/compat binding."""
        return self._invocation_model_binding.get() or self.config.model_resolution_binding

    @staticmethod
    def _model_aliases(binding: GovernanceModelBinding) -> set[str]:
        """Return gateway spellings accepted for one governed exact model."""
        exact = binding.exact_model_id
        aliases = {exact}
        provider_prefix = f"{binding.provider_id}/"
        if exact.startswith(provider_prefix):
            aliases.add(exact.removeprefix(provider_prefix))
        else:
            aliases.add(f"{provider_prefix}{exact}")
        return aliases

    def _governed_request_model(self, requested_model: str | None) -> str:
        """Select the immutable model bound to this governance invocation."""
        binding = self._effective_model_resolution_binding()
        if binding is None:
            if self.config.require_model_resolution_binding:
                raise ModelProvenanceError(
                    "governance-agent model call requires an AIAT model-resolution binding"
                )
            return requested_model or self.config.llm_model

        aliases = self._model_aliases(binding)
        if requested_model is not None and requested_model not in aliases:
            raise ModelProvenanceError(
                "governance-agent model override does not match its AIAT resolution binding"
            )
        return binding.exact_model_id

    def _validate_governed_response(self, response: Any) -> None:
        """Fail closed when a bound call returns an unapproved model identity."""
        binding = self._effective_model_resolution_binding()
        if binding is None:
            return
        observed_model = str(getattr(response, "model", "") or "").strip()
        if observed_model not in self._model_aliases(binding):
            raise ModelProvenanceError(
                "governance-agent response model does not match its AIAT resolution binding"
            )

    async def think(
        self,
        *,
        messages: list[dict[str, Any]],
        resume: bool = False,
        tools: list[ToolDefinition] | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        stream: bool | None = None,
        tool_choice: str | dict[str, Any] = "auto",
        require_tool_call: bool = False,
    ) -> list[dict[str, Any]]:
        """LLM think-loop with budget and checkpoint enforcement.

        Subclasses (WorkerAgent, ExecutiveAgent, etc.) call this with an initial
        ``messages`` list (system prompt + user task). The loop handles:

        - Checkpoint restore on ``resume=True``.
        - Per-iteration checkpoint saves.
        - Budget enforcement before each LLM call.
        - Tool-call execution with budget accounting.
        - Deadline/iteration-count termination.

        Returns the final ``messages`` list (LLM conversation history).
        """
        iteration = 0
        budget = self._budget or BudgetTracker()
        self._budget = budget
        tool_results: list[dict[str, Any]] = []

        # Attachment manager — stages files extracted from tool results
        # so the LLM receives multipart content arrays with image_url parts.
        # Cleaned up after the think loop (temp dir deleted).
        attachment_mgr = TempAttachmentManager()

        # Restore from checkpoint if resuming
        if resume:
            checkpoint = self._checkpoint or await self.load_checkpoint()
            if checkpoint:
                messages = checkpoint.get("messages", messages)
                iteration = checkpoint.get("iteration", 0)
                tool_results = checkpoint.get("tool_results", [])
                if "budget_snapshot" in checkpoint:
                    budget = BudgetTracker.restore_snapshot(checkpoint["budget_snapshot"])
                    self._budget = budget
                logger.info(
                    "Resuming from checkpoint at iteration %d",
                    iteration,
                    extra=self._log_extra(iteration=iteration),
                )

        max_iter = self.config.max_think_iterations
        checkpoint_interval = self.config.checkpoint_interval
        completed = False
        llm_started_here = await self._ensure_llm_started()
        try:
            while iteration < max_iter:
                try:
                    budget.check_before_llm_call()
                except BudgetExhausted:
                    logger.warning(
                        "Budget exhausted at iteration %d, stopping think()",
                        iteration,
                        extra=self._log_extra(iteration=iteration),
                    )
                    # Phase 12: budget exhaustion metric
                    with suppress(Exception):
                        MAS_BUDGET_EXHAUSTED_TOTAL.labels(
                            agent_id=self.agent_id,
                            budget_type="pre_llm_check",
                        ).inc()
                    break

                requested_model = self._governed_request_model(model)
                try:
                    # A snapshot binds this invocation to one exact model.
                    # Automatic fallback would create a new model decision
                    # without a new AIAT snapshot, so it is intentionally not
                    # used until governed fallback snapshots are supported.
                    if (
                        self.config.llm_use_fallback
                        and self._effective_model_resolution_binding() is None
                    ):
                        response = await self._llm.chat_completion_with_fallback(
                            messages,
                            task=self.config.llm_fallback_task,
                            model=requested_model,
                            tools=tools,
                            tool_choice=tool_choice,
                            max_tokens=max_tokens or self.config.llm_max_tokens,
                            temperature=(
                                self.config.llm_temperature
                                if temperature is None
                                else temperature
                            ),
                            stream=self.config.llm_stream if stream is None else stream,
                            needs_tools=bool(tools),
                            chain_length=self.config.llm_fallback_chain_length,
                        )
                    else:
                        response = await self._llm.chat_completion(
                            messages,
                            model=requested_model,
                            tools=tools,
                            tool_choice=tool_choice,
                            max_tokens=max_tokens or self.config.llm_max_tokens,
                            temperature=(
                                self.config.llm_temperature
                                if temperature is None
                                else temperature
                            ),
                            stream=self.config.llm_stream if stream is None else stream,
                        )
                    self._validate_governed_response(response)
                except Exception as exc:
                    await self._record_llm_usage(
                        model=requested_model,
                        status="error",
                        error=exc,
                        iteration=iteration,
                    )
                    raise

                # Phase 12: LLM call metric
                with suppress(Exception):
                    MAS_LLM_CALLS_TOTAL.labels(
                        model=requested_model,
                        agent_id=self.agent_id,
                    ).inc()

                # Prometheus is fleet-scoped. Persist the response's actual
                # project, model, tokens, and estimated cost for workspace
                # accounting before budget enforcement can end the loop.
                await self._record_llm_usage(
                    model=response.model or requested_model,
                    status="success",
                    prompt_tokens=response.usage.prompt_tokens,
                    completion_tokens=response.usage.completion_tokens,
                    cost_usd=response.usage.estimated_cost_usd,
                    iteration=iteration,
                )

                try:
                    budget.consume_llm_call(
                        tokens_in=response.usage.prompt_tokens,
                        tokens_out=response.usage.completion_tokens,
                        cost_usd=response.usage.estimated_cost_usd,
                    )
                except BudgetExhausted:
                    logger.warning(
                        "LLM budget exhausted after iteration %d, stopping think()",
                        iteration,
                        extra=self._log_extra(iteration=iteration),
                    )
                    # Phase 12: budget exhaustion metric
                    with suppress(Exception):
                        MAS_BUDGET_EXHAUSTED_TOTAL.labels(
                            agent_id=self.agent_id,
                            budget_type="llm_call",
                        ).inc()
                    break

                messages.append(response.message.model_dump(exclude_none=True))
                iteration += 1

                tool_budget_exhausted = False
                if response.has_tool_calls:
                    for tool_call in response.tool_calls:
                        try:
                            budget.check_before_tool_call()
                            budget.consume_tool_call()
                        except BudgetExhausted:
                            logger.warning(
                                "Tool budget exhausted at iteration %d",
                                iteration,
                                extra=self._log_extra(
                                    iteration=iteration,
                                    tool_name=tool_call.function.name,
                                ),
                            )
                            tool_budget_exhausted = True
                            break

                        args = self._parse_tool_arguments(tool_call.function.arguments)
                        result = await self.execute_tool(tool_call.function.name, args)
                        tool_results.append(
                            {
                                "tool_call_id": tool_call.id,
                                "tool_name": tool_call.function.name,
                                "args": args,
                                "result": result,
                            }
                        )
                        content = self._format_tool_result(
                            result,
                            attachment_mgr=attachment_mgr,
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": tool_call.function.name,
                                "content": content,
                            }
                        )

                if iteration % checkpoint_interval == 0 and self._current_envelope is not None:
                    # Strip base64 data-URLs before persisting to Postgres
                    ckpt_messages = attachment_mgr.strip_base64_for_checkpoint(messages)
                    await self.save_checkpoint(
                        {
                            "messages": ckpt_messages,
                            "iteration": iteration,
                            "tool_results": tool_results,
                            "budget_snapshot": budget.snapshot(),
                            "task_envelope_id": str(self._current_envelope.message_id),
                        }
                    )

                if tool_budget_exhausted:
                    break
                if response.has_tool_calls:
                    continue
                completed = True
                break

            if completed and (not require_tool_call or tool_results):
                await self.delete_checkpoint()
            elif self._current_envelope is not None:
                ckpt_messages = attachment_mgr.strip_base64_for_checkpoint(messages)
                await self.save_checkpoint(
                    {
                        "messages": ckpt_messages,
                        "iteration": iteration,
                        "tool_results": tool_results,
                        "budget_snapshot": budget.snapshot(),
                        "task_envelope_id": str(self._current_envelope.message_id),
                    }
                )
        finally:
            # Clean up temp attachment staging directory
            attachment_mgr.cleanup()
            if llm_started_here:
                await self._llm.stop()
                self._llm_started = False
        return messages
