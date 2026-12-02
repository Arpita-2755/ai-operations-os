"use client";

/**
 * Shared intelligence UI: risk/status badges (icon + label, never colour alone), "why" factor lists and
 * provenance (model version + data timestamp) so every prediction is explainable (Outcome O6).
 */
import { AlertTriangle, CheckCircle2, CircleAlert, Info, OctagonAlert } from "lucide-react";
import type { ReactNode } from "react";

import type { FactorT } from "@/lib/schemas";

// Status palette (reference instance): good / warning / serious / critical — always paired with icon + label.
const STATUS = {
  good: { dot: "#0aac23", bg: "bg-emerald-50", text: "text-emerald-900", Icon: CheckCircle2 },
  warning: { dot: "#fbb315", bg: "bg-amber-50", text: "text-amber-900", Icon: Info },
  serious: { dot: "#f18a59", bg: "bg-orange-50", text: "text-orange-900", Icon: CircleAlert },
  critical: { dot: "#dc3c3d", bg: "bg-rose-50", text: "text-rose-900", Icon: OctagonAlert },
} as const;
export type Status = keyof typeof STATUS;

export function StatusBadge({ status, children }: { status: Status; children: ReactNode }) {
  const s = STATUS[status];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${s.bg} ${s.text}`}
    >
      <s.Icon aria-hidden className="h-3.5 w-3.5" style={{ color: s.dot }} />
      {children}
    </span>
  );
}

export function riskStatus(p: number, hi = 0.5, mid = 0.2): Status {
  return p >= hi ? "critical" : p >= mid ? "serious" : p >= mid / 2 ? "warning" : "good";
}

export function RiskBadge({ p, hi, mid }: { p: number; hi?: number; mid?: number }) {
  const s = riskStatus(p, hi, mid);
  const word = { critical: "High", serious: "Medium", warning: "Low", good: "Minimal" }[s];
  return (
    <StatusBadge status={s}>
      {word} · {Math.round(p * 100)}%
    </StatusBadge>
  );
}

const pretty = (f: string) => f.replace(/_/g, " ");
function fmtVal(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("en-IN") : v.toFixed(2);
  return String(v);
}

export function FactorList({
  factors,
  title = "Why — top contributing factors",
}: {
  factors: FactorT[] | null;
  title?: string;
}) {
  if (!factors?.length) return null;
  const maxAbs = Math.max(...factors.map((f) => Math.abs(f.contribution ?? 0)), 1e-9);
  return (
    <div>
      <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</p>
      <ul className="space-y-1">
        {factors.map((f, i) => (
          <li key={`${f.feature}-${i}`} className="flex items-center gap-2 text-sm">
            <span className="w-44 shrink-0 truncate text-slate-700" title={f.feature}>
              {pretty(f.feature)}
            </span>
            <span className="w-20 shrink-0 text-right font-mono text-xs text-slate-900">
              {fmtVal(f.value)}
            </span>
            {typeof f.contribution === "number" ? (
              <span className="flex flex-1 items-center gap-1" title={`contribution ${f.contribution}`}>
                <span
                  className="h-2 rounded"
                  style={{
                    width: `${Math.max(4, (Math.abs(f.contribution) / maxAbs) * 100)}%`,
                    background: f.contribution >= 0 ? "#dc3c3d" : "#257de0",
                  }}
                />
                <span className="text-xs text-slate-500">{f.contribution >= 0 ? "raises" : "lowers"}</span>
              </span>
            ) : (
              <span className="flex-1 text-xs text-slate-500">{f.effect ?? ""}</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Provenance({
  model,
  version,
  ts,
}: {
  model?: string;
  version?: string | null;
  ts?: string | null;
}) {
  return (
    <p className="mt-2 flex items-center gap-1 text-xs text-slate-500">
      <AlertTriangle aria-hidden className="h-3 w-3 opacity-0" />
      {model ? `Model ${model}` : "Model"} · version {version ?? "—"} · data as of{" "}
      {ts ? ts.slice(0, 10) : "—"}
    </p>
  );
}

export function PageHeader({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {subtitle ? <p className="text-sm text-slate-500">{subtitle}</p> : null}
      </div>
      {children}
    </div>
  );
}
