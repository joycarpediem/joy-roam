.PHONY: test lint format import check dev serve frontend-dev frontend-build

test:
	python -m pytest tests/ -v

lint:
	ruff check src/ tests/

format:
	ruff format src/ tests/

import:
	python scripts/import_roam.py --source mds/

check: lint test

dev: test lint

serve:
	uvicorn src.api.app:app --reload --port 8000

frontend-dev:
	cd frontend && npm run dev

frontend-build:
	cd frontend && npm run build
