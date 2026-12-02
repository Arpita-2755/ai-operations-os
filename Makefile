# Requires: `source scripts/env.sh` (portable tools + credentials). On Windows run in Git Bash.
.PHONY: dev api web test test-api test-web lint seed reset-demo reproduce evaluate score e2e load deploy verify report checkpoint

api:
	cd apps/api && python -m uvicorn app.main:app --reload --port 7860
web:
	cd apps/web && npm run dev
dev:
	$(MAKE) -j2 api web
lint:
	python -m ruff check apps/api tests scripts data ml copilot && cd apps/web && npx eslint . && npx tsc --noEmit
test-api:
	python -m pytest -q --cov
test-web:
	cd apps/web && npx vitest run
test: test-api test-web
seed:
	python -m data.generator && python -m data.generator.documents && python scripts/seed/load_demo.py && python scripts/seed/load_documents.py && python -m ml.score --tenant all
reset-demo:
	python scripts/seed/load_demo.py --reset && python scripts/seed/load_documents.py --reset && python -m ml.score --tenant all
reproduce:
	python -m data.generator && python -m data.generator.messy && python -m data.generator.documents && python -m ml.evaluate && python -m ml.simulation && python -m ml.registry && python -m copilot.eval.run_eval --modes fallback
evaluate:
	python -m ml.evaluate && python -m copilot.eval.run_eval
score:
	python -m ml.score --tenant all
e2e:
	cd apps/web && npx playwright test
load:
	python tests/load/load_smoke.py
deploy:
	bash scripts/deploy.sh
verify:
	bash scripts/verify_deploy.sh
report:
	python docs/report/build_report.py
checkpoint:
	bash scripts/checkpoint.sh "chore: checkpoint" WP-004 lead "Arpita Mishra"
