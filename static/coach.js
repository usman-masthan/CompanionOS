"use strict";

const coachView = (() => {
  const sections = {today: "Today", goal: "Goal", suggestions: "Suggestions", settings: "Settings", activity: "Activity"};
  let section = "today";
  let data = null;
  let pending = false;
  let failure = "";
  let notice = "";
  let requestId = 0;

  function card(title, body) {
    return panel(title, "", "", `<div class="settings-body">${body}</div>`);
  }

  function form(action, fields, label, method = "POST") {
    return `<form class="coach-form" data-coach-path="${esc(action)}" data-coach-method="${method}">
      ${fields}<button class="button primary" type="submit">${label}</button></form>`;
  }

  const hidden = (field, value) => `<input type="hidden" name="${field}" value="${esc(value)}">`;
  const area = (field, label, value = "", max = 300) => `<label>${label}
    <textarea required name="${field}" maxlength="${max}" rows="2">${esc(value)}</textarea></label>`;
  const control = (path, label) => form(path, "", label);
  const display = (values) => `<ol>${values.map(value => `<li>${esc(value)}</li>`).join("")}</ol>`;

  function goalPage() {
    const { goal, plans, question, habits, history } = data;
    const start = form("/goal", area("title", "Who do you want to be in 30 days?"), "Start goal");
    const current = !goal ? card("Who I want to be", start) : card("Who I want to be", `
      <p><strong>${esc(goal.title)}</strong> · ${esc(goal.status)}</p>
      ${question ? form(`/goal/${goal.id}/answer`, hidden("question", goal.answers.length + 1) + area("answer", question), "Save answer") : ""}
      ${goal.status === "active" ? control(`/goal/${goal.id}/pause`, "Pause goal") : ""}
      ${goal.status === "paused" ? control(`/goal/${goal.id}/resume`, "Resume goal") : ""}
      ${goal.status !== "ended" ? control(`/goal/${goal.id}/end`, "End goal") : start}
    `);
    const plan = plans.find(item => item.period === "initial");
    const draft = !plan ? "" : card("30-day plan", `
      <p>${esc(plan.status)}</p>
      ${plan.status === "draft" && goal.status !== "ended" ? form(`/plan/${plan.id}`,
        area("themes", "Four weekly themes, one per line", plan.content.themes.join("\n"), 484) +
        area("habits", "Three to five daily habits, one per line", plan.content.habits.join("\n"), 604) +
        area("task_links", "How tasks support the goal, one per line", plan.content.task_links.join("\n"), 604),
        "Save draft edits", "PUT") + control(`/plan/${plan.id}/approve`, "Approve 30-day plan") :
        `<h3>Weekly themes</h3>${display(plan.content.themes)}
         <h3>Daily habits</h3>${display(plan.content.habits)}
         <h3>How tasks support the goal</h3>${display(plan.content.task_links)}`}
    `);
    const daily = habits.length ? card("Daily habits", `<ul class="coach-list">${habits.map(item => `<li>
      <strong>${esc(item.title)}</strong><p>Best streak ${item.best_streak} · This week ${item.this_week} · Total ${item.total}</p>
      ${item.today ? "<p>Logged today</p>" : goal.status === "active" ? control(`/habits/${item.id}/log`, "Log habit") : ""}
    </li>`).join("")}</ul>`) : "";
    const weekly = plans.filter(item => item.period.startsWith("week:")).map(item => card(
      `Weekly review · ${esc(item.period.slice(5))}`,
      `<h3>What moved forward</h3><p>${esc(item.content.moved)}</p>
        <h3>What got in the way</h3><p>${esc(item.content.blocked)}</p>
        <h3>Pattern</h3><p>${esc(item.content.pattern)}</p>
        <h3>Next week · ${esc(item.status)}</h3>${item.status === "draft" && goal.status !== "ended"
          ? form(`/review/${item.id}`, area("next_week", "Next week, one action per line", item.content.next_week.join("\n"), 604),
              "Save weekly edits", "PUT") + control(`/plan/${item.id}/approve`, "Approve next week")
          : display(item.content.next_week)}`
    )).join("");
    const past = history.filter(item => item.status === "ended");
    return current + draft + daily + weekly + (past.length ? card("Goal history", `<ul>${past.map(item =>
      `<li><button class="button ghost" type="button" data-coach-history="${item.id}">${esc(item.title)}</button></li>`).join("")}</ul>
      <button class="button ghost" type="button" data-coach-history="">Show current goal</button>`) : "");
  }

  function todayPage() {
    const check = data.checkin || {};
    const journalField = (field, label) => `<label>${label}<textarea name="${field}" maxlength="300" rows="2">${esc(check[field])}</textarea></label>`;
    const selectField = (field, label, options) => `<label>${label}<select name="${field}">
      <option value="">Choose</option>${options.map(value =>
        `<option value="${value}" ${String(check[field]) === String(value) ? "selected" : ""}>${value}</option>`).join("")}
      </select></label>`;
    const morning = data.messages.find(item => item.day === data.day && item.kind === "morning");
    return card("Morning brief", morning ? `<p class="coach-message">${esc(morning.body)}</p>` :
      "<p>Your brief appears here after its scheduled time once a goal is active.</p>") +
      card("Today’s check-in", form("/checkin",
        selectField("energy", "Energy", [1,2,3,4,5]) + selectField("sleep", "Sleep", ["good","ok","bad"]) +
        journalField("wins", "Wins") + journalField("blockers", "Blockers"), "Save check-in", "PUT")) +
      card("Today’s habits", data.habits.length ? `<ul class="coach-list">${data.habits.map(item =>
        `<li><strong>${esc(item.title)}</strong><p>Best streak ${item.best_streak} · This week ${item.this_week}</p>
          ${item.today ? "<p>Logged today</p>" : data.goal_active ? control(`/habits/${item.id}/log`, "Log habit") : ""}</li>`).join("")}</ul>`
        : "<p>Approve a goal plan to see your daily habits.</p>") +
      card("Recent coach messages", data.messages.length ? `<ul class="coach-list">${data.messages.map(item =>
        `<li><p>${esc(item.day)} · ${esc(item.delivery.replaceAll("_", " "))}</p>
          <p class="coach-message">${esc(item.body)}</p></li>`).join("")}</ul>` : "<p>No messages yet.</p>");
  }

  const checkbox = (key, label) =>
    `<label class="check-label"><input type="checkbox" name="${key}" ${data[key] ? "checked" : ""}>${label}</label>`;

  function settingsPage() {
    return card("Coach settings", `
      <p>Times use your workspace time zone. Equal quiet-hour times disable the quiet window.</p>
      ${data.crisis_hold ? "<p>Coaching is paused. Resume only when you’re ready.</p>" : ""}
      ${form("/settings",
        `<label>Tone<select name="tone"><option value="gentle">Gentle</option><option value="direct"
          ${data.tone === "direct" ? "selected" : ""}>Direct</option></select></label>` +
        ["morning","evening","quiet_start","quiet_end"].map(key => `<label>${{
          morning:"Morning brief",evening:"Evening check-in",quiet_start:"Quiet hours start",quiet_end:"Quiet hours end"
        }[key]}<input name="${key}" required type="time" value="${esc(data[key])}"></label>`).join("") +
        `<label>Maximum nudges per day<input name="nudge_cap" type="number" min="0" max="4" required value="${data.nudge_cap}"></label>` +
        checkbox("paused", "Pause coach") + checkbox("use_tasks", "Use task dates, priorities, and categories") +
        checkbox("use_goal", "Share a short goal and plan summary with the AI provider") +
        checkbox("use_checkins", "Share energy, sleep, and check-in counts with the AI provider"), "Save coach settings", "PUT")}`);
  }

  function suggestionsPage() {
    const pendingList = data.suggestions.length ? `<ul class="coach-list">${data.suggestions.map(item =>
      `<li><strong>#${item.id} ${esc(item.label)}</strong>
        <p>${esc(item.reason)} · ${esc(item.undone_at ? "undone" : item.status)}</p>
        ${item.status === "pending" ? control(`/suggestions/${item.id}/approve`, "Approve") +
          control(`/suggestions/${item.id}/reject`, "Reject") : ""}
        ${item.status === "approved" && !item.undone_at ? control(`/suggestions/${item.id}/undo`, "Undo") : ""}
      </li>`).join("")}</ul>` : "<p>No suggestions yet.</p>";
    const tasks = data.tasks.map(task => `<option value="${esc(task.id)}">${esc(task.title)}</option>`).join("");
    return card("Suggestions", pendingList) + card("Draft a suggestion", form("/suggestions", `
      <label>Action<select name="kind"><option value="move_due">Move due date</option>
        <option value="priority">Change priority</option><option value="split">Split a task</option>
        <option value="add_habit">Add a habit</option></select></label>
      <label>Task<select name="task_id"><option value="">Choose a task</option>${tasks}</select></label>
      <label>Due date<input type="date" name="due" value="${esc(data.day)}"></label>
      <label>Priority<select name="priority"><option>high</option><option>medium</option><option>low</option></select></label>
      <label>Steps, one per line<textarea name="steps" rows="2" maxlength="604"></textarea></label>
      <label>Habit title<input name="title" maxlength="120"></label>
      ${area("reason","Reason","",400)}`, "Create suggestion"));
  }

  function activityPage() {
    const names = {
      message_created: "Message created", goal_created: "Goal created", ai_call: "AI request",
      plan_drafted: "Plan drafted", plan_edited: "Plan edited", plan_approved: "Plan approved",
      suggestion_created: "Suggestion created", suggestion_approved: "Suggestion approved",
      suggestion_rejected: "Suggestion rejected", suggestion_undone: "Suggestion undone", crisis_hold: "Coach placed on hold",
    };
    return card("Coach activity", `<a class="button" href="/v1/coach/export" download>Export coach data</a>
      <ul class="coach-list">${data.events.map(item =>
        `<li><strong>${esc(names[item.kind] ?? item.kind.replaceAll("_", " "))}</strong><p>${esc(item.day)}</p>
          ${item.kind === "ai_call" ? `<p>${esc(item.details.provider)} · ${esc(item.details.outcome)}
             · ${item.details.input_tokens} input tokens · ${item.details.output_tokens} output tokens
             · ${item.details.estimated_usd === null ? "Cost unavailable" : `$${item.details.estimated_usd} estimated`}</p>` : ""}</li>`
      ).join("")}</ul>
      ${data.next_offset ? `<button class="button" type="button" data-coach-offset="${data.next_offset}">Older events</button>` : ""}
      <button class="button ghost" type="button" data-coach-offset="0">Newest events</button>`) +
      card("Delete coach data", `<p>This removes coach records and queued coach notifications. Changes you already approved,
        including task changes, will remain in your workspace.</p>
        ${form("/activity", '<label>Type DELETE COACH DATA to confirm<input name="confirmation" required autocomplete="off"></label>',
          "Delete all coach data", "DELETE")}`);
  }

  const views = {today: todayPage, goal: goalPage, suggestions: suggestionsPage, settings: settingsPage, activity: activityPage};

  async function load(path = `/${section}`) {
    const id = ++requestId;
    pending = true;
    failure = "";
    try {
      const result = await api(`/v1/coach${path}`);
      if (id === requestId) data = result;
    } catch (error) {
      if (id === requestId) failure = error.message;
    } finally {
      if (id === requestId) {
        pending = false;
        if (state.page === "coach") render();
      }
    }
  }

  function page() {
    if (!data && !pending && !failure) queueMicrotask(() => load());
    const links = Object.entries(sections).map(([id, label]) =>
      `<button class="tab" type="button" data-coach-tab="${id}" aria-pressed="${id === section}">${label}</button>`).join("");
    return heading("Coach", "Plan your next steps and review your progress.") +
      `<div class="content-stack"><section class="panel"><div class="filters">${links}</div></section>
      <div role="status">${esc(notice)}</div>${failure ? card("Could not load coach", `<p role="alert">${esc(failure)}</p>
        <button class="button" type="button" data-coach-tab="${section}">Try again</button>`) : data ? views[section]() :
        '<p role="status">Loading coach…</p>'}</div>`;
  }

  main.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-coach-tab]");
    const history = event.target.closest("[data-coach-history]");
    const offset = event.target.closest("[data-coach-offset]");
    if (!tab && !history && !offset) return;
    if (tab) section = tab.dataset.coachTab;
    data = null;
    notice = "";
    const url = history?.dataset.coachHistory ? `/goal?goal_id=${encodeURIComponent(history.dataset.coachHistory)}` : undefined;
    load(offset ? `/activity?offset=${encodeURIComponent(offset.dataset.coachOffset)}` : url);
    render();
  });

  main.addEventListener("submit", async (event) => {
    const element = event.target;
    const path = element.dataset.coachPath;
    if (!path) return;
    event.preventDefault();
    const body = Object.fromEntries(new FormData(element));
    if (body.question) body.question = Number(body.question);
    if (path === "/checkin") {
      body.energy = body.energy ? Number(body.energy) : null;
      body.sleep ||= null;
    }
    if (path === "/settings") {
      body.nudge_cap = Number(body.nudge_cap);
      for (const key of ["paused", "use_tasks", "use_goal", "use_checkins"]) body[key] = body[key] === "on";
    }
    if (path === "/suggestions") {
      const kind = body.kind;
      const action = kind === "add_habit" ? {kind, title: body.title} : {kind, task_id: body.task_id};
      if (kind === "move_due") action.due = body.due;
      if (kind === "priority") action.priority = body.priority;
      if (kind === "split") action.steps = body.steps.split("\n").map(line => line.trim()).filter(Boolean);
      for (const key of Object.keys(body)) if (key !== "reason") delete body[key];
      body.action = action;
    }
    if (body.next_week) body.next_week = body.next_week.split("\n").map(line => line.trim()).filter(Boolean);
    if (body.themes) {
      for (const key of ["themes", "habits", "task_links"]) {
        body[key] = body[key].split("\n").map(line => line.trim()).filter(Boolean);
      }
    }
    event.submitter.disabled = true;
    try {
      const result = await api(`/v1/coach${path}`, element.dataset.coachMethod, body);
      notice = result?.care ?? "Saved.";
      await load();
    } catch (error) {
      notice = error.message;
      render();
    } finally {
      event.submitter.disabled = false;
    }
  });

  return {page, reload: () => load()};
})();
