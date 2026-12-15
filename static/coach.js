"use strict";

const coachView = (() => {
  const sections = {today: "Today", goal: "Goal"};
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
    const past = history.filter(item => item.status === "ended");
    return current + draft + daily + (past.length ? card("Goal history", `<ul>${past.map(item =>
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
        <button class="button" type="button" data-coach-tab="${section}">Try again</button>`) : data ? (section === "goal" ? goalPage() : todayPage()) :
        '<p role="status">Loading coach…</p>'}</div>`;
  }

  main.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-coach-tab]");
    const history = event.target.closest("[data-coach-history]");
    if (!tab && !history) return;
    if (tab) section = tab.dataset.coachTab;
    data = null;
    notice = "";
    const url = history?.dataset.coachHistory ? `/goal?goal_id=${encodeURIComponent(history.dataset.coachHistory)}` : undefined;
    load(url);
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

  return {page};
})();
