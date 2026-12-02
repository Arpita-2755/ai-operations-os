"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";

import { SimpleLine } from "@/components/charts";
import { FactorList, PageHeader, Provenance, RiskBadge, StatusBadge } from "@/components/intel";
import { Button, Card, CardTitle, EmptyNote, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtMoney, fmtNum } from "@/lib/format";
import { PredictionList, PredictionSchema, type Prediction } from "@/lib/schemas";

const DetailSchema = z.object({
  risk: PredictionSchema,
  snapshots: z.array(z.object({ date: z.string(), on_hand: z.number(), on_order: z.number() })),
  open_purchase_orders: z.array(
    z.object({
      po_no: z.string(),
      order_date: z.string(),
      expected_date: z.string(),
      quantity: z.number(),
      supplier_code: z.string(),
    }),
  ),
});

const num = (p: Prediction, k: string) => Number(p.supporting?.[k] ?? 0);

export default function InventoryPage() {
  const [mode, setMode] = useState<"risk" | "all" | "excess">("risk");
  const [selected, setSelected] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["inv", mode],
    queryFn: () =>
      api(
        mode === "excess"
          ? "/inventory/risk?excess_only=true"
          : `/inventory/risk?min_risk=${mode === "risk" ? 0.2 : 0}&limit=200`,
        PredictionList,
      ),
  });
  const detail = useQuery({
    queryKey: ["invd", selected],
    queryFn: () => api(`/inventory/${encodeURIComponent(selected ?? "")}`, DetailSchema),
    enabled: Boolean(selected),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inventory intelligence"
        subtitle="Stockout risk over the effective supplier lead time, reorder points, safety stock and excess stock"
      >
        <div className="flex gap-2" role="group" aria-label="Filter">
          {(
            [
              ["risk", "At risk (≥20%)"],
              ["all", "All SKUs"],
              ["excess", "Excess stock"],
            ] as const
          ).map(([m, label]) => (
            <Button
              key={m}
              variant={mode === m ? "primary" : "secondary"}
              onClick={() => setMode(m)}
              aria-pressed={mode === m}
            >
              {label}
            </Button>
          ))}
        </div>
      </PageHeader>
      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="overflow-x-auto xl:col-span-3">
          {q.isLoading ? <Spinner /> : null}
          {q.error ? <ErrorNote error={q.error} /> : null}
          {q.data && !q.data.length ? <EmptyNote>No SKUs match this filter.</EmptyNote> : null}
          {q.data?.length ? (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500">
                  <th className="py-1 font-medium">SKU</th>
                  <th className="py-1 font-medium">Stockout risk</th>
                  <th className="py-1 text-right font-medium">Days of cover</th>
                  <th className="py-1 text-right font-medium">On hand</th>
                  <th className="py-1 text-right font-medium">Reorder point</th>
                  <th className="py-1 text-right font-medium">Suggested order</th>
                </tr>
              </thead>
              <tbody>
                {q.data.map((p) => (
                  <tr
                    key={p.entity_id}
                    className={`cursor-pointer border-t border-slate-100 hover:bg-slate-50 ${selected === p.entity_id ? "bg-indigo-50" : ""}`}
                    onClick={() => setSelected(p.entity_id)}
                  >
                    <td className="py-1.5">
                      <button type="button" className="text-left" onClick={() => setSelected(p.entity_id)}>
                        <span className="font-mono text-xs">{p.entity_id}</span>
                        <span className="block max-w-[14rem] truncate text-xs text-slate-500">
                          {String(p.supporting?.name ?? "")}
                        </span>
                      </button>
                    </td>
                    <td className="py-1.5">
                      {mode === "excess" ? (
                        <StatusBadge status="warning">Excess</StatusBadge>
                      ) : (
                        <RiskBadge p={p.value} />
                      )}
                    </td>
                    <td className="py-1.5 text-right">{fmtNum(num(p, "days_of_cover"))}</td>
                    <td className="py-1.5 text-right">{fmtNum(num(p, "on_hand"))}</td>
                    <td className="py-1.5 text-right">{fmtNum(num(p, "reorder_point"))}</td>
                    <td className="py-1.5 text-right">{fmtNum(num(p, "recommended_order_qty"))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </Card>
        <Card className="xl:col-span-2">
          {!selected ? <EmptyNote>Select a SKU to see why it is at risk.</EmptyNote> : null}
          {detail.isLoading ? <Spinner /> : null}
          {detail.data ? <InventoryDetail d={detail.data} /> : null}
        </Card>
      </div>
    </div>
  );
}

function InventoryDetail({ d }: { d: z.infer<typeof DetailSchema> }) {
  const r = d.risk;
  const s = (k: string) => Number(r.supporting?.[k] ?? 0);
  return (
    <div className="space-y-4">
      <CardTitle
        hint={String(r.supporting?.category ?? "")}
      >{`${r.entity_id} · ${String(r.supporting?.name ?? "")}`}</CardTitle>
      <div className="flex items-center gap-2">
        <RiskBadge p={r.value} />{" "}
        <span className="text-sm text-slate-600">
          probability of running out before stock can be replenished
        </span>
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
        {[
          ["On hand", fmtNum(s("on_hand"))],
          ["Arriving within lead time", fmtNum(s("arriving_within_lead"))],
          ["Forecast daily demand", fmtNum(s("forecast_daily"))],
          ["Demand over lead time", fmtNum(s("forecast_lead_time_demand"))],
          ["Effective lead time (days)", `${fmtNum(s("lead_time_days"))} (×${s("supplier_lead_ratio")})`],
          ["Safety stock (95%)", fmtNum(s("safety_stock"))],
          ["Reorder point", fmtNum(s("reorder_point"))],
          ["Suggested order qty", fmtNum(s("recommended_order_qty"))],
          ["Revenue at risk", fmtMoney(s("revenue_at_risk"))],
        ].map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-slate-500">{k}</dt>
            <dd className="text-right font-mono text-slate-900">{v}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-slate-500">
        Reorder point = daily demand × lead time + 1.645 × σ<sub>daily</sub> × √lead time. Risk combines
        running out before the next delivery lands and running out over the whole lead time.
      </p>
      <FactorList factors={r.factors} />
      <div>
        <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Stock on hand (snapshots)
        </p>
        <SimpleLine data={d.snapshots} x="date" y="on_hand" name="Units on hand" format={(v) => fmtNum(v)} />
      </div>
      {d.open_purchase_orders.length ? (
        <div>
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Open purchase orders
          </p>
          <ul className="text-sm">
            {d.open_purchase_orders.map((po) => (
              <li key={po.po_no}>
                {po.po_no} · {po.supplier_code} · {fmtNum(po.quantity)} units · expected {po.expected_date}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <Provenance model={r.model_name} version={r.model_version} ts={r.data_timestamp} />
    </div>
  );
}
