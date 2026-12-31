import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";
import { beforeEach, describe, it } from "node:test";
import ts from "typescript";

const PROJECT_ID = "30000000-0000-4000-8000-000000000401";

class OrchestratorError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const state = {
  calls: [],
  nextError: null,
  nextData: [],
};

async function orchestratorFetch(path, init) {
  state.calls.push({ path, init });
  if (state.nextError) throw state.nextError;
  return state.nextData;
}

function loadRoute(relativePath) {
  const sourcePath = fileURLToPath(new URL(relativePath, import.meta.url));
  const source = readFileSync(sourcePath, "utf8");
  const javascript = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      esModuleInterop: true,
    },
    fileName: sourcePath,
  }).outputText;

  const routeModule = { exports: {} };
  const localRequire = (specifier) => {
    if (specifier === "next/server") {
      return {
        NextResponse: {
          json(body, init = {}) {
            return { status: init.status ?? 200, body, json: async () => body };
          },
        },
      };
    }
    if (specifier === "@/lib/orchestrator") {
      return { orchestratorFetch, OrchestratorError };
    }
    throw new Error(`Unexpected route dependency: ${specifier}`);
  };

  runInNewContext(javascript, {
    exports: routeModule.exports,
    module: routeModule,
    require: localRequire,
    URL,
  }, { filename: sourcePath });
  return routeModule.exports;
}

const route = loadRoute("../app/api/projects/[id]/delivery-cycles/route.ts");

function request(path) {
  return new Request(`http://dashboard.local${path}`);
}

beforeEach(() => {
  state.calls = [];
  state.nextError = null;
  state.nextData = [];
});

describe("project delivery cycles BFF", () => {
  it("rejects invalid project ids and limits before forwarding", async () => {
    const badId = await route.GET(
      request("/api/projects/not-a-uuid/delivery-cycles"),
      { params: Promise.resolve({ id: "not-a-uuid" }) },
    );
    assert.equal(badId.status, 400);

    for (const limit of ["0", "101", "1.5", "abc"]) {
      const badLimit = await route.GET(
        request(`/api/projects/${PROJECT_ID}/delivery-cycles?limit=${limit}`),
        { params: Promise.resolve({ id: PROJECT_ID }) },
      );
      assert.equal(badLimit.status, 400);
    }
    assert.equal(state.calls.length, 0);
  });

  it("forwards bounded project delivery cycle reads", async () => {
    state.nextData = [{ id: "cycle-1", status: "ACCEPTED" }];
    const response = await route.GET(
      request(`/api/projects/${PROJECT_ID}/delivery-cycles?limit=25`),
      { params: Promise.resolve({ id: PROJECT_ID }) },
    );
    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), state.nextData);
    assert.equal(state.calls.length, 1);
    assert.equal(
      state.calls[0].path,
      `/projects/${PROJECT_ID}/delivery-cycles?limit=25`,
    );
  });

  it("rejects malformed orchestrator responses and preserves HTTP errors", async () => {
    state.nextData = { cycles: [] };
    const malformed = await route.GET(
      request(`/api/projects/${PROJECT_ID}/delivery-cycles`),
      { params: Promise.resolve({ id: PROJECT_ID }) },
    );
    assert.equal(malformed.status, 502);

    state.nextError = new OrchestratorError(503, "delivery cycle store unavailable");
    const unavailable = await route.GET(
      request(`/api/projects/${PROJECT_ID}/delivery-cycles`),
      { params: Promise.resolve({ id: PROJECT_ID }) },
    );
    assert.equal(unavailable.status, 503);
    assert.match(JSON.stringify(await unavailable.json()), /delivery cycle store unavailable/);
  });
});
