import {
  ArrowRight,
  Bot,
  Building2,
  Boxes,
  CheckCircle2,
  Eye,
  FileText,
  LayoutDashboard,
  Mail,
  ListChecks,
  Lock,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Truck,
  Upload,
  Users,
  UserCheck,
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

const FEATURES = [
  {
    icon: Upload,
    title: "Business Data Hub",
    text: "Upload messy CSV or Excel exports. Columns are mapped for you, every row is validated and you get a data-quality score.",
  },
  {
    icon: LayoutDashboard,
    title: "Operations Dashboard",
    text: "Revenue, orders, customers and exceptions on one screen, with trends against last year and drill-downs.",
  },
  {
    icon: TrendingUp,
    title: "Demand Forecasting",
    text: "Four-week forecasts per product with an honest 80% range, compared against simple baselines.",
  },
  {
    icon: Boxes,
    title: "Inventory Intelligence",
    text: "Stockout risk over the real supplier lead time, reorder points, safety stock and excess-stock alerts.",
  },
  {
    icon: Users,
    title: "Customer Intelligence",
    text: "Spot customers who are going quiet before they leave, with the reasons behind every risk score.",
  },
  {
    icon: Truck,
    title: "Supplier Intelligence",
    text: "Reliability scores, lead-time trends and purchase orders likely to arrive late.",
  },
  {
    icon: FileText,
    title: "Document Intelligence",
    text: "Invoices, purchase orders and agreements become searchable, with key fields extracted automatically.",
  },
  {
    icon: Bot,
    title: "AI Copilot",
    text: "Ask in plain English. Answers come only from your data through approved tools, with every number cited.",
  },
];

const STEPS = [
  {
    n: "01",
    title: "Connect your data",
    text: "Drop in sales, stock, customer, supplier and PO files. Kriyora cleans and validates them.",
  },
  {
    n: "02",
    title: "Models do the reading",
    text: "Forecasts, risk scores and anomaly checks run on your own history, every week.",
  },
  {
    n: "03",
    title: "Get prioritised actions",
    text: "The Action Center ranks what needs attention, explains why and suggests the next step.",
  },
  {
    n: "04",
    title: "You stay in control",
    text: "A person approves, rejects or snoozes each consequential action. Every decision is logged.",
  },
];

export const CONTACT_EMAIL = "arpitamishra2755@gmail.com";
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

const ONBOARD = [
  {
    n: "1",
    title: "Tell us about your company",
    text: "Email us with your company name, industry and where your data lives today.",
  },
  {
    n: "2",
    title: "We create your workspace",
    text: "We set up a private, isolated Kriyora workspace for your company and an Owner account for you.",
  },
  {
    n: "3",
    title: "Invite your team",
    text: "Add your operations, sales and admin colleagues with the right role for each person.",
  },
  {
    n: "4",
    title: "Upload and go",
    text: "Upload your sales, stock and supplier files. Forecasts, risks and actions appear after the first run.",
  },
];

const SHOTS: [string, string][] = [
  [
    "/landing/actions.webp",
    "Action Center — ranked, explained recommendations with approve, reject and snooze",
  ],
  [
    "/landing/copilot.webp",
    "AI Copilot — answers cite the exact data they came from, with a visible tool trace",
  ],
];

const TRUST = [
  {
    icon: Lock,
    title: "Your data stays yours",
    text: "Each company is isolated inside the database with row-level security, tested against 12 cross-company attacks.",
  },
  {
    icon: Eye,
    title: "Explainable by design",
    text: "Every prediction shows its confidence, the factors behind it, the model version and the data date.",
  },
  {
    icon: UserCheck,
    title: "Human in the loop",
    text: "The AI explains and recommends. It cannot approve actions or change data. People decide.",
  },
  {
    icon: ShieldCheck,
    title: "Numbers you can trust",
    text: "Figures come from deterministic SQL and ML. The language model only explains them, with citations.",
  },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-white text-slate-900">
      {/* nav */}
      <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3">
          <Link href="/" aria-label={`${PRODUCT} home`}>
            <Wordmark />
          </Link>
          <nav aria-label="Landing" className="hidden items-center gap-8 text-sm text-slate-600 md:flex">
            <a href="#features" className="hover:text-slate-900">
              Features
            </a>
            <a href="#how" className="hover:text-slate-900">
              How it works
            </a>
            <a href="#trust" className="hover:text-slate-900">
              Trust
            </a>
            <a href="#demo" className="hover:text-slate-900">
              Demo
            </a>
            <a href="#access" className="hover:text-slate-900">
              Get access
            </a>
          </nav>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Link
              href="/login"
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500"
            >
              Sign in <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      {/* hero */}
      <section className="relative overflow-hidden">
        <div className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(60%_50%_at_50%_0%,#e0e7ff_0%,transparent_70%)] dark:bg-[radial-gradient(60%_50%_at_50%_0%,rgba(99,102,241,0.25)_0%,transparent_70%)]" />
        <div className="mx-auto max-w-7xl px-6 pb-16 pt-20 text-center">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
            <Sparkles className="h-3.5 w-3.5" /> AI operations intelligence for SME manufacturers &amp;
            distributors
          </span>
          <h1 className="mx-auto mt-6 max-w-4xl text-4xl font-bold tracking-tight text-slate-900 sm:text-6xl">
            From scattered data to the{" "}
            <span className="bg-gradient-to-r from-indigo-600 to-cyan-500 bg-clip-text text-transparent">
              right next move
            </span>
            .
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-lg leading-8 text-slate-600">
            {PRODUCT} turns your spreadsheets, invoices and stock reports into forecasts, early risk alerts
            and a prioritised list of actions — explained in plain language, with people in control of every
            decision.
          </p>
          <div className="mt-10 flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/login"
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-500 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-500/25 hover:opacity-95"
            >
              Try the live demo <ArrowRight className="h-4 w-4" />
            </Link>
            <a
              href="#how"
              className="rounded-xl border border-slate-300 px-6 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              See how it works
            </a>
          </div>
          <div className="mx-auto mt-16 max-w-6xl">
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-2 shadow-2xl shadow-slate-900/10">
              <Image
                src="/landing/dashboard.webp"
                alt="Kriyora operations dashboard with KPIs, exceptions, revenue trend and top actions"
                width={1440}
                height={892}
                priority
                className="rounded-xl"
              />
            </div>
            <p className="mt-3 text-xs text-slate-500">
              Live product screenshot. All companies and figures in the demo are synthetic.
            </p>
          </div>
        </div>
      </section>

      {/* problem */}
      <section className="border-y border-slate-200 bg-slate-50">
        <div className="mx-auto grid max-w-7xl gap-8 px-6 py-14 md:grid-cols-3">
          {[
            ["When will this product run out?", "Stockouts are discovered when the shelf is empty."],
            ["Which orders will arrive late?", "Supplier delays surface only after customers complain."],
            ["Which customers are drifting away?", "Declining accounts go unnoticed until they are gone."],
          ].map(([q, a]) => (
            <div key={q}>
              <p className="text-lg font-semibold text-slate-900">{q}</p>
              <p className="mt-1 text-sm text-slate-600">
                {a} {PRODUCT} answers these before they become problems.
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* features */}
      <section id="features" className="mx-auto max-w-7xl px-6 py-20">
        <h2 className="text-center text-3xl font-bold tracking-tight">
          Everything an operations team needs, in one place
        </h2>
        <p className="mx-auto mt-3 max-w-2xl text-center text-slate-600">
          Not an ERP and not a chatbot — an intelligence layer on top of the data you already have.
        </p>
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <div
              key={title}
              className="group rounded-2xl border border-slate-200 p-6 transition hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-lg hover:shadow-indigo-500/5"
            >
              <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 group-hover:bg-indigo-600 group-hover:text-white">
                <Icon className="h-5 w-5" />
              </span>
              <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
              <p className="mt-1.5 text-sm leading-6 text-slate-600">{text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* how it works */}
      <section id="how" className="bg-slate-900 text-white">
        <div className="mx-auto max-w-7xl px-6 py-20">
          <h2 className="text-3xl font-bold tracking-tight">How it works</h2>
          <div className="mt-10 grid gap-8 md:grid-cols-4">
            {STEPS.map((s) => (
              <div key={s.n}>
                <p className="bg-gradient-to-r from-indigo-400 to-cyan-300 bg-clip-text text-3xl font-bold text-transparent">
                  {s.n}
                </p>
                <h3 className="mt-2 font-semibold">{s.title}</h3>
                <p className="mt-1 text-sm leading-6 text-slate-300">{s.text}</p>
              </div>
            ))}
          </div>
          <div className="mt-14 grid gap-6 lg:grid-cols-2">
            {SHOTS.map(([src, cap]) => (
              <figure key={src} className="rounded-2xl bg-white/5 p-2 ring-1 ring-white/10">
                <Image src={src} alt={cap} width={1440} height={892} className="rounded-xl" />
                <figcaption className="px-2 pb-1 pt-3 text-sm text-slate-300">{cap}</figcaption>
              </figure>
            ))}
          </div>
        </div>
      </section>

      {/* trust */}
      <section id="trust" className="mx-auto max-w-7xl px-6 py-20">
        <h2 className="text-center text-3xl font-bold tracking-tight">Built to be trusted</h2>
        <div className="mt-12 grid gap-6 md:grid-cols-2">
          {TRUST.map(({ icon: Icon, title, text }) => (
            <div key={title} className="flex gap-4 rounded-2xl border border-slate-200 p-6">
              <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
                <Icon className="h-5 w-5" />
              </span>
              <div>
                <h3 className="font-semibold">{title}</h3>
                <p className="mt-1 text-sm leading-6 text-slate-600">{text}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* demo */}
      <section id="demo" className="mx-auto max-w-7xl px-6 pb-20">
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-600 via-indigo-600 to-cyan-500 px-8 py-14 text-white">
          <div className="max-w-2xl">
            <h2 className="text-3xl font-bold tracking-tight">Explore the live demo</h2>
            <p className="mt-3 text-indigo-100">
              Sign in as any of four roles — Owner, Operations Manager, Sales Manager or Analyst — and see how
              each one gets a different view. The demo company and all of its data are synthetic.
            </p>
            <ul className="mt-6 grid gap-2 text-sm text-indigo-50 sm:grid-cols-2">
              {[
                "Prioritised Action Center",
                "Cited AI Copilot answers",
                "Forecasts with honest ranges",
                "Role-based views and audit log",
              ].map((x) => (
                <li key={x} className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4" /> {x}
                </li>
              ))}
            </ul>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                href="/login"
                className="inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
              >
                Open the demo <ArrowRight className="h-4 w-4" />
              </Link>
              <span className="inline-flex items-center gap-2 rounded-xl bg-white/10 px-4 py-3 text-sm">
                <ListChecks className="h-4 w-4" /> Demo logins are listed on the sign-in page
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* access / contact */}
      <section id="access" className="mx-auto max-w-7xl px-6 pb-20">
        <div className="grid gap-10 rounded-3xl border border-slate-200 bg-white p-8 sm:p-12 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700">
              <Building2 className="h-3.5 w-3.5" /> For SME manufacturers &amp; distributors
            </span>
            <h2 className="mt-4 text-3xl font-bold tracking-tight text-slate-900">
              Bring {PRODUCT} to your company
            </h2>
            <p className="mt-3 text-slate-600">
              {PRODUCT} is set up for each company privately — there is no public sign-up, so your data is
              never mixed with anyone else&apos;s. Write to us and we will create your workspace.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <a
                href={MAILTO}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-500 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-500/25 hover:opacity-95"
              >
                <Mail className="h-4 w-4" /> Request access
              </a>
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="text-sm font-medium text-indigo-700 hover:underline"
              >
                {CONTACT_EMAIL}
              </a>
            </div>
          </div>
          <ol className="grid gap-4 sm:grid-cols-2">
            {ONBOARD.map((o) => (
              <li key={o.n} className="rounded-2xl border border-slate-200 p-5">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-indigo-50 text-sm font-semibold text-indigo-700">
                  {o.n}
                </span>
                <h3 className="mt-3 font-semibold text-slate-900">{o.title}</h3>
                <p className="mt-1 text-sm leading-6 text-slate-600">{o.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* footer */}
      <footer className="border-t border-slate-200">
        <div className="mx-auto flex max-w-7xl flex-col gap-6 px-6 py-10 text-sm text-slate-500 md:flex-row md:items-start md:justify-between">
          <div className="max-w-md">
            <Wordmark />
            <p className="mt-3">{TAGLINE}</p>
            <p className="mt-2 text-xs">
              Capstone project (CSE339, group K4GC0307), School of Computer Science and Engineering, Lovely
              Professional University. Demo data is synthetic; no real company, customer or person is
              represented.
            </p>
          </div>
          <div>
            <p className="font-medium text-slate-700">Contact</p>
            <a href={`mailto:${CONTACT_EMAIL}`} className="mt-2 block text-indigo-700 hover:underline">
              {CONTACT_EMAIL}
            </a>
            <p className="mt-5 font-medium text-slate-700">Team</p>
            <p className="mt-2">Arpita Mishra — Lead, AI/ML</p>
            <p>Ajatshatru Singh — Full-Stack</p>
            <p>Dhiraj Gupta — Data Science</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
