"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

interface DeliveryCycle {
  id: string;
  project_id: string;
  deliverable_name?: string | null;
  objective?: string | null;
  requirements?: string[] | null;
  status: string;
  cycle_number?: number | null;
  max_cycles?: number | null;
  max_cost_usd?: number | string | null;
  cost_usd?: number | string | null;
  current_implementation_run_id?: string | null;
  current_review_run_id?: string | null;
  last_accepted_run_id?: string | null;
  last_review_run_id?: string | null;
  artifact_revision?: Record<string, unknown> | null;
  qa_review?: Record<string, unknown> | null;
  findings?: unknown[] | null;
  verification?: Record<string, unknown> | null;
  escalation_reason?: string | null;
  updated_at?: string | null;
}

const ACTIVE_STATUSES: Record<string, true> = {
  PENDING: true,
  IMPLEMENTING: true,
  REVIEWING: true,
};
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function statusTone(status: string): string {
  switch (status) {
    case "ACCEPTED":
      return "border-emerald-700/70 bg-emerald-950/40 text-emerald-200";
    case "ESCALATED":
    case "FAILED":
      return "border-rose-700/70 bg-rose-950/30 text-rose-200";
    case "CANCELLED":
      return "border-amber-700/70 bg-amber-950/30 text-amber-100";
    case "IMPLEMENTING":
    case "REVIEWING":
      return "border-cyan-700/70 bg-cyan-950/30 text-cyan-100";
    default:
      return "border-slate-700 bg-slate-950/60 text-slate-200";
  }
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function text(value: unknown): string | null {
  if (typeof value === "string" && value.trim()) return value.trim();
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return null;
}

function findingText(finding: unknown): string | null {
  const direct = text(finding);
  if (direct) return direct;
  const record = asRecord(finding);
  if (!record) return null;
  const summary =
    text(record.summary) ?? text(record.message) ?? text(record.description) ?? text(record.title);
  const code = text(record.code) ?? text(record.id);
  const severity = text(record.severity);
  const prefix = [severity ? `[${severity}]` : null, code].filter(Boolean).join(" ");
  if (!summary && !code) return null;
  return prefix ? `${prefix} — ${summary ?? "finding"}` : summary;
}

function blockerCodes(cycle: DeliveryCycle): string[] {
  const codes = new Set<string>();
  for (const finding of cycle.findings ?? []) {
    const record = asRecord(finding);
    const code = text(record?.code) ?? text(record?.id);
    if (code && code.toUpperCase().includes("SANDBOX")) codes.add(code.toUpperCase());
  }
  const verification = asRecord(cycle.verification);
  const qa = asRecord(verification?.qa_verification);
  const tests = asRecord(qa?.tests);
  const testStatus = text(tests?.status)?.toUpperCase();
  if (testStatus?.includes("SANDBOX")) codes.add(testStatus);
  const raw = `${cycle.escalation_reason ?? ""} ${JSON.stringify(cycle.verification ?? {})}`;
  if (raw.includes("SANDBOX_UNAVAILABLE") || raw.includes("sandbox_unavailable")) {
    codes.add("SANDBOX_UNAVAILABLE");
  }
  return Array.from(codes);
}

function qaVerdict(cycle: DeliveryCycle): string {
  const qa = asRecord(cycle.qa_review);
  const verdict =
    text(qa?.verdict) ??
    text(asRecord(cycle.verification)?.independent_review) ??
    null;
  if (verdict) return verdict.toUpperCase().replace(/_/g, " ");
  if (cycle.status === "ACCEPTED") return "NOT RECORDED";
  return "PENDING";
}

function finalAcceptance(cycle: DeliveryCycle): string {
  const verification = asRecord(cycle.verification);
  const value = text(verification?.final_acceptance);
  if (value) return value.toUpperCase().replace(/_/g, " ");
  if (cycle.status === "ACCEPTED") return "ACCEPTED";
  if (cycle.status === "ESCALATED" || cycle.status === "FAILED") return "NOT ACCEPTED";
  return "PENDING";
}

function money(value: unknown): string {
  const numberValue = typeof value === "number" ? value : Number(value);
  return Number.isFinite(numberValue) ? `$${numberValue.toFixed(2)}` : "—";
}

function runLink(runId: string | null | undefined, label: string) {
  if (!runId || !UUID_PATTERN.test(runId)) return null;
  return (
    <Link
      href={`/workers/runs/${encodeURIComponent(runId)}`}
      className="font-mono text-blue-300 underline decoration-blue-500/50 underline-offset-2 hover:text-blue-200"
    >
      {label}
    </Link>
  );
}

/** Server-owned bounded delivery/QA cycles for a project, with honest acceptance state. */
export default function ProjectDeliveryCycles({ projectId }: { projectId: string }) {
  const [cycles, setCycles] = useState<DeliveryCycle[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [reloadToken, setReloadToken] = useState(0);

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const response = await fetch(
        `/api/projects/${encodeURIComponent(projectId)}/delivery-cycles?limit=20`,
        { cache: "no-store", signal },
      );
      if (!response.ok) {
        throw new Error(`Delivery cycles could not be loaded (HTTP ${response.status}).`);
      }
      const payload: unknown = await response.json();
      if (!Array.isArray(payload)) {
        throw new Error("Delivery cycles response was not a list.");
      }
      setCycles(payload as DeliveryCycle[]);
      setError(null);
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      setError(e instanceof Error ? e.message : "Delivery cycles could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    void load(controller.signal);
    return () => controller.abort();
  }, [load, reloadToken]);

  const hasActive = cycles.some((cycle) => ACTIVE_STATUSES[(cycle.status ?? "").toUpperCase()] === true);
  useEffect(() => {
    if (!hasActive) return;
    const timer = window.setInterval(() => {
      void load();
    }, 5000);
    return () => window.clearInterval(timer);
  }, [hasActive, load]);

  if (loading && cycles.length === 0) {
    return <p className="text-xs text-slate-500">Loading delivery cycles…</p>;
  }
  if (error && cycles.length === 0) {
    return (
      <div role="status" className="space-y-2 text-xs text-amber-200">
        <p>{error}</p>
        <button
          type="button"
          onClick={() => setReloadToken((value) => value + 1)}
          className="min-h-11 rounded-md border border-slate-700 px-3 py-2 text-slate-200 hover:bg-slate-800"
        >
          Retry delivery cycles
        </button>
      </div>
    );
  }
  if (cycles.length === 0) {
    return (
      <p className="text-xs text-slate-500">
        No delivery cycles are recorded for this project yet. Ask the CEO to build or continue the project.
      </p>
    );
  }

  return (
    <div className="space-y-2">
      {error ? (
        <p role="status" className="text-xs text-amber-200">{error}</p>
      ) : null}
      <ul className="space-y-2" aria-label="Project delivery cycles">
        {cycles.map((cycle) => {
          const status = (cycle.status || "UNKNOWN").toUpperCase();
          const verdict = qaVerdict(cycle);
          const acceptance = finalAcceptance(cycle);
          const blockers = blockerCodes(cycle);
          const findings = (cycle.findings ?? [])
            .map(findingText)
            .filter((value): value is string => Boolean(value));
          const revision = asRecord(cycle.artifact_revision);
          const artifactCount = text(revision?.artifact_count);
          const revisionHash = text(revision?.manifest_sha256);
          const qaInvalid =
            status === "ESCALATED" &&
            /qa|review/i.test(cycle.escalation_reason ?? "") &&
            verdict !== "PASS" &&
            verdict !== "FAIL";
          return (
            <li
              key={cycle.id}
              data-testid={`delivery-cycle-${cycle.id}`}
              className="rounded-lg border border-slate-800 bg-slate-950/55 p-3 text-xs"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-medium text-slate-100">
                    {cycle.deliverable_name || "Delivery cycle"}
                  </div>
                  <div className="mt-0.5 line-clamp-2 text-slate-400">
                    {cycle.objective || "No objective recorded."}
                  </div>
                </div>
                <span
                  role="status"
                  aria-label={`Delivery cycle status: ${status}`}
                  className={`rounded border px-2 py-1 ${statusTone(status)}`}
                >
                  {status.replace(/_/g, " ")}
                </span>
              </div>

              <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-slate-300 sm:grid-cols-3">
                <div>
                  <dt className="text-slate-500">Cycle</dt>
                  <dd>{cycle.cycle_number ?? "—"} / {cycle.max_cycles ?? "—"}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Independent QA</dt>
                  <dd data-testid="delivery-cycle-qa-verdict">{verdict}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Final acceptance</dt>
                  <dd data-testid="delivery-cycle-final-acceptance">{acceptance}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Budget</dt>
                  <dd>{money(cycle.cost_usd)} / {money(cycle.max_cost_usd)}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Artifacts</dt>
                  <dd>
                    {artifactCount ? `${artifactCount} files` : "—"}
                    {revisionHash ? ` · ${revisionHash.slice(0, 10)}…` : ""}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Runs</dt>
                  <dd className="flex flex-wrap gap-2">
                    {runLink(cycle.last_accepted_run_id ?? cycle.current_implementation_run_id, "implementation")}
                    {runLink(cycle.last_review_run_id ?? cycle.current_review_run_id, "QA review")}
                    {!cycle.last_accepted_run_id && !cycle.current_implementation_run_id &&
                    !cycle.last_review_run_id && !cycle.current_review_run_id ? "—" : null}
                  </dd>
                </div>
              </dl>

              {blockers.length > 0 ? (
                <p className="mt-2 rounded border border-rose-700/70 bg-rose-950/30 px-2 py-1.5 text-rose-100">
                  Verification blocked: {blockers.join(", ")}. No success is claimed until isolated tests run and independent QA accepts.
                </p>
              ) : null}

              {qaInvalid ? (
                <p className="mt-2 rounded border border-amber-700/70 bg-amber-950/30 px-2 py-1.5 text-amber-100">
                  QA evidence was missing or inconsistent; the cycle escalated instead of claiming acceptance.
                </p>
              ) : null}

              {cycle.escalation_reason ? (
                <p className="mt-2 text-rose-200">
                  Escalation: {cycle.escalation_reason}
                </p>
              ) : null}

              {findings.length > 0 ? (
                <div className="mt-2">
                  <div className="text-slate-500">QA findings</div>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-300">
                    {findings.slice(0, 8).map((finding, index) => (
                      <li key={`${cycle.id}-finding-${index}`}>{finding}</li>
                    ))}
                  </ul>
                  {findings.length > 8 ? (
                    <p className="mt-1 text-slate-500">… and {findings.length - 8} more findings</p>
                  ) : null}
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
