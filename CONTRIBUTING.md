# Contributing

## Start of every session
Follow the session start ritual in `CLAUDE.md` / `AGENTS.md`: read `docs/memory/HANDOFF.md`, the tail of
`PROGRESS_LOG.md` and `TASKS.md`, run `git status` and `git log -10`, then `source scripts/env.sh`.

## Commits
- Conventional commit subject (`feat(api): ...`, `fix(ml): ...`, `docs: ...`, `chore: ...`).
- Every commit carries trailers that tie it to a work package and department (ownership lives here, not in git authorship):
  ```
  WP: WP-043
  Dept: fullstack          # lead | ai-ml | fullstack | data-science
  Owner: Ajatshatru Singh
  ```
- Never fake git authorship. Never commit secrets: `.env*`, tokens, keys, connection strings. The pre-commit hook
  (`.githooks/pre-commit`) runs `scripts/secret_scan.py`; CI also runs gitleaks over the full history.
- `scripts/checkpoint.sh "<msg>" WP-0xx <dept> "<Owner>"` formats, tests, scans, commits, pushes and makes a bundle backup.

## Checks before pushing
```bash
python -m ruff check apps/api tests scripts data ml copilot && python -m ruff format --check apps/api tests scripts data ml copilot
python -m pytest -q                      # needs DATABASE_URL_TEST(_LOCAL) for DB tests
cd apps/web && npx tsc --noEmit && npx eslint . && npx vitest run && npx next build
cd apps/web && npx playwright test       # E2E against the live deployment
```

## Rules that matter for a graded project
- Only report metrics produced by committed scripts into `results/`; label synthetic data as synthetic.
- Every citation must be verified; never invent interviews, pilots or signatures.
- Record decisions as ADRs in `docs/memory/DECISIONS.md`; append to `PROGRESS_LOG.md` after meaningful steps.
