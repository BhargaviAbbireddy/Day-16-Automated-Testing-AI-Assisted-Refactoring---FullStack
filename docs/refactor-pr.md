# Refactor PR Summary — Safe Decomposition of `src/fs_ticket_app/triage.py`

## Summary
Refactored `src/fs_ticket_app/triage.py` with AI-assisted code review to separate PII redaction, input validation, LLM JSON parsing, and heuristic fallback rules into small, single-purpose helper functions while keeping the public API (`triage_ticket`, `summarize_ticket`, `/triage`, `/summarize`) and all runtime behavior identical.

## Changes Made
1. Extracted duplicated email/phone regex substitution into `mask_pii(text: str) -> str`.
2. Extracted `_require_non_empty()` and `_parse_confidence()` validation/normalization helpers.
3. Replaced chained `if/elif` fallback branches with data-driven `CATEGORY_KEYWORDS` and `PRIORITY_KEYWORDS` tables evaluated via `_match_keyword()`.
4. Split LLM calls (`_call_llm_triage`, `_call_llm_summary`) and deterministic fallback (`_heuristic_triage`) cleanly out of `triage_ticket()` and `summarize_ticket()`.

## Complexity & Readability Impact
| Function | Before (Lines / Branches) | After (Lines / Branches) |
| :--- | :--- | :--- |
| `triage_ticket` | 92 lines / 15 branch nodes | 17 lines / 2 branch nodes |
| `summarize_ticket` | 45 lines / 5 branch nodes | 22 lines / 2 branch nodes |
| Helper functions (`7` extracted) | Inline inside monolith | 4–32 lines / 0–4 branch nodes |

## Verification
- Existing test suite (`tests/` and `e2e/`) was **not modified** during the refactor commit (`8ee8e2c`).
- All 25 backend tests (`96%` coverage) and 3 Playwright E2E flows passed identically before and after the refactor.
