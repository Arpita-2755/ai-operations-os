# Security policy

## Reporting a vulnerability
This is a university capstone project. Please report suspected vulnerabilities privately to the team lead through the
GitHub repository owner's profile (do not open a public issue). Include steps to reproduce. We aim to respond within 7 days.

## Demo credentials
The demo logins shown on the login page and in the README (`*@demo.aiops-demo.com`, `*@second.aiops-demo.com`, password
`Demo@2026!`) are **intentionally public** and give access only to **synthetic** demo tenants. They are not secrets.

## What is protected and how
| Area | Control |
|---|---|
| Tenant isolation | `tenant_id` on every business table + PostgreSQL row-level security (`FORCE`), queries run as the non-bypass role `aiops_app` with a transaction-local tenant id taken from the signed JWT; automated cross-tenant penetration tests in `tests/api/test_tenant_isolation.py` |
| Authentication | argon2id password hashing, 15-minute JWT access tokens, rotating hashed refresh tokens, uniform login errors |
| Authorisation | role permission matrix (`apps/api/app/rbac.py`) enforced on every endpoint and every copilot tool |
| Audit | append-only `audit_log` (database trigger blocks UPDATE/DELETE) for logins, uploads, decisions, user changes |
| API hardening | strict CORS (exact origins), rate limiting, security headers, request IDs, input validation (Pydantic/zod), upload size/type/magic-byte checks |
| LLM safety | read-only tool allowlist, server-side tenant context, refusal guardrails, prompt-injection passage withholding |
| Secrets | never in git; local file outside the repo, platform secret stores in production; secret scanning in pre-commit and CI |
| Supply chain | bandit, pip-audit and npm audit in CI |

## Known limitations
- Rate limits are per serverless instance (in-memory).
- Access tokens are stored in browser localStorage (cross-origin API); short lifetime mitigates theft impact.
- Free-tier hosting; no WAF.
