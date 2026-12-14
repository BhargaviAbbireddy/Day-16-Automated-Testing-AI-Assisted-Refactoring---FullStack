"""End-to-end Playwright test suite covering 3 core application flows."""

from __future__ import annotations

import uuid

from playwright.sync_api import Page, expect


def _login(page: Page, base_url: str, username: str, password: str) -> None:
    page.goto(base_url)
    expect(page.get_by_role("heading", name="Sign in to Portal")).to_be_visible()
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Create Ticket")).to_be_visible()


def test_e2e_flow_1_login_create_update_close_ticket(page: Page, live_server_url: str) -> None:
    """Flow 1: Login -> Create ticket -> Move to in_progress -> Close ticket."""
    unique_title = f"VPN drops {uuid.uuid4().hex[:6]}"
    _login(page, live_server_url, "employee1", "EmployeePass123!")

    page.get_by_label("Ticket Title").fill(unique_title)
    page.get_by_label("Description").fill("Disconnects every 15 minutes on Wi-Fi.")
    page.get_by_label("Category").select_option("network")
    page.get_by_label("Priority", exact=True).select_option("high")
    page.get_by_role("button", name="Create Ticket").click()

    card = page.locator("li.ticket-item", has_text=unique_title)
    expect(card).to_be_visible()
    expect(card).to_contain_text("open")

    card.get_by_role("button", name="Move to In Progress").click()
    expect(card).to_contain_text("in_progress")

    card.get_by_role("button", name="Close Ticket").click()
    expect(card).to_contain_text("closed")
    expect(card.get_by_role("button", name="Closed")).to_be_disabled()


def test_e2e_flow_2_ai_triage_summarize_and_role_isolation(page: Page, live_server_url: str) -> None:
    """Flow 2: AI triage + AI summarize + employee isolation vs agent visibility."""
    unique_title = f"SSO locked {uuid.uuid4().hex[:6]}"
    _login(page, live_server_url, "employee1", "EmployeePass123!")

    page.get_by_label("Ticket Title").fill(unique_title)
    page.get_by_label("Description").fill("User alice@company.com cannot login due to MFA lock.")
    page.get_by_role("button", name="AI Suggest Triage").click()

    expect(page.locator("#triage-preview")).to_be_visible()
    expect(page.get_by_label("Category")).to_have_value("access")
    expect(page.get_by_label("Priority", exact=True)).to_have_value("high")

    page.get_by_role("button", name="Create Ticket").click()
    card = page.locator("li.ticket-item", has_text=unique_title)
    expect(card).to_be_visible()

    card.get_by_role("button", name="AI Summarize").click()
    expect(card).to_contain_text("AI Summary:")
    expect(card).to_contain_text("[REDACTED_EMAIL]")

    # Verify employee2 cannot see employee1's ticket
    page.get_by_role("button", name="Sign out").click()
    _login(page, live_server_url, "employee2", "EmployeePass123!")
    expect(page.locator("li.ticket-item", has_text=unique_title)).to_have_count(0)

    # Verify support agent CAN view employee1's ticket
    page.get_by_role("button", name="Sign out").click()
    _login(page, live_server_url, "agent1", "AgentPass123!")
    expect(page.locator("li.ticket-item", has_text=unique_title)).to_be_visible()


def test_e2e_flow_3_invalid_login_and_filter_empty_state(page: Page, live_server_url: str) -> None:
    """Flow 3: Invalid login alert + list filtering and empty-state rendering."""
    page.goto(live_server_url)
    page.get_by_label("Username").fill("employee1")
    page.get_by_label("Password").fill("wrong-password")
    page.get_by_role("button", name="Sign in").click()

    alert = page.get_by_role("alert")
    expect(alert).to_be_visible()
    expect(alert).to_contain_text("Incorrect username or password")

    _login(page, live_server_url, "employee2", "EmployeePass123!")
    low_title = f"Desk lamp {uuid.uuid4().hex[:6]}"
    page.get_by_label("Ticket Title").fill(low_title)
    page.get_by_label("Priority", exact=True).select_option("low")
    page.get_by_role("button", name="Create Ticket").click()
    expect(page.locator("li.ticket-item", has_text=low_title)).to_be_visible()

    page.get_by_label("Filter by priority").select_option("high")
    expect(page.locator("li.ticket-item", has_text=low_title)).to_have_count(0)
    expect(page.get_by_text("No tickets match the current view.")).to_be_visible()
