"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

interface DelegationStep {
  step_id?: string;
  team_id?: string;
  task_type?: string;
  worker_id?: string;
  run_id?: string;
  state?: string;
  depends_on?: string[];
}

interface DelegationPlan {
  delegation_id: string;
  mode?: string;
  state?: string;
  requested_by_principal?: string;
  flow_instance_id?: string | null;
  steps: DelegationStep[];
}

/** CEO delegation plans for a project (worker-run projections, server-derived). */
export default function ProjectDelegations({ projectId }: { projectId: string }) {
  const [plans, setPlans] = useState<DelegationPlan[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`/api/projects/${encodeURIComponent(projectId)}/delegations`);
        if (!res.ok) throw new Error(`Delegations could not be loaded (HTTP ${res.status}).`);
        const data: unknown = await res.json();
        if (!cancelled && Array.isArray(data)) setPlans(data as DelegationPlan[]);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Delegations could not be loaded.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  if (loading) return <p className="text-xs text-slate-500">Loading CEO delegations…</p>;
  if (error) return <p role="status" className="text-xs text-amber-200">{error}</p>;
  if (plans.length === 0) return <p className="text-xs text-slate-500">No CEO delegations are recorded for this project yet.</p>;

  return (
    <ul className="space-y-2" aria-label="CEO delegations">
      {plans.map((plan) => (
        <li key={plan.delegation_id} className="rounded-lg border border-slate-800 bg-slate-950/55 p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-slate-200">{plan.delegation_id}</span>
            <span className="rounded border border-slate-700 px-2 py-1 text-slate-300">
              {(plan.state || "RUNNING").toUpperCase().replace(/_/g, " ")}
              {plan.mode ? ` · ${plan.mode}` : ""}
            </span>
          </div>
          <ul className="mt-2 space-y-1 text-slate-400">
            {plan.steps.map((step) => (
              <li key={step.step_id || step.run_id} className="flex flex-wrap gap-x-2">
                <span>{step.step_id}</span>
                <span>{step.team_id}</span>
                <span>{step.task_type}</span>
                <span>{(step.state || "").toUpperCase()}</span>
                {step.run_id ? (
                  <Link
                    href={`/workers/runs/${encodeURIComponent(step.run_id)}`}
                    className="text-blue-300 underline decoration-blue-500/50 underline-offset-2 hover:text-blue-200"
                  >
                    run
                  </Link>
                ) : null}
                {step.depends_on && step.depends_on.length > 0 ? (
                  <span className="text-slate-500">after {step.depends_on.join(", ")}</span>
                ) : null}
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}
