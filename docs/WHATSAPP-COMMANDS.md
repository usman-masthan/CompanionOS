# CompanionOS WhatsApp commands

This reference describes the Phase 1 parser, not a general conversation interface. The verified examples are synthetic. **VERIFIED** means the form, reply, and effect are in the source. Some are also covered by the mock tests. Live Meta template approval, handset delivery and read receipts are **NOT TESTED** in this documentation run.

## Start here

| Step / evidence | You do | What happens | If it fails |
| --- | --- | --- | --- |
| 1 · **VERIFIED** code/mock | Have the operator configure the Meta Business Cloud sender and webhook, then verify the phone ID in **Connections**. | The dashboard shows unverified, connected, failed or expired as appropriate. The separate webhook challenge tests the callback. | Check server configuration, token and callback. Phone-ID verification alone does not confirm a successful send. |
| 2 · **VERIFIED** code/mock | From the configured owner handset, send a supported **text**, for example `Help`. | A valid Meta signature, phone ID and owner sender are required. It deduplicates command IDs and queues a reply. A recent accepted inbound text opens the 24-hour conversation window. | Signed unknown sender, wrong phone, nontext, empty input, old timestamp or missing ID is ignored. There is no conversational error reply for these events. |
| 3 · **VERIFIED** code/mock | Check the reply and, for a write, confirm the change in the dashboard. | Accepted owner commands are processed in order. A command action and its prepared reply are saved together. Safe delivery retries use the existing reply. | If delivery was ambiguous, check the record before sending a new message containing the same action. A different incoming message ID is a new command. |

The basic no-argument aliases are case-insensitive, normalize whitespace and tolerate trailing question/exclamation marks. The coach parser is case-insensitive with its own forms and does not strip those marks from the end of a command. The argument patterns below specify the actual supported text.

## Workspace, search, and learning

| Evidence | Send one of these forms | Dummy example | Successful reply and data effect | Other reply or failure |
| --- | --- | --- | --- | --- |
| **VERIFIED** | `Help`, `Commands`, `Hi`, `Hello` | `Help` | **CompanionOS commands**, followed by a list of common commands. No workspace edit. | If the webhook or delivery fails, wait for eligibility and use the dashboard status. |
| **VERIFIED** | `Summary`, `Today`, `What's due this week`, `What is due this week` | `Summary` | **CompanionOS summary**, up to eight open tasks, up to five unfinished FYP milestones due by seven days from today (including overdue), and the subject of the latest saved important mail if present. No workspace edit. | **No open tasks.**, **No milestones due.**, and **No saved important mail.** appear where applicable. The `Today` alias is this summary. |
| **VERIFIED** | `Tasks`, `My tasks`, `What are my tasks` | `My tasks` | **Open tasks** with up to eight open items, due dates when present, due-dated work first. No workspace edit. | **No open tasks.** |
| **VERIFIED** | `Mail`, `Important mail`, `Important emails`, `Show my important mail` | `Important mail` | **Important mail** with up to five locally saved subjects and the associated sender/account. No workspace edit. | **No saved important mail. Connect your Google accounts in CompanionOS to import it.** |
| **VERIFIED** | `Find mail <query>`, `Search mail <query>` | `Find mail subject:outline` | **Gmail results** with up to five recent hits from connected accounts. Query trimmed to 160 characters; reply includes subject, source, and short excerpt. No user-data write other than possible token refresh. | **No matching messages found.** Any provider errors caught per account add **N Google account(s) were unavailable.** An absent query is unknown syntax. |
| **VERIFIED** | `Calendar`, `Agenda`, `My calendar`, `What's on my calendar`, `What is on my calendar` | `My calendar` | **Calendar for the next seven days**, up to eight upcoming entries from the linked primary calendars sorted by start. No calendar write. | **No events found.** Individual unavailable accounts may be counted in the reply. |
| **VERIFIED** | `Find files <name>`, `Files <name>`, `Find a file <name>` | `Find files sample outline` | **Drive results**, up to eight matching names with source account and safe link if available. Query trimmed to 150 characters. No Drive write. | **No matching files found.** Unavailable accounts may be counted. The bare prefix without a name is unknown syntax. |
| **VERIFIED** | `Add task <title>`, `Create task <title>` | `Add task Read a sample outline` | **Task saved: Read a sample outline**. Inserts one open medium-priority personal task and audit event. The title is cleaned and limited to 160 characters. There is no due-date parsing here. | A captured title that becomes empty after cleaning returns **Include a task title after Add task.** The bare command uses the unknown-syntax reply. |
| **VERIFIED** | `Completed DevOps Day <number>`, `Log DevOps Day <number>`, `Completed MLOps Day <number>`, `Log MLOps Day <number>` | `Completed DevOps Day 13`, `Log MLOps Day 8` | **Saved DEVOPS Day 13 as completed.** or equivalent MLOps result. Inserts one completed attempt with zero minutes and an audit event if the day was not already complete. | **DEVOPS Day 13 is already complete.** or the equivalent programme/day; **Enter a challenge day within the programme.** for an out-of-range recognized number. The parser accepts 1–3 digits and optional final period. |

For mail replies, the service has a redaction path for authentication details and URLs in excerpts. Google results shown here are outside the coach AI request. [Command parser and reply builders](../app/whatsapp.py) · [Mail shaping](../app/google_api.py).

## Coach commands

| Evidence | Send | Dummy example | Successful reply and data effect | Other reply or failure |
| --- | --- | --- | --- | --- |
| **VERIFIED** | `Energy <1–5>` | `Energy 3` | **Recorded energy 3.** Updates today’s check-in and records the field change. | **Use Energy 1–5 or Sleep good, ok, or bad.** if the argument matches the syntax and is outside the range. |
| **VERIFIED** | `Sleep good`, `Sleep ok`, `Sleep bad` | `Sleep ok` | **Recorded sleep as ok.** Updates today’s sleep value. | Same usage reply for an unsupported one-word value. |
| **VERIFIED** | `Done <number>` | `Done 1` | **Task 1 marked complete.** Resolves the number from today’s saved morning brief. Completes the open task and adds both task and coach audit events. Reply is the same if already complete. | **Choose a task number from today's morning brief.** for a missing brief or slot; **Task not found.** for a missing referenced task. |
| **VERIFIED** | `Later` | `Later` | **Nudges deferred for two hours.** Sets today's defer timestamp and cancels queued pending/waiting coach nudges. | Repeat resets the two-hour timestamp from processing time. It does not defer other alert types. |
| **VERIFIED** | `Skip` | `Skip` | **Skipped nudges for today.** Sets skip for the local day and cancels pending/waiting coach nudges. | The next day uses its own check-in state. |
| **VERIFIED** | `Win: <text>` | `Win: Wrote one outline` | **Recorded your win for today.** Replaces today's win field with the supplied note, bounded to 300 characters. | **Add a short note after Win: or Blocker:.** if the note is blank. A recognized crisis phrase uses the care flow instead. |
| **VERIFIED** | `Blocker: <text>` | `Blocker: An extra meeting` | **Recorded your blocker for today.** Replaces today's blocker field, bounded to 300 characters. | Same blank-note response and separate care flow. |
| **VERIFIED** | `Pause coach` | `Pause coach` | **Coach paused.** Sets global pause, cancels queued coach jobs in pending/waiting status, and logs it. | Explicit commands can still be processed. Already-in-flight sending cannot be recalled by this command. |
| **VERIFIED** | `Resume coach` | `Resume coach` | **Coach resumed.** Clears global pause and the crisis hold, and logs it. | A paused/ended goal, quiet period or stopped worker can still block scheduled messages. |
| **VERIFIED** | `Coach tone gentle`, `Coach tone direct` | `Coach tone direct` | **Coach tone set to direct.** Changes tone preference and logs it. | Unsupported tone words fall back to unknown syntax. |
| **VERIFIED** | `Suggestions` | `Suggestions` | Lists up to four oldest pending suggestions with number, action label and shortened reason, followed by **Reply Approve N or Reject N.** Persists expiry of stale proposals. | **No pending coach suggestions.** Use the dashboard for the larger recent list. |
| **VERIFIED** | `Approve <number>` | `Approve 2` | **Suggestion 2 is approved.** for a valid pending proposal, applying the allowlisted action and recording history. Already decided or expired items report their current status. | **Suggestion not found.**, **Task not found.**, **The task is already complete.**, **The goal is no longer active.**, **This task changed after the suggestion was drafted.**, or **This action is outside the coach allowlist.** Correct the target on the dashboard or create a current proposal. |
| **VERIFIED** | `Reject <number>` | `Reject 2` | **Suggestion 2 is rejected.** for a pending proposal; there is no core-data mutation. An earlier decision or expiry is returned as the current status. | **Suggestion not found.** Check the number in Suggestions. |

**VERIFIED · syntax and safety.** Numbered coach commands accept 1–9 digits. For unmatched syntax from an eligible sender the ordinary reply is **I didn’t recognise that command. Send Help to see what you can ask CompanionOS to do.** A recognized crisis phrase takes priority over ordinary commands. It pauses coaching, cancels pending proactive coach jobs, returns one supportive reply, and suppresses repeated replies during the same hold. This is a phrase rule. This parser has no Undo command. Use **Coach → Suggestions → Undo** for an eligible approved change.

Sources [coach command parser](../app/coach_commands.py), [decisions and errors](../app/coach_suggestions.py), [crisis behavior](../app/coach.py), [offline WhatsApp coach flow](../audit/tests/test_coach_phase1.py).

## Conversation eligibility, delivery and review

| Evidence | State or condition | Owner-visible outcome and implementation |
| --- | --- | --- |
| **VERIFIED** | Plain text or template | Text is sent inside the 24-hour window after a qualifying inbound owner message. Eligible proactive sends outside it use an approved configured Meta template with one text body parameter. The app caps plain text at 4,000 characters and cleans the template body to 800. |
| **VERIFIED** | Pending / sending / waiting | Pending is queued or scheduled for retry. A worker claims it with a two-minute sending lease. Without an open window or template, alerts wait. A qualifying signed owner text can move waiting coach and Google alerts back to pending. Coach sends also respect pause, goal status and quiet hours. |
| **VERIFIED** | Accepted | Graph accepted the submission and returned a valid provider message identifier. This is the persisted outbox status after a successful submission. |
| **VERIFIED** | Sent, delivered, read, failed | Effective receipt states come from signed callbacks for the configured sender/recipient. An early callback can be stored before acceptance is recorded. The highest-ranked valid receipt wins; rank order is sent, failed, delivered, read. A later failure cannot overwrite delivered or read. |
| **VERIFIED** | Safe retry | Connection-level failures and HTTP 429 can retry, up to six attempts, with backoff capped at 900 seconds. Preparation errors may also retry. Effects already committed as part of a prepared reply do not run again on resend. |
| **VERIFIED** | Dead letter, cancelled, expired | Terminal errors, uncertain submission and abandoned sending leases go to dead letter for operator review. A paused/inactive coach or repeated crisis reply can cancel a job. A stale inbound command or a prior-day nudge can expire. There is no owner replay command. |
| **NOT TESTED** | Real Meta destination | The local tests exercised signed intake, mocked acceptance, status events and retry/replay. Test-number routing, template approval and real receipt timing require staging verification. |

If a reply is missing, inspect **Connections** for verification and delivery counts and **Coach → Today** for linked coach states. The maintainer can compare with owner-only `/v1/operations` and follow the [staging runbook](../audit/03-staging-runbook.md). See [delivery state diagram](flows/06-whatsapp-delivery.mmd) and [full user flows](USER-FLOW.md).

Sources [signed webhook and status endpoints](../app/integration_routes.py), [outbox implementation](../app/whatsapp.py), [contract tests](../audit/tests/test_contracts_and_recovery.py), [coach delivery gate](../app/coach_schedule.py).
