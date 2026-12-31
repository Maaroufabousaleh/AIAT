import { NextResponse } from "next/server";
import { orchestratorFetch, OrchestratorError } from "@/lib/orchestrator";

type Params = { params: Promise<{ id: string }> };

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function GET(req: Request, props: Params) {
  const params = await props.params;
  if (!UUID_PATTERN.test(params.id)) {
    return NextResponse.json({ error: "project id must be a UUID" }, { status: 400 });
  }
  const rawLimit = new URL(req.url).searchParams.get("limit") ?? "20";
  const limit = Number(rawLimit);
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 100) {
    return NextResponse.json({ error: "limit must be an integer from 1 to 100" }, { status: 400 });
  }
  try {
    const data = await orchestratorFetch(
      `/projects/${encodeURIComponent(params.id)}/delivery-cycles?limit=${limit}`,
    );
    if (!Array.isArray(data)) {
      return NextResponse.json({ error: "Delivery cycles returned an invalid response." }, { status: 502 });
    }
    return NextResponse.json(data);
  } catch (e) {
    if (e instanceof OrchestratorError) {
      return NextResponse.json({ error: e.message }, { status: e.status });
    }
    return NextResponse.json({ error: "Internal error" }, { status: 500 });
  }
}
