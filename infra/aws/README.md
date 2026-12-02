# AWS deployment mapping (DOCUMENTED, NOT APPLIED)

The proposal names AWS. The capstone runs on free tiers (Vercel + Neon + Groq; see `docs/architecture/DEPLOYMENT_MAP.md`)
because AWS production services are billable. The system is containerised and configured only through environment
variables, so moving to AWS is a configuration change. **No AWS resource was created and `terraform apply` was never run.**

| Current (free) | AWS equivalent | Notes |
|---|---|---|
| Vercel (Next.js) | AWS Amplify Hosting, or S3 + CloudFront | SSR/static hosting and CDN |
| Vercel Python function (FastAPI) | ECS Fargate service behind an ALB, or App Runner | image `infra/Dockerfile.api`, port 7860, `/health` check |
| Neon Postgres + pgvector + RLS | Amazon RDS for PostgreSQL (pgvector extension available) | same Alembic migrations, RLS policies and `aiops_app` role |
| Postgres `bytea` documents | Amazon S3 private bucket (SSE-KMS) | storage abstraction; presigned download URLs |
| Vercel / GitHub encrypted env vars | AWS Secrets Manager or SSM Parameter Store | injected as task environment variables |
| JSON logs + `/metrics` | CloudWatch Logs + CloudWatch metrics or Amazon Managed Prometheus | logs already carry request IDs |
| GitHub Actions `ml-batch` | EventBridge schedule -> ECS scheduled task | runs `python -m ml.score --tenant all` |
| Groq LLM (OpenAI-compatible) | Amazon Bedrock, or keep Groq | provider switch is env-only |

`terraform/` is an illustrative skeleton for next semester; it has never been planned or applied.
