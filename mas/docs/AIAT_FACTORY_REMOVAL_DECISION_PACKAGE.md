# Legacy Adapter-Factory Removal — Decision Package

**Status: PREPARED, NOT EXECUTED.** Deletion is not authorized by this
package. No factory or adapter code was changed to produce it.

**Recommendation (one line): Do not delete now — delete only after the
operator-defined deprecation window has elapsed and a wrapper/fork
disposition is recorded; deletion is hygiene, not a product enabler.**

Evidence base: repo at the 2026-12-11 development wave,
`mas/scripts/check_adapter_factory_removal.py` re-run against the full
tree (below), and direct inspection of the factory and migrated adapters.

---

## 1. Components proposed for removal

Entire file: `mas/packages/mas-core/mas_core/worker_registry/adapter_factory.py`
(446 lines, module `mas_core.worker_registry.adapter_factory`).

Prover entrypoints (the four symbols the removal criteria name):

| Symbol | Kind | Line | Deprecation warning |
|---|---|---|---|
| `create_adapter` | function | 61 | yes, on entry |
| `_load_external_class` | function | 185 | yes, on entry |
| `ExternalWorkerAdapter` | class | 246 | yes, in `__init__` |
| `ForkedWorkerAdapter` | class | 336 | yes, in `__init__` (plus parent's via `super().__init__`) |

Internal helpers that exist only to serve `create_adapter` and would go
with it: `_create_native_adapter` (built-in `BUILTIN_CLASSES` dispatch),
`_create_wrapper_adapter`, `_create_fork_adapter`,
`_create_langgraph_adapter`, `_create_crewai_adapter`,
`_create_autogen_adapter`, `_create_letta_adapter`,
`_create_microsoft_agent_framework_adapter`, `_derive_specialization`,
`BUILTIN_CLASSES`, `_warn_factory_deprecated`, and the
`FACTORY_REMOVAL_CRITERIA` constant. The `_create_*_adapter` helpers emit
no warning themselves; they are only reachable in-tree via
`create_adapter`.

**What stays (not part of this decision):**

- `NativeWorkerAdapter` / `BaseWorkerAdapter`
  (`mas_core/worker_contract/adapters.py`) — the canonical
  `WorkerAdapter` lifecycle, including the working inherited `start()`.
- All migrated adapters and the legacy SPI they still expose
  (`initialize` / `send_task` / `health_check` / `shutdown`):
  `LangGraphAdapter` and `CrewAIAdapter` in `worker_registry/runtime_adapters.py`,
  `AutoGenAdapter`, `LettaAdapter`, `MicrosoftAgentFrameworkAdapter` in
  their standalone modules. Deleting the factory does not delete these
  classes or their legacy SPI.
- `runtime_adapters.adapter_for_transport` — the production transport
  constructor (process/wasmtime/http/mcp/oci/gateway/openhands/opencode).
- Manifest data fields `adapter_entrypoint` / `isolation_mode`
  (`protocols/worker_manifest.py`, seeder, `runtime_catalog.py`, DB
  storage). These are data consumed by catalog/placement/seeding; they
  are not factory calls and would survive deletion unchanged.

**Capability note:** `ExternalWorkerAdapter` / `ForkedWorkerAdapter` /
`_load_external_class` are not just a dispatch path — they are the only
in-tree implementation of wrapper/fork execution (dynamic loading of
external code from a mirror path via
`importlib.util.spec_from_file_location` + `exec_module`, patch
application, router publish translation). Deleting the file deletes
that capability, not merely a constructor convenience. This is the one
substantive capability decision buried in the deletion (see §6).

## 2. Remaining consumers and production reachability

Fresh prover run, 2026-12-11 (`.venv/bin/python
mas/scripts/check_adapter_factory_removal.py --json`, ~55 s, exit 0):
**1,611 files scanned** across `mas/apps`, `mas/docs`, `mas/infra`,
`mas/packages`, `mas/scripts`; **134 sites, 0 unapproved**, `ok: true`.
`removal_decision` is reported as `not_evaluated_operator_gate` — the
prover proves caller absence, it does not approve deletion.

Site breakdown by classification: test 79, tooling 16, definition 16,
self-prover 13, documentation 9, **production 1**. By kind:
`string_reference` 96, `static_call` 12, `documentation_reference` 9,
`static_import` 6, `definition` 4, `static_reference` 4,
`docstring_reference` 3. By file:

| Sites | File | Class |
|---|---|---|
| 16 | `worker_registry/adapter_factory.py` | definition self-calls |
| 1 | `worker_registry/__init__.py` | production — **docstring only** |
| 17 | `tests/test_external_worker_adapter.py` | test characterization |
| 3 | `tests/test_letta_adapter.py` | test — PR-G factory-construction |
| 3 | `tests/test_microsoft_agent_framework_adapter.py` | test — PR-G factory-construction |
| 9 | `tests/test_architecture_adapter_inventory.py` | test — string references asserting zero callers |
| 16 | `mas/scripts/check_runtime_adapter_inventory.py` | tooling — enumerates entrypoints as data |
| 13 | `mas/scripts/check_adapter_factory_removal.py` | this prover |
| 47 | `mas/scripts/tests/test_check_adapter_factory_removal.py` | prover tests (fake callers only under `tmp_path`) |
| 9 | `mas/docs/AIAT_CURRENT_RELEASE_LEDGER.md`, `AIAT_OSS_ARCHITECTURE_AND_IMPLEMENTATION_PLAN.md` | documentation |

Allowlist narrowing matters: the `__init__.py`, architecture-inventory
test, and runtime-inventory tool entries are narrowed to
`docstring_reference` / `string_reference` only — they approve mentions,
not calls or imports. The letta/MAF test entries are narrowed to
`static_import` / `static_call` / `string_reference` for the specific
factory-construction characterization sites.

**Production-reachability verdict: zero production callers.** The single
production-classified site is the `worker_registry/__init__.py` package
docstring descriptively listing the `adapter_factory` sub-module — no
import, no call. Corroborating check outside the factory: direct
construction of the five migrated adapters occurs only in the factory
and in tooling scripts
(`mas/scripts/check_maf_runtime.py`,
`mas/scripts/check_runtime_adapter_conformance.py`), never in service
code. Production worker construction goes through
`adapter_for_transport`, which does not reference the factory.

Limits of the proof, stated plainly:

- Scan roots exclude `mas/workers/` and any out-of-tree/deployed code.
  `mas/workers/*.yaml` manifests do carry `isolation_mode: wrapper`
  (e.g. `research_worker.yaml`), but they declare `transport: process`
  and no in-tree code path resolves them through the factory — the
  fields survive as catalog/DB data (§1). An external deployment running
  older code that imports `create_adapter` would not be seen.
- The prover is static (AST + constant folding + dynamic-dispatch
  heuristics for `importlib`/`getattr`/`exec`-style split-literal
  dispatch). It cannot prove a negative over code not in the tree.

## 3. Compatibility evidence

- **Deprecation warnings:** `create_adapter`, `_load_external_class`,
  `ExternalWorkerAdapter.__init__`, and `ForkedWorkerAdapter.__init__`
  each call `_warn_factory_deprecated`, emitting `DeprecationWarning`
  naming `FACTORY_REMOVAL_CRITERIA` ("…will be removed after the
  deprecation window once the zero-caller AST proof … shows no
  production callers … and manifest-driven construction is served by
  runtime_adapters / direct constructors; do not add new callers").
  Importing the module is silent; instantiation/calls warn. By default
  Python does not display `DeprecationWarning` outside `__main__`, so
  silent production use would not have been visible in logs — the AST
  proof, not warning telemetry, is the evidence.
- **Elapsed window: effectively zero, and formally undeclared.** The
  prover's `_deprecation_window` looks for an ISO-date window-start
  constant in the factory module; none exists, so it reports
  `window_start: null`, `elapsed_days: null` ("elapsed-window judgement
  is an operator/human gate"). The release ledger
  (`AIAT_CURRENT_RELEASE_LEDGER.md`, wave 5, 2026-12-11) records
  "adapter_factory deprecation window opened: warnings on all factory
  entrypoints" — i.e. the window opened the same day as this package.
  The factory's own removal criteria require "a full deprecation
  window"; that condition is not yet satisfiable on elapsed time under
  any multi-day reading.
- **Criteria status check** (factory's own three conditions):
  1. Zero production callers — **met** (§2).
  2. Full deprecation window elapsed — **not met** (opened 2026-12-11;
     no start constant, no defined length).
  3. Manifest-driven construction served by `runtime_adapters` / direct
     constructors — **partially met.** Direct constructors exist for all
     five framework adapters, but `adapter_for_transport` does not serve
     the `autogen`/`letta`/`microsoft_agent_framework`/`langgraph`/
     `crewai` manifest modes, and wrapper/fork execution has no
     replacement constructor at all (§4).

## 4. Migration status per adapter

All five framework adapters subclass `NativeWorkerAdapter`. In
manifest-construction mode each passes an `unavailable_worker` callable
to the base, so the inherited canonical `start()` accepts the run and
`_execute` returns
`{"success": False, "error": {"code": "COMPATIBILITY_ONLY", "message": "use send_task()"}}`.
The legacy SPI (`initialize`/`send_task`/`health_check`/`shutdown`) is
the working path in compat mode.

| Adapter | Canonical-ready? | Notes |
|---|---|---|
| LangGraph (`runtime_adapters.py:1089`) | Yes, via direct constructor (`runner=` + `worker_id=`); compat-only via `manifest=` | Dual-mode `__init__`; factory uses the manifest form |
| CrewAI (`runtime_adapters.py:1247`) | Yes, via direct constructor; compat-only via `manifest=` | Same dual-mode pattern as LangGraph |
| AutoGen (`autogen_adapter.py:41`) | **No** — manifest-only constructor, always compat-only callable | No certified group-chat executor configured (class docstring) |
| Letta (`letta_adapter.py:43`) | **No** — manifest-only, always compat-only | No certified client endpoint configured |
| MAF (`microsoft_agent_framework_adapter.py:27`) | **No** — manifest-only, always compat-only | Optional injected `client=` drives legacy `send_task`; canonical callable remains unavailable |

Native mode (`BUILTIN_CLASSES` dispatch to `WorkerAgent` etc.) has no
production caller and direct constructors exist for those classes.

**What breaks if the factory is deleted before canonical execution
exists for the compat-only adapters — precisely:** nothing that works
today stops working, and nothing canonical starts working. The
compat-only adapters' canonical `start()` already returns
`COMPATIBILITY_ONLY` with the factory present; deleting the factory
does not worsen that gap. What is lost is only the manifest-string →
adapter dispatch (the ledger notes the factory "remain[s] the sole
manifest-string reachability for autogen/letta/MAF") and the
wrapper/fork loader. Anyone constructing e.g.
`AutoGenAdapter(manifest=…, capabilities=…)` directly and calling
legacy `send_task()` is unaffected. Deleting the factory ≠ deleting
legacy SPI; conflating the two would overstate the risk in both
directions.

## 5. Benefits vs regression risks

**Benefits**

- Removes 446 lines including the tree's only arbitrary-external-code
  loader (`spec_from_file_location` + `exec_module` from a mirror
  path) — a real security/maintenance surface, reachable today only by
  deliberate import.
- Eliminates a parallel lifecycle/dispatch convention (factory
  `capabilities=` derivation duplicates each adapter's own
  `from_config`), a standing source of policy/lifecycle divergence
  already flagged in the architecture plan's legacy-family inventory.
- Makes the "deprecated — do not add callers" intent structural instead
  of warning-based.

**Risks**

- **Wrapper/fork capability loss** (§1): the only in-tree implementation
  of external-mirror workers and fork patch application. `mas/workers/`
  wrapper manifests suggest intent, though current execution is via
  `transport: process`. Deletion should record an explicit
  retire-or-replace disposition for wrapper/fork, or carve
  `_load_external_class`/`ExternalWorkerAdapter`/`ForkedWorkerAdapter`
  out as a retained loader (§6).
- **Out-of-tree callers:** deployed or third-party code importing
  `mas_core.worker_registry.adapter_factory` is invisible to the prover.
  In-tree configs (yaml/json/toml — all scanned) contain no factory
  reference; the optional-memory provenance references
  `letta_adapter.LettaAdapter` directly, not the factory.
- **Dynamic loading paths:** the prover covers split-literal and
  `importlib`/`getattr` dispatch in-tree, but a manifest-driven
  `adapter_entrypoint` string resolved by external tooling would not
  be detected. No such in-tree resolver exists besides the factory.
- **Test surface:** 79 test sites must be deleted or rewritten
  (external-worker characterization, letta/MAF factory-construction
  tests, architecture-inventory assertions) — mechanical, but it is
  the bulk of the deletion diff.
- **Rollback: low cost.** Single-file deletion, no schema, config, or
  data migration; reverting one commit restores the module byte-for-byte.
  DB manifest fields are untouched either way.

## 6. Recommendation and operator gate

**Recommendation: delete after the canonical/wrapper disposition — not
now, and not never.** Concretely: (a) let an operator-defined
deprecation window elapse from its documented 2026-12-11 opening;
(b) record whether wrapper/fork execution is retired or retained as a
standalone loader (keeping `_load_external_class` +
`ExternalWorkerAdapter`/`ForkedWorkerAdapter` without `create_adapter`
is a coherent middle option); (c) only then delete per the checklist.

Plainly: **deletion is not required for product functionality.** With
zero production callers and production construction served by
`adapter_for_transport`, the current architecture neither needs the
factory nor is blocked by it. Its retention costs maintenance surface
and a dormant dynamic-code loader; its deletion buys hygiene, not
capability. Conversely, "never — keep as loader" is defensible only if
wrapper/fork execution is affirmatively wanted; keeping the whole
446-line dispatch file in that case is more than the loader needs.

**Operator approval must explicitly state:**

1. The deprecation window length (days) and that it has elapsed since
   2026-12-11, curing the missing window-start constant — or an explicit
   waiver of the factory's own "full deprecation window" criterion.
2. Wrapper/fork disposition: retired, or retained-loader carve-out
   (naming the surviving symbols/files).
3. Acknowledgement that autogen/letta/MAF (and manifest-mode
   LangGraph/CrewAI) remain `COMPATIBILITY_ONLY` canonically after
   deletion, with legacy `send_task` as the working path — i.e. approval
   is for removing dispatch, not for claiming canonical readiness.
4. Acknowledgement that out-of-tree/deployed importers, if any, will
   break with `ModuleNotFoundError`/`ImportError`, and that rollback is
   a single-commit revert.
5. Authorization to delete/rewrite the 79 test sites and update the
   allowlist/catalog references in the same commit, keeping
   `check_adapter_factory_removal.py` green (expected post-deletion
   state: factory absent → prover's vacuous-pass gate requires the scan
   and allowlist to be adjusted deliberately, not silently).
6. A fresh prover run at deletion time showing 0 unapproved sites
   (not a rerun of the counts in §2, which are dated 2026-12-11).
