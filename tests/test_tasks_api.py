"""CRUD integration and validation tests for /tasks endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import get_auth_headers


def test_health_and_frontend_routes(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    home = client.get("/")
    assert home.status_code == 200
    assert "Ticket &amp; Task Support Portal" in home.text


def test_task_crud_and_close_lifecycle(client: TestClient) -> None:
    headers = get_auth_headers(client, "employee1", "EmployeePass123!")

    create_res = client.post(
        "/tasks",
        json={
            "title": "Laptop battery drains rapidly",
            "description": "Battery drops from 100% to 10% in 30 minutes.",
            "category": "hardware",
            "priority": "high",
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    created = create_res.json()
    task_id = created["id"]
    assert created["status"] == "open"
    assert created["priority"] == "high"

    list_res = client.get("/tasks", headers=headers)
    assert list_res.status_code == 200
    assert any(item["id"] == task_id for item in list_res.json())

    get_res = client.get(f"/tasks/{task_id}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["title"] == "Laptop battery drains rapidly"

    patch_res = client.patch(
        f"/tasks/{task_id}",
        json={"status": "in_progress", "priority": "medium"},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "in_progress"
    assert patch_res.json()["priority"] == "medium"

    comment_res = client.post(
        f"/tasks/{task_id}/comments",
        json={"body": "Checked battery health diagnostics."},
        headers=headers,
    )
    assert comment_res.status_code == 201
    assert comment_res.json()["body"] == "Checked battery health diagnostics."

    close_res = client.post(f"/tasks/{task_id}/close", headers=headers)
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "closed"

    delete_res = client.delete(f"/tasks/{task_id}", headers=headers)
    assert delete_res.status_code == 204
    assert client.get(f"/tasks/{task_id}", headers=headers).status_code == 404


def test_filter_tasks_by_status_and_priority(client: TestClient) -> None:
    headers = get_auth_headers(client, "employee1", "EmployeePass123!")
    t1 = client.post(
        "/tasks",
        json={"title": "VPN timeout", "category": "network", "priority": "high"},
        headers=headers,
    ).json()
    t2 = client.post(
        "/tasks",
        json={"title": "Monitor stand request", "category": "hardware", "priority": "low"},
        headers=headers,
    ).json()
    client.post(f"/tasks/{t2['id']}/close", headers=headers)

    open_high = client.get("/tasks?status=open&priority=high", headers=headers)
    assert open_high.status_code == 200
    ids = [item["id"] for item in open_high.json()]
    assert ids == [t1["id"]]


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "", "priority": "medium", "category": "general"},
        {"title": "Valid title", "priority": "urgent", "category": "general"},
        {"title": "Valid title", "priority": "low", "category": "unknown_cat"},
    ],
)
def test_create_task_invalid_payload_returns_422(client: TestClient, payload: dict[str, str]) -> None:
    headers = get_auth_headers(client, "employee1", "EmployeePass123!")
    res = client.post("/tasks", json=payload, headers=headers)
    assert res.status_code == 422


def test_missing_task_endpoints_return_404(client: TestClient) -> None:
    headers = get_auth_headers(client, "agent1", "AgentPass123!")
    assert client.get("/tasks/9999", headers=headers).status_code == 404
    assert client.patch("/tasks/9999", json={"status": "resolved"}, headers=headers).status_code == 404
    assert client.post("/tasks/9999/close", headers=headers).status_code == 404
    assert client.delete("/tasks/9999", headers=headers).status_code == 404
    assert client.post("/tasks/9999/comments", json={"body": "hi"}, headers=headers).status_code == 404
