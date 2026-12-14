"""AI triage and summarization module (baseline pre-refactor version)."""

from __future__ import annotations

import json
import re

from fs_ticket_app.llm_client import LLMClient, LLMServiceError
from fs_ticket_app.models import ALLOWED_CATEGORIES, ALLOWED_PRIORITIES
from fs_ticket_app.schemas import SummarizeResponse, TriageResponse

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_PATTERN = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")


def triage_ticket(
    title: str,
    description: str,
    llm_client: LLMClient | None = None,
    timeout: float = 5.0,
) -> TriageResponse:
    """Classify a ticket into category, priority, and suggested reply with fallback.

    Note: Baseline implementation prior to Day 16 refactoring; combines PII masking,
    validation, LLM JSON parsing, and heuristic fallback in a single function.
    """
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Ticket title must not be empty")
    clean_title = title.strip()
    clean_desc = (description or "").strip()

    # Inline PII masking (duplicated in summarize_ticket below)
    masked_title = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", clean_title)
    masked_title = PHONE_PATTERN.sub("[REDACTED_PHONE]", masked_title)
    masked_desc = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", clean_desc)
    masked_desc = PHONE_PATTERN.sub("[REDACTED_PHONE]", masked_desc)
    combined_masked = f"{masked_title}\n{masked_desc}".strip()

    # Try calling LLM provider first if provided
    if llm_client is not None:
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
            category = str(parsed.get("category", "general")).lower().strip()
            if category not in ALLOWED_CATEGORIES:
                category = "general"
            priority = str(parsed.get("priority", "medium")).lower().strip()
            if priority not in ALLOWED_PRIORITIES:
                priority = "medium"
            reply = str(parsed.get("suggested_reply", "")).strip()
            if not reply:
                reply = "Thank you for contacting support. Our team is reviewing your request."
            conf_raw = parsed.get("confidence", 0.85)
            try:
                confidence = max(0.0, min(1.0, float(conf_raw)))
            except (TypeError, ValueError):
                confidence = 0.85
            return TriageResponse(
                category=category,  # type: ignore[arg-type]
                priority=priority,  # type: ignore[arg-type]
                suggested_reply=reply,
                confidence=round(confidence, 2),
                masked_text=combined_masked,
                used_fallback=False,
            )
        except (LLMServiceError, json.JSONDecodeError, TypeError, ValueError):
            pass

    # Fallback deterministic triage rules when LLM fails or is offline
    lowered = combined_masked.lower()
    if any(word in lowered for word in ("vpn", "wifi", "network", "dns", "outage", "internet")):
        fb_category = "network"
    elif any(word in lowered for word in ("password", "login", "sso", "access", "locked", "permission")):
        fb_category = "access"
    elif any(word in lowered for word in ("laptop", "monitor", "keyboard", "dock", "battery", "printer")):
        fb_category = "hardware"
    elif any(word in lowered for word in ("install", "bug", "crash", "error", "app", "license")):
        fb_category = "software"
    else:
        fb_category = "general"

    if any(word in lowered for word in ("urgent", "outage", "down", "blocked", "production", "cannot login")):
        fb_priority = "high"
    elif any(word in lowered for word in ("slow", "intermittent", "error", "request", "access")):
        fb_priority = "medium"
    else:
        fb_priority = "low"

    return TriageResponse(
        category=fb_category,  # type: ignore[arg-type]
        priority=fb_priority,  # type: ignore[arg-type]
        suggested_reply=(
            f"Manual triage applied for {fb_category} ({fb_priority} priority). "
            "An engineer will follow up shortly."
        ),
        confidence=0.55,
        masked_text=combined_masked,
        used_fallback=True,
    )


def summarize_ticket(
    text: str,
    llm_client: LLMClient | None = None,
    timeout: float = 5.0,
) -> SummarizeResponse:
    """Summarize a ticket description using the LLM client with safe fallback."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Input text must not be empty")
    clean_text = text.strip()
    masked = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", clean_text)
    masked = PHONE_PATTERN.sub("[REDACTED_PHONE]", masked)

    if llm_client is not None:
        try:
            raw = llm_client.generate_json(
                system_prompt=(
                    "Summarize support ticket into JSON with keys: summary, key_action, model_name."
                ),
                user_prompt=masked,
                timeout=timeout,
            )
            parsed = json.loads(raw)
            summary = str(parsed.get("summary", "")).strip()
            key_action = str(parsed.get("key_action", "")).strip()
            model_name = str(parsed.get("model_name", "llm-provider")).strip() or "llm-provider"
            if summary and key_action:
                return SummarizeResponse(
                    summary=summary,
                    key_action=key_action,
                    masked_input=masked,
                    used_fallback=False,
                    model_name=model_name,
                )
        except (LLMServiceError, json.JSONDecodeError, TypeError, ValueError):
            pass

    first_sentence = masked.split(".")[0].strip()
    snippet = first_sentence[:140] + ("..." if len(first_sentence) > 140 else "")
    return SummarizeResponse(
        summary=f"Ticket summary (manual fallback): {snippet}",
        key_action="Review ticket details and assign owner.",
        masked_input=masked,
        used_fallback=True,
        model_name="fallback-heuristic",
    )
