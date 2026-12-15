"use strict";

const lifeOSConnections = (() => {
  const tabs = {
    accounts: "Accounts", important: "Important mail", gmail: "Gmail",
    drive: "Drive", calendar: "Calendar",
  };
  const serviceNames = { gmail: "Gmail", drive: "Google Drive", calendar: "Google Calendar" };
  const model = {
    setup: null, section: "accounts", account: "", query: "", cursor: "", offset: 0, anchor: null,
    days: 30, calendar: "primary", calendars: [], items: null, next: null,
    error: "", loading: false, requestId: 0, oauth: null,
  };

  function action(label, glyph, name, value = "", style = "") {
    return `<button type="button" class="button ${style}" data-connection-action="${name}" data-value="${esc(value)}">${icon(glyph)}${label}</button>`;
  }

  function active() {
    return state.page === "connections";
  }

  function repaint() {
    if (active()) render();
  }

  function readResult() {
    const url = new URL(location.href);
    if (!url.searchParams.has("google")) return;
    const connected = url.searchParams.get("google") === "connected";
    model.oauth = { connected, message: connected ? "Google account connected. Important-mail import will start automatically."
      : url.searchParams.get("message") || "Google could not complete authorization." };
    url.searchParams.delete("google");
    url.searchParams.delete("message");
    history.replaceState(null, "", url);
  }

  async function refreshSetup() {
    model.loading = true;
    model.error = "";
    try {
      model.setup = await api("/v1/connections");
      const accounts = model.setup.google.accounts;
      if (model.account && !accounts.some((account) => account.id === model.account)) model.account = "";
      if (!model.account && ["gmail", "drive"].includes(model.section)) model.account = accounts[0]?.id || "";
    } catch (error) {
      model.error = error.message;
    } finally {
      model.loading = false;
      repaint();
    }
  }

  function page() {
    if (!model.setup && !model.loading && !model.error) {
      readResult();
      queueMicrotask(() => {
        if (!model.loading) refreshSetup();
      });
    }
    const setup = model.setup;
    const accounts = setup?.google.accounts || [];
    const available = accounts.length > 0;
    const navigation = Object.entries(tabs).map(([id, label]) =>
      `<button type="button" class="tab" data-connection-action="tab" data-value="${id}"
        aria-pressed="${model.section === id}" ${id !== "accounts" && !available ? "disabled" : ""}>${label}</button>`
    ).join("");
    return `${heading("Connections", "Manage your Google accounts and WhatsApp assistant.",
      setup?.google.enabled && accounts.length < 3 ? action("Connect Google", "plus", "connect", "", "primary") : "")}
      ${model.oauth ? `<p class="connection-notice ${model.oauth.connected ? "" : "problem"}" role="status">${esc(model.oauth.message)}</p>` : ""}
      ${model.error ? `<p class="connection-notice problem" role="alert">${esc(model.error)} ${action("Retry", "refresh-cw", "refresh", "", "ghost small")}</p>` : ""}
      <div class="content-stack">
        <nav class="panel connection-tabs" aria-label="Google and WhatsApp sections">${navigation}</nav>
        ${setup ? (model.section === "accounts" ? accountsView(setup) : browserView(accounts))
          : (model.loading || !model.error ? '<div class="loading-state"><div class="spinner"></div><p>Loading connections…</p></div>' : "")}
      </div>`;
  }

  function accountsView(setup) {
    const { google, whatsapp, preview } = setup;
    const accountRows = google.accounts.map((account) => {
      const status = account.reconnect ? "Reconnect needed" : account.error ? "Sync needs attention"
        : account.backfill_complete ? "Connected" : "Importing important mail";
      return `<li class="log-row connection-row">${tile("mail", "blue")}<div class="row-content">
        <strong class="row-title">${esc(account.email)}</strong>
        <div class="row-meta">${esc(status)}${account.last_sync ? ` · Last checked ${relativeDate(account.last_sync)}` : ""}</div>
        ${account.error ? `<p class="log-notes">${esc(account.error)}</p>` : ""}
        </div><div class="connection-actions">
          ${account.reconnect ? "" : action("Sync now", "refresh-cw", "sync", account.id, "ghost small")}
          ${action("Reconnect", "plug-2", "connect", account.id, "small")}
          ${action("Disconnect", "unlink", "disconnect", account.id, "ghost small")}
        </div></li>`;
    }).join("");
    const googleDetail = accountRows ? `<ul class="rows">${accountRows}</ul>` : empty(
      preview ? "Google setup runs on your CompanionOS server" : "No Google accounts connected",
      google.error || (google.enabled ? "Connect up to three accounts. You’ll choose permissions on Google."
        : "Add the Google OAuth settings and integration key to your CompanionOS server to connect accounts."),
      google.enabled ? action("Connect Google", "plus", "connect", "", "primary") : "", "plug-2");
    const statusLabels = {
      unconfigured: "Business Cloud API setup required",
      unverified: "Phone number unverified",
      connected: "Business Cloud API connected",
      failed: "Phone number verification failed",
      expired: "Phone number verification expired",
    };
    const whatsAppDetail = whatsapp.configured
      ? `<p>${whatsapp.window_open ? "Your WhatsApp conversation window is open."
          : whatsapp.template ? "An outbound template is configured." : "Send CompanionOS a message to open a reply window. Proactive alerts outside that window require an approved template."}</p>
         <p>${whatsapp.pending} queued · ${whatsapp.waiting} waiting for a conversation · ${whatsapp.dead_letter ?? 0} dead-lettered</p>
         <p>${whatsapp.accepted ?? 0} accepted · ${whatsapp.sent ?? 0} sent · ${whatsapp.delivered ?? 0} delivered · ${whatsapp.read ?? 0} read · ${whatsapp.failed} failed</p>`
      : `<p>${esc(whatsapp.error || "Add your WhatsApp Business Cloud API settings to the CompanionOS server. CompanionOS accepts commands from your configured owner number.")}</p>`;
    return `
      <div class="track-grid connection-services">
        ${serviceCard("Gmail", "mail", "orange", "Search your mailbox and import messages Google marked important or starred.")}
        ${serviceCard("Google Drive", "hard-drive", "teal", "Find files across your connected accounts and open them in Google Drive.")}
        ${serviceCard("Google Calendar", "calendar-days", "blue", "See upcoming events together or choose a calendar to browse.")}
      </div>
      ${panel("Google accounts", `${google.accounts.length} of 3 connected · Read-only access`,
        action("Refresh", "refresh-cw", "refresh", "", "ghost small"), googleDetail)}
      ${panel("WhatsApp", statusLabels[whatsapp.status] || statusLabels.unconfigured,
        whatsapp.configured ? action("Verify phone number", "refresh-cw", "verify-whatsapp", "", "ghost small") : "", `
        <div class="settings-body whatsapp-setup">${whatsAppDetail}
        <div class="connection-commands" aria-label="Supported WhatsApp commands">
          ${["Summary", "Important mail", "Find mail <query>", "Calendar", "Find files <name>", "Add task <title>", "Completed DevOps Day 13"].map((command) => `<code>${esc(command)}</code>`).join("")}
        </div></div>`)}`;
  }

  function serviceCard(title, glyph, tone, content) {
    return `<article class="panel track"><div class="track-title">${tile(glyph, tone)}
      <div><h3>${title}</h3><p>${content}</p></div></div></article>`;
  }

  function relativeDate(date) {
    const value = new Date(date);
    if (Number.isNaN(+value)) return "";
    return new Intl.DateTimeFormat("en", {
      month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
      timeZone: state.data.settings.timezone,
    }).format(value);
  }

  function browserView(accounts) {
    const section = model.section;
    const usesSearch = section === "gmail" || section === "drive";
    const accountFilter = `<select data-connection-input="account" aria-label="Google account">
      ${usesSearch ? "" : `<option value="">All accounts</option>`}
      ${accounts.map((account) => `<option value="${esc(account.id)}" ${model.account === account.id ? "selected" : ""}>${esc(account.email)}</option>`).join("")}
    </select>`;
    const search = usesSearch ? `<form id="connection-search" class="connection-search">
      ${icon("search")}<input type="search" name="query" maxlength="${section === "drive" ? 180 : 400}" aria-label="Search ${serviceNames[section]}" value="${esc(model.query)}" placeholder="${section === "gmail" ? "Search Gmail, e.g. from:example.com" : "Search file names"}">
      <button class="button small" type="submit">Search</button></form>` : "";
    const calendarOptions = section === "calendar" ? `
      ${model.account && model.calendars.length ? `<select data-connection-input="calendar" aria-label="Calendar">
        ${model.calendars.map((calendar) => `<option value="${esc(calendar.id)}" ${calendar.id === model.calendar ? "selected" : ""}>${esc(calendar.title)}</option>`).join("")}</select>` : ""}
      <select data-connection-input="days" aria-label="Calendar range">${[7, 30, 90].map((days) =>
        `<option value="${days}" ${days === model.days ? "selected" : ""}>Next ${days} days</option>`).join("")}</select>` : "";
    const title = section === "important" ? "Important mail" : serviceNames[section];
    const subtitle = section === "important" ? "Imported from Google’s Important and Starred labels, plus mail you save."
      : section === "calendar" ? "Upcoming events across your connected calendars."
      : section === "gmail" ? "Browse regular Gmail messages, including archived mail."
      : "Files visible to the selected account.";
    const source = accounts.find((account) => account.id === model.account)?.email;
    return panel(title, subtitle, action("Refresh", "refresh-cw", "reload", "", "ghost small"), `
      <div class="filters connection-filters">${accountFilter}${calendarOptions}${search}</div>
      ${model.loading && !model.items ? '<div class="loading-state"><div class="spinner"></div><p>Loading records…</p></div>'
        : model.items?.length ? `<ul class="rows">${model.items.map((item) => recordRow(item, section, source)).join("")}</ul>`
        : empty("No records to show", "Try another account, search, or date range.", "", "search")}
      ${model.next != null && !model.loading ? `<footer class="panel-footer">${action("Load more", "chevrons-down", "more", "", "ghost small")}</footer>` : ""}`);
  }

  function recordRow(item, section, source) {
    const email = item.account_email || source || "";
    if (section === "gmail" || section === "important") {
      return `<li class="log-row connection-row">${tile(item.unread ? "mail" : "mail-open", item.important ? "orange" : "blue")}
        <div class="row-content"><button type="button" class="row-title" data-connection-action="message"
          data-value="${esc(item.message_id)}" data-account="${esc(item.account_id || model.account)}">${esc(item.subject)}</button>
          <div class="row-meta">${esc(item.sender)} · ${esc(email)} · ${esc(relativeDate(item.received))}</div>
          <p class="log-notes">${esc(item.snippet)}</p></div></li>`;
    }
    if (section === "drive") {
      const title = item.url ? `<a class="row-title" target="_blank" rel="noopener noreferrer" href="${esc(item.url)}">${esc(item.title)}</a>`
        : `<strong class="row-title">${esc(item.title)}</strong>`;
      return `<li class="log-row">${tile("file", "teal")}<div class="row-content">${title}
        <div class="row-meta">${esc(email)}${item.modified ? ` · Modified ${esc(relativeDate(item.modified))}` : ""}</div></div></li>`;
    }
    const starts = item.start?.length === 10 ? fmt(item.start, { weekday: "short", month: "short", day: "numeric" })
      : relativeDate(item.start);
    const title = item.url ? `<a class="row-title" target="_blank" rel="noopener noreferrer" href="${esc(item.url)}">${esc(item.title)}</a>`
      : `<strong class="row-title">${esc(item.title)}</strong>`;
    return `<li class="log-row">${tile("calendar", "blue")}<div class="row-content">${title}
      <div class="row-meta">${esc(starts)}${item.start?.length === 10 ? " · All day" : ""} · ${esc(email)}${item.calendar ? ` · ${esc(item.calendar)}` : ""}</div>
      ${item.location ? `<p class="log-notes">${esc(item.location)}</p>` : ""}</div></li>`;
  }

  function queryPath() {
    const params = new URLSearchParams();
    const { section, account, offset, query, cursor, days, calendar, anchor } = model;
    const prefix = `/v1/google/accounts/${encodeURIComponent(account)}`;
    if (section === "important") {
      if (account) params.set("account_id", account);
      params.set("offset", offset);
      return `/v1/google/important?${params}`;
    }
    if (cursor) params.set("cursor", cursor);
    if (section === "calendar") {
      params.set("days", days);
      if (account) {
        if (anchor) params.set("anchor", anchor);
        params.set("calendar_id", calendar);
      }
      return `${account ? `${prefix}/events` : "/v1/google/agenda"}?${params}`;
    }
    if (query) params.set("q", query);
    return `${prefix}/${section === "gmail" ? "mail" : "drive"}?${params}`;
  }

  async function loadItems({ append = false, calendarChange = false } = {}) {
    const id = ++model.requestId;
    model.loading = true;
    model.error = "";
    if (!append) {
      model.items = null;
      model.cursor = "";
      model.offset = 0;
      model.anchor = null;
      model.next = null;
    }
    repaint();
    try {
      if (calendarChange && model.section === "calendar" && model.account) {
        const response = await api(`/v1/google/accounts/${encodeURIComponent(model.account)}/calendars`);
        if (id !== model.requestId) return;
        model.calendars = response.items;
        model.calendar = response.items.find((calendar) => calendar.primary)?.id || response.items[0]?.id || "primary";
      }
      const result = await api(queryPath());
      if (id !== model.requestId) return;
      model.items = append ? [...model.items, ...result.items] : result.items;
      model.next = result.next_cursor ?? result.next_offset ?? null;
      model.anchor = result.anchor ?? null;
      if (result.unavailable?.length) model.error = `Couldn’t load some calendars: ${result.unavailable.join(", ")}.`;
      if (result.more) model.error += " Open an individual calendar to see more events.";
    } catch (error) {
      if (id === model.requestId) model.error = error.message;
    } finally {
      if (id === model.requestId) {
        model.loading = false;
        repaint();
      }
    }
  }

  async function messageDialog(account, messageId) {
    openDialog("Gmail message", '<div class="loading-state"><div class="spinner"></div><p>Reading message…</p></div>');
    try {
      const message = await api(`/v1/google/accounts/${encodeURIComponent(account)}/mail/${encodeURIComponent(messageId)}`);
      if (!dialog.open) return;
      openDialog("Gmail message", `<div class="dialog-form">
        <div><strong class="row-title">${esc(message.subject)}</strong><p class="row-meta">${esc(message.sender)} · ${esc(relativeDate(message.received))}</p></div>
        <div class="message-body">${esc(message.body)}</div>
        <div class="dialog-actions">${action("Save as important", "bookmark-plus", "save", messageId, "primary")}</div></div>`);
      dialog.querySelector("[data-connection-action=save]").dataset.account = account;
    } catch (error) {
      if (dialog.open) openDialog("Gmail message", `<div class="dialog-form"><p role="alert">${esc(error.message)}</p></div>`);
    }
  }

  function selectTab(name) {
    model.requestId++;
    model.loading = false;
    model.section = name;
    model.account = ["gmail", "drive"].includes(name) ? model.setup.google.accounts[0]?.id || "" : "";
    model.query = "";
    model.calendars = [];
    model.calendar = "primary";
    if (name === "accounts") refreshSetup();
    else loadItems();
  }

  document.addEventListener("click", async (event) => {
    const target = event.target.closest("[data-connection-action]");
    if (!target || !active()) return;
    const { connectionAction: kind, value, account } = target.dataset;
    try {
      if (kind === "tab") selectTab(value);
      if (kind === "refresh") model.section === "accounts" || !model.setup ? await refreshSetup() : await loadItems();
      if (kind === "reload") await loadItems();
      if (kind === "more") {
        if (typeof model.next === "number") model.offset = model.next;
        else model.cursor = model.next;
        await loadItems({ append: true });
      }
      if (kind === "connect") {
        target.disabled = true;
        const result = await api("/v1/google/authorize", "POST", { account_id: value || null });
        location.assign(result.url);
      }
      if (kind === "verify-whatsapp") {
        target.disabled = true;
        const result = await api("/v1/whatsapp/verify", "POST");
        notify(result.status === "connected" ? "WhatsApp phone number verified." : "WhatsApp verification failed.", result.status !== "connected");
        await refreshSetup();
      }
      if (kind === "sync") {
        await api(`/v1/google/accounts/${encodeURIComponent(value)}/sync`, "POST");
        notify("Google sync queued.");
        await refreshSetup();
      }
      if (kind === "disconnect") {
        const email = model.setup.google.accounts.find((entry) => entry.id === value)?.email || "this account";
        openDialog("Disconnect Google account", `<div class="dialog-form">
          <p>Disconnect ${esc(email)} and remove its saved mail and queued alerts from CompanionOS?</p>
          <div class="dialog-actions"><button class="button" data-action="close" type="button">Cancel</button>
          ${action("Disconnect account", "unlink", "confirm-disconnect", value, "primary")}</div></div>`);
      }
      if (kind === "confirm-disconnect") {
        target.disabled = true;
        await api(`/v1/google/accounts/${encodeURIComponent(value)}`, "DELETE");
        dialog.close();
        notify("Google account disconnected.");
        await refreshSetup();
      }
      if (kind === "message") await messageDialog(account, value);
      if (kind === "save") {
        await api(`/v1/google/accounts/${encodeURIComponent(account)}/mail/${encodeURIComponent(value)}/save`, "POST");
        dialog.close();
        notify("Saved to Important mail.");
      }
    } catch (error) {
      target.disabled = false;
      notify(error.message, true);
    }
  });

  document.addEventListener("change", (event) => {
    const input = event.target.dataset.connectionInput;
    if (!input || !active()) return;
    model[input] = input === "days" ? Number(event.target.value) : event.target.value;
    if (input === "account") {
      model.calendar = "primary";
      model.calendars = [];
    }
    loadItems({ calendarChange: input === "account" });
  });

  document.addEventListener("submit", (event) => {
    if (event.target.id !== "connection-search") return;
    event.preventDefault();
    model.query = event.target.elements.query.value.trim();
    loadItems();
  });

  return { page };
})();
