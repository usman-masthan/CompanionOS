# CompanionOS

CompanionOS is a single-owner workspace. It runs without an AI provider or external account. The architecture uses FastAPI for application logic, SQLAlchemy and Alembic for data access and migrations, and PostgreSQL in Docker Compose. The dashboard uses browser-native HTML, CSS, and JavaScript, with local fonts and icons.

## What works

- Create and edit tasks, set priorities and due dates, complete and reopen tasks, and filter by date, completion, or category.
- Track research milestones, add milestones, and record research diary entries.
- Log DevOps and MLOps challenge attempts with outcome, duration, and notes. Progress counts distinct completed challenge days per programme. A repeated request with the same `event_id` and payload returns the existing record.
- Record Ibadah routines and workouts in private logs, search tasks and milestones, change workspace time zone, and export records and audit events as JSON.
- The Cloud preview seeds sample activity for exploration. A new installation starts with the supplied deadlines and both learning programmes. To add sample activity, set `LIFEOS_DEMO=1` before starting a fresh database.

## Run on a Mac or Linux

Docker with Compose is required for the default setup. Node.js is optional for development because the frontend has no build step. The application container supplies Python 3.11.

On the Mac, check the tools and disk space with these read-only commands. Cloud verification covers a separate Linux machine.

```sh
sw_vers
uname -m
python3 --version
git --version
brew --version
docker --version
docker compose version
node --version
npm --version
df -h /
```

From the source directory, create your local configuration and start services.

```sh
umask 077
cp -n .env.example .env
```

Use a password manager to generate and store separate random credentials for `LIFEOS_DB_PASSWORD` and `LIFEOS_OWNER_TOKEN`. Enter them directly into your private `.env`. The owner token must be at least 24 characters. Start Docker, then run:

```sh
docker compose up --build -d --wait
```

Open [the local dashboard](http://localhost:3000) and sign in with `LIFEOS_OWNER_TOKEN`. The app binds to loopback on the host. Set `LIFEOS_PORT` in `.env` if 3000 is already in use. The PostgreSQL volume persists across normal service restarts.

For an HTTPS deployment behind a trusted reverse proxy, set `LIFEOS_SECURE_COOKIE=1`. `LIFEOS_TRUSTED_PREVIEW=1` is reserved for a deployment whose upstream owner-only gateway authenticates every request. The Compose setup uses the application owner token.

## Architecture

The browser loads static HTML, CSS, and JavaScript from FastAPI. Owner-authenticated routes read and write CompanionOS records through SQLAlchemy. Docker Compose starts PostgreSQL with a persistent volume, and the application applies Alembic migrations during startup.

Optional background workers sync up to three read-only Google accounts, queue alerts and process WhatsApp commands. Signed Meta webhooks supply inbound messages and delivery receipts. The owner-only `/v1/operations` endpoint and app logs report dead letters, webhook failures, expiring tokens and backlog. Provider and staging setup are documented in the [staging runbook](audit/03-staging-runbook.md).

## Environment variables

| Area | Variables |
| --- | --- |
| Access and runtime | `LIFEOS_OWNER_TOKEN`, `LIFEOS_PORT`, `LIFEOS_SECURE_COOKIE`, `LIFEOS_DEMO`, `LIFEOS_TRUSTED_PREVIEW`, `LIFEOS_SOURCE_ARCHIVE`, `LIFEOS_INTEGRATION_WORKERS` |
| Database | `LIFEOS_DB_PASSWORD`, `LIFEOS_DATABASE_HOST`, `LIFEOS_DATABASE_URL` |
| Google | `LIFEOS_GOOGLE_CLIENT_ID`, `LIFEOS_GOOGLE_CLIENT_SECRET`, `LIFEOS_GOOGLE_REDIRECT_URI`, `LIFEOS_INTEGRATION_KEY`, `LIFEOS_GOOGLE_POLL_SECONDS`, `LIFEOS_GOOGLE_ACTIVITY_ALERTS` |
| Optional coach AI | `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_DAILY_CALL_CAP`, `LLM_INPUT_USD_PER_MILLION`, `LLM_OUTPUT_USD_PER_MILLION` |
| WhatsApp | `LIFEOS_WHATSAPP_APP_SECRET`, `LIFEOS_WHATSAPP_VERIFY_TOKEN`, `LIFEOS_WHATSAPP_ACCESS_TOKEN`, `LIFEOS_WHATSAPP_TOKEN_EXPIRES_AT`, `LIFEOS_WHATSAPP_PHONE_ID`, `LIFEOS_WHATSAPP_OWNER_NUMBER`, `LIFEOS_WHATSAPP_API_VERSION`, `LIFEOS_WHATSAPP_TEMPLATE`, `LIFEOS_WHATSAPP_LANGUAGE` |

## API

Scripts send `Authorization: Bearer <owner-token>`. The browser client signs in with a same-site session cookie and includes a CompanionOS request header for mutations.

| Operations | Routes |
| --- | --- |
| Health and overview | `GET /health`, `GET /v1/dashboard` |
| Task list and writes | `GET, POST /v1/tasks`, `PATCH /v1/tasks/{id}`, `POST /v1/tasks/{id}/complete`, `POST /v1/tasks/{id}/reopen` |
| Research milestones | `GET, POST /v1/research/milestones`, `PUT /v1/research/milestones/{id}` |
| Learning | `GET /v1/learning/programmes`, `POST /v1/learning/challenges/log` |
| Logs | `GET /v1/activity`, `POST /v1/research/logs`, `POST /v1/habits/log`, `POST /v1/fitness/workouts` |
| Preferences and export | `PUT /v1/settings`, `GET /v1/export` |

## Backup and verification

Create a PostgreSQL backup. Store it separately from the source with access appropriate to your personal records.

```sh
docker compose exec -T postgres pg_dump -U lifeos -d lifeos -Fc > lifeos.dump
```

Verify restoration in a fresh database on the same PostgreSQL service.

```sh
docker compose exec -T postgres createdb -U lifeos lifeos_restore_check
docker compose exec -T postgres pg_restore -U lifeos -d lifeos_restore_check --exit-on-error < lifeos.dump
docker compose exec -T postgres psql -U lifeos -d lifeos_restore_check -c 'SELECT count(*) FROM milestones;'
```

Run API tests using Python 3.11 or later. The isolated test fixture uses a migrated SQLite database. The default Compose deployment and PostgreSQL persistence are exercised separately.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q tests audit/tests
```

CompanionOS v0.2 includes Google account linking and an official WhatsApp Business Cloud API integration. The live setup instructions are in [Google and WhatsApp setup](docs/integrations.md).

## Phase 1 coach

Start in **Coach → Goal**. Answer four short questions, edit the 30-day draft and approve it to activate habits. **Today** has the morning brief, daily check-in, habit streaks, and recent messages. **Suggestions** awaits your approval before editing any tasks or adding a habit. **Settings** controls tone, quiet hours, morning and evening times, data use, and pause. **Activity** shows message and action history and supports export and confirmed deletion.

For WhatsApp coaching, configure the existing signed Meta integration and start a conversation from the allowed test number. Outside the conversation window the existing template and hold rules apply. Send **Help** to see commands, **Suggestions** to list pending actions, and **Approve N** or **Reject N** to decide. **Done 1** is an explicit owner action for task 1 in your most recent morning brief for today.

The default AI provider is offline and deterministic. To opt into the OpenAI adapter, set `LLM_PROVIDER`, `LLM_API_KEY`, and `LLM_MODEL` privately. `LLM_DAILY_CALL_CAP` sets the daily cap. `LLM_INPUT_USD_PER_MILLION` and `LLM_OUTPUT_USD_PER_MILLION` enable estimated cost logging. Real-provider policy, usage, and charges depend on your selected model and account. Keep the provider on mock for local tests. Task titles and mail, files, and calendar events stay outside coach AI requests.

Use the [manual checklist](MANUAL-TEST-CHECKLIST.md), [Phase 1 verification](audit/05-phase1-verification.md), and [design decisions](audit/06-decisions.md).

## Audit and current status

CompanionOS is ready for a **local trial with dummy data**. Real Google and Meta verification and always-on hosting are pending. The latest audit cycle covered provider behaviour with mocks, PostgreSQL recovery, desktop and mobile Chromium, and dashboard response time. The dashboard regression check measured 71.7 ms p95 on localhost with 3,600 synthetic records and eight concurrent requests.

- [System profile](audit/01-system-profile.md)
- [Full audit and remediation](audit/02-full-audit.md)
- [Staging verification runbook](audit/03-staging-runbook.md)
- [Evidence summary](audit/evidence/SUMMARY.md)

The full local audit runner also uses Node.js, Playwright, system Chromium, and a local Docker daemon with a cached PostgreSQL 16 Alpine image. Its static demo check uses the separate `lifeos-sites-preview` workspace. The pytest command above runs from a standalone clone.

## Public repository safety

Keep credentials, real account details, databases and owner records outside Git. Review [SECURITY.md](SECURITY.md) before committing.
