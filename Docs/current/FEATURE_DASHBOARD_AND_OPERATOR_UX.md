# Dashboard and Operator UX Feature Specification

**Baseline:** 2026-08-12
**Status:** broad dashboard implemented; API section ACL, distinct caller identities, generated flow-node forms, bounded CEO evidence deep links, executive reconciliation/action surfaces (`d1b8839`), company-timezone display fallback/schedule integration (`ee1361f`), the project-evidence error-state typecheck repair (`fc4f0fa`), dashboard operation selector hardening (`e378f40`), and the local Compose E2E matrix implemented; the ACL middleware and operator credential-proxy hardening are committed in `e9b4da4`; secret-safe deterministic and explicit-marker CEO evidence is committed in `f1801bb`; the mobile shell accessibility baseline is now covered by focused Playwright checks; the theme preference foundation (`5e3cc13`) now supports persisted system/light/dark selection, a light-palette migration layer, and reduced-motion defaults; the bounded evidence-detail read model (`8fefc8b`, trace extension `c8505eb`, model/integration expansion and scalar hardening `dc50719`, recovery regression `5357166`, tool catalogue extension `ec8cf67`, artifact/usage read authority `2ca5f3d`, stale-refresh retention `6c52552`) now loads safe scalar fields for fourteen canonical citation kinds and retains the last successful projection through a retryable refresh failure; governance's combined model-profile/catalogue/worker-run/steward read surface now retains its last successful state, exposes stale/retry recovery, and hides its action forms when access is denied (`52de581`, `888fde3`, source-built `governance-states.spec.ts` 3/3); System Control now retains the last successful runtime status through failed refreshes, keeps the status visible, and exposes stale/retry recovery (`f445c17`, source-built `system-status-states.spec.ts` 1/1); the Projects list now retains canonical project/flow data through failed refreshes and exposes stale/retry recovery (`d3482ab`, source-built `projects-states.spec.ts` 1/1); the project evidence package page now retains its last successful package through failed refreshes and exposes stale/retry recovery (`bc80ad5`, source-built `project-evidence-states.spec.ts` 1/1); the Tools catalogue now retains its last successful data through failed refreshes, keeps the catalogue visible, and exposes stale/retry recovery (`5f4b0eb`, source-built `tools-states.spec.ts` 1/1); the dead-letter queue now retains queued messages through failed refreshes, keeps them visible, and exposes stale/retry recovery (`823fa6d`, source-built `dlq-states.spec.ts` 1/1); the Metrics page now retains successful series through partial query failures and exposes stale/retry recovery (`85596b0`, source-built `metrics-states.spec.ts` 1/1); the Flows list now retains its last successful definitions through failed refreshes and exposes stale/retry recovery (`a0faf5b`, source-built `flows-states.spec.ts` 1/1); the flow editor now has an explicit first-load unavailable state, canonical Refresh, retained last-known flow state, and Retry recovery (`b5098e7`, source-built `flow-editor-states.spec.ts` 1/1); Container Logs now retain the last buffer through failed SSE reloads and expose stale/retry recovery (`280d363`, source-built `logs-states.spec.ts` 1/1); Agent Streams now retain history/messages across reconnect or history failures, label the view as stale, and expose Reconnect/Retry (`3e8a0ea`, source-built `streams-states.spec.ts` 1/1); the shared identity-resource surface now aborts obsolete refreshes, preserves last-known rows through failure, proves successful stale-to-recovered retry, and exposes semantic table/action controls with 44px targets plus named main/status/metadata/table regions, explicit busy state, and decorative-icon suppression (`46eccee`, `651ad11`, `a260e04`, source-built `identity-states.spec.ts` 1/1); the CEO Command Center chat now retains history through live-stream failures, keeps the retry action keyboard-visible, and recovers without dropping the transcript (`beabb95`, source-built `ceo-chat-states.spec.ts` 1/1); the Hiring Board now hides all worker mutations when access is denied while preserving last-known rows (`553f196`, source-built `workers-states.spec.ts` 3/3); the Credentials page now hides all read and mutation controls when access is denied while preserving only previously loaded redacted metadata (`982c9c0`, source-built `credentials-states.spec.ts` 3/3); the CEO Live Feed now hides read/send controls on 401/403 history, SSE, or composer responses while preserving last-known messages (`a3cbd99`, source-built `ceo-states.spec.ts` 3/3); broader page parity, native-Linux accessibility/mobile/visual certification remains
Agent Streams now also applies the access boundary to history and SSE reads:
401/403 responses expose a named access-denied region, preserve only previously
loaded messages, invalidate in-flight stream callbacks, and hide reconnect,
retry, filter, pause, clear, and copy controls (`118ff18`, source-built
`streams-states.spec.ts` 3/3).

The 2026-08-19 dashboard lifecycle repair (`60839f4`) makes the Governance
and Projects refresh loaders stable callbacks, keeps last-known snapshots in
refs for retry/error classification, and removes their missing-dependency lint
warnings without changing the API contract. `npm run lint`, `npm run typecheck`,
and `npm run build` pass. The production-server source-built suites pass 7/7
(`governance-states.spec.ts` 3/3 and `projects-states.spec.ts` 4/4). Two local
seven-test attempts against source-dev and the existing Compose container did
not receive their fixture-backed data and are classified
`TEST-HARNESS/EXECUTION INVALID`; they are excluded from release evidence and
do not advance the dashboard or global release gates.

The Projects list now applies the same access boundary to its paired project and
active-flow reads plus create/archive/delete mutations: 401/403 responses
expose a named access-denied region, retain only previously loaded definitions
as read-only text, clear selection, and hide refresh/retry, New Project,
filters, sorting, archive, and delete controls. Its focused source-built stale,
first-load-denial, retained-read-denial, and mutation-denial matrix passes 4/4
(`17d25b0`).

The Project Evidence package now applies the same canonical-read boundary:
401/403 responses expose a named access-denied region, retain a previously
loaded package as read-only context, hide Refresh/Retry and package controls,
and preserve safe Back to project navigation. Its source-built stale,
initial-denial, and retained-read denial matrix passes 3/3 (`00f81b5`).

Evidence Detail now applies the same boundary to bounded scalar reads: 401/403
responses expose a named access-denied region, retain any last-known scalar
projection as read-only, hide Refresh, and preserve citation identity plus safe
CEO/owning-section navigation. The source-built scalar, stale, initial-denial,
and retained-read matrix passes 11/11 (`23e2db9`).

The dedicated evidence-detail page now also has a focused accessibility
baseline: a named page/canonical-citation region, a semantic bounded-detail
region with an explicit `aria-busy` refresh state, decorative citation icons
hidden from assistive technology, and 44px CEO chat/canonical-link/Refresh
targets (`32f3a76`). The existing source-built evidence-detail suite remains
9/9, including scalar redaction and stale-refresh retention; this is a
page-level baseline, not full WCAG/native-Linux certification.

The project detail page now distinguishes first-load API failure from a missing
project, preserves backend error detail, and exposes a keyboard-visible Retry
that recovers into the project workspace (`f364763`, source-built
`project-detail-states.spec.ts` 1/1).

Project Detail now also fails closed when the canonical project read or a
workflow/mutation response returns 401/403: it exposes a named access-denied
region, retains only the last-known project header as read-only context, clears
pending interaction state, and hides refresh, retry, tabs, panels, and all
workspace, workflow, flow, context, evidence, repository, approval, transition,
and other mutation controls. The source-built initial-denial,
retained-header-denial, workflow-mutation-denial, and transient-recovery
matrix passes 4/4 (`0671eaa`).

Its focused accessibility baseline now adds named page/loading landmarks,
explicit project status, 44px refresh/retry/back and primary project-view tab
targets, and semantic project/workspace tab-panel relationships. The same
source-built recovery test covers these semantics and target sizes 1/1
(`40b87dd`). This is a page-level baseline; full project composition, WCAG,
native-Linux, and live provider/worker evidence remain separate.

The project workspace sub-surface now retains its last successful workspace
summary when the workspace or repository refresh fails, labels the retained
data, preserves the repository snapshot across a partial failure, and exposes
a keyboard-visible Retry for both stale and first-load failure states
(`cb1c665`, source-built `project-workspace-states.spec.ts` 1/1).

Its nested Activity/Resources/Cost controls now use semantic tab/tabpanel
relationships, roving keyboard focus with Arrow/Home/End navigation, and 44px
targets (`fcb0f4b`, source-built `project-workspace-states.spec.ts` 1/1).

The project evidence package page now has a focused accessibility baseline:
named main/package sections, labeled back/refresh actions with 44px targets,
and a captioned evidence table with scoped column headers. The same source-built
recovery test covers these semantics 1/1 (`89091c1`).

The Tools catalogue now has named main/search/group regions, captioned/scoped
group tables, keyboard-visible tool expansion, and 44px targets for refresh,
grouping, search, copy, retry, and empty-state actions. Its source-built stale/
retry test covers the focused baseline 1/1 (`83e39e6`).
Its 401/403 responses now expose a named access-denied region, retain only
previously loaded tool metadata, and hide refresh, retry, search, grouping,
expansion, and copy controls while leaving retained tables/details read-only;
the focused denial matrix passes 3/3 (`b418f8a`).

The dead-letter queue now has a named main/entry-list structure, semantic
envelope disclosure regions, `aria-pressed` severity filters, and 44px targets
for refresh, retry, selection, replay, filtering, and envelope inspection. Its
source-built stale/retry test covers the focused baseline 1/1 (`99a19a2`).
Its 401/403 read or replay responses now expose a named access-denied region,
retain only previously loaded messages, clear selection/replay state, and hide
refresh, retry, filters, selection, and replay controls while leaving retained
envelope inspection read-only; the focused denial matrix passes 3/3
(`e6ab3a1`).

The Credentials page now has a named main/security/data structure, a
captioned/scoped credentials table, explicit associations for creation dialog
fields, and 44px refresh, audit, selection, copy, delete, and dialog controls.
Its source-built stale/retry test covers the focused baseline 1/1 (`93fdfbc`).

The Metrics page now has named main/summary/chart regions, a semantic
time-range control, and 44px range, refresh, retry, and empty-state controls.
Its source-built partial/stale/retry test covers the focused baseline 1/1
(`da113af`). A 401/403 response from any query family now exposes a named
access-denied region, preserves only previously loaded series, and hides
refresh/retry, time-range, and reconnect controls; the focused denial matrix
passes 3/3 (`b64b15e`).

The Container Logs page now has named main/filter/legend/output/status regions,
44px stream/filter/recovery targets, and an `aria-busy` log output. Its
source-built stale/retry test covers the focused baseline 1/1 (`993b1cb`). A
401/403 SSE response now exposes a named access-denied region, preserves only
previously loaded lines, invalidates obsolete stream generations, and hides
load/retry, filter, clear, copy, and download controls; its focused denial
matrix passes 3/3 (`156597c`).

The Agent Streams page now has a named main/filter/feed/status structure, a
captioned message table, keyboard-accessible expandable rows, 44px
stream/filter/action targets, and an `aria-busy` feed state. Its source-built
reconnect/recovery test covers the focused baseline 1/1 (`d320383`). A 401/403
history or SSE response now exposes a named access-denied region, preserves
only previously loaded messages, invalidates in-flight stream callbacks, and
hides reconnect, retry, filter, pause, clear, and copy controls; the focused
denial matrix passes 3/3 (`118ff18`).

The Hiring Board now has a named main/policy/summary/filter/table structure,
integration and runtime status regions, a captioned/scoped worker table,
keyboard-expandable rows, associated registration-dialog fields, and 44px
refresh/register/filter/selection/row-action/dialog targets. Its source-built
stale/retry test covers the focused baseline 1/1 (`826b4c5`).

The CEO Live Feed now has named main/composer/summary/filter/feed/status
regions, 44px stream/composer/filter/recovery targets, and a busy feed state
while preserving keyboard-expandable messages. Its source-built reconnect/
recovery test covers the focused baseline 1/1 (`1f947a9`).

The CEO Command Center chat now has a named main/workspace/transcript/composer
structure, a live transcript log with busy state, 44px navigation/composer/
quick-command/recovery targets, and explicit chat guidance regions. Its
source-built stream-recovery test covers the focused baseline 1/1 (`8ffb5df`).

The Governance page now has a named main/read-surface structure, explicit
executive/model-profile/WorkerRun/steward/catalogue regions, a captioned/scoped
WorkerRun table, accessible catalogue status, and 44px refresh, retry,
executive-form, and confirmation controls. A 401/403 from any combined read
now exposes a named access-denied region, hides Refresh/Retry and all executive
action forms, and preserves only last-known read context after authorization is
lost. Its source-built recovery test covers stale recovery, first-load denial,
and post-read denial 3/3 (`f4ae7eb`, `888fde3`).

System Control now has a named main/loading state, explicit runtime-status/
schedule/control/dialog regions, scheduled-event semantics, and 44px refresh,
retry, shutdown/resume, schedule-input/save, and confirmation controls. Its
source-built stale/retry test covers the focused baseline 1/1 (`543f392`).

System Overview now has a focused home accessibility baseline: a named main and
hero/status surface, explicit health, overview-metrics, first-run,
company/project-state, and Quick Links regions, decorative icons hidden from
assistive technology, and 44px graph, Quick Links, and seed controls. The
source-built first-run test covers the landmark and target assertions 1/1 for
both `seeded` and `not_seeded` local deterministic orchestrator fixtures
(`c07b4a6`). The live orchestrator was unavailable during this run, so
control-plane availability and full WCAG/native-Linux visual certification
remain separate gates.

System Overview now also distinguishes 401/403 authorization failures from
ordinary source outages. The named access-status region identifies denied
control-plane/metrics sources, retains any available overview values as
read-only context, hides retry and first-run seed actions until authorization is
restored, and keeps safe navigation available. A source-built local 403
orchestrator/Prometheus fixture passes the denial assertion 1/1 (`b0ab779`).

The unauthenticated operator sign-in route now exposes a named main and
operator-sign-in region, explicit busy/status announcements, labeled username
and password fields, password-visibility state, and 44px password/sign-in
targets. The source-built login accessibility test covers the landmark, status,
autocomplete, toggle, and target assertions 1/1 (`d928834`).

**Authority:** [AIAT Target Programme](../../AIAT_TARGET_PROGRAMME.md)

## Purpose

The dashboard is the human control and evidence surface for AIAT. It must make company state, projects, work, risk, approvals, cost, integrations, identities, and recovery understandable without exposing raw infrastructure or concealing uncertainty.

## Implemented now

- Next.js 16.2.10, React 19.2.0, TypeScript, Tailwind, React Flow, Recharts, authenticated API proxy routes, and Playwright tests.
- The real JWT/bcrypt dashboard authentication module has a Node-level harness at [`scripts/test-auth.mjs`](../../mas/apps/mas-dashboard/scripts/test-auth.mjs), run with `npm run test:auth`; it verifies fail-closed missing-hash behavior, bcrypt success/rejection, signed-token validation, tamper rejection, and expiry rejection without requiring a live dashboard server. API-route proxy and browser behavior remain covered by the Playwright suite.
- Home, projects, detailed project workspace, flow list/create/editor, workers, governance, integrations, tools, credentials, identity/mail/external accounts, CEO cockpit/chat, LiteLLM/OmniRoute analytics, metrics, logs, streams, DLQ, system, and system-visualisation pages.
- Visual flow authoring, organisation/permission/orchestration visualisations, project graph/workspace views, charts, responsive shell, and destructive-action dialogs.
- The dashboard shell provides a semantic header/navigation/main landmark structure, a keyboard-visible skip link, a focusable 44px mobile menu control, focus transfer into the opened navigation, Escape-to-close, focus restoration to the trigger, and an exposed interactive backdrop close control. The focused regression is [`dashboard-shell-accessibility.spec.ts`](../../mas/apps/mas-dashboard/e2e/dashboard-shell-accessibility.spec.ts); this is a shell baseline, not a complete WCAG audit.
- The dashboard theme foundation provides a persisted operator preference for `system`, `light`, or `dark`, an inline no-flash bootstrap, system color-scheme change handling, a sidebar selector, and a compact mobile control. Theme tokens and the legacy slate migration layer preserve the existing information architecture while page-by-page visual parity is completed. Reduced-motion preferences disable authored transitions/animations and smooth scrolling. The source-built focused regression is [`dashboard-theme.spec.ts`](../../mas/apps/mas-dashboard/e2e/dashboard-theme.spec.ts); it passes 2/2 against the built dashboard.
- The evidence record page now fetches a read-only `aiat.evidence-detail.v1` projection for project, flow, flow-instance, worker, worker-run, credential, dead-letter, runtime, trace, model, integration, tool, artifact, and usage references. The dashboard proxy selects matching records from the model catalogue/integration list/tool-service manifest or operator-only artifact/usage read endpoints, allow-lists backend paths and scalar fields, bounds strings/numbers, drops nested payloads/secrets/metadata/pricing/resource/configuration/profile bindings/tool schemas/credential requirements/trace items, labels temporary unavailability without invalidating the citation, retains the last successful scalar projection through a failed refresh, exposes an explicit Refresh control, aborts obsolete requests on navigation, and keeps unsupported kinds identity-only. A 401/403 scalar response now exposes a named access-denied region, retains any last-known projection as read-only, hides Refresh, and preserves citation identity plus safe navigation. Focused source-built coverage passes 11/11 in [`dashboard-evidence-detail.spec.ts`](../../mas/apps/mas-dashboard/e2e/dashboard-evidence-detail.spec.ts), including artifact/usage scalar projections, stale-refresh recovery, and initial/retained denial states (`23e2db9`).
- The evidence-detail page accessibility baseline is committed in `32f3a76`: its named page/canonical-citation region, semantic bounded-detail region with `aria-busy`, decorative-icon suppression, and 44px CEO-chat/canonical-link/Refresh targets are asserted in the source-built suite. Full WCAG/native-Linux visual certification remains open.
- Identity resource tables retain the last successful records when a refresh fails, label the view as stale, and expose an explicit retry action. The shared loader aborts obsolete requests and ignores late responses so a newer refresh cannot be overwritten; table captions/column scopes, explicit row-action names, and 44px action targets provide the shared keyboard/screen-reader baseline. The page now also exposes named main/status/metadata/table regions, an explicit busy state, decorative-icon suppression, and a distinct 401/403 access-denied region that removes misleading Refresh/Retry actions while preserving already loaded metadata-only rows. [`IdentityResourcePage.tsx`](../../mas/apps/mas-dashboard/components/identity/IdentityResourcePage.tsx) and [`identity-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/identity-states.spec.ts) cover failure, retained rows, successful recovery, denied access, and these semantics 2/2 without exposing sensitive values (`46eccee`, `651ad11`, `a260e04`, `0974434`).
- The same shared identity-resource surface is now fixture-covered across identities, approvals, audit, browser sessions, external accounts, domains, relay, mailboxes, and outbound mail; the route matrix passes 9/9 with safe metadata-only records (`485dfd2`). Provider, relay, and live identity certification remain separate.
- The Credentials table preserves redacted metadata during stale refreshes without reading refs during render; the render-safe loading/error branch is committed in `e6e6980`, and full dashboard lint now passes with only two unrelated hook warnings.
- The Hiring Board retains the last successful worker catalogue through a failed refresh, labels it as showing last-known workers, keeps rows visible while retrying, and exposes Retry; first-load failures show an explicit unavailable state. Its accessibility baseline adds named main/policy/summary/filter/table regions, integration/runtime status landmarks, a captioned/scoped worker table, keyboard-expandable rows, associated registration-dialog fields, and 44px refresh/register/filter/selection/row-action/dialog targets. A 401/403 worker read now renders a named access-denied region, hides Refresh/Retry, registration, evaluation, activation/deactivation, drain, and deletion controls, and preserves only last-known rows after authorization is lost. [`workers/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/workers/page.tsx>) and [`workers-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/workers-states.spec.ts) cover failure retention, successful recovery, first-load denial, post-read denial, and these semantics 3/3 (`7541b84`, `826b4c5`, `553f196`).
- The CEO Live Feed fetches bounded history with `cache: "no-store"`, guards reconnect generations, retains messages through failed history/SSE refreshes, labels the feed as last-known data, and exposes Reconnect plus Retry without changing the governed CEO message composer. A 401/403 history, SSE, or composer response now exposes a named access-denied region, preserves only previously loaded messages, invalidates in-flight stream callbacks, and hides reconnect/retry, copy/clear/filter, and composer controls. [`ceo/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/ceo/page.tsx>), [`app/api/streams/[team_id]/route.ts`](<../../mas/apps/mas-dashboard/app/api/streams/[team_id]/route.ts>), and [`ceo-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/ceo-states.spec.ts) cover failure retention, successful recovery, denial, and these semantics 3/3 against the source-built dashboard (`1761429`, `a3cbd99`).
- The CEO Command Center chat fetches bounded history with `cache: "no-store"`, guards obsolete history/live callbacks, keeps history visible after a stream failure, labels the transcript as last known, and exposes a keyboard-visible Retry action. History and live errors remain independent so a late history response cannot hide a stream outage. Its accessibility baseline adds a named main/workspace/transcript/composer structure, a live transcript log with busy state, 44px navigation/composer/quick-command/recovery targets, explicit chat guidance regions, and a mobile-safe accessible activity link; [`ceo/chat/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/ceo/chat/page.tsx>), [`use-ceo-stream.ts`](../../mas/apps/mas-dashboard/lib/ceo-feed/use-ceo-stream.ts), and [`ceo-chat-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/ceo-chat-states.spec.ts) cover failure retention, recovery, and these semantics 1/1 against the source-built dashboard (`beabb95`, `8ffb5df`). Native/live Redis/router evidence remains separate.
- Governance's combined model-profile, runtime-catalogue, WorkerRun, and external-steward read surface retains the last successful state when any source fails, labels the page as stale, and exposes both header Refresh and banner Retry controls. Its accessibility baseline adds a named main/read-surface structure, explicit executive/model-profile/WorkerRun/steward/catalogue regions, a captioned/scoped WorkerRun table, accessible catalogue status, and 44px refresh, retry, executive-form, and confirmation controls. A 401/403 from any combined read exposes a named access-denied region, hides Refresh/Retry and all executive action forms, and preserves only last-known read context after authorization is lost. [`governance/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/governance/page.tsx>), [`ExecutiveActionPanel.tsx`](../../mas/apps/mas-dashboard/components/governance/ExecutiveActionPanel.tsx), and [`governance-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/governance-states.spec.ts) cover failure retention, successful recovery, first-load denial, post-read denial, and these semantics 3/3 against the source-built dashboard (`52de581`, `f4ae7eb`, `888fde3`).
- The executive action panel now loads its bounded choices from the policy-backed `/executive/actions/catalogue` API and presents typed, bounded forms for four existing approval-required CEO/CFO/CTO actions. It continues to submit only the existing audited approval request; a distinct human decision is still required before action. Free-form JSON remains under Advanced. The focused API suite passes 25/25 and the targeted dashboard E2E passes 9/9 with mocked API responses; no model/provider dispatch is part of these checks (`23a1bacd`).
- System Control polls the canonical runtime status with `cache: "no-store"`, keeps the last successful status visible through a failed refresh, labels it as stale, and exposes a retry action. Its accessibility baseline adds a named main/loading state, explicit runtime-status/schedule/control/dialog regions, scheduled-event semantics, and 44px refresh, retry, shutdown/resume, schedule-input/save, and confirmation controls. A 401/403 status response now renders a named access-denied region, hides Refresh/Retry and all shutdown/resume/schedule mutations, and preserves only last-known read context after access is lost. [`system/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/system/page.tsx>) and [`system-status-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/system-status-states.spec.ts) cover stale recovery plus first-load and post-read denial 3/3 (`f445c17`, `543f392`, `14968d4`).
- The Projects list reads projects and active flows with `cache: "no-store"`, treats the paired read as one canonical surface, retains the last successful data after either source fails, separates load errors from create/action errors, and exposes stale/retry recovery. Its table now has an accessible caption and column scopes, explicit description disclosure relationships, responsive overflow, and 44px targets for selection, filter, sort, link, and row-action controls. A 401/403 read or create/archive/delete response now exposes a named access-denied region, retains only previously loaded definitions as read-only text, clears selection, and hides refresh/retry, New Project, filters, sorting, archive, and delete controls. Project creation can save a prepared `INIT` project without starting CEO work; project detail exposes an explicit, retryable start action. Focused E2E coverage is added in `projects-states.spec.ts` and `project-detail-states.spec.ts`. [`projects/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/page.tsx>) and [`projects-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/projects-states.spec.ts) also cover failure retention, the focused table/accessibility baseline, initial denial, retained-read denial, and mutation denial 4/4 (`7828b48`, `17d25b0`).
- The Project evidence page reads the canonical package with `cache: "no-store"`, retains the last successful package when a refresh fails, labels the page as showing last-known evidence, and exposes a keyboard-visible Retry action; the first-load failure remains explicit. Its named main/package sections, labeled back/refresh actions with 44px targets, and captioned/scoped evidence table form a focused accessibility baseline. [`projects/[id]/evidence/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/evidence/page.tsx>) and [`project-evidence-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-evidence-states.spec.ts) cover failed refresh retention, successful recovery, and these semantics 1/1 against the source-built dashboard (`bc80ad5`, `89091c1`). Full project-page composition and live provider/worker evidence remain open.
- The Project evidence page reads the canonical package with `cache: "no-store"`, retains the last successful package when a refresh fails, labels the page as showing last-known evidence, and exposes a keyboard-visible Retry action; the first-load failure remains explicit. Its named main/package sections, labeled back/refresh actions with 44px targets, and captioned/scoped evidence table form a focused accessibility baseline. A 401/403 package response now exposes a named access-denied region, preserves a previously loaded package as read-only context, hides Refresh/Retry and package controls, and retains safe Back to project navigation. [`projects/[id]/evidence/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/evidence/page.tsx>) and [`project-evidence-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-evidence-states.spec.ts) cover failed refresh retention, successful recovery, initial denial, retained-read denial, and these semantics 3/3 against the source-built dashboard (`bc80ad5`, `89091c1`, `00f81b5`). Full project-page composition and live provider/worker evidence remain open.
- The Tools catalogue reads with `cache: "no-store"`, retains the last successful tool definitions and circuit-breaker summaries after a failed refresh, keeps them visible while retrying, labels the view as stale, and exposes both header Refresh and banner Retry controls. Its named main/search/group regions, captioned/scoped group tables, keyboard-visible tool expansion, and 44px refresh/group/search/copy/retry/empty-state targets form a focused accessibility baseline. [`tools/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/tools/page.tsx>) and [`tools-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/tools-states.spec.ts) cover failure retention, successful recovery, and these semantics 1/1 against the source-built dashboard (`5f4b0eb`, `83e39e6`).
- The dead-letter queue reads with `cache: "no-store"`, retains the last successful message set through a failed refresh, keeps queue cards and replay context visible, labels the view as stale, and exposes both header Refresh and banner Retry controls. Its named main/summary/filter/list/disclosure regions, `aria-pressed` severity filters, keyboard-visible envelope inspection, and 44px recovery/selection/replay/inspection targets form a focused accessibility baseline. [`dlq/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/dlq/page.tsx>), [`FilterChips.tsx`](../../mas/apps/mas-dashboard/components/ui/FilterChips.tsx), and [`dlq-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/dlq-states.spec.ts) cover failure retention, successful recovery, and these semantics 1/1 against the source-built dashboard (`823fa6d`, `99a19a2`).
- The Credentials page reads with `cache: "no-store"`, retains redacted metadata through failed refreshes, keeps rows visible while retrying, labels the list as stale, and exposes both header Refresh and banner Retry controls without rendering secret values. Its named main/security/data regions, captioned/scoped table, explicit creation-dialog field associations, and 44px refresh/audit/selection/copy/delete/dialog targets form a focused accessibility baseline. A 401/403 read now exposes a named access-denied region, preserves only previously loaded redacted metadata, and hides Refresh/Retry, creation, deletion, placeholder-copy, selection, and audit navigation controls; creation and bulk mutations also fail closed on authorization loss. [`credentials/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/credentials/page.tsx>), [`BulkActionBar.tsx`](../../mas/apps/mas-dashboard/components/ui/BulkActionBar.tsx), and [`credentials-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/credentials-states.spec.ts) cover failure retention, successful recovery, denial, and these semantics 3/3 against the source-built dashboard (`970f09c`, `e6e6980`, `93fdfbc`, `982c9c0`).
- The Metrics page reads six Prometheus query families with `cache: "no-store"`, retains successful series when another query fails, keeps charts visible while retrying, labels partial data as stale, preserves the last-successful refresh timestamp, and exposes both header Refresh and banner Retry controls. Its named main/summary/chart regions, semantic time-range control, and 44px range/refresh/retry/empty-state targets form a focused accessibility baseline. [`metrics/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/metrics/page.tsx>) and [`metrics-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/metrics-states.spec.ts) cover partial failure, successful recovery, and these semantics 1/1 against the source-built dashboard (`85596b0`, `da113af`).
- The Flows list reads `/api/flows` with `cache: "no-store"`, retains the last successful definitions after a failed refresh, keeps rows visible while retrying, labels the view as showing last-known flows, and exposes header Refresh plus banner Retry controls. Its table now has an accessible name/caption, scoped headers, responsive overflow, and 44px targets for refresh/create/search/filter/selection/link/delete controls. A 401/403 read or delete response now exposes a named access-denied region, preserves only previously loaded definitions as read-only text, and hides refresh/retry, New Flow, search/status filters, selection, editing, and deletion controls. [`flows/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/flows/page.tsx>) and [`flows-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/flows-states.spec.ts) cover stale retention, the focused table/accessibility baseline, initial denial, retained read denial, and mutation denial 4/4 against the source-built dashboard (`6b0413b`, `3108b02`).
- The flow editor reads a route-selected flow through the canonical store, shows an explicit first-load unavailable state with Retry instead of exposing a blank editable canvas, and provides Refresh plus last-known flow/Retry recovery after a failed refresh. Its editor now exposes semantic header/main/palette/canvas/config landmarks, 44px toolbar/palette/config targets, and 44px generated schema-form controls. A 401/403 flow read or save now exposes a named denial region, preserves only the last successfully loaded canvas as read-only, and hides refresh/retry, palette, editing, undo/redo, and save controls. Backend error details remain visible, and the source-built [`flow-editor-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/flow-editor-states.spec.ts) covers first-load failure, retained nodes, stale labeling, recovery, initial denial, retained read denial, mutation denial, and the focused accessibility baseline 4/4 (`b5098e7`, `140af1c`, `392d264`).
- The new-flow builder now fails closed when its governed worker/profile or canonical template reads, create mutation, or readiness dry-run returns 401/403. It exposes a named access-status region, keeps the current draft canvas visible as read-only context, hides template application, the node palette, node configuration, validation, activation, and creation controls, and preserves the Back to flows link. [`flows/new/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/flows/new/page.tsx>) and [`flow-builder-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/flow-builder-states.spec.ts) cover initial catalogue denial, create denial, and readiness-validation denial 3/3 (`b07299b`).
- The project detail page distinguishes first-load API failure from a missing project, preserves backend error detail, shows an explicit Project unavailable state, and exposes a keyboard-visible Retry that recovers into the project workspace. [`projects/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx>) and [`project-detail-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-detail-states.spec.ts) cover failure → Retry → recovered detail 1/1 (`f364763`).
- Project Detail now fails closed on canonical project-read and workflow/mutation 401/403 responses: it exposes a named denial region, retains only the last-known project header as read-only context, clears pending interaction state, and hides refresh, retry, tabs, panels, and workspace/workflow/flow/context/evidence/repository/approval/transition mutations. The source-built initial-denial, retained-header-denial, workflow-mutation-denial, and transient-recovery matrix passes 4/4 (`0671eaa`).
- The Project Detail page now also exposes a named page/loading state, explicit project status, 44px refresh/retry/back and primary project-view tab targets, and semantic project/workspace tab-panel relationships. [`projects/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx>) and [`project-detail-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-detail-states.spec.ts) cover the focused accessibility baseline 1/1 (`40b87dd`). Full project composition, WCAG, native-Linux, and live provider/worker evidence remain separate.
- The project workspace sub-surface retains its last successful workspace summary when `/workspace` or `/repository` refreshes fail, keeps canonical activity/resources/cost data visible, preserves the last repository snapshot across a partial failure, and exposes a keyboard-visible Retry. Its nested Activity/Resources/Cost tabs now expose semantic `aria-controls`/`aria-labelledby` relationships, roving `tabIndex`, Arrow/Home/End navigation, and 44px targets. [`projects/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx>) and [`project-workspace-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-workspace-states.spec.ts) cover failure → retained workspace → recovered workspace plus keyboard tab recovery 1/1 (`cb1c665`, `fcb0f4b`).
- Container Logs streams `/api/logs/[container]` over SSE, retains the last buffer when a reload emits an error, labels it as last-known data, and exposes Retry; a successful first event replaces the previous buffer so container switches do not mix lines. Its named main/filter/legend/output/status regions, 44px stream/filter/recovery targets, and `aria-busy` log output form a focused accessibility baseline. [`logs/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/logs/page.tsx>) and [`logs-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/logs-states.spec.ts) cover failure retention, successful recovery, and these semantics 1/1 against the source-built dashboard (`280d363`, `993b1cb`).
- Agent Streams fetches bounded history with `cache: "no-store"`, guards reconnect generations so obsolete events cannot overwrite the active team, retains the last messages when history or SSE refresh fails, labels the view as last-known data, and exposes both Reconnect and Retry. Its named main/filter/feed/status structure, captioned message table, keyboard-accessible expandable rows, 44px stream/filter/action targets, and `aria-busy` feed state form a focused accessibility baseline. [`streams/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/streams/page.tsx>) and [`streams-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/streams-states.spec.ts) cover failure retention, successful recovery, and these semantics 1/1 against the source-built dashboard (`3e8a0ea`, `d320383`).
- The Hiring Board worker catalogue retains rows through failed refreshes and exposes last-known/Retry recovery. Its named main/policy/summary/filter/table structure, integration/runtime status landmarks, captioned/scoped table, keyboard-expandable rows, associated registration-dialog fields, and 44px refresh/register/filter/selection/row-action/dialog targets form a focused accessibility baseline. [`workers/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/workers/page.tsx>) and [`workers-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/workers-states.spec.ts) cover failure retention, successful recovery, and these semantics 1/1 (`7541b84`, `826b4c5`).
- The CEO Live Feed fetches bounded history with `cache: "no-store"`, guards reconnect generations, retains messages through failed refreshes, labels last-known data, and exposes Reconnect plus Retry without changing the governed composer. Its named main/composer/summary/filter/feed/status regions, 44px stream/composer/filter/recovery targets, busy feed state, and keyboard-expandable messages form a focused accessibility baseline. [`ceo/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/ceo/page.tsx>) and [`ceo-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/ceo-states.spec.ts) cover failure retention, successful recovery, and these semantics 1/1 against the source-built dashboard (`1761429`, `1f947a9`).
- The CEO Command Center chat fetches bounded history with `cache: "no-store"`, guards obsolete history/live callbacks, keeps history visible after a stream failure, labels the transcript as last known, and exposes a keyboard-visible Retry action. A 401/403 history, SSE, or message-submission response now exposes a named access-status region, retains any loaded transcript as read-only context, invalidates the shared stream hook's in-flight callbacks, and hides Clear/retry, quick commands, composer, and confirmation controls. [`ceo/chat/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/ceo/chat/page.tsx>), [`use-ceo-stream.ts`](../../mas/apps/mas-dashboard/lib/ceo-feed/use-ceo-stream.ts), and [`ceo-chat-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/ceo-chat-states.spec.ts) cover stale recovery, history denial, message denial, and the existing accessibility baseline 3/3 (`beabb95`, `8ffb5df`, `038d5f2`). Native/live Redis/router and full WCAG evidence remain open.
- System visualisation fetches each source independently, retains responding sections when another source is unavailable, labels partial data as stale, and offers a retry action; PM integrations use the same last-known/conflict-preserving pattern for refresh failures. The targeted resilience checks live in [`app-operations.spec.ts`](../../mas/apps/mas-dashboard/e2e/app-operations.spec.ts).
- System visualisation now also has a focused accessibility baseline: named loading/error/ready page landmarks, horizontal visualization tabs with semantic tab/tabpanel links, and 44px breadcrumb, refresh, Mermaid-copy, path-trace, graph/detail, policy, retry, and back-link targets. The deterministic fixture-backed hierarchy/path-tracing test covers these semantics 1/1 (`ed5e551`). Full WCAG/native-Linux visual certification remains open.
- System visualisation now distinguishes a denied hierarchy read from a transient outage: a 401/403 hierarchy response renders an explicit access-denied region with no misleading Retry action, while independent partial failures retain available data and identify each failed source. The focused source-built resilience matrix now passes 4/4 for healthy, partial, offline, and denied hierarchy states (`db898e7`).
- PM integrations now also have a focused accessibility baseline: a named busy main landmark, explicit summary/connections/reconciliation/lifecycle regions, labeled lifecycle inputs, and 44px refresh/retry/generation/approval/apply controls. The existing fixture-backed conflict/stale-retry test covers these semantics 1/1 (`bbd6ba3`). Full WCAG/native-Linux visual certification and provider-owned evidence remain open.
- PM integrations now distinguish a denied read from a transient outage: a 401/403 response renders a named access-denied region, hides Refresh/Retry and lifecycle-plan generation, review, approval, and apply controls, and preserves only last-known reconciliation context after authorization is lost. The focused source-built matrix covers stale recovery, first-load denial, and post-read denial 3/3 (`7373360`).
- System Overview now also has a focused accessibility baseline: a named main and hero/status surface, explicit health/overview-metrics/first-run/company-project-state/Quick Links regions, decorative-icon suppression, and 44px graph/Quick Links/seed controls. The source-built first-run test covers these semantics and target sizes 1/1 for both `seeded` and `not_seeded` local deterministic orchestrator fixtures (`c07b4a6`). Full WCAG/native-Linux visual certification and live control-plane availability remain open.
- System Overview now classifies its seven independent control-plane/metrics reads as healthy, partial, or offline, names failed sources without inferring unavailable state, and exposes a bounded GET retry. The source-built recovery fixture passes 1/1 for both explicit offline and partial-source runs (`50cee61`). The shared `EmptyState` primitive now hides decorative status icons from assistive technology, covered by the offline overview assertion (`24be4ba`).
- The shared `ErrorBanner` primitive now marks its severity icon as decorative for assistive technology; the System Visualization partial-state fixture asserts the rendered status icon is hidden (`29b700c`).
- Project creation reads the active flow catalogue with `cache: "no-store"`, so a newly saved/versioned flow is selectable immediately after navigation instead of waiting for a stale browser response; the full flow-builder golden path now passes again.
- Flow editors render the generated node-schema contract and editable form (version, descriptions, required-any rules, field types, defaults, enums, CSV/JSON fields, governed workers, and approved Model Profiles). Deprecated `team_id`/`action` assignments are identified in the contract and remain editable only in the collapsed compatibility controls, which also preserve adapter extension keys.
- New-flow starter cards consume the canonical `/flow-templates` catalogue through the dashboard proxy, preserve template configs/evidence metadata, remap branch references, and retain a blank-canvas fallback for catalogue outages.
- System Overview now consumes the read-only `aiat.executive-reconciliation.v1`
  report and shows durable spend, active/total projects, terminal-run success,
  budget availability, model-profile findings, and reconciliation status. The
  proxy preserves the governance section context for this read. The same
  surface renders bounded `aiat.executive-views.v1` CFO, CTO, and CEO role cards
  without creating a second authority.
- Deterministic API-owned CEO actions and read responses publish the secret-safe
  `aiat.ceo-evidence.v1` envelope with bounded scalar record references and a trace;
  the CEO chat renders those citations and the synchronous `/ceo/message` response
  returns the same envelope for API clients. Credential values, arbitrary action
  payloads, and list contents are never copied into the citation surface. Known
  reference kinds render encoded internal links to project, flow, governance,
  worker, credential, integration, tool, project-evidence, and log sections plus
  a dedicated `/evidence/{kind}/{id}` record page. The bounded kinds include
  artifact, integration, model, runtime, tool, usage, worker-run, and trace
  records without exposing their payloads. The legacy model fallback accepts only
  explicit `AIAT_EVIDENCE: kind=id` markers, strips them from prose, and labels
  the resulting references `unverified`.
- Mermaid organisation definition can be copied as text; Mermaid rendering is not a bundled dashboard capability.
- Dashboard API proxies attach a bounded `X-AIAT-Dashboard-Section` context. The
  finite section policy and deterministic persisted ACL normalizer are committed
  as `d405ccb`; `e9b4da4` adds fail-closed middleware enforcement, persisted
  operator-only ACL updates, and strict operator-key credential proxies. The
  orchestrator applies them for human operator, CEO, service,
  worker, gateway, and PM-gateway principals, with the operator as the only
  full-surface recovery principal.
- `GET /dashboard/access`, `GET /dashboard/sections/{section}`, and operator-only `PUT /dashboard/sections/{section}/acl` expose the auditable section capability and persistence boundary.
- Credential and identity proxy routes use the operator principal rather than
  silently falling back to the shared service key; missing operator
  configuration fails closed.
- Executive action proxies forward CFO model-override, CTO worker-run, and CEO
  privileged-action requests with the operator key and governance section
  context, preserving the backend's `201`/`202` outcomes and secret-safe
  `aiat.executive-action.v1` response envelope. The proxies do not create a
  second authority or expose worker output/payload secrets.
- Governance now includes a typed operator action panel for those three
  routes. It requires the canonical identifiers/reason, validates dispatch and
  payload JSON, requires explicit CEO privileged-action confirmation, and
  renders only the returned envelope.
- The authenticated local Compose dashboard run passes 58/59 Playwright tests
  (one explicit safe DLQ-fixture skip), covering credential masking, worker
  lifecycle, project workspace creation/audit/cost views, CEO directives and
  hiring context, schema-driven flow editing, all eight branching/recovery
  scenarios, hiring board evaluation details, identity stale-record/retry state, PM integration
  conflict/stale retry state, project-detail stale/retry state, runtime-status
  panels, mobile shell keyboard
  focus recovery, hierarchy communication-policy/path tracing, and
  system-visualization partial/offline retry states.
  Secret-safe
  evidence is retained at
  [`mas/docs/provenance/dashboard_e2e_live.json`](../../mas/docs/provenance/dashboard_e2e_live.json).

### Product integration updates (2026-10-10)

- The Companies page now displays company-scoped recorded project usage,
  aggregate reservation reconciliation, and each configured budget pool's
  limit, used amount, available amount, and period. Each read is bound to the
  selected company, stale responses are ignored after a company switch, and
  the two sources expose independent loading, retry, and unconfigured states.
  Focused current-source Playwright coverage passes 2/2 and the authenticated
  BFF route tests pass 3/3 with mocked API responses and no provider dispatch.
  A scoped TypeScript check passed while excluding malformed generated
  `.next/dev/types` files; the workspace-wide check remains blocked by syntax
  errors in those generated files.

### Product integration updates (2026-10-09)

- Company manifest editing now refreshes canonical detail/history after a
  version conflict without discarding the operator's draft, shows the newer
  applied manifest read-only for review, and ignores late detail responses
  after company selection changes. The combined company-focused source-built
  Playwright checks pass 3/3.
- Project issue work now retains issue/revision-to-WorkerRun continuity after
  retries and reloads, loads bounded older run history, filters BFF rows to the
  requested project, and prevents stale history responses from replacing a
  refreshed view. Worker Run retry is offered only for eligible unbound
  failures; flow-bound runs are directed to their owning flow controls. The
  affected company/project/worker dashboard suites pass 22/22 with mocked API
  responses and no provider dispatch; focused BFF tests pass 11/11.
- Additional current-source operator regressions now cover CEO pending
  confirmation restoration (1/1), worker evaluation-history retry/error states
  (5/5), URL-encoded credential deletion names (4/4), flow-editor route and
  response-race recovery (6/6), tool-catalogue stale-refresh protection (4/4),
  and visible WorkerRun artifact names (8/8). Model preview freshness passes
  6/6, project artifact navigation passes 4/4, and PM project-list retry passes
  1/1. These are separate fixture-backed runs, not a full-suite aggregate, and
  none dispatched to an external provider.
- The Companies page can retry only its worker-catalogue read after a registry
  failure (focused group 4/4). The Approvals inbox fences a paged project
  decision response from an older refresh snapshot (5/5), and the Flows list
  now reports interrupted deletion and verifies status through refresh (5/5).
  E2E cleanup recognizes namespaced fixture records; ordinary names such as
  `tmp`, `proj-123`, `C-123 Workstream`, and `Test Project 123` no longer match
  cleanup candidates (policy spec 1/1).
- CEO chat now labels uncertain and denied delivery per request, reconciles a
  delayed receipt, and restores or clears only the draft associated with that
  request while preserving newer operator input. Its current-source suite
  passes 10/10. Project retry/archive failures refresh canonical state and offer
  recovery (1/1); stale WorkerRun actions remain disabled pending a successful
  refresh (3/3); tool-group expansion choices survive refresh (5/5); and
  external-account rotation/closure results explain pending approval and link
  to its inbox (2/2).
- Governance now offers a guided selector for four existing approval-required
  operations; raw action/payload JSON remains under Advanced and every request
  still requires separate human approval (8/8). PM integrations lists bounded
  recent inbound-canary summaries for operator inspection while retaining the
  existing plan-ID detail route (2/2). The current-source mocked CEO,
  governance, and PM suites passed 20/20 together; no provider call was made.
- Changed dashboard TS/TSX files pass targeted ESLint, and the isolated scoped
  TypeScript check passes. The checked-in generated `.next/dev/types` artifacts
  are not used by this isolated typecheck. The source-copied dashboard package
  also passes `next build --webpack`, including its full TypeScript build check.
  The default Turbopack attempt from `/tmp` was blocked by the temp workspace's
  external `node_modules` symlink, so that was a harness limitation. These are
  dashboard package checks, not native release evidence or the complete
  CEO-to-provider journey.

### Product integration updates (2026-10-07)

- Executive actions now use separate worker-run fields and validate UUIDs, bounded required strings, and JSON-object inputs before submission. CEO privileged requests still require the explicit confirmation and go through the audited approval API. The focused governance E2E covers malformed and valid payloads (`2052982a`).
- CEO privileged requests now default to a bounded selector for four existing approval-required operational actions, with a required justification/target context and explicit confirmation. The panel creates only the existing audited approval request; a separate human decision remains required. Free-form action and payload JSON are still available only under “Advanced action and payload.” The source-built governance suite passes 8/8, and the pending-receipt-to-inbox flow passes 1/1 with mocked APIs and no provider call.
- The governed CTO worker-run form also exposes the canonical optional per-run USD cost cap and positive whole-second timeout. Blank values preserve the existing policy defaults; a zero cost is not presented as an unset cap. Worker-specific task input and the CFO's unstructured optional scope remain advanced because the API publishes no field schema for them. Focused mocked governance form tests pass 3/3, including invalid-value rejection and canonical request fields; no provider call was made.
- The Models page exposes a read-only governance-resolution preview with selected profile/version, reason codes, and a cost estimate. Preview results do not authorize or dispatch provider calls (`89aa1a7d`).
- Governance includes a worker steward surface for immutable-candidate review, rollout/canary actions, and rollback through existing steward APIs. It preserves section access denial and does not claim live worker certification (`e873e46b`).
- The PM integrations page exposes connection-scoped reconciliation, conflict disposition, bounded recent canary-plan listing, selected-plan inspection, and outbox/reconciliation detail. Mapping and dead-letter collection discovery remain limited by the canonical API surface (`57d31337`, `1f9b7a1a`).
- Project creation supports a prepared INIT record and the project page exposes an operator-only start action with retry feedback. The six-feature source-built dashboard E2E subset passed 19/19 on 2026-10-07 with API calls mocked; this does not claim provider-backed project execution (`1aea2f80`).
- The Approvals page combines CEO privileged requests with a bounded, cursor-paged read of project decisions. Project-decision actions still go through the owning project endpoint, CEO privileged decisions use the audited existing endpoint, and model-version approvals remain a separate action. Its focused source-built suite passes 7/7, including paging, stale conflict, duplicate submission, and existing privileged-approval behavior; no provider call is made.
- CEO privileged-action receipts now show the pending approval record, risk, and a deep link to its exact inbox request. Query changes update the selected request, stale refresh responses cannot overwrite newer selections, and decision controls stay hidden until the selected pending state is freshly verified. After a refresh failure, the operator must re-enter the reason and confirmation. Recording an inbox decision does not dispatch the privileged action. The focused source-built receipt/inbox E2E passes 5/5 (`ceo-action-approval-receipt.spec.ts`, `privileged-approvals.spec.ts`).
- Project Detail now lets an operator create issues, edit revisioned issue fields, refresh after a `409` conflict, and add comments. The BFF fixes comment attribution to the authenticated dashboard operator; the source-built Playwright flow passes 1/1, and focused route-handler validation passes 7/7 through `npm run test:issue-bff`. Those route tests verify forwarding and upstream ownership-error propagation with an orchestrator stub; they do not claim live FastAPI ownership integration.
- PM project discovery now filters provider-binding rows by both the selected project and connection, exposes provisioning details/blockers, offers the canonical retry action, and links to shared DLQ review without attributing queue items to a connection. Its focused source-built suite passes 3/3 without contacting a provider.
- The Companies page now has guided controls for department/chief configuration,
  registered-worker assignment, supported company budget keys, and a staged
  CEO handoff. Drafts still use the canonical manifest validate/apply APIs.
  Source-built Playwright coverage passes 1/1 for the guided editor; the
  existing company create/review/apply/history spec passed 1/1 separately.
  These tests use mocked API responses.

### Product integration updates (2026-10-10)

- CEO Chat now honors an explicit `prepare_only` choice for both project
  creation and preparation requests. It creates one `INIT` project, records the
  request as project context, and leaves feasibility dispatch to the operator's
  later Project Detail start action. The CEO message ID is the stable project
  creation idempotency key across command recovery. Focused CEO API tests pass
  112/112, the source-built mocked chat E2E passes 1/1, and dashboard typecheck
  passes. No model/provider call is made; the full CEO-to-worker journey remains
  unproven.
- The live local CEO prepare-only flow now verifies the running API contract
  before submission, resolves the created project by its unique name instead
  of relying on asynchronously hydrated chat history, checks the exact saved
  brief and `INIT` state, confirms zero worker runs, opens the matching evidence
  link, and deletes only that still-`INIT` disposable project. The focused live
  Playwright flow passes 1/1. It does not start CEO work or prove provider-backed
  execution.
- Executive action forms now offer current project, Model Profile, and worker
  choices instead of requiring copied identifiers, and reject malformed or
  stale choices before submission. The focused governance UI suite passes 6/6,
  including choice submission, stale-option rejection, and access boundaries.
  API responses are mocked; no live executive action or provider call was run.
- Project issue detail can start an audited CTO WorkerRun for a selected
  dispatchable worker after explicit budget/provider-use confirmation. The
  issue revision supplies retry idempotency and the result links to run
  evidence. The bounded prompt preserves the gateway adapter's required input
  shape and identifies issue text as untrusted data; the adapter sends it as a
  user message without an ungoverned fallback. Its focused source-built
  Playwright suite passes 5/5, including the gateway-shaped task payload, and
  an isolated current-source dashboard build and typecheck pass. APIs were
  mocked and no provider call was made. Provider-backed execution remains
  unauthorized and the complete CEO-to-worker flow remains partial.
- The Hiring Board provides a bounded edit form for team assignment and adapter
  entrypoint/module. The focused worker-management Playwright suite passes
  3/3, and its operator BFF tests pass 4/4; the form deliberately does not
  expose runtime, credential, model, or sandbox policy fields.
- Project Detail can preview bounded text documents and download generated
  documents through a project-scoped authenticated BFF. The preview uses
  text rendering with a 512 KiB cap; the source-built project-detail suite
  passes 7/7 and the BFF tests pass 5/5. API responses are mocked, so this is
  dashboard behavior coverage rather than live object-store certification.
- Project Detail now offers an authenticated artifact-download action only
  when project/run/blob/hash/size metadata passes bounded validation, including
  project ownership, WorkerRun UUID, safe relative path, expected blob key,
  SHA-256 agreement, and byte-size agreement. The BFF forwards only the
  project-scoped artifact download route; the orchestrator rechecks ownership
  and checksum before returning bytes. Download errors remain visible beside
  the artifact. Focused validation passes: artifact-download BFF 4/4,
  Project Detail download/recovery Playwright 1/1, and typecheck. These tests
  mock the API response and do not certify live object storage or a generated
  OpenCode artifact.
- Flow approval-node actions now select exactly one pending project gate
  bound to the running node execution, then use the canonical project decision
  endpoint. Missing or ambiguous binding disables decisions; failed requests
  remain retryable. Focused project-detail coverage passes 7/7. The backend
  binds gates durably and resolves decisions with the flow transition; its
  focused API/storage suite passes 278 tests with one database integration
  skip.

### Product integration update (2026-10-12)

- Project Detail now refreshes queued/nonterminal canonical WorkerRuns every
  10 seconds while the project activity view is open, shows accessible state
  badges and refresh status, and keeps the existing project-scoped run/evidence
  links. The focused source-built activity E2E passes 3/3; this proves UI
  refresh behavior against mocked API responses, not worker dispatch.
- Worker Run detail now shows a bounded mediated-tool effect timeline through
  the authenticated dashboard BFF. It renders only the safe scalar projection
  and request digest prefix, with loading, empty, error, and retry states;
  tool arguments, responses, and idempotency keys are not shown. Focused
  Playwright passes 3/3, BFF tests pass 5/5, and typecheck/changed-file lint
  pass. These UI checks do not claim a live OpenCode execution.
- Project completion failures now explain the selected evidence policy,
  list bounded failed checks, and link to the canonical project evidence page.
  The transition BFF derives the operator actor, accepts only bounded document
  lifecycle context, and redacts arbitrary upstream error text. Its focused
  BFF suite passes 3/3 and the Project Detail evidence/error Playwright cases
  pass 2/2. These checks do not claim a completed worker run.

### Dashboard stabilization pass (2026-11-21)

- Audited all 32 dashboard routes live (fresh production build), fixed every
  fault found, and re-verified end to end: route sweep 32/32 clean (no
  console errors, no failed requests), user journeys 3/3, full Playwright
  suite 231 passed with 2 environment-gated skips (`AIAT_LIVE_DLQ_ID`,
  `EXPECTED_OVERVIEW_STATE`), and `tsc --noEmit` clean.
- The running container served a stale October prebuild while the source had
  moved on (missing company selector, migration-panel duplication, analytics
  redirects). Rebuilt `mas/dashboard:dev` from a staged context and
  redeployed it; the sweep probe (`scripts/dashboard-sweep.mjs`) now guards
  against build/source drift on every route.
- Streams proxy now mirrors the message-router token precedence
  (`AGENT_TOKEN_SECRET`, then `ROUTER_SECRET`): CEO chat, CEO feed, and
  Agent Streams returned 401 after the values diverged.
  [`app/api/streams/[team_id]/route.ts`](../../mas/apps/mas-dashboard/app/api/streams/[team_id]/route.ts)
- Overview normalizes the `/system/status` state before comparison: the
  orchestrator reports `RUNNING` and the page showed "Status unknown" with a
  red dot while the pill read RUNNING. Pending-approvals KPI hint fixed.
- Analytics routes no longer blind-redirect off-dashboard to dead localhost
  URLs. They are in-dashboard launchers (target URL, Open, Copy URL) because
  both upstream dashboards send `frame-ancestors 'none'`, so embedding can
  never render. `LITELLM_DASHBOARD_URL`/`OMNIROUTE_DASHBOARD_URL` are set for
  the dev port map, and CSP carries a matching `frame-src` allowance.
- Light-theme readability repaired at the shared layer: `PageHeader` title,
  `FilterChip` active tone, `dashboard-surface`/`-strong`/`toolbar`
  primitives (which `@apply` slate and so escape the substring remaps),
  gray-palette and accent `-100/-200/-300` remaps, and white-text scoping
  that spares solid dark controls. Verified with light and dark screenshots
  of Overview, Projects, and CEO chat.
- Sidebar "Control plane online" was hardcoded; it is now a live indicator
  (`ControlPlaneStatus`, 30s `/api/health` poll, online/degraded/offline)
  shared with the mobile header.
- Identity resources: visible loading state, per-action success feedback,
  hidden Actions column when no row has actions, state-gated row actions
  (no Suspend/Archive on terminal rows), per-resource empty copy, stale
  reset on resource switch, and full (untruncated) columns.
- Integrations: "Retry project list" no longer triggers a bindings
  side-effect fetch; static canary empty-text no longer steals
  `role="status"` uniqueness.
- Companies: supplementary section errors no longer double `role="alert"`;
  demoted to warning/status so the page-level error alert stays unique.
- Model Profiles: version hint renders the edited version, not a hardcoded
  `1.0.0`. Flow detail: legacy migration row no longer duplicates the node
  label as visible text. Logs: silent transport close now surfaces feedback
  with Retry. Evidence: new `/evidence/[kind]` index (previously 404).
  Projects: flow attach select has an accessible label.
- New coverage: [`user-journeys.spec.ts`](../../mas/apps/mas-dashboard/e2e/user-journeys.spec.ts)
  (UI project create/open/delete; CEO-talk project create/inspect/follow-up;
  CEO company status), [`observability-pages.spec.ts`](../../mas/apps/mas-dashboard/e2e/observability-pages.spec.ts)
  (logs transport failure, analytics launchers, evidence kind index), and
  the [`dashboard-sweep.mjs`](../../mas/apps/mas-dashboard/scripts/dashboard-sweep.mjs)
  route probe (console errors, failed requests, timings, screenshots).
- Test repairs: `E2E_ORCHESTRATOR_URL` honored in the CEO handoff and live
  DLQ specs (both hardcoded `:8000`, so the handoff silently skipped on the
  dev host); `flow-builder` and `flow-runtime-test2` select the flow by
  label instead of positional `select.last()` (broke when the company
  selector was added). Removed 10 orphaned root helper scripts
  (`record-videos`, `take-screenshots`, `*-test-runner`, etc.).
- Recommendations carried to the operator backlog: archive or delete the 16
  stale FAILED probe projects and extend fixture-name cleanup patterns;
  add per-request CEO cost visibility and persistent chat history; add a
  `/system-viz` states spec; give `ErrorBanner` an error-tone/polite-role
  variant for supplementary sections; record overview source-outage history
  instead of current status only; run e2e against a freshly built image in
  CI plus the sweep nightly; persist the host-bootstrap env
  (`AIAT_DEV_*` ports, sandbox subnet) so `compose up` is reproducible
  without the release-hold bypass; schedule a full stack restart to
  complete secret-rotation alignment; repair `mas/.venv` (root-owned
  `lib64` symlink breaks `uv run`).

### Dashboard continued-fixes pass (2026-11-23)

- Re-verified the live stack before changing anything: route sweep 32/32
  clean, user journeys 3/3, all containers healthy.
- Corrected the 2026-11-21 backend-failure note: the
  `fails_closed_without_configured_credentials` 401-vs-503 mismatch was
  contaminated shell environment (keys exported by a debug command), not a
  code bug. The test passes in a clean environment; no backend change needed.
- `ErrorBanner` gained an `assertive` prop (default true for
  tone="error"). CEO feed, CEO chat stream, and flows-list
  supplementary failures now announce politely (`role="status"`).
  Approvals and companies were reverted to assertive after dedicated
  specs (`privileged-approvals`, `company-admin`) were found asserting
  `role="alert"` on those banners — the polite variant stays available
  for genuinely supplementary sections only.
- Added `e2e/system-viz-states.spec.ts` (tabs, total-failure Retry
  recovery, partial-warning retention, hierarchy-denial status) and an
  operator-local overview source-outage history
  (`components/overview/SourceOutageHistory.tsx`, localStorage ring of the
  last 10 outage loads, covered in `system-overview-recovery.spec.ts`).
- Rebuilt `mas/dashboard:dev` and redeployed. The fresh image exposed
  suite rot that the previous build had masked: strict `**/api/**`
  fixtures now allow the shell health probe (`GET /api/health` from the
  sidebar + mobile header) in 6 specs; the CEO receipt spec was rewritten
  from the removed "Advanced action" details element to the guided
  privileged-action form; PM integration specs were updated from UUID
  textboxes to the current lifecycle selects; the workspace artifact
  fixture now satisfies download integrity verification (digest headers,
  byte size, checksum); flow-runtime tests 4/5 now complete the Decision
  Switch after rejection and assert the real `Flow FAILED`/`Flow RUNNING`
  tab state instead of matching the static "Failed" end-node label.
- Full-suite result on the fresh image: 259 passed, 0 failed, 2
  environment-gated skips (`AIAT_LIVE_DLQ_ID`, `EXPECTED_OVERVIEW_STATE`).
- Real product bug found via the suite: deciding a deep-linked approval
  (`/approvals?request_id=`) never refetched the audit list because the
  post-decision query-strip navigation is swallowed on direct deep-link
  landings (works after client-side navigation). `decide()` now refetches
  explicitly and the refetch preserves the decision notice instead of
  overwriting it with "not currently pending".
- Suite robustness: hiring-board now uses the `searchbox` role;
  system-status failure injection is flag-controlled instead of
  request-counted (the 15s poll shifted positional failures);
  Playwright workers capped at 4 (the 0.5-CPU dashboard container
  starves under 20-way parallel browsers).
- Remaining backlog notes: tests 2/3 of `flow-runtime-test2` still assert
  static branch labels rather than routed state.

### Dashboard de-mocking pass (2026-11-23)

- Inventoried user-visible mocks with three read-only scouts (proxy routes
  + lib helpers, backend endpoints, dashboard dead controls). Genuine
  findings: 2 hardcoded system-viz datasets, 1 dead `/audit` link, 1
  failure-swallowing documents aggregation, 1 silent-empty workers/runs
  endpoint, and the `ENABLE_CEO_FAKE_RESPONSE` legacy CEO fallback.
  Deferred by design: `GET /evaluations` returns `[]` until the agent
  runtime ships its persistence writer (no live source exists yet).
- System-viz orchestration is now live: new backend `GET /workflow/graph`
  (pure computation over `ProjectState` + `TRANSITIONS` /
  `WILDCARD_TRANSITIONS`, the same tables `resolve_transition` consults)
  plus stored `/flows` mapped from `definition_json`; proxy fails 502 with
  a stale-data warning instead of hardcoded flows. Backend has no stored
  flows, so the tab honestly shows states + "no flows defined".
- System-viz permissions are now live: new backend `GET /system/policy`
  exports `POLICY_RULES`, `TEAM_TIERS`, team-registry constants, and
  `MessageType`-derived display groups; the proxy overlays live
  `teams/*.yaml` tool grants and computes the communication matrix from
  those inputs. This also fixed a latent UI lie: the old matrix showed
  `worker → C-suite` messaging as allowed, which the engine denies.
- Deleted the CEO legacy fallback (`_publish_ceo_response`,
  `_ceo_fallback_evidence`, model-binding helpers, 4 tests). The flag was
  unset in every live env, so production behavior is byte-identical; the
  removal only deletes a dead code path that could fabricate citations.
- Small fixes: credentials audit link now points at the real
  `/identity-audit` route; documents aggregation returns a per-source
  `errors` map (no consumer fetches that GET yet); workers/runs without
  persistence raises the sibling-precedent 503 instead of `[]`.
- Live-stack note: the orchestrator container bind-mounts
  `/home/maaro/aiat-deploy/mas/...` (a newer checkout, detached HEAD),
  not this worktree. The 6 backend hunks were verified to apply cleanly
  there (`git apply --check`) and ported, then the container was
  restarted; both new endpoints return live engine data with service
  auth. The deploy copy carries that patch uncommitted for the operator
  to reconcile. Dashboard was rebuilt from this worktree
  (`mas/dashboard:dev`) and swapped in (previous container kept stopped
  as `mas-dashboard-old` for rollback).
- Suite hardening from shared-stream backlog drift (not product bugs):
  the CEO hiring spec now scopes evidence assertions to the article
  containing its unique worker name, and the company-status journey
  matches the latest status paragraph. Full-suite runs must export
  `E2E_ORCHESTRATOR_URL=http://127.0.0.1:18000` or artifact cleanup
  silently no-ops against the default `:8000`.
- Verification on the shipped build: route sweep 32/32 clean, `tsc`
  clean, backend `test_ceo_chat.py` + `test_workflow_graph_api.py` green,
  full Playwright suite 261 passed / 0 failed / 2 env-gated skips.

### Real-flow testing and debugging pass (2026-11-23)

- Drove the full lifecycle live through CEO chat only: create (prepare +
  immediate) → status → start → feasibility (agent-driven) → approval
  gate → approve → `PDR_CREATION` → auto `PDR_REVIEW`; hire → evaluate →
  approve/activate guards; token-bound delete confirmation. All probe
  artifacts removed afterwards.
- Found and fixed 4 backend bugs (each with regression tests, each
  ported to the live deploy copy and verified live):
  - Project-status phrasing (`state of project "X"?`) captured
    `project "X"?` and raised HTTP 404, leaving chat unanswered; the
    extractor now tolerates the `project` prefix and `?!` terminators,
    and a miss returns `needs_project` chat guidance.
  - `start project X` created a new project instead of starting the
    existing one; new `project_start` intent transitions `INIT` →
    `FEASIBILITY_CHECK` via the workflow controller (already-started /
    non-startable answered in chat, no 409s to the UI).
  - Flow intent matched `flow` as a substring (`flowprobe_engineer`
    stole worker evaluate/approve); trigger now uses word boundaries.
  - `evaluate worker` crashed with 500 (`evaluate_worker()` endpoint
    called without its `request` arg); core extracted to
    `_evaluate_worker_core`, intent enforces the operator credential.
- Unblocked the agent runtime: OmniRoute had zero provider connections
  (bootstrap never ran; free/scraped upstreams all banned/403), so every
  `think()` failed and projects stalled in `FEASIBILITY_CHECK`. Ran
  `configure_omniroute.py` with the deploy `.env` keys (management auth
  accepts the API key); `omniroute-coding` now completes live.
- Operator key hygiene: Gemini key revoked by Google as leaked; Groq key
  401s. Both connections exist in OmniRoute but fail upstream — rotate
  `GEMINI_API_KEY` / `GROQ_API_KEY` and re-run the bootstrap.
  Cerebras/Mistral/OpenRouter/Cloudflare/NVIDIA keys verified alive.
- Journey spec hardened again: the project-state question now scopes
  `INIT` to the article containing the project name (previously passed
  on backlog pollution while the endpoint 404'd).
- Verification: backend `test_ceo_chat.py` 123 passed; full Playwright
  suite 261 passed / 0 failed / 2 env-gated skips on the live stack.

## Code anchors

- Dashboard application: [`mas/apps/mas-dashboard/app/`](../../mas/apps/mas-dashboard/app/)
- Operator sign-in accessibility: [`login/page.tsx`](<../../mas/apps/mas-dashboard/app/login/page.tsx>) and [`login-accessibility.spec.ts`](../../mas/apps/mas-dashboard/e2e/login-accessibility.spec.ts) (`d928834`)
- Components: [`mas/apps/mas-dashboard/components/`](../../mas/apps/mas-dashboard/components/)
- Shared empty-state accessibility: [`EmptyState.tsx`](../../mas/apps/mas-dashboard/components/ui/EmptyState.tsx) (`24be4ba`)
- Shared error-banner accessibility: [`ErrorBanner.tsx`](../../mas/apps/mas-dashboard/components/ui/ErrorBanner.tsx) and [`app-operations.spec.ts`](../../mas/apps/mas-dashboard/e2e/app-operations.spec.ts) (`29b700c`)
- Flow editor: [`mas/apps/mas-dashboard/app/(dashboard)/flows/`](<../../mas/apps/mas-dashboard/app/(dashboard)/flows/>)
- Generated flow contract/form: [`mas/apps/mas-dashboard/components/flows/NodeSchemaContractSummary.tsx`](../../mas/apps/mas-dashboard/components/flows/NodeSchemaContractSummary.tsx), [`mas/apps/mas-dashboard/components/flows/NodeSchemaForm.tsx`](../../mas/apps/mas-dashboard/components/flows/NodeSchemaForm.tsx)
- Project workspace: [`mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx>)
- System visualisation: [`mas/apps/mas-dashboard/components/system-viz/`](../../mas/apps/mas-dashboard/components/system-viz/)
- System-visualisation access-denied and resilience state: [`system-viz/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/system-viz/page.tsx>) and [`app-operations.spec.ts`](../../mas/apps/mas-dashboard/e2e/app-operations.spec.ts) (`db898e7`)
- System-visualisation accessibility state: [`system-viz/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/system-viz/page.tsx>), [`HierarchyViz.tsx`](../../mas/apps/mas-dashboard/components/system-viz/HierarchyViz.tsx), [`PermissionsViz.tsx`](../../mas/apps/mas-dashboard/components/system-viz/PermissionsViz.tsx), [`OrchestrationViz.tsx`](../../mas/apps/mas-dashboard/components/system-viz/OrchestrationViz.tsx), and [`app-operations.spec.ts`](../../mas/apps/mas-dashboard/e2e/app-operations.spec.ts) (`ed5e551`)
- System Overview accessibility and source-status recovery: [`page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/page.tsx>), [`QuickLinkCard.tsx`](../../mas/apps/mas-dashboard/components/ui/QuickLinkCard.tsx), [`SeedDefaultCompanyButton.tsx`](../../mas/apps/mas-dashboard/components/SeedDefaultCompanyButton.tsx), [`first-run-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/first-run-states.spec.ts), and [`system-overview-recovery.spec.ts`](../../mas/apps/mas-dashboard/e2e/system-overview-recovery.spec.ts) (`c07b4a6`, `50cee61`)
- PM-integrations accessibility state: [`integrations/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/integrations/page.tsx>) and [`app-operations.spec.ts`](../../mas/apps/mas-dashboard/e2e/app-operations.spec.ts) (`bbd6ba3`)
- Dashboard shell accessibility: [`DashboardShell.tsx`](../../mas/apps/mas-dashboard/components/DashboardShell.tsx), [`Sidebar.tsx`](../../mas/apps/mas-dashboard/components/Sidebar.tsx), [`dashboard-shell-accessibility.spec.ts`](../../mas/apps/mas-dashboard/e2e/dashboard-shell-accessibility.spec.ts)
- Theme preference and palette foundation: [`ThemeProvider.tsx`](../../mas/apps/mas-dashboard/components/ThemeProvider.tsx), [`ThemeToggle.tsx`](../../mas/apps/mas-dashboard/components/ThemeToggle.tsx), [`globals.css`](../../mas/apps/mas-dashboard/app/globals.css), [`dashboard-theme.spec.ts`](../../mas/apps/mas-dashboard/e2e/dashboard-theme.spec.ts)
- Bounded evidence detail proxy/read model: [`mas/apps/mas-dashboard/app/api/evidence/[kind]/[id]/route.ts`](<../../mas/apps/mas-dashboard/app/api/evidence/[kind]/[id]/route.ts>), [`dashboard-evidence-detail.spec.ts`](../../mas/apps/mas-dashboard/e2e/dashboard-evidence-detail.spec.ts)
- Artifact/usage evidence authorities: [`get_artifact_evidence`](../../mas/apps/orchestrator-api/orchestrator_api/main.py), [`get_usage_event_evidence`](../../mas/apps/orchestrator-api/orchestrator_api/main.py), [`get_project_usage_event`](../../mas/packages/mas-core/mas_core/memory/storage.py), and [`test_evidence_detail_routes.py`](../../mas/apps/orchestrator-api/tests/test_evidence_detail_routes.py)
- Identity resource state, accessibility, and route matrix: [`IdentityResourcePage.tsx`](../../mas/apps/mas-dashboard/components/identity/IdentityResourcePage.tsx), [`identity-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/identity-states.spec.ts), and [`identity-resource-matrix.spec.ts`](../../mas/apps/mas-dashboard/e2e/identity-resource-matrix.spec.ts) (`a260e04`, `485dfd2`)
- PM integration conflict/stale and access-denied state: [`integrations/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/integrations/page.tsx>), [`app-operations.spec.ts`](../../mas/apps/mas-dashboard/e2e/app-operations.spec.ts) (`7373360`)
- Project-detail stale/retry state: [`projects/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx>), [`app-operations.spec.ts`](../../mas/apps/mas-dashboard/e2e/app-operations.spec.ts)
- Project-detail first-load/retry and canonical-read/workflow-mutation access-denied state: [`projects/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx>), [`project-detail-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-detail-states.spec.ts) (`0671eaa`)
- Project evidence package stale/retry and canonical-read access-denied state: [`projects/[id]/evidence/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/evidence/page.tsx>), [`project-evidence-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-evidence-states.spec.ts) (`00f81b5`)
- Project-detail accessibility state: [`projects/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx>), [`project-detail-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-detail-states.spec.ts) (`40b87dd`)
- Evidence-detail accessibility and bounded scalar-read access-denied state: [`evidence/[kind]/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/evidence/[kind]/[id]/page.tsx>), [`dashboard-evidence-detail.spec.ts`](../../mas/apps/mas-dashboard/e2e/dashboard-evidence-detail.spec.ts) (`32f3a76`, `23e2db9`)
- Project-workspace stale/retry state: [`projects/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/page.tsx>), [`project-workspace-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-workspace-states.spec.ts)
- Project evidence package stale/retry and accessibility state: [`projects/[id]/evidence/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/[id]/evidence/page.tsx>), [`project-evidence-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/project-evidence-states.spec.ts) (`bc80ad5`, `89091c1`)
- Governance stale/retry, accessibility, and access-denied state: [`governance/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/governance/page.tsx>), [`ExecutiveActionPanel.tsx`](../../mas/apps/mas-dashboard/components/governance/ExecutiveActionPanel.tsx), [`governance-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/governance-states.spec.ts) (`52de581`, `f4ae7eb`, `888fde3`)
- System status stale/retry and accessibility state: [`system/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/system/page.tsx>), [`system-status-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/system-status-states.spec.ts) (`f445c17`, `543f392`)
- Projects list stale/retry, accessibility, and access-denied state: [`projects/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/projects/page.tsx>), [`projects-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/projects-states.spec.ts) (`7828b48`, `17d25b0`)
- Tools catalogue stale/retry, accessibility, and access-denied state: [`tools/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/tools/page.tsx>), [`app/api/tools/route.ts`](../../mas/apps/mas-dashboard/app/api/tools/route.ts), [`tools-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/tools-states.spec.ts) (`5f4b0eb`, `83e39e6`, `b418f8a`)
- Dead-letter queue stale/retry, accessibility, and access-denied state: [`dlq/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/dlq/page.tsx>), [`app/api/dlq/route.ts`](../../mas/apps/mas-dashboard/app/api/dlq/route.ts), [`app/api/dlq/[id]/replay/route.ts`](<../../mas/apps/mas-dashboard/app/api/dlq/[id]/replay/route.ts>), [`FilterChips.tsx`](../../mas/apps/mas-dashboard/components/ui/FilterChips.tsx), [`dlq-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/dlq-states.spec.ts) (`823fa6d`, `99a19a2`, `e6ab3a1`)
- Credentials stale/retry, accessibility, and access-denied state: [`credentials/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/credentials/page.tsx>), [`BulkActionBar.tsx`](../../mas/apps/mas-dashboard/components/ui/BulkActionBar.tsx), [`credentials-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/credentials-states.spec.ts) (`970f09c`, `e6e6980`, `93fdfbc`, `982c9c0`)
- Metrics partial/stale/retry, accessibility, and access-denied state: [`metrics/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/metrics/page.tsx>), [`app/api/metrics/route.ts`](<../../mas/apps/mas-dashboard/app/api/metrics/route.ts>), [`lib/prometheus.ts`](../../mas/apps/mas-dashboard/lib/prometheus.ts), [`metrics-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/metrics-states.spec.ts) (`85596b0`, `da113af`, `b64b15e`)
- Flows list stale/retry, accessibility, and access-denied state: [`flows/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/flows/page.tsx>), [`flows-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/flows-states.spec.ts) (`6b0413b`, `3108b02`)
- Flow editor load/stale/retry, accessibility, and access-denied state: [`flows/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/flows/[id]/page.tsx>), [`flow-store.ts`](../../mas/apps/mas-dashboard/lib/flow-store.ts), [`flow-editor-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/flow-editor-states.spec.ts) (`140af1c`, `392d264`)
- Container Logs stale/retry, accessibility, and access-denied state: [`logs/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/logs/page.tsx>), [`app/api/logs/[container]/route.ts`](<../../mas/apps/mas-dashboard/app/api/logs/[container]/route.ts>), [`logs-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/logs-states.spec.ts) (`280d363`, `993b1cb`, `156597c`)
- Agent Streams stale/retry, accessibility, and access-denied state: [`streams/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/streams/page.tsx>), [`app/api/streams/[team_id]/route.ts`](../../mas/apps/mas-dashboard/app/api/streams/[team_id]/route.ts), [`streams-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/streams-states.spec.ts) (`3e8a0ea`, `d320383`, `118ff18`)
- Hiring Board stale/retry, accessibility, and access-denied state: [`workers/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/workers/page.tsx>), [`workers-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/workers-states.spec.ts) (`7541b84`, `826b4c5`, `553f196`)
- CEO Live Feed stale/retry, accessibility, and access-denied state: [`ceo/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/ceo/page.tsx>), [`app/api/streams/[team_id]/route.ts`](<../../mas/apps/mas-dashboard/app/api/streams/[team_id]/route.ts>), [`ceo-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/ceo-states.spec.ts) (`1761429`, `1f947a9`, `a3cbd99`)
- CEO Command Center chat stale/retry, accessibility, and access-denied state: [`ceo/chat/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/ceo/chat/page.tsx>), [`use-ceo-stream.ts`](../../mas/apps/mas-dashboard/lib/ceo-feed/use-ceo-stream.ts), [`ceo-chat-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/ceo-chat-states.spec.ts) (`beabb95`, `8ffb5df`, `038d5f2`)
- Executive reconciliation proxy, role-view proxy, and role cards: [`mas/apps/mas-dashboard/app/api/executive/reconciliation/route.ts`](../../mas/apps/mas-dashboard/app/api/executive/reconciliation/route.ts), [`mas/apps/mas-dashboard/app/api/executive/views/[role]/route.ts`](<../../mas/apps/mas-dashboard/app/api/executive/views/[role]/route.ts>), [`mas/apps/mas-dashboard/app/(dashboard)/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/page.tsx>)
- Executive action proxies: [`mas/apps/mas-dashboard/app/api/executive/actions/`](../../mas/apps/mas-dashboard/app/api/executive/actions/)
- Executive action panel: [`mas/apps/mas-dashboard/components/governance/ExecutiveActionPanel.tsx`](../../mas/apps/mas-dashboard/components/governance/ExecutiveActionPanel.tsx)
- CEO evidence citation/deep-link surfaces: [`mas/apps/mas-dashboard/app/(dashboard)/ceo/chat/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/ceo/chat/page.tsx>), [`mas/apps/mas-dashboard/app/(dashboard)/evidence/[kind]/[id]/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/evidence/[kind]/[id]/page.tsx>)
- CEO Live Feed stale/retry state: [`mas/apps/mas-dashboard/app/(dashboard)/ceo/page.tsx`](<../../mas/apps/mas-dashboard/app/(dashboard)/ceo/page.tsx>), [`ceo-states.spec.ts`](../../mas/apps/mas-dashboard/e2e/ceo-states.spec.ts)
- E2E tests: [`mas/apps/mas-dashboard/e2e/`](../../mas/apps/mas-dashboard/e2e/)
- Package versions: [`mas/apps/mas-dashboard/package.json`](../../mas/apps/mas-dashboard/package.json)

## Target information architecture

- Executive home and CEO copilot.
- Projects and evidence workspaces.
- Flows and live instances.
- Company, people, workers, stewards, hiring, and rollouts.
- Governance for budgets, models, grants, policies, source/version provenance, third-party metadata, and approvals.
- PM/SCM integrations and lifecycle evidence.
- Identity, mail, credentials, external accounts, and browser sessions.
- Operations for health, analytics, traces, logs, streams, DLQ, schedules, backup, shutdown, and recovery.

## Live Operations Center — Target

**Decision date:** 2026-12-08. **Status:** Target, not implemented or certified
by this document update. The existing System Visualization, Agent Streams,
CEO feed, project activity, governance run/trace detail and approval inbox
are foundations, not proof of the new consolidated capability.

### Operator views and navigation

| View | Target behaviour |
| --- | --- |
| Company office | Optional 2D animated departments, teams and workers generated from the current organisation registry; zoom, filter and inspect actual activity. |
| Live organisation | Reuse the existing hierarchy/policy visualisation; distinguish reporting relationships, permitted communication and observed delegation. |
| Communications | Show scoped message metadata, observed handoffs and correlation links; aggregate noisy edges without exposing unrestricted message bodies. |
| Work tracker | Accessible list/table of active and recent tasks, workflow nodes, runs, projects, assignees, dependencies, retries and terminal outcomes. |
| Timeline and workload | Parallel activity intervals, queues, capacity, blockers and budget/usage summaries where measured; distinguish waiting, work and unavailable data. |
| Attention | Pending approvals, failures, stale/offline sources and blocked work, linked to existing canonical operator actions. |
| Replay and inspector | Bounded historical replay plus evidence links to runs, traces, tool effects, artifacts and usage; label missing history and retention gaps. |

Navigation: company → department → team → worker/authority agent → task or
run → tool call, trace or artifact. Support dynamic organisation membership,
multiple concurrent runs per worker, retries and temporary workers. Preserve
existing dashboard routes and design tokens; reuse their components rather
than create duplicate authority pages. Provide a non-animated, keyboard-
accessible work tracker, reduced-motion mode, text labels in addition to colour,
and mobile navigation. 3D office rendering is optional future research.

### Read-only activity contract

Use existing API/service-owned state and safe event interfaces from the
workflow controller, WorkerRun controller/host records, TeamRunner/AgentBase,
message router, governed tool effects, model usage, trace/evidence queries,
approvals, and budgets. Inventory actual event coverage before adding
instrumentation. Reuse durable event/outbox and trace correlation where available;
do not attach a consumer to an operational Redis consumer group that could
steal or acknowledge work. Do not use raw logs or model self-reports as
authoritative lifecycle state.

Proposed architecture: authoritative sources → deterministic redaction and
normalisation → rebuildable activity projection → authenticated snapshot plus
cursor-based SSE (or an existing compatible stream) → existing dashboard views.
Use the existing orchestrator API and dashboard/BFF initially; no new mandatory
microservice, broker, agent, inference call or external runtime. A renderer
adapter consumes only a bounded UI view model, not runtime credentials, direct
database access or raw telemetry. The projection cannot write workflow,
worker-run, issue, approval, budget, permission or organisational authority.
An approval link navigates to the existing governed approval surface; it
does not approve anything itself.

Define and version the snapshot/delta schema during implementation. Include
stable scoped event/entity IDs, company/project/team/actor IDs, task/node/run
and attempt IDs where available, event type, source and evidence reference,
source timestamp, observed timestamp, ordering/cursor, trace/correlation ID,
and redacted status/activity metadata. Use explicit null/unknown for absent
fields; correlate by canonical IDs, not names. Separate presence, execution
state, activity and health. Derive aggregate counters from canonical records,
not animation or heartbeats. Handle duplicate, out-of-order, late and missing
events, reconnect races, cursor expiry, snapshot/delta handoff, source restarts,
and membership changes. Reconcile with authoritative state and rebuild after
projection loss; expose freshness per source and do not let stale observations
overwrite newer canonical state.

### Evidence-to-display semantics

| Display | Required evidence |
| --- | --- |
| Online / idle | Fresh presence plus no known active work; missing presence is unknown, not idle. |
| Queued / running / paused / failed / completed | Canonical task or run lifecycle, with attempt identity; render the actual status. |
| Thinking | Observed in-flight model request only; never private reasoning. |
| Reading / editing / researching | Observed corresponding file/document/tool operation; otherwise show generic working or unknown. |
| Communicating / handoff | Actual routed message or recorded delegation, not inferred proximity. |
| Reviewing / meeting | Recorded review or collaborative session; no synthetic meeting. |
| Waiting / blocked | Explicit dependency, approval, retry or resource wait evidence; label the actual reason. |
| Offline / stale / unknown | Source health and freshness evidence; do not equate absent telemetry with failure. |

Use existing section ACL and authenticated BFF/API boundaries, scope checks
before snapshot and stream serialization, and recheck on reconnect and access
revocation. Do not expose secrets, raw prompts, private reasoning, mailbox
content, cookies, raw tool arguments/results or unrelated project evidence.
Invalidate obsolete streams and remove no-longer-authorized scoped data.
Bound event rate, buffers, query range, pagination, replay retention and UI
rendering; use batching and viewport-aware rendering as needed. Use existing
retention and trace-evidence policies, not a second indefinite event warehouse.
Keep diagnostics and projection failure separate from execution health.

### Renderer candidate and acceptance

Evaluate [Paperclip Office](https://github.com/Kshitijm7/paperclip-office) as
the primary rendering candidate and
[Don't Be Michael](https://github.com/agentvivekkumar/dontbemichael) for
department/employee/workspace UX. Consider
[Pixel Agents](https://github.com/pixel-agents-hq/pixel-agents) for animation
and [Agent Visualiser](https://github.com/JoelHutchinson/agent-visualiser)
for telemetry mapping; [Agents Office](https://github.com/ajsahni/agents-office)
is an inspiration reference only. Reuse existing React Flow and Recharts first;
evaluate Cytoscape.js only if communication-graph requirements justify the
dependency. Select one replaceable renderer (or a small native fallback);
do not combine whole applications. Do not install Paperclip, Electron,
foreign terminal runners, agent memory, mailbox systems or orchestration.
Record exact sources, dependency and asset notices in the existing provenance
metadata surfaces before adoption; do not copy artwork with unresolved usage
terms. No candidate is considered imported, pinned, built or measured yet.

Acceptance requires deterministic projection and contract tests for both
runtime planes, source gaps, concurrent runs, duplicate/reordered events,
retries, reconnect/resnapshot, stale/denied/revoked access, scoped redaction,
replay retention, projection rebuild and source outage. Prove the visualization
cannot mutate execution or bypass approval. Add Playwright keyboard/mobile,
reduced-motion, accessible fallback, theme, dynamic layout, filter/deep-link,
and attention-queue tests. Measure API/stream load, browser CPU/memory,
event-to-display lag and backend overhead at representative agent/run counts;
compare extracted renderer and existing UI baseline before selection. Capture
reproducible local evidence separately from authorized provider/live evidence.
No synthetic activity or fixture data may be represented as live work.

## Interaction principles

- Show canonical state and revision; label stale or partial data explicitly.
- Before risky actions, show scope, actor, expected revision, consequence, required evidence, and rollback.
- Never represent a submitted command as committed before canonical confirmation.
- Make every status badge traceable to evidence or an explanation of missing evidence.
- Design empty, loading, offline, stale, partial, denied, conflict, timeout, failure, rollback, and recovered states.
- Preserve essential evidence/actions on mobile rather than hiding them.
- Meet WCAG 2.2 AA with keyboard navigation, focus, semantic landmarks, contrast, labels, error announcements, and reduced motion.
- Use shared design tokens for light, dark, and system themes.

## CEO experience

The CEO cockpit summarises portfolio, company health, spend, risk, approvals, incidents, and next decisions. The CEO chat reads authorised AIAT evidence, distinguishes facts/inferences/proposals, cites records, and invokes only governed tools/flows. It never bypasses approval, budget, model, tool, credential, project, or CSO-veto policy.

The CEO Command Center chat now exposes a semantic main/workspace/transcript/
composer structure, live transcript status, 44px operator controls, and named
guidance/quick-command regions. This is a focused page-level accessibility
baseline; native/live Redis/router and full WCAG evidence remain open
(`8ffb5df`).

## Remaining gaps

- The authenticated local API ACL matrix is retained at
  [`mas/docs/provenance/dashboard_acl_live.json`](../../mas/docs/provenance/dashboard_acl_live.json):
  operator/CEO/service/worker identities receive the expected 200/403 outcomes
  for CEO, credentials, projects, and workers sections. Run the persisted ACL
  through the native-Linux dashboard/network matrix and add UI-level denial
  states before release certification. The local Compose UI matrix is green at
  58/59 with the explicit DLQ fixture skip, shell keyboard/mobile focus,
  identity stale-record/retry, PM integration conflict/stale retry,
  project-detail stale/retry, and
  system-visualization partial/offline retry coverage; it is not native-Linux
  release evidence.
- Generate typed forms/clients from backend schemas for the remaining governance actions. CEO has a guided subset of approval-required actions, while its full payload catalogue, optional CFO scope, and worker-specific CTO task input remain advanced because the current API publishes no field schemas.
- Consolidate legacy flow compatibility aliases into an explicit extension editor after migration coverage is complete.
- Complete page-by-page light/dark/system visual parity and responsive/mobile parity; the persisted preference, no-flash bootstrap, palette migration layer, and reduced-motion baseline are implemented in `5e3cc13`, and the 2026-11-21 pass completed shared-primitive parity (surfaces, chips, headers, gray/accent text remaps) with light/dark screenshot evidence for Overview, Projects, and CEO chat. Remaining: per-page sweep of long-tail tint combinations and responsive/mobile certification.
- Complete the WCAG 2.2 AA audit and broader automated checks; the shell landmark/skip-link/focus baseline is covered, while page-level semantics, contrast, reduced motion, and native-Linux evidence remain.
- Extend the focused System Overview source-status baseline into retained
  stale/offline/partial history and page-level visual/mobile certification; its
  current explicit source classification and GET retry are covered by
  `50cee61`, while the named landmarks, first-run state, and 44px operator
  targets remain covered by `c07b4a6`.
- Improve stale/conflict/rollback and partial-evidence experiences; system
  visualization, identity tables, PM integrations, project list/detail/workspace, the
  combined governance read surface, System Control, Tools catalogue,
  dead-letter queue, Metrics, credentials list, project evidence package page,
  flow editor, and project detail now have explicit
  stale/partial/conflict states; the Flows list, Container Logs, and Agent
  Streams now have explicit stale/retry and first-load/offline retry states,
  and System Visualization now has an explicit hierarchy access-denied state;
  broader page-specific denial and
  rollback coverage remains.
- [x] Add bounded CEO citation/deep-link coverage across tools, models, workers,
  integrations, artifacts, usage, runtimes, and trace records; the dedicated
  evidence route never renders payloads. The scalar detail projection is now
  implemented for fourteen kinds, including model/integration/tool selections,
  scalar-only trace summaries, operator-authenticated artifact/usage reads, and
  stale-refresh retention with an explicit retry control; broader stale/offline
  states and full golden-path coverage remain.
- The legacy CEO model fallback now supports explicit, stripped `AIAT_EVIDENCE`
  markers and labels them unverified (`f1801bb`); authoritative deterministic
  citations remain preferred. Broader evidence detail kinds, stale/offline
  states, and full golden-path coverage remain.
- Run complete Playwright desktop/mobile golden paths on native Linux CI.
- Add visual regression within stable, intentional thresholds.

## Acceptance criteria

- A restricted section denies CEO identity while permitting the authorised human operator.
- All critical workflows are keyboard-operable and screen-reader-labelled.
- Mobile users can approve, veto, cancel, recover, and inspect evidence safely.
- Stale revisions produce a clear conflict and refresh path, never silent overwrite.
- Every consequential action has a durable result/evidence link.
- Playwright covers project golden path, worker rollout, flow failure/recovery, integration rollback, identity approval, DLQ replay, and shutdown.
