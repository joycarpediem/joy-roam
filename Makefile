.PHONY: test lint format import check dev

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
