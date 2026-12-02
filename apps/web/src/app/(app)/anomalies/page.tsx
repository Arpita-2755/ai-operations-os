"use client";

import { useQuery } from "@tanstack/react-query";

import { FactorList, PageHeader, Provenance, StatusBadge } from "@/components/intel";
import { Card, EmptyNote, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtMoney, fmtNum } from "@/lib/format";
import { PredictionList } from "@/lib/schemas";

export default function AnomaliesPage() {
  const q = useQuery({ queryKey: ["anomalies"], queryFn: () => api("/anomalies", PredictionList) });
  return (
    <div className="space-y-6">
      <PageHeader
        title="Anomalies"
        subtitle="Unusual sales lines in the last 60 days: robust z-score and price-ratio rules (primary) and Isolation Forest (secondary)"
      />
      {q.isLoading ? <Spinner /> : null}
      {q.error ? <ErrorNote error={q.error} /> : null}
      {q.data && !q.data.length ? <EmptyNote>No anomalies detected in the last 60 days.</EmptyNote> : null}
      <div className="grid gap-4 lg:grid-cols-2">
        {q.data?.map((p) => {
          const s = p.supporting ?? {};
          return (
            <Card key={p.entity_id}>
              <div className="mb-1 flex items-center gap-2">
                <StatusBadge status={p.label === "rule" ? "serious" : "warning"}>
                  {p.label === "rule" ? "Rule-based" : "Isolation Forest"}
                </StatusBadge>
                <span className="text-xs text-slate-500">{p.target_date}</span>
              </div>
              <p className="font-medium text-slate-900">
                {String(s.order_no)} · {String(s.sku)} · customer {String(s.customer_code)}
              </p>
              <p className="text-sm text-slate-700">{String(s.why ?? "")}</p>
              <p className="mt-1 text-xs text-slate-500">
                qty {fmtNum(Number(s.quantity))} (typical {fmtNum(Number(s.typical_qty))}) · unit price{" "}
                {fmtMoney(Number(s.unit_price))} · line value {fmtMoney(Number(s.revenue))}
              </p>
              <div className="mt-2">
                <FactorList factors={p.factors} title="Signals" />
              </div>
              <Provenance model={p.model_name} version={p.model_version} ts={p.data_timestamp} />
            </Card>
          );
        })}
      </div>
    </div>
  );
}
