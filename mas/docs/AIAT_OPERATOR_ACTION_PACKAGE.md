# AIAT Operator Action Package — consolidated

**Status: PREPARATION ONLY (amended 2026-12-28 after scenario run; see §7).** This package authorizes no build,
restart, checkout change, deletion, or activation by itself. Each item needs its own supervised operator window/approval as stated below.
**Decision boundary unchanged: NO-RELEASE / RELEASE_CERTIFICATION_PENDING**
(`AIAT_CURRENT_RELEASE_LEDGER.md`, header and every wave update).

Sources (read first; every factual claim traces to one of these, or is tagged): `AIAT_CURRENT_RELEASE_LEDGER.md` (waves 2026-12-10…2026-12-11/12, supervised-deployment section), `AIAT_NEXT_DEPLOYMENT_PREP.md` (the
`e01df24e` pack — superseded target, still the procedure template),
`AIAT_FACTORY_REMOVAL_DECISION_PACKAGE.md`, `ARCHITECTURE.md` /
P0 release-scope matrix as cited by the ledger, commits named below, and programme agent reports where tagged `[programme report — not in docs]`. Claims that could not be verified from any source are listed in §8, not guessed.

---

## 1. Next supervised deployment window — target `1e66b387`

> **EXECUTED 2026-12-28 (operator-authorized):** live deployed
> `46d47501` → `2658fc26` → `89dbbed5` → `5354690d` in three supervised
> steps (backups `20261228-203035`, `-205028`, `-210143`, each verified
> with restore drill/list; rollback tags retained). DB stayed `0049`;
> CEO battery + feasibility persistence + MINIO download parity all
> verified live (§7 amendment, ledger 2026-12-28 deployments section).
> This section is retained as the runbook template for the *next*
> window; no further deployment is authorized by it.

**Purpose.** Move the live stack (`/home/maaro/aiat-deploy`, currently
`96ef34e9` code via docs-only `46d47501`, DB at alembic
`0049_worker_evidence_idempotency` — ledger, supervised-deployment
section) to `1e66b387` (amended target: `703e6702` exec_ceo Level-A service, then
`c705aedb` Level-A compose env gaps, `7c66292d` opencode grant-catalog
fix, `1e66b387` team-runner directive resilience — no `migrations/`
paths in `703e6702..1e66b387` per commit stats, supervisor-checked
2026-12-28), superseding the
`e01df24e` pack in `AIAT_NEXT_DEPLOYMENT_PREP.md` §1. The `e01df24e`
pack's procedures (§§5–9) remain the template; this section states only what changes for the new target.

**Prerequisites.**

- Frozen committed tree in the deploy checkout (never the dirty dev
worktree); fetch + `git checkout 1e66b387`, verify
  `git rev-parse HEAD` prints the full SHA
(prep §1 pattern, target substituted).
- aiat-wsl engine daemon verified up, compose launched **from the deploy
dir**, always `--profile mail-local`, dashboard publish
  `127.0.0.1:14000` (`AIAT_DEV_DASHBOARD_PORT=14000` interpolation) —
prep §7 prelude, WSL standing practice.
- Fresh backup taken and restore-drill green (§5 of prep) **before** any
rebuild; rollback image tags taken (§6 of prep, retargeted below).
- `redis-acl-init` remains the governed fail-closed stub (exit 78,
release hold); do not remove the stub or use `run --no-deps` tricks outside the compose runbook's one-off path (prep §7).

**Migration: none.** Claim verified at drafting time:
`git diff --name-only 96ef34e9..703e6702 -- mas/migrations/` → empty;
head remains `0049_worker_evidence_idempotency` (`down_revision 0048_worker_run_retry_lineage`, prep §2). Live DB is already at `0049` (ledger wave 6: rehearsal PASS, deploy at `0048` at that time corrected; supervised-deployment section: migrated
`0048 -> 0049`). In-window read-only confirm (prep §2) must print
`0049_worker_evidence_idempotency`; if not, **stop** — the premise is
false for the actual DB. No `alembic upgrade` step belongs in this window. [INFERENCE: the e01-pack "no migration" premise carries over because the 96ef34e9..703e6702 migration diff is empty — verified by the command above, not by a live DB read at drafting time.]

**Which live services change (precise).** Live code baseline is
`96ef34e9`; rebuild rule carried from prep §3 (rebuild iff the image
`COPY`s a changed path; `packages/mas-core/` is `pip install`ed whole
into its consumers):

| Service | Why it changes in 96ef34e9..703e6702 | Action |
|---|---|---|
| `orchestrator-api` | `mas-core` (incl. `llm_gateway/client.py` stream-retry fix `c8275be0`: retry only pre-first-byte, `yielded_any` guard) + `orchestrator_api/main.py` (merge `d77eb51d` range) | Rebuild + recreate |
| `dashboard` | `mas/apps/mas-dashboard/app/(dashboard)/ceo/chat/page.tsx` CEO-confirm fix `690a0b89` (pending confirmation survives unrelated parallel actions) — **differs from the e01 pack**, where the dashboard needed no rebuild (prep §3) | **Rebuild + recreate (serialized; fixed `container_name: mas-dashboard`)** |
| `tool-service` | `mas-core` changed; also `tool_service/tools/project.py` in the merge range | Rebuild + recreate |
| `message-router` | `mas-core` changed (whole-package `COPY`, prep §3) | Rebuild + recreate |
| `team-*` runners (11, incl. existing `team-exec-ceo`) | `mas-core` changed; `Dockerfile.team-runner` changed in merge range | Rebuild image once, recreate runners |
| `identity-service` | `apps/identity-service/pyproject.toml` in merge range | Only if the stalwart-local overlay is in scope — prep §3: it is not part of the main mail-local stack; no action otherwise |
| `opencode-runtime`, `pm-gateway`, `redis-acl-init`, `postgres`, `redis`, `pgbouncer`, `minio`, `litellm`, `omniroute`, `cloudflared`, init one-offs | No changed `COPY` source in range (prep §3 table carries over; merge-range diff touches none of their Dockerfile sources) | No rebuild |

**The new team-runner/`exec_ceo` image is Level-A only.**
`703e6702` touches only `mas/infra/compose/level-a-opencode-integrated.yml`,
`mas/scripts/opencode_integrated_level_a/run.py`, and its tests — it
adds a `team-exec-ceo` service to the **Level-A disposable profile** (mirroring the live one: `TEAM_CONFIG=teams/exec_ceo.yaml`, CEO-key identity only, dual-homed control+sandbox; commit message, 52 tests). The live compose already defines `team-exec-ceo` (`docker-compose.yml` `*team-defaults`, `TEAM_CONFIG: /app/teams/exec_ceo.yaml`), so **no new live service is created by this window**; the live runner is merely recreated on the rebuilt shared team-runner image. Do not add Level-A services (socket mounts, worker-host) to production compose — ledger wave 15 records those as disposable-profile-only deviations.

**Risks.** (a) Dashboard recreate races on the fixed container name —
serialize, and `docker rm -f mas-dashboard` only after confirming it is the disposable/stale dashboard (prep §7). (b) Stale `:dev` images if cert-tag promotion is skipped — build `cert-703e6702…` tags first, promote only in-window (prep §7). (c) Secret-pair drift: orchestrator→ router publishes fail 401 if deploy `ROUTER_SECRET != AGENT_TOKEN_SECRET` (ledger wave 5 repair) — do not edit live `.env` for this window (prep §4: no functional config change in the e01 range; re-verify the
`703e6702` compose diff in-window [INFERENCE: the merge range may carry
compose-adjacent changes not itemized here — the window operator must diff `mas/infra/compose/` before proceeding]). (d) `mas_*` volumes are never touched by recreate-only steps; no `down -v` on the live project.

**Procedure pointer.** `AIAT_NEXT_DEPLOYMENT_PREP.md` §§5 (fresh
backup, **new** `$BACKUP_DIR`, not the 20261211-201111 anchor — see below), 6 (rollback, retarget tags
`mas/<svc>:rollback-pre-703e6702` and checkout `46d47501`), 7 (build /
promote / recreate, adding `dashboard` this time), 8 (post-deploy verification), 9 (pre/post checks: `check_api_contract_drift.py` — note the merge range touched dashboard/SDK artifacts, so a drift failure is a stop-and-investigate, not a proceed — and
`test_dashboard_image_contract.py`). Read-only evidence in prep §5/§8:
`pg_restore --list` OK, login 200 at `127.0.0.1:14000/login`,
orchestrator `/health` 200, projects count `N` unchanged, log scan clean, one team runner (`team-exec-ceo`) healthy.

**Rollback anchor.** Existing
`/home/maaro/aiat-deploy-backups/20261211-201111/` (verified present at
drafting) is the *previous* cycle's backup: alembic `0048` at capture, dump 44,943,417 bytes, and its `mas/<svc>:rollback-pre71b8458b` tags predate the `96ef34e9` images — **do not rely on it for rollback to current live code** (prep §5/§6). It remains a historical anchor only; this window takes a fresh backup + fresh rollback tags (§5/§6 pattern). No DB downgrade on rollback (no migration in range).

**Duplicate-commit note.** Local worktree HEAD `733dac10eb` ("Feat:
exec_ceo team-runner in Level-A profile…") is byte-stat-identical to pushed `703e6702` (same author/date/message; same 3 files, +167/−5 — verified at drafting). The patch merges cleanly against its base or can simply be dropped in favour of the pushed commit; do not deploy both. Deploy exactly the pushed SHA `703e6702…`. [INFERENCE: "identical patch" beyond stat/message equality was not patch-compared at drafting time.]

**Gates/capabilities unlocked.** None by itself: deployment ≠ release
certification. It puts the stream-retry and CEO-confirm fixes on the live stack so that live evidence (incl. §4 provider paths and §7 scenarios) can be gathered against current code. NO-RELEASE stands.

---

## 2. Factory-deletion operator gate — DO NOT DELETE

**Purpose.** Hygiene/surface removal of
`mas_core/worker_registry/adapter_factory.py` (446 lines) — explicitly
**not a product enabler** (decision package, recommendation line).

**Prerequisites / decision summary.** Zero production callers (prover:
1,611 files, 134 sites, 0 unapproved; single production site is a docstring). But: deprecation window opened 2026-12-11 (ledger wave 5) with no defined length and no window-start constant ("effectively zero" elapsed under any multi-day reading); manifest-mode construction is only partially served by direct constructors (`autogen`/`letta`/MAF and manifest-mode LangGraph/CrewAI remain `COMPATIBILITY_ONLY` canonically; legacy `send_task` is the working path); wrapper/fork execution (`ExternalWorkerAdapter`/`ForkedWorkerAdapter`/`_load_external_class`, dynamic external-code loading) has **no replacement** and its deletion is a substantive capability decision.

**Risks.** Losing the only in-tree wrapper/fork loader; breaking
out-of-tree/deployed importers invisibly (`ModuleNotFoundError`); deleting/rewriting 79 test sites. Rollback is cheap (single-file, single-commit revert; no schema/config/data migration). Deleting the factory does **not** delete the migrated adapter classes or their legacy SPI, and does not make any compat-only adapter canonically ready.

**Procedure pointer.** `AIAT_FACTORY_REMOVAL_DECISION_PACKAGE.md` §6
(the six explicit operator-approval statements: window length/elapsed or waiver; wrapper/fork disposition — retired vs retained-loader carve-out naming surviving symbols; acknowledgement of
`COMPATIBILITY_ONLY` remainder; out-of-tree importer acknowledgement +
revert rollback; authorization to delete the 79 test sites and keep
`check_adapter_factory_removal.py` green; fresh prover run at deletion
time, 0 unapproved — not the 2026-12-11 counts) and §3 criteria table (1 met / 1 not met / 1 partial).

**Status: PREPARED, NOT EXECUTED. Do-not-delete until §6 is answered in
writing by the operator.** Nothing in §1 depends on it.

**Gates/capabilities unlocked.** When (and only when) the gate is
approved and executed: removal of a parallel dispatch convention and the tree's only arbitrary-external-code loader. No capability is gained.

---

## 3. CEO worker activation — by-design governance decision

**Purpose.** Decide how the CEO worker (`mas/workers/ceo.yaml`) can
ever pass steward security-scan identity and be activated through the governed path, instead of remaining a local-only manifest.

**Why `ceo.yaml` fails scan identity today (verified in repo).**
`mas/workers/ceo.yaml`: `source_repo: local`,
`source_revision: working-tree`, `version_pin: null`,
`update_policy: manual`. Source-bound scan ingress (ledger waves 7–8,
v3 generic ingress) binds a scan artifact to a pinned source snapshot; a local/working-tree source with a null pin has no stable source identity to bind, so scalar claims are rejected by design and there is no honest artifact to hash-pin. [INFERENCE: the exact identity-matcher field names for the CEO manifest were not read from code at drafting time; the local/null-pin shape above is verified, the matcher mechanics follow the wave 7–8 ledger description.]

**Governance flow required (exact, from ledger waves 7–10).**
`steward candidate` → source-bound security scan with source identity
(`POST …/steward/security-scan`, real in-stack semgrep/trufflehog over the bound snapshot, hash-pinned artifact; `security_scan_status == "passed"` required, scalar claims rejected) → candidate generate → stage CERTIFYING → certify (all governance checks +
`adapter_conformance`; 409 `SECURITY_SCAN_EVIDENCE_REQUIRED` until the
scan exists) → approve → rollout (shadow samples recorded via the governed endpoint, never caller-asserted counts; wave 9: honest
`ROLLOUT_SHADOW_SAMPLES_INSUFFICIENT` at 0/10) → evaluator
CONDITIONAL → CEO approval → `PATCH ACTIVATE` re-verifying all pointers (environment/model/shell/adapter/skill-bundle; readiness `pass`, blockers `[]`). Wave 10 proves this path end-to-end for `coding_worker` on the Level-A stack — it is the template, not a bypass.

**Why this does NOT block feasibility.** [programme report] Live
feasibility dispatch passes via the `exec_ceo` **team-runner** path (`team-exec-ceo`, `teams/exec_ceo.yaml`, CEO-key identity) — a service identity already present in live compose, not the `ceo.yaml` worker manifest's steward-candidate path. [INFERENCE: the two identities (`exec_ceo` team runner vs `ceo` worker manifest) are distinct code paths; only the latter is blocked by scan identity, per
`703e6702`'s Level-A mirror and the commit message.]

**Operator choice (no recommendation fabricated as fact).** The
operator must pick and record one:

- **(a) External provenance manifest** — give the CEO worker a pinned,
externally-identifiable source (repo + revision + `version_pin` non-null) so the existing source-bound scan can bind to it. [INFERENCE: feasibility of binding the current in-tree `ceo.yaml` content to an external pin was not verified at drafting time.]
- **(b) First-party identity** — register the CEO worker under the
first-party deterministic-OCI-worker identity family that already has a scan ingress (ledger wave 7: ingress was originally scoped to "the first-party deterministic OCI worker"), accepting whatever transport/ adapter consequences that identity carries [INFERENCE: transport alignment for an OpenCode-transport CEO was still an open follow-up at wave 7; status at `703e6702` not verified from docs].

**Risks.** Either option touches governed identity/provenance — a
wrong pin silently invalidates the scan binding; do not hand-edit
`security_scan_status`, readiness, or rollout counts to force passage
(the ledger waves 7–10 record repeated fail-closed halts on exactly this temptation). **`ceo.yaml` stays local/null-pin until the operator records (a) or (b).**

**Procedure pointer.** Ledger waves 7–10 (v3 ingress, certify defects,
shadow-sample endpoint, activation CAS diagnostics); `ceo.yaml` as checked in. No runbook step is authorized by this package.

**Gates/capabilities unlocked.** Only on completion of the full flow
above: a genuinely ACTIVE governed CEO worker via APIs. The team-runner feasibility path (§1/§7) needs none of this.

---

## 4. Live provider — Gemini works; Groq/Cerebras billing-blocked

**Purpose.** Record which live-provider paths are usable for
certification/feasibility evidence now, and what (if anything) billing action would add.

**State.** [programme report — not in docs; see §8] Gemini is
authorized and working (probe + feasibility proven). The cert-eval live attempt (`61846840`, triple-gated `--provider live --confirm-live` + env, 12-call hard budget, no retries; scripts only, no image change) hit billing blockers on the other two providers: **Groq 403, Cerebras 402**. The expected report path
`/tmp/cert-eval-live-report.json` was **absent at drafting time**
(checked; may exist on the operator host or under another path — do not copy secrets from it if found; treat any recovered copy as secret-adjacent). [INFERENCE: 403/402 are attributed to billing/ account state by the programme report; the HTTP codes themselves were not re-derived from retained evidence at drafting time.]

**What billing action unlocks.** Nothing mandatory. The Gemini path
works, and ledger wave 5/12-era evidence plus `703e6702` feasibility do not require Groq or Cerebras. Resolving Groq billing would restore the framework-era Groq route (the ledger's older Groq evidence is historical; the live CI pool was Groq-only with Gemini/Cerebras as "future allowlisted options" — ledger, provider-pool note) and Cerebras would enable a second allowlisted option. Both are operator commercial decisions, not engineering prerequisites for §1, §3 (team-runner path), or §7's Gemini-backed feasibility evidence. [INFERENCE: no doc states a requirement to unblock either provider; absence-of-requirement is inferred from the working Gemini path.]

**Risks.** Live-provider spend (cert-eval budget cap is 12 calls,
`61846840`); secret handling in reports (fail-closed secret scan is
built into the harness — keep it on); mistaking a 402/403 for a code defect and "fixing" it in the gateway.

**Procedure pointer.** `mas/scripts/check_certification_eval.py`
(`61846840`); ledger provider-pool/architecture notes. Any live run is a separate operator-gated step.

**Gates/capabilities unlocked.** Gemini-backed live evidence for §6/§7
gates. Groq/Cerebras unblock adds route diversity only.

---

## 5. Hardware / storage — measured facts only

**Purpose.** Prevent a storage-driven incident during §1 builds and
record retention guidance actually supported by evidence.

**Measured facts.** [programme report — not in docs; see §8] Docker
build cache was reported at ~109 GB, **largely shared-layer accounting**: a prune freed ~0 GB (layers still referenced by live images), and disk was reported ~78% free by prior agents. No `StorageClean` findings document was found in `mas/docs/` at drafting time (searched), so **no retention guidance is imported from it** — the only guidance this package asserts is:

- Do not prune aggressively before/during the §1 window: shared layers
mean pruning frees ~0 while risking slow rebuilds; the live images are the rollback target (§1).
- Protect all `mas_*` volumes unconditionally (standing constraint);
size the fresh backup first (`df -h /home/maaro/aiat-deploy-backups`, prep §5 step 0 — tens of MB dump expected, ample headroom required).
- Re-measure at window time (`docker system df`, `df -h`) and record
the numbers in the window's `STATE.md`; do not act on the figures above as if current.

**Risks.** `docker system prune` / volume operations against the live
project; filling the disk mid-backup. **Procedure pointer:** prep §5 step 0; ledger storage/retention rows are about application data retention, not host build cache — do not conflate.

**Gates/capabilities unlocked.** None — this section only de-risks §1.

---

## 6. Release gates still NO-RELEASE (per ledger)

**Decision: NO-RELEASE / RELEASE_CERTIFICATION_PENDING** — unchanged
after every wave (ledger header; waves 2–12+ each re-state it; the 2026-12-11/12 wave section: "`3723721a` Playwright certification (262/2/3) does not transfer to these commits, and no live full-stack certification has been run against them"). A deployment (§1) does not lift any gate below.

| Gate | Status (source) |
|---|---|
| Live-provider corpus semantics | [programme report] bare-model corpus 2/12 under expected semantics — live-provider cert-eval is harness-gated (`61846840`); stub runs report `NOT_RUN`, not a pass. Ledger: certification-eval harness exists (12-case corpus), "Live provider execution remains operator-gated" (2026-12-11/12 wave). |
| Scenario A/B completion | Attempted 2026-12-28 (§7 amendment): A PARTIAL — coding artifact unverified, blocked by Gemini free-tier daily quota (20/day) after grant-catalog fix `7c66292d`; B BLOCKED — no research worker/egress in Level-A profile (stall defect fixed in `1e66b387`, rerun B-path PASS). Gate remains open. |
| External mail DNS/TLS/targets | Ledger P0 matrix: external mail is **conditional on email remaining in release scope**; provider KMS/SSE recorded required. Any external-mail release claim additionally needs DNS/TLS/target evidence that does not exist in the ledger. [INFERENCE: "DNS/TLS/targets" as the precise missing evidence set is from the programme report; the ledger states the conditional-scope status only.] |
| WS7 retire gate | [programme/memory report — not in docs] retire gated at ≥11-28 + approval. Searched `mas/docs/` at drafting: no WS7 gate found. Treat as an unverified programme constraint until cited in a doc (§8). |
| Native-Linux release host evidence | Open (ledger header blockers; wave 2). |
| Kata `vm_isolated` release proof | Open — pending until a certified native host is used (ledger P0-matrix paragraph). |
| Provider-backed worker dispatch | Open as a *release* gate (ledger header) even though Level-A/feasibility dispatch paths work on disposable stacks (waves 10–18+). |
| YouTrack ACTIVE human command | Open (ledger header). |
| Provider KMS / clean-host DR | Open (ledger header). |
| Scanner sign-off | Open — 6 OpenCode v1.18.21 r4 rows, `technical_gate=blocked`; flip requires a re-certification revision on a remediated candidate (ledger 2026-12-10/11 notes). Static ledger shows 3 pending `security_scan_status` items in the same FAILED_UNREPRODUCIBLE family (wave 3). |
| Live full-stack certification at current code | Open — none run against `96ef34e9`-or-later live code (supervised-deployment section; 2026-12-11/12 wave). |

**Procedure pointer.** `AIAT_CURRENT_RELEASE_LEDGER.md` header +
wave updates + P0 release-scope matrix paragraph. **Gate unlocked by §1:** none — §1 only creates the conditions under which live evidence for these gates *could* be produced in later supervised windows.

---

## 7. Certification evidence table

One row per gate/commit claim. "Transfers to" is stated explicitly — results are commit- and environment-bound (ledger 2026-12-11/12 wave).

| # | Gate / evidence | Commit | Environment | Result | Transfers to |
|---|---|---|---|---|---|
| 1 | Dashboard Playwright full suite | `3723721a` | Level-A disposable profile + production dashboard build (ledger 2026-12-10 wave) | **262 passed / 2 failed / 3 skipped** (267); remaining 2 environment/live-model-blocked, not HEAD defects | That commit/environment only — explicitly **not** to `e01df24e`/`703e6702` (ledger 2026-12-11/12 wave) |
| 2 | Targeted + smoke verification for the `e01df24e` pack wave | `e01df24e` (code baseline `96ef34e9`) | Source-tested at commit; not redeployed (ledger 2026-12-11/12 wave: drift exit 0, scripts 83, app/core 109, watchdog cold 10, secret-boundary PASS — supervisor-run) | PASS (targeted/smoke scope only) | The `93014002..2bb8e1d6` wave commits; **no live full-stack cert** |
| 3 | Fix verification (merge-conflict set) | `d77eb51d` | [programme report] focused suites | 11/11 + 7/7 [INFERENCE: suite identities not named in docs at drafting — see §8] | `d77eb51d` tree only |
| 4 | Feasibility dispatch with `exec_ceo` team-runner | `703e6702` | Level-A profile mirroring live `team-exec-ceo` | PASS (programme report; commit: "feasibility dispatch certifiable on standard stack", 52 profile tests green, `compose config -q` exit 0) | Level-A feasibility only — not live-stack certification, not CEO-worker activation (§3) |
| 5 | Live provider (Gemini) probe/feasibility | [programme report] | Live (Gemini authorized+working, §4) | PASS (programme report — not in docs) | Gemini path only; Groq 403 / Cerebras 402 (§4) |
| 6 | Scenarios A–E (first attempt) | `703e6702` | Disposable cert stack (Level-A+dashboard overlay, 18400/18000, DB 0049); live Gemini for A/B/E-live legs, fixture otherwise; 17 live completions | A PARTIAL (grant denied in-session) · B BLOCKED (silent stall) · C PASS activation · D BLOCKED (acked loss on replay) · E PASS live 3/3 — see amendment below | That run only |
| 7 | Scenario defect fixes + rerun slices B/D; A retry | `1e66b387` | Same cert stack re-raised at `1e66b387` | B fixture PASS (FAILED in 5s, no park) · D PASS (queued directive survives restart, no dupes) · A **BLOCKED(quota)** — Gemini free-tier daily limit (20/day) exhausted; catalog present in prompt, 0 grant denials, artifact chain unproven live | `1e66b387` cert stack only |

### Amendment 2026-12-28 — scenario run results (supervisor-recorded)

Disposable stack `aiat-cert-e01d` @ `703e6702`, then re-raised @
`1e66b387` (images rebuilt: orchestrator/api, tool-service,
team-runner/exec_ceo, message-router; DB `0049`). Live spend first run:
17 completions. Verdicts and defects (all defects fixed in
`c705aedb`/`7c66292d`/`1e66b387`, pushed):

- **A Software engineering (live): PARTIAL.** Feasibility→PDR ok after
  overlay env fixes (now upstreamed `c705aedb`); coding_worker
  dispatches SUCCEEDED at transport but live model invented tool names
  (`create_file`) → grant denied, 0 artifacts. Root cause: granted
  catalog never injected into prompt (product defect). Fix `7c66292d`:
  catalog from `request.tool_grants` in prompt + denial surfacing.
  Rerun @`1e66b387`: prompt_tokens rose (catalog present), **0 grant
  denials**, but Gemini quota 429-stormed before any tool call —
  artifact acceptance **not met**. Rerun recipe recorded in cert
  `CERT_ENV.md`. Operator action: paid/higher-quota key or wait for
  daily reset, then rerun Slice A only.
- **B Research (live): BLOCKED.** 1 completion, no tool calls, silent
  park in `FEASIBILITY_CHECK`; research stage unreachable (no
  research/browser worker or egress in Level-A profile). Stall defect
  fixed `1e66b387` (warn + 1 corrective retry → `unrecoverable_error`);
  fixture rerun PASS (FAILED in 5s). B itself remains blocked on
  worker/egress, not on the stall.
- **C Hiring (offline): PASS activation.** Level-A activation script:
  15/15 steps, `coding_worker` ACTIVE/evaluation approved; fixture
  task SUCCEEDED (plumbing only, 0 artifacts — labelled as such).
  True external-OSS hire not attempted (egress = operator decision).
- **D Failure/recovery: BLOCKED → PASS after fix.** First attempt:
  replay handler hit closed storage client, catch-all ACKed the loss
  (DB consistency itself PASS: no duplicate history/outbox). Fixes:
  ordered shutdown + infra-errors NACK/redeliver (`1e66b387`). Rerun:
  queued directive survives `exec_ceo` stop/start, processed on
  restart, terminal transition, hist/outbox counts exact (2/2).
- **E Multi-project: PASS (live).** 3/3 → `FEASIBILITY_REPORT` ≤10s,
  +7 completions, no cross-project contamination. Fixture leg stalls
  (fixture replies emit no tool calls — now terminates FAILED via
  B-path fix instead of parking).

**Gates/capabilities unlocked.** None lifted (§6 stands). Evidence
gained: Level-A `exec_ceo` feasibility dispatch is certifiable on the
standard profile; B/D resilience fixes verified live on cert; A
artifact chain pending quota. Scenario evidence does **not** transfer
to the live deployment or to `96ef34e9`.

### Amendment 2026-12-29 — Slice A PASS, Tier-1/Tier-2, Playwright cert, live `b410ea06`

| # | Gate / evidence | Commit | Environment | Result | Transfers to |
|---|---|---|---|---|---|
| 8 | Scenario A rerun (claim-on-inline `fc20739f`) | `63745d48` | Cert stack, OpenRouter free (probe-gated) | **PASS** — artifacts `csv_to_json.py` sha `bd4da913…` + tests, pytest passed, `attempt_count=1`, 0 grant denials | That run only |
| 9 | Research Tier-1 (activation + fixture flow) | `cb763fc7` fixes | Cert stack, fixture litellm | Activation ACTIVATED; flow COMPLETED; evidence PARTIAL (0 tool effects, no doc at fixture tier) | Plumbing only |
| 10 | Research Tier-2 (live evidence) | `352e3a08` | Cert stack, tool-service-only egress overlay, OpenRouter | **PASS** — RESEARCH_BRIEF DRAFT doc, preview/download sha-match, citations 5/5 matched 0 invented, SSRF blocked, worker egress negative | That run + commit only |
| 11 | Playwright full suite | `b410ea06` | Cert stack (dashboard `:ac1f437f`) | **265 passed / 0 failed / 2 skipped** (267; skips intentional) | That commit/environment only |
| 12 | Live deploys `5354690d`→`352e3a08`→`b410ea06` | `b410ea06` | Live `127.0.0.1:14000`, DB `0050` | PASS — backups+drills+rollback tags each window; login/health/diagnostics ok; prepare-only smokes INIT (projects 24→25→26) | Live deployment only |

Operator follow-ups (data, not code): persist `REDIS_INIT_PASSWORD`
and `AIAT_DEV_DASHBOARD_PORT=14000` in deploy `.env` (deploy windows
currently source/export them in-shell); when activating
coding/research workers live, apply cert-proven data sequence
(capability `file_write` row, assignment ceilings incl
`file_write`/`blob.upload`/`project.write`, registry re-provisioning).
Provider notes: Gemini tool loop incompatible via litellm
(thought-signature); Mistral key 402 no-subscription; NVIDIA
llama-3.1/3.3 EOL (qwen4 works). `NO-RELEASE` stands (§6 + ledger
addendum 2026-12-29).

---

## 8. Claims NOT verified from sources (explicit)

The following were carried from the programme brief / memory / agent reports because they are operationally load-bearing, but could **not** be traced to a doc or commit at drafting time. Do not quote them as established fact until verified:

1. **Gemini authorized+working (probe/feasibility PASS)** and **Groq
403 / Cerebras 402 billing attribution** (§4) — no ledger/doc entry;
   `/tmp/cert-eval-live-report.json` absent at drafting (checked on
this host). HTTP codes not re-derived from retained evidence.
2. **`d77eb51d` fix verification 11/11 + 7/7** (§7 row 3) — suite
identities and environment not in docs (the ledger's own 11/11 entries are unrelated mail-edge/evidence rows).
3. **Storage figures** (§5: ~109 GB build cache, prune freed ~0, disk
~78% free) and any `StorageClean` retention guidance — no StorageClean doc found in `mas/docs/`; figures are prior-agent reports only.
4. **Bare-model live-provider corpus 2/12 expected semantics** (§6) —
programme report; the ledger documents the 12-case harness and its
   `NOT_RUN` stub semantics, not a 2/12 live result.
5. **WS7 retire gate ≥11-28 + approval** (§6) — memory/programme
constraint; no WS7 reference found in `mas/docs/`.
6. **External-mail "DNS/TLS/targets" missing-evidence set** (§6) — the
ledger states conditional-on-scope status only.
7. **CEO scan-identity matcher mechanics** (§3) — `ceo.yaml`'s
local/null-pin shape is verified in-repo; exact identity fields and the (a)/(b) options' feasibility details are inferences from ledger waves 7–8, not code-read at drafting time.
8. **Duplicate-commit patch identity** `733dac10eb` ≡ `703e6702` (§1) —
stat/message/date equality verified; patch-for-patch identity not diffed.
9. **Compose-diff cleanliness for the §1 window** (§1 risks) — the
merge range's `docker-compose.yml` diff was not itemized here; window operator must diff before proceeding. Likewise, the "no live service changes for `opencode-runtime`/`pm-gateway`" rows carry over the prep §3 COPY analysis and were not re-derived for the merge range. 10. ~~**Scenario definitions/results**~~ — RESOLVED 2026-12-28: definitions from programme mission §7, results recorded in §7 amendment (programme reports, cert-stack bound).

Verified-by-command at drafting (for the record): migration diff
`96ef34e9..703e6702` empty; `703e6702`/`733dac10eb` stat equality;
live compose already contains `team-exec-ceo`; `ceo.yaml` local/null-pin shape; backup anchor `20261211-201111` present; cert-eval report absent at `/tmp/cert-eval-live-report.json` on this host.

*End of package (amended 2026-12-28; ledger updated same date). Future
amendments are dated, not silent edits.*
