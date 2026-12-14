"""FastAPI application entrypoint for the Full-Stack Ticket & Task Portal."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from fs_ticket_app.auth import (
    create_access_token,
    ensure_task_access,
    get_current_user,
    seed_demo_users,
    verify_password,
)
from fs_ticket_app.config import settings
from fs_ticket_app.database import Base, SessionLocal, engine, get_db
from fs_ticket_app.llm_client import LLMClient, get_llm_client
from fs_ticket_app.models import Comment, TaskTicket, User
from fs_ticket_app.schemas import (
    CommentCreate,
    CommentOut,
    SummarizeRequest,
    SummarizeResponse,
    TaskCreate,
    TaskOut,
    TaskUpdate,
    TokenResponse,
    TriageRequest,
    TriageResponse,
    UserOut,
)
from fs_ticket_app.triage import summarize_ticket, triage_ticket

FRONTEND_DIR = Path(__file__).parent / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables and seed demo accounts at startup."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_users(db)
    finally:
        db.close()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:8000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend() -> FileResponse:
    """Serve the single-page portal UI."""
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/health")
def health_check() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok"}


@app.post("/token", response_model=TokenResponse)
def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate user credentials and issue a signed JWT."""
    user = db.query(User).filter(User.username == form_data.username).first()
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(username=user.username, role=user.role)
    return TokenResponse(access_token=token, role=user.role, username=user.username)


@app.get("/auth/me", response_model=UserOut)
def read_current_user(current_user: User = Depends(get_current_user)) -> User:
    """Return the authenticated user's profile."""
    return current_user


@app.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[TaskTicket]:
    """List tasks visible to the current user (agents see all; employees see own)."""
    query = db.query(TaskTicket)
    if current_user.role != "agent":
        query = query.filter(TaskTicket.owner_id == current_user.id)
    if status_filter:
        query = query.filter(TaskTicket.status == status_filter)
    if priority:
        query = query.filter(TaskTicket.priority == priority)
    return query.order_by(TaskTicket.id.desc()).all()


@app.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TaskTicket:
    """Create a new task/ticket owned by the authenticated user."""
    task = TaskTicket(
        title=payload.title,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        status="open",
        owner_id=current_user.id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@app.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TaskTicket:
    """Fetch a single task by ID if authorized."""
    task = db.query(TaskTicket).filter(TaskTicket.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    ensure_task_access(current_user, task.owner_id)
    return task


@app.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TaskTicket:
    """Partially update task fields or status."""
    task = db.query(TaskTicket).filter(TaskTicket.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    ensure_task_access(current_user, task.owner_id)
    if task.status == "closed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Closed tickets cannot be modified",
        )

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(task, field, value)

    db.commit()
    db.refresh(task)
    return task


@app.post("/tasks/{task_id}/close", response_model=TaskOut)
def close_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TaskTicket:
    """Transition a task/ticket to closed status."""
    task = db.query(TaskTicket).filter(TaskTicket.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    ensure_task_access(current_user, task.owner_id)
    task.status = "closed"
    db.commit()
    db.refresh(task)
    return task


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a task/ticket (agents or ticket owner)."""
    task = db.query(TaskTicket).filter(TaskTicket.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    ensure_task_access(current_user, task.owner_id)
    db.delete(task)
    db.commit()


@app.post("/tasks/{task_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    task_id: int,
    payload: CommentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Comment:
    """Attach a comment to an accessible task/ticket."""
    task = db.query(TaskTicket).filter(TaskTicket.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    ensure_task_access(current_user, task.owner_id)
    comment = Comment(task_id=task.id, author_id=current_user.id, body=payload.body.strip())
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment


@app.post("/summarize", response_model=SummarizeResponse)
def summarize_endpoint(
    payload: SummarizeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    llm_client: LLMClient = Depends(get_llm_client),
) -> SummarizeResponse:
    """Summarize a task or arbitrary text using the injected LLM client with fallback."""
    text_to_summarize = payload.text or ""
    target_task: TaskTicket | None = None

    if payload.task_id is not None:
        target_task = db.query(TaskTicket).filter(TaskTicket.id == payload.task_id).first()
        if target_task is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
        ensure_task_access(current_user, target_task.owner_id)
        text_to_summarize = (
            f"{target_task.title}: {target_task.description}".strip()
            if target_task.description
            else target_task.title
        )

    if not text_to_summarize.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide either task_id or non-empty text to summarize",
        )

    result = summarize_ticket(
        text=text_to_summarize,
        llm_client=llm_client,
        timeout=settings.llm_timeout_seconds,
    )
    if target_task is not None:
        target_task.ai_summary = result.summary
        db.commit()
    return result


@app.post("/triage", response_model=TriageResponse)
def triage_endpoint(
    payload: TriageRequest,
    current_user: User = Depends(get_current_user),
    llm_client: LLMClient = Depends(get_llm_client),
) -> TriageResponse:
    """Recommend category, priority, and initial reply for a ticket."""
    _ = current_user
    try:
        return triage_ticket(
            title=payload.title,
            description=payload.description,
            llm_client=llm_client,
            timeout=settings.llm_timeout_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
