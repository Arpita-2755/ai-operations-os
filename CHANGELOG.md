# Changelog

All notable changes, newest first. Versions are git tags; dates are commit dates. Format loosely follows
[Keep a Changelog](https://keepachangelog.com/).

## [Unreleased] — towards v0.4 / v0.5 / v1.0-submission
### Added
- Copilot: 9-tool read-only allowlist, LLM orchestrator (Groq, OpenAI-compatible) with guardrails and a deterministic
  fallback; RAG over a synthetic PDF corpus (fastembed + pgvector hybrid retrieval with RRF); invoice/PO/agreement field
  extraction (rules + LLM); prompt-injection passage withholding.
- APIs and pages: documents, copilot chat (tool trace, citations, feedback), data-hub upload wizard with DQ report.
- Evaluation: copilot golden set + untouched held-out paraphrase set (LLM and fallback modes), RAG hit@k/MRR, extraction
  accuracy, business-impact simulation (labelled SIMULATION), model cards + registry, PSI drift check, load smoke test,
  forecasting check on the public UCI Online Retail II dataset (CC BY 4.0).
- Playwright E2E suite against the live deployment with evidence screenshots and video.
- Infra: Dockerfile, docker-compose, Render blueprint, documented (unapplied) AWS mapping + Terraform skeleton, Makefile.
- Docs: rendered diagrams (architecture, deployment, ER, DFDs, use case, sequences, Gantt), traceability matrix,
  deployment map, OpenAPI export, verified bibliography, report generator, presentation, discovery kit, LICENSE (MIT).
### Fixed
- Copilot page crash (React effect returning a Promise); serverless read-only model cache causing keyword-only retrieval.
- Drill-down `ORDER BY` alias error and missing CORS headers on 500 responses; partial-week artefacts in trends.
- Stockout risk counted late deliveries as available from day 0 (found by backtest) — replaced by two-phase risk.
### Changed
- Calibrated probabilities clipped to [0.01, 0.99]; idempotent natural-key loads for sales and purchase orders.

## [v0.3-ml] — 2026-12-03
- Forecasting (naive, seasonal naive, moving average, ETS vs LightGBM with conformal intervals), stockout risk engine,
  churn and supplier-delay classifiers (time-aware splits, isotonic calibration, SHAP), anomaly detection; production
  scoring into an explainable prediction store and Action Center; intelligence APIs and web pages; weekly ML batch workflow.

## [v0.2-data] — 2026-12-03
- Seeded synthetic SME-distributor generator with labelled churn, stockouts, supplier delays and anomalies.
- Ingestion pipeline (schema detection, mapping, cleaning, validation, data-quality score, RLS bulk loader) and the
  messy CSV/Excel evaluation.

## [v0.1-skeleton] — 2026-12-03
- FastAPI with JWT auth, RBAC, PostgreSQL row-level security (non-bypass role), append-only audit log, health/metrics;
  cross-tenant penetration tests; Next.js shell with login and KPI dashboard; both deployed to Vercel; CI/CD.

## [v0.0-bootstrap] — 2026-12-03
- Repository, project memory system (CLAUDE.md, AGENTS.md, docs/memory), ADRs, WP backlog and GitHub issues, scripts
  (env, secret scan, autosave, checkpoint), CI skeleton.
