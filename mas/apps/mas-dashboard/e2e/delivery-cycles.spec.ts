import { expect, test, type Page } from "@playwright/test";

import { authenticate } from "./auth";

const PROJECT_ID = "30000000-0000-4000-8000-000000000501";
const CYCLE_ID = "30000000-0000-4000-8000-000000000502";
const RUN_ID = "30000000-0000-4000-8000-000000000503";

const PROJECT = {
  id: PROJECT_ID,
  name: "Research Opportunity Tracker",
  description: "Bounded delivery cycle fixture",
  state: "ACTIVE",
  created_at: "2026-12-31T00:00:00Z",
  updated_at: "2026-12-31T00:00:00Z",
};

const WORKSPACE = {
  next_actions: [],
  pending_approvals: [],
  recent_activity: [],
  worker_activity: [],
  artifacts: [],
  logs: [],
  cost_usage: { available: false, reason: "fixture has no usage data" },
  repository: null,
};

const ESCALATED_CYCLE = {
  id: CYCLE_ID,
  project_id: PROJECT_ID,
  deliverable_name: "Research Opportunity Tracker",
  objective: "Build the tracker with isolated verification",
  requirements: ["CRUD API", "automated tests"],
  status: "ESCALATED",
  cycle_number: 1,
  max_cycles: 2,
  max_cost_usd: "5.00",
  cost_usd: "0.42",
  current_implementation_run_id: RUN_ID,
  current_review_run_id: null,
  last_accepted_run_id: null,
  last_review_run_id: null,
  artifact_revision: { artifact_count: 6, manifest_sha256: "abcdef1234567890" },
  qa_review: {},
  findings: [
    {
      code: "SANDBOX_UNAVAILABLE",
      severity: "blocking",
      summary: "isolated pytest executor unavailable",
    },
  ],
  verification: {
    independent_review: "NOT_PERFORMED",
    final_acceptance: "NOT_ACCEPTED",
    qa_verification: { tests: { status: "SANDBOX_UNAVAILABLE" } },
  },
  escalation_reason: "SANDBOX_UNAVAILABLE: isolated verification unavailable",
  updated_at: "2026-12-31T00:05:00Z",
};

async function mockProject(page: Page, deliveryCycles: () => Promise<{ status: number; body: unknown }>) {
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    if (path === `/api/projects/${PROJECT_ID}`) {
      await route.fulfill({ json: PROJECT });
      return;
    }
    if (
      path === `/api/projects/${PROJECT_ID}/state-history` ||
      path === `/api/projects/${PROJECT_ID}/decisions` ||
      path === `/api/projects/${PROJECT_ID}/transition` ||
      path === `/api/projects/${PROJECT_ID}/issues` ||
      path === `/api/projects/${PROJECT_ID}/delegations`
    ) {
      await route.fulfill({ json: [] });
      return;
    }
    if (path === `/api/projects/${PROJECT_ID}/workspace`) {
      await route.fulfill({ json: WORKSPACE });
      return;
    }
    if (path === `/api/projects/${PROJECT_ID}/repository`) {
      await route.fulfill({ json: { configured: false, workspace: null } });
      return;
    }
    if (path === `/api/governance/runs`) {
      await route.fulfill({ json: [] });
      return;
    }
    if (path === `/api/projects/${PROJECT_ID}/delivery-cycles`) {
      const result = await deliveryCycles();
      await route.fulfill({
        status: result.status,
        contentType: "application/json",
        body: JSON.stringify(result.body),
      });
      return;
    }
    await route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ error: "Unexpected fixture read" }) });
  });
}

test("project delivery cycles expose escalation, QA verdict, and final acceptance honestly", async ({ page }) => {
  await mockProject(page, async () => ({ status: 200, body: [ESCALATED_CYCLE] }));
  await authenticate(page, `/projects/${PROJECT_ID}`);

  const detail = page.getByRole("main", { name: "Project detail" });
  await expect(detail.getByRole("heading", { name: "Delivery & QA Cycles" })).toBeVisible();
  const cycles = detail.getByRole("list", { name: "Project delivery cycles" });
  await expect(cycles.getByText("Research Opportunity Tracker", { exact: true }).first()).toBeVisible();
  await expect(cycles.getByText("ESCALATED", { exact: true })).toBeVisible();
  await expect(cycles.getByTestId("delivery-cycle-qa-verdict")).toHaveText("NOT PERFORMED");
  await expect(cycles.getByTestId("delivery-cycle-final-acceptance")).toHaveText("NOT ACCEPTED");
  await expect(cycles.getByText(/Verification blocked: SANDBOX_UNAVAILABLE/)).toBeVisible();
  await expect(cycles.getByText(/isolated pytest executor unavailable/)).toBeVisible();
  await expect(cycles.getByText(/Escalation: SANDBOX_UNAVAILABLE/)).toBeVisible();
  await expect(cycles.getByRole("link", { name: "implementation" })).toHaveAttribute(
    "href",
    `/workers/runs/${RUN_ID}`,
  );
});

test("project delivery cycles show the exact read error instead of an empty success state", async ({ page }) => {
  await mockProject(page, async () => ({ status: 503, body: { error: "delivery cycle read unavailable" } }));
  await authenticate(page, `/projects/${PROJECT_ID}`);

  const detail = page.getByRole("main", { name: "Project detail" });
  await expect(
    detail.getByText("Delivery cycles could not be loaded (HTTP 503)."),
  ).toBeVisible();
  await expect(detail.getByRole("button", { name: "Retry delivery cycles" })).toHaveCSS("min-height", "44px");
  await expect(detail.getByText(/No delivery cycles are recorded/)).toHaveCount(0);
});
