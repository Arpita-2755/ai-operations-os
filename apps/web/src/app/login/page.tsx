"use client";

import { ArrowLeft, CheckCircle2, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { TAGLINE, Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme";
import { useAuth } from "@/lib/auth";

const DEMO_PASSWORD = "Demo@2026!";
const DEMO_USERS = [
  {
    email: "owner@demo.aiops-demo.com",
    label: "Owner / Director",
    hint: "sees everything, approves actions",
  },
  {
    email: "ops_manager@demo.aiops-demo.com",
    label: "Operations Manager",
    hint: "inventory, suppliers, forecasts",
  },
  { email: "sales_manager@demo.aiops-demo.com", label: "Sales Manager", hint: "customers and churn risk" },
  {
    email: "analyst_admin@demo.aiops-demo.com",
    label: "Analyst / Admin",
    hint: "data uploads, users, audit",
  },
  { email: "owner@second.aiops-demo.com", label: "Second company", hint: "proves tenant isolation" },
];

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  const input =
    "mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-100";

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="relative hidden overflow-hidden bg-slate-900 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="pointer-events-none absolute -left-24 -top-24 h-96 w-96 rounded-full bg-indigo-600/40 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-32 -right-16 h-96 w-96 rounded-full bg-cyan-500/30 blur-3xl" />
        <Link href="/" className="relative" aria-label="Back to home">
          <Wordmark dark size="lg" />
        </Link>
        <div className="relative max-w-md">
          <h1 className="text-4xl font-bold leading-tight tracking-tight">{TAGLINE}</h1>
          <ul className="mt-8 space-y-3 text-slate-300">
            {[
              "Forecasts and risk alerts from your own data",
              "A prioritised Action Center you approve",
              "An AI copilot that cites every number",
              "Each company's data isolated in the database",
            ].map((x) => (
              <li key={x} className="flex items-center gap-3">
                <CheckCircle2 className="h-5 w-5 text-cyan-300" /> {x}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-slate-400">
          Capstone project · Lovely Professional University · demo data is synthetic
        </p>
      </section>

      <section className="flex items-center justify-center bg-slate-50 p-6">
        <div className="w-full max-w-md">
          <div className="mb-8 flex items-center justify-between lg:hidden">
            <Wordmark />
          </div>
          <Link
            href="/"
            className="mb-6 hidden items-center gap-1 text-sm text-slate-500 hover:text-slate-800 lg:inline-flex"
          >
            <ArrowLeft className="h-4 w-4" /> Back to home
          </Link>
          <div className="flex items-center justify-between">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900">Sign in</h2>
            <ThemeToggle />
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Accounts are created by your organisation&apos;s administrator. New to Kriyora?{" "}
            <Link href="/#access" className="font-medium text-indigo-700 hover:underline">
              Request access for your company
            </Link>
          </p>

          <form onSubmit={submit} className="mt-8 space-y-4" aria-label="Sign in">
            <div>
              <label htmlFor="email" className="text-sm font-medium text-slate-700">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={input}
              />
            </div>
            <div>
              <label htmlFor="password" className="text-sm font-medium text-slate-700">
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={input}
              />
            </div>
            {error ? (
              <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">
                {error}
              </p>
            ) : null}
            <button
              type="submit"
              disabled={busy}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-500 px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-500/20 transition hover:opacity-95 disabled:opacity-60"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {busy ? "Signing in — the server may take a few seconds to wake up" : "Sign in"}
            </button>
          </form>

          <div className="mt-8 rounded-2xl border border-amber-200 bg-amber-50/70 p-4">
            <p className="text-sm font-semibold text-amber-900">Try a demo account</p>
            <p className="mt-0.5 text-xs text-amber-800">
              Synthetic data only. Click a role to fill the form (password{" "}
              <code className="rounded bg-white px-1">{DEMO_PASSWORD}</code>).
            </p>
            <div className="mt-3 grid gap-2">
              {DEMO_USERS.map((u) => (
                <button
                  key={u.email}
                  type="button"
                  onClick={() => {
                    setEmail(u.email);
                    setPassword(DEMO_PASSWORD);
                  }}
                  className="flex items-center justify-between rounded-lg border border-amber-200 bg-white px-3 py-2 text-left text-sm hover:border-indigo-300 hover:bg-indigo-50"
                >
                  <span className="font-medium text-slate-800">{u.label}</span>
                  <span className="text-xs text-slate-500">{u.hint}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
