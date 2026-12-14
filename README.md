# Day 16 — Automated Testing & AI-Assisted Refactoring (FS08)

Full-Stack Ticket & Task Support Portal demonstrating the complete **Test Pyramid** (`pytest` unit/integration tests with `>= 80%` backend coverage, deterministic LLM mocking, and headless Playwright E2E tests) alongside **safe AI-assisted refactoring** and **cross-functional QA pairing**.

## Tech Stack
- **Backend:** Python 3.14, FastAPI, SQLAlchemy 2.0, SQLite, Pydantic v2, PyJWT
- **Frontend:** Accessible HTML5 / CSS3 / Vanilla JS (`role="alert"`, explicit `<label>` bindings, semantic buttons)
- **Testing:** `pytest`, `pytest-cov`, `httpx.TestClient`, Playwright (headless Chromium), `pytest-html`
- **Tooling:** `uv`, GitHub Actions CI (`.github/workflows/ci.yml`)

## Quickstart
```bash
uv sync
uv run uvicorn fs_ticket_app.main:app --reload --port 8000
```
Open `http://127.0.0.1:8000` and use the seeded demo buttons (`employee1`, `employee2`, or `agent1`).

## Running Tests & Coverage
```bash
# Unit & integration tests with coverage (>= 80% gate)
uv run pytest tests/ -v --cov=fs_ticket_app --cov-report=term-missing

# Playwright E2E suite (6 flows: 3 core + 3 QA pairing) + HTML report
uv run pytest e2e/ -v -p no:cov --html=reports/e2e-report.html --self-contained-html

# Full suite
uv run pytest -v --cov=fs_ticket_app --cov-report=term-missing
```

## Key Day 16 Deliverables
- **In-memory SQLite + Auth + Mocked LLM Tests (`tests/`):** 27 deterministic tests achieving **96% backend coverage**, covering CRUD on `/tasks`, `@pytest.mark.parametrize` validation, `401`/`403` role authorization, and mocked `/summarize` & `/triage` calls with PII scrubbing (`[REDACTED_EMAIL]`, `[REDACTED_PHONE]`) and heuristic fallback.
- **Playwright E2E Suite (`e2e/`):** 3 core E2E flows (`login -> create -> update -> close`, AI triage/summarize + role isolation, negative login & filtering) + 3 QA pairing E2E tests, verified across **3 consecutive runs**.
- **Safe AI-Assisted Refactor (`src/fs_ticket_app/triage.py`, [docs/refactor-pr.md](docs/refactor-pr.md)):** Decomposed `triage_ticket()` (92 lines / 15 branch nodes -> 17 lines / 2 branch nodes) and `summarize_ticket()` (45 -> 22 lines) into focused helpers (`mask_pii`, `_require_non_empty`, `_match_keyword`, `_parse_confidence`, `_call_llm_triage`, `_heuristic_triage`, `_call_llm_summary`) while keeping all existing tests unchanged and green.
- **Cross-Functional QA Pairing ([docs/qa-pairing-handoff.md](docs/qa-pairing-handoff.md)):** Agreed defect-report template, 5 exploratory test charters, 3 QA Playwright tests, and verified fixes for `DEF-001` (whitespace-only title `422`) and `DEF-002` (closed ticket mutation guard `409`).

## AI vs. Human Contribution & Known Limitations
- **AI Contribution:** Scaffolded initial FastAPI routes, parameterized test templates, and suggested helper extraction in `triage.py`.
- **Human Verification & Edits:** Reviewed all diffs per commit, constrained `DefaultLLMClient` to never make live external calls in tests, fixed strict-mode Playwright locators, validated AST complexity metrics before/after refactor, and verified `DEF-001`/`DEF-002` fixes against live UI and API behavior.
- **Known Limitations:** `DefaultLLMClient` uses deterministic heuristic fallback when no approved `LLM_API_KEY` gateway is wired; SQLite single-file storage is suited for local/training workloads rather than multi-writer production.
