"""
Declarative policy configuration for the MAS communication and tool-access engine.

All team IDs, role-tier mappings, allowed message types, and tool patterns live here.
Only this file needs to change when the team roster or tool manifest changes.

Plan reference: org-architecture §4.1 (role matrix) + §4.2 (POLICY_RULES).
"""

from __future__ import annotations

import re

from mas_core.protocols.enums import AgentRole, MessageType

# ---------------------------------------------------------------------------
# Team → role-tier registry
# ---------------------------------------------------------------------------

ORCHESTRATOR_TEAM: str = "exec_ceo"
EXECUTIVE_TEAM: str = "exec_coo"

C_SUITE_TEAMS: frozenset[str] = frozenset(
    {"office_cfo", "office_cio", "office_chrm", "office_cso", "office_cto"}
)
CTO_TEAM: str = "office_cto"
CSO_TEAM: str = "office_cso"

DEPT_TEAMS: frozenset[str] = frozenset(
    {"dept_production", "dept_system", "dept_qa", "dept_devops"}
)
DEVOPS_TEAM: str = "dept_devops"

#: Maps every known team_id to the AgentRole tier that *owns* that team stream.
TEAM_TIERS: dict[str, AgentRole] = {
    ORCHESTRATOR_TEAM: AgentRole.ORCHESTRATOR,
    EXECUTIVE_TEAM: AgentRole.EXECUTIVE,
    **{t: AgentRole.C_SUITE for t in C_SUITE_TEAMS},
    **{t: AgentRole.ADMIN for t in DEPT_TEAMS},
}

# Stable operator-facing labels for the canonical team registry. Keep these
# beside the tier map so API consumers and the dashboard do not have to infer
# names from team IDs or duplicate the organization chart.
TEAM_DISPLAY_NAMES: dict[str, str] = {
    ORCHESTRATOR_TEAM: "Chief Executive Officer",
    EXECUTIVE_TEAM: "Chief Operating Officer",
    "office_cfo": "Chief Financial Officer",
    "office_cio": "Chief Information Officer",
    "office_chrm": "Chief Human Resources Manager",
    "office_cso": "Chief Security Officer",
    "office_cto": "Chief Technology Officer",
    "dept_production": "Production",
    "dept_system": "System",
    "dept_qa": "Quality Assurance",
    "dept_devops": "DevOps",
}

# ---------------------------------------------------------------------------
# Delegation team_id / task_type canonicalization
# ---------------------------------------------------------------------------
# The conversational LLM frequently omits team_id or sends a colloquial stem
# ("production") instead of the canonical id ("dept_production"), which the
# orchestrator rejects. These helpers resolve only unambiguous stems derived
# from the canonical registry above; unknown values pass through unchanged
# (normalized) so the orchestrator still rejects them honestly.

CANONICAL_TEAM_IDS: frozenset[str] = frozenset(TEAM_TIERS)

_TEAM_TOKEN_NORMALIZE_RE = re.compile(r"[^a-z0-9]+")


def _normalize_team_token(value: str) -> str:
    return _TEAM_TOKEN_NORMALIZE_RE.sub("_", value.strip().lower()).strip("_")


def _derive_team_aliases() -> dict[str, str]:
    """Map unambiguous stems/display labels to their canonical team_id."""
    stem_owners: dict[str, set[str]] = {}
    for team_id in CANONICAL_TEAM_IDS:
        stem = team_id.split("_", 1)[1] if "_" in team_id else team_id
        stem_owners.setdefault(stem, set()).add(team_id)
    aliases = {
        stem: next(iter(owners))
        for stem, owners in stem_owners.items()
        if len(owners) == 1
    }
    # Operator-facing display labels ("Quality Assurance") are unambiguous
    # colloquial names for the same teams.
    for team_id, display_name in TEAM_DISPLAY_NAMES.items():
        aliases.setdefault(_normalize_team_token(display_name), team_id)
    if "dept_qa" in CANONICAL_TEAM_IDS:
        aliases.setdefault("quality", "dept_qa")
    return aliases


TEAM_ALIASES: dict[str, str] = _derive_team_aliases()

_TEAM_SUFFIXES = ("_department", "_team", "_dept")


def canonicalize_team_id(value: str) -> str:
    """Resolve a colloquial delegation team_id to its canonical form.

    Canonical ids pass through; "<stem> department|team|dept" and unique
    registry stems resolve via :data:`TEAM_ALIASES`; anything else is
    returned normalized so the orchestrator can reject it honestly.
    """
    normalized = _normalize_team_token(value)
    if not normalized or normalized in CANONICAL_TEAM_IDS:
        return normalized
    candidate = normalized
    for suffix in _TEAM_SUFFIXES:
        if candidate.endswith(suffix):
            candidate = candidate[: -len(suffix)]
            break
    if candidate in CANONICAL_TEAM_IDS:
        return candidate
    return TEAM_ALIASES.get(candidate, normalized)


#: Delegation step task_types evidenced by dispatch/worker contracts
#: (csuite deterministic branch, workflow templates, orchestrator dispatch).
DELEGATION_TASK_TYPES: frozenset[str] = frozenset(
    {
        "delegate.execute",
        "research.collect",
        "research.fetch",
        "qa.review",
        "implementation.execute",
        "test.execute",
        "improvement.review",
    }
)

_TASK_TYPE_NORMALIZE_RE = re.compile(r"[^a-z0-9.]+")


def canonicalize_delegation_task_type(value: str) -> str:
    """Pass known delegation task_types through; default free-form to
    ``delegate.execute`` (the deterministic chat branch's precedent)."""
    normalized = _TASK_TYPE_NORMALIZE_RE.sub(".", value.strip().lower()).strip("._")
    return normalized if normalized in DELEGATION_TASK_TYPES else "delegate.execute"

# ---------------------------------------------------------------------------
# Allowed message types per role  (sets for O(1) membership tests)
# ---------------------------------------------------------------------------

#: Executive (COO) may send these types cross-team.
EXECUTIVE_MSG_TYPES: frozenset[MessageType] = frozenset(
    {
        MessageType.TASK,
        MessageType.RESULT,
        MessageType.ADMIN_TASK,
        MessageType.ADMIN_REPLY,
        MessageType.REVIEW_REQUEST,
        MessageType.REVIEW_RESPONSE,
        MessageType.DOCUMENT_SUBMIT,
        MessageType.DOCUMENT_REVISION,
        MessageType.DIRECTIVE,
        MessageType.BROADCAST,
        MessageType.SHUTDOWN,
        MessageType.SHUTDOWN_ACK,
        MessageType.ESCALATION,
        MessageType.HEARTBEAT,
        MessageType.SYSTEM_EVENT,
    }
)

#: C-Suite message types (all within own-team or for permitted cross-team types).
C_SUITE_MSG_TYPES: frozenset[MessageType] = frozenset(
    {
        MessageType.TASK,
        MessageType.RESULT,
        MessageType.QUERY,
        MessageType.RESPONSE,
        MessageType.REVIEW_REQUEST,
        MessageType.REVIEW_RESPONSE,
        MessageType.SPRINT_PLAN,
        MessageType.SPRINT_REPORT,
        MessageType.ISSUE_ASSIGN,
        MessageType.ISSUE_COMPLETE,
        MessageType.ADMIN_TASK,
        MessageType.ADMIN_REPLY,
        MessageType.ESCALATION,
        MessageType.INFRA_READY,
        MessageType.DIRECTIVE,
        MessageType.SHUTDOWN_ACK,
    }
)

#: Types that C-Suite **may** use when addressing a team outside their own.
C_SUITE_CROSS_TEAM_TYPES: frozenset[MessageType] = frozenset(
    {
        MessageType.REVIEW_REQUEST,  # Fan-out review to peers
        MessageType.REVIEW_RESPONSE,  # Reply to a cross-team review request
        MessageType.ESCALATION,  # Skip-one-level exception
        MessageType.ADMIN_REPLY,  # Reply to admin directive
        MessageType.SPRINT_PLAN,  # CTO planning updates
        MessageType.DIRECTIVE,  # C-Suite directives
        MessageType.INFRA_READY,  # Technical readiness signal
    }
)

#: Admin (Dept PM) allowed message types.
ADMIN_MSG_TYPES: frozenset[MessageType] = frozenset(
    {
        MessageType.TASK,
        MessageType.RESULT,
        MessageType.QUERY,
        MessageType.RESPONSE,
        MessageType.ADMIN_TASK,
        MessageType.DOCUMENT_SUBMIT,
        MessageType.DOCUMENT_REVISION,
        MessageType.ISSUE_ASSIGN,
        MessageType.ISSUE_COMPLETE,
        MessageType.SPRINT_REPORT,
        MessageType.ESCALATION,
        MessageType.INFRA_READY,
        MessageType.ADMIN_REPLY,
        MessageType.SHUTDOWN_ACK,
    }
)

#: Worker allowed message types.
WORKER_MSG_TYPES: frozenset[MessageType] = frozenset(
    {
        MessageType.TASK,
        MessageType.RESULT,
        MessageType.QUERY,
        MessageType.RESPONSE,
        MessageType.ISSUE_COMPLETE,
        MessageType.ESCALATION,
        MessageType.ADMIN_REPLY,
        MessageType.SHUTDOWN_ACK,
    }
)

#: Sub-agent allowed message types (parent only).
SUB_AGENT_MSG_TYPES: frozenset[MessageType] = frozenset({MessageType.RESULT, MessageType.QUERY})

# ---------------------------------------------------------------------------
# Tool permissions — fnmatch glob patterns
# ---------------------------------------------------------------------------

#: Orchestrator has unrestricted tool access.
ORCHESTRATOR_TOOLS: tuple[str, ...] = ("*",)

EXECUTIVE_TOOLS: tuple[str, ...] = (
    "document.*",
    "review.*",
    "project.status",
    "project.repository",
    "project.transition",
    "project.list",
    "blob.*",
    "kpi.query_history",
    "department_task",
    "human.notify",
    "approval.*",
    "capability.register",
    "capability.deregister",
    "capability.search",
    "capability.list_workers",
)

# The COO owns operational execution after approval. Keep these mutations
# scoped to the executive team rather than granting them to every executive.
COO_EXTRA_TOOLS: tuple[str, ...] = (
    "sprint.*",
    "issue.*",
    "kpi.compute",
    "kpi.compute_project",
    "retrospective.generate",
)

C_SUITE_BASE_TOOLS: tuple[str, ...] = (
    "document.get_latest",
    "document.list",
    "document.ingest",
    "diagram.render",
    "blob.download",
    "blob.list",
    "web_search",
    "web_fetch",
    "repo.read",
    "repo.search",
    "security.scan",
    "code.review",
    "test.run",
    "review.submit",
    "review.submit_veto",
    # KPI snapshots/history are advisory inputs for every chief and their
    # delegated analysts.  CTO-only mutations remain in CTO_EXTRA_TOOLS.
    "kpi.compute",
    "kpi.compute_project",
    "kpi.query_history",
    "approval.override_cso",
    "capability.search",
    "capability.list_workers",
)

#: Extra tools available only to the CTO team (office_cto).
CTO_EXTRA_TOOLS: tuple[str, ...] = (
    "sprint.*",
    "issue.*",
    "kpi.update_agent_profile",
    "velocity.report",
    "estimation.adjust",
    "capability.search",
    "capability.list_workers",
)

ADMIN_BASE_TOOLS: tuple[str, ...] = (
    "project.repository",
    "document.create_draft",
    "document.submit",
    "document.revise",
    "document.get_latest",
    "document.list",
    "document.ingest",
    "diagram.render",
    "blob.*",
    "issue.update_status",
    "issue.list",
    "capability.search",
    "capability.list_workers",
    "file_read",
    "file_write",
    "file.patch",
    "repo.read",
    "repo.search",
    "command.run_safe",
    "security.scan",
    "test.run",
    "code.review",
    "shared_memory_read",
    "shared_memory_write",
)

#: Extra tools available only to the DevOps PM team.
DEVOPS_PM_EXTRA_TOOLS: tuple[str, ...] = (
    "infra.provision",
    "cicd.configure",
    "monitoring.setup",
    "secrets.manage",
    "infra.ready_signal",
    "iac.plan",
)

SUPPLEMENTAL_ADMIN_TOOLS: tuple[str, ...] = DEVOPS_PM_EXTRA_TOOLS

WORKER_TOOLS: tuple[str, ...] = (
    "document.get_latest",
    "document.list",
    "blob.upload",
    "blob.download",
    "blob.list",
    "blob.delete",
    "web_search",
    "web_fetch",
    "file_read",
    "file_write",
    "file.patch",
    "repo.read",
    "repo.search",
    "command.run_safe",
    "document.ingest",
    "diagram.render",
    "security.scan",
    "test.run",
    "code.review",
    "mcp.invoke",
    "shared_memory_read",
    "shared_memory_write",
    "browser_navigate",
    "browser_click",
    "browser_type",
    "browser_screenshot",
    "browser_evaluate",
    "browser_close",
    "capability.search",
    "capability.list_workers",
    "kpi.compute",
    "kpi.query_history",
)

#: Tools explicitly blocked for workers regardless of any allowlist.
WORKER_BLOCKED_TOOLS: tuple[str, ...] = (
    "project.*",
    "approval.*",
    "review.start_session",
    "review.aggregate",
    "sprint.create",
    "sprint.activate",
    "iac.plan",
    "infra.provision",
    "cicd.configure",
    "monitoring.setup",
    "secrets.manage",
    "infra.ready_signal",
)

SUB_AGENT_TOOLS: tuple[str, ...] = (
    "blob.download",
    "web_search",
)

# ---------------------------------------------------------------------------
# POLICY_RULES — mirrors plan §4.2; used for documentation / YAML export
# ---------------------------------------------------------------------------

POLICY_RULES: dict[str, dict] = {
    "orchestrator": {
        "allowed_targets": ["*"],
        "allowed_msg_types": ["*"],
        "human_interface": True,
        "allowed_tools": list(ORCHESTRATOR_TOOLS),
    },
    "executive": {
        "allowed_targets": ["role:orchestrator", "role:c_suite", "role:admin"],
        "allowed_msg_types": [t.value for t in EXECUTIVE_MSG_TYPES],
        "allowed_tools": list(EXECUTIVE_TOOLS),
    },
    "c_suite": {
        "allowed_targets": [
            "role:orchestrator",
            "role:executive",
            "role:c_suite",
            "team:own",
        ],
        "allowed_msg_types": [t.value for t in C_SUITE_MSG_TYPES],
        "cross_team_msg_types": [t.value for t in C_SUITE_CROSS_TEAM_TYPES],
        "allowed_tools": list(C_SUITE_BASE_TOOLS),
        "cto_extra_tools": list(CTO_EXTRA_TOOLS),
    },
    "admin": {
        "allowed_targets": ["role:executive", "role:c_suite:cto", "team:own"],
        "allowed_msg_types": [t.value for t in ADMIN_MSG_TYPES],
        "allowed_tools": list(ADMIN_BASE_TOOLS),
        "devops_pm_extra_tools": list(DEVOPS_PM_EXTRA_TOOLS),
        "supplemental_admin_tools": list(SUPPLEMENTAL_ADMIN_TOOLS),
    },
    "worker": {
        "allowed_targets": ["team:own"],
        "allowed_msg_types": [t.value for t in WORKER_MSG_TYPES],
        "allowed_tools": list(WORKER_TOOLS),
        "blocked_tools": list(WORKER_BLOCKED_TOOLS),
    },
    "sub_agent": {
        "allowed_targets": ["parent:only"],
        "allowed_msg_types": [t.value for t in SUB_AGENT_MSG_TYPES],
        "allowed_tools": list(SUB_AGENT_TOOLS),
    },
}
