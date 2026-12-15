# LifeOS full-system audit

## Remediation results

**Current verdict.** All four requested changes and all three confirmed regressions are fixed in the server source and passed local checks. LifeOS is ready for a single-owner trial with dummy data. Production release remains pending the provider, deployment and recovery checks below. The original scores, source line references and findings describe the pre-fix snapshot and follow this update.

| Step | Finding and regression | Fixed behaviour | Reproduction, diff and verification |
| --- | --- | --- | --- |
| 1. WhatsApp connection | F02 and confirmed regression 1. Configuration alone previously enabled the connection badge. | **FIXED, TESTED WITH MOCKS.** The owner can verify the configured phone ID with a read-only Meta request. The UI distinguishes unconfigured, unverified, failed, expired and connected. A successful check lasts 24 hours and is tied to the API version, phone ID and access token. Deployment-specific webhook and template readiness require separate acceptance. | `app/whatsapp.py:85–121`, `app/integration_routes.py:40–71`, `audit/evidence/fixes/01-red.txt`, `audit/fixes/01-whatsapp-status.diff`, `audit/evidence/fixes/01-suite.txt`. |
| 2. Job isolation and Google sync | F01, F06 and the dispatch portion of F09. Confirmed regressions 2 and 3. One exception aborted the WhatsApp drain and a disconnected Google account could return a queue acknowledgement. | **FIXED, TESTED WITH MOCKS.** The bounded concurrent drain keeps unrelated work moving. Atomic claims prevent competing workers from submitting the same job. Commands for the one supported owner run in arrival order, while alerts can proceed independently. Safe retries use exponential backoff capped at 15 minutes, with up to six attempts. Exhausted, permanently rejected and ambiguous jobs enter dead letter. Google sync returns HTTP 409 when reconnection is required. | `app/integrations.py:46–60`, `app/whatsapp.py:194–324`, `app/google_service.py:277–282`, `audit/evidence/fixes/02-confirmed-red.txt`, `audit/fixes/02-job-isolation.diff`, `audit/evidence/fixes/02-suite.txt`. |
| 3. WhatsApp delivery | F03. The API acknowledgement was labelled sent, its message ID was discarded, and receipt callbacks were ignored. | **FIXED, TESTED WITH MOCKS.** The API acknowledgement is recorded as accepted. Signed Meta receipt events match the configured phone and owner and are associated by provider message ID. Duplicate events are harmless. A later-arriving lower state cannot downgrade a receipt, and an early receipt can be matched after acceptance. Historical sent rows become accepted and keep an empty provider ID. | `app/whatsapp.py:123–191,218–223,285–324`, `app/integration_routes.py:224–245`, `alembic/versions/0004_whatsapp_delivery_receipts.py:12–24`, `audit/evidence/fixes/03-red.txt`, `audit/fixes/03-delivery-tracking.diff`, `audit/evidence/fixes/03-suite.txt`. |
| 4. Dashboard latency | F05. Overview recursively encoded complete histories on every request. | **FIXED, TESTED LOCALLY.** Overview returns SQL aggregate counts, up to five due tasks and four open milestones, and concise programme summaries. The browser requests pages of 25 for tasks, milestones, attempts and activity. Search can find records across pages, and the JSON export retains complete core records. Existing unpaged list contracts remain available to scripts. | `app/main.py:155–182,202–251,318–325,369–414`, `static/app.js:90–157`, `audit/evidence/fixes/04-red.txt`, `audit/fixes/04-dashboard-latency.diff`, `audit/evidence/fixes/04-suite.txt`. |

One design decision prioritises avoiding repeat sends when a submission is uncertain. A timeout after connecting or a server error can leave Meta's outcome unknown. LifeOS puts those jobs in dead letter without resending. An interrupted claim also moves to dead letter after its two-minute lease. If LifeOS never receives or records the provider ID, it cannot match a later receipt to that job. There is no automated replay or recovery for that case. Evidence `app/whatsapp.py:206–218,237–271,285–324`, `audit/tests/test_contracts_and_recovery.py:472–491,502–524`.

### Dashboard comparison

Same loopback Uvicorn and SQLite benchmark, with 1,200 synthetic tasks, 1,200 attempts and 1,200 activity rows. Both runs used three warm-up requests, then measured 40 requests at eight concurrent, with workers disabled. This fixture has no due tasks. A separate contract test verifies the five-row overview cap with populated due tasks and verifies that full histories remain accessible.

| Metric | Before | After |
| --- | ---: | ---: |
| HTTP p95 | 2,409.6 ms | 71.7 ms |
| Median response body | 1,005,350 B | 941 B |
| Successful requests per second | 4.9 | 128.2 |
| Cumulative response encoding in the single-request profile | 296 ms | 0.34 ms |
| HTTP 200 responses | 40 of 40 | 40 of 40 |

The p95 fell 97.0%, meeting the original proposed 500 ms local target. These are single-run local measurements. Evidence `audit/evidence/fixes/04-benchmark-before.json:80–126`, `audit/evidence/fixes/04-benchmark-after.json:80–126`, `audit/evidence/fixes/04-profile-before.txt:1–14`, `audit/evidence/fixes/04-profile-after.txt:1–12`, `audit/tests/test_contracts_and_recovery.py:608–642`.

### Verification and remaining release checks

The complete local suite ran after each step. The final run had 42 passing tests, Chromium desktop, mobile and static demo flows, 10 selected check cases on disposable PostgreSQL 16, and a successful synthetic backup/restore. The three audit regressions now run as regular passing tests. Run `bash audit/tests/run_fix_suite.sh` to repeat the suite with an installed test environment. Use `LIFEOS_AUDIT_PYTHON` to select the interpreter. Evidence `audit/evidence/fixes/04-suite.txt:1–25`, `audit/tests/run_fix_suite.sh`, `audit/tests/test_contracts_and_recovery.py:386–418`.

- **NOT TESTED.** Real Meta phone verification, approved templates, public HTTPS webhook callbacks, handset delivery/read states, live Google consent and multi-account sync. Provider calls were mocked, and there were no live messages or paid requests. Evidence `audit/tests/provider_mock.py`, `audit/tests/harness.py:16–26`, `audit/evidence/fixes/04-suite.txt:9–25`.
- **NOT TESTED.** Rollout or migration against a production database, production load and multi-replica performance, restore of real records and keys, and production retention controls. The benchmark is a loopback SQLite comparison. Concurrency and restore tests used disposable databases. Evidence `audit/tests/postgres_smoke.sh`, `audit/evidence/fixes/04-benchmark-after.json:2–8`, `audit/evidence/fixes/04-suite.txt:15–25`.


## Original audit baseline

### Executive summary

**Verdict — Ready for a local, single-owner trial with dummy data. Not ready for an always-on service handling real email and WhatsApp yet.** The app’s core records, owner flows, Google adapters, deterministic WhatsApp commands and SQL persistence held up in local checks. The live setup screen can misstate readiness, an unexpected delivery-job failure can delay unrelated messages, and the dashboard becomes slow as history accumulates. Production consent, Meta delivery and a real deployment remain **NOT TESTED**. Evidence `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:8–12`, `audit/evidence/03-performance.json:80–127`, `audit/evidence/04-browser.txt:1–6`, `audit/evidence/05-postgresql.txt:1–10`, `docs/integrations.md:5–44`.

| Area | Score | Evidence and reasoning |
| --- | --- | --- |
| 1. Done versus claimed | **6/10** | Core v0.2 workflows and the Google/WhatsApp interfaces exist. The broader brief still includes an agent, planner, scheduled reports and n8n. Configuration flags overstate connection readiness. `audit/01-system-profile.md:26–52`, `README.md:5–11,88–90`, `audit/evidence/02-expanded.txt:8–12`. |
| 2. Connections | **6/10** | Provider adapters, account-scoped data and a durable SQL outbox are coherent. Worker batching, session scope and the deduced provider window still create fragile handoffs. `app/integrations.py:37–82`, `app/google_service.py:289–345`, `app/whatsapp.py:138–190`, `audit/evidence/02-expanded.txt:9–12`. |
| 3. Testing and recovery | **7/10** | Nine existing tests passed. Added tests cover contracts, failure injection, concurrency and abrupt restart. Four selected checks and a synthetic restore passed on disposable PostgreSQL. Live, long-duration and production scenarios remain **NOT TESTED**. `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/05-postgresql.txt:1–10`. |
| 4. Command assistant | **6/10** | A predictable fixed grammar, a sender boundary and replay handling support the current command set. Model tool selection, learned memory and approval workflows are absent. Score applies to the implemented command assistant. `app/whatsapp.py:75–106,148–221,223–309`, `README.md:88–90`, `audit/tests/test_contracts_and_recovery.py:283–309,425–449`. |
| 5. Security | **6/10** | Owner gate, OAuth PKCE, token encryption and signed sender-filtered webhooks are in place. Secret rotation, retention, perimeter assurance and advisory review need work. `app/security.py:8–42`, `app/google_service.py:120–204`, `app/integration_routes.py:199–233`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/07-static.txt:1–3`. |
| 6. Performance | **4/10** | The demo dashboard was fast locally. At 3,600 synthetic records and concurrency eight it returned roughly 1 MB per request, with p95 of 2.18 s and 5.3 successful requests/s. Encoding dominated the single-request profile. `audit/evidence/03-performance.json:59–77,80–127`, `audit/evidence/06-dashboard-profile.txt:1–21`. |
| 7. User flows | **7/10** | Desktop core and mocked Google journeys passed. Mobile keyboard, navigation, forms and Connections passed at 320 and 390 px. Setup status and date wording need work. A full accessibility review remains **NOT TESTED**. `audit/evidence/04-browser.txt:1–6`, `static/connections.js:79–116`, `static/app.js:32–38,209–223`. |

### Scope and evidence rules

The input profile was the provided `audit/01-system-profile.md`, SHA-256 `391702a8f656d828510b0351e6dfb102297de321c90b866734d21160be530066`. “Brief” refers to `../../attachments/b3e009f7-5d7e-4985-838a-37e3a0f1c5a5/Pasted text.txt`. The browser demo is in `../lifeos-sites-preview`. The review uses application source, that profile, the original brief, local command output and disposable-test evidence. At the original baseline, thirty-eight shipped server files matched the pre-audit archive and the demo checkout was clean. The original review added scripts and evidence under `audit/`. Evidence `audit/01-system-profile.md:15–24`, `audit/evidence/07-static.txt:1–3`.

**TESTED** means an observed local result. **SOURCE** means a behaviour or limit established through inspection. **NOT TESTED** means the audit did not execute or validate that condition. Provider traffic used HTTP mocks. Browser traffic was limited to local URLs, with the Google consent redirect intercepted. PostgreSQL ran in a separate cached-image container with temporary synthetic data. No paid/provider calls or changes to existing application data were used. Evidence `audit/tests/provider_mock.py:1–106`, `audit/tests/browser_flows.py:15–37`, `audit/tests/postgres_smoke.sh:1–44`, `audit/evidence/03-performance.json:2–8`.

## 1. Done versus claimed

| Scope | What the source and tests support | Gap and evidence |
| --- | --- | --- |
| Owner dashboard, tasks, milestones, study progress and activity logs | **TESTED** Create and edit records, complete/reopen tasks, recalculate learning counts and export core data. | Profile scope is met for basic records. The broader brief’s goals, research experiment model, revision workflow, workout plans and verified prayer features remain absent. `README.md:5–11`, `Brief:253–428`, `app/db.py:51–121`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/04-browser.txt:2–3`. |
| Google accounts and Gmail | **TESTED with mocks** Three accounts, PKCE, required read-only scopes, reconnect identity, manual important-mail save and mailbox history checkpoints. | Important mail is a saved snapshot import. History uses additions and saves. Label removals or deleted source mail do not reconcile saved rows. An expired history cursor resets to a new baseline without reconstructing missing alerts. Client links still require actual consent and stable configuration. `app/google_api.py:204–211`, `app/google_service.py:162–198,256–275,323–345`, `docs/integrations.md:15–21`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`. |
| Drive and Calendar | **TESTED with mocks** Search Drive metadata, show a combined agenda with partial-provider failures, and queue a Drive or primary-calendar change. | The provider and UI limits in the profile hold. Combined agenda stops at the first calendar list response, eight selected calendars per account and 150 total events. Per-account Calendar UI reads only the first calendar-selector page. Primary calendar notifications do not detect cancellations. Calendar writes, conflict-aware scheduling and historical sync are missing. `app/google_api.py:213–283`, `app/integration_routes.py:139–196`, `app/google_service.py:365–398`, `static/connections.js:208–233`. |
| WhatsApp and notifications | **TESTED with mocks** Signature and sender checks, command dedupe, transient delivery retry, an approved-template-shaped outbound request, and automatic alert jobs. | “Connected” and “approved” labels are derived from config presence. “Sent” means accepted by mocked Meta response, and receipts do not update records. Unsupported natural-language requests fall back to Help. Permanent hosting, real templates and handset delivery are **NOT TESTED**. `app/integration_routes.py:41–61,199–233`, `static/connections.js:99–116`, `app/whatsapp.py:75–190,192–221`, `audit/evidence/02-expanded.txt:8–12`, `docs/integrations.md:23–60`. |
| Planner, AI, n8n and reporting | **SOURCE** Rule-based commands, provider polling, durable outbound jobs and an on-request summary exist. | Dedicated model routing, n8n, time blocks, recurring reminders and scheduled daily/weekly reports remain planned. “Today” and “what’s due this week” are aliases for the same bounded summary. `Brief:163–185,525–581,803–929`, `README.md:88–90`, `compose.yaml:1–53`, `app/whatsapp.py:192–239`. |
| Export, backup and demo | **TESTED** Core JSON export and data restoration from a synthetic PostgreSQL dump. Static demo persists in one browser context. | JSON export omits Google records and job history. There is no user-facing import or automated backup workflow. The demo uses browser storage and disables providers. `app/main.py:161–175,300–314`, `README.md:63–85`, `../lifeos-sites-preview/dist/static/browser-api.js:63–96,115–176`, `audit/evidence/04-browser.txt:3,6`, `audit/evidence/05-postgresql.txt:9–10`. |

### Unused data and inactive paths

- **SOURCE** The inbox returns `manually_saved`, but the browser uses the older `unread` and `important` display vocabulary and does not render a manual-save marker. Incoming saved-mail rows omit those per-message indicator fields, so the Important-mail view lacks the Gmail row’s label glyph. Evidence `app/google_service.py:256–266`, `app/google_api.py:88–99`, `static/connections.js:162–169`.
- **SOURCE** Drive change requests include `removed`, `time` and nested `trashed`. The alert path reduces every returned change to the file ID and name. Those requested attributes are unused by the current change summariser. Evidence `app/google_api.py:238–243`, `app/google_service.py:365–381`.
- **SOURCE** The cursor on the Calendar list endpoint has no in-repo browser pagination consumer. Also, the status response sends the configured Google origin and the page relies on the authorize endpoint’s error message to guide the user. These are unused consumer paths, with the REST endpoints still valid for an external owner client. Evidence `app/integration_routes.py:52–74,139–153`, `static/connections.js:38–50,133–159,208–233,284–288`.
- **SOURCE** Separate task, activity and programme list endpoints are documented; the primary browser loads those records from `/v1/dashboard`. Treat them as a supported API surface unless external clients confirm retirement. The demo adapter deliberately disables Google and WhatsApp. Evidence `README.md:50–61`, `app/main.py:161–175,179–181,238–240,284–289`, `static/app.js:79–94`, `../lifeos-sites-preview/dist/static/browser-api.js:115–120`.

## 2. Component connections and failure boundaries

The SQL store belongs to the owner workspace. “Owns” below identifies the part of the code that controls each state, rather than assigning a separate database per module. Evidence `app/db.py:51–176`, `app/main.py:90–113`, `app/integrations.py:22–82`.

| Component | Input → output | Dependencies | Data owned | Failure behaviour → consumer |
| --- | --- | --- | --- | --- |
| Browser shell and core UI | User input and dashboard JSON → views, modal forms and same-origin requests | HTML, styles, local icons and FastAPI | Current view/filter state and unsaved form values | Displays errors/toasts; failed refresh after save asks for reload → owner. `static/index.html:9–65`, `static/app.js:27–31,79–103,338–365,537–557`. |
| Connections UI | Owner actions and status/Google responses → account list, redirects, provider discovery and dialogs | Owner API, Google adapter, shared browser rendering | Selected account, cursor, calendar, list state and request counter | Discards superseded result lists and shows provider errors; config-only readiness label remains → owner. `static/connections.js:9–12,38–75,99–116,186–255,271–329`. |
| Owner auth and middleware | Bearer or cookie, request method and browser headers → authenticated lifecycle or rejection | Owner token, HMAC, FastAPI middleware | Stateless owner session plus per-response headers | 401 unauthorised or 403 for disallowed write; explicit trusted upstream bypass → owner APIs; webhook verifies itself. `app/security.py:8–42`, `app/main.py:28–33,44–69,95–96`. |
| Core routes and validation | JSON and identifiers → status and typed records or audit event | Pydantic, SQLAlchemy, timezone data and seed | Tasks, milestones, attempts, activity, settings and audit actions | Invalid or missing records return 422/404; conflicts return 409; DB errors return 503 → browser and owner scripts. `app/schemas.py:14–86`, `app/main.py:72–113,179–306`. |
| Docker/Uvicorn and startup | Environment and image → upgraded, seeded ASGI process | Python, Alembic and DB health | Process lifecycle and mount configuration | Migration failure keeps the app command from starting; database-backed health marks availability → local host/proxy and operator. `Dockerfile:1–16`, `compose.yaml:1–50`, `app/main.py:27–41,141–144`. |
| SQLAlchemy and migrations | ORM actions and transactions → persistent rows and schema | PostgreSQL or SQLite, driver and revisions | Eleven schema tables plus Alembic state | Session boundaries roll back app exceptions; one DB is required by routes and workers → all server modules. `app/db.py:18–48,51–176`, `alembic/env.py:1–16`, `app/main.py:85–96`. |
| OAuth and accounts | Authenticated start, callback code, state and grants → connected identity and encrypted credentials | Google consent/token/userinfo, PKCE, Fernet and database | OAuth state, linked Google identities and refresh state | Invalid origin/state/scope or mismatched reconnect closes the flow with a result message; provider failures may require consent again → Connections and Google adapter. `app/integration_routes.py:64–102`, `app/google_service.py:120–254`. |
| Gmail provider adapter | Account access token, search or history cursor → metadata, available body text or history results | Gmail APIs, HTTPX and parser | No persistent provider data in adapter | Maps provider errors; missing messages are skipped or become 404; history checkpoint expiry is handled by sync → Inbox, Connections and WhatsApp. `app/google_api.py:32–55,88–156,159–211`, `app/integration_routes.py:116–131`. |
| Drive and Calendar adapters | Account token, name query, date window and cursor → provider metadata, events and deltas | Read-only Google scopes and HTTPX | No persistent provider data in adapters | Errors can yield partial aggregate agenda; limits and provider cursor boundaries apply → Connections, Google poller and WhatsApp. `app/google_api.py:18–23,213–283`, `app/integration_routes.py:134–196`. |
| Google sync and alert producer | Due account, provider pages and snapshots → saved important mail, checkpoints and notification jobs | Per-account tokens, worker schedule and SQL locking | Polling state, saved mail and provider alert jobs | Backoff on provider failure; mail commits before Drive/Calendar, so a secondary failure avoids rolling back committed mail; expired history resets → Important mail and WhatsApp worker. `app/google_service.py:212–239,256–287,289–398`. |
| Meta webhook intake | Challenge or signed text event → verification response or durable deduped command | Meta app secret, verify token, phone ID, owner number and SQL | Command ID digest, text and receipt timestamp | Rejects invalid signature/shape/size; filters unsupported senders/types/ages → command preparation worker. `app/integration_routes.py:199–233`, `app/whatsapp.py:57–59,75–106`. |
| Command router | Persisted, eligible owner text → response, optional task or progress change | Core tables, Google queries for read commands and fixed grammar | Inbound command outcome, permitted application writes and prepared reply | Unknown command returns Help; change and reply commit together; unexpected error rolls back preparation → WhatsApp dispatcher. `app/whatsapp.py:148–161,192–309`. |
| WhatsApp dispatcher | Due prepared job → plain text/template request, retry state or failure | Graph API, HTTPX, owner number, time window and SQL | Delivery job, retry schedule, attempts, error and local status | Timeout/rate exhaustion handled by bounded retry; need window/template; provider acceptance marks local status. Unexpected exception can abort current drain → WhatsApp owner and Connections queue counts. `app/whatsapp.py:108–190`, `app/integrations.py:46–59`. |
| Hosted-demo implementation | Sample fixtures and browser actions → local records, JSON export and source download | Static host, browser localStorage and demo adapter | Browser-origin sample and edits only | Storage exception or unsupported operation raises local UI error. Providers are disabled → demo viewer. `../lifeos-sites-preview/.openai/hosting.json:1`, `../lifeos-sites-preview/dist/static/browser-api.js:28–96,115–177`. |

### End-to-end sequence

The command path and mail-triggered alert path were exercised against simulated providers. Google access token refresh and synthetic DB restore have their own checks. Evidence `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/05-postgresql.txt:1–10`, `app/google_service.py:220–239,289–345`, `app/whatsapp.py:75–106,148–190`.

```mermaid
sequenceDiagram
    actor Owner
    participant Meta as Meta Cloud API
    participant Web as FastAPI webhook
    participant SQL as LifeOS SQL store
    participant Worker as Command and delivery worker
    participant Poll as Google poll worker
    participant G as Google API

    Owner->>Meta: Send approved text command
    Meta->>Web: Signed message event
    Web->>SQL: Store unique inbound command
    Web-->>Meta: Acknowledge
    Worker->>SQL: Claim pending job and commit change plus reply
    Worker->>Meta: Submit response with applicable window
    Meta-->>Worker: API acceptance or error
    Worker->>SQL: Update accepted, retry or failed state

    Poll->>G: Read next Gmail history page
    G-->>Poll: Additions and checkpoint
    Poll->>SQL: Commit saved mail, alert and checkpoint
    Worker->>SQL: Find pending proactive alert
    alt Open window or configured template
        Worker->>Meta: Submit notification
    else Window closed without template
        Worker->>SQL: Hold alert until accepted owner text
    end
```

### State diagrams

Job state describes local actions. Provider acceptance is represented by the stored `sent` status. Health status and receipts are separate concepts in this audit. Evidence `app/whatsapp.py:100–106,138–190`, `audit/evidence/02-expanded.txt:9–12`.

```mermaid
stateDiagram-v2
    [*] --> Pending: Inbound command or alert committed
    Pending --> Prepared: Command change plus reply committed
    Pending --> Waiting: Alert requires window or template
    Prepared --> Expired: Reply window closed
    Pending --> Expired: Command arrived too late for handling
    Pending --> Sent: Alert accepted by API
    Prepared --> Sent: Reply accepted by API
    Prepared --> Pending: Retry with saved reply
    Pending --> Pending: Retry with backoff
    Pending --> Failed: Permanent rejection or attempt limit
    Prepared --> Failed: Permanent rejection or attempt limit
    Waiting --> Pending: Accepted owner message opens window
    Sent --> [*]
    Failed --> [*]
    Expired --> [*]
```

Account state maps the tested callback and source recovery paths. The sync route currently says `queued` even when the effective state requires reconnection. Evidence `app/google_service.py:120–239,277–345`, `app/integration_routes.py:64–108`, `audit/evidence/02-expanded.txt:9–12`.

```mermaid
stateDiagram-v2
    [*] --> Unlinked
    Unlinked --> PendingConsent: Owner initiates OAuth
    PendingConsent --> Unlinked: State invalid, consent denied or scopes missing
    PendingConsent --> Linked: Verified identity and grant stored
    Linked --> PollBackoff: Transient provider failure
    PollBackoff --> Linked: Later successful poll
    Linked --> Linked: Expired history resets baseline
    Linked --> ReconnectRequired: Credentials rejected
    ReconnectRequired --> PendingConsent: Owner reconnects same identity
    Linked --> Unlinked: Revoke grant and remove local records
```

### Broken handoffs, coupling and single points of failure

- **TESTED** A fifth flow acting as an exception boundary matters. When the first mocked WhatsApp delivery job raises unexpectedly, the next job in the same due batch is skipped. The outer worker catches the exception and loops again. A persistent exception can keep the head of the due list in front of subsequent jobs. Evidence `app/integrations.py:46–59`, `app/whatsapp.py:138–142,163–190`, `audit/evidence/02-expanded.txt:11`.
- **TESTED** The account sync endpoint promises a queue event when reconnect is required, but the account remains excluded from due polling. The browser masks the action in that state. The API still needs a truthful response for independent callers. Evidence `app/google_service.py:277–287`, `app/integration_routes.py:105–108`, `static/connections.js:81–91`, `audit/evidence/02-expanded.txt:10`.
- **SOURCE** PostgreSQL and the app process are shared dependencies for web, credentials, OAuth state and workers. The app holds database locks across selected provider operations. Timeline risk under a slow real provider is **NOT TESTED**; the local timeout test confirmed checkpoint preservation for a simulated Gmail failure. Evidence `compose.yaml:1–53`, `app/google_service.py:220–238,289–318`, `app/whatsapp.py:163–190`, `audit/evidence/02-expanded.txt:1–12`.
- **SOURCE** Two external dependencies are outside the server’s control: Google history availability and Meta acceptance/permission state. An asynchronous external send and a local commit cannot be made one database transaction. If acceptance occurs and the local delivery state is lost, the code has no durable provider-ID reconciliation. That double-delivery scenario is **NOT TESTED**. Evidence `app/google_service.py:323–345`, `app/whatsapp.py:108–136,163–190`, `app/db.py:161–176`.

## 3. Test results and coverage

### Evidence ledger

| Run | Result | Evidence |
| --- | --- | --- |
| Existing server suite | **9 passed**. Four core tests and five integration/helper tests, using temporary SQLite and provider mocks. | `audit/evidence/01-baseline.txt:1–9`, `tests/test_core.py:16–97`, `tests/test_integrations.py:103–294`. |
| Expanded local suite | **22 passed, 3 expected failures**. Strict expected failures encode reproducible deficiencies rather than accepting them as successful behaviour. | `audit/evidence/02-expanded.txt:1–12`, `audit/tests/test_contracts_and_recovery.py`. |
| PostgreSQL smoke and backup | **4 passed** on a fresh, loopback-only PostgreSQL 16 instance with dummy schemas. Synthetic INSERT streams matched after dump and restore into another database in the same isolated instance. | `audit/evidence/05-postgresql.txt:1–10`, `audit/tests/postgres_smoke.sh`. |
| Browser walkthrough | **Passed** desktop owner, 390 px mobile, 320 px mobile and independent static demo flows. Google consent and provider data were mocked. | `audit/evidence/04-browser.txt:1–6`, `audit/tests/browser_flows.py`. |
| Static checks | Five application scripts parsed. Local installed packages reported no broken requirements. The pre-audit source archive matches all 38 server source files. | `audit/evidence/07-static.txt:1–3`. |
| Test tooling note | FastAPI’s TestClient emitted a Starlette deprecation warning about its HTTPX test adapter. It did not fail the checks. | `audit/evidence/01-baseline.txt:3–9`, `audit/evidence/02-expanded.txt:2–12`. |

### Coverage by test purpose

| Purpose | Result and limits |
| --- | --- |
| Unit and boundaries | **TESTED** MIME-to-text handling, automatic label classification, safe-link allowlist and authentication-excerpt masking. Blank, overlong and invalid-enum/date task inputs are rejected without rows or audit entries. Max-length permitted values save. Evidence `audit/tests/test_contracts_and_recovery.py:116–136,260–270`, `audit/evidence/02-expanded.txt:1–12`. |
| API and identity integration | **TESTED** Owner gate, cross-site mutation rejection, cookie setup/sign-out, Google scope refusal, wrong reconnect identity, account cap, token refresh and basic Drive/Calendar/Gmail operations. Evidence `tests/test_core.py:31–45`, `tests/test_integrations.py:169–198`, `audit/tests/test_contracts_and_recovery.py:139–174`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`. |
| Provider contract and partial responses | **TESTED with mocks** PKCE redirect fields, active-window versus template payloads, signature and verification checks, malformed or oversized webhook shape, duplicate Drive file changes and a partial Calendar result after one calendar returns a synthetic forbidden response. Provider versions, OAuth policy and request payloads at the real provider remain **NOT TESTED**. Evidence `tests/test_integrations.py:140–166,232–283`, `audit/tests/test_contracts_and_recovery.py:83–113,215–257,273–295`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`. |
| Timeouts, retries and recovery | **TESTED** Gmail history timeout leaves the old checkpoint and pagination token intact. Retrying saves distinct alerts and moves the checkpoint only after success. Expired history rebaselines without sending old mail. Mock Meta timeout stores a prepared reply for retry; after six retryable provider failures a job becomes terminal. Evidence `audit/tests/test_contracts_and_recovery.py:176–225,311–347`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/05-postgresql.txt:1–10`. |
| Concurrent writes | **TESTED** Twelve requests at concurrency eight with one identical learning event key write one attempt and one audit row. Selected case repeated on PostgreSQL. Concurrent competing Google consent requests and multiple production worker replicas are **NOT TESTED**. Evidence `audit/tests/test_contracts_and_recovery.py:297–309`, `audit/tests/postgres_smoke.sh:34–44`, `audit/evidence/05-postgresql.txt:1–10`. |
| Crash and restart | **TESTED** Injected worker exception leaves the polling loop able to run again. Abruptly stopped test-owned Uvicorn after a committed task and confirmed the task and audit row persisted when it restarted against the same SQLite file. PostgreSQL dump/restore was separately checked. Forced PostgreSQL crash, fault injection during a real Meta acceptance, and full production disaster recovery are **NOT TESTED**. Evidence `audit/tests/test_contracts_and_recovery.py:350–383`, `audit/tests/harness.py:19–56`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/05-postgresql.txt:1–10`. |
| Browser end-to-end | **TESTED on local Chromium** Desktop owner records, mocked consent, mail save, Drive, Calendar, export and sign-out. Mobile and static demo paths passed. Safari, Firefox, hardware devices, a real Google account and a real WhatsApp handset are **NOT TESTED**. Evidence `audit/tests/browser_flows.py:15–239`, `audit/evidence/04-browser.txt:1–6`. |
| Residual expected failures | **TESTED** WhatsApp readiness is inferred from config. Sync returns queued for an account requiring reconnect. A surprise WhatsApp job exception stops subsequent jobs in that drain. Evidence `audit/evidence/02-expanded.txt:9–12`. |

## 4. Agent behaviour

| Question | Result |
| --- | --- |
| Routing and tool choice | **TESTED** Supported WhatsApp text follows a finite dispatch table for summary, tasks, mail, agenda, Drive, create task and learning completion. Only those domain actions run. Unknown text got Help and wrote no task. Evidence `app/whatsapp.py:192–221,223–309`, `audit/tests/test_contracts_and_recovery.py:283–295`, `audit/evidence/02-expanded.txt:1–12`. |
| Memory and grounding | **SOURCE** Replies read current SQL records or provider excerpts. Saved mail and job rows are durable operational state. There is no model, conversation recall, external retrieval memory or arbitrary tool execution in the inspected routing. LLM hallucination testing is **NOT TESTED**, with no LLM runtime in v0.2. Evidence `app/db.py:51–176`, `app/whatsapp.py:192–309`, `README.md:88–90`, `requirements.txt:1–8`. |
| Provider data versus instructions | **TESTED** A synthetic email excerpt resembling a supported command stayed in alert text and created no task. The only command ingress is owner-filtered WhatsApp text. Model prompt-injection evaluation is **NOT TESTED**, with no model prompt in the current app. Evidence `app/google_service.py:100–104,337–342`, `app/whatsapp.py:75–106,148–161`, `audit/tests/test_contracts_and_recovery.py:425–449`, `audit/evidence/02-expanded.txt:1–12`. |
| Permissions and approval | **TESTED** Non-owner/old text did not create jobs. Explicit permitted text can commit a task or progress update without a second confirmation. Google data scopes are read-only. A broad model approval workflow is absent. Evidence `app/whatsapp.py:75–106,210–220,296–309`, `app/google_api.py:18–23`, `audit/tests/test_contracts_and_recovery.py:283–295`. |
| Loops and failure feedback | **TESTED** No self-directed command loop was exercised. The deterministic worker retries transport failures up to six times and retains the prepared reply. Ordinary replies may still experience provider acceptance ambiguity, and the unexpected per-job failure can interrupt the batch. Evidence `app/whatsapp.py:18–20,138–190`, `audit/tests/test_contracts_and_recovery.py:273–311`, `audit/evidence/02-expanded.txt:11–12`. |
| Answer quality | **SOURCE** Prefixes and templates are predictable. At the same time “today” and “what’s due this week” share a summary combining open tasks and FYP due/overdue in seven days, with no real planner. Commands querying unavailable Google accounts can return partial results with an unavailable count. Real-user satisfaction and ambiguity handling beyond the fixed aliases are **NOT TESTED**. Evidence `app/whatsapp.py:192–205,223–234,253–294`. |

## 5. Security and privacy

The audit included local defensive acceptance checks and source review. It used synthetic users, metadata and credentials. Live ingress, production TLS, access policies, advisory databases and third-party security configuration were **NOT TESTED**. Evidence `audit/tests/local_server.py:15–68`, `audit/tests/provider_mock.py`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/07-static.txt:1–3`.

| Control area | Result |
| --- | --- |
| Authentication and sessions | **TESTED** Anonymous sessions cannot read key owner routes, cross-site mutation is rejected in fixtures, sign-out clears the browser session and dynamic responses are no-store. **SOURCE** Owner token and HMAC cookie are stateless. There is no per-session revocation or app-level login throttling route. Long-running production policy, credential rotation, and reverse-proxy throttling are **NOT TESTED**. Evidence `app/security.py:8–42`, `app/main.py:44–69,147–158`, `tests/test_core.py:31–45`, `audit/tests/test_contracts_and_recovery.py:139–151`, `audit/evidence/04-browser.txt:2`. |
| Authorisation and trust zones | **TESTED** Equivalent OAuth origin/identity checks and Meta HMAC/phone/owner checks worked with dummy identities. **SOURCE** Linked Google accounts share the single owner workspace. Trusted preview intentionally relies on an external access gate and bypasses the owner check. Direct ingress and hosted preview access policy are **NOT TESTED**. Evidence `app/security.py:20–34`, `app/integration_routes.py:64–97,199–233`, `app/google_service.py:177–198`, `app/whatsapp.py:75–106`, `README.md:48`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`. |
| Input and output handling | **TESTED** Typed boundaries reject invalid task input with no writes, webhook payload shape and size are checked, unexpected owner text performs no write, and harmless angle-bracket text stays text in the browser. **SOURCE** Typed ORM operations, URL host filtering, escaped UI strings and Google OAuth state checks are present. An independent security penetration test is **NOT TESTED**. Evidence `app/schemas.py:8–61`, `app/integration_routes.py:219–232`, `app/google_api.py:76–85,103–156`, `static/app.js:28–29,105–115`, `static/connections.js:244–252`, `audit/tests/browser_flows.py:72–83`, `audit/evidence/02-expanded.txt:1–12`. |
| Secrets and sensitive data | **SOURCE** Fernet covers stored Google credentials. Saved-mail metadata and queued text are normal fields. Source ignores exact `.env`, install configs expect environment values, and no provider secrets were read for the audit. Some job bodies persist when waiting or failed. Rotation and actual keys/at-rest storage are **NOT TESTED**. Evidence `app/google_service.py:70–77,200–204`, `app/db.py:124–176`, `app/whatsapp.py:163–190`, `.gitignore:1–8`, `.dockerignore:1–10`, `compose.yaml:24–43`. |
| Provider exposure and redaction | **TESTED** Common authentication-code patterns and snippet URLs are redacted by covered examples. **SOURCE** Ordinary mail excerpts, Drive names and primary-calendar events can be sent to the configured owner via Meta. No general retention schedule, policy per linked account or comprehensive sensitive-data classification is present. Live provider data processing compliance is **NOT TESTED**. Evidence `app/google_api.py:58–73`, `app/google_service.py:337–342,365–398`, `tests/test_integrations.py:286–294`, `docs/integrations.md:40–44`. |
| Logs, auditability and sandbox | **SOURCE** App container is non-root and default HTTP access logging is disabled. SQL hides parameter values and the worker logs exception class on unexpected failure. Stored app audit events contain action, record ID and timestamp. Reverse-proxy logs, container capability restrictions and tamper-resistant audit storage are **NOT TESTED**. Evidence `Dockerfile:7–16`, `app/db.py:29–31,115–121`, `app/main.py:110–113,300–306`, `app/integrations.py:51–59`, `compose.yaml:17–50`. |
| Dependencies | **TESTED** Installed packages satisfy local metadata requirements and five browser scripts parse. **SOURCE** Several Python packages are pinned and local Lucide/fonts are vendored. There is no checked-in transitive dependency lock or advisory scan in the reviewed source inventory. Vulnerability database comparison, upstream provenance and production image policy are **NOT TESTED**. Evidence `requirements.txt:1–8`, `requirements-dev.txt:1–2`, `static/index.html:9–12`, `static/vendor/lucide.min.js:1–6`, `audit/evidence/07-static.txt:1–3`. |

## 6. Performance and limits

### Observed measurements

Single local Uvicorn process using a fresh SQLite database and synthetic data. Three warm-up requests preceded each measurement. The heavier fixture contains 1,200 tasks, 1,200 attempts and 1,200 research rows. CPU is app-process CPU as a percentage of one core. Peak RSS is sampled every 25 ms. The browser, real providers, background delivery and TLS were outside this benchmark. Evidence `audit/tests/benchmark.py:13–100`, `audit/evidence/03-performance.json:2–8,11–19,80–88`.

| Dataset and endpoint | Requests / concurrent | p50 / p95 / max | Throughput | Median body | CPU / peak RSS | Evidence |
| --- | --- | --- | ---: | ---: | --- | --- |
| Demo health | 64 / 8 | 47.7 / 51.8 / 55.4 ms | 177.9/s | 33 B | 22.2% / 82.4 MiB | `audit/evidence/03-performance.json:21–38` |
| Demo dashboard | 16 / 1 | 48.0 / 48.0 / 52.0 ms | 20.7/s | 6,382 B | 11.6% / 83.4 MiB | `audit/evidence/03-performance.json:40–57` |
| Demo dashboard | 40 / 8 | 52.9 / 67.2 / 71.4 ms | 138.8/s | 6,382 B | 65.9% / 84.6 MiB | `audit/evidence/03-performance.json:59–76` |
| 3,600-row dashboard | 16 / 1 | 163.2 / 187.6 / 248.0 ms | 6.6/s | 1,005,350 B | 98.0% / 95.6 MiB | `audit/evidence/03-performance.json:90–107` |
| 3,600-row dashboard | 40 / 8 | 1,491.7 / 2,184.6 / 2,484.9 ms | 5.3/s | 1,005,350 B | 107.6% / 119.0 MiB | `audit/evidence/03-performance.json:109–126` |

**Startup.** Fresh process to first healthy response took 1,045.55 ms for demo data and 700.16 ms for the 3,600-row run. Migration took 52.23 and 42.14 ms respectively; dummy bulk population in the heavier run took 91.26 ms. Single runs reflect process/import and host variance. They establish neither a startup SLA nor that a larger dataset starts faster. Evidence `audit/evidence/03-performance.json:11–19,80–88`.

**First visible degradation.** Every request returned HTTP 200. Outer latency and successful throughput degraded first. At concurrency eight, the heavier dashboard returned a body about 158 times larger, with about 32.5 times the p95 latency and about 26 times lower throughput. This snapshot shows saturation in application work before request failure. Evidence `audit/evidence/03-performance.json:59–76,109–126`.

**Measured bottleneck.** The dashboard loads every task, every attempt/history and every activity row. Programme counting and response encoding run in Python. The profiled synthetic request took 372.4 ms with profiling enabled; `jsonable_encoder` accounted for approximately 329 ms of cumulative time, including recursive work. The six SQL cursor calls totalled 1.49 ms, excluding ORM row materialisation. This supports reducing returned history and encoding first. Evidence `app/main.py:116–138,161–175`, `audit/evidence/06-dashboard-profile.txt:1–18`.

**Background and real workloads.** WhatsApp selects up to 12 jobs per due scan and processes them serially before the worker waits again. Google polling makes provider calls and holds selected account locks while reading a page. These are observed implementation limits. Actual Meta send rate, long-running mixed load, PostgreSQL HTTP throughput, mobile download/render time, uptime and the point at which the service begins returning errors are **NOT TESTED**. Evidence `app/integrations.py:37–82`, `app/whatsapp.py:138–190`, `app/google_service.py:289–318`, `audit/evidence/03-performance.json:2–8,109–126`.

**Tokens and cost.** Zero model tokens and zero paid-provider calls in this audit. The runtime path has no model client to meter. Real infrastructure, provider/template charges, and any future AI cost are **NOT TESTED**. Evidence `audit/evidence/03-performance.json:2–8`, `requirements.txt:1–8`, `README.md:88–90`, `Brief:1123–1188`.

## 7. User journeys

Each row records the observed or source-traced action, response, process, data effect, failure and recovery. Provider interactions in the browser walkthrough were mocked. Evidence `audit/tests/browser_flows.py:15–239`, `audit/evidence/04-browser.txt:1–6`.

### New owner

| Action | Response | Internal process and data change | Failure and recovery | Evidence |
| --- | --- | --- | --- | --- |
| Open app and sign in | App prompts for owner token, then loads Overview | Owner check and signed browser cookie; seed has created the singleton workspace and six milestones | Incorrect token returns 401; enter the correct owner token. Missing service uses workspace retry. | **TESTED** `app/main.py:27–37,147–175`, `static/app.js:481–507,568–584`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/04-browser.txt:2`. |
| Create and find first task | Form validates and a saved task appears; workspace search finds records by title | Validated task inserts SQL row plus audit action; new dashboard supplies local search data | Invalid input stays editable with an error; opening the correct task permits adjustment | **TESTED** `app/main.py:184–205`, `static/app.js:345–387,441–471`, `audit/evidence/04-browser.txt:1–3`. |
| Connect Google | Browser goes to consent and returns to Connections with linked identity | OAuth state, exact-origin check, PKCE, identity validation, encrypted grant and history baseline | Denied permission, bad origin, or wrong reconnect identity returns an error; restart consent from the configured origin | **TESTED with mocks** `app/integration_routes.py:64–97`, `app/google_service.py:120–204`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/04-browser.txt:2`. |
| Open a static demo instead | Sample workspace opens and changes survive reload | Browser adapter writes only the current origin’s localStorage | Separate browser context does not see demo edits and Google tabs are disabled. Use the server source download for live setup. | **TESTED locally** `../lifeos-sites-preview/dist/static/browser-api.js:28–96,115–177`, `audit/evidence/04-browser.txt:6`. Hosted access **NOT TESTED**. |

### Daily owner

| Action | Response | Internal process and data change | Failure and recovery | Evidence |
| --- | --- | --- | --- | --- |
| Review tasks and mark one done or reopened | Row and counts update | Completion flag, timestamp and audit event persist, then browser reloads dashboard | Failed save shows error. If a successful save is followed by failed refresh, app asks for reload. Due today includes an overdue task. | **TESTED** `app/main.py:199–215`, `static/app.js:38,209–224,537–548`, `audit/evidence/04-browser.txt:2–3`. |
| Add milestone, diary, learning, Ibadah or workout entry | Appropriate form closes and record appears | Typed input selects corresponding models and activity kind. Learning attempts update distinct completion counts. | Invalid form stays open. Supported completion actions can use the WhatsApp grammar. | **TESTED** `app/main.py:218–289`, `static/app.js:226–280,389–439`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/04-browser.txt:2`. |
| Browse Gmail and save important mail; check Drive or Calendar | Mail body opens as text; Important mail shows saved record; Drive links and Calendar agenda render | Account-specific read-only provider queries; manual save updates local snapshot; browsing Drive/Calendar does not write provider data | Unavailable account or calendar is surfaced. Switch account/calendar, refresh or reconnect as applicable. | **TESTED with mocks** `app/integration_routes.py:111–196`, `static/connections.js:133–255,308–313`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/04-browser.txt:2`. |
| Send WhatsApp command or wait for an alert | Local webhook accepts signature and worker produces a reply/alert | SQL queue, deterministic router and outbound HTTP call under window/template policy | Backoff on transient failures; outside a window use configured template or wait until owner sends a text. Indefinite wait/failure has limited operator recovery surfaces. | **TESTED with mocks** `app/whatsapp.py:75–221`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`. Handset **NOT TESTED**. |
| Change timezone, export, sign out | Invalid timezone has inline feedback; export downloads; sign-out returns to owner prompt | Settings and audit rows update; export serialises core snapshot; browser clears session cookie | Correct timezone error and retry. Connector records are outside export. Re-authenticate to resume. | **TESTED** `app/main.py:156–158,292–306`, `app/schemas.py:64–82`, `audit/evidence/04-browser.txt:2–3`. |

### Operator acting as admin

LifeOS has no separate in-app admin principal. This journey is for the person operating the deployment. Evidence `app/security.py:20–42`, `app/db.py:51–56,124–137`, `compose.yaml:1–53`.

| Action | Response | Internal process and data change | Failure and recovery | Evidence |
| --- | --- | --- | --- | --- |
| Configure test server and start services | Schema upgrades, owner prompt and health response | DB migrations and seed run before normal request handling | Incomplete config can disable an integration or prevent startup. Set missing settings and rerun boot. | **TESTED locally** `Dockerfile:13–16`, `app/main.py:27–41,141–144`, `app/integrations.py:15–35`, `audit/evidence/03-performance.json:11–19,80–88`. Real proxy **NOT TESTED**. |
| Verify OAuth and WhatsApp readiness | Connections shows local configuration, sync times and queue counts | Status reads stored account and outbox state and uses parsed configuration flags | Indicator can say connected before provider verification. Use a controlled provider acceptance check and label status accurately before release. | **TESTED flags with mocks** `app/integration_routes.py:41–61`, `static/connections.js:79–116`, `audit/evidence/02-expanded.txt:8–12`. Meta approval **NOT TESTED**. |
| Reconnect or unlink a Google account | Reconnect reopens consent; unlink asks for confirmation then removes local saved mail and alerts | Reconnect verifies original provider identity. Link removal revokes grant and deletes account-scoped data | Wrong account produces a reconnect error. If revocation fails, transaction rolls back except the handled already-invalid provider response. | **TESTED with mocks** `app/google_service.py:177–198,241–254`, `static/connections.js:284–306`, `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`. Real revoke **NOT TESTED**. |
| Back up and restore | Test restore yielded equal synthetic data streams | PostgreSQL dump into a separate temporary database, then hash comparison | No production restore procedure execution or credential-key recovery tested. Keep database backup and encryption-key recovery under operator control. | **TESTED disposable PostgreSQL** `README.md:63–77`, `docs/integrations.md:9–13`, `audit/evidence/05-postgresql.txt:9–10`. |

### Unauthorised actor, defensive trace

| Action | Response | Internal process and data change | Failure and recovery | Evidence |
| --- | --- | --- | --- | --- |
| Visit shell and request an owner API as a guest | Shell/login and health are reachable; owner data request returns 401 | Owner dependency rejects before domain handler and no application-data mutation occurs | Authenticate through the intended owner flow or keep access denied | **TESTED** `app/security.py:20–34`, `app/main.py:95–96,141–144,323–325`, `audit/tests/test_contracts_and_recovery.py:139–151`, `audit/evidence/02-expanded.txt:1–12`. |
| Attempt cross-site browser write or wrong-origin OAuth start with dummy inputs | Request rejected with 403/409 | Mutation/origin boundary applies before state creation or provider calls | Restart from configured same origin with a legitimate owner session | **TESTED** `app/main.py:44–57`, `app/integration_routes.py:64–74`, `tests/test_core.py:31–45`, `audit/tests/test_contracts_and_recovery.py:139–151`. |
| Send an invalid, oversized, wrong-owner, or expired dummy webhook event | Invalid signature or shape rejected; wrong owner/expired signed text ignored | Endpoint validates payload and then owner/phone/time conditions. No command job or tool action for ignored events. | Use authorised Meta settings and test sender. Replayed same job ID is deduplicated. | **TESTED with mocks** `app/integration_routes.py:212–233`, `app/whatsapp.py:75–106`, `tests/test_integrations.py:232–257`, `audit/tests/test_contracts_and_recovery.py:273–295`. Any live ingress/abuse assessment is **NOT TESTED**. |

### Developer

| Action | Response | Internal process and data change | Failure and recovery | Evidence |
| --- | --- | --- | --- | --- |
| Unpack server source and review setup | FastAPI source and local Compose instructions available | Migration structure and environment defaults resolve on startup. Demo remains independent. | Primary server tree has no local Git history; establish canonical repository before parallel changes. | **SOURCE** `README.md:13–48`, `alembic.ini:1–4`, `audit/01-system-profile.md:15–20`, `audit/evidence/07-static.txt:1–3`. |
| Run tests before modifying a feature | Existing suite passes; expanded suite flags three expected regressions | Tests use clean schemas and provider doubles, and keep evidence in audit tree | Expected-failure tests become strict failures if the underlying issue is fixed without removing the expected-failure marker | **TESTED** `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`, `audit/tests/test_contracts_and_recovery.py:386–422`. |
| Exercise provider and browser interfaces before a release | Local contracts and UI walkthrough run end-to-end without real accounts | OAuth redirect and remote API traffic are replaced by doubles. Live support needs credentials, eligibility and HTTPS separately. | Stub divergence or real provider shape changes still need an approved acceptance environment | **TESTED locally** `audit/tests/provider_mock.py`, `audit/tests/browser_flows.py:15–37`, `audit/evidence/04-browser.txt:1–6`, `docs/integrations.md:5–44`. |

### Accessibility and mobile observations

**TESTED** Local desktop Chromium showed a named search input, programmatic focus on search and task entry, and working modal dismissal. A filled search field handled Escape in two steps, first clearing and then closing. At 320 and 390 px, navigation returned focus to the toggle, the task dialog fit and the tested pages did not scroll horizontally. **NOT TESTED** Screen-reader interaction, WCAG conformance, colour contrast, zoom/reflow beyond the two widths, keyboard-only completion of all flows, native touch hardware or mobile data conditions. Evidence `audit/evidence/04-browser.txt:1–6`, `audit/tests/browser_flows.py:58–83,160–191`, `static/index.html:15–17,46–65`, `static/app.js:338–366,474–479,587–600`, `static/styles.css:257–285`.

## Findings and priorities

P0 = confirmed critical compromise or irreversible widespread loss. P1 = release blocker for live use. P2 = material operational or functional risk. P3 = usability, clarity or maintenance. Effort is a rough engineering estimate and excludes provider approvals. Reproductions are local unless marked **SOURCE** or **NOT TESTED**.

| ID | Severity | Finding and evidence | Impact | Fix | Effort |
| --- | --- | --- | --- | --- | --- |
| F01 | **P1** | **TESTED** Unexpected delivery exception aborts the rest of the drain. `app/integrations.py:46–59`, `app/whatsapp.py:138–142,163–190`, `audit/evidence/02-expanded.txt:11`. | An item that repeatedly raises can delay unrelated replies and alerts. | Isolate exceptions per claimed job, reschedule with capped backoff and quarantine after a bounded number of faults. Add queue age and last successful drain indicators. | 1–2 days |
| F02 | **P1** | **TESTED** WhatsApp “connected” and template approval wording are inferred from local configuration. Live readiness remains **NOT TESTED**. `app/integration_routes.py:41–61`, `static/connections.js:99–116`, `audit/evidence/02-expanded.txt:9`. | Owner can assume notifications work before a valid sender or template has been confirmed. | Display configured, verified, degraded and failed states. Use an explicit owner-approved acceptance test for live consent, the sender and the approved template. | 1–2 days plus approvals |
| F03 | **P1** | **SOURCE** Delivery state stops at provider acceptance. Receipt updates and provider-ID persistence are missing. Failure after external acceptance is **NOT TESTED**. `app/whatsapp.py:75–106,108–136,163–190`, `app/db.py:161–176`. | Support cannot reliably distinguish delivery, read, loss or potential repeat send. | Store the provider message identifier, ingest authenticated receipt updates, reconcile ambiguous send outcomes and expose accepted versus delivered status. | 2–4 days |
| F04 | **P1 release gate** | **NOT TESTED** Live owner deployment, production TLS, real OAuth consent, Meta eligibility and handset receipt. Local setup docs specify the external requirements; Compose binds loopback. `compose.yaml:44–50`, `docs/integrations.md:5–13,23–60`, `audit/evidence/05-postgresql.txt:1–10`. | A successful local demo or test suite cannot verify that the owner receives alerts in daily use. | Once authorised, commission one persistent private environment, verify HTTPS, consent/revoke, in-window and template delivery, and restore and monitor that environment. | 1–3 days plus approvals |
| F05 | **P2** | **TESTED** Large dashboard returns about 1 MB and p95 2.18 s under eight concurrent requests; recursive encoding dominates a sample profile. `app/main.py:116–138,161–175`, `audit/evidence/03-performance.json:80–127`, `audit/evidence/06-dashboard-profile.txt:1–21`. | Slow navigation/refresh as the owner’s history accumulates and more memory per concurrent request. | Return summary counts and recent rows on Overview, page full records, calculate counts in SQL and avoid re-encoding already encoded structures. Repeat benchmark with representative mobile data. | 2–4 days |
| F06 | **P2** | **TESTED** Manual sync reports “queued” during reconnect-required state even though it cannot be polled. `app/integration_routes.py:105–108`, `app/google_service.py:277–287`, `audit/evidence/02-expanded.txt:10`. | API consumers may wait for work that will never start. | Return an explicit reconnect-required response and expose a real poll result separately from a queue acknowledgement. | Half a day |
| F07 | **P2** | **TESTED/SOURCE** Expired Gmail history resets without replay of missed alerts. Local important-mail snapshots do not reconcile label removals or deletion. `app/google_api.py:204–211`, `app/google_service.py:256–275,323–345`, `audit/tests/test_contracts_and_recovery.py:215–225`. | Stale saved mail or unnoticed gaps in alerts after downtime. | Distinguish manual archive from provider importance, signal gaps, and design a bounded reconciliation with documented notification dedupe. | 2–3 days |
| F08 | **P2** | **SOURCE** Broad default Gmail-to-Meta excerpt sharing, optional activity summaries and no retention scheduler for failed/waiting outbox content. Live policy needs owner sign-off. `app/google_service.py:337–342,365–398`, `app/whatsapp.py:163–190`, `docs/integrations.md:40–44`. | Mail and activity excerpts may remain in local queue storage or be shared more widely than the owner expects. | Introduce explicit per-account notification preferences, excerpt controls, retention/purge policy, queue expiry and a visible preview of payloads. | 2–4 days |
| F09 | **P2** | **SOURCE** Single worker process and DB lock scope include selected external I/O. Replica contention and shutdown/redeploy behaviour under provider slowness are **NOT TESTED**. `app/integrations.py:63–82`, `app/google_service.py:220–238,289–318`, `app/whatsapp.py:148–190`. | Slow provider work may extend lock holds, affect sync/control operations and make restart behaviour harder to predict. | Prefer short claims and leased jobs, isolate the scheduler/dispatcher runtime, and run a replica and shutdown test with injected provider delays. | 2–5 days |
| F10 | **P2** | **SOURCE** Static demo data has no import. JSON export omits connected-provider records; database backup/restore is documented and locally proven on synthetic data only. `app/main.py:161–175,300–306`, `../lifeos-sites-preview/dist/static/browser-api.js:63–96,169–177`, `audit/evidence/05-postgresql.txt:9–10`. | A device reset can lose demo changes; a JSON snapshot does not restore the full operational state. | Name the export’s scope, build explicit import and safe restore for supported records, and automate tested encrypted DB backups with key recovery. | 2–4 days |
| F11 | **P2** | **SOURCE** Owner sessions are stateless and configuration hardening relies on deployment controls. Advisory status and host/sandbox posture are **NOT TESTED**. `app/security.py:8–42`, `app/main.py:147–158`, `Dockerfile:7–16`, `README.md:48`, `audit/evidence/07-static.txt:1–3`. | No app-side session revocation outside token rotation, and an incorrect preview/TLS setup can weaken the access boundary. | Document and enforce the production environment profile. Add rate limits, short/revocable sessions as appropriate, and a dependency/image review process. | 2–4 days |
| F12 | **P2** | **SOURCE** Calendar notifications only inspect a primary-calendar event page over 14 days. Cancellations are filtered and account calendar selection has no second-page UI. `app/google_service.py:383–398`, `app/google_api.py:245–282`, `static/connections.js:208–233`. | Users may assume secondary-calendar or cancelled events will generate alerts. | Explain the supported scope and implement per-calendar cursors and cancelled-event handling if needed. | 2–3 days |
| F13 | **P3** | **TESTED** “Due today” includes overdue work. Filled-search Escape requires one clear and then one close in Chromium. `static/app.js:32–38,153–190,209–223,441–471`, `audit/evidence/04-browser.txt:1–3`. | Labels and keyboard expectations can slow precise planning and dismissal. | Rename or split overdue work and standardise dismissal behaviour if user testing warrants it. | Half a day |
| F14 | **P2 product scope** | **SOURCE** The multi-domain planner, recurring reminders, generative assistant, n8n automations and weekly reporting remain roadmap scope. `Brief:525–581,803–929`, `README.md:88–90`, `app/whatsapp.py:192–239`. | Broader personal-assistant expectations exceed what the fixed commands and activity alerts provide. | Align release language with v0.2, then scope AI, memory, approval and scheduler acceptance cases separately. | Planning 1–2 days |

**P0** No P0 was established by this review. This finding applies to the bounded audit evidence. `audit/evidence/01-baseline.txt:1–9`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/04-browser.txt:1–6`, section 5 test limits.

## What works well and should be kept

- Keep the owner’s small, understandable core domain and offline-friendly local dev setup. Browser paths are usable across desktop and measured mobile widths, and the app remains functional with provider connectivity disabled. Evidence `app/main.py:161–289`, `app/integrations.py:22–35`, `audit/evidence/04-browser.txt:2,4–6`.
- Keep typed input validation, account-bound OAuth with PKCE, encrypted Google credentials, signed webhook intake and a narrowly defined owner command list. Evidence `app/schemas.py:14–82`, `app/google_service.py:120–204`, `app/integration_routes.py:199–233`, `app/whatsapp.py:75–106,192–221`.
- Keep transactional checkpoint/queue writes and the split between committing a command and delivering its reply. Controllable provider failures and replay did not duplicate the tested business actions. Evidence `app/google_service.py:289–345`, `app/whatsapp.py:148–190`, `audit/evidence/02-expanded.txt:1–12`, `audit/evidence/05-postgresql.txt:1–10`.
- Keep a lightweight health endpoint and evolve it with readiness/queue checks. Local health stayed inexpensive in the smoke load, making it a useful platform probe. Evidence `app/main.py:141–144`, `audit/evidence/03-performance.json:21–38`.

## Roadmap and release conditions

| When | Action | Evidence for priority |
| --- | --- | --- |
| Fix now | Isolate unexpected per-job failures, expose truthful connectivity and delivery states, return an honest reconnect-required sync response and make retention/readiness visible. Finalise owner/account policy and define the production environment before enabling live alerts. | F01–F04, F06, F08 and F11. |
| Next | Bound dashboard payload and rerun load tests. Add queue ageing, delivery reconciliation, retention and backup automation. Cover expired Gmail history, wider Calendar coverage and reviewed export/import data boundaries. | F03, F05, F07–F10 and F12. |
| Later | Add planner, model orchestration with limited approved tools, durable approval/correction paths, routine features and reports. Reinforce UX labels and automated accessibility checks. | F13–F14 and sections 4, 7. |

**Not ready for live rollout** until all of the following hold:

1. A named owner confirms the production HTTPS endpoint, Google consent and WhatsApp sender/template setup. An authorised acceptance run confirms a real read-only mailbox/Drive/Calendar flow, a real inbound command, an in-window reply, an approved-template send and a handset receipt.
2. No single failed delivery job blocks an unrelated job. Configuration, accepted, delivered, failed and reconnect-required states are verifiable where applicable. The outbox recovery scenarios are repeated with provider stubs and on PostgreSQL.
3. Define an agreed dashboard latency budget and history size, then make the measured heavy case meet it. A proposed initial gate is p95 below 500 ms at concurrency eight with the same 3,600-row fixture, with a bounded response payload. This target is a recommendation; it was not achieved in the audit.
4. An operator proves restore of the deployment’s database and key, and signs off on retained/sent fields, HTTPS and owner auth configuration. Complete supported browser and basic accessibility acceptance for the intended devices.

Conditions derive from F01–F12 and local evidence `audit/evidence/02-expanded.txt:9–12`, `audit/evidence/03-performance.json:80–127`, `audit/evidence/04-browser.txt:1–6`, `audit/evidence/05-postgresql.txt:9–10`, `docs/integrations.md:5–60`.

### Evidence and rerun

All new scripts and reports live under the server source tree’s `audit/`. The original audit left the baseline profile and application source unchanged. The remediation above changes the server source. The audit tests use fixtures only. Evidence `audit/evidence/07-static.txt:1–3`.

| File | Use |
| --- | --- |
| `audit/evidence/01-baseline.txt` | Existing pytest results. |
| `audit/tests/test_contracts_and_recovery.py`, `audit/tests/provider_mock.py`, `audit/tests/harness.py`, `audit/tests/local_server.py` | Expanded test suite, fake providers, test-owned loopback processes and crash harness. Run `python -m pytest -p no:cacheprovider -q -rx audit/tests/test_contracts_and_recovery.py` with the project’s dev dependencies. |
| `audit/evidence/02-expanded.txt` | Executed pytest results and expected-failure descriptions. |
| `audit/tests/benchmark.py`, `audit/evidence/03-performance.json` | Local benchmark and results. Run `python audit/tests/benchmark.py`. |
| `audit/tests/browser_flows.py`, `audit/evidence/04-browser.txt` | Loopback Chromium end-to-end evidence. Requires installed Playwright and Chromium. Run `python audit/tests/browser_flows.py`. Intermediate browser evidence records a test selector adjustment and the native Escape behaviour. |
| `audit/tests/postgres_smoke.sh`, `audit/evidence/05-postgresql.txt` | Disposable PostgreSQL 16 subset and synthetic dump/restore. The runner requires a cached Postgres 16 Alpine image and a working local Docker daemon. Use `LIFEOS_AUDIT_PYTHON` to point at the test interpreter. |
| `audit/tests/profile_dashboard.py`, `audit/evidence/06-dashboard-profile.txt` | CPU attribution for one synthetic dashboard call. Run `python audit/tests/profile_dashboard.py`. |
| `audit/evidence/07-static.txt` | Installed dependency metadata, JS parsing and source-integrity checks. |
