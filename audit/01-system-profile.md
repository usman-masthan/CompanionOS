# LifeOS system profile

## 1. What LifeOS is and who it serves

**VERIFIED** LifeOS is a personal workspace for Project 100. In the dashboard, one owner can track a final-year research project, record DevOps and MLOps challenge progress, keep Ibadah and fitness logs, and organise tasks. The Google connections add a place to read mail, find files, and view upcoming events. With WhatsApp configured, the owner can use supported commands and receive activity alerts. `README.md:1–11,88–90`, `static/index.html:22–36`, `docs/integrations.md:15–58`.

**INFERRED** The intended user is one person balancing HeteroCal-FL research, two KodeKloud programmes, and personal routines. The product reduces the need to check several places to answer questions such as “what is due?” and “what have I completed?” Google accounts extend that same workspace. `Brief:5–22,255–428`, `app/seed.py:10–17,31–45`, `app/integration_routes.py:41–61,156–196`, `app/whatsapp.py:192–251`.

## 2. What kind of system it is

**VERIFIED** The implemented system is a single-owner web application with a rule-based WhatsApp interface and background integration workers. The server version declares itself as `0.2.0`. The browser loads HTML, CSS and JavaScript and uses the FastAPI application for data. WhatsApp text matches fixed commands and patterns, including task creation and completion logging. `app/main.py:27–41,317–325`, `static/index.html:3–12`, `static/app.js:79–94`, `app/integrations.py:37–82`, `app/whatsapp.py:192–221,296–309`.

**INFERRED** Technically, the closest classification is a modular monolith with an embedded integration worker and a durable notification outbox. “OS” is the product name for a personal workspace. The proposed AI orchestration layer is roadmap scope. `compose.yaml:1–53`, `app/main.py:16–22,317–325`, `app/integrations.py:22–82`, `app/db.py:161–176`, `README.md:88–90`, `Brief:163–185,835–845`.

### Review boundary and evidence

- **VERIFIED** Server source was inspected in `/workspace/work/LifeOS-Agent`. It is an unpacked source tree without local Git history. The sibling Git checkout `/workspace/work/lifeos-sites-preview` was inspected at local commit `96ffc7e`. Its static manifest selects `dist`. All 38 entries in its server download matched the corresponding server files byte for byte at review time. `README.md`, `../lifeos-sites-preview/.openai/hosting.json:1`, `../lifeos-sites-preview/dist/downloads/LifeOS-Agent.zip`, local file and Git inventory.
- **VERIFIED** “Brief” citations refer to the supplied architecture and development document at `../../attachments/b3e009f7-5d7e-4985-838a-37e3a0f1c5a5/Pasted text.txt`. It describes intended architecture, feature IDs, and acceptance criteria. It explicitly describes its design as proposed. `Brief:1–32,253–428,1311–1374,1505–1529`.
- **VERIFIED** The existing offline test suite passed **9 tests** using fresh SQLite databases and mock Google and Meta responses. Five application JavaScript files passed syntax checks. A read-only loopback request returned health status `ok` and app version `0.2.0`. These checks made zero provider API calls. Live consent, production PostgreSQL behaviour, delivery to a handset and the hosted preview URL remain unverified in this audit. `tests/test_core.py:16–97`, `tests/test_integrations.py:27–137,169–294`, `app/main.py:141–144`, `static/app.js`, `static/connections.js`, `../lifeos-sites-preview/dist/static/{app,connections,browser-api}.js`.
- **VERIFIED** The standalone static preview is a localStorage demo with sample records. Its Connections API reports Google and WhatsApp disabled. The server also has a separate trusted-preview mode, which relies on an upstream owner-only gateway and skips provider integrations. `../lifeos-sites-preview/dist/static/browser-api.js:28–96,115–120`, `../lifeos-sites-preview/dist/static/app.js:79–89`, `app/security.py:20–34`, `app/integrations.py:22–35`, `README.md:48`.

## 3. What has been built

**COMPLETE** implements the stated, bounded capability in the reviewed source. **PARTIAL** has a working subset, an operational dependency or an unverified live acceptance path. **BROKEN** is a demonstrated mismatch between provided behaviour and its stated meaning. **STUBBED** is a deliberate demo or placeholder. **MISSING** means the reviewed source has no implementation for that capability. **VERIFIED** denotes direct source or local-check evidence. **INFERRED** denotes a reasoned interpretation or a conclusion from the reviewed inventory.

### Current application and integrations

| Capability | Status | Evidence |
| --- | --- | --- |
| Core dashboard | **COMPLETE** | **VERIFIED** Shows open tasks, due items, FYP deadlines and learning counts from the dashboard API. The “Today’s tasks” calculation includes overdue items and uses due dates rather than completion timestamps. `app/main.py:116–175`, `static/app.js:32–38,153–197`. |
| Owner access | **COMPLETE** | **VERIFIED** Shared owner token, bearer requests, 12-hour signed session cookie and browser sign-out. The local tests check rejection of unauthorised and cross-site writes. The cookie is stateless. Sign-out clears the browser cookie. `app/main.py:28–33,44–69,147–158`, `app/security.py:8–42`, `tests/test_core.py:31–45`. |
| Tasks | **COMPLETE** | **VERIFIED** Create, edit, prioritise, set optional due date and category, complete and reopen. Browser filters and shortcut search cover titles. `app/schemas.py:8–39`, `app/main.py:179–215`, `static/app.js:209–223,373–387,441–471`, `tests/test_core.py:48–65`. |
| Research milestones and diary | **COMPLETE** | **VERIFIED** Six supplied milestones are seeded in a fresh database. Milestones can be added and updated, including completion. Diary entries persist as typed activity logs. `app/seed.py:10–17,31–45`, `app/main.py:218–235,263–289`, `static/app.js:226–246,389–401`. |
| DevOps and MLOps progress | **COMPLETE** | **VERIFIED** Manual attempt logging records programme, day, outcome, duration and notes. Completion counts unique completed days. An optional UUID makes repeated same-payload submission idempotent and conflicting reuse returns 409. `app/main.py:124–138,238–260`, `app/schemas.py:48–54`, `static/app.js:249–273,403–427`, `tests/test_core.py:68–80`. |
| Ibadah and workout entries | **COMPLETE** | **VERIFIED** Add and list dated entries with duration and notes. This is the generic activity-log scope described in the current README. `README.md:7–11`, `app/main.py:263–289`, `app/db.py:104–112`, `static/app.js:226–235,276–280,429–439`, `tests/test_core.py:83–97`. |
| Workspace settings and title search | **COMPLETE** | **VERIFIED** Workspace name, IANA time zone, and browser search of pages, task titles and milestone titles. Search uses already-loaded data and returns up to 15 matches. `app/main.py:292–297`, `app/schemas.py:64–82`, `static/app.js:283–299,441–471`. |
| Workspace JSON export and activity audit | **PARTIAL** | **VERIFIED** Export returns dashboard data and audit events. Google saved mail, account state and WhatsApp queue entries are outside that export. The audit records supported write events as action, record ID and timestamp. There is no import, audit viewer or general undo route in the reviewed app. `app/main.py:110–113,161–175,179–315`, `app/db.py:115–176`, `static/app.js:283–300`. |
| Google account linking and disconnection | **PARTIAL** | **VERIFIED** Three-account cap, auth-code OAuth with PKCE, single-use state, verified Google identity, encrypted credentials, refresh, reconnect and grant revocation are implemented. Mock tests linked three accounts and rejected a fourth. Live Google consent was outside the audit. `app/integration_routes.py:64–102`, `app/google_service.py:120–254`, `tests/test_integrations.py:140–154,169–198,228–229`. |
| Gmail browse, search and read | **PARTIAL** | **VERIFIED** One account at a time in the dashboard. Gmail search and provider pagination are implemented. The message viewer extracts plain text or HTML text, skips named attachments and truncates extracted text. WhatsApp search queries the first result page per linked account. Live Gmail was outside the audit. `app/integration_routes.py:116–126`, `app/google_api.py:103–202`, `static/connections.js:133–159,244–255`, `app/whatsapp.py:253–276`. |
| Important mail | **PARTIAL** | **VERIFIED** Backfill imports messages marked Important or Starred by Gmail. Manual Save and subsequent history additions write local snapshots keyed by account and message ID. History requests cover additions, and no per-message unsave path is exposed. `app/google_api.py:88–100,204–211`, `app/google_service.py:256–275,289–345`, `app/db.py:149–158`, `app/integration_routes.py:111–131`. |
| Drive browsing and search | **PARTIAL** | **VERIFIED** Read-only file metadata, name search, provider pagination and Google links in the dashboard. WhatsApp searches across linked accounts. Scope is metadata, so in-app document contents, editing and uploads are outside this implementation. `app/google_api.py:18–23,76–85,213–243`, `app/integration_routes.py:134–136`, `static/connections.js:133–159,171–175`, `app/whatsapp.py:288–294`. |
| Calendar browsing and agenda | **PARTIAL** | **VERIFIED** Combined upcoming view for selected/primary calendars and a per-calendar paged view. Combined view uses the first calendar-list page, up to eight calendars per account and up to 150 returned events. WhatsApp uses primary calendars and returns up to eight events over seven days. Calendar write scopes are absent. `app/integration_routes.py:139–196`, `app/google_api.py:18–23,245–283`, `static/connections.js:143–159,208–233`, `app/whatsapp.py:278–286`. |
| WhatsApp inbound assistant and commands | **PARTIAL** | **VERIFIED** Meta webhook challenge and signature checks, owner/sender filtering, message replay deduplication and fixed text commands are implemented. Reads include summary, tasks, mail, files and agenda. Writes include task creation and completion of a DevOps or MLOps challenge day. Mock tests cover signed intake and single execution on retry. Live Meta acceptance was outside the audit. `app/integration_routes.py:199–233`, `app/whatsapp.py:75–106,148–161,192–309`, `tests/test_integrations.py:232–257`. |
| New-email WhatsApp summaries | **PARTIAL** | **VERIFIED** Post-link Gmail additions can queue sender, subject and an excerpt. Classification uses message labels. The formatter masks common authentication-code patterns and removes raw links from ordinary excerpts. Historical backfill populates Important mail without generating alerts. No live handset delivery or comprehensive redaction test was performed. `app/google_service.py:289–345`, `app/google_api.py:58–100`, `tests/test_integrations.py:201–229,286–294`. |
| Drive and Calendar activity alerts | **PARTIAL** | **VERIFIED** A separate five-minute activity check is eligible with WhatsApp and the activity flag. Drive batches changes per page. Calendar snapshots cover new or changed events in the primary calendar over 14 days and use the first event page. Calendar cancellations are filtered from the provider results and this path does not generate cancellation alerts. The offline integration fixture disables these activity checks. `app/google_service.py:317–398`, `app/google_api.py:263–283`, `tests/test_integrations.py:103–137`. |
| WhatsApp delivery queue and templates | **PARTIAL** | **VERIFIED** PostgreSQL-compatible job locking and dedupe, retry/backoff for transport errors, 429 and server errors, and plain text versus template selection. Without a template, proactive alerts wait for an eligible inbound text. A job marked `sent` means Graph API acceptance with a message ID. Delivery/read receipts are not processed, and the provider message ID is not retained. `app/db.py:161–176`, `app/whatsapp.py:75–190`, `tests/test_integrations.py:201–229,232–283`. |
| WhatsApp live-readiness indicator | **BROKEN** | **VERIFIED** The page says “Business Cloud API connected” from a Boolean derived from parsed configuration. “An approved outbound template is configured” is also driven by a nonempty name. An isolated probe with dummy values showed both flags true with zero provider calls. This indicator cannot confirm a valid connection or approved template. `app/integrations.py:15–35`, `app/integration_routes.py:41–61`, `static/connections.js:99–116`. |
| In-app app backup and recovery | **PARTIAL** | **VERIFIED** Compose uses a named PostgreSQL volume and README documents manual dump and restore. The export is a separate JSON snapshot. Automatic backups, a restore UI and automated restore acceptance evidence are absent from the reviewed project. `compose.yaml:2–15,52–53`, `README.md:63–85`, `app/main.py:300–306`, `tests/test_core.py:83–97`. |
| Static demo integration controls | **STUBBED** | **VERIFIED** The static build simulates core actions against localStorage and injects disabled Google and WhatsApp state. It can download the real server source. It has no server persistence, provider calls or cross-device sync. `../lifeos-sites-preview/.openai/hosting.json:1`, `../lifeos-sites-preview/dist/static/browser-api.js:63–96,115–177`, `../lifeos-sites-preview/dist/static/connections.js:94–103`. |
| AI agent orchestration and general chat | **MISSING** | **VERIFIED** The delivery path reaches a deterministic command switch. The OpenAI Responses API orchestration, model-selected tools, conversational recall and unrestricted natural-language task handling are roadmap items. `README.md:88–90`, `requirements.txt:1–8`, `app/whatsapp.py:192–221`, `app/main.py:317–325`, `Brief:163–185,835–845`. |
| n8n, recurring briefings and planner | **MISSING** | **VERIFIED** There is code for polling and dispatch. There is no n8n service, planner engine, schedule approvals, deadline reminder clock, daily brief or scheduled weekly reports in the reviewed application. `compose.yaml:1–53`, `app/integrations.py:37–82`, `app/main.py:141–325`, `README.md:88–90`, `Brief:525–581,864–929`. |
| Always-on production delivery | **MISSING** | **INFERRED** The reviewed source provides a loopback-bound Compose app and a static Sites build. A public HTTPS reverse proxy, production environment, live provider credentials and operating procedures remain deployment inputs. The loopback health check verified only the local service. `compose.yaml:17–50`, `docs/integrations.md:7–13,23–44`, `../lifeos-sites-preview/.openai/hosting.json:1`, `Brief:1102–1119`. |

### Original feature-spec coverage

**VERIFIED** Each group below uses the IDs from the supplied specification. Rows marked **INFERRED** classify evidenced generic functionality or the absence of dedicated implementation in the reviewed inventory. `Brief:253–428`, `app/db.py:51–176`, `app/main.py:141–325`, `static/index.html:22–36`.

| IDs and features | Status | Evidence |
| --- | --- | --- |
| CORE-01 user profile and preferences | **PARTIAL** | **VERIFIED** Singleton workspace name and time zone. There is no profile record per user. `app/db.py:51–56`, `app/main.py:292–297`. |
| CORE-02 personal goals | **MISSING** | **INFERRED** No goal model or goals route. `Brief:261–263,809–813`, `app/db.py:51–121`, `app/main.py:179–238`. |
| CORE-03 goal milestones | **PARTIAL** | **VERIFIED** Milestones stand alone with title, date, notes and completion. There is no goal association. `app/db.py:73–80`, `app/main.py:218–235`. |
| CORE-04 task creation, CORE-05 prioritisation, CORE-07 completion, CORE-09 deadlines | **COMPLETE** | **VERIFIED** Create and edit tasks, assign priority and due dates, toggle completion, view task and milestone deadlines. `app/schemas.py:8–45`, `app/main.py:179–235`, `static/app.js:105–130,209–223`. |
| CORE-06 task scheduling, CORE-10 calendar management, CORE-11 time tracking | **PARTIAL** | **VERIFIED** Task due dates, read-only calendar events and manually entered minutes. No task time blocks, calendar writes or timer start/stop endpoints. `app/db.py:59–70,91–112`, `app/schemas.py:18–23,48–61`, `app/integration_routes.py:139–196`, `Brief:818–822`. |
| CORE-08 recurring tasks, CORE-12 daily plans, CORE-13 weekly plans, CORE-14 overlap detection, CORE-15 dynamic rescheduling | **MISSING** | **INFERRED** The implemented records, browser views and workers cover task due dates, calendar browsing and alerts. There is no recurrence or schedule solver. `app/db.py:51–121`, `app/main.py:179–235`, `app/integrations.py:37–82`, `Brief:525–581`. |
| CORE-16 notes/ideas, CORE-17 habit tracking | **PARTIAL** | **VERIFIED** Notes on operational records and a generic worship log. No independent inbox, habit definitions or streaks. `app/db.py:59–112`, `app/main.py:263–289`, `static/app.js:226–235,429–439`. |
| CORE-18 notifications and reminders | **PARTIAL** | **VERIFIED** Provider-event WhatsApp alerts and queue. No timed reminder API or user-defined reminder model. `app/google_service.py:323–398`, `app/whatsapp.py:138–190`, `app/db.py:51–176`, `Brief:828,870–879`. |
| CORE-19 daily reflection, CORE-20 weekly performance reports | **MISSING** | **INFERRED** The dashboard and on-demand WhatsApp summary cover current records. Daily reflection and automated weekly reporting have no dedicated implementation. `app/main.py:161–175,263–306`, `app/whatsapp.py:223–234`, `README.md:88–90`. |
| CORE-21 long-term analytics, CORE-22 persistent memory | **PARTIAL** | **VERIFIED** SQL records and current progress aggregation persist. There is no separate AI memory, conversation context, semantic retrieval or trend pipeline. `app/db.py:51–176`, `app/main.py:124–175`, `app/whatsapp.py:148–190`, `Brief:434–460,504–523`. |
| CORE-23 export, CORE-24 backup and recovery | **PARTIAL** | **VERIFIED** Core JSON export and documented manual PostgreSQL backup/restore. Integration records are outside the JSON export. No scheduled backup or import path. `app/main.py:161–175,300–306`, `README.md:63–85`, `compose.yaml:1–53`. |
| RES-01 FYP milestones, RES-18 research diary | **COMPLETE** | **VERIFIED** Seeded and editable milestones and a generic dated research diary. `app/seed.py:10–17,31–45`, `app/main.py:218–235,263–289`, `static/app.js:226–247`. |
| RES-02 research tasks, RES-05 literature notes, RES-19 research time | **PARTIAL** | **VERIFIED** Research is a task category, diary notes are free text and minutes are entered manually. There is no literature-note entity or live timer. `app/schemas.py:8–11,18–23,57–61`, `app/db.py:59–70,104–112`, `static/app.js:226–235,429–439`. |
| RES-03 reading queue, RES-04 paper metadata, RES-06 to RES-09 questions, hypotheses, gaps and dataset verification | **MISSING** | **INFERRED** No dedicated queue or research-artifact model or UI. Generic tasks or diary entries can hold text about these topics. `Brief:290–313`, `app/db.py:59–112`, `static/app.js:226–247`. |
| RES-10 to RES-17 experiment registration, configurations, results, failures, decisions, meetings, feedback and thesis chapter progress | **MISSING** | **INFERRED** Database and research page provide milestones and diary only as dedicated research records. External calendar browse does not create supervisor-meeting records. `Brief:301–308`, `app/db.py:73–80,104–112`, `app/main.py:218–235,263–289`, `static/app.js:238–247`. |
| RES-20 GitHub integration, RES-21 research risks, RES-22 weekly research reports | **MISSING** | **INFERRED** No GitHub runtime client, risk register or research report under the reviewed research and integration paths. `app/integrations.py:9–10,22–35`, `app/main.py:218–235,263–315`, `requirements.txt:1–8`. |
| EDU-01 programme registration | **PARTIAL** | **VERIFIED** The two programmes are seeded. The learning API lists programmes and logs attempts. It has no programme-creation route. `app/seed.py:40–43`, `app/main.py:238–260`, `app/schemas.py:48–54`. |
| EDU-02 to EDU-06 challenge numbers, completed/attempted/failed status and duration, EDU-13 percentage | **COMPLETE** | **VERIFIED** The learning screens and API support those fields, aggregate distinct completions and display percentage. `app/schemas.py:48–54`, `app/main.py:124–138,243–260`, `static/app.js:142–150,249–273`, `tests/test_core.py:68–80`. |
| EDU-07 technical notes/commands and EDU-08 errors/solutions | **PARTIAL** | **VERIFIED** A free-text notes field records this content without dedicated command, error or solution fields. `app/db.py:91–101`, `static/app.js:403–419`. |
| EDU-09 to EDU-12 technology tracking, generated questions, spaced revision, practical confidence. EDU-14 to EDU-16 gap analysis, weekly reports and FYP linkage | **MISSING** | **INFERRED** The learning data and UI contain attempt records, notes and completion progress. These specific learning workflows are absent. `Brief:334–351`, `app/db.py:83–101`, `app/main.py:124–138,238–260`, `static/app.js:249–273`. |
| IBD-03 to IBD-05 worship routine, Quran log and notes. IBD-11 private reflection | **PARTIAL** | **VERIFIED** Generic private worship entries can hold that information. There are no structured routines or dedicated Quran and reflection records. `app/db.py:104–112`, `app/main.py:274–276`, `static/app.js:22–26,226–235,276–280`. |
| IBD-01 to IBD-02 prayer timetable/reminders and IBD-06 to IBD-10 knowledge, voluntary planning, collections, Ramadan and Friday scheduling | **MISSING** | **INFERRED** No dedicated prayer source, timetable, adjustment rules, reminders or collections. `Brief:393–411`, `app/db.py:104–112`, `app/integrations.py:22–35`, `static/app.js:276–280`. |
| FIT-03 workout sessions | **COMPLETE** | **VERIFIED** Generic workout entry with date, duration and notes. `app/schemas.py:57–61`, `app/main.py:279–289`, `static/app.js:276–280,429–439`. |
| FIT-07 walking/cardio and FIT-10 sleep/recovery | **PARTIAL** | **VERIFIED** The UI allows free-text activity entries for walking and recovery. No dedicated cardio metrics or sleep model. `app/db.py:104–112`, `static/app.js:276–280,429–439`. |
| FIT-01 to FIT-02 goals and weekly schedule. FIT-04 to FIT-06 exercise library, sets/reps, weights. FIT-08 to FIT-09 body measures. FIT-11 to FIT-12 progression and summary | **MISSING** | **INFERRED** No dedicated fitness planning, measurements, exercise data or analytical/reporting endpoints. `Brief:413–428`, `app/db.py:104–112`, `app/main.py:279–315`, `static/app.js:276–280`. |

### Automation in the brief versus current workers

**VERIFIED** The brief lists WF-01 to WF-12 as n8n workflows. The source implements none as n8n workflow files or a deployed n8n service. WF-01 incoming messages and WF-02 executing allowed actions each have a **PARTIAL** functional equivalent in the Python webhook and command handler, without a model tool registry. WF-10 periodic health has a **PARTIAL** equivalent in Compose health checks. WF-03 to WF-09 and WF-11 to WF-12 are **MISSING** as defined in the brief. Provider-event alerts, retry logging and manual backup commands cover smaller tasks. `Brief:864–929`, `compose.yaml:1–53`, `app/integration_routes.py:199–233`, `app/whatsapp.py:148–221`, `app/integrations.py:46–82`, `README.md:63–90`.

## 4. Components, agents, services, databases and integrations

### Runtime components

| Component | Role and evidence |
| --- | --- |
| Browser shell | **VERIFIED** `static/index.html` loads local styling, Lucide, the Connections module and the main browser module. The sidebar exposes Overview, Tasks, Research, Learning, Connections, Ibadah, Fitness and Settings. `static/index.html:3–36,58–65`. |
| Workspace browser logic | **VERIFIED** `static/app.js` owns hash routing, dashboard state, API requests, search, settings, login, task and activity forms, and feedback. `static/app.js:9–38,79–103,303–367,369–471,481–601`. |
| Connections browser logic | **VERIFIED** `static/connections.js` handles account status, OAuth navigation, unlink and sync actions, mail detail and save, Drive search, and the combined or per-account Calendar view. `static/connections.js:3–116,133–255,259–338`. |
| Presentation assets | **VERIFIED** `static/styles.css` provides responsive styling, local Inter/Manrope fonts and the Orbit image. Lucide is vendored at version `0.468.0`. Fonts and icon licence files are present. `static/styles.css:1–2,42–59,93,240–307`, `static/vendor/lucide.min.js:1–6`, `static/vendor/{Inter,Manrope,Lucide}-LICENSE`, `static/orbit.webp`. |
| FastAPI and core domain logic | **VERIFIED** `app/main.py` creates the ASGI application, applies middleware, seeds core data, owns dashboard/task/research/learning/activity/settings routes and mounts browser files. `app/schemas.py` validates typed inputs. `app/__init__.py` is the package marker. `app/main.py:27–96,99–138,141–325`, `app/schemas.py:8–86`, `app/__init__.py`. |
| Security boundary | **VERIFIED** `app/security.py` implements the shared owner token and signed cookie. `app/main.py` applies the browser mutation header and fetch-site check, CSP, no-store policy for dynamic responses and generic database errors. The webhook branch is verified separately. `app/security.py:8–42`, `app/main.py:44–87`, `app/integration_routes.py:199–233`. |
| Database and seeding | **VERIFIED** `app/db.py` resolves the connection URL, creates the SQLAlchemy engine and session factory, and defines the records. `app/seed.py` seeds the singleton settings, milestones and programmes once, with optional sample records. Its conflict helper is reused for idempotent inserts. `app/db.py:18–48,51–176`, `app/seed.py:10–84`. |
| Schema migrations | **VERIFIED** Alembic reads the same database URL and metadata. Revision 0001 creates core storage and 0002 adds the Google and WhatsApp tables. The template scaffolds future migration files. `alembic.ini:1–4`, `alembic/env.py:1–16`, `alembic/script.py.mako:1–28`, `alembic/versions/0001_create_lifeos_core_tables.py:14–88`, `alembic/versions/0002_add_google_connections_and_whatsapp_.py:14–77`. |
| Integration routes | **VERIFIED** `app/integration_routes.py` mounts owner-authorised Google/connection APIs and separate Google callback and Meta webhook routes. The combined Calendar query fans out across linked accounts and reports unavailable calendars. `app/integration_routes.py:20–196,199–233`. |
| Google service | **VERIFIED** `app/google_service.py` owns configuration, OAuth state and grants, encrypted access and refresh credentials, account management, polling checkpoints, important-mail persistence and alert creation. `app/google_service.py:16–104,107–254,256–398`. |
| Google API adapter | **VERIFIED** `app/google_api.py` calls official OAuth, Gmail, Drive and Calendar endpoints over HTTPX, maps provider errors, normalises email and calendar data, and parses text for the viewer. `app/google_api.py:12–55,58–156,159–283`. |
| WhatsApp transport and command router | **VERIFIED** `app/whatsapp.py` configures Meta, filters authenticated owner text, queues commands, follows a fixed command grammar, reads/writes application data, and sends replies. This is the only conversational command processor in the reviewed source. `app/whatsapp.py:18–106,108–221,223–325`, `README.md:88–90`. |
| Worker lifecycle | **VERIFIED** `app/integrations.py` starts two conditional in-process loops around a shared HTTPX client. One checks Google accounts due for work every 10 seconds and can process those accounts concurrently. The other checks WhatsApp jobs every three seconds and drains up to 12 due jobs per iteration. `app/integrations.py:22–82`, `app/google_service.py:283–318`, `app/whatsapp.py:138–142`. |
| Process, network, and persistent services | **VERIFIED** `Dockerfile` supplies Python 3.11, Alembic and Uvicorn. Compose defines the `app` and `postgres` services. PostgreSQL 16 Alpine has a named volume and no published database port in Compose. A loopback port exposes the web app to the local host. `Dockerfile:1–16`, `compose.yaml:1–53`. |
| Static Sites demo | **VERIFIED** A separate static `dist` contains a near-copy of the browser UI, a browser API adapter, and a server source ZIP. The adapter creates sample records, saves edits by browser origin and exports JSON with a Blob. Its Google and WhatsApp capability flags are hard-coded off. `../lifeos-sites-preview/.openai/hosting.json:1`, `../lifeos-sites-preview/dist/index.html:9–13`, `../lifeos-sites-preview/dist/static/app.js:79–89,293–301,522–526`, `../lifeos-sites-preview/dist/static/browser-api.js:28–96,115–177`, `../lifeos-sites-preview/dist/static/connections.js:94–103`. |
| Tests and launch documentation | **VERIFIED** Two pytest files use isolated FastAPI clients and migrated databases. Provider boundary tests use fake HTTP responses. README and integration setup documents describe local development, OAuth, the Meta connection, and backups. `tests/test_core.py:16–97`, `tests/test_integrations.py:27–137,169–294`, `README.md:13–90`, `docs/integrations.md:1–67`. |

### Data stores

| Store/table | What it holds and evidence |
| --- | --- |
| PostgreSQL and SQLite | **VERIFIED** PostgreSQL is the Compose store. An explicit `LIFEOS_DATABASE_URL` overrides host-based PostgreSQL configuration. Without either, the application defaults to `sqlite:///lifeos.db`. Tests create isolated SQLite databases. Alembic tracks migrations separately. `app/db.py:18–31`, `compose.yaml:1–27,52–53`, `alembic/env.py:1–16`, `tests/test_core.py:16–28`, `tests/test_integrations.py:103–137`. |
| `settings` and `tasks` | **VERIFIED** Singleton workspace name/time zone, and task title, category, priority, due date, notes and completion timestamps. `app/db.py:51–70`, `app/seed.py:31–38`. |
| `milestones` | **VERIFIED** Independent due-date records with completion and notes. `app/db.py:73–80`. |
| `learning_programmes`, `challenge_attempts` | **VERIFIED** Programme metadata and associated attempts with day, status, duration, notes and timestamp. Attempts reference their programme. `app/db.py:83–101`. |
| `activity_logs`, `audit_events` | **VERIFIED** Typed research, Ibadah and fitness entries, plus action, affected record ID and timestamp for recorded changes. `app/db.py:104–121`, `app/main.py:110–113,263–289`. |
| `google_accounts`, `google_oauth_states` | **VERIFIED** Account identity, encrypted OAuth credentials, polling cursors and status, plus short-lived state hashes and PKCE verifiers. One state is consumed once. Google identities grant provider permissions to the single workspace. `app/db.py:124–146`, `app/google_service.py:120–204`. |
| `google_saved_mail` | **VERIFIED** Account-scoped message ID, sender, subject, snippet, receipt timestamp, and manual-save flag. A full viewed body is obtained on demand. The composite key deduplicates saved mail. `app/db.py:149–158`, `app/google_service.py:92–97,256–275`, `app/google_api.py:173–183`. |
| `whatsapp_jobs` | **VERIFIED** SQL inbox/outbox for inbound commands and outbound replies or alerts. Rows hold a dedupe ID, optional Google account, payload text, timing, attempts, status and last error. Successful sends clear the message body. `app/db.py:161–176`, `app/whatsapp.py:96–106,148–190`. |
| Demo localStorage | **VERIFIED** Persists seeded demonstration tasks, milestones, attempts, activity and settings inside a single browser origin. The demo download materialises a JSON snapshot. `../lifeos-sites-preview/dist/static/browser-api.js:4–17,28–96,115–177`. |

### External services and trust boundaries

- **VERIFIED** Google Accounts handles consent and authorization codes. Google’s OAuth and userinfo endpoints handle token exchange, refresh, revocation and verified account identity. Gmail v1, Google Drive v3 and Calendar v3 supply read-only application data. Drive access is limited to metadata. KodeKloud is a manually tracked learning programme, with no KodeKloud API call in that flow. `app/google_api.py:12–23,159–283`, `app/google_service.py:120–254`, `app/seed.py:40–43`, `app/main.py:238–260`.
- **VERIFIED** Meta WhatsApp Business Cloud API sends webhook events and accepts outbound messages at the configured Graph API version. LifeOS checks the request signature, business phone ID and owner number, and can send formatted Gmail/Drive/Calendar excerpts to that number. Enabling the connector therefore authorises a path for selected Google-derived data to leave LifeOS for Meta. `app/integration_routes.py:199–233`, `app/whatsapp.py:34–59,75–136`, `app/google_service.py:323–398`, `docs/integrations.md:40–44`.
- **VERIFIED** OAuth token encryption is application-level Fernet. Saved mail metadata and queued message bodies are ordinary database fields. The database/backup protection in a real deployment depends on where it is hosted and how backups are stored. `app/google_service.py:70–77,200–204`, `app/db.py:149–176`, `README.md:63–77`.
- **INFERRED** Holding database locks across some provider operations may couple provider latency to per-account synchronisation or queue delivery. A provider acceptance followed by a local transaction failure can leave a send eligible for retry. The code-level controls support deduplicated job creation and command execution, with no established exactly-once external delivery guarantee. `app/google_service.py:220–238,289–318`, `app/whatsapp.py:108–136,148–190`, `tests/test_integrations.py:232–257`.

## 5. Architecture and data flows

### Deployment architecture

**VERIFIED** The diagram maps the checked-in Compose services and in-process modules. HTTPS termination is an external hosting input for live callbacks. The separate static preview uses browser storage. `Dockerfile:13–16`, `compose.yaml:1–53`, `app/main.py:27–41,317–325`, `app/integrations.py:22–82`, `docs/integrations.md:7–11,23–44`, `../lifeos-sites-preview/.openai/hosting.json:1`, `../lifeos-sites-preview/dist/static/browser-api.js:63–96,115–120`.

```mermaid
flowchart LR
    Owner["Workspace owner"]
    Chat["Owner WhatsApp number"]
    HTTPS["HTTPS endpoint for live callbacks"]
    GoogleAuth["Google Accounts and OAuth"]
    GoogleData["Gmail, Drive and Calendar APIs"]
    Meta["Meta WhatsApp Cloud API"]

    subgraph Server["LifeOS server"]
        ASGI["Uvicorn and FastAPI"]
        Core["Core routes and owner authentication"]
        Routes["Google routes and Meta webhook"]
        GoogleSvc["Google service and polling worker"]
        WhatsAppSvc["Command router and delivery worker"]
        ORM["SQLAlchemy sessions"]
        Db[("PostgreSQL with persistent volume")]
        Migration["Alembic migrations and initial seed"]
        ASGI --> Core
        ASGI --> Routes
        Core --> ORM
        Routes --> GoogleSvc
        Routes --> WhatsAppSvc
        GoogleSvc --> ORM
        WhatsAppSvc --> ORM
        ORM --> Db
        Migration --> Db
    end

    Owner -->|"Dashboard and owner API"| ASGI
    Owner -->|"Consent"| GoogleAuth
    GoogleAuth -->|"Callback"| HTTPS
    HTTPS --> ASGI
    GoogleSvc <-->|"Code exchange, refresh and revocation"| GoogleAuth
    GoogleSvc <-->|"Read-only queries and history"| GoogleData
    Chat <-->|"Messages"| Meta
    Meta -->|"Signed webhook"| HTTPS
    WhatsAppSvc -->|"Text or approved template"| Meta

    subgraph Preview["Separate static Sites preview"]
        Static["Static dashboard and local API adapter"]
        BrowserDB[("Browser localStorage")]
        Static <--> BrowserDB
    end
    Owner -->|"Interactive sample data"| Static
```

### Browser actions and Google OAuth

**VERIFIED** The dashboard sends same-origin requests and mutating requests include a LifeOS header. The Google flow adds an exact-origin check, state cookie, one-time state record, PKCE and another owner check on callback. Before saving a grant, the server checks its scopes, verified identity and Gmail profile. `static/app.js:79–94,345–365,568–585`, `app/main.py:44–69,90–113,147–175`, `app/integration_routes.py:64–97`, `app/google_service.py:120–204`.

```mermaid
sequenceDiagram
    actor Owner
    participant Browser
    participant App as FastAPI
    participant SQL as SQL database
    participant Google as Google OAuth and Gmail

    Owner->>Browser: Sign in and change a task
    Browser->>App: Owner session and LifeOS mutation header
    App->>SQL: Persist task change and audit event
    App-->>Browser: Result and refreshed dashboard data

    Owner->>Browser: Connect a Google account
    Browser->>App: Authorize from configured origin
    App->>SQL: Save expiring state hash and PKCE verifier
    App-->>Browser: State cookie and consent URL
    Browser->>Google: Select account and grant scopes
    Google-->>Browser: Redirect with code and state
    Browser->>App: Callback with state and owner session
    App->>SQL: Consume one-time state
    App->>Google: Exchange code, verify identity and obtain Gmail history
    App->>SQL: Store encrypted grant and history checkpoint
    App-->>Browser: Redirect to Connections
```

### Alerts and WhatsApp commands

**VERIFIED** Google polling stores important snapshots and appends alert jobs. Meta intake queues accepted commands. Command effects and the queued reply are committed together before delivery attempts. Template eligibility and the locally computed conversation window control the send path. `app/google_service.py:277–398`, `app/integration_routes.py:212–233`, `app/whatsapp.py:75–106,138–190,192–309`, `app/integrations.py:37–82`.

```mermaid
sequenceDiagram
    participant G as Google APIs
    participant Poll as Google polling worker
    participant SQL as Database and WhatsApp outbox
    participant W as WhatsApp worker
    participant M as Meta Cloud API
    participant H as FastAPI webhook
    actor O as Owner WhatsApp number

    Poll->>G: Read mail history and eligible Drive or Calendar updates
    G-->>Poll: Provider records
    Poll->>SQL: Update checkpoints, save important mail and queue alerts

    O->>M: Send supported command
    M->>H: Signed event
    H->>H: Validate signature, sender, phone ID and event age
    H->>SQL: Insert command once by digest of provider message ID
    H-->>M: Acknowledge webhook

    W->>SQL: Claim due job
    opt Incoming command
        W->>SQL: Commit action and its reply together
    end
    alt Conversation window open or template available
        W->>M: Send text or approved template
        M-->>W: API acceptance or error
        W->>SQL: Record acceptance, retry schedule or failure
        M-->>O: Deliver if accepted by WhatsApp
    else Proactive alert lacks an open window and a template
        W->>SQL: Mark alert waiting for conversation
    end
```

## 6. Stack, entry points, configuration and how to run it

### Technology stack

| Layer | Evidence |
| --- | --- |
| Server and validation | **VERIFIED** The container uses Python 3.11. Runtime packages pin FastAPI 0.168.1 and Uvicorn 0.57.0. Pydantic models validate input through FastAPI. `Dockerfile:1–7,16`, `requirements.txt:1–2`, `app/schemas.py:1–39`. |
| Data and migrations | **VERIFIED** SQLAlchemy 2.1.10, psycopg 3.3.10, Alembic 1.20.1, PostgreSQL 16 Alpine in Compose and SQLite fallback. Time zones use Python zoneinfo with a declared tzdata dependency. `requirements.txt:3–6`, `compose.yaml:2–15`, `app/db.py:18–44`, `app/schemas.py:75–82`. |
| Network and secrets | **VERIFIED** HTTPX 0.29.0, cryptography 48.0.1 Fernet, and Python standard-library HMAC/SHA-256 for cookies, OAuth state hashing, signatures and dedupe. `requirements.txt:7–8`, `app/security.py:1–17`, `app/google_service.py:1–13,70–81`, `app/whatsapp.py:57–59`. |
| Browser and testing | **VERIFIED** Plain HTML/CSS/JavaScript with local icon/font assets and no frontend build required. Pytest 9.2.0 is the development test dependency. `README.md:13–15,79–85`, `static/index.html:3–12`, `requirements-dev.txt:1–2`. |

### Entry points

| Surface | Routes and evidence |
| --- | --- |
| Process and UI | **VERIFIED** Container runs `alembic upgrade head` followed by `uvicorn app.main:app` on port 3000 with access logging disabled. `GET /` serves the dashboard shell. `/static` serves assets. `GET /health` checks database connectivity and reports version. Automatic API docs are disabled. `Dockerfile:13–16`, `app/main.py:40–41,141–144,317–325`. |
| Owner session and overview | **VERIFIED** `POST /v1/session`, `DELETE /v1/session`, `GET /v1/dashboard`. The optional `GET /download/lifeos-source.zip` uses the owner session and only serves a configured file. `app/main.py:147–175,309–314`. |
| Tasks and research | **VERIFIED** `GET/POST /v1/tasks`, `PATCH /v1/tasks/{id}`, `POST /v1/tasks/{id}/complete`, `POST /v1/tasks/{id}/reopen`, `GET/POST /v1/research/milestones`, `PUT /v1/research/milestones/{id}`, `POST /v1/research/logs`. `app/main.py:179–235,269–271`. |
| Learning, activity and settings | **VERIFIED** `GET /v1/learning/programmes`, `POST /v1/learning/challenges/log`, `POST /v1/habits/log`, `POST /v1/fitness/workouts`, `GET /v1/activity`, `PUT /v1/settings`, `GET /v1/export`. `app/main.py:238–306`. |
| Google setup and inbox | **VERIFIED** `GET /v1/connections`, `POST /v1/google/authorize`, `GET /v1/google/callback`, `DELETE /v1/google/accounts/{id}`, `POST /v1/google/accounts/{id}/sync`, `GET /v1/google/important`. `app/integration_routes.py:41–113`, `app/google_service.py:16–18`. |
| Google browsing | **VERIFIED** Under `/v1/google/accounts/{id}`, GET `/mail`, `/mail/{message_id}`, `/drive`, `/calendars` and `/events`, and POST `/mail/{message_id}/save`. Combined view is `GET /v1/google/agenda`. `app/integration_routes.py:116–196`. |
| Meta and demo | **VERIFIED** `GET/POST /v1/whatsapp/webhook` handles subscription verification and signed events. The static Sites entry point is `dist/index.html` and uses browser-local API simulation. `app/integration_routes.py:199–233`, `../lifeos-sites-preview/.openai/hosting.json:1`, `../lifeos-sites-preview/dist/index.html:9–13`, `../lifeos-sites-preview/dist/static/browser-api.js:115–167`. |

### Configuration

| Configuration area | Names and evidence |
| --- | --- |
| Core and database | **VERIFIED** Required Compose values are `LIFEOS_DB_PASSWORD` and `LIFEOS_OWNER_TOKEN`. The app requires at least 24 characters for the owner token outside trusted preview. `LIFEOS_PORT` sets the host port. `LIFEOS_DEMO` controls sample seeding on a fresh data store. `LIFEOS_SECURE_COOKIE` enables secure cookies. `LIFEOS_DATABASE_HOST` is set by Compose and `LIFEOS_DATABASE_URL` is a direct-runtime override. `.env.example:1–5`, `compose.yaml:5–8,24–29,44–45`, `app/main.py:27–37`, `app/db.py:18–31`, `app/seed.py:31–45`. |
| Runtime-only toggles | **VERIFIED** `LIFEOS_TRUSTED_PREVIEW` bypasses app owner auth and disables provider integrations. Use is documented behind an owner-only gateway. `LIFEOS_SOURCE_ARCHIVE` optionally exposes a local ZIP. `LIFEOS_INTEGRATION_WORKERS=0` skips background loops. These are read by the app and are absent from the default Compose pass-through list. `app/main.py:28–35,168,309–314`, `app/security.py:20–26`, `app/integrations.py:22–35,63–76`, `README.md:48`, `compose.yaml:24–43`. |
| Google | **VERIFIED** `LIFEOS_GOOGLE_CLIENT_ID`, `LIFEOS_GOOGLE_CLIENT_SECRET`, `LIFEOS_GOOGLE_REDIRECT_URI`, `LIFEOS_INTEGRATION_KEY`. `LIFEOS_GOOGLE_POLL_SECONDS` defaults to 60 and validates 30–3600. A pending history/backfill page can schedule the next pass at 10 seconds. `LIFEOS_GOOGLE_ACTIVITY_ALERTS` controls the additional Drive and Calendar activity checks. `.env.example:7–13`, `app/google_service.py:31–59,289–318,347–363`. |
| WhatsApp | **VERIFIED** `LIFEOS_WHATSAPP_APP_SECRET`, `LIFEOS_WHATSAPP_VERIFY_TOKEN`, `LIFEOS_WHATSAPP_ACCESS_TOKEN`, `LIFEOS_WHATSAPP_PHONE_ID`, `LIFEOS_WHATSAPP_OWNER_NUMBER`. `LIFEOS_WHATSAPP_API_VERSION`, `LIFEOS_WHATSAPP_TEMPLATE` and `LIFEOS_WHATSAPP_LANGUAGE` set API and template behaviour. Setting names are listed here without credential values. `.env.example:14–21`, `app/whatsapp.py:23–54`, `docs/integrations.md:23–44`. |

### Local launch steps

1. **VERIFIED** From the server project root, copy `.env.example` to a new private `.env` if none exists. Set the database password and a separate owner token. Docker and Compose are the documented default prerequisites. `README.md:13–17,32–40`, `.env.example:1–5`, `compose.yaml:5–8,24–29`.
2. **VERIFIED** Run `docker compose up --build -d --wait`. PostgreSQL becomes healthy first. The app applies migrations, seeds a fresh database and starts, then its health check performs a database query. `README.md:42–46`, `compose.yaml:9–15,17–23,46–50`, `Dockerfile:16`, `app/main.py:27–37,141–144`.
3. **VERIFIED** Open `http://localhost:3000` or your configured host port and sign in with the owner token. Core tools run with provider settings absent. `README.md:3,46–52`, `compose.yaml:44–45`, `app/main.py:147–158`, `app/integrations.py:22–35`.
4. **VERIFIED** For Google, enable Gmail, Drive and Calendar APIs in a Google Cloud project, configure the OAuth consent screen and Web application client, register the exact callback URI and configure the Fernet key privately. Sign into LifeOS at that origin, then use **Connections → Connect Google** for each account. For hosted HTTPS, set secure cookies. `docs/integrations.md:5–13`, `app/google_service.py:31–68,120–198`, `app/integration_routes.py:64–97`.
5. **VERIFIED** For live WhatsApp, point the Meta webhook at an always-on HTTPS deployment, subscribe to messages, use the configured owner number, and configure an approved body template when sending proactive messages outside the conversation window. The Compose file itself does not configure TLS, a reverse proxy or a public hostname. `docs/integrations.md:23–44`, `compose.yaml:1–53`, `app/whatsapp.py:108–136,163–190`.
6. **VERIFIED** For offline checks, the README documents a Python virtual environment and `python -m pytest -q`. The suite runs against migrated temporary databases and supplies fixture/mock credentials. Manual PostgreSQL dump and restore are documented separately. These are operator instructions rather than operations performed on the running deployment during this audit. `README.md:63–85`, `tests/test_core.py:16–28`, `tests/test_integrations.py:103–137`.

## 7. User roles and what each can do

| Role or actor | Effective access and evidence |
| --- | --- |
| Workspace owner | **VERIFIED** A person who holds the owner token or a valid owner cookie can use the private APIs to read and modify core records, export core data, authorise/unlink up to three Google accounts and use their read-only data. `app/security.py:20–42`, `app/main.py:95–96,147–314`, `app/integration_routes.py:20,41–196`, `app/google_service.py:119–132,177–198`. |
| Allowlisted WhatsApp sender | **VERIFIED** The configured phone number can send signed, supported text commands through the business sender. Its command menu has fewer writes than the owner web API. Unlisted senders and non-text commands do not create jobs. `app/whatsapp.py:75–106,192–221,296–309`. |
| Google account holder | **VERIFIED** Grants OAuth consent for a Google identity and its read-only provider permissions. It does not create a separate LifeOS login or workspace. `app/integration_routes.py:64–97`, `app/google_service.py:162–198`, `app/security.py:20–34`, `app/db.py:51–56,124–137`. |
| Deployment operator | **INFERRED** The operator configures the owner token, database, OAuth/Fernet credentials, Meta settings, TLS and backups at the infrastructure level. There is no separately authenticated app administrator, collaborator, reviewer or per-account application role in the reviewed code. `compose.yaml:1–53`, `app/security.py:20–42`, `app/db.py:51–56,124–137`, `docs/integrations.md:5–44`. |
| Unauthenticated visitor and service callbacks | **VERIFIED** The visitor can reach the browser shell and health check. The public login, Google callback and Meta webhook have their own checks. Owner data routes use owner authentication, with an explicit trusted-preview exception. `app/main.py:95–96,141–153,309–325`, `app/security.py:20–34`, `app/integration_routes.py:20,77–97,199–233`. |
| Static demo visitor | **VERIFIED** Whoever the Sites host permits can edit the sample records in their own browser, export that demo JSON and download server source. The manifest declares static hosting. Hosted audience membership was outside this audit. `../lifeos-sites-preview/.openai/hosting.json:1`, `../lifeos-sites-preview/dist/static/browser-api.js:63–96,115–177`, `../lifeos-sites-preview/dist/static/connections.js:94–103`. |

## 8. Unclear points and owner input needed

1. **INFERRED** Which environment should be authoritative for daily use, and where will its always-on HTTPS endpoint live? The source tree, the local instance answering health checks and the browser-only preview serve different purposes. Production DNS, TLS, backups and cross-device access need a deployment decision. `compose.yaml:17–53`, `docs/integrations.md:7–13,23–44`, `../lifeos-sites-preview/.openai/hosting.json:1`, `Brief:1102–1119`.
2. **INFERRED** Which Google accounts should be linked, and is the same Gmail/Drive/Calendar consent appropriate for each one? The current flow requests the three read-only data scopes together. Account-level scope preferences, Workspace administrator approval and whether production OAuth verification is needed remain owner decisions. No actual credentials or linked-mailbox contents were inspected. `app/google_api.py:18–23`, `app/google_service.py:162–198`, `docs/integrations.md:5–13`.
3. **INFERRED** Is WhatsApp the required daily interface, and is there an eligible Meta sender, owner recipient and approved locale/template? It is also unclear whether the desired proactive policy is every new email, important-only, grouped digests or quiet hours. The current rule sends eligible incoming additions and uses the 24-hour window or template. No live provider status has been established. `docs/integrations.md:23–60`, `app/google_service.py:323–345`, `app/whatsapp.py:18–54,163–190`, `Brief:643–685`.
4. **INFERRED** Which mail and provider content can be sent through Meta, and how long should it be retained? Current notifications can contain sender, subject, excerpt, file names and event details. Code-oriented redaction covers common email patterns. Saved mail snapshots can outlive label removals, and no separate retention job or per-message unsave was observed. `app/google_api.py:62–73,88–100,204–211`, `app/google_service.py:241–275,323–398`, `app/db.py:149–176`, `docs/integrations.md:40–44`.
5. **INFERRED** Which follow-on items block acceptance of this release? The original scope includes AI-controlled tools, conflict-aware planning, reminders, and reports. The current assistant is deterministic. If a model is in scope, model/vendor selection, whether personal content may be sent to it, its allowed tools, approval policy and budget still need defining. `README.md:88–90`, `app/whatsapp.py:192–221`, `Brief:163–185,525–581,835–845,956–974`.
6. **INFERRED** Which operational targets matter for launch? There is no evidence in the reviewed project of a hosted acceptance run, handset receipt verification, load measurements, a production restore drill or an alert retention target. The available evidence is nine offline tests, the documented manual restore procedure, and a successful local health request. `tests/test_core.py:16–97`, `tests/test_integrations.py:103–137,169–294`, `README.md:63–85`, `app/main.py:141–144`, `Brief:1311–1374`.
7. **INFERRED** Which copy is the source of truth for future edits, and what should happen to any data entered in the demo? The current server source tree has no local Git history. The preview contains a separate source ZIP and a browser-only data store. No demo-to-server import path appears in the routes. `../lifeos-sites-preview/dist/downloads/LifeOS-Agent.zip`, `../lifeos-sites-preview/dist/static/browser-api.js:63–96,115–177`, `app/main.py:179–325`, local file and Git inventory.
