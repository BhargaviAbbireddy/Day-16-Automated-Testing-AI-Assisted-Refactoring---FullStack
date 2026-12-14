"""Authentication, password hashing, and JWT authorization helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from fs_ticket_app.config import settings
from fs_ticket_app.database import get_db
from fs_ticket_app.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/token")


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_hex.encode("utf-8"),
        100_000,
    ).hex()
    return f"{salt_hex}${digest}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored salt$digest hash."""
    if "$" not in stored_hash:
        return False
    salt_hex, expected_digest = stored_hash.split("$", maxsplit=1)
    candidate_hash = hash_password(plain_password, salt=salt_hex)
    _, candidate_digest = candidate_hash.split("$", maxsplit=1)
    return hmac.compare_digest(candidate_digest, expected_digest)


def create_access_token(username: str, role: str) -> str:
    """Generate a signed HS256 JWT access token."""
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": username, "role": role, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict[str, object]:
    """Decode and validate a JWT access token or raise HTTP 401."""
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the currently authenticated user from the Bearer JWT."""
    payload = decode_access_token(token)
    username = payload.get("sub")
    if not isinstance(username, str) or not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim",
        )
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists",
        )
    return user


def ensure_task_access(user: User, owner_id: int) -> None:
    """Allow support agents full access; restrict employees to their own tasks."""
    if user.role == "agent":
        return
    if owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this ticket",
        )


def seed_demo_users(db: Session) -> None:
    """Create default employee and agent accounts if the database is empty."""
    defaults = [
        ("employee1", "EmployeePass123!", "employee"),
        ("employee2", "EmployeePass123!", "employee"),
        ("agent1", "AgentPass123!", "agent"),
    ]
    for username, password, role in defaults:
        exists = db.query(User).filter(User.username == username).first()
        if exists is None:
            db.add(User(username=username, hashed_password=hash_password(password), role=role))
    db.commit()
