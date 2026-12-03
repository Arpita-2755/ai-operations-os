"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, FileText, Send, ThumbsDown, ThumbsUp, Wrench } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { z } from "zod";

import { PageHeader, StatusBadge } from "@/components/intel";
import { Badge, Button, Card, ErrorNote } from "@/components/ui";
import { api } from "@/lib/api";

const AskOut = z.object({
  id: z.string(),
  answer: z.string(),
  mode: z.string(),
  refused: z.boolean(),
  tool_calls: z.array(z.record(z.string(), z.unknown())),
  citations: z.array(z.record(z.string(), z.unknown())),
  latency_ms: z.number(),
  model: z.string().nullable(),
  fallback_reason: z.string().nullable(),
});
type Answer = z.infer<typeof AskOut>;
const Status = z.object({
  mode: z.string(),
  llm_available: z.boolean(),
  model: z.string().nullable(),
  retrieval_mode: z.string(),
});

interface Turn {
  role: "user" | "assistant";
  content: string;
  meta?: Answer;
}

const SUGGESTIONS = [
  "What should I pay attention to today?",
  "Which customers are driving the revenue decline in the last 90 days?",
  "Which products are most likely to stock out and what should I do?",
  "What is the late delivery penalty with SUP003 and is that supplier reliable?",
  "What is the demand forecast for P0072 next week?",
  "Give me a weekly operations summary.",
];

/** Render answer text with [T1] citation markers as badges (no HTML injection: plain text only). */
function Inline({ text }: { text: string }) {
  const parts = text.split(/(\[T\d+(?:\.[^\]]*)?\])/g);
  return (
    <>
      {parts.map((p, i) =>
        /^\[T\d/.test(p) ? (
          <span key={i} className="mx-0.5 rounded bg-indigo-100 px-1 font-mono text-[11px] text-indigo-800">
            {p.slice(1, -1)}
          </span>
        ) : (
          <span key={i}>{p.replace(/\*\*/g, "")}</span>
        ),
      )}
    </>
  );
}

const isRow = (l: string) => /^\s*\|.*\|\s*$/.test(l);
const cells = (l: string) =>
  l
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim());

/** Render answer text: plain text + markdown pipe tables, with [T1] citations as badges (no raw HTML). */
function AnswerText({ text }: { text: string }) {
  const lines = text.split("\n");
  const blocks: { kind: "text" | "table"; lines: string[] }[] = [];
  for (const l of lines) {
    const kind = isRow(l) ? "table" : "text";
    const last = blocks[blocks.length - 1];
    if (last && last.kind === kind) last.lines.push(l);
    else blocks.push({ kind, lines: [l] });
  }
  return (
    <div className="space-y-2 text-sm leading-6 text-slate-800">
      {blocks.map((b, i) => {
        if (b.kind === "text") {
          return (
            <p key={i} className="whitespace-pre-wrap">
              <Inline text={b.lines.join("\n").replace(/^\n+|\n+$/g, "")} />
            </p>
          );
        }
        const rows = b.lines.filter((l) => !/^\s*\|?\s*:?-{2,}/.test(l)).map(cells);
        const [head, ...body] = rows;
        return (
          <div key={i} className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="w-full text-xs">
              {head ? (
                <thead className="bg-slate-50">
                  <tr>
                    {head.map((c, j) => (
                      <th key={j} className="px-2 py-1.5 text-left font-semibold text-slate-700">
                        <Inline text={c} />
                      </th>
                    ))}
                  </tr>
                </thead>
              ) : null}
              <tbody>
                {body.map((r, k) => (
                  <tr key={k} className="border-t border-slate-100">
                    {r.map((c, j) => (
                      <td key={j} className="px-2 py-1.5">
                        <Inline text={c} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
    </div>
  );
}

function Trace({ a }: { a: Answer }) {
  const [open, setOpen] = useState(false);
  const docs = a.citations.filter((c) => c.type === "document");
  return (
    <div className="mt-2 space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
        {a.refused ? (
          <StatusBadge status="warning">Refused (out of scope or unsafe)</StatusBadge>
        ) : a.mode === "llm" ? (
          <Badge tone="indigo">LLM + tools{a.model ? ` · ${a.model}` : ""}</Badge>
        ) : (
          <Badge tone="amber">
            Deterministic fallback{a.fallback_reason ? ` · ${a.fallback_reason}` : ""}
          </Badge>
        )}
        <span>{a.latency_ms} ms</span>
        {a.tool_calls.length ? (
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            className="text-indigo-700 hover:underline"
            aria-expanded={open}
          >
            {open ? "Hide" : "Show"} tool trace ({a.tool_calls.length})
          </button>
        ) : null}
      </div>
      {open ? (
        <ol className="space-y-1 rounded-lg border border-slate-200 bg-slate-50 p-2 text-xs">
          {a.tool_calls.map((t, i) => (
            <li key={i} className="flex items-start gap-2">
              <Wrench aria-hidden className="mt-0.5 h-3.5 w-3.5 text-slate-500" />
              <span>
                <span className="font-mono font-semibold">{String(t.name)}</span>
                {t.citation ? (
                  <span className="ml-1 rounded bg-indigo-100 px-1 font-mono">{String(t.citation)}</span>
                ) : null}{" "}
                <span className="font-mono text-slate-600">{JSON.stringify(t.args)}</span>
                {t.result_summary ? (
                  <span className="block text-slate-600">→ {String(t.result_summary)}</span>
                ) : null}
                {t.error ? <span className="block text-rose-700">error: {String(t.error)}</span> : null}
              </span>
            </li>
          ))}
        </ol>
      ) : null}
      {docs.length ? (
        <div className="text-xs">
          <p className="mb-1 font-semibold text-slate-600">Document sources</p>
          <ul className="space-y-1">
            {docs.map((d, i) => (
              <li key={i} className="flex items-start gap-1">
                <FileText aria-hidden className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                <span>
                  <span className="font-medium">{String(d.doc)}</span> p.{String(d.page)} —{" "}
                  <span className="text-slate-600">{String(d.snippet).slice(0, 180)}…</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

export default function CopilotPage() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [q, setQ] = useState("");
  const [fallback, setFallback] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const status = useQuery({ queryKey: ["copilot-status"], queryFn: () => api("/copilot/status", Status) });
  const ask = useMutation({
    mutationFn: (question: string) =>
      api("/copilot/ask", AskOut, {
        method: "POST",
        body: {
          question,
          mode: fallback ? "fallback" : "auto",
          history: turns.slice(-6).map((t) => ({ role: t.role, content: t.content.slice(0, 3900) })),
        },
      }),
    onSuccess: (a) => setTurns((t) => [...t, { role: "assistant", content: a.answer, meta: a }]),
  });
  const feedback = useMutation({
    mutationFn: ({ id, v }: { id: string; v: "up" | "down" }) =>
      api(`/copilot/${id}/feedback`, z.unknown(), { method: "POST", body: { feedback: v } }),
  });
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" }); // block body: an effect must return nothing or a cleanup
  }, [turns.length, ask.isPending]);

  const submit = (text: string) => {
    const question = text.trim();
    if (!question || ask.isPending) return;
    setTurns((t) => [...t, { role: "user", content: question }]);
    setQ("");
    ask.mutate(question);
  };
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    submit(q);
  };

  return (
    <div className="flex h-[calc(100vh-8rem)] flex-col">
      <PageHeader
        title="AI Copilot"
        subtitle="Answers come from your data through approved tools and your documents — every number is cited. Read-only: it cannot change data or approve actions."
      >
        <div className="flex items-center gap-2 text-xs">
          {status.data ? (
            <Badge tone={status.data.llm_available ? "green" : "amber"}>
              {status.data.llm_available ? `LLM available (${status.data.model})` : "Fallback mode only"} ·
              retrieval {status.data.retrieval_mode}
            </Badge>
          ) : null}
          <label className="flex items-center gap-1">
            <input type="checkbox" checked={fallback} onChange={(e) => setFallback(e.target.checked)} />
            Force deterministic mode
          </label>
        </div>
      </PageHeader>
      <Card className="flex-1 overflow-y-auto" aria-live="polite">
        {!turns.length ? (
          <div className="space-y-3">
            <p className="text-sm text-slate-600">Try one of these:</p>
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => submit(s)}
                  className="rounded-full border border-slate-300 px-3 py-1 text-left text-sm hover:border-indigo-400 hover:bg-indigo-50"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : null}
        <div className="space-y-4">
          {turns.map((t, i) => (
            <div key={i} className={t.role === "user" ? "flex justify-end" : "flex gap-2"}>
              {t.role === "user" ? (
                <p className="max-w-[80%] rounded-2xl bg-indigo-600 px-4 py-2 text-sm text-white">
                  {t.content}
                </p>
              ) : (
                <>
                  <Bot aria-hidden className="mt-1 h-5 w-5 shrink-0 text-indigo-600" />
                  <div className="max-w-[90%]">
                    <AnswerText text={t.content} />
                    {t.meta ? <Trace a={t.meta} /> : null}
                    {t.meta && !t.meta.refused ? (
                      <div className="mt-1 flex gap-1">
                        <Button
                          variant="ghost"
                          aria-label="Helpful"
                          onClick={() => feedback.mutate({ id: t.meta!.id, v: "up" })}
                        >
                          <ThumbsUp className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          variant="ghost"
                          aria-label="Not helpful"
                          onClick={() => feedback.mutate({ id: t.meta!.id, v: "down" })}
                        >
                          <ThumbsDown className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    ) : null}
                  </div>
                </>
              )}
            </div>
          ))}
          {ask.isPending ? <p className="text-sm text-slate-500">Thinking — calling tools…</p> : null}
          {ask.error ? <ErrorNote error={ask.error} /> : null}
          <div ref={end} />
        </div>
      </Card>
      <form onSubmit={onSubmit} className="mt-3 flex gap-2" aria-label="Ask the copilot">
        <label htmlFor="q" className="sr-only">
          Question
        </label>
        <input
          id="q"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          maxLength={1000}
          placeholder="Ask about sales, stock, customers, suppliers, forecasts, actions or documents…"
          className="flex-1 rounded-xl border border-slate-300 px-4 py-2.5 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
        />
        <Button type="submit" disabled={ask.isPending || !q.trim()}>
          <Send className="h-4 w-4" /> Ask
        </Button>
      </form>
    </div>
  );
}
