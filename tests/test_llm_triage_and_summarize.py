"""Unit and integration tests for AI triage and /summarize with mocked LLM calls."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from fs_ticket_app.llm_client import DefaultLLMClient, LLMServiceError, get_llm_client
from fs_ticket_app.main import app
from fs_ticket_app.triage import summarize_ticket, triage_ticket
from tests.conftest import FakeLLMClient, get_auth_headers


def test_summarize_endpoint_mocks_llm_and_masks_pii(client: TestClient) -> None:
    headers = get_auth_headers(client, "employee1", "EmployeePass123!")
    task = client.post(
        "/tasks",
        json={
            "title": "SSO login locked for alice@company.com",
            "description": "User called from 415-555-0199 reporting repeated 403 errors.",
            "category": "access",
            "priority": "high",
        },
        headers=headers,
    ).json()

    fake_llm = FakeLLMClient(
        response_json=json.dumps(
            {
                "summary": "User account locked out of SSO with repeated 403 failures.",
                "key_action": "Reset MFA binding and verify role assignment.",
                "model_name": "mock-gpt-4o-mini",
            }
        )
    )
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    try:
        res = client.post("/summarize", json={"task_id": task["id"]}, headers=headers)
    finally:
        app.dependency_overrides.pop(get_llm_client, None)

    assert res.status_code == 200
    body = res.json()
    assert body["used_fallback"] is False
    assert body["model_name"] == "mock-gpt-4o-mini"
    assert "[REDACTED_EMAIL]" in body["masked_input"]
    assert "[REDACTED_PHONE]" in body["masked_input"]
    assert "alice@company.com" not in fake_llm.calls[0]["user_prompt"]
    assert "415-555-0199" not in fake_llm.calls[0]["user_prompt"]

    # Confirm summary was persisted onto the ticket
    fetched = client.get(f"/tasks/{task['id']}", headers=headers).json()
    assert fetched["ai_summary"] == body["summary"]


def test_summarize_endpoint_falls_back_gracefully_on_llm_error(client: TestClient) -> None:
    headers = get_auth_headers(client, "employee1", "EmployeePass123!")
    failing_llm = FakeLLMClient(fail=True)
    app.dependency_overrides[get_llm_client] = lambda: failing_llm
    try:
        res = client.post(
            "/summarize",
            json={"text": "VPN disconnects every morning for bob@example.org."},
            headers=headers,
        )
    finally:
        app.dependency_overrides.pop(get_llm_client, None)

    assert res.status_code == 200
    body = res.json()
    assert body["used_fallback"] is True
    assert body["model_name"] == "fallback-heuristic"
    assert "[REDACTED_EMAIL]" in body["masked_input"]


def test_summarize_validation_and_authorization(client: TestClient) -> None:
    emp1_headers = get_auth_headers(client, "employee1", "EmployeePass123!")
    emp2_headers = get_auth_headers(client, "employee2", "EmployeePass123!")

    assert client.post("/summarize", json={}, headers=emp1_headers).status_code == 422
    assert client.post("/summarize", json={"task_id": 9999}, headers=emp1_headers).status_code == 404

    task = client.post("/tasks", json={"title": "Private note"}, headers=emp1_headers).json()
    assert client.post("/summarize", json={"task_id": task["id"]}, headers=emp2_headers).status_code == 403


def test_triage_endpoint_with_mocked_llm_and_malformed_json_fallback(client: TestClient) -> None:
    headers = get_auth_headers(client, "agent1", "AgentPass123!")
    fake_llm = FakeLLMClient(
        response_json=json.dumps(
            {
                "category": "network",
                "priority": "high",
                "suggested_reply": "Restart the VPN tunnel and check DNS.",
                "confidence": 0.94,
            }
        )
    )
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    try:
        res = client.post(
            "/triage",
            json={"title": "VPN outage", "description": "Contact me at ops@acme.io"},
            headers=headers,
        )
    finally:
        app.dependency_overrides.pop(get_llm_client, None)

    assert res.status_code == 200
    assert res.json()["category"] == "network"
    assert res.json()["priority"] == "high"
    assert res.json()["used_fallback"] is False
    assert "[REDACTED_EMAIL]" in res.json()["masked_text"]

    # Invalid JSON from LLM must cleanly degrade to heuristic fallback
    bad_json_llm = FakeLLMClient(response_json="not-json-at-all")
    app.dependency_overrides[get_llm_client] = lambda: bad_json_llm
    try:
        fb_res = client.post(
            "/triage",
            json={"title": "Urgent VPN outage", "description": "Cannot reach intranet"},
            headers=headers,
        )
    finally:
        app.dependency_overrides.pop(get_llm_client, None)

    assert fb_res.status_code == 200
    assert fb_res.json()["used_fallback"] is True
    assert fb_res.json()["category"] == "network"
    assert fb_res.json()["priority"] == "high"


@pytest.mark.parametrize(
    ("title", "description", "expected_cat", "expected_prio"),
    [
        ("VPN outage in Mumbai", "Internet down and blocked", "network", "high"),
        ("Password locked", "User cannot login to SSO", "access", "high"),
        ("Monitor flickering", "External display intermittent", "hardware", "medium"),
        ("Install IDE license", "Need license renewal", "software", "low"),
        ("Desk relocation", "Moving floors next week", "general", "low"),
    ],
)
def test_triage_heuristic_fallback_parametrized(
    title: str,
    description: str,
    expected_cat: str,
    expected_prio: str,
) -> None:
    result = triage_ticket(title=title, description=description, llm_client=None)
    assert result.used_fallback is True
    assert result.category == expected_cat
    assert result.priority == expected_prio
    assert 0.0 <= result.confidence <= 1.0


def test_triage_and_summarize_reject_blank_input_and_default_client_offline() -> None:
    with pytest.raises(ValueError, match="empty"):
        triage_ticket(title="   ", description="ignored")
    with pytest.raises(ValueError, match="empty"):
        summarize_ticket(text="   ")

    default_client = DefaultLLMClient(api_key=None)
    with pytest.raises(LLMServiceError):
        default_client.generate_json("sys", "user")
