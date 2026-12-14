const state = {
  token: null,
  user: null,
  tickets: [],
};

const loginSection = document.getElementById("login-section");
const appSection = document.getElementById("app-section");
const userSessionBar = document.getElementById("user-session-bar");
const currentUserBadge = document.getElementById("current-user-badge");
const statusBanner = document.getElementById("status-banner");
const ticketList = document.getElementById("ticket-list");
const emptyState = document.getElementById("empty-state");
const loadingIndicator = document.getElementById("loading-indicator");
const triagePreview = document.getElementById("triage-preview");

function showAlert(message, type = "success") {
  statusBanner.textContent = message;
  statusBanner.className = `alert ${type === "error" ? "alert-error" : "alert-success"}`;
}

function clearAlert() {
  statusBanner.textContent = "";
  statusBanner.className = "alert hidden";
}

async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errJson = await response.json();
      if (errJson.detail) {
        detail = typeof errJson.detail === "string" ? errJson.detail : JSON.stringify(errJson.detail);
      }
    } catch {
      // Ignore JSON parsing failure on non-JSON errors.
    }
    throw new Error(detail);
  }
  if (response.status === 204) {
    return null;
  }
  return response.json();
}

function updateStats(tickets) {
  document.getElementById("stat-total").textContent = String(tickets.length);
  document.getElementById("stat-open").textContent = String(tickets.filter((t) => t.status === "open").length);
  document.getElementById("stat-progress").textContent = String(
    tickets.filter((t) => t.status === "in_progress").length
  );
  document.getElementById("stat-closed").textContent = String(tickets.filter((t) => t.status === "closed").length);
}

function renderTickets(tickets) {
  ticketList.innerHTML = "";
  updateStats(tickets);

  if (tickets.length === 0) {
    emptyState.classList.remove("hidden");
    return;
  }
  emptyState.classList.add("hidden");

  tickets.forEach((ticket) => {
    const li = document.createElement("li");
    li.className = "ticket-item";
    li.dataset.ticketId = String(ticket.id);

    const isClosed = ticket.status === "closed";

    const top = document.createElement("div");
    top.className = "ticket-top";

    const heading = document.createElement("h3");
    heading.className = "ticket-title";
    heading.textContent = `#${ticket.id} ${ticket.title}`;

    const meta = document.createElement("div");
    meta.className = "ticket-meta";
    meta.innerHTML = `
      <span class="badge ${isClosed ? "badge-closed" : "badge-status"}">${ticket.status}</span>
      <span class="badge badge-priority-${ticket.priority}">${ticket.priority}</span>
      <span class="badge badge-status">${ticket.category}</span>
    `;
    top.append(heading, meta);
    li.appendChild(top);

    const desc = document.createElement("p");
    desc.className = "ticket-desc";
    desc.textContent = ticket.description || "No description provided.";
    li.appendChild(desc);

    if (ticket.ai_summary) {
      const summaryBox = document.createElement("div");
      summaryBox.className = "ticket-summary";
      summaryBox.textContent = `AI Summary: ${ticket.ai_summary}`;
      li.appendChild(summaryBox);
    }

    const actions = document.createElement("div");
    actions.className = "row-actions";

    const progressBtn = document.createElement("button");
    progressBtn.type = "button";
    progressBtn.className = "btn btn-secondary";
    progressBtn.textContent = ticket.status === "open" ? "Move to In Progress" : "Set High Priority";
    progressBtn.disabled = isClosed;
    progressBtn.addEventListener("click", async () => {
      const payload = ticket.status === "open" ? { status: "in_progress" } : { priority: "high" };
      await updateTicket(ticket.id, payload);
    });

    const summarizeBtn = document.createElement("button");
    summarizeBtn.type = "button";
    summarizeBtn.className = "btn btn-ghost";
    summarizeBtn.textContent = "AI Summarize";
    summarizeBtn.addEventListener("click", async () => {
      await summarizeTicket(ticket.id);
    });

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "btn btn-danger";
    closeBtn.textContent = isClosed ? "Closed" : "Close Ticket";
    closeBtn.disabled = isClosed;
    closeBtn.addEventListener("click", async () => {
      await closeTicket(ticket.id);
    });

    actions.append(progressBtn, summarizeBtn, closeBtn);
    li.appendChild(actions);
    ticketList.appendChild(li);
  });
}

async function loadTickets() {
  loadingIndicator.classList.remove("hidden");
  try {
    const statusVal = document.getElementById("filter-status").value;
    const priorityVal = document.getElementById("filter-priority").value;
    const params = new URLSearchParams();
    if (statusVal) params.set("status", statusVal);
    if (priorityVal) params.set("priority", priorityVal);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const data = await apiFetch(`/tasks${qs}`);
    state.tickets = data;
    renderTickets(data);
  } catch (err) {
    showAlert(err.message, "error");
  } finally {
    loadingIndicator.classList.add("hidden");
  }
}

async function updateTicket(ticketId, payload) {
  try {
    await apiFetch(`/tasks/${ticketId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showAlert(`Ticket #${ticketId} updated.`);
    await loadTickets();
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function closeTicket(ticketId) {
  try {
    await apiFetch(`/tasks/${ticketId}/close`, { method: "POST" });
    showAlert(`Ticket #${ticketId} closed.`);
    await loadTickets();
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function summarizeTicket(ticketId) {
  try {
    await apiFetch("/summarize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ task_id: ticketId }),
    });
    showAlert(`Summary generated for ticket #${ticketId}.`);
    await loadTickets();
  } catch (err) {
    showAlert(err.message, "error");
  }
}

document.getElementById("fill-employee-btn").addEventListener("click", () => {
  document.getElementById("login-username").value = "employee1";
  document.getElementById("login-password").value = "EmployeePass123!";
});

document.getElementById("fill-agent-btn").addEventListener("click", () => {
  document.getElementById("login-username").value = "agent1";
  document.getElementById("login-password").value = "AgentPass123!";
});

document.getElementById("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearAlert();
  const username = document.getElementById("login-username").value.trim();
  const password = document.getElementById("login-password").value;
  const body = new URLSearchParams({ username, password });

  try {
    const tokenRes = await apiFetch("/token", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
    });
    state.token = tokenRes.access_token;
    state.user = { username: tokenRes.username, role: tokenRes.role };
    currentUserBadge.textContent = `${tokenRes.username} (${tokenRes.role})`;
    loginSection.classList.add("hidden");
    appSection.classList.remove("hidden");
    userSessionBar.classList.remove("hidden");
    showAlert(`Signed in as ${tokenRes.username}.`);
    await loadTickets();
  } catch (err) {
    showAlert(err.message, "error");
  }
});

document.getElementById("logout-btn").addEventListener("click", () => {
  state.token = null;
  state.user = null;
  state.tickets = [];
  appSection.classList.add("hidden");
  userSessionBar.classList.add("hidden");
  loginSection.classList.remove("hidden");
  clearAlert();
});

document.getElementById("ai-triage-btn").addEventListener("click", async () => {
  clearAlert();
  const title = document.getElementById("ticket-title").value;
  const description = document.getElementById("ticket-description").value;
  try {
    const result = await apiFetch("/triage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, description }),
    });
    document.getElementById("ticket-category").value = result.category;
    document.getElementById("ticket-priority").value = result.priority;
    triagePreview.textContent = `Suggested (${result.category}, ${result.priority}, confidence ${result.confidence}): ${result.suggested_reply}`;
    triagePreview.classList.remove("hidden");
  } catch (err) {
    showAlert(err.message, "error");
  }
});

document.getElementById("create-ticket-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearAlert();
  const title = document.getElementById("ticket-title").value.trim();
  const description = document.getElementById("ticket-description").value.trim();
  const category = document.getElementById("ticket-category").value;
  const priority = document.getElementById("ticket-priority").value;

  if (!title) {
    showAlert("Ticket title cannot be blank or whitespace-only.", "error");
    return;
  }

  try {
    const created = await apiFetch("/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, description, category, priority }),
    });
    document.getElementById("create-ticket-form").reset();
    triagePreview.classList.add("hidden");
    showAlert(`Ticket #${created.id} created.`);
    await loadTickets();
  } catch (err) {
    showAlert(err.message, "error");
  }
});

document.getElementById("filter-status").addEventListener("change", loadTickets);
document.getElementById("filter-priority").addEventListener("change", loadTickets);
