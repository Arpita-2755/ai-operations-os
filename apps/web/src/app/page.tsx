import {
  ArrowRight,
  ArrowUpRight,
  Bot,
  Boxes,
  Eye,
  FileText,
  LayoutDashboard,
  Lock,
  Mail,
  ShieldCheck,
  TrendingUp,
  Truck,
  Upload,
  UserCheck,
  Users,
} from "lucide-react";
import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";

import { PRODUCT, TAGLINE, Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme";

export const metadata: Metadata = {
  title: `${PRODUCT} — AI operations intelligence for SME manufacturers & distributors`,
  description: TAGLINE,
};

const CONTACT_EMAIL = "arpitamishra2755@gmail.com";
const MAILTO =
  `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent("Kriyora access request")}&body=` +
  encodeURIComponent(
    [
      "Hello Kriyora team,",
      "",
      "We would like to use Kriyora for our company.",
      "",
      "Company name:",
      "Industry (manufacturing / distribution / other):",
      "Approximate number of employees:",
      "Where our data lives today (Excel, Tally/ERP export, other):",
      "Contact person and phone:",
      "",
      "Thank you.",
    ].join("\n"),
  );

/* Measured on the synthetic benchmark. Sources: results/business_simulation.json, tests/api/test_tenant_isolation.py,
 * results/churn_evaluation.json (LightGBM, test), results/rag_retrieval_eval.json (hit@5). */
const STATS = [
  {
    value: "81%",
    label: "of stockout episodes flagged in advance",
    note: "median 9 days early · simulation",
  },
  { value: "12 / 12", label: "cross-company attacks blocked", note: "row-level security tests" },
  { value: "0.93", label: "ROC-AUC for customer churn", note: "time-split test set" },
  { value: "95.8%", label: "document answers found in top 5", note: "hybrid retrieval, hit@5" },
];

const SMALL = [
  {
    icon: Upload,
    title: "Data hub",
    text: "Messy CSV and Excel in, clean validated records out — with a data-quality score.",
  },
  {
    icon: TrendingUp,
    title: "Demand forecasts",
    text: "Four weeks ahead per product, with an honest 80% range.",
  },
  {
    icon: Users,
    title: "Customer risk",
    text: "Accounts going quiet, flagged before they leave — with reasons.",
  },
  {
    icon: Truck,
    title: "Supplier risk",
    text: "Reliability scores and purchase orders likely to land late.",
  },
  {
    icon: FileText,
    title: "Documents",
    text: "Invoices, POs and agreements searchable; key fields extracted.",
  },
  {
    icon: LayoutDashboard,
    title: "Dashboard",
    text: "Revenue, exceptions and trends against last year at a glance.",
  },
];

const STEPS = [
  {
    n: "01",
    title: "Connect your data",
    text: "Drop in sales, stock, customer, supplier and purchase-order files.",
  },
  {
    n: "02",
    title: "Models read it",
    text: "Forecasts, risk scores and anomaly checks run on your own history.",
  },
  {
    n: "03",
    title: "Actions are ranked",
    text: "What needs attention, why, the expected impact and the next step.",
  },
  {
    n: "04",
    title: "People decide",
    text: "Approve, reject or snooze. Every decision is written to an audit log.",
  },
];

const TRUST = [
  {
    icon: Lock,
    title: "Isolated by the database",
    text: "Every company is separated with Postgres row-level security, not just application code.",
  },
  {
    icon: Eye,
    title: "Explainable",
    text: "Each prediction carries its confidence, top factors, model version and data date.",
  },
  {
    icon: UserCheck,
    title: "Human in the loop",
    text: "The AI recommends and explains. It cannot approve actions or change data.",
  },
  {
    icon: ShieldCheck,
    title: "Numbers from code",
    text: "Figures come from SQL and ML. The language model only explains them — with citations.",
  },
];

const ONBOARD = [
  {
    n: "1",
    title: "Tell us about your company",
    text: "Email us your company name, industry and where your data lives.",
  },
  {
    n: "2",
    title: "We create your workspace",
    text: "A private, isolated workspace and an Owner account for you.",
  },
  {
    n: "3",
    title: "Invite your team",
    text: "Operations, sales and admin colleagues, each with the right role.",
  },
  { n: "4", title: "Upload and go", text: "Forecasts, risks and actions appear after the first run." },
];

function BrowserFrame({ src, alt, priority = false }: { src: string; alt: string; priority?: boolean }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_30px_80px_-20px_rgba(15,23,42,0.25)]">
      <div className="flex items-center gap-1.5 border-b border-slate-200 bg-slate-50 px-4 py-2.5">
        <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
        <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
        <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
        <span className="ml-3 rounded-md bg-white px-3 py-0.5 text-[11px] text-slate-500 ring-1 ring-slate-200">
          kriyora · live demo
        </span>
      </div>
      <Image src={src} alt={alt} width={1440} height={892} priority={priority} className="w-full" />
    </div>
  );
}

export default function Landing() {
  return (
    <div className="min-h-screen bg-white text-slate-900">
      {/* nav */}
      <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
          <Link href="/" aria-label={`${PRODUCT} home`}>
            <Wordmark />
          </Link>
          <nav aria-label="Landing" className="hidden items-center gap-7 text-[13px] text-slate-600 md:flex">
            <a href="#product" className="hover:text-slate-900">
              Product
            </a>
            <a href="#how" className="hover:text-slate-900">
              How it works
            </a>
            <a href="#trust" className="hover:text-slate-900">
              Trust
            </a>
            <a href="#access" className="hover:text-slate-900">
              Get access
            </a>
          </nav>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Link
              href="/login"
              className="rounded-full bg-slate-900 px-4 py-2 text-[13px] font-medium text-white transition hover:bg-slate-700 dark:bg-white dark:text-slate-900"
            >
              Sign in
            </Link>
          </div>
        </div>
      </header>

      {/* hero */}
      <section className="dot-grid relative">
        <div className="mx-auto max-w-6xl px-6 pb-10 pt-20 sm:pt-28">
          <Link
            href="#access"
            className="mx-auto flex w-fit items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-600 shadow-sm hover:border-slate-300"
          >
            <span className="rounded-full bg-indigo-600 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white">
              New
            </span>
            Now onboarding SME manufacturers &amp; distributors
            <ArrowRight className="h-3 w-3" />
          </Link>
          <h1 className="mx-auto mt-8 max-w-4xl text-center text-5xl font-semibold leading-[1.05] tracking-[-0.035em] text-slate-900 sm:text-7xl">
            From scattered data to the{" "}
            <span className="font-serif font-normal italic tracking-[-0.01em] text-indigo-600 dark:text-indigo-400">
              right next move.
            </span>
          </h1>
          <p className="mx-auto mt-7 max-w-xl text-center text-[17px] leading-7 text-slate-600">
            {PRODUCT} reads your spreadsheets, invoices and stock reports, and tells you what is about to go
            wrong — and what to do about it. Explained in plain language. Decided by people.
          </p>
          <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/login"
              className="group inline-flex items-center gap-2 rounded-full bg-slate-900 px-6 py-3 text-sm font-medium text-white transition hover:bg-slate-700 dark:bg-white dark:text-slate-900"
            >
              Explore the live demo <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" />
            </Link>
            <a
              href={MAILTO}
              className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-white px-6 py-3 text-sm font-medium text-slate-700 transition hover:border-slate-400"
            >
              Request access
            </a>
          </div>
          <div className="fade-b mx-auto mt-16 max-w-5xl">
            <BrowserFrame
              src="/landing/dashboard.webp"
              alt="Kriyora operations dashboard with KPIs, exceptions, revenue trend and top actions"
              priority
            />
          </div>
        </div>
      </section>

      {/* stats */}
      <section className="border-y border-slate-200">
        <div className="mx-auto grid max-w-6xl grid-cols-2 lg:grid-cols-4">
          {STATS.map((s) => (
            <div key={s.label} className="border-slate-200 px-6 py-8 [&:not(:first-child)]:border-l">
              <p className="text-3xl font-semibold tracking-tight text-slate-900">{s.value}</p>
              <p className="mt-1 text-sm text-slate-700">{s.label}</p>
              <p className="mt-0.5 text-xs text-slate-500">{s.note}</p>
            </div>
          ))}
        </div>
        <p className="border-t border-slate-200 px-6 py-2 text-center text-[11px] text-slate-500">
          Measured on the project&apos;s synthetic benchmark (no real customer data). Methods and limits are
          documented in the project report.
        </p>
      </section>

      {/* product: bento */}
      <section id="product" className="mx-auto max-w-6xl scroll-mt-20 px-6 py-24">
        <p className="text-sm font-medium text-indigo-600 dark:text-indigo-400">Product</p>
        <h2 className="mt-2 max-w-3xl text-4xl font-semibold tracking-[-0.03em] text-slate-900">
          An intelligence layer on the data{" "}
          <span className="font-serif font-normal italic">you already have.</span>
        </h2>
        <p className="mt-4 max-w-2xl text-slate-600">
          Not an ERP to replace, not a chatbot to babysit. Eight modules that work together.
        </p>

        <div className="mt-12 grid gap-4 lg:grid-cols-6">
          <div className="rounded-3xl border border-slate-200 bg-slate-50 p-7 lg:col-span-3">
            <Boxes className="h-5 w-5 text-indigo-600" />
            <h3 className="mt-4 text-lg font-semibold text-slate-900">Action Center</h3>
            <p className="mt-1.5 max-w-md text-sm leading-6 text-slate-600">
              Every risk becomes a ranked card: why it matters, the factors behind it, the money at stake and
              the next step. Approve, reject or snooze — each decision audited.
            </p>
            <div className="mt-6 overflow-hidden rounded-xl border border-slate-200">
              <Image
                src="/landing/actions.webp"
                alt="Action Center with ranked, explained actions"
                width={1440}
                height={892}
              />
            </div>
          </div>
          <div className="rounded-3xl border border-slate-200 bg-slate-50 p-7 lg:col-span-3">
            <Bot className="h-5 w-5 text-indigo-600" />
            <h3 className="mt-4 text-lg font-semibold text-slate-900">AI Copilot</h3>
            <p className="mt-1.5 max-w-md text-sm leading-6 text-slate-600">
              Ask in plain English. Answers come only from your data through nine approved tools, every number
              cited, with the full tool trace one click away.
            </p>
            <div className="mt-6 overflow-hidden rounded-xl border border-slate-200">
              <Image
                src="/landing/copilot.webp"
                alt="AI Copilot answer with citations and tool trace"
                width={1440}
                height={892}
              />
            </div>
          </div>
          {SMALL.map(({ icon: Icon, title, text }) => (
            <div
              key={title}
              className="rounded-3xl border border-slate-200 p-6 transition hover:border-slate-300 lg:col-span-2"
            >
              <Icon className="h-5 w-5 text-slate-700" />
              <h3 className="mt-3 font-semibold text-slate-900">{title}</h3>
              <p className="mt-1 text-sm leading-6 text-slate-600">{text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* how it works */}
      <section id="how" className="scroll-mt-20 border-y border-slate-200 bg-slate-50">
        <div className="mx-auto max-w-6xl px-6 py-24">
          <p className="text-sm font-medium text-indigo-600 dark:text-indigo-400">How it works</p>
          <h2 className="mt-2 text-4xl font-semibold tracking-[-0.03em] text-slate-900">
            Four steps. <span className="font-serif font-normal italic">One loop.</span>
          </h2>
          <ol className="mt-12 grid gap-4 md:grid-cols-4">
            {STEPS.map((s) => (
              <li key={s.n} className="rounded-2xl border border-slate-200 bg-white p-6">
                <p className="font-mono text-xs text-slate-500">{s.n}</p>
                <h3 className="mt-6 font-semibold text-slate-900">{s.title}</h3>
                <p className="mt-1.5 text-sm leading-6 text-slate-600">{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* trust */}
      <section id="trust" className="mx-auto max-w-6xl scroll-mt-20 px-6 py-24">
        <div className="grid gap-12 lg:grid-cols-[1fr_1.4fr]">
          <div>
            <p className="text-sm font-medium text-indigo-600 dark:text-indigo-400">Trust</p>
            <h2 className="mt-2 text-4xl font-semibold tracking-[-0.03em] text-slate-900">
              Built to be <span className="font-serif font-normal italic">believed.</span>
            </h2>
            <p className="mt-4 text-slate-600">
              Operations decisions move money. {PRODUCT} is designed so that every number can be traced and
              every action has an owner.
            </p>
          </div>
          <div className="grid gap-x-10 gap-y-9 sm:grid-cols-2">
            {TRUST.map(({ icon: Icon, title, text }) => (
              <div key={title}>
                <Icon className="h-5 w-5 text-slate-700" />
                <h3 className="mt-3 font-semibold text-slate-900">{title}</h3>
                <p className="mt-1 text-sm leading-6 text-slate-600">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* access */}
      <section id="access" className="mx-auto max-w-6xl scroll-mt-20 px-6 pb-24">
        <div className="overflow-hidden rounded-3xl bg-slate-900 text-white ring-1 ring-white/10">
          <div className="grid gap-12 p-8 sm:p-14 lg:grid-cols-2">
            <div>
              <h2 className="text-4xl font-semibold tracking-[-0.03em]">
                Bring {PRODUCT} to{" "}
                <span className="font-serif font-normal italic text-indigo-300">your company.</span>
              </h2>
              <p className="mt-4 max-w-md text-slate-300">
                There is no public sign-up — each company gets a private, isolated workspace that we set up
                for you. Write to us to get started, or explore the demo first.
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <a
                  href={MAILTO}
                  className="inline-flex items-center gap-2 rounded-full bg-[#fff] px-6 py-3 text-sm font-medium text-[#0f172a] transition hover:bg-slate-200"
                >
                  <Mail className="h-4 w-4" /> Request access
                </a>
                <Link
                  href="/login"
                  className="inline-flex items-center gap-1.5 rounded-full px-5 py-3 text-sm text-slate-300 ring-1 ring-white/20 transition hover:text-white hover:ring-white/40"
                >
                  Try the demo <ArrowUpRight className="h-4 w-4" />
                </Link>
              </div>
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="mt-5 inline-block text-sm text-slate-400 hover:text-white"
              >
                {CONTACT_EMAIL}
              </a>
            </div>
            <ol className="space-y-5">
              {ONBOARD.map((o) => (
                <li key={o.n} className="flex gap-4">
                  <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full font-mono text-xs ring-1 ring-white/25">
                    {o.n}
                  </span>
                  <div>
                    <p className="font-medium">{o.title}</p>
                    <p className="text-sm text-slate-400">{o.text}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </section>

      {/* footer */}
      <footer className="border-t border-slate-200">
        <div className="mx-auto grid max-w-6xl gap-8 px-6 py-12 text-sm text-slate-500 md:grid-cols-[2fr_1fr_1fr]">
          <div>
            <Wordmark />
            <p className="mt-3 max-w-sm">{TAGLINE}</p>
            <p className="mt-3 max-w-sm text-xs">
              Capstone project (CSE339, group K4GC0307), School of Computer Science and Engineering, Lovely
              Professional University. Demo data is synthetic; no real company, customer or person is
              represented.
            </p>
          </div>
          <div>
            <p className="font-medium text-slate-900">Contact</p>
            <a href={`mailto:${CONTACT_EMAIL}`} className="mt-2 block hover:text-slate-900">
              {CONTACT_EMAIL}
            </a>
            <Link href="/login" className="mt-1 block hover:text-slate-900">
              Live demo
            </Link>
          </div>
          <div>
            <p className="font-medium text-slate-900">Team</p>
            <p className="mt-2">Arpita Mishra — Lead, AI/ML</p>
            <p>Ajatshatru Singh — Full-Stack</p>
            <p>Dhiraj Gupta — Data Science</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
