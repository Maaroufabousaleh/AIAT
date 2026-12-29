# AIAT Controlled Utilization Mission Record — 2026-12-29

Baseline: `d0cf8883` (decision package) → live code `48d7e3f0`.
`NO-RELEASE` unchanged. This record covers the operator-authorized
workstreams: storage optimization, research-worker first activation,
coding G7 investigation, utilization demos, gate-resolution proposals.

## 1. Storage optimization (authorized selective cleanup)

Measured before/after every step (`df /mnt/c`, `docker system df`).
Preserved throughout: 47 running containers (live+cert at start), all
34 `rollback-*` tags, all 12 `mas_*` volumes, deployment backups,
HF model cache, cert volumes/tree (see §6 caveat).

| Step | Action | Result |
|---|---|---|
| 1 | `docker builder prune -f` | Build cache 66.03GB → 4.324GB (−61.71GB) |
| 2 | 133 obsolete image tags removed (explicit preserve-list: container-referenced + rollback + current) | Images 104.7GB → 44.45GB (198 → 67 tags) |
| 3 | Stale dashboard `.next/dev-*` (8 dirs) | −2.4GB direct on C: |
| 4 | `uv cache prune` (unreferenced only) | −182MiB (24GB live-referenced, retained) |
| 5 | Integrated disposable worktree removed (354MB) | main/deploy/cert trees kept |
| 6 | 16 dangling non-`mas_*` volumes removed | Volumes 6.636GB → 1.726GB, reclaimable 0B |
| 7 | `npm cache clean`, `pip cache purge` | −0.8GB / −1.2GB |

**Totals:** ~106GB reclaimed inside WSL (`/` avail 726G → 832G).
Returned to Windows: only ~2GB immediately (C: 14G → 16G free), rising
to 33G free observed later (sparse reclaim). **The 80–100GB-on-C:
target requires vhdx compaction** — prepared, NOT executed (needs its
own maintenance window; stops both stacks):

1. Inside WSL: `sudo fstrim -v /`.
2. Windows: `wsl --shutdown`.
3. Hyper-V `Optimize-VHD -Mode Full` (Admin) or diskpart
   `compact vdisk` on the ext4.vhdx.
4. Restart WSL; live up `--profile mail-local` from deploy dir; verify
   14000/18400 logins; re-measure C: (expect up to ~100GB returned).

Retention policy adopted: weekly `docker builder prune --until 168h`;
keep latest 2 rollback generations/service + current (older
`rollback-pre-*` only with explicit approval); stop per-commit SHA
tags on shared daemon; weekly `uv cache prune`; delete `.next/dev-*`
after use; backups keep last 5 (currently 309MB total).

## 2. Research worker — first governed activation (LIVE, PASS)

Worker `955b6d66…` is **ACTIVE** (`evaluation_status=approved`,
identity `IDENTITY_ACTIVE`, grants provisioned incl. declared
`web_search/web_fetch/document.get_latest/blob.upload` + identity/mail
toolset). Sequence used supported APIs only (company manifest apply →
steward scan/candidate/certify/approve/rollout → evaluate → CEO human
approval for CONDITIONAL verdict → ACTIVATE). Four shipped defects were
found on live and fixed en route:

1. **Conformance timeout** (`65234481`): 10s hardcoded for non-OpenCode
   transports → 180s parity (wasmtime stays 10s).
2. **Builtin profile pin** (`fd849da9`): candidates resolved no model
   profile → probe fell back to `auto` fleet alias; now pinned profile
   travels on the probe request (snapshot untouched).
3. **Probe tool thrash** (`99e9475b`): builtin offered 61 catalog tools
   despite empty grants → denied-tool loop burned 20 iterations;
   now grant-filtered offering + probe turn bound 2. Certify 180s→46s.
4. **Identity reconcile poison** (`48d7e3f0`): outbox replay crashed on
   a deleted July test worker (FK violation), blocking *every*
   activation; unknown-worker events now skipped with cursor advance +
   trace. Identity stack itself was healthy — orchestrator had been
   launched without the stalwart overlay env (`AIAT_COMPANY_ID`,
   client key/url absent) and with `MAS_ENVIRONMENT=production`
   rejecting the internal http URL. **Config decision recorded:**
   live orch now runs the shipped local profile (`MAS_ENVIRONMENT=
   development` + `AIAT_IDENTITY_REQUIRED=true` + company id persisted;
   identity gate remains enforced; dev overlay itself specifies this
   combination). Rollback path: backup `20261229-150607-pre-identityup`.

Loopback delivery verification completed the identity gate
(signed APIs), then ACTIVATE → 200.

Utilization-found follow-on fixes (deployed same day): provider
route repair — `omniroute-coding` alias bypassed the hanging
OmniRoute virtual combo to probed fast OpenRouter
`nvidia/nemotron-3.5-lightning:free` (`186270e9`, 0.9s completions;
research wall 888s→34s across runs) — and RESUME re-execution
(`1bbee8f8`, §5 Demo D).

**First governed assignment** (run `65a7e0b5…`): SUCCEEDED attempt 1,
888.5s wall, 17/17 tool effects COMPLETED (10× web_search, 7× web_fetch),
report on dry-climate garden irrigation with **4/4 citations matched,
0 invented**. Honest quality notes: quantified claims tied to fetched
pages; one truncated sentence; thin mulching section; source mix
1 extension + 3 blogs; 2 fetch slots spent on search-result pages.
Usage rows record tokens/cost as 0 (`litellm/omniroute-coding`
attribution present) — cost accounting not observable via API.
An initial payload with a non-offered capability requirement was
rejected pre-execution (`NOT_READY`, 0 spend) and corrected.

## 3. Coding worker — G7 docket (decision presented; activation NOT executed)

Done: `file_write` capability drift fixed properly — seeder now
reconciles `required_tools` on re-seed (`688918f1`, deployed; live
`qa.code_implement` verified 5 tools incl. `file_write`).

Not done (gate): coding activation. **Pin reality:** live runtime is
OpenCode **1.17.13** (custom image, manifest pin 1.17.13); the 6 scanner
rows are against the never-deployed **1.18.21-r4** candidate. Findings
summary (Dec-10 dispositions exist; gate flips only via recert revision):
semgrep mostly unreachable in AIAT graph (test-only `shell:true`, adapter
wildcard-deny + MCP-facade-only, prompt_async-only) + one real runtime
defect (`OC-PROJECT-CONFIG-PLUGIN-01`, mitigated by
`OPENCODE_DISABLE_PROJECT_CONFIG=true`, verified on 1.17.13 image);
trufflehog 53 unverified FPs (operator to confirm none was ever live);
actionlint/zizmor/curl-pipe rows are upstream-CI trust only. New public
disclosure: MCP-OAuth RCE `>=1.0.137,<=1.18.32`, patched 1.18.33 —
AIAT reachability assessed likely nil (own signed bridge, no upstream
MCP OAuth) but must be dispositioned explicitly in any recert.

**Operator decision required (pick one):**
- **A. Recertify the live 1.17.13 source** (snapshot+scan+dispositions+
  runtime probe on built image; aligns gate with deployed reality;
  medium effort, scripted).
- **B. Upgrade to v1.19.6** (last 1.x; contains ≤1.18.33 fixes
  [INFERENCE — verify in recert]; full rescan + adapter fixture/
  permission re-verification; higher effort/risk). v2.x not recommended
  for this gate (major surface changes).
- **C. Accept residual risk for exact pin** via signed decision
  (input to recert revision; does not itself flip gate): scope
  personal-internal-only, 90-day expiry, residuals R1 upstream
  CI/release trust, R2 shell-capability containment invariants,
  R3 flock API misuse conditions. Draft text retained in mission
  transcript (G7Investigate §6); signing + A/B recert revision still
  required before coding activation.

Until then: coding_worker stays INACTIVE; team-runner coding paths
(dept teams) remain the supported coding route (see demos).

**Outcome (same day): operator selected Option B.** v1.19.6 verified
authentic (tag `f4e363c8`, npm `latest`, GHCR manifest `84ecafcb…`
digest-pinned, in-toto attestation present); both 1.18.x security
fixes are ancestors (MCP-OAuth 1.18.33, `/global/upgrade` 1.18.22);
permission/config schemas unchanged from r4 baseline. Isolated
certification (`2026-12-29-v1.19.6-r1`, commits `f2a1d47d` +
`74c10956`): AIAT-built image (uid 10001), semgrep 326 /
trufflehog 52 classified (49 fake-fixture, 3 upstream-test, 0
indeterminate) / skillspector 100% coverage on 5 security subtrees /
syft SBOM 2424; runsc probes pass (health/doc/session/prompt_async/
abort, egress denied); boundary regression 110/110; interface
fixture regenerated (`PENDING_REVIEW`). Gate:
**PASS_RECOMMENDED_PENDING_OPERATOR_ACCEPTANCES** — remaining
operator acceptances: (1) semgrep path-traversal/spawn audit class
under sandbox+bridge mitigations (r4-style); (2) skillspector
heuristic classes (21 HIGH/16 MEDIUM pattern classes in inspected
upstream code). Live runtime untouched (still 1.17.13).
Activation sequence prepared: Dockerfile/compose re-pin to 1.19.6
(tarball SHA-512), fixture approval flip on acceptance, steward
candidate→scan→certify→approve→rollout→evaluate→ACTIVATE (coding
capability already reconciled live), grants verify, Scenario B.

## 4. Gate resolution proposals (PROPOSED — not enacted)

- **G2 Kata:** matrix reading governs — `OPTIONAL_UNVERIFIED`,
  class-only (`vm_isolated`); not a prerequisite for default gVisor
  `sandboxed` scope. Fill blank matrix decision row + scope qualifier
  in flat "Open" listings. WSL smoke PASS suffices personally; native
  KVM certificate needed only for the class claim.
- **G13 Mail:** 2026-09-13 live certification governs default
  Cloudflare/Resend path (`PASS_FOR_DEFAULT_SCOPE`); operator-package
  §6 row superseded for default scope. Open only for optional
  Stalwart/R2 profiles + broader outage/restore + hiring-lifecycle
  integration (never certified).
- **G14 WS7:** criteria genuinely absent from repo (exhaustive grep);
  identity undefined. Proposed-NOT-ENACTED minimal criteria:
  identification record → date bound → operator approval → zero active
  refs → data disposition → rollback → retirement certificate in
  `mas/docs/provenance/`. Until identified, treat as unverified
  programme constraint blocking nothing traceable.

## 5. Utilization demos (live, measured)

First run was blocked mid-session by provider-route degradation
(`omniroute-coding` → OmniRoute virtual combo hung on
`theoldllm/GPT_5_4` 120s timeouts; fallback chain names rejected by
LiteLLM; `gemma-4-*:free` 429 upstream). Route repaired same day
(litellm alias → probed OpenRouter `nvidia/nemotron-3.5-lightning:free`,
0.9s completions, tool-calling verified; `186270e9`). Governance
machinery behaved as designed throughout (snapshot-bound teams,
retry gate `RUN_RETRY_EFFECTS_REVIEW_REQUIRED`, exactly-once doc
creation, key separation). Per-demo first-run results:

- **A Planning/delegation — PARTIAL.** CEO feasibility on
  `639d954a…` produced only the 78-byte deterministic stub
  (`FEASIBILITY_REPORT 902c204d`, DRAFT/PENDING, sha `9cf2579d…`) after
  restart + manual resume; two CEO re-directives each died on LLM
  iteration 2 (589s/487s, empty infra exceptions, router log-only
  NACK, empty DLQ). Usage recorded: 24,997 tokens / $0.1267.
- **B Software dev (isolated repo) — BLOCKED, 0 files.** CEO has no
  delegate-to-team tool (handoff finished with no delegation); direct
  team TASKs require orchestrator-minted model snapshots (no standalone
  API — by design); snapshot-reused subtasks failed on LLM infra
  (empty exceptions ~488s). Genuine capability gap recorded (§6);
  governed coding path remains G7-gated (§3).
- **C Review+correction — BLOCKED (provider).** Correction dispatch
  on research run `65a7e0b5` fetched 10 pages successfully, then died
  on synthesis (`MODEL_PROVIDER_ERROR` invalid gemma model, 620s);
  canonical retry correctly 409-gated on durable effects; one fresh
  dispatch failed identically in 120s. Usage rows 0 tokens (known
  zero-record caveat).
- **D Recovery — mechanism found defective, fixed.** `docker restart
  mas-team-exec-ceo` at +36s: healthy in ~13s, directive redelivered
  as RESUME, CEO ack-only no-op (work lost; manual resume+confirm
  required). Exactly-once held (1 doc, 1 transition, empty DLQ).
  Fix `1bbee8f8`: CEO RESUME now re-executes in-flight directives
from checkpoint (idempotent; terminal/pending-confirmation ack-only
preserved).

**Reruns (post-repair):** A+D **PASS** — new project `33034ad9…`,
restart at +17s, poll-only auto-recovery (zero manual interventions
after restart), exactly 1 doc: `FEASIBILITY_REPORT 8fdd2b2f…`
**APPROVED** v1, 3973B real body, sha256 `906522b1…`, state
`FEASIBILITY_REPORT` (human gate PENDING, not taken), 2 transitions
no duplicates, directive→transition 24s, 34,898 tokens / $0.18781
recorded. (Doc timestamps fall inside the restart window;
RESUME re-handling followed on reconnect — completion exactly-once
either way.) C correction rerun exposed a new defect: run
`e85329fd…` **SUCCEEDED with empty output** after 19/20 empty
`web_search` results and 0 fetches (40.4s) — no completion gate on
non-empty output. Root causes found and fixed (`d8e511cf`,
`850d5e09`, deployed): OUTPUT_EMPTY completion gate (empty success
without artifacts now FAILED retryable) and the search backend —
`web_search` used the DuckDuckGo *Instant Answer* API (200+empty for
natural-language queries by design), replaced with DDG lite→html
scrape fallback chain (SSRF guards reused, explicit errors instead of
silent empty). Final correction verification (run `8fa8bd6e…`):
SUCCEEDED in **34.0s**, real non-empty revised output (4182 chars),
Mulching expanded with a fetched-this-run MDPI 2022 source (1 new
citation matched this-run; 4 carried citations from the original run
unmatched-this-run, 0 invented); the earlier-reported "truncated
sentence" was a display artifact — source DB text was complete and
remains so in the revision.

C: free 33G → 32G across the demo session (no demo writes to host).

### CEO delegation feature (primary delivery, same day)

Governed delegation implemented + deployed (`4c357954` endpoint/tool/
dashboard, `b482ddb7` chat routing, `27088672` predicate, `6bc8e06d`
multi-turn loop, `fd49e8fe` project binding, `110635c4` payload
normalization, `a34993e3` team alias binding): CEO chat (deterministic
delegate command AND conversational prose) creates orchestrator-
validated delegations; execution rides `_dispatch_worker_run`
(server-side snapshot minting, ceilings, budgets, idempotency);
legacy `/tasks` hardened. Acceptance on live:

- **Scenario A deterministic chat PASS**: `/ceo/message` delegate →
  delegation `38a8aef6…`, run SUCCEEDED 44s, citations 3/3, RESULT
  presented by CEO. **Conversational PASS**: prose + UUID → LLM tool
  delegation `599a0e62…` principal=ceo, team canonicalized, run
  SUCCEEDED 55s, citations ≥1 fetched-matched (quality note: some
  unfetched citations incl. one truncated URL — small-model variance).
  UUID-less prose: safe narration/no-binding (PARTIAL; clarifying
  question achieved in one run, routing narration in another).
- **Scenario E PASS**: deficient delegation (0 effects/citations)
  detected → correction delegation with fetched sources (≥2 matched,
  0 invented).
- **Scenario D PASS**: exec_ceo restart mid-delegation → exactly-once
  completion + post-restart CEO presentation, poll-only.
- Negatives PASS: INACTIVE dept_qa delegation 403; `worker_id` field
  422 `extra_forbidden`.
- **Scenarios B/C-full pending** coding activation (G7 operator
  acceptances, §3 outcome). API-fallback delegations also PASS
  (operator principal) en route to chat fixes.

## 6. Incidents and residuals

- **Cert frozen tree lost → reconstructed:** `/tmp/aiat-cert-e01d`
  disappeared during the storage window (cause **undetermined** —
  evidence: distro reboot 14:49 + graceful container exits same
  window, no deletion commands found in shell snapshots, other /tmp
  content survived). Tree reconstructed at **persistent path**
  `/home/maaro/aiat-cert-e01d` from verified HEAD `55b4c755` with
  env/overlay rebuilt file-to-file from container inspects (values
  never printed); stack healthy (13 services), DB evidence preserved
  (35 projects incl. Tier-2 series; coding+research ACTIVE). One cert
  operator key was inadvertently echoed in agent output during
  reconstruction and **rotated** in G7 Step 0. Lesson adopted:
  certification environments never live solely in `/tmp`.
- Candidate-generate HTTP 500 orphan defect — **FIXED** (`77aa248f`):
  atomic single-transaction create with bundle reuse, idempotent
  replay (200), clean 409 + populated failures on conflict.
- Capability seeder drift — **FIXED** (`77aa248f`): all 8 declared
  fields reconciled same-id on re-seed (snapshot-impact argued;
  residual: `_bootstrap_external_steward` still keys on
  `source_repo != "local"`).
- `test_worker_steward_contract` — **FIXED** (`77aa248f`): real
  predicate drift (research canonical repo miscounted external),
  proven in clean worktree; script now mirrors canonical-AIAT helper.
- Feasibility stub clarity — **FIXED** (`77aa248f`): `[STUB]`/
  `STUB_PLACEHOLDER`/`Verdict: PENDING`, backstop never approves stub
  in place, feasibility endpoint `is_stub/is_complete`.
- **CEO delegation gap — CLOSED** (§5): `department.delegate` tool +
  orchestrator delegations endpoint + chat routing (deterministic
  api-owned branch and conversational LLM path) deployed and
  acceptance-proven. Residuals: per-delegation confirm-token branch
  not implemented (`approval_required` hard-403, budgets clamp);
  completion notification lazy-on-read; no automatic QA fan-out/
  correction loop (correction = follow-up delegation by design);
  dashboard delegation card is read-only (no create UI/graph);
  chat payload carries no project_id (LLM resolves from text;
  UUID-less prose may narrate instead of asking — model variance).
- **Deterministic stub masking:** COO recovery creates a PENDING stub
  feasibility doc when the LLM path is down — visible as DRAFT in UI;
  operators must not read stub existence as feasibility completion
  (state stays `FEASIBILITY_CHECK` until real aggregate APPROVED doc).
