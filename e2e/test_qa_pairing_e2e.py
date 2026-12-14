"""Three QA-authored Playwright E2E tests from the Cross-Functional Pairing Lab."""

from __future__ import annotations

import uuid

from playwright.sync_api import Page, expect


def _login_as(page: Page, base_url: str, username: str, password: str) -> None:
    page.goto(base_url)
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Create Ticket")).to_be_visible()


def test_qa_pairing_1_whitespace_title_rejected_with_accessible_alert(
    page: Page, live_server_url: str
) -> None:
    """QA Charter 2: Submitting whitespace-only title displays alert and creates no ticket."""
    _login_as(page, live_server_url, "employee1", "EmployeePass123!")
    before_count = page.locator("li.ticket-item").count()

    page.get_by_label("Ticket Title").fill("     ")
    page.get_by_role("button", name="Create Ticket").click()

    alert = page.get_by_role("alert")
    expect(alert).to_be_visible()
    expect(alert).to_contain_text("Ticket title cannot be blank")
    assert page.locator("li.ticket-item").count() == before_count


def test_qa_pairing_2_closed_ticket_controls_remain_disabled(
    page: Page, live_server_url: str
) -> None:
    """QA Charter 3: Closing a ticket locks update/close controls in UI."""
    title = f"QA Close Lock {uuid.uuid4().hex[:6]}"
    _login_as(page, live_server_url, "employee1", "EmployeePass123!")

    page.get_by_label("Ticket Title").fill(title)
    page.get_by_role("button", name="Create Ticket").click()

    card = page.locator("li.ticket-item", has_text=title)
    expect(card).to_be_visible()
    card.get_by_role("button", name="Close Ticket").click()

    expect(card).to_contain_text("closed")
    expect(card.get_by_role("button", name="Set High Priority")).to_be_disabled()
    expect(card.get_by_role("button", name="Closed")).to_be_disabled()


def test_qa_pairing_3_mobile_viewport_layout_and_pii_safe_summarize(
    page: Page, live_server_url: str
) -> None:
    """QA Charter 5: Responsive mobile viewport renders without horizontal overflow."""
    page.set_viewport_size({"width": 390, "height": 844})
    title = f"Mobile VPN {uuid.uuid4().hex[:6]}"
    _login_as(page, live_server_url, "employee2", "EmployeePass123!")

    page.get_by_label("Ticket Title").fill(title)
    page.get_by_label("Description").fill("Reach me at 555-234-5678 for network logs.")
    page.get_by_role("button", name="Create Ticket").click()

    card = page.locator("li.ticket-item", has_text=title)
    expect(card).to_be_visible()
    card.get_by_role("button", name="AI Summarize").click()
    expect(card).to_contain_text("[REDACTED_PHONE]")

    no_horizontal_overflow = page.evaluate(
        "() => document.documentElement.scrollWidth <= window.innerWidth + 1"
    )
    assert no_horizontal_overflow is True
