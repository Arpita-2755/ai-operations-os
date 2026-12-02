"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button, Card } from "@/components/ui";
import { useAuth } from "@/lib/auth";

const DEMO_PASSWORD = "Demo@2026!";
const DEMO_USERS = [
  { email: "owner@demo.aiops-demo.com", label: "Owner / Director" },
  { email: "ops_manager@demo.aiops-demo.com", label: "Operations Manager" },
  { email: "sales_manager@demo.aiops-demo.com", label: "Sales Manager" },
  { email: "analyst_admin@demo.aiops-demo.com", label: "Analyst / Admin" },
  { email: "owner@second.aiops-demo.com", label: "Owner — second tenant" },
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

  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-md space-y-4">
        <div className="text-center">
          <h1 className="text-2xl font-bold text-slate-900">AI Operations OS</h1>
          <p className="text-sm text-slate-600">
            Operational intelligence for SME manufacturers & distributors
          </p>
        </div>
        <Card>
          <form onSubmit={submit} className="space-y-4" aria-label="Sign in">
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-slate-700">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
              />
            </div>
            <div>
              <label htmlFor="password" className="block text-sm font-medium text-slate-700">
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
              />
            </div>
            {error ? (
              <p role="alert" className="text-sm text-rose-700">
                {error}
              </p>
            ) : null}
            <Button type="submit" disabled={busy} className="w-full">
              {busy ? "Signing in… (the API may take a few seconds to wake up)" : "Sign in"}
            </Button>
          </form>
        </Card>
        <Card className="bg-amber-50">
          <p className="text-sm font-semibold text-amber-900">Demo logins — synthetic data only</p>
          <p className="mb-2 text-xs text-amber-800">
            All companies, products, customers and numbers in the demo tenants are generated. Password for
            every demo account: <code className="rounded bg-white px-1">{DEMO_PASSWORD}</code>
          </p>
          <ul className="space-y-1">
            {DEMO_USERS.map((u) => (
              <li key={u.email}>
                <button
                  type="button"
                  className="text-left text-xs text-indigo-700 underline-offset-2 hover:underline"
                  onClick={() => {
                    setEmail(u.email);
                    setPassword(DEMO_PASSWORD);
                  }}
                >
                  {u.label}: {u.email}
                </button>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </main>
  );
}
