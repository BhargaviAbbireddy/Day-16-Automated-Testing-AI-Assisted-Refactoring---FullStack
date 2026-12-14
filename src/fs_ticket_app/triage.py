"""AI triage and summarization module refactored into focused, testable helpers."""

from __future__ import annotations

import json
import re

from fs_ticket_app.llm_client import LLMClient, LLMServiceError
from fs_ticket_app.models import ALLOWED_CATEGORIES, ALLOWED_PRIORITIES
from fs_ticket_app.schemas import SummarizeResponse, TriageResponse

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_PATTERN = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")

CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("network", ("vpn", "wifi", "network", "dns", "outage", "internet")),
    ("access", ("password", "login", "sso", "access", "locked", "permission")),
    ("hardware", ("laptop", "monitor", "keyboard", "dock", "battery", "printer")),
    ("software", ("install", "bug", "crash", "error", "app", "license")),
)

PRIORITY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("high", ("urgent", "outage", "down", "blocked", "production", "cannot login")),
    ("medium", ("slow", "intermittent", "error", "request", "access")),
)

DEFAULT_TRIAGE_REPLY = "Thank you for contacting support. Our team is reviewing your request."


def mask_pii(text: str) -> str:
    """Redact email addresses and phone numbers before sending text to an LLM."""
    masked = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
    return PHONE_PATTERN.sub("[REDACTED_PHONE]", masked)


def _require_non_empty(value: str, error_message: str) -> str:
    """Validate and strip required text input."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(error_message)
    return value.strip()


def _match_keyword(lowered_text: str, rules: tuple[tuple[str, tuple[str, ...]], ...], default: str) -> str:
    """Return the first label whose keywords appear in the lowered text."""
    for label, keywords in rules:
        if any(word in lowered_text for word in keywords):
            return label
    return default


def _parse_confidence(raw_value: object, default: float = 0.85) -> float:
    """Clamp model confidence into [0.0, 1.0] rounded to two decimals."""
    try:
        parsed = float(raw_value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        parsed = default
    return round(max(0.0, min(1.0, parsed)), 2)


def _call_llm_triage(combined_masked: str, llm_client: LLMClient, timeout: float) -> TriageResponse | None:
    """Query the LLM client for structured triage or return None on provider failure."""
    try:
        raw = llm_client.generate_json(
            system_prompt=(
                "Classify support ticket into JSON with keys: "
                "category (access|hardware|software|network|general), "
                "priority (low|medium|high), suggested_reply, confidence."
            ),
            user_prompt=combined_masked,
            timeout=timeout,
        )
        parsed = json.loads(raw)
    except (LLMServiceError, json.JSONDecodeError, TypeError, ValueError):
        return None

    category = str(parsed.get("category", "general")).lower().strip()
    if category not in ALLOWED_CATEGORIES:
        category = "general"
    priority = str(parsed.get("priority", "medium")).lower().strip()
    if priority not in ALLOWED_PRIORITIES:
        priority = "medium"
    reply = str(parsed.get("suggested_reply", "")).strip() or DEFAULT_TRIAGE_REPLY

    return TriageResponse(
        category=category,  # type: ignore[arg-type]
        priority=priority,  # type: ignore[arg-type]
        suggested_reply=reply,
        confidence=_parse_confidence(parsed.get("confidence", 0.85)),
        masked_text=combined_masked,
        used_fallback=False,
    )


def _heuristic_triage(combined_masked: str) -> TriageResponse:
    """Apply deterministic keyword-based triage when LLM output is unavailable."""
    lowered = combined_masked.lower()
    category = _match_keyword(lowered, CATEGORY_KEYWORDS, default="general")
    priority = _match_keyword(lowered, PRIORITY_KEYWORDS, default="low")
    return TriageResponse(
        category=category,  # type: ignore[arg-type]
        priority=priority,  # type: ignore[arg-type]
        suggested_reply=(
            f"Manual triage applied for {category} ({priority} priority). "
            "An engineer will follow up shortly."
        ),
        confidence=0.55,
        masked_text=combined_masked,
        used_fallback=True,
    )


def triage_ticket(
    title: str,
    description: str,
    llm_client: LLMClient | None = None,
    timeout: float = 5.0,
) -> TriageResponse:
    """Classify a ticket into category, priority, and suggested reply with fallback."""
    clean_title = _require_non_empty(title, "Ticket title must not be empty")
    clean_desc = (description or "").strip()
    combined_masked = mask_pii(f"{clean_title}\n{clean_desc}".strip())

    if llm_client is not None:
        llm_result = _call_llm_triage(combined_masked, llm_client, timeout)
        if llm_result is not None:
            return llm_result

    return _heuristic_triage(combined_masked)


def _call_llm_summary(masked: str, llm_client: LLMClient, timeout: float) -> SummarizeResponse | None:
    """Query the LLM client for a structured ticket summary or return None on failure."""
    try:
        raw = llm_client.generate_json(
            system_prompt="Summarize support ticket into JSON with keys: summary, key_action, model_name.",
            user_prompt=masked,
            timeout=timeout,
        )
        parsed = json.loads(raw)
    except (LLMServiceError, json.JSONDecodeError, TypeError, ValueError):
        return None

    summary = str(parsed.get("summary", "")).strip()
    key_action = str(parsed.get("key_action", "")).strip()
    if not summary or not key_action:
        return None
    model_name = str(parsed.get("model_name", "llm-provider")).strip() or "llm-provider"

    return SummarizeResponse(
        summary=summary,
        key_action=key_action,
        masked_input=masked,
        used_fallback=False,
        model_name=model_name,
    )


def summarize_ticket(
    text: str,
    llm_client: LLMClient | None = None,
    timeout: float = 5.0,
) -> SummarizeResponse:
    """Summarize a ticket description using the LLM client with safe fallback."""
    masked = mask_pii(_require_non_empty(text, "Input text must not be empty"))

    if llm_client is not None:
        llm_result = _call_llm_summary(masked, llm_client, timeout)
        if llm_result is not None:
            return llm_result

    first_sentence = masked.split(".")[0].strip()
    snippet = first_sentence[:140] + ("..." if len(first_sentence) > 140 else "")
    return SummarizeResponse(
        summary=f"Ticket summary (manual fallback): {snippet}",
        key_action="Review ticket details and assign owner.",
        masked_input=masked,
        used_fallback=True,
        model_name="fallback-heuristic",
    )
