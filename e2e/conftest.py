"""Playwright E2E fixtures launching an isolated FastAPI + SQLite test server."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Browser, Page, sync_playwright


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="session")
def live_server_url(tmp_path_factory: pytest.TempPathFactory) -> Generator[str, None, None]:
    """Start uvicorn against a clean temporary SQLite DB for E2E tests."""
    db_dir: Path = tmp_path_factory.mktemp("e2e_db")
    db_file = db_dir / "e2e_tickets.db"
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"

    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env["JWT_SECRET_KEY"] = "e2e-test-secret-key-min-32-bytes-long"

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "fs_ticket_app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    deadline = time.monotonic() + 15.0
    ready = False
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(f"{base_url}/health", timeout=1.0)
            if resp.status_code == 200:
                ready = True
                break
        except httpx.HTTPError:
            time.sleep(0.2)

    if not ready:
        proc.terminate()
        stdout, stderr = proc.communicate(timeout=5)
        raise RuntimeError(
            f"Uvicorn E2E server failed to start:\n{stdout.decode()}\n{stderr.decode()}"
        )

    try:
        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="session")
def browser() -> Generator[Browser, None, None]:
    """Launch headless Chromium once per E2E test session."""
    with sync_playwright() as pw:
        launched = pw.chromium.launch(headless=True)
        try:
            yield launched
        finally:
            launched.close()


@pytest.fixture()
def page(browser: Browser) -> Generator[Page, None, None]:
    """Provide an isolated browser context and page per test."""
    context = browser.new_context(viewport={"width": 1280, "height": 860})
    tab = context.new_page()
    try:
        yield tab
    finally:
        context.close()
