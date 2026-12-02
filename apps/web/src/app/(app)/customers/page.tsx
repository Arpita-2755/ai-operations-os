"use client";

import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { z } from "zod";

import { SimpleLine } from "@/components/charts";
import { FactorList, PageHeader, Provenance, RiskBadge } from "@/components/intel";
import { Button, Card, CardTitle, EmptyNote, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtMoney, fmtNum } from "@/lib/format";
import { PredictionList, PredictionSchema } from "@/lib/schemas";

const DetailSchema = z.object({
  customer: z
    .object({
      code: z.string(),
      name: z.string(),
      segment: z.string().nullable(),
      region: z.string().nullable(),
    })
    .passthrough(),
  monthly: z.array(z.object({ month: z.string(), revenue: z.number(), orders: z.number() })),
  top_products: z.array(z.object({ sku: z.string(), name: z.string(), revenue: z.number() })),
  churn: PredictionSchema.nullable(),
});

export default function CustomersPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <Customers />
    </Suspense>
  );
}

function Customers() {
  const params = useSearchParams();
  const [selected, setSelected] = useState<string | null>(params.get("c"));
  const [minProb, setMinProb] = useState(0.3);
  const q = useQuery({
    queryKey: ["churn", minProb],
    queryFn: () => api(`/customers/risk?min_prob=${minProb}&limit=300`, PredictionList),
  });
  const d = useQuery({
    queryKey: ["cust", selected],
    queryFn: () => api(`/customers/${encodeURIComponent(selected ?? "")}`, DetailSchema),
    enabled: Boolean(selected),
  });
  return (
    <div className="space-y-6">
      <PageHeader
        title="Customer intelligence"
        subtitle="Churn risk = probability of no order in the next 90 days (calibrated)"
      >
        <div className="flex gap-2" role="group" aria-label="Minimum churn probability">
          {[0.3, 0.1, 0].map((v) => (
            <Button
              key={v}
              variant={minProb === v ? "primary" : "secondary"}
              onClick={() => setMinProb(v)}
              aria-pressed={minProb === v}
            >
              {v ? `≥ ${v * 100}%` : "All active"}
            </Button>
          ))}
        </div>
      </PageHeader>
      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="overflow-x-auto xl:col-span-3">
          {q.isLoading ? <Spinner /> : null}
          {q.error ? <ErrorNote error={q.error} /> : null}
          {q.data && !q.data.length ? <EmptyNote>No customers above this threshold.</EmptyNote> : null}
          {q.data?.length ? (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500">
                  <th className="py-1 font-medium">Customer</th>
                  <th className="py-1 font-medium">Churn risk</th>
                  <th className="py-1 text-right font-medium">Days since order</th>
                  <th className="py-1 text-right font-medium">Revenue 90d</th>
                  <th className="py-1 text-right font-medium">Revenue 12m</th>
                </tr>
              </thead>
              <tbody>
                {q.data.map((p) => (
                  <tr
                    key={p.entity_id}
                    onClick={() => setSelected(p.entity_id)}
                    className={`cursor-pointer border-t border-slate-100 hover:bg-slate-50 ${selected === p.entity_id ? "bg-indigo-50" : ""}`}
                  >
                    <td className="py-1.5">
                      <button
                        type="button"
                        onClick={() => setSelected(p.entity_id)}
                        className="font-mono text-xs"
                      >
                        {p.entity_id}
                      </button>
                    </td>
                    <td className="py-1.5">
                      <RiskBadge p={p.value} hi={0.3} mid={0.15} />
                    </td>
                    <td className="py-1.5 text-right">{fmtNum(Number(p.supporting?.recency_days))}</td>
                    <td className="py-1.5 text-right">{fmtMoney(Number(p.supporting?.revenue_90d))}</td>
                    <td className="py-1.5 text-right">{fmtMoney(Number(p.supporting?.revenue_365d))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </Card>
        <Card className="xl:col-span-2">
          {!selected ? <EmptyNote>Select a customer to see the drivers of its risk.</EmptyNote> : null}
          {d.isLoading ? <Spinner /> : null}
          {d.error ? <ErrorNote error={d.error} /> : null}
          {d.data ? (
            <div className="space-y-4">
              <CardTitle hint={`${d.data.customer.segment ?? ""} · ${d.data.customer.region ?? ""}`}>
                {d.data.customer.code} · {d.data.customer.name}
              </CardTitle>
              {d.data.churn ? (
                <>
                  <RiskBadge p={d.data.churn.value} hi={0.3} mid={0.15} />
                  <FactorList
                    factors={d.data.churn.factors}
                    title="Why — model contributions (log-odds; red raises risk)"
                  />
                  <Provenance
                    model={d.data.churn.model_name}
                    version={d.data.churn.model_version}
                    ts={d.data.churn.data_timestamp}
                  />
                </>
              ) : (
                <p className="text-sm text-slate-500">
                  Not scored (inactive for over 180 days or insufficient history).
                </p>
              )}
              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Monthly revenue
                </p>
                <SimpleLine data={d.data.monthly} x="month" y="revenue" name="Revenue (₹)" />
              </div>
              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Top products
                </p>
                <ul className="text-sm">
                  {d.data.top_products.map((t) => (
                    <li key={t.sku} className="flex justify-between">
                      <span className="truncate">
                        {t.sku} · {t.name}
                      </span>
                      <span className="font-mono">{fmtMoney(t.revenue)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ) : null}
        </Card>
      </div>
    </div>
  );
}
