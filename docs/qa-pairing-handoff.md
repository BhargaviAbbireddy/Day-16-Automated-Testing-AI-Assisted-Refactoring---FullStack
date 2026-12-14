# Cross-Functional QA Pairing Handoff Artifact (Day 16 — FS08)

**Full-Stack Track Owner:** Bhargavi Abbireddy  
**QA Pairing Track Role:** Exploratory & E2E Quality Partner (paired session on `fs-ticket-app`)  

---

## 1. Agreed Defect-Report Format

Every defect raised during pairing uses this shared schema before triage:

| Field | Description |
| :--- | :--- |
| **Defect ID** | Sequential tag (`DEF-001`, `DEF-002`, ...) |
| **Charter Ref** | Exploratory charter that uncovered the defect |
| **Severity** | Critical / High / Medium / Low |
| **Environment** | Commit SHA, Python 3.14, Chromium headless, local SQLite |
| **Preconditions** | Auth role and seed state |
| **Steps to Reproduce** | Numbered deterministic reproduction steps |
| **Expected vs Actual** | HTTP status / UI state expected vs observed |
| **Regression Test** | Linked pytest/Playwright test added with the fix |

---

## 2. Five Exploratory Test Charters

1. **Charter 1 — Role & Ownership Boundaries (`401`/`403`)**: Probe whether `employee2` can inspect, update, summarize, or close tickets created by `employee1` via direct API calls or browser session replay.
2. **Charter 2 — Input Validation & Whitespace Boundaries**: Submit empty strings, whitespace-only titles (`"   "`), oversized strings, and unsupported categories/priorities across `/tasks` and the Create Ticket form.
3. **Charter 3 — Ticket Lifecycle & Terminal State Integrity**: Transition tickets through `open -> in_progress -> closed` and attempt post-close mutations via `PATCH /tasks/{id}` and disabled UI buttons.
4. **Charter 4 — AI Triage/Summarize Fallback & PII Scrubbing**: Trigger `/triage` and `/summarize` with embedded emails/phone numbers while the LLM provider is unavailable (`LLMServiceError`) or returns malformed JSON.
5. **Charter 5 — Accessibility, Keyboard Navigation & Mobile Viewport**: Navigate login, ticket creation, and filtering at `390x844` mobile viewport and inspect ARIA roles (`role="alert"`, `<label>` associations) without horizontal overflow.

---

## 3. Defects Found & Fixed During Pairing

### DEF-001 — Whitespace-only ticket titles accepted (`POST /tasks` & UI form)
- **Charter Ref:** Charter 2 (Input Validation & Whitespace Boundaries)
- **Severity:** Medium
- **Steps to Reproduce:** Log in as `employee1`, submit `POST /tasks` with `{"title": "   ", "priority": "medium"}` or enter spaces into the Ticket Title box and click `Create Ticket`.
- **Expected vs Actual:** Expected HTTP `422` and a visible `role="alert"` error message; actual returned `201 Created` with a blank ticket card.
- **Resolution & Regression Tests:** Added `@field_validator("title")` on `TaskCreate`/`TaskUpdate` in `src/fs_ticket_app/schemas.py` and frontend `.trim()` guard in `app.js`. Verified by `tests/test_qa_regressions.py::test_def_001_reject_whitespace_only_title_on_create_and_update` and `e2e/test_qa_pairing_e2e.py::test_qa_pairing_1_whitespace_title_rejected_with_accessible_alert`.

### DEF-002 — Closed tickets could be reopened/mutated via `PATCH /tasks/{id}`
- **Charter Ref:** Charter 3 (Ticket Lifecycle & Terminal State Integrity)
- **Severity:** High
- **Steps to Reproduce:** Create a ticket, call `POST /tasks/{id}/close`, then send `PATCH /tasks/{id}` with `{"status": "open"}`.
- **Expected vs Actual:** Expected HTTP `409 Conflict` rejecting updates to terminal closed tickets; actual returned `200 OK` and reopened the ticket.
- **Resolution & Regression Tests:** Enforced `if task.status == "closed": raise HTTPException(409)` in `src/fs_ticket_app/main.py`. Verified by `tests/test_qa_regressions.py::test_def_002_reject_modifying_closed_ticket_with_409` and `e2e/test_qa_pairing_e2e.py::test_qa_pairing_2_closed_ticket_controls_remain_disabled`.

---

## 4. Five-Line Cross-Disciplinary Reflection

1. Pairing with QA showed me that engineers naturally test happy-path schemas while QA probes boundary inputs like whitespace-only titles and terminal-state regressions.
2. Watching exploratory charters run against our live portal highlighted how missing `aria-label` precision or missing `409` state guards turn minor assumptions into user-facing bugs.
3. Agreeing on a concise defect template with exact reproduction steps and HTTP payloads eliminated back-and-forth guesswork before writing the fix.
4. Writing regression unit and Playwright tests side-by-side ensured every resolved defect stayed permanently covered in CI.
5. **Concrete handoff improvement:** Before marking any feature PR ready for QA, developers will attach a 3-bullet boundary & state-transition checklist (including `401`/`403`/`409`/`422` cases) and pre-verified `get_by_role` / `get_by_label` UI locators.
