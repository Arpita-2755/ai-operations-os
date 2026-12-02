"use client";

import { useQuery } from "@tanstack/react-query";
import { z } from "zod";

import { PageHeader } from "@/components/intel";
import { Card, CardTitle, Spinner } from "@/components/ui";
import { api } from "@/lib/api";

const Schema = z.object({
  in_use: z.array(
    z.object({
      kind: z.string(),
      model_name: z.string(),
      model_version: z.string(),
      data_timestamp: z.string(),
      predictions: z.number(),
    }),
  ),
  evaluations: z.record(z.string(), z.record(z.string(), z.unknown())),
  note: z.string(),
});

type Rec = Record<string, unknown>;
const pick = (o: unknown, ...path: string[]): unknown =>
  path.reduce<unknown>((acc, k) => (acc && typeof acc === "object" ? (acc as Rec)[k] : undefined), o);
const f3 = (v: unknown) => (typeof v === "number" ? v.toFixed(3) : "—");

export default function ModelsPage() {
  const q = useQuery({ queryKey: ["models"], queryFn: () => api("/models", Schema) });
  if (!q.data) return <Spinner label="Loading model registry" />;
  const ev = q.data.evaluations;
  const cls = (name: string, label: string) => {
    const e = ev[name] ?? {};
    const sel = String(e.selected_model ?? "");
    const t = pick(e, "models", sel, "test") as Rec | undefined;
    return { label, sel, t, n: e.n_test };
  };
  const rows = [
    cls("churn_evaluation", "Customer churn (90 days)"),
    cls("supplier_delay_evaluation", "Purchase order late (>2 days)"),
  ];
  const inv = ev.inventory_risk_backtest ?? {};
  const an = ev.anomaly_evaluation ?? {};
  return (
    <div className="space-y-6">
      <PageHeader title="Models and evaluation" subtitle={q.data.note} />
      <Card>
        <CardTitle>Models in use for this organisation</CardTitle>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500">
              <th className="py-1 font-medium">Kind</th>
              <th className="py-1 font-medium">Model</th>
              <th className="py-1 font-medium">Version</th>
              <th className="py-1 font-medium">Data as of</th>
              <th className="py-1 text-right font-medium">Predictions</th>
            </tr>
          </thead>
          <tbody>
            {q.data.in_use.map((m) => (
              <tr key={m.kind + m.model_name} className="border-t border-slate-100">
                <td className="py-1.5">{m.kind}</td>
                <td className="py-1.5 font-mono text-xs">{m.model_name}</td>
                <td className="py-1.5 font-mono text-xs">{m.model_version}</td>
                <td className="py-1.5">{m.data_timestamp.slice(0, 10)}</td>
                <td className="py-1.5 text-right">{m.predictions}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card>
        <CardTitle hint="held-out test periods, time-aware splits">
          Classification models (test set)
        </CardTitle>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500">
              {["Task", "Selected", "n", "Precision", "Recall", "F1", "ROC-AUC", "PR-AUC", "Base rate"].map(
                (h) => (
                  <th key={h} className="py-1 font-medium">
                    {h}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label} className="border-t border-slate-100">
                <td className="py-1.5">{r.label}</td>
                <td className="py-1.5 font-mono text-xs">{r.sel}</td>
                <td className="py-1.5">{String(r.n ?? "—")}</td>
                {["precision", "recall", "f1", "roc_auc", "pr_auc", "base_rate"].map((k) => (
                  <td key={k} className="py-1.5 font-mono">
                    {f3(r.t?.[k])}
                  </td>
                ))}
              </tr>
            ))}
            <tr className="border-t border-slate-100">
              <td className="py-1.5">Stockout within 14 days (risk ≥ 0.5)</td>
              <td className="py-1.5 font-mono text-xs">risk engine</td>
              <td className="py-1.5">{String(inv.n_sku_dates ?? "—")}</td>
              {["precision", "recall", "f1", "roc_auc", "pr_auc"].map((k) => (
                <td key={k} className="py-1.5 font-mono">
                  {f3(pick(inv, "probabilistic_risk_at_0.5", k))}
                </td>
              ))}
              <td className="py-1.5 font-mono">{f3(inv.positive_rate)}</td>
            </tr>
          </tbody>
        </table>
        <p className="mt-2 text-xs text-slate-500">
          Anomaly rules on the held-out year: precision{" "}
          {f3(pick(an, "line_level", "robust_z_rules", "precision"))}, recall{" "}
          {f3(pick(an, "line_level", "robust_z_rules", "recall"))} against injected anomalies (optimistic:
          injected anomalies are cleaner than real ones). Full details: results/*.json in the repository.
        </p>
      </Card>
    </div>
  );
}
