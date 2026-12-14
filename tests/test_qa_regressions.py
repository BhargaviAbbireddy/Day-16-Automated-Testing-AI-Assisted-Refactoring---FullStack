"""Regression tests for defects uncovered during cross-functional QA pairing."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import get_auth_headers


def test_def_001_reject_whitespace_only_title_on_create_and_update(client: TestClient) -> None:
    """DEF-001: Whitespace-only titles must return 422 instead of creating blank tickets."""
    headers = get_auth_headers(client, "employee1", "EmployeePass123!")

    create_blank = client.post(
        "/tasks",
        json={"title": "   \t  ", "priority": "medium"},
        headers=headers,
    )
    assert create_blank.status_code == 422

    created = client.post(
        "/tasks",
        json={"title": "  Valid trimmed title  ", "priority": "low"},
        headers=headers,
    )
    assert created.status_code == 201
    assert created.json()["title"] == "Valid trimmed title"

    update_blank = client.patch(
        f"/tasks/{created.json()['id']}",
        json={"title": "   "},
        headers=headers,
    )
    assert update_blank.status_code == 422


def test_def_002_reject_modifying_closed_ticket_with_409(client: TestClient) -> None:
    """DEF-002: Once closed, a ticket cannot be mutated or reopened via PATCH."""
    headers = get_auth_headers(client, "employee1", "EmployeePass123!")
    created = client.post(
        "/tasks",
        json={"title": "Printer offline on 3rd floor", "category": "hardware"},
        headers=headers,
    ).json()

    closed = client.post(f"/tasks/{created['id']}/close", headers=headers)
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"

    patch_closed = client.patch(
        f"/tasks/{created['id']}",
        json={"status": "open", "priority": "high"},
        headers=headers,
    )
    assert patch_closed.status_code == 409
    assert "Closed tickets cannot be modified" in patch_closed.json()["detail"]
