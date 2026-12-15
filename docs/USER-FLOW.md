# CompanionOS user flows

**Snapshot** · Phase 1 application at `ed49be8`, merged into the base for this documentation. The app is a single-owner workspace for tasks, research, learning, personal logs, Google browsing, and an opt-in goal and coaching workflow. The browser handles setup, editing, approval, and data controls. The configured WhatsApp number handles supported commands, replies, and proactive messages.

**Evidence labels** · **VERIFIED** means the step is visible in the cited implementation, local mock runtime, or existing automated test. A **code** label means behavior was traced in the implementation, even if there is no dedicated test. **INFERRED** marks a consequence or suggested recovery derived from those rules. **NOT TESTED** marks a scenario without an execution check for this documentation. Web and provider examples use synthetic fixtures. The offline [verification report](../audit/05-phase1-verification.md) records prior broader checks.

## 1. Overview and screen map

| Channel | VERIFIED capability |
| --- | --- |
| Browser workspace | **Overview**, **Tasks**, **Research**, **Learning**, **Ibadah**, **Fitness**, workspace **Settings**, and global **Search**. |
| Connections | **Connections** manages accounts and WhatsApp verification. **Important mail**, **Gmail**, **Drive**, and **Calendar** browse connected data. |
| Coach | **Today**, **Goal**, **Suggestions**, **Settings**, and **Activity**. Goal approval enables the daily coaching cycle. |
| WhatsApp | Signed owner messages reach a command parser and the SQL job queue. It replies to known commands and delivers scheduled coach or Google alerts when eligible. |
| Services and storage | FastAPI reads and writes SQL. The server configuration uses PostgreSQL via Compose, with a local SQLite fallback. Google OAuth and APIs serve read-only account views. The coach uses a deterministic mock by default and can use a configured OpenAI adapter. |

```mermaid
flowchart LR
    %% VERIFIED in the Phase 1 source. External traffic was mocked.
    O["Owner"]
    B["Browser dashboard<br/>Workspace · Connections · Coach"]
    H["Owner's WhatsApp handset"]
    P["Meta Business Cloud API"]
    A["FastAPI<br/>Owner session and JSON routes"]
    C["Coach scheduler and fixed command router"]
    D[("SQL database<br/>Workspace · Coach · OAuth · Outbox")]
    X["Google OAuth and<br/>read-only Gmail, Drive, Calendar"]
    M["Deterministic mock by default<br/>Optional OpenAI adapter"]
    W["Delivery worker"]
    O --> B
    O --> H
    B <-->|"session and requests"| A
    A <--> D
    A <-->|"consent, browse and refresh"| X
    X -->|"polled changes"| A
    A --> C
    C <-->|"bounded summary and structured choice"| M
    C -->|"coach state and proposals"| D
    P -->|"signed commands and receipts"| A
    D -->|"queued jobs"| W
    W -->|"reply or template"| P
    H <--> P
```

Sources [navigation and shell](../static/index.html), [workspace rendering](../static/app.js), [coach UI](../static/coach.js), [integrations](../app/integrations.py), [database](../app/db.py).

## 2. Entry, setup, and first use

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| E1 · **VERIFIED** browser/test | Open the app and enter the configured owner access token. | **Sign in to CompanionOS**, then the requested workspace view. | `POST /v1/session` checks the configured secret and sets a signed, HTTP-only, same-site cookie valid for 12 hours. HTTPS deployment can set Secure. The session is cookie-based, with no session row. | Incorrect token gives `401` and an inline error. Re-enter the correct value privately. A failed initial dashboard load shows **Workspace unavailable** and **Retry**. |
| E2 · **VERIFIED** browser/code | Explore **Overview** after first sign-in. | Counts for open and due work, task and milestone previews, learning tracks. | A new DB has workspace settings, programme tracks, and seeded milestone rows. Demo mode adds synthetic examples. The page reads aggregates and bounded previews. | If the dashboard cannot load, use **Retry**. An expired session on reload returns to sign-in. |
| E3 · **VERIFIED** browser/test | Open **Connections** and choose **Connect Google**. | Google consent, then **Connections** with the account and import status. | The registered browser origin must match. The server creates a short-lived OAuth state and PKCE verifier, checks the callback state and signed-in owner, validates identity and the read-only Gmail, Drive metadata and Calendar scopes, and stores encrypted credentials for up to three accounts. The worker begins import. | Missing server setup disables access. Origin mismatch, denied or incomplete consent, mismatched state, or exceeding the account cap prevents linking. Use the registered origin, restart consent, grant the required read-only scopes, or free a slot. Real consent **NOT TESTED** here. |
| E4 · **VERIFIED** browser/test | After operator setup, choose **Verify phone number** under **Connections → WhatsApp**. | Setup required, unverified, connected, failed, or expired. Queued/waiting and receipt counts appear when configured. | A Graph lookup verifies the configured phone-number ID. The verification record is keyed by configuration fingerprint and is valid for 24 hours. Meta webhook subscription verification is a separate challenge request. | Check server configuration, sender permission and token, then verify again. Connected confirms the phone ID lookup. Live handset delivery **NOT TESTED** here. |
| E5 · **VERIFIED** browser/test | Save **Workspace name** and **Time zone** in workspace **Settings**. | **Preferences saved.** Dashboard date and formatting follow the stored time zone. | `PUT /v1/settings` validates the name and IANA zone, updates `settings`, and writes an audit event. Coach times use the same zone. | An invalid time zone produces an inline error. Enter a supported zone such as `Etc/UTC` and save. |
| E6 · **VERIFIED** browser/test/code | In **Coach → Settings**, choose tone, quiet start/end, morning and evening times, daily nudge cap, pause and data-sharing switches. | **Save coach settings** with confirmation or error. | Updates `coach_settings` and logs the change. Defaults are gentle, quiet 21:00–07:00, morning 08:00, evening 19:00, one daily nudge, task data on, and goal/check-in sharing off. The cap accepts 0–4. Equal quiet times remove the quiet window. | Invalid time, cap, or morning at/after evening is rejected. Correct the values and save. Coaching messages also require an active goal. |
| E7 · **VERIFIED** browser/test | Use **Sign out** in workspace **Settings**. | Sign-in form. | `DELETE /v1/session` clears the cookie. Workspace records remain on the server. | If the request fails, the UI shows an error. Retry or reload to check session state before leaving. |
| E8 · **VERIFIED** code/test | Open a trusted preview or the separate static demo if provided. | Preview workspace. Trusted server preview disables the integration services and the coach route returns unavailable. The sibling static demo stores its sample changes in the browser. | Normal owner-cookie checks are bypassed only in trusted server preview mode, which expects upstream access control. Preview behavior differs by deployment type. | Use a normal owner-token server with a database for Phase 1 coaching, external connections, and durable records. |

Sources [workspace session and settings](../app/main.py), [cookie checks](../app/security.py), [seed](../app/seed.py), [Connections UI](../static/connections.js), [OAuth and verification routes](../app/integration_routes.py), [Google service](../app/google_service.py), [coach controls](../app/coach_routes.py), [Chromium flows](../audit/tests/browser_flows.py). [Sign-in diagram](flows/02-sign-in-setup.mmd).

## 3. Core feature flows

### Tasks

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| T1 · **VERIFIED** browser/test | Open **Tasks**, choose All tasks, Due today, Upcoming or Completed, optionally pick a category, then page. | Filtered task rows with category, date, priority and notes. | The browser requests pages of 25. **Due today** includes incomplete overdue tasks. Upcoming requires an incomplete task with a later date. Reads only. | Empty results show an empty state. Change the filter or create a task. A failed read exposes retry. |
| T2 · **VERIFIED** browser/test | Choose **New task** or open a task title. Enter title, category, priority, optional date and notes. | Create/Edit task dialog and success toast. | `POST /v1/tasks` or `PATCH /v1/tasks/{task_id}` writes `tasks` and `audit_events`. Clear the due date to save it as empty. | Missing/invalid fields stay in the form with an error. A missing task cannot be edited. Reload after a successful edit if refreshing fails. |
| T3 · **VERIFIED** browser/test | Click a task’s Complete or Reopen control. | **Task completed** or **Task reopened**; the row may change filters. | Explicit owner action toggles completion and timestamp in `tasks`. A changed state is audited. Replaying the same completion endpoint causes no new transition. | Inspect Completed or All tasks if the item disappears from the current view. Failed actions produce an error toast. |

### Research milestones and diary

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| R1 · **VERIFIED** browser/test/code | Open **Research**, create or select a milestone, and save title, deadline, notes or completion. | Milestone list with status and completed count, then a creation or update confirmation. | Create or replace typed milestone fields through `/v1/research/milestones`; writes `milestones` and `audit_events`. Opening and paging are reads. | Title and date are required. Correct the form, or reopen the list if the milestone no longer exists. |
| R2 · **VERIFIED** browser/test | In **Research diary**, choose **Add note** and enter title, date, optional minutes and notes. | The diary entry appears and **Entry saved.** | `POST /v1/research/logs` appends `activity_logs` with kind `research` and an audit event. | Validation failures stay in the dialog. Correct date or duration, then save. Editing and deleting diary entries have no implemented flow. |

### Learning log

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| L1 · **VERIFIED** browser/test | Open **Learning**. Choose **Log progress** or a track’s Log button. Submit programme, day, Completed/Attempted/Failed, minutes and notes. | A confirmation for the programme and day, refreshed track and history. | An attempt writes `challenge_attempts` and `audit_events`. A repeated same browser event and payload returns the saved row. A payload conflict on the same event ID gives `409`. | Check challenge range, status, required fields and durations. If an event appears to have saved, reload and inspect history before logging again. |
| L2 · **VERIFIED** browser/code | Filter All programmes, DevOps, or MLOps and page through history. | Historical attempts and progress cards. | Distinct completed challenge days determine the progress count and first unfinished day. Reading changes no records. | Use the programme filter or reload after a failed request. An attempted or failed day does not count as completed. |

### Ibadah and fitness logs

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| I1 · **VERIFIED** browser/test | Open **Ibadah → Log habit**, enter title, date, minutes and notes. | Habit log with the new dated entry. | `POST /v1/habits/log` appends an `activity_logs` row of kind `ibadah` and an audit event. This is separate from Coach habits. | Correct invalid title, date or duration. Browse the existing log if saving was interrupted. |
| F1 · **VERIFIED** browser/test | Open **Fitness → Log workout**, enter title, date, minutes and notes. | Workout log with the new entry. | `POST /v1/fitness/workouts` appends an `activity_logs` row of kind `fitness` and an audit event. | Correct invalid fields. There are no workout edit/delete or exercise-metric controls in this view. |

### Search, preferences and workspace JSON

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| S1 · **VERIFIED** browser/test/code | Open **Search workspace** or press Ctrl+K / Cmd+K. Type a page, task or milestone term and pick a result. | Page matches and up to 15 displayed results. Enter selects the first result and Down moves focus to it. | Pages are matched client-side. `/v1/search` matches task and milestone titles plus type labels. A page opens directly or the task/milestone editor opens. Searching does not write general or provider records. | Shorten the search or try another term. A failed search displays an error. Closing a filled Chromium search can require a second Escape after the first clears it. |
| S2 · **VERIFIED** browser/test | Save the workspace name or time zone. | Preference confirmation. | See E5. Coach preferences are a separate form. | Correct bad name/zone and retry. |
| S3 · **VERIFIED** browser/test/code | Choose **Settings → Export records**. | Browser downloads `lifeos-export.json`. | Owner endpoint snapshots workspace settings, task and research data, learning, activity, and audit events. It makes no persistent write. Coach and provider data have separate storage. | Sign in if the download is refused. Use **Coach → Activity → Export coach data** for coach records. There is no app JSON-import workflow. |

Sources [workspace UI](../static/app.js), [core routes](../app/main.py), [input schemas](../app/schemas.py), [core tests](../tests/test_core.py), [browser flows](../audit/tests/browser_flows.py).

### Gmail, Drive, Calendar, and account lifecycle

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| G1 · **VERIFIED** browser/test | Open **Gmail**, select one account, search using Gmail syntax, and open a message. | Search results and the **Gmail message** dialog with available text. | Read-only API, paged with a provider cursor. The server extracts text from available MIME content. Reads can refresh account credentials. | A removed message gives not available. Close the dialog, refresh results or reconnect the account. |
| G2 · **VERIFIED** browser/test | Select **Save as important**, then open **Important mail**. Filter by account if desired. | **Saved to Important mail**, together with imported Important/Starred items. | Manual save upserts `google_saved_mail` and flags it as manually saved. The aggregation pages 30 rows at a time. It does not change Gmail labels. | If provider read fails or the message is gone, retry from the connected account when available. |
| G3 · **VERIFIED** browser/test/code | Open **Drive**, choose one account, search by file name, page, and open a linked file in Google. | File title, account, modified time and link when available. | Reads Drive metadata and allows links to supported Google hosts. Provider data is not copied into Coach. | Check the selected account and sharing permissions. Refresh, reconnect or use Google directly for open/edit rights. |
| G4 · **VERIFIED** browser/test/code | Open **Calendar**. Choose All accounts or one account/calendar, then Next 7, 30, or 90 days. | Ordered upcoming entries with source/calendar, date/time or all-day status and a link when supplied. | All-accounts agenda queries selected/primary calendars. Single-account browsing can paginate. Read-only requests may refresh access. | Partial failures list unavailable sources. Switch to an individual calendar for more entries, change range, refresh or reconnect. |
| G5 · **VERIFIED** code/test | Choose **Sync now** and later **Refresh** on Connections. | **Google sync queued**, followed by an import/connection status and **Last checked** when refreshed. | Updates `google_accounts.next_poll`. Gmail polling uses a history checkpoint and backfill for existing important items. New incoming additions can create deduplicated WhatsApp jobs. Optional Drive/primary Calendar polling can also create alerts. | A reconnect-needed account does not show Sync now. API rejects that state with `409`. If a history checkpoint expires, the service re-seeds it and backfills important mail. Inspect Gmail directly for a gap in alerts. |
| G6 · **VERIFIED** test/code | Choose **Reconnect** and sign into the original Google account. | Consent, then Connections for the same account. | Refreshes the stored grant if Google identity matches. Normal reads already attempt refresh when the access token is within 60 seconds of expiry. Revoked access can set `reconnect`. | Selecting a different identity is rejected. Restart reconnect with the original test identity. Live revoke and consent **NOT TESTED** here. |
| G7 · **VERIFIED** test/code | Choose **Disconnect**, read the confirmation and confirm, or cancel. | Account disappears after **Google account disconnected.** | Revokes the stored provider refresh grant, deletes the linked account, its saved mail and account-linked jobs, and writes an audit event. An upstream error other than the handled `400` can abort the transaction. | Cancel preserves the account. If disconnect fails, check configuration/provider and retry. Previously delivered copies are outside this operation. |

Sources [connection screens](../static/connections.js), [integration API](../app/integration_routes.py), [Google service](../app/google_service.py), [provider requests](../app/google_api.py), [Google and WhatsApp setup](integrations.md), [mock contracts](../audit/tests/test_contracts_and_recovery.py).

### Who I want to be

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| C1 · **VERIFIED** browser/test | Open **Coach → Goal** and enter a goal title. | **Who I want to be**, draft status, first question. | Creates one draft in `goals`, and logs creation. The newest goal must be ended before another can be started. | Empty/oversized titles fail validation. Finish/end the current goal or reload if the screen is stale. |
| C2 · **VERIFIED** browser/test | Answer the displayed question. Continue through routine, obstacles, realistic time and success criteria. | The next question after each save. Reload shows the current unanswered prompt from saved answers. | The server checks question order and updates `goals.answers`. After answer four it saves a draft in `goal_plans`. The optional AI call returns a strategy; the app renders the actual draft. | An out-of-order answer returns a conflict. Reload and answer the current question. A provider failure uses the default plan. |
| C3 · **VERIFIED** browser/test | Edit and save four weekly themes, three to five daily habits, and one to five task connections. | **30-day plan** remains draft until explicitly approved. | Updates only the draft `goal_plans.content` and the coach action log. | Fill the required line counts and keep each line within 120 characters. An ended or approved draft is no longer editable. |
| C4 · **VERIFIED** browser/test | Choose **Approve 30-day plan**. | Approved plan, active goal and daily habits. | Sets plan approval time, activates `goals`, sets local start date and inserts distinct habit titles. Repeating approval is safe. | Refresh if the goal/plan changed. Ended goals cannot approve a draft. |
| C5 · **VERIFIED** test/code | **Pause goal**, **Resume goal**, or **End goal**; open an ended goal in history. | Paused, active or ended status. Historical goals remain readable. | Updates `goals` and logs the transition. Pause and end cancel pending/waiting coach jobs. End saves the local end date. | An invalid transition is rejected. Reload and use the actions shown for the current status. Ending frees the slot for the next goal. |

### Coach habits and streaks

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| H1 · **VERIFIED** browser/test | Choose **Log habit** in Coach Goal or Today. | **Logged today**, **Best streak**, **This week** and, on Goal, **Total**. | A unique `habit_logs` entry is stored for the habit and local date. A replay on the same day adds no second row. Week count starts Monday. Best streak comes from the longest consecutive recorded span. | If a goal is paused/ended, logging is unavailable. Resume a paused goal. A missed day can interrupt a current run while preserving the historical best. |
| H2 · **VERIFIED** code/test | Use **Suggestions** to propose an additional habit. | Proposed habit waits for approval. | The `add_habit` action adds a row only after explicit approval against the still-active goal. | If undo would remove existing progress, the server rejects it. Review the habit’s recorded progress before deciding what to keep. |

Sources [goal UI](../static/coach.js), [goal transitions and streak logic](../app/coach_goals.py), [coach API](../app/coach_routes.py), [goal and habits acceptance tests](../audit/tests/test_coach_phase1.py). [Goal diagram](flows/03-goal-plan.mmd).

## 4. Daily coaching loop

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| D1 · **VERIFIED** mock/test/code | Keep a goal active and reach the configured morning time. | **Coach → Today → Morning brief** and, when eligible, a WhatsApp message. | With workers enabled, the coach checks approximately every 60 seconds. It runs from the local morning time up to but excluding evening, outside quiet hours. It writes one dated `coach_messages` row and action event, plus a `whatsapp_jobs` row when configured. The brief lists the goal, up to 3 incomplete tasks due today or earlier (date then priority ordering), up to 5 habits, and prompts for energy/sleep. | If there's no active goal, pause is on, workers are off, or the window is missed, there may be no brief. Check Goal, Coach Settings and server worker status. Without WhatsApp configured, the brief still appears in the app if the scheduler is enabled. |
| D2 · **VERIFIED** mock/test/code | Enter Energy 1–5, Sleep good/ok/bad, Wins, or Blockers in Today, or use the corresponding WhatsApp commands. | The check-in fields redisplay after saving. WhatsApp returns a short confirmation per command. | One `checkins` row per local date. Fields supplied overwrite those fields; the web form sends its current values, including blank text or null options. The action logs field names. | Correct out-of-range values or unsupported command wording. Use the visible fields to confirm the save. |
| D3 · **VERIFIED** test/code | Report energy 1–2 or bad sleep and return to the next eligible brief. | A lighter new brief with up to 1 task and 2 habits. | Morning uses the most recent check-in from today or yesterday. A validated provider choice can also request a small-step brief. Today’s low energy or bad sleep suppresses additional nudges. The stored brief for the same day is not regenerated. | A late check-in cannot rewrite an existing brief. Continue in Today or adjust tomorrow’s settings. |
| D4 · **VERIFIED** mock/test/code | Leave one or more due tasks open after the morning brief. | An eligible nudge points to one due task and offers **Later** or **Skip**. | Nudges start at least 120 minutes after morning and stop 60 minutes before evening; successive records are at least 90 minutes apart. Cap is per local date and counts written nudge messages, including ones that may never deliver. The task toggle, quiet hours, today's check-in, defer and skip all gate creation. | If none appears, check cap, pause and quiet hours, open due tasks, and delivery state. A queued previous-day nudge expires when claimed. A new day uses its own date and cap. |
| D5 · **VERIFIED** mock/test | Reply `Done 1`, `Later` or `Skip`. | “Task 1 marked complete.”, “Nudges deferred for two hours.” or “Skipped nudges for today.” | **Done** resolves the number against the stored morning brief for the current local date, not a nudge or list position in Tasks. It is an explicit owner completion. Later/Skip set today’s `checkins` defer/skip values and cancel outstanding pending/waiting coach nudges. | A missing brief or invalid number produces a guidance reply. Complete the intended task in **Tasks**, or use today’s brief number. |
| D6 · **VERIFIED** mock/test/code | Reach evening with the goal still active. Reply with wins/blockers or consider the numbered proposal. | One evening prompt with optional **Approve N**/**Reject N**. A due-date proposal may appear if a qualifying task remains. | The evening run occurs from the configured evening minute through local day-end outside quiet hours. It can create or reuse one `pending` move-due suggestion for the first qualifying due task; a new proposal targets tomorrow. No due date changes at generation time. | Check day/time-zone and quiet settings if the prompt is absent. If the task changed or the proposal expired, draft a current suggestion from Coach. |
| D7 · **VERIFIED** code/test | Open **Coach → Today** or return to the Coach view. | Current-date brief, current check-in, latest goal’s habits and up to 20 recent coach messages, with delivery states when linked. | Reads stored messages, check-in and habit data. Provider receipt status overrides the linked job status for display. Messages without a job show **in app**. | **Try again** is shown if the read fails. Reopen or refresh to see recently dispatched messages. A missing morning card does not by itself prove no brief was created, because it is searched within those 20 rows. |

**VERIFIED · timing and deduplication.** The workspace time zone defines dates, weekday and schedule. Quiet windows can cross midnight and their end is exclusive. The dispatcher also checks quiet hours and defers a coach claim by five minutes. Morning, evening, weekly and numbered nudge rows use date-based unique keys. The optional outbox ID derives from the same key. Replays or concurrent scheduler runs use those keys to avoid duplicates.

Sources [scheduler and delivery gate](../app/coach_schedule.py), [task ranking and AI context](../app/coach.py), [WhatsApp coach commands](../app/coach_commands.py), [worker cadence](../app/integrations.py), [Coach Today API](../app/coach_routes.py), [daily mock and DST tests](../audit/tests/test_coach_phase1.py). [Daily sequence](flows/04-daily-loop.mmd).

## 5. Suggestions and approval

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| A1 · **VERIFIED** test/code | Draft an action with a reason in **Coach → Suggestions**, or let the evening worker propose a due-date move. | A numbered pending suggestion with a label and reason. | The server accepts only the four action variants below. It validates the target and saves `suggestions` plus a coach action event. Due and priority changes capture the previous value for later verification. | Correct missing inputs, pick an incomplete task, or activate an approved goal for a habit. Unsupported action types fail validation. |
| A2 · **VERIFIED** mock/test/code | Open the suggestions tab or send `Suggestions` on WhatsApp. | Dashboard shows up to 100 recent entries; WhatsApp returns up to 4 oldest pending entries with brief reasons. The evening reply can show one proposal number. | Dashboard derives effective expiry when reading. WhatsApp listing also persists timed-out states. The WhatsApp command replies with the current list and logs a reply. | Check the dashboard for a proposal beyond the WhatsApp list. An unknown suggestion number returns an explicit not-found reply. |
| A3 · **VERIFIED** test and WhatsApp mock | Select **Approve** or send `Approve N`. | The status becomes approved, or an explanatory error appears. | The decision lock serializes changes. The server checks pending status, current target and stored payload, then commits the mutation, decision time, undo snapshot, and audit records in the same transaction. | A finished/missing task, changed value, inactive goal, or invalid stored payload prevents approval. Reload and draft a new proposal from the current data. |
| A4 · **VERIFIED** mock/test/code | Select **Reject** or send `Reject N`. | Status becomes rejected. | Updates the suggestion and logs the decision without applying it. A repeat or contradictory decision against a decided item returns the existing status. | Review the current status. Draft a fresh suggestion if the original was already decided. |
| A5 · **VERIFIED** test/code | Leave a proposal pending for 48 hours. | The dashboard shows expired. A later decision returns expired rather than applying the action. | The dashboard derives the effective status from creation time. The scheduler, suggestion-list command and decisions can persist expiry and decision time. | A new suggestion is needed. The expired proposal cannot be approved through either channel. |
| A6 · **VERIFIED** test/code | Use **Undo** on an approved suggestion in the dashboard. | The item displays undone, or the operation reports a conflict. WhatsApp has no Undo command. | Checks that undo will not overwrite a later change or delete habit history. Successful undo marks `undone_at`, retains stored status `approved`, and adds audit history. A repeat is idempotent. | If undo conflicts, inspect the actual task or habit, then apply a separate owner-approved change as appropriate. |

| Exact action / evidence | Approval effect | Undo rule |
| --- | --- | --- |
| `move_due` · **VERIFIED** test/code | Replace a still-open task’s due date with the supplied date. | Restore the original date, including empty date, if the applied date still matches. |
| `priority` · **VERIFIED** test/code | Change a still-open task to High, Medium, or Low. | Restore the prior priority only when the applied value still matches. |
| `split` · **VERIFIED** test/code | Add 2–5 standalone task steps with inherited category, priority and due date. The original remains open. | Remove the added steps only if each retains its recorded fields, is incomplete and has blank notes. |
| `add_habit` · **VERIFIED** test/code | Add a habit to the recorded goal if it is still active. | Remove the added habit if title still matches and there is no habit log. |

Sources [suggestion schemas and persistence](../app/coach_suggestions.py), [owner API](../app/coach_routes.py), [WhatsApp decisions](../app/coach_commands.py), [allowlist and end-to-end tests](../audit/tests/test_coach_phase1.py). [Approval state diagram](flows/05-approval.mmd).

## 6. Weekly review, Activity, settings, and data

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| W1 · **VERIFIED** mock/test/code | Keep an active, unpaused goal through an eligible Sunday evening. Open **Coach → Goal**. | A weekly review with moved/blocked/pattern sections, next-week draft, and an optional WhatsApp summary. | Creates one weekly `goal_plans` draft, one weekly message plus optional job. Summaries use habit logs, check-in counts, and task results when task data is enabled. This path is deterministic. | If Sunday’s eligible evening window is missed, the scheduler has no later catch-up for that Sunday. Review Today and schedule settings. |
| W2 · **VERIFIED** test/code | Save 1–5 next-week lines, then **Approve next week**. | Draft becomes approved. A later morning brief during the following seven days can show the first approved line as focus. | Updates only the weekly plan and logs edits/approval. Weekly approval changes guidance, with no task mutation or added habit. | An ended goal or non-draft edit is rejected. Review the displayed status. |
| P1 · **VERIFIED** mock/test/code | Toggle **Pause coach** in Settings or send `Pause coach`; clear the switch or send `Resume coach` when ready. | The form shows saved state or WhatsApp confirms pause/resume. After a crisis pause, Settings shows the hold notice. | Global coach pause cancels queued pending/waiting coach messages and stops scheduling; it differs from one goal’s status. Explicit resume clears the crisis hold. The code still accepts explicit supported owner commands while paused. | An in-flight provider send can still complete. Verify the chosen goal is also active and check quiet hours when waiting for coaching to resume. |
| V1 · **VERIFIED** test/code | Open **Coach → Activity**, page with Older events/Newest events, and optionally **Export coach data**. | Chronological events in newest-first pages of 50, including model outcome, input/output counts and estimated cost when available. Export downloads `companionos-coach-export.json`. | Reads `coach_action_log` and serializes coach settings, goals/plans, habits/logs, check-ins, messages and suggestions. The export can contain the owner's own notes and undo data. | Sign in if refused. Keep exports in private storage. The browser does not offer a restore/import action. |
| V2 · **VERIFIED** test/code | Under Activity, type `DELETE COACH DATA` and choose **Delete all coach data**. | Form confirmation or error, then an empty Activity list. | Deletes coach data in dependent-table order. Deletes associated coach jobs and linked receipt rows, clears linked command bodies and keeps deduplication rows. Core tasks and previously approved core changes remain. | Wrong confirmation is rejected. Export first if a local record is needed. Already-delivered copies on WhatsApp are outside the operation. In-flight races **NOT TESTED**. |

Sources [weekly logic](../app/coach_review.py), [scheduler](../app/coach_schedule.py), [dashboard controls](../static/coach.js), [coach routes](../app/coach_routes.py), [weekly and deletion tests](../audit/tests/test_coach_phase1.py).

## 7. WhatsApp entry and delivery

| Step / evidence | You do | Screen or message | Behind the scenes and data saved | Failure → recovery |
| --- | --- | --- | --- | --- |
| Q1 · **VERIFIED** mock/test/code | After operator setup, send a supported text from the configured handset. | A command reply when delivery succeeds. | Meta posts a signed webhook. The server validates signature, configured phone-number ID, owner sender, text type, nonempty body/ID and time bounds. Valid messages are deduplicated by incoming ID and run in the ordered owner command stream. | An unknown handset or unsupported signed event gets no user reply. Check sender and phone configuration. Use **Help** for unknown command syntax. |
| Q2 · **VERIFIED** mock/test/code | Start a conversation or have the operator configure an approved template for proactive sends. | In-window text, out-of-window template, or **waiting for a conversation**. | Latest accepted inbound text opens a 24-hour window. Text outside the window requires a template for eligible alerts. With none, coach/Google alerts wait; the next qualifying inbound text wakes the queue. Stale commands expire. | Open the window from the allowed number; for coach messages also check pause and quiet hours. Real template and handset scenarios **NOT TESTED** here. |
| Q3 · **VERIFIED** mock/test/code | Observe counts in **Connections**, or the state of a coach message in **Today**. | Pending/queued, waiting, accepted, sent, delivered, read, failed, or dead-lettered as applicable. | A successful Graph confirmation stores `accepted` and a provider ID. Signed receipt events provide Sent/Delivered/Read/Failed. Receipts may already be present when acceptance is recorded. | Accepted alone does not establish that the handset received it. Check later or compare with the test handset. |
| Q4 · **VERIFIED** mock/test/code | Review a dead-letter indicator via the operator flow. | Aggregate dead-letter count or a linked coach message with dead-letter status. | Safe transport failures and HTTP 429 can retry at most six attempts. Ambiguous submission errors, confirmed terminal failure, or a stale worker lease can end in dead letter. A command change committed during preparation stays committed. | Inspect what actually arrived and the server’s operational status. The app does not provide a requeue button. Avoid resending a command blindly if its change might already have run. |

[Complete command reference, replies and errors](WHATSAPP-COMMANDS.md) · [WhatsApp state diagram](flows/06-whatsapp-delivery.mmd).

Sources [webhook routes](../app/integration_routes.py), [dispatch and receipt ranking](../app/whatsapp.py), [contract and recovery tests](../audit/tests/test_contracts_and_recovery.py).

## 8. Safety and failure paths

| Trigger / evidence | You see | Behind the scenes and data saved | Recovery or limit |
| --- | --- | --- | --- |
| X1 · **VERIFIED** mock/test/code · AI request fails or returns invalid data | A local default draft or plain scheduled brief. Activity can show a fallback event. | Plan strategy and brief emphasis use strict enum schemas. Unexpected keys, values and malformed output fail validation. Provider errors are contained. `coach_action_log` stores purpose, provider, outcome, token counts and optional estimated cost. | Continue with the template. Check provider configuration and usage logs before opting into a real adapter. Cap reached or pause returns fallback without making a new call. |
| X2 · **VERIFIED** mock/test/code · Recognized crisis phrase in a goal, answer, check-in text or WhatsApp message | One supportive response to reach someone trusted or a local professional and contact local emergency services if in immediate danger; coaching is paused. Further signals during the hold are suppressed. | Sets `paused` and `crisis_hold`, cancels waiting/pending coach messages, writes a care message and event. The matched text is handled before ordinary mutation. For signed inbound screening, the server checks the full body before its ordinary text truncation. | Seek support outside the app. An explicit resume clears the hold. Phrase coverage, regional language, and clinical outcomes are **NOT TESTED**. This is a pattern-based safety feature. |
| X3 · **VERIFIED** mock/test/code · Signed payload has wrong owner, wrong phone number, nontext or stale body | No chat reply. An otherwise well-formed signed webhook can still receive HTTP 200. | No eligible command row for that item. The timestamp must be within 24 hours and no more than 60 seconds in the future. | Check the Meta destination and owner configuration with test data before sending a new command. |
| X4 · **VERIFIED** mock/test/code · Forged, broken or replayed webhook | Invalid signature receives HTTP 403, oversized input receives 413, and malformed authenticated JSON can receive 400. Valid duplicate command receives a successful webhook response without applying the command twice. | Verifies HMAC before JSON dispatch. Command ID is hashed into a durable key. Receipts update the highest-ranked state, so old/duplicate receipts do not regress it. Rejections can increment operational counters. | Operator checks request setup and counts. Do not reissue a mutation without checking whether its first processing actually happened. |
| X5 · **VERIFIED** code/test · Google access expires, is revoked or sync fails | Earlier expiry can refresh silently. A classified authorization failure can show **Reconnect needed**; other errors can show **Sync needs attention**. | Provider use refreshes when needed. The service records safe account status, error and next poll. Link state binds reconnect to the original Google identity. | Reconnect to the same test Google account for revoked access; retry or inspect scopes for other errors. Live revocation **NOT TESTED** in this pass. |
| X6 · **VERIFIED** mock/test/code · Safe retry, aborted send, or stale sending lease | Queued again or dead letter. The original owner write may already be visible. | Claim lease is two minutes. Worker commits prepared command effects and its reply before sending, and a retry reuses that reply. Terminal errors or submission ambiguity go to review rather than automatic duplicate sends. | First inspect Connections, owner-only operations metrics and the test conversation; follow the staging runbook. There is no built-in replay workflow. |
| X7 · **VERIFIED** test/code · Operator checks the server | Owner endpoint `GET /v1/operations` returns queue, webhook, Google and Meta token aggregates plus active alerts. | No message text in this snapshot. In-memory webhook buckets count recent failures and reset on process restart; job counts come from SQL. The monitor logs alert codes at firing/resolution. No alert-dispatch UI is implemented for this endpoint. | Use the report and approved staging logs to investigate. Examples include a dead letter, 12 due jobs, oldest due ≥60 seconds, stale sending, waiting ≥24 hours, webhook server errors or ≥5 recent rejections, and token warnings. |

**VERIFIED · AI boundary.** The coach always builds tone/lighter metadata, with up to six due dates/priorities/categories when enabled; opt-in goal data includes a bounded redacted title, four answers and approved initial-plan themes; opt-in check-ins include up to three recent energy/sleep and win/blocker presence summaries. The coach call does not query Google. Text displayed in local/WhatsApp messages is a separate delivery path from the model prompt.

Sources [provider schemas and crisis message](../app/coach_ai.py), [context builder and hold](../app/coach.py), [Google token handling](../app/google_service.py), [monitoring](../app/operations.py), [staging runbook](../audit/03-staging-runbook.md). [AI data diagram](flows/07-ai-data.mmd).

## 9. Journeys by viewpoint

These are synthetic stories. Each step links back to the behavior and evidence above.

### First-time owner

The owner opens a fresh workspace, adds a test provider connection and approves one small goal.

| Step / evidence | You do | What you see | What changes | Failure → recovery |
| --- | --- | --- | --- | --- |
| J1.1 · **VERIFIED** | Sign in and look at Overview. | The private workspace or clearly marked demo. | Signed session cookie; fresh DB content comes from server seeding. | Retry initial load or enter the correct credential. See E1–E2. |
| J1.2 · **VERIFIED** mock | Connect a test Google account and verify the configured WhatsApp phone ID. | Connections import/status, plus provider browsing tabs when linked. | Encrypted Google grant, import state and WhatsApp verification. | Correct server setup, origin, consent or phone access. See E3–E4. |
| J1.3 · **VERIFIED** | Set the workspace time zone, fill the goal prompts, edit and approve the draft. | An active goal and habit list. | Preferences, goal and plan plus habits. | Resolve inline validation and stale questions before approval. See E5–E6 and C1–C4. |

### Daily owner

The owner reads the morning brief, explicitly completes a numbered task, and records one win in the evening.

| Step / evidence | You do | What you see | What changes | Failure → recovery |
| --- | --- | --- | --- | --- |
| J2.1 · **VERIFIED** mock | Open Today or read the eligible WhatsApp brief. | Goal, task slots, habits and energy/sleep prompt. | One local-day coach message and optional delivery job. | Check eligibility, quiet hours, and conversation/template status. See D1 and Q2. |
| J2.2 · **VERIFIED** mock | Log a habit on Today and send `Done 1` for the current brief. | Logged-today habit and task confirmation. | Local-day habit log and explicit task completion. | Use the correct slot from today’s brief, or finish the task in the dashboard. See H1 and D5. |
| J2.3 · **VERIFIED** mock | Record a win and review any suggested postponement. | Evening prompt and possibly a numbered suggestion. | Check-in changes. The task is updated only if the owner approves the suggestion. | Reject unwanted work or draft a new change if the original expired. See D6 and A3–A5. |

### Low-energy or overloaded day

The owner records poor sleep and wants a smaller plan for the next eligible brief.

| Step / evidence | You do | What you see | What changes | Failure → recovery |
| --- | --- | --- | --- | --- |
| J3.1 · **VERIFIED** mock | Set Energy 2 and Sleep bad. | Confirmations or saved Today fields. | One date-based check-in is updated. | Use a supported value and check Today after sending. See D2. |
| J3.2 · **VERIFIED** test/code | Review the next eligible brief and optionally reply Later. | Lighter message, deferred nudges, or both depending on timing. | Applies the low-energy and nudge rules. Existing morning messages stay stored. | If today’s brief already exists, follow it selectively and check the next eligible one. See D3–D5. |
| J3.3 · **VERIFIED** mock/code | Reject or approve a proposed move for an unfinished task. | Decision confirmation. | The core due date only changes on successful owner approval. | A stale proposal leaves the actual task untouched. See A3–A5. |

### Owner who ignores nudges for several days

The owner leaves messages unanswered and later reconnects with the day’s work.

| Step / evidence | You do | What you see | What changes | Failure → recovery |
| --- | --- | --- | --- | --- |
| J4.1 · **VERIFIED** code; **NOT TESTED** as a multi-day run | Leave an active coach running and do not reply. | New-day coaching can continue at the normal local cap. After the conversation window closes, delivery depends on a template or waits. | The code checks dates/caps and does not infer inactivity as a pause. Held prior-day nudges can expire when claimed. Non-nudge brief/evening/weekly jobs do not use that same prior-day nudge check. | Inspect Today/Connections after returning. Open the conversation if you want held eligible alerts. |
| J4.2 · **INFERRED** from code | Return after one or more missed days. | Older proposals may appear expired. Some older messages can be absent from Today’s limited feed. | Expiry is time-based. The scheduler processes the current local day instead of generating messages for dates when it did not run. | Use Goal, Suggestions and Activity for the relevant state. Create a current proposal if an old one expired. See D7 and A5. |

### Owner who pauses coaching

The owner needs a break and resumes later without ending the goal.

| Step / evidence | You do | What you see | What changes | Failure → recovery |
| --- | --- | --- | --- | --- |
| J5.1 · **VERIFIED** mock/test | Use **Pause coach**, or pause the individual goal if that is what you intend. | A saved settings state or command confirmation. | Global pause and goal pause are distinct. Pending/waiting coach jobs are cancelled. Google polling and ordinary owner commands use their own paths. | If a message was already in flight, it can still arrive. Check which kind of pause you used. |
| J5.2 · **VERIFIED** mock/test/code | Resume the global coach and, if needed, the goal itself. | Resumed settings and future eligible coaching. | Explicit global resume clears the hold. Cancelled jobs are not recreated simply by resuming. | Check that an active goal exists, the scheduler is enabled and the local time is eligible. See C5 and P1. |

### Developer or maintainer

The maintainer brings up an isolated staging instance, checks the queues, and rehearses recovery.

| Step / evidence | You do | What you see | What changes | Failure → recovery |
| --- | --- | --- | --- | --- |
| J6.1 · **VERIFIED** code; hosted deploy **NOT TESTED** here | Follow the local or staging setup, use private runtime configuration, run the stack and check `/health`. | Server health, browser sign-in and Connections setup. | Compose keeps a PostgreSQL volume and runs Alembic upgrade before launching FastAPI. The default published port binds to loopback. | Inspect startup and migration errors. For live integration testing, use the separate test credentials and HTTPS setup in the runbook. |
| J6.2 · **VERIFIED** mock/test | Inspect `/v1/operations` and operational logs. Compare queued, waiting and dead-letter counts with the synthetic test conversation. | Aggregates and stable alert codes. | SQL queue state and process-local webhook counts inform monitoring. The check itself does not write core data. | Troubleshoot expiry, worker backlog and status receipts using the staging runbook. No operator requeue control exists in this UI. |
| J6.3 · **VERIFIED** in documented synthetic audit; deployment recovery **NOT TESTED** here | Follow the README PostgreSQL dump and restore procedure into a separate test database and validate restored records. | A private backup file and verified temporary restore counts. | A database dump is operator-managed. Restoring it changes the chosen target DB. Coach and workspace JSON exports are user-facing downloads. | Verify the target before restoring. Keep keys and backups privately, and use isolated credentials and databases for testing. |

Sources [deployment configuration](../compose.yaml), [server startup](../Dockerfile), [backup and verification](../README.md#backup-and-verification), [staging acceptance](../audit/03-staging-runbook.md), [synthetic backup evidence](../audit/evidence/SUMMARY.md).

## 10. Diagram files

All seven Mermaid sources were rendered in a local Chromium check with the Mermaid bundle loaded locally.

| Diagram | What it traces |
| --- | --- |
| [Overall architecture](flows/01-architecture.mmd) | Browser, Google, coach/AI path, database and WhatsApp. |
| [Sign-in and setup](flows/02-sign-in-setup.mmd) | Owner access, OAuth callback, phone verification and preferences. |
| [Goal and plan](flows/03-goal-plan.mmd) | Ordered interview, draft, approval, goal state and habits. |
| [Daily loop sequence](flows/04-daily-loop.mmd) | Scheduled messages, check-ins, nudges and owner decisions. |
| [Approval state machine](flows/05-approval.mmd) | Pending, decided, expired and undone behavior. |
| [WhatsApp message and delivery](flows/06-whatsapp-delivery.mmd) | Inbound gate, worker/outbox lifecycle and effective provider receipt. |
| [Data sent to the AI](flows/07-ai-data.mmd) | Opt-in inputs, the bounded summary, output control and fallback. |

## 11. State and data reference

The persistence names below are the SQL tables and runtime fields used by the verified steps.

| Status or field / evidence | Values and implemented transitions | Writes and originating steps |
| --- | --- | --- |
| Owner session · **VERIFIED** | Absent/invalid/expired → signed cookie on login; sign-out clears it. No per-user database role or session record in this flow. | Cookie only, E1/E7. Set-Cookie is secure when configured. |
| `tasks.completed` and `completed_at` · **VERIFIED** | Open → complete → reopened by explicit controls. A successful `Done N` can complete an open task. Priority High/Medium/Low and supported categories are ordinary editable data. | `tasks`, `audit_events`; T2/T3, D5, A3/A6. Completion sets timestamp and reopening clears it. |
| `milestones.completed` · **VERIFIED** | Both open and completed can be saved in the milestone editor. Screen due/overdue labels use status/date. | `milestones`, `audit_events`; R1. |
| `challenge_attempts.status` · **VERIFIED** | Completed, Attempted, Failed are recorded on a new entry. History/progress reads existing attempts. | `challenge_attempts`, `audit_events`; L1. |
| `activity_logs.kind` · **VERIFIED** | Research, Ibadah or Fitness is set by the write route. No edit/state transition in the log flow. | `activity_logs`, `audit_events`; R2, I1, F1. |
| Workspace preferences · **VERIFIED** | Name and valid IANA time zone can be replaced. | `settings`, `audit_events`; E5/S2. |
| Google consent and connection · **VERIFIED** | OAuth state created then checked/consumed or expired. UI derives Importing important mail, Connected, Sync needs attention, Reconnect needed from `cursors`, `error` and `reconnect`. Valid reconnect can clear the reconnect flag. Disconnect removes the row. | `google_oauth_states`, `google_accounts`, `audit_events`; E3/G5–G7. |
| Saved mail · **VERIFIED** | Important/Starred records are imported and persisted. A manual save sets `manually_saved` true for the message/account pair. Disconnect removes the linked rows. | `google_saved_mail`; G2/G5/G7. Polling can also write account-linked `whatsapp_jobs`. |
| WhatsApp verification · **VERIFIED** | Derived from server configuration plus lookup result/timestamp. Unconfigured, unverified, connected, failed or expired. Verify again to refresh outcome, and a different configuration fingerprint starts without that verification result. | `whatsapp_verification`; E4. Provider token freshness shown by operations is separate. |
| `goals.status` · **VERIFIED** | `draft` → `active` after initial approval; active ↔ paused; draft/active/paused → ended. Ended remains in history. | `goals`, `coach_settings` locking revision, `coach_action_log`; C1–C5. Pause/end can also cancel coach jobs. |
| `goal_plans.status` · **VERIFIED** | `draft` can be edited, then explicitly approved. Period identifies initial or dated weekly plan. Approval can be replayed. | `goal_plans`, `coach_action_log`; C2–C4/W1–W2. Initial approval also writes `habits` and activates the goal. |
| Habit and check-in status · **VERIFIED** | Habit completion is derived from that day’s unique `habit_logs` row; saved history produces best and weekly streak counts. Check-in energy is null or 1–5, sleep null/good/ok/bad, with per-date defer/skip fields. | `habits`, `habit_logs`, `checkins`, `coach_action_log`; H1, D2/D5. Core logs are separate. |
| `suggestions.status` / `undone_at` · **VERIFIED** | `pending` → `approved`, `rejected`, or `expired`. Undo is a timestamp on an approved row, not a replacement stored status. | `suggestions`, `coach_action_log` and, for successful approval/undo, `tasks` or `habits` plus applicable audit rows; A1–A6. |
| Coach preferences and policy · **VERIFIED** | `tone` gentle/direct; toggles for pause and data use. `crisis_hold` set on detection, cleared by explicit coach resume. Local-day scheduling state derives from message rows. | `coach_settings`, `coach_action_log`, `coach_messages` on first care message; E6/P1/X2. Pause can cancel `whatsapp_jobs`. |
| `coach_messages.kind` and display delivery · **VERIFIED** | Morning, nudge, evening, weekly, owner reply or care. The linked job plus receipt determines current delivery label; no job displays in-app. | `coach_messages`, `coach_action_log`, optionally `whatsapp_jobs`; D1/D4/D6/W1/X2 and supported coach replies. |
| `whatsapp_jobs.status` · **VERIFIED** | `pending` → `sending` → `accepted`, `waiting`, `pending`, `expired`, `cancelled` or `dead_letter`. Waiting may wake to pending; pending/waiting jobs may cancel. Cleanup can retain a cancelled row for a linked inbound command. | `whatsapp_jobs`; Q1–Q4, D1/D4/D6/P1/V2. Kind identifies command, coach or provider alert. |
| `whatsapp_delivery.status` · **VERIFIED** | First allowed receipt may be sent, failed, delivered, or read. A later update only advances in rank `sent < failed < delivered < read`, or refreshes an identical status with a newer timestamp. | `whatsapp_delivery`; Q3/X4. Receipt may precede job acceptance. |
| Operational states · **VERIFIED** | Meta token state derived as not configured, unknown, expired, expiring or current. Alert codes map to warning/critical and log firing/resolution. These are not additional WhatsApp job states. | Reads SQL counts, process memory and token metadata; X7/J6.2. |
| Coach data deletion · **VERIFIED** | Clears coach tables and known linked delivery evidence; deletes linked coach jobs, clears linked command payloads but keeps the inbound dedupe record. | `habit_logs`, `habits`, `goal_plans`, `goals`, `checkins`, `coach_messages`, `suggestions`, `coach_action_log`, `coach_settings`, and related `whatsapp_jobs`/`whatsapp_delivery`; V2. |

Sources [core SQL schema](../app/db.py), [coach SQL schema](../app/coach_models.py), [coach migration](../alembic/versions/0005_add_phase_one_coach_records.py), [core writes](../app/main.py), [policy and deletion](../app/coach_routes.py), [outbox and receipts](../app/whatsapp.py).

## 12. Gaps and UX risks

The priorities below are recommendations based on the current implementation. An **INFERRED** consequence is not a reproduced incident.

| Priority | Evidence and gap | Proposed UX improvement |
| --- | --- | --- |
| P0 | **NOT TESTED** · No P0 was established by the offline checks. The documentation run does not establish production safety. | Keep live test-account release checks separate from the offline gate. |
| P1 · 1 | **INFERRED** from V2, `prepare`, and `command_reply` · The deletion query only clears jobs linked to a coach-message row. An eligible inbound coach command that is still unprepared has no link and could recreate coach data after the wipe. Real restart/in-flight erasure was not tested. | Make deletion a queue barrier for queued coach-owned commands while preserving replay protection. Show the scope of any jobs too far along to recall. |
| P1 · 2 | **VERIFIED** code · Dead letters are visible as counts and as states on linked coach messages. Connections and the operations endpoint do not expose item-level triage or a safe recovery action. | Add a redacted review view for each dead letter, distinguishing retryable failures from unknown provider outcome and a previously applied owner write. |
| P2 · 3 | **INFERRED** from E6/D1/D6/W1 · Morning/evening can be set inside quiet hours. The settings validate time format/order, with no warning when a whole send window is blocked. The scheduler has no missed-day or Sunday catch-up flow. | Show local next-run calculation, conflicts, missed sends and an explicit recovery path. |
| P2 · 4 | **VERIFIED** code · The 30-day plan has dated start and end fields, but there is no automatic day-30 end, day-by-day progress milestone or renewal flow. The owner has to end explicitly. | Show progress against the 30-day horizon and offer an explicit finish or renewal action. |
| P2 · 5 | **INFERRED** from D7 · Today searches the most recent 20 coach messages for the morning brief. On a busy day with many replies, a previously generated brief can drop out and the card can show its pre-generation empty copy. | Retrieve the current morning brief by local date independently of the recent-message feed. |
| P3 | **VERIFIED** code and browser · Due today includes overdue; workspace JSON and coach JSON are separate downloads; the legacy workspace export name still appears. The UI provides no JSON import, and the search input can absorb the first Escape in Chromium. | Clarify overdue and export scope in labels, specify recovery expectations, and normalize search dismissal. |

**VERIFIED · scope comparison.** An [earlier system profile](../audit/01-system-profile.md) lists broader planning, autonomous workflow and integration ambitions. The current code supplies scheduled coaching and four approval-gated changes. Its route inventory and provider scopes leave calendar writes, Gmail sending, n8n orchestration, a conflict-solving scheduler and natural-language task actions outside these flows. Ibadah and Fitness remain dated logs. [Current README](../README.md) · [coach allowlist](../app/coach_suggestions.py) · [provider scopes](../app/google_api.py) · [core routes](../app/main.py).

## 13. Manual test mapping

Anchors refer to sections of [MANUAL-TEST-CHECKLIST.md](../MANUAL-TEST-CHECKLIST.md). “No checklist item” means the manual checklist omits a dedicated step, even where automated coverage exists.

| Flows | Matching manual step | Verification or uncovered scenario |
| --- | --- | --- |
| E1/E2, C1–C5, H1 | [Goal and dashboard](../MANUAL-TEST-CHECKLIST.md#goal-and-dashboard) · Sign in, four questions, draft, approval, streak and goal lifecycle. | **VERIFIED** UI/test. Date-rollover streak behavior is tested with synthetic historical logs, not an overnight handset journey. |
| E3, G5–G7, X5 | The [manual checklist setup](../MANUAL-TEST-CHECKLIST.md#manual-test-checklist) links the staging runbook. Its [live acceptance checklist](../audit/03-staging-runbook.md#5-live-acceptance-checklist) covers dedicated Google consent, refresh and revocation. | **VERIFIED** mock OAuth and portions of account lifecycle. Live OAuth, revocation, re-consent and multi-account operation are **NOT TESTED** here. |
| G1–G4 | No dedicated checklist item. Google staging acceptance covers synthetic browsing. | **VERIFIED** browser mock for Gmail, save-important, Drive and combined Calendar. Real provider permissions and every single-calendar pagination path are **NOT TESTED** here. |
| T1–T3, R1/R2, L1/L2, I1/F1, S1–S3, E5/E7 | [WhatsApp and scheduling](../MANUAL-TEST-CHECKLIST.md#whatsapp-and-scheduling) includes creating due tasks. The remaining core editor, search, logs and main JSON have no dedicated checklist item. | **VERIFIED** in [core/API tests](../tests/test_core.py), [browser flows](../audit/tests/browser_flows.py), and [pagination regression](../audit/tests/test_contracts_and_recovery.py). No import flow exists. |
| E4, D1–D7, Q1–Q4, X2–X4 | [WhatsApp and scheduling](../MANUAL-TEST-CHECKLIST.md#whatsapp-and-scheduling) · Verify sender, morning/check-in, nudge controls, evening, replay, template and crisis response. | **VERIFIED** local mock and code. Live handset, approved templates, callbacks on deployed HTTPS, and long multi-day inactivity are **NOT TESTED**. |
| E6/P1, A1–A6/H2, W1/W2, V1/V2 | [Approvals, review and data](../MANUAL-TEST-CHECKLIST.md#approvals-review-and-data) plus the coaching schedule/settings step. | **VERIFIED** mock/API; data wipe and conflicting undo are available to manual testers. In-flight wipe and undo on every live concurrent edit are **NOT TESTED** here. |
| X1 and coach AI boundary | [Optional live AI validation](../MANUAL-TEST-CHECKLIST.md#optional-live-ai-validation) · Enable the real adapter only after separate authorization, then check usage and context. | **VERIFIED** mock/HTTP-double fallback and safe output. Live AI, charges, crash-window cost recording and broader crisis-language accuracy are **NOT TESTED**. |
| X6/X7 and J6 | [Deployment, monitoring and recovery](../audit/03-staging-runbook.md) · Not a dedicated manual checklist section. | **VERIFIED** synthetic worker recovery and operational aggregation. Server uptime, real dead-letter handling and backup restoration with real data are **NOT TESTED**. |
| E8 and mobile usability | No dedicated checklist item. | **VERIFIED** existing browser mock at desktop and 320/390 px, and separate static browser demo. Safari, Firefox, handset layouts beyond the captured viewport and assistive technology are **NOT TESTED** here. |

## Screenshot gallery

These captures use a temporary SQLite workspace, local Chromium, the existing Google/Meta HTTP doubles and the deterministic coach mock. All data is synthetic. The sign-in field was empty when captured. The screenshots show actual app screens. They do not depict the Google consent site, a real handset or an operator UI for the operations API.

| Area | Actual mock screenshots |
| --- | --- |
| Entry and basic views | [Sign in](screens/01-sign-in.jpg), [Overview](screens/02-overview.jpg), [Search](screens/09-search.jpg), [Workspace settings](screens/08-settings.jpg) |
| Workspace records | [Tasks](screens/03-tasks.jpg), [Research](screens/04-research.jpg), [Learning](screens/05-learning.jpg), [Ibadah](screens/06-ibadah.jpg), [Fitness](screens/07-fitness.jpg) |
| Connections | [Accounts and verification](screens/10-connections.jpg), [Gmail](screens/11-gmail.jpg), [Gmail message](screens/12-gmail-message.jpg), [Important mail](screens/13-important-mail.jpg), [Drive](screens/14-drive.jpg), [Calendar](screens/15-calendar.jpg) |
| Goal | [Interview](screens/16-coach-goal-interview.jpg), [Plan draft](screens/17-coach-plan-draft.jpg), [Approved plan and habits](screens/18-coach-goal-habits.jpg) |
| Coach controls | [Today](screens/19-coach-today.jpg), [Suggestions](screens/20-coach-suggestions.jpg), [Settings](screens/21-coach-settings.jpg), [Activity](screens/22-coach-activity.jpg), [Today on mobile](screens/23-coach-today-mobile.jpg), [Weekly review](screens/30-coach-weekly-review.jpg) |
| Workspace forms | [Task](screens/24-task-form.jpg), [Milestone](screens/25-milestone-form.jpg), [Learning progress](screens/26-learning-form.jpg), [Ibadah log](screens/27-ibadah-form.jpg), [Fitness log](screens/28-fitness-form.jpg), [Disconnect confirmation](screens/29-disconnect-dialog.jpg) |

## Verification run

On the documented source snapshot, the existing offline pytest suite passed **57 tests**. The existing Chromium harness passed desktop, 320/390 px, dashboard pagination, coach and static-demo checks. The additional screenshot pass blocked external browser requests apart from a locally intercepted Google consent redirect. No paid model call or live WhatsApp send was made. PostgreSQL coverage cited here comes from the Phase 1 audit rather than a new PostgreSQL run. [Phase 1 audit](../audit/05-phase1-verification.md) · [Chromium harness](../audit/tests/browser_flows.py).
