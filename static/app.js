"use strict";

const main = document.querySelector("main");
const dialog = document.querySelector("#dialog");
const sidebar = document.querySelector("#sidebar");
const scrim = document.querySelector("#scrim");
const narrowScreen = window.matchMedia("(max-width: 700px)");

const pages = {
  overview: "Overview", coach: "Coach", tasks: "Tasks", research: "Research", learning: "Learning",
  ibadah: "Ibadah", fitness: "Fitness", settings: "Settings", connections: "Connections",
};
const categories = {
  research: { label: "Research", tone: "violet", icon: "flask-conical" },
  devops: { label: "DevOps", tone: "blue", icon: "terminal" },
  mlops: { label: "MLOps", tone: "teal", icon: "brain-circuit" },
  ibadah: { label: "Ibadah", tone: "pink", icon: "moon-star" },
  fitness: { label: "Fitness", tone: "orange", icon: "dumbbell" },
  personal: { label: "Personal", tone: "neutral", icon: "bookmark" },
};
const priorities = { high: "High", medium: "Medium", low: "Low" };
const activityConfig = {
  research: { name: "Research note", path: "/v1/research/logs", heading: "Research diary", button: "Add note" },
  ibadah: { name: "Habit", path: "/v1/habits/log", heading: "Habit log", button: "Log habit" },
  fitness: { name: "Workout", path: "/v1/fitness/workouts", heading: "Workout log", button: "Log workout" },
};
const state = { data: null, page: "overview", taskFilter: "all", category: "all", programme: "all", lists: {} };
const chars = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => chars[char]);
const icon = (name) => `<i data-lucide="${name}" aria-hidden="true"></i>`;
const icons = () => window.lucide?.createIcons();
const today = () => state.data.today;
const dateValue = (value) => new Date(`${value}T00:00:00Z`);
const fmt = (value, options) => new Intl.DateTimeFormat("en", { ...options, timeZone: "UTC" }).format(dateValue(value));
const dateShort = (value) => fmt(value, { month: "short", day: "numeric" });
const daysUntil = (value) => Math.round((dateValue(value) - dateValue(today())) / 86400000);
const noun = (count, singular) => `${count} ${singular}${count === 1 ? "" : "s"}`;

function button(label, image, action, style = "", value = "") {
  return `<button type="button" class="button ${style}" data-action="${action}" data-value="${esc(value)}">${icon(image)}${label}</button>`;
}

function link(label, page) {
  return `<a class="panel-link" href="#${page}">${label}${icon("arrow-right")}</a>`;
}

function heading(title, description = "", actions = "") {
  return `<header class="page-heading"><div><h1>${title}</h1>${description ? `<p>${description}</p>` : ""}</div>
    ${actions ? `<div class="heading-actions">${actions}</div>` : ""}</header>`;
}

function tile(image, tone) {
  return `<span class="icon-tile tone-${tone}">${icon(image)}</span>`;
}

function tag(category) {
  const item = categories[category] || categories.personal;
  return `<span class="tag tone-${item.tone}">${item.label}</span>`;
}

function progress(count, max, label, tone = "violet") {
  return `<progress class="progress tone-${tone}" value="${count}" max="${Math.max(max, 1)}" aria-label="${label}"></progress>`;
}

function panel(title, subtitle, action, body, extra = "") {
  return `<section class="panel ${extra}"><header class="panel-header"><div><h2>${title}</h2>
    ${subtitle ? `<p>${subtitle}</p>` : ""}</div>${action || ""}</header>${body}</section>`;
}

function empty(title, detail, action = "", image = "circle-check") {
  return `<div class="empty">${icon(image)}<strong>${title}</strong><span>${detail}</span>${action}</div>`;
}

function duration(minutes) {
  return minutes ? ` · ${minutes} min` : "";
}

async function api(path, method = "GET", payload) {
  const headers = { "X-LifeOS-Request": "1" };
  if (payload) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { method, headers, body: payload ? JSON.stringify(payload) : undefined });
  if (response.status === 204) return null;
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw Object.assign(new Error(data.detail || "CompanionOS could not complete the request."), { status: response.status });
  }
  return response.json();
}

async function refresh() {
  state.data = await api("/v1/dashboard");
  await loadPageLists();
}

const pageLists = {
  tasks: ["tasks"], research: ["milestones", "research"], learning: ["attempts"],
  ibadah: ["ibadah"], fitness: ["fitness"],
};
const pageSize = 25;

function listPath(key, offset) {
  const query = new URLSearchParams({ limit: pageSize, offset });
  if (key === "tasks") {
    query.set("status", state.taskFilter);
    if (state.category !== "all") query.set("category", state.category);
    return `/v1/tasks?${query}`;
  }
  if (key === "milestones") return `/v1/research/milestones?${query}`;
  if (key === "attempts") {
    if (state.programme !== "all") query.set("programme", state.programme);
    return `/v1/learning/attempts?${query}`;
  }
  query.set("kind", key);
  return `/v1/activity?${query}`;
}

async function loadList(key, offset = 0) {
  const entry = { offset, loading: true };
  state.lists[key] = entry;
  render();
  try {
    const result = await api(listPath(key, offset));
    if (state.lists[key] !== entry) return;
    if (!result.items.length && offset > 0) return loadList(key, Math.max(0, offset - pageSize));
    Object.assign(entry, result);
  } catch (error) {
    entry.error = error.message;
  } finally {
    if (state.lists[key] === entry) {
      entry.loading = false;
      render();
    }
  }
}

async function loadPageLists() {
  const keys = pageLists[state.page];
  if (!keys) return render();
  await Promise.all(keys.map((key) => loadList(key, state.lists[key]?.offset)));
}

function pagedRows(key, renderRow, emptyState) {
  const list = state.lists[key];
  if (!list || list.loading) return '<div class="panel-footer" role="status">Loading records…</div>';
  if (list.error) {
    return `<div class="panel-footer"><span role="alert">${esc(list.error)}</span>
      ${button("Retry", "refresh-cw", "list-page", "ghost small", `${key}:${list.offset}`)}</div>`;
  }
  if (!list.items.length) return emptyState;
  const previous = list.offset ? button("Previous", "chevron-left", "list-page", "ghost small", `${key}:${list.offset - pageSize}`) : "";
  const next = list.next_offset !== null
    ? button("Next", "chevron-right", "list-page", "ghost small", `${key}:${list.next_offset}`) : "";
  return `<ul class="rows">${list.items.map(renderRow).join("")}</ul>
    ${previous || next ? `<footer class="panel-footer" tabindex="-1" data-pagination="${key}">${previous}
      <span>${list.offset + 1}–${list.offset + list.items.length}</span>${next}</footer>` : ""}`;
}

function notify(message, error = false) {
  const toast = document.createElement("div");
  toast.className = `toast${error ? " error" : ""}`;
  toast.innerHTML = `${icon(error ? "circle-alert" : "circle-check")}${esc(message)}`;
  document.querySelector("#toasts").replaceChildren(toast);
  icons();
  window.setTimeout(() => toast.remove(), 4600);
}

function taskRow(task, full = false) {
  const completed = task.completed;
  const when = task.due ? (task.due === today() ? "Today" : dateShort(task.due)) : "No due date";
  const priorityIcon = { high: "flag", medium: "minus", low: "arrow-down" }[task.priority];
  return `<li class="task-row ${completed ? "completed-row" : ""}">
    <button class="check" type="button" data-action="toggle-task" data-value="${esc(task.id)}"
      aria-pressed="${completed}" aria-label="${completed ? "Reopen" : "Complete"} ${esc(task.title)}">${completed ? icon("check") : ""}</button>
    <div class="row-content"><button type="button" class="row-title" data-action="task" data-value="${esc(task.id)}">${esc(task.title)}</button>
      <div class="row-meta">${tag(task.category)}${full || task.due !== today() ? `<span>${when}</span>` : ""}</div>
      ${full && task.notes ? `<p class="log-notes">${esc(task.notes)}</p>` : ""}</div>
    <span class="priority ${task.priority}">${icon(priorityIcon)}${priorities[task.priority]}</span>
  </li>`;
}

function milestoneRow(milestone, full = false) {
  const remaining = daysUntil(milestone.due);
  const when = milestone.completed ? "Completed" : remaining < 0 ? "Overdue"
    : remaining === 0 ? "Today" : remaining === 1 ? "Tomorrow" : `In ${remaining} days`;
  const deadline = fmt(milestone.due, { month: "short", day: "numeric", year: "numeric" });
  return `<li class="milestone-row">
    <div class="date-box" aria-hidden="true"><span>${fmt(milestone.due, { month: "short" })}</span><strong>${Number(milestone.due.slice(-2))}</strong></div>
    <div class="row-content"><button type="button" class="row-title" data-action="milestone" data-value="${esc(milestone.id)}">${esc(milestone.title)}</button>
      <div class="row-meta">${deadline}</div>
      ${full && milestone.notes ? `<p class="log-notes">${esc(milestone.notes)}</p>` : ""}</div>
    <span class="milestone-when ${!milestone.completed && remaining <= 7 ? "soon" : ""}">${when}</span>
  </li>`;
}

function metric({ title, image, tone, page, value, total, note, bar }) {
  return `<a class="metric" href="#${page}">
    <div class="metric-top">${tile(image, tone)}${icon("arrow-up-right")}</div>
    <h2>${title}</h2>
    <div class="metric-value">${value}${total ? `<small>/ ${total}</small>` : ""}</div>
    ${bar ? progress(value, total, `${title} progress`, tone) : `<div class="metric-note">${note}</div>`}
  </a>`;
}

function track(programme, full = false) {
  const info = categories[programme.id];
  const percent = Math.round(programme.completed / programme.total * 100);
  return `<article class="panel track tone-${info.tone}"><div class="track-title">
    ${tile(info.icon, info.tone)}
    <div><h3>${esc(programme.title)}</h3><p>${programme.next_day ? `KodeKloud · Next challenge Day ${programme.next_day}` : "KodeKloud · Programme complete"}</p></div>
    ${full ? button("Log", "plus", "challenge", "small", programme.id) : ""}
  </div><div class="track-amount"><span>${programme.completed} of ${programme.total} challenges</span><strong>${percent}%</strong></div>
  ${progress(programme.completed, programme.total, `${info.label} completion`, info.tone)}</article>`;
}

function overview() {
  const data = state.data;
  const { open, open_due: openDue, due, done_due: done } = data.task_counts;
  const { pending, next_due: next } = data.milestone_counts;
  const date = fmt(today(), { weekday: "long", month: "long", day: "numeric" });
  const localHour = Number(new Intl.DateTimeFormat("en-GB", {
    hour: "numeric", hourCycle: "h23", timeZone: data.settings.timezone,
  }).format(new Date()));
  const daypart = localHour < 12 ? "morning" : localHour < 18 ? "afternoon" : "evening";
  const summary = next
    ? `${noun(open, "open task")} · Next FYP deadline ${daysUntil(next) === 0 ? "today" : `in ${noun(daysUntil(next), "day")}`}`
    : `${noun(open, "open task")} · ${pending ? noun(pending, "overdue FYP milestone") : "No upcoming FYP deadlines"}`;
  return `${heading("Overview", "", `<span class="date-label">${icon("calendar-days")}${date}</span>
    ${data.demo ? '<span class="demo-label" title="Tasks and progress include sample records">Demo data</span>' : ""}`)}
    <section class="hero" aria-labelledby="greeting"><div class="hero-content">
      <div class="hero-kicker">${icon("sparkles")}</div>
      <h2 id="greeting">Good ${daypart}.</h2><p>${summary}</p>
      <div class="hero-actions">${button("New task", "plus", "task", "primary")}
      ${button("Log progress", "zap", "challenge", "secondary")}</div>
    </div></section>
    <section class="metrics" aria-label="Workspace progress">
      ${metric({ title: "Open tasks", image: "list-checks", tone: "violet", page: "tasks", value: open,
        note: `${openDue} due today or earlier` })}
      ${metric({ title: "FYP milestones", image: "flag", tone: "orange", page: "research", value: pending,
        note: next ? `Next deadline ${dateShort(next)}` : "No upcoming deadlines" })}
      ${data.programmes.map((item) => metric({ title: `${categories[item.id].label} progress`,
        image: categories[item.id].icon, tone: categories[item.id].tone, page: "learning",
        value: item.completed, total: item.total, bar: true })).join("")}
    </section>
    <div class="dashboard-grid">
      ${panel("Today’s tasks", "", link("All tasks", "tasks"),
        (due ? `<ul class="rows">${data.tasks.map((task) => taskRow(task)).join("")}</ul>`
          : empty("Nothing due today", "Add a task to plan your next action.", button("New task", "plus", "task", "ghost"))) +
        (due ? `<footer class="panel-footer">${progress(done, due, "Today’s completed tasks")}<span>${done} of ${due} completed</span></footer>` : ""))}
      ${panel("FYP deadlines", "Research project", link("View research", "research"),
        (pending ? `<ul class="rows">${data.milestones.map((item) => milestoneRow(item)).join("")}</ul>`
          : empty("No open milestones", "Create a milestone to track your next deadline.", button("New milestone", "plus", "milestone", "ghost"))) +
        (pending ? `<footer class="panel-footer">${icon("flag")}<span>${pending} open milestones</span></footer>` : ""), "deadline-panel")}
    </div>
    <div class="section-heading"><h2>Learning tracks</h2>${link("View learning", "learning")}</div>
    <div class="track-grid">${data.programmes.map((item) => track(item)).join("")}</div>`;
}

function categoryOptions(value, includeAll = false) {
  return `${includeAll ? '<option value="all">All categories</option>' : ""}${Object.entries(categories).map(([key, item]) =>
    `<option value="${key}" ${key === value ? "selected" : ""}>${item.label}</option>`).join("")}`;
}

function tab(label, action, value, current) {
  return `<button type="button" class="tab" data-action="${action}" data-value="${value}" aria-pressed="${value === current}">${label}</button>`;
}

function tasksPage() {
  const buckets = { all: "All tasks", today: "Due today", upcoming: "Upcoming", completed: "Completed" };
  return `${heading("Tasks", "Plan, prioritise, and complete your work.", button("New task", "plus", "task", "primary"))}
    <div class="content-stack"><section class="panel"><div class="filters">
    ${Object.entries(buckets).map(([key, label]) => tab(label, "task-filter", key, state.taskFilter)).join("")}
    <label><select aria-label="Task category" id="task-category">${categoryOptions(state.category, true)}</select></label></div>
    ${pagedRows("tasks", (task) => taskRow(task, true),
      empty("No tasks here", "Select another filter or create a task.", button("New task", "plus", "task", "ghost")))}</section></div>`;
}

function activityPanel(kind) {
  const config = activityConfig[kind];
  return panel(config.heading, "", button(config.button, "plus", "activity", "ghost small", kind),
    pagedRows(kind, (item) => `<li class="log-row">
      ${tile(categories[kind].icon, categories[kind].tone)}
      <div class="row-content"><strong class="row-title">${esc(item.title)}</strong>
      <div class="row-meta">${fmt(item.date, { month: "short", day: "numeric", year: "numeric" })}${duration(item.duration_minutes)}</div>
      ${item.notes ? `<p class="log-notes">${esc(item.notes)}</p>` : ""}</div></li>`,
      empty("No entries yet", "Your saved records will appear here.", "", categories[kind].icon)));
}

function researchPage() {
  const { total, pending } = state.data.milestone_counts;
  return `${heading("Research", "Research milestones and diary", button("New milestone", "plus", "milestone", "primary"))}
    <div class="content-stack">
      ${panel("FYP milestones", `${total - pending} of ${total} milestones completed`, "",
        pagedRows("milestones", (item) => milestoneRow(item, true),
          empty("No milestones yet", "Add a due date for your first deliverable.")))}
      ${activityPanel("research")}
    </div>`;
}

function attemptRow(item) {
  const info = categories[item.programme];
  const date = new Date(item.created_at.endsWith("Z") || /[+-]\d\d:\d\d$/.test(item.created_at) ? item.created_at : `${item.created_at}Z`);
  const logged = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: state.data.settings.timezone }).format(date);
  return `<li class="log-row">${tile(info.icon, info.tone)}
    <div class="row-content"><strong class="row-title">${info.label} · Day ${item.challenge_number}</strong>
    <div class="row-meta">${logged}${duration(item.duration_minutes)}</div>
    ${item.notes ? `<p class="log-notes">${esc(item.notes)}</p>` : ""}</div>
    <span class="tag tone-${{ completed: "teal", attempted: "blue", failed: "orange" }[item.status]}">${item.status}</span>
  </li>`;
}

function learningPage() {
  const programmes = state.data.programmes;
  return `${heading("Learning", "Track your KodeKloud DevOps and MLOps challenges.", button("Log progress", "zap", "challenge", "primary"))}
    <div class="content-stack"><div class="track-grid">${programmes.map((item) => track(item, true)).join("")}</div>
    ${panel("Challenge history", "", "", `<div class="filters">
      ${tab("All programmes", "programme-filter", "all", state.programme)}
      ${tab("DevOps", "programme-filter", "devops", state.programme)}
      ${tab("MLOps", "programme-filter", "mlops", state.programme)}
    </div>${pagedRows("attempts", attemptRow,
      empty("No challenge attempts", "Log a challenge to start your learning history.", "", "graduation-cap"))}`)}
    </div>`;
}

function routinePage(kind) {
  const config = activityConfig[kind];
  const description = kind === "ibadah" ? "Record your personal worship routines." : "Record workouts, walking, and recovery.";
  return `${heading(pages[kind], description, button(config.button, "plus", "activity", "primary", kind))}
    <div class="content-stack">${activityPanel(kind)}</div>`;
}

function settingsPage() {
  const { settings, demo, trusted_preview: preview, source_archive: archive } = state.data;
  return `${heading("Settings", "Manage workspace preferences and your data.")}
    <div class="content-stack">
      ${panel("Workspace preferences", "", "", `<form class="settings-body" id="settings-form">
        <label>Workspace name<input name="name" value="${esc(settings.name)}" maxlength="80" required autocomplete="off"></label>
        <label>Time zone<input name="timezone" value="${esc(settings.timezone)}" maxlength="80" required autocomplete="off"></label>
        <span class="form-error" role="alert"></span>
        <button class="button primary" type="submit">${icon("check")}Save preferences</button>
      </form>`)}
      ${panel("Data and access", "CompanionOS v0.2", "", `<div class="settings-body">
        <p>${demo ? "This preview includes sample task and learning records. The FYP milestones come from the project brief." : "Export your workspace records as JSON."}</p>
        <div class="settings-links">
          <a href="/v1/export" class="button">${icon("download")}Export records</a>
          ${archive ? `<a href="/download/lifeos-source.zip" class="button">${icon("archive")}Download source</a>` : ""}
          ${preview ? "" : button("Sign out", "log-out", "logout")}
        </div></div>`)}
    </div>`;
}

const templates = {
  overview, tasks: tasksPage, research: researchPage, learning: learningPage,
  ibadah: () => routinePage("ibadah"), fitness: () => routinePage("fitness"), settings: settingsPage,
  connections: () => lifeOSConnections.page(), coach: () => coachView.page(),
};

function render() {
  if (!state.data) return;
  const { settings, demo, task_counts: taskCounts } = state.data;
  document.title = `${pages[state.page]} · CompanionOS`;
  document.querySelector("#crumb").textContent = pages[state.page];
  document.querySelector("#profile-name").textContent = settings.name;
  document.querySelector("#profile-initial").textContent = settings.name === "Personal workspace" ? "C" : [...settings.name][0].toUpperCase();
  document.querySelector("#profile-mode").textContent = demo ? "Demo workspace" : "Private workspace";
  document.querySelector("#nav-task-count").textContent = taskCounts.open;
  document.querySelectorAll("[data-page]").forEach((item) => {
    if (item.dataset.page === state.page) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
  main.innerHTML = templates[state.page]();
  icons();
}

function route(scroll = true) {
  const hash = location.hash.slice(1);
  if (hash === "main") return;
  const page = Object.hasOwn(pages, hash) ? hash : "overview";
  if (page === "coach" && state.page !== "coach" && state.data) coachView.reload();
  if (state.page !== page) state.lists = {};
  state.page = page;
  setMenu(false);
  if (state.data) void loadPageLists();
  if (scroll) {
    window.scrollTo(0, 0);
    if (state.data) main.focus({ preventScroll: true });
  }
}

function openDialog(title, content) {
  dialog.innerHTML = `<div class="dialog-header"><h2 id="dialog-title">${title}</h2>
    <button type="button" class="icon-button" data-action="close" aria-label="Close dialog">${icon("x")}</button></div>${content}`;
  if (!dialog.open) dialog.showModal();
  icons();
}

function formDialog(title, fields, submitLabel, submit) {
  openDialog(title, `<form class="dialog-form">${fields}
    <span class="form-error" role="alert"></span>
    <div class="dialog-actions"><button type="button" class="button" data-action="close">Cancel</button>
    <button class="button primary" type="submit">${submitLabel}</button></div></form>`);
  const form = dialog.querySelector("form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = event.submitter;
    submitButton.disabled = true;
    form.querySelector(".form-error").textContent = "";
    try {
      const message = await submit(Object.fromEntries(new FormData(form)));
      dialog.close();
      notify(message);
      await refresh().catch(() => notify("Saved. Reload CompanionOS to refresh the workspace.", true));
    } catch (error) {
      form.querySelector(".form-error").textContent = error.message;
      submitButton.disabled = false;
    }
  });
  form.querySelector("input, select, textarea")?.focus();
}

function notes(value = "", label = "Notes") {
  return `<label>${label}<textarea name="notes" maxlength="5000" rows="3" placeholder="Optional">${esc(value)}</textarea></label>`;
}

function taskDialog(item) {
  formDialog(item ? "Edit task" : "New task", `
    <label>Task title<input required name="title" maxlength="160" placeholder="What needs to get done?" value="${esc(item?.title)}"></label>
    <div class="field-grid">
      <label>Category<select name="category" aria-label="Category">${categoryOptions(item?.category || "personal")}</select></label>
      <label>Priority<select name="priority" aria-label="Priority">${Object.entries(priorities).map(([key, label]) =>
        `<option value="${key}" ${(item?.priority || "medium") === key ? "selected" : ""}>${label}</option>`).join("")}</select></label>
    </div>
    <label>Due date<input name="due" type="date" value="${item ? esc(item.due) : today()}"></label>
    ${notes(item?.notes)}`, item ? "Save changes" : "Create task", async (data) => {
    await api(item ? `/v1/tasks/${item.id}` : "/v1/tasks", item ? "PATCH" : "POST", { ...data, due: data.due || null });
    return item ? "Task updated." : "Task created.";
  });
}

function milestoneDialog(item) {
  formDialog(item ? "Edit milestone" : "New milestone", `
    <label>Milestone title<input required name="title" maxlength="160" value="${esc(item?.title)}"></label>
    <label>Deadline<input required type="date" name="due" value="${esc(item?.due || today())}"></label>
    ${notes(item?.notes)}
    <label class="check-label"><input type="checkbox" name="completed" ${item?.completed ? "checked" : ""}>Completed</label>`,
  item ? "Save milestone" : "Create milestone", async (data) => {
    await api(item ? `/v1/research/milestones/${item.id}` : "/v1/research/milestones", item ? "PUT" : "POST",
      { ...data, completed: data.completed === "on" });
    return item ? "Milestone updated." : "Milestone created.";
  });
}

function challengeDialog(programme) {
  const programmes = state.data.programmes;
  const chosen = programmes.find((item) => item.id === programme) || programmes[0];
  const eventId = crypto.randomUUID();
  formDialog("Log challenge progress", `
    <div class="field-grid"><label>Programme<select name="programme" aria-label="Programme">${programmes.map((item) =>
      `<option value="${item.id}" ${chosen.id === item.id ? "selected" : ""}>${categories[item.id].label}</option>`).join("")}</select></label>
      <label>Challenge day<input name="challenge_number" type="number" min="1" max="${chosen.total}" required value="${chosen.next_day ?? chosen.total}"></label></div>
    <div class="field-grid"><label>Status<select name="status" aria-label="Status"><option value="completed">Completed</option>
      <option value="attempted">Attempted</option><option value="failed">Failed</option></select></label>
      <label>Minutes spent<input name="duration_minutes" type="number" min="0" max="1440" placeholder="Optional"></label></div>
    ${notes("", "Learning notes")}`, "Save progress", async (data) => {
    await api("/v1/learning/challenges/log", "POST", {
      ...data, challenge_number: Number(data.challenge_number),
      duration_minutes: Number(data.duration_minutes), event_id: eventId,
    });
    return `${categories[data.programme].label} Day ${data.challenge_number} logged.`;
  });
  const form = dialog.querySelector("form");
  form.elements.programme.addEventListener("change", (event) => {
    const current = programmes.find((item) => item.id === event.target.value);
    form.elements.challenge_number.value = current.next_day ?? current.total;
    form.elements.challenge_number.max = current.total;
  });
}

function activityDialog(kind) {
  const config = activityConfig[kind];
  formDialog(config.button, `
    <label>${config.name}<input required name="title" maxlength="160"></label>
    <div class="field-grid"><label>Date<input required type="date" name="date" value="${today()}"></label>
    <label>Minutes spent<input name="duration_minutes" type="number" min="0" max="1440" placeholder="Optional"></label></div>
    ${notes()}`, "Save entry", async (data) => {
    await api(config.path, "POST", { ...data, duration_minutes: Number(data.duration_minutes) });
    return "Entry saved.";
  });
}

function searchDialog() {
  openDialog("Search workspace", `<div class="search-body">
    <input type="search" aria-label="Search tasks, milestones, and pages" placeholder="Search tasks, milestones, and pages…">
    <div class="search-results" aria-live="polite"></div></div>`);
  const input = dialog.querySelector("input");
  const results = dialog.querySelector(".search-results");
  const pageEntries = Object.entries(pages).map(([value, title]) => ({ title, value, action: "search-page", label: "Page" }));
  let currentSearch = 0;
  async function show() {
    const needle = input.value.trim().toLowerCase();
    const requestId = ++currentSearch;
    const matches = needle
      ? pageEntries.filter((item) => `${item.title} ${item.label}`.toLowerCase().includes(needle))
      : [...pageEntries];
    if (needle) {
      results.innerHTML = '<div role="status">Searching…</div>';
      try {
        const records = await api(`/v1/search?${new URLSearchParams({ q: needle.slice(0, 200) })}`);
        if (requestId !== currentSearch || !dialog.open || !input.isConnected) return;
        matches.push(...records.map((item) => ({
          title: item.title, value: item.id, action: item.label === "Task" ? "task" : "milestone", label: item.label,
        })));
      } catch (error) {
        if (requestId === currentSearch && dialog.open && input.isConnected) {
          results.innerHTML = `<p role="alert">${esc(error.message)}</p>`;
        }
        return;
      }
    }
    results.innerHTML = matches.slice(0, 15).map((item) =>
      `<button type="button" class="search-result" data-action="${item.action}" data-value="${esc(item.value)}"><strong>${esc(item.title)}</strong><span>${item.label}</span></button>`).join("")
      || empty("No results", "Try another term.", "", "search");
    icons();
  }
  input.addEventListener("input", show);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === "ArrowDown") {
      event.preventDefault();
      const first = results.querySelector("button");
      if (event.key === "Enter") first?.click();
      else first?.focus();
    }
  });
  show();
  input.focus();
}

function setMenu(open) {
  sidebar.classList.toggle("open", open);
  sidebar.inert = narrowScreen.matches && !open;
  scrim.hidden = !open;
  document.querySelector(".menu-button").setAttribute("aria-expanded", String(open));
}

function renderLogin() {
  state.data = null;
  state.lists = {};
  document.title = "Sign in · CompanionOS";
  main.innerHTML = `<div class="login-panel">${panel("Sign in to CompanionOS", "", "", `
    <form class="dialog-form" id="login-form">
      <label>Owner access token<input name="token" type="password" required autocomplete="current-password"></label>
      <span class="form-error" role="alert"></span>
      <button type="submit" class="button primary">${icon("log-in")}Sign in</button>
    </form>`)}</div>`;
  icons();
  main.querySelector("input").focus();
}

async function init() {
  document.querySelector("#search-shortcut").textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K";
  route(false);
  icons();
  try {
    await refresh();
  } catch (error) {
    if (error.status === 401) renderLogin();
    else {
      main.innerHTML = empty("Workspace unavailable", esc(error.message), button("Retry", "refresh-cw", "retry", "primary"), "circle-alert");
      icons();
    }
  }
}

document.addEventListener("click", async (event) => {
  const target = event.target.closest("[data-action]");
  if (!target) return;
  const { action, value } = target.dataset;
  if (action === "menu") {
    const open = !sidebar.classList.contains("open");
    setMenu(open);
    if (open) sidebar.querySelector("[aria-current=page]")?.focus();
    return;
  }
  if (action === "close") return dialog.close();
  if (action === "retry") return init();
  if (!state.data) return;
  if (action === "settings") location.hash = "settings";
  if (action === "search") searchDialog();
  if (action === "search-page") {
    dialog.close();
    location.hash = value;
  }
  if (action === "task" || action === "milestone") {
    if (!value) return action === "task" ? taskDialog() : milestoneDialog();
    target.disabled = true;
    try {
      const path = action === "task" ? "/v1/tasks" : "/v1/research/milestones";
      const item = await api(`${path}/${encodeURIComponent(value)}`);
      if (!target.isConnected) return;
      return action === "task" ? taskDialog(item) : milestoneDialog(item);
    } catch (error) {
      notify(error.message, true);
    } finally {
      target.disabled = false;
    }
    return;
  }
  if (action === "challenge") challengeDialog(value);
  if (action === "activity") activityDialog(value);
  if (action === "task-filter" || action === "programme-filter") {
    state[action === "task-filter" ? "taskFilter" : "programme"] = value;
    await loadList(action === "task-filter" ? "tasks" : "attempts");
    if (state.page === "tasks" || state.page === "learning") {
      main.querySelector(`[data-action="${action}"][aria-pressed="true"]`)?.focus();
    }
  }
  if (action === "list-page") {
    const [key, offset] = value.split(":");
    if (!pageLists[state.page]?.includes(key)) return;
    await loadList(key, Number(offset));
    main.querySelector(`[data-pagination="${key}"]`)?.focus();
  }
  if (action === "toggle-task") {
    const completed = target.getAttribute("aria-pressed") === "true";
    target.disabled = true;
    try {
      await api(`/v1/tasks/${encodeURIComponent(value)}/${completed ? "reopen" : "complete"}`, "POST");
      notify(completed ? "Task reopened." : "Task completed.");
      await refresh().catch(() => notify("Saved. Reload CompanionOS to refresh the workspace.", true));
      main.querySelector(`[data-action="toggle-task"][data-value="${CSS.escape(value)}"]`)?.focus();
    } catch (error) {
      notify(error.message, true);
    } finally {
      target.disabled = false;
    }
  }
  if (action === "logout") {
    try {
      await api("/v1/session", "DELETE");
      renderLogin();
    } catch (error) {
      notify(error.message, true);
    }
  }
});

main.addEventListener("change", async (event) => {
  if (event.target.id !== "task-category") return;
  state.category = event.target.value;
  await loadList("tasks");
  main.querySelector("#task-category")?.focus();
});

main.addEventListener("submit", async (event) => {
  const form = event.target;
  if (!["settings-form", "login-form"].includes(form.id)) return;
  event.preventDefault();
  event.submitter.disabled = true;
  const payload = Object.fromEntries(new FormData(form));
  try {
    const login = form.id === "login-form";
    await api(login ? "/v1/session" : "/v1/settings", login ? "POST" : "PUT", payload);
    if (!login) notify("Preferences saved.");
    await refresh().catch(() => notify(login ? "Signed in. Reload CompanionOS to open your workspace."
      : "Saved. Reload CompanionOS to refresh the workspace.", true));
  } catch (error) {
    form.querySelector(".form-error").textContent = error.message;
  } finally {
    event.submitter.disabled = false;
  }
});

document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && state.data && !dialog.open) {
    event.preventDefault();
    searchDialog();
  }
  if (event.key === "Escape" && sidebar.classList.contains("open")) {
    setMenu(false);
    document.querySelector(".menu-button").focus();
  }
});

scrim.addEventListener("click", () => setMenu(false));
window.addEventListener("hashchange", route);
narrowScreen.addEventListener("change", () => setMenu(false));
init();
