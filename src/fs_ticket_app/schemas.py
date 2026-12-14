"""Pydantic v2 request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PriorityLiteral = Literal["low", "medium", "high"]
StatusLiteral = Literal["open", "in_progress", "resolved", "closed"]
CategoryLiteral = Literal["access", "hardware", "software", "network", "general"]


class TokenResponse(BaseModel):
    """JWT access token response returned on login."""

    access_token: str
    token_type: str = "bearer"
    role: str
    username: str


class UserOut(BaseModel):
    """Public user profile returned by /auth/me."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str


class TaskCreate(BaseModel):
    """Payload to create a new task/ticket."""

    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    category: CategoryLiteral = "general"
    priority: PriorityLiteral = "medium"

    @field_validator("title")
    @classmethod
    def validate_non_blank_title(cls, value: str) -> str:
        """Strip whitespace and reject blank titles."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title cannot be blank or whitespace-only")
        return cleaned


class TaskUpdate(BaseModel):
    """Payload for partial or full task/ticket updates."""

    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    category: CategoryLiteral | None = None
    priority: PriorityLiteral | None = None
    status: StatusLiteral | None = None

    @field_validator("title")
    @classmethod
    def validate_optional_non_blank_title(cls, value: str | None) -> str | None:
        """Strip whitespace when updating title and reject blank strings."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title cannot be blank or whitespace-only")
        return cleaned


class CommentCreate(BaseModel):
    """Payload to attach a comment to a task/ticket."""

    body: str = Field(min_length=1, max_length=1000)


class CommentOut(BaseModel):
    """Serialized comment record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    author_id: int
    body: str
    created_at: datetime


class TaskOut(BaseModel):
    """Serialized task/ticket returned by API routes."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    category: str
    priority: str
    status: str
    ai_summary: str | None = None
    owner_id: int
    created_at: datetime
    updated_at: datetime


class SummarizeRequest(BaseModel):
    """Input payload for POST /summarize."""

    task_id: int | None = None
    text: str | None = Field(default=None, max_length=4000)


class SummarizeResponse(BaseModel):
    """Structured summary produced by the LLM summarization flow or fallback."""

    summary: str
    key_action: str
    masked_input: str
    used_fallback: bool = False
    model_name: str = "mock-or-local"


class TriageRequest(BaseModel):
    """Input payload for POST /triage."""

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)


class TriageResponse(BaseModel):
    """Structured AI triage recommendation with PII masking and fallback tracking."""

    category: CategoryLiteral
    priority: PriorityLiteral
    suggested_reply: str
    confidence: float = Field(ge=0.0, le=1.0)
    masked_text: str
    used_fallback: bool = False
