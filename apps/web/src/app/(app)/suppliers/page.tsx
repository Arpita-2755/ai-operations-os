"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";

import { SimpleLine } from "@/components/charts";
import { FactorList, PageHeader, Provenance, RiskBadge, StatusBadge, type Status } from "@/components/intel";
import { Card, CardTitle, EmptyNote, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtNum } from "@/lib/format";
import { PredictionList, PredictionSchema } from "@/lib/schemas";

const SupplierRow = z
  .object({
    code: z.string(),
    name: z.string(),
    tier: z.string().nullable(),
    nominal_lead_time_days: z.number().nullable(),
    reliability_score: z.number().nullable(),
    status: z.string().nullable(),
    at_risk_open_pos: z.number(),
    open_pos: z.number(),
  })
  .passthrough();
const DetailSchema = z.object({
  supplier: z.object({ code: z.string(), name: z.string() }).passthrough(),
  lead_time_trend: z.array(
    z.object({ month: z.string(), avg_lead_days: z.number(), late_rate: z.number(), pos: z.number() }),
  ),
  reliability: PredictionSchema.nullable(),
  open_po_risk: PredictionList,
});
const STATUS: Record<string, [Status, string]> = {
  reliable: ["good", "Reliable"],
  watch: ["warning", "Watch"],
  unreliable: ["critical", "Unreliable"],
};

export default function SuppliersPage() {
  const [selected, setSelected] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["suppliers"], queryFn: () => api("/suppliers", z.array(SupplierRow)) });
  const d = useQuery({
    queryKey: ["supplier", selected],
    queryFn: () => api(`/suppliers/${encodeURIComponent(selected ?? "")}`, DetailSchema),
    enabled: Boolean(selected),
  });
  return (
    <div className="space-y-6">
      <PageHeader
        title="Supplier intelligence"
        subtitle="Reliability score (12-month on-time performance), lead-time trend and delay risk of open purchase orders"
      />
      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="overflow-x-auto xl:col-span-3">
          {q.isLoading ? <Spinner /> : null}
          {q.error ? <ErrorNote error={q.error} /> : null}
          {q.data ? (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500">
                  <th className="py-1 font-medium">Supplier</th>
                  <th className="py-1 font-medium">Status</th>
                  <th className="py-1 text-right font-medium">Score</th>
                  <th className="py-1 text-right font-medium">Open POs</th>
                  <th className="py-1 text-right font-medium">At risk / overdue</th>
                </tr>
              </thead>
              <tbody>
                {q.data.map((s) => {
                  const st = STATUS[s.status ?? ""] ?? (["warning", "No data"] as [Status, string]);
                  return (
                    <tr
                      key={s.code}
                      onClick={() => setSelected(s.code)}
                      className={`cursor-pointer border-t border-slate-100 hover:bg-slate-50 ${selected === s.code ? "bg-indigo-50" : ""}`}
                    >
                      <td className="py-1.5">
                        <button type="button" onClick={() => setSelected(s.code)} className="text-left">
                          <span className="font-mono text-xs">{s.code}</span>
                          <span className="block max-w-[16rem] truncate text-xs text-slate-500">
                            {s.name}
                          </span>
                        </button>
                      </td>
                      <td className="py-1.5">
                        <StatusBadge status={st[0]}>{st[1]}</StatusBadge>
                      </td>
                      <td className="py-1.5 text-right font-mono">
                        {s.reliability_score?.toFixed(0) ?? "—"}
                      </td>
                      <td className="py-1.5 text-right">{s.open_pos}</td>
                      <td className="py-1.5 text-right">{s.at_risk_open_pos}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : null}
        </Card>
        <Card className="xl:col-span-2">
          {!selected ? <EmptyNote>Select a supplier for lead-time trend and open PO risk.</EmptyNote> : null}
          {d.isLoading ? <Spinner /> : null}
          {d.data ? (
            <div className="space-y-4">
              <CardTitle>{`${d.data.supplier.code} · ${d.data.supplier.name}`}</CardTitle>
              {d.data.reliability ? (
                <>
                  <FactorList
                    factors={d.data.reliability.factors}
                    title="Reliability inputs (last 12 months)"
                  />
                  <Provenance
                    model={d.data.reliability.model_name}
                    version={d.data.reliability.model_version}
                    ts={d.data.reliability.data_timestamp}
                  />
                </>
              ) : null}
              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Average actual lead time by month (days)
                </p>
                <SimpleLine
                  data={d.data.lead_time_trend}
                  x="month"
                  y="avg_lead_days"
                  name="Avg lead time (days)"
                  format={(v) => fmtNum(v)}
                />
              </div>
              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Open purchase orders — delay risk
                </p>
                {d.data.open_po_risk.length ? (
                  <ul className="space-y-2 text-sm">
                    {d.data.open_po_risk.map((p) => (
                      <li key={p.entity_id} className="flex items-center justify-between gap-2">
                        <span>
                          {p.entity_id} · {String(p.supporting?.sku)} · due {p.target_date}
                        </span>
                        {p.label === "overdue" ? (
                          <StatusBadge status="critical">
                            Overdue {String(p.supporting?.days_overdue)}d
                          </StatusBadge>
                        ) : (
                          <RiskBadge p={p.value} hi={0.45} mid={0.25} />
                        )}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-slate-500">No open purchase orders.</p>
                )}
              </div>
            </div>
          ) : null}
        </Card>
      </div>
    </div>
  );
}
