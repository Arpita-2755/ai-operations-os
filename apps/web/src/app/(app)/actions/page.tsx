"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { FactorList, PageHeader, Provenance, RiskBadge, StatusBadge } from "@/components/intel";
import { Badge, Button, Card, EmptyNote, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { ActionList, ActionSchema, type Action } from "@/lib/schemas";

const KIND_LABEL: Record<string, string> = {
  stockout: "Stockout risk",
  excess_stock: "Excess stock",
  churn: "Customer churn",
  supplier_delay: "Supplier delay",
  anomaly: "Anomaly",
};
const STATUSES = ["open", "approved", "rejected", "snoozed", "all"] as const;

export default function ActionsPage() {
  const [status, setStatus] = useState<(typeof STATUSES)[number]>("open");
  const [kind, setKind] = useState<string>("");
  const q = useQuery({
    queryKey: ["actions", status, kind],
    queryFn: () => api(`/actions?status=${status}&limit=200${kind ? `&kind=${kind}` : ""}`, ActionList),
  });
  return (
    <div className="space-y-6">
      <PageHeader
        title="Action Center"
        subtitle="Prioritised recommendations with the reasons behind them. Consequential actions need a human decision; every decision is audit-logged."
      />
      <div className="flex flex-wrap gap-2" role="toolbar" aria-label="Filters">
        {STATUSES.map((s) => (
          <Button
            key={s}
            variant={status === s ? "primary" : "secondary"}
            aria-pressed={status === s}
            onClick={() => setStatus(s)}
          >
            {s[0]?.toUpperCase() + s.slice(1)}
          </Button>
        ))}
        <label className="sr-only" htmlFor="kind">
          Kind
        </label>
        <select
          id="kind"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-2 text-sm"
        >
          <option value="">All kinds</option>
          {Object.entries(KIND_LABEL).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>
      {q.isLoading ? <Spinner label="Loading actions" /> : null}
      {q.error ? <ErrorNote error={q.error} /> : null}
      {q.data && !q.data.length ? <EmptyNote>Nothing here.</EmptyNote> : null}
      <div className="space-y-4">
        {q.data?.map((a) => (
          <ActionCard key={a.id} a={a} />
        ))}
      </div>
    </div>
  );
}

function ActionCard({ a }: { a: Action }) {
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const [open, setOpen] = useState(false);
  const m = useMutation({
    mutationFn: (decision: "approve" | "reject" | "snooze") =>
      api(`/actions/${a.id}/decision`, ActionSchema, {
        method: "POST",
        body: { decision, note: note || null, snooze_days: 7 },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["actions"] });
      void qc.invalidateQueries({ queryKey: ["exceptions"] });
    },
  });
  const decided = a.status !== "open";
  return (
    <Card>
      <article aria-labelledby={`t-${a.id}`}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="mb-1 flex flex-wrap items-center gap-2">
              <Badge tone="indigo">{KIND_LABEL[a.kind] ?? a.kind}</Badge>
              <span className="text-xs text-slate-500">priority {a.priority.toFixed(0)}/100</span>
              {a.confidence != null ? <RiskBadge p={a.confidence} /> : null}
              {a.consequential ? (
                <Badge tone="amber">Needs human approval</Badge>
              ) : (
                <Badge>Informational</Badge>
              )}
              {decided ? (
                <StatusBadge
                  status={a.status === "approved" ? "good" : a.status === "rejected" ? "critical" : "warning"}
                >
                  {a.status}
                  {a.decided_at ? ` · ${a.decided_at.slice(0, 16).replace("T", " ")}` : ""}
                </StatusBadge>
              ) : null}
            </div>
            <h2 id={`t-${a.id}`} className="text-base font-semibold text-slate-900">
              {a.title}
            </h2>
            <p className="text-xs text-slate-500">{a.entity_label}</p>
          </div>
        </div>
        <dl className="mt-3 grid gap-3 text-sm md:grid-cols-3">
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Why</dt>
            <dd className="text-slate-800">{a.why}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Expected impact</dt>
            <dd className="text-slate-800">{a.expected_impact ?? "—"}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Recommended next step
            </dt>
            <dd className="text-slate-800">{a.recommendation}</dd>
          </div>
        </dl>
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="mt-2 text-xs text-indigo-700 hover:underline"
          aria-expanded={open}
        >
          {open ? "Hide" : "Show"} contributing factors
        </button>
        {open ? (
          <div className="mt-2">
            <FactorList factors={a.factors} />
          </div>
        ) : null}
        <Provenance version={a.model_version} ts={a.data_timestamp} />
        {a.decision_note ? (
          <p className="mt-1 text-xs text-slate-600">Decision note: {a.decision_note}</p>
        ) : null}
        {a.can_decide ? (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
            <label htmlFor={`n-${a.id}`} className="sr-only">
              Decision note
            </label>
            <input
              id={`n-${a.id}`}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Optional note for the audit log"
              maxLength={500}
              className="min-w-[14rem] flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
            />
            <Button onClick={() => m.mutate("approve")} disabled={m.isPending}>
              Approve
            </Button>
            <Button variant="secondary" onClick={() => m.mutate("snooze")} disabled={m.isPending}>
              Snooze 7 days
            </Button>
            <Button variant="danger" onClick={() => m.mutate("reject")} disabled={m.isPending}>
              Reject
            </Button>
          </div>
        ) : !decided ? (
          <p className="mt-3 border-t border-slate-100 pt-3 text-xs text-slate-500">
            Your role can view but not decide this kind of action.
          </p>
        ) : null}
        {m.error ? <ErrorNote error={m.error} /> : null}
      </article>
    </Card>
  );
}
