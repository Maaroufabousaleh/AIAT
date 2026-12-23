# AIAT Implementation Index

**Scope:** personal/internal AIAT instance
**Implementation/content baseline:** starting source revision
`571a6a496e83df816b19c1326070671f76074e89` plus the current alpha integration
commits and preserved working-tree evidence; this is not a clean release
candidate
**Index date:** 2026-10-10
**Release status:** `NO-RELEASE / RELEASE_CERTIFICATION_PENDING`

## Purpose

This is the maintained navigation index for AIAT development. It answers four
questions for every major capability:

1. What is implemented in the repository now?
2. What evidence proves that implementation?
3. What remains incomplete, unproven, or operator-dependent?
4. Which document, plan, code area, or test should be opened next?

The [AIAT Roadmap](../../ROADMAP.md) remains the delivery-order document. The
[AIAT Target Programme](../../AIAT_TARGET_PROGRAMME.md) remains the normative
architecture and capability-status document. This index is the compact entry
point between them and the detailed feature specifications, plans, tests, and
evidence. It is not a claim that every target is complete or that every
individual function is enumerated.

## Current development-host status

The WSL2 development host is independently reproducible through
[`mas/scripts/bootstrap-dev-host.sh`](../../mas/scripts/bootstrap-dev-host.sh).
The retained secret-safe development-host artifact is dated 2026-09-20:
[`dev_host_readiness.json`](../../mas/docs/provenance/dev_host_readiness.json).

| Status | Result |
| --- | --- |
| Development | **`DEV_READY` on the current WSL2 host.** The dedicated `aiat-wsl` daemon is separate from Docker Desktop's `default` context; authenticated APIs and the 2026-10-10 live network matrix pass. The retained matrix reports 4/4 control-plane connections, 2/2 runsc gateway probes, 4/4 runsc protected-service denials, 11/11 TeamRunners, 44/44 TeamRunner gateway probes, 66/66 protected/external denials, and 11/11 storage-health probes. This WSL result is not native-Linux certification. |
| Release | **`RELEASE_CERTIFICATION_PENDING`** — WSL2 is not native-Linux release evidence. |
| Sandbox policy | `trusted → runc`, explicit WASM artifacts → optional Wasmtime, `sandboxed → runsc`, `vm_isolated → Kata`; old profile names remain read-compatible aliases and required classes fail closed. |
| Kata | **`AVAILABLE` for local development** — pinned Kata runtime-rs 4.2.0/QEMU is registered; the 2026-10-02 Kata guest-kernel smoke passes with a kernel distinct from the WSL host. Native-Linux release certification remains pending. |

This status is deliberately separate from the release ledger's global
`NO-RELEASE` decision. Development is not blocked merely because native-host,
provider, operator, or deployment certification remains open.

## Feature-complete alpha scoreboard (2026-10-10)

This is a development view of the personal/internal application. E2E partial
means the operator surface is covered by local fixtures, but the complete
project journey has not been exercised with an authorized provider-backed
worker run. Production certification stays in the separate
[post-feature backlog](AIAT_POST_FEATURE_CERTIFICATION_BACKLOG.md).

| Subsystem | Implemented | Integrated | Local tested | UI usable | E2E working | Certification deferred |
| --- | --- | --- | --- | --- | --- | --- |
| Control plane and organization | YES | YES | YES, company editor conflict/review, create/apply, and late-response suites 3/3; worker-choice retry group 4/4 | YES | PARTIAL, company editing is covered; full CEO-to-worker completion remains unproven | YES |
| Projects and workflows | YES | YES | YES, focused approval API/storage 278 passed/1 skipped; project-detail Playwright 7/7; issue/run/history Playwright 9/9; project activity initial suite 2/2 and active-run refresh E2E 3/3; project evidence-gated completion API 98/98; document BFF 5/5; evidence-artifact navigation 4/4; flow-list recovery 5/5; failed retry/archive action recovery 1/1; artifact-content API tests 19/19 including OpenAPI binary response regression; artifact-download BFF 4/4; project-workspace download/recovery Playwright 1/1; focused typecheck pass | YES, issue dispatch/retry continuity, bounded run history, documents, artifact detail links, validated worker-artifact download, and exact flow approval decisions | PARTIAL, project/flow paths are locally fixture-tested; full CEO-to-worker completion remains unproven | YES |
| Workers and runtimes | YES | YES | YES, cancellation/runtime suites; Worker Run operations Playwright 8/8; tool-effect detail E2E 3/3 and BFF 5/5; focused BFF 11/11; worker-management Playwright 5/5; artifact display 8/8; stale-data action gating 3/3; steward compatibility-matrix regression 6/6; artifact-content API tests 19/19 | YES, Governance run detail/actions and safe durable tool-effect timeline, stale actions disabled pending refresh, visible artifact names, validated Project Detail artifact downloads, and bounded Hiring Board configuration edits | PARTIAL, no real OpenCode project execution is claimed; provider-backed run remains unauthorized and inactive worker governance remains enforced | YES |
| Governed tools | YES | YES | YES, tool refresh and expansion-state persistence 5/5; `web_fetch` HTML extraction, relative redirect, truncation, and private-redirect fixtures 3/3 with in-memory HTTP transport | YES, operator group expansion choices survive catalogue refresh | PARTIAL | YES |
| Models and cost | YES | YES | YES, resolver and exact-version activation coverage; model preview freshness 6/6 | YES, input-aware preview plus exact-version approval/audit receipt | PARTIAL, no provider call in this run; mocked preview and activation checks remain separate from provider-backed execution | YES |
| CEO and governance | YES | YES | YES, current-source governance Playwright 8/8; CEO chat recovery 10/10; CEO receipt/inbox/refresh-safety E2E 5/5; approval inbox refresh/paging race 5/5; executive action catalogue/API 25/25 and targeted dashboard E2E 9/9; prepared-project API 112/112 and CEO-chat E2E 1/1 | YES for a catalogue-backed guided selector covering four existing approval-required operational actions and an explicit prepare-only project choice; raw action/payload JSON remains under Advanced and a separate human approval is required | PARTIAL, prepared project creation is connected and idempotent; the complete provider-backed CEO-to-worker journey remains unproven | YES |
| Identity and default mail | YES | YES | YES, external-account rotation/closure approval-result messaging 2/2 | YES, approval-pending result links to identity approvals | PARTIAL for external identity actions | YES |
| PM and source control | YES | YES | YES, mocked adapters and project-scoped discovery; project-list retry 1/1; recent inbound-canary listing/selection 2/2 | YES, provider bindings expose details/blockers/retry and bounded recent canary summaries link to existing plan detail | PARTIAL, mocked PM discovery E2E passes; live provider actions remain | YES |
| Dashboard | YES | YES | YES, separate mocked suites cover CEO chat recovery 10/10, governance 8/8, PM canary listing 2/2, external-account actions 2/2, project retry/archive recovery 1/1, project active-run refresh 3/3, WorkerRun tool-effect timeline 3/3, tool-effect BFF 5/5, stale WorkerRun action gating 3/3, and tools expansion-state persistence 5/5; executive action form E2E 9/9; artifact-download BFF 4/4; project-workspace artifact download/recovery 1/1; focused typecheck and changed-file lint pass. No provider request was made | YES for guided company editing and executive actions, CEO approval receipts, project retry, live WorkerRun status refresh, safe tool-effect inspection, stale-run handling, PM canary inspection, artifact inspection/download when metadata is valid, worker configuration, project documents, and flow approvals | PARTIAL, selected mocked scenarios pass separately; provider-backed execution and full CEO-to-worker journey remain open | YES |

This scoreboard does not replace per-feature acceptance criteria. Existing
full-suite snapshots below are historical; this wave's focused tests are
reported separately from a full current-candidate regression run.

## Functional Alpha product-gap backlog

These are user-facing implementation/integration gaps on the path to a
Functional Alpha. They are separate from the
[post-feature production certification backlog](AIAT_POST_FEATURE_CERTIFICATION_BACKLOG.md);
provider, native-host, and production-only evidence does not close these items.

| Priority | Product gap | Current implementation and evidence | Acceptance to close |
| --- | --- | --- | --- |
| P1 | Complete the project-scoped OpenCode path from assignment through governed tool use to a real artifact and project evidence. | Local development/test API startup now wires an opt-in `LocalHostQueueRuntime` through the existing scheduler, durable reservation/claim, `HostQueueConsumer`, `HostExecutor`, and `WorkerRunController`; host queue API and restart fencing are covered. The isolated Level A stack starts with external dispatch disabled and creates/deletes a project through the API, but normal admission blocks at `coding_worker` because its security and immutable governance records are pending. No WorkerRun, OpenCode task process, tool effect, artifact, or completion was produced in that run. The canonical project-to-OpenCode-to-tool-to-artifact journey remains unproven. | Complete evidence-backed security review and the normal steward/certification/approval path for the exact OpenCode pin, then rerun the isolated Level A project through the real host consumer, OpenCode process, sandbox, Tool Service, and artifact registrar. Verify the test result, terminal WorkerRun, tool-effect records, project evidence, and completion in Project Detail. The local model fixture remains limited to the provider boundary; no external provider call is implied. |
| P1 | Complete the Research Brief worker-binding journey from template configuration through task execution and report evidence. | The editor exposes per-task governed worker and approved Model Profile selection and blocks readiness/activation while required bindings are missing (`flow-builder-states.spec.ts`, Research Brief case). Governed flow-worker binding/settlement exists, but a Research Brief has not been verified as a complete operator journey that dispatches its bound tasks and exposes the resulting report/evidence. | From the dashboard, apply Research Brief, bind each task to an eligible governed worker and required approved profile, save/activate, run through the canonical flow and WorkerRun APIs, resolve its review gate, and verify the produced report and evidence in Project Detail. A Level A local model boundary may be used; do not label it provider-backed. |

Recent CEO prepare-only integration evidence: the live local dashboard/API
Playwright handoff passed **1/1**. It verified the running API contract before
submission, a saved project brief and `INIT` state, **zero WorkerRuns**, and
the canonical Project Detail evidence link. Cleanup re-read the exact
disposable project's state and run count, deleted only that still-`INIT`
project through the authenticated `DELETE /api/projects/{project_id}` path,
then verified the exact project returned `404`; no work was started. See
[`ceo-prepare-project-handoff.integration.spec.ts`](../../mas/apps/mas-dashboard/e2e/ceo-prepare-project-handoff.integration.spec.ts).

## Status vocabulary

| Status | Meaning |
| --- | --- |
| **Implemented** | Present in code and supported by repository tests or durable schema evidence. |
| **Implemented; certification pending** | Implemented, but live, host, provider, security, recovery, or human evidence remains. |
| **Implemented foundation** | The core boundary exists, while the complete target or production proof remains. |
| **Partial** | A meaningful subset exists, but part of the target contract is not implemented or proven. |
| **Target** | Approved work that remains to be implemented. |
| **Optional / experimental** | Available only when deliberately configured or benchmarked; not part of the minimal default path. |

“Built” and “certified” are intentionally separate. A green static or local
fixture does not prove production-provider, native-host, disaster-recovery, or
operator-action completion.

## Completion contract

Every capability is tracked across four separate questions. A capability may
be implemented and locally tested while still being unavailable for an
operator-selected production run.

| Dimension | Meaning | Evidence that belongs here |
| --- | --- | --- |
| **Implemented** | The intended code, schema, API, manifest, or UI boundary exists | Source paths, migrations, manifests, and focused unit/contract tests |
| **Locally tested** | Deterministic repository tests exercise the supported behavior | Pytest/script/dashboard results, fixture certificates, static checkers |
| **Release-certified** | The required host/provider/sandbox/recovery/security evidence exists for the active profile | Current release ledger and retained provenance artifact |
| **Operator-complete** | A human has supplied the external state or approval that code cannot create | Native host, credentials, provider, outage, migration, or promotion evidence |

The capability table below reports the first two dimensions together and calls
out the latter two as remaining gates. When work advances, update the closest
feature document and its evidence record in the same change; then refresh this
index so the implementation and remaining-work views cannot drift apart.

## Current local integration refresh (2026-10-10)

The runsc networking fix is recorded in the live matrix at source revision
`8146ea10e136047c0069c68f3af014cf6fb653b0` (generated 2026-10-10); the artifact
is retained at
[`network_boundary_live_current.json`](../../mas/docs/provenance/network_boundary_live_current.json).
It reports PASS with 4/4 orchestrator connections, 2/2 runsc-approved gateways,
4/4 runsc protected-service denials, 11/11 TeamRunner containers, 44/44
TeamRunner gateway probes, 66/66 protected/external denials, 11/11 storage
health probes, and no checker errors. The current branch subsequently adds
executive action forms and artifact-byte API paths; this network report is not
an exact-HEAD release certificate.

The authenticated local API smoke returned HTTP 200 for `/health`, `/projects`,
and `/capabilities/workers` (39 manifests); the source and live database
migration head is `0048_worker_run_retry_lineage`. The new executive action
catalogue/forms have focused API coverage 25/25 and targeted dashboard E2E
coverage 9/9. The artifact registration/download API has 19 focused tests,
including the OpenAPI binary response regression; its authenticated dashboard
BFF passes 4/4 and Project Detail download/recovery E2E passes 1/1 with a
focused typecheck pass. Downloads appear only when project/run/blob/hash/size
metadata validates. These tests use mocked or local boundaries and did not
execute an OpenCode project task or dispatch an external model request. The
complete CEO-to-worker journey therefore remains partial. The release decision remains
`NO-RELEASE / RELEASE_CERTIFICATION_PENDING`.

## Historical local validation snapshot (2026-10-02)

This snapshot was refreshed on 2026-10-02 against code revision
`c84cddf09e8997ed9b54762887f59548b2c99e7a` and current local evidence. The
worktree still contains preserved operator files and later evidence/documentation
updates, so this is not a frozen or clean release candidate. It does not replace
the release ledger or close native-host, provider, sandbox, disaster-recovery,
or human/operator gates.

| Check | Result | Scope and limitation |
| --- | --- | --- |
| Source revision at refresh | **Code revision `c84cddf09e8997ed9b54762887f59548b2c99e7a`; working tree dirty** | The code/test candidate is committed; the unrelated `OpenTerminal-integration.md`, superseded r2/r3 snapshots, and a failed unscoped evidence attempt remain preserved and unstaged. This is not a frozen or clean release candidate. |
| Documentation authority/index check | **PASS (2026-10-02)** | The checker reports 13 feature documents, 3 plans, 23 maintained/link-checked documents, and no link or policy errors. |
| Migration source-head check | **PASS (2026-10-02)** | Source and live development database have the single head `0045_worker_tool_effects`. |
| Release-environment identity probe | **DEV TOOLS AVAILABLE / NATIVE RELEASE BLOCKED** | Docker Engine, Compose v2, and `runsc` are available in WSL2. Native preflight blocks on WSL identity, the dirty tree, and ten unset immutable production image refs. |
| Native-host, gVisor/Kata, compatibility, and live-network probes | **WSL SANDBOX SMOKES PASS / CONTROL-PLANE CONNECTIVITY PASS / RUNNER MATRIX INCOMPLETE / NATIVE RELEASE PENDING** | Digest-pinned gVisor and Kata guest smokes pass with a distinct guest kernel. The refreshed live checker independently confirms the orchestrator can reach Redis, Postgres, PgBouncer, and tool-service (4/4); all 11 team-runner containers remain stopped, so no per-runner allow/deny/storage probes ran. The initial degraded snapshot recorded 55/55 protected and 11/11 external denials but 0/44 approved gateways and 0/11 storage-health probes. Direct Firecracker remains superseded compatibility evidence. |
| Standard dependency/test runner | **PASS (2026-10-03 UTC)** | The maintained `mas/pyproject.toml` suite completed with 3,216 passed, 17 skipped, and 0 failed; two existing `AsyncMock` warnings remain non-failing. Payload-safe summary: [`python_suite_local_current.json`](../../mas/docs/provenance/python_suite_local_current.json). |
| Broad repository Python suite | **PASS (2026-10-03 UTC)** | `PYTEST_ADDOPTS='-p no:cacheprovider' /tmp/aiat-worktree-validation-venv/bin/pytest --basetemp=/tmp/aiat-full-python-c84cddf0` from `mas/` completed the maintained test paths in 305.42 seconds. The tested code was at `c84cddf09e8997ed9b54762887f59548b2c99e7a`; preserved untracked files and generated temporary evidence kept the worktree dirty. |
| Focused scanner/reconciliation/release-ledger tests | **PASS (2026-10-02)** | The final focused scanner/reconciliation/release-ledger group passed 18 tests; sandbox smoke-entrypoint coverage separately passed 9 tests. |
| Script test suite | **PASS for focused changed scripts (2026-10-02)** | OpenCode candidate, security-review, worker-reconciliation, release-ledger, and sandbox smoke regressions passed; optional provider-dispatch tests were not run. |
| Current focused architecture/documentation suites | **PASS (2026-10-02)** | API contract generation and the release-ledger static/live checks pass their defined contracts; native/provider/outage gates remain separate. |
| Bounded Python compilation | **PASS** | Checked-in `mas_core`, orchestrator, message-router, team-runner, tool-service, and `mas/scripts` Python roots; generated dashboard dependency trees excluded. |
| Static release ledger | **PASS: 61 active + 3 not-in-scope = 64 checks (2026-10-03 UTC)** | Zero failures/blocked checks and two pending evidence items; [`release_ledger_static_current.json`](../../mas/docs/provenance/release_ledger_static_current.json) records code revision `c84cddf0` and derives **NO-RELEASE**. |
| Clean-clone static release certificate | **PASS (historical candidate)** | The retained certificate covers the exact pre-repartition candidate `76272905db777829ccf21b61748eb467cafaf645`, with zero changed paths and 64/64 static checks. It is not a certificate for the current working tree; regenerate and deliberately freeze a new exact candidate before using it as release evidence. The scalar certificate is [`release_ledger_clean_candidate_static.json`](../../mas/docs/provenance/release_ledger_clean_candidate_static.json). |
| Database migration-head guard | **PASS on source and local Compose (2026-10-12)** | The source graph and live Compose database both have the single head `0048_worker_run_retry_lineage`; the live `alembic_version` row and source revision graph agree. Migration `0048` persists retry lineage and bounded dispatch context. |
| Authenticated local-Compose live release sweep | **80 pass; 1 fail; 3 blocked; 5 not-in-scope** | Refreshed against code revision `c84cddf0`; four pending evidence items remain. Authenticated `/health`, `/projects`, and `/capabilities/workers` return HTTP 200. The control-plane TCP probe passes 4/4; the runner matrix fails because all 11 team-runner containers are stopped. Native host and image provenance remain blocked. [`release_ledger_live_current.json`](../../mas/docs/provenance/release_ledger_live_current.json) derives **NO-RELEASE**. |
| Source/deployment migration boundary | **SOURCE/LOCAL COMPOSE 0048** | `0048_worker_run_retry_lineage` persists parent-run identity and retry context. The source graph and live local Compose database both report this as their sole migration head. No database state was modified during verification. |
| Runtime-adapter inventory/consolidation | **PASS** | Machine-checked reference inventory; LangGraph/CrewAI now share the canonical `runtime_adapters.py` implementation through compatibility shims, while the legacy factory, Letta dotted configuration, and MAF certification references still prevent full-family deletion. |
| OpenCode/OpenHands benchmark plan | **PASS: ready, not run** | The fixed 40-task corpus and 160-run plan validate with no network, provider, credential, or payload activity; the checker deliberately emits `NOT_RUN` with no winner. Live candidate certification and benchmark execution remain operator/runtime gates. | [`check_coding_runtime_benchmark.py`](../../mas/scripts/check_coding_runtime_benchmark.py) · [`corpus.json`](../../mas/scripts/fixtures/coding-runtime-benchmark/corpus.json) · [benchmark specification](../../mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md#opencode-versus-openhands) |
| Pydantic AI vs AgentBase benchmark plan | **PASS: ready, not run** | The fixed 48-case corpus and 288-run plan validate with no Pydantic AI dependency, activation, provider, credential, or payload activity; the checker deliberately emits `NOT_RUN` with no adoption decision. Provider execution and qualitative/code-deletion gates remain open. | [`check_pydantic_agentbase_benchmark.py`](../../mas/scripts/check_pydantic_agentbase_benchmark.py) · [`corpus.json`](../../mas/scripts/fixtures/pydantic-agentbase-benchmark/corpus.json) · [benchmark specification](../../mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md#pydantic-ai-versus-agentbase) |
| Playwright/browser-agent benchmark plan | **PASS: ready, not run** | The fixed 30-workflow/180-run plan validates deterministic-first Playwright, conditional fallback, disposable/no-credential execution, no duplicate consequential effects, and no Stagehand activation. The checker emits `NOT_RUN` with no browser-runtime decision. | [`check_browser_runtime_benchmark.py`](../../mas/scripts/check_browser_runtime_benchmark.py) · [`corpus.json`](../../mas/scripts/fixtures/browser-runtime-benchmark/corpus.json) · [benchmark specification](../../mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md#deterministic-playwright-versus-agent-assisted-browser) |
| Optional memory/workflow service contract | **PASS: 3 candidates** | `check_optional_memory_services.py --json` and the focused 9-test suite validate exact Letta/Qdrant/Temporal adapter contracts, AIAT authority/data boundaries, disabled-by-default policy, measurable-value fields, outage/recovery declarations, and removal definitions without network or mutation. Live value/outage/restore/removal testing remains deliberately unstarted. |
| Worker-placement policy contract | **PASS: 3 cases** | `check_worker_placement.py --json` validates eligible-host selection, capacity ordering, duplicate-host fail-closed behavior, and worker-plane isolation without dispatch or mutation. Durable host registration, live multi-host scheduling, lease settlement, and host-loss/split-brain evidence remain separate. |
| Durable specialist-runtime binding and mediated-tool effects | **PASS** | Migrations `0044_worker_run_runtime_bindings` and `0045_worker_tool_effects`, controller/storage lookup, per-attempt binding/effect persistence, bounded runtime observation, completed-response replay, and fail-closed ambiguous-effect regression coverage; external-runtime/live recovery and provider-specific effect reconciliation remain separate gates. |
| Concrete runtime reconciliation | **PASS: bounded local coverage** | OpenCode consumes a durable session reference after adapter restart; the inactive OpenHands candidate consumes a durable conversation reference and reports conservative REST observations; controller persistence records subordinate status/timestamp without changing canonical worker-run state. Live termination/result recovery remains separate. |
| Reservation/binding settlement hardening | **PASS** | Normal commit/release now updates the reservation and run-host binding on one database connection; failed new assignments release their newly-created reservation. Host-loss reassignment and live fault evidence remain open. |
| Worker lifecycle fixture | **PASS** | Checkpoint, pause/resume, cancellation, cold-crash normalization, lease recovery, and artifact/usage ordering; not a database, canary, sandbox, or live-run certificate. |
| OpenCode candidate triage tooling | **PASS** | Focused parser/classification/image-identity regression suite; candidate remains inactive pending scanner/runtime review. |
| Dashboard lint/typecheck/build/auth | **PASS (2026-10-02)** | `npm run lint`, `npm run typecheck`, `npm run build`, and `npm run test:auth` pass. |
| Local dashboard Playwright | **Baseline: 105 passed, 2 skipped, 0 failed (107 total); selected 2026-10-07 source-built runs passed** | The bounded baseline suite includes a disposable project workspace create/detail/resources/cost/evidence/retry path with exact-name cleanup and a light/dark token sweep over 20 operator routes. Separate selected runs cover model-profile/WorkerRun/PM setup (8/8), unified approvals (7/7), PM project discovery (3/3), and project issue management (1/1). These counts describe separate source-built runs, not one combined golden path and not live provider execution. CEO chat, hiring, and flow mutation remain excluded where they can enqueue or mutate work without provider authorization. The live DLQ test skipped without an ID. Payload-free baseline summary: [`dashboard_playwright_local_summary.json`](../../mas/docs/provenance/dashboard_playwright_local_summary.json). |
| Generated API contract | **PASS (2026-10-07)** | Current `check_api_contract.py --json` agrees on 241 OpenAPI paths, 142 schemas/models, and 274 operations; the generated Python and TypeScript contracts match their checked-in hashes. |
| Dashboard protocol fixture check | **PASS** | Four `aiat.v1` protocol fixtures plus TypeScript typecheck. |
| Typed team metadata/API contract | **PASS** | `GET /teams` now returns the canonical team ID, display name, and policy role; OpenAPI, generated Python/TypeScript contracts, API-contract checks, and hierarchy tests pass. |
| Project document ownership normalization | **PASS** | Document revision/status/read/preview/download and document-backed context routes accept database-string UUIDs while preserving fail-closed foreign/malformed ownership behavior; focused document/API tests pass. |
| Context chunk project ownership | **PASS** | `POST /projects/{project_id}/context/chunks` checks project existence before metadata/chunk insertion; the retrieval API suite passes the unknown-project regression. |
| Project state-history ownership | **PASS** | `GET /projects/{project_id}/state-history` verifies project existence before reading history; existing-project audit reads and unknown-project 404 coverage pass across project, flow, operator, and security suites. |
| Restricted Redis ACL/Lua smoke | **PASS** | Local Redis service recreated from the current Compose ACL migration; authenticated router scripting, atomic stream append, and denied `CONFIG` access were verified, with the probe entry removed afterward. This is not a production outage or multi-host proof. |
| Review-regression suite | **PASS for focused and broad repository-local coverage** | The current configured Python suite collected 3,308 tests and exited 0 after the model-approval and WorkerRun changes; inherited double-quiet pytest settings suppressed the exact pass/skip summary. Focused coverage passes for cancellation/recovery races, model approval/audit, API contracts, scanner checks, migration compatibility, sandbox probing, governance model provenance, project ownership, and state-history ownership. Two existing non-failing `AsyncMock` warnings remain. Live outage, host, provider, schema-migration, and operator gates remain separate. |

Current environment boundary: the retained WSL2 host-bootstrap result reports
`DEV_READY`; on 2026-10-07, the source and live Compose database were both
verified at `0047_flow_approval_execution_binding` after applying the pending
approval and flow-binding migrations. The API was restarted with no durable
CEO commands, projects, or worker runs eligible for recovery, and authenticated
`/health`, `/projects`, and `/capabilities/workers` returned 200 (0 projects,
39 workers). The prior live-ledger snapshot remains dated 2026-10-02; this
update is migration and API evidence, not a refreshed live release ledger. On 2026-10-02, the
dedicated `aiat-wsl` Compose stack was healthy and
authenticated `/health`, `/projects`, and `/capabilities/workers` return HTTP
200 (0 projects, 39 workers). The refreshed network checker confirms that the
orchestrator reaches Redis, Postgres, PgBouncer, and tool-service (4/4) on
`mas_internal`. The original internal TCP timeouts occurred on the correct
`aiat-wsl` daemon: `mas_internal` had valid endpoints, DNS, routes, and ARP, but
east-west forwarding was broken. Recreating only the AIAT Compose bridge
through `mas.sh down` (without `-v`) and normal startup restored connectivity;
all nine persistent volumes remained. Docker Desktop's separate `default`
daemon caused host-port collisions when using the wrong published-port profile,
not the original bridge outage. The exact privileged firewall/forwarding rule
was not inspectable. The current checker still exits failed because all 11
team-runner containers are missing; no per-runner gateway, denial, or
storage-health probes ran. The initial degraded snapshot had 55/55 protected
and 11/11 external denials but 0/44 allowed gateways and 0/11 storage-health
probes. The retained 2026-10-01 11-runner certificate remains separate. The native release result remains
`RELEASE_CERTIFICATION_PENDING`; WSL observations do not substitute for native
host, provider, independent-host, deployment, or operator-selected evidence.

The current working tree is intentionally dirty with pre-existing/user changes;
the validation rows above describe the checked files and do not imply a clean
release candidate or a commit.

## Current capability index

The table is the first stop for future development. Each row links to the
authoritative feature specification, then identifies the principal code and
evidence surfaces. Detailed acceptance criteria and remaining gaps live in the
linked feature document rather than being copied here.

| Capability | Current state | Implemented surface / current evidence | Remaining work or gate | Open next |
| --- | --- | --- | --- | --- |
| Control plane, company, authority, policy, approvals, and budgets | **Implemented** | Orchestrator API, versioned company manifests, org graph, role-scoped actions, policy and budget persistence, typed `/teams` registry, guided company editing/manifest UI (1/1 each), and company-scoped usage/per-budget balances (Playwright 2/2; authenticated BFF 3/3 with mocked APIs) | Modularisation, complete CEO-to-worker journey, and broader live/release evidence remain | [Control Plane and Company](FEATURE_CONTROL_PLANE_AND_COMPANY.md) · [Dashboard and Operator UX](FEATURE_DASHBOARD_AND_OPERATOR_UX.md) · [Programme A](plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#workstream-1--modular-control-plane-and-contracts) |
| Governance/company-agent runtime | **Implemented foundation; provider evidence pending** | `mas/apps/team-runner/`, `AgentBase`, executive/C-suite/admin agents, router communication, governance prompts, optional envelope snapshot carrier, scoped TeamRunner snapshot lookup, context-local `GovernanceModelBinding`, exact bound calls including the direct C-suite human-directive path, scoped outbound snapshot propagation and conflict rejection, orchestrator producer-boundary snapshots for fresh `TASK`/`ADMIN_TASK`/`DIRECTIVE`/`QUERY` messages, checkpoint/direct-dispatch snapshot restoration, snapshot-bearing opt-in legacy CEO-fallback binding, and TeamRunner fail-closed rejection of model-bearing messages without snapshots when control-plane storage is active | Provider-backed evidence remains; direct AgentBase compatibility fixtures may still exercise explicitly unbound calls, but deployed TeamRunner no longer falls back to its configured/automatic model for a model-bearing message missing an AIAT snapshot | [Workers, Stewards, Tools, and Models](FEATURE_WORKERS_STEWARDS_AND_MODELS.md#purpose) · [Target Programme §5](../../AIAT_TARGET_PROGRAMME.md#5-company-operating-model) |
| Message routing, Redis Streams, retries, DLQ, and recovery | **Implemented; live hardening evidence pending** | Authenticated publish/subscribe, consumer groups, ACK/NACK, reclaim, retry, TTL, DLQ, replay, trace propagation, Redis-atomic publication/requeue, and restricted-router Lua ACL permissions | Release-level outage, duplicate-effect, and native recovery evidence; preserve at-least-once semantics | [Security, Observability, and Operations](FEATURE_SECURITY_OBSERVABILITY_AND_OPERATIONS.md) · [P0 plan](plans/P0_RELEASE_INTEGRITY_PLAN.md) |
| Specialist worker contract, runs, stewards, manifests, and certification | **Implemented foundation; external-runtime certification pending** | `aiat.worker.v1`, worker-run controller, manifests, runtime catalogue, steward/candidate/certification/rollout/rollback models, durable runtime bindings/effects, bounded OpenCode/OpenHands lookups, Governance WorkerRun detail/actions, bounded Hiring Board config edits, and compatibility-matrix persistence into the steward evidence cache (focused regression 6/6) | Adapter-specific live termination/result recovery, provider-specific external-effect reconciliation, default-worker live certification, sandbox proof, canary/rollback, provider-backed execution; current-source mocked WorkerRun operations checks pass in the targeted 8-test UI run | [Workers, Stewards, Tools, and Models](FEATURE_WORKERS_STEWARDS_AND_MODELS.md) · [Worker-Plane Host Execution](FEATURE_WORKER_HOST_EXECUTION.md) |
| Host placement, reservations, bindings, leases, fencing, and recovery | **Implemented foundation** | `HostScheduler`, reservations, `HostExecutor`, generation fencing, host recovery, durable local certificates | Native independent-host, split-brain, chaos, and disaster-recovery evidence | [Worker-Plane Host Execution](FEATURE_WORKER_HOST_EXECUTION.md) · [P2 scale plan](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-3--multi-host-and-high-risk-execution) |
| Tools, MCP, privileged operations, and browser identity | **Implemented foundation** | Tool registry/service, grants, policy, rate/concurrency controls, audit, MCP bridges, identity-mediated browser leases | Broader live/provider/browser certification and hardened untrusted-runtime execution | [Workers, Stewards, Tools, and Models](FEATURE_WORKERS_STEWARDS_AND_MODELS.md#implemented-now) · [Identity, Mail, Credentials, and External Accounts](FEATURE_IDENTITY_MAIL_AND_CREDENTIALS.md) |
| Model governance, gateway, routing, usage, and executive views | **Implemented foundation; provider evidence pending** | Model profiles/resolution snapshots, exact-version draft approval/activation with reason and audit receipt through the dashboard, LiteLLM/OmniRoute routes, usage/budget records, cooldown/fallback state, executive views/actions, and scoped model-provenance binding across TeamRunner/AgentBase and orchestrator dispatch | Add uniform provider evidence, provider-backed failover/recovery, immutable deployment pin evidence, and complete the direct AgentBase compatibility/producer inventory; deployed TeamRunner no longer permits unbound automatic fallback for model-bearing messages. Current-source mocked activation checks pass in the targeted 8-test UI run; no provider was called | [Workers, Stewards, Tools, and Models](FEATURE_WORKERS_STEWARDS_AND_MODELS.md#implemented-now) · [SLO and Capacity](FEATURE_SLO_CAPACITY_AND_OPERATIONS.md) |
| Projects, documents, reviews, approvals, issues, context, and evidence | **Implemented** | Canonical project API/storage, project history/outbox, evidence/workspace views, issue lifecycle and audited CTO WorkerRun setup, plus bounded document preview/download through the project-scoped BFF (7/7 project-detail UI; 5/5 BFF) | Complete CEO-to-worker project journey, provider-backed worker generation, and live object-store ownership certification | [Projects, Flows, Knowledge, and Evidence](FEATURE_PROJECTS_FLOWS_AND_EVIDENCE.md) · [P0 plan](plans/P0_RELEASE_INTEGRITY_PLAN.md) |
| Visual flows and governed execution | **Implemented foundation** | React Flow authoring and runtime; approval gates bind to exact node executions; project decisions advance that execution atomically; focused approval API/storage 278 passed/1 skipped and project-detail UI 7/7 | Run prepared-project API E2E on a migrated local DB; broader live worker/runtime recovery and native/operator evidence | [Projects, Flows, Knowledge, and Evidence](FEATURE_PROJECTS_FLOWS_AND_EVIDENCE.md#flow-authoring-target) · [P1 plan](plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#workstream-3--flow-and-evidence-completion) |
| Identity, credentials, external accounts, mail, and browser sessions | **Implemented; default path certified** | Dedicated identity service, credential manager, approval/lease/revocation controls, provider-neutral mail, default Cloudflare/Resend path | Optional profiles, broader outage/restore, key/domain migration, and unrelated provider evidence | [Identity, Mail, Credentials, and External Accounts](FEATURE_IDENTITY_MAIL_AND_CREDENTIALS.md) · [Mail-Edge Observability](FEATURE_MAIL_EDGE_OBSERVABILITY.md) |
| PM and source-control integrations | **PM implemented; active/GitHub certification pending** | Provider-neutral ports, YouTrack projections/inbox/outbox/reconciliation, governed GitHub contract and fixtures | YouTrack ACTIVE command certification and complete GitHub App live matrix | [PM and Source-Control Integrations](FEATURE_INTEGRATIONS_PM_AND_SCM.md) · [P1 identity/collaboration workstream](plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#workstream-4--identity-and-external-collaboration) |
| Data, storage, memory, retention, backup, and migration | **Implemented foundation / partial** | Postgres/pgvector, Redis, MinIO, object conformance/copy/backup/restore/encryption/multipart/lifecycle/migration fixtures | Provider-managed KMS/key custody, production cutover, clean-host, disaster-recovery, optional service value | [Data, Storage, Memory, and Retention](FEATURE_DATA_STORAGE_AND_MEMORY.md) · [Object-Store Migration Status](FEATURE_OBJECT_STORE_MIGRATION_STATUS.md) |
| Trace evidence, retention, SLOs, capacity, and analytics | **Implemented foundation; live evidence pending** | Payload-safe request/message/tool/worker spans, evidence joins, incident/read-only projections, retention planner, SLO/capacity read models | Live model/tool/provider coverage, authoritative hold/erasure/restore, load/soak/chaos evidence | [Trace Evidence and Retention](FEATURE_TRACE_EVIDENCE_AND_RETENTION.md) · [SLO, Capacity, and Operational Forecast](FEATURE_SLO_CAPACITY_AND_OPERATIONS.md) |
| Security, sandboxing, network, supply chain, and operations | **Partial; scanner evidence reproducible, gate blocked** | Policy-backed network matrix, Compose restrictions, canonical isolation classes, gVisor/Kata runtime contracts, image/provenance checks, and exact OpenCode v1.18.21 r4 scan/SBOM tooling with retained sanitized source/results | Review 509 active scanner records (not unique vulnerabilities); resolve coverage for three runtime TypeScript parser gaps and five open review rows; native image/SBOM, host, network, and recovery gates | [Security, Observability, and Operations](FEATURE_SECURITY_OBSERVABILITY_AND_OPERATIONS.md) · [candidate evidence](../../mas/docs/provenance/opencode-candidate/2026-10-02-v1.18.21-r4/candidate-certification.json) · [P0 plan](plans/P0_RELEASE_INTEGRITY_PLAN.md) |
| Dashboard and operator experience | **Implemented foundation; selected current-source UI paths tested** | Projects, flows, workers, governance, tools, integrations, credentials, identity, CEO, analytics, logs, streams, DLQ, system controls, and visualization; guided company editor 1/1, company manifest flow 1/1, company budgets/reconciliation 2/2 and BFF 3/3, canonical executive choices 6/6, CEO receipt/inbox/refresh safety 5/5, issue-to-CTO action 5/5. Selected runs use mocked APIs and no provider dispatch; the company page scoped typecheck passes excluding malformed generated `.next/dev/types` | Provider-backed execution remains unauthorized; workspace-wide typecheck currently sees malformed generated `.next/dev/types`; the full CEO-to-worker project journey and native-Linux/browser matrix remain | [Dashboard and Operator UX](FEATURE_DASHBOARD_AND_OPERATOR_UX.md) · [P1 operator UX](plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#workstream-6--complete-operator-ux) |
| Self-development and guarded autonomy | **Implemented contract; live lifecycle pending** | Candidate detection, canonical self-improvement projects, evidence/artifact manifests, gates, approvals, rollout, rollback, bounded outcomes | Live worker/provider/deployment lifecycle and human promotion evidence | [P2 scale plan](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-4--guarded-self-improvement) · [Target Programme §16](../../AIAT_TARGET_PROGRAMME.md#16-safe-self-development-and-autonomy) |

### Live Operations Center — additive target (2026-12-08)

**Target / not implemented:** runtime-independent company office, live work
tracker, organisation and communication graphs, workload, timeline, replay
and attention view. Existing dashboard, worker-run, trace and project
activity paths are reusable foundations, not new-feature completion evidence.
Next: inventory sources across both runtime planes and prototype the read-only
projection plus accessible tracker; only then evaluate the renderer.
See [Dashboard and Operator UX](FEATURE_DASHBOARD_AND_OPERATOR_UX.md#live-operations-center--target)
and [P1 operator UX](plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#live-operations-center--planned-increment).
No existing alpha scoreboard or release gate is advanced by this entry.


### AWS Amplify — optional future DevOps target (2026-12-10)

**Target / optional external; not implemented or certified.** Evaluate
Amplify as a governed deployment provider for compatible AIAT-built web
applications, preserving existing control-plane and execution infrastructure.
No change to current release gates or default providers. See the
[programme decision and acceptance](../../AIAT_TARGET_PROGRAMME.md#156-future-optional-application-deployment-provider--aws-amplify)
and [roadmap increment](../../ROADMAP.md#optional-future-devops-increment--aws-amplify-2026-12-10)
for scope, safeguards and the future preview/QA/promotion/rollback proof.

## Authoritative document map

### Programme and delivery order

| Need | Document |
| --- | --- |
| Normative architecture, target capabilities, status definitions, and completion gates | [AIAT Target Programme](../../AIAT_TARGET_PROGRAMME.md) |
| Ordered roadmap, implementation baseline, evidence register, milestones, backlog, and Now/Next/Later | [AIAT Roadmap](../../ROADMAP.md) |
| OSS architecture, simplification, benchmark decisions, and implementation sequencing | [AIAT OSS Architecture and Implementation Plan](../../mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md) |
| Documentation authority, maintained set, and link/policy validation | [Documentation Authority Status](DOCUMENTATION_AUTHORITY_STATUS.md) |
| Current release evidence, blocked gates, and release decision | [AIAT Current Release Ledger](../../mas/docs/AIAT_CURRENT_RELEASE_LEDGER.md) |

### Current feature specifications

| Feature area | Specification |
| --- | --- |
| Control plane and company | [FEATURE_CONTROL_PLANE_AND_COMPANY.md](FEATURE_CONTROL_PLANE_AND_COMPANY.md) |
| Dashboard and operator UX | [FEATURE_DASHBOARD_AND_OPERATOR_UX.md](FEATURE_DASHBOARD_AND_OPERATOR_UX.md) |
| Data, storage, memory, and retention | [FEATURE_DATA_STORAGE_AND_MEMORY.md](FEATURE_DATA_STORAGE_AND_MEMORY.md) |
| Identity, mail, credentials, and external accounts | [FEATURE_IDENTITY_MAIL_AND_CREDENTIALS.md](FEATURE_IDENTITY_MAIL_AND_CREDENTIALS.md) |
| PM and source-control integrations | [FEATURE_INTEGRATIONS_PM_AND_SCM.md](FEATURE_INTEGRATIONS_PM_AND_SCM.md) |
| Mail-edge and provider observations | [FEATURE_MAIL_EDGE_OBSERVABILITY.md](FEATURE_MAIL_EDGE_OBSERVABILITY.md) |
| Object-store migration review | [FEATURE_OBJECT_STORE_MIGRATION_STATUS.md](FEATURE_OBJECT_STORE_MIGRATION_STATUS.md) |
| Projects, flows, knowledge, and evidence | [FEATURE_PROJECTS_FLOWS_AND_EVIDENCE.md](FEATURE_PROJECTS_FLOWS_AND_EVIDENCE.md) |
| Security, observability, and operations | [FEATURE_SECURITY_OBSERVABILITY_AND_OPERATIONS.md](FEATURE_SECURITY_OBSERVABILITY_AND_OPERATIONS.md) |
| SLO, capacity, and operational forecast | [FEATURE_SLO_CAPACITY_AND_OPERATIONS.md](FEATURE_SLO_CAPACITY_AND_OPERATIONS.md) |
| Trace evidence and retention | [FEATURE_TRACE_EVIDENCE_AND_RETENTION.md](FEATURE_TRACE_EVIDENCE_AND_RETENTION.md) |
| Workers, stewards, tools, and models | [FEATURE_WORKERS_STEWARDS_AND_MODELS.md](FEATURE_WORKERS_STEWARDS_AND_MODELS.md) |
| Worker-plane host execution | [FEATURE_WORKER_HOST_EXECUTION.md](FEATURE_WORKER_HOST_EXECUTION.md) |

### Ordered implementation plans

| Phase | Plan |
| --- | --- |
| P0 release integrity | [P0 Release Integrity Plan](plans/P0_RELEASE_INTEGRITY_PLAN.md) · [P0 Status](P0_RELEASE_INTEGRITY_STATUS.md) |
| P1 default programme completion | [P1 Default Programme Completion Plan](plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md) |
| P2 scale and guarded autonomy | [P2 Scale, Storage, and Guarded Autonomy Plan](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md) |

### Current status and evidence notes

These documents are maintained implementation/status records rather than
additional architectural authorities. Open the row matching the subsystem
before changing code or interpreting a green fixture as a release result.

| Area | Status/evidence document |
| --- | --- |
| Post-feature production certification backlog | [AIAT Post-Feature Certification Backlog](AIAT_POST_FEATURE_CERTIFICATION_BACKLOG.md) |
| Release scope and operator decision | [P0 Release Scope Matrix](P0_RELEASE_SCOPE_MATRIX.md) |
| P0 implementation status | [P0 Release Integrity Status](P0_RELEASE_INTEGRITY_STATUS.md) |
| Flow definition portability | [Flow Definition Portability Status](FLOW_DEFINITION_PORTABILITY_STATUS.md) |
| Flow execution semantics | [Flow Execution Semantics Status](FLOW_EXECUTION_SEMANTICS_STATUS.md) |
| Flow instance migration | [Flow Instance Migration Status](FLOW_INSTANCE_MIGRATION_STATUS.md) |
| Flow instance recovery | [Flow Instance Recovery Status](FLOW_INSTANCE_RECOVERY_STATUS.md) |
| Legacy task migration | [Flow Legacy Task Migration Status](FLOW_LEGACY_TASK_MIGRATION_STATUS.md) |
| Flow node-schema generation | [Flow Node Schema Generation Status](FLOW_NODE_SCHEMA_GENERATION_STATUS.md) |
| Flow node-schema topology | [Flow Node Schema Topology Status](FLOW_NODE_SCHEMA_TOPOLOGY_STATUS.md) |
| Flow templates | [Flow Template Status](FLOW_TEMPLATE_STATUS.md) |
| Flow worker binding | [Flow Worker Binding Status](FLOW_WORKER_BINDING_STATUS.md) |
| Workflow watchdog/recovery | [Workflow Watchdog Recovery Status](WORKFLOW_WATCHDOG_RECOVERY_STATUS.md) |
| PM inbound canary | [PM Inbound Canary Status](PM_INBOUND_CANARY_STATUS.md) |
| Trace retention review | [Trace Retention Review Status](TRACE_RETENTION_REVIEW_STATUS.md) |
| Documentation authority | [Documentation Authority Status](DOCUMENTATION_AUTHORITY_STATUS.md) |

### Service, deployment, and integration runbooks

| Need | Operational document |
| --- | --- |
| AIAT service architecture | [AIAT service architecture](../../mas/docs/ARCHITECTURE.md) |
| Model gateway and routing | [OmniRoute and model gateway](../../mas/docs/OMNIROUTE.md) |
| PM integration design | [PM Integration Plan](../../mas/docs/PM_INTEGRATION_PLAN.md) |
| PM integration operations | [PM Integration Runbook](../../mas/docs/PM_INTEGRATION_RUNBOOK.md) |
| PM readiness | [PM Active Readiness](../../mas/docs/PM_ACTIVE_READINESS.md) |
| PM certification evidence | [PM Active Certification Ledger](../../mas/docs/PM_ACTIVE_CERTIFICATION_LEDGER.md) |
| PM active dashboard | [PM Active Dashboard](../../mas/docs/PM_ACTIVE_DASHBOARD.md) |
| PM active deployment | [PM Active Deployment](../../mas/docs/PM_ACTIVE_DEPLOYMENT.md) |
| Native release-host procedure | [P0 Native-Linux Exit Runbook](../../mas/docs/P0_NATIVE_LINUX_EXIT_RUNBOOK.md) |
| Local sandbox boundary | [Sandbox README](../../mas/infra/sandbox/README.md) |
| Compose deployment | [Compose README](../../mas/infra/compose/README.stalwart-local.md) |
| Systemd deployment | [Systemd README](../../mas/infra/systemd/README.md) |
| Mail edge | [Mail-edge README](../../mas/infra/mail-edge/README.md) |
| SMTP gateway | [SMTP gateway README](../../mas/infra/smtp-gateway/README.md) |
| Cloudflare mail worker | [Cloudflare email-worker README](../../mas/infra/cloudflare/email-worker/README.md) |
| MAF runtime profile | [Microsoft Agent Framework runtime README](../../mas/infra/runtime/maf/README.md) |
| OpenCode fixture contract | [OpenCode event fixtures](../../mas/docs/opencode/phase0b/1.17.13/event-fixtures/README.md) · [request/response fixtures](../../mas/docs/opencode/phase0b/1.17.13/request-response-fixtures/README.md) |

### Supporting plans, setup guides, and historical references

These links are useful when implementing a specific integration, but they do
not override the target programme, roadmap, feature specifications, or plans
above. Historical research should be treated as context; current code and
current evidence win when they disagree.

| Area | References |
| --- | --- |
| Email identity implementation | [Provider architecture](../../Docs/AIAT_Email_Identity_Provider_Architecture.md) · [Implementation map](../../Docs/AIAT_Email_Identity_Implementation_Map.md) · [Changed files](../../Docs/AIAT_Email_Identity_Changed_Files.md) · [Domain migration](../../Docs/AIAT_Email_Identity_Domain_Migration.md) · [Live certification](../../Docs/AIAT_Email_Identity_Live_Certification.md) |
| PM provider setup | [PM platform ADR](../../Docs/PM_Platform_Integration_ADR.md) · [PM integration plan](../../Docs/PM_Platform_Integration_Plan.md) · [PM runbook](../../Docs/PM_Platform_Integration_Runbook.md) · [YouTrack setup](../../Docs/PM_Platform_YouTrack_Setup.md) · [GitHub setup](../../Docs/PM_Platform_GitHub_Setup.md) |
| PM operator guides | [Adapter authoring](../../Docs/PM_Platform_Adapter_Authoring.md) · [Deployment](../../Docs/PM_Platform_Deployment.md) · [Dashboard guide](../../Docs/PM_Platform_Dashboard_Guide.md) · [Certification ledger](../../Docs/PM_Platform_Certification_Ledger.md) |
| Architecture background | [Modular AI company OS](<../../Docs/AIAT as a Modular AI Company Operating System.md>) · [Deep research implementation plan](../../Docs/AIAT_Deep_Research_Implementation_Plan.md) |
| Repository/service entry points | [Root README](../../README.md) · [MAS README](../../mas/README.md) · [Tools](../../tools.md) · [Third-party notices](../../THIRD_PARTY_NOTICES.md) |

Archived drafts and superseded research remain in [Docs/archive](../archive/README.md).
They are retained for provenance and are not implementation authorities.

### Supporting evidence and policy

| Need | Document or source |
| --- | --- |
| Third-party version/source/licence metadata | [third-party component catalogue](../../mas/docs/provenance/third_party_components.yaml) · [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) |
| Native-Linux release exit procedure | [P0 Native-Linux Exit Runbook](../../mas/docs/P0_NATIVE_LINUX_EXIT_RUNBOOK.md) |
| Mail-edge and default identity certification | [AIAT Email Identity Live Certification](../../Docs/AIAT_Email_Identity_Live_Certification.md) |
| Current machine-checked documentation set | `uv run --isolated python scripts/check_docs_index.py --json` from `mas/` |

## Development queue

The roadmap's milestone sections are authoritative; this queue is only a
compact pointer to the next work.

### Now — release integrity and truth gaps

- Close remaining P0 native-host, immutable-image, sandbox, security-review,
  clean-worktree, recovery, and provider evidence gates.
- Keep the global release decision explicit until every required gate has
  current durable evidence.
- Reconcile any code, schema, manifest, evidence, and documentation drift.

See [Roadmap §4 R1](../../ROADMAP.md#r1--release-integrity) and the [P0
Release Integrity Plan](plans/P0_RELEASE_INTEGRITY_PLAN.md).

### Next — default programme completion

- Certify the default specialist-worker bindings and live execution path.
- Complete flow/worker recovery, PM/SCM, model governance, and operator UX
  evidence.
- Keep optional runtimes disabled unless their value and removal path are
  demonstrated.

See [Roadmap §4 R2–R5](../../ROADMAP.md#r2--certified-default-workforce) and
the [P1 plan](plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md).

### Later — scale and guarded autonomy

- Complete storage/provider/retention/restore decisions.
- Evaluate optional memory/workflow services, high-risk execution, and
  multi-host evidence.
- Advance self-improvement only through independent technical gates and human
  promotion.

See [Roadmap §4 R6–R7](../../ROADMAP.md#r6--storage-and-multi-host-scale) and
the [P2 plan](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md).

### Explicitly unfinished plan checkpoints

These are the remaining unchecked P2 plan items visible in the maintained plan
files. They require operator-selected external state or a certified release
host; they are not silently treated as implemented because their local
contracts and fixtures pass.

### Plan checklist audit

The checked-item counts below describe plan bookkeeping, not a release claim;
the capability table and evidence documents remain authoritative for whether a
checked item is implemented, certified, or still bounded.

| Plan | Checked items | Unchecked items | Interpretation |
| --- | ---: | ---: | --- |
| [P0 Release Integrity](plans/P0_RELEASE_INTEGRITY_PLAN.md) | 43 | 0 | Repository-local P0 deliverables are recorded complete; live/operator exit gates remain open. |
| [P1 Default Programme Completion](plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md) | 162 | 0 | Repository-local P1 deliverables are recorded complete; default-worker, provider, sandbox, recovery, and UX certification remain bounded where stated. |
| [P2 Scale, Storage, and Guarded Autonomy](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md) | 94 | 3 | Three live/operator-dependent checkpoints remain explicitly unchecked and are listed below. |

| Checkpoint | Current state | Required evidence | Authority |
| --- | --- | --- | --- |
| Optional memory/workflow service live value, outage, backup/restore, and removal tests | **Contract PASS; live not started; disabled by default** | The optional-service catalogue/checker and injected-backend Qdrant/Temporal tests pass locally; operator-selected exact endpoints, versions, budgets, certified sandboxes, value comparison, outage/restore, and clean removal remain required | [Optional-service contract](../../mas/docs/provenance/optional_memory_services_contract.json) · [P2 Workstream 2](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-2--optional-memory-and-workflow-services) |
| External provider-backed dispatch across independent/multi-host Kata/gVisor boundaries | **Local provider-shaped retry only** | The local durable provider-shaped retry certificate passes; real provider execution, independent host/process loss, gVisor/Kata sandbox, callback/delivery, and recovery evidence remain required | [Provider-shaped recovery evidence](../../mas/docs/provenance/gateway_worker_mail_edge_provider_recovery_postgres_evidence.json) · [P2 Workstream 3](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-3--multi-host-and-high-risk-execution) |
| Independent deployed-host loss, split-brain avoidance, queue recovery, duplicate-effect protection, and complete version pinning | **Local control-plane prerequisites pass; deployed proof absent** | Local multi-host, independent-process, lease/recovery, duplicate-effect, and version-pinning certificates are retained; two or more independently controlled hosts/processes, fault injection, durable replay/reconciliation, and zero duplicate protected effects remain required | [Multi-host evidence](../../mas/docs/provenance/worker_multi_host_execution_postgres_evidence.json) · [Independent-process evidence](../../mas/docs/provenance/worker_independent_process_execution_postgres_evidence.json) · [P2 Workstream 3](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-3--multi-host-and-high-risk-execution) |

### Roadmap-level release and evidence gates

The roadmap's Now/Later narrative contains several multi-clause unchecked
evidence gates that are not plan-file checklist rows. They are listed here so
the index counts all remaining work without marking local contracts as live
certification.

| Roadmap gate | Current state | Required evidence | Authority / next document |
| --- | --- | --- | --- |
| Native-Linux dashboard/UI matrix and broader WCAG/mobile/visual evidence | **Local WSL2 matrix and focused page baselines pass; native run open** | Repeat the 58/59 dashboard/UI matrix and the page-level accessibility/visual checks on the certified native-Linux host | [Dashboard and Operator UX](FEATURE_DASHBOARD_AND_OPERATOR_UX.md) · [Roadmap §6 Now](../../ROADMAP.md#now--r1p0) |
| Native-Linux metrics and clean release-host resource evidence | **Local bounded scrape passes; native release-host run open** | Repeat the many-project bounded scrape and clean-host resource/archive evidence on the release host | [SLO, Capacity, and Operational Forecast](FEATURE_SLO_CAPACITY_AND_OPERATIONS.md) · [Roadmap §6 Now](../../ROADMAP.md#now--r1p0) |
| Native-Linux tool image, SBOM, scanner, network, sandbox, and recovery evidence | **Static/local contracts pass; native deployment proof open** | Run the split-image archive/SBOM/scan checks, network deny/allow matrix, gVisor smoke, and recovery checks on the certified host | [Security, Observability, and Operations](FEATURE_SECURITY_OBSERVABILITY_AND_OPERATIONS.md) · [P0 Native-Linux Exit Runbook](../../mas/docs/P0_NATIVE_LINUX_EXIT_RUNBOOK.md) |
| Frozen release-ledger refresh | **Deferred until native/live evidence is current** | Re-run the release ledger against an exact clean candidate after the preceding gates are complete and retain the new immutable result | [AIAT Current Release Ledger](../../mas/docs/AIAT_CURRENT_RELEASE_LEDGER.md) · [Roadmap §6 Now](../../ROADMAP.md#now--r1p0) |
| Live specialist-worker dispatch, provider/sandbox recovery, and Kata `vm_isolated` pools | **Local provider-shaped/control-plane certificates pass; live boundary open** | Prove real worker dispatch, provider outage/recovery, gVisor/Kata sandbox operation, and Kata-capable `vm_isolated` pool behavior across the certified execution boundary; direct Firecracker remains compatibility evidence | [Workers, Stewards, Tools, and Models](FEATURE_WORKERS_STEWARDS_AND_MODELS.md) · [P2 Workstream 3](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-3--multi-host-and-high-risk-execution) |
| Guarded self-improvement live lifecycle and independent recovery | **Local lifecycle/rollback contract passes; live lifecycle open** | Exercise issue creation, worker execution, provider/deployment rollout, rollback, and independent recovery with human promotion evidence | [P2 Workstream 4](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-4--guarded-self-improvement) · [Target Programme §16](../../AIAT_TARGET_PROGRAMME.md#16-safe-self-development-and-autonomy) |
| Production SLO, capacity, soak, chaos, and disaster-recovery cadence | **Targets and deterministic forecasts exist; production evidence open** | Establish the native operational cadence and retain load/soak/chaos/backup/restore results for the active profile | [SLO, Capacity, and Operational Forecast](FEATURE_SLO_CAPACITY_AND_OPERATIONS.md) · [Roadmap §7 R6–R7](../../ROADMAP.md#r6--storage-and-multi-host-scale) |
| Deployed external callback/delivery, provider outage, hold, audit, erasure, and restore rollback | **Local trace/provider-shaped evidence passes; deployed boundary open** | Prove external callback/delivery and provider outage behavior, production hold authority, durable audit/erasure, and restore rollback on the selected deployment | [Trace Evidence and Retention](FEATURE_TRACE_EVIDENCE_AND_RETENTION.md) · [Roadmap §7 R6–R7](../../ROADMAP.md#r6--storage-and-multi-host-scale) |

### Feature-spec-only release gate

The following gate is intentionally listed separately because it is an open
checkbox in a maintained feature specification, not one of the three unchecked
P2 plan checkpoints:

| Gate | Current state | Required evidence | Authority |
| --- | --- | --- | --- |
| gVisor smoke/network and Kata `vm_isolated` host proof | **WSL development PASS; native release proof pending** | The dedicated WSL2 `aiat-wsl` Docker daemon registers pinned `runsc 20260914.0` and the digest-pinned smoke passes. The local network-boundary check also passes. A certified native host must still run the release gVisor deny/allow matrix and, for high-risk work, Kata `vm_isolated` runtime/readiness, network, cleanup, and recovery checks. Direct Firecracker remains compatibility/benchmark evidence; no weaker runtime fallback is permitted. | [Workers, Stewards, Tools, and Models](FEATURE_WORKERS_STEWARDS_AND_MODELS.md) · [P2 Workstream 3](plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-3--multi-host-and-high-risk-execution) · [Native-Linux exit runbook](../../mas/docs/P0_NATIVE_LINUX_EXIT_RUNBOOK.md) · [WSL readiness artifact](../../mas/docs/provenance/dev_host_readiness.json) |

## Completed implementation slices tracked here

These entries record repository work already present in the current working
tree. They do not convert pending live, provider, host, security, recovery, or
human-evidence gates into completion claims.

| Slice | Current result | Verification pointer |
| --- | --- | --- |
| PR A — architecture invariants and characterization | Ownership tests cover the project lifecycle, split specialist worker-run ownership, separate TeamRunner/AgentBase governance runtime, legacy adapter references, failure boundaries, model/tool/evidence distinctions, and current restart/cancellation behavior | `mas/packages/mas-core/tests/test_architecture_*.py`, `mas/apps/team-runner/tests/test_architecture_runtime_planes.py`, `mas/apps/message-router/tests/test_architecture_failure_characterization.py` |
| PR B — ProcessAdapter secret/environment isolation | Explicit child environment default, validation, secret-safe output/stderr redaction, and regression coverage are present; this is still subject to the repository's live-host certification gates | `mas/packages/mas-core/mas_core/worker_registry/runtime_adapters.py`, `mas/packages/mas-core/tests/test_process_adapter_security.py` |
| PR C — project-transition transactional outbox | Project state/history and notification intent are committed together; the orchestrator drains due rows using stable message IDs and leaves failed rows retryable | `mas/migrations/versions/0043_project_transition_outbox.py`, `mas/packages/mas-core/tests/test_project_transition_outbox.py`, `mas/apps/orchestrator-api/tests/test_project_transition_outbox.py` |
| PR D — Redis publication/requeue atomicity | Point-to-point and broadcast publication, plus production reclaim/requeue, now use Redis-atomic scripts with stable duplicate results; Redis remains at-least-once transport | `mas/apps/message-router/message_router/redis_client.py`, `mas/apps/message-router/message_router/routes_publish.py`, `mas/apps/message-router/message_router/tasks.py`, `mas/apps/message-router/tests/test_architecture_failure_characterization.py` |
| PR F — worker restart/reconciliation/cancellation and mediated-effect hardening | Compatible runtime-status observation and cancellation receipts are present; durable per-attempt runtime bindings provide canonical external-reference lookup, OpenCode and the inactive OpenHands candidate consume those references for bounded status observation, the controller records subordinate observations without changing canonical run state, and mediated tool outcomes are durably replayed or fail closed when ambiguous. In-process maps remain process-local; live/durable external-runtime termination/result recovery and provider-specific external-effect reconciliation are still open | `mas/migrations/versions/0044_worker_run_runtime_bindings.py`, `mas/migrations/versions/0045_worker_tool_effects.py`, `mas/packages/mas-core/mas_core/memory/models.py`, `mas/packages/mas-core/mas_core/memory/storage.py`, `mas/packages/mas-core/mas_core/worker_contract/controller.py`, `mas/packages/mas-core/mas_core/worker_registry/runtime_adapters.py`, `mas/packages/mas-core/mas_core/worker_registry/openhands_agent_server_adapter.py`, `mas/packages/mas-core/tests/test_worker_runtime_bindings.py`, `mas/packages/mas-core/tests/test_worker_tool_effects.py`, `mas/packages/mas-core/tests/test_worker_governance.py`, `mas/packages/mas-core/tests/test_openhands_agent_server_adapter.py`, `mas/packages/mas-core/tests/test_architecture_invariants.py`, `mas/scripts/check_worker_run_lifecycle.py` |
| PR E — governance AgentBase model-provenance parity (bounded runtime complete; provider evidence pending) | Snapshot-bearing TeamRunner dispatches use a scoped immutable AIAT decision through `GovernanceModelBinding`; bound AgentBase calls, including the direct C-suite human-directive one-turn path, use the exact model and record safe usage provenance; bound AgentBase outbound project messages propagate the same snapshot and reject conflicting bindings; the orchestrator attaches persisted snapshots at the fresh governance-message producer boundary; checkpoint resumes, direct snapshot-bearing AgentBase dispatch, and the snapshot-bearing opt-in legacy CEO fallback restore or resolve the same scoped decision; deployed TeamRunner rejects model-bearing messages without a snapshot and enables AgentBase binding-required enforcement for every model call, while explicit direct AgentBase compatibility fixtures remain unbound by design | `mas/apps/orchestrator-api/orchestrator_api/main.py`, `mas/apps/orchestrator-api/tests/test_governance_model_provenance.py`, `mas/apps/orchestrator-api/tests/test_ceo_chat.py`, `mas/packages/mas-core/mas_core/agent_runtime/config.py`, `mas/packages/mas-core/mas_core/agent_runtime/base.py`, `mas/packages/mas-core/mas_core/agent_runtime/csuite.py`, `mas/packages/mas-core/mas_core/protocols/envelope.py`, `mas/apps/team-runner/team_runner/main.py`, `mas/apps/team-runner/team_runner/storage_client.py`, `mas/packages/mas-core/tests/test_architecture_invariants.py`, `mas/apps/team-runner/tests/test_architecture_runtime_planes.py`, `mas/apps/team-runner/tests/test_shutdown.py` |
| PR G — runtime-adapter consolidation (partial) | LangGraph/CrewAI framework behavior now lives in the canonical `runtime_adapters.py` family; the old module paths remain thin compatibility shims. The machine-readable inventory still tracks the legacy factory, Letta dotted configuration, and MAF certification references before any deletion | `mas/packages/mas-core/mas_core/worker_registry/runtime_adapters.py`, `mas/packages/mas-core/mas_core/worker_registry/langgraph_adapter.py`, `mas/packages/mas-core/mas_core/worker_registry/crewai_adapter.py`, `mas/scripts/check_runtime_adapter_inventory.py`, `mas/packages/mas-core/tests/test_architecture_adapter_inventory.py`, [canonical adapter inventory](../../mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md#legacyparallel-adapter-plane) |
| PR H — OpenCode/OpenHands benchmark plan | The fixed 40-task corpus, category counts, governed execution policy, required observation set, and 160-run plan are now validated locally without starting either runtime or claiming a winner. | `mas/scripts/fixtures/coding-runtime-benchmark/corpus.json`, `mas/scripts/check_coding_runtime_benchmark.py`, `mas/scripts/tests/test_check_coding_runtime_benchmark.py` |
| PR I — Pydantic AI vs AgentBase benchmark plan | The fixed 48-case corpus, category counts, governed comparison policy, required metrics, and 288-run plan are validated locally without adding Pydantic AI, changing AgentBase, or claiming an adoption decision. | `mas/scripts/fixtures/pydantic-agentbase-benchmark/corpus.json`, `mas/scripts/check_pydantic_agentbase_benchmark.py`, `mas/scripts/tests/test_check_pydantic_agentbase_benchmark.py` |
| PR J — Playwright/browser-agent benchmark plan | The fixed 30-workflow corpus, category counts, deterministic-first/fallback policy, no-credential/no-external-effect rules, required metrics, and 180-run plan are validated locally without launching a browser, adding Stagehand, or changing the Playwright default. | `mas/scripts/fixtures/browser-runtime-benchmark/corpus.json`, `mas/scripts/check_browser_runtime_benchmark.py`, `mas/scripts/tests/test_check_browser_runtime_benchmark.py` |

### Latest host-settlement increment

The current working tree narrows the host-assignment consistency window without
changing ownership: normal reservation/binding commit and release now share a
database transaction, failed new assignments compensate newly-created
reservations, and host-loss reassignment replaces the binding and commits the
replacement reservation in one transaction after scheduling. Replacement
reservation creation, claim, evidence/usage settlement, and live recovery
still require explicit compensation/reconciliation and fault evidence.

## Maintenance rule

When a capability changes, update this index and the authoritative detailed
document in the same change. Include:

- exact code/schema/manifest paths;
- tests and durable/live evidence appropriate to the risk;
- the status change and remaining limitations;
- the next document or acceptance gate;
- any obsolete implementation or evidence that must be retired.

Do not mark a row **Implemented** solely because code exists. Do not mark a
milestone complete while its required live, security, recovery, migration, or
human evidence remains open. The index should be refreshed whenever the
repository revision or maintained authority set changes.
