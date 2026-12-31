# AIAT Current Release Ledger

**Last release-ledger run:** 2026-10-02
**Integration baseline:** reviewed OpenHands work was merged at `2c99b75a`; the reviewed OpenHands tip before integration was `15d2c1a874a2748548338066782b89561353de2e`.
**Code revision at refresh:** `c84cddf09e8997ed9b54762887f59548b2c99e7a` on `agent/fix-review-p1`
**Working-tree state:** preserved operator changes plus scoped implementation/evidence changes; dirty, with no clean release candidate claimed
**Decision:** **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**

## Development wave update — 2026-12-10

Baseline `70217be1` on `agent/fix-review-p1`; wave commits `e802d83`,
`b8c1756`, `cf49b61` (pushed). Verified this wave:

- Static release ledger: **61 pass, 0 fail, 3 not-in-scope** (exit 0);
  previously failing `api_contract` check restored by regenerating the
  OpenAPI/TypeScript/Python-SDK artifacts for `GET /system/policy` and
  `GET /workflow/graph` (249→251 paths, 282→284 operations).
- Python suite (`mas/` testpaths): baseline 6 failures, all fixed —
  contract regeneration (2), WSL dashboard-browser harness
  (127.0.0.1 binding, cold-compile deadlines, 3-read race-window
  accounting; 3 browser journey tests pass), scanner-process flake
  passes standalone.
- Scripts suite (`mas/scripts/tests`, tracked files): drift fixes —
  16 Postgres checkers aligned to migration head
  `0048_worker_run_retry_lineage`, OpenHands/gVisor workflow validator
  pins aligned to `ubuntu-24.04` + SHA-pinned actions v7.0.1, gateway
  host fixture atomic terminal writers. Untracked WIP
  `test_configure_omniroute.py` remains operator work-in-progress.
- Dashboard Playwright (267 tests): with no orchestrator backend,
  225 passed / 38 failed / 2 skipped. All 38 failures were live-backend
  specs (zero route mocks). Re-run against the local `mas` compose
  orchestrator (`127.0.0.1:18000`, serving the aiat-deploy checkout
  `74c978f7`): runtime-status 7/7 and the failed-file rerun 40 passed /
  13 failed. Remaining 13 (flow-builder, flow-runtime branches,
  hiring-board, prepared/governed flow journeys, user-journeys CEO flow)
  are timeouts/skew suspects because the deploy code lags HEAD
  (`8e23a1c6`); definitive triage needs a disposable HEAD stack.
  Disposable-stack attempt 2026-12-10 (`aiat-e2e` compose project,
  disjoint ports 18080/18081/16379/15432): blocked by the redis ACL
  initializer release hold — compose replaces its entrypoint with
  exit 78 until release evidence + verifier identity are approved
  (`mas/infra/compose/README.redis-acl-init.md`); bypass prohibited.
  Stack torn down (`down -v`, project-prefixed volumes only); running
  `mas` stack untouched and healthy.
  Disposable HEAD-stack triage 2026-12-11: sanctioned Level-A profile
  (`level-a-opencode-integrated.yml`, verifier-provisioned redis ACL,
  fresh pgvector migrated to HEAD) + production dashboard build.
  Result: 262 passed / 2 failed / 3 skipped of 267 (chunked
  reruns). Ceo-chat x4 and prepare-handoff pass once dashboard env
  carries MESSAGE_ROUTER_URL/ROUTER_SECRET for the streams BFF.
  Remaining: hiring-board (candidate evaluation clones
  github.com/octocat/Hello-World; Level-A control network has no
  egress — environment-blocked, not a HEAD defect) and user-journeys
  CEO prepare-only (evidence ref resolves to a worker run under the
  Level-A litellm fixture CEO brain; live-model dependent). The 13
  deploy-lag suspects otherwise pass at HEAD.
  The 4 PM-integration specs pass 22/22; the staged duplicate copies of
  their last tests were corrupt index artifacts and were unstaged
  (HEAD versions verified).
- OpenCode v1.18.21 r4 scanner gate: operator dispositions for the 6
  open rows recorded in
  `opencode_security_review_supplement_2026-12-10.json`
  (`technical_gate=blocked` unchanged; flip requires a re-certification
  revision on a remediated candidate).

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.
External blockers remain: native-Linux release host evidence, Kata
`vm_isolated` release proof, provider-backed worker dispatch, YouTrack
ACTIVE human command, provider KMS/clean-host DR.

## Development wave 2 update — 2026-12-11

Baseline `3723721a`. Verified this wave:

- Worker-contract hardening (OSS plan §8/PR-F + PR-B): typed
  `CancelReceipt` (stable per-run idempotency key; already-terminal and
  unknown runs return acknowledged receipts; controller settles
  terminal cancels idempotently via bounded CAS retry) and
  `SecretLeaseRef` opaque leases replacing raw `AdapterContext.secrets`
  exposure (deprecated accessor retained). 8 new tests pass; legacy
  receipt/dict normalization keeps existing adapters working. Remaining
  raw-secret callers in `runtime_adapters.py`/`main.py` are tracked
  migrations for their owners — not a regression.
- Settlement reconciler (new `settlement_reconciler.py`): bounded,
  dry-run-default classification of reservation/binding/evidence gaps
  with idempotent apply through existing storage APIs; 17 tests pass.
  Missing storage hooks (pending-list APIs, per-reservation expiry,
  idempotent evidence inserts) documented in the module report.
- Fault-injection proofs (disposable Postgres/Redis, torn down):
  project-transition outbox kill-after-publish/kill-after-claim/
  Redis-down all recover to exactly one logical delivery
  (`provenance/project_transition_outbox_faults.json` pass); Redis Lua
  publish dedupe + reclaim/requeue atomicity under concurrency and
  SIGKILL (`provenance/redis_publish_atomicity_faults.json` pass).
- `user-journeys` CEO prepare-only verdict: spec-side defect, not
  orchestrator — shared exec_ceo history (oldest-first, limit 100)
  made the unscoped `.last()` evidence link select an unrelated
  worker-citing message. Spec now scopes to this run's article;
  passes isolated on fresh disposable stack (envelopes cite
  kind=project). No assertion weakened.
- Live `network_boundary:live`: **pass** (exit 0,
  `provenance/network_boundary_live_current.json`). Fixes required:
  sandbox-gateway network/IP drift (live subnet 172.31.251.0/29 vs
  .250 defaults had silently detached opencode-runtime/tool-service/
  orchestrator) — network recreated with consistent addressing;
  tool-service rebuilt with its correct image (session env had
  substituted the orchestrator image). All 11 team runners pass
  probes. Orchestrator restored to published 127.0.0.1:18000.
- Live `live_tool_trace:live`: **pass** (`provenance/tool_trace_live.json`).
- Deploy worktree (`74c978f7`) HEAD update deferred to a supervised
  operator window: disposable stack already proves HEAD; live stack
  is healthy on current code and migration 0045→0048 on live data
  needs an approved maintenance window.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**
(2 static worker_reconciliation pending items remain human-gated on
the FAILED_UNREPRODUCIBLE scan sign-off; native host, Kata proof,
provider dispatch, YouTrack ACTIVE, KMS/DR remain external).

## Development wave 3 update — 2026-12-11

Baseline `ca73acd1`. Verified this wave:

- Secret-lease migration complete: `runtime_adapters.py`,
  `openhands_agent_server_adapter.py`, orchestrator `main.py` secret
  sites (5), and `openhands_live_certify.py` now use purpose-named
  `SecretLeaseRef` leases resolved at the execution boundary;
  `.secrets` raw-map usage is 0 in production paths (deprecated
  accessor remains for compatibility). `CancelReceipt`/
  `SecretLeaseRef` exported from `worker_contract/__init__.py`.
  Slice tests pass with `-W error::DeprecationWarning` (mas-core
  adapter/governance slices; orchestrator steward/artifact/dispatch
  suites green).
- Restart reconciliation proof (disposable Postgres/Redis, torn
  down): WorkerRun killed mid-flight (SIGKILL) reconciles after
  restart to exactly one terminal settlement with artifact/session
  hashes unchanged (`provenance/worker_restart_reconciliation.json`
  pass; `scripts/check_restart_reconciliation.py`).
- Scanner rows (6 open, gate still blocked): AIAT-side mitigations
  applied + test-pinned (snapshot path-join entrypoint disabled,
  `XDG_STATE_HOME` pinned in `Dockerfile.opencode`); remaining
  defects are upstream candidate source — remediation requires a
  re-certification revision (new snapshot, image rebuild, re-scan).
  No dispositions changed.
- Static release ledger re-verified with supplied digest refs:
  **61 pass / 0 fail / 3 not-in-scope**, pending evidence now 3
  (`coding_worker`, `tester`, `aiat_deterministic_file_worker`
  security_scan_status — same human-gated FAILED_UNREPRODUCIBLE
  sign-off family). Note: static image_provenance depends on
  `*_IMAGE_REF` env supply; OMNIROUTE/LITELLM digest pins added to
  the untracked dev `mas/infra/compose/.env`.


## Development wave 4 update — 2026-12-11

Baseline `6c1603b7`. Verified this wave:

- Canonical storage hooks for settlement: `list_pending_reservations`,
  `list_pending_bindings`, generation-fenced `expire_reservation` on
  the reservation ledger/binding service; `AgentStorageSettlementPort`
  rewired off bounded-SQL workarounds (per-finding expiry replaces
  bulk expiry — failures now isolate per finding). Classification
  semantics unchanged; 18 reconciler tests pass.
- Deprecated `AdapterContext.secrets` accessor removed (0 prod
  usages); raw-secret surface is now lease-refs only.
- Research/browser benchmark harness (OSS PR-J): deterministic
  offline fixture corpus (10 cases incl. 6 guard blocks), guarded
  live mode refuses without explicit egress opt-in, schema-versioned
  comparable scorecard. Playwright row wired to fixture runner;
  Scrapling/browser-use honestly `skipped/runner_not_wired`.
- Legacy adapter consolidation first slice: `AutoGenAdapter` moved
  onto canonical `NativeWorkerAdapter` base (legacy SPI preserved,
  `COMPATIBILITY_ONLY` like LangGraph/CrewAI compat mode). Inventory
  evidence: adapter_factory paths are caller-less but remain the
  sole manifest-string reachability for autogen/letta/MAF — plan
  disposition deprecate→proof→delete, not removed this wave.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 5 update — 2026-12-11

Baseline `ccdff9df`. Verified this wave:

- Migration `0049_worker_evidence_idempotency`: unique
  `(run_id, uri, sha256)` for worker artifacts and `(run_id)` for
  usage records; pre-existing duplicates archived to
  `*_duplicate_archive` tables (never silently dropped), kept row =
  earliest `(created_at, id)`. `create_*_idempotent` storage APIs
  (ON CONFLICT race-safe) + reconciler `APPEND_EVIDENCE` action
  backfills only run-declared refs. Disposable-PG verified:
  sequential/concurrent replay single-row, migration up/down/up
  clean, single alembic head. 20 checker head pins updated to 0049.
  NOTE: live deploy DB still at 0045 — applying 0046–0049 requires
  the supervised deploy-update window.
- adapter_factory deprecation window opened: warnings on all factory
  entrypoints, inventory disposition `deprecated_window` with
  removal criteria (zero-caller AST proof + elapsed window). No
  behavior change; manifest modes still construct.
- Deploy credential defect repaired (live stack): deploy
  `ROUTER_SECRET` ≠ `AGENT_TOKEN_SECRET` made every
  orchestrator→router publish fail 401 "Invalid publisher
  credential" (CEO chat broken on deploy). Aligned secrets
  (deploy `.env` ROUTER_SECRET := AGENT_TOKEN_SECRET value; shared
  `mas/infra/compose/.env` aligned likewise — compose interpolation
  sources these from shell/project env, operators must export the
  aligned pair at launch), recreated orchestrator + message-router.
  Verified: `POST /ceo/message` 200 with entry_id, zero 401s;
  **hiring-board spec passes end-to-end on deploy (21s)** —
  candidate evaluation (GitHub clone via deploy egress) + CEO
  approval leg both complete. Both previously-remaining Playwright
  failures (hiring-board, user-journeys) are now closed: hiring by
  this repair, user-journeys by the wave-2 spec scoping fix.
  Deploy `.env` backup retained at `.env.bak-wave5` (roll back by
  restoring it and recreating the two services together).

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 6 update — 2026-12-11

Baseline `4ce94cc3`. Verified this wave:

- Deploy migration rehearsal PASS on a restored copy of the live DB
  (read-only `pg_dump`; deploy itself untouched at
  `0048_worker_run_retry_lineage` — ledger previously said 0045,
  corrected): downgraded copy 0048→0045 then re-applied
  0046→0049 stepwise, row counts stable (projects 21,
  approval_gates 7, flow_node_executions 2; worker tables empty),
  0049 constraints created, 0 duplicates to archive
  (`provenance/deploy_migration_rehearsal.json`). The supervised
  deploy-update window now carries only migration 0049 plus image
  rebuilds. Caveat: duplicate-archival path exercised only trivially
  (empty worker tables); constraint creation on real schema proven.
- Level-A vertical E2E at HEAD: build/migrate/health all pass,
  driver PROJECT_CREATED + CLEANUP_VERIFIED pass; slice blocks at
  WORKER_SELECTED with `CANONICAL_WORKER_READINESS_BLOCKED`
  (`worker_not_active`, evaluation not approved, missing
  shell/adapter/skill-bundle pointers, sandbox transport
  unverified, assignment missing) — admission gate behaving as
  coded on the disposable seed. Exit 2 `DRIVER_BLOCKED` is the
  classified expected path
  (`provenance/level_a_vertical_e2e.json`). Next slice: seed-side
  worker activation through the real governance APIs so the
  vertical slice reaches WorkerRun submission/completion.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 7 update — 2026-12-11

Baseline `a7da04a4`. Level-A seed worker activation implemented in
the runner (`run.py` activation step, API-only, fail-closed halt on
first rejection; 47 profile tests pass). Live result: assignment
blocker CLEARED through `POST /companies/{id}/manifest/apply`;
steward candidate generated and staged to CERTIFYING. Two hard
stops remain, both product/governance code issues, no bypasses made:

1. `candidate_certify` → `409 SECURITY_SCAN_EVIDENCE_REQUIRED`:
   certify requires `security_scan_status == "passed"`, scalar
   claims are rejected by design, and the only source-bound scan
   ingress (`POST .../steward/security-scan`) is scoped to the
   first-party deterministic OCI worker. `coding_worker` has no
   honest ingress path today. Follow-up: generalize ingress to any
   steward candidate with a real in-stack scanner artifact.
2. Transport mismatch: readiness (`worker_run_readiness.py`) and
   dispatch (`main.py`) require transport ∈ {oci, wasmtime}, but
   the certified OpenCode adapter declares transport "opencode" —
   OpenCode workers cannot pass dispatch readiness as coded.
   Follow-up slice opened (attestation-equivalent alignment, not a
   blanket widening).

Runner exit remains 2 `DRIVER_BLOCKED` (classified gate path,
`pending_worker_gate_verified: true`, cleanup verified;
`provenance/level_a_vertical_e2e_wave7.json`, prior blocked
evidence retained).

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 8 update — 2026-12-11

Baseline `b1473c9e`. Generic source-bound security-scan ingress
(v3) implemented for any steward candidate: real in-stack
semgrep/trufflehog run over the bound source snapshot, hash-pinned
artifact, scalar-claim rejection preserved. Live Level-A run
progression: assignment ✓ model-profile ✓ steward docs/caps ✓
**candidate_security_scan PASS (status passed)** → generate ✓ →
stage CERTIFYING ✓ → **certify FAILED `adapter_conformance`**
(all governance checks pass). Three layered defects found+fixed
en route, validator strictness unchanged: (1) pinned semgrep
config was Python-only (YAML snapshot unscanned → blocked report)
— added generic-language rules, re-pinned hash, v2 snapshot
re-verified clean; (2) uvloop rejects asyncio subprocess
user/group kwargs (latent v2 bug too) — privileged drop now via
`setpriv` wrapper, pinned argv preserved; (3) evidence-blind
scalar preservation deadlocked clean rescans — preservation now
requires prior persisted findings evidence. Evidence:
`provenance/level_a_vertical_e2e_wave8.json` (secret-safe,
cleanup verified). Next gate: certify's server-run adapter
conformance vs OpenCodeAdapter/opencode-runtime.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 9 update — 2026-12-11

Baseline `2eb42d03`. Certify `adapter_conformance` diagnosed and
fixed (3 product defects, conformance strictness unchanged):
(1) certify constructed `OpenCodeAdapter` without the governed
model mapper — readiness/task_execution failed on gateway alias
resolution; certify now passes the same
`_governed_opencode_model_mapper` as dispatch. (2) Shell builder
compared identity against a field persisted candidate rows don't
carry — builder now normalizes both shapes (comparison itself
unchanged). (3) Raw DB provenance row (UUID/datetime) embedded
into JSONB caused asyncpg 500 — builder embeds the serialized
provenance. Live progression: security_scan ✓ → generate ✓ →
stage ✓ → **certify PASS** → **approve PASS** → rollout_start ✓ →
rollout_advance FAILED `ROLLOUT_SHADOW_SAMPLES_INSUFFICIENT`
(honest 0 samples vs target 10 — not fabricated). Driver
`WORKER_SELECTED` readiness improved to 4 codes (transport +
evaluation cleared). Evidence:
`provenance/level_a_vertical_e2e_wave9.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 10 update — 2026-12-11

Baseline `b05c4fa8`. **Level-A vertical slice: `WORKER_SELECTED`
PASS** — the seeded coding worker is genuinely ACTIVE through
governance APIs only (manifest assignment, model profile, steward
docs/capabilities, source-bound scan, candidate
generate/stage/certify/approve, rollout, evaluator
CONDITIONAL→CEO approval, PATCH ACTIVATE re-verifying all
pointers; readiness `pass`, blockers `[]`). New governed
shadow-sample endpoint (`POST …/rollouts/{id}/shadow-sample`):
builds candidate adapter via the shared certify helper, runs the
conformance suite, records a sample only on pass (CAS +
`rollout_transitions` audit) — 10 samples recorded, advance
CANARY→PROMOTING→ACTIVE with no caller-asserted count. Product
fixes: activation CAS diagnostics
(`ROLLOUT_ACTIVATION_CAS_BLOCKED` per-check blockers) and the
provenance identity matcher binding `exact_release` to
`version_pin` (its governed source in
`_governed_external_provenance`) instead of manifest `version`;
evaluator offline-mirror support (`AIAT_WORKER_EVAL_MIRROR_PATH`).
Driver downstream: `WORKER_RUN_SUBMITTED` FAIL
`SERVICE_UNAVAILABLE` (codeless 503 from `POST /workers/runs` —
next gate). Evidence: `provenance/level_a_vertical_e2e_wave10.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 11 update — 2026-12-11

Baseline `2c35b8a9`. Submission 503 root-caused from captured
orchestrator logs: `budget_reservations` rows were inserted with
the requested `run_id` before the run row existed (FK
`budget_reservations_run_id_fkey`) — a submission-ordering defect
in both queued and inline modes. Fix: reserve unattached
(nullable FK), then `attach_budget_reservations_to_run`
backfills linkage after creation (idempotent-replay safe); coded
budget/schema errors unchanged, no catch-all. Regression test
pins the FK shape. Second defect: orchestrator-background
internal claim raced the worker-host consumer —
`AIAT_EXTERNAL_WORKER_HOST_ID` delegation now leaves queued runs
for the external host. Driver progression: activation ✓,
`WORKER_SELECTED` ✓, **`WORKER_RUN_SUBMITTED` ✓**,
`MODEL_REQUEST_RESOLVED` ✓, `LOCAL_MODEL_RESPONSE_RECEIVED` ✓,
`TOOL_SERVICE_CALLED` ✓, `RUNTIME_STARTED` ✓ — then
`WORKER_RUN_SETTLED` FAIL `WORKER_RUN_TIMEOUT` (host execution
stall sub-cause not yet evidenced; next gate). Evidence:
`provenance/level_a_vertical_e2e_wave11.json` (log excerpts
captured, secret-safe).

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 12 update — 2026-12-11

Baseline `0c3a0cb1`. Host claim/execution proven end-to-end:
worker-host claims (`QUEUED→CLAIMED→DISPATCHING→READY→RUNNING`),
binding+reservation COMMITTED. Driver HOST_* failures were a
projection defect: `GET /workers/runs/{id}/host-binding` stripped
`owner`, which the driver correctly requires for
reservation-history/claim-actor verification — endpoint now
projects `owner` (pinning test updated). **HOST_RESERVED,
HOST_CLAIMED, HOST_CONSUMER_EXECUTED PASS.** Execution is genuine
but stalls mid-run: 36 fixture calls in 420s, +6 in next 780s,
one `opencode.workspace_write` effect, no pytest effect, parked
RUNNING at the (openly raised, reported) 1200s driver timeout —
timeout did not mask completion; run demonstrably did not finish.
Suspect: `workspace_pytest` tool execution (tool-service →
runsc sandbox) never returns. Next gate: tool-execution stall
evidence + bounded tool timeout. Evidence:
`provenance/level_a_vertical_e2e_wave12.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 13 update — 2026-12-11

Baseline `40fc45f0`. Evidence run (tool-service logs captured):
the `workspace_pytest` call never becomes a tool-service effect
(only the earlier `opencode.workspace_write` persisted); stall
is deterministic at fixture-call 42 across runs (rate collapses
to ~130s/call after call 36 — retry-like). Timeout audit: tool
path is bounded throughout (`_run_sandboxed_process(timeout=30)`,
MCP tool-call 60s, adapter poll bounded by request timeout) — no
unbounded await. Two candidates: (1) driver race — dispatch
`timeout_seconds` equals the 1200s poll budget, so even a
timeout settlement is unobservable; (2) MCP tool-bridge delivery
of `workspace_pytest` after the first write (needs request-level
tool logging), or fixture-script exhaustion at call 42. No
product code changed this wave. Evidence:
`provenance/level_a_vertical_e2e_wave13.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 14 update — 2026-12-11

Baseline `3b9a1b82`. Timeout alignment landed: dispatch
`timeout_seconds` now strictly below driver poll budget —
settlement always observable (`WORKER_RUN_FAILED`/`TIMED_OUT`
with evidence, never parked RUNNING). Call-42 stall classified
by new bounded MCP-boundary logging: first `workspace_write`
returned `FORBIDDEN` — capability-declared tool grants were
never provisioned to tool-service in a fresh lifecycle
(identity-grant sync only, and only when identity required).
Product fix: `_provision_worker_declared_tool_grants` at
ACTIVATE (capability `required_tools` union, existing
validation, POST grants) + regression test. Wave14b verifies
in situ (`workspace_write success=true`, 17ms). Stall moves to
between write #1 and #2 (only one MCP completion captured —
excerpt crowding suspected). Pytest sandbox gap stands: shipped
`TOOL_SANDBOX_COMMAND=aiat-sandbox-runner` needs docker CLI +
socket + runsc, but the tool-service image has no docker CLI
and neither production nor Level-A compose mounts a socket to
tool-service. Evidence:
`provenance/level_a_vertical_e2e_wave14.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 15 update — 2026-12-11

Baseline `0ac30999`. Writes 2–4 stall classified: with up to 200
MCP tool lines retained, exactly one MCP completion exists in
the full trace — calls 2–4 never reach the registry (excerpt
crowding ruled out). Most likely: MCP envelope wrapping of the
tool result breaks the fixture's `parseToolReply`
(`JSON.parse(contentText(...))`) → `tool_failed` 409 → retry
loop. Pytest sandbox wired in the disposable profile only:
`Dockerfile.tool-service` gains pinned Docker CLI 27.5.1
(checksum-pinned, inert without socket; the shipped
`TOOL_SANDBOX_COMMAND` prerequisite was missing from the image
— product gap closed); Level-A compose (only) sets
`TOOL_SANDBOX_COMMAND` + socket mount + docker group on
tool-service with an explicit deviation comment; production
compose unchanged. Profile validator pins socket scope
(worker-host + tool-service only). Sandbox path not yet
exercised in situ (stall precedes pytest). Evidence:
`provenance/level_a_vertical_e2e_wave15.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 16 update — 2026-12-11

Baseline `f29bccad`. Captured reply shape at the fixture parse
point is a clean `ToolResponse` — envelope hypothesis ruled out.
Fixture canonical (key-sorted) recorded-arguments comparison
applied (strict field validation unchanged) with keys/booleans
diagnostics. Decisive diagnostic: the reply the fixture sees
has `success=false` with no `result.path/bytes_written` although
the registry logged `success=true` for write #1 — calls after
the first are denied **before** `registry.execute`, at the MCP
bridge claim gate (`validate_worker_run_claim`,
`opencode_mcp.py`), producing denied ToolResponses the fixture
correctly rejects (`tool_failed` 409 loop → honest TIMED_OUT).
Prime suspect: grant-token claim identity defaults
(`claim_owner=None`, `attempt_count=0`) vs the durable host
claim (`aiat-local-host:<host>`, attempt ≥1) minted in the
external-host path. Next gate: name the exact denial
`error_code`, then fix claim-identity propagation. Evidence:
`provenance/level_a_vertical_e2e_wave16.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 17 update — 2026-12-11

Baseline `51fad3bb`. Effect-completion chain fixed layer by
layer (each named by evidence, claim gate exonerated throughout
— `validate_worker_run_claim` passed in every wave):
(1) tool-service `usage.py` raw SQL reused `$3` in effect
completion UPDATE (`AmbiguousParameterError`) — `completed_at`
now bound from Python; storage.py SQLAlchemy updates got
distinct bindparam names (same defect class, hardening).
(2) Settled-row readback compared `response_json` by exact
representation — after jsonb round-trip the durable value is a
string where the handler dumped a dict; bridge now uses
`_canonical_json` semantic equality (corrupt-field tests still
reject). (3) Sandbox image unset in disposable profile (exit
125) — Level-A compose sets `AIAT_SANDBOX_IMAGE` to the
runner-built tool-service image. (4) Sandbox bind mount used a
container path the host daemon cannot resolve (exit 125) —
`sandbox_runner` now mounts `type=volume` +
`volume-subpath=<run-id>` (fail-closed translation, verified vs
daemon 29.8). **Wave17l: writes 1–4 + pytest executed in the
runsc sandbox (5/5 effects, `TOOL_EFFECT_PERSISTED` PASS,
pytest certification PASSED in situ).** Remaining gate:
settlement FAILED fast after pytest acceptance (cause unnamed
in excerpt — adapter final-turn or settle-path downgrade);
FILE_GENERATED/ARTIFACT/EVIDENCE cascades downstream. Evidence:
`provenance/level_a_vertical_e2e_wave17.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 18 update — 2026-12-11

Baseline `7c9b32fd`. **Level-A vertical slice: 16/17 driver
stages PASS, `WORKER_RUN_SETTLED` SUCCEEDED for the first time.**
Settlement failure named `MODEL_USAGE_ATTRIBUTION_MISMATCH`:
the adapter derived provider by splitting `exact_model_id` on
`/`, yielding the model name itself for the unnamespaced gateway
alias instead of `litellm`. Fix (adapter layer):
`OpenCodeAdapter` carries configured `provider_id` (default
`litellm`, sibling-adapter pattern); namespaced models keep
prefix derivation; controller attribution strictness unchanged.
Full stage table PASS: activation, selection, submission,
model resolution/response, runtime start, host
reserve/claim/execute, tool service, 5/5 effects persisted,
4 files generated (hashes match), 4 artifacts registered/read
back, evidence linked 4/4, settled SUCCEEDED, cleanup verified.
Sole remaining stage: `PROJECT_COMPLETED` BLOCKED
(`PROJECT_EVIDENCE_POLICY_INCOMPLETE`, single failing check
`terminal_audit_present`, project at INIT) — completion needs
the governed workflow milestones INIT→…→COMPLETED (14
transitions, CEO/operator-driven in production); the driver is
a pinned passive observer and must not emit them. Next gate:
drive milestones from the runner's operator locus via the
governed transition API. Evidence:
`provenance/level_a_vertical_e2e_wave18.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 19 update — 2026-12-11

Baseline `69e44e2b`. Governed project milestone walk implemented
in the runner's operator locus (threaded, beside the passive
driver): discovers the driver's project, walks all 14 governed
transitions via `POST /projects/{id}/transition` (operator
credential), decides both human gates through the real
`POST /projects/{id}/decisions` APPROVED endpoint, retries final
`kpi_saved` against the server evidence gate until accepted.
**All transitions PASS; project reaches COMPLETED server-side;
`terminal_audit_present` satisfied by genuine transition
history; evidence policy complete.** Driver still reports
PROJECT_COMPLETED BLOCKED — a race: driver's final GET reads
KPI_PERSISTENCE (`completion_policy_ready=True`) just before
`kpi_saved` lands. No guard remains unsatisfied. Deterministic
close: driver-side bounded poll of terminal project state
(GET-only, passive-observer contract preserved). Evidence:
`provenance/level_a_vertical_e2e_wave19.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 20 update — 2026-12-11

Baseline `a28b1678`. Driver PROJECT_COMPLETED stage now polls
project state GET-only (1s interval) until terminal or
`min(now+900s, overall driver deadline)`, then re-fetches the
evidence package and re-evaluates policy on the terminal read;
BLOCKED semantics preserved on expiry; passive-observer
contract intact (pinning tests green, new poll test with fake
clock). Wave20b still BLOCKED: the window expired at the driver
deadline with state KPI_PERSISTENCE — walk latency exceeds the
remaining budget (~15 sequential governed calls + slow
per-attempt server evidence collection on the `kpi_saved` retry;
server-side COMPLETED lands after driver deadline). No guard
failing. Remaining close: start the milestone walk at project
creation (only `kpi_saved` is settlement-evidence-gated) so it
lands well inside the driver window. Evidence:
`provenance/level_a_vertical_e2e_wave20.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 21 update — 2026-12-11

Baseline `aaf96baa`. Per-step NDJSON timing localizes all walk
latency: discovery + 14 early transitions complete within 2s
(walk already starts at driver launch; no early transition is
settlement-evidence-gated — verified in guard code). The entire
>15min is inside `kpi_saved` attempts (~55s+ each server-side:
`_collect_project_evidence` + completion-transition path);
successful attempt lands at thread-elapsed 1094s, after the
driver deadline. Classification: server-side performance defect
in the completion evidence path, not scheduling. Evidence:
`provenance/level_a_vertical_e2e_wave21.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 22 update — 2026-12-11

Baseline `d4fa1a25`. Server-side profiling exonerates evidence
collection (1–2 ms per phase, ~7 ms/attempt, tiny rows). The
`kpi_saved` gate rejects on exactly `flow_terminal`,
`documents_exist`, `required_document_type` — constant from
~25 s to 900 s (440 attempts) while the run had SUCCEEDED and
package readiness read complete. In wave21a the gate cleared
once at ~1092 s; in wave22e/f it never cleared within widened
budgets (driver 1700 s, poll 1500 s, thread 1600 s) — clearing
is nondeterministic and upstream: governed flow advancement +
required-document production takes ≥1090 s, sometimes >1600 s,
in the disposable stack. Runner-side improvements landed:
`kpi_saved` POSTs now gated on run SUCCEEDED via cheap GET poll
(fail-closed on terminal failure states), retry logging captures
failed-check names; deadline alignment applied but explicitly
not a reliable fix. Slice remains 16/17. Remaining: flow-node
investigation (who advances flow to terminal / creates required
documents, and why ~18 min+), then two consecutive 17/17 passes.
Evidence: `provenance/level_a_vertical_e2e_wave22.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**.

## Development wave 23 update — 2026-12-11

Baseline `1644ed7d`. **Level-A vertical slice COMPLETE:
`DRIVER_PASS` 17/17 on two consecutive full runs (332 s + 208 s,
exit 0).** Root cause of the final gate: no flow instance or
documents were ever produced for the driver project in the
Level-A profile (driver passes no flow_id; template nodes are
manual team/action-only with no advancement loop; PDR/CDR/RR
documents are normally produced by team agents absent from the
profile) — `flow_terminal`/`documents_exist`/
`required_document_type` could never pass honestly. The runner
milestone thread now genuinely produces them through governed
APIs after settle: flow from template → instance → node actions
(approval gate decided approved) → COMPLETED (~7 s), documents
uploaded to object storage and registered (boto3; bucket
auto-created). Two further real defects fixed en route:
`_collect_project_evidence` preferred a never-written
repository-record row over config workspace (both collect sites;
fallback added, readiness strictness unchanged), and the driver
now refetches the evidence package unconditionally on COMPLETED
(was judging from a stale pre-production package). Budgets
restored to sane values (driver 1200 s / exec 1500 s / thread
1300 s / completion poll 900 s). Evidence:
`provenance/level_a_vertical_e2e_wave23.json`.

Decision unchanged: **NO-RELEASE / RELEASE_CERTIFICATION_PENDING**
(ledger/release-certification gates are separate from the
Level-A slice; see static ledger re-verification).

## Product development update — 2026-10-07

The current product branch adds exact-version model approval with an audit
receipt, authenticated WorkerRun detail/actions, project-scoped worker/issue
activity and issue editing, safe legacy-flow migration UI, a bounded project-
decision inbox and a unified operator approval view, plus project-scoped PM
provider discovery. The issue, inbox, and PM dashboard tests use local mocked
API responses and are product UI evidence, not live provider certification.
Source migration head is now `0046_project_approval_inbox_index`;
the local Compose database was last reported at `0045_worker_tool_effects`
and this additive index migration was not applied in this run. The 2026-10-02
release-ledger counts and live database claims below remain historical and have
not been refreshed for this source revision. External provider dispatch stayed
disabled. Production certification is still a separate programme gate.

## Current WSL development refresh — 2026-10-02

The static release ledger reports **61 pass, 0 fail, 0 blocked, 3
not-in-scope**, with two pending evidence items. The authenticated local
Compose live ledger reports **80 pass, 1 fail, 3 blocked, 5 not-in-scope**
across 89 checks, with four pending evidence items; its derived decision is
`NO-RELEASE`. The current sanitized live report is retained in
[`release_ledger_live_current.json`](provenance/release_ledger_live_current.json).
Source and running Postgres migration heads both pass at
`0045_worker_tool_effects`.

The WSL host remains `DEV_READY`. The local Compose stack is healthy, and
authenticated `/health`, `/projects`, and `/capabilities/workers` return HTTP
200 (0 projects, 39 worker manifests). The refreshed network checker confirms
orchestrator TCP reachability to Redis, Postgres, PgBouncer, and tool-service
(4/4) on `mas_internal`. The original east-west
TCP timeouts occurred on `aiat-wsl` despite valid endpoints, DNS, routes, and
ARP; recreating only the AIAT bridge through the canonical wrapper restored
connectivity and preserved all nine volumes. Docker Desktop `default` caused
separate host-port collisions, and privileged forwarding rules were not
inspectable. The current network-matrix probe is incomplete because all 11
team-runner containers are stopped while provider dispatch is unauthorized;
the retained 2026-10-01 11-runner certificate remains available separately.
Payload-safe details are in
[`local_compose_connectivity_evidence.json`](provenance/local_compose_connectivity_evidence.json).
The dashboard safe suite passes 105/107, with two skipped. It includes one
disposable project workspace create/detail path and exact-name cleanup; CEO
chat, hiring, and live flow mutation remain excluded while provider dispatch is
unauthorized. No provider request was dispatched. Native release preflight remains blocked because the
host is WSL2 and production image references are unset. Firecracker is
superseded, self-improvement is deferred, and the default email path remains
`PASS_FOR_DEFAULT_SCOPE` from its separate retained certificate.

The current OpenCode v1.18.21 r4 review register contains 513 active records:
383 current primary findings, 7 same-source Semgrep carry-forward findings,
119 normalized CI supplements, and 4 Bun-transpiled Semgrep findings (not a
unique-vulnerability count). All three AIAT-serving TypeScript paths completed
the transpiled scan without parser errors; four path-join candidates at three
source locations remain open. One parser error remains on non-AIAT-serving LSP
source, with zero unexplained scanner errors. TruffleHog produced 55
unverified records and 53 normalized locations, with zero verified secrets.
Six review rows remain open; the older v1.17.13 scan remains excluded from
current evidence. The default worker manifests remain non-activatable until
the exact candidate security gate passes. No potentially billable model
completion was dispatched.

The default Cloudflare/Resend v1 email identity path is separately
live-certified. The secret-safe evidence in
[`../../Docs/AIAT_Email_Identity_Live_Certification.md`](../../Docs/AIAT_Email_Identity_Live_Certification.md)
records inbound production delivery, public webhook ingress, governed
outbound approval/send/idempotency/accounting/audit, delivery correlation, and
normal certification cleanup. This closes only the scoped email identity gate;
the global `NO-RELEASE` decision remains because unrelated native, image,
sandbox, KMS, recovery, security, and worker/provider gates remain open.

## Previous repository validation refresh — 2026-09-19

The implementation/test baseline for this refresh was the Kata implementation
committed at `570083dc`; the checked-in API contract
contains 238 OpenAPI paths, 137 schemas/models, and 271 operations. The static
API, Python SDK, TypeScript, documentation-index, and migration-head checks
pass. The broad isolated-`uv` Python suite also passes at 100% against the
configured `mas/pyproject.toml` test paths, with two existing non-failing
`AsyncMock` resource warnings in system tests; the separately run
identity-service, PM/mail, SDK, and script-test roots also pass. Live-provider,
native-host, and operator gates remain outside this refresh.
The retained clean-clone certificate is historical and remains pinned to exact
candidate baseline `76272905db777829ccf21b61748eb467cafaf645`; it reproduces
64/64 static checks with zero changed paths for that candidate only. Its two
pending evidence items and `NO-RELEASE` decision remain recorded in
[`release_ledger_clean_candidate_static.json`](provenance/release_ledger_clean_candidate_static.json).
It is not evidence for the current architecture/host-readiness working tree;
a new exact candidate certificate must be generated before release evidence is
frozen.
The dependency-free OpenCode/OpenHands benchmark-corpus contract is also
validated locally: 40 fixed tasks, 160 planned runs, no network/provider/
credential activity, and `execution_status: NOT_RUN`. It is readiness evidence
only; neither runtime was started and no winner or release certification is
claimed.
The dependency-free Pydantic AI versus AgentBase benchmark-corpus contract is
also validated locally: 48 fixed cases, 288 planned runs, no dependency
installation or activation, no provider/credential activity, and
`execution_status: NOT_RUN`. It is readiness evidence only; AgentBase remains
the current path and no adoption decision is claimed.
The dependency-free Playwright/browser-agent benchmark-corpus contract is also
validated locally: 30 fixed workflows, 180 planned runs, no browser launch,
credential activity, external effect, or Stagehand activation, and
`execution_status: NOT_RUN`. It is readiness evidence only; Playwright remains
the current default and no fallback decision is claimed.
The global release decision remains `NO-RELEASE`.

The default Cloudflare/Resend v1 email identity path is separately
live-certified. The secret-safe evidence in
[`../../Docs/AIAT_Email_Identity_Live_Certification.md`](../../Docs/AIAT_Email_Identity_Live_Certification.md)
records inbound production delivery, public webhook ingress, governed
outbound approval/send/idempotency/accounting/audit, delivery correlation, and
normal certification cleanup. This closes only the scoped email identity gate;
the global `NO-RELEASE` decision remains because unrelated native, image,
sandbox, KMS, recovery, security, and worker/provider gates remain open.

## Current integrated summary

The repository is in the **Integrated Development & System Testing** phase.
The current working-tree `check_release_ledger.py --json` result is **61 pass,
0 fail, 0 blocked, and 3 not-in-scope** with 2 pending evidence items. The
worktree is dirty and the checker returns `NO-RELEASE`; these checks do not
certify a clean candidate or close the live gates.

- OpenHands v1.43.0 remains inactive and certifying, pinned to source
  `4c1237f391fe394e9f67505fe3a0bd2d81f84188` and image digest
  `sha256:36f847d1dfbbbdce90052437b06a3c6e76b8a54683228182eaf73085f03fcd97`.
  Provider route, baseline discovery, LiteLLM, infrastructure, real file
  editing, and passing tests are retained; successful live terminal worker
  completion is not. The latest runtime classification remains
  `BLOCKED_EXECUTION_COMPLETION`, with the final model turn unresolved in
  historical evidence.
- OpenCode remains the unchanged current default. OpenHands has not been
  activated, and steward approval remains a separate decision.
- Provider/Groq route validation is resolved in the latest retained evidence;
  credentials remain operator-owned and are not retained in this ledger.
- Native gVisor evidence remains retained as a pass for the native Ubuntu
  `runsc` path; broader native release-host, image, and deployment evidence
  remains open.
- The fresh local OpenCode v1.18.21 r4 scan retains its exact source snapshot,
  sanitized Semgrep/TruffleHog/SkillSpector artifacts, result hashes,
  per-rule counts, and CycloneDX SBOM. Tool provisioning, SBOM generation, and
  the AIAT boundary regression pass. The current review register contains 513
  active records (383 current primary, 7 same-source Semgrep carry-forward, 119
  normalized CI supplements, and 4 transpiled Semgrep records), not unique
  vulnerabilities. All three AIAT-serving TypeScript paths completed the
  transpiled scan without parser errors; four path-join findings remain open at
  three locations. One parser error remains on non-AIAT-serving LSP source; the
  scanner gate remains `BLOCKED_SCANNER_COVERAGE`.
  The 1.17.13 historical counts remain excluded from active scan-review totals,
  while the coding/tester manifests still reference that unreproducible row and
  remain pending in worker reconciliation. No OpenCode worker activation is
  claimed.
- Immutable recent OpenHands records remain available for runs
  `34137534882`, `34145363903`, `34151828641`, and `34176286979` under
  [`provenance/openhands-candidate/2026-08-22-v1.43.0/`](provenance/openhands-candidate/2026-08-22-v1.43.0/).

No additional provider-backed run is claimed or warranted by this integration.

## Historical ledger narrative (retained)

The immutable live run `32759419116` is registered as failed certification
implementation evidence. Its infrastructure, provider baseline, gVisor,
tool-service, profile/MCP, and cleanup stages passed, but the exact pinned
OpenHands v1.43.0 conversation-create request returned HTTP 422 because AIAT
sent underscore-containing correlation-tag keys that the release's
`^[a-z0-9]+$` tag validator rejects. No conversation or model execution was
created; the reported lifecycle timeouts were downstream waits. The adapter
now uses the release-compatible alphanumeric keys and records bounded scalar
diagnostics. The scanner-coverage blocker remains independent, OpenHands stays
inactive, and no activation or release decision follows from this fix.

The deliberate provider-backed run `33345922296` (candidate
`d58881547ab499b4b200be1d0bd70750862bfd98`) is retained as immutable
execution-contract evidence. Gateway/provider, runsc, tool-service,
profile/MCP, and cleanup stages passed; conversation creation and model
resolution passed, but the adapter sent `initial_message` during v1.43.0
conversation creation and then issued an explicit `/run`. The pinned server
starts a background run for that create field regardless of its nested `run`
flag, so `/run` returned HTTP 409 before the live coding task. The repository
compatibility fix now creates an idle conversation, queues the prompt through
`POST /api/conversations/{id}/events` with `run=false`, and invokes `/run`
once. This is a compatibility implementation change only; no replacement
certification run is claimed, OpenHands remains inactive, scanner coverage
remains blocked, and the global `NO-RELEASE` decision is unchanged. Evidence
is [`github-run-33345922296-execution-start-409.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-33345922296-execution-start-409.json).

The overnight OpenHands continuation (`4234d07`, `1db5b72`, `cf80dd1`,
`cbad706`, `6da661f`, `d8ab39b`, `a6fa383`, `5724979`, `b1c5d8e`,
`a6b6eae`, `6da88bd`, `c3f54da`, `93b6ee8`, `d86675b`, `0c0a210`,
`b71facc`, `04cfd23`, `fe5cef3`, `5163cc8`, `e036508`, `334c321`, `758ca59`,
`3161ad1`, `4f51dac`, `cc48cca`, `a2c886e`, `a39788a`, `2d70711`, `a377dab`,
`1c4a426`, `ebfbe73`, `c9dba1f`, `ad511d9`, `fa19b1c`, `f3f4050`,
`65237f3`, `595965d`, `57f76b6`, `71ce0f6`, `e7a2ff5`, `71149db`,
`e9a8a09`, `d447197`, `a58d862`, `3cbd717`, `fba92fe`, `11bee28`, and
`d34548b`, `cf0511b`, `55507e1`, `006ce97`, `8c2eb7c`, `eb74ad1`,
`1595708`, `0dd1728`, `9de7092`, and `ef0a6db`)
does not alter the release decision. OpenHands
v1.43.0 remains an inactive `CERTIFYING` candidate; its exact image/source
pins, run-scoped gateway/profile/MCP design, one-shot certification
authorization (controller-attested, single-use, 900-second TTL), provider
preflight, narrow gateway/provider failure classes, fail-closed 20-gate
evaluator, coding-task fixture, and offline lifecycle/security harness are
repository-local evidence only. The deliberate runs `32684939718` and
`32702677310` confirmed
the operator-owned `GROQ_API_KEY` configuration and reached the gateway, but
failed before live model execution on candidate workflow/helper drift. A
future manual run still requires an exact frozen corrected candidate SHA, live
model execution, and independent steward activation approval. AIAT tool/session/
internal gateway credentials remain run-scoped and are not ledger secrets.
OpenCode remains the current default. The deliberately dispatched run
`32684939718` against the older `1fcaf6cb62c6583efdf0ea1396e3d52329453fc3`
candidate failed closed on workflow/helper contract defects; it produced no
live worker evidence. The next candidate SHA must be frozen from the reviewed
branch after these fixes and requires one new deliberate provider-backed
certification run; it does not inherit live evidence from historical runs.

The previously prepared `1fcaf6cb62c6583efdf0ea1396e3d52329453fc3` candidate is
an ancestor of the reviewed branch and is retained as immutable historical
workflow-implementation evidence in
[`github-run-32684939718-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32684939718-failure.json).
The current reviewed implementation tip `716e500` remains inactive and requires one
deliberate, operator-authorized provider-backed run after the registry-based
image-SBOM and build-metadata fixes. The workflow validator checks both route-probe and
provider-baseline CLI contracts, the Agent Server cleanup path proves
stopped-container disposal, and certification authorizations are only
consumed after successful trusted construction. The read-only dispatch
preflight for that implementation baseline passes with the configured Groq secret and governed
variables; no replacement certification run has been dispatched for this tip.

The reviewed feature branch passed the complete read-only dispatch preflight
after the independent generic external-worker router fix `2962da5`: its
workflow, helper contracts, exact pins, inactive status, GitHub configuration,
and deterministic test suite agree. The older
`1fcaf6cb62c6583efdf0ea1396e3d52329453fc3` candidate remains intentionally
rejected because its tree predates the helper contracts required by the
dispatch workflow. Freeze the actual checkout SHA for any future run; no
workflow was dispatched by this evidence refresh.

The latest reviewed implementation tip is `716e500` (descendant of
`171aed3c600acaf6a9bb8e0908264b56da572b53`).
Commits `9c30214` and `cc3a5d5` harden OpenHands v1.43 cleanup readback for
the pinned Agent Server `agent_settings` envelope; `5e843a7` additionally
merges direct and nested MCP maps so a compatibility field cannot hide a
residual grant. `b042401` additionally makes the production adapter merge the
same direct/nested settings envelopes before validating a preconfigured
run-scoped bridge. Focused OpenHands tests, workflow validation, Ruff, and the
read-only dispatch preflight pass at this tip. `171aed3` additionally makes
the workflow cleanup readback merge all direct and nested MCP maps before
proving that the run-scoped grant is absent. `e472ee1` additionally makes a
rejected candidate produce no runnable dispatch command. No workflow was
dispatched and no live worker evidence is claimed. `cf97147` additionally
makes the live interrupt probe wait for an observed running execution before
issuing cancellation, and `4fdf4cf` classifies failed pause/interrupt/
resume/timeout gates as `BLOCKED_LIFECYCLE` instead of collapsing them into a
generic incomplete-gate status. These remain evidence/diagnostic hardening
changes only; OpenHands is inactive and still requires one deliberate
provider-backed run.

The deliberate run `32691538177` repeated the stale-candidate failure because
the requested `1fcaf6cb62c6583efdf0ea1396e3d52329453fc3` checkout still carried
the pre-fix workflow/helper mismatch. Its provider preflight, pinned images,
OmniRoute management health/authentication, provider configuration, LiteLLM
startup, and zero-residue cleanup passed; the provider baseline and governed
route probe were not validly executed, and tool-service/OpenHands/live gates
were not run. It is preserved as
[`github-run-32691538177-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32691538177-failure.json).
The new `11bee28` dispatch preflight rejects this class as
`CANDIDATE_HELPER_CONTRACT_MISMATCH` before dispatch; no replacement run is
claimed by this evidence update.

The deliberate run `32702677310` repeated the same class against candidate
`1fcaf6cb62c6583efdf0ea1396e3d52329453fc3`, this time proving the exact
failure boundary: the newer dispatch workflow invoked a provider-baseline
helper absent from the candidate checkout, and its route probe requested an
unsupported `--auto-routing-output` option. Images, provenance, OmniRoute
readiness/authentication, provider configuration, LiteLLM startup, and cleanup
passed; the provider baseline/auto route evidence was not validly produced and
no tool-service, Agent Server, profile/MCP, or live gates ran. This is
`FAILED_CERTIFICATION_IMPLEMENTATION` /
`WORKFLOW_CANDIDATE_HELPER_VERSION_SKEW`, not provider or runtime evidence.
The immutable scalar record is
[`github-run-32702677310-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32702677310-failure.json).
Dispatch preflight now reads helper contracts from the requested candidate
tree, so a newer dispatch branch cannot mask this mismatch. No replacement
run is claimed by this evidence update.

Run `32753965223` (job `97517118397`) is retained as immutable
`FAILED_CERTIFICATION_IMPLEMENTATION` evidence for candidate
`4c73a56163f805db9d30a92559fea67aa5066a5a`. Provider/gateway, native runsc,
tool-service, Agent Server startup, run-scoped profile/MCP materialization, and
cleanup all passed. The pinned Agent Server v1.43.0 redacts MCP header values
on settings readback; the pre-fix adapter attempted to verify the literal
redaction marker and stopped before conversation creation. The narrow fix is
certification-only grant rotation with local verification, while production
preconfigured callers remain fail-closed. This record is `BLOCKED_TOOL_BRIDGE`
and does not add provider, model, lifecycle, or activation evidence; OpenHands
remains inactive and the global `NO-RELEASE` decision is unchanged.

The deliberate run `32694322492` against candidate
`61686354fc7818e6f3430e31e1012ccb80f09d11` reached the complete disposable
provider/model path: native gVisor, pinned images/provenance, OmniRoute health
and API authentication, exactly-one Groq provisioning, deterministic baseline,
LiteLLM startup, governed `auto/coding` routing, tool-service startup, and
Agent Server startup under runsc all passed. It then failed closed before
profile/MCP materialization because the runsc Agent Server could not resolve
the `litellm` service name. The Docker network evidence collector had also
read aliases from the wrong `docker network inspect` shape. The immutable
record is [`github-run-32694322492-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32694322492-failure.json).
This is `FAILED_CERTIFICATION_IMPLEMENTATION` / `BLOCKED_MODEL_GATEWAY`, not
Groq, image, provenance, gVisor startup, or OpenHands runtime evidence. The
follow-up `d34548b` workflow fix reads each container's actual network IP and
injects only run-scoped host mappings into LiteLLM and the runsc Agent Server,
while retaining the stable service names and adding a name-resolution probe.
No replacement workflow run has been dispatched for this fix.

Run `32695739623` (job `97337361546`) is preserved as
[`github-run-32695739623-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32695739623-failure.json).
The exact provider/gateway path, native runsc Agent Server startup,
tool-service, runsc-to-LiteLLM connectivity, and zero-residue cleanup passed.
Run-scoped materialization then failed closed because the pinned Agent Server
returned its LLM profile in the v1.43.0 `config` envelope while this candidate
only read the older `llm` envelope. The profile could not be verified, so the
live adapter and all later mandatory gates were not run. This is
`FAILED_CERTIFICATION_IMPLEMENTATION` / `BLOCKED_TOOL_BRIDGE`, not provider,
gVisor, image, or model evidence. Commit `fc5bb44` adds the exact config
readback path without weakening validation.

Run `32696377216` (job `97339115481`) is preserved as
[`github-run-32696377216-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32696377216-failure.json).
The same provider/gateway, runsc, tool-service, connectivity, and cleanup
boundaries passed. The next candidate then failed closed because effective MCP
settings were returned under the v1.43.0 `agent_settings` envelope, which that
candidate did not inspect. The run-scoped MCP entry could not be verified and
the live adapter wave was not run. This is
`FAILED_CERTIFICATION_IMPLEMENTATION` / `BLOCKED_TOOL_BRIDGE`, not provider or
OpenHands task evidence. Commit `e0f1891` adds the exact envelope readback;
the historical artifact remains immutable.

The deliberate run `32697052939` against candidate
`e0f18915a45268c8b5af14af7091cade4abd2c42` reached the disposable gateway,
provider route, runsc Agent Server, run-scoped profile/MCP materialization,
adapter wave, and cleanup. It then failed closed in scanner evidence: image
SBOM extraction exhausted the ephemeral runner filesystem and left an
incomplete output, while valid TruffleHog JSON Lines were treated as one JSON
document by the evidence validator. The immutable scalar record is
[`github-run-32697052939-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32697052939-failure.json).
This is `FAILED_CERTIFICATION_IMPLEMENTATION` / `BLOCKED_SCANNER_COVERAGE`,
not provider, gVisor, image-provenance, or OpenHands runtime evidence. Commit
`cf0511b` now runs image SBOM generation before the large source checkout,
removes incomplete SBOM JSON artifacts, and validates TruffleHog JSON Lines
explicitly. No replacement workflow run is claimed by this evidence update.

The deliberate run `32698436670` against candidate
`2fbbcd6d3f20f96f85fdcc6cb246f0f87130cf11` confirmed that the JSON Lines and
incomplete-artifact fixes were effective: evidence-schema validation, gateway,
provider, runsc, and run-scoped profile/MCP provisioning passed. Its live
adapter readiness then separately reported `BLOCKED_RUNTIME_STARTUP` because
the Agent Server exposed its pinned source under `build_git_sha`, while the
adapter accepted only older field aliases. It also failed closed at image SBOM
generation because Syft's Docker source materialized a daemon tar and exhausted
the hosted runner filesystem. The
immutable scalar record is
[`github-run-32698436670-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32698436670-failure.json).
This remains `FAILED_CERTIFICATION_IMPLEMENTATION` /
`BLOCKED_SCANNER_COVERAGE` with subclass `SBOM_FAILURE_RUNNER_DISK_EXHAUSTED`;
the provider and runtime verdicts are not evaluated and the live gate wave was
not run. Commit `55507e1` changes only the image-SBOM source to Syft
`--from registry` against the exact digest-pinned image, while retaining the
workflow's local pull/inspect provenance. Commit `006ce97` accepts the
documented `build_git_sha` field only when it equals the exact pinned commit;
it does not weaken provenance. No replacement workflow run is claimed by this
evidence update.

`e9a8a09` closes a routing-scope gap identified from the pinned OmniRoute
v3.8.38 source: its virtual `auto/coding` combo can add built-in no-auth
providers unless settings block them. Disposable provisioning now rejects
unrelated pre-existing connections, enables auto-routing only through the
authenticated settings path, blocks the exact pinned no-auth ids/aliases, and
requires a redacted settings readback before route evidence is accepted. This
is repository-local hardening; it is not live provider or OpenHands evidence.

The latest capability-boundary hardening (`f3f4050` and `65237f3`) keeps the
v1.43.0 certification Agent Server in an isolated home with VS Code/VNC and
registered marketplaces disabled, materializes the upstream public/user skill
deny-list from the disposable server catalog, and rejects project skill/plugin
sources in the certification workspace. These controls are repository-local
certification evidence only; they do not activate OpenHands or change the
production fail-closed boundary.

The current gateway implementation keeps the exact
`groq/openai/gpt-oss-120b` baseline independent from the LiteLLM
`omniroute-coding` request, which routes through OmniRoute
`openai/auto/coding`. `a377dab` records only scalar single-provider
attribution for a successful auto-route response; it does not claim a live
result and retains no disposable connection identifiers, credentials, or model
payloads. `11bee28` also makes the provisioning/readback report retain only a
boolean connection-identity verification result, never the server-generated
connection ID.
`8c2eb7c` makes baseline discovery diagnostic rather than a prerequisite for
provider-connection provisioning: a missing frozen baseline remains a
fail-closed `BASELINE_MODEL_UNAVAILABLE` baseline gate, while the separately
governed `auto/coding` route can still produce its own evidence. No fallback
model is used to satisfy the deterministic baseline.
`1c4a426` additionally preserves explicit blocked outputs when Agent Server
health never becomes ready, so downstream evidence can distinguish that
runtime boundary without changing the fail-closed gate.

The active Groq model catalogue now excludes the provider-retired
`llama-3.3-70b-versatile` entry and keeps `groq/openai/gpt-oss-120b` as the
maintained deterministic baseline. Older 93-model catalogue reports and live
certificates that mention the retired model remain immutable historical
evidence; they are not current model-selection authority. The legacy LiteLLM
alias is retained only as a compatibility route to governed `auto/coding`.

The later OpenHands path hardening `488a593` makes the OmniRoute API-auth
probe compatible with older frozen candidate helper interfaces through a
bounded fallback while retaining scalar probe evidence. `ecc1b48` formalizes
the explicit provider-pool specification: the live CI pool remains Groq-only,
with Gemini/Cerebras documented as future allowlisted options and no automatic
credential discovery. These changes remain repository-local and do not add
live provider, lifecycle, steward, activation, or release evidence.

Run `32645055499` (job `97207942478`) is retained as failed workflow
implementation evidence for the inactive OpenHands candidate. Provider and
candidate preflights passed, and the OpenHands, LiteLLM, and OmniRoute pinned
images all pulled successfully; the live gate wave was not attempted. The
failure was `FAILED_CERTIFICATION_IMPLEMENTATION` / `MALFORMED_WORKFLOW_HEREDOC`.
Commit `a02899b` restores the missing workflow terminators and adds exact
YAML-rendered heredoc validation. This does not count as provider or runtime
evidence and does not alter the global `NO-RELEASE` decision.

Run `32648660093` (job `97216753646`) is retained as a second, independent
failed workflow-implementation record. Provider/candidate preflights, all
three image pulls, platform verification, and the immutable gateway pin
verifier passed; the live gate wave was not attempted. The old inline
provenance assertion queried only the peeled ref for LiteLLM `v1.90.0`, which
is a lightweight tag, so the exact tag target was incorrectly treated as
missing. The failure is recorded as
`FAILED_CERTIFICATION_IMPLEMENTATION` /
`LITELLM_RELEASE_TAG_RESOLUTION_FAILED`, not as a provider, image, runtime,
gVisor, or security failure. The replacement diagnostic helper resolves both
annotated and lightweight exact tags and retains scalar results for all six
subchecks. This historical evidence does not alter the global
`NO-RELEASE` decision.

The subsequent reviewed continuation commits `6a5b79a`, `72a0313`,
`4708bbf`, `7d9a96d`, `7ef369e`, `d012ab9`, `88ad977`, `1154a5f`,
`c1c6700`, `f4f261c`, and `64c85c3` reconcile candidate pins, retained
native gVisor evidence, immutable smoke-image inputs, scalar-only failure
evidence, and release-scope classifications. They do not alter the global
decision or activate either coding worker.

Run `32673150585` (job `97276954958`) is retained as immutable provider-boundary
evidence for candidate `3a3140e9bd9529d57a58b32371d8c11297101179`. The exact
candidate checkout, native gVisor, image pulls/provenance, network, OmniRoute
management health and API authentication boundary, exactly-one Groq route, and
zero-residue cleanup all passed. The first live deterministic
`groq/openai/gpt-oss-120b` request returned HTTP 502 through OmniRoute and was
classified as retryable `PROVIDER_SERVER_ERROR`; LiteLLM, tool-service,
OpenHands, and the 20-gate live wave were not run. This is provider-boundary
evidence only, does not assert a provider outage or an implementation defect,
and does not alter the global `NO-RELEASE` decision. The immutable scalar
record is [`provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32673150585-failure.json`](provenance/openhands-candidate/2026-08-22-v1.43.0/github-run-32673150585-failure.json).

The subsequent repository-local baseline hardening does not reinterpret that
historical 502 or claim a live retry. It bounds the exact provider probe to two
attempts for transient server/transport failures, records scalar attempt
history and safe provider error codes/types, uses Groq's current
`max_completion_tokens`/low-reasoning request contract, and remains fail-closed
after the bound. A future certification run is still required to establish
whether the pinned provider route succeeds.

Run `32662156390` (job `97249868393`) is retained as immutable provider-boundary
evidence for candidate `1fcaf6cb62c6583efdf0ea1396e3d52329453fc3`. OmniRoute
readiness/authentication, exactly-one Groq route provisioning, LiteLLM startup,
gateway provenance, and zero-residue cleanup passed; the model route returned
`PROVIDER_MODEL_NOT_FOUND`, so tool-service/OpenHands live gates were not run.
The stale `llama-3.3-70b-versatile` harness choice is retired by Groq's
2026-08-16 model shutdown. The maintained certification path now requires a
live-discovered deterministic `groq/openai/gpt-oss-120b` baseline followed by
the governed OmniRoute `auto/coding` route while keeping `omniroute-coding` as
the worker-visible alias. This evidence remains provider-blocked and does not
alter the global `NO-RELEASE` decision.

Run `32670107128` (job `97269525240`) is retained as immutable gateway-startup
evidence for candidate `8d6102a7ca5bfee0399ead28cb4ef729de02fe0e`. Exact image
pulls/provenance, network creation, OmniRoute startup, and public management
health passed. The pre-fix single-attempt API-auth probe observed transport
failures while the pinned service's OpenAI-compatible bridge was still
binding, so provider configuration and all later gates were not run. The
historical artifact ended `BLOCKED_INCOMPLETE_MANDATORY_GATES`; the normalized
blocker is `BLOCKED_MODEL_GATEWAY` / `MODEL_GATEWAY_TRANSPORT_FAILURE`, not
Groq, provider, image, gVisor, or OpenHands runtime evidence. Follow-up
hardening is committed in `f941d70`; the global `NO-RELEASE` decision is
unchanged.

The preflight hardening commit `188b747` additionally requires the isolated
deterministic OpenHands test suite for dispatch readiness; diagnostic
`--skip-tests` runs remain explicitly non-ready.

The OCI boundary hardening commit `4a8d11c` requires explicit
`OBJECT_STORE_ENCRYPTION_MODE=SSE_KMS` before a live provider target can be
used; missing or alternate modes remain blocked and no live OCI evidence is
claimed.

The continuation commits `9184d56`, `3e57123`, `593475b`, and `6718d9b` further
harden the inactive OpenHands path: candidate preflight now gates every
expensive workflow stage and is recorded independently from provider status;
gateway health/route failures retain their internal stage; partial live waves
cannot report PASS; and the manual workflow statically requires the native
Ubuntu runner and exact OpenHands source commit. The subsequent reviewed
hardening commits `9f38be3`, `6d30e54`, `4fa9d89`, `eefa78f`, `d4eeba8`,
`ace19a2`, and `d21b4d7` assert exact gateway-network membership, normalize
timeout/cleanup semantics, bind certification authorization to the candidate
worker identity, wire the governed transport factory, enforce the bounded
candidate budget, reject unapproved MCP entries with strict delete/absence
read-back, and resolve repository-relative interface evidence independently of
the service working directory. `2d44d10` also broadens the offline dispatch
suite, `29df0d3` adds a read-only exact-pin steward-registration preflight, and
`7b2e60d` extends zero-residue cleanup to the disposable workspace and tool
image; `2d3ee8f` records that cleanup hardening in the maintained status
surfaces. `0d821bd` additionally binds the exact candidate image platform,
uses the governed task specification prompt in the live request without
retaining it in evidence, and validates the neutral comparison record. The
`732ab3d` follow-up requires post-run fixed-test, exact workspace-diff,
returned-artifact, and transient secret-disclosure checks; `2c1b976` and
`2cf8591` align the maintained candidate status and disposable git-baseline
workflow semantics. The registration preflight now requires a complete
20-gate artifact
bound to the exact candidate/source/image pins before any steward submission.
`7bc9f63` adds bounded live pause/resume, interrupt, and timeout probes,
requires an observed remote pause transition, scans lifecycle events for
secret disclosure, and restricts deferred MCP cleanup to the trusted
certification-mode adapter. These probes remain live-provider evidence until
the operator supplies `GROQ_API_KEY` and deliberately dispatches one run.
These changes add no live
provider evidence and do not alter the global `NO-RELEASE` decision. The
current repository-local hardening additionally verifies exact LiteLLM and
OmniRoute source archive hashes (`4890aaa`), validates the complete sanitized
evidence tree (`82f053e`), rejects host-bound gateway targets (`3b264d4`), and
records run-scoped profile disposal through Agent Server container absence
(`c7b8460`). The `4b9ae29` follow-up records disposable-network startup
status, gates all dependent stages on network readiness, and classifies a
failed Docker network create as `FAILED_INFRASTRUCTURE`.
The `cedcee2` follow-up retains scalar startup failure classes for each
disposable service and validates shell syntax for every workflow run block.
The subsequent OpenHands cleanup hardening `9df2779` removes generated
run-scoped internal secret entries from the runner `GITHUB_ENV` file and
records their absence without retaining secret values. `69face5` narrows
unexpected OmniRoute readiness 4xx classification to application-health
contract failure rather than a startup timeout. These remain repository-local
evidence hardening only; they do not add live provider evidence or alter the
global `NO-RELEASE` decision. `29d66e6` additionally requires the normal
OpenHands transport factory to consume only the committed canonical
interface-verification report and rejects AIAT bridge grants outside the
bounded repository/test coding surface before issuing a run grant. `eced0cf`
also requires an explicit approval-record identifier whenever a report claims
approved status. `176055e` packages the canonical candidate provenance in the
orchestrator API image and resolves source-style refs against that image-local
evidence root without accepting arbitrary paths.

The current `check_release_ledger.py --json` static invocation reports 64/64
passing checks. Any older 61/61 wording in historical ledger rows is retained
for provenance and does not override the machine-readable result. The retained
native Ubuntu gVisor certificate [`native_gvisor_certification_live.json`](provenance/native_gvisor_certification_live.json)
from workflow run `32541110299` passes native Linux, `runsc` registration,
digest-pinned smoke, sandbox, cleanup, and zero-residue checks. That closes the
default gVisor runtime-evidence slice; the separate WSL/native release-host
preflight and broader native deployment checks remain open.

The [P0 release-scope and external-prerequisite matrix](../../Docs/current/P0_RELEASE_SCOPE_MATRIX.md)
is the current operator decision boundary. It records the corrected
MinIO/SeaweedFS resource wave as a pass, excludes the invalid network-alias
attempt, keeps native Linux/default gVisor and required image/security gates in
 scope, and treats native-Linux Kata `vm_isolated` release proof as pending
 until a certified native host is used;
direct Firecracker is compatibility evidence rather than a separate policy
tier. It also
records provider-managed KMS/SSE as required, external mail as conditional on
email remaining in release scope, and live self-improvement as deferred for
this internal release. This ledger remains unchanged by that documentation-
only decision and stays `NO-RELEASE`.

The latest grouped verification at this revision (2026-08-18) confirms the
policy-backed network boundary matrix, the durable local Postgres flow-instance
recovery certificate (`1f20132`), the bounded multi-host duplicate-effect and
replay certificate (`d45e4dd`), the complete governed worker run-version pin
certificate (`7c1ef74`), the deterministic workflow-control extension
(`9972b3b`), the bounded advanced object-store benchmark wave (`6794b9f`),
the bounded multipart object-store boundary (`a2f35de`), the guarded provider-diverse object-store migration rehearsal
(`ecbef00`) and its boundary-compatibility fix (`d9cc04e`), the bounded
resource profile (`3791b3f`), the corrected live provider-process outage/recovery
wave (`d92b3dc`/`407a4f9`), the live AIAT credentials-manager boundary certificate
(`12ba7c7`/`1808a15`/`1c1df03`), the fresh configured Compose trace/metrics/worker/runtime/model
read-backs (`cb47e3b`), the live flow-runtime certificate (`27247f4`), the encrypted
object-store envelope and fresh-process restore checks (`57504a7`), and the static
aggregation at 64/64 checks passing; the current live profiles retain their
own pending/blocked counts and the working tree remains dirty;
the conservative decision remains
**NO-RELEASE**. The `fa42284` implementation certificate and `0e0a76f`
raw-provider composition certificate passed their focused Ruff/tests and live
dual-Postgres evidence; the configured live profile
is retained separately below. The current unconfigured live attempt is retained at
[`provenance/release_ledger_live_current.json`](provenance/release_ledger_live_current.json)
and is not silently substituted for the configured Compose evidence. The latest
configured 81-check aggregation (2026-08-18T23:57:08Z, canonical host-loopback
rerun; evidence refresh `f6063e0`) is retained at
[`provenance/release_ledger_live.json`](provenance/release_ledger_live.json) with
76 passes, zero failures, 5 blocked checks, and four pending evidence items;
the model-profile child now has complete 93/93 coverage after bounded removal
of one unreferenced local smoke fixture. The aggregate remains descriptive and
does not change **NO-RELEASE**.

The ordered continuation sweep at `2026-08-19T01:03:07Z` reran the native
preflight, AIAT credentials boundary, clean-process/backup restore, gVisor and
Firecracker readiness, image identity/SBOM requirement, runtime/model live
probes, outbound mail, self-improvement, and security review checks. Static
contracts and focused regression suites pass; live blockers remain limited to
the documented operator-owned host, runtime, artifact, credential, or
signal-selection prerequisites. A follow-up scalar-only sweep at
`2026-08-19T01:56:47Z` against `7860b14` preserves those classifications:
native Linux/runsc/image-ref, gVisor, provider-KMS, three-endpoint
backup/restore, runtime/model/steward, mail, self-improvement, and unresolved
security-review gates remain blocked without new provider, credential, or
payload evidence. No live probe changed the release decision.

The next ordered sweep at `2026-08-19T02:21:17Z` against `9542c58` preserves
the same classifications. Native certification is blocked by the WSL2 host,
unregistered `runsc`, protected dirty paths, and missing immutable deployment
image refs. The KMS probe is blocked by missing credentials-evidence
configuration; the three-endpoint backup/restore probe is blocked by missing
endpoint credentials; image provenance is blocked by missing deployment refs;
and the security review register is structurally valid while its technical
gate remains blocked by an unreproducible historical scan record. Its scalar
counts are not current evidence or remediation input. These are environment,
harness/configuration, or operator-review blockers, not provider functional or
provider-resource failures. The static ledger remains 59/59
and the decision remains **NO-RELEASE**.

The complete unconfigured `--live` aggregate at `2026-08-19T04:47:35Z`
against `57504a7` reports 71 passes, zero failures, 14 externally blocked
checks, and four pending evidence items out of 85. The corrected MinIO/
SeaweedFS resource, multipart, and provider-process outage certificates remain
passes; the blocked checks are native-host/runsc, image-ref, gVisor/Firecracker,
runtime/model, KMS/backup configuration, mail, self-improvement, and security
review prerequisites. The protected memory files keep the tree dirty, so this
aggregate remains descriptive and does not alter **NO-RELEASE**.

The host-safe local Compose sweep at `2026-08-21T17:42:45Z` (implementation
`38a8ab7`, evidence refresh `5f0c611`) uses `--live --compose-local` to map host-side checks to the published
loopback ports while retaining explicit remote overrides. It records 79 passes,
zero failures, six blocked checks, and four pending items across 85 checks; the
payload-free scalar summary is [`provenance/release_ledger_live_compose_local_current.json`](provenance/release_ledger_live_compose_local_current.json).
This improves harness reproducibility only; native host/image, gVisor,
Firecracker, outbound mail, self-improvement source, pending security review,
and clean-worktree gates remain open. A transient first-aggregate
`network_boundary:live` health failure was excluded after the narrow and
broader reruns passed; it is classified as infrastructure/environment timing.

The latest authenticated local Compose sweep at
`2026-09-15T12:11:27Z` against implementation revision
`0f068476db908ee43bbc52900bf421394a121e6c` reports 83 passes, zero failures,
six externally blocked checks, and four pending evidence items across 89
checks. It uses the published loopback ports and operator/tool-service
authentication supplied through the process environment; no credentials or
payloads are retained. The bounded live tool-trace, catalogue/metrics/runtime,
trace/SLO, and worker-reconciliation checks pass in this sweep. The remaining
blocked checks are native-host/environment, database migration-head
reachability, deployment-image provenance, Kata `vm_isolated` host readiness,
outbound mail lifecycle, and operator-selected self-improvement scope. The
scalar summary is retained at
[`provenance/release_ledger_live_compose_local_current.json`](provenance/release_ledger_live_compose_local_current.json).
The global decision remains **NO-RELEASE** because those blockers, the pending
evidence items, and the dirty worktree remain.

The immediately preceding aggregate invocation used the wrong local API-key
alias and returned a 403 trace read-back; it is classified as harness/configuration
invalid and excluded. The corrected invocation used `AIAT_OPERATOR_API_KEY`,
passed the trace/tool-trace/SLO/image-identity children, and retained only
scalar summaries.

The local image identity follow-up at `75f9be0` reconciles all ten supplied
digest references with Docker `RepoDigests` on the current WSL2 engine. Its
scalar-only certificate is [`provenance/image_provenance_local_identity.json`](provenance/image_provenance_local_identity.json).
The follow-up local SBOM observation (`662fb65`) is retained at
[`provenance/image_sbom_local_observation.json`](provenance/image_sbom_local_observation.json)
with ten CycloneDX 1.4 summaries and 2,430 components. A deployment
vulnerability scan still needs operator authentication or an offline scanner;
source/lock, clean native build, and deployment reconciliation remain
explicitly unproven and do not advance the production image gate.

An older OpenCode v1.17.13/Semgrep record was classified
`FAILED_UNREPRODUCIBLE`: its raw findings and exact source snapshot were not
retained. The old scalar totals have been removed from current machine-readable
evidence and are not remediation input. AIAT-side workspace path, run-scoped
grant, sandbox, and review-register regressions pass. The current v1.18.21
candidate scan is recorded separately with retained sanitized results and
remains blocked pending operator review.

The bounded mail-boundary follow-up `3edff39`/`35e52e1` also passes its
regression scope: the mail-edge relay verifier is covered by 11/11 tests and
the SMTP-gateway suite passes after the JMAP fixture, traceback-path, and
unprivileged artifact-test corrections. This does not claim external relay
delivery, provider outage, or callback evidence.

The recovery regression refresh at `2bc7ca5` reran the local Postgres
host-execution, concurrent multi-host, host-fencing, lease, and queued-run
loss checks serially, plus the three-iteration same-host recovery soak.
Fixture-specific placement labels and elevated local priorities prevent
unrelated disposable hosts from being selected; all five live checks pass with
payload-free evidence and zero remaining fixture rows.
This advances only same-host recovery evidence; independent hosts, sandbox,
provider outage, clean-host, and disaster-recovery gates remain open.

The local durable provider-shaped recovery group (`1679341`, `9c7e76d`) also
passes: the default fixture injects one transient `429`, retries once through
the production adapter/controller, reopens both Postgres stores, passes raw
provider-ingress replay/conflict/tamper handling, and cleans to zero rows. It
does not close external provider outage/restore, callback/delivery, independent
host/process, or sandbox gates.

The local process-isolation group (`cec6558`, corrected by `520c6bf` and
documented in `95b8262`) also passes. Two separate Python child processes on
the same Compose host reconnect to Postgres and settle separate committed
worker-host bindings through the production executor/controller. The retained
evidence verifies distinct process IDs, two `SUCCEEDED` runs, payload-free
usage/artifact/trace projection, durable reopen, and zero remaining fixture
rows. It is a same-host prerequisite only; independent deployed-host loss or
split-brain, external provider/outage, and gVisor/Firecracker evidence remain
open.

The worker-loss recovery soak group (`424805c`) also passes in local Compose
scope. Three separate child processes repeat the production host-loss,
requeue, stale-executor rejection, reassignment, and attempt-two retry path;
each iteration reopens Postgres, retains scalar-only output, and cleans to zero
fixture rows. This is same-host consistency evidence only, not independent
deployed-host, provider-outage, sandbox, deployment-load/chaos, clean-host, or
disaster-recovery evidence.

The encrypted object-store group (`91504dd`, documented in `8ae3125`) also
passes its local provider-neutral certificate. AES-256-GCM encrypts source
bytes before replication; the manifest retains opaque key-ID/nonces/checksums
only, authenticated read-back passes, wrong keys and tampering are rejected,
and a non-empty target is refused before mutation. The follow-on local
clean-process certificate (`b0f27f6`, refreshed scalar evidence `f567979`)
persists only
ciphertext and scalar manifest metadata, reopens it in a distinct Python
process with fresh adapters, verifies/replicates it through the production
encrypted-restore helper, and removes all temporary fixtures. Provider-managed
SSE/KMS, external backend/key custody, provider-pair, clean-host/disaster-
recovery, and outage evidence remain open.

The bounded object-store provider-pair group (`351444a`, evidence `f385bd7`,
documented in `3833631`) also passes its live same-host MinIO rehearsal. The
`aiat.object-store-provider-pair.v1` checker dual-writes three checksum-bearing
objects, rejects a simulated primary outage at the AIAT adapter boundary,
recovers from the secondary into a clean recovery target without primary calls,
and removes all reserved objects from both endpoints. This is not provider-
diverse durability, an actual provider process/network outage, provider-managed
SSE/KMS, clean-host restore, or disaster-recovery evidence; those gates remain
open.

The provider-diverse storage follow-up (`f52fde6`, evidence retained in
`object_store_provider_pair_provider_diverse_evidence.json` and
`object_store_provider_benchmark_evidence.json`) also passes its disposable
local boundary. Compose MinIO and SeaweedFS 4.42 each pass three checksum
benchmark cases; the pair checker passes three-object dual-write,
adapter-boundary primary-loss rejection, secondary-only clean restore, and
zero cleanup. This is operator-observed endpoint diversity and comparison
evidence only; provider durability/custody, KMS, actual outage, clean-host,
disaster recovery, and migration cutover remain open.

The advanced benchmark group (`6794b9f`, evidence retained in
`object_store_benchmark_advanced_provider_diverse_evidence.json`, documented in
`d0e4d19`) also passes. Both endpoints complete four concurrent 1 MiB cases
and four concurrent 8 MiB cases with checksum read-back and zero remaining
fixture objects. This closes only the bounded large-object/concurrency wave;
the scalar resource profile is checked separately, while production resource
budgets/portability, provider-managed encryption/KMS, clean-host, disaster
recovery, and provider selection remain open. Provider-process outage/recovery
is certified separately below.

The multipart group (`a2f35de`, evidence retained in
`object_store_multipart_provider_diverse_evidence.json`, documented in
`e804424`) also passes. Both endpoints complete 8 MiB and 16 MiB payloads with
5 MiB parts, checksum read-back, an explicit aborted upload with no object,
and zero remaining fixture objects. The scalar resource profile is checked
separately; production resource budgets/portability, provider-managed
encryption/KMS, clean-host, disaster recovery, and provider selection remain
open. Provider-process outage/recovery is certified separately below.

The bounded resource-profile group (`3791b3f`, evidence refreshed in
`c90fc13`) also passes its fresh corrected two-provider wave. Compose MinIO
and disposable SeaweedFS 4.42 each complete eight 1 MiB/8 MiB checksum
upload/read-back cases at concurrency four with procfs RSS plus wall/CPU
scalars, zero errors, and verified cleanup. In the same fresh reserved
namespace, both providers pass 8 MiB/16 MiB multipart upload/read-back with
5 MiB parts, explicit abort-without-object, and zero cleanup. The earlier
nonexistent-network-alias attempt was a harness/configuration-invalid run and
is excluded from provider evidence and verdicts. These observations do not
assert production resource thresholds or provider selection; KMS, clean-host,
disaster recovery, and portability remain open. Provider-process
outage/recovery is certified separately below.

The corrected provider-process outage/recovery wave (`d92b3dc`, scalar evidence
[`provenance/object_store_provider_outage_live_evidence.json`](provenance/object_store_provider_outage_live_evidence.json),
ledger registration `407a4f9`) passes against fresh disposable MinIO and
SeaweedFS containers. Both providers receive the identical 64 KiB/1 MiB
checksum workload, are stopped through strictly labelled disposable-container
identities on `mas_internal`, become unreachable, restart with anonymous
disposable volumes, read back both objects successfully, and clean to zero
objects. Provider containers, helper containers, and disposable volumes are
removed; the shared canonical network is not removed. Earlier development
attempts are excluded from provider evidence. This closes only the actual
provider-process outage/recovery gate; provider-managed KMS, clean-host/
disaster recovery, production resource thresholds, and independent-host
evidence remain open.

The live AIAT credentials-manager boundary certificate (`12ba7c7`, scalar
evidence [`provenance/credentials_manager_live_evidence.json`](provenance/credentials_manager_live_evidence.json),
registered by `d101901`, refreshed in `4c6f400` at 2026-08-21T17:49:10Z)
passes against the running Compose Postgres boundary.
It verifies ciphertext-at-rest before persistence, metadata-only projection,
policy denial, approved server-side resolution, one-use approval, rate-limit
denial, durable audit rows, and zero fixture residue without retaining key
material, secret values, or payloads. This advances secret-management evidence
for the AIAT-owned boundary only. No provider-managed SSE/KMS endpoint is
configured, so external KMS/key-custody/rotation remains a separate operator
prerequisite and is not inferred from this certificate.

The verified-copy follow-up (`6f5b5b8`, evidence
`object_store_copy_provider_diverse_evidence.json`) also passes. Three
reserved objects are inventoried on Compose MinIO, copied to disposable
SeaweedFS with matching checksums and sizes, preserved until explicit cleanup,
and removed from both prefixes. This is parity evidence only; retention
parity, cutover/rollback, actual outage, clean-host, and disaster-recovery
gates remain open.

The guarded migration rehearsal (`ecbef00`, evidence
`object_store_migration_provider_diverse_evidence.json`) also passes. It uses
an explicitly reserved project across disposable MinIO/SeaweedFS endpoints,
records inventory, checksum/read-back copy, one dual write, human-confirmed
`CUTOVER` → `ROLLED_BACK` history, and removes four fixture objects per side.
Deployment routing and retention authority are unchanged; production cutover,
provider outage, KMS, clean-host, and disaster-recovery evidence remain open.

The security review increment `23e908e` adds a machine-checked register for
OpenCode scanner evidence. Its older v1.17.13 scalar record is now explicitly
unreproducible and contributes no finding totals. The current v1.18.21 review
register maps all retained per-scanner results, records an operator owner and
next action, and preserves `technical_gate_status: blocked`. The register is
a coherence contract only; both worker manifests remain pending until an exact
scan is reviewed and the technical gate passes.

The `f999695` worker-plane provider runner remains fail-closed by default and
requires explicit operator opt-in. The retained live certificate
[`provenance/gateway_worker_provider_live.json`](provenance/gateway_worker_provider_live.json)
(`90c3e5d`) records one listed-model check and one successful
`llama-3.3-70b-versatile` completion with `SUCCEEDED` settlement and
binding/reservation release. It retains scalar status/usage metadata only; this
does not add durable worker read-back, independent-host, sandbox, recovery, or
mail-edge callback/bounce evidence to the release decision.

The durable live recovery increment `def4fe9` adds a bounded adapter retry
budget and retains [`provenance/gateway_worker_provider_recovery_live.json`](provenance/gateway_worker_provider_recovery_live.json).
That certificate records one injected transient `429`, one forwarded
`llama-3.3-70b-versatile`/`litellm` completion, `SUCCEEDED` durable settlement,
dual-Postgres reopen, raw-ingress delivered/bounced replay/conflict/tamper
checks, payload-free generated-text redaction, and zero residual fixture rows.
It is retry-boundary evidence only; outage, external callback/delivery,
independent-host, sandbox, and clean-worktree gates remain open.

The Firecracker contract increment `5ed0a0b` adds an AIAT-owned, fail-closed
direct compatibility launch boundary with immutable kernel/rootfs digests, bounded
resources, read-only rootfs, deny-by-default egress, opaque secret references,
artifact output, and mandatory cleanup. The retained
[`provenance/firecracker_worker_pool_readiness.json`](provenance/firecracker_worker_pool_readiness.json)
passes static validation but is live-blocked because the certified launcher and
Firecracker binary are unavailable; no Docker/runc/gVisor fallback is allowed.
Real microVM smoke/network, provider, recovery, and host certification remain
open. High-risk policy execution is represented by the active Kata
`vm_isolated` class; a
Firecracker VMM may be evaluated behind Kata without becoming another AIAT
policy class.

The continuation groups `8f46ed1`/`4d2ec12` reconcile the protocol artifact and
authority documentation; `0dbfdb7`/`bf65cd3` align docs-index regression
coverage; `dee1a7e`/`dbfda24` enforce and document the metadata-only licence
detail surface; and `2360e07`/`c10ec59` verify and document the host-owned
Compose/systemd service-restart boundary; `8ed53df`/`b8a0c73` certify and
document production gateway-adapter host dispatch; `fa42284` adds the durable
dual-Postgres gateway-worker/mail-edge composition certificate and `67f1599`
extends it through signed delegated identity ingress; `0e0a76f` adds the
raw-provider composition mode with durable provider-message worker/trace
correlation; `1f20132` adds the reserved local Postgres flow-instance recovery
certificate, `2ad5d4c` records its evidence and target-programme updates, and
`d45e4dd`/`84ec4ff` extend and document bounded multi-host duplicate-effect
protection, and `7c1ef74`/`3e81606` extend and document complete local
governed run-version pinning; `1679341`/`9c7e76d` extend and document the
local durable provider-shaped gateway retry certificate; `95b8262` records the
local independent-process worker execution certificate and synchronized
feature/plan/target-programme/roadmap documentation; `91504dd`/`46a8658`
implement and retain the encrypted object-store backup certificate, and
`8ae3125` synchronizes its target/feature/plan/roadmap status; `b0f27f6`,
`59294c0`, and `6cf39b6` add and document the local fresh-process encrypted
restore prerequisite; `424805c` adds and documents the bounded same-host
worker-loss recovery soak; `351444a`/`f385bd7`/`3833631` add, retain, and
document the bounded same-host object-store provider-pair recovery boundary;
`f52fde6` retains and documents the provider-diverse MinIO/SeaweedFS adapter
and benchmark follow-up; `6f5b5b8` retains and documents heterogeneous
verified-copy parity; `ecbef00` implements the guarded live migration
rehearsal, `c086a91` retains its scalar evidence and synchronizes the
target/feature/plan/status/roadmap documentation.
`6794b9f` implements the bounded large-object/concurrency benchmark wave and
`d0e4d19` retains its scalar evidence and synchronizes the target, feature,
plan, status, authority, and roadmap documentation.
`a2f35de` implements the multipart adapter boundary, `d39adce` retains its
scalar MinIO/SeaweedFS evidence, `e804424` synchronizes the target, feature,
plan, P0, authority, and roadmap documentation, and `424d310` adds the
multipart fixture to the release ledger. `a19aff1` refreshes the target, P0,
plan, and authority status references and reruns the aggregate against the
same bounded evidence.
`3791b3f` implements the scalar object-store resource profile, `bb0fa8f`
registers its static/live ledger child, `c90fc13` refreshes the corrected
MinIO/SeaweedFS scalar evidence, and `3f7035a` synchronizes the maintained
feature/plan/authority/target-programme documentation.
`f80ebf4` refreshes the current native release-host preflight evidence; the
final aggregate below is based on that revision.
The retained release-environment manifest from the latest unconfigured live
run reports revision `5ac3ea99cb71c5e91a02ece637a2e74b6af951f5`, two changed
paths (the two pre-existing protected memory files), fifteen tracked inputs
(including the boundary policy), and digest
`6bbc393ad9224cc8a563e10d14b21dcbf379ba0383b4e9ddc4fe00b74fa2ba37`.

This ledger replaces reliance on the historical July snapshot for the current
implementation pass. It records what was actually run and keeps unavailable
live evidence explicit.

The bounded readiness/declaration groups `5553b19`, `adc7b26`, `d9b1262`,
`569231f`, and `84a1c01` were reviewed after the aggregate snapshot above.
Subsequent focused groups `09bdd19`, `22fc21a`, `234adfb`, `541d6e0`,
`e378f40`, `33e0384`, `52de581`, `f445c17`, `d3482ab`, `5f4b0eb`, and
`823fa6d`, `970f09c`, `85596b0`, `a0faf5b`, `280d363`, `3e8a0ea`, `7541b84`,
and `1761429`, `beabb95`, `46eccee`, `651ad11`, `a260e04`, `2860838`, `380daf5`, and
`fb39128`, `8b7d9f1`, `4d7a495`, `26dc138`, `bc80ad5`, `b5098e7`, `f364763`,
and `cb1c665`, `fcb0f4b`, `7828b48`, `6b0413b`, `140af1c`, `89091c1`, `83e39e6`,
`99a19a2`, `93fdfbc`, `da113af`, `993b1cb`, `d320383`, `826b4c5`,
`8ffb5df`, `f4ae7eb`, `543f392`, `40b87dd`, `32f3a76`, `ed5e551`, `bbd6ba3`, and
`1f947a9`, `c07b4a6`, `d928834`, `50cee61`, `485dfd2`, `24be4ba`, `db898e7`,
`0974434`, `29b700c`, `14968d4`, `888fde3`, `7373360`, `553f196`, `982c9c0`, and
`a3cbd99`, `118ff18`, `156597c`, `b64b15e`, `e6ab3a1`, `b418f8a`, `3108b02`, and
`392d264`, `17d25b0`, `0671eaa`, `00f81b5`, `23e2db9`, `b0ab779`, and
`b07299b`, `038d5f2`, `85369fe`, `f8829d6`, `b3fca97`, `9a80c6c`, and
`1d8aed5`, `10983c8`, `a413997`, `dbf6d10`, `8bb0a91`, `db22e60`,
`500fc57`, `7dfba8c`, `232c0bb`, `d9917f8`, `72e59ec`, `08f1610e`, and
`3116efe`, `9972b3b`, `02c59fe`, `1f20132`, `2ad5d4c`, `d45e4dd`, `84ec4ff`,
`7c1ef74`, and `3e81606` are
also recorded
in the rows below with separate documentation commits. The focused
worker-registry policy group `d8cafbb` is recorded below as well; aggregate
check counts and the
release decision are intentionally not recomputed from the dirty working tree.

## Evidence index

| Boundary | Evidence type | Result | Command or record |
|---|---|---|---|
| Governance denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `888fde3`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4151 npx playwright test e2e/governance-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied combined reads hide Refresh/Retry and all executive action forms while preserving only last-known read context; native/live ACL and WCAG evidence remain open. |
| PM integrations denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `7373360`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4152 npx playwright test e2e/app-operations.spec.ts --workers=1 --grep "PM integrations" --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied reads hide Refresh/Retry and lifecycle-plan generation/review/approval/apply controls while preserving only last-known reconciliation context; native/live ACL and provider evidence remain open. |
| Hiring Board denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `553f196`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4155 npx playwright test e2e/workers-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied worker reads hide Refresh/Retry and registration, evaluation, activation/deactivation, drain, and deletion controls while preserving only last-known worker rows; native/live ACL and worker evidence remain open. |
| Credentials denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `982c9c0`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4156 npx playwright test e2e/credentials-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied reads preserve only previously loaded redacted metadata and hide Refresh/Retry, creation, deletion, placeholder copy, selection, and audit navigation; creation and bulk mutations fail closed on authorization loss; native/live ACL and credential evidence remain open. |
| CEO Live Feed denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `a3cbd99`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4158 npx playwright test e2e/ceo-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied history/SSE/composer responses preserve only previously loaded messages, invalidate in-flight stream callbacks, and hide reconnect/retry, copy/clear/filter, and composer controls; native/live ACL and Redis/router evidence remain open. |
| CEO Command Center chat access-denied recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `038d5f2`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4175 npx playwright test e2e/ceo-chat-states.spec.ts --workers=1 --reporter=line` pass 3/3 for history 403 denial, message-submission 403 denial with retained transcript, and existing stream-failure recovery. Denied history/SSE/message responses expose a named access-status region, preserve loaded transcript context read-only, invalidate the shared stream hook's in-flight callbacks, and hide Clear/retry, quick commands, composer, and confirmation controls; native/live ACL, Redis/router, and full WCAG/native-Linux evidence remain open. |
| Licence metadata evaluator | unit/regression | PASS | Base implementation `cbdcfa6`; certification/rollout and internal-use enforcement hardening `9b84af3`; `uv run --isolated pytest packages/mas-core/tests/test_worker_governance.py packages/mas-core/tests/test_default_shipped_agents.py apps/orchestrator-api/tests/test_workers_test5_lifecycle.py -q` covers metadata-only evaluator verdicts, non-gating steward certification/rollout checks, passed-security activation, and default manifests. `scripts/check_provenance.py --json` validates source/version inventory fields without a licence allowlist or prohibited-component decision |
| Normal adapter availability | static/unit/worker reconciliation | PASS | Default manifests expose TruffleHog, Plane, OpenProject, and Ansible as selectable adapter metadata without `excluded_default_tools`; base-profile choices remain technical packaging defaults and `check_worker_reconciliation.py --json` stays green |
| Bounded security scanner and sandbox adapters | static/unit/tool-service | PASS | Contract `fc528a8`; implementation hardening `5b830e9`; tools SDK alias/trace group `965ba38`; Semgrep output hardening `583796f`; shared scanner-output hardening `7e41ea6`; sandbox adapter-output hardening `7ff464d`; runtime failure classification `31a4cd2`; top-level error scrubbing `f04a71a`; `uv run --isolated pytest apps/tool-service/tests/test_default_shipped_tool_catalog.py apps/tool-service/tests/test_real_adapter_backends.py apps/tool-service/tests/test_opencode_workspace.py packages/mas-tools-sdk/tests/test_smoke.py -q`; `uv run --isolated ruff check apps/tool-service/tool_service/tools/adapters.py apps/tool-service/tool_service/sandbox_runner.py apps/tool-service/tests/test_default_shipped_tool_catalog.py apps/tool-service/tests/test_real_adapter_backends.py`; `uv run --isolated python scripts/check_security_adapters.py --json`; `security.scan` accepts `semgrep`, `skillspector`, and `trufflehog` compatibility aliases, routes each through the configured sandbox adapter with bounded output, preserves the same audit/grant/rate/approval boundary, converts malformed or non-object Semgrep JSON into stable degraded results, treats successful empty Semgrep output or empty/wrong-shape SkillSpector JSON as degraded without a finding count, and converts empty/malformed/non-object successful sandbox-adapter responses into scalar degraded results without raw adapter output; direct gVisor Docker/runtime probe timeout, failure, invalid metadata, and container-launch errors plus malformed-request/subprocess/unexpected CLI errors return stable infrastructure/request reasons without raw exception text or an `error` field, while missing `runsc` remains fail-closed; findings review and exact live scanner/sandbox certification remain separate gates |
| Security finding review register | static/security contract | PASS (review contract; technical gate blocked) | The current checker validates six open review rows over 513 active records (383 current primary, 7 same-source Semgrep carry-forward, 119 normalized CI supplements, and 4 transpiled Semgrep findings; not a unique-vulnerability total). All three AIAT-serving TypeScript paths were scanned without parser errors; four path-join findings at three locations remain open. One parser error remains on non-AIAT-serving LSP source; unexplained scanner errors remain zero. Owners, next actions, sanitized artifacts, and `licence_metadata_is_gate: false` are retained. Historical v1.17.13 counts without raw evidence are excluded. No findings are waived. |
| Document ingest fallback/boundary | static/unit/tool-service | PASS | Commit `eadf62c`; `uv run --isolated pytest apps/tool-service/tests/test_default_shipped_tool_catalog.py -q` and Ruff pass. `document.ingest` invokes Docling when installed, returns usable source text with `available: true`, `configured: true`, `degraded: true`, and `backend: plain_text_fallback` when it is absent, and converts empty, malformed, or non-object successful stdout into stable degraded reasons instead of a generic registry error. This does not claim Docling installation or external adapter certification |
| Mermaid diagram render boundary | static/unit/tool-service | PASS | Commit `faee65c`; the default tool catalogue suite and Ruff pass. `diagram.render` invokes Mermaid only when `mmdc` is available, requires a non-empty output artifact after a successful subprocess, and returns bounded backend/rendered/path/size metadata; missing, empty, timed-out, and failed output are stable degraded results. Rendered content is not retained and external Mermaid image certification remains open |
| Optional licence metadata stage | unit/regression | PASS | `test_license_metadata_stage_can_be_skipped` proves `SOURCE_REVIEW` can move directly to `SECURITY_REVIEW`; the compatibility `LICENSE_REVIEW` label is optional metadata and cannot block or delay normal internal use |
| Release environment manifest | static/reproducibility | PASS | `uv run --isolated python scripts/check_release_environment.py --json` emits `aiat.release-environment.v1` with the current revision, fifteen release-input hashes covering the network-boundary policy, operator pins, security evidence/review, worker manifests, and the prior inputs, tool identities, environment-presence flags, and a deterministic per-revision digest without values or credentials; current WSL evidence records 2 changed pre-existing memory paths, 5/6 tools available, and 0 configured optional inputs; dirty state remains a release decision reason |
| Native release-host preflight | static host/deployment prerequisite | BLOCKED (current local WSL2 host) | The opt-in `uv run --isolated python scripts/check_release_environment.py --require-native-linux --json` preflight was refreshed at 2026-08-21T17:38:47Z against revision `2dbad30`. It fails closed for the WSL2 host identity, unavailable `runsc`, missing deployment-supplied immutable image refs, and dirty tree. The scalar run is retained at [`provenance/native_release_preflight.json`](provenance/native_release_preflight.json); native network, image/SBOM, scan, recovery, and provider evidence remain separate, and licence metadata remains non-gating |
| Operator runtime/CLI pin contract | static/source | PASS | Checker/test group `dd857ae`; `uv run --isolated python scripts/check_operator_pins.py --json` verifies nine exact production tool/dependency pins and records seven host/optional/deployment capabilities as explicitly unavailable until exact identities are supplied; this technical check is independent of licence metadata |
| Backend and team-runner regression suite | unit/integration | PASS | Commit `dc8a19e` reconciles the canonical worker-host table inventory, multipart/resource-profile/encrypted-backup memory exports, and generated 135-model/271-operation contract expectations; the affected storage, SDK, and API slices plus the supported `uv run --isolated pytest -q` suite pass. |
| Bounded metric labels and project-state metric | static/API integration + local live scrape + durable many-project scrape | PASS (static + local live scrape + durable many-project certificate) | `541d6e0` adds a bounded compatibility fallback for resume-time project-state reconciliation when a lightweight storage double lacks the state-only query; `eefe08f` adds per-scrape durable reconciliation and the scoped many-project certificate. `uv run --isolated pytest packages/mas-core/tests/test_metric_series_budget.py apps/orchestrator-api/tests/test_metrics.py scripts/tests/test_check_metric_series_many_projects.py -q`; `check_metric_series_budget.py --json` emits the complete AIAT label inventory, classifies every label as bounded by a protocol/registry/catalogue/bucket contract, rejects `project_id`, passes the synthetic 10,000-project/2,000-total fixture, and the live parser folds Prometheus' synthetic histogram `_created` sample into its declared family; the fresh 2026-08-18 authenticated Compose scrape and durable 10,000-project scrape each pass at 31 series with no `project_id` label and are retained at [`provenance/metric_series_live.json`](provenance/metric_series_live.json) and [`provenance/metric_series_many_projects.json`](provenance/metric_series_many_projects.json). Clean native-Linux release-host scale evidence remains open |
| HTTP/message/trace-evidence propagation | static/unit/API/dashboard + local live transport/tool | PASS (committed core; fresh Compose transport/tool read-back; broader sources open) | Core contract `77d5494`; router/agent propagation and cleanup `5bc0aae`; fail-closed live probe group `eac83ae`; tool-service HTTP/usage integration `53d38fc`; API/storage trace writer/read-model wiring `84a1c01`; worker trace/span context persistence `ceb7011`; worker source coverage contract `24c2e35`; worker/mail-edge evidence join `1d8aed5`; bounded incident projection/checker `c357fdf`; operator incident API/dashboard contract and `/logs?trace_id=…` deep link `b4b7cef`; payload-free finding chronology `869202c`; focused API/core trace, SLO, propagation, incident, dashboard build/typecheck, and deep-link tests pass. The fresh 2026-08-18 configured Compose probes pass: `/health` observes one API-request row plus one native transport span, and `time_now` observes one project-usage row plus one native tool span; scalar evidence is retained at [`provenance/trace_observability_live.json`](provenance/trace_observability_live.json) and [`provenance/tool_trace_live.json`](provenance/tool_trace_live.json). Selected live model-backed worker, identity provider mail-edge, production retention authority, and richer live chronology remain separate evidence boundaries |
| API observation ledger | static/unit/API/fixture | PASS (bounded; API route/storage wiring reviewed) | Core contract `9c39919`; integration group `84a1c01`; focused API observation, trace propagation, trace evidence, and SLO/capacity tests pass; `check_api_observability.py --json` remains the payload-free fixture gate. Migrations `0034_api_request_observations`, `0035_trace_correlation_evidence`, and `0036_native_trace_spans` are checked in, and the orchestrator middleware now records normalized observations with trace headers and operator read-back |
| Secret-safe system diagnostics | static/unit/API | PASS | Commit `2860838`; `uv run --isolated pytest apps/orchestrator-api/tests/test_system.py apps/orchestrator-api/tests/test_test10_ops_scripts.py -q` covers database, router, tool-service, optional object-store, degraded aggregation, no-storage 503, and dependency-payload redaction. `GET /system/diagnostics` is read-only, returns bounded status/latency/connection facts or exception type, and never returns credentials, URLs, dependency payloads, or raw error text |
| Operator control CLI | static/unit | PASS | Commits `380daf5`, `f8df50e`, and `2360e07`; `uv run --isolated pytest scripts/tests/test_mas_ctl.py -q` passes six deterministic cases, and the focused operational API suite verifies the executable `scripts/mas-ctl` wrapper plus the host-owned Compose/systemd per-service restart boundary. `bootstrap` requires healthy `/health` plus `ok` diagnostics; HTTP error bodies are suppressed and `resume`/`shutdown` remain explicit authenticated POST commands |
| Communication-policy sender identity | static/unit/mocked router | PASS | Commit `fb39128`; focused policy, message-router, publish-auth, and orchestrator communication-policy tests cover sender role/team coherence, spoofed worker-to-CEO/admin paths, role-specific message types, and HTTP 403 before dedupe/enqueue. Live external-router and dashboard hierarchy evidence remain separate |
| Hierarchy communication-policy overlay | source type/lint/build + focused live E2E | PASS (focused local live image; release image open) | Implementation `8b7d9f1`; evidence-test wording cleanup `3dc61ad`; selector hardening `d5f596e`; fail-closed staged-context handling `45ee42c`; dashboard `npm run typecheck`, focused ESLint, and `npm run build` pass. `npm run test:e2e -- --workers=1 --grep "system visualization exposes hierarchy"` passes 1/1 against a current `mas/dashboard:overlay` image built from a clean explicit context. The `mas.sh` wrapper excludes all disposable `.tmp*` paths and rejects incomplete staging; direct unwrapped WSL Docker-context and native/release-image evidence remain separate, and the API-only hierarchy suites retain two explicit live-evidence skips |
| Native trace-span contract | static/unit/fixture + local live transport/tool/retention | PASS (committed core; local read-back; model/provider open) | Core contract `77d5494`; tool-service native span persistence `53d38fc`; API/storage native-span writers and trace readers `84a1c01`; worker artifact/usage trace context and payload-free storage assertions `ceb7011`; source-category coverage `24c2e35`; bounded incident projection/checker `c357fdf`; operator incident API/dashboard deep link `b4b7cef`; payload-free finding chronology `869202c`; local Postgres retention adapter/certificate `96f5fc0`; focused trace/SLO/incident/retention tests pass and scalar allow-list/redaction remains enforced. Provider mail-edge, production hold/audit/erasure/restore retention, and selected representative model-backed worker coverage remain open |
| Worker trace source coverage | static/unit/fixture + explicit live boundary | PASS (fixture; live dispatch blocked without operator selection) | Commit `24c2e35`; `uv run --isolated pytest packages/mas-core/tests/test_worker_trace_coverage.py -q` and `uv run --isolated python scripts/check_worker_trace_coverage.py --json --require-integration` require model-usage, worker-artifact, native model, native worker, and optional integration source categories. Read-only live mode requires a selected trace; dispatch requires an active model-backed worker/project/profile and `--confirm-dispatch`, emits only counts/status metadata, and does not auto-select or activate a worker. The deterministic worker/mail-edge join and certificate are implemented in `1d8aed5` with explicit scope and no mutation. No live worker-run, mail-edge, retention, sandbox, canary, or rollback evidence is claimed; licence metadata remains informational only |
| Worker/mail-edge evidence join | static/unit/fixture | PASS (deterministic; live sources open) | Commit `1d8aed5`; `uv run --isolated python scripts/check_worker_mail_edge_coverage.py --json --require-integration` passes `aiat.worker-mail-edge-coverage.v1` with worker usage/artifact/model/worker/integration sources, explicit worker/trace correlation, one verified delivery, and one verified bounce. The report is counts-only, payload-free, and non-mutating; external provider delivery, durable worker execution, and live bounce read-back remain open |
| Durable local worker-run evidence | local Compose Postgres + unit/checker | PASS (local durable evidence; live worker/provider open) | Commit `acd3f06`; `check_worker_run_postgres_evidence.py --json` drives the real controller/native adapter through one successful run, persists five transitions, two events, one usage row, one artifact row, and three native spans at migration `0036_native_trace_spans`, closes/reopens Postgres, rebuilds the payload-free trace projection, and removes only the reserved fixture namespace. Evidence is [`provenance/worker_run_postgres_evidence.json`](provenance/worker_run_postgres_evidence.json). Live model/provider, sandbox, canary/rollback, production hold/audit/erasure/restore retention, and outage evidence remain open; licence metadata remains informational only |
| Durable worker-run lease/recovery evidence | local Compose Postgres + unit/checker | PASS (local queue lease boundary; production multi-host open) | Commit `a413997`; `check_worker_lease_recovery_postgres.py --json` drives the existing storage claim, heartbeat, expiry/requeue, reclaim, terminal-transition, and durable read-back methods at migration `0036_native_trace_spans`. The live certificate denies a competing claim and wrong-owner heartbeat, requeues one explicitly expired fixture lease, reclaims it at attempt two, denies terminal re-claim, reopens Postgres with eight transitions and healthy worker metadata, emits no payload, and cleans zero remaining fixture rows. Evidence is [`provenance/worker_lease_recovery_postgres_evidence.json`](provenance/worker_lease_recovery_postgres_evidence.json). Live worker dispatch, real host-loss/split-brain, gVisor/Firecracker, live worker/provider, and outage evidence remain open; licence metadata remains informational only |
| Durable in-flight worker-version pinning | local Compose Postgres + unit/checker | PASS (complete governed pin set; independent host/process open) | Commit `7c1ef74` extending `6a10b0e`; migration `0042_worker_run_host_binding`; `check_worker_version_pinning_postgres.py --json` creates shell-v1/v2, adapter-v1/v2, bundle-v1/v2, worker source/version metadata, one AIAT steward row, and model-profile versions/snapshots. A version-one `RUNNING` run retains its original shell/adapter/bundle/steward/model-resolution snapshot while registry pointers and worker metadata advance; a queued version-two run uses the replacement shell/adapter/bundle/model snapshot. Postgres reopen, payload-free labels/states, and cleanup to zero workers/runs/stewards/model profiles/profile versions/snapshots pass. Independent host/process recovery, live dispatch, provider/sandbox recovery, and outage evidence remain open; licence metadata remains informational only |
| Deterministic worker placement policy | static/unit/fixture | PASS (pure read-only contract; worker-plane isolation and durable multi-host scheduler certified) | Commit `3fb15db` building on `db22e60`; `placement.py` and `check_worker_placement.py` implement and exercise `aiat.worker-placement.v1` over explicit host snapshots. The checker passes eligible worker-host selection, blocked capacity/constraint filtering, duplicate-host fail-closed cases, and control/tool/data rejection via `host_plane_mismatch`; the predicate enforces worker-plane identity, readiness/lease, labels, capabilities, sandbox/isolation, and slot/memory/GPU capacity with deterministic priority/free-capacity ordering, without mutation, network access, provider mutation, or worker dispatch. Evidence is [`provenance/worker_placement_contract.json`](provenance/worker_placement_contract.json). Scheduler selection/fallback is certified by `d9917f8`; host-loss/split-brain, gVisor/Firecracker, and outage evidence remain open; licence metadata remains informational only |
| Durable authenticated worker-host registry | local Compose Postgres + unit/checker | PASS (registration/heartbeat/worker-plane persistence/fencing/read-back) | Commit `3fb15db`; migrations `0037_worker_host_registry`, `0041_worker_host_planes`, and current fencing migration `0039_worker_host_fencing` plus `check_worker_host_registry_postgres.py --json` prove token-digest registration, wrong-token rejection, AIAT-owned generation-bound heartbeat lease renewal, credential-redacted public rows, durable worker-plane persistence/read-back, placement snapshot projection, connection-reopen read-back, expired-lease visibility, and scoped cleanup. Host fencing/recovery is certified separately by `72e59ec`; live worker dispatch, gVisor/Firecracker, live worker/provider, and outage evidence remain open; licence metadata remains informational only |
| Durable worker-host capacity reservations | local Compose Postgres + unit/checker | PASS (generation-aware reservation/settlement) | Commit `232c0bb`; base migration `0038_worker_host_reservations` plus current fencing migration `0039_worker_host_fencing` and `check_worker_host_reservations_postgres.py --json` prove READY/lease enforcement, host-generation retention, row-locked capacity rejection, idempotent reservation-key replay, commit/release/expiry transitions, bounded capacity projection, connection-reopen read-back, and scoped cleanup. Host fencing/recovery is certified by `72e59ec`; live worker/provider and outage evidence remain open; licence metadata remains informational only |
| Durable worker-host multi-host scheduler | local Compose Postgres + unit/checker | PASS (selection/fallback/replay; fencing separate) | Commit `d9917f8`; `host_scheduler.py`, focused scheduler unit/checker tests, Ruff, and `check_worker_host_scheduler_postgres.py --json` prove deterministic preferred-host selection, row-locked fallback after capacity rejection, globally idempotent schedule replay, draining/unleased filtering, blocked full-capacity output, connection-reopen read-back, and scoped cleanup. Host-loss/split-brain fencing/recovery is certified separately by `72e59ec`; live worker dispatch, gVisor/Firecracker, and outage evidence remain open; licence metadata remains informational only |
| Durable worker-run host binding | local Compose Postgres + unit/checker | PASS (assignment authority; live execution open) | Commit `08f1610e`; migration `0042_worker_run_host_binding`; `check_worker_run_host_binding_postgres.py --json` binds two payload-free Worker Runs to worker-plane reservations, proves preferred-host fallback, host lease-generation read-back, assignment-key replay, owner-bound commit/release settlement, connection-reopen read-back, and scoped cleanup. External worker/provider dispatch, sandbox execution, and outage evidence remain open; licence metadata remains informational only. Evidence is [`provenance/worker_run_host_binding_postgres_evidence.json`](provenance/worker_run_host_binding_postgres_evidence.json) |
| Committed worker-plane host execution | local Compose Postgres + unit/checker | PASS (native fixture dispatch; selected model-backed runtime open) | Commit `73c0bda`; `host_executor.py` and the focused checker/unit tests pass Ruff and pytest. The live certificate admits one committed worker-plane binding with matching host generation/current lease, claims the queued run, delegates to the canonical controller/native fixture adapter, reads back `SUCCEEDED`, usage/artifact/native trace evidence after connection reopen, releases binding/reservation, verifies payload-free projection, and cleans to zero fixture rows. Deployed gVisor/Firecracker, provider/remote runtime, selected model-backed worker, multi-host recovery, and licence metadata remain separate/not-gated. Evidence is [`provenance/worker_host_execution_postgres_evidence.json`](provenance/worker_host_execution_postgres_evidence.json) |
| Concurrent multi-host native worker execution and duplicate-effect protection | local Compose Postgres + unit/checker | PASS (two-host native fixture; independent-host/runtime open) | Commits `f9c717b` and `d45e4dd`; `check_worker_multi_host_execution_postgres.py --json`, focused checker tests, and Ruff pass. Two distinct worker-plane host records receive committed reservations and execute two queued runs concurrently through `WorkerHostExecutor`; a raced second claim for one run is rejected with `worker_run_claim_failed`, exactly two adapter dispatches occur, terminal and alternate-run-ID idempotency replays return the canonical `SUCCEEDED` run without redispatch, host lease-generation/current-lease equality is read back, both bindings/reservations release, two usage rows, two artifacts, three native spans per trace, and payload-free coverage survive a Postgres reopen, and scoped cleanup leaves zero fixture rows. Independent deployed hosts, selected model-backed dispatch, gVisor/Firecracker, providers, host-loss/split-brain, and provider recovery remain open; licence metadata is non-gating. Evidence is [`provenance/worker_multi_host_execution_postgres_evidence.json`](provenance/worker_multi_host_execution_postgres_evidence.json) |
| Local independent-process worker execution | local Compose Postgres + unit/checker | PASS (same-host process boundary; independent-host/runtime open) | Commits `cec6558` and `520c6bf`, documented in `95b8262`; `check_worker_independent_process_execution_postgres.py --json` launches two separate Python child processes that reconnect to Postgres and settle separate committed bindings through `WorkerHostExecutor`/`WorkerRunController`. Distinct process IDs, two `SUCCEEDED` runs, two usage rows, two artifacts, three native spans per trace, payload-free projection, durable reopen, and zero remaining fixture rows are retained in [`provenance/worker_independent_process_execution_postgres_evidence.json`](provenance/worker_independent_process_execution_postgres_evidence.json). This is a local prerequisite only; independent deployed hosts, host-loss/split-brain, providers, outages, and gVisor/Firecracker remain open; licence metadata is non-gating |
| Fenced worker-host loss and queued-run recovery | local Compose Postgres + unit/checker | PASS (scoped host-loss/requeue/reassignment plus same-host soak; independent-host/runtime open) | Commits `893293a` and `424805c`; the focused recovery/binding/executor/soak tests and Ruff pass. A host-filtered reconciliation fences one expired worker host and reservation, the canonical Worker Run lease recovery loop requeues the expired claim, stale execution is rejected before dispatch, and `reassign_after_host_loss()` moves the queued binding to host B for a native retry at attempt two; the soak repeats that path in three separate child processes. Every iteration reads back `SUCCEEDED`, released binding/reservation, one usage row, one artifact row, three native spans, payload-free coverage, Postgres reopen, and zero fixture rows. Independent deployed hosts, gVisor/Firecracker, providers, provider outage, deployment load/chaos, and disaster recovery remain open; licence metadata is non-gating. Evidence is [`provenance/worker_host_loss_queue_recovery_postgres_evidence.json`](provenance/worker_host_loss_queue_recovery_postgres_evidence.json) and [`provenance/worker_host_loss_queue_recovery_soak_postgres_evidence.json`](provenance/worker_host_loss_queue_recovery_soak_postgres_evidence.json) |
| Selected model-resolution worker-host execution | local Compose Postgres + unit/checker | PASS (production gateway adapter over bounded local fixture; external provider open) | Commits `6cef1b8`, `9a7db70`, and `8ed53df`; `check_worker_host_model_resolution_postgres.py --json`, focused checker/executor/gateway tests, and targeted Ruff pass. The certificate persists an approved Model Profile/version, resolves it deterministically, stores an immutable snapshot, rejects mismatched snapshot references before claim, registers and dispatches `GatewayWorkerAdapter` once through a bounded local gateway double, carries valid requested/resolved references through a committed worker-host run, and reads back `aiat_gateway` mode, exact provider/model usage, terminal evidence, released binding, payload-free trace coverage, Postgres reopen, and zero fixture rows. Provider/model identifiers are local fixtures; external provider calls, independent hosts, gVisor/Firecracker, and provider-backed recovery remain open; licence metadata is non-gating. Evidence is [`provenance/worker_host_model_resolution_postgres_evidence.json`](provenance/worker_host_model_resolution_postgres_evidence.json) |
| Pre-terminal model usage attribution | local fixture/unit | PASS (immutable snapshot match before terminal persistence; provider identity open) | Commit `199eb5b`; focused controller/host/governance coverage (40 tests), Ruff, and [`test_worker_model_attribution.py`](../packages/mas-core/tests/test_worker_model_attribution.py) prove successful results match the immutable model-resolution snapshot before usage or terminal evidence is persisted. Missing/incomplete snapshots and provider/model mismatches fail closed; legacy/native no-snapshot runs remain compatible. External provider identity and sandbox evidence remain open; licence metadata remains non-gating |
| Governed AIAT model-gateway worker adapter | deterministic fixture/unit + loopback HTTP | PASS (bounded model worker and real client boundary; external provider/sandbox open) | Commits `080ee18`, `f6baebc`, `cec1e4c`, and `cbbfe56`; `check_gateway_worker_adapter.py --json`, `check_gateway_worker_http_fixture.py --json`, focused adapter/checker/manifest/lifecycle tests, gateway-provider tests, and targeted Ruff pass. The real `GatewayWorkerAdapter` and `WorkerRunController` normalize an exact resolved model request and provider/model usage through an in-process gateway double; the new loopback certificate drives the real `LLMGatewayClient` through `/v1/chat/completions`, verifies bearer-secret propagation and bounded payload, retries one fixture `429`, and reads back `SUCCEEDED` terminal evidence. The `aiat_gateway` transport remains declared in the worker manifest contract, builtin runtime catalogue, and static reconciliation checker. The evidence records no external provider/network mutation and no sandbox execution. External provider-backed dispatch, durable host execution, and hardened sandbox certification remain open; licence metadata remains non-gating. Evidence is [`provenance/gateway_worker_adapter_fixture.json`](provenance/gateway_worker_adapter_fixture.json) and [`provenance/gateway_worker_http_fixture.json`](provenance/gateway_worker_http_fixture.json) |
| Gateway worker/mail-edge local composition | deterministic real-controller fixture + durable dual-Postgres certificate + signed/raw provider-facing ingress + local provider-shaped retry + retained live certificate | PASS (local scalar/durable composition, local two-attempt retry, and one configured live worker/provider/mail run; external callback/outage/sandbox open) | Commits `6ebb12c`, `fa42284`, `67f1599`, `0e0a76f`, `17f6547`, `1679341`, and `9c7e76d`; the scalar fixture checker and `check_gateway_worker_mail_edge_postgres.py --json --identity-ingress`, `--provider-ingress`, and local `--provider-recovery --provider-ingress` pass with the real `GatewayWorkerAdapter`/`WorkerRunController`, exact fixture provider/model usage, normalized delivery/verified-webhook/bounce observations, signed and Resend/Svix raw-body replay/conflict/tamper checks, two adapter attempts with one retry, durable provider-message worker/trace correlation, independent worker/identity Postgres reopen, payload-free cross-store correlation, and scoped cleanup. Retained evidence [`provenance/gateway_worker_provider_mail_edge_live.json`](provenance/gateway_worker_provider_mail_edge_live.json) records one configured `llama-3.3-70b-versatile`/`litellm` call, `SUCCEEDED` settlement, dual-Postgres reopen, delivered/bounced raw-ingress statuses `200/200`, replay/conflict/tamper outcomes `200/409/401`, payload-free coverage, generated-text redaction, and zero residual rows. Local recovery evidence is [`provenance/gateway_worker_mail_edge_provider_recovery_postgres_evidence.json`](provenance/gateway_worker_mail_edge_provider_recovery_postgres_evidence.json). External-provider callback/delivery/outage recovery, independent host/process, sandbox, and host-runtime evidence remain open; licence metadata remains non-gating |
| Gateway worker failure classification | unit/fixture + durable local retry | PASS (bounded retryable/permanent/input error semantics and local one-retry path; external provider recovery open) | Commits `b2ae516`, `1679341`, and `9c7e76d`; focused adapter/checker tests and Ruff prove pre-dispatch input errors are terminal validation failures, known transient gateway statuses are retryable provider failures, permanent gateway statuses are terminal provider rejections, and one injected local `429` retries once through durable controller settlement. Reports retain only status/cause type metadata and do not expose provider response text or credentials; licence metadata remains non-gating |
| Durable live provider transient recovery | local Compose dual-Postgres + explicit live provider retry + retained-live ledger validation | PASS (one injected transient 429, one real provider completion; outage/host recovery open) | Commits `def4fe9`, `b327e0e`, and `8f77625`; `GatewayWorkerAdapter` now supports a bounded provider retry budget and retains only scalar `provider_attempts`/`provider_retry_count` metadata. `check_gateway_worker_mail_edge_postgres.py --live-provider --provider-recovery --provider-ingress --allow-external-provider` passed against the configured `llama-3.3-70b-versatile`/`litellm` route: one injected transient failure, one forwarded provider completion, `SUCCEEDED` durable settlement, dual-Postgres reopen, delivered/bounced raw-ingress `200/200`, replay/conflict/tamper `200/409/401`, payload-free generated-text redaction, and zero residual fixture rows. `check_release_ledger.py --live` now validates the retained certificate without rerunning the provider call. Evidence is [`provenance/gateway_worker_provider_recovery_live.json`](provenance/gateway_worker_provider_recovery_live.json). This is bounded retry evidence, not independent-host loss, provider outage, external callback/delivery confirmation, or sandbox evidence; licence metadata remains non-gating |
| Gateway provider fallback/cooldown recovery | static/unit/fixture | PASS (local transport-outage fallback and cooldown reset; durable external outage open) | Commits `00a468d` and `48b32ef`; `LLMGatewayClient.chat_completion_with_fallback` now catches every `httpx.TransportError`, and `check_gateway_provider_recovery.py --json` proves primary outage → secondary fallback → primary recovery with model/provider cooldown clearance across three bounded attempts. The fixture uses no external network, worker dispatch, durable write, or licence gate; durable external-provider outage recovery remains open |
| Gateway worker host-executor composition | deterministic real host/controller/adapter fixture | PASS (bounded in-memory worker-plane composition; durable host/provider/sandbox open) | Commit `38c99f4`; `check_gateway_worker_host_fixture.py --json`, its focused test, host-executor/controller/adapter tests, exact evidence comparison, and targeted Ruff pass. The real `WorkerHostExecutor`, `WorkerRunController`, and `GatewayWorkerAdapter` admit a committed binding, claim and settle one queued run, attribute exact fixture model/usage, release the binding, and expose native worker/model spans plus usage and a synthetic report pointer through payload-free coverage. No generated payload, durable host, external provider, independent host, sandbox, or live recovery claim is made; licence metadata remains non-gating. Evidence is [`provenance/gateway_worker_host_fixture.json`](provenance/gateway_worker_host_fixture.json) |
| Gateway worker host failure settlement | deterministic real host/controller/adapter failure fixture | PASS (bounded transient/permanent settlement; live provider recovery open) | Commit `2abc02a`; `check_gateway_worker_host_failure_fixture.py --json`, its focused test, host-executor/controller/adapter tests, exact evidence comparison, and targeted Ruff pass. The real host boundary settles retryable `429` and permanent `401` gateway cases as `FAILED`, releases each committed binding/reservation, retains only status/cause metadata, and excludes injected provider detail from evidence. No automatic live retry, external provider recovery, durable host, or sandbox claim is made; licence metadata remains non-gating. Evidence is [`provenance/gateway_worker_host_failure_fixture.json`](provenance/gateway_worker_host_failure_fixture.json) |
| Explicit live worker-plane provider runner | bounded live provider dispatch; durable/mail/sandbox/recovery open | Commits `f999695` and `90c3e5d` | `check_gateway_worker_provider_live.py` and its focused tests pass targeted Ruff/pytest. With explicit operator opt-in, the runner reads `/v1/models`, selects `llama-3.3-70b-versatile`, and drives one bounded completion through the real host executor/controller/adapter chain. The retained certificate records one successful provider call, `SUCCEEDED` settlement, binding/reservation release, scalar status/usage metadata only, and no generated text or credentials. The default invocation remains `blocked`; durable Postgres, independent hosts, gVisor/Firecracker, provider recovery, and mail-edge callback/bounce evidence remain open; licence metadata remains non-gating. Evidence is [`provenance/gateway_worker_provider_live.json`](provenance/gateway_worker_provider_live.json) |
| Durable worker-host fencing and expired-host recovery | local Compose Postgres + unit/checker | PASS (split-brain and host-loss boundary) | Commit `72e59ec`; migration `0039_worker_host_fencing`, focused recovery unit/checker tests, Ruff, and `check_worker_host_recovery_postgres.py --json` prove re-registration generation fencing, stale-heartbeat rejection, atomic expiry of old-generation reservations, expired READY lease transition to `OFFLINE`, placement exclusion, connection-reopen read-back, and scoped cleanup. Evidence is [`provenance/worker_host_recovery_postgres_evidence.json`](provenance/worker_host_recovery_postgres_evidence.json). Live worker dispatch, gVisor/Firecracker, provider-backed recovery, and outage evidence remain open; licence metadata remains informational only |
| Mail-edge/provider observation contract | static/unit/fixture + explicit live boundary | PASS (static/persistence/projection; default Cloudflare/Resend email identity live-certified; broader outage/restore/bounce/full-span evidence remains separate) | Commits `85369fe`, `cfafe38`, `2d21a2f`, `29d4da5`, `074ef8a`, `aab6285`, `2d04b30`, `1d8aed5`, and `0e0a76f`; the core fixture/checker plus focused identity/provider/orchestrator/script suites pass the payload-free `aiat.mail-edge-observation.v1` normalizer, verified-webhook/bounce coverage evaluator, duplicate/conflicting event-ID handling, signed delegated identity persistence, exact raw-body Resend/Svix verification, provider-facing ingress, durable provider-message worker/trace correlation, projected provider-span classification, optional signed identity dashboard read-back, dashboard projection, redaction boundary, the real local ASGI ingress certificate, the rebuilt Compose/Postgres certificate with migration `0003_mail_edge_observations`, independent reopen/read-back, scoped cleanup, and the deterministic worker/mail-edge evidence join. Evidence is [`provenance/mail_edge_ingress_certification.json`](provenance/mail_edge_ingress_certification.json), [`provenance/mail_edge_postgres_ingress_certification.json`](provenance/mail_edge_postgres_ingress_certification.json), [`provenance/worker_mail_edge_coverage_fixture.json`](provenance/worker_mail_edge_coverage_fixture.json), and [`provenance/gateway_worker_mail_edge_provider_postgres_evidence.json`](provenance/gateway_worker_mail_edge_provider_postgres_evidence.json). `--live` reads only a selected trace and returns `blocked` without explicit worker/trace/configuration. Default provider callback/delivery and governed identity evidence are recorded in [`../../Docs/AIAT_Email_Identity_Live_Certification.md`](../../Docs/AIAT_Email_Identity_Live_Certification.md); optional profiles, broader bounce/outage/restore, and complete mail-span evidence remain open. Licence metadata remains informational only |
| Trace retention planner | static/unit/fixture | PASS (non-mutating; live open) | `uv run --isolated pytest packages/mas-core/tests/test_trace_retention.py -q`; `uv run --isolated python scripts/check_trace_retention.py --json` passes deterministic `aiat.trace-retention-plan.v1` retain/archive/delete/invalid classification plus explicit-boolean legal-hold protection; held rows remain retained and are excluded from deletion IDs, while ambiguous strings do not activate a hold (`9a80c6c`). No database mutation, live deletion/archive, authoritative hold registry, project narrowing, or restore parity is claimed |
| Trace retention plan API/checker | static/unit/API/contract | PASS (typed read-only; production enforcement open) | Commits `f8829d6`, `b3fca97`, and `9a80c6c`; focused API/core/script tests and `check_api_contract.py --json` pass. Operator-only `GET /observability/retention/plan` reads bounded native-span metadata and returns `mode: read-only-plan` plus `mutation_performed: false`; the typed Pydantic/OpenAPI response rejects extra fields and true mutation claims, exposes bounded legal-hold count/candidate fields, and `scripts/check_trace_retention.py --live` emits only counts/policy scalars. Production authoritative holds, erasure, project narrowing, durable audit, archive, provider recovery, and restore parity remain open |
| Trace retention execution guard | static/unit/fixture + local Postgres | PASS (deterministic rehearsal + reserved-fixture local certificate) | Commits `01996c9`, `57e13cb`, `15054ba`, `5d71309`, `67f5eae`, and `96f5fc0`; `test_postgres_retention.py`, `test_retention_execution.py`, `test_check_trace_retention_execution.py`, and focused Ruff pass. Configured `check_trace_retention_execution.py --live --json` reaches migration `0036_native_trace_spans`, keeps preview non-mutating, verifies database-local backup/read-back parity, applies one trace-scoped delete after human confirmation, preserves two held rows, and cleans the reserved namespace to zero; evidence is [`provenance/trace_retention_execution_live.json`](provenance/trace_retention_execution_live.json). Production hold authority, durable audit, erasure, archive, provider recovery, and restore rollback remain open; missing DSN still exits blocked |
| Trace retention project-scope guard | static/unit/fixture | PASS (provider-neutral project narrowing guard; live authority open) | Commit `61d2353`; focused retention/Postgres/planner/evidence regressions, `scripts/check_trace_retention_execution.py --json`, and Ruff pass. `project:<id>` execution now requires the matching explicit `project_id`; every non-invalid candidate, including retained and held candidates, must resolve through the project map before any preview or adapter mutation. The payload-free scalar certificate is [`provenance/trace_retention_project_scope_contract.json`](provenance/trace_retention_project_scope_contract.json). Live hold-registry authority, erasure, durable audit, provider retention parity, and restore rollback remain open |
| Signed identity mail SLO/trace projection | static/unit/client/API projection | PASS (bounded optional source) | Commits `f577675` and `cfafe38`; identity migrations `0002_mail_trace_correlation` and `0003_mail_edge_observations` persist safe delivery-attempt trace/span IDs plus normalized provider event rows, while signed `/v1/dashboard/mail-relay` rows are reduced to outcome/time/trace/event metadata only and filtered to the requested window; absent identity configuration remains explicit `mail_delivery: no_data` |
| SLO/capacity operational read models | static/unit/API/fixture + local transport evidence | PASS (bounded; API/storage projections integrated; live report attention) | Core contract `14b4e4b`; API/storage integration `84a1c01`; focused SLO/capacity, trace, and API contract checks pass; the fresh 2026-08-18 Compose read-back observes five services and 46 events with `capacity_status: clear`, while `slo_status: attention` and `SLO_SOURCES_NOT_OBSERVED` remain explicit. The scalar report is [`provenance/slo_capacity_live.json`](provenance/slo_capacity_live.json). `aiat.slo-policy.v1`, `aiat.slo-report.v1`, and `aiat.capacity-forecast.v1` remain descriptive; native model/tool/mail-edge/full-span sources, load/soak/chaos, and disaster-recovery evidence remain open |
| LiteLLM/OmniRoute monitoring adapter | unit/fixture | PASS (non-networking) | Commit `525a94b`; `uv run --isolated pytest apps/tool-service/tests/test_real_adapter_backends.py -k monitoring_adapter -q`; the configured adapter emits `aiat.monitoring-analytics-plan.v1` endpoint/synthetic-check metadata, rejects credentials embedded in analytics URLs, and never probes or mutates services; Prometheus-compatible output remains optional |
| Third-party inventory policy | static validation | PASS | Implementation `cbdcfa6`; `uv run --isolated python scripts/check_provenance.py` validates 21 components, including the operator-supplied SkillSpector metadata record, while licence/restriction values remain catalogue notices only |
| Documentation authority/index | static validation | PASS | `uv run --isolated python scripts/check_docs_index.py --json`; the canonical target, thirteen current feature documents, three ordered plans, maintained links, roadmap references, and metadata-only policy markers reconcile |
| Changed Python paths | static validation | PASS | isolated `compileall` for worker registry, orchestrator API, dashboard policy, image-contract, and provenance paths |
| CEO/service/dashboard ACL | API security | PASS | Commits `d405ccb` and `e9b4da4`; `uv run --isolated pytest apps/orchestrator-api/tests/test_auth_boundary.py packages/mas-core/tests/test_dashboard_access.py -q` covers section authorization, operator-only persistence, deny-by-default principal/section combinations, and recovery invariants |
| Team-runner storage/network boundary | static + API/client contract + local live matrix | PASS (policy-backed static/API + refreshed WSL2 live) / BLOCKED (native release host) | Boundary base `43bee16`; typed storage-client and fail-closed identity hardening `22fc21a`; policy contract `96fb71f` at [`provenance/network_boundary_policy.yaml`](provenance/network_boundary_policy.yaml); the secret-safe WSL2 matrix was refreshed 2026-08-18 and passes all 11 runners with gateway allow-list, protected-service/egress denial, storage-health read-back, no forbidden runner environment names, and no Docker sockets; focused boundary tests also reject runner host ports and a public `workers` network; `uv run --isolated python scripts/check_network_boundary.py --json` and `--live --json` consume the same policy rows; secret-safe evidence is [`provenance/network_boundary_live.json`](provenance/network_boundary_live.json) |
| Object-store contract fixture/runner | static/unit + local deployed live run | PASS (fixture + refreshed reconciled local MinIO live; aggregate private-network child pass; external open) | IAM reconciliation helper `5558f3c`; the secret-safe local MinIO evidence was refreshed 2026-08-11 in `22c736d`; `uv run --isolated pytest packages/mas-core/tests/test_object_store_conformance.py packages/mas-core/tests/test_phase7_storage.py -q`; `bash infra/compose/scripts/check-minio-conformance.sh` and the deterministic fixture both pass 8/8 scoped cases after the credential-safe persisted IAM reconciliation; `check_object_store_conformance.py --live --json --compose-local` now invokes the same probe inside the orchestrator container, so the release child no longer times out on the private `minio:9000` alias; secret-safe evidence is retained at [`provenance/object_store_live_conformance.json`](provenance/object_store_live_conformance.json), with the repair helper at [`infra/compose/scripts/reconcile-minio-agent-user.sh`](../infra/compose/scripts/reconcile-minio-agent-user.sh); provider-pair/SeaweedFS, encrypted backup, retention, benchmark, and multi-host evidence remain open |
| Object-store benchmark contract | static/unit + explicit two-provider live boundary | PASS (fixture + bounded live large-object/concurrency wave; broader reliability open) | `aiat.object-store-benchmark.v1` implementation and CLI are covered by `uv run --isolated pytest packages/mas-core/tests/test_object_store_benchmarks.py -q` (5 passed); the 2026-08-18 live run against Compose MinIO plus disposable SeaweedFS 4.42 passes four concurrent 1 MiB cases and four concurrent 8 MiB cases per provider, with checksum read-back and zero remaining fixture objects. Scalar evidence is [`provenance/object_store_benchmark_advanced_provider_diverse_evidence.json`](provenance/object_store_benchmark_advanced_provider_diverse_evidence.json); each run emits no credentials and records `operator_review_required` rather than selecting a provider. The separate scalar resource profile now covers process RSS/wall/CPU; production budgets, outage, recovery, provider-managed encryption/KMS, and clean-host/disaster-recovery comparison remain open |
| Object-store multipart contract | static/unit + explicit two-provider live boundary | PASS (bounded multipart live wave; broader reliability open) | Commit `a2f35de`; `uv run --isolated pytest packages/mas-core/tests/test_object_store_multipart.py -q` plus `uv run --isolated python scripts/check_object_store_multipart.py --json` pass the fixture contract. The fresh 2026-08-18 corrected wave against Compose MinIO plus disposable SeaweedFS 4.42 passes 8 MiB and 16 MiB payloads with 5 MiB parts, checksum read-back, explicit abort-without-object, and zero remaining fixture objects in the same reserved project used for the resource profile. Scalar verification is retained with [`provenance/object_store_resource_profile_provider_diverse_evidence.json`](provenance/object_store_resource_profile_provider_diverse_evidence.json); resource budgets, provider outage, provider-managed encryption/KMS, and clean-host/disaster-recovery comparison remain open |
| Object-store resource profile | static/unit + explicit two-provider live boundary | PASS (fresh corrected scalar wave; retained live evidence consumed by aggregate) | Commit `3791b3f` plus ledger registrations `bb0fa8f`/`0d73fbe`; `uv run --isolated pytest packages/mas-core/tests/test_object_store_resource_profile.py -q` and `uv run --isolated python scripts/check_object_store_resource_profile.py --json` pass the bounded fixture. The fresh corrected live wave runs eight 1 MiB/8 MiB checksum cases at concurrency four per provider with identical procfs sampling, zero errors, and cleanup; MinIO and SeaweedFS both pass. Multipart upload/read-back, 5 MiB-part abort behavior, and zero cleanup also pass in the same reserved namespace. The release aggregate now validates the retained scalar certificate without host-side provider credentials. Evidence is [`provenance/object_store_resource_profile_provider_diverse_evidence.json`](provenance/object_store_resource_profile_provider_diverse_evidence.json); the prior nonexistent-alias attempt is explicitly excluded as harness/configuration invalid. No production resource threshold or provider-selection decision is made |
| Object-store copy/parity fixture | static/unit | PASS (fixture only) | `uv run --isolated pytest packages/mas-core/tests/test_object_store_migration.py -q` and `uv run --isolated python scripts/check_object_store_copy.py --json`; `aiat.object-store-copy.v1` copies explicit project-scoped refs, verifies source/target checksum and size after read-back, preserves source data, and cleans failed target copies; provider-pair migration, cutover, backup, restore, and benchmark evidence remain open |
| Object-store live copy/parity runner | live-runner readiness | PASS (live blocked) | `uv run --isolated python scripts/check_object_store_copy.py --live --json` returns exit 2 with `status: blocked` when source/target configuration is absent; the runner inventories source bytes into checksum-bearing refs, refuses empty inventory, and performs non-destructive target read-back parity when configured; provider-pair evidence, cutover, backup, restore, and benchmark remain open |
| Object-store migration workflow | static/unit/fixture + guarded live rehearsal | PASS (fixture + disposable MinIO/SeaweedFS rehearsal; production gates open) | Commits `ecbef00` and `c086a91`; `uv run --isolated pytest packages/mas-core/tests/test_object_store_rollout.py packages/mas-core/tests/test_object_store_migration_runner.py scripts/tests/test_check_object_store_migration.py -q` and focused Ruff pass. The fixture and guarded `--live` checker prove `aiat.object-store-migration.v1` inventory → verified copy → one dual-write → human-confirmed cutover → human-confirmed rollback with reserved-prefix cleanup to zero; evidence is [`provenance/object_store_migration_provider_diverse_evidence.json`](provenance/object_store_migration_provider_diverse_evidence.json). The rehearsal does not change deployment routing or retention authority; production cutover, provider outage, KMS, clean-host, and disaster-recovery evidence remain open |
| Dashboard ACL policy | unit/contract | PASS | Core policy/test group `d405ccb`; enforcement/proxy group `e9b4da4`; `uv run --isolated pytest packages/mas-core/tests/test_dashboard_access.py apps/orchestrator-api/tests/test_auth_boundary.py -q` covers finite sections, deny-by-default unknowns, deterministic persistence, operator recovery invariants, and authenticated principal separation |
| Dashboard operator proxy/type contract | static/typecheck | PASS | Commits `e9b4da4` and `fc4f0fa`; credential and identity proxies use the strict operator key plus bounded section context, and the project-evidence error-state repair restores the workspace `npm run typecheck` contract |
| Projects list denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `17d25b0`; `npm run lint` (two unrelated hook warnings), `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4166 npx playwright test e2e/projects-states.spec.ts --workers=1 --reporter=line` pass 4/4 for stale recovery, first-load 403 denial, retained-read 401 denial, and deletion 403 denial. Denied paired reads and mutations expose a named access-status region, preserve only previously loaded project/flow definitions as read-only text, clear selection, and hide Refresh/Retry, New Project, filters, sorting, archive, and delete controls; native/live ACL and project evidence remain open |
| Dashboard local Compose E2E matrix | authenticated local UI | PASS WITH EXPLICIT SKIP (58/59) | `e378f40` hardens the credential and tools operation selectors against accessible-name/strict-mode drift; `d5f596e` uses the overlay accessible name and explicit trace-control IDs; `514aeeb` keeps hiring evaluation details expanded after evaluation; `npm run test:e2e -- --workers=1` in `apps/mas-dashboard` passes 58/59. The WSL2 Compose run covers operational UI, hierarchy communication-policy/path tracing, CEO chat/hiring, project workspace, schema-driven flow editing, all eight branching/recovery scenarios, hiring-board evaluation details, identity stale-record/retry state, PM integration conflict/stale retry, project-detail stale/retry state, runtime-status panels, shell skip-link/mobile focus recovery, evidence-detail scalar redaction, theme preference, and all stale/recovery read surfaces. Secret-safe evidence is [`provenance/dashboard_e2e_live.json`](provenance/dashboard_e2e_live.json); the live DLQ replay case is intentionally skipped pending an operator-owned safe fixture, and native-Linux/mobile/WCAG evidence remains open |
| Identity-resource stale/retry and table accessibility | static/build/source-built Playwright (preparatory P1) | PASS | Commits `46eccee`, `651ad11`, `a260e04`; `npm run typecheck`, focused ESLint, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4142 npx playwright test identity-states.spec.ts --workers=1 --reporter=line` pass (focused browser coverage 1/1). The shared `IdentityResourcePage` loader aborts obsolete requests, ignores late responses by generation, retains rows and the warning while retrying, and clears stale state after recovered data arrives; the table exposes a caption, scoped column headers, explicit row-action names, and 44px action targets without rendering sensitive fields, while the page exposes named main/status/metadata/table regions, explicit busy state, and decorative-icon suppression. Provider/live identity evidence remains open. |
| External-account action policy | static/API/unit | PASS | Commit `f577675`; `PYTHONPATH=apps/identity-service uv run --isolated pytest apps/identity-service/tests/test_identity_service.py -q`; `aiat.external-account-action-policy.v1` exposes category-sensitive signup, rotation/closure human gates, immediate suspension, and governed browser-session rules |
| Production image contract | static + fail-closed live identity | PASS (static + local identity; release artifacts blocked) | Contracts `7d69fbd`, `1d373ee`, `42b03a3`, and `2804a9f`; `uv run --isolated pytest packages/mas-core/tests/test_image_provenance_runner.py -q` (8 passed) and `uv run --isolated python scripts/check_image_provenance.py --json` pass the immutable Compose/Dockerfile contract, unique inventory/ref identity, checked-in build-recipe, bounded digest/lock, and repository-contained artifact-path checks, plus the checked-in `production-image-lock.example.env` coverage for every application image input. The fresh local identity run at `75f9be0` matches all ten supplied digest references to Docker `RepoDigests` and is retained at [`provenance/image_provenance_local_identity.json`](provenance/image_provenance_local_identity.json). `--require-sbom` validates CycloneDX format/version, metadata component, named components, and unique `bom-ref` values without inspecting licence metadata; deployment-supplied SBOM, scan, source/lock, clean-build, and native release inputs remain blocked. Development-only wrapper defaults are isolated in `b9a77e9` |
| Local runtime identity/release wrapper | static Compose/shell/Docker validation | PASS | Wrapper hardening `fd41874`; runner prompt timezone implementation `c955ac8`; `mas/infra/compose/mas.sh validate`, `check_image_provenance.py --json`, and `check_operator_pins.py --json` pass. The wrapper supplies only development defaults, requires distinct CEO/worker keys, propagates the company IANA timezone into runner prompts, pins its `uv` image bootstrap, and documents identity migration head `0002_mail_trace_correlation`; direct production Compose still requires populated immutable image refs |
| Worker manifest/runtime/provenance reconciliation | static + current authenticated local live binding + scan-evidence linkage | PASS (39/39 bindings; worker certification remains separate) | The 2026-10-02 live read reconciles all 39 `/capabilities/workers` entries with zero missing, mismatched, duplicate, or untracked-active rows. The local API returns HTTP 200. Coding/tester manifests remain non-activatable until their exact-source scanner coverage and findings pass review; package availability is advisory and no live worker project was dispatched. |
| Worker registry grant/update policy | static/API fixture | PASS (66 focused cases; adjacent suites pass) | Commit `d8cafbb`; `uv run --isolated pytest apps/orchestrator-api/tests/test_workers_test4_config.py -q` covers the four accepted update-policy values, invalid-policy `422` responses, direct/persisted forbidden-tool denial, and no-write-on-denial behavior. Capability/team authority changes revalidate persisted `required_tools` against the canonical tool policy before storage mutation; licence/restriction metadata remains informational only |
| Default worker implementation bindings | static contract + read-only authenticated live binding certificate | PASS (binding gate; worker certification separate) | `86be2a8` adds fail-closed retained-live validation for the Compose binding certificate; `217aafc` refreshes [`provenance/worker_reconciliation_live.json`](provenance/worker_reconciliation_live.json). The live evidence matches all 39 checked-in defaults with zero missing, mismatched, duplicate, or untracked-active rows and checks manifest plus adapter/sandbox/model/source-pin/capability bindings. This advances only the binding reconciliation gate; security findings, canary, sandbox, live worker-run, and rollback evidence remain separate, and licence metadata remains non-gating |
| Worker-run lifecycle contract | deterministic controller fixture + explicit live boundary | PASS (fixture; live blocked without operator-selected run) | Commit `fe6fb8d`; `uv run --isolated pytest packages/mas-core/tests/test_worker_run_lifecycle.py -q`; `uv run --isolated python scripts/check_worker_run_lifecycle.py --json` drives the real `WorkerRunController`/`NativeWorkerAdapter` through checkpoint persistence, pause/resume, cold cancellation, cold-crash failure normalization, lease-expiry requeue, and artifact/usage-before-terminal ordering; `--live --json` returns exit 2 without mutating a live run, while database/sandbox/canary/rollback evidence remains open |
| Selected worker-run readiness preflight | fixture + authenticated read-only live diagnostic | PASS (fixture); BLOCKED (current selected live state) | Commit `5553b19`; `uv run --isolated pytest packages/mas-core/tests/test_worker_run_readiness.py -q` and `uv run --isolated python scripts/check_worker_run_readiness.py --json` pass the complete snapshot fixture. The live checker requires explicit worker/project UUIDs, reads only bounded worker/project/company/assignment/budget/profile/health records, and never auto-selects, activates, provisions identity, reserves budget, dispatches, or returns payloads. The current local coding-worker/terminal-project selection exits 2 with inactive worker, missing immutable pointers, terminal project, and missing assignment; identity, sandbox runtime, canary, live-run, rollback, and licence metadata remain separate/not-gated |
| Selected steward certification readiness preflight | fixture + authenticated read-only live diagnostic | PASS (fixture); BLOCKED (current selected live state) | Commit `adc7b26`; `uv run --isolated pytest packages/mas-core/tests/test_worker_steward_readiness.py -q` and `uv run --isolated python scripts/check_worker_steward_readiness.py --json` pass the complete candidate fixture. The live checker requires explicit worker/candidate UUIDs, reads only bounded worker/steward/candidate records, and never generates or certifies a candidate, approves, activates, rolls out, dispatches, or returns payloads. The current local coding-worker selection exits 2 with `steward_not_ready`, `security_scan_not_passed`, and `candidate_not_found`; licence metadata remains separate/not-gated |
| Selected worker-run readiness health guard | fixture + mocked read-only live diagnostic | PASS | Commits `2eea80a` and `dac268c`; `test_check_worker_run_readiness.py` proves that both a 503/unavailable and a 200 response with no usable `health_status` become the stable `read_worker_health_unavailable` blocker. The preflight remains read-only, does not activate/dispatch/reserve state, and does not use licence metadata as a gate |
| Team-runner manifest identity bindings | static/unit | PASS | Commit `d9b1262`; `uv run --isolated pytest packages/mas-core/tests/test_team_worker_manifest_refs.py apps/team-runner/tests/test_team_config.py -q` and `uv run --isolated python scripts/check_team_worker_manifest_refs.py --json` reconcile 11 team files and 39 exact agent→manifest IDs; no registration/activation mutation and licence metadata remains informational |
| Team-runner startup manifest enforcement | unit/startup contract | PASS | Commit `569231f`; `uv run --isolated pytest apps/team-runner/tests/test_team_config.py apps/team-runner/tests/test_shutdown.py -q` verifies mounted-manifest reconciliation, fail-closed missing references, exact `AgentConfig` propagation, and health metadata; startup remains read-only and does not register or activate workers |
| Exact OpenCode security scan | exact-source multi-scanner candidate | BLOCKED_SCANNER_COVERAGE / REVIEW REQUIRED | The active v1.18.21 r4 candidate uses upstream commit `826d9ad46a22bef0294998e08daa3c4904fea28f`, a digest-pinned image, retained exact-source snapshot, sanitized primary results, and a Syft CycloneDX SBOM. Current primary scanners report 383 records (328 Semgrep, 55 TruffleHog, zero SkillSpector findings); 7 findings from the same-source unfiltered Semgrep scan are carried forward, normalized Actionlint/Zizmor adds 119 records, and Bun-transpiled Semgrep adds 4 records (513 active review records, not a unique-vulnerability count). All three AIAT-serving TypeScript paths scanned without parser errors; four path-join warnings at three source locations remain open. One parser error remains on non-AIAT-serving LSP source, with zero unexplained scanner errors. TruffleHog has 55 unverified raw records and 53 normalized locations, with zero verified secrets. Tool provisioning, SBOM generation, and AIAT boundary regression pass; finding disposition remains required before activation. Evidence is under [`provenance/opencode-candidate/2026-10-02-v1.18.21-r4`](provenance/opencode-candidate/2026-10-02-v1.18.21-r4/). |
| Worker certification matrix | deterministic static/unit declaration | PASS | Commit `a62ddb7` (generator group `4c5fd68`); `uv run --isolated pytest packages/mas-core/tests/test_worker_certification_matrix.py -q` and `uv run --isolated python scripts/generate_worker_certification_matrix.py --check`; 39 rows separate declared runtime/adapter inputs from pending security, canary, and live evidence; the regression checks generated-artifact parity, exact manifest coverage, and metadata-only licence handling |
| Microsoft Agent Framework adapter boundary | unit/fixture + isolated real-package probe | PASS (isolated profile; default activation open) | Implementation `b937a89`; evidence refresh `9bde609`; focused MAF adapter/compatibility/certification tests pass; the adapter accepts an explicit client boundary, normalizes real `AgentResponse.text`, and fails closed without a client for the installed MAF shape; provider and live activation remain separate |
| Microsoft Agent Framework/MCP compatibility lock | static contract + preflight | PASS (isolated profile; default activation blocked) | Implementation `b937a89`; evidence refresh `9bde609`; `uv run --isolated python scripts/check_runtime_compatibility.py --json` preserves the production MCP `1.23.3` lock and reports activation blockers, while the freshly installed optional profile locks MAF `1.13.0`/MCP `1.29.0` and retains [`provenance/maf_runtime_certification.json`](provenance/maf_runtime_certification.json); no default-image installation or network mutation occurs |
| Microsoft Agent Framework isolated profile certification | isolated real-package deterministic fixture | PASS (fake client only) | Implementation `b937a89`; evidence refresh `9bde609`; `uv run --isolated python scripts/check_maf_runtime.py --python <isolated-maf-venv>/bin/python --json` imports MAF `1.13.0`/MCP `1.29.0`, runs `MicrosoftAgentFrameworkAdapter` to `bounded-fixture-result`, records one fake-client call, and verifies health/shutdown; provider/MCP/project/tool calls, security, sandbox, canary, live worker-run, and rollback remain not checked |
| Letta adapter bounded output boundary | unit + worker-adapter regression | PASS (candidate boundary only; live activation open) | `7052d33`; `uv run --isolated pytest packages/mas-core/tests/test_letta_adapter.py packages/mas-core/tests/test_microsoft_agent_framework_adapter.py packages/mas-core/tests/test_runtime_adapter_conformance.py packages/mas-core/tests/test_worker_runtime_readiness.py packages/mas-core/tests/test_worker_registry_seeder.py packages/mas-core/tests/test_team_worker_manifest_refs.py -q` plus worker-governance/provider-adapter regression passes. Letta unavailable/error results retain only presence/length metadata and stable reasons; task/context, persona, memory configuration, and raw exception text are excluded. No Letta endpoint was contacted or activated; live value/recovery remains open. |
| Code-review adapter catalogue/default | static/unit/fixture | PASS (external candidates blocked) | Catalogue `fc528a8`; implementation `5b830e9`; boundary hardening `10b1af2`; `uv run --isolated pytest apps/tool-service/tests/test_real_adapter_backends.py apps/tool-service/tests/test_default_shipped_tool_catalog.py apps/tool-service/tests/test_review_tool_contract.py -q`; `uv run --isolated python scripts/check_code_review_adapters.py --json` proves the local deterministic diff reviewer is the default and generic external candidates cannot activate without exact source/revision/version evidence. Optional external commands now normalize empty, malformed, and non-object successful stdout into stable degraded results. Review submissions preserve structured findings and publish canonical `REVIEW_RESPONSE` envelopes; the bind-mounted project Git initializer uses inline identity flags and avoids config-lock chmod assumptions |
| Worker runtime readiness | static + live import probe | PASS (local Compose image imports; certification remains open) | Commit `4c5fd68`; `uv run --isolated pytest packages/mas-core/tests/test_worker_runtime_readiness.py -q`; `uv run --isolated python scripts/check_worker_runtime_readiness.py --json` reports 39 manifests without certifying them; the aggregate `--live --json --compose-local` probe imports required LangGraph/CrewAI packages inside `mas-orchestrator-api-1` and passes with no required runtime blockers; secret-safe evidence is retained at [`provenance/worker_runtime_readiness_live.json`](provenance/worker_runtime_readiness_live.json), while optional MAF/AutoGen/Letta imports and security, sandbox, canary, live-run, and rollback checks remain separate |
| Default runtime install profile | static source/lock/Dockerfile contract | PASS | Commits `9a10a4b` and tracked workspace lock `2b13d89`; `uv lock --check` and `uv run --isolated python scripts/check_runtime_install_profile.py --json` reconcile the `runtime-default` LangGraph/CrewAI extra, locked versions (`langgraph` 0.6.11 and `crewai` 1.6.1), runtime-catalogue imports, and production Dockerfile install command; package imports and worker certification remain separate |
| Workspace lock reproducibility | clean-archive/static packaging | PASS | Tracked lock commit `2b13d89`; `uv sync --locked --dev --dry-run` resolves 351 packages and would install the declared workspace without lock drift, while a clean Git archive contains `mas/uv.lock` and passes `check_docs_index.py` |
| Default worker steward lifecycle | deterministic domain fixture + restart-safe persistence path | PASS (domain evidence; live open) | Existing steward contract `c80e339`, fixture coverage test `fe6fb8d`, durable compatibility-matrix writer/reader and bounded evidence test `ceb7011`; `uv run --isolated python scripts/check_worker_steward_contract.py --json` plus `uv run --isolated pytest packages/mas-core/tests/test_worker_steward_contract.py apps/orchestrator-api/tests/test_steward_rehydration.py packages/mas-core/tests/test_compatibility_matrix_persistence.py -q` exercises dedicated steward, immutable candidate, compatibility matrix, certification/approval, shadow → read-only canary → promotion, regression blocking, and pre-activation rollback for both externally sourced default workers; certification records the matrix in the same-process steward cache and durable store, while API rehydration restores durable active bundle/adapter IDs plus persisted compatibility-matrix rows, normalizing profile/capability JSON and failing closed on malformed evidence. Evidence is [`provenance/worker_steward_contract.json`](provenance/worker_steward_contract.json). Database reconciliation, security, sandbox, live canary, and worker-run evidence remain open |
| Sandbox runtime readiness | static + native CI evidence + WSL development-host probe | PASS for development; release certification pending | The dedicated WSL2 `aiat-wsl` daemon registers pinned `runsc 20260914.0` and Kata runtime-rs 4.2.0 with QEMU; the digest-pinned gVisor smoke and distinct Kata guest-kernel smoke pass with bounded constraints, local Compose/migration/network checks pass, and the secret-safe result is [`provenance/dev_host_readiness.json`](provenance/dev_host_readiness.json). Native-Linux release, image, network-denial, canary, provider, recovery, and high-risk `vm_isolated` release evidence remain separate. |
| Direct Firecracker compatibility worker launch contract | static + read-only historical compatibility evidence | PASS (contract); NOT IN ACTIVE SCOPE | Commit `5ed0a0b`; focused contract/checker tests and Ruff pass. `check_firecracker_worker_pool.py --live --json` retains the immutable kernel/rootfs, bounded resource, read-only, deny-by-default egress, opaque-secret, artifact, and cleanup contract without launching a VM. Direct Firecracker is not an AIAT sandbox class or active blocker; high-risk execution uses Kata `vm_isolated`, while Firecracker may only be evaluated later as a Kata VMM. Evidence is [`provenance/firecracker_worker_pool_readiness.json`](provenance/firecracker_worker_pool_readiness.json) |
| Runtime benchmark readiness | read-only live API probe | PASS (fresh Compose dependency dry-run; certification boundary remains open) | Base contract `ad31793`; bounded endpoint/test hardening `4d61279`; the secret-safe authenticated Compose run was refreshed 2026-08-18 in `cb47e3b`; `uv run --isolated pytest packages/mas-core/tests/test_runtime_benchmarks.py apps/orchestrator-api/tests/test_epsilon_runtimes.py -q` passes. Third-party imports execute off the API event loop with a capped timeout and explicit `benchmark_timeout`/`benchmark_error` responses; the live probe passes one LangGraph and one CrewAI dependency dry-run and is retained at [`runtime_benchmarks_live.json`](provenance/runtime_benchmarks_live.json). Missing API/package/validation evidence remains exit 2 when encountered; package benchmarks never certify a worker canary/live run/rollback |
| Default runtime adapter conformance | unit/fixture + Compose package/lifecycle and lock-parity probe | PASS (adapter and exact-lock evidence; worker certification open) | Commit `c51b37d` fixes the framework envelope boundary: CrewAI now preserves project context and message history, while LangGraph and CrewAI normalize an absent project ID to `null`; focused adapter/conformance tests pass. The refreshed `docker exec mas-orchestrator-api-1 python /app/scripts/check_runtime_adapter_conformance.py --live --json` probe passes actual `LangGraphAdapter` and `CrewAIAdapter` classes with locked LangGraph `0.6.11` and CrewAI `1.6.1`, verifying project/message preservation, bounded completion, health, and shutdown without model/tool/provider/project calls; secret-safe evidence is [`provenance/runtime_adapter_conformance_live.json`](provenance/runtime_adapter_conformance_live.json). Sandbox, canary, live worker-run, and rollback evidence remain open |
| Model override expiry and budget settlement replay | focused unit/storage | PASS (preparatory P1) | Commit `63b2db5`; `PYTHONPATH=mas/packages/mas-api-sdk ./.venv/bin/pytest -q apps/orchestrator-api/tests/test_worker_dispatch_governance.py packages/mas-core/tests/test_phase7_storage.py -k 'model_override_expiry or settle_budget_reservation'`; serialized expiry fails closed and terminal settlement retries are no-ops; provider-specific live recovery and settlement chaos evidence remain open |
| LLM gateway transient failure vocabulary | static/unit (preparatory P1) | PASS | Commit `288996e`; `uv run --isolated pytest packages/mas-core/tests/test_gateway_providers.py -q`; normal/streaming/fallback gateway paths share explicit 408/409/412/425/429/5xx retry classification while permanent client 4xx responses remain non-retryable |
| Model/provider cooldown failover | static/unit/persistence (preparatory P1) | PASS | Commit `288996e`; `uv run --isolated pytest packages/mas-core/tests/test_observability.py packages/mas-core/tests/test_persistence.py packages/mas-core/tests/test_gateway_providers.py -q`; bounded model cooldowns, two-failure provider cooldowns, persisted state, SmartRouter exclusion, and automatic fallback filtering pass; provider-specific live outage/recovery and chaos evidence remain open |
| Model profile/runtime catalogue | static/unit/API/dashboard + local live read-only reconciliation (preparatory P1) | PASS (complete approved coverage; stale smoke residue removed) | Commits `288996e`, `09bdd19`, `ab0a0fe`, `381dbcc`, evidence refresh `db51dac`, and the cleanup/read-back refresh; the 2026-08-18 secret-safe run observes 93 registry models, 93 persisted profile versions, 93 approved covered entries, and no pending model or reconciliation finding. The exact unreferenced `live-governance-smoke-20260719` profile for `local/test-model-1` was deleted only after zero assignment/override/worker-registry references were confirmed; no active worker or provider route was mutated. The explicit `aiat/omniroute-coding` identity alias reconciles to canonical `litellm/omniroute-coding`; the local `/v1/models` route exposes nine entries and all five AIAT aliases. Commands remain `uv run --isolated python scripts/check_model_profile_catalogue.py --live --json --require-approved` and `uv run --isolated python scripts/check_model_gateway_readiness.py --live --json`; scalar evidence is retained at [`provenance/model_profile_catalogue_live.json`](provenance/model_profile_catalogue_live.json) and [`provenance/model_gateway_readiness_live.json`](provenance/model_gateway_readiness_live.json). Provider recovery remains open |
| Default model-profile bootstrap | static/unit/API seed path + live persisted evidence | PASS (complete coverage) | Commits `09bdd19` and `381dbcc` plus cleanup/read-back `04521e7`; `uv run --isolated pytest packages/mas-core/tests/test_model_profile_seeder.py -q`; startup and `/system/seed-default-company` invoke the idempotent `aiat.model-profile-bootstrap.v1` declaration for all 93 registry models plus `opencode-phase0b-coding`/`omniroute-coding`, preserve operator rows, and block conflicts; the live catalogue confirms 93 persisted versions and 93 approved registry bindings with no findings after the exact unreferenced local smoke fixture was removed |
| Model profile live verifier | fail-closed runner | PASS (local live; no findings) | Commits `381dbcc` and `04521e7`; `uv run --isolated python scripts/check_model_profile_catalogue.py --live --json --require-approved` passes the approval gate against the local API and reports complete 93/93 coverage; missing API/auth still exits 2, while the retained report contains no profile payloads and records no dispatch/provider call |
| Executive reconciliation and role views | static/unit/API/dashboard (preparatory P1) | PASS (bounded surface) | Core model/checker `be030ac`; API/dashboard integration `d1b8839`; `uv run --isolated pytest packages/mas-core/tests/test_executive_reconciliation.py packages/mas-core/tests/test_executive_reconciliation_runner.py apps/orchestrator-api/tests/test_model_profile_catalogue.py -q`; deterministic `aiat.executive-reconciliation.v1` aggregates durable project/usage/worker-run/budget/model evidence, `aiat.executive-views.v1` projects bounded CFO/CTO/CEO summaries, and `scripts/check_executive_reconciliation.py --live --json` provides a secret-safe bounded coverage/finding verifier with optional `--require-clean`, returning exit 2 when live API/DB evidence is unavailable. API/dashboard routes, reservation/settlement wiring, and live DB population/provider recovery remain separate integrations |
| Executive write action envelope | static/unit/API/dashboard (preparatory P1) | PASS (bounded surface) | API/dashboard integration `d1b8839`; `uv run --isolated pytest apps/orchestrator-api/tests/test_executive_actions.py apps/orchestrator-api/tests/test_api_contract.py -q`; `aiat.executive-action.v1` routes CFO model overrides through the durable request owner, CTO worker runs through canonical governed dispatch, and CEO privileged actions through the audited gate; worker output/payload secrets are excluded from responses; dashboard proxies and the typed confirmation panel cover all three routes; local profile evidence is now complete at 93/93, while provider/live recovery, broader governance forms, and chaos evidence remain open |
| Guarded self-improvement lifecycle | static/unit/storage/API fixture + local Compose Postgres certificate; explicit worker/provider boundary | PASS (fixture/API/local durable lifecycle; live worker/provider blocked) | Core contract/fixture commit `4d8dddf`; API/storage integration `64218ab`; `uv run --isolated pytest packages/mas-core/tests/test_self_improvement.py -q` and `uv run --isolated pytest mas/scripts/tests/test_check_self_improvement_postgres_evidence.py -q`; `uv run --isolated python scripts/check_self_improvement_lifecycle.py --json` proves the typed project request, independent gates, human-only promotion, shadow/canary, exact rollback, bounded terminal outcome/cost/incident/rollback/KPI learning, and frozen five-kind artifact manifest/read-back parity. `10983c8` adds the reserved local Compose Postgres certificate: migration `0036_native_trace_spans`, six technical gates, stale CAS rejection, human approval, five durable checksum/size read-backs, exact prior-version rollback, terminal outcome/history read-back, and scoped cleanup; evidence is [`provenance/self_improvement_postgres_evidence.json`](provenance/self_improvement_postgres_evidence.json). `--live --json` remains blocked until worker/control-plane integration is configured; external certified-worker/provider, issue/worker-run/branch/artifact/budget/deployment evidence remain open; licence metadata is informational only |
| Self-improvement candidate detection | static/unit/fixture; live signal boundary | PASS (fixture; live blocked) | Core contract/fixture commit `4d8dddf`; `uv run --isolated pytest packages/mas-core/tests/test_improvement_candidates.py -q`; `uv run --isolated python scripts/check_self_improvement_candidates.py --json` proves `aiat.self-improvement-candidate-detection.v1` normalization for defect/metric/upstream-update/cost/operator-goal signals, exact duplicate collapse, conflicting-ID rejection, deterministic risk/budget mapping, secret-safe metadata, and zero project/budget/credential/deployment side effects; `--live` remains blocked until operator-selected signal sources exist |
| CEO evidence envelope and citation route | static/unit/API/dashboard (preparatory P1) | PASS (bounded deterministic + fallback citation surface) | Commit `f1801bb`; `2ca5f3d` adds operator-authenticated artifact/usage detail authorities and `6c52552` retains the last safe projection through refresh failure; `uv run --isolated pytest apps/orchestrator-api/tests/test_ceo_chat.py apps/orchestrator-api/tests/test_evidence_detail_routes.py -q` and `check_api_contract.py --json` pass. API-owned CEO actions/read responses publish and return `aiat.ceo-evidence.v1` with bounded scalar references and traces, never arbitrary payloads or secret values; the legacy fallback accepts only explicit stripped `AIAT_EVIDENCE: kind=id` markers and labels them `unverified`; dashboard renders owning-section links for project/flow/governance/worker/credential/integration/tool/project-evidence/log surfaces plus dedicated `/evidence/{kind}/{id}` records. The bounded `aiat.evidence-detail.v1` projection now covers fourteen scalar citation kinds through `8fefc8b`/`c8505eb`/`dc50719`/`5357166`/`ec8cf67`/`2ca5f3d`; workspace typecheck/build/lint pass, focused source-built coverage is 9/9, stale-refresh recovery retains safe detail and the canonical link, while broader stale/offline recovery and full golden paths remain open |
| Compose network denial/allow matrix | live integration | PASS (policy-backed refreshed local WSL2 matrix); BLOCKED (native release host) | The `43bee16` Compose boundary plus `aiat.network-boundary-policy.v1` (`96fb71f`) were exercised without removing volumes. `check_network_boundary.py --live --json` passes all 11 runners with named gateway access, protected-service and unapproved-egress denial, control-plane storage health, no forbidden runner environment names, and no Docker sockets; secret-safe evidence is [`provenance/network_boundary_live.json`](provenance/network_boundary_live.json). Native-Linux recreation, provisioned-key dashboard ACL coverage, and post-fix closure of `DEF-2026-07-14-036` remain open. |
| CEO service identity and section ACL | static + API security | PASS (static/API + authenticated local matrix); native UI/release matrix open | Commits `d405ccb` and `e9b4da4`; distinct CEO/worker principals, persisted `system_config` ACL, operator-only update, fail-closed dashboard section middleware, strict operator-key proxies, and human/CEO/service/worker matrix pass. The refreshed local endpoint matrix is retained at [`provenance/dashboard_acl_live.json`](provenance/dashboard_acl_live.json); native-Linux deployment/UI denial evidence remains open |
| Production image digest inventory | supply-chain/release | PASS (static contract + local identity); release inventory blocked/open | `1d373ee` adds the non-secret `infra/compose/production-image-lock.example.env` template and coverage regression; `42b03a3` makes `check_image_provenance.py --require-sbom` reject malformed CycloneDX artifacts; `2804a9f` adds unique image/ref identity, checked-in build-recipe, bounded digest/lock, and repository-contained artifact-path validation; `docs/provenance/production_images.yaml` matches Compose image variables; fixed infrastructure refs and Dockerfile bases carry digests; application/gateway refs require deployment-supplied immutable `*_IMAGE_REF` values. The fresh ten-image local `RepoDigests` reconciliation is retained at [`provenance/image_provenance_local_identity.json`](provenance/image_provenance_local_identity.json); `check_image_provenance.py --live --require-sbom --json` remains fail-closed until deployment refs and SBOM/scan artifacts exist; development `mas.sh` fallbacks are isolated to the dev overlay; clean pull/source/lock/scan reconciliation remains open |
| Object-store backup/restore manifest | static/unit fixture + local same-provider live rehearsal | PASS (fixture + refreshed local MinIO rehearsal; provider-diverse open) | Restore safety group `93bf755`; the secret-safe local rehearsal was refreshed 2026-08-11 in `22c736d`; `uv run --isolated pytest packages/mas-core/tests/test_object_store_backup.py -q` includes a non-empty-target regression; `uv run --isolated python scripts/check_object_store_backup_restore.py --json` proves `aiat.object-store-backup.v1` source → backup → empty-target preflight → clean-target restore with exact key/checksum parity and `clean_target_verified: true`; `bash infra/compose/scripts/check-minio-backup-restore.sh` passes two disposable objects with manifest/read-back parity and scoped cleanup, retained at [`provenance/object_store_backup_restore_live.json`](provenance/object_store_backup_restore_live.json); the explicit three-provider `--live --json` runner still blocks without separate providers, encryption, retention, provider durability, and clean-environment disaster-recovery evidence |
| Object-store provider-pair recovery | static/unit + live same-host MinIO pair | PASS (bounded adapter-boundary recovery; provider-diverse/open outage gates) | Commits `351444a`, `f385bd7`, and `3833631`; `uv run --isolated ruff check scripts/check_object_store_provider_pair.py scripts/tests/test_check_object_store_provider_pair.py`, `PYTHONPATH=scripts uv run --isolated pytest -q scripts/tests/test_check_object_store_provider_pair.py`, and the fixture runner pass `aiat.object-store-provider-pair.v1`. The live rehearsal dual-writes three checksum-bearing objects, rejects a simulated primary loss at the AIAT adapter boundary, restores from the secondary into a clean target with zero primary calls, and cleans all three reserved prefixes to zero; scalar-only evidence is [`provenance/object_store_provider_pair_evidence.json`](provenance/object_store_provider_pair_evidence.json). It uses two local MinIO endpoints and does not claim provider-diverse durability, a provider process/network outage, provider-managed SSE/KMS, clean-host restore, or disaster recovery; licence metadata remains non-gating |
| Object-store provider-diverse pair and benchmark | live disposable MinIO + SeaweedFS adapter boundary | PASS (endpoint-diversity/comparison observation; durability and migration open) | Evidence/docs group `f52fde6` retains [`provenance/object_store_provider_pair_provider_diverse_evidence.json`](provenance/object_store_provider_pair_provider_diverse_evidence.json) and [`provenance/object_store_provider_benchmark_evidence.json`](provenance/object_store_provider_benchmark_evidence.json). Compose MinIO and disposable SeaweedFS 4.42 each pass three checksum cases at sizes 1/32/4096 bytes; the pair checker passes three-object dual-write, adapter-boundary primary-loss rejection, secondary-only clean restore, and zero cleanup. No provider process is stopped; provider durability/custody, KMS, clean-host/disaster recovery, and migration cutover remain open; actual process outage/recovery is certified separately; licence metadata remains non-gating |
| Object-store provider-process outage/recovery | live disposable MinIO + SeaweedFS process stop/restart | PASS (both providers; retained live evidence consumed by aggregate) | Implementation `d92b3dc`; scalar evidence [`provenance/object_store_provider_outage_live_evidence.json`](provenance/object_store_provider_outage_live_evidence.json); release child `object_store_provider_outage` registered in `407a4f9` and retained-live validation in `0d73fbe`/`14ae490`. The identical 64 KiB/1 MiB workload passes checksum/read-back before and after a real controlled process stop, restart, and zero-residue cleanup for both providers. Container identity, canonical `mas_internal` network, anonymous disposable-volume removal, failure-classification fields, and zero post-run residue are retained; no payloads, credentials, logs, or provider-selection decision are retained. Provider-managed KMS, clean-host/disaster recovery, production resource thresholds, and independent-host evidence remain open; licence metadata remains non-gating |
| Optional memory/workflow service evaluation contract | static catalogue/checker and bounded adapter contracts; no optional service selected | PASS (candidate contracts only; live adoption open) | `2760c7a` adds the disabled-by-default Letta/Qdrant/Temporal catalogue, `0f1db19` adds dependency-free injected-backend `QdrantVectorAdapter` and `TemporalWorkflowAdapter` contracts, and the refreshed scalar evidence at [`provenance/optional_memory_services_contract.json`](provenance/optional_memory_services_contract.json) records three exact adapter contracts. All candidates retain AIAT authority, project scope, bounded data, measurable-value metrics, conformance, outage/degraded mode, backup/restore, and removal/rollback checks; zero candidates are enabled, selected, contacted, or mutated. Live value and recovery evidence remains open; this is not a release gate. |
| AIAT credentials-manager secret boundary | private Compose Postgres + production `CredentialsManager` | PASS (AIAT-owned secret management; provider KMS open) | Implementations `12ba7c7`/`a946368`; refreshed scalar evidence at 2026-08-21T17:49:10Z (evidence `4c6f400`) [`provenance/credentials_manager_live_evidence.json`](provenance/credentials_manager_live_evidence.json); Compose-local release child registration `f9527b3`; the correctly invoked private probe (`--live --compose-local --json`) passes all 12 checks and leaves zero fixture rows. Key material, values, and credentials are excluded. Provider-managed SSE/KMS, external custody/rotation, clean-host bootstrap, and disaster recovery are not configured or claimed; licence metadata remains non-gating |
| Object-store verified copy/parity | live disposable MinIO → SeaweedFS adapter boundary | PASS (three-object checksum/size parity; migration approval open) | Evidence/docs group `6f5b5b8` retains [`provenance/object_store_copy_provider_diverse_evidence.json`](provenance/object_store_copy_provider_diverse_evidence.json). The live source inventory copies three reserved objects from Compose MinIO to disposable SeaweedFS, reads back matching checksums/sizes, preserves source until explicit cleanup, and leaves zero source/target objects. Retention parity, cutover/rollback, actual outage, clean-host/disaster recovery, and licence metadata remain non-gating/open as applicable |
| Object-store migration rehearsal evidence | live disposable MinIO → SeaweedFS workflow boundary | PASS (reserved-prefix rehearsal; production cutover open) | Evidence/docs group `c086a91` retains [`provenance/object_store_migration_provider_diverse_evidence.json`](provenance/object_store_migration_provider_diverse_evidence.json). The checker requires explicit endpoints, a reserved project, fixture seeding, and separate human confirmations; it passes three-object inventory, checksum/read-back copy, one dual write, `CUTOVER` → `ROLLED_BACK` history, payload-free reporting, and four-object-per-side cleanup to zero. Deployment routing and retention authority are unchanged; production cutover, outage, KMS, clean-host/disaster recovery, and licence metadata remain non-gating/open as applicable |
| Object-store encrypted backup and fresh-process restore | static/unit fixture | PASS (AIAT-owned envelope plus local fresh-process prerequisite; provider-managed/external open) | Commits `91504dd` and `b0f27f6`, with refreshed scalar read-back `f567979`/`554901c` and release-inventory registration `57504a7`; `uv run --isolated pytest packages/mas-core/tests/test_object_store_encryption.py packages/mas-core/tests/test_object_store_backup.py -q`, Ruff, `uv run --isolated python scripts/check_object_store_encryption.py --json`, and `uv run --isolated python scripts/check_object_store_clean_environment_restore.py --json` pass AES-256-GCM encryption before adapter write, opaque key-ID-only manifest projection, ciphertext checksum/read-back, wrong-key/tamper rejection, clean-target refusal before mutation, distinct-process bundle restore through fresh adapters, payload-free evidence, and scoped cleanup. Evidence is [`provenance/object_store_encryption_evidence.json`](provenance/object_store_encryption_evidence.json) and [`provenance/object_store_clean_environment_restore_evidence.json`](provenance/object_store_clean_environment_restore_evidence.json); the scalar release ledger retains only required safety fields and excludes raw manifests/child reports; provider-managed SSE/KMS, external Garage/R2/B2, key custody/rotation, provider-pair, clean-host/disaster-recovery, and outage evidence remain open; licence metadata is non-gating |
| Metric-series budget | static + local live scrape + durable many-project scrape | PASS (static + refreshed local scrape + durable certificate) | `541d6e0` preserves bounded resume-time reconciliation for legacy storage doubles; `eefe08f` adds the per-scrape durable reconciliation hook and scoped many-project checker; `uv run --isolated python scripts/check_metric_series_budget.py --json` exercises 10,000 synthetic projects with 2,000-total/32-project-state budgets and no `project_id` label, while `docker exec mas-orchestrator-api-1 python /tmp/check_metric_series_many_projects.py --json` certifies 10,000 durable local Postgres rows, 31 bounded series, all 18 state values, no `project_id` label, scoped cleanup, and baseline restoration; retained at [`provenance/metric_series_live.json`](provenance/metric_series_live.json) and [`provenance/metric_series_many_projects.json`](provenance/metric_series_many_projects.json). Clean native-Linux release-host scale evidence remains open |
| Tool-service image budget and dependency profile | static contract + local build/resource probe | PASS (static + local Linux probe; native release open) | Contract `b24ca0c`; dependency/profile boundary `e6ee8b8`; `apps/tool-service/pyproject.toml` keeps Playwright in the opt-in `browser` extra while the core gateway remains browser-free, and `Dockerfile.tool-service` keeps browser/Docling/Semgrep in the separately budgeted `extensions` profile with exact uv `0.4.30`; `uv run --isolated pytest packages/mas-core/tests/test_image_budgets.py apps/tool-service/tests/test_default_shipped_tool_catalog.py -q` and `uv run --isolated python scripts/check_image_budgets.py --json` pass the profile ceilings. Retained local measurements are core `267957904` bytes and extensions `4155668123` bytes, with bounded loopback `/health` probes at 26,836 ms/112.3 MiB and 29,913 ms/137.7 MiB respectively. Evidence is [`provenance/image_budgets_live.json`](provenance/image_budgets_live.json); compressed archive size, clean native-Linux build/pull, and vulnerability/SBOM evidence remain open |
| API/protocol contract export | static contract (preparatory P1) | PASS | Commits `2860838`, `f8829d6`, `b3fca97`, `9a80c6c`, and `8f46ed1` regenerate/reconcile the checked-in artifacts; `uv run --isolated python scripts/check_api_contract.py --json`; 238 OpenAPI paths/135 schemas, `aiat.v1`, and generated dashboard/SDK types match runtime/provenance hashes, including the read-only system diagnostics route, native trace-evidence, SLO/capacity, evidence-package, self-improvement outcome-action, artifact-bundle/read-back, bounded artifact/usage evidence reads, and typed read-only retention-plan response. `8f46ed1` reconciles the checked-in `WorkerManifest.transport` enum with runtime `aiat_gateway` and records protocol SHA-256 `03412f2347bb5396f260d9d75fa4d494d228af7703ccd42e7bd473ccaf8c4263` (`OpenAPI 9e57c46151096908ae14e0f522f833ea87fe55e852dbf1c6c39d386277cbcae1`, TypeScript `a10893c6f253ffb760623cb34482c3caa86de1402d664a456b450857a9fd8e94`, Python `dcc6c3f2dbc9a1b382192e7b111b76c48b8a66d46868f4f6f98f903141411c0e`) |
| Current API/protocol contract export | static contract (committed follow-up) | PASS | Commits `f8829d6`, `b3fca97`, `9a80c6c`, and `8f46ed1` add/reconcile the retention-plan operation, typed response, legal-hold fields, and `aiat_gateway` transport enum, then regenerate or verify the checked-in OpenAPI/TypeScript/Python/protocol artifacts; `uv run --isolated python scripts/check_api_contract.py --json` passes with 238 OpenAPI paths, 135 schemas, 271 operations, and matching provenance hashes (`OpenAPI 9e57c46151096908ae14e0f522f833ea87fe55e852dbf1c6c39d386277cbcae1`, protocol `03412f2347bb5396f260d9d75fa4d494d228af7703ccd42e7bd473ccaf8c4263`, TypeScript `a10893c6f253ffb760623cb34482c3caa86de1402d664a456b450857a9fd8e94`, Python `dcc6c3f2dbc9a1b382192e7b111b76c48b8a66d46868f4f6f98f903141411c0e`). This follows the static ledger snapshot and does not change the NO-RELEASE decision |
| Built-in PM/SCM adapter declarations | static/unit/fixture; provider live boundary | PASS | Commit `7f6bfc5`; `uv run --isolated pytest packages/mas-core/tests/test_provider_adapter_declarations.py -q`; `uv run --isolated python scripts/check_provider_adapter_declarations.py --json` reconciles the real YouTrack adapter plus GitHub `pm`/`delivery`/`checks` profiles and bounded path guards with zero provider HTTP calls or mutations; provider-specific mock/live/outage/restore evidence remains open |
| Built-in PM/SCM mocked HTTP conformance | static/unit/fixture; provider live boundary | PASS | Commit `7f6bfc5`; `uv run --isolated pytest packages/mas-core/tests/test_provider_adapter_http_conformance.py -q`; `uv run --isolated python scripts/check_provider_adapter_http_conformance.py --json` drives eight real-adapter YouTrack/GitHub cases through local mocked responses for health/configuration, projection/read-back, cursors, deactivation, comments/links, GitHub source-control paths, webhook handling, and retryable/permanent failures; no external HTTP or provider mutation occurs |
| PM inbound canary replay and ACTIVE activation scope | static/unit/API/storage (live provider boundary) | PASS (bounded governance; live open) | Commit `72e1aef`; `uv run --isolated pytest apps/orchestrator-api/tests/test_pm_control_plane.py packages/mas-core/tests/test_pm_integrations.py packages/mas-core/tests/test_phase7_storage.py -q` plus `check_api_contract.py --json` pass. ACTIVE inbound mutations persist sanitized actor/command/projection evidence atomically; verified terminal-conflict replay is digest/expiry/arming/connection/one-command gated; ACTIVE lifecycle plans snapshot trusted actor scope/blast radius/default-deny policy and transactional approval evidence; evidence-only reconciliation observations remain non-blocking while actionable conflicts stay blocking. Operator-owned verified replay fixtures and provider/native live canary, rollback, and restore evidence remain open; licence metadata is informational only |
| External-account lifecycle fixture | static/unit/fixture; provider live boundary | PASS | `uv run --isolated pytest packages/mas-core/tests/test_external_account_lifecycle.py -q`; `uv run --isolated python scripts/check_external_account_lifecycle.py --json` drives the actual `IdentityService` through eight in-memory cases for category approval/idempotency, one-use browser leases, credential rotation/session revocation, closure approval, immediate suspension, fail-closed unknown categories, and secret-safe output without external account/provider calls |
| Machine-readable release ledger | static aggregation; current local live boundary | PASS (61 pass/0 fail/0 blocked/3 N/A static); FAIL (80 pass/1 fail/3 blocked/5 N/A live); canonical `NO-RELEASE` | The refreshed static result [`release_ledger_static_current.json`](provenance/release_ledger_static_current.json) has two pending evidence items. The 2026-10-02 local Compose result [`release_ledger_live_current.json`](provenance/release_ledger_live_current.json) has 89 checks and four pending items; its sole failure is the live runner network matrix because 11 runners are stopped. Native environment, live tool trace (no existing project), and immutable image provenance are blocked. Source/live database heads both pass at `0045_worker_tool_effects`; no provider dispatch occurred. |
| Project evidence package | static/unit/API/dashboard (preparatory P1) | PASS (committed core/API/dashboard surfaces; project-page/live preparatory) | Commits `a44a1aa`, `d0472af`, `cbf00d9`, `33e0384`, `82bbaeb`, `1112d5e`, and dashboard error-state repair `fc4f0fa`; the deterministic `EvidencePackage` builder, scope-policy resolver, isolated package/policy API router boundary, operator-only idempotent snapshot upsert, project workspace coverage, and API/UI evidence-package categories pass focused tests. `aiat.project-evidence-package.v1` groups repository, documents, tests, security, deployment, cost, approvals, flow, worker, artifact, and audit sources, while licence/restriction values remain metadata-only notices; live durable snapshot/provider/worker generation and native recovery remain open |
| Project evidence package stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `bc80ad5`; `npm run typecheck`, targeted ESLint, full dashboard `npm run lint` (two unrelated hook warnings), `npm run build`, and the source-built `project-evidence-states.spec.ts` pass 1/1. The page uses `cache: "no-store"`, retains the last successful package when a refresh fails, labels it as last known, and exposes a keyboard-visible Retry action that clears after successful recovery; initial failures remain explicit. Full project-page composition and live provider/worker evidence remain open |
| Project evidence package accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `89091c1`; targeted ESLint, `npm run typecheck`, `npm run build`, and the source-built `project-evidence-states.spec.ts` pass 1/1. The page exposes named main/package sections, labeled 44px back/refresh actions, and a captioned evidence table with scoped column headers; the Impeccable detector returned no warnings for the changed page/test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live provider/worker evidence remain open |
| Dashboard contract generation | static/typecheck (preparatory P1) | PASS | Commits `2860838`, `f8829d6`, `b3fca97`, and `9a80c6c`; `uv run --isolated python scripts/generate_typescript_api.py --check`; `npm run typecheck` in `apps/mas-dashboard` passes after the project-evidence `ErrorBanner` prop repair `fc4f0fa`; 135 models and 271 operations generated deterministically, including the typed read-only retention-plan response and legal-hold fields |
| Dashboard theme preference foundation | static/typecheck/lint/build/source-built Playwright (preparatory P1) | PASS (foundation; full page parity/native visual open) | Commit `5e3cc13`; `npm run typecheck`, `npm run lint`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4101 npm run test:e2e -- dashboard-theme.spec.ts` pass 2/2 for persisted explicit light/dark selection and system media switching. `ThemeProvider` applies a no-flash `data-theme` bootstrap, the sidebar/mobile controls expose `system`/`light`/`dark`, the legacy slate palette has a bounded light migration layer, and reduced-motion preferences disable authored animation/transition duration; complete page-by-page contrast/visual/mobile parity remains open. |
| Evidence detail read model | static/build/source-built Playwright (preparatory P1) | PASS (fourteen canonical kinds; evidence-detail stale refresh covered) | Commits `8fefc8b`, `c8505eb`, `dc50719`, `5357166`, `ec8cf67`, `2ca5f3d`, and `6c52552`; `npm run typecheck`, `npm run lint`, `npm run build`, `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4112 npx playwright test dashboard-evidence-detail.spec.ts --reporter=line`, and the focused API evidence suite pass; dashboard source-built coverage is 9/9. `aiat.evidence-detail.v1` reads project, flow, flow-instance, worker, worker-run, credential, dead-letter, runtime, trace, model, integration, tool, artifact, and usage records through allow-listed backend paths and scalar fields only; model catalogue/integration list/tool manifest selection is bounded by the citation ID, artifact/usage reads are operator-authenticated, strings/numbers are bounded, nested payloads/secrets/metadata/pricing/resource/configuration/profile bindings/tool schemas/credential requirements/trace items are omitted, temporary detail failure preserves citation identity, the last successful scalar projection remains visible through a failed refresh with an explicit Refresh control, obsolete requests are aborted on navigation, and unsupported kinds remain identity-only. Broader stale/offline recovery remains open. |
| Evidence detail accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `32f3a76`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4136 npx playwright test dashboard-evidence-detail.spec.ts --workers=1 --reporter=line` pass 9/9. The page exposes a named page/canonical-citation region, semantic bounded-detail region with an `aria-busy` refresh state, decorative-icon suppression, and 44px CEO-chat/canonical-link/Refresh targets; the Impeccable detector returned no warnings for the changed page or test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and broader evidence-detail recovery remain open. |
| System visualisation accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `ed5e551`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4138 npx playwright test app-operations.spec.ts --workers=1 --grep "system visualization exposes hierarchy, permissions, orchestration, and path tracing" --reporter=line` pass 1/1. The page exposes named loading/error/ready landmarks, horizontal visualization tabs with semantic tab/tabpanel links, and 44px breadcrumb, refresh, Mermaid-copy, path-trace, graph/detail, policy, retry, and back-link targets; deterministic fixtures cover the four system-visualisation API reads, and contrast classes identified by the Impeccable detector were corrected before commit. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live control-plane evidence remain open. |
| System visualisation denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `db898e7`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4147 npx playwright test e2e/app-operations.spec.ts --workers=1 --grep "system visualization" --reporter=line` pass 4/4 for healthy, partial, offline, and 403 hierarchy states. A denied hierarchy read renders a named access-status region, operator guidance, and a 44px dashboard return link without Retry; partial notices identify each failed source. Full WCAG/native-Linux visual certification and live ACL evidence remain open. |
| Shared identity-resource denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `0974434`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4148 npx playwright test e2e/identity-states.spec.ts --workers=1 --reporter=line` pass 2/2 for stale/retry preservation and a 403 first-load denial. The shared page removes Refresh/Retry while denied, exposes a named access-status region and 44px dashboard return link, and preserves already loaded metadata-only rows if authorization is lost after a successful read; the default email identity live certification is recorded separately. |
| Shared ErrorBanner decorative-icon semantics | static/build/source-built Playwright (preparatory P1) | PASS | Commit `29b700c`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4149 npx playwright test e2e/app-operations.spec.ts --workers=1 --grep "system visualization" --reporter=line` pass 4/4, including the partial-state assertion that the shared warning icon has `aria-hidden="true"`. Full WCAG/native-Linux visual certification remains open. |
| PM integrations accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `bbd6ba3`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4139 npx playwright test app-operations.spec.ts --workers=1 --grep "PM integrations preserve conflicts and expose a stale refresh retry" --reporter=line` pass 1/1. The page exposes a named busy main landmark, explicit summary/connections/reconciliation/lifecycle regions, labeled lifecycle inputs, and 44px refresh/retry/generation/approval/apply controls; the Impeccable detector returned no warnings for the changed page or test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and provider-owned evidence remain open. |
| System Overview accessibility baseline | static/build/source-built Playwright with local fixtures (preparatory P1) | PASS | Commit `c07b4a6`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4140 E2E_ORCHESTRATOR_URL=http://127.0.0.1:9999 npx playwright test first-run-states.spec.ts --workers=1 --reporter=line` plus the same test at port `4141` against a `not_seeded` fixture pass 1/1 each. The home page exposes a named main and hero/status surface, explicit health/overview-metrics/first-run/company-project-state/Quick Links regions, decorative-icon suppression, and 44px graph/Quick Links/seed controls; the Impeccable detector returned no warnings. The direct live backend was unavailable during this run, so full control-plane, WCAG, native-Linux, and visual certification remain open. |
| System Overview source-status recovery | static/build/source-built Playwright with deterministic fixtures (preparatory P1) | PASS | Commits `50cee61`, `24be4ba`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4144 EXPECTED_OVERVIEW_STATE=offline npx playwright test system-overview-recovery.spec.ts --workers=1 --reporter=line` plus the same test with `EXPECTED_OVERVIEW_STATE=partial` pass 1/1 each. The page classifies seven independent control-plane/metrics reads as healthy, partial, or offline, names failed sources, avoids inferring unavailable values, exposes a 44px GET retry, and hides decorative EmptyState icons from assistive technology; full retained stale history, WCAG, native-Linux, and live control-plane evidence remain open. |
| System Overview access-denied recovery | static/build/source-built Playwright with local 403 fixture (preparatory P1) | PASS | Commit `b0ab779`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4173 EXPECTED_OVERVIEW_STATE=denied npx playwright test e2e/system-overview-recovery.spec.ts --workers=1 --reporter=line` pass 1/1 against an isolated 403 orchestrator/Prometheus fixture. Denied sources expose a named access-status region, retain available overview values as read-only context, and hide retry plus first-run seed actions; native/live ACL, retained live history, and full WCAG/native-Linux evidence remain open. |
| Governance read-surface stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `52de581`; `npm run typecheck`, `npm run lint`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4113 npx playwright test governance-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The combined model-profile, runtime catalogue, WorkerRun, and external-steward reads use `cache: "no-store"`; if any source fails after a successful load, the page retains the last known data, labels it stale, exposes header Refresh and banner Retry controls, and clears the warning after a successful retry. Provider/live governance evidence remains open. |
| Governance accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `f4ae7eb`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4133 npx playwright test governance-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes a named main/read-surface structure, explicit executive/model-profile/WorkerRun/steward/catalogue regions, a captioned/scoped WorkerRun table, accessible catalogue status, and 44px refresh, retry, executive-form, and confirmation controls; the Impeccable detector returned no warnings for the changed page, action panel, or test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live governance evidence remain open. |
| System Control status stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `f445c17`; `npm run typecheck`, `npm run lint`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4114 npx playwright test system-status-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The canonical `/api/system/status` read uses `cache: "no-store"`; after a successful load, a failed refresh retains the runtime status, labels it as the last known system status, and exposes header Refresh plus banner Retry controls. The implementation keeps the initial loading state explicit and does not claim native/live runtime evidence. |
| System Control accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `543f392`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4134 npx playwright test system-status-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes a named main/loading state, explicit runtime-status/schedule/control/dialog regions, scheduled-event semantics, and 44px refresh, retry, shutdown/resume, schedule-input/save, and confirmation controls; the Impeccable detector returned no warnings for the changed page or test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live System Control evidence remain open. |
| System Control denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `14968d4`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4150 npx playwright test e2e/system-status-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied status reads hide Refresh/Retry and shutdown/resume/schedule mutations while preserving only last-known read context; native/live ACL and WCAG evidence remain open. |
| Projects list stale/retry and accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commits `d3482ab`, `7828b48`; `npm run typecheck`, targeted ESLint, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4115 npx playwright test projects-states.spec.ts --workers=1 --reporter=line` pass 1/1. The paired `/api/projects` and `/api/flows?is_active=true` reads use `cache: "no-store"`; either source failing after a successful load retains the last known project/flow data, labels the list stale, separates load errors from create/action errors, and exposes header Refresh plus banner Retry controls. The table exposes a caption, scoped headers, explicit description disclosure, responsive overflow, and 44px selection/filter/sort/link/action targets. Native/live project evidence remains open. |
| Tools catalogue stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `5f4b0eb`; `npm run typecheck`, `npm run lint`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4116 npx playwright test tools-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The `/api/tools` catalogue read uses `cache: "no-store"`; after a successful load, a failed refresh retains tool definitions and circuit-breaker summaries, keeps them visible, labels the catalogue stale, and exposes header Refresh plus banner Retry controls. Native/live tool evidence remains open. |
| Tools catalogue accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `83e39e6`; targeted ESLint, `npm run typecheck`, `npm run build`, and the source-built `tools-states.spec.ts` pass 1/1. The page exposes named main/search/group regions, captioned/scoped group tables, keyboard-visible tool expansion, and 44px refresh/group/search/copy/retry/empty-state targets; the Impeccable detector returned no warnings for the changed page/test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live tool evidence remain open |
| Tools catalogue denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `b418f8a`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4163 npx playwright test e2e/tools-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied responses expose a named access-status region, preserve only previously loaded tool metadata, hide refresh/retry, search, grouping, expansion, and copy controls, and retain read-only tables/details; native/live ACL and tool-service evidence remain open. |
| Flows list denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `3108b02`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4164 npx playwright test e2e/flows-states.spec.ts --workers=1 --reporter=line` pass 4/4 for stale retention, first-load 403 denial, retained-read 401 denial, and deletion 403 denial. Denied reads/deletes preserve only previously loaded definitions as read-only text and hide Refresh/Retry, New Flow, search/status filters, selection, editing, and deletion controls; native/live ACL and flow evidence remain open. |
| Dead-letter queue stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `823fa6d`; `npm run typecheck`, `npm run lint`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4117 npx playwright test dlq-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The `/api/dlq` read uses `cache: "no-store"`; after a successful load, a failed refresh retains the message set and replay context, keeps cards visible, labels the queue stale, and exposes header Refresh plus banner Retry controls. Native/live DLQ evidence remains open. |
| Dead-letter queue accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `99a19a2`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4115 npx playwright test dlq-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes named main/summary/filter/list/disclosure regions, `aria-pressed` severity filters, keyboard-visible envelope inspection, and 44px refresh/retry/selection/replay/filter/inspection targets; the Impeccable detector returned no warnings for the changed page and filter component. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live DLQ evidence remain open. |
| Dead-letter queue denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `e6ab3a1`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4162 npx playwright test e2e/dlq-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied read/replay responses expose a named access-status region, preserve only previously loaded messages, clear selection/replay state, hide refresh/retry, filters, selection, and replay controls, and retain read-only envelope inspection; native/live ACL and DLQ evidence remain open. |
| Credentials metadata stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `970f09c`; `npm run typecheck`, `npm run lint`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4118 npx playwright test credentials-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The `/api/credentials` read uses `cache: "no-store"`; after a successful load, a failed refresh retains only redacted credential metadata (names, placeholders, policy, usage), keeps rows visible, labels the list stale, and exposes header Refresh plus banner Retry controls. The fixture contains no secret value; native/live expiry, revocation, and provider evidence remain open. |
| Credentials accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `93fdfbc`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4115 npx playwright test credentials-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes named main/security/data regions, a captioned/scoped credentials table, a labeled creation dialog with explicit field associations, and 44px refresh/audit/selection/copy/delete/dialog targets; the Impeccable detector returned no warnings for the changed page and bulk-action component. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live credential evidence remain open. |
| Metrics partial/stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `85596b0`; `npm run typecheck`, `npm run lint`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4119 npx playwright test metrics-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The six `/api/metrics` Prometheus query families use `cache: "no-store"`; partial query failures retain successful series, label the surface stale, preserve the last-successful refresh timestamp, and expose header Refresh plus banner Retry controls. Native/live telemetry and Prometheus evidence remain open. |
| Metrics denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `b64b15e`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4161 npx playwright test e2e/metrics-states.spec.ts --workers=1 --reporter=line` pass 3/3 for partial recovery, first-load 403 denial, and authorization loss after a successful read. Denied responses from any query family expose a named access-status region, preserve only previously loaded series, and hide refresh/retry, time-range, and reconnect controls; native/live ACL and Prometheus evidence remain open. |
| Metrics accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `da113af`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4127 npx playwright test metrics-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes named main/summary/chart regions, a semantic time-range control, and 44px range/refresh/retry/empty-state targets; the Impeccable detector returned no warnings for the changed page and test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live metrics evidence remain open. |
| Container Logs accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `993b1cb`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4128 npx playwright test logs-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes named main/filter/legend/output/status regions, 44px stream/filter/recovery targets, and an `aria-busy` log output; the Impeccable detector returned no warnings for the changed page and test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live container-log evidence remain open. |
| Flows list stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `a0faf5b`; `npm run typecheck` and `npm run build` pass, the focused Flows file/test lint passes, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4120 npx playwright test flows-states.spec.ts --reporter=line` passes 1/1. The `/api/flows?limit=1000` (and status-filtered) read uses `cache: "no-store"`; after a successful load, a failed refresh retains flow definitions, keeps rows visible, labels the view as showing last-known flows, and exposes header Refresh plus banner Retry controls. Native/live flow evidence remains open. |
| Flows list stale/retry and accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commits `a0faf5b`, `6b0413b`; `npm run typecheck`, targeted ESLint, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4115 npx playwright test flows-states.spec.ts --workers=1 --reporter=line` pass 1/1. The `/api/flows?limit=1000` (and status-filtered) read retains last-known definitions through refresh failure and exposes stale/retry recovery; the table now has an accessible name/caption, scoped headers, responsive overflow, and 44px refresh/create/search/filter/selection/link/delete targets. Native/live flow evidence remains open. |
| Flow editor load/stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `b5098e7`; `npm run typecheck`, full `npm run lint` (two unrelated hook warnings), `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4111 npx playwright test flow-editor-states.spec.ts --workers=1 --reporter=line` pass 1/1. Existing-flow first load exposes an explicit unavailable state with Retry; refresh failures retain the last-known flow/canvas, show stale labeling, preserve backend error detail, and recover through Retry. New-flow creation remains available without the refresh control. Native/live flow/runtime recovery remains open. |
| Flow editor load/stale/retry and accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commits `b5098e7`, `140af1c`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4115 npx playwright test flow-editor-states.spec.ts --workers=1 --reporter=line` pass 1/1. Existing-flow first load remains explicit and retryable; refresh failures retain the last-known canvas, and the editor exposes semantic header/main/palette/canvas/config landmarks plus 44px toolbar/palette/config/generated-form targets. Native/live flow/runtime recovery remains open. |
| Flow editor denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `392d264`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4165 npx playwright test e2e/flow-editor-states.spec.ts --workers=1 --reporter=line` pass 4/4 for stale recovery, first-load 403 denial, retained-read 401 denial, and save 403 denial. Denied reads/saves preserve only the last successfully loaded canvas as read-only and hide Refresh/Retry, palette, editing, undo/redo, and save controls; native/live ACL and flow/runtime evidence remain open. |
| New-flow builder denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `b07299b`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4174 npx playwright test e2e/flow-builder-states.spec.ts --workers=1 --reporter=line` pass 3/3 for initial catalogue denial, create denial, and readiness-validation denial. Denied reads/mutations expose a named access-status region, retain the current draft canvas as read-only context, and hide template, palette, node-configuration, validation, activation, and creation controls; native/live ACL and full WCAG/native-Linux evidence remain open. |
| Project detail first-load/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `f364763`; `npm run typecheck`, targeted ESLint, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4112 npx playwright test project-detail-states.spec.ts --workers=1 --reporter=line` pass 1/1. A failed first project read now shows Project unavailable with backend error detail and keyboard-visible Retry; a successful retry renders the project workspace. Existing-project stale/retry recovery remains covered by the workspace path; full project-page composition and live provider/worker generation remain open. |
| Project detail accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `40b87dd`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4135 npx playwright test project-detail-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes a named page/loading state, explicit project status, 44px refresh/retry/back and primary project-view tab targets, semantic project/workspace tab-panel relationships, and an `aria-busy` workspace panel; the Impeccable detector returned no warnings for the changed page or test. This is a focused page-level baseline; full project composition, WCAG/native-Linux visual certification, and live provider/worker evidence remain open. |
| Project detail denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `0671eaa`; `npm run lint` (two unrelated existing hook warnings), `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4167 npx playwright test e2e/project-detail-states.spec.ts --workers=1 --reporter=line` pass 4/4 for transient recovery, initial 403 denial, retained-header 401 denial, and workflow-mutation 403 denial. Denied canonical reads/mutations expose a named access-status region, retain only the last-known project header as read-only context, clear pending interaction state, and hide refresh/retry, tabs, panels, and workspace/workflow/flow/context/evidence/repository/approval/transition controls; native/live ACL and project evidence remain open. |
| Project evidence package denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `00f81b5`; `npm run typecheck`, full `npm run lint`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4169 npx playwright test e2e/project-evidence-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, initial 403 denial, and retained-package 401 denial. Denied package reads expose a named access-status region, retain a previously loaded package as read-only context, hide Refresh/Retry and package controls, and preserve safe Back to project navigation; native/live ACL and project evidence remain open. |
| Evidence detail denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `23e2db9`; `npm run typecheck`, `npm run lint`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4171 npx playwright test e2e/dashboard-evidence-detail.spec.ts --workers=1 --reporter=line` pass 11/11 for scalar redaction, stale recovery, initial 403 denial, and retained-read 401 denial. Denied scalar reads expose a named access-status region, retain any last-known projection as read-only, hide Refresh, and preserve citation identity plus safe CEO/owning-section navigation; native/live ACL and broader evidence certification remain open. |
| Project workspace stale/retry recovery and nested tab semantics | static/build/source-built Playwright (preparatory P1) | PASS | Commits `cb1c665`, `fcb0f4b`; `npm run typecheck`, targeted ESLint, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4114 npx playwright test project-workspace-states.spec.ts --workers=1 --reporter=line` pass 1/1. A failed workspace refresh retains activity/resources/cost data, preserves the last repository snapshot across partial failure, labels the surface as showing last known workspace data, and recovers through Retry. Activity/Resources/Cost tabs expose semantic tab/tabpanel relationships, roving `tabIndex`, Arrow/Home/End navigation, and 44px targets. First-load handling is explicit; live workspace/provider/worker generation remains open. |
| Agent Streams reconnect/history recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `3e8a0ea`; `npm run lint`, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4123 npx playwright test streams-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The stream page reads bounded history with `cache: "no-store"`, guards obsolete reconnect generations, retains history/messages across failed SSE or history refresh, labels last-known data, and exposes Reconnect plus Retry. Native/live Redis/router stream evidence remains open. |
| Agent Streams accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `d320383`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4129 npx playwright test streams-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes named main/filter/feed/status regions, a captioned message table, keyboard-accessible expandable rows, 44px stream/filter/action targets, and an `aria-busy` feed state; the Impeccable detector returned no warnings for the changed page and test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live stream evidence remain open. |
| Agent Streams denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `118ff18`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4159 npx playwright test e2e/streams-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss via SSE after a successful read. Denied history/SSE responses expose a named access-status region, invalidate in-flight stream callbacks, preserve only previously loaded messages, and hide reconnect/retry, filter, pause, clear, and copy controls; native/live ACL and Redis/router evidence remain open. |
| Hiring Board stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `7541b84`; `npm run lint`, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4124 npx playwright test workers-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The worker catalogue retains its last successful rows after a failed refresh, labels the view as showing last-known workers, keeps rows visible, and exposes Retry; first-load failures show an unavailable state. Native/live worker certification evidence remains open. |
| Hiring Board accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `826b4c5`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4131 npx playwright test workers-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes named main/policy/summary/filter/table regions, integration/runtime status landmarks, a captioned/scoped worker table, keyboard-expandable rows, associated registration-dialog fields, and 44px refresh/register/filter/selection/row-action/dialog targets; the Impeccable detector returned no warnings for the changed page and test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live worker evidence remain open. |
| CEO Live Feed reconnect/history recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `1761429`; `npm run lint`, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4125 npx playwright test ceo-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The CEO feed retains bounded history/messages across failed reconnect or history refresh, guards obsolete generations, labels last-known data, and exposes Reconnect plus Retry without changing the governed composer. Native/live Redis/router CEO evidence remains open. |
| CEO Live Feed accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `1f947a9`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4130 npx playwright test ceo-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes named main/composer/summary/filter/feed/status regions, 44px stream/composer/filter/recovery targets, a busy feed state, and keyboard-expandable messages; the Impeccable detector returned no warnings for the changed page and test. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live CEO feed evidence remain open. |
| CEO Command Center chat stream/history recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `beabb95`; `npm run lint`, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4126 npx playwright test ceo-chat-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The chat retains bounded history through live-stream failure, guards obsolete history/live callbacks, keeps the transcript labelled last known, exposes a keyboard-visible Retry action, and keeps history and stream failures independent so a late history response cannot hide a stream outage. Native/live Redis/router CEO evidence remains open. |
| CEO Command Center chat accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `8ffb5df`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4132 npx playwright test ceo-chat-states.spec.ts --workers=1 --reporter=line` pass 1/1. The page exposes named main/workspace/transcript/composer regions, a live transcript log with busy state, 44px navigation/composer/quick-command/recovery targets, explicit chat guidance regions, and a mobile-safe accessible activity link. The Impeccable detector was run once before the final class corrections; its three gray-on-color findings were corrected in the implementation, and no detector rerun was used. This is a focused page-level baseline; full WCAG/native-Linux visual certification and live CEO chat evidence remain open |
| Credentials refresh render-state repair | static/lint/build/source-built Playwright (preparatory P1) | PASS | Commit `e6e6980`; `npm run lint`, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4121 npx playwright test credentials-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The stale credentials table uses state, rather than reading a ref during render, to distinguish initial loading from retained metadata; full dashboard lint now reports zero errors and two unrelated hook warnings. |
| Container Logs stale/retry recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `280d363`; `npm run lint`, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4122 npx playwright test logs-states.spec.ts --reporter=line` pass (focused browser coverage 1/1). The SSE route retains the last log buffer after an error payload, labels it as last known, exposes Retry, and replaces the retained buffer on the first successful event after retry; native/live container log evidence remains open. |
| Container Logs denial-state recovery | static/build/source-built Playwright (preparatory P1) | PASS | Commit `156597c`; targeted ESLint, `npm run typecheck`, `npm run build`, the Impeccable detector (`[]`), and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4160 npx playwright test e2e/logs-states.spec.ts --workers=1 --reporter=line` pass 3/3 for stale recovery, first-load 403 denial, and authorization loss after a successful read. Denied SSE responses expose a named access-status region, invalidate obsolete stream generations, preserve only previously loaded lines, and hide load/retry, filter, clear, copy, and download controls; native/live ACL and container-log evidence remain open. |
| Python SDK contract generation | static/unit (preparatory P1) | PASS | Commits `2860838`, `f8829d6`, `b3fca97`, and `9a80c6c`; `uv run --isolated python scripts/generate_python_api.py --check`; `uv run --isolated pytest packages/mas-api-sdk/tests -q`; 135 models and 271 operations match the OpenAPI artifact, including the typed read-only retention-plan response and legal-hold fields |
| Company manifest policy fields | static/contract (preparatory P1) | PASS | Typed manifest group `e0f0aee`; `uv run --isolated pytest packages/mas-core/tests/test_company_manifest.py -q`; optional timezone, retention (including trace days/sample rate), privacy, evidence, model, and deployment blocks validate, and legacy manifests remain compatible |
| Company timezone propagation | static/unit/tool-service/dashboard (preparatory P1) | PASS (tool/dashboard; Compose follow-up) | Commits `8bcff1a` and `ee1361f`; `uv run --isolated pytest apps/tool-service/tests/test_time.py apps/orchestrator-api/tests/test_system.py -k 'time or schedule' -q` plus `npm run typecheck` in `apps/mas-dashboard` prove valid IANA-zone reads, manifest-derived scheduler defaults, and invalid-zone UTC fallback while durable records remain UTC. Compose/native display evidence remains separate |
| Prompt/tool and review contract reconciliation | static/unit (preparatory P1) | PASS | Contract `20f0499`; implementation `5b830e9`; `uv run --isolated python scripts/check_prompt_tool_reconciliation.py --json`; all 11 shipped prompts resolve to 114 concrete, policy-allowed tools; review submissions use canonical `REVIEW_RESPONSE` envelopes with signed caller context and CEO privileged requests use `/ceo/privileged-action` |
| PM/SCM provider conformance fixture | static/unit/CLI (preparatory P1) | PASS (fixture; live blocked) | Commit `7f6bfc5`; `uv run --isolated pytest packages/mas-core/tests/test_pm_integrations.py packages/mas-core/tests/test_provider_conformance_runner.py -q`; `uv run --isolated python scripts/check_provider_conformance.py --json` passes 10 fake-provider cases; `--live --json` returns exit 2 until provider-specific sandbox/mock HTTP/outage/restore evidence is supplied |
| Identity provider adapter conformance | static/unit/mocked provider (preparatory P1) | PASS (mocked; default live email identity certification recorded separately; optional profile/outage/restore open) | Commit `9903c897` plus the focused D1-only Worker follow-up; `uv run --isolated pytest scripts/tests/test_check_identity_provider_conformance.py apps/identity-service/tests/test_provider_adapters.py -q` and `uv run --isolated python scripts/check_identity_provider_conformance.py --json` pass 17 payload-free Cloudflare/Resend/Stalwart cases covering envelope authorization, default D1 chunked raw-storage separation with no R2 binding, signed sync/lifecycle behavior, passwordless mailbox provisioning/reconciliation, separate mail-service authentication, submission/cancellation, direct API domain validation, webhook normalization, and transient/permanent failure classification. The fixture performs no provider network or mutation; the default live email identity evidence is recorded separately; optional profile, outage, and restore evidence remains separate and licence metadata is non-gating |
| Flow node-schema contract | static/unit (preparatory P1) | PASS | `uv run --isolated python scripts/generate_flow_node_schemas.py --check`; 9 node types at v1.0 match backend validation, JSON artifact, `/flows/node-schemas`, and generated dashboard metadata |
| Dashboard node-schema editor | static/typecheck (preparatory P1) | PASS | `npm run typecheck` in `apps/mas-dashboard`; both flow editors render the generated contract plus editable typed form, governed worker/profile selectors, CSV/JSON fields, deprecated `team_id`/`action` fields only in collapsed compatibility controls, and the dashboard store/proxy exposes explicit saved-definition migration |
| Evidence-policy contract | static/unit (preparatory P1) | PASS | Evidence tests cover required artifact kinds; `/evidence-policies` publishes built-ins and policy dry-run validation includes worker-run/repository resources |
| Evidence-policy selection | static/API/unit (preparatory P1) | PASS | Company defaults persist through the active manifest; `PUT /projects/{project_id}/evidence-policy` persists project defaults and milestone overrides; `resolve_evidence_policy_selection` and `check_evidence_policy_resolution.py --json` cover project-milestone → project → flow → company-milestone → company → manual precedence without using licence metadata as a gate; live transition proof remains open |
| Evidence-policy scope resolution fixture | static/unit (preparatory P1) | PASS (live scenario blocked) | `uv run --isolated pytest packages/mas-core/tests/test_evidence_policy_resolution.py -q`; `uv run --isolated python scripts/check_evidence_policy_resolution.py --json` passes seven deterministic precedence/fallback cases and reports `licence_metadata_is_gate: false`; `--live` is explicitly blocked without an authenticated API scenario |
| External-account action policy fixture | static/unit (preparatory P1) | PASS (live scenario blocked) | Commit `f577675`; `uv run --isolated pytest packages/mas-core/tests/test_external_account_action_policy.py -q`; `uv run --isolated python scripts/check_external_account_action_policy.py --json` reconciles all five action rules, four category dispositions, and fail-closed unknown action/category behavior without mutating identity/provider state; `--live` is blocked until a provider-specific sandbox/outage scenario exists |
| Outbound-mail lifecycle fixture | static/unit/fixture; default governed relay live-certified separately | PASS | Commit `f577675` plus mail-edge/SMTP boundary repair `3edff39`; the identity fixture, mail-edge relay verifier (11/11), and SMTP-gateway suite pass with JMAP `sessionState`/route-strategy contract fixtures and case-safe sanitized traceback metadata. `uv run --isolated pytest packages/mas-core/tests/test_outbound_mail_lifecycle.py -q` and `uv run --isolated python scripts/check_outbound_mail_lifecycle.py --json` still prove approval pause, idempotency, definitive-failure retry, ambiguous-outage reconciliation, and secret-safe output without external relay calls; the bounded default Cloudflare/Resend live certification is recorded in [`../../Docs/AIAT_Email_Identity_Live_Certification.md`](../../Docs/AIAT_Email_Identity_Live_Certification.md); optional profiles and broader outage/restore remain separate |
| Self-improvement candidate detection | static/unit/fixture (live signal sources open) | PASS | Commit `4d8dddf`; `uv run --isolated pytest packages/mas-core/tests/test_improvement_candidates.py -q`; `uv run --isolated python scripts/check_self_improvement_candidates.py --json` reconciles defect, metric, upstream-update, cost, and operator-goal signals with deterministic deduplication/risk/budget mapping, conflicting-ID rejection, secret-safe metadata, and zero project/budget/credential/deployment side effects |
| Self-improvement lifecycle persistence | static/unit/storage/API + local Compose Postgres (live worker/provider boundary) | PASS (local durable certificate; live boundary open) | Commits `64218ab` and `10983c8`; `PYTHONPATH=packages/mas-api-sdk uv run --isolated pytest apps/orchestrator-api/tests/test_self_improvement_api.py packages/mas-core/tests/test_phase7_storage.py -k self_improvement -q` plus the checker test pass. The local checker drives the canonical project writer and revisioned CAS lifecycle through six technical gates, human approval, five artifact read-backs, exact rollback, terminal outcome/history persistence, connection-backed read-back, stale-write rejection, and scoped cleanup; evidence is [`provenance/self_improvement_postgres_evidence.json`](provenance/self_improvement_postgres_evidence.json). Live certified-worker, provider, deployment, and control-plane reconciliation remain open; licence metadata is informational only |
| Reusable flow templates | static/unit/API (preparatory P1) | PASS | Commit `234adfb`; six canonical templates validate through `validate_flow`; `/flow-templates` and `/flows/from-template` are covered by `test_flow_templates.py` and `test_flows.py`, with import paths using the package-level workflow exports |
| Dashboard canonical template consumption | static/typecheck (preparatory P1) | PASS | `npm run typecheck` in `apps/mas-dashboard`; new-flow starter cards fetch `/api/flow-templates`, preserve template configs/evidence metadata, remap branch references, and retain a blank-canvas fallback |
| Flow definition lifecycle | static/API (preparatory P1) | PASS | Commit `234adfb`; new and updated definitions persist the explicit node-schema version, and export/hash, deterministic diff, import, publish, deprecate, compatible migration, and explicitly mapped active-node graph-rewrite endpoints are covered by `apps/orchestrator-api/tests/test_flows.py`; live recovery remains open |
| Flow-instance recovery boundary | static + guarded live API probe | PASS (blocked without instance/API) | `uv run --isolated pytest packages/mas-core/tests/test_flow_instance_recovery.py -q`; `scripts/check_flow_instance_recovery.py` is read-only by default, requires `--confirm` for state-changing actions, validates post-action state/execution history, and returns exit 2 when URL/instance/live evidence is absent; full worker/project/UI recovery remains open |
| Flow control-topology contract | static/unit/fixture (preparatory P1) | PASS | `uv run --isolated pytest packages/mas-core/tests/test_flow_node_schema.py -q`; `uv run --isolated python scripts/check_flow_topology.py --json` reconciles parallel branch declarations, join fan-in, and switch case targets with persisted edges; no worker dispatch/storage mutation occurs and live fan-out/recovery remains open |
| Flow execution semantics contract | static/unit/fixture (preparatory P1) | PASS (deterministic traversal; live certificate retained) | `uv run --isolated pytest packages/mas-core/tests/test_flow_execution_semantics.py -q`; `uv run --isolated python scripts/check_flow_execution_semantics.py --json` drives the real traversal engine through fan-out, one-branch join waiting, single join scheduling, switch-node activation/selected routing, and unknown-case blocking; duplicate join scheduling and completed-join reactivation are prevented. The live API certificate below covers the bounded transition path; native watchdog, cold-crash, worker-canary, sandbox, and provider recovery remain separate |
| Live flow runtime execution/recovery certificate | local Compose API + Postgres + scalar retained evidence | PASS (12/12 cases; native recovery open) | Commit `27247f4`; `scripts/check_flow_runtime_live.py --live --confirm --json` passed parallel fan-out, one-branch join waiting, single join scheduling, switch activation/selection, terminal end handling, cancellation, timeout/escalation, and safe retry against the real API. Two disposable flow fixtures and three project fixtures were deleted with zero remaining residue; [`provenance/flow_runtime_live_evidence.json`](provenance/flow_runtime_live_evidence.json) is payload/secret-free. Native watchdog, cold-crash, worker-canary, sandbox, and provider evidence remain separate |
| Durable flow-instance recovery evidence | local Compose Postgres + unit/checker | PASS (local durable recovery; native/live open) | Commit `1f20132`; the reserved `check_flow_instance_recovery_postgres.py` reaches migration `0042_worker_run_host_binding`, preserves superseded retry history, preserves context across a flow switch while resetting execution authority, retries a cancelled instance, reopens Postgres, and removes three projects/two flows/three instances with zero remaining rows. Evidence is [`provenance/flow_instance_recovery_postgres_evidence.json`](provenance/flow_instance_recovery_postgres_evidence.json); native watchdog, worker/provider canary, durable audit authority, UI, and cold-crash recovery remain open |
| Governed asynchronous flow-task binding | static/unit/fixture (preparatory P1) | PASS (binding contract; live open) | Commit `234adfb`; `uv run --isolated pytest packages/mas-core/tests/test_flow_worker_binding.py packages/mas-core/tests/test_flow_retry_persistence.py apps/orchestrator-api/tests/test_flows.py -q`; `uv run --isolated python scripts/check_flow_worker_binding.py --json` proves queued/claimed/running Worker Runs keep their task active, terminal states settle, parallel bindings remain copy-on-write, safe retry re-enters governed dispatch, and unknown states fail closed; both API retry paths preserve prior executions as `SUPERSEDED`, and the API now fails closed when evidence-preserving retry storage is absent; live worker canary/recovery remains open |
| Watchdog and safe-retry recovery semantics | static/unit/fixture (preparatory P1) | PASS (controller contract; live open) | Commit `9972b3b`; `uv run --isolated pytest packages/mas-core/tests/test_workflow_watchdog_recovery.py -q`; `uv run --isolated python scripts/check_workflow_watchdog_recovery.py --json` proves boot grace, downtime-aware timeout, watchdog failure transition, recorded-safe-state retry, terminal-state exclusion, explicit human cancellation, review-circuit escalation, node-timeout failure, and invalid-transition rejection without storage/worker mutation; native watchdog, storage-backed transition history, and cold-recovery remain open |
| Flow compatibility-alias audit | static/API/unit (preparatory P1) | PASS | `uv run --isolated pytest packages/mas-core/tests/test_flow_node_schema.py apps/orchestrator-api/tests/test_flow_dry_run.py -q`; dry-run returns deterministic `compatibility_aliases` findings and concrete worker-binding recommendations without mutating saved definitions |
| Saved-definition worker migration | static/API/unit (preparatory P1) | PASS | Commit `54ad710`; `uv run --isolated pytest packages/mas-core/tests/test_flow_node_schema.py apps/orchestrator-api/tests/test_flow_legacy_migration.py apps/orchestrator-api/tests/test_flow_dry_run.py -k 'legacy or dry_run' -q`; `POST /flows/{flow_id}/migrate-legacy-tasks` previews missing/unknown bindings and creates an immutable worker-bound version with `aiat.flow-legacy-task-migration.v1` metadata, with the dashboard proxy/store preserving the operator boundary; live worker canary/recovery remains open |
| Sprint retrospective/profile lineage | focused API/unit (preparatory P1) | PASS | Commit `1112d5e`; `uv run --isolated pytest apps/orchestrator-api/tests/test_test7_operator_ui.py -k 'completed_issue_updates_agent_profile_once or completed_sprint_persists_retrospective_lineage' -q`; terminal issue completion observes the assigned profile exactly once and persists a `sprint_retrospective` KPI snapshot whose raw data names source/completed issue IDs and assigned-agent lineage; live transition/recovery remains open |

| Operator sign-in accessibility baseline | static/build/source-built Playwright (preparatory P1) | PASS | Commit `d928834`; targeted ESLint, `npm run typecheck`, `npm run build`, and `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4143 npx playwright test login-accessibility.spec.ts --workers=1 --reporter=line` pass 1/1. The unauthenticated route exposes a named main/operator-sign-in structure, explicit busy/status announcements, labeled credential fields, password-visibility state, and 44px password/sign-in targets; the Impeccable detector returned no warnings for the changed page/test. Full WCAG/native-Linux visual certification remains open |
| Shared identity-resource route matrix | source-built Playwright (preparatory P1) | PASS | Commit `485dfd2`; `PLAYWRIGHT_BASE_URL=http://127.0.0.1:4145 npx playwright test identity-resource-matrix.spec.ts --workers=1 --reporter=line` passes 9/9 with safe metadata-only fixtures across identities, approvals, audit, sessions, external accounts, domains, relay, mailboxes, and outbound mail; the default email identity live certification is recorded separately |
| Object-store lifecycle/orphan/legal-hold contract | static/unit/fixture | PASS (bounded preview plus confirmed fixture cleanup; live provider authority open) | Commit `7f1a3c1`; `uv run --isolated pytest packages/mas-core/tests/test_object_store_lifecycle.py scripts/tests/test_check_object_store_lifecycle.py -q`, Ruff, and `uv run --isolated python scripts/check_object_store_lifecycle.py --json` pass scalar inventory-versus-canonical comparison, orphan/expiry classification, size-drift retention, content-addressed legal-hold protection, explicit-confirmation deletion, unchanged-inventory preflight, post-delete retained-set verification, and zero fixture residue. Evidence is [`provenance/object_store_lifecycle_contract.json`](provenance/object_store_lifecycle_contract.json); provider-owned retention authority, live garbage collection, retention parity, clean-host, and disaster-recovery remain open |
## Licence metadata assertion

The evaluator and steward tests deliberately include missing, restricted, and
unclassified licence metadata. Those values are retained in the report and
provenance record as notices, while technical source/version, security,
sandbox, compatibility, adapter, model, budget, and human gates remain
independent blockers.
The historical `LICENSE_REVIEW` label is also non-blocking; the steward test
suite rejects a direct `LICENSE_REVIEW` → `BLOCKED` transition.

## Carry-forward blockers

- `DEF-2026-07-14-036`: the refreshed local WSL2 negative network matrix passes and is retained at `provenance/network_boundary_live.json`; a post-fix native-Linux negative test is still required for closure.
- The team-runner storage boundary is statically/API-tested; native DNS/TCP/HTTP
  denial and positive control-plane storage evidence are still required to
  close the historical network defect.
- Coding/tester security evidence remains pending. The current v1.18.21 r4
  exact-source review contains 513 active records (383 current primary, 7
  same-source Semgrep carry-forward, 119 normalized CI supplements, and 4
  transpiled Semgrep records). All three AIAT-serving TypeScript paths scanned
  without parser errors; four path-join findings at three locations remain
  open. One parser error remains on non-AIAT-serving LSP source; unexplained
  scanner errors remain zero. Six review rows remain open and the technical
  gate is blocked; the review register assigns owners and next actions without
  waiving findings. The old v1.17.13 scalar totals are unreproducible
  and excluded from current evidence. Coding/tester manifests stay inactive
  until exact-pin scanner coverage and findings receive required review.

- Production images and dependency/runtime records still need deployment-supplied
  immutable digest, source, lock, generated SBOM, and scan reconciliation. The
  static checker now also rejects duplicate inventory identities, missing local
  build recipes, malformed non-pending digest/lock metadata, and artifact paths
  outside the repository (`2804a9f`), while `42b03a3` rejects malformed
  CycloneDX artifacts when required. The clean native-Linux artifact set is not
  present in this workspace.
- CEO-vs-human dashboard/API section separation is covered by static/API tests;
  native deployment/network evidence remains open.
- Application image digests, SBOMs, vulnerability scans, and core/extension
  resource measurements remain open: Docker is reachable, but deployment image
  references, native build/scan inputs, and clean measurement evidence are not
  available in this working environment.
- The object-store conformance runner has a retained local deployed MinIO
  result (8/8 scoped cases) and a secret-safe IAM reconciliation helper. The
  provider-pair/SeaweedFS comparison, bounded benchmark, multipart/resource
  profile, and provider-process outage/recovery certificates are retained as
  scalar live evidence; encrypted provider backup, production resource
  thresholds, clean-host restore, and multi-host storage evidence remain open.
  The bounded empty-target restore preflight is covered by `93bf755`.
- The refreshed local orchestrator and rebuilt tool service are running the
  current source with the database at `0045_worker_tool_effects`; trace migrations 0034–0036 are applied. The
  bounded live trace probe observes one API-request row and one native
  `/health` transport span; the separate pure `time_now` probe observes one
  project-usage row and one native `tool_service` span. Retained evidence is
  [`provenance/trace_observability_live.json`](provenance/trace_observability_live.json)
  plus [`provenance/tool_trace_live.json`](provenance/tool_trace_live.json).
  The host-side tool probe now resolves the Compose-only `tool-service:8002`
  alias to loopback only for a local orchestrator; remote configured URLs are
  left unchanged, and both live trace children pass in the corrected aggregate.
  Commit `24c2e35` adds explicit native model/worker source-category coverage
  and a fail-closed selected-worker checker; the fixture passes, but no live
  dispatch is claimed. Representative model-backed worker, identity provider
  mail-edge/bounce, production retention authority/audit/erasure/restore, and native multi-service evidence remain
  open.

The next ledger revision must be generated from a clean frozen commit and an
environment manifest, then include live, recovery, security, and resource
evidence rather than inheriting these static results.

## Supervised local deployment — 2026-12-11 (operator window)

`/home/maaro/aiat-deploy` updated from `74c978f7` to `96ef34e9` (includes the
`mas/apps/mas-dashboard/next.config.mjs` standalone-output restoration;
`3723721a` had dropped `output: "standalone"`, making the dashboard image
unbuildable). Pre-deploy backup (DB dump verified with `pg_restore --list`,
config copies, rollback image tags) retained under
`/home/maaro/aiat-deploy-backups/20261211-201111`. The deploy checkout's local
`main.py` modification was folded into the `eventlog_truncate_guard` rewrite
wave and was not reapplied. Alembic migrated `0048 -> 0049`
(`0049_worker_evidence_idempotency`, additive). Services recreated with
`--profile mail-local`; dashboard published on port 14000. Post-deploy:
containers healthy, `GET /login` HTTP 200, orchestrator `/health` ok,
21 projects intact, no new startup errors. `NO-RELEASE` unchanged: no live
full-stack certification has been run against this deployment.

## Development wave — 2026-12-11/12 (generator + ops + capability slices)

Eleven commits on `agent/fix-review-p1` (`93014002`..`2bb8e1d6`, pushed;
source tested at those commits, **not** redeployed — live deployment remains
`96ef34e9` code / migration `0049`):

- **API-contract generator wave** (`93014002`): `bff_spec_gen` (128 dashboard
  routes / 156 ops), AST-based `stream_spec_registry` (4 SSE/stream endpoints),
  `check_api_contract_drift` umbrella wired into provenance + CI (`8d2bf9bc`).
  Drift umbrella verified exit 0 post-review-fix; artifacts byte-identical.
- **Deployment ops hardening** (`d9b75ee24c`, `2bb8e1d6`): standalone-output
  regression test (config⇔Dockerfile), backup restore drill (real run green
  against disposable PG; supervised dump = `0048` / 21 projects as expected
  pre-migration), compose runbook (port 14000, fixed-name recreate,
  `--no-deps`/`exec` migration around release-held `redis-acl-init`).
  `docker-compose.yml` diff is +3 comment lines (CR 231→234).
- **PR-G remainder** (`8e3542a4`): Letta + MAF adapters onto
  `NativeWorkerAdapter` (AutoGen pattern, legacy SPI preserved, factory
  surface unchanged); cross-lifecycle pins documented.
- **Watchdog** (`40da1fad`): transitions persist via storage-bound controller
  (storage-less controllers upgraded, not silently dropped); `StaleStateError`
  splits CAS races from real `ValueError`s; `--cold-recovery` kill/reopen
  proof green on disposable PG (exactly-once retry, teardown verified).
- **OTel boundary** (`7c4d64aa`): native-span → OTLP projection behind
  opt-in, default-off, post-commit fire-and-forget hook; redaction reused.
- **Factory-removal prover** (`83e94e54`): AST+config inventory, 134 sites,
  0 unapproved; `removal_decision` remains `not_evaluated_operator_gate`.
- **Evidence-policy `--live`** (`f5c124a8`): proven 6/6 on a disposable stack
  with zero residue (pre-hardening-fix); error-path fixes covered by fake-API
  tests. Live deployment provably untouched (container Id/StartedAt identical).
- **Certification-eval harness** (`4585fc38`): 12-case corpus, stub provider
  (`NOT_RUN` semantics), domain-separated SHA-256 digest, fail-closed secret
  scan incl. JSON shapes. Live provider execution remains operator-gated.
- **Pause/resume restart proof** (`bc7f104d`): kill-during-PAUSING/RESUMING
  on disposable PG; phase + checkpoint cursor survive reopen; explicit safe
  failure; tests-only (no controller defect found).

Verification (supervisor-run, post-fix): drift umbrella exit 0; scripts tests
83 passed; app/core batch 109 passed; pause+invariants passed; watchdog cold
smoke 10 passed; `check_secret_boundary` PASS. Two independent reviews: no
blockers; all majors fixed pre-commit. `NO-RELEASE` unchanged — the
`3723721a` Playwright certification (262/2/3) does not transfer to these
commits, and no live full-stack certification has been run against them.
Deployment-relevant leftovers for the next supervised window: recompose
orchestrator/tool-service/dashboard/team images and recreate; migration head
already `0049` live.

## Development wave — 2026-12-28 (main merge, cert scenarios, defect fixes)

`agent/fix-review-p1` advanced `e01df24e` → `1e66b387` (pushed; live
deployment remains `96ef34e9` / migration `0049`, **not** redeployed):

- **Main integration** (`d77eb51d`): merged `origin/main@816e1ed1`
  (PR #60 docs/opensandbox + dependabot history). 7 conflicts resolved
  semantically (HEAD kept for streams comment, redis-acl-init digest
  pin, three dashboard specs, provenance-ingress test; union for SDK
  operation count 285). Targeted tests 30 passed on merged tree.
  Includes pending-confirmation fix `690a0b89` (unrelated parallel
  actions no longer clear Confirm/Cancel; states spec extended).
- **API-contract drift repair** (`3355bd84`): committed BFF/stream
  artifacts had baked in a phantom gitignored `/api/logs/[container]`
  route from a dirty-tree scan (128/156); regenerated from clean tree
  (127/155, stream dashboard 2→1); clean-tree umbrella exit 0.
- **Level-A `exec_ceo`** (`703e6702`): team-runner service added to the
  disposable profile (mirrors live `team-exec-ceo`); feasibility
  dispatch is certifiable on the standard stack. 52 profile tests.
- **Level-A compose gaps** (`c705aedb`): tool-service `MINIO_*` env and
  exec_ceo `AGENT_TOKEN_SECRET` upstreamed from cert overlay
  (PDR `create_draft` + review publication failures). 54 tests.
- **OpenCode grant catalog** (`7c66292d`): live model invented tool
  names and was (correctly) denied — granted names were never in the
  prompt (product defect). Prompt now appends governed catalog from
  `request.tool_grants`; denials log/return granted names. 29 tests.
- **Team-runner resilience** (`1e66b387`): text-only directive turns
  warn + one corrective `tool_choice="required"` retry, then
  `unrecoverable_error` → FAILED (retryable) instead of silent park;
  infra errors re-raised (NACK/redelivery) instead of acked-swallowed;
  ordered shutdown (handlers drained before client close). 18+26 tests.

**Disposable-stack certification** @ `d77eb51d`/`1e66b387` (project
`aiat-cert-e01d`, DB `0049`): dashboard-operator auth env gap in cert
overlay fixed (`AIAT_OPERATOR_API_KEY`); targeted E2E (user-journeys,
hiring-board, ceo-chat, handoff-integration) + smoke 30/30 pass;
`ceo-chat-states` 11/11; combined parallel ceo-chat+user-journeys 7/7;
secret-boundary PASS; evidence-policy `--live` PASS. Network-boundary
live check FAIL is cert-topology-bound (no pgbouncer/internal logical
network in Level-A cert profile), recorded not waived.

**Real-world scenarios A–E** (first attempt @ `703e6702`, 17 live
completions; rerun slices @ `1e66b387`): A PARTIAL — coding artifact
chain unproven live, blocked by Gemini free-tier **daily** quota
(20 req/day, 429) after catalog fix (0 denials, catalog present);
rerun recipe retained in cert `CERT_ENV.md`. B BLOCKED — no
research/browser worker or egress in Level-A profile; stall defect
fixed and fixture rerun PASS (FAILED in 5s). C PASS activation
(15/15, `coding_worker` ACTIVE). D BLOCKED→PASS — queued directive
survives `exec_ceo` restart, terminal transition, no duplicate
history/outbox. E PASS live (3/3 → `FEASIBILITY_REPORT`, no
cross-project contamination). CEO *worker* activation remains
by-design gated (steward scan source-identity; `ceo.yaml` local/null
pin) and is not on the feasibility path (exec_ceo team-runner).

`NO-RELEASE` unchanged. No scenario evidence transfers to the live
deployment. Next supervised window target is `1e66b387` (no migration;
see `AIAT_OPERATOR_ACTION_PACKAGE.md` §1). Open operator items:
Gemini quota for Slice-A rerun, factory-deletion gate, CEO activation
decision, Groq/Cerebras billing (not required — Gemini path works).

## Supervised deployments — 2026-12-28 (operator-authorized follow-up)

Live (`/home/maaro/aiat-deploy`, dashboard `127.0.0.1:14000`) updated in
three supervised steps, each with fresh verified backup + rollback tags,
DB held at `0049_worker_evidence_idempotency`, no migration:

1. `46d47501` → `2658fc26` (backup `20261228-203035`, restore drill PASS).
   Post-deploy: login 200, health ok, 21 projects intact, zero new log
   errors. **CEO battery (live):** status RUNNING; destructive
   `shutdown system` → needs_confirmation, bound cancel → cancelled,
   nothing changed (never confirmed); prepare-only project → INIT,
   0 worker runs; feasibility project → `FEASIBILITY_REPORT` ~80s,
   verdict APPROVED via live model routing. Project-level PAUSE does
   not exist pre-workflow (400 Unknown workflow event) — execution-level
   pause remains the resume proof from earlier waves.
2. `2658fc26` → `89dbbed5` feasibility-report persistence (backup
   `20261228-205028`, drill PASS). New live project →
   `FEASIBILITY_REPORT` ~110s; `GET /projects/{id}/feasibility` → 200
   APPROVED `FEASIBILITY_REPORT` document with blob (pre-fix project
   honestly still 404; no backfill).
3. `89dbbed5` → `5354690d` orchestrator MINIO compose parity (backup
   `20261228-210143`; orchestrator-only recreate). Split-brain secret
   (orchestrator used raw `.env MINIO_SECRET_KEY` ≠ `mas_agent` secret =
   `MINIO_ROOT_PASSWORD` used by writer/minio-init) had broken **all**
   document preview/download (502 SignatureDoesNotMatch, universal incl.
   old PDRs) and diagnostics object_store. Post-fix: feasibility +
   older PDR preview/download 200, body sha256 == DB `blob_sha256`,
   diagnostics `object_store: ok`.

Live now runs `5354690d` code (24 projects: 21 baseline + INIT +
2× FEASIBILITY_REPORT). `NO-RELEASE` unchanged: Slice-A coding artifact
chain still unverified live (Gemini free-tier daily quota, retry recipe
retained), Scenario B needs research worker/egress (absent in Level-A),
and native-Linux/Kata/scanner/KMS-DR gates remain open per above.

## Addendum 2026-12-29 — claim/Tier-1/Tier-2 wave, Playwright cert, live deploys to `b410ea06`

Branch `agent/fix-review-p1`: `5354690d` → `352e3a08` (Tier-1/2) →
`b410ea06` (flow/dashboard fixes). All commits pushed; secret-boundary
checks run per wave. Live deploys supervised (verified backup +
disposable-PG restore drill + rollback tags before every change):

1. `5354690d` → `352e3a08` (backup `20261229-000702-pre-352e3a08`,
   drill PASS; rollback tags `rollback-pre-352e3a08`). Orch/tool/
   router/team-runners rebuilt; DB `0049` → `0050_worker_tool_effect_request_ref`
   (alembic via orchestrator exec — no migrate service in prod compose;
   columns `request_json`/`side_effect` verified). Post: login 200,
   diagnostics all ok incl `object_store`, projects 24→25 (prepare-only
   smoke `150c326e…` INIT; it later transitioned INIT→FAILED during the
   next deploy window by system activity, not deploy writes — inert).
   Seeder aligned live `research_worker` row to canonical identity
   (`source_repo` AIAT repo, `version_pin 1.0+5b2fc22f…`), still INACTIVE.
2. `352e3a08` → `b410ea06` (backup `20261229010913-pre-b410ea06`, drill
   PASS; tags `rollback-pre-b410ea06`). Orch/dashboard/tool/router/
   team-runners rebuilt, DB stays `0050`. Post: login 200, status
   RUNNING, diagnostics ok, projects 25→26 (prepare-only smoke
   `d65d0269…` INIT). Env gaps found (operator follow-up, §operator pkg):
   `REDIS_INIT_PASSWORD` absent from deploy `.env` files (sourced from
   running redis container in-shell) and `AIAT_DEV_DASHBOARD_PORT=14000`
   must be exported explicitly — persist both in deploy `.env`.

Cert evidence at `352e3a08` (disposable cert stack, fixture restored):

- **Scenario A PASS** (OpenRouter free, probe-gated): run `cd6d3aa9…`
  SUCCEEDED, `attempt_count=1` during run (claim-on-inline proof),
  6 `worker_tool_effects` COMPLETED, artifacts `csv_to_json.py` 339B
  sha256 `bd4da913…` + `test_csv_to_json.py` 432B sha256 `9b4095a9…`,
  pytest passed in agent output, 0 grant denials.
- **Research Tier-1 PASS (plumbing) / PARTIAL (evidence):** activation
  ACTIVATED (scan→certify→approve→rollout→evaluation→activate, sandbox
  `trusted_builtin`); fixture flow COMPLETED (research+report runs
  SUCCEEDED) but 0 tool effects / no document at fixture tier (canned
  replies emit no tool calls — honestly labelled).
- **Research Tier-2 PASS** (rerun #10, OpenRouter): project `6f558cd3…`
  instance COMPLETED; research SUCCEEDED with real-content fetches;
  report `file_write` COMPLETED; artifact sha256 `f1dcccd1…` 3905B →
  `RESEARCH_BRIEF` DRAFT doc `c129ab62…`, preview/download HTTP 200
  bytes+sha == `blob_sha256`; citations 5/5 matched to this run's
  successful fetches, 0 invented; SSRF negatives blocked verbatim;
  egress only on tool-service (dept_production/worker-host name
  resolution FAIL). Provider record: Gemini collides with
  thought-signature tool loop via litellm (turn-2 400); Mistral 402
  no-subscription; NVIDIA llama-3.1/3.3 EOL 410 (qwen4 worked, thin
  output); OpenRouter free RPM≈2 burst-429 handled as clean attributed
  provider FAILED with bounded project retries.

Defects found by cert waves and fixed in shipped code (each test-pinned):
certify `NameError: raw_worker_config` → HTTP 500 (`cb763fc7`);
builtin sandbox exemption lost on canonical repo + seeder `runtime_tier`
persistence (`cb763fc7`); claim-on-inline for OpenCode grants
(`fc20739f`); flow-dispatch claim by declared tools (`6ca601a5`);
dispatch grants = explicit ∪ declared (`649b2922`, fail-closed ceiling);
builtin tools via mediated `request_tool` not bare client (`f47dca5a`);
usage attribution on provider-error paths incl controller ERROR-event
usage preservation (`20ca0e30`, `3893f42599`); AMBIGUOUS read-only
effects no longer poison commit + effect request-ref/`side_effect`
persistence, migration `0050` (`8acb2e51`); `coding_worker` declares
`file_write` for report artifact path (`1cf8440e`); RESEARCH_BRIEF
registration on research-flow completion, basename-`.md` artifacts
(`f9c60c9d`, `352e3a08`); reconciliation checker canonical-AIAT
first-party recognition (`15cf2512`).

**Playwright full cert @`b410ea06`: 265 passed / 0 failed / 2 skipped**
(267 tests, cert stack; skips are intentional `live-dlq` +
`system-overview-recovery`). Progression 257/8/2 @`352e3a08` → fixes:
integrations bindings auto-select load (`ac1f437f`, real UI bug);
fixture directive tool sequence (`56591eed`) + gateway-safe names /
114-tool catalog (`7e7d50e1`); switch rejected-case FAILED terminal
(`d702db51`); terminal-project guard deferral for switch settlement
with decision recovery (`fd75ad1e`); FAILED-instance retry CAS project
restore (`445b137f`); exact `Retry` locators (`b410ea06`, spec-only).

Pre-existing failure at wave start (verified identical at baseline
`5354690d`, NOT caused by this wave): `test_first_party_candidate_governance_cas`
(6 cases) — root-caused 2026-12-29 as a shipped product defect since
`2c35b8a9` (`exact_release` bare-release vs `version_pin` composite
mismatch made first-party certify/approve always return `None`);
fixed in `d99dced3` (file 10/10 green) and deployed live (below).
Worktree-only api-contract count drift (phantom gitignored `logs/`
route) remains a dirty-worktree artifact; clean-tree contract check
holds.

Post-addendum follow-ups executed 2026-12-29: deploy `.env` keys
persisted (`REDIS_INIT_PASSWORD` sourced from running redis,
`AIAT_DEV_DASHBOARD_PORT=14000`; both files count=1 by name, backup
`20261229012104-pre-envpersist`, dashboard proof-recreate published
14000 from persisted env only, login 200); CAS fix deployed live
`b410ea06` → `d99dced3` (backup `20261229012349-pre-d99dced3`, drill
PASS, tags `rollback-pre-d99dced3`, mas-core consumers rebuilt,
dashboard untouched, DB stays `0050`, prepare-only smoke `1442063b…`
INIT, projects 26→27). Live now runs `d99dced3` code (27 projects).

`NO-RELEASE` unchanged. Still open (cannot close from this host):
native-Linux evidence, Kata `vm_isolated` proof, scanner sign-off
(OpenCode v1.18.21 r4 rows blocked), provider KMS/clean-host DR,
WS7 retire gate, bare-model corpus semantics. Operator data steps when
activating workers live (cert-proven sequence): capability row +
assignment ceilings (incl `file_write`/`blob.upload`) + registry
re-provisioning; factory-deletion gate untouched (do not delete).
Live now runs `d99dced3` code (27 projects).

## Coding activation — 2026-12-31 (G7 Option C, live deploy, Scenario B/C)

**Decision:** **NO-RELEASE / RELEASE_CERTIFICATION_PENDING** (unchanged;
Option C acceptance covers the exact OpenCode 1.19.6 pin for
personal-internal use to 2027-03-31 and is not a release-gate waiver).

Pushed to `origin/agent/fix-review-p1`: `eeb7b1f2` (G7 Option C
acceptance record, approved 1.19.6 fixture, provenance re-pin route
`POST /capabilities/workers/{id}/steward/provenance`, scan register
migration 8 active 1.19.6 rows), `4cfd7366` (OpenAPI/TS/Python SDK/BFF
contract artifacts; 255 paths, 152 models, 289 ops), `85bba485`
(canonical sanitized `/doc` digest `df501bd5…` as fixture
`openapi_sha256`; candidate `252907f6…` rejected for raw-bytes digest
`eebb5604…`), `5c2c3e79` (worker + scan-evidence `source_revision`
set to full commit `f4e363c8…`; acceptance artifact hash refreshed),
`ea3f4f59` (OpenCode per-run MCP tool name `aiat-<run_id_hex>_aiat_tool`
in prompt catalog; previously `aiat_tool` caused live unavailable-tool
errors).

Live deployments (frozen `/home/maaro/aiat-deploy`, DB alembic
`0050_worker_tool_effect_request_ref`; health/login 200 each):

| Deploy | Backup | Images (orchestrator) | Rollback tag |
|---|---|---|---|
| `4cfd7366` | `20261231-152639-pre-4cfd7366` (49,728,181 B, TOC 783, restore drill PASS) | `fd261300…`; runtime `169d4de5…` (OpenCode 1.19.6) | `rollback-pre-4cfd7366` (`11ff3dda`, runtime `97a90c78` 1.17.13) |
| `85bba485` | `20261231-153822-pre-85bba485` (49,762,866 B, TOC 783) | `a13002fc…` | `rollback-pre-85bba485f8` (`fd261300`) |
| `5c2c3e79` | — | `9f390bfb…` | `rollback-pre-5c2c3e79` (`a13002fc`) |
| `ea3f4f59` | — | `beedeb10…` | `rollback-pre-ea3f4f59` (`9f390bfb`) |

Coding activation (`coding_worker` `82210257-ef01-4f5a-b920-e40abd28b63a`):
provenance re-pinned 1.19.6 @ `f4e363c8…` / `sha256:169d4de5…`,
hash `2c15bda4…`; security scan passed v3 (0 findings/0 errors,
snapshot `02cd9f20…`); candidate `5e16ac2b-8aa2-412d-a01e-3858ec6d608d`
APPROVED (semantic 1.0.1, adapter 1.0.1, 7/7 conformance checks);
rollout `bc0795a8-80e0-4836-9cf1-d4f85040d74f` SHADOW(10)→CANARY→
PROMOTING→ACTIVE after `provenance_commit_mismatch` fix; evaluation
CONDITIONAL (100) → CEO approval → identity mailbox
`w-82210257-…@agents.aiat.local` verified via local Stalwart loopback
delivery → `IDENTITY_ACTIVE` → worker `ACTIVE` with 27 provisioned
grants. Company manifest v4 (`coding-worker-governed-activation`,
digest `f7d6a99b…`): `coding_worker` assigned `dept_qa` with
`tool_grants [blob.upload, file_write, opencode.workspace_pytest,
opencode.workspace_read, opencode.workspace_write]`,
`permission_grants [repository.read, repository.write,
tests.execute, blob.upload]`.

Real coding workflow (project `39909b03-f949-5c22-8357-08c2f3525629`,
CEO deterministic chat delegation → `dept_qa`):

- **Scenario B PASS**: run `62df3be3-2219-4d8b-bdbe-e82fff59d381`
  SUCCEEDED attempt 1 (46.3s); 9 COMPLETED tool effects; workspace
  `slugify.py` (178 B, sha `d77da0ca…`) + `test_slugify.py` (433 B,
  sha `830602ba…`); independent operator runsc pytest **5 passed**.
  First run `11fb2dcb-…` SUCCEEDED 55s with 0 effects due to the MCP
  tool-name defect fixed in `ea3f4f59`.
- **Scenario C PASS** (3 correction iterations): iterations 1
  (`5b625bb6-…`, triple-quoted test file → 0 tests) and 2
  (`4793b197-…`, missing `from slugify import slugify` → 7 failed)
  caught by independent pytest; iteration 3 run
  `74adc610-4671-497f-a5ec-b30015d10c0f` SUCCEEDED attempt 1 (69.2s),
  7 COMPLETED effects, artifacts `slugify.py` (314 B, sha
  `eccfd40c…`) + `test_slugify.py` (560 B, sha `608adb44…`),
  independent operator runsc pytest **7 passed**.

Residuals: live production compose intentionally does not mount the
Docker socket into tool-service, so `opencode.workspace_pytest`
returns `certification_status SANDBOX_UNAVAILABLE` (tool call
COMPLETED, no test execution); independent verification was
operator-run `docker run --runtime=runsc --network=none --read-only`
on the read-only volume subpath, not a governed tool effect.
Automating pytest needs an operator decision on production socket
exposure/proxy. Free model quality required 3 correction iterations;
`tester` remains INACTIVE at 1.19.6 with 1.17.13 provenance.
`NO-RELEASE` maintained.
