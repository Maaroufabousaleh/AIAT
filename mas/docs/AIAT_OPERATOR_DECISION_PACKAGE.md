# AIAT Operator Decision Package — controlled personal utilization & release gates

**Status: DECISION PACKAGE (2026-12-29). `NO-RELEASE` stands.**
Baseline: repo HEAD `e1c0d63a` (code `d99dced3` deployed live), live
dashboard `127.0.0.1:14000`, cert stack `aiat-cert-e01d` @ `b410ea06`.
Sources: `AIAT_CURRENT_RELEASE_LEDGER.md` (2026-12-29 addendum),
`AIAT_OPERATOR_ACTION_PACKAGE.md`, `Docs/current/P0_RELEASE_SCOPE_MATRIX.md`,
`P0_NATIVE_LINUX_EXIT_RUNBOOK.md`, `AIAT_FACTORY_REMOVAL_DECISION_PACKAGE.md`,
live read-only audit 2026-12-29, storage audit 2026-12-29. Costs are
**not stated in docs** unless marked; every procurement is needs-quote.

**Headline classification:** every gate in §3 is release-certification
evidence. None blocks controlled personal internal use *as such*
(personal/internal-use programme, `AGENTS.md`). The exceptions where a
capability is disabled by design are noted per gate. Deployment ≠
certification; nothing here lifts `NO-RELEASE`.

---

## 1. Safest supported configuration for controlled personal utilization — TODAY

You can begin real projects through the dashboard/CEO path **now**,
without activating any worker row and without bypassing governance:

| Capability | Works today? | Path (all live-verified) |
|---|---|---|
| CEO chat, project create/transition, feasibility → `FEASIBILITY_REPORT` (APPROVED, persisted blob, preview/download sha-match) | ✅ | Dashboard → `team-exec-ceo` runner (`AIAT_CEO_API_KEY` only, key-separated) → csuite tools. Independent of the `ceo` worker row |
| Human approvals/confirmations (destructive actions bound-token confirm/cancel) | ✅ | Dashboard CEO chat pending-confirmation flow (cancel path proven live; never auto-confirm destructive) |
| Department team work via team-runners (`dept_production`, `dept_qa`, … 11 runners up) | ✅ as team execution | Team-runner message path; `dept_production` carries research tools in team yaml, worker-key only |
| Governed `WorkerRun` execution (certified adapter/shell/bundle per worker) | ❌ until §2 ladder | All 42 live workers INACTIVE; grants `[]` pre-activation (expected — activation auto-provisions) |
| Research brief flow (governed, citations) | ⚠️ after §2 ladder for research_worker | Cert-proven end-to-end (Tier-2 PASS); live data gaps listed in §2 |
| Coding artifacts (governed) | ⚠️ after §2 ladder for coding_worker | Cert-proven (Slice A PASS); live data gaps listed in §2 |

**Safety posture of this configuration:** tool-service is the only
egress-bearing service (prod compose networks `internal+workers+public+
sandbox_gateway`); team-runners sit on internal-only `workers` network
and reach the internet only via tool-service's SSRF-guarded
`web_search`/`web_fetch` (private-IP/localhost blocked, proven live).
CEO key and worker key are never co-resident. Grant mediation, claim
fences, company ceilings, and approval tokens all remain enforced —
utilization does not require relaxing any of them.

**Recommended first real projects:** (1) one feasibility-scoped project
through CEO chat (proven, ~80–110 s); (2) document-driven work (PDR/CDR
deterministic recovery paths live); (3) only then climb the §2 ladder
for coding, then research, each verified by a small real task before
relying on it.

## 2. Controlled live activation ladder (coding → research; CEO row NOT recommended)

Live readiness (read-only audit 2026-12-29): all workers INACTIVE,
`evaluation_status=compatibility_pending_governance`, stewards
`PROVISIONING` with 0 candidates, tool-service grants `[]`.
Tool-service registry itself is healthy (143 tools incl. `file_write`,
`web_*`, `blob.upload`). Exact gaps and steps — identical shape for
coding and research, differences noted:

1. **Fix live data (API; no dashboard UI):**
   - coding only: `qa.code_implement.required_tools` in DB lacks
     `file_write` (shipped yaml + cert set have it; seeder reuses rows
     by name). Re-import via `PUT /capabilities/workers/{id}`.
   - research: capability already exact (`web_search, web_fetch,
     document.get_latest, blob.upload`) ✓.
   - Both: **no company assignment row exists** (only 11 chief/admin
     rows, empty grants). Create via company manifest apply
     (`POST /companies/{id}/manifest/apply` — no direct assignment
     PATCH): coding ceiling `{opencode.workspace_read/write/pytest,
     file_write, blob.upload}` + `project.write` permission; research
     ceiling `{web_search, web_fetch, document.get_latest, blob.upload}`.
     (Cert lesson: missing ceiling entries fail closed with
     `COMPANY_ASSIGNMENT_GRANT_EXCEEDED` — align first, dispatch second.)
2. **Steward governance (API; dashboard BFF `/api/governance/stewards/…`
   exists):** candidate → certify → approve → rollout advance →
   sets active adapter/bundle/shell/capability snapshot. Cert-proven
   sequence (Tier-1 ACTIVATED with all steps PASS).
3. **Evaluate (dashboard Hiring Board ✓ or API):**
   `POST /capabilities/workers/{id}/evaluate` → must reach
   `evaluation_status=approved` (Dashboard disables Activate until then;
   server enforces for external workers).
4. **Activate (dashboard ✓):** Hiring Board Power button →
   `PATCH …/status {action: ACTIVATE}` (operator key). Server re-checks
   blockers and **auto-provisions declared grants** into tool-service —
   grants `[]` today is expected, not a separate step.
5. **Verify (read-only):** worker health endpoint + tool-service grants
   endpoint == declared set; then one small real task (coding: tiny
   file+test; research: brief with citations mapped to fetches).

**CEO worker row — do not activate.** Blockers: no steward (404),
`source_repo=None`/`version_pin=null` (needs operator choice: external
provenance manifest with pin, or first-party deterministic-OCI identity
family — operator package §3), `CSuiteAgent` is not on the canonical
`ProcessAdapter`/OCI conformance path, no model profile. None of this
is needed: the exec_ceo team-runner already delivers CEO
chat/feasibility/report flows today with correct key separation.
Row activation is the highest-risk, lowest-value path.

**Order:** coding first (Slice A artifacts cert-proven), research
second (Tier-2 cert-proven incl. ceilings `file_write`/`blob.upload`
alignment), CEO row never (unless identity decision §4 OD-2 is taken).

## 3. Release gates G1–G14

Legend: **Blocks** = personal utilization (U) or release only (R).
Costs: none stated in docs → needs-quote.

### G1 Native-Linux release host — R only
- **Purpose/requirements:** exit 0 only on native Linux + Docker/Compose
  v2 + registered `runsc` + clean tree + 10 digest refs (`P0_NATIVE_LINUX_EXIT_RUNBOOK.md:50-54`); decision changes only with current evidence on every row + frozen commit (`:163-168`).
- **Human actions:** provision native host; frozen checkout; runbook §1
  commands (`check_release_environment.py --require-native-linux`,
  `check_image_provenance.py --live`, `check_release_ledger.py --live` last).
  Retained GitHub run `32541110299` does not certify an operator host; `ubuntu-slim` unacceptable; don't rerun unchanged gVisor CI.
- **HW/creds/cost:** native host spec **not specified — decision needed**; needs-quote.
- **Verify:** `/secure/aiat-native-release-preflight.json` etc. (runbook `:23-40`).
- **Dependencies:** prerequisite for G2/G3/G6/G12/G8-native; parallel with G5/G6 procurement once host exists.

### G2 Kata `vm_isolated` proof — R only (one class)
- **Purpose/requirements:** KVM-capable host, pinned Kata runtime/VMM, immutable images, bounded network/fs, cleanup/recovery evidence (`P0_RELEASE_SCOPE_MATRIX.md:229-233`); no downgrade to gVisor/runc (`:195`).
- **Human actions:** record classification first — matrix says `OPTIONAL_UNVERIFIED` (`:195`), operator §6 lists open; row blank (`:388`). Resolve conflict, then provide KVM host. Exact commands **not specified — decision needed**.
- **HW/cost:** KVM host; needs-quote.
- **Verify:** evidence artifact **not specified**; WSL guest-smoke is explicitly not certification (`:233-235`).
- **Deps:** G1 hard prerequisite. Personal/dev Kata smoke already works.

### G3 Image identity / SBOM / scan / clean native build — R only
- **Purpose/requirements:** 10 immutable refs + matching SBOM/scan/disposition on cert host (`:197`); provenance exit 0 only when digests match RepoDigests (runbook `:42-48`).
- **Human actions:** fill private lock from `production-image-lock.example.env`; build both tool-service profiles; record digests/SBOM/scans (runbook `:71-102`).
- **Verify:** `/secure/aiat-image-provenance-live.json`. **Deps:** G1 (supplies its 10 refs).

### G4 Provider-backed live dispatch — R + gates the capability itself
- **Purpose/requirements:** real provider completes a worker run end-to-end; no numeric threshold in docs (**decision needed**). Live dispatch is operator-authorized per run (standing triple-gate pattern).
- **Human actions:** authorize deliberate live runs; spend is operator's. Gemini path works; Groq 403/Cerebras 402 billing-blocked (attribution unverified). Prices needs-quote.
- **Verify:** retained live-run artifacts (prior examples ledger `:817,859-867`); new artifact name **not specified**.
- **Deps:** G7 (activation), G9 quota. Note §1 CEO/team paths already work today without this gate.
- **Utilization note:** cert Tier-2/Slice-A used free-tier OpenRouter successfully; a paid/higher-quota key is a comfort upgrade, not a prerequisite.

### G5 Provider KMS/SSE (OCI) — R only
- **Purpose/requirements:** real OCI bucket + Vault/KMS; live adapter PUT/read/checksum/multipart/abort/delete/zero-residue; live config fails closed unless `SSE_KMS` explicit (`:198,113-114`).
- **Human actions:** procure OCI+KMS; set `OCI_REGION/NAMESPACE/BUCKET/KMS_KEY_ID`; run `check_object_store_oci_sse_kms.py --live --json`.
- **HW/cost:** needs-quote. AIAT-owned credentials boundary already closed locally (`:207`).
- **Deps:** independent; parallel with G1/G6 procurement.

### G6 Clean-host bootstrap + DR restore — R only
- **Purpose/requirements:** bootstrap+restore on clean host, scalar evidence, zero residue, after scope decisions + native host (`:205`); runbook §5 exercises (shutdown/lease/DLQ/restart/resume).
- **Human actions:** scope decisions first; exact DR command sequence **not specified — decision needed**. Daily local restore drills passing do not close this.
- **Deps:** G1 + scope decisions.

### G7 Scanner sign-off (OpenCode v1.18.21 r4, 6 rows) — R + blocks coding/tester activation
- **Purpose/requirements:** no activation on unreviewed/unreproducible scans (`:355-356`); flip requires re-certification revision on remediated candidate; `technical_gate=blocked` until then (ledger `:63-65`). Human dispositions for the 6 rows recorded 2026-12-10; upstream defects remain.
- **Human actions:** choose newer upstream vs operator fork (`:203`); remediate → new snapshot/image/re-scan/re-cert revision. Coding agent must not auto-accept risk.
- **Verify:** new revision under `mas/docs/provenance/opencode-candidate/…-r4/`.
- **Deps:** independent of G1/G5; prerequisite for G4 activation claims and any live coding activation beyond cert-contained proof. **Parallelizable now** (the one code-work gate).
- **Utilization note:** cert Slice-A PASS used the already-certified coding path on cert stack; G7 gates *live* coding-worker activation claims — sequence §2 coding ladder after disposition choice if you want governed live coding runs beyond team-runner work.

### G8 Live full-stack certification at current code — R only
- **Purpose/requirements:** commit/environment-bound results; Playwright 265/0/2 @`b410ea06` is cert-stack only and does not transfer to live.
- **Human actions:** supervised window (disposable HEAD stack + live stack); acceptance counts beyond suite pass **not specified — decision needed**.
- **Deps:** G1/G3/G4/G7 legs.

### G9 Bare-model corpus (12-case) semantics — R only
- **Purpose/requirements:** harness exists (12 cases, `NOT_RUN` stub semantics); live run operator-gated, 12-call budget, no retries. Acceptance threshold **not specified**; "2/12" figure is unverified programme report.
- **Human actions:** `check_certification_eval.py --provider live --confirm-live` + env gate. Expected report `/tmp/cert-eval-live-report.json` absent at drafting — treat any copy as secret-adjacent.
- **Deps:** G4 authorization.

### G10 Scenario evidence freshness — R only
- **Status:** A PASS, Tier-1 PASS(plumbing)/PARTIAL(evidence), Tier-2 PASS, Playwright 265/0/2 — all 2026-12-29 cert-bound (§7 rows 8–12). Gate row remains listed open in operator §6; closeout needs the §8/G8 live-stack legs, not more cert reruns. No operator action beyond G8.

### G11 YouTrack ACTIVE human command — R only
- **Purpose/requirements:** live PM-provider command under human authority; mocked conformance + ACTIVE governance tests pass; live acceptance criteria **not specified — decision needed**.
- **Human actions:** operator executes ACTIVE command against live YouTrack (single governed rollout scope, `PM_INTEGRATION_PLAN.md:3`); needs live instance + token. Cost not specified.
- **Deps:** none known; parallel with G1/G5. Mocked/local PM paths usable personally today.

### G12 Network-boundary native closure (`DEF-2026-07-14-036`) — R only
- **Requirements:** post-fix native-Linux negative test + DNS/TCP/HTTP denial + positive control-plane evidence (ledger `:1849-1852`). WSL matrix passes locally (11 runners, 2026-12-11).
- **Human actions:** on G1 host run `check_network_boundary.py --live --json` (runbook `:131-137`), append closure record. **Deps:** G1.

### G13 External mail DNS/TLS — UNRESOLVED DOC CONFLICT (operator must rule)
- Operator §6: conditional on email in release scope; evidence "does not exist in the ledger". Matrix: default Cloudflare/Resend path `PASS_FOR_DEFAULT_SCOPE`, no action required (`:199`, decision 2026-09-13).
- **Human action:** record which source governs. Optional Stalwart/R2 + outage/restore evidence either way. Blocks only an external-mail release claim; default path certified for bounded scope per matrix.

### G14 WS7 retire — criteria absent from docs
- Only "≥11-28 + approval" tagged unverified programme constraint (operator §8). Requirements/procedure/evidence/cost **not specified — decision needed**. Treat as unverified until cited; ledger lists it open.

### Deferred/closed (not gates)
Live self-improvement `DEFERRED` (must stay disabled; promotion needs operator signal/budget/approval setup); direct Firecracker `DEFERRED` (2026-09-19); MinIO/SeaweedFS wave closed; AIAT-owned credentials boundary closed locally. Protected memory files hygiene decision outstanding (`:204`).

## 4. Operator decisions (not release gates)

| # | Decision | Recommendation / status |
|---|---|---|
| OD-1 | Factory deletion (`adapter_factory.py`, 446 lines) | **Do not delete yet.** Six written statements required (window elapsed or waiver, wrapper/fork disposition, COMPATIBILITY_ONLY acknowledgement, rollback, 79 test sites kept green, fresh prover 0 unapproved). Blocks nothing; hygiene only. |
| OD-2 | CEO worker identity (§2) | Record (a) external pin manifest or (b) first-party OCI identity. Until then `ceo` row stays INACTIVE — by design, no utilization impact (§1). |
| OD-3 | Live coding/research activation | §2 ladder. Coding first, research second. No cost (data ops + operator time). |
| OD-4 | Provider keys | Gemini paid = needs-quote (also: Gemini tool-loop incompatible via litellm thought-signature — OpenRouter free is the proven cert path). Mistral subscription = operator commercial decision (402 today). Groq/Cerebras billing optional, not mandatory. |
| OD-5 | Deploy `.env` persistence | **DONE 2026-12-29** (keys persisted by name, proof-recreate on 14000; backup `20261229012104-pre-envpersist`). |
| OD-6 | WS7 retire | See G14 — unverified constraint; needs a cited decision record. |

## 5. Storage verification — prior claims vs measured reality (2026-12-29)

**Before-record:** the only host-storage figures in docs are the operator
package §5 self-declared **unverified prior-agent reports** ("~109 GB build
cache, largely shared-layer accounting: prune freed ~0, disk ~78% free";
§8 confirms unverified, no StorageClean doc found). **No "109.9 GB" figure
exists anywhere in the repo.** No primary measurement record was kept.

| Claim | Measured now | Verdict |
|---|---|---|
| ~109 GB build cache | Build cache **66.03 GB** total (816 entries); images **104.7 GB** | Not reproduced — 109 plausibly conflated images+cache [INFERENCE]; unverifiable |
| Mostly shared layers; prune frees ~0 | Shared **4.318 GB** vs Private **61.71 GB**; reclaimable **61.71 GB (93%)** | **Contradicted today** — cache is per-build private duplicates (dozens × 1.422 GB) |
| Disk ~78% free | WSL `/` 727G free (72%) **but `/mnt/c` 16G free of 925G (99%)** | Misleading — ignored the drive WSL lives on. **C: pressure is the binding constraint** |
| Retention guidance | None found (confirmed) | Not done |

**Current totals:** images 104.7 GB (198 tags, 38 active, 0 dangling;
76.24 GB reclaimable incl. deliberate `rollback-*` tags); volumes 6.637 GB
(4.91 GB reclaimable; `mas_*` ≤719 MB, protected); uv cache 23 GB; HF cache
6.6 GB (16 models, shared blobs — do not sum per-model rows); npm 2.1 GB,
pip 1.2 GB, pnpm store 525 MB (single shared store ✓); venvs 389 MB + 379 MB;
cert frozen tree 911 MB (incl. 590 MB flat npm dashboard copy — same
lockfile as main pnpm tree, different installer layout); dashboard `.next`
4.2 GB on C: (~3.5 GB stale `dev-*` dirs); backups 309 MB (7 near-duplicate
~45 MB dumps); main dashboard `node_modules` unmeasured (9p `du` timeout —
shared store 525 MB + frozen-copy 590 MB bound it [INFERENCE]).

**Optimization verdict:** deduplication that exists is real (single pnpm
store, single uv cache, shared HF blobs, tagged-image ID sharing), but the
prior "nothing reclaimable" conclusion is **not supported**: ~138 GB is
labeled reclaimable across images+cache. Ranked opportunities (operator-
approved window only, none executed): (1) inactive image tags up to
76.24 GB — keep live + latest rollback, review cert-series; (2) build
cache prune 61.71 GB — low risk, costs rebuild time; (3) uv archive 23 GB;
(4) zero-link volumes 4.91 GB (`mas_*` excluded); (5) stale `.next/dev-*`
~3.5 GB on critical C:; (6) HF 6.6 GB as needed; (7) backup rotation.
**Act before C: fills** — at 16 GB free, builds/deploys are at risk
independent of WSL-internal free space.

## 6. Recommended execution order

**Now (utilization, no decisions needed):** start real projects via §1;
trial coding ladder (§2) when governed coding runs are wanted.

**Parallelizable immediately:** G7 disposition choice + re-cert revision;
G5 KMS procurement (needs-quote); G11 YouTrack command definition;
OD-1/OD-2 written decisions; §5 storage window (operator-approved).

**Serial after native host exists:** G1 → {G2, G3, G6, G12, G8-native}.
Procure G1/G5 in parallel. Resume rule (matrix `:396-401`): only after a
missing prerequisite materially changes; run the narrow failing check first.

**Prohibited shortcuts:** no sandbox bypass under WSL, no fabricated
provider/KMS/mail/native evidence, no auto-accepted scanner risk.
`NO-RELEASE` until G1–G14 applicable rows close with retained evidence.
