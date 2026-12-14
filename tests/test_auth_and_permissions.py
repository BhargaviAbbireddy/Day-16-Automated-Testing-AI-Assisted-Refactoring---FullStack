"""Authentication (401) and role/ownership authorization (403) tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import get_auth_headers


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/auth/me", None),
        ("GET", "/tasks", None),
        ("POST", "/tasks", {"title": "Unauth ticket"}),
        ("POST", "/summarize", {"text": "Test"}),
        ("POST", "/triage", {"title": "Test"}),
    ],
)
def test_unauthenticated_requests_return_401(
    client: TestClient,
    method: str,
    path: str,
    body: dict[str, str] | None,
) -> None:
    res = client.request(method, path, json=body)
    assert res.status_code == 401


def test_invalid_login_and_malformed_token_return_401(client: TestClient) -> None:
    bad_login = client.post("/token", data={"username": "employee1", "password": "wrong"})
    assert bad_login.status_code == 401

    bad_token = client.get("/auth/me", headers={"Authorization": "Bearer not-a-valid-jwt"})
    assert bad_token.status_code == 401


def test_employee_cannot_access_or_modify_other_employee_task_403(client: TestClient) -> None:
    emp1_headers = get_auth_headers(client, "employee1", "EmployeePass123!")
    emp2_headers = get_auth_headers(client, "employee2", "EmployeePass123!")

    created = client.post(
        "/tasks",
        json={"title": "Employee 1 private payroll issue", "priority": "high"},
        headers=emp1_headers,
    ).json()
    task_id = created["id"]

    # employee2 list should not expose employee1 tickets
    emp2_list = client.get("/tasks", headers=emp2_headers)
    assert emp2_list.status_code == 200
    assert all(item["id"] != task_id for item in emp2_list.json())

    # Direct access/modification attempts must return 403
    assert client.get(f"/tasks/{task_id}", headers=emp2_headers).status_code == 403
    assert client.patch(f"/tasks/{task_id}", json={"priority": "low"}, headers=emp2_headers).status_code == 403
    assert client.post(f"/tasks/{task_id}/close", headers=emp2_headers).status_code == 403
    assert client.post(f"/tasks/{task_id}/comments", json={"body": "peek"}, headers=emp2_headers).status_code == 403
    assert client.delete(f"/tasks/{task_id}", headers=emp2_headers).status_code == 403


def test_agent_can_view_and_close_any_employee_ticket(client: TestClient) -> None:
    emp1_headers = get_auth_headers(client, "employee1", "EmployeePass123!")
    agent_headers = get_auth_headers(client, "agent1", "AgentPass123!")

    me_res = client.get("/auth/me", headers=agent_headers)
    assert me_res.status_code == 200
    assert me_res.json()["role"] == "agent"

    created = client.post(
        "/tasks",
        json={"title": "Cannot reach internal Git server", "category": "network"},
        headers=emp1_headers,
    ).json()

    agent_close = client.post(f"/tasks/{created['id']}/close", headers=agent_headers)
    assert agent_close.status_code == 200
    assert agent_close.json()["status"] == "closed"
