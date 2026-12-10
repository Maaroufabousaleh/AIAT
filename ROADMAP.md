# AIAT Roadmap

**Roadmap baseline:** 2026-08-10
**Delivery board updated:** 2026-12-10
**Programme authority:** [AIAT_TARGET_PROGRAMME.md](AIAT_TARGET_PROGRAMME.md)  
**Current phase:** P0 release integrity (integrated development and system testing carryovers tracked)

This is the root navigation and delivery-order document for the personal AIAT instance. The target programme defines the system; the feature specifications define each subsystem; the plans below define execution. Historical plans remain useful evidence but do not override this roadmap.

## Operator delivery board

**First usable increment:** run one approved repository maintenance task
through the existing OpenCode adapter and the canonical WorkerRun path.
Download the patch and verification output from Project Detail. Start with
the isolated Level A profile. Record an admission block when present and
keep provider-backed execution under its separate authorization and release
gates. Native-Linux P0 certification continues in parallel with permitted
development work.

| Phase | What the operator gets | Delivery state at the planning baseline |
| --- | --- | --- |
| [R0](Docs/current/plans/OPERATOR_DELIVERY.md#r0--a-reproducible-operator-starting-point) | A clean-checkout docs check and a single path to the current task | Docs authority established |
| [R1](Docs/current/plans/OPERATOR_DELIVERY.md#r1--an-inspectable-release-verdict) | A JSON verdict for a frozen candidate with actionable prerequisites | Static and local evidence retained. Native release exit pending |
| [R2](Docs/current/plans/OPERATOR_DELIVERY.md#r2--a-real-coding-artifact-to-review) | One real repository patch and verification output linked to a terminal OpenCode WorkerRun | **Next product slice.** Integrated Level A profile exists. Worker admission and joined artifact evidence remain open |
| [R3](Docs/current/plans/OPERATOR_DELIVERY.md#r3--a-governed-project-that-finishes) | A versioned project flow that produces the artifact, pauses for approval, and preserves history across restart | Flow and workspace pieces exist. Joined operator journey pending |
| [R4](Docs/current/plans/OPERATOR_DELIVERY.md#r4--a-project-handoff-through-real-integrations) | A governed issue and review handoff with provider IDs and reconciliation | Existing integration contracts and scoped evidence. Full handoff pending |
| [R5](Docs/current/plans/OPERATOR_DELIVERY.md#r5--an-operator-dashboard-for-actual-work) | An operator dashboard that links live work, approvals, artifacts, and usage | Existing UI and local checks. Joined live journey and activity tracker pending |
| [R6](Docs/current/plans/OPERATOR_DELIVERY.md#r6--a-recoverable-project-and-worker) | A clean-target project restore and an inspectable worker recovery | Local rehearsals retained. Selected clean-host and deployed recovery proof pending |
| [R7](Docs/current/plans/OPERATOR_DELIVERY.md#r7--one-reviewable-improvement-from-real-operator-use) | One reviewable improvement from real use, with an approval trail and rehearsed reversal | Local lifecycle evidence retained. Live operator journey pending |

Use the [phase walkthroughs](Docs/current/plans/OPERATOR_DELIVERY.md) for
operator steps, acceptance checks, upstream choices, and the agent handoff.
Use the [implementation index](Docs/current/AIAT_IMPLEMENTATION_INDEX.md)
for evidence already retained, the [existing milestone detail](#4-milestones)
for dependencies and exit criteria, and the
[release ledger](mas/docs/AIAT_CURRENT_RELEASE_LEDGER.md) for release status.

Historical research inputs, including
[`Docs/archive/deep-research-report.md`](Docs/archive/deep-research-report.md),
remain design context only. Exact resource terms and notices are maintained in
the [third-party metadata catalogue](mas/docs/provenance/third_party_components.yaml)
and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md); they do not create an
AIAT selection or execution gate.

The canonical OSS architecture, simplification, benchmark, and implementation
plan is [`mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md`](mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md).
It is authoritative for OSS decisions and migration sequencing; the target
programme and release ledger remain authoritative for broader architecture and
release status.

The standalone provider and research documents have been reconciled into the
maintained authority set. The provider-neutral PM design is represented by
[`Docs/current/FEATURE_INTEGRATIONS_PM_AND_SCM.md`](Docs/current/FEATURE_INTEGRATIONS_PM_AND_SCM.md);
the current PM state is represented by the PM feature and certification ledger,
not the older `Docs/PM_Platform_Integration_Plan.md` or its generated
YouTrack bootstrap artifact. The email-provider topology is represented by
[`Docs/current/FEATURE_IDENTITY_MAIL_AND_CREDENTIALS.md`](Docs/current/FEATURE_IDENTITY_MAIL_AND_CREDENTIALS.md)
and the mail-edge/live-certification records. Historical research and prompt
plans remain linked as design context through the [documentation authority
status](Docs/current/DOCUMENTATION_AUTHORITY_STATUS.md); their Paperclip-first,
licence-gating, legacy sandbox, and stale implementation-status claims do not
override this roadmap.

The maintained [AIAT Implementation Index](Docs/current/AIAT_IMPLEMENTATION_INDEX.md)
is the compact feature-by-feature entry point to implementation status, evidence,
remaining gates, and the next document to open. It complements this roadmap;
it does not replace the detailed feature specifications or release ledger.

The current core migration head is `0047_flow_approval_execution_binding`. The
project-transition notification intent is persisted with project state and
history and drained by a bounded stable-ID dispatcher; specialist worker
runtime references are now persisted per dispatch attempt for restart lookup;
OpenCode and the inactive OpenHands candidate consume those references for
bounded subordinate status observations, while the controller records the
observation without changing canonical run state. Compatible runtime-
reconciliation and cancellation-receipt hooks remain while adapter-specific
termination/result recovery and live evidence are open; live outage/restart
evidence remains an R1 release gate. See the [implementation index](Docs/current/AIAT_IMPLEMENTATION_INDEX.md#current-capability-index)
for the maintained feature/status/evidence map.

The governance-agent plane now has an additive, project-scoped model snapshot
carrier: snapshot-bearing messages are resolved through the TeamRunner
control-plane storage boundary and bound to `AgentBase` for that dispatch.
When TeamRunner has its control-plane storage boundary, model-bearing messages
without a snapshot are now rejected rather than falling back to a configured or
automatic model. Direct AgentBase compatibility fixtures remain explicitly
unbound; this does not merge TeamRunner/AgentBase into `WorkerAdapter`.

## Current integrated baseline — 2026-10-02

AIAT is closing the reviewed OpenHands certification cycle and beginning a new
Integrated Development & System Testing phase. This is a development-phase
transition, not a release declaration: unresolved P0 integrity, host,
security/scanner, live-evidence, and operator-approval gates remain release
carryovers, and the global decision remains **NO-RELEASE**.

| Area | Current state |
| --- | --- |
| Integration baseline | Kata canonical `vm_isolated` architecture, host bootstrap, runtime registration, and live gVisor/Kata evidence are committed at `570083dc`. The canonical OSS audit remains frozen to its separate audited SHA, and the reviewed OpenHands tip is `15d2c1a874a2748548338066782b89561353de2e`. |
| Static release ledger | The current tree reports **61 active pass + 3 not-in-scope = 64 checks**, with 0 failures/blocked checks and 2 pending evidence items; the checker still returns `NO-RELEASE` because release evidence remains pending and native/provider/operator gates are open. |
| OpenHands | v1.43.0 remains an inactive/certifying candidate. Exact source/image pins and provider-route evidence are retained; real file editing and passing tests are proven, but successful live terminal worker completion is not. The latest classification is `BLOCKED_EXECUTION_COMPLETION` with the final model turn unresolved historically. |
| OpenCode | Current default and unchanged. OpenHands remains a subordinate candidate and has not been activated. |
| Provider route | Groq provider validation, baseline discovery, LiteLLM routing, and OpenHands infrastructure passed in the latest retained provider-backed run; credentials remain operator-owned and are not documented here. |
| Scanner | Exact OpenCode v1.18.21 r4 review has 383 current primary findings, 7 same-source Semgrep carry-forward findings, 119 normalized CI supplements, and 4 Bun-transpiled Semgrep records (513 active review records, not unique vulnerabilities). All three AIAT-serving TypeScript paths scanned without parser errors; four path-join candidates at three locations remain open. One parser error remains on non-AIAT-serving LSP source; six review rows remain open and the technical gate remains blocked. |

### Current WSL development-host result — 2026-10-02

The host-bootstrap workflow has now provisioned the dedicated AIAT WSL2 Docker
daemon and completed the local development path. This is separate from the
native-Linux release boundary.

| Area | Current result |
| --- | --- |
| Development status | **`DEV_READY`** — the dedicated AIAT Compose stack and authenticated `/health`, `/projects`, and `/capabilities/workers` routes are healthy; source/live migration head remains `0047_flow_approval_execution_binding`. The independent orchestrator network probe passes 4/4 required Redis/Postgres/PgBouncer/tool-service TCP checks. The live runner matrix is incomplete because all 11 team-runner containers are stopped while provider dispatch is unauthorized. Secret-safe details are retained in [`mas/docs/provenance/dev_host_readiness.json`](mas/docs/provenance/dev_host_readiness.json), [`mas/docs/provenance/local_compose_connectivity_evidence.json`](mas/docs/provenance/local_compose_connectivity_evidence.json), and [`mas/docs/provenance/network_boundary_live_current.json`](mas/docs/provenance/network_boundary_live_current.json). |
| Docker/gVisor | Dedicated `aiat-wsl` Docker context; separate daemon/data root from Docker Desktop `default`. `runsc` is registered and digest-pinned gVisor smoke passes. The original service TCP timeouts were broken east-west forwarding on `mas_internal`, cleared by recreating only the AIAT bridge without deleting volumes; Docker Desktop `default` caused separate host-port collisions. The exact privileged forwarding rule was not inspectable. |
| Sandbox policy | `trusted → runc`, `sandboxed → runsc`, `vm_isolated → Kata`; old `standard`/`restricted`/`gvisor`/`firecracker` values remain read-compatible aliases. Required classes fail closed; no runc downgrade is allowed. |
| Kata | **`AVAILABLE` for local development** — pinned Kata runtime-rs 4.2.0 with QEMU is registered in the dedicated WSL Docker daemon and the bounded guest smoke proves a distinct guest kernel. Native-Linux release certification remains pending. |
| Runner boundary | The retained 2026-10-01 11-runner certificate passes 44/44 approved gateways, 66/66 protected/external denials, and 11/11 storage-health probes. The 2026-10-02 re-probe did not run these checks because all 11 runner containers were stopped; no current boundary PASS is inferred. |
| Dashboard | Safe local Playwright run: 105 passed, 2 skipped, 0 failed, including one disposable project workspace create/detail path with exact-name cleanup. CEO chat, hiring, and live flow mutation specs remain excluded while provider dispatch is unauthorized. Light/dark tokens pass across 20 operator routes. |

The current policy is also format- and host-capability-aware: certified WASM
artifacts may use Wasmtime; untrusted OCI/Linux work prefers Kata when local
KVM/Kata evidence is available and otherwise uses compatible gVisor/runsc;
hostile or VM-required work uses Kata or an explicitly advertised remote VM and
is unschedulable when neither is available. Worker manifests request only
`vm_isolated`, never a Kata VMM name. This is implemented by the centralized
`mas_core.execution_policy` resolver and additive host metadata, without a new
execution backend abstraction.
| Database | Source and live local Compose database are at `0047_flow_approval_execution_binding`; the migration was applied through the normal Alembic path. |
| Release status | **`RELEASE_CERTIFICATION_PENDING`** — WSL2 development evidence is not native-Linux release evidence. Native host, provider, deployment, operator, and other selected release gates remain separate. |

The repeatable operator entry point is
[`mas/scripts/bootstrap-dev-host.sh`](mas/scripts/bootstrap-dev-host.sh). It
installs/configures only the host components needed by this WSL profile and
does not expose the Docker socket to AIAT workers.

### Next integrated development/testing priorities

- Exercise end-to-end user flows, control-plane integration, worker and
  department orchestration, and project/task lifecycle transitions.
- Expand workflow/flow-builder, dashboard/UI, Playwright user-simulation,
  failure/recovery, permissions/approval, identity/credentials, and
  storage/recovery coverage with bounded evidence.
- Profile model/worker interoperability, resource use, audit correctness, and
  deployment readiness while keeping external runtimes behind AIAT authority.
- Track remaining P0 release blockers separately; keep the OpenHands candidate
  frozen until a future deliberate certification decision and steward review.

## Historical P0 snapshot (retained)

| Phase | State | Evidence-backed status |
| --- | --- | --- |
| R0 — documentation authority | complete | Canonical target, thirteen feature documents, three plans, root navigation, the tracked `mas/uv.lock`, and the personal/internal metadata-only policy are present. Both the current workspace and a clean Git archive pass `check_docs_index.py`; regression coverage asserts the thirteen-feature/three-plan authority set (`0dbfdb7`), and concrete licence identifiers are kept in metadata surfaces by the scope guard (`dee1a7e`). |
| R1 — P0 release integrity | in progress | Static ledger remains 61 active pass + 3 not-in-scope across 64 checks, with 2 pending evidence items. The 2026-10-02 authenticated local Compose ledger reports 80 pass, 1 fail, 3 blocked, and 5 not-in-scope across 89 checks; the failure is the live network matrix because all 11 runners are stopped and no per-runner probes ran. API health/project/worker inventory routes return 200; source/live migration heads are both `0047_flow_approval_execution_binding`. Native-Linux, production image provenance, unresolved OpenCode findings/coverage, provider/operator evidence, independent-host recovery, and worker canary/rollback remain open. |
| R2–R5 — P1 default programme completion | preparatory implementation | Core control-plane, worker, flow, evidence, identity, provider, executive, SDK, and dashboard contracts remain implemented and statically tested. The safe local dashboard suite passes 105/107 (2 skipped), including a light/dark token sweep across 20 operator routes and one disposable project workspace create/detail path with cleanup; CEO chat/hiring/flow mutation paths remain excluded because of provider-dispatch risk. Dashboard lint, typecheck, build, and auth tests pass. Native-Linux visual parity and full project/model-backed worker paths remain open. |

The current `check_release_ledger.py --json` static invocation reports 61
active passing checks plus 3 not-in-scope checks (64 total); no failures or
blocked checks remain in the static profile. Pending evidence and the dirty
worktree keep the global decision at `NO-RELEASE`.

The latest authenticated local Compose live sweep at
`2026-09-19T22:39:32Z` reports 74 pass, 0 fail, 10 blocked, and 5 not-in-scope
checks across 89 total, with four pending evidence items. At that time, the source
and live local database were both at `0045_worker_tool_effects`. Active blockers remain
native-host/environment, trace/observability credentials or endpoint
availability, deployment-image provenance, SLO/worker-reconciliation/runtime-
catalog reachability, and pending operator evidence. Firecracker is superseded,
self-improvement is deferred, and the maintained default Cloudflare/Resend
email identity path is `PASS_FOR_DEFAULT_SCOPE`; none of those are active
blockers. The global decision remains **NO-RELEASE** and the development host
is independently `DEV_READY`.

The exact candidate commit `61f7d49b905a109a154f961e147f783016792218` was
also evaluated from a fresh Git clone: the clone was clean and its static
ledger passed 63/63 with no failures. Scalar evidence is retained at
[`release_ledger_clean_candidate_static.json`](mas/docs/provenance/release_ledger_clean_candidate_static.json).
The read-only `check_clean_candidate_release.py --candidate-sha <sha> --json`
validator confirms an explicitly pinned candidate SHA and retention boundary;
it reports the development checkout's dirty state separately.
This isolates protected/operator-owned dirty files from candidate evidence but
does not close the native, live-provider, pending-evidence, or activation gates.
The follow-up evidence-only commits `a8ff763`, `7dc416b`, and `7a4d354` keep that
certificate pinned to the exact candidate SHA while the branch advances; the
validator intentionally blocks an unpinned/current-HEAD invocation instead of
silently treating a later documentation or evidence commit as the certified
candidate. Cleanup hardening `8d46bc9`, exact LiteLLM release-tag verification
`633e728`, and narrow scan-blocker classification `498aba0` are repository-local
certification changes and remain
separate from the clean-candidate certificate until a new exact candidate SHA
is deliberately frozen.

The retained native Ubuntu gVisor certificate
[`native_gvisor_certification_live.json`](mas/docs/provenance/native_gvisor_certification_live.json)
from workflow run `32541110299` passes native Linux, `runsc` registration,
digest-pinned smoke, sandbox, cleanup, and zero-residue checks. This closes the
default gVisor runtime-evidence slice; the separate WSL/native release-host
preflight, deployment image evidence, and other native release checks remain
open and keep the global decision at `NO-RELEASE`.
The native workflow hardening in `d012ab9` now rejects mutable smoke/hello
image references and verifies the exact checked-out candidate SHA before any
gVisor probe.

The scalar MinIO/SeaweedFS resource profile is complete; any remaining
"resource profiling" reference below means production resource budgets and
native-host portability, which are separate evidence gates.

The current operator/external-state boundary is recorded in the [P0
release-scope and external-prerequisite matrix](Docs/current/P0_RELEASE_SCOPE_MATRIX.md).
The sandbox policy now has three classes: `trusted` uses runc for AIAT-owned
code, `sandboxed` uses the default gVisor runtime for external workers, and
`vm_isolated` uses Kata on a certified VM-capable host. Legacy `gvisor` and
`firecracker` profile names are accepted as aliases; direct Firecracker is no
longer a fourth AIAT policy tier and may remain only as a compatibility or Kata
host-VMM path. External workers fail closed rather than falling back to runc.
The current WSL2 development environment has a Kata runtime-rs/QEMU path
certified for local development, so `vm_isolated` is available locally and
remains fail-closed on hosts that do not pass the guest smoke. Native-Linux
release certification remains separate. Provider-managed KMS/SSE remains required; the default
Cloudflare/Resend email identity path is live-certified, while optional mail
profiles and broader outage/restore evidence remain separate. Live
self-improvement is deferred for the current internal release.
Security findings and the protected memory-file state remain required operator
decisions. No identical live audit is required until a prerequisite materially
changes; the global decision remains `NO-RELEASE`.

The inactive OpenHands v1.43.0 candidate now has a repository-local,
manual-only certification path: exact LiteLLM/OmniRoute pins, fixed internal
gateway routing, run-scoped secrets/profile/MCP lifecycle, explicit provider
absence and execution-failure classification, controller-attested single-use
certification authorization with a bounded TTL, MCP pre-clean/readback,
cleanup fail-closed handling, a fail-closed 20-gate matrix, deterministic
coding-task fixture, fail-closed post-run test/diff/artifact verification, and
offline lifecycle/security/cleanup evidence. The
workflow hardening commits `d012ab9` and `1154a5f` also require immutable
native smoke-image inputs, bind the checked-out candidate SHA, and keep
certification failure evidence scalar-only without retaining container logs;
`188b747` makes the isolated deterministic preflight suite mandatory for
dispatch readiness. `9184d56` now gates every expensive certification stage on
both provider and candidate preflight readiness and records configuration
blockers independently; `3e57123` preserves gateway health/route failure
classes; `593475b` prevents a partial live wave from reporting PASS; and
`6718d9b` statically enforces the native Ubuntu runner and exact OpenHands
source commit. Follow-up commits `9f38be3`, `6d30e54`, `4fa9d89`, `eefa78f`,
`d4eeba8`, `ace19a2`, and `d21b4d7` add exact disposable-network topology
assertions, timeout/cleanup normalization, candidate-worker authorization
binding, the governed transport factory, bounded candidate budgets, strict
MCP cleanup/read-back, and working-directory-independent interface evidence
resolution. `2d44d10` broadens the offline dispatch suite; future steward
registration uses a separate read-only artifact preflight so a mismatched or
incomplete GitHub result cannot be attached to this candidate. `7b2e60d` and
`2d3ee8f` extend and record the cleanup assertion for the disposable workspace
and tool image; `0d821bd` adds immutable image-platform verification, exact
task-prompt wiring without payload retention, and the neutral comparison
record. `732ab3d` now requires the live wrapper to re-run the fixed task test,
verify the exact workspace diff and returned artifact set, and scan transient
events for secret disclosure; `2c1b976` records those semantics in the
maintained candidate/release status documents.
`7bc9f63` wires bounded live pause/resume, interrupt, and timeout probes,
requires a real remote running-to-paused transition, scans lifecycle events
for secret disclosure, and limits deferred MCP cleanup to certification-mode
adapters. The follow-up group (`88eeb6d`, `55930ad`, `3e31206`, `b25abb3`,
`fd50dc9`, `784ce47`, `fbbb63c`, and `4223507`) validates exact gateway
network aliases, pins and preflights the governed MCP key, gates every
expensive stage on provider/gateway/runtime readiness, classifies startup and
route failures, scans workspace evidence for secret canaries, emits an
explicit fail-closed summary, and publishes runtime materialization readiness
to downstream steps. This historical preparation predates the later retained
provider-backed runs; it does not describe a current operator action. Those
runs proved the provider route and infrastructure boundaries, but not live
OpenHands terminal completion. This does not replace OpenCode, activate
OpenHands, or advance the global release decision.

The latest repository-local continuation is now `4b9ae29`. `4890aaa` verifies
the exact LiteLLM/OmniRoute release-tag dereferences and source archive hashes;
`82f053e` validates the retained JSON evidence tree and refuses sensitive
retention flags or incomplete gate sets; `3b264d4` rejects non-loopback or
laptop/host-bound gateway targets; and `c7b8460` records run-scoped profile
disposal through Agent Server container absence. These are static/fixture
hardening changes only. No provider call or live lifecycle result is claimed,
OpenHands remains inactive, and the global `NO-RELEASE` decision is unchanged.
`4b9ae29` additionally records disposable-network startup status, gates
dependent stages on network readiness, and classifies a failed Docker network
create as `FAILED_INFRASTRUCTURE`.
`cedcee2` retains scalar startup failure classes for OmniRoute, LiteLLM,
tool-service, and Agent Server, and adds a regression check for shell syntax in
every workflow `run` block.

The current OpenHands continuation tip is `1c4a426`. `cc48cca` keeps the
LiteLLM/OmniRoute `auto/coding` evidence path independent of the exact
`groq/openai/gpt-oss-120b` baseline, `a2c886e` hardens gate-status wiring,
`a39788a` expands evidence-retention fail-closed checks, and `2d70711`
refreshes the candidate-freeze documentation. `a377dab` records bounded
single-provider attribution for a successful auto-route response without
retaining credentials, connection identifiers, or model payloads. `1c4a426`
also preserves explicit blocked outputs when Agent Server health never
becomes ready. These are
repository-local certification hardening changes only; OpenHands remains
inactive, OpenCode remains the default, and the global `NO-RELEASE` decision
is unchanged.

The latest bounded P1 implementation slice (`60839f4`) stabilizes the
Governance and Projects dashboard refresh callbacks and last-known-state refs.
Dashboard lint, typecheck, and production build pass, and the production-server
source-built Governance/Projects suites pass 7/7. Source-dev and existing
Compose seven-test attempts that received no fixture-backed data are classified
`TEST-HARNESS/EXECUTION INVALID`, excluded from release evidence, and do not
change the P0 ledger or the global `NO-RELEASE` decision.

The next P0 harness slice (`38a8ab7`) adds `check_release_ledger.py
--live --compose-local`, which supplies published loopback endpoints to host-side
live children and preserves explicit endpoint overrides. The refreshed scalar
sweep (`5f0c611`) at `2026-08-21T17:42:45Z` against the current revision records
79/85 pass, 0 fail, and 6 blocked with four pending items; it is retained at
[`release_ledger_live_compose_local_current.json`](mas/docs/provenance/release_ledger_live_compose_local_current.json).
The global release decision remains `NO-RELEASE`.

The first 2026-08-21 aggregate briefly reported `network_boundary:live` as a
failure because `team-dept-devops` returned a transient control-plane storage
health failure. The immediate narrow network-boundary rerun passed all eleven
containers, the focused regression suite passed, and the broader ledger rerun
returned to zero failures. That attempt is retained only as scalar
infrastructure/environment classification in the live summary, not as a
provider or release-gate failure.

The latest configured Compose release aggregation (`2026-08-18T23:57:08Z`,
revision `296d89b`, evidence refresh `f6063e0`) remains 76 pass/0 fail/5 blocked across 81 checks with
four pending evidence items and `NO-RELEASE`. The same revision fixes shared-
database harness selection for the local worker execution/recovery wave:
fixture labels and deterministic priorities make host-execution, multi-host,
host-fencing, lease, and queued-run loss certificates reproducible with
payload-free, zero-residue evidence. Independent hosts, gVisor/Firecracker,
provider outage, clean-host, and disaster-recovery gates remain open.

The documentation-index/release-ledger verifier repair (`e4a6dbf`) now uses
lexical link normalization instead of dereferencing every repository symlink.
The maintained documentation check completes with 13 feature documents, 3
plans, 22 checked documents, and no errors; the static ledger refresh at
`2026-08-19T00:36:44Z` is 59/59 pass with `NO-RELEASE`. Follow-up
`aa7d2b2` registers the bounded object-store lifecycle and trace-retention
execution checks; the scalar summary is retained at
[`mas/docs/provenance/release_ledger_static_current.json`](mas/docs/provenance/release_ledger_static_current.json).
This changes verifier coverage only and does not waive live release gates.

The optional Microsoft Agent Framework profile was freshly installed and
re-certified in an operator-owned `.venv-maf` (`9bde609`): MAF `1.13.0` with
MCP `1.29.0` imports, completes the bounded fake-client adapter probe, and
verifies health/shutdown with no provider calls or mutation. The production
workspace remains intentionally on MCP `1.23.3`, so default-profile/provider
activation is still blocked and this refresh advances only the isolated
profile evidence.

The native-host preflight was rerun at `2026-08-21T17:38:47Z` against revision
`2dbad30` and remains blocked by the WSL2 host
identity, unavailable `runsc`, missing deployment-supplied immutable image
refs, and the two protected dirty memory files. The native
contract/regression slice passes; native-Linux network, sandbox, image/SBOM,
recovery, and provider evidence still require an operator-owned release host.

The local image SBOM follow-up (`662fb65`) now records scalar CycloneDX 1.4
observations for all ten locally pinned images (2,430 components total) at
[`mas/docs/provenance/image_sbom_local_observation.json`](mas/docs/provenance/image_sbom_local_observation.json).
The observation does not substitute for deployment SBOM artifacts or a
vulnerability scan: Docker Scout requires operator authentication here and no
offline scanner is installed. Source/lock, clean native build, and native-host
image certification therefore remain blocked; licence metadata remains
non-gating.

The security/adversarial-isolation rerun (`2026-08-18T23:26:40Z`) passes the
review-register, scanner-alias, 39-worker sandbox declaration, and 11-runner
WSL2 network checks, with 29 focused regressions green. It does not close the
technical gate: 316 external findings, 54 engine warnings, and one open
operator review remain, while native `runsc`/host smoke evidence is unavailable.

The exact pinned OpenCode scan was reproduced at `fc0b9e9` against commit
`10c894bdeef3618f5666fb506ef7f9491bb964d8` with Semgrep 1.168.0. The scalar
certificate is [`mas/docs/provenance/security_scan_reproduction_local.json`](mas/docs/provenance/security_scan_reproduction_local.json);
it records 316 findings and 55 parser/engine errors without retaining source
or raw findings. The follow-up checker contract (`0ddbcc8`) now requires this
exact-source certificate, source commit, finding count, parser-error count, and
retention boundary before the review register can pass. AIAT-side
workspace/grant/sandbox boundary regressions pass, but upstream findings remain
blocked pending operator disposition.

The retained pre-certification live-gate probes failed closed at the correct
operator boundary: outbound mail required operator-owned relay credentials plus
a safe recipient, and self-improvement candidate detection required an
explicitly selected signal source/project scope. The default Cloudflare/Resend
email identity path is now live-certified; self-improvement still requires its
operator-selected signal source. Their fixtures and corrected 56-test
mail/self-improvement regression slice pass; the initial identity-test import
miss is excluded as harness/configuration invalid.

The ordered continuation sweep at `2026-08-19T01:03:07Z` reruns the native
preflight, AIAT credentials boundary, clean-process/backup restore, gVisor and
Firecracker readiness, image identity/SBOM requirement, runtime/model live
probes, outbound mail, self-improvement, and security review checks. Static
contracts and focused regression suites pass; live results remain blocked only
by the documented host, runtime, artifact, credential, or operator-selection
prerequisites. The follow-up sweep at `2026-08-19T01:56:47Z` against
`7860b14` preserves those classifications: native Linux/runsc/image-ref,
gVisor, provider-KMS, three-endpoint backup/restore, runtime/model/steward,
mail, self-improvement, and unresolved security-review gates remain blocked
without new provider or payload evidence. The static release ledger remains
59/59 with `NO-RELEASE`.

The next ordered sweep at `2026-08-19T02:21:17Z` against `9542c58` preserves
the same boundaries. Native certification remains blocked by WSL2, missing
`runsc`, protected dirty paths, and missing immutable deployment image refs;
the KMS probe is blocked by missing credentials-evidence configuration; the
three-endpoint backup/restore probe is blocked by missing endpoint credentials;
image provenance is blocked by missing deployment refs; and the security
review register passes structurally while its technical gate remains blocked
by the 316 findings and 55 scanner/parser errors. These are respectively
environment, harness/configuration, and operator-review blockers, not provider
functional or provider-resource failures. The static ledger remains 59/59
and `NO-RELEASE`.

The complete unconfigured `--live` aggregate at `2026-08-19T02:24:05Z`
against `b001c60` reports 67 passes, zero failures, 14 externally blocked
checks, and four pending evidence items out of 81. The corrected MinIO/
SeaweedFS resource, multipart, and provider-process outage certificates remain
passes; the blocked checks are native-host/runsc, image-ref, gVisor/Firecracker,
runtime/model, KMS/backup configuration, mail, self-improvement, and security
review prerequisites. The protected memory files keep the tree dirty, so the
aggregate decision remains `NO-RELEASE`.

A fresh unconfigured `--live --json` aggregate at `2026-08-19T04:47:35Z`
against revision `57504a7` records 71 passes, zero failures, 14 externally
blocked checks, and four pending evidence items out of 85. The lifecycle,
retention-execution, encrypted-backup, and clean-process-restore rows pass
statically; live blockers remain native host/runtime/image prerequisites,
missing orchestrator configuration, relay/source selection, and the open
security review. The aggregate is scalar-only and retains no payloads,
credentials, logs, or disposable state; it remains descriptive with
`NO-RELEASE`.

The supported repository regression suite also passes after `dc8a19e`
reconciled stale contract expectations with the current implementation: the
canonical storage metadata includes the worker-host tables and the generated
OpenAPI/SDK surfaces are verified at 137 schemas/models and 271 operations.
This repairs test-contract drift only; it does not advance any blocked live
release gate or change the `NO-RELEASE` decision.

The mail-boundary regression slice is also reconciled: `3edff39` fixes the
JMAP relay-verifier fixture contract, case-safe SMTP traceback provenance, and
unprivileged security-artifact test modelling; the mail-edge suite passes
11/11 and the SMTP-gateway suite passes. `35e52e1` records that verification;
the bounded default Cloudflare/Resend email identity certification is recorded
in `Docs/AIAT_Email_Identity_Live_Certification.md`, while optional-profile and
broader provider outage/restore evidence remain separate operator gates.
| R6–R7 — P2 scale and guarded autonomy | partial | Local MinIO conformance and same-provider backup/restore pass; restore copies now fail closed on non-empty target prefixes (`93bf755`); a bounded local `time_now` run now proves project-usage plus `tool_service` native trace read-back; the payload-free `aiat.mail-edge-observation.v1` normalizer, coverage evaluator, and fail-closed checker are implemented in `85369fe`; identity-service migration `0003_mail_edge_observations`, signed delegated webhook persistence, event-ID conflict handling, and scalar dashboard/trace/SLO projection are implemented in `cfafe38`; the Resend/Svix raw-body verifier and provider-facing ingress route are implemented in `2d21a2f`, with projected provider-span classification in `29d4da5`, optional signed identity dashboard read-back in `074ef8a`, and local ASGI ingress certificates for in-memory and rebuilt Compose Postgres profiles in `aab6285` and `2d04b30`; the deterministic worker↔mail-edge evidence join and certificate are implemented in `1d8aed5`; the real worker controller/native adapter now has a local Postgres durability, connection-reopen, payload-free trace, and scoped-cleanup certificate in `acd3f06`; bounded trace incident summary/checker in `c357fdf`, and the operator API/generated-contract/dashboard `/logs?trace_id=…` deep link in `b4b7cef`; authenticated self-improvement lifecycle persistence, revision/CAS actions, typed references, and bounded outcomes are committed in `64218ab`, and the complete bounded lifecycle now has a local Compose Postgres certificate for six technical gates, stale-write rejection, human approval, five artifact read-backs, exact rollback, durable outcome/history, and scoped cleanup in `10983c8`; the durable host registry/reservation/scheduler chain now has local Compose certificates through `d9917f8`, durable Worker Run host assignment is certified by `08f1610e`, the committed-binding local native host executor is certified by `73c0bda`, selected Model Profile resolution/snapshot propagation plus pre-claim snapshot consistency are certified by `6cef1b` and `9a7db70`, and the bounded AIAT gateway worker adapter fixture plus manifest/catalogue/reconciliation registration, lifecycle/input hardening, loopback HTTP client-boundary/retry certificate, local worker/mail-edge composition, gateway failure classification, bounded host-executor composition, and host-boundary failure settlement are certified by `080ee18`, `f6baebc`, `cec1e4c`, `cbbfe56`, `6ebb12c`, `b2ae516`, `38c99f4`, and `2abc02a`; `0e0a76f` now certifies the raw-provider Resend/Svix composition and durable provider-message worker/trace correlation through both Postgres stores; `17f6547` plus retained live evidence [`gateway_worker_provider_mail_edge_live.json`](mas/docs/provenance/gateway_worker_provider_mail_edge_live.json) now certify one selected live worker/provider call, durable dual-Postgres reopen, raw-ingress delivered/bounced read-back, payload-free coverage, and cleanup; `1679341`/`9c7e76d` now certify local durable provider-shaped retry with two adapter attempts, raw-ingress replay/conflict/tamper checks, independent reopen, payload-free projection, and zero-row cleanup in [`gateway_worker_mail_edge_provider_recovery_postgres_evidence.json`](mas/docs/provenance/gateway_worker_mail_edge_provider_recovery_postgres_evidence.json); `cec6558`/`520c6bf` now certify local process-isolated worker execution with two distinct child processes, durable reopen, payload-free trace coverage, and zero-row cleanup in [`worker_independent_process_execution_postgres_evidence.json`](mas/docs/provenance/worker_independent_process_execution_postgres_evidence.json); `6794b9f` now certifies the bounded 1 MiB/8 MiB concurrent object-store benchmark wave across local MinIO/SeaweedFS; `a2f35de` now certifies bounded 5 MiB-part multipart upload/read-back/abort/cleanup across the same endpoints; provider-diverse migration, provider-backed encrypted/clean-host recovery, external provider callback/delivery/outage recovery, independent deployed-host loss/split-brain, resource profiling, gVisor, Firecracker, optional memory services, and live self-improvement worker/provider/control-plane evidence remain later work. |

The current bounded resource-profile wave (`3791b3f`/`c90fc13`) supersedes the
earlier R6 snapshot's “resource profiling” wording: both MinIO and SeaweedFS
pass eight 1 MiB/8 MiB checksum cases at concurrency four with identical
procfs RSS/wall/CPU sampling and zero cleanup, and the same reserved namespace
passes multipart upload/read-back/abort. The corrected provider-process
outage/recovery wave (`d92b3dc`/`407a4f9`) then passes the identical 64 KiB/1 MiB
checksum workload for both providers across a real stop/restart boundary with
zero object, container, helper, and disposable-volume residue. Production
resource budgets, portability, provider-managed KMS, clean-host, and
disaster-recovery evidence remain open. The release ledger now validates the
multipart/resource/outage certificates as retained live evidence through the
registered scalar paths, without retaining payloads, credentials, logs, or
disposable state. The live AIAT credentials-manager
certificate (`12ba7c7`/`1808a15`, scalar refresh `5da200f`) separately passes
ciphertext-at-rest,
metadata redaction, policy/approval/rate-limit enforcement, server-side
resolution, audit persistence, and zero fixture residue against Compose
Postgres (refreshed 2026-08-21T17:49:10Z, evidence `4c6f400`). It advances the
AIAT-owned secret-management boundary only; no
provider-managed KMS/SSE endpoint is configured or inferred.

The next executable storage slice is now implemented in `7f1a3c1`: the
`aiat.object-store-lifecycle.v1` contract compares scalar provider inventory
with canonical AIAT references, classifies orphan/expired candidates, retains
size drift, protects content-addressed legal holds, and requires unchanged
inventory plus explicit confirmation before garbage collection. Its fixture
verifies the retained set after deletion and zero disposable residue in
[`mas/docs/provenance/object_store_lifecycle_contract.json`](mas/docs/provenance/object_store_lifecycle_contract.json).
This advances the local lifecycle boundary only; provider retention authority,
live garbage collection, retention parity, clean-host, and disaster-recovery
remain open.

The release-inventory follow-up (`aa7d2b2`) executes both the object-store
lifecycle fixture and the trace-retention execution/project-scope fixture as
machine-readable recovery checks; `57504a7` adds the encrypted-envelope and
fresh-process restore prerequisites with scalar-only summaries. The current
static aggregation is 63/63 pass, while live hold authority, provider
retention parity, erasure, provider-managed KMS, clean-host, and disaster-
recovery gates remain separate.

The storage phase now also has a bounded same-provider provider-pair certificate
(`351444a`/`f385bd7`): two local MinIO endpoints pass checksum dual-write,
adapter-boundary primary-loss rejection, secondary-only clean restore, and
zero cleanup. Provider-diverse migration, actual provider outage, KMS,
clean-host, and disaster-recovery evidence remain later gates.

The optional memory/workflow phase now has a disabled-by-default static
candidate contract (`2760c7a`/`5d62ca6`) for Letta, Qdrant, and Temporal, plus
bounded injected-backend Qdrant/Temporal adapters (`0f1db19`). The adapters
require exact versions, opaque project namespaces, bounded inputs, and
scalar-only results; they do not import, enable, or contact optional services.
The Letta shell's unavailable/error output is now payload-free and scalar-only
(`7052d33`). The contract
declares AIAT authority, project-scoped bounded data, measurable-value
baselines, outage/degraded modes, backup/restore, and removal/rollback checks;
no candidate is enabled, selected, contacted, or treated as a release gate.
Live value and recovery evidence remains open.

The provider-diverse follow-up (`f52fde6`) exercises the same boundary between
Compose MinIO and disposable SeaweedFS 4.42, and runs the bounded benchmark at
1/32/4096-byte payload sizes on both endpoints. The pair and all six benchmark
cases pass checksum read-back and scoped cleanup. This is operator-observed
endpoint/comparison evidence only; provider durability/custody, KMS, actual
outage, clean-host/disaster recovery, and migration
cutover remain later gates. Commit `6794b9f` adds a separate bounded advanced
wave at 1 MiB/8 MiB with four concurrent cases per size on both endpoints;
sixteen cases pass checksum read-back and cleanup, retained at
[`object_store_benchmark_advanced_provider_diverse_evidence.json`](mas/docs/provenance/object_store_benchmark_advanced_provider_diverse_evidence.json).
This closes only the bounded large-object/concurrency comparison; the scalar
resource profile is checked separately, while production resource budgets,
portability, outage, provider-managed encryption/KMS, clean-host, and
disaster-recovery gates remain open.

Commit `a2f35de` adds the bounded multipart adapter boundary and checker. Both
local MinIO and disposable SeaweedFS pass 8 MiB and 16 MiB payloads with 5 MiB
parts, checksum read-back, explicit abort-without-object, and zero cleanup;
scalar evidence is retained at
[`mas/docs/provenance/object_store_multipart_provider_diverse_evidence.json`](mas/docs/provenance/object_store_multipart_provider_diverse_evidence.json).
The scalar resource profile is checked separately; production resource
budgets/portability, outage, provider-managed encryption/KMS, clean-host,
disaster-recovery, and migration-cutover gates remain open.

The heterogeneous verified-copy follow-up (`6f5b5b8`) inventories three
reserved MinIO objects, copies them to SeaweedFS with matching checksums/sizes,
preserves the source until explicit cleanup, and leaves both prefixes empty.
This is parity evidence only; retention parity, outage, clean-host/disaster
recovery, and migration cutover/rollback remain later gates.

The guarded migration rehearsal (`ecbef00`) now runs the AIAT-owned migration
workflow across the same disposable MinIO/SeaweedFS topology. It requires a
reserved `aiat-migration-live-*` project, explicit fixture seeding, and human
confirmation for both cutover and rollback; three-object inventory,
checksum/read-back copy, one dual write, `CUTOVER` → `ROLLED_BACK` history, and
scoped cleanup pass with zero remaining objects. Evidence is retained at
[`mas/docs/provenance/object_store_migration_provider_diverse_evidence.json`](mas/docs/provenance/object_store_migration_provider_diverse_evidence.json).
This is a reversible workflow rehearsal only: deployment routing, retention
authority, provider outage, KMS, clean-host, and disaster-recovery evidence
remain later gates.

The current storage benchmark implementation is therefore explicit about its
scope: serial small-object baselines, one bounded larger/concurrent wave, and
one scalar RSS/wall/CPU resource profile are retained as local evidence, while
no provider-selection or production routing decision is implied. The earlier
nonexistent-network-alias attempt is harness/configuration-invalid and is not
part of the provider verdict.

The latest grouped verification through `f3d4e7b` (including the bounded
same-host recovery soak from `424805c` and synchronized documentation group
`06393d1`, the object-store provider-pair implementation/evidence/docs groups
`351444a`/`f385bd7`/`3833631`, the provider-diverse storage evidence/docs group
`f52fde6`, the verified-copy evidence/docs group `6f5b5b8`, the guarded live
migration implementation/evidence/docs groups `ecbef00`/`c086a91`, the
boundary-compatibility fix `d9cc04e`, the bounded benchmark implementation
`6794b9f`, advanced evidence/docs group `d0e4d19`, multipart implementation
`a2f35de`, multipart evidence/docs group `d39adce`/`e804424`, the status-doc
refresh `a19aff1`, and the refreshed release ledger `f3d4e7b`; based
on the workflow-control fixture extension, the durable local
Postgres flow-instance recovery
certificate, the bounded multi-host duplicate-effect/replay certificate, the
complete local governed run-version pin certificate, the local durable
provider-shaped gateway retry certificate, the maintained feature/plan/status
docs, the encrypted backup envelope and fresh-process restore evidence, the
guarded live migration rehearsal, and the existing network/sandbox evidence;
current ledger snapshot [`f3d4e7b`](mas/docs/AIAT_CURRENT_RELEASE_LEDGER.md),
2026-08-18T14:08:29Z) recorded
the historical static release ledger at 52/52 pass and the
historical unconfigured local aggregate at 55 pass, 0 fail, 16 blocked, and 4 pending with
`NO-RELEASE`. It confirms the protocol, documentation-index, provenance,
image-inventory, and host-restart-boundary checks. The native release-host,
durable worker, sandbox, pending security review, deployment image artifacts,
and clean-worktree gates remain open. The workflow-control fixture extension
(`9972b3b`) now also covers deterministic cancellation, review-circuit
escalation, node timeout, and invalid-transition rejection; native/live
transition history and cold recovery remain open. The local durable recovery
certificate also verifies superseded retry history, flow-switch context
preservation, cancelled-instance retry, connection-reopen read-back, and
scoped cleanup. The multi-host extension (`d45e4dd`) adds a local race
certificate for one rejected duplicate claim, exactly two adapter dispatches,
and terminal/alternate-ID replay without redispatch. The version extension
(`7c1ef74`) adds model-profile/snapshot pins and complete local governed
version read-back. The gateway recovery extension (`1679341`, `9c7e76d`)
adds two-attempt local provider-shaped retry with dual-Postgres reopen,
raw-ingress replay/conflict/tamper checks, payload-free projection, and
cleanup. The process-boundary extension (`cec6558`, `520c6bf`) launches two
separate Python child processes that settle separate durable bindings, then
verifies distinct process IDs, reopen, payload-free traces, and cleanup;
independent deployed-host loss/split-brain, external provider/outage, sandbox,
and live dispatch coverage remain separate gates.

The same-host recovery soak is deliberately additive evidence: three separate
child processes repeat the production host-loss/requeue/reassignment checker
against local Compose Postgres, with durable reopen, scalar-only projection,
and zero fixture rows per iteration. It does not close independent deployed
host loss/split-brain, provider outage, sandbox, deployment load/chaos, or
disaster-recovery gates.

The encrypted object-store group `91504dd` adds the AIAT-owned
`aiat.object-store-encrypted-backup.v1` AES-256-GCM envelope. The local
certificate verifies ciphertext-only backup prefixes, opaque key-ID-only
manifests, authenticated read-back, wrong-key/tamper rejection, clean-target
preflight, and zero-row cleanup. The follow-on groups `b0f27f6` and `59294c0`
add a fresh-process certificate: only ciphertext and scalar manifest metadata
are persisted, a distinct Python process restores through fresh adapters and
the production encrypted-restore helper, and all temporary fixtures are
removed. Provider-managed SSE/KMS, external backend, key custody,
provider-pair, clean-host/disaster-recovery, and outage evidence remain open.

The current resource/release continuation supersedes the older aggregate
snapshot above: `3791b3f`/`bb0fa8f`/`c90fc13` retain the corrected two-provider
resource and multipart wave, `d92b3dc`/`407a4f9` retain the corrected actual
provider-process outage/recovery wave, `12ba7c7`/`1808a15`/`1c1df03` retain the
live AIAT credentials-manager boundary certificate, and the refreshed configured
aggregate at `2026-08-18T23:57:08Z` records 76 pass, 0 fail, 5 blocked, and
4 pending across 81 checks at revision `296d89b`; the retained model-profile
snapshot has complete 93/93 coverage after bounded stale-fixture cleanup, while
the active catalogue now has 92 entries after retired Groq
`llama-3.3-70b-versatile` was removed. It remains `NO-RELEASE`
because native host/image/sandbox/Firecracker, outbound mail, self-improvement,
security review, external KMS, clean-host, disaster-recovery, and clean-worktree
gates remain open.

The preceding grouped verification (`2cb59ef`, based on the image-contract
documentation and live snapshot groups, 2026-08-18) keeps the historical static
release ledger at 52/52 pass and confirms the protocol, documentation-index,
provenance, image-inventory, and host-restart-boundary checks. The selected
live provider certificate is retained, but this does not advance R1 to
release-ready: the native host, durable worker, sandbox, pending security
review, deployment image artifacts, and clean-worktree gates remain open. The
durable selected-model host certificate remains bounded local-gateway evidence
and does not close the live provider or sandbox gates.

The opt-in worker-plane provider boundary `f999695` is now implemented in
[`check_gateway_worker_provider_live.py`](mas/scripts/check_gateway_worker_provider_live.py).
It fail-closes by default, requires an exact model observed in the gateway's
read-only `/v1/models` listing plus explicit operator opt-in, and can make one
bounded completion through the real host executor/controller/adapter path while
retaining only scalar status, usage, and error metadata. The retained live
certificate [`gateway_worker_provider_live.json`](mas/docs/provenance/gateway_worker_provider_live.json)
(`90c3e5d`) records one listed-model check and one successful
`llama-3.3-70b-versatile` completion with `SUCCEEDED` controller settlement and
binding/reservation release. Durable Postgres, independent-host, sandbox,
recovery, and provider mail-edge evidence remain open.

Commit `17f6547` extends the boundary into the durable worker/mail-edge
checker. Its `--live-provider` mode is fail-closed by default, validates the
same exact model listing and operator opt-in, runs through the real gateway
client/controller/Postgres path, redacts generated content before durable
`result_json` persistence, and can combine with `--provider-ingress` for local
durable webhook/bounce read-back. Retained evidence
[`gateway_worker_provider_mail_edge_live.json`](mas/docs/provenance/gateway_worker_provider_mail_edge_live.json)
records one successful configured run with dual-Postgres reopen,
delivered/bounced raw-ingress status, payload-free projection, generated-text
redaction, and zero residual rows. External provider callback/delivery,
provider-backed recovery, and sandbox remain open.

Commit `def4fe9` adds the bounded provider-retry boundary to the same durable
checker. With explicit `--provider-recovery`, it injects one transient `429`
before forwarding exactly one selected-provider completion through the
production `GatewayWorkerAdapter`, retains scalar attempt/retry metadata, and
repeats the dual-Postgres reopen, raw-ingress replay/conflict/tamper,
payload-free redaction, and cleanup checks. The retained
[`gateway_worker_provider_recovery_live.json`](mas/docs/provenance/gateway_worker_provider_recovery_live.json)
certificate records `SUCCEEDED`, two adapter attempts, one forwarded provider
completion, and zero residual rows. This closes only bounded retry-boundary
evidence; provider outage recovery, external callback/delivery confirmation,
independent hosts, gVisor/Firecracker, and broader runtime evidence remain
open.

`00a468d` hardens automatic fallback routing to catch every
`httpx.TransportError`, not only timeout subclasses, and its focused provider
suite proves a connection outage falls through to a sibling model while
arming cooldown state. The `aiat.gateway-provider-recovery.v1` fixture/checker
added by `48b32ef` then proves primary outage → secondary fallback → primary
recovery with cooldown clearance, without external network, worker dispatch,
or durable state. This closes local routing/cooldown evidence only; durable
external-provider outage recovery remains open.

Commit `5ed0a0b` adds the AIAT-owned fail-closed Firecracker launch contract.
`FirecrackerLaunchSpec` validates immutable kernel/rootfs digests, bounded
CPU/memory/PID/disk/output/time limits, read-only rootfs, deny-by-default
egress, opaque secret references, artifact output, and mandatory cleanup;
`FirecrackerAdapter` emits argv only through an explicitly named certified
launcher and never falls back to Docker, runc, or gVisor. Static readiness
passes, while the current host certificate
[`firecracker_worker_pool_readiness.json`](mas/docs/provenance/firecracker_worker_pool_readiness.json)
is blocked because both the certified launcher and Firecracker binary are
unavailable. Real microVM smoke/network, provider, and recovery evidence
remain open.

The follow-on durable composition certificate `fa42284`, extended by
`67f1599`, now runs the same production gateway adapter/controller against the
worker Postgres store and the normalized identity mail-edge store, optionally
drives the signed `/v1/mail-edge/provider-webhook` route, reopens both stores
independently, verifies exact fixture attribution and payload-free
worker/mail-edge correlation, and leaves zero reserved rows after cleanup. It
does not claim raw external-provider callback, external provider delivery,
selected live worker execution, recovery, or sandbox evidence.

The raw-provider follow-up `0e0a76f` adds a second mode to that checker. It
creates a scoped outbound attempt, drives the real Resend/Svix raw-body route,
derives worker/trace scope from the durable provider-message match, and passes
replay/conflict/tamper, reopen, payload-free join, and cleanup checks. This
closes the local provider-facing application boundary, not an external
provider callback, delivery, recovery, selected worker, or sandbox gate.

The R6 host-loss status is now extended by `72e59ec`: the durable host
registry/reservation/scheduler chain has generation fencing and expired-host
recovery evidence through migration `0039_worker_host_fencing`. Commit `73c0bda`
adds the first real local execution edge: a committed worker-plane binding is
admitted, claimed, executed through the native fixture adapter, released, and
read back after a Postgres connection reopen. Multi-host runtime dispatch,
host-pool separation, provider-backed recovery, gVisor, and live Firecracker
operation remain open; the bounded Firecracker launch contract is now explicit
and separately certified at the static/readiness level by `5ed0a0b`.

Commit `f9c717b` now adds the bounded concurrent native slice: two distinct
durable worker-host identities each receive a committed reservation and execute
one queued run concurrently through `WorkerHostExecutor`; both runs retain
payload-free usage/artifact/trace evidence through a Postgres reopen and release
their bindings before scoped cleanup. This is not independent-machine,
selected-model, sandbox, provider, or host-loss recovery evidence.

Commit `893293a` adds the bounded local recovery edge: a host-filtered lease
reconciliation fences one lost host and reservation, the canonical Worker Run
recovery loop requeues the expired claim, a stale executor is rejected before
dispatch, and the binding is reassigned to an alternate host for a native retry
at attempt two. Durable reopen, payload-free evidence, and scoped cleanup pass;
independent deployed-host, sandbox, provider, and provider-backed recovery
remain open.

Commit `424805c` adds a bounded same-host recovery soak. Three separate child
processes invoke the production host-loss checker against local Compose
Postgres; each iteration proves stale-executor rejection, attempt-two retry,
durable reopen, payload-free scalar projection, and zero fixture rows. This is
repeatability evidence only. Independent deployed hosts, provider outage,
sandbox, deployment-wide load/chaos, clean-host, and disaster-recovery gates
remain open.

Commits `6cef1b8` and `9a7db70` add the selected model-resolution host edge: an approved
AIAT Model Profile/version is resolved deterministically, persisted as a
snapshot, and propagated through a committed worker-host run with exact
provider/model usage attribution, Postgres reopen, payload-free evidence, and
scoped cleanup. The provider and model identifiers are local fixtures, so
external provider execution, independent hosts, hardened sandbox operation,
and provider-backed recovery remain open.

Commit `8ed53df` closes the durable adapter gap in that edge: the Postgres
certificate now registers and executes the production `GatewayWorkerAdapter`
through a bounded local gateway double, records one exact gateway call, and
retains the same durable attribution/reopen/cleanup guarantees. This is still
local fixture evidence; external provider execution, independent hosts,
hardened sandbox operation, and provider-backed recovery remain open.

Commits `080ee18`, `f6baebc`, `cec1e4c`, and `cbbfe56` add the bounded `aiat_gateway` model-worker edge:
`GatewayWorkerAdapter` requires a resolved exact model, normalizes bounded
prompt/generation input, emits exact provider/model usage, and completes one
real controller fixture through an in-process gateway double. The transport is
also declared in `WorkerRuntime`, the builtin runtime catalogue, and the
read-only reconciliation checker. The loopback HTTP certificate drives the
real `LLMGatewayClient` through `/v1/chat/completions`, checks bearer-secret
propagation and bounded payloads, retries one fixture `429`, and reads back
terminal usage attribution. The retained fixture evidence records no external
provider call, network mutation, or sandbox execution; live provider-backed
dispatch and hardened sandbox evidence remain open. The owned gateway client
is started/stopped by the adapter, and prompt/message batches and generation
temperature are bounded before dispatch.

`6ebb12c` adds the local gateway-worker/mail-edge composition follow-up. The
real gateway adapter and controller produce exact fixture provider/model usage;
scalar worker/integration sources are then evaluated with verified delivered
and bounced observations. The payload-free, non-mutating certificate is
[`gateway_worker_mail_edge_fixture.json`](mas/docs/provenance/gateway_worker_mail_edge_fixture.json).
It does not claim durable provider callback/read-back, external provider
execution, live worker dispatch, sandbox, or host-runtime evidence.

`fa42284` extends that composition to a durable dual-Postgres certificate, and
`67f1599` adds the signed delegated identity-ingress mode. The
production gateway adapter/controller persists a payload-free worker report,
usage row, and native spans; normalized delivery, verified-webhook, and bounce
observations are persisted by the identity store; both stores are reopened
independently; the signed route checks replay/conflict/tamper behavior; and the
cross-store evaluator passes before scoped cleanup.
Evidence is [`gateway_worker_mail_edge_postgres_evidence.json`](mas/docs/provenance/gateway_worker_mail_edge_postgres_evidence.json).
This is local normalized-store/delegated-ingress composition only: raw external
provider callback, external provider delivery/recovery, independent-host
execution, and sandbox evidence remain open. `17f6547` subsequently retains one
selected live worker/provider run with durable dual-Postgres reopen,
payload-free result persistence, and delivered/bounced raw-ingress read-back.

`1679341` and `9c7e76d` extend the durable checker’s default fixture profile
with local provider-shaped recovery. One injected transient `429` is retried
once through the production adapter/controller; both Postgres stores reopen
independently, raw-provider ingress replay/conflict/tamper checks pass, the
projection remains payload-free, and cleanup returns zero rows. Evidence is
[`gateway_worker_mail_edge_provider_recovery_postgres_evidence.json`](mas/docs/provenance/gateway_worker_mail_edge_provider_recovery_postgres_evidence.json).
This is not external provider outage/restore, callback/delivery confirmation,
independent host/process, or sandbox evidence.

`b2ae516` hardens the gateway failure boundary: pre-dispatch input errors are
terminal validation failures, known transient gateway statuses remain
retryable provider failures, and permanent statuses are terminal provider
rejections. Only bounded status/cause-type metadata is retained. This improves
the recovery contract without claiming live provider recovery.

`38c99f4` adds the bounded host-executor composition follow-up. The real
`WorkerHostExecutor`, `WorkerRunController`, and `GatewayWorkerAdapter` admit
a committed in-memory worker-plane binding, claim one queued run, record exact
fixture model/usage attribution, settle and release the binding, and pass
payload-free scalar worker/model trace coverage. The retained artifact is a
synthetic report pointer without generated content; durable host storage,
independent hosts, external providers, sandbox execution, and live recovery
remain open.

`2abc02a` adds the bounded host failure follow-up. The real host/controller/
gateway chain settles both retryable `429` and permanent `401` cases as
`FAILED`, releases their committed bindings/reservations, and retains only
status/cause metadata while excluding provider detail text. Automatic live
retry, external provider recovery, durable host storage, and sandbox evidence
remain open.

The latest bounded R6 retention increments are the guarded
`aiat.trace-retention-execution.v1` contract and deterministic in-memory
rehearsal (`01996c9`), typed parity evidence (`57e13cb`), the authoritative
hold snapshot (`15054ba`), the bounded audit envelope (`5d71309`), and the
registry read adapter (`67f5eae`). `96f5fc0` adds the Postgres-backed local
adapter and reserved-fixture certificate: preview remains non-mutating, one
eligible delete is guarded by database-local backup/read-back parity and human
confirmation, two held rows remain, and scoped cleanup leaves zero rows; the
evidence is [`trace_retention_execution_live.json`](mas/docs/provenance/trace_retention_execution_live.json).
Preview never calls a mutation adapter; apply requires
project scope, a typed authoritative hold snapshot (`15054ba`), typed
checksum/count/clean-target backup-read-back evidence (`57e13cb`), a typed
bounded audit envelope (`5d71309`), and explicit human confirmation before one
atomic action batch. The audit envelope carries evidence references and scalar
counts only.
Production hold-registry authority, archive, erasure, durable audit, provider
recovery, and restore rollback remain open.

The latest bounded R7 increment is the durable local self-improvement
certificate (`10983c8`). The checker drives the canonical project writer and
revisioned lifecycle writer in local Compose Postgres, rejects a stale CAS
snapshot, records six technical gates plus human approval, verifies five
checksum/size read-backs, promotes and exactly rolls back to the prior
immutable version, persists a terminal outcome and project history, and cleans
only its reserved project. It is local control-plane evidence; it does not
claim a selected model-backed worker, external provider callback, budget
settlement, deployment change, or live issue integration. Evidence is
[`mas/docs/provenance/self_improvement_postgres_evidence.json`](mas/docs/provenance/self_improvement_postgres_evidence.json).

The preceding bounded dashboard increment was shared empty-state accessibility:
the reusable `EmptyState` primitive marks decorative status icons as hidden
from assistive technology, with the offline System Overview fixture asserting
that contract (`24be4ba`).

The preceding bounded dashboard increment was System Visualization denial-state
recovery: a 401/403 hierarchy response now renders an explicit access-denied
region without a misleading Retry action, while partial notices identify each
failed source; the focused source-built matrix passes healthy, partial, offline,
and denied states 4/4 (`db898e7`).

The preceding bounded dashboard increment was shared identity-resource denial-state
recovery: 401/403 resource reads now expose a named access-status region,
preserve already loaded metadata-only rows when authorization is lost, and
remove misleading Refresh/Retry actions; stale/retry and denial fixture coverage
passes 2/2 (`0974434`).

The preceding bounded dashboard increment was shared ErrorBanner decorative-icon
semantics: status banners now hide their severity icon from assistive technology,
covered by the System Visualization partial-state assertion (`29b700c`).

The preceding bounded dashboard increment was System Control denial-state recovery:
401/403 status reads now remove Refresh/Retry and all runtime mutations while
preserving only last-known read context; stale, first-load-denial, and post-read-
denial fixture coverage passes 3/3 (`14968d4`).

The preceding bounded dashboard increment was Governance denial-state recovery:
401/403 responses from any combined governance read now remove Refresh/Retry and
all executive action forms while preserving only last-known read context; stale,
first-load-denial, and post-read-denial fixture coverage passes 3/3 (`888fde3`).

The preceding bounded dashboard increment was PM integrations denial-state recovery:
401/403 responses now remove Refresh/Retry and lifecycle-plan generation, review,
approval, and apply controls while preserving only last-known reconciliation
context; stale, first-load-denial, and post-read-denial fixture coverage passes
3/3 (`7373360`).

The latest bounded dashboard increment is Hiring Board denial-state recovery:
401/403 worker reads now remove Refresh/Retry and registration, evaluation,
activation/deactivation, drain, and deletion controls while preserving only
last-known worker rows; stale, first-load-denial, and post-read-denial fixture
coverage passes 3/3 (`553f196`).

The latest bounded dashboard increment is Credentials denial-state recovery:
401/403 credential reads now expose a named access-denied region, retain only
previously loaded redacted metadata, and hide Refresh/Retry, creation, deletion,
placeholder copy, selection, and audit navigation controls; mutation denials
also close the creation surface and bulk actions. Source-built stale,
first-load-denial, and post-read-denial fixture coverage passes 3/3
(`982c9c0`).

The latest bounded dashboard increment is CEO Live Feed denial-state recovery:
401/403 history, SSE, and composer responses now expose a named access-denied
region, retain only previously loaded messages, and hide reconnect/retry,
copy/clear/filter, and CEO composer controls; in-flight stream callbacks are
invalidated when authorization is lost. Source-built stale, first-load-denial,
and post-read-denial fixture coverage passes 3/3 (`a3cbd99`).

The latest bounded dashboard increment is Agent Streams denial-state recovery:
401/403 history or SSE responses now expose a named access-denied region,
retain only previously loaded messages, invalidate in-flight stream callbacks,
and hide reconnect/retry, filter, pause, clear, and copy controls. Source-built
stale, first-load-denial, and post-read-denial fixture coverage passes 3/3
(`118ff18`).

The latest bounded dashboard increment is Container Logs denial-state recovery:
401/403 SSE responses now expose a named access-denied region, retain only
previously loaded log lines, invalidate obsolete stream generations, and hide
load/retry, filter, clear, copy, and download controls. Source-built stale,
first-load-denial, and post-read-denial fixture coverage passes 3/3
(`156597c`).

The latest bounded dashboard increment is Metrics denial-state recovery:
401/403 responses from any of the six Prometheus query families now expose a
named access-denied region, retain only previously loaded series, and hide
refresh/retry, time-range, and reconnect controls. Source-built stale,
first-load-denial, and post-read-denial fixture coverage passes 3/3
(`b64b15e`).

The latest bounded dashboard increment is dead-letter queue denial-state
recovery: 401/403 read or replay responses now expose a named access-denied
region, retain only previously loaded messages, clear selection/replay state,
and hide refresh/retry, filters, selection, and replay controls while retaining
read-only envelope inspection. Source-built stale, first-load-denial, and
post-read-denial fixture coverage passes 3/3 (`e6ab3a1`).

The latest bounded dashboard increment is Tools catalogue denial-state
recovery: 401/403 responses now expose a named access-denied region, retain
only previously loaded tool metadata, and hide refresh/retry, search, grouping,
expansion, and copy controls while leaving retained tables/details read-only.
Source-built stale, first-load-denial, and post-read-denial fixture coverage
passes 3/3 (`b418f8a`).

The latest bounded dashboard increment is Flows list denial-state recovery:
401/403 reads and deletes now expose a named access-denied region, retain only
previously loaded definitions as read-only text, and hide refresh/retry, New
Flow, search/status filters, selection, editing, and deletion controls.
Source-built stale, first-load-denial, retained-read-denial, and mutation-denial
fixture coverage passes 4/4 (`3108b02`).

The latest bounded dashboard increment is flow-editor denial-state recovery:
401/403 canonical flow reads and saves now expose a named access-denied region,
retain only the last successfully loaded canvas as read-only, and hide
refresh/retry, palette, editing, undo/redo, and save controls. Source-built
stale, first-load-denial, retained-read-denial, and mutation-denial fixture
coverage passes 4/4 (`392d264`).

The latest bounded dashboard increment is new-flow builder denial-state
recovery: 401/403 governed worker/profile/template reads and create/readiness
mutations now expose a named access-status region, retain the current draft
canvas as read-only context, and hide templates, palette, node configuration,
validation, activation, and creation controls. Source-built initial-catalogue,
create-denial, and readiness-denial coverage passes 3/3 (`b07299b`).

The latest bounded dashboard increment is CEO Command Center chat access-denied
recovery: 401/403 history, SSE, and message-submission responses now expose a
named access-status region, retain any loaded transcript as read-only context,
invalidate in-flight stream callbacks, and hide Clear/retry, quick commands,
composer, and confirmation controls. The source-built history-denial,
message-denial, and stream-recovery matrix passes 3/3 (`038d5f2`).

The latest bounded R6 increment is the mail-edge observation group: the shared
`aiat.mail-edge-observation.v1` contract normalizes identity delivery attempts
and adapter-verified provider webhook events, derives bounded outcome/failure
classes, drops payload-bearing metadata, and reports event-ID conflicts or
missing verified webhook/bounce signals as non-passing coverage. The
identity-service migration `0003_mail_edge_observations` now persists one
normalized row per provider event, rejects conflicting replays, correlates
outbound references when possible, and projects provider rows beside delivery
attempts into scalar orchestrator trace/SLO evidence (`cfafe38`). The
deterministic fixture/checker and focused identity/orchestrator suites pass in
`85369fe`/`cfafe38`; `2d21a2f` adds exact raw-body Resend/Svix verification and
the provider-facing identity ingress route, and `29d4da5` teaches the live
checker to classify projected provider webhook spans. `074ef8a` adds optional
signed, trace-filtered identity dashboard read-back without payload retention.
`aab6285` adds the local real-ASGI ingress certificate: the actual identity
service verifies signed delivered/bounced bodies, normalizes and persists only
bounded metadata in a disposable store, rejects duplicate conflicts and body
tampering, and exposes the normalized rows through the dashboard read model.
The retained evidence is
[`mas/docs/provenance/mail_edge_ingress_certification.json`](mas/docs/provenance/mail_edge_ingress_certification.json);
it is local application evidence, not external provider, Postgres, worker, or
live bounce evidence.
`2d04b30` adds the durable local Compose certificate: the rebuilt identity
image reaches migration `0003_mail_edge_observations`, signs the same events
through the real route, reopens `PostgresIdentityStore`, reads two normalized
rows through SQL and the dashboard projection, verifies payload-free storage,
and removes only its reserved fixture namespace. Evidence is
[`mas/docs/provenance/mail_edge_postgres_ingress_certification.json`](mas/docs/provenance/mail_edge_postgres_ingress_certification.json).
This is local database evidence; deployed provider callback, live bounce, and
outage/restore gates remain open. The later live extension `17f6547` supplies
the selected worker and configured provider-ingress read-back; complete
external callback/delivery and mail-span evidence remain open.
`1d8aed5` adds the deterministic `aiat.worker-mail-edge-coverage.v1` join:
worker usage/artifact/model/worker/integration source coverage is evaluated
alongside explicitly worker/trace-correlated, payload-free delivery/webhook
observations, including a verified delivery and bounce signal. The retained
fixture certificate is
[`worker_mail_edge_coverage_fixture.json`](mas/docs/provenance/worker_mail_edge_coverage_fixture.json).
This is an evidence-join contract only; it does not claim live worker,
external-provider, durable-worker, or live-bounce evidence.
`c357fdf` adds the bounded `aiat.trace-incident.v1` summary/checker over that
trace authority; partial coverage remains descriptive and no payloads are
retained. The next bounded R6 increments (`b4b7cef`, `869202c`, `f8829d6`,
`b3fca97`, `9a80c6c`)
expose the
operator-only incident route, generated API contracts, dashboard proxy, and
existing `/logs?trace_id=…` deep link with status/severity/coverage,
finding-count, and payload-free finding-reference chronology. `f8829d6` also
adds the operator-only read-only retention-plan route, regenerated contracts,
and `check_trace_retention.py --live`; its `mutation_performed: false` result
does not apply archive/delete actions. Live provider configuration/callback,
selected model-backed worker read-back, complete mail-span/SLO evidence,
production retention authority/audit/erasure/restore, and richer live
chronology remain open. `b3fca97`
hardens the retention-plan response as a typed Pydantic/OpenAPI contract with
bounded counts, candidates, and an enforced non-mutation field. `9a80c6c` adds
strict explicit-boolean legal-hold metadata: held rows remain retained and out
of deletion IDs, while ambiguous string markers do not activate a hold. Live
hold authority and retention execution remain separate gates. `01996c9` adds
the provider-neutral execution contract and deterministic in-memory rehearsal;
`57e13cb` types its backup/read-back guard so source, backup, and restored
manifest digests, record counts, checked count, and clean-target verification
must agree; `15054ba` types the authoritative hold snapshot with source,
observed time, active/released state, duplicate rejection, and project scope;
`67f5eae` supplies a typed registry-read source, and `5d71309` types the
bounded audit envelope. `96f5fc0` adds the local Postgres adapter and
reserved-fixture certificate for backup/read-back parity, one human-confirmed
trace-scoped delete, held-row preservation, and cleanup. Production
registry/storage authority, erasure, durable audit, provider recovery, and
restore rollback remain open.

The preceding bounded dashboard increment is the shared identity-resource route
matrix: identities, approvals, audit, sessions, external accounts, domains,
relay, mailboxes, and outbound mail all pass the shared accessible metadata
surface with safe fixtures 9/9 (`485dfd2`).

The preceding bounded dashboard increment is the System Overview source-status
recovery group: healthy/partial/offline classification for seven independent
control-plane/metrics reads, named failed sources, and a bounded GET retry
(`50cee61`) in explicit offline and partial fixture tests.

The preceding bounded dashboard increment is the unauthenticated operator sign-in
accessibility group: named main/operator-sign-in regions, explicit busy/status
announcements, labeled credential fields, password-visibility state, and 44px
password/sign-in targets (`d928834`) in the source-built login accessibility
test.

The preceding bounded dashboard increment is the shared identity-resource
accessibility group: named main/status/metadata/table regions, explicit busy
state, decorative-icon suppression, and the existing 44px refresh/retry/action
targets (`a260e04`) in the source-built identity stale/retry test.

The preceding bounded dashboard increment is the System Overview accessibility
group: a named main/hero/status surface, explicit health, metrics, first-run,
company/project-state, and quick-link regions, decorative-icon suppression, and
44px quick-link, graph, and seed controls (`c07b4a6`) in the source-built
first-run test. The test passes 1/1 for both `seeded` and `not_seeded` local
deterministic orchestrator fixture runs; live backend availability remains a
separate gate.

The preceding bounded dashboard increment is the PM integrations accessibility
group: a named busy main landmark, explicit summary/connections/reconciliation/
lifecycle regions, labeled lifecycle inputs, and 44px refresh/retry/generation/
approval/apply controls (`bbd6ba3`) in the existing source-built conflict/stale-
retry test.

The preceding bounded dashboard increment is the system-visualisation
accessibility group: named loading/error/ready page landmarks, horizontal
visualization tabs with semantic tab/tabpanel links, and 44px breadcrumb,
refresh, Mermaid-copy, path-trace, graph/detail, policy, retry, and back-link
targets (`ed5e551`) in a deterministic source-built hierarchy/path-tracing test.

The preceding bounded dashboard increment is the evidence-detail accessibility
group: a named page and canonical-citation region, semantic bounded-detail
region with an explicit busy state, 44px CEO-chat/canonical-link/Refresh
targets, and decorative citation icons hidden from assistive technology
(`32f3a76`) in the existing source-built 9/9 evidence-detail suite.

The preceding bounded dashboard increment is the Project Detail accessibility
group: a named page/loading state, explicit project status, 44px
refresh/retry/back and primary project-view tab targets, and semantic
project/workspace tab-panel relationships (`40b87dd`) in the existing
source-built first-load/retry test.

The preceding bounded dashboard increment is the System Control accessibility
group: a named main/loading state, explicit runtime-status/schedule/control/
dialog regions, scheduled-event semantics, and 44px refresh, retry, shutdown/
resume, schedule-input/save, and confirmation controls (`543f392`) in the
existing source-built stale/retry test.

The preceding bounded dashboard increment is the Governance accessibility group:
a named main/read-surface structure, explicit executive/model-profile/
WorkerRun/steward/catalogue regions, a captioned/scoped WorkerRun table,
accessible catalogue status, and 44px refresh, retry, executive-form, and
confirmation controls (`f4ae7eb`) in the existing source-built recovery test.

The preceding bounded dashboard increment is the CEO Command Center chat
accessibility group: named main/workspace/transcript/composer regions, a live
transcript log with busy state, 44px navigation/composer/quick-command/recovery
targets, explicit chat guidance regions, and a mobile-safe accessible activity
link (`8ffb5df`) in the existing source-built stream-recovery test.

The preceding bounded dashboard increment is the Hiring Board accessibility
group: named main/policy/summary/filter/table regions, integration/runtime
status landmarks, a captioned/scoped worker table, keyboard-expandable rows,
associated registration-dialog fields, and 44px refresh/register/filter/
selection/row-action/dialog targets (`826b4c5`) in the existing source-built
stale/retry test.

The preceding bounded dashboard increment is the CEO Live Feed accessibility
group: named main/composer/summary/filter/feed/status regions, 44px
stream/composer/filter/recovery targets, a busy feed state, and
keyboard-expandable messages (`1f947a9`) in the existing source-built
reconnect/recovery test.

The preceding bounded dashboard increment is the Agent Streams accessibility
group: named main/filter/feed/status regions, a captioned message table,
keyboard-accessible expandable rows, 44px stream/filter/action targets, and an
`aria-busy` feed state (`d320383`) in the existing source-built reconnect/
recovery test.

The preceding bounded dashboard increment is the Container Logs accessibility
group: named main/filter/legend/output/status regions, 44px container/tail/
follow/load/stop/clear/copy/download/filter/search/retry targets, and an
`aria-busy` log stream (`993b1cb`) in the existing source-built stale/retry
test.

The preceding bounded dashboard increment is the Metrics accessibility
group: named main/summary/chart regions, a semantic time-range control, and
44px range, refresh, retry, and empty-state controls (`da113af`) in the existing
source-built partial/stale/retry test.

The preceding bounded dashboard increment is the credentials accessibility
group: named main/security/data regions, a captioned/scoped credentials table,
a labeled creation dialog, and 44px refresh, audit, selection, copy, delete,
and dialog controls (`93fdfbc`) in the existing source-built stale/retry test.

The earlier bounded dashboard increment is the dead-letter queue accessibility
group: named main/summary/filter/list/disclosure regions, `aria-pressed`
severity filters, keyboard-visible envelope inspection, and 44px recovery,
selection, replay, and inspection targets (`99a19a2`) in the existing
source-built stale/retry test.

The earlier bounded dashboard increment is the Tools catalogue accessibility
group: named main/search/group regions, captioned/scoped tool tables,
keyboard-visible expansion, and 44px interaction targets (`83e39e6`) in the
existing source-built stale/retry test.

The preceding bounded dashboard increment is the project workspace nested-tab
accessibility group: Activity/Resources/Cost now expose semantic tab/tabpanel
relationships, roving Arrow/Home/End keyboard recovery, and 44px targets
(`fcb0f4b`) in the existing source-built workspace recovery test.

The current dashboard increment also hardens the Projects list table with a
caption, scoped headers, explicit description disclosure, responsive overflow,
and 44px selection/filter/sort/link/action targets (`7828b48`).

The Flows list now has the same focused table/accessibility baseline: an
accessible name/caption, scoped headers, responsive overflow, and 44px
refresh/create/search/filter/selection/link/delete targets (`6b0413b`).

The flow editor now adds semantic header/main/palette/canvas/config landmarks
and 44px targets for toolbar, palette, config, and generated schema-form
controls (`140af1c`).

The Projects list now has an explicit access boundary for its paired project and
active-flow reads plus archive/delete/create mutations: 401/403 responses retain
only previously loaded definitions as read-only text and hide refresh/retry, New
Project, filters, sorting, selection, archive, and delete controls. Its focused
source-built denial matrix passes 4/4 (`17d25b0`).

The latest bounded dashboard increment extends the same recovery contract to
Project Detail: canonical project reads and workflow/mutation responses that
return 401/403 now render a named denial region, retain only the last-known
project header as read-only context, clear pending interaction state, and hide
refresh, tabs, panels, and every workspace/workflow/flow/context/evidence/
repository/approval/transition mutation control. The source-built
`project-detail-states.spec.ts` matrix passes 4/4 for transient recovery,
initial denial, retained-header denial, and workflow-mutation denial
(`0671eaa`).

The Project Evidence package now has the same canonical-read boundary: a
401/403 package response renders a named denial region, retains any previously
loaded package as read-only context, hides Refresh/Retry and package controls,
and preserves safe back navigation. Its source-built stale, initial-denial,
and retained-read denial matrix passes 3/3 (`00f81b5`).

Evidence Detail now applies the same boundary to bounded scalar reads: a
401/403 response renders a named denial region, retains any last-known scalar
projection as read-only, hides Refresh, and preserves citation identity plus
safe CEO/owning-section navigation. Its source-built scalar, stale,
initial-denial, and retained-read matrix passes 11/11 (`23e2db9`).

The System Overview now applies the same boundary across its seven independent
control-plane/metrics reads: 401/403 responses are classified as access denied,
the named status region identifies denied sources, available values remain
read-only, and retry plus first-run seed actions are hidden until authorization
returns. Its local 403 fixture passes 1/1 (`b0ab779`).

The project evidence package page now adds a named main/section structure,
keyboard-visible action labels with 44px targets, and a captioned evidence
table with scoped column headers (`89091c1`).

The Tools catalogue now adds named main/search/group regions, captioned/scoped
tool tables, keyboard-visible expansion controls, and 44px targets across
refresh, grouping, search, copy, retry, and empty-state actions (`83e39e6`).

The dead-letter queue now adds a named main/entry-list structure, semantic
envelope disclosure regions, `aria-pressed` severity filters, and 44px targets
across refresh, retry, selection, replay, filtering, and envelope inspection
actions (`99a19a2`).

The Credentials page now adds a named main/security/data structure,
captioned/scoped credentials table, labeled creation dialog, and 44px refresh,
audit, selection, copy, delete, and dialog controls (`93fdfbc`).

The Metrics page now adds named main/summary/chart regions, a semantic
time-range control, and 44px range, refresh, retry, and empty-state controls
(`da113af`).

The Container Logs page now adds named main/filter/legend/output/status regions,
44px stream/filter/recovery targets, and an `aria-busy` log output (`993b1cb`).

The Agent Streams page now adds named main/filter/feed/status regions, a
captioned message table, keyboard-accessible expandable rows, 44px
stream/filter/action targets, and an `aria-busy` feed state (`d320383`).

The Hiring Board page now adds named main/policy/summary/filter/table regions,
integration/runtime status landmarks, a captioned/scoped worker table,
keyboard-expandable rows, associated registration-dialog fields, and 44px
refresh/register/filter/selection/row-action/dialog targets (`826b4c5`).

The CEO Live Feed now adds named main/composer/summary/filter/feed/status
regions, 44px stream/composer/filter/recovery targets, a busy feed state, and
keyboard-expandable messages (`1f947a9`).

The CEO Command Center chat now adds a named main/workspace/transcript/composer
structure, a live transcript log with busy state, 44px navigation/composer/
quick-command/recovery targets, explicit chat guidance regions, and a
mobile-safe accessible activity link (`8ffb5df`). Its access-denied state now
retains the transcript read-only and hides message/confirmation controls
(`038d5f2`).

The Governance page now adds a named main/read-surface structure, explicit
executive/model-profile/WorkerRun/steward/catalogue regions, a captioned/scoped
WorkerRun table, accessible catalogue status, and 44px refresh, retry,
executive-form, and confirmation controls (`f4ae7eb`).

## 1. How to use this documentation

| Need | Read |
| --- | --- |
| Compact index of implemented capabilities, evidence, remaining work, and next documents | [AIAT Implementation Index](Docs/current/AIAT_IMPLEMENTATION_INDEX.md) |
| Programme vision, architecture laws, minimal/optional stack, consolidated decisions, programme completion | [AIAT Target Programme](AIAT_TARGET_PROGRAMME.md) |
| Documentation audit, authority precedence, and clean-checkout limitation | [Documentation Authority Status](Docs/current/DOCUMENTATION_AUTHORITY_STATUS.md) |
| Reconciled standalone PM, email, and research documents | [Documentation Authority Status](Docs/current/DOCUMENTATION_AUTHORITY_STATUS.md) · [PM/SCM feature](Docs/current/FEATURE_INTEGRATIONS_PM_AND_SCM.md) · [Identity/mail feature](Docs/current/FEATURE_IDENTITY_MAIL_AND_CREDENTIALS.md) |
| Current control plane, company, authority, policy, and budget target | [Control Plane and Company](Docs/current/FEATURE_CONTROL_PLANE_AND_COMPANY.md) |
| Worker contract, stewards, tools, models, certification, and runtime target | [Workers, Stewards, Tools, and Models](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md) |
| Committed worker-plane host execution and admission | [Worker-Plane Host Execution](Docs/current/FEATURE_WORKER_HOST_EXECUTION.md) |
| Projects, lifecycle, flow builder/runtime, knowledge, and evidence target | [Projects, Flows, Knowledge, and Evidence](Docs/current/FEATURE_PROJECTS_FLOWS_AND_EVIDENCE.md) |
| Identity, credentials, mail, external accounts, and browser sessions | [Identity, Mail, Credentials, and External Accounts](Docs/current/FEATURE_IDENTITY_MAIL_AND_CREDENTIALS.md) |
| PM/SCM provider model, YouTrack evidence, and GitHub target | [PM and Source-Control Integrations](Docs/current/FEATURE_INTEGRATIONS_PM_AND_SCM.md) |
| PM rollout/runbook/readiness and certification evidence | [`PM_INTEGRATION_PLAN.md`](mas/docs/PM_INTEGRATION_PLAN.md), [`PM_INTEGRATION_RUNBOOK.md`](mas/docs/PM_INTEGRATION_RUNBOOK.md), [`PM_ACTIVE_READINESS.md`](mas/docs/PM_ACTIVE_READINESS.md), [`PM_ACTIVE_DEPLOYMENT.md`](mas/docs/PM_ACTIVE_DEPLOYMENT.md), [`PM_ACTIVE_DASHBOARD.md`](mas/docs/PM_ACTIVE_DASHBOARD.md), [`PM_ACTIVE_CERTIFICATION_LEDGER.md`](mas/docs/PM_ACTIVE_CERTIFICATION_LEDGER.md) |
| Security boundaries, sandbox, observability, recovery, and operations | [Security, Observability, and Operations](Docs/current/FEATURE_SECURITY_OBSERVABILITY_AND_OPERATIONS.md) |
| Trace evidence, sampling metadata, retention, and bounded query contract | [Trace Evidence and Retention](Docs/current/FEATURE_TRACE_EVIDENCE_AND_RETENTION.md) |
| Identity/provider mail-edge observations, local ingress certification, webhook normalization, bounce coverage, and live evidence boundary | [Mail-Edge Observability](Docs/current/FEATURE_MAIL_EDGE_OBSERVABILITY.md) |
| Versioned SLOs, durable usage forecasts, and operational capacity evidence | [SLO, Capacity, and Operational Forecast](Docs/current/FEATURE_SLO_CAPACITY_AND_OPERATIONS.md) |
| Postgres/pgvector/Redis/object storage, retention, and memory services | [Data, Storage, Memory, and Retention](Docs/current/FEATURE_DATA_STORAGE_AND_MEMORY.md) |
| Object-store conformance, copy, backup/restore, migration, and benchmark workflow | [`object_store_conformance.py`](mas/packages/mas-core/mas_core/memory/object_store_conformance.py), [`object_store_migration.py`](mas/packages/mas-core/mas_core/memory/object_store_migration.py), [`object_store_backup.py`](mas/packages/mas-core/mas_core/memory/object_store_backup.py), [`object_store_rollout.py`](mas/packages/mas-core/mas_core/memory/object_store_rollout.py), [`object_store_benchmark.py`](mas/packages/mas-core/mas_core/memory/object_store_benchmark.py), [`check_object_store_conformance.py`](mas/scripts/check_object_store_conformance.py), [`check_object_store_copy.py`](mas/scripts/check_object_store_copy.py), [`check_object_store_backup_restore.py`](mas/scripts/check_object_store_backup_restore.py), [`check_object_store_migration.py`](mas/scripts/check_object_store_migration.py), [`check_object_store_benchmarks.py`](mas/scripts/check_object_store_benchmarks.py), and the local MinIO probes [`check-minio-conformance.sh`](mas/infra/compose/scripts/check-minio-conformance.sh)/[`check-minio-backup-restore.sh`](mas/infra/compose/scripts/check-minio-backup-restore.sh) (`--live` paths included) |
| Bounded object-store provider-pair recovery and advanced benchmark | [Data, Storage, Memory, and Retention](Docs/current/FEATURE_DATA_STORAGE_AND_MEMORY.md), [Object-Store Migration Review Status](Docs/current/FEATURE_OBJECT_STORE_MIGRATION_STATUS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_object_store_provider_pair.py`](mas/scripts/check_object_store_provider_pair.py), [`check_object_store_benchmarks.py`](mas/scripts/check_object_store_benchmarks.py), [`test_check_object_store_provider_pair.py`](mas/scripts/tests/test_check_object_store_provider_pair.py), [same-provider evidence](mas/docs/provenance/object_store_provider_pair_evidence.json), [provider-diverse evidence](mas/docs/provenance/object_store_provider_pair_provider_diverse_evidence.json), [serial benchmark evidence](mas/docs/provenance/object_store_provider_benchmark_evidence.json), [advanced benchmark evidence](mas/docs/provenance/object_store_benchmark_advanced_provider_diverse_evidence.json); commits `351444a`/`f385bd7`/`3833631` plus `f52fde6` and `6794b9f` certify three-object checksum dual-write/recovery, sixteen bounded 1 MiB/8 MiB concurrency cases, payload-free output, and zero cleanup across local MinIO/SeaweedFS endpoints. Provider durability/custody, resource profiling, actual provider outage, KMS, clean-host, disaster-recovery, and migration cutover evidence remain open |
| Bounded live object-store migration rehearsal | [`check_object_store_migration.py`](mas/scripts/check_object_store_migration.py), [`test_check_object_store_migration.py`](mas/scripts/tests/test_check_object_store_migration.py), [migration review status](Docs/current/FEATURE_OBJECT_STORE_MIGRATION_STATUS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [scalar evidence](mas/docs/provenance/object_store_migration_provider_diverse_evidence.json); commit `ecbef00` | Reserved-prefix MinIO/SeaweedFS rehearsal passes inventory, checksum/read-back copy, one dual write, explicit human-confirmed `CUTOVER` → `ROLLED_BACK` workflow history, payload-free reporting, and four-object-per-side cleanup to zero. Deployment routing and retention authority are unchanged; production cutover, provider outage, KMS, clean-host, and disaster-recovery evidence remain open |
| Encrypted object-store backup and fresh-process restore | [`object_store_encryption.py`](mas/packages/mas-core/mas_core/memory/object_store_encryption.py), [`check_object_store_encryption.py`](mas/scripts/check_object_store_encryption.py), [`check_object_store_clean_environment_restore.py`](mas/scripts/check_object_store_clean_environment_restore.py), [`object_store_encryption_evidence.json`](mas/docs/provenance/object_store_encryption_evidence.json), [`object_store_clean_environment_restore_evidence.json`](mas/docs/provenance/object_store_clean_environment_restore_evidence.json), and [Data/Storage/Memory feature](Docs/current/FEATURE_DATA_STORAGE_AND_MEMORY.md); commits `91504dd`, `b0f27f6`, refreshed scalar evidence `f567979`/`554901c`, inventory registration `57504a7` | AIAT-owned AES-256-GCM encryption before replication, opaque key-ID-only manifests, ciphertext checksum/read-back, wrong-key/tamper rejection, clean-target preflight, fresh-process bundle restore, cleanup pass, and release-ledger scalar summaries in local fixture scope; provider-managed SSE/KMS, external backend, key custody, provider-pair, clean-host/disaster-recovery, and outage evidence remain open |
| Object-store migration review status | [Object-Store Migration Review Status](Docs/current/FEATURE_OBJECT_STORE_MIGRATION_STATUS.md) |
| Bounded object-store multipart upload/read-back | [`object_store_multipart.py`](mas/packages/mas-core/mas_core/memory/object_store_multipart.py), [`check_object_store_multipart.py`](mas/scripts/check_object_store_multipart.py), [`test_object_store_multipart.py`](mas/packages/mas-core/tests/test_object_store_multipart.py), [multipart evidence](mas/docs/provenance/object_store_multipart_provider_diverse_evidence.json), [storage feature](Docs/current/FEATURE_DATA_STORAGE_AND_MEMORY.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md); commit `a2f35de` | Compose MinIO and disposable SeaweedFS each pass bounded 8 MiB/16 MiB multipart payloads with 5 MiB parts, checksum read-back, explicit abort-without-object, payload-free reporting, and zero cleanup. Resource, provider outage, KMS, clean-host, disaster-recovery, and migration-cutover evidence remain open |
| Bounded object-store resource profile | [`object_store_resource_profile.py`](mas/packages/mas-core/mas_core/memory/object_store_resource_profile.py), [`check_object_store_resource_profile.py`](mas/scripts/check_object_store_resource_profile.py), [`test_object_store_resource_profile.py`](mas/packages/mas-core/tests/test_object_store_resource_profile.py), [scalar evidence](mas/docs/provenance/object_store_resource_profile_provider_diverse_evidence.json), [migration review](Docs/current/FEATURE_OBJECT_STORE_MIGRATION_STATUS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md); commits `3791b3f`/`bb0fa8f`/`c90fc13` | Fresh corrected Compose MinIO and disposable SeaweedFS 4.42 wave passes eight 1 MiB/8 MiB checksum cases per provider at concurrency four with identical procfs RSS/wall/CPU sampling, zero errors, and cleanup. The same reserved namespace passes 8 MiB/16 MiB multipart upload/read-back, 5 MiB-part abort, and zero cleanup. The prior nonexistent-alias attempt is excluded as harness/configuration-invalid; production resource budgets/portability, KMS, clean-host, disaster-recovery, and provider selection remain open; actual process outage/recovery is certified separately |
| Bounded object-store provider-process outage/recovery | [`check_object_store_provider_outage.py`](mas/scripts/check_object_store_provider_outage.py), [`test_check_object_store_provider_outage.py`](mas/scripts/tests/test_check_object_store_provider_outage.py), [scalar evidence](mas/docs/provenance/object_store_provider_outage_live_evidence.json), [release ledger](mas/docs/provenance/release_ledger.yaml); commits `7e22b06`/`f728c6f`/`d92b3dc`/`407a4f9` | Fresh labelled disposable MinIO and SeaweedFS containers on canonical `mas_internal` receive the same 64 KiB/1 MiB checksum workload, become unreachable during a controlled process stop, restart with disposable volumes, read back successfully, and clean to zero objects with containers/helpers/volumes removed. Earlier development attempts are excluded; provider-managed KMS, production resource thresholds, clean-host/disaster recovery, and independent-host evidence remain open |
| Optional memory/workflow service evaluation contract | [Data, Storage, Memory, and Retention](Docs/current/FEATURE_DATA_STORAGE_AND_MEMORY.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`optional_memory_services.yaml`](mas/docs/provenance/optional_memory_services.yaml), [`check_optional_memory_services.py`](mas/scripts/check_optional_memory_services.py), [`optional_memory_services_contract.json`](mas/docs/provenance/optional_memory_services_contract.json); commits `2760c7a`/`5d62ca6`/`0f1db19` | Static candidate contract and exact Qdrant/Temporal adapter contracts pass for Letta, Qdrant, and Temporal with three AIAT-owned stewards, six conformance checks and four measurable metrics each, opaque project namespaces, bounded inputs, scalar-only results, zero enabled candidates, no network/mutation, and scalar-only evidence. Live value, recovery, backup/restore, and removal tests remain open; candidates are not selected or release gates |
| AIAT credentials-manager secret boundary | [`check_credentials_manager_live.py`](mas/scripts/check_credentials_manager_live.py), [`test_check_credentials_manager_live.py`](mas/scripts/tests/test_check_credentials_manager_live.py), [scalar evidence](mas/docs/provenance/credentials_manager_live_evidence.json), [release ledger](mas/docs/provenance/release_ledger.yaml); commits `43ffcf5`/`12ba7c7`/`1808a15`/`d101901`/`a946368`/`f9527b3`/`a90fda2`/`5da200f`/`53660d3`/`4c6f400` | The correctly invoked private Compose probe (`--live --compose-local --json`) runs the production `CredentialsManager` against the internal Postgres hostname and passes all 12 checks (fresh scalar read-back 2026-08-21T17:49:10Z): ciphertext-at-rest, metadata redaction, policy denial, approved server-side resolution, one-use approval, rate-limit denial, audit persistence, and zero fixture residue. Key material, values, payloads, and credentials are excluded. This advances AIAT-owned secret management only; provider-managed SSE/KMS, external custody/rotation, clean-host bootstrap, and disaster recovery remain separate operator gates |
| Dashboard information architecture, CEO UX, accessibility, and E2E | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); finite section ACL policy `d405ccb`, fail-closed enforcement/operator proxies `e9b4da4`, project-evidence typecheck repair `fc4f0fa`, operation-selector hardening `e378f40`, bounded artifact/usage evidence reads `2ca5f3d`, stale-refresh retention `6c52552`, governance read-surface stale/retry recovery `52de581`, governance accessibility `f4ae7eb`, Governance denial-state recovery `888fde3`, System Control stale/retry recovery `f445c17`, System Control accessibility `543f392`, System Control denial-state recovery `14968d4`, Project Detail accessibility `40b87dd`, evidence-detail accessibility `32f3a76`, system-visualisation accessibility `ed5e551`, system-visualisation denial-state recovery `db898e7`, PM integrations accessibility `bbd6ba3`, PM integrations denial-state recovery `7373360`, Hiring Board denial-state recovery `553f196`, Credentials denial-state recovery `982c9c0`, CEO Live Feed denial-state recovery `a3cbd99`, Agent Streams denial-state recovery `118ff18`, Container Logs denial-state recovery `156597c`, Metrics denial-state recovery `b64b15e`, System Overview accessibility `c07b4a6`, System Overview source-status recovery `50cee61`, shared identity-resource accessibility `a260e04`, shared identity-resource route matrix `485dfd2`, shared identity-resource denial-state recovery `0974434`, shared EmptyState decorative-icon semantics `24be4ba`, shared ErrorBanner decorative-icon semantics `29b700c`, operator sign-in accessibility `d928834`, Projects list stale/retry recovery `d3482ab`, Project evidence package stale/retry recovery `bc80ad5`, Project evidence package accessibility `89091c1`, Tools catalogue stale/retry recovery `5f4b0eb`, Tools catalogue accessibility `83e39e6`, dead-letter queue stale/retry recovery `823fa6d`, dead-letter queue accessibility `99a19a2`, credentials metadata stale/retry recovery `970f09c`, credentials render-state lint repair `e6e6980`, credentials accessibility `93fdfbc`, Metrics partial/stale/retry recovery `85596b0`, Metrics accessibility `da113af`, Container Logs accessibility `993b1cb`, Agent Streams accessibility `d320383`, Hiring Board accessibility `826b4c5`, CEO Live Feed accessibility `1f947a9`, CEO Command Center chat accessibility `8ffb5df`, Flows list stale/retry recovery `a0faf5b`, flow-editor load/stale/retry recovery `b5098e7`, project-detail first-load/retry recovery `f364763`, project-workspace stale/retry recovery `cb1c665`, Container Logs stale/retry recovery `280d363`, Agent Streams stale/retry recovery `3e8a0ea`, shared identity-resource stale/retry recovery `46eccee`, identity table accessibility `651ad11`, Hiring Board stale/retry recovery `7541b84`, CEO Live Feed stale/retry recovery `1761429`, and CEO Command Center chat stale/retry recovery `beabb95` |
| Dashboard dead-letter queue access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); dead-letter queue read/replay boundary `e6ab3a1`, source-built `dlq-states.spec.ts` 3/3; native/live ACL and DLQ evidence remain open |
| Dashboard Tools catalogue access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); Tools catalogue read boundary `b418f8a`, source-built `tools-states.spec.ts` 3/3; native/live ACL and tool-service evidence remain open |
| Dashboard Flows list access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); Flows list read/delete boundary `3108b02`, source-built `flows-states.spec.ts` 4/4; native/live ACL and flow evidence remain open |
| Dashboard flow-editor access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); flow-editor read/save boundary `392d264`, source-built `flow-editor-states.spec.ts` 4/4; native/live ACL and flow/runtime evidence remain open |
| Dashboard new-flow builder access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); governed catalogue/create/readiness boundary `b07299b`, source-built `flow-builder-states.spec.ts` 3/3; native/live ACL and full WCAG/native-Linux evidence remain open |
| Dashboard Projects list access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); paired project/active-flow read and archive/delete boundary `17d25b0`, source-built `projects-states.spec.ts` 4/4; native/live ACL and project evidence remain open |
| Dashboard Project Detail access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); canonical project-read and workflow/mutation boundary `0671eaa`, source-built `project-detail-states.spec.ts` 4/4; native/live ACL and project evidence remain open |
| Dashboard Project Evidence access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); canonical evidence-package read boundary `00f81b5`, source-built `project-evidence-states.spec.ts` 3/3; native/live ACL and project evidence remain open |
| Dashboard Evidence Detail access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); bounded scalar-read boundary `23e2db9`, source-built `dashboard-evidence-detail.spec.ts` 11/11; native/live ACL and broader evidence certification remain open |
| Dashboard System Overview access-denied recovery | [Dashboard and Operator UX](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md); seven-source control-plane/metrics boundary `b0ab779`, source-built `system-overview-recovery.spec.ts` 1/1 against a local 403 fixture; native/live ACL and full WCAG/native-Linux evidence remain open |
| Local dashboard E2E evidence | [`dashboard_e2e_live.json`](mas/docs/provenance/dashboard_e2e_live.json) — 58/59 Playwright tests pass on the WSL2 Compose stack, including hierarchy communication-policy/path tracing, retained hiring evaluation details, skip-link/mobile navigation focus, identity stale-record/retry, PM integration conflict/stale retry, project-detail stale/retry, and system-visualization partial/offline retry coverage; native-Linux and provider-owned paths remain separate gates |
| Tool authority catalogue and adapter boundary | [Tool Catalogue](tools.md) |
| Worker/runtime declaration, persisted-binding reconciliation, run-lifecycle fixture, selected run-readiness preflight, and durable local run evidence | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [`check_worker_reconciliation.py`](mas/scripts/check_worker_reconciliation.py) (static/`--live`), [`check_worker_run_lifecycle.py`](mas/scripts/check_worker_run_lifecycle.py), [`check_worker_run_postgres_evidence.py`](mas/scripts/check_worker_run_postgres_evidence.py), [`check_worker_run_readiness.py`](mas/scripts/check_worker_run_readiness.py) (fixture/read-only `--live`), [`generate_worker_certification_matrix.py`](mas/scripts/generate_worker_certification_matrix.py), [`test_worker_certification_matrix.py`](mas/packages/mas-core/tests/test_worker_certification_matrix.py), [matrix](mas/docs/provenance/worker_certification_matrix.yaml), [durable evidence](mas/docs/provenance/worker_run_postgres_evidence.json) |
| Worker readiness health-read hardening | [`check_worker_run_readiness.py`](mas/scripts/check_worker_run_readiness.py), [`test_check_worker_run_readiness.py`](mas/scripts/tests/test_check_worker_run_readiness.py), and commits `2eea80a`, `dac268c` |
| Durable worker-run lease/recovery evidence | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_worker_lease_recovery_postgres.py`](mas/scripts/check_worker_lease_recovery_postgres.py), [`test_check_worker_lease_recovery_postgres.py`](mas/scripts/tests/test_check_worker_lease_recovery_postgres.py), [local evidence](mas/docs/provenance/worker_lease_recovery_postgres_evidence.json) |
| Durable in-flight worker-version pinning (complete governed local pin set) | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [Worker-Plane Host Execution](Docs/current/FEATURE_WORKER_HOST_EXECUTION.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), migration [`0042_worker_run_host_binding`](mas/migrations/versions/0042_worker_run_host_binding.py), [`check_worker_version_pinning_postgres.py`](mas/scripts/check_worker_version_pinning_postgres.py), [`test_check_worker_version_pinning_postgres.py`](mas/scripts/tests/test_check_worker_version_pinning_postgres.py), [local evidence](mas/docs/provenance/worker_version_pinning_postgres_evidence.json), commit `7c1ef74` |
| Deterministic worker placement policy with host-plane isolation | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`placement.py`](mas/packages/mas-core/mas_core/worker_registry/placement.py), [`check_worker_placement.py`](mas/scripts/check_worker_placement.py), migration [`0041_worker_host_planes`](mas/migrations/versions/0041_worker_host_planes.py), [local evidence](mas/docs/provenance/worker_placement_contract.json) |
| Durable authenticated worker-host registry with host-plane persistence | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`host_registry.py`](mas/packages/mas-core/mas_core/worker_registry/host_registry.py), migrations [`0037_worker_host_registry`](mas/migrations/versions/0037_worker_host_registry.py) and [`0041_worker_host_planes`](mas/migrations/versions/0041_worker_host_planes.py), [`check_worker_host_registry_postgres.py`](mas/scripts/check_worker_host_registry_postgres.py), [local evidence](mas/docs/provenance/worker_host_registry_postgres_evidence.json) |
| Durable worker-host capacity reservations | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`host_reservations.py`](mas/packages/mas-core/mas_core/worker_registry/host_reservations.py), [`0038_worker_host_reservations.py`](mas/migrations/versions/0038_worker_host_reservations.py), [`check_worker_host_reservations_postgres.py`](mas/scripts/check_worker_host_reservations_postgres.py), [local evidence](mas/docs/provenance/worker_host_reservations_postgres_evidence.json) |
| Durable worker-host multi-host scheduler | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`host_scheduler.py`](mas/packages/mas-core/mas_core/worker_registry/host_scheduler.py), [`check_worker_host_scheduler_postgres.py`](mas/scripts/check_worker_host_scheduler_postgres.py), [local evidence](mas/docs/provenance/worker_host_scheduler_postgres_evidence.json) |
| Durable worker-run host binding | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), migration [`0042_worker_run_host_binding`](mas/migrations/versions/0042_worker_run_host_binding.py), [`run_host_binding.py`](mas/packages/mas-core/mas_core/worker_registry/run_host_binding.py), [`check_worker_run_host_binding_postgres.py`](mas/scripts/check_worker_run_host_binding_postgres.py), [local evidence](mas/docs/provenance/worker_run_host_binding_postgres_evidence.json) |
| Committed worker-plane host execution | [Worker-Plane Host Execution](Docs/current/FEATURE_WORKER_HOST_EXECUTION.md), [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`host_executor.py`](mas/packages/mas-core/mas_core/worker_registry/host_executor.py), [`check_worker_host_execution_postgres.py`](mas/scripts/check_worker_host_execution_postgres.py), [local evidence](mas/docs/provenance/worker_host_execution_postgres_evidence.json) |
| Concurrent multi-host native worker execution and duplicate-effect protection | [Worker-Plane Host Execution](Docs/current/FEATURE_WORKER_HOST_EXECUTION.md), [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_worker_multi_host_execution_postgres.py`](mas/scripts/check_worker_multi_host_execution_postgres.py), [local evidence](mas/docs/provenance/worker_multi_host_execution_postgres_evidence.json), commit `d45e4dd` |
| Local independent-process worker execution | [Worker-Plane Host Execution](Docs/current/FEATURE_WORKER_HOST_EXECUTION.md), [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_worker_independent_process_execution_postgres.py`](mas/scripts/check_worker_independent_process_execution_postgres.py), [`test_check_worker_independent_process_execution_postgres.py`](mas/scripts/tests/test_check_worker_independent_process_execution_postgres.py), [local evidence](mas/docs/provenance/worker_independent_process_execution_postgres_evidence.json), commits `cec6558` and `520c6bf` |
| Fenced worker-host loss and queued-run recovery | [Worker-Plane Host Execution](Docs/current/FEATURE_WORKER_HOST_EXECUTION.md), [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`host_recovery.py`](mas/packages/mas-core/mas_core/worker_registry/host_recovery.py), [`run_host_binding.py`](mas/packages/mas-core/mas_core/worker_registry/run_host_binding.py), [`check_worker_host_loss_queue_recovery_postgres.py`](mas/scripts/check_worker_host_loss_queue_recovery_postgres.py), [local evidence](mas/docs/provenance/worker_host_loss_queue_recovery_postgres_evidence.json) |
| Same-host worker-host loss/recovery soak | [Worker-Plane Host Execution](Docs/current/FEATURE_WORKER_HOST_EXECUTION.md), [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_worker_host_loss_queue_recovery_soak_postgres.py`](mas/scripts/check_worker_host_loss_queue_recovery_soak_postgres.py), [`test_check_worker_host_loss_queue_recovery_soak_postgres.py`](mas/scripts/tests/test_check_worker_host_loss_queue_recovery_soak_postgres.py), [local evidence](mas/docs/provenance/worker_host_loss_queue_recovery_soak_postgres_evidence.json); commit `424805c` repeats the production local recovery checker in three separate child processes with durable reopen, scalar-only projection, and zero-row cleanup. It is not independent-host, provider-outage, sandbox, deployment-load/chaos, or disaster-recovery evidence |
| Selected model-resolution worker-host execution, gateway worker, and terminal attribution | [Worker-Plane Host Execution](Docs/current/FEATURE_WORKER_HOST_EXECUTION.md), [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_worker_host_model_resolution_postgres.py`](mas/scripts/check_worker_host_model_resolution_postgres.py), [`check_gateway_worker_adapter.py`](mas/scripts/check_gateway_worker_adapter.py), [`check_gateway_worker_http_fixture.py`](mas/scripts/check_gateway_worker_http_fixture.py), [`test_gateway_worker_adapter.py`](mas/packages/mas-core/tests/test_gateway_worker_adapter.py), [`test_check_gateway_worker_http_fixture.py`](mas/scripts/tests/test_check_gateway_worker_http_fixture.py), [`test_worker_model_attribution.py`](mas/packages/mas-core/tests/test_worker_model_attribution.py), [`worker_manifest.py`](mas/packages/mas-core/mas_core/protocols/worker_manifest.py), [`runtime_catalog.py`](mas/packages/mas-core/mas_core/worker_registry/runtime_catalog.py), [`check_worker_reconciliation.py`](mas/scripts/check_worker_reconciliation.py), [host evidence](mas/docs/provenance/worker_host_model_resolution_postgres_evidence.json), [gateway fixture evidence](mas/docs/provenance/gateway_worker_adapter_fixture.json), [gateway HTTP evidence](mas/docs/provenance/gateway_worker_http_fixture.json); `080ee18` adds the bounded AIAT gateway worker fixture, `f6baebc` registers its transport contract, `cec1e4c` hardens lifecycle/input bounds, `cbbfe56` certifies the real client HTTP boundary/retry path, `199eb5b` rejects missing/incomplete/mismatched provider/model usage before terminal evidence persistence, and `8ed53df` carries the production gateway adapter through durable Postgres host execution |
| Explicit live worker-plane provider boundary | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_gateway_worker_provider_live.py`](mas/scripts/check_gateway_worker_provider_live.py), [`test_check_gateway_worker_provider_live.py`](mas/scripts/tests/test_check_gateway_worker_provider_live.py), [live evidence](mas/docs/provenance/gateway_worker_provider_live.json) | `f999695` adds a fail-closed, explicit-opt-in runner that reads `/v1/models`, requires a selected exact model and operator opt-in, and drives one bounded completion through the real host executor/controller/adapter chain with scalar secret-safe output. Retained certificate `90c3e5d` records one listed-model check and one successful `llama-3.3-70b-versatile` completion with `SUCCEEDED` settlement and binding/reservation release. Durable Postgres, independent-host, sandbox, recovery, and provider mail-edge evidence remain open |
| Local gateway-worker/mail-edge composition | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [Trace Evidence and Retention](Docs/current/FEATURE_TRACE_EVIDENCE_AND_RETENTION.md), [Mail-Edge Observability](Docs/current/FEATURE_MAIL_EDGE_OBSERVABILITY.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_gateway_worker_mail_edge_fixture.py`](mas/scripts/check_gateway_worker_mail_edge_fixture.py), [`check_gateway_worker_mail_edge_postgres.py`](mas/scripts/check_gateway_worker_mail_edge_postgres.py), [`test_check_gateway_worker_mail_edge_fixture.py`](mas/scripts/tests/test_check_gateway_worker_mail_edge_fixture.py), [`test_check_gateway_worker_mail_edge_postgres.py`](mas/scripts/tests/test_check_gateway_worker_mail_edge_postgres.py), [fixture evidence](mas/docs/provenance/gateway_worker_mail_edge_fixture.json), [durable evidence](mas/docs/provenance/gateway_worker_mail_edge_postgres_evidence.json), [raw-provider evidence](mas/docs/provenance/gateway_worker_mail_edge_provider_postgres_evidence.json), [provider-shaped recovery evidence](mas/docs/provenance/gateway_worker_mail_edge_provider_recovery_postgres_evidence.json), [live evidence](mas/docs/provenance/gateway_worker_provider_mail_edge_live.json); commits `6ebb12c`, `fa42284`, `67f1599`, `0e0a76f`, `1679341`, and `9c7e76d` certify scalar and durable local composition plus signed delegated/raw Resend/Svix ingress, two-attempt local provider-shaped retry, exact fixture attribution, durable provider-message worker/trace correlation, replay/conflict/tamper checks, independent worker/identity reopen, payload-free correlation, and scoped cleanup; `17f6547` plus retained live certificate records one selected live worker/provider call, durable dual-Postgres reopen, raw-ingress delivered/bounced read-back, payload-redacted result persistence, and cleanup; external provider callback/delivery/outage recovery, independent host/process, and sandbox evidence remain open |
| Gateway worker failure classification | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`runtime_adapters.py`](mas/packages/mas-core/mas_core/worker_registry/runtime_adapters.py), [`test_gateway_worker_adapter.py`](mas/packages/mas-core/tests/test_gateway_worker_adapter.py); commits `b2ae516`, `1679341`, and `9c7e76d` classify bounded input, transient gateway, permanent provider failures, and the durable local one-retry path with secret-safe metadata; external provider recovery remains open |
| Gateway worker host-executor composition | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [Trace Evidence and Retention](Docs/current/FEATURE_TRACE_EVIDENCE_AND_RETENTION.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_gateway_worker_host_fixture.py`](mas/scripts/check_gateway_worker_host_fixture.py), [`test_check_gateway_worker_host_fixture.py`](mas/scripts/tests/test_check_gateway_worker_host_fixture.py), [evidence](mas/docs/provenance/gateway_worker_host_fixture.json); commit `38c99f4` certifies bounded in-memory host admission/claim/controller/gateway settlement/release and payload-free scalar trace coverage; durable host, external provider, independent-host, sandbox, and live recovery evidence remain open |
| Gateway worker host failure settlement | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [Trace Evidence and Retention](Docs/current/FEATURE_TRACE_EVIDENCE_AND_RETENTION.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`check_gateway_worker_host_failure_fixture.py`](mas/scripts/check_gateway_worker_host_failure_fixture.py), [`test_check_gateway_worker_host_failure_fixture.py`](mas/scripts/tests/test_check_gateway_worker_host_failure_fixture.py), [evidence](mas/docs/provenance/gateway_worker_host_failure_fixture.json); commit `2abc02a` certifies bounded transient/permanent gateway settlement, binding release, and secret-safe status/cause metadata; automatic live retry, external provider recovery, durable host, and sandbox evidence remain open |
| Durable worker-host fencing and expired-host recovery | [Worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md), [P2 scale plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md), [`host_recovery.py`](mas/packages/mas-core/mas_core/worker_registry/host_recovery.py), [`0039_worker_host_fencing.py`](mas/migrations/versions/0039_worker_host_fencing.py), [`check_worker_host_recovery_postgres.py`](mas/scripts/check_worker_host_recovery_postgres.py), [local evidence](mas/docs/provenance/worker_host_recovery_postgres_evidence.json) |
| Model-profile catalogue and read-only gateway route | [`/model-profiles/catalogue`](mas/apps/orchestrator-api/orchestrator_api/main.py), [Governance proxy](mas/apps/mas-dashboard/app/api/governance/model-profiles/catalogue/route.ts), [`test_model_profile_catalogue.py`](mas/apps/orchestrator-api/tests/test_model_profile_catalogue.py), [`check_model_gateway_readiness.py`](mas/scripts/check_model_gateway_readiness.py), and refreshed [`model_profile_catalogue_live.json`](mas/docs/provenance/model_profile_catalogue_live.json) plus [`model_gateway_readiness_live.json`](mas/docs/provenance/model_gateway_readiness_live.json) (`381dbcc`/`04521e7`/`f6ed16f`: retained historical 93/93 approved coverage after exact unreferenced smoke-fixture cleanup; active catalogue now has 92 entries after retired Groq model removal, with nine `/v1/models` entries and all five AIAT aliases; no dispatch/provider call) |
| Default worker implementation binding matrix | [`check_default_worker_bindings.py`](mas/scripts/check_default_worker_bindings.py), [`test_default_worker_bindings.py`](mas/packages/mas-core/tests/test_default_worker_bindings.py), [worker feature specification](Docs/current/FEATURE_WORKERS_STEWARDS_AND_MODELS.md) |
| Default runtime packaging contract | [`check_runtime_install_profile.py`](mas/scripts/check_runtime_install_profile.py), [`pyproject.toml`](mas/apps/orchestrator-api/pyproject.toml), [`uv.lock`](mas/uv.lock), and [orchestrator Dockerfile](mas/infra/docker/Dockerfile.orchestrator-api) |
| Optional Microsoft Agent Framework/MCP compatibility and isolated certification | [`runtime_compatibility.yaml`](mas/docs/provenance/runtime_compatibility.yaml), [`maf_compatibility.py`](mas/packages/mas-core/mas_core/worker_registry/maf_compatibility.py), [`check_runtime_compatibility.py`](mas/scripts/check_runtime_compatibility.py), [`check_maf_runtime.py`](mas/scripts/check_maf_runtime.py), [`maf_runtime_certification.json`](mas/docs/provenance/maf_runtime_certification.json), and the [optional profile](mas/infra/runtime/maf/README.md) |
| Default worker steward lifecycle contract | [`check_worker_steward_contract.py`](mas/scripts/check_worker_steward_contract.py), [`ExternalWorkerSteward`](mas/packages/mas-core/mas_core/worker_registry/steward.py), [worker matrix](mas/docs/provenance/worker_certification_matrix.yaml) |
| Selected steward/candidate certification-readiness preflight | [`check_worker_steward_readiness.py`](mas/scripts/check_worker_steward_readiness.py), [`worker_steward_readiness.py`](mas/packages/mas-core/mas_core/worker_registry/worker_steward_readiness.py), [`test_worker_steward_readiness.py`](mas/packages/mas-core/tests/test_worker_steward_readiness.py) |
| Team-runner agent→worker manifest identity bindings | [`check_team_worker_manifest_refs.py`](mas/scripts/check_team_worker_manifest_refs.py), [`team_manifest_refs.py`](mas/packages/mas-core/mas_core/worker_registry/team_manifest_refs.py), [`team_runner/main.py`](mas/apps/team-runner/team_runner/main.py), [`agent_runtime/config.py`](mas/packages/mas-core/mas_core/agent_runtime/config.py), [`test_team_worker_manifest_refs.py`](mas/packages/mas-core/tests/test_team_worker_manifest_refs.py), [`test_team_config.py`](mas/apps/team-runner/tests/test_team_config.py), [`mas/teams/`](mas/teams/) |
| Third-party and production-image metadata/evidence | [Third-party notices](THIRD_PARTY_NOTICES.md), [component provenance](mas/docs/provenance/third_party_components.yaml), [production images](mas/docs/provenance/production_images.yaml), [image budgets](mas/infra/docker/image-budgets.yaml), [`check_image_provenance.py`](mas/scripts/check_image_provenance.py) (`2804a9f` strict static inventory), [`check_image_budgets.py`](mas/scripts/check_image_budgets.py) |
| Deterministic API/protocol/dashboard/Python SDK contracts | [API contract artifact](mas/schemas/http/orchestrator.openapi.json), [protocol schema](mas/packages/mas-core/schemas/protocol/aiat.v1.schema.json), [dashboard types](mas/apps/mas-dashboard/lib/generated/orchestrator-api.ts), [Python SDK](mas/packages/mas-api-sdk/mas_api_sdk/generated.py), [contract provenance](mas/docs/provenance/api_contract.yaml), [`check_api_contract.py`](mas/scripts/check_api_contract.py), [`generate_typescript_api.py`](mas/scripts/generate_typescript_api.py), [`generate_python_api.py`](mas/scripts/generate_python_api.py); `8f46ed1` reconciles the runtime and checked-in `aiat_gateway` transport enum |
| Executive model/budget reconciliation and role views | [`aiat.executive-reconciliation.v1` / `aiat.executive-views.v1`](mas/packages/mas-core/mas_core/observability/executive_reconciliation.py), [`/executive/reconciliation`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/executive/views/{role}`](mas/apps/orchestrator-api/orchestrator_api/main.py), [System Overview](<mas/apps/mas-dashboard/app/(dashboard)/page.tsx>) |
| Executive write actions | [`aiat.executive-action.v1`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/executive/actions/cfo/model-overrides`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/executive/actions/cto/worker-runs`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/executive/actions/ceo/privileged-actions`](mas/apps/orchestrator-api/orchestrator_api/main.py), [dashboard proxies](mas/apps/mas-dashboard/app/api/executive/actions/) |
| CEO evidence envelope and citation route | [`aiat.ceo-evidence.v1`](mas/apps/orchestrator-api/orchestrator_api/main.py), [CEO chat](<mas/apps/mas-dashboard/app/(dashboard)/ceo/chat/page.tsx>), [dedicated evidence record](<mas/apps/mas-dashboard/app/(dashboard)/evidence/[kind]/[id]/page.tsx>), [`test_ceo_chat.py`](mas/apps/orchestrator-api/tests/test_ceo_chat.py) |
| External-account action policy fixture | [`aiat.external-account-action-policy.v1`](mas/apps/identity-service/identity_service/external_accounts/service.py), [`check_external_account_action_policy.py`](mas/scripts/check_external_account_action_policy.py), [`test_external_account_action_policy.py`](mas/packages/mas-core/tests/test_external_account_action_policy.py) |
| External-account lifecycle fixture | [`aiat.external-account-lifecycle.v1`](mas/scripts/check_external_account_lifecycle.py), [`check_external_account_lifecycle.py`](mas/scripts/check_external_account_lifecycle.py), [`test_external_account_lifecycle.py`](mas/packages/mas-core/tests/test_external_account_lifecycle.py) |
| Identity-provider mocked conformance | [`aiat.identity-provider-conformance.v1`](mas/scripts/check_identity_provider_conformance.py), [`test_check_identity_provider_conformance.py`](mas/scripts/tests/test_check_identity_provider_conformance.py), [`test_provider_adapters.py`](mas/apps/identity-service/tests/test_provider_adapters.py); `c568b87` |
| Outbound-mail lifecycle fixture | [`aiat.outbound-mail-lifecycle.v1`](mas/scripts/check_outbound_mail_lifecycle.py), [`check_outbound_mail_lifecycle.py`](mas/scripts/check_outbound_mail_lifecycle.py), [`test_outbound_mail_lifecycle.py`](mas/packages/mas-core/tests/test_outbound_mail_lifecycle.py) |
| Built-in PM/SCM adapter declarations | [`aiat.provider-adapter-declarations.v1`](mas/scripts/check_provider_adapter_declarations.py), [`check_provider_adapter_declarations.py`](mas/scripts/check_provider_adapter_declarations.py), [`test_provider_adapter_declarations.py`](mas/packages/mas-core/tests/test_provider_adapter_declarations.py) |
| Built-in PM/SCM mocked HTTP conformance | [`aiat.provider-adapter-http-conformance.v1`](mas/scripts/check_provider_adapter_http_conformance.py), [`check_provider_adapter_http_conformance.py`](mas/scripts/check_provider_adapter_http_conformance.py), [`test_provider_adapter_http_conformance.py`](mas/packages/mas-core/tests/test_provider_adapter_http_conformance.py) |
| Prompt/tool reconciliation and governed review/privileged adapters | [`check_prompt_tool_reconciliation.py`](mas/scripts/check_prompt_tool_reconciliation.py), [`mas/prompts/`](mas/prompts/), [`review.submit`](mas/apps/tool-service/tool_service/tools/project.py), [`privileged_ops.request`](mas/apps/tool-service/tool_service/tools/project.py) |
| Versioned flow-node schemas and evidence policies | [`generate_flow_node_schemas.py`](mas/scripts/generate_flow_node_schemas.py), [node schema artifact](mas/schemas/workflow/flow_nodes.v1.json), [`/flows/node-schemas`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/evidence-policies`](mas/apps/orchestrator-api/orchestrator_api/main.py) |
| Evidence-policy scope resolution fixture | [`resolve_evidence_policy_selection`](mas/packages/mas-core/mas_core/workflow/evidence.py), [`check_evidence_policy_resolution.py`](mas/scripts/check_evidence_policy_resolution.py), [`test_evidence_policy_resolution.py`](mas/packages/mas-core/tests/test_evidence_policy_resolution.py) |
| Project evidence package fixture | [`check_project_evidence_package.py`](mas/scripts/check_project_evidence_package.py), [`aiat.project-evidence-package.v1`](mas/packages/mas-core/mas_core/workflow/evidence.py), project workspace/read model group `1112d5e`, and source-built evidence-page accessibility group `89091c1` |
| Governed asynchronous flow-task binding | [`worker_binding.py`](mas/packages/mas-core/mas_core/workflow/worker_binding.py), [`check_flow_worker_binding.py`](mas/scripts/check_flow_worker_binding.py), [`test_flow_worker_binding.py`](mas/packages/mas-core/tests/test_flow_worker_binding.py), and the governed `flow_node_action` route |
| Flow worker-binding review status | [Governed Flow Worker-Binding Status](Docs/current/FLOW_WORKER_BINDING_STATUS.md) |
| Flow execution semantics review status | [Flow Execution Semantics Status](Docs/current/FLOW_EXECUTION_SEMANTICS_STATUS.md), [`check_flow_execution_semantics.py`](mas/scripts/check_flow_execution_semantics.py), [`test_flow_execution_semantics.py`](mas/packages/mas-core/tests/test_flow_execution_semantics.py); switch-node activation/selection is covered by the live certificate below |
| Live flow runtime execution/recovery | [`check_flow_runtime_live.py`](mas/scripts/check_flow_runtime_live.py), [`test_check_flow_runtime_live.py`](mas/scripts/tests/test_check_flow_runtime_live.py), [`flow_engine.py`](mas/packages/mas-core/mas_core/workflow/flow_engine.py), scalar evidence [`flow_runtime_live_evidence.json`](mas/docs/provenance/flow_runtime_live_evidence.json), commit `27247f4` | Local Compose API certificate passes 12/12 parallel/join/switch/cancel/timeout/escalation/safe-retry cases and removes two flow plus three project fixtures with zero residue; native watchdog, cold-crash, worker-canary, sandbox, and provider recovery remain separate |
| Flow node-schema and topology status | [Flow Node Schema and Topology Status](Docs/current/FLOW_NODE_SCHEMA_TOPOLOGY_STATUS.md), [`node_schema.py`](mas/packages/mas-core/mas_core/workflow/node_schema.py), [`check_flow_topology.py`](mas/scripts/check_flow_topology.py), [`test_flow_node_schema.py`](mas/packages/mas-core/tests/test_flow_node_schema.py) |
| Generated flow-node schema artifacts | [Flow Node Schema Generation Status](Docs/current/FLOW_NODE_SCHEMA_GENERATION_STATUS.md), [`generate_flow_node_schemas.py`](mas/scripts/generate_flow_node_schemas.py), [JSON catalogue](mas/schemas/workflow/flow_nodes.v1.json), [dashboard TypeScript catalogue](mas/apps/mas-dashboard/lib/generated/flow-node-schemas.ts), [`test_flow_node_schema_generation.py`](mas/packages/mas-core/tests/test_flow_node_schema_generation.py) |
| Canonical reusable flow templates | [Canonical Flow Template Status](Docs/current/FLOW_TEMPLATE_STATUS.md), [`templates.py`](mas/packages/mas-core/mas_core/workflow/templates.py), [`/flow-templates`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/flows/from-template`](mas/apps/orchestrator-api/orchestrator_api/main.py), [dashboard proxy](mas/apps/mas-dashboard/app/api/flow-templates/route.ts), [`test_flow_templates.py`](mas/packages/mas-core/tests/test_flow_templates.py) |
| Flow definition portability | Schema/retry hardening `234adfb`; [Flow Definition Portability Status](Docs/current/FLOW_DEFINITION_PORTABILITY_STATUS.md), [`definition_tools.py`](mas/packages/mas-core/mas_core/workflow/definition_tools.py), [`/flows/{flow_id}/export`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/flows/diff`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/flows/import`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`test_flow_definition_lifecycle_api.py`](mas/apps/orchestrator-api/tests/test_flow_definition_lifecycle_api.py) |
| PM inbound canary and activation governance | [PM inbound canary status](Docs/current/PM_INBOUND_CANARY_STATUS.md), [`/integrations/inbound-canaries/{plan_id}/replay-verified-event`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`AgentStorage.update_issue_with_pm_projections`](mas/packages/mas-core/mas_core/memory/storage.py), [`test_pm_control_plane.py`](mas/apps/orchestrator-api/tests/test_pm_control_plane.py) |
| Saved-definition legacy-task migration | [Flow Legacy-Task Migration Status](Docs/current/FLOW_LEGACY_TASK_MIGRATION_STATUS.md), [`/flows/{flow_id}/migrate-legacy-tasks`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`migrate_legacy_task_aliases`](mas/packages/mas-core/mas_core/workflow/node_schema.py), [dashboard proxy](mas/apps/mas-dashboard/app/api/flows/[id]/migrate-legacy-tasks/route.ts), [`test_flow_legacy_migration.py`](mas/apps/orchestrator-api/tests/test_flow_legacy_migration.py) |
| Evidence-preserving flow-instance migration | [Flow Instance Migration Status](Docs/current/FLOW_INSTANCE_MIGRATION_STATUS.md), [`/flows/instances/{instance_id}/migrate`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`migrate_flow_instance`](mas/packages/mas-core/mas_core/memory/storage.py), [dashboard proxy](mas/apps/mas-dashboard/app/api/flows/instances/[id]/migrate/route.ts), [`test_flow_instance_migration_api.py`](mas/apps/orchestrator-api/tests/test_flow_instance_migration_api.py) |
| Flow-instance recovery probe status | [Flow-Instance Recovery Probe Status](Docs/current/FLOW_INSTANCE_RECOVERY_STATUS.md), [`check_flow_instance_recovery.py`](mas/scripts/check_flow_instance_recovery.py), [`test_flow_instance_recovery.py`](mas/packages/mas-core/tests/test_flow_instance_recovery.py) |
| Durable flow-instance recovery certificate | [`check_flow_instance_recovery_postgres.py`](mas/scripts/check_flow_instance_recovery_postgres.py), [`test_check_flow_instance_recovery_postgres.py`](mas/scripts/tests/test_check_flow_instance_recovery_postgres.py), [retained Postgres evidence](mas/docs/provenance/flow_instance_recovery_postgres_evidence.json), commit `1f20132` |
| Workflow watchdog and safe-recovery review status | [Workflow Watchdog and Safe-Recovery Status](Docs/current/WORKFLOW_WATCHDOG_RECOVERY_STATUS.md), [`check_workflow_watchdog_recovery.py`](mas/scripts/check_workflow_watchdog_recovery.py), [`test_workflow_watchdog_recovery.py`](mas/packages/mas-core/tests/test_workflow_watchdog_recovery.py), deterministic cancellation/escalation/timeout/fail-closed extension `9972b3b` |
| Request/message trace propagation | Core/router group `5bc0aae`; API/storage integration `84a1c01`; worker trace/span context persistence `ceb7011`; [`propagate_trace_context`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`propagate_trace_context`](mas/apps/message-router/message_router/main.py), [`propagate_trace_context`](mas/apps/tool-service/tool_service/main.py), [`AgentBase._dispatch`](mas/packages/mas-core/mas_core/agent_runtime/base.py), [API test](mas/apps/orchestrator-api/tests/test_trace_propagation.py), [router test](mas/apps/message-router/tests/test_trace_propagation.py), [tool test](mas/apps/tool-service/tests/test_trace_propagation.py), [agent/SDK tests](mas/packages/mas-core/tests/test_phase4_5.py) |
| Cross-service trace evidence and retention planning | Integration group `84a1c01`; worker artifact/usage correlation `ceb7011`; bounded incident projection `c357fdf`; worker/mail-edge evidence join `1d8aed5`; durable local worker-run evidence `acd3f06`; local Postgres retention certificate `96f5fc0`; [`aiat.trace-evidence.v1`](mas/packages/mas-core/mas_core/observability/trace_evidence.py), [`aiat.trace-incident.v1`](mas/packages/mas-core/mas_core/observability/trace_incident.py), [`aiat.native-trace-span.v1`](mas/packages/mas-core/mas_core/observability/native_spans.py), [`aiat.trace-retention-plan.v1`](mas/packages/mas-core/mas_core/observability/retention.py), [`aiat.worker-mail-edge-coverage.v1`](mas/packages/mas-core/mas_core/observability/worker_trace_coverage.py), [`/observability/traces/{trace_id}`](mas/apps/orchestrator-api/orchestrator_api/main.py), signed identity delivery-attempt correlation [`identity_client.py`](mas/apps/orchestrator-api/orchestrator_api/identity_client.py), [`check_trace_evidence.py`](mas/scripts/check_trace_evidence.py), [`check_trace_incident.py`](mas/scripts/check_trace_incident.py), [`check_worker_mail_edge_coverage.py`](mas/scripts/check_worker_mail_edge_coverage.py), [`check_worker_run_postgres_evidence.py`](mas/scripts/check_worker_run_postgres_evidence.py), [`check_live_trace_observability.py`](mas/scripts/check_live_trace_observability.py), [`check_native_trace_spans.py`](mas/scripts/check_native_trace_spans.py), [`check_trace_retention.py`](mas/scripts/check_trace_retention.py), [`check_trace_retention_execution.py`](mas/scripts/check_trace_retention_execution.py), [`check_api_observability.py`](mas/scripts/check_api_observability.py), [local live transport evidence](mas/docs/provenance/trace_observability_live.json), [durable worker evidence](mas/docs/provenance/worker_run_postgres_evidence.json), [local retention evidence](mas/docs/provenance/trace_retention_execution_live.json), [trace evidence tests](mas/packages/mas-core/tests/test_trace_evidence.py) |
| Trace retention review status | [Trace Retention Review Status](Docs/current/TRACE_RETENTION_REVIEW_STATUS.md) |
| Trace retention execution rehearsal | [`aiat.trace-retention-execution.v1`](mas/packages/mas-core/mas_core/observability/retention_execution.py), [`PostgresNativeTraceRetentionStore`](mas/packages/mas-core/mas_core/observability/postgres_retention.py), [`check_trace_retention_execution.py`](mas/scripts/check_trace_retention_execution.py), and focused tests (`01996c9`, typed parity `57e13cb`, hold snapshot `15054ba`, typed audit `5d71309`, registry read adapter `67f5eae`, local certificate `96f5fc0`; evidence [`trace_retention_execution_live.json`](mas/docs/provenance/trace_retention_execution_live.json)) |
| SLO and capacity forecast read models | Integration group `84a1c01`; [`aiat.slo-policy.v1` / `aiat.slo-report.v1` / `aiat.capacity-forecast.v1`](mas/packages/mas-core/mas_core/observability/slo.py), [`/observability/slo`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`/observability/capacity/forecast`](mas/apps/orchestrator-api/orchestrator_api/main.py), [`check_slo_capacity.py`](mas/scripts/check_slo_capacity.py), signed identity mail projection [`identity_client.py`](mas/apps/orchestrator-api/orchestrator_api/identity_client.py) |
| Immediate release-truth and security work | [P0 Release Integrity Plan](Docs/current/plans/P0_RELEASE_INTEGRITY_PLAN.md) |
| Current P0 implementation evidence and open gates | [P0 Release Integrity Status](Docs/current/P0_RELEASE_INTEGRITY_STATUS.md) |
| Current implementation/release evidence ledger | [AIAT Current Release Ledger](mas/docs/AIAT_CURRENT_RELEASE_LEDGER.md) |
| Machine-readable release evidence aggregation | [`check_release_ledger.py`](mas/scripts/check_release_ledger.py), [`check_release_environment.py`](mas/scripts/check_release_environment.py), [`check_operator_pins.py`](mas/scripts/check_operator_pins.py) (`dd857ae`), [`check_image_provenance.py`](mas/scripts/check_image_provenance.py) (`2804a9f` strict inventory), [`check_image_budgets.py`](mas/scripts/check_image_budgets.py), [`check_metric_series_budget.py`](mas/scripts/check_metric_series_budget.py), [`check_docs_index.py`](mas/scripts/check_docs_index.py), [release-ledger inventory](mas/docs/provenance/release_ledger.yaml) |
| Guarded self-improvement candidate detection | [`aiat.self-improvement-candidate-detection.v1`](mas/packages/mas-core/mas_core/workflow/improvement_candidates.py), [`check_self_improvement_candidates.py`](mas/scripts/check_self_improvement_candidates.py), [`test_improvement_candidates.py`](mas/packages/mas-core/tests/test_improvement_candidates.py) |
| Native-Linux P0 exit procedure | [P0 Native-Linux Exit Runbook](mas/docs/P0_NATIVE_LINUX_EXIT_RUNBOOK.md) |
| Complete the default personal-instance experience | [P1 Default Programme Completion Plan](Docs/current/plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md) |
| Scale, storage migration, optional services, and self-improvement | [P2 Scale, Storage, and Guarded Autonomy Plan](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md) |

## 2. Delivery principles

1. Harden and complete what exists before replacing it.
2. Code, schemas, manifests, source/version provenance, and evidence must agree; licence data is informational metadata and never an activation gate.
3. AIAT remains the sole control plane; integrations remain adapters/projections.
4. Governance shells remain AIAT-owned; specialist execution remains adapter-backed.
5. Missing or contradictory mandatory evidence blocks activation.
6. Human-only actions are never simulated to obtain certification.
7. No open Critical defect ships.
8. A roadmap item is complete only when its acceptance evidence is durable and current.

## 3. Current implementation baseline

The codebase already includes:

- custom orchestrator, router, tool service, dashboard, team runners, identity service, and PM gateway;
- versioned company manifests, typed policy fields (`e0f0aee`), 11 authority/manager teams, budgets, permissions, and org graph;
- 39 non-placeholder worker manifests plus two placeholders;
- universal `aiat.worker.v1`, worker-run controller, stewards, candidates, certification, compatibility matrices, canary, rollback, and a deterministic controller lifecycle fixture;
- read-only selected `aiat.worker-run-readiness.v1` preflight with explicit
  worker/project/profile/assignment/budget/sandbox/health blockers; live
  worker dispatch and certification remain separate gates. The live checker
  fails closed on unavailable or malformed health evidence with the stable
  `read_worker_health_unavailable` blocker (`2eea80a`);
- read-only selected `aiat.worker-steward-readiness.v1` preflight with explicit
  worker/candidate/steward/provenance/security/evidence blockers; candidate
  generation, certification, approval, activation, rollout, and dispatch remain
  separate gates;
- explicit `worker_manifest_ref` bindings for all 39 team-runner agents; the
  static identity reconciliation is separate from runtime registration,
  activation, and live certification;
- production team-runner startup repeats the read-only reconciliation against
  mounted worker manifests and carries exact references into agent config and
  health metadata (`569231f`); missing or mismatched declarations fail closed;
- visual flows with nine node types and durable instances/executions;
- project/document/review/approval/sprint/issue/KPI/context/evidence workspaces;
- LiteLLM/OmniRoute gateway and analytics paths;
- a target-specific monitoring adapter that emits a bounded LiteLLM/OmniRoute
  analytics plan while keeping Prometheus-compatible output optional;
- identity/mail/external-account/browser-session and credential boundaries;
- provider-neutral PM/SCM control plane with YouTrack live READ_ONLY evidence;
- Postgres/pgvector, Redis Streams/cache, MinIO, DLQ/recovery, and extensive tests.
- provider-neutral `aiat.object-store-conformance.v1` fixture and deterministic
  offline report for scoped artifact integrity and isolation;
- canonical runtime catalogue plus CI reconciliation for all 39 worker manifests,
  default-company references, OpenCode Compose/version links, provenance, and
  metadata-only notices.
- the authenticated local Compose worker reconciliation (`80e0ca3`) now matches all 39
  persisted default-worker rows with zero missing rows or binding mismatches;
  the cleanup fixture no longer deletes the canonical `test_evaluation_worker`,
  and the container default-company manifest bootstrap now resolves both source
  and image layouts. Evidence: [`worker_reconciliation_live.json`](mas/docs/provenance/worker_reconciliation_live.json).
- default worker manifests expose normally selectable scanner, PM-provider, and
  DevOps adapters (including TruffleHog, Plane/OpenProject, and Ansible);
  starting profiles are technical packaging choices and no licence-derived
  exclusion remains.
- the bounded `security.scan` adapter now supports `semgrep`, `skillspector`,
  and `trufflehog` aliases through the configured sandbox process, with output
  limits and the same audit/grant/rate/approval controls as the existing
  scanner path. Commit `583796f` additionally normalizes malformed or
  non-object Semgrep JSON into stable degraded results rather than generic
  registry errors, and `7e41ea6` extends that boundary to empty Semgrep output
  and empty or wrong-shape SkillSpector JSON while preserving unavailable
  sandbox errors. Commit `7ff464d` also normalizes empty, malformed, or
  non-object successful responses from the configured sandbox adapter without
  retaining raw output; `31a4cd2` adds stable infrastructure reasons for
  direct gVisor runtime probe timeout/failure, invalid runtime metadata, and
  container launch failure without retaining raw exception text. Findings
  review and exact scanner certification remain separate gates. Commit
  `f04a71a` also scrubs the sandbox runner's malformed-request, subprocess,
  and unexpected-error paths into scalar reason codes without an `error` field.
- `document.ingest` uses Docling through the optional extensions profile when
  installed and returns an explicit, usable degraded `plain_text_fallback`
  result otherwise; missing Docling is not treated as a tool or licence gate.
- typed company policy values are projected into runner prompt timestamps,
  schedule defaults, clock-tool responses, dashboard display, and Compose
  environment defaults; scheduler/display fallback hardening is committed as
  `ee1361f` and durable records remain UTC.
- the generated dashboard and Python SDK contract surfaces both contain 137
  models and 271 operation records tied to the same OpenAPI/provenance hash;
  the three role-scoped executive action routes and typed retention-plan
  response are included in that export. Commit `8f46ed1` reconciles the
  checked-in `aiat.v1` `WorkerManifest.transport` enum with the runtime
  `aiat_gateway` transport and updates the protocol provenance hash without
  changing the API path/model/operation counts.
- the 11 shipped authority/manager prompts resolve only concrete, policy-allowed
  tools; review submissions publish canonical `REVIEW_RESPONSE` envelopes and
  privileged CEO requests use the audited control-plane route.
- the checked-in worker matrix covers all 39 manifests and distinguishes
  declaration, security evidence, runtime dependencies, and live-certification
  work without turning licence metadata into a gate.
- `scripts/check_default_worker_bindings.py --json` reconciles the 15 documented
  default worker slots with their department, runtime tier, transport,
  isolation, runtime-catalogue support pair, capability, adapter configuration,
  runtime/integration adapter entrypoints, and required tools. It is a
  deterministic implementation-coherence check; it does not claim installed
  runtimes, security/canary/live-run evidence, and licence metadata remains
  informational only.
- certification persistence now records steward-owned compatibility matrices
  alongside the candidate/certification evidence; the domain fixture covers
  both externally sourced default workers without claiming live certification.
  The steward fixture now also blocks a regressing replacement and preserves
  the active immutable pointers when rollback happens before activation; its
  report is [`worker_steward_contract.json`](mas/docs/provenance/worker_steward_contract.json).
- `scripts/check_release_ledger.py --json` now aggregates the checked-in
  static/contract/recovery verifiers into `aiat.release-ledger.v1`; its live
  profile preserves current network failures and externally blocked evidence,
  and never changes the release decision to pass while scans, live gates, or a
  clean worktree are missing.
- The release ledger bounds every child verifier with a capped timeout
  (`AIAT_RELEASE_CHECK_TIMEOUT_SECONDS`, default 60 seconds for live checks),
  runs independent checks with a bounded four-worker pool (overrideable up to
  16 through `AIAT_RELEASE_LEDGER_WORKERS`), and preserves inventory order
  (`fe97b87`); timed-out live probes are recorded as `blocked`, keeping
  aggregate evidence finite without treating unavailable infrastructure as a pass.
- `scripts/check_docs_index.py --json` verifies the maintained target,
  thirteen-feature/three-plan set, local Markdown links, roadmap references, and the
  personal/internal metadata-only policy; CI and the release ledger fail on
  documentation drift.
- `scripts/check_runtime_install_profile.py --json` reconciles the default
  LangGraph/CrewAI dependency extra, locked versions, runtime-catalogue imports,
  and production Dockerfile install command; it is packaging evidence only and
  does not replace runtime, security, sandbox, canary, or live-run proof.
- `scripts/check_operator_pins.py --json` verifies exact production image
  runtime/CLI declarations and records explicit unavailable reasons for
  host-, optional-, and deployment-supplied capabilities. It is a technical
  reproducibility check and does not inspect or gate OSS licence metadata.
- `scripts/check_worker_steward_contract.py --json` runs the actual steward
  domain through immutable candidate, compatibility-matrix, staged-rollout,
  regression blocking, and pre-activation rollback transitions for every
  externally sourced default worker; its domain fixture does not claim
  persisted database or live worker evidence.
- API steward rehydration restores durable active bundle/adapter pointers and
  fails closed on unknown IDs, keeping restart-time rollback state coherent;
  this is persistence/cache evidence, not live worker certification.
- bounded HTTP trace propagation is implemented in the orchestrator API,
  message router, and tool service with safe incoming-header handling,
  orchestrator/SDK/RouterClient forwarding, response correlation, agent
  message-handler context cleanup, and async-context cleanup; durable native
  core spans now cover transport/model/tool/audit/worker/integration writers,
  while full mail-edge span retention/query evidence is still a P2/live concern.
  The
  operator-only trace-evidence projection now joins task logs, project-usage
  events, durable API request observations, worker-run transition correlations,
  direct trace-correlated model-usage/worker-artifact/integration-evidence
  metadata (with legacy run fallback), PM inbound correlations, and durable
  native transport/model/tool/audit/worker/integration spans, with manifest
  trace sampling/retention metadata, optional safe identity delivery-attempt
  mail spans, and explicit provider mail-edge partial-span notices.
- Versioned descriptive SLO targets and bounded durable-usage cost/token
  forecasts are implemented through operator-only read routes. The
  payload-free API request ledger now feeds the platform `orchestrator_api`
  target, and the signed identity-service delivery-attempt projection can feed
  `mail_delivery` when configured; missing native mail/full-span service
  sources remain explicit `no_data` rather than a false pass.
- The metric-series verifier now emits a complete AIAT label inventory and
  bounded-cardinality policy for every `mas_*` family, rejecting unknown or
  non-bounded labels in the static fixture. Its live parser folds the
  Prometheus histogram `_created` sample into the declared family, and the
  current local scrape passes at 31 bounded series; the durable local
  many-project certificate also passes at 31 bounded series after inserting
  and cleaning up 10,000 Postgres project rows, while clean native-Linux
  release-host scale evidence remains open.
- The bounded project-state metric contract is committed as `90a7d82` and its
  orchestrator lifecycle wiring as `cbeb9db`; resume-time reconciliation also
  has a bounded compatibility fallback for older storage doubles (`541d6e0`);
  creation, transition, decision, retry, watchdog, and archive paths update aggregate state, while resume-time
  reconciliation restores counts from durable project rows without reintroducing
  a `project_id` label.
- `scripts/check_release_environment.py` emits a secret-safe
  `aiat.release-environment.v1` manifest with fourteen release-input hashes,
  including the security-finding review register, tool-version identities,
  environment-presence flags, and a deterministic digest; dirty/frozen-
  worktree state remains explicit release evidence.

The exact OpenCode scan remains a technical blocker: `23e908e` adds a
machine-checked operator review register covering all 316 findings and 54
engine warnings, but it is explicitly not a waiver and the manifests remain
`findings_review_required` until technical dispositions and a passing rerun are
recorded. This roadmap therefore starts with integrity and certification gaps
rather than another architecture rewrite.

## 4. Milestones

### R0 — documentation authority established

**Status:** complete — the authority set and policy are consolidated, and both
the working-tree and clean Git-archive documentation checks pass

- One normative target programme.
- Thirteen current feature specifications.
- Three ordered delivery plans.
- Root roadmap linking the maintained set.
- Repository-checked documentation index and metadata-policy markers.
- Historical documents retained and explicitly consolidated/superseded by decision.

### R1 — release integrity

**Plan:** [P0 Release Integrity](Docs/current/plans/P0_RELEASE_INTEGRITY_PLAN.md)  
**Status:** in progress — metadata-only policy and worker evaluator/manifest
group (`cbdcfa6`), shared certification checks,
scan-state/findings reconciliation, static worker/runtime/provenance
reconciliation, bounded metric label inventory, persisted CEO/service section
ACLs, immutable image-input contract, fail-closed local image identity probe,
tool-service profile split and opt-in browser dependency boundary (`b24ca0c`, `e6ee8b8`), bounded image budgets, read-only persisted default-worker binding
reconciliation, the bounded metric contract (`90a7d82`) and lifecycle wiring
(`cbeb9db`), and the secret-safe release-environment/provenance input group
(`64771b5`) plus the bounded release-ledger aggregator (`eff4eef`)
implemented; `8f46ed1` reconciles the checked-in `aiat.v1`
`WorkerManifest.transport` enum with runtime `aiat_gateway` and records the
matching protocol provenance hash; the historical static ledger run is 52/52 pass
with two pending
technical evidence items and `NO-RELEASE`; the read-only secret-safe
`/system/diagnostics` route, typed retention-plan response, and regenerated
238-path/271-operation API contract are covered by focused tests
(`2860838`, `f8829d6`, `b3fca97`, `9a80c6c`, `8f46ed1`), and the API-facing
`scripts/mas-ctl` status/diagnostics/bootstrap wrapper is covered by six
deterministic CLI cases (`380daf5`); the host-owned per-service restart
boundary is covered by the static operational regression (`2360e07`);
message-router sender role/team coherence
is enforced before dedupe/enqueue with static and mocked-router coverage
(`fb39128`); native/live/release gates remain open
The hierarchy graph communication-policy overlay and source-built allowed/denied
path coverage are implemented in `8b7d9f1`; the focused authenticated hierarchy
and path-tracing E2E passes 1/1 against a current locally rebuilt
`mas/dashboard:overlay` image (`d5f596e`). The `mas.sh` build wrapper now stages
all disposable `.tmp*` paths and fails closed on an incomplete tar context
(`45ee42c`); direct unwrapped WSL Docker-context and release-image evidence
remain separate gates because protected paths can still be traversed there.

The deterministic evidence-package core/resolver/fixtures are reviewed and committed as `a44a1aa`, package-level workflow exports are isolated in `d0472af`, the isolated API/snapshot/policy route group is committed as `cbf00d9` with its router boundary clarified in `33e0384`, bounded dashboard evidence/proxy surfaces are committed as `82bbaeb`, project workspace/read-model composition, durable package upsert, terminal profile learning, and sprint retrospective lineage are committed as `1112d5e`, and the dashboard typecheck repair is committed as `fc4f0fa`; live storage/provider/worker evidence remains a separate gate.

The flow editor's bounded UI recovery is now source-built proven: a failed
first load is explicit and retryable, and a failed refresh retains the last
known canvas before successful Retry (`b5098e7`). Its focused accessibility
baseline now adds semantic editor landmarks and 44px toolbar/palette/config/
generated-form controls (`140af1c`). It now also fails closed on 401/403 flow
reads and saves, preserving only the last successfully loaded canvas as
read-only and hiding mutation controls (`392d264`, source-built matrix 4/4).
This does not certify live flow execution, worker recovery, or provider
integrations.

The project-detail route's bounded UI recovery is also source-built proven: a
failed first project read is explicit, retains backend error detail, and
recovers into the project workspace through Retry (`f364763`). This does not
certify live project/provider/worker generation.

Project Detail now also has a focused accessibility baseline: named
page/loading landmarks, explicit project status, 44px refresh/retry/back and
primary project-view tab targets, and semantic project/workspace tab-panel
relationships are covered 1/1 by the existing source-built recovery test
(`40b87dd`). This is a page-level baseline; full project composition, WCAG,
native-Linux, and live provider/worker evidence remain separate.

Required outcomes:

- [x] licence and redistribution fields are metadata-only in code and cannot block discovery, installation, hiring, activation, rollout, updating, or execution; evaluator diagnostics retain operator notices without score weight or rejection power (`cbdcfa6`), and certification/rollout predicates plus delta integration gates were hardened to use source/version and technical security evidence only (`9b84af3`);
- [x] the historical `LICENSE_REVIEW` label is optional metadata capture; the normal source-review path can continue directly to technical security review;
- [x] worker certification/provenance records use a shared operational predicate;
- [x] coding/tester scan-state contradiction is closed; exact-source Semgrep
  evidence is recorded as findings-review-required and activation remains blocked;
- [x] CEO and human operator identities have tested API section separation; native-Linux network/UI evidence remains open;
- [x] all checked-in worker manifests reconcile with the runtime catalogue, default company references, Compose/OpenCode link, provenance inventory, and metadata-only notices; authenticated local read-only `--live` reconciliation now matches 39/39 persisted `/capabilities/workers` defaults with zero missing rows or binding mismatches; live default-runtime certification remains open;
- [x] deployed team runners use the authenticated control-plane storage API (`43bee16`, typed/fail-closed hardening `22fc21a`) for checkpoints, usage, documents, and COO review persistence without PgBouncer/MinIO/shared-service credentials or private data-plane network membership; checkpoint access is team-scoped, OpenCode is off the runner network, and startup fails closed when storage health is unavailable; the policy-backed matrix contract (`96fb71f`) validates the same protected/allowed rows in static and live modes, the refreshed local WSL2 matrix passes all 11 runners, and evidence is retained at [`provenance/network_boundary_live.json`](mas/docs/provenance/network_boundary_live.json), while native denial/allow evidence remains open;
- [x] production Compose fixed references and Dockerfile bases are digest-pinned or require deployment-supplied immutable `*_IMAGE_REF` values (`7d69fbd`); the non-secret `production-image-lock.example.env` template and complete Compose-variable coverage regression are committed as `1d373ee`; the fail-closed `check_image_provenance.py --live --json` probe compares local `RepoDigests` when Docker/configuration is available; `42b03a3` makes `--require-sbom` validate the declared artifact as structured CycloneDX evidence without inspecting licence metadata; development-only wrapper defaults are isolated in `b9a77e9`; deployment refs, clean-build, SBOM artifact, and scan reconciliation remain open;
- [x] the current WSL2 Docker engine reconciles all ten supplied immutable image references to matching local `RepoDigests` (`75f9be0`, scalar evidence at [`mas/docs/provenance/image_provenance_local_identity.json`](mas/docs/provenance/image_provenance_local_identity.json)); this is local identity evidence only and does not substitute for deployment-supplied SBOM, scan, source/lock, clean-build, or native release evidence;
- team runners are live-proven unable to reach Redis/Postgres/object storage/provider endpoints directly on the refreshed local Linux engine; native-Linux release-host evidence remains open;
- production images and runtimes are live-reconciled against their provenance/SBOM; the structural CycloneDX check is implemented, while clean native-Linux artifact generation and image-to-SBOM/scan identity remain open;
- [x] raw project IDs are removed from metric labels and every AIAT label has a
  declared bounded-cardinality policy; the current local scrape passes at 31
  bounded series after histogram `_created` normalization; runtime lifecycle
  paths record bounded aggregate state and resume-time reconciliation restores
  persisted counts; the durable local many-project scrape certificate passes;
  clean native-Linux release-host scale evidence remains open;
- [x] heavyweight tool image is split or reduced within explicit budgets (`b24ca0c`); [x] local Linux engine measurements pass for both profiles (core 267,957,904 bytes, 26,836 ms/112.3 MiB; extensions 4,155,668,123 bytes, 29,913 ms/137.7 MiB) with retained evidence; clean native-Linux build/pull, compressed archive, generated SBOM/scan artifacts, and vulnerability measurements remain open;
- [x] production runtime/CLI declarations are exact in the operator-pin
  manifest, while host-, optional-, and deployment-supplied capabilities are
  explicitly unavailable until identified; native/live certification remains
  open;
- [x] a current progress/release ledger and secret-safe environment manifest
  replace reliance on the July snapshot; final frozen release certification
  remains open.
- [x] a read-only `/system/diagnostics` route reports database, router,
  tool-service, and optional object-store health with bounded fields and
  payload redaction; dependency failures remain explicit `degraded` states,
  missing storage remains a 503 boundary, and no licence/restriction metadata
  is consulted as a gate (`2860838`).
- [x] `scripts/mas-ctl` provides authenticated `status`, `diagnostics`, and
  fail-closed `bootstrap` commands plus explicit `resume`/`shutdown` actions;
  it does not invoke container lifecycle operations or expose upstream error
  bodies (`380daf5`; executable mode `f8df50e`). Per-service restart remains
  host-owned by Compose/systemd and is verified by `2360e07`.
- [x] message-router publication validates declared sender role/team coherence
  before dedupe/enqueue; workers cannot claim CEO/C-suite trust teams,
  sub-agents require a known parent team, and spoofed direct worker-to-CEO
  paths are covered by policy and mocked-router tests (`fb39128`). Live
  external-router and dashboard hierarchy evidence remain separate.
- [x] hierarchy visualization exposes a sender-role communication-policy
  overlay with color-coded/labeled allowed and denied team paths; dashboard
  typecheck and focused lint/build pass; the focused authenticated hierarchy
  and path-tracing E2E passes 1/1 against a current locally rebuilt
  `mas/dashboard:overlay` image (`d5f596e`). The `mas.sh` wrapper now stages
  all disposable `.tmp*` paths and fails closed on an incomplete context
  (`45ee42c`); direct unwrapped WSL Docker-context and release-image evidence
  remain open while protected paths can still be traversed there.

**Exit:** no Critical defects and every P0 gate has current reproducible evidence.

### R2 — certified default workforce

**Plan:** [P1 Default Programme Completion](Docs/current/plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md)  
**Depends on:** R1
**Status:** pending until R1/P0 exit; deterministic OpenAPI/protocol/dashboard/Python SDK contract exports and CI verification are preparatory work only

The OpenCode sandbox increment (`2c098f5`) extends that readiness contract to the AIAT-owned Compose runtime: internal-only network, no host publication, non-root/read-only execution, capability drop, no-new-privileges, bounded resources, and noexec/nosuid tmpfs are now statically checked. gVisor registration/smoke, network denial, canary, upstream finding disposition, live worker-run, and rollback evidence remain open.

**Progress:** checked-in worker/runtime declarations and a deterministic 39-row certification matrix are reconciled; the worker readiness/binding group `4c5fd68` now includes deterministic generation of the 39-row matrix, 15-slot default binding reconciliation, and static plus local Compose runtime-import checks; regression coverage for generated matrix parity and exact 39-manifest coverage is committed as `a62ddb7`; the new `scripts/check_default_worker_bindings.py --json` contract also reconciles all 15 documented default worker slots with their intended runtime, adapter, transport, isolation, capability, and tool bindings; the shared universal conformance suite now exercises native, LangGraph, and CrewAI bridge adapters; the MAF compatibility, deterministic code-review catalogue, and scanner-alias policy group is committed as `fc528a8`; it provides a fail-closed `agent-framework==1.13.0`/MCP `>=1.27,<2` preflight, the local reviewer default, exact-pin external candidate metadata, and Semgrep/SkillSpector/TruffleHog aliases behind the shared sandbox boundary; the current workspace MCP `1.23.3` and missing optional MAF package are surfaced as activation blockers; `scripts/check_worker_runtime_readiness.py --live --json --compose-local` now probes the running orchestrator image and confirms required LangGraph/CrewAI imports without certifying workers; the reproducible `runtime-default` source/lock/Dockerfile contract and deterministic LangGraph/CrewAI adapter conformance fixtures are committed as `9a10a4b`; `scripts/check_runtime_install_profile.py` reconciles the default LangGraph/CrewAI extra, `uv.lock`, runtime-catalogue imports, and production Dockerfile install command; `scripts/check_worker_steward_contract.py` runs the real steward domain through candidate, compatibility-matrix, staged rollout, and rollback transitions for both externally sourced default workers; certification records compatibility evidence in the same-process steward cache and durable store, while API restart rehydrates persisted rows with profile/capability-shape normalization; the fail-closed `scripts/check_sandbox_runtime_readiness.py` contract and tests are committed as `a24c554`, reconciling all 39 declarations and requiring `runsc` for external workers; `fe6fb8d` adds the deterministic real-controller worker-run lifecycle fixture for checkpoint persistence, pause/resume, cold cancellation/crash normalization, lease expiry/requeue, and artifact/usage ordering; and the bounded `scripts/check_runtime_benchmarks.py --live --json` probe now sends valid deterministic configs, runs package imports off-loop, and passed both LangGraph and CrewAI in the retained [`runtime_benchmarks_live.json`](mas/docs/provenance/runtime_benchmarks_live.json) report. Commit `5553b19` adds the read-only `aiat.worker-run-readiness.v1` preflight for one explicitly selected model-backed worker/project; its fixture passes, while the current local live selection is blocked by inactive workers, a terminal project, missing immutable worker pointers, and a missing company assignment. The lifecycle fixture and readiness preflight remain explicit boundaries: no live worker run, identity provisioning, sandbox runtime, canary, or rollback evidence is claimed. Optional MAF installation/canary, external review-adapter pins, gVisor smoke/network, live worker-run, and rollback evidence remain open.
For this phase, `b937a89` completes the profile implementation and `9bde609`
refreshes installation and deterministic adapter certification in the isolated
optional profile. The remaining MAF item in the summary above is the
default-profile/provider-backed canary and activation gate; the production
workspace MCP pin is intentionally not upgraded.

The worker-readiness hardening `2eea80a` makes unavailable or malformed
selected-worker health responses explicit `read_worker_health_unavailable`
blockers in the live preflight; follow-up `dac268c` also rejects a successful
but empty health payload. Fixture and live reads remain non-mutating.

The checker/test contract is committed as `ad31793`, and bounded off-loop
timeout/error handling is committed as `4d61279`; the current live probe
remains explicitly blocked when the API is unavailable.
The authenticated local `scripts/check_runtime_benchmarks.py --live --json`
probe now passes deterministic LangGraph/CrewAI dependency dry-runs; the
retained report is [`runtime_benchmarks_live.json`](mas/docs/provenance/runtime_benchmarks_live.json).
This remains package benchmark evidence only and does not certify a worker
canary, project run, sandbox, or rollback.

Commit `d9b1262` binds all 39 team-runner agent declarations to exact checked-in
worker manifest IDs. The static checker passes 11 team files and 39 agents
without inferring missing references or registering workers. Runtime
registration, activation, and live certification remain separate.

Commit `569231f` makes the production team-runner entrypoint repeat that
read-only reconciliation against its mounted worker directory before agent
instantiation. The exact reference is retained in `AgentConfig` and health
metadata; missing or mismatched declarations fail closed without registration
or activation.

Commit `adc7b26` adds the read-only `aiat.worker-steward-readiness.v1`
preflight for one explicitly selected external worker/candidate. Its fixture
passes, while the current coding-worker selection is blocked by
`PROVISIONING` steward state, a pending technical scan, and no candidate. The
preflight never generates or certifies a candidate, approves, activates, rolls
out, or dispatches; licence metadata remains informational only.

The new `scripts/check_runtime_adapter_conformance.py --live --json` probe
passes both actual framework adapter classes in Compose (LangGraph `0.6.11`,
CrewAI `1.6.1`) with exact lock parity for bounded no-model
lifecycle/message translation. Commit `c51b37d` closes a real translation gap:
CrewAI now carries project context and message history, and both framework
adapters normalize an absent project ID to `null`; the refreshed scalar
evidence records both fields. Representative model-backed canaries, sandbox,
live worker-run, and rollback evidence remain open.

The document adapter also has a coherent local fallback contract: the optional
Docling extension is used when present, while the core profile returns usable
plain text with an explicit degraded/backend reason when it is absent. Commit
`eadf62c` additionally normalizes empty, malformed, and non-object successful
Docling stdout into stable degraded results rather than generic registry errors.
This is not external Docling certification; installation and live adapter
evidence remain part of the open R2 work.
The Mermaid adapter boundary (`faee65c`) now requires a non-empty render
artifact before reporting success and retains only scalar output metadata;
external Mermaid image installation and representative certification remain
open.
The bounded security adapter also exposes tested `semgrep`, `skillspector`, and
`trufflehog` compatibility aliases; the SDK/manifest forwarding group is
`965ba38`. Worker registry registration and authority-bearing updates now
constrain update-policy values and revalidate persisted capability grants before
mutation (`d8cafbb`; focused worker configuration coverage 66/66).
Commit `583796f` bounds malformed and wrong-shape Semgrep output with explicit
degraded reasons and no raw evidence retention; it does not advance the
findings-review or external scanner-certification gates. Commit `7e41ea6`
also prevents empty successful scanner responses from becoming implicit
zero-finding passes and preserves the canonical fail-closed sandbox result.
Commit `7ff464d` applies the same bounded-output rule to the sandbox adapter
itself, so adapter protocol failures remain explicit degraded results rather
than registry exceptions. Commit `31a4cd2` applies the same scalar, secret-safe
classification to Docker runtime probes and gVisor container launch failures;
the missing-`runsc` result remains fail-closed and live sandbox certification is
still open. Commit `f04a71a` removes raw top-level runner exception text from
the direct CLI boundary as well.
The optional external `code.review` boundary (`10b1af2`) now turns empty,
malformed, and non-object successful stdout into stable degraded results rather
than generic registry errors; exact external review identity and representative
certification remain open.
provider-specific PM/DevOps adapters still need their own conformance evidence.

Required outcomes:

- [x] Compose package/lifecycle and exact lock-parity conformance is recorded
  for the LangGraph and CrewAI adapters at
  [`runtime_adapter_conformance_live.json`](mas/docs/provenance/runtime_adapter_conformance_live.json)
  (LangGraph `0.6.11`, CrewAI `1.6.1`), including project-context and message-
  history preservation after `c51b37d`; representative model-backed canaries,
  sandbox, live-run, and rollback certification remain open.
- [x] sandbox declarations require hardened profiles for external workers and
  have a fail-closed `runsc` registration verifier; host smoke/network and
  Firecracker proof remain live evidence;
- [x] read-only orchestrator runtime benchmark probe sends valid deterministic
  configs, keeps third-party imports off-loop with a bounded timeout, classifies
  unavailable evidence as blocked, and retains a live LangGraph/CrewAI pass;
  dependency dry-runs do not count as worker canaries or live project runs;
- [x] Microsoft Agent Framework has an exact lock, fail-closed preflight, and a
  freshly re-certified isolated profile (`b937a89`, evidence refresh
  `9bde609`); the default workspace pin remains `mcp==1.23.3`, while provider
  configuration, model-backed canary, and live activation remain open;
- [x] Code review has a deterministic local default and exact-pin catalogue;
  external candidate source/revision/version evidence remains open;
- OpenCode coding/testing fully coherent; OpenHands core remains optional;
- document, planning, research, review, security, DevOps, and SRE adapters certified;
- each external worker has a dedicated steward, immutable candidate,
  compatibility matrix, deterministic canary/regression-block/rollback domain
  evidence, and a separate open live-certification gate;
- [x] deterministic controller fixture covers pause/cancel/checkpoint/lease/artifact ordering; live worker-run, database, sandbox, canary, and rollback semantics remain open.
- [x] `aiat.worker-run-readiness.v1` and
  `scripts/check_worker_run_readiness.py` provide a bounded read-only preflight
  for an explicitly selected model-backed worker/project. It checks status,
  immutable pointers, project/company/assignment state, approved profile,
  bounded budgets, declared sandbox, and health without selecting or mutating
  runtime state; the current live selection is blocked and does not count as
  worker-run certification.
- [x] Harden the selected worker-run readiness live read to fail closed on an
  unavailable or malformed health response (`2eea80a`, `dac268c`); emit the stable
  `read_worker_health_unavailable` blocker without activation or mutation.
- [x] `aiat.worker-steward-readiness.v1` and
  `scripts/check_worker_steward_readiness.py` provide a bounded read-only
  preflight for an explicitly selected external worker/candidate. It checks
  steward status, source/version pin, technical scan, candidate stage,
  documentation/capability snapshots, and immutable adapter/bundle bindings;
  the current live selection is blocked and does not count as certification.
- [x] `aiat.team-worker-manifest-reconciliation.v1` and
  `scripts/check_team_worker_manifest_refs.py` reconcile all 11 team files and
  39 exact agent→manifest bindings; no registration/activation or live
  certification is claimed.
- [x] Production team-runner startup repeats the read-only team/worker
  reconciliation and carries each exact reference into `AgentConfig` and
  health metadata (`569231f`); missing or mismatched references fail closed
  without registering or activating a worker.
- [x] deterministic default-worker binding matrix reconciles all 15 documented
  worker slots with implementation declarations and runtime/integration
  adapter entrypoints; installed runtime, adapter conformance, canary, live-run,
  and rollback evidence remain separate.
- [x] worker registry registration and partial updates constrain the four
  manifest `update_policy` values and revalidate persisted capability grants
  when capability IDs or team context changes (`d8cafbb`); forbidden grants are
  rejected before persistence, and licence metadata remains informational only.
- pause/cancel/checkpoint/lease/crash/artifact/usage semantics proven live.

### R3 — complete project and flow execution

**Plan:** [P1 Default Programme Completion](Docs/current/plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md)  
**Depends on:** R2 for real worker task nodes

Project-detail refresh failures are covered by the existing project workspace golden path: canonical project data remains visible, the page labels it stale, and an operator can retry without losing workspace context. Project-detail first-load failures now also show an explicit unavailable state with backend error detail and Retry before recovering into the workspace (`f364763`). A canonical project read or workflow/mutation 401/403 now renders a named denial region, retains only the last-known project header, and hides refresh, tabs, panels, and mutation controls; the source-built denial/recovery matrix passes 4/4 (`0671eaa`). The project evidence package now similarly fails closed on canonical package-read 401/403 responses, retaining only a last-known package and hiding Refresh/Retry/package controls; its source-built denial/recovery matrix passes 3/3 (`00f81b5`). Evidence Detail now fails closed on bounded scalar-read 401/403 responses, retains any last-known scalar projection, and hides Refresh while preserving citation navigation; its source-built denial/recovery matrix passes 11/11 (`23e2db9`). System Overview now distinguishes access-denied control-plane/metrics reads from outages, retains available overview values read-only, and hides retry and first-run seed actions; its local 403 fixture passes 1/1 (`b0ab779`). The new-flow builder now applies the same boundary to governed catalogue reads and create/readiness mutations, retaining the draft canvas read-only and hiding editing controls; its source-built denial matrix passes 3/3 (`b07299b`). The flow editor now has the same bounded load/recovery contract: first-load failures are explicit and retryable, while refresh failures retain the last-known canvas (`b5098e7`); its 401/403 canonical read/save boundary preserves only that canvas as read-only and hides editor mutations (`392d264`).

The project workspace sub-surface now retains activity, resources, cost, and the
last repository snapshot through failed `/workspace` or `/repository` refreshes,
labels the state as last known, and recovers through Retry (`cb1c665`). This is
source-built dashboard evidence; live provider/worker generation remains open.
Its nested Activity/Resources/Cost tabs now add semantic tab/tabpanel
relationships, roving Arrow/Home/End keyboard navigation, and 44px targets
(`fcb0f4b`).

The project evidence package page now has a focused accessibility baseline:
named main/section landmarks, labeled 44px back/refresh actions, and a
captioned evidence table with scoped headers are covered by its source-built
recovery test (`89091c1`).

**Progress:** versioned node-schema validation/export, generated dashboard schema metadata and editable node forms, evidence-policy catalogue, required-artifact-kind checks, company/project/milestone/flow policy persistence and resolution, complete operator evidence dry-run inputs, the deterministic `resolve_evidence_policy_selection` precedence contract and `aiat.evidence-policy-resolution-check.v1` fixture, the consolidated `aiat.project-evidence-package.v1` repository/test/security/deployment/cost read model plus operator-only durable snapshot, deterministic flow lifecycle endpoints, evidence-preserving compatible instance migration, explicitly mapped active-node graph rewrites, six validated reusable templates, dashboard consumption of the canonical template catalogue, exactly-once terminal-issue-to-agent-profile learning, a durable `sprint_retrospective` KPI snapshot with source issue/profile lineage, deterministic dry-run auditing of legacy task aliases, operator-approved immutable saved-definition worker migration, static parallel/join/switch topology validation, deterministic real traversal semantics for fan-out/join/switch execution, asynchronous governed task binding, governed safe-retry re-dispatch, non-destructive retry evidence preservation in both recorded-safe-node and no-safe-node fallback paths, deterministic watchdog/recovery semantics, and a local Compose UI golden path are implemented. The project evidence package page now retains its last successful package through failed refreshes and exposes Retry with source-built `project-evidence-states.spec.ts` coverage 1/1 (`bc80ad5`); full project-page composition and live provider/worker generation remain open. The traversal engine now prevents duplicate join scheduling and completed-join reactivation; `aiat.flow-worker-binding.v1` keeps queued/running task nodes active until terminal Worker Run evidence and the retry endpoint re-enters the same path for restored governed tasks, while prior node executions are retained as `SUPERSEDED`; `aiat.workflow-watchdog-recovery.v1` covers boot grace, downtime-aware timeout, failure transition, safe retry, and terminal exclusion; `scripts/check_flow_instance_recovery.py` still provides read-only/explicit-confirmation instance action evidence. The current Playwright run passes 58/59 local tests, including hierarchy communication-policy/path tracing, retained hiring evaluation details, skip-link/mobile shell focus, identity stale-record/retry, PM integration conflict/stale retry, and system-visualization partial/offline retry coverage (the DLQ fixture is explicitly skipped); live worker recovery, native-Linux UI, and provider-owned golden paths remain open.

Required outcomes:

- versioned node schemas and generated dashboard schema metadata/editable forms (legacy compatibility aliases remain collapsed);
- published flow versions, diff/import/export, and migration policy (publish/deprecate/diff/import/export, compatible active-node migration, and bounded explicitly mapped graph rewrites are implemented);
- task nodes exclusively use universal governed worker runs; dry-run reports legacy aliases and required concrete worker bindings, and `POST /flows/{flow_id}/migrate-legacy-tasks` creates an immutable worker-bound version with `aiat.flow-legacy-task-migration.v1` evidence; live canary/recovery remains;
- [x] evidence policies enforce milestone completeness through explicit project-milestone → project → flow → company-milestone → company → manual precedence and core checks; `aiat.evidence-policy-resolution-check.v1` covers every scope without using licence metadata, while live transition/recovery proof remains;
- [x] consolidated evidence-package read and operator snapshot views group repository, test, security, deployment, cost, approval, flow, worker, artifact, and audit sources without adding a second completion authority; live provider/worker generation remains;
- [x] flow-instance recovery status/history and explicit-confirmation action
  evidence has a fail-closed helper; full project and live worker recovery
  proof remain;
- [x] parallel branch declarations, join fan-in, and switch case targets are
  reconciled with persisted edges by `aiat.flow-topology-check.v1`; live
  fan-out/join, watchdog, and crash/recovery proof remain;
- [x] real traversal semantics are covered by `aiat.flow-execution-semantics.v1`:
  branch fan-out, one-branch join waiting, exactly-once join scheduling,
  selected switch routing, and unknown-case blocking; live fan-out/join,
  watchdog, and crash/recovery proof remain;
- [x] governed asynchronous task binding is covered by
  `aiat.flow-worker-binding.v1`: queued/claimed/running runs keep their node
  active, terminal runs are the only settlement authority, parallel bindings
  are preserved copy-on-write, safe retry re-enters governed dispatch, and
  unknown states fail closed; live canary and recovery proof remain;
- [x] flow retry preserves prior node executions as `SUPERSEDED` evidence and
  makes the new retry attempt the only traversal authority; live database and
  failure/recovery proof remain;
- [x] deterministic watchdog/recovery semantics are covered by
  `aiat.workflow-watchdog-recovery.v1`: boot grace, downtime-aware timeout,
  watchdog failure, recorded-safe-state retry, terminal-state exclusion,
  explicit cancellation, review-circuit escalation, node-timeout failure, and
  invalid-transition rejection; native watchdog/cold-crash proof remains;
- first terminal issue completion observations update durable agent profiles exactly once; terminal transitions also persist sprint-level KPI aggregates with source issue/profile lineage, while live transition/recovery proof remains;
- parallel/join, switch, escalation, timeout, cancellation, watchdog, cold crash, and safe retry pass live;
- one complete software-delivery project succeeds from UI and API, including archive and evidence.

### R4 — certified identity and collaboration edge

**Plan:** [P1 Default Programme Completion](Docs/current/plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md)  
**Can overlap:** R2/R3 after R1 security gates

**Progress:** the governed identity/mail group `f577675` implements the identity-service external-account action policy, real in-memory lifecycle fixture, outbound-mail approval/idempotency/retry/outage fixture, and payload-free signed delivery trace projection; category-sensitive signup, credential-rotation approval, closure approval, immediate suspension, governed browser-session rules, one-use leases, session revocation, idempotency, and fail-closed unknown categories are explicit. The deterministic `aiat.external-account-action-policy-check.v1` fixture reconciles all five actions and four category dispositions without creating identity or provider state. The real-service `aiat.outbound-mail-lifecycle.v1` fixture now proves approval pause, request/submission idempotency, definitive-failure retry, ambiguous-outage reconciliation hold, and secret-safe output with no external relay calls. The provider conformance group `7f6bfc5` adds the reusable `aiat.provider-conformance.v1` PM/SCM fixture runner, reproducible `scripts/check_provider_conformance.py` CLI, shared rate-limit/stale-revision/outage/permission-loss classifier, `aiat.provider-adapter-declarations.v1` real YouTrack/GitHub capability/readiness fixture, and `aiat.provider-adapter-http-conformance.v1` local mocked HTTP fixture; all pass without external provider HTTP calls. Production mail, provider-specific live mutation, and outage/restore certification remain open.

Required outcomes:

- chosen direct or SMTP-gateway mail topology certified with DNS/TLS/send/receive/bounce/outage/restore evidence;
- key rotation and domain migration rehearsed;
- YouTrack mapped-human ACTIVE command certified without synthetic substitution;
- GitHub App branch/PR/review/check/commit/run-credential and webhook/reconciliation paths certified;
- provider conformance fixtures cover pagination, idempotent projection, archive/deactivation, renamed fields, rate limits, stale revisions, partial outage, and permission loss;
- [x] real built-in YouTrack/GitHub adapter declarations are reconciled across
  all supported capability profiles and bounded identifier helpers without
  provider HTTP calls; provider-specific mock/live execution remains separate;
- [x] real built-in YouTrack/GitHub adapter methods pass deterministic mocked
  HTTP conformance for health/configuration, projection/read-back, cursors,
  deactivation, comments/links, GitHub source-control paths, webhook handling,
  and retryable/permanent failure propagation; live account/outage/restore
  certification remains separate;
- [x] deterministic provider fixture CLI reports machine-readable evidence and
  explicitly blocks unscoped live mode; provider-specific mock/live mutation,
  outage, and restore certification remain;
- [x] external-account high-risk actions pause for human policy; `aiat.external-account-action-policy-check.v1` covers category-sensitive signup, always-approved rotation/closure gates, immediate suspension, governed browser sessions, and fail-closed unknown inputs without using licence metadata (provider-specific live conformance remains).
- [x] the real identity service lifecycle fixture covers category approval,
  signup idempotency, one-use browser leases, rotation/session revocation,
  immediate suspension, closure approval/revocation, and secret-safe output;
  live provider/browser/outage/restore evidence remains separate.
- [x] the real identity service outbound-mail fixture covers approval pause,
  request/submission idempotency, definitive provider-failure retry,
  ambiguous-outage reconciliation hold, and secret-safe output without an
  external relay call; live send/receive/bounce/outage/restore evidence
  remains separate.

### R5 — production operator experience

**Plan:** [P1 Default Programme Completion](Docs/current/plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md)  
**Depends on:** stable contracts from R2/R3/R4

**Progress:** role-scoped CFO model-override requests, CTO governed worker
dispatch, and CEO privileged-action requests now use the canonical write
services behind the secret-safe `aiat.executive-action.v1` envelope. The
dashboard exposes operator-authenticated proxies and a typed confirmation panel
for each route. Retained local live catalogue evidence observes 93 approved
covered profile versions out of 93 persisted versions after the exact
unreferenced smoke fixture was removed; the active registry now has 92 entries
after retired Groq `llama-3.3-70b-versatile` was removed, with the explicit
`aiat/omniroute-coding` identity reconciled to the canonical
`litellm/omniroute-coding` registry entry; provider-specific live recovery,
broader governance forms, and broader chaos/live evidence remain open.
The checked-in `opencode-phase0b-coding` profile now has an idempotent,
conflict-preserving startup/default-seed bootstrap bound to the current
`omniroute-coding` LiteLLM alias, and the same historical declaration path
covered all 93 registered model identities (`09bdd19`); the current environment has bounded live database
profile evidence with the findings recorded above. `scripts/check_executive_reconciliation.py --live
--json` now provides a secret-safe canonical DB/API reconciliation probe with
optional finding-free enforcement. The authenticated local dashboard suite now
passes 58/59 Playwright tests, including project workspace creation, CEO hiring
context, schema-driven flow editing, all eight branching/recovery scenarios,
credential/tools/worker operations, PM integration conflict/stale retry,
runtime-status panels, shell skip-link/mobile focus recovery,
identity stale-record/retry state, and system-visualization partial/offline
retry states; the
secret-safe result is retained at
[`mas/docs/provenance/dashboard_e2e_live.json`](mas/docs/provenance/dashboard_e2e_live.json).
Native-Linux accessibility/mobile/visual certification and operator-owned
provider/mail paths remain open. The existing project workspace test also
retains project-detail state on refresh failure and exposes stale/retry copy.
The project workspace sub-surface now separately retains activity, resources,
cost, and the last repository snapshot through failed workspace/repository
refreshes and recovers through Retry (`cb1c665`).
Its nested Activity/Resources/Cost tabs also provide semantic relationships,
roving keyboard focus, and Arrow/Home/End recovery with 44px targets
(`fcb0f4b`).
The project evidence package page now retains its last successful package
through a failed refresh and exposes a source-built Retry path (`bc80ad5`).
Its accessibility baseline now covers named package sections, labeled 44px
actions, and captioned/scoped evidence-table semantics (`89091c1`).
The Projects list now separately proves its semantic table/accessibility
baseline and 44px control targets in the source-built stale/retry test
(`7828b48`).
The Flows list now separately proves its accessible table name/caption, scoped
headers, responsive wrapper, and 44px interaction targets in the same style of
source-built stale/retry test (`6b0413b`).
The flow editor now separately proves its semantic editor landmarks and 44px
toolbar/palette/config/generated-form targets in the source-built recovery test
(`140af1c`), and its read/save denial boundary passes the source-built 4/4
matrix (`392d264`).
The new-flow builder now separately proves its initial catalogue, create, and
readiness-validation denial states: the draft canvas remains read-only while
templates, palette, node configuration, validation, activation, and creation
controls are hidden (`b07299b`, source-built matrix 3/3).
The dead-letter queue now separately proves named queue/disclosure regions,
`aria-pressed` severity filters, keyboard-visible envelope inspection, and
44px recovery/selection/replay/inspection targets in its source-built recovery
test (`99a19a2`).
The Credentials page now separately proves its named main/security/data regions,
captioned/scoped table, labeled creation dialog, and 44px refresh/audit/
selection/copy/delete/dialog targets in the source-built recovery test
(`93fdfbc`).
The Metrics page now separately proves named main/summary/chart regions, a
semantic time-range control, and 44px range/refresh/retry/empty-state targets
in the source-built partial/stale/retry test (`da113af`).
The Container Logs page now separately proves named main/filter/legend/output/
status regions, 44px stream/filter/recovery targets, and an `aria-busy` log
output in the source-built recovery test (`993b1cb`).
The Agent Streams page now separately proves named main/filter/feed/status
regions, a captioned message table, keyboard-accessible expandable rows, 44px
stream/filter/action targets, and an `aria-busy` feed state in the source-built
recovery test (`d320383`).
The CEO Live Feed now separately proves named main/composer/summary/filter/feed/
status regions, 44px stream/composer/filter/recovery targets, a busy feed state,
and keyboard-expandable messages in the source-built recovery test (`1f947a9`).
The shared identity-resource dashboard loader now aborts obsolete refreshes and
proves stale-to-recovered retry without rendering sensitive fields (`46eccee`).
Its table captions, column scopes, explicit action names, named main/status/
metadata/table regions, explicit busy state, decorative-icon suppression, and
44px targets are covered by the focused accessibility assertion (`651ad11`,
`a260e04`).
The shared identity-resource surface now distinguishes 401/403 denial from
transient refresh failure, removes misleading Refresh/Retry actions while
denied, and preserves already loaded metadata-only rows; the focused stale and
denial fixture coverage passes 2/2 (`0974434`).
System Visualization now distinguishes a denied hierarchy read from a
transient outage: its explicit access-denied region omits Retry, and partial
notices identify each failed source; healthy, partial, offline, and 403
source-built fixture states pass 4/4 (`db898e7`).
The shared `ErrorBanner` primitive now hides decorative severity icons, with
the partial-state fixture asserting `aria-hidden="true"` on the rendered
warning icon (`29b700c`).
System Control now distinguishes a denied runtime read from transient failure:
it preserves only last-known read context, hides Refresh/Retry and all runtime
mutations, and passes stale, first-load-denial, and post-read-denial fixture
states 3/3 (`14968d4`).
Governance now distinguishes denied combined reads from transient failure: it
preserves only last-known read context, hides Refresh/Retry and all executive
action forms, and passes stale, first-load-denial, and post-read-denial fixture
states 3/3 (`888fde3`).
PM integrations now distinguish denied reconciliation reads from transient
failure: they preserve only last-known context, hide Refresh/Retry and all
lifecycle mutations, and pass stale, first-load-denial, and post-read-denial
fixture states 3/3 (`7373360`).
Hiring Board now distinguishes denied worker reads from transient failure: it
preserves only last-known rows, hides Refresh/Retry and all worker mutations,
and passes stale, first-load-denial, and post-read-denial fixture states 3/3
(`553f196`).
The unauthenticated operator sign-in route now exposes named main/operator-sign-in
regions, explicit busy/status announcements, labeled credential fields,
password-visibility state, and 44px password/sign-in targets in its focused
source-built test (`d928834`).
The CEO Command Center chat now retains its transcript through a live-stream
failure and exposes a retryable last-known state (`beabb95`); its focused
source-built recovery test passes 1/1, while native/live Redis/router evidence
remains separate.
The System Overview home now separately proves named main/health/metrics/
first-run/company-state/Quick Links regions, decorative-icon suppression, and
44px graph/Quick Links/seed targets in source-built first-run tests 1/1 for
both `seeded` and `not_seeded` local deterministic orchestrator fixtures
(`c07b4a6`); live backend availability and full visual/WCAG certification
remain open.
The System Overview source-status group now classifies its seven independent
reads as healthy, partial, or offline, names failed sources without inferring
unavailable values, and exposes a bounded GET retry; explicit offline and
partial fixture runs pass 1/1 (`50cee61`). Its 401/403 access-denied branch
identifies denied sources, retains available values as read-only, and hides
retry and first-run seed actions; the isolated local 403 fixture passes 1/1
(`b0ab779`). The shared `EmptyState` primitive
also hides decorative status icons, covered by the offline fixture assertion
(`24be4ba`). Retained stale history and live control-plane evidence remain
open.
The implementation group for transient gateway status classification,
model/provider cooldown persistence and fallback filtering, deterministic model
catalogue reconciliation, the conflict-preserving default profile bootstrap,
and the internal LiteLLM alias is committed as `288996e`; provider-specific
live recovery remains open.

Required outcomes:

- modular control-plane internals with unchanged public authority;
- [x] secret-safe live executive reconciliation probe with optional
  finding-free release enforcement; live DB population/provider recovery
  remains environment work;
- [x] generated dashboard/Python SDK types and compatible schemas; external
  client-language SDKs remain optional;
- [x] API-owned CEO actions and read responses carry secret-safe
  `aiat.ceo-evidence.v1` references and traces in both synchronous and streamed
  responses; the chat renders them, links bounded project/flow/governance/
  worker/credential/integration/tool/project-evidence/log kinds, and exposes a
  dedicated evidence-record route. Scalar `aiat.evidence-detail.v1` summaries
  now load fourteen kinds (including model, integration, tool, trace, artifact,
  and usage), with operator-authenticated artifact/usage read authorities that
  exclude nested metadata, pricing, resource, and detail payloads. Legacy fallback output accepts only
  explicit stripped `AIAT_EVIDENCE` markers and labels those citations
  `unverified` (`f1801bb`); complete governed-flow coverage, broader detail
  loading, and recovery states remain;
- model profile, routing, cost, and budget records reconcile (model-override expiry and terminal-settlement replay hardening `63b2db5`, explicit LLM transient-status classification, persisted model/provider cooldown filtering, deterministic runtime/profile catalogue export/reconciliation, fail-closed `--live` catalogue and executive reconciliation verifiers with explicit approval/finding gates, the idempotent conflict-preserving bootstrap `09bdd19` for the shipped `opencode-phase0b-coding` profile and all 93 registered model identities, the `omniroute-coding` alias, explicit `aiat/omniroute-coding` identity reconciliation `381dbcc`, bounded `aiat.executive-reconciliation.v1` reporting, `aiat.executive-views.v1` role projections, dedicated read-only `/executive/views/{role}` endpoints, and reservation/settlement invariant auditing now pass); retained local live evidence covers 93 approved profile versions out of 93 persisted versions with complete historical catalogue coverage after the exact unreferenced `live-governance-smoke-20260719` residue was removed and read back; the active registry now has 92 entries after retired Groq model removal. Role-scoped `aiat.executive-action.v1` CFO/CTO/CEO write routes, dashboard proxies, and the typed confirmation panel are implemented, while provider-specific live recovery, broader governance forms, and broader chaos/live evidence remain;
- mobile, themes, WCAG 2.2 AA, stale/conflict/rollback states, and evidence deep links complete;
- native-Linux Playwright golden paths pass.

### R6 — storage and multi-host scale

**Plan:** [P2 Scale, Storage, and Guarded Autonomy](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md)  
**Depends on:** R1 release controls and R3 evidence model

**Current bounded execution evidence:** `a413997` certifies the existing
local Postgres worker-run queue lease boundary: competing claims and
wrong-owner heartbeats are denied, one explicitly expired lease is requeued,
the second owner reclaims at attempt two, terminal re-claim is denied, and
eight transitions survive connection reopen. This is not a canonical host
registry, placement/capacity scheduler, real host-loss/split-brain, gVisor, or
Firecracker certificate.

`7c1ef74` extends the bounded local Postgres in-flight version-pin certificate
from `6a10b0e` at migration `0042_worker_run_host_binding`: a `RUNNING`
shell-v1/adapter-v1/bundle-v1 run retains its governed IDs, stable AIAT
steward identity, worker source/version metadata, and model-v1 resolution
snapshot after the registry advances to shell-v2/adapter-v2/bundle-v2 and a
new queued run uses the replacement shell/adapter/bundle/model-v2 snapshot.
The connection-reopened, payload-free certificate cleans all worker, run,
steward, model-profile, profile-version, and snapshot rows. Independent-host
version boundaries, live dispatch, and provider/sandbox recovery remain open.

`db22e60` adds the pure, deterministic `aiat.worker-placement.v1` predicate
and fixture checker. It filters explicit host snapshots by readiness and
lease validity, labels, capabilities, sandbox/isolation support, and
slot/memory/GPU capacity, then chooses deterministically by priority and free
capacity while failing closed on duplicate host IDs. This is a non-mutating
policy certificate; durable host registration and capacity reservation are
covered by the following groups, and the scheduler group below proves bounded
multi-host selection/fallback. Host fencing and expired-host recovery are now
covered by `72e59ec`; worker dispatch and Firecracker evidence remain open.

`500fc57` adds migration `0037_worker_host_registry` and the durable
`aiat.worker-host-registry.v1` boundary. Host registration authenticates a
token and stores only its digest; heartbeats renew an AIAT-owned lease;
public rows redact credential material; and placement snapshots survive a
connection reopen while an expired lease becomes ineligible. Host fencing and
expired-host recovery are covered by `72e59ec`; capacity reservation/commit is
covered by `232c0bb` and scheduler integration by `d9917f8`.

`232c0bb` adds migration `0038_worker_host_reservations` and the durable
`aiat.worker-host-reservation.v1` ledger. It locks the host row while checking
reported and active-reservation capacity, rejects over-capacity requests,
replays an idempotent key, and records commit/release/expiry transitions with
scalar capacity read-back. Reservations now retain the host lease generation
that created them. Scheduler selection/fallback is covered by `d9917f8`;
host-fencing/recovery is covered by `72e59ec`; Firecracker evidence remains
open.

`d9917f8` adds the `aiat.worker-host-scheduler.v1` integration over the
registry, placement predicate, and reservation ledger. It deterministically
tries the preferred host, falls back after a row-locked capacity rejection,
replays a globally idempotent schedule key, filters draining/unleased hosts,
reports blocked full capacity, survives connection reopen, and performs
scoped cleanup without worker/provider dispatch. Host-loss/split-brain fencing
and recovery are covered by `72e59ec`; live dispatch and Firecracker evidence
remain open.

`72e59ec` adds migration `0039_worker_host_fencing` and
`aiat.worker-host-recovery.v1`. Re-registration advances a durable host lease
generation and expires reservations from the old incarnation; the bounded
recovery reconciler fences expired READY/DRAINING leases to `OFFLINE`, expires
current-generation reservations in the same transaction, rejects stale
heartbeats, and leaves the recovered host ineligible to placement after a
connection reopen. The retained certificate is
[`worker_host_recovery_postgres_evidence.json`](mas/docs/provenance/worker_host_recovery_postgres_evidence.json).
Live worker dispatch, host-pool separation, provider-backed recovery, and
Firecracker remain later work.

`7c1ef74` extends the durable run-level version contract established by
`6a10b0e` at migration `0042_worker_run_host_binding`. The refreshed
certificate at
[`worker_version_pinning_postgres_evidence.json`](mas/docs/provenance/worker_version_pinning_postgres_evidence.json)
creates shell, adapter, skill-bundle, steward, worker source/version, and
model-profile/snapshot records; a `RUNNING` version-one run retains its
original governed IDs and model snapshot while the worker registry advances,
and a queued version-two run uses the replacement shell/adapter/bundle/model
snapshot. Connection-reopen, payload-free read-back, and scoped cleanup of all
fixture rows pass. The single steward row remains stable because AIAT assigns
one steward per worker. Independent host/process boundaries, live dispatch,
provider/sandbox recovery, and multi-host deployment evidence remain open.

`3fb15db` adds migration `0041_worker_host_planes` and carries the host-plane
contract through durable registration, public placement snapshots, and the
pure placement predicate. Worker requests require the `worker` plane by
default; `control`, `tool`, and `data` hosts are rejected with an explicit
`host_plane_mismatch` decision. This closes the metadata/policy separation
boundary only; live worker dispatch and sandbox/provider recovery remain open.

`08f1610e` adds migration `0042_worker_run_host_binding` and the durable
`aiat.worker-run-host-binding.v1` service. A binding checks the run/worker
identity, reuses the scheduler's worker-plane reservation, copies its host
lease generation, replays an assignment key, and settles owner-bound commit or
release transitions. The local certificate at
[`worker_run_host_binding_postgres_evidence.json`](mas/docs/provenance/worker_run_host_binding_postgres_evidence.json)
survives connection reopen and cleans its fixture graph; it is assignment
authority only, so live worker/provider/sandbox execution remains open.

The current working tree narrows the settlement window: normal reservation and
run-host binding commit/release now use the same database transaction through
the reservation ledger's in-transaction primitive. A failed new assignment,
including a host-loss replacement, releases the newly-created reservation,
while replayed reservations are left untouched. Host-loss replacement binding
and replacement-reservation commit now share one transaction after scheduling;
reservation creation, worker claims, evidence/usage settlement, and live host
recovery still need explicit reconciliation and fault evidence.

**Progress:** the provider-neutral `aiat.object-store-conformance.v1` fixture
and offline report command pass against the deterministic in-memory adapter.
The `aiat.object-store-copy.v1` helper also verifies explicit source/target
checksum and size parity and cleans failed target copies. The new
`aiat.object-store-backup.v1` manifest and `aiat.object-store-restore.v1`
fixture path proves source → backup → clean restore with exact key and
checksum parity.
The same conformance command now has an explicit `--live` path over the real
S3-compatible `BlobClient`, with fail-closed blocked reporting for missing
credentials or an unavailable provider. A run against the deployed local
MinIO service now passes all 8/8 scoped cases (including checksum read-back,
project isolation, path validation, and cleanup); the secret-safe report is
retained at [`mas/docs/provenance/object_store_live_conformance.json`](mas/docs/provenance/object_store_live_conformance.json).
The checked-in reconciliation helper
[`mas/infra/compose/scripts/reconcile-minio-agent-user.sh`](mas/infra/compose/scripts/reconcile-minio-agent-user.sh)
(`5558f3c`)
repairs a persisted local IAM secret after rotation without touching object
data. The same result is reproducible with the checked-in private-network
probe [`mas/infra/compose/scripts/check-minio-conformance.sh`](mas/infra/compose/scripts/check-minio-conformance.sh).
The aggregate release child now invokes that probe with
`check_object_store_conformance.py --live --json --compose-local`, so the host
cannot time out while trying to resolve the private `minio:9000` alias; the
refreshed local aggregate records the object-store child as an 8/8 pass.
The copy helper also has an explicit live source-inventory/target-parity path.
The `aiat.object-store-migration.v1` workflow now composes checksum inventory,
verified copy, optional dual-write parity, and explicit human-confirmed
cutover/rollback into a secret-safe migration evidence record; the deterministic
fixture and guarded disposable live rehearsal pass the full sequence without
changing deployment routing or retention authority. The live evidence is
reserved-prefix-only and does not authorize production cutover.
The local MinIO service also passes a disposable same-provider backup → clean
restore rehearsal with two objects, manifest/read-back parity, and scoped
cleanup; secret-safe evidence is retained at
[`mas/docs/provenance/object_store_backup_restore_live.json`](mas/docs/provenance/object_store_backup_restore_live.json).
Commit `93bf755` now makes the restore path fail closed before copying when the
target project prefix is non-empty, and records `clean_target_verified` in the
restore evidence. This protects the target from stale-prefix mutation but does
not certify a clean host, encrypted provider backup, or disaster recovery.
Commit `351444a` adds the bounded `aiat.object-store-provider-pair.v1` live
certificate at
[`mas/docs/provenance/object_store_provider_pair_evidence.json`](mas/docs/provenance/object_store_provider_pair_evidence.json).
It dual-writes three checksum-bearing objects between the existing Compose
MinIO endpoint and a disposable MinIO endpoint, rejects the simulated primary
adapter failure, restores from the secondary into a clean recovery bucket,
and cleans every reserved prefix. Both endpoints are MinIO; provider-diverse
durability, actual provider process/network outage, KMS, clean-host, and
disaster-recovery evidence remain open.
The bounded `aiat.object-store-benchmark.v1` contract now measures disposable
checksum read-back timings for deterministic fixture mode and has a fail-closed
`--live` runner requiring both named MinIO and SeaweedFS configurations. The
fixture is contract evidence only; the provider comparison, reliability,
resource, outage/recovery, encrypted/provider backup,
clean-environment restore, provider-diverse migration, and multi-host proof
remain open. The retained MinIO runs are local deployment evidence, not a claim
about another provider or disaster recovery.
The provider-diverse follow-up in `f52fde6` now retains scalar-only
MinIO/SeaweedFS endpoint comparison and pair-recovery evidence at
[`mas/docs/provenance/object_store_provider_benchmark_evidence.json`](mas/docs/provenance/object_store_provider_benchmark_evidence.json)
and
[`mas/docs/provenance/object_store_provider_pair_provider_diverse_evidence.json`](mas/docs/provenance/object_store_provider_pair_provider_diverse_evidence.json).
It passes three checksum cases per provider plus secondary-only clean recovery
and zero cleanup; it does not authorize a provider, cutover, or disaster
recovery claim.
Commit `6794b9f` extends the benchmark with a bounded large-object/concurrency
wave: four concurrent 1 MiB cases and four concurrent 8 MiB cases pass on each
endpoint with checksum read-back and zero remaining fixture objects. Scalar
evidence is retained at
[`mas/docs/provenance/object_store_benchmark_advanced_provider_diverse_evidence.json`](mas/docs/provenance/object_store_benchmark_advanced_provider_diverse_evidence.json).
Resource, outage, provider-managed encryption/KMS, clean-host,
disaster-recovery, and provider-selection evidence remain open.
The verified-copy follow-up (`6f5b5b8`) separately inventories three MinIO
objects, copies them to SeaweedFS with checksum/size parity, preserves source
until cleanup, and leaves zero reserved objects on both sides; its scalar
evidence is [`mas/docs/provenance/object_store_copy_provider_diverse_evidence.json`](mas/docs/provenance/object_store_copy_provider_diverse_evidence.json).
Commit `91504dd` now adds the provider-neutral encrypted backup prerequisite:
`object_store_encryption.py` encrypts bytes with AES-256-GCM before an adapter
receives them, retains only opaque key IDs/nonces/checksums/sizes in the
manifest, replicates ciphertext, and verifies authenticated read-back. The
retained [`mas/docs/provenance/object_store_encryption_evidence.json`](mas/docs/provenance/object_store_encryption_evidence.json)
certificate passes wrong-key/tamper rejection, clean-target preflight, and
scoped cleanup. Commit `b0f27f6` and evidence group `59294c0` add the local
clean-process prerequisite at
[`mas/scripts/check_object_store_clean_environment_restore.py`](mas/scripts/check_object_store_clean_environment_restore.py):
a ciphertext/scalar-manifest bundle is reopened by a distinct Python process
with fresh adapters, verified through the production encrypted-restore helper,
and removed. Provider-managed SSE/KMS, external backend durability, key
custody/rotation, provider-pair, clean-host/disaster-recovery, and outage
recovery remain open.
The bounded `aiat.trace-evidence.v1` operator query and company trace
sampling/retention metadata are implemented over payload-free API request,
task, usage, worker-transition, direct model-usage/worker-artifact/
integration-evidence, PM-inbound, and durable native
transport/model/tool/audit/worker/integration span records. The native span
normalizer drops sensitive/non-scalar attributes before persistence; signed
identity delivery-attempt rows can add safe `mail` spans, while provider
mail-edge spans and production retention authority/audit/erasure/restore remain
open.
The deterministic `aiat.trace-retention-plan.v1` planner now classifies
metadata-only native-span rows as retain/archive/delete/invalid without
mutating storage; `9a80c6c` honors explicit boolean legal-hold metadata and
reports a separate hold count while keeping held rows out of deletion IDs.
Live application/hold authority, project narrowing, and restore parity remain
open. Commit `01996c9` adds the provider-neutral `aiat.trace-retention-execution.v1`
contract and deterministic preview/apply rehearsal; `57e13cb` adds typed
checksum/count/clean-target backup-read-back evidence, `15054ba` adds the typed
authoritative hold-registry snapshot, `5d71309` adds the typed bounded audit
envelope, and `67f5eae` adds the provider-neutral registry read adapter. Apply
requires project scope, that hold snapshot, parity evidence, and human
confirmation before one atomic action batch. The live
registry/storage adapter, erasure, durable audit, and restore rollback remain
open.
The refreshed local orchestrator deployment is now at migration
`0036_native_trace_spans`; a bounded `/health` request and operator trace read
observed one API-request row and one native transport span in the fresh
2026-08-11 local run, with secret-safe
evidence retained at
[`mas/docs/provenance/trace_observability_live.json`](mas/docs/provenance/trace_observability_live.json)
and reproducible through
[`mas/scripts/check_live_trace_observability.py`](mas/scripts/check_live_trace_observability.py).
The rebuilt tool-service usage writer also passes a bounded pure `time_now` run:
one project-usage row plus one `tool_service` native span are retained at
[`mas/docs/provenance/tool_trace_live.json`](mas/docs/provenance/tool_trace_live.json)
and reproducible through
[`mas/scripts/check_live_tool_trace.py`](mas/scripts/check_live_tool_trace.py)
(`eac83ae`). Both trace probes are fail-closed and never emit payloads or
credentials; deployment-wide model/worker/mail-edge sources remain open.
The host-side checker resolves the Compose-only `tool-service:8002` alias to
the published loopback port only for a loopback orchestrator, so the corrected
aggregate live profile now passes both trace children without rewriting remote
service URLs.
`24c2e35` adds the `aiat.worker-trace-coverage.v1` evaluator and
[`check_worker_trace_coverage.py`](mas/scripts/check_worker_trace_coverage.py):
native model/worker source categories are now explicit in trace coverage, the
fixture and optional integration requirement pass, and live read/dispatch
paths are fail-closed. Dispatch requires an operator-selected active
model-backed worker, project, approved profile, bounded budget, and explicit
confirmation; it does not auto-select or activate a worker. Live worker-run,
audit/integration, identity provider mail-edge/bounce spans, live retention
enforcement, and multi-service/host coverage remain open.
`1d8aed5` adds `aiat.worker-mail-edge-coverage.v1` and
[`check_worker_mail_edge_coverage.py`](mas/scripts/check_worker_mail_edge_coverage.py),
which require explicit worker/trace scope and join worker source counts to
verified delivery/bounce observations without selecting or dispatching a
worker. The deterministic certificate is retained at
[`worker_mail_edge_coverage_fixture.json`](mas/docs/provenance/worker_mail_edge_coverage_fixture.json);
live worker/provider/bounce evidence remains open.
`acd3f06` adds [`check_worker_run_postgres_evidence.py`](mas/scripts/check_worker_run_postgres_evidence.py),
which drives the real controller/native adapter against local Compose Postgres,
reopens the store, verifies durable lifecycle, usage/artifact, and native
model/worker/audit trace rows without exposing task/result payloads, and cleans
only its reserved fixture namespace. Evidence is retained at
[`worker_run_postgres_evidence.json`](mas/docs/provenance/worker_run_postgres_evidence.json);
live model/provider, callback/bounce, sandbox, canary/rollback, retention, and
outage evidence remain open.
`a413997` adds [`check_worker_lease_recovery_postgres.py`](mas/scripts/check_worker_lease_recovery_postgres.py),
which drives the existing Postgres queue APIs through one reserved fixture:
owner-B cannot claim or heartbeat while owner-A's lease is live; one explicitly
expired lease is requeued and reclaimed at attempt two; terminal re-claim is
denied; eight transitions and worker health survive connection reopen; and
cleanup leaves zero reserved rows. Its retained evidence is
[`worker_lease_recovery_postgres_evidence.json`](mas/docs/provenance/worker_lease_recovery_postgres_evidence.json).
This closes only the local queue lease/recovery boundary; live scheduling,
real host-loss/split-brain, gVisor/Firecracker, and live worker/provider
evidence remain open. Durable capacity reservation/commit/expiry is covered
by `232c0bb`.
`7c1ef74` (building on the earlier report-label work `8bb0a91` and `6a10b0e`)
extends [`check_worker_version_pinning_postgres.py`](mas/scripts/check_worker_version_pinning_postgres.py)
to the complete local governed pin set: one `RUNNING` version-one run retains
its shell, adapter, skill bundle, stable steward identity, worker
source/version metadata, and model-v1 resolution snapshot after the registry
advances, while a new queued run uses the replacement shell/adapter/bundle and
model-v2 snapshot. The connection-reopened, payload-free certificate is
retained at [`worker_version_pinning_postgres_evidence.json`](mas/docs/provenance/worker_version_pinning_postgres_evidence.json)
and cleans every reserved row. Independent-host version evidence, live
dispatch, and provider/sandbox recovery remain open.
`3fb15db` carries the worker-plane boundary into the maintained placement and
host-registry certificates through migration `0041_worker_host_planes`.
Control, tool, and data hosts are represented explicitly but rejected by the
worker placement predicate; live dispatch, multi-host sandbox execution, and
provider-backed recovery remain open.
`08f1610e` adds migration `0042_worker_run_host_binding` and the
`aiat.worker-run-host-binding.v1` service. The durable assignment binds a
Worker Run to the selected worker-plane reservation, preserves its lease
generation, replays assignment keys, and settles owner-bound commit/release
transitions after connection reopen. The certificate is assignment authority
only; live worker/provider/sandbox execution remains open.
Commit `85369fe` adds the shared `aiat.mail-edge-observation.v1` and
`aiat.mail-edge-coverage.v1` contracts plus
[`check_mail_edge_observations.py`](mas/scripts/check_mail_edge_observations.py).
The fixture covers an identity delivery attempt, verified provider delivery,
and permanent bounce with payload-free metadata, safe trace/span correlation,
and conflicting event-ID rejection. Live mode is read-only and requires an
operator-selected worker and trace. Commit `cfafe38` adds identity-service
migration `0003_mail_edge_observations`, signed delegated webhook ingestion,
Resend normalization, idempotent/conflict-preserving persistence, and scalar
`mail-relay` dashboard/trace/SLO projection. Live mode still reports
`attention` until a deployed provider adapter, selected worker, and bounce
read-back supply live evidence.
Commit `aab6285` adds the real local ASGI ingress certificate and
[`check_mail_edge_ingress.py`](mas/scripts/check_mail_edge_ingress.py), with
secret-safe evidence at
[`mas/docs/provenance/mail_edge_ingress_certification.json`](mas/docs/provenance/mail_edge_ingress_certification.json).
It intentionally leaves the live provider callback, Postgres durability,
selected worker, and bounce read-back gate open.
Commit `2d04b30` adds the durable local Postgres ingress certificate and fixes
the identity image build context so the current `mas-core` package and
`0003_mail_edge_observations` migration are included in rebuilt local images.
It verifies connection reopen and payload-free dashboard read-back, then
cleans the reserved fixture namespace; deployed provider/worker/bounce and
outage/restore evidence remain open.
Commit `5553b19` adds the read-only
[`check_worker_run_readiness.py`](mas/scripts/check_worker_run_readiness.py)
contract (`aiat.worker-run-readiness.v1`) so those live prerequisites are
reported individually before any optional dispatch confirmation. The local
selection is currently blocked by inactive workers, a terminal project, absent
immutable worker pointers, and no company assignment; this is diagnostic
evidence only and makes no activation, identity, budget, or run mutation.
The `aiat.slo-policy.v1`, `aiat.slo-report.v1`, and
`aiat.capacity-forecast.v1` read models now cover descriptive service targets
and bounded cost/token projections over durable usage aggregates. PM/SCM
delivery and worker-recovery transitions are projected from existing durable
tables, and the `aiat.api-observation.v1` request ledger supplies platform API
observations; signed identity-service delivery attempts can supply bounded mail
observations when configured. The refreshed local API returns a bounded SLO
report (`9` targets, `6` observed services, `attention`) and capacity forecast
(`clear`, `high` confidence), retained at
[`mas/docs/provenance/slo_capacity_live.json`](mas/docs/provenance/slo_capacity_live.json).
Native model/tool/mail-edge sources, clean native-Linux many-project production
evidence, and scale exercises remain open.

Required outcomes:

- [x] formal object-store conformance suite (static/unit fixture plus explicit
  live-provider runner);
- [x] execute the scoped suite against the deployed local MinIO service and
  retain secret-safe 8/8 evidence; external provider-pair, benchmark,
  encryption, and disaster-recovery evidence remain separate;
- [x] deterministic checksum-verified copy/parity helper (static/unit fixture);
- [x] explicit live copy/parity runner with source inventory and empty-inventory
  fail-closed behavior;
- [x] deterministic checksum manifest plus source → backup → clean-target
  restore fixture; the explicit three-provider `--live` runner blocks until
  provider, encryption, retention, and provider-backed clean-environment
  evidence exists;
- [x] run the disposable same-provider backup → restore rehearsal against local
  MinIO with exact manifest/checksum/read-back parity and cleanup verification;
  provider-diverse, encrypted, retention, and disaster-recovery evidence
  remain separate;
- [x] fail closed on a non-empty restore prefix before copy and retain the
  `clean_target_verified` restore evidence (`93bf755`); provider-backed,
  encrypted, provider-diverse, and disaster-recovery proof remain separate;
- [x] implement the AIAT-owned AES-256-GCM encrypted backup envelope and
  ciphertext replication/read-back (`91504dd`); opaque key-ID-only manifests,
  wrong-key/tamper rejection, clean-target preflight, and cleanup pass in the
  local certificate, while provider-managed SSE/KMS, external backend,
  key-custody, provider-pair, clean-host/disaster-recovery, and outage evidence
  remain separate;
- [x] certify local clean-process encrypted bundle restore (`b0f27f6`, evidence
  `59294c0`) through a distinct Python process, fresh object-store adapters,
  production encrypted read-back/replication, scalar-only evidence, and
  temporary-bundle/fixture cleanup; clean-host, provider-pair, KMS, outage,
  and disaster-recovery evidence remain separate;
- [x] governed inventory → verified-copy → optional-dual-write →
  human-confirmed-cutover → human-confirmed-rollback workflow and deterministic
  fixture; provider-specific routing, retention, and rollback evidence remain;
- [x] guarded live migration rehearsal across disposable MinIO/SeaweedFS
  (`ecbef00`) with explicit reserved-prefix cleanup and scalar evidence;
  production routing, retention, outage, KMS, clean-host, and disaster-recovery
  gates remain separate;
- [x] bounded `aiat.object-store-benchmark.v1` fixture/live-boundary contract
  measures upload/download checksum read-back and cleanup without selecting a
  provider; actual MinIO-vs-SeaweedFS comparison and recovery evidence remain;
- [x] bounded operator trace-evidence query and company trace sampling/
  retention metadata; task/usage/worker-transition rows plus direct
  model-usage/worker-artifact/integration-evidence, PM-inbound metadata, native
  transport/model/tool/audit/worker/integration spans, and optional safe
  identity delivery-attempt mail spans are joined without raw payloads, with
  legacy run fallback; provider mail-edge spans and production retention
  authority/audit/erasure/restore remain;
- [x] versioned descriptive SLO policy/report and bounded capacity/budget
  forecast contracts with operator-only routes and deterministic fixture;
- [x] payload-free API request observation ledger and trace/SLO projections;
- [x] signed identity-service outbound delivery-attempt projection for
  `mail_delivery` SLO evidence, including bounded trace filtering and safe
  delivery `trace_id`/`span_id` metadata;
- [x] deterministic native-span retention planner/fixture with explicit
  non-mutating archive/delete decisions, invalid-row fail-safe handling, and
  explicit-boolean legal-hold protection (`9a80c6c`);
- [x] operator-only `GET /observability/retention/plan` read model, generated
  API contracts, and `check_trace_retention.py --live` (`f8829d6`) with an
  explicit `mutation_performed: false` invariant; destructive enforcement,
  authoritative holds, erasure, project narrowing, audit, and restore parity
  remain separate gates;
- [x] type the retention-plan response and reject mutation claims at API
  validation (`b3fca97`); generated OpenAPI/SDK artifacts now expose bounded
  count/candidate schemas, including legal-hold fields, rather than an untyped
  object (`9a80c6c`).
- [x] add the provider-neutral `aiat.trace-retention-execution.v1` contract
  and deterministic in-memory preview/apply rehearsal (`01996c9`); `57e13cb`
  types source/backup/restored manifest digests, record counts, checked count,
  and clean-target verification, while `15054ba` types the authoritative
  hold-registry snapshot, `5d71309` types the bounded audit envelope, and
  `67f5eae` supplies the provider-neutral registry read adapter. Project scope,
  typed hold/parity/audit evidence, human confirmation, atomic adapter
  batching, and bounded metadata are covered; `96f5fc0` adds the local
  Postgres adapter and reserved-fixture certificate for backup/read-back
  parity, one human-confirmed trace-scoped delete, held-row preservation, and
  cleanup. Production registry/storage authority, erasure, durable audit,
  provider recovery, and restore rollback remain.
- [x] harden project-scoped retention execution (`61d2353`): a
  `project:<id>` scope requires the matching explicit `project_id`, and every
  non-invalid candidate—including retained and held candidates—must resolve
  through the project map before preview or adapter mutation. Scalar evidence
  is [`trace_retention_project_scope_contract.json`](mas/docs/provenance/trace_retention_project_scope_contract.json);
  live hold authority, erasure, durable audit, provider parity, and restore
  rollback remain separate gates.
- [x] payload-free `aiat.trace-incident.v1` summary and deterministic/
  fail-closed checker (`c357fdf`); scalar failure references and partial/empty
  coverage are descriptive;
- [x] operator-only incident API, generated contracts, dashboard proxy, and
  `/logs?trace_id=…` deep link (`b4b7cef`); the summary remains payload-free
  and non-gating while live incident population and richer chronology remain
  separate evidence work;
- [x] payload-free `aiat.mail-edge-observation.v1`/`aiat.mail-edge-coverage.v1`
  normalizer, verified-webhook/bounce coverage evaluator, conflict handling,
  and deterministic/fail-closed checker (`85369fe`);
- [x] identity-service migration `0003_mail_edge_observations`, signed
  delegated provider-webhook persistence, normalized event-ID idempotency and
  conflict rejection, and scalar `mail-relay` dashboard/trace/SLO projection
  (`cfafe38`); configured provider callback and selected-worker live evidence
  remain separate;
- [x] Add Resend/Svix raw-body verification with a bounded timestamp tolerance
  and provider-facing `/v1/mail-edge/provider-webhook/resend` route (`2d21a2f`);
  configured provider callback and selected-worker live evidence remain
  separate;
- [x] Classify projected `mail.provider_webhook.<event>` trace spans in the
  read-only mail-edge checker (`29d4da5`); configured provider callback,
  selected-worker, and durable bounce read-back evidence remain separate;
- [x] Add optional signed identity dashboard read-back, selected-trace
  filtering, and duplicate-event preference to the checker (`074ef8a`);
  configured provider callback, selected worker, and durable bounce evidence
  remain separate;
- [x] Join worker trace source coverage with explicitly scoped, payload-free
  mail-edge observations under `aiat.worker-mail-edge-coverage.v1` (`1d8aed5`);
  the deterministic certificate covers worker usage/artifact/model/worker and
  optional integration sources plus verified delivery/bounce signals without
  network or state mutation. Live worker/provider/bounce evidence remains
  separate;
- [x] Compose the durable worker/mail-edge certificate with the raw
  Resend/Svix provider-facing route (`0e0a76f`); the checker derives
  worker/trace scope from a durable provider-message delivery attempt and
  passes exact raw-body, replay/conflict/tamper, dual-Postgres reopen,
  payload-free join, and scoped-cleanup checks. External provider callback,
  delivery, recovery, selected worker, and sandbox evidence remain separate;
- native mail-edge/bounce/complete-span telemetry and production-like
  SLO/capacity evidence (PM/SCM and worker-recovery table projections are
  implemented);
- SeaweedFS benchmark against current MinIO;
- migration only if decision gate passes, using checksum parity and exact rollback;
- provider-backed encrypted Garage/R2/B2 or approved backup and clean-host/
  disaster-recovery restore proof (the provider-neutral encrypted envelope and
  local fresh-process restore prerequisites are implemented);
- optional Letta/Qdrant/Temporal evaluated through the disabled-by-default
  static contract (`2760c7a`/`5d62ca6`, with the Letta boundary at `7052d33`)
  and adopted only after live
  measurable-value, outage, backup/restore, and removal gates;
- multi-host gVisor pools and certified Kata-capable `vm_isolated` pools;
  direct Firecracker remains compatibility/benchmark evidence or a selected
  Kata host VMM.

### R7 — guarded self-improvement

**Plan:** [P2 Scale, Storage, and Guarded Autonomy](Docs/current/plans/P2_SCALE_STORAGE_AND_AUTONOMY_PLAN.md)  
**Depends on:** R2 workers, R3 flows/evidence, R5 operator UX, R6 reliable execution

**Progress:** the `aiat.self-improvement.v1` contract now carries a typed
opportunity and canonical project request with owner, risk, budget, evidence
policy, and source metadata. Independent coding/testing/review/security/
migration/rollback gates are separate from human approval; the deterministic
fixture completes shadow, canary, promotion, and an exact rollback to the prior
immutable version. The authenticated `POST /projects/self-improvement` path
and `AgentStorage.create_self_improvement_project` now delegate the request
through the canonical project writer (`64218ab`). The project config now stores
a validated revisioned lifecycle snapshot with project-history entries, and
authenticated read/reference/action endpoints can link issue, worker-run, artifact, budget,
branch/SBOM, deployment, repository, and evidence records without duplicating
their authority; the authenticated action endpoint applies gate, shadow,
observation, canary, promotion-request, human-approval, and rollback commands
through the same compare-and-set writer. `scripts/check_self_improvement_lifecycle.py --live --json`
still fails closed until a live control-plane/worker integration is configured.
The local Postgres certificate `10983c8` now exercises the same canonical
writer end-to-end: six technical gates, stale-revision rejection, human-only
promotion, five artifact read-backs, exact rollback, durable outcome/history,
and scoped cleanup pass in
[`mas/docs/provenance/self_improvement_postgres_evidence.json`](mas/docs/provenance/self_improvement_postgres_evidence.json).
Live provider, issue/worker execution, branch/artifact generation, budget
settlement, and deployment evidence remain open.
The bounded `aiat.self-improvement-candidate-detection.v1` detector now
normalizes defect, metric, upstream-update, cost, and operator-goal signals,
collapses exact duplicate IDs, rejects conflicting reuse, maps risk/budget
deterministically, and cannot create projects, reserve budget, grant
credentials, or change deployments. The lifecycle now persists bounded
terminal outcome records containing cost, incident count, rollback state, KPI
learning, evidence references, and an actor through the same revisioned
project-config/CAS writer; identical outcome IDs are idempotent and conflicting
retries fail closed. Live signal integrations, worker execution, and provider
reconciliation remain open. The lifecycle also records a frozen
`aiat.self-improvement-artifacts.v1` five-kind manifest for change, provenance,
SBOM, migration, and rollback artifacts, links each checksum-bearing artifact
ID through the canonical reference map, and rejects incomplete, mutable, or
conflicting manifests. `ImprovementArtifactBundle.from_worker_artifacts` now
converts normalized worker-result records (including canonical artifact-row
IDs) into that manifest, and `ImprovementArtifactReadback` verifies provider
bytes by SHA-256 and size without retaining bytes in lifecycle state; the
deterministic lifecycle fixture exercises all five records and read-backs.
Live certified-worker generation and external provider read-back remain open.
The core lifecycle, artifact/read-back, candidate-detection contracts and
deterministic fixtures are now committed as `4d8dddf`; authenticated
API/storage integration is committed in `64218ab`, and the local durable
certificate is committed in `10983c8`; neither counts as live worker or
provider certification.

Required outcomes:

- improvement opportunities create canonical projects with owner, risk, budget, and evidence (typed request, authenticated project API, canonical storage writer, revisioned lifecycle snapshot, reference-link API, and governed action API implemented; live database/provider evidence remains);
- [x] bounded candidate detection covers defect, metric, upstream-update, cost,
  and operator-goal signals with deterministic deduplication/risk/budget
  mapping and no project, budget, credential, or deployment side effects;
  live signal integrations remain open;
- coding, test, review, security, migration, and rollback gates remain independent while licence metadata is collected without gating (contract implemented; live workers remain);
- [x] deterministic fixture completes shadow/canary/promotion with explicit regression thresholds;
- [x] deterministic fixture proves exact rollback to the prior immutable version;
- [x] no agent can approve promotion or self-grant authority through the contract; credential, budget, and deployment integrations remain separate gates.
- [x] persist bounded outcome, cost, incident, rollback, and KPI-learning
  records in the revisioned lifecycle snapshot with idempotent outcome IDs;
  live worker/provider reconciliation remains open;
- [x] persist a frozen five-kind artifact manifest for change, provenance,
  SBOM, migration, and rollback references with SHA-256 identity and canonical
  artifact links; normalized worker-result conversion and checksum/size
  read-back evidence are implemented; live certified-worker/provider evidence
  remains open;

## 5. Dependency view

```mermaid
flowchart LR
    R0["R0 Docs authority"] --> R1["R1 Release integrity"]
    R1 --> R2["R2 Certified workforce"]
    R1 --> R4["R4 Identity + collaboration"]
    R2 --> R3["R3 Projects + flows"]
    R3 --> R5["R5 Operator experience"]
    R4 --> R5
    R1 --> R6["R6 Storage + multi-host"]
    R3 --> R6
    R2 --> R7["R7 Guarded self-improvement"]
    R5 --> R7
    R6 --> R7
```

## 6. Now, next, later

Project-detail stale/retry state is recorded in the dashboard evidence fixture; it extends the existing project workspace test and is included in the current 58/59 matrix count. A source-built project-detail first-load failure path is separately proven with explicit backend error detail and keyboard-visible Retry recovery (`f364763`). The project workspace sub-surface now separately retains canonical activity/resources/cost data and its repository snapshot through failed refreshes with Retry recovery (`cb1c665`), and its nested tabs have semantic relationships plus keyboard recovery (`fcb0f4b`).

### Now — R1/P0

1. [x] Remove licence/redistribution from code-level gate predicates and retain it as metadata/notices only.
2. [x] Make the remaining operational certification gates consistent and executable in steward/API certification paths.
3. [x] Reconcile OpenCode worker scan/certification records. [x] Provision the pinned scanner set under Python 3.12; retain the exact compressed v1.18.21 r4 source snapshot, sanitized Semgrep/TruffleHog/SkillSpector outputs, per-rule counts/hashes, SBOM, and AIAT boundary result. [x] Resolve the four Semgrep rule-execution failures by narrowly excluding the two failing workflow matchers and carrying their seven same-source findings into review. [x] Add a pinned Bun 1.3.14 transpilation plus Semgrep 1.168.0 scan for all six TypeScript parser-gap paths; all three AIAT-serving files scan without parser errors, with four path-join records open at three locations. [ ] Review/disposition the 513 active scanner records (not unique vulnerabilities), resolve the remaining non-runtime LSP parser error, and keep OpenCode inactive until the technical gate passes. Scanner execution errors and unexplained errors are 0.
4. [x] Reconcile all checked-in worker manifests with the runtime catalogue, company references, OpenCode Compose/version link, provenance, and metadata-only notices.
5. [x] Add the fail-closed local image identity probe (`7d69fbd`) and development/release wrapper separation (`fd41874`); [x] add fail-closed CycloneDX artifact validation (`42b03a3`); resolve deployment image refs and generate matching source/version provenance/SBOM remain release work.
6. [x] Add CEO identity/section ACL contract and API matrix. [x] Exercise the authenticated local operator/CEO/service/worker matrix. [x] Run the bounded dashboard/UI matrix (105 passed, 2 skipped, 0 failed; payload-free summary at [`provenance/dashboard_playwright_local_summary.json`](mas/docs/provenance/dashboard_playwright_local_summary.json)), including a 20-route light/dark token sweep and a disposable project workspace creation/detail path with cleanup. CEO chat/hiring/flow-mutation specs remain excluded because they can enqueue provider-backed work. [x] Keep local wrapper principals distinct and propagate the company timezone (`fd41874`). [ ] Repeat the full dashboard/UI matrix on native Linux and complete provider-gated CEO/worker execution.
7. [x] Remove high-cardinality metric labels and classify every AIAT label's
   bounded cardinality basis; [x] reconcile the current local scrape (31
   bounded series, retained at [`provenance/metric_series_live.json`](mas/docs/provenance/metric_series_live.json)); [x] run the durable local native many-project scrape (10,000 Postgres rows, 31 bounded series, scoped cleanup, and baseline restoration, retained at [`provenance/metric_series_many_projects.json`](mas/docs/provenance/metric_series_many_projects.json)). [ ] Repeat on a clean native-Linux release host.
8. [x] Split the heavyweight tool image and define budgets (`b24ca0c`). [x] Measure both profiles on the current local Linux engine. [x] Validate the minimum CycloneDX artifact shape when an SBOM is supplied (`42b03a3`). [ ] Repeat on a clean native-Linux release host with compressed archive/SBOM/scan evidence.
9. [x] Codify the static/live network boundary verifier and remove the OpenCode runtime from the runner network (`43bee16`). [x] Move the deny/allow rows into `aiat.network-boundary-policy.v1` and make static/live checks consume them (`96fb71f`). [x] Retain the 2026-10-01 local 11-runner denial/allow certificate; the 2026-10-02 authenticated API/Compose connectivity recheck passes, but the runner matrix is incomplete because all 11 containers remain stopped without provider-dispatch authorization. [ ] Re-run all 11 runners after explicit safe dispatch authorization and repeat on a native-Linux release host.
10. [x] Add the fail-closed native release-host preflight (`--require-native-linux`), include it in the aggregate `release_environment:live` child (`4d7a495`), and retain the current WSL blocked result at [`native_release_preflight.json`](mas/docs/provenance/native_release_preflight.json); [ ] run the live network/sandbox/recovery evidence on native Linux.
11. [x] Publish a current progress ledger.
12. [ ] Refresh the frozen release ledger after native/live evidence.

The trace-evidence/native-span core is now reviewed and committed as `77d5494`;
API/storage writer wiring, native deployment read-back, model/mail coverage, and
retention enforcement remain separate R1/P2 evidence gates.
The bounded model-routing/profile group is committed as `288996e`; its static
and unit evidence passes while provider-specific live outage/recovery remains
an explicit open gate.

### Next — R2 to R5/P1

1. Keep the 15-slot default-worker binding matrix green, then certify all
   default worker adapters and stewards.
2. Finish versioned, schema-driven flows and evidence policies (catalogue/export, editable generated forms, canonical template consumption, scoped persistence, deterministic scope precedence, core checks, consolidated API/dashboard evidence-package views, bounded graph-rewrite migration, exactly-once profile learning, sprint retrospective lineage, deterministic legacy-alias dry-run audit, operator-approved immutable saved-definition worker migration, and the local Compose UI golden path are implemented; native UI and live recovery proof remain).
3. Complete identity/mail, YouTrack ACTIVE, and GitHub App certification.
4. Modularise the control plane and generate clients.
5. Finish model/budget/executive paths; focused override-expiry normalization,
   terminal-settlement replay, explicit LLM transient-status classification,
   bounded persisted model/provider cooldown filtering, deterministic
   runtime/profile catalogue export/reconciliation, the bounded executive
   reconciliation report, the fail-closed `--live --require-approved` model
   profile verifier, `aiat.executive-views.v1` role projections, dedicated
 read-only `/executive/views/{role}` endpoints, reservation/settlement
   invariant auditing, role-scoped `aiat.executive-action.v1` CFO/CTO/CEO writes,
   and the typed dashboard confirmation panel now pass. Local persisted profile
   retained historical coverage is complete at 93/93 approved covered versions with no pending registered model after exact unreferenced smoke-fixture cleanup; the active registry now has 92 entries after retired Groq model removal;
   the explicit OpenCode/LiteLLM identity alias is reconciled and one
   no catalogue finding remains; provider-specific live recovery,
   broader governance forms, and broader chaos/live evidence remain. CEO API-owned action/read citations,
   explicit fallback markers, bounded project/flow/governance/worker/credential/
   integration/tool/project-evidence/log links, payload-free artifact/model/
   runtime/usage/worker-run/trace references, dedicated evidence records, and
   the bounded fourteen-kind `aiat.evidence-detail.v1` scalar projection,
   operator-authenticated artifact/usage read authorities, temporary-detail-
   unavailable identity recovery, and stale-refresh retention with an explicit
   retry control now pass. The combined governance model-profile/catalogue/
   WorkerRun/steward view also retains its last known state with explicit
   stale/retry recovery (`52de581`), and System Control retains its last known
   runtime status with explicit stale/retry recovery (`f445c17`); the Projects
   list retains its paired project/flow read state with explicit stale/retry
   recovery (`d3482ab`); the Tools catalogue retains its last known data with
   explicit stale/retry recovery (`5f4b0eb`) and fails closed on denied reads
   while preserving last-known tables/details (`b418f8a`); the dead-letter queue retains its
   last known messages (`823fa6d`) and fails closed on denied read/replay
   responses while preserving only last-known messages (`e6ab3a1`), the
   credentials list retains redacted
   metadata (`970f09c`) and now fails closed on denied reads while retaining
   only previously loaded metadata (`982c9c0`), Metrics retains successful series through partial
   query failures (`85596b0`) and fails closed on denied query-family responses
   while preserving only last-known series (`b64b15e`), and the shared
   identity-resource tables retain
   rows through failed refreshes and recover cleanly on retry (`46eccee`); their
   semantic table/action baseline plus named main/status/metadata/table
   regions is covered by `651ad11` and `a260e04`; the operator sign-in route's
   accessibility baseline is covered by `d928834`; the shared `EmptyState`
   primitive hides decorative status icons (`24be4ba`); the
   System Overview source-status surface classifies healthy/partial/offline
   reads and exposes a bounded GET retry (`50cee61`), while its 401/403
   access-denied branch retains available values read-only and hides retry and
   first-run seed actions (`b0ab779`); the
   Flows list retains definitions through
   failed refreshes (`a0faf5b`) and now fails closed on denied reads/deletes
   while preserving only read-only last-known definitions (`3108b02`); the flow editor exposes explicit first-load
   unavailable and retained-canvas stale/retry recovery (`b5098e7`); the project
   workspace retains its last summary and repository snapshot through failed
   refreshes with Retry (`cb1c665`) and its nested tabs expose semantic
   keyboard recovery (`fcb0f4b`); Container
   Logs retains its last buffer through
   failed SSE reloads (`280d363`) and fails closed on denied 401/403 SSE
   responses while preserving only last-known lines (`156597c`), Agent Streams retains history/messages
   through reconnect or history failures (`3e8a0ea`) and fails closed on
   denied history/SSE responses while preserving only last-known messages
   (`118ff18`), the Hiring Board retains
   workers through failed refreshes (`7541b84`), and the CEO Live Feed retains
   history/messages through reconnect failures (`1761429`) and fails closed on
   denied history/SSE/composer responses (`a3cbd99`), and the CEO Command
   Center chat retains its transcript through stream/history failures with a
   keyboard-visible retry (`beabb95`), and the Project evidence package page
   retains its last successful package through a failed refresh and recovers
   through Retry (`bc80ad5`); the Tools catalogue now has named regions,
   captioned/scoped tables, keyboard expansion, and 44px controls (`83e39e6`);
   the dead-letter queue now has named queue/disclosure regions, pressed-state
   severity filters, and 44px recovery/selection/replay/inspection controls
   (`99a19a2`);
   the Credentials page now has named main/security/data regions, a
   captioned/scoped table, a labeled creation dialog, and 44px refresh/audit/
   selection/copy/delete/dialog controls (`93fdfbc`);
   the Metrics page now has named main/summary/chart regions, a semantic
   time-range control, and 44px range/refresh/retry/empty-state controls
   (`da113af`);
   the Hiring Board now has named main/policy/summary/filter/table regions,
   integration/runtime status landmarks, a captioned/scoped worker table,
   keyboard-expandable rows, associated registration-dialog fields, and 44px
   refresh/register/filter/selection/row-action/dialog controls (`826b4c5`);
   broader stale/offline recovery remains.
6. Complete accessible, mobile, evidence-linked operator UX; the local WSL2 Compose Playwright suite passes 58/59 with one explicit safe-fixture skip, including hierarchy communication-policy/path tracing and retained hiring evaluation details. Focused shell/identity regressions pass 2/2 and 1/1 for skip-link/mobile focus recovery and stale-record/retry preservation, and source-built theme preference tests pass 2/2 for persisted light/dark and system-media switching. A targeted system/PM resilience filter passes 4/4 for partial/offline visualization and conflict-preserving integration refresh, source-built governance, System Control, Projects list, Project evidence package, Tools catalogue, dead-letter queue, credentials, identity-resource, Metrics, Flows, flow editor, project detail, Container Logs, Agent Streams, Hiring Board, CEO Live Feed, CEO Command Center chat, evidence-detail, system-visualisation, and PM integrations read-surface stale/recovery tests pass 1/1; Governance, System Control, Project Detail, evidence-detail, system-visualisation, PM integrations, Projects, Flows list, flow-editor, Tools catalogue, dead-letter queue, credentials, Metrics, Container Logs, Agent Streams, Hiring Board, CEO Live Feed, and CEO Command Center chat focused accessibility baselines also pass 1/1 (`f4ae7eb`, `543f392`, `40b87dd`, `32f3a76`, `ed5e551`, `bbd6ba3`, `7828b48`, `6b0413b`, `140af1c`, `83e39e6`, `99a19a2`, `93fdfbc`, `da113af`, `993b1cb`, `d320383`, `826b4c5`, `1f947a9`, `8ffb5df`), and the flow-builder golden path is restored by disabling stale project flow-list caching. Page-by-page parity, native-Linux WCAG/mobile/visual evidence remains open.
The dashboard matrix's project-detail stale/retry path is an extension of the
project workspace test and is included in the current 58/59 evidence count.
The source-built project-detail state test additionally covers a failed first
read, backend error detail, and recovery through Retry (`f364763`).

The same source-built project-detail test now also covers the named
page/loading state, explicit project status, 44px refresh/retry/back and
primary project-view tab targets, and semantic project/workspace tab-panel
relationships (`40b87dd`). This is a focused page-level baseline, not full
WCAG or native-Linux certification.

The same source-built workspace test now also covers semantic nested
Activity/Resources/Cost tab relationships and Arrow/Home/End keyboard recovery
(`fcb0f4b`); this is a focused accessibility baseline, not the full WCAG or
native-Linux gate.

The source-built Projects list test also covers its table caption/scoped
headers, description disclosure, responsive table wrapper, and 44px controls
(`7828b48`); native-Linux and broader WCAG evidence remain open.

7. [x] Project the typed company timezone through prompts, scheduler, clock
   tool, dashboard, and Compose defaults; reconcile prompt/tool-grant drift
   with the manifest/policy checker and canonical review/privileged adapters.
   Runner prompt propagation and invalid-zone fallback are committed as
   `c955ac8`.
   The prompt/tool reconciliation implementation is committed as `20f0499`.

The local operator UX evidence now includes stale/retry handling for project
detail, including explicit first-load unavailable/Retry recovery (`f364763`),
project evidence package (`bc80ad5`), identity (`46eccee`), PM
integrations, system visualization, governance, system Control, Projects,
Tools, DLQ, credentials metadata, Metrics, Flows, Container Logs, Agent
Streams, Hiring Board, CEO Live Feed, and CEO Command Center chat;
the Credentials page also has a focused table/dialog accessibility baseline
(`93fdfbc`);
the Metrics page also has a focused summary/chart/time-range accessibility
baseline (`da113af`);
the Container Logs page also has a focused stream/filter accessibility baseline
(`993b1cb`);
the Agent Streams page also has a focused stream/filter/feed accessibility
baseline (`d320383`);
the Hiring Board page also has a focused policy/table/dialog accessibility
baseline (`826b4c5`);
the CEO Live Feed also has a focused composer/filter/feed accessibility baseline
(`1f947a9`);
the CEO Command Center chat also has a focused main/workspace/transcript/
composer baseline with live status, 44px navigation/composer/quick-command/
recovery targets, guidance regions, and a mobile-safe accessible activity link
(`8ffb5df`);
System Control also has a focused main/loading baseline with explicit runtime-
status/schedule/control/dialog regions, scheduled-event semantics, and 44px
refresh, retry, shutdown/resume, schedule-input/save, and confirmation controls
(`543f392`);
the Governance page also has a focused main/read-surface baseline with explicit
executive/model-profile/WorkerRun/steward/catalogue regions, a captioned/scoped
WorkerRun table, accessible catalogue status, and 44px refresh, retry,
executive-form, and confirmation controls (`f4ae7eb`);
native-Linux and broader WCAG/mobile/visual evidence remain open.

### Later — R6 to R7/P2

1. [x] Implement the object-store conformance, verified-copy, backup/restore,
   and governed migration workflow fixtures; execute the scoped conformance
   against the current deployed local MinIO and retain its 8/8 evidence; run
   the disposable same-provider backup/restore rehearsal and retain its
   parity/cleanup evidence. [x] Add the bounded benchmark contract and
   fail-closed two-provider runner; provider comparison, migration, and
   optional routing changes remain separate follow-up work.
2. [x] Define the disabled-by-default optional memory/workflow service
   catalogue and scalar contract (`2760c7a`/`5d62ca6`); [ ] run live
   value, outage, backup/restore, and removal evidence only after explicit
   operator endpoints, versions, budgets, project scope, and certified
   sandboxes are supplied.
3. [x] Certify the bounded local Postgres worker lease/recovery boundary
   (`a413997`), complete local governed in-flight version pinning
   (`7c1ef74`, extending `6a10b0e` and building on `dbf6d10`/`8bb0a91`), deterministic placement policy
   (`db22e60`, extended with worker-plane isolation by `3fb15db`), authenticated
   durable host registration/heartbeat lease state (`500fc57`, host-plane
   persistence by `3fb15db`), host capacity reservation/settlement (`232c0bb`), canonical
   multi-host selection/scheduling (`d9917f8`), durable Worker Run host
   assignment (`08f1610e`), and durable host
   fencing/recovery (`72e59ec`); [ ] prove live worker dispatch, provider/
   sandbox recovery, and Kata-capable `vm_isolated` worker pools. [x] Define
   the fail-closed direct Firecracker compatibility launch contract and
   readiness checker (`5ed0a0b`); [ ] provide a certified Kata host profile
   (or an explicitly approved compatibility benchmark), real sandbox
   smoke/network evidence, and provider/recovery proof.

The `d45e4dd` extension closes the bounded local duplicate-effect boundary:
concurrent duplicate host claims are rejected before a second adapter dispatch,
and terminal/alias idempotency replays return the canonical run without
redispatch. `7c1ef74` closes the complementary complete local control-plane
version-pin boundary, including model-resolution snapshots, while independent
deployed-host process boundaries, provider recovery, and sandbox execution
remain open.
4. [x] Certify the bounded governed self-improvement lifecycle and exact
   rollback against local Compose Postgres (`10983c8`); [ ] complete the live
   issue/worker/provider/deployment lifecycle and independent recovery proof.
5. [x] Define versioned SLO targets and deterministic durable-usage capacity/
   budget forecasts; establish production SLO, capacity, soak, chaos, and
   disaster-recovery cadence with native evidence.
6. [x] Verify the local tool-service usage/native-span read-back with the
   bounded `time_now` probe and add the metadata-only mail-edge/bounce
   contract/checker (`85369fe`); [x] certify local durable worker-run and
   payload-free trace read-back (`acd3f06`); [x] certify the reserved local
   Postgres retention execution batch (`96f5fc0`, evidence at
   [`provenance/trace_retention_execution_live.json`](mas/docs/provenance/trace_retention_execution_live.json)); [x] add a selected live
   model-backed worker and identity provider webhook persistence through the
   retained `17f6547`/`def4fe9` certificates; [ ] add deployed external
   callback/delivery, provider outage recovery, production hold authority,
   durable audit, erasure, and restore rollback evidence.

### Additive operator-UX target — Live Operations Center (2026-12-08)

**Status: Target; implementation and certification not started by this decision.**
Extend the existing dashboard with company-wide live work tracking and an
optional animated office, backed by an AIAT-owned read-only activity projection.
Reuse existing hierarchy, project, stream, run, approval, trace and usage
surfaces; cover both governance agents and specialist workers. Evaluate
Paperclip Office's rendering seam and Don't Be Michael's UX without importing
their execution, permissions or control planes. Deliver the accessible work
tracker and evidence links before office animation, then bounded replay and
performance verification. Track under P1 operator UX without reordering P0
release-integrity gates or changing existing alpha/release evidence.

- [Feature contract](Docs/current/FEATURE_DASHBOARD_AND_OPERATOR_UX.md#live-operations-center--target)
- [Implementation sequence](Docs/current/plans/P1_DEFAULT_PRODUCT_COMPLETION_PLAN.md#live-operations-center--planned-increment)
- [OSS candidate decision](mas/docs/AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md#visualization-only-candidate-addendum--2026-12-08)

## 7. Available choices outside the minimal roadmap

The roadmap does not require every useful resource to be enabled in the minimal stack. The personal operator may configure and use these normally at any time:

- TruffleHog, Plane, OpenProject, ZITADEL, Vault, Ansible, Neo4j Community, Grafana, and other technically suitable tools;
- AutoGen, OpenClaw, and other runtimes through bounded specialist adapters rather than as the AIAT control plane;
- browser-use and other browser runtimes with the same identity, network, file, action, and audit guardrails;
- any PM, SCM, identity, secrets, storage, memory, monitoring, or workflow provider that preserves AIAT authority;

The following architectural claims remain outside the roadmap:

- embedding Paperclip or another external control plane;
- claiming SeaweedFS is current before a measured, reversible migration;
- treating historical PDR/CDR/research documents as implementation completion.

Licence family does not decide inclusion. The metadata catalogue records licence/notices when known. Security, privacy, compatibility, resource use, operations, and personal value determine how a resource is integrated.

## 8. Roadmap maintenance

Update this file when milestone order, status, or dependencies change. Update the target programme when an architectural/programme decision changes. Update a feature specification when its contract or current implementation changes. Update a plan when execution scope or its exit gate changes.

Every completion change must include:

- the exact code/schema/manifest/provenance change;
- tests and live evidence appropriate to risk;
- the defect or acceptance item closed;
- remaining limitations;
- roadmap and feature-status updates in the same commit.

Do not mark a milestone complete from implementation alone when its stated live, human, security, migration, or recovery certification is still pending.
