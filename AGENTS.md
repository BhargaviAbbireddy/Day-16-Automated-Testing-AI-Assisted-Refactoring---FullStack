# AGENTS.md — Day 16 (FS08: Automated Testing & AI-Assisted Refactoring)

## Stack
- Python 3.14, uv, FastAPI, SQLAlchemy 2.0, SQLite, Pydantic, PyJWT
- Accessible Frontend (HTML5 / CSS3 / Vanilla ES Modules served by FastAPI)
- Testing: pytest, pytest-cov, httpx TestClient, Playwright (Chromium headless), pytest-html

## Commands
- Run unit & integration tests with coverage:
  `uv run pytest tests/ --cov=fs_ticket_app --cov-report=term-missing`
- Run Playwright E2E tests (3 flows):
  `uv run pytest e2e/ -v`
- Run full suite:
  `uv run pytest -v --cov=fs_ticket_app --cov-report=term-missing`
- Start app locally:
  `uv run uvicorn fs_ticket_app.main:app --reload --port 8000`

## Conventions
- Keep functions small, single-purpose, typed, and well-documented.
- Never hardcode secrets or call external LLM APIs during automated tests (always mock LLM providers).
- Enforce authorization checks (`401` unauthenticated, `403` forbidden) in backend dependencies, never only in UI.
- Refactoring rule: tests must be green before and after every refactor; preserve public API contracts and behavior.
- Review `git diff` before committing; keep changes scoped to the active step.
