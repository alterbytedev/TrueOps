# ─────────────────────────────────────────────────────────────────────────────
# Streamlit Gatekeeper — Makefile
# Common developer commands. Run `make help` to see all targets.
# ─────────────────────────────────────────────────────────────────────────────

.DEFAULT_GOAL := help
PYTHON        := python3

.PHONY: help install install-dev run test lint format type-check migrate admin clean

help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ── Dependencies ──────────────────────────────────────────────────────────────

install: ## Install production dependencies
	pip install -r requirements.txt

install-dev: ## Install development + testing dependencies
	pip install -r requirements-dev.txt

# ── Running the app ───────────────────────────────────────────────────────────

run: ## Start Flask + Streamlit in development mode
	$(PYTHON) run.py

run-prod: ## Start with Gunicorn + Streamlit (production wiring, expects Nginx)
	$(PYTHON) run.py --prod

# ── Database ─────────────────────────────────────────────────────────────────

migrate: ## Apply database migrations (flask db upgrade)
	flask db upgrade

migrate-init: ## Initialize Alembic migrations folder (run once per project)
	flask db init

migrate-create: ## Create a new migration (set MSG="description")
	flask db migrate -m "$(MSG)"

# ── Testing ───────────────────────────────────────────────────────────────────

test: ## Run all tests with coverage
	pytest

test-fast: ## Run tests without coverage (faster)
	pytest --no-cov

test-unit: ## Run only unit tests
	pytest tests/unit/

test-integration: ## Run only integration tests
	pytest tests/integration/

# ── Code quality ─────────────────────────────────────────────────────────────

lint: ## Check code style and errors with Ruff
	ruff check .

lint-fix: ## Auto-fix lint issues with Ruff
	ruff check --fix .

format: ## Format code with Ruff
	ruff format .

format-check: ## Check formatting without making changes
	ruff format --check .

type-check: ## Run mypy type checking
	mypy app_db flask_app lib

check: lint format-check type-check ## Run all quality checks (no auto-fix)

# ── Utilities ─────────────────────────────────────────────────────────────────

admin: ## Create an admin user (USERNAME= EMAIL= PASSWORD= required)
	$(PYTHON) scripts/manage_admin.py create $(USERNAME) $(EMAIL) $(PASSWORD)

list-users: ## List all users
	$(PYTHON) scripts/manage_admin.py list

kill-ports: ## Free Flask/Streamlit ports (Linux/macOS)
	$(PYTHON) scripts/kill_ports.py

hooks: ## Install pre-commit git hooks
	pre-commit install

clean: ## Remove Python caches and build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; true
	find . -type f -name "*.pyc" -delete 2>/dev/null; true
	rm -rf .coverage htmlcov/ .mypy_cache/ .ruff_cache/
