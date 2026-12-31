# Operator acceptance decision — OpenCode v1.19.6-r1

- **Operator:** operator (G7 docket, message "C")
- **Date:** 2026-12-31
- **Option:** C — accept residual risk for the exact pin
- **Decision:** ACCEPT
- **Programme scope:** personal-internal-only
- **Expiry:** 2027-03-31 (90 days)
- **Exact pin:** OpenCode `v1.19.6` at commit
  `f4e363c8295fa90a03dddc451882fffe8fbce357`
- **Candidate package:** `mas/docs/provenance/opencode-candidate/2026-12-29-v1.19.6-r1`
- **AIAT candidate checkout:** `a6baa4f4b4dd30eb70fb267feddfa719fe7af81d`
- **AIAT-built candidate image:**
  `aiat-cert-e01d/opencode:1.19.6-r1@sha256:74441fbcd960c8ff585bcc1d4927b19142c7c24d453d8ab2c58aff5a1aa03979`
- **Phase 0B approval record ID:** `phase0b-operator-20261231-f4e363c8`

## Accepted residual classes

1. **Semgrep audit class** — path-traversal/spawn/insecure patterns in the
   upstream OpenCode CLI/runtime source (retained scan: 326 findings, including
   266 path-join-resolve-traversal, 3 spawn-shell-true, 2
   detect-child-process and remaining audit/warning classes; 12 retained
   Semgrep parser/coverage errors are also preserved unchanged in the
   certification evidence). Mitigated by running the server under `runsc` and
   AIAT bridge-only mediation with wildcard-deny native permissions
   (`permission-defaults.md`).
2. **SkillSpector heuristic classes** — 37 pattern findings across the
   inspected upstream subtrees (`session` 17, `permission` 6, `plugin` 9,
   `server` 5, `mcp` 0; 141 files inspected at 100% coverage in the targeted
   rescan). Accepted as heuristic pattern classes over upstream server
   internals, mitigated by `runsc` isolation and bridge-only deny-by-default
   runtime posture.

## Conditions and revisit

- This acceptance is limited to the exact pin above and the
  personal-internal-only scope.
- Revisit on the next upstream OpenCode security release or on
  2027-03-31, whichever occurs first.
- **NO-RELEASE unchanged:** this acceptance is for coding activation only. It
  does not satisfy, waive, or alter any release gate; release remains
  **NO-RELEASE**.

## Evidence references

- `candidate-certification.json` — schema-validated candidate certification
  (`status: passed` under this operator acceptance; raw counts and scanner
  findings retained unchanged).
- `candidate-certification.json` — includes the retained 2026-12-29
  `runtime_probes` and `boundary_regression` evidence.
- `candidate-triage.json` — scanner triage, residual classes, and acceptance
  fields.
- `semgrep.json` / `semgrep.stderr.log` — retained sanitized Semgrep output
  (sha256 `25d327b8cb6e2759880d829a9069f266962cb784023d0e4941fd76aacc44b5fd`).
- `trufflehog.json` / `trufflehog-triage.json` — retained sanitized
  TruffleHog output and triage (52 findings; 49 placeholder/fake-fixture,
  3 upstream-test-credential, 0 indeterminate).
- `skillspector.json` and `skillspector-{session,permission,plugin,server,mcp}.json`
  — retained SkillSpector root and targeted subtree results.
- `sbom.cdx.json` — Syft CycloneDX SBOM (2424 components, sha256
  `1e0e76b00f9cf97ee029df3bed745339b4298e0560849d2db96572d21458dc00`).
- `source-manifest.json` and `source-snapshot.tar.xz` — immutable source
  provenance (snapshot sha256
  `7444840ba01a99e13b31e16ca3d7c043d4f0e611f69d6d74b3554865ff267d1d`,
  xz payload sha256
  `215e772863a234d60c4a319bf840610494ca2f35b19bfa31d18c4c6dcea0b108`).
- `openapi-1.19.6.json` — live `/doc` contract captured for v1.19.6
  (479667 bytes, 162 paths, sha256
  `eebb56042880e07c354e0ad0a31f70aab45f536adf5b40b6b1fd5abf4663417b`).
- `permission-defaults.md` — permission schema and AIAT wildcard-deny posture.
- `tooling/tooling-provisioning.json` — pinned scanner provisioning evidence.
- Phase 0B fixture:
  `mas/packages/mas-core/mas_core/worker_registry/fixtures/opencode-phase0b-1.19.6.json`
  (approved under record `phase0b-operator-20261231-f4e363c8`).

## Phase 0B evidence derivation note

The `mas/docs/opencode/phase0b/1.19.6/` evidence set was created for this
acceptance because no retained 1.19.6 Phase 0B live-certifier output existed
in the candidate directory:

- `openapi.sanitized.json` is the `opencode_phase0b_verify.py`-sanitized form
  of the candidate's retained live `/doc` contract `openapi-1.19.6.json`
  (raw file sha256
  `eebb56042880e07c354e0ad0a31f70aab45f536adf5b40b6b1fd5abf4663417b`; canonical
  sanitized schema digest
  `df501bd5232d230fe88435b9e696ef438f919cf53e0cd1c7622c295c238ae03a`,
  verified equal against the deployed live 1.19.6 runtime on 2026-12-31 —
  the fixture `openapi_sha256` must be this canonical digest, matching the
  adapter's readiness comparison).
- `endpoint-manifest.json` is derived from that live OpenAPI document's
  operation IDs (21 endpoints, all matched in `openapi-1.19.6.json`).
- `event-fixtures/live-event-summary.json` and
  `request-response-fixtures/live-interface-summary.json` are derived
  summaries of the retained 2026-12-29 candidate runtime probe data
  (`candidate-certification.json` `runtime_probes`: health/OpenAPI 200,
  session create 200, prompt_async 204, messages 200, abort 200/true, egress
  denied, runsc runtime, uid 10001). They do not claim a new SSE event capture;
  their file hashes are recorded in the fixture.
- `live-certification-evidence.json` records those derived probe facts,
  pinned digests, sanitized fixture hashes, and explicit provenance. Its
  canonical SHA-256 is
  `22bc814e3d68e302c9713bb2f196a555276779b2960932a77420f452bd4cb8e0`,
  bound into the fixture.
- `binary-provenance.json` records the pinned commit, config-schema digest,
  and container image digest; `binary_sha256` is explicitly `null` because no
  binary digest was measured in the retained candidate evidence.

## Signature

Signed: **operator** — G7 docket message "C" — 2026-12-31
