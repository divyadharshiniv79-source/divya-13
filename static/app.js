/* PRIORITY AI – Frontend Controller */

const state = {
  currentView: "dashboard",
  tasks: [],
  profile: null,
  dashboard: null,
  intelligence: null,
  schedule: null,
};

const VIEW_META = {
  dashboard: ["Executive Decision Dashboard", "Real-time academic priority intelligence grounded in your task data"],
  tasks: ["Task & Readiness Management", "Track deadlines, materials, prerequisites, progress & time estimates"],
  lab: ["AI Decision Lab", "Simulate postponement impacts, resolve conflicts, inspect hidden dependencies & delay patterns"],
  schedule: ["Schedule & Unexpected Event Recovery", "Modify AI-generated study blocks, recover lost hours & run What-If simulations"],
  assistant: ["AI Personal Decision Assistant", "Ask natural-language questions backed by your real task metrics"],
  settings: ["Settings, LLM Config & Demo Mode", "Customize study capacity, optional LLM API keys, and Demo Mode"],
};

// ---------------------------------------------------------------------------
// Utilities
// ---------------------------------------------------------------------------

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatDateTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.replace("T", " ");
  return d.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function formatHour(hr) {
  const h = Math.floor(hr);
  const m = Math.round((hr - h) * 60);
  const period = h >= 12 ? "PM" : "AM";
  const displayH = h % 12 === 0 ? 12 : h % 12;
  return `${displayH}:${String(m).padStart(2, "0")} ${period}`;
}

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    setTimeout(() => el.remove(), 260);
  }, 3600);
}

let backendMode = null; // "server" | "static"

async function detectBackendMode() {
  if (backendMode) return backendMode;
  if (window.location.hostname.endsWith("github.io") || window.location.protocol === "file:") {
    backendMode = "static";
    return backendMode;
  }
  try {
    const res = await fetch("/api/health", { cache: "no-store" });
    const ct = res.headers.get("content-type") || "";
    if (res.ok && ct.includes("application/json")) {
      backendMode = "server";
      return backendMode;
    }
  } catch (_) {}
  backendMode = "static";
  return backendMode;
}

async function api(url, options = {}) {
  const mode = await detectBackendMode();
  if (mode === "static" && window.PriorityLocalEngine) {
    return window.PriorityLocalEngine.handle(url, options);
  }
  const opts = {
    headers: { "Content-Type": "application/json" },
    ...options,
  };
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.message || `Request failed (${res.status})`);
  }
  return data;
}

// ---------------------------------------------------------------------------
// Navigation & Responsive Sidebar
// ---------------------------------------------------------------------------

function toggleSidebar(open) {
  const sb = document.getElementById("sidebar");
  const bd = document.getElementById("sidebarBackdrop");
  if (open) {
    sb.classList.add("open");
    bd.classList.add("open");
  } else {
    sb.classList.remove("open");
    bd.classList.remove("open");
  }
}

function navigateTo(view) {
  state.currentView = view;
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  document.getElementById(`view-${view}`).classList.add("active");

  document.querySelectorAll(".nav-item").forEach((n) => {
    n.classList.toggle("active", n.dataset.view === view);
  });

  const [title, sub] = VIEW_META[view] || ["PRIORITY AI", ""];
  document.getElementById("pageTitle").textContent = title;
  document.getElementById("pageSubtitle").textContent = sub;
  toggleSidebar(false);

  if (view === "dashboard") loadDashboard();
  if (view === "tasks") loadTasks();
  if (view === "lab") loadIntelligenceLab();
  if (view === "schedule") loadScheduleView();
  if (view === "assistant") loadChatHistory();
  if (view === "settings") loadProfileSettings();
}

// ---------------------------------------------------------------------------
// Profile & Demo Mode Controls
// ---------------------------------------------------------------------------

async function loadProfileHeader() {
  try {
    const p = await api("/api/profile");
    state.profile = p;
    document.getElementById("sidebarStudentName").textContent = p.name || "Student";
    document.getElementById("sidebarCapacity").textContent = `${p.daily_study_hours}h/day study capacity`;
    const initials = (p.name || "ST")
      .split(" ")
      .map((w) => w[0])
      .join("")
      .slice(0, 2)
      .toUpperCase();
    document.getElementById("sidebarAvatar").textContent = initials || "ST";

    const pill = document.getElementById("demoBannerPill");
    const demoBtn = document.getElementById("sidebarDemoBtn");
    if (p.demo_mode) {
      pill.classList.remove("hidden");
      demoBtn.textContent = "Exit Demo Mode";
    } else {
      pill.classList.add("hidden");
      demoBtn.textContent = "Load Demo Mode";
    }
  } catch (err) {
    console.error(err);
  }
}

async function toggleDemoMode() {
  if (state.profile?.demo_mode) {
    await clearDemoMode();
  } else {
    await loadDemoMode();
  }
}

async function loadDemoMode() {
  try {
    const res = await api("/api/demo/load", { method: "POST" });
    showToast(res.message, "success");
    await refreshAllCurrent();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function clearDemoMode() {
  try {
    const res = await api("/api/demo/clear", { method: "POST" });
    showToast(res.message, "success");
    await refreshAllCurrent();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function resetAllData() {
  if (!confirm("Reset entire SQLite database? All tasks, schedules, and history will be cleared.")) return;
  try {
    const res = await api("/api/reset", { method: "POST" });
    showToast(res.message, "success");
    await refreshAllCurrent();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function refreshAllCurrent() {
  await loadProfileHeader();
  await loadTasks(false);
  if (state.currentView === "dashboard") await loadDashboard();
  if (state.currentView === "tasks") await loadTasks();
  if (state.currentView === "lab") await loadIntelligenceLab();
  if (state.currentView === "schedule") await loadScheduleView();
  if (state.currentView === "assistant") await loadChatHistory();
  if (state.currentView === "settings") await loadProfileSettings();
}

// ---------------------------------------------------------------------------
// View 1: Dashboard
// ---------------------------------------------------------------------------

async function loadDashboard() {
  try {
    const data = await api("/api/dashboard");
    state.dashboard = data;

    document.getElementById("kpiTotal").textContent = data.counts.total;
    document.getElementById("kpiCompleted").textContent = data.counts.completed;
    document.getElementById("kpiPending").textContent = data.counts.pending;
    document.getElementById("kpiOverdue").textContent = data.counts.overdue;
    document.getElementById("kpiCompletionRate").textContent = `${data.counts.completion_rate}% completion rate`;
    document.getElementById("navPendingBadge").textContent = data.counts.pending;

    const emptyHero = document.getElementById("emptyDashboardHero");
    if (data.counts.total === 0) emptyHero.classList.remove("hidden");
    else emptyHero.classList.add("hidden");

    renderTodaysPriorities(data.todays_priorities);
    renderRecommendations(data.recommendations);
    renderUpcomingDeadlines(data.upcoming_deadlines);
    drawWeeklyChart(data.weekly_productivity);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderTodaysPriorities(items) {
  const el = document.getElementById("todaysPrioritiesList");
  if (!items.length) {
    el.innerHTML = `<p class="muted">No pending tasks yet. Add a task or activate Demo Mode to see AI-ranked priorities.</p>`;
    return;
  }
  el.innerHTML = items
    .map((t, idx) => {
      const impClass = (t.importance || "Medium").toLowerCase();
      const readyClass =
        t.readiness.status === "Ready" ? "ready" : t.readiness.status === "Blocked" ? "blocked" : "partial";
      return `
      <div class="priority-item">
        <div class="priority-top">
          <div class="priority-title">#${idx + 1} · ${escapeHtml(t.title)}</div>
          <span class="score-pill ${t.priority_score >= 70 ? "high" : ""}">Score ${t.priority_score}/100</span>
        </div>
        <div class="meta-row">
          <span class="tag ${impClass}">${escapeHtml(t.importance)}</span>
          ${t.course ? `<span class="tag">${escapeHtml(t.course)}</span>` : ""}
          <span class="tag ${readyClass}">Readiness: ${escapeHtml(t.readiness.status)} (${t.readiness.score}%)</span>
          <span class="tag">Confidence: ${t.confidence.confidence_pct}% (${t.confidence.confidence_level})</span>
          <span class="tag">${t.remaining_minutes}m left</span>
        </div>
        <div class="reason-text">
          <strong>Why first:</strong> ${escapeHtml(t.priority_reasons.join(" · ") || "Highest combined urgency & importance")}
        </div>
        ${
          t.confidence.missing_info.length
            ? `<div class="reason-text"><strong>Missing info:</strong> ${escapeHtml(t.confidence.missing_info.join(", "))}</div>`
            : ""
        }
      </div>`;
    })
    .join("");
}

function renderRecommendations(recs) {
  const el = document.getElementById("aiRecommendationsList");
  el.innerHTML = recs
    .map(
      (r) => `
      <div class="rec-item">
        <h4>${escapeHtml(r.title)}</h4>
        <p>${escapeHtml(r.detail)}</p>
        ${
          r.action_target
            ? `<button class="btn btn-sm btn-outline-white" onclick="navigateTo('${escapeHtml(r.action_target)}')">${escapeHtml(
                r.action_label || "Open"
              )}</button>`
            : ""
        }
      </div>`
    )
    .join("");
}

function renderUpcomingDeadlines(items) {
  const el = document.getElementById("upcomingDeadlinesList");
  if (!items.length) {
    el.innerHTML = `<p class="muted">No upcoming deadlines.</p>`;
    return;
  }
  el.innerHTML = items
    .map((t) => {
      const bufClass = t.is_overdue || t.buffer.buffer_status === "Critical" ? "overdue" : t.buffer.buffer_status === "Tight" ? "tight" : "ready";
      const dueTxt = t.is_overdue ? `Overdue (${Math.abs(t.hours_until_deadline)}h)` : `In ${t.hours_until_deadline}h`;
      return `
      <div class="deadline-row">
        <div>
          <strong>${escapeHtml(t.title)}</strong>
          <div class="muted">${escapeHtml(t.course || t.category)} · ${t.progress}% complete</div>
        </div>
        <div>
          <div class="muted">Official Deadline</div>
          <strong>${formatDateTime(t.deadline)}</strong>
        </div>
        <div>
          <div class="muted">AI Safety Buffer Target</div>
          <strong>${formatDateTime(t.buffer.recommended_target)}</strong>
        </div>
        <span class="tag ${bufClass}">${escapeHtml(dueTxt)}</span>
      </div>`;
    })
    .join("");
}

function drawWeeklyChart(series) {
  const canvas = document.getElementById("weeklyChart");
  if (!canvas) return;
  const dpr = window.devicePixelRatio || 1;
  const width = canvas.parentElement.clientWidth || 420;
  const height = 220;
  canvas.width = width * dpr;
  canvas.height = height * dpr;
  canvas.style.width = `${width}px`;
  canvas.style.height = `${height}px`;

  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, width, height);

  const padL = 34;
  const padR = 14;
  const padT = 22;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxHrs = Math.max(2, ...series.map((d) => d.study_hours));

  // Horizontal grid lines
  ctx.strokeStyle = "#e2e8f0";
  ctx.lineWidth = 1;
  ctx.font = "11px Inter, sans-serif";
  ctx.fillStyle = "#64748b";
  for (let i = 0; i <= 4; i++) {
    const y = padT + (plotH * i) / 4;
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(width - padR, y);
    ctx.stroke();
    const val = ((maxHrs * (4 - i)) / 4).toFixed(1);
    ctx.fillText(`${val}h`, 4, y + 4);
  }

  const slotW = plotW / series.length;
  const barW = Math.min(34, slotW * 0.52);

  series.forEach((d, i) => {
    const x = padL + i * slotW + (slotW - barW) / 2;
    const barH = (d.study_hours / maxHrs) * plotH;
    const y = padT + plotH - barH;

    const grad = ctx.createLinearGradient(0, y, 0, padT + plotH);
    grad.addColorStop(0, "#7c3aed");
    grad.addColorStop(1, "#1e2f54");
    ctx.fillStyle = d.study_hours > 0 ? grad : "#e2e8f0";

    const drawH = Math.max(4, barH);
    const drawY = padT + plotH - drawH;
    ctx.beginPath();
    ctx.roundRect(x, drawY, barW, drawH, [6, 6, 0, 0]);
    ctx.fill();

    // Label
    ctx.fillStyle = "#334155";
    ctx.font = "600 11px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(d.label, x + barW / 2, height - 12);

    if (d.completed_tasks > 0) {
      ctx.fillStyle = "#5b21b6";
      ctx.font = "700 11px Inter, sans-serif";
      ctx.fillText(`${d.completed_tasks}✓`, x + barW / 2, drawY - 6);
    }
  });

  const totalCompleted = series.reduce((acc, s) => acc + s.completed_tasks, 0);
  const totalHrs = series.reduce((acc, s) => acc + s.study_hours, 0).toFixed(1);
  document.getElementById("weeklyChartSummary").textContent =
    totalCompleted === 0
      ? "No completed tasks recorded in the past 7 days yet."
      : `${totalCompleted} task(s) completed (${totalHrs}h logged) over the last 7 days.`;
}

// ---------------------------------------------------------------------------
// View 2: Task Management (CRUD + Readiness + Complete + Postpone)
// ---------------------------------------------------------------------------

async function loadTasks(render = true) {
  try {
    const status = document.getElementById("filterStatus")?.value || "all";
    const importance = document.getElementById("filterImportance")?.value || "all";
    const search = document.getElementById("taskSearch")?.value || "";
    const qs = new URLSearchParams({ status, importance, search }).toString();
    const data = await api(`/api/tasks?${qs}`);
    state.tasks = data.tasks;
    const pendingCount = state.tasks.filter((t) => t.status !== "completed").length;
    if (status === "all" && importance === "all" && !search) {
      document.getElementById("navPendingBadge").textContent = pendingCount;
    }
    if (render) renderTaskCards(data.tasks);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderTaskCards(tasks) {
  const el = document.getElementById("taskCardsContainer");
  if (!tasks.length) {
    el.innerHTML = `
      <div class="card">
        <h3>No matching tasks found</h3>
        <p class="muted mt-8">Click "+ New Task" to add an assignment, exam, lab, or project.</p>
      </div>`;
    return;
  }

  el.innerHTML = tasks
    .map((t) => {
      const isDone = t.status === "completed";
      const impClass = (t.importance || "Medium").toLowerCase();
      const readyClass =
        t.readiness.status === "Ready" ? "ready" : t.readiness.status === "Blocked" ? "blocked" : "partial";
      return `
      <article class="task-card ${isDone ? "completed-card" : ""}">
        <div class="priority-top">
          <div>
            <strong>${escapeHtml(t.title)}</strong>
            <div class="muted">${escapeHtml(t.course || t.category)} · ${escapeHtml(t.category)}</div>
          </div>
          ${
            isDone
              ? `<span class="tag ready">Completed</span>`
              : `<span class="score-pill ${t.priority_score >= 70 ? "high" : ""}">Score ${t.priority_score}</span>`
          }
        </div>
        ${t.description ? `<p class="muted">${escapeHtml(t.description)}</p>` : ""}
        <div class="meta-row">
          <span class="tag ${impClass}">${escapeHtml(t.importance)}</span>
          <span class="tag ${t.is_overdue ? "overdue" : ""}">Due: ${formatDateTime(t.deadline)}</span>
          <span class="tag">${t.estimated_minutes || 0}m est · AI ~${t.predicted_minutes}m</span>
          <span class="tag ${readyClass}">Ready ${t.readiness.score}%</span>
          <span class="tag">Conf ${t.confidence.confidence_pct}%</span>
        </div>
        <div>
          <div class="priority-top" style="font-size:0.78rem">
            <span>Progress: <strong>${t.progress}%</strong></span>
            <span>Target Buffer: ${formatDateTime(t.buffer.recommended_target)}</span>
          </div>
          <div class="progress-track mt-8">
            <div class="progress-fill" style="width:${t.progress}%"></div>
          </div>
        </div>
        ${
          !isDone && t.readiness.missing_items.length
            ? `<div class="reason-text"><strong>Readiness gaps:</strong> ${escapeHtml(t.readiness.missing_items.join(", "))}</div>`
            : ""
        }
        <div class="task-actions">
          ${
            !isDone
              ? `<button class="btn btn-sm btn-primary" onclick="openCompleteModal(${t.id})">✓ Complete</button>
                 <button class="btn btn-sm btn-ghost" onclick="openPostponeModal(${t.id})">Postpone</button>`
              : `<button class="btn btn-sm btn-ghost" onclick="reopenTask(${t.id})">Reopen</button>`
          }
          <button class="btn btn-sm btn-ghost" onclick="openTaskModal(${t.id})">Edit</button>
          <button class="btn btn-sm btn-ghost text-danger" onclick="deleteTask(${t.id})">Delete</button>
        </div>
      </article>`;
    })
    .join("");
}

function openTaskModal(taskId = null) {
  const modal = document.getElementById("taskModal");
  const form = document.getElementById("taskForm");
  form.reset();
  document.getElementById("taskEditId").value = taskId || "";
  document.getElementById("taskModalTitle").textContent = taskId ? "Edit Task" : "Add New Task";

  // Populate prerequisite options
  const prereqSel = document.getElementById("taskPrereqs");
  prereqSel.innerHTML = state.tasks
    .filter((t) => t.id !== taskId)
    .map((t) => `<option value="${t.id}">${escapeHtml(t.title)} (${escapeHtml(t.status)})</option>`)
    .join("");

  if (taskId) {
    const t = state.tasks.find((x) => x.id === taskId);
    if (t) {
      document.getElementById("taskTitle").value = t.title;
      document.getElementById("taskDesc").value = t.description || "";
      document.getElementById("taskCourse").value = t.course || "";
      document.getElementById("taskCategory").value = t.category || "Assignment";
      document.getElementById("taskDeadline").value = (t.deadline || "").slice(0, 16);
      document.getElementById("taskImportance").value = t.importance || "Medium";
      document.getElementById("taskEstMins").value = t.estimated_minutes ?? 60;
      document.getElementById("taskProgress").value = t.progress ?? 0;
      document.getElementById("taskProgressVal").textContent = t.progress ?? 0;
      document.getElementById("taskReadyNotes").checked = !!t.readiness_notes;
      document.getElementById("taskReadyDocs").checked = !!t.readiness_docs;
      document.getElementById("taskReadyMaterials").checked = !!t.readiness_materials;
      document.getElementById("taskReadyDetail").value = t.readiness_notes_detail || "";
      const pset = new Set(t.prerequisite_ids || []);
      Array.from(prereqSel.options).forEach((opt) => {
        opt.selected = pset.has(Number(opt.value));
      });
    }
  } else {
    const def = new Date(Date.now() + 24 * 3600 * 1000);
    const localIso = new Date(def.getTime() - def.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    document.getElementById("taskDeadline").value = localIso;
    document.getElementById("taskProgressVal").textContent = "0";
  }

  modal.classList.remove("hidden");
}

function closeTaskModal() {
  document.getElementById("taskModal").classList.add("hidden");
}

async function saveTaskForm(e) {
  e.preventDefault();
  const editId = document.getElementById("taskEditId").value;
  const prereqs = Array.from(document.getElementById("taskPrereqs").selectedOptions).map((o) => Number(o.value));

  const payload = {
    title: document.getElementById("taskTitle").value.trim(),
    description: document.getElementById("taskDesc").value.trim(),
    course: document.getElementById("taskCourse").value.trim(),
    category: document.getElementById("taskCategory").value,
    deadline: document.getElementById("taskDeadline").value,
    importance: document.getElementById("taskImportance").value,
    estimated_minutes: Number(document.getElementById("taskEstMins").value || 0),
    progress: Number(document.getElementById("taskProgress").value || 0),
    readiness_notes: document.getElementById("taskReadyNotes").checked,
    readiness_docs: document.getElementById("taskReadyDocs").checked,
    readiness_materials: document.getElementById("taskReadyMaterials").checked,
    readiness_notes_detail: document.getElementById("taskReadyDetail").value.trim(),
    prerequisite_ids: prereqs,
  };

  try {
    if (editId) {
      await api(`/api/tasks/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Task updated.", "success");
    } else {
      await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
      showToast("Task created.", "success");
    }
    closeTaskModal();
    await refreshAllCurrent();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function deleteTask(taskId) {
  if (!confirm("Delete this task permanently?")) return;
  try {
    const res = await api(`/api/tasks/${taskId}`, { method: "DELETE" });
    showToast(res.message, "success");
    await refreshAllCurrent();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function reopenTask(taskId) {
  try {
    await api(`/api/tasks/${taskId}`, { method: "PUT", body: JSON.stringify({ status: "pending", progress: 50 }) });
    showToast("Task reopened.", "success");
    await refreshAllCurrent();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openCompleteModal(taskId) {
  const t = state.tasks.find((x) => x.id === taskId);
  if (!t) return;
  document.getElementById("completeTaskId").value = taskId;
  document.getElementById("completeTaskTitle").textContent = t.title;
  document.getElementById("completeActualMins").value = t.estimated_minutes || 60;
  document.getElementById("completeModal").classList.remove("hidden");
}

function closeCompleteModal() {
  document.getElementById("completeModal").classList.add("hidden");
}

async function submitComplete(e) {
  e.preventDefault();
  const id = document.getElementById("completeTaskId").value;
  const mins = Number(document.getElementById("completeActualMins").value);
  try {
    const res = await api(`/api/tasks/${id}/complete`, {
      method: "POST",
      body: JSON.stringify({ actual_minutes: mins }),
    });
    showToast(res.message, "success");
    closeCompleteModal();
    await refreshAllCurrent();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openPostponeModal(taskId) {
  const t = state.tasks.find((x) => x.id === taskId);
  if (!t) return;
  document.getElementById("postponeTaskId").value = taskId;
  document.getElementById("postponeTaskTitle").textContent = `Current deadline: ${formatDateTime(t.deadline)}`;
  document.getElementById("postponeHours").value = 24;
  document.getElementById("postponeReason").value = "";
  document.getElementById("postponeModal").classList.remove("hidden");
}

function closePostponeModal() {
  document.getElementById("postponeModal").classList.add("hidden");
}

async function submitPostpone(e) {
  e.preventDefault();
  const id = document.getElementById("postponeTaskId").value;
  const hours = Number(document.getElementById("postponeHours").value);
  const reason = document.getElementById("postponeReason").value.trim();
  try {
    const res = await api(`/api/tasks/${id}/postpone`, {
      method: "POST",
      body: JSON.stringify({ delay_hours: hours, reason }),
    });
    showToast(res.message, "success");
    closePostponeModal();
    await refreshAllCurrent();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ---------------------------------------------------------------------------
// View 3: AI Decision Lab (Features 1, 2, 3, 5, 6, 7)
// ---------------------------------------------------------------------------

function switchLabTab(tab) {
  document.querySelectorAll(".lab-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".lab-panel").forEach((p) => p.classList.toggle("active", p.id === `lab-${tab}`));
}

async function loadIntelligenceLab() {
  try {
    const data = await api("/api/intelligence/overview");
    state.intelligence = data;

    const pending = data.scored_tasks.filter((t) => t.status !== "completed");
    const impactSel = document.getElementById("impactTaskSelect");
    impactSel.innerHTML = pending.length
      ? pending.map((t) => `<option value="${t.id}">${escapeHtml(t.title)} (Due ${formatDateTime(t.deadline)})</option>`).join("")
      : `<option value="">No pending tasks available</option>`;

    if (pending.length) {
      await runImpactSimulation();
    } else {
      document.getElementById("impactResultCard").innerHTML = `<h3>No Pending Tasks</h3><p class="muted">Add a pending task or load Demo Mode to simulate postponement impact.</p>`;
    }

    // Conflict Resolver checkboxes
    const confBox = document.getElementById("conflictSelectorList");
    confBox.innerHTML = pending.length
      ? pending
          .map(
            (t, idx) => `
        <label class="conflict-check-item">
          <input type="checkbox" class="conflict-chk" value="${t.id}" ${idx < 3 ? "checked" : ""} />
          <span><strong>${escapeHtml(t.title)}</strong> <small class="muted">(${escapeHtml(t.importance)})</small></span>
        </label>`
          )
          .join("")
      : `<p class="muted">Add at least 2 pending tasks to resolve conflicts.</p>`;
    renderConflictResult(data.conflicts);

    renderDependenciesPanel(data.dependencies, pending);
    renderPatternsPanel(data.productivity, data.delay_patterns);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function updateDelayLabel() {
  const hrs = Number(document.getElementById("impactDelayHours").value);
  const days = (hrs / 24).toFixed(1).replace(/\.0$/, "");
  document.getElementById("impactDelayLabel").textContent = `${hrs} hours (${days} day${days === "1" ? "" : "s"})`;
}

function setSimDelay(hrs) {
  document.getElementById("impactDelayHours").value = hrs;
  updateDelayLabel();
}

async function runImpactSimulation() {
  const taskId = Number(document.getElementById("impactTaskSelect").value);
  const delayHours = Number(document.getElementById("impactDelayHours").value);
  if (!taskId) return;

  try {
    const res = await api("/api/intelligence/impact", {
      method: "POST",
      body: JSON.stringify({ task_id: taskId, delay_hours: delayHours }),
    });
    const riskClass = res.risk_level === "Critical" || res.risk_level === "High" ? "critical" : res.risk_level === "Moderate" ? "tight" : "ready";
    document.getElementById("impactResultCard").innerHTML = `
      <div class="priority-top">
        <h3>Impact Forecast: ${escapeHtml(res.task_title)}</h3>
        <span class="tag ${riskClass}">${escapeHtml(res.risk_level)} Risk</span>
      </div>
      <div class="meta-row">
        <span class="tag">Delay: +${res.delay_hours}h</span>
        <span class="tag">Margin After: ${res.hours_margin_after}h</span>
        <span class="tag">Workload Spike: ${res.workload_spike_pct > 0 ? "+" : ""}${res.workload_spike_pct}%</span>
      </div>
      <ul class="mt-12" style="margin-left:18px;font-size:0.88rem">
        ${res.impacts.map((i) => `<li class="mt-8">${escapeHtml(i)}</li>`).join("")}
      </ul>`;
    drawImpactChart(res.daily_comparison);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function drawImpactChart(days) {
  const canvas = document.getElementById("impactChart");
  if (!canvas || !days?.length) return;
  const dpr = window.devicePixelRatio || 1;
  const width = canvas.parentElement.clientWidth || 500;
  const height = 220;
  canvas.width = width * dpr;
  canvas.height = height * dpr;
  canvas.style.width = `${width}px`;
  canvas.style.height = `${height}px`;

  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, width, height);

  const padL = 38;
  const padR = 16;
  const padT = 26;
  const padB = 36;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const maxHrs = Math.max(6, ...days.map((d) => Math.max(d.before_hours, d.after_hours, d.capacity_hours)));

  // Capacity line
  const capY = padT + plotH - (days[0].capacity_hours / maxHrs) * plotH;
  ctx.setLineDash([5, 4]);
  ctx.strokeStyle = "#ef4444";
  ctx.beginPath();
  ctx.moveTo(padL, capY);
  ctx.lineTo(width - padR, capY);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = "#ef4444";
  ctx.font = "600 11px Inter, sans-serif";
  ctx.fillText(`Daily Capacity (${days[0].capacity_hours}h)`, padL + 4, capY - 5);

  const slotW = plotW / days.length;
  const bw = Math.min(24, slotW * 0.3);

  days.forEach((d, idx) => {
    const cx = padL + idx * slotW + slotW / 2;
    const hBefore = (d.before_hours / maxHrs) * plotH;
    const hAfter = (d.after_hours / maxHrs) * plotH;

    ctx.fillStyle = "#1e2f54";
    ctx.beginPath();
    ctx.roundRect(cx - bw - 2, padT + plotH - hBefore, bw, Math.max(2, hBefore), [4, 4, 0, 0]);
    ctx.fill();

    ctx.fillStyle = d.after_hours > d.capacity_hours ? "#ef4444" : "#7c3aed";
    ctx.beginPath();
    ctx.roundRect(cx + 2, padT + plotH - hAfter, bw, Math.max(2, hAfter), [4, 4, 0, 0]);
    ctx.fill();

    ctx.fillStyle = "#334155";
    ctx.font = "600 11px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(d.date.slice(5), cx, height - 12);
  });

  // Legend
  ctx.textAlign = "left";
  ctx.fillStyle = "#1e2f54";
  ctx.fillRect(width - 190, 8, 10, 10);
  ctx.fillStyle = "#334155";
  ctx.fillText("Before", width - 176, 17);
  ctx.fillStyle = "#7c3aed";
  ctx.fillRect(width - 115, 8, 10, 10);
  ctx.fillStyle = "#334155";
  ctx.fillText("After Delay", width - 100, 17);
}

async function runConflictResolver() {
  const checked = Array.from(document.querySelectorAll(".conflict-chk:checked")).map((c) => Number(c.value));
  try {
    const res = await api("/api/intelligence/conflicts", {
      method: "POST",
      body: JSON.stringify({ task_ids: checked }),
    });
    renderConflictResult(res);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderConflictResult(res) {
  const box = document.getElementById("conflictResultBox");
  if (!res?.has_conflicts) {
    box.innerHTML = `<p class="muted">${escapeHtml(res?.explanation || "No priority conflicts.")}</p>`;
    return;
  }
  box.innerHTML = `
    <div class="verdict-box">
      <div class="badge-purple" style="display:inline-block;margin-bottom:6px">AI CONFLICT VERDICT</div>
      <p>${escapeHtml(res.explanation)}</p>
    </div>
    <table class="compare-table">
      <thead>
        <tr>
          <th>Task</th>
          <th>Score</th>
          <th>Importance</th>
          <th>Due In</th>
          <th>Readiness</th>
          <th>Confidence</th>
        </tr>
      </thead>
      <tbody>
        ${res.candidates
          .map(
            (c) => `
          <tr style="${c.id === res.winner_id ? "background:#f5f3ff;font-weight:600" : ""}">
            <td>${escapeHtml(c.title)} ${c.id === res.winner_id ? "🏆" : ""}</td>
            <td>${c.priority_score}</td>
            <td>${escapeHtml(c.importance)}</td>
            <td>${c.hours_until_deadline}h</td>
            <td>${escapeHtml(c.readiness_status)} (${c.readiness_score}%)</td>
            <td>${c.confidence_pct}%</td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

function renderDependenciesPanel(deps, pending) {
  const hiddenEl = document.getElementById("hiddenDepsList");
  if (!deps.hidden_suggestions.length) {
    hiddenEl.innerHTML = `<p class="muted">No unlinked hidden workflow dependencies detected right now.</p>`;
  } else {
    hiddenEl.innerHTML = deps.hidden_suggestions
      .map(
        (s) => `
      <div class="priority-item">
        <div class="priority-top">
          <strong>${escapeHtml(s.from_title)} &rarr; ${escapeHtml(s.to_title)}</strong>
          <span class="tag medium">${s.confidence}% match</span>
        </div>
        <p class="reason-text">${escapeHtml(s.reason)}</p>
        <button class="btn btn-sm btn-primary mt-8" onclick="confirmDependencyLink(${s.from_id}, ${s.to_id})">Confirm &amp; Link Prerequisite</button>
      </div>`
      )
      .join("");
  }

  const explicitEl = document.getElementById("explicitDepsList");
  const blocked = pending.filter((t) => t.readiness.status !== "Ready");
  let html = "";
  if (deps.explicit_links.length) {
    html += deps.explicit_links
      .map(
        (l) => `
      <div class="priority-item">
        <strong>${escapeHtml(l.from_title)}</strong> <span class="muted">must finish before</span> <strong>${escapeHtml(l.to_title)}</strong>
        <div class="meta-row"><span class="tag">${escapeHtml(l.from_status)} &rarr; ${escapeHtml(l.to_status)}</span></div>
      </div>`
      )
      .join("");
  } else {
    html += `<p class="muted">No explicit prerequisite links configured yet.</p>`;
  }
  if (blocked.length) {
    html += `<h3 class="mt-16">Readiness Gaps</h3>`;
    html += blocked
      .map(
        (b) => `
      <div class="priority-item">
        <div class="priority-top">
          <strong>${escapeHtml(b.title)}</strong>
          <span class="tag ${b.readiness.status === "Blocked" ? "blocked" : "partial"}">${escapeHtml(b.readiness.status)} (${b.readiness.score}%)</span>
        </div>
        <p class="reason-text">Missing: ${escapeHtml(b.readiness.missing_items.join(", "))}</p>
      </div>`
      )
      .join("");
  }
  explicitEl.innerHTML = html;
}

async function confirmDependencyLink(prereqId, depId) {
  try {
    const res = await api("/api/intelligence/dependencies/link", {
      method: "POST",
      body: JSON.stringify({ prerequisite_id: prereqId, dependent_id: depId }),
    });
    showToast(res.message, "success");
    await loadIntelligenceLab();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderPatternsPanel(prod, delays) {
  const prodEl = document.getElementById("productivityPatternBox");
  if (!prod.has_history) {
    prodEl.innerHTML = `<div class="info-callout">${escapeHtml(prod.insight)}</div>`;
  } else {
    prodEl.innerHTML = `
      <div class="info-callout">${escapeHtml(prod.insight)}</div>
      <div class="meta-row mt-12">
        <span class="tag medium">Completed Sample: ${prod.sample_count}</span>
        <span class="tag">Accuracy: ${prod.accuracy_pct}%</span>
        <span class="tag">Multiplier: ${prod.overall_multiplier}x</span>
      </div>
      <table class="compare-table">
        <thead><tr><th>Category</th><th>Count</th><th>Avg Est &rarr; Actual</th><th>Pattern</th></tr></thead>
        <tbody>
          ${prod.category_stats
            .map(
              (c) => `
            <tr>
              <td>${escapeHtml(c.category)}</td>
              <td>${c.completed_count}</td>
              <td>${c.avg_estimated_minutes}m &rarr; ${c.avg_actual_minutes}m</td>
              <td>${escapeHtml(c.bias_label)}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }

  const delEl = document.getElementById("delayPatternBox");
  if (!delays.task_interventions.length && delays.total_postponements === 0) {
    delEl.innerHTML = `<p class="muted">No postponement history recorded yet. When you postpone tasks, Priority AI spots patterns and suggests practical fixes.</p>`;
  } else {
    delEl.innerHTML = `
      <div class="meta-row">
        <span class="tag">Total Postponements: ${delays.total_postponements}</span>
        <span class="tag">Hours Delayed: ${delays.total_delayed_hours}h</span>
        ${delays.top_friction_category ? `<span class="tag critical">Top Friction: ${escapeHtml(delays.top_friction_category)}</span>` : ""}
      </div>
      <div class="stack-list mt-12">
        ${delays.task_interventions
          .map(
            (i) => `
          <div class="priority-item">
            <div class="priority-top">
              <strong>${escapeHtml(i.title)}</strong>
              <span class="tag ${i.risk_level === "Chronic" ? "critical" : "tight"}">${escapeHtml(i.risk_level)} (${i.postpone_count}x)</span>
            </div>
            <p class="reason-text">${escapeHtml(i.recommended_fix)}</p>
          </div>`
          )
          .join("")}
      </div>`;
  }
}

// ---------------------------------------------------------------------------
// View 4: Schedule & Unexpected Event Recovery + What-If Simulator
// ---------------------------------------------------------------------------

async function loadScheduleView() {
  try {
    const data = await api("/api/schedule");
    state.schedule = data;
    renderScheduleTimeline(data);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderScheduleTimeline(data) {
  const alertEl = document.getElementById("scheduleRiskAlerts");
  const alerts = [];
  if (data.at_risk_tasks?.length) {
    alerts.push(
      `<strong>Deadline Risk:</strong> ${data.at_risk_tasks.map((t) => escapeHtml(t.title)).join(", ")} finish after official deadline.`
    );
  }
  if (data.unscheduled_tasks?.length) {
    alerts.push(
      `<strong>Capacity Overflow:</strong> ${data.unscheduled_tasks.map((t) => escapeHtml(t.title)).join(", ")} exceeded the 7-day study budget.`
    );
  }
  alertEl.innerHTML = alerts.length
    ? `<div class="info-callout" style="border-left-color:#ef4444;background:#fef2f2">${alerts.join("<br>")}</div>`
    : "";

  const tl = document.getElementById("scheduleTimeline");
  if (!data.blocks?.length) {
    tl.innerHTML = `<p class="muted">No study blocks scheduled yet. Add pending tasks and click "Reset to Optimal AI Plan".</p>`;
    return;
  }

  const byDate = {};
  data.blocks.forEach((b) => {
    if (!byDate[b.scheduled_date]) byDate[b.scheduled_date] = [];
    byDate[b.scheduled_date].push(b);
  });

  tl.innerHTML = Object.keys(byDate)
    .sort()
    .map((dateStr) => {
      const blocks = byDate[dateStr];
      const totalMin = blocks.reduce((acc, b) => acc + b.duration_minutes, 0);
      return `
      <div class="day-col">
        <div class="day-col-head">
          <span>${dateStr}</span>
          <span class="tag">${(totalMin / 60).toFixed(1)}h</span>
        </div>
        ${blocks
          .map((b) => {
            const hasId = Boolean(b.id);
            return `
          <div class="sched-block ${b.locked ? "locked" : ""}">
            <div class="priority-top">
              <strong>${escapeHtml(b.title)}</strong>
              <span>${b.locked ? "🔒" : ""}</span>
            </div>
            <div class="muted">${formatHour(b.start_hour)} · ${b.duration_minutes} min</div>
            ${
              hasId
                ? `<div class="sched-block-actions">
                     <button class="btn btn-sm btn-ghost" onclick="toggleBlockLock(${b.id}, ${!b.locked})">${b.locked ? "Unlock" : "Lock"}</button>
                     <button class="btn btn-sm btn-ghost" onclick="shiftBlockDay(${b.id}, '${b.scheduled_date}')">+1 Day</button>
                     <button class="btn btn-sm btn-ghost text-danger" onclick="deleteScheduleBlock(${b.id})">&times;</button>
                   </div>`
                : ""
            }
          </div>`;
          })
          .join("")}
      </div>`;
    })
    .join("");
}

async function regenerateSchedule() {
  try {
    const res = await api("/api/schedule/generate", { method: "POST" });
    showToast(res.message || "Schedule regenerated.", "success");
    renderScheduleTimeline(res);
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function runEventRecovery() {
  const desc = document.getElementById("recoveryEventDesc").value.trim() || "Unexpected study interruption";
  const lostToday = Number(document.getElementById("recoveryLostToday").value || 0);
  const redCapRaw = document.getElementById("recoveryReducedCap").value;
  try {
    const res = await api("/api/schedule/recover", {
      method: "POST",
      body: JSON.stringify({
        event_description: desc,
        lost_hours_today: lostToday,
        reduced_daily_hours: redCapRaw ? Number(redCapRaw) : null,
        save_to_schedule: true,
      }),
    });
    const box = document.getElementById("recoverySummaryBox");
    box.textContent = res.recovery_summary;
    box.classList.remove("hidden");
    showToast("Schedule reorganized after unexpected event.", "success");
    renderScheduleTimeline(res);
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function runWhatIf(applyChanges) {
  const title = document.getElementById("whatIfTitle").value.trim();
  const mins = Number(document.getElementById("whatIfMinutes").value || 90);
  const dl = document.getElementById("whatIfDeadline").value;
  const delta = Number(document.getElementById("whatIfCapDelta").value || 0);

  const payload = {
    new_task: title ? { title, estimated_minutes: mins, deadline: dl || undefined, importance: "High" } : null,
    capacity_delta_hours: delta,
    apply_changes: applyChanges,
  };

  try {
    const res = await api("/api/schedule/what-if", { method: "POST", body: JSON.stringify(payload) });
    const box = document.getElementById("whatIfResultBox");
    box.innerHTML = `
      <div class="info-callout">
        <strong>Verdict: ${escapeHtml(res.verdict)}</strong><br>
        Total Scheduled Load: ${res.baseline_total_hours}h &rarr; <strong>${res.simulated_total_hours}h</strong><br>
        At-Risk Deadlines: ${res.baseline_at_risk_count} &rarr; <strong>${res.simulated_at_risk_count}</strong>
      </div>`;
    if (applyChanges) {
      showToast("What-If changes applied to your real tasks & schedule.", "success");
      await refreshAllCurrent();
    } else {
      showToast("What-If preview ready.", "info");
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function toggleBlockLock(blockId, locked) {
  try {
    await api(`/api/schedule/blocks/${blockId}`, { method: "PUT", body: JSON.stringify({ locked }) });
    await loadScheduleView();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function shiftBlockDay(blockId, currentDate) {
  const d = new Date(currentDate + "T00:00:00");
  d.setDate(d.getDate() + 1);
  const nextDate = d.toISOString().slice(0, 10);
  try {
    await api(`/api/schedule/blocks/${blockId}`, {
      method: "PUT",
      body: JSON.stringify({ scheduled_date: nextDate, locked: true }),
    });
    showToast(`Moved block to ${nextDate} (locked).`, "success");
    await loadScheduleView();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function deleteScheduleBlock(blockId) {
  try {
    await api(`/api/schedule/blocks/${blockId}`, { method: "DELETE" });
    await loadScheduleView();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openBlockModal() {
  document.getElementById("blockDate").value = new Date().toISOString().slice(0, 10);
  document.getElementById("blockModal").classList.remove("hidden");
}

function closeBlockModal() {
  document.getElementById("blockModal").classList.add("hidden");
}

async function submitManualBlock(e) {
  e.preventDefault();
  try {
    await api("/api/schedule/blocks", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("blockTitle").value.trim(),
        scheduled_date: document.getElementById("blockDate").value,
        start_hour: Number(document.getElementById("blockStart").value),
        duration_minutes: Number(document.getElementById("blockDuration").value),
        locked: true,
      }),
    });
    closeBlockModal();
    showToast("Locked study block added.", "success");
    await loadScheduleView();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ---------------------------------------------------------------------------
// View 5: AI Assistant Chat
// ---------------------------------------------------------------------------

function formatMarkdownLite(text) {
  const escaped = escapeHtml(text);
  return escaped
    .replace(/^### (.*)$/gm, "<h3>$1</h3>")
    .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*(.*?)\*/g, "<em>$1</em>")
    .replace(/^- (.*)$/gm, "<li>$1</li>")
    .replace(/(<li>.*<\/li>)/gs, "<ul>$1</ul>")
    .replace(/\n/g, "<br>");
}

async function loadChatHistory() {
  try {
    const data = await api("/api/chat");
    const box = document.getElementById("chatMessages");
    if (!data.messages.length) {
      box.innerHTML = `
        <div class="chat-bubble assistant">
          <h3>Hello! I'm PRIORITY AI.</h3>
          Ask me what to work on first, what happens if you delay a deadline, or how to reorganize your study schedule around unexpected events.
        </div>`;
      return;
    }
    box.innerHTML = data.messages
      .map(
        (m) => `
      <div class="chat-bubble ${m.role}">
        ${m.role === "assistant" ? formatMarkdownLite(m.content) : escapeHtml(m.content)}
        ${m.metadata?.engine ? `<div class="chat-meta">${escapeHtml(m.metadata.engine)}</div>` : ""}
      </div>`
      )
      .join("");
    box.scrollTop = box.scrollHeight;
  } catch (err) {
    showToast(err.message, "error");
  }
}

function askPreset(q) {
  document.getElementById("chatInput").value = q;
  submitChat(new Event("submit"));
}

async function submitChat(e) {
  e.preventDefault();
  const input = document.getElementById("chatInput");
  const msg = input.value.trim();
  if (!msg) return;
  input.value = "";

  const box = document.getElementById("chatMessages");
  box.innerHTML += `<div class="chat-bubble user">${escapeHtml(msg)}</div>`;
  box.scrollTop = box.scrollHeight;

  try {
    const res = await api("/api/chat", { method: "POST", body: JSON.stringify({ message: msg }) });
    const actionBtn = res.suggested_action?.view
      ? `<div class="mt-8"><button class="btn btn-sm btn-secondary" onclick="navigateTo('${escapeHtml(res.suggested_action.view)}')">${escapeHtml(
          res.suggested_action.label
        )}</button></div>`
      : "";
    box.innerHTML += `
      <div class="chat-bubble assistant">
        ${formatMarkdownLite(res.reply)}
        ${actionBtn}
        <div class="chat-meta">${escapeHtml(res.engine)}</div>
      </div>`;
    box.scrollTop = box.scrollHeight;
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function clearChatHistory() {
  try {
    await api("/api/chat", { method: "DELETE" });
    await loadChatHistory();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ---------------------------------------------------------------------------
// View 6: Settings
// ---------------------------------------------------------------------------

async function loadProfileSettings() {
  try {
    const p = await api("/api/profile");
    document.getElementById("profName").value = p.name || "";
    document.getElementById("profMajor").value = p.major || "";
    document.getElementById("profHours").value = p.daily_study_hours || 5;
    document.getElementById("profStartHour").value = p.preferred_start_hour || 9;
    document.getElementById("profLlmProvider").value = p.llm_provider || "local";
    document.getElementById("profLlmModel").value = p.llm_model || "";
    document.getElementById("profLlmKey").value = p.llm_api_key || "";
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function saveProfile(e) {
  e.preventDefault();
  try {
    const res = await api("/api/profile", {
      method: "PUT",
      body: JSON.stringify({
        name: document.getElementById("profName").value.trim(),
        major: document.getElementById("profMajor").value.trim(),
        daily_study_hours: Number(document.getElementById("profHours").value),
        preferred_start_hour: Number(document.getElementById("profStartHour").value),
        llm_provider: document.getElementById("profLlmProvider").value,
        llm_model: document.getElementById("profLlmModel").value.trim(),
        llm_api_key: document.getElementById("profLlmKey").value.trim(),
      }),
    });
    showToast(res.message, "success");
    await loadProfileHeader();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

window.addEventListener("resize", () => {
  if (state.currentView === "dashboard" && state.dashboard) {
    drawWeeklyChart(state.dashboard.weekly_productivity);
  }
});

document.addEventListener("DOMContentLoaded", async () => {
  await loadProfileHeader();
  await loadTasks(false);
  await loadDashboard();
});
