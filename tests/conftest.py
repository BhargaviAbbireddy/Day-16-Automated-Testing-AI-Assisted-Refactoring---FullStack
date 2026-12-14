"""Shared pytest fixtures using an in-memory SQLite database and TestClient."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from fs_ticket_app.auth import seed_demo_users
from fs_ticket_app.database import Base, get_db
from fs_ticket_app.llm_client import LLMServiceError
from fs_ticket_app.main import app


class FakeLLMClient:
    """Deterministic test double replacing live LLM API calls."""

    def __init__(self, response_json: str | None = None, fail: bool = False) -> None:
        self.response_json = response_json
        self.fail = fail
        self.calls: list[dict[str, str]] = []

    def generate_json(self, system_prompt: str, user_prompt: str, timeout: float = 5.0) -> str:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "timeout": str(timeout),
            }
        )
        if self.fail:
            raise LLMServiceError("Simulated LLM outage for deterministic test")
        assert self.response_json is not None
        return self.response_json


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide an isolated in-memory SQLite session per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    seed_demo_users(session)
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the in-memory SQLite session."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def get_auth_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    """Authenticate a test user via /token and return Bearer auth headers."""
    response = client.post(
        "/token",
        data={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
