"use client";

import { useQuery } from "@tanstack/react-query";

import { EmptyNote, ErrorNote, Spinner, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtMoney, fmtNum, fmtPct } from "@/lib/format";
import { KpiSchema } from "@/lib/schemas";

export default function DashboardPage() {
  const kpis = useQuery({
    queryKey: ["kpis", 30],
    queryFn: () => api("/analytics/kpis?window_days=30", KpiSchema),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Operations dashboard</h1>
        <p className="text-sm text-slate-500">
          {kpis.data?.as_of
            ? `Last 30 days of data up to ${kpis.data.as_of}`
            : "Key metrics across sales, inventory, customers and suppliers"}
        </p>
      </div>
      {kpis.isLoading ? <Spinner label="Loading KPIs" /> : null}
      {kpis.error ? <ErrorNote error={kpis.error} /> : null}
      {kpis.data && kpis.data.as_of === null ? (
        <EmptyNote>
          No sales data yet. An analyst/admin can upload CSV or Excel files on the Data page.
        </EmptyNote>
      ) : null}
      {kpis.data ? (
        <section aria-label="Key performance indicators" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Stat
            label="Revenue (30 days)"
            value={fmtMoney(kpis.data.revenue)}
            sub={`${fmtPct(kpis.data.revenue_change_pct)} vs previous 30 days`}
            tone={
              kpis.data.revenue_change_pct == null
                ? undefined
                : kpis.data.revenue_change_pct >= 0
                  ? "green"
                  : "red"
            }
          />
          <Stat
            label="Orders (30 days)"
            value={fmtNum(kpis.data.orders)}
            sub={`${fmtNum(kpis.data.units)} units`}
          />
          <Stat
            label="Active customers"
            value={fmtNum(kpis.data.active_customers)}
            sub={`of ${fmtNum(kpis.data.customers)} total`}
          />
          <Stat label="Products (SKUs)" value={fmtNum(kpis.data.products)} />
        </section>
      ) : null}
    </div>
  );
}
