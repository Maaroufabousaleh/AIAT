# AIAT operator delivery

**Planning baseline:** 2026-12-10. **Scope:** the personal AIAT workstation.
Use the [roadmap board](../../../ROADMAP.md#operator-delivery-board) to pick the
next deliverable and the [target programme](../../../AIAT_TARGET_PROGRAMME.md)
for system contracts. The R0–R7 plans retain their existing exit gates.

The operator should be able to start a project, assign a bounded task, inspect
the worker's real output, approve a specific result, and come back after a
restart to the same record. Start with one useful maintenance task in an
operator-approved repository. Grow that same journey through the existing
dashboard, project, worker, and evidence surfaces.

## How to deliver a phase

1. Start with the existing entry point and the locked upstream version. Call the
   real library, process, provider API, or service through its supported
   interface. Use the existing AIAT adapter and record the exact call. Prefer a
   thin mapping for requests and evidence. If a selected integration stalls,
   record the exact failing step and continue any independent portion.
2. Keep ownership clear. AIAT binds project, run, model, authority, budget,
   approvals, and evidence. The upstream component performs its bounded job.
   Use the existing control-plane stores and dashboards. Resolve a proposed
   replacement through the [OSS plan](../../../mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md)
   with a measured benefit, a named removal target or concrete capability gain,
   and a rollback path.
3. Provide a copyable operator action and its output. Use mocks for fault tests.
   When the real OpenCode runtime uses the Level A model fixture, label the
   model boundary as a fixture even though the other services are real. Each
   acceptance claim must match the boundary exercised.
4. Track implementation and operational admission independently. An unavailable
   host, provider, or approval blocks the affected evidence or activation.
   Continue isolated, non-live development where the phase allows it. Stop
   before dispatch or mutation when required authorization or prerequisites
   are missing. The [release ledger](../../../mas/docs/AIAT_CURRENT_RELEASE_LEDGER.md)
   owns the release verdict.

## R0 — A reproducible operator starting point

**Deliverable.** From a clean checkout, an operator or new agent can find the
current task, reproduce the docs check, and open the exact demonstration
instructions for that task.

**Run and accept.** Run `python3 mas/scripts/check_docs_index.py --json` from
the root. Confirm the check passes and follow the README to the roadmap,
active phase, and runbook without needing chat history. The documentation
authority baseline is complete. The delivery instructions evolve with the
product. [Documentation hub](../../README.md)

## R1 — An inspectable release verdict

**Deliverable.** Given a frozen candidate, the operator gets a JSON verdict
with a check disposition and next action for each unmet prerequisite.

**Run and accept.** Follow the native-Linux runbook on the selected host using
the existing Docker Compose stack, pinned images and the required sandbox
runtime. Capture the preflight, image identity, and live release ledger JSON.
Match scope and image digests to the candidate. A blocked prerequisite has
its own record and preserves the release block. Full R1 exit requires the
existing ledger gate on the exact candidate. The development-profile evidence
may progress independently. [Native-Linux runbook](../../../mas/docs/P0_NATIVE_LINUX_EXIT_RUNBOOK.md) · [P0 plan](P0_RELEASE_INTEGRITY_PLAN.md)

## R2 — A real coding artifact to review

**Deliverable.** In Project Detail, the operator can download a patch that
fixes one real documentation error on a pinned repository revision and inspect
the verification output and the terminal WorkerRun. The first task is the
[MAS README WSL bootstrap](../../../mas/README.md#development-mode):
the guide starts in `mas/` but its bootstrap command uses the path from the
repository root. Correct the bootstrap invocation and label the working
directory for the following Compose example. Both scripts are tracked as
non-executable. From `mas/`, the intended examples are
`bash scripts/bootstrap-dev-host.sh --skip-tests` and
`bash infra/compose/mas.sh up -d`. Use an operator-approved local
AIAT checkout at a pinned base. Limit the patch to `mas/README.md` and store it
as an AIAT artifact for human review. If the issue is already fixed at the
chosen base, name another observed documentation defect before dispatch.

**Run and accept.**

1. Start with the existing [OpenCode integrated Level A profile](../../../mas/scripts/opencode_integrated_level_a/README.md).
   From the root, run
   `python3 mas/scripts/opencode_integrated_level_a/run.py --check-only`.
   This uses Docker Compose v2 to render and validate the profile definition
   without starting containers. On a suitable host, the runner without that
   flag exercises the existing governed driver. Expect an
   admission block if the exact worker is ineligible. Retain that verdict.
2. Reuse the driver, canonical WorkerRun APIs and Project Detail to deliver
   the repository maintenance task. On the authorized path, run the actual
   pinned OpenCode runtime using its existing adapter, the approved model
   route, and the required sandbox. Capture native runtime identity and
   terminal outcome. Level A can rehearse the same lifecycle with its local
   model fixture. Provider-backed acceptance requires a separate authorized
   run with a real model response.
3. Independently apply the patch to a disposable checkout of the pinned
   base. Check that the corrected commands resolve from their documented
   working directories without running the bootstrap. From the root, run
   `git diff --check` and `python3 mas/scripts/check_docs_index.py --json`.
   Confirm the diff touches only `mas/README.md`. Resolve the project, task,
   run, artifact, trace, and model usage from the same run. Confirm the artifact is downloadable from the
   existing dashboard. Exercise denied dispatch and interruption through the
   existing checks. A failed or cancelled run must remain visible with its
   actual status, and a retry must preserve the canonical run/effect rules.

Start with this slice while the rest of the workforce is prepared under the
[P1 plan](P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#workstream-2--certify-default-specialists).
Full R2 still requires the representative workload and admission evidence for
each default role.

## R3 — A governed project that finishes

**Deliverable.** The operator launches the same maintenance task as a versioned
flow in the existing project workspace. A single project shows request,
artifact, verification, review, approval, and final history.

**Run and accept.** From the dashboard, create the project, select the existing
flow and bind eligible workers and approved model profiles. Run the real R2
worker and independently verify its result with the target repository's
checker. Pause at the existing review gate, approve the current revision, then
finish and open the evidence package. Reopen the project after restart. The
run, approval, artifact hash and history must agree with durable read-back.
Exercise stale approval and interruption at a safe boundary. Resume or retry
through the flow controller and verify no duplicate artifact or external
effect. [Flow plan](P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#workstream-3--flow-and-evidence-completion) · [Project and flow contract](../FEATURE_PROJECTS_FLOWS_AND_EVIDENCE.md)

## R4 — A project handoff through real integrations

**Deliverable.** The same project has an external issue link and a traceable
review handoff. The operator can see the external IDs, permitted actions, and
reconciliation status from AIAT.

**Run and accept.** Use the existing PM integration runbook and one
operator-authorized test project. Start with the configured YouTrack adapter
when available, preview the exact issue operation, approve the plan, and
read back the issue from YouTrack and AIAT. Exercise the approved GitHub and
mail paths for the remaining R4 scope under their own runbooks. Confirm
remote IDs, replay/idempotency and conflict handling. On outage, show the
unresolved status in AIAT and reconcile before retry. Credentials remain
inside the existing identity and lease boundaries. [PM operator runbook](../../PM_Platform_Integration_Runbook.md) · [Identity and collaboration plan](P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#workstream-4--identity-and-external-collaboration)

## R5 — An operator dashboard for actual work

**Deliverable.** The operator opens the dashboard during the R3/R4 journey
and sees the active task, its worker, pending approval, and final artifact.
Every status has a route to its underlying evidence.

**Run and accept.** Start the existing dashboard against the real
orchestrator. Follow one authorized project from dispatch to completion and
open the correlated run, approval, artifact, and usage records. Confirm page
refresh and a service reconnect preserve the correct status. Use Playwright
against the connected dashboard for navigation, keyboard access, and scoped
visibility. Build the Live Operations Center's accessible tracker first.
Evaluate office rendering only after the tracker works on real data.
[Operator UX plan](P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#workstream-6--complete-operator-ux) · [Live Operations Center](../FEATURE_DASHBOARD_AND_OPERATOR_UX.md#live-operations-center--target)

## R6 — A recoverable project and worker

**Deliverable.** The operator restores the completed project's artifacts into
a clean target and can inspect a run recovered after a worker host interruption.

**Run and accept.** Reuse the MinIO backup/restore script in the existing
disposable Compose profile to verify a manifest and read back matching
checksums. Carry the R3 project evidence through a separate selected
clean-host rehearsal with the existing Postgres, object-store and host
recovery paths. Verify the artifact and project IDs, checksum parity,
non-empty-target refusal, fenced stale host, and exactly-once external
effects across recovery. Evaluate a second storage provider only within the
existing comparison and rollback gates. [MinIO rehearsal script](../../../mas/infra/compose/scripts/check-minio-backup-restore.sh) · [Scale and recovery plan](P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md)

## R7 — One reviewable improvement from real operator use

**Deliverable.** A recurring operator problem becomes a project with a small
patch, independent verification, an approval record, and a rehearsed reversal.

**Run and accept.** Create one proposal from actual R3–R6 usage. Use the
existing self-improvement project API, admitted worker and review paths,
and the normal dashboard approval flow. Scope the trial to the disposable
project profile. Read back the candidate diff, test outcome, evidence links,
and exact previous version. Exercise rejection and rollback, and verify the
previous immutable version is restored in the approved trial profile. Any
publication or promotion remains separately operator-authorized. [Guarded improvement plan](P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md#workstream-4--guarded-self-improvement)

## Upstream choices for these phases

| Resource | Delivery decision | Acceptance boundary |
| --- | --- | --- |
| OpenCode | First coding slice through the existing default adapter. Use the exact checked-in manifest and matching certificate for the chosen profile. | Current default identifies the route. Activation and real provider-backed completion still need their own evidence. |
| OpenHands | Inactive alternative. Compare it against OpenCode on the existing corpus after its exact live terminal completion and certification prerequisites are met. | Same tasks, grants and model profile. Compare correctness, cost, latency, restart and cancellation before a default change. |
| Pydantic AI | Optional benchmark against AgentBase for a thinner Python execution loop. | Same corpus, tools and model. Record the mechanics it would delete and preserve AIAT authority and recovery. |
| LangGraph or Microsoft Agent Framework | Scoped inner graph/team candidate when one demonstrated worker needs it. | Use one governed WorkerRun identity. Require a workload-specific benefit beyond import or fixture compatibility. |
| DBOS | Optional worker-internal durability experiment after a concrete recovery gap is observed. | Demonstrate recovery of that worker's own steps. AIAT still owns project scheduling and the WorkerRun. |
| Paperclip | Full control-plane integration is deferred. Evaluate Office rendering separately under R5 if it adds operator value. | Read-only AIAT activity projection. Company, assignment, budget and approval remain AIAT-owned. |
| Docker Compose, gVisor or Kata, Postgres, Redis, MinIO, Playwright | Reuse existing deployment and testing profiles, canonical storage and host policy. | Prove the actual service or documented sandbox in the selected environment. Keep WSL, local rehearsal and native release evidence distinct. |

Use the [OSS plan](../../../mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md)
for benchmark constraints, dispositions, and rollback. Use the
[component catalogue](../../../mas/docs/provenance/third_party_components.yaml)
and active manifests for pinned facts.

## Agent handoff and acceptance record

Every phase issue needs a user action, expected output, allowed scope, upstream
component and AIAT owner, prerequisites, and pass/fail checks. An agent picking
up the issue starts by reproducing the named baseline, then delivers the
smallest missing part of that user action.

In the PR or handoff record, fill in this checklist:

- **Now works** — phase, user action, exact command or dashboard steps,
  expected output, observed output, and where to open it.
- **Execution** — source SHA, input hashes, profile, upstream version/digest
  and native invocation, model boundary, run and trace IDs. Keep credentials
  and private evidence out of Git.
- **Acceptance** — pass, fail, or blocked per check, with the artifact hash
  and links to verification. Include the relevant denial, failure or recovery
  outcome and measured time, cost or resources where relevant.
- **Remaining scope** — operational admission status, failing step and named
  prerequisite, and rollback or cleanup result.
- **Next task** — one specific user-visible action and the missing piece
  required to demonstrate it.

The planning format follows AdvisorAI V3's
[native-first roadmap](https://github.com/Maaroufabousaleh/advisorai-v3/blob/072e7c7f398a6dda9255bab36acc5f4634587046/docs/plans/native-first-integration-roadmap.md),
[agent handoff rules](https://github.com/Maaroufabousaleh/advisorai-v3/blob/072e7c7f398a6dda9255bab36acc5f4634587046/AGENTS.md),
and [bounded capability extension](https://github.com/Maaroufabousaleh/advisorai-v3/blob/3d35e409065d18c86723dffd846da9c59a3cf1aa/docs/plans/free-first-live-intelligence.md).
