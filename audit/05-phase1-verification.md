# CompanionOS Phase 1 verification

The feature adds an owner-controlled coach. The mock provider is the default. The real adapter was exercised through an HTTP transport double. Automated checks used synthetic records, local HTTP, disposable databases, and simulated provider traffic.

Final result: **57 Python tests passed** on the local suite, **45 tests passed** on disposable PostgreSQL 16, and the Chromium desktop and mobile suites passed. Standard Docker container creation exceeded the workspace disk budget. PostgreSQL verification used the same cached server build extracted to RAM-backed temporary storage. The underlying application and full PostgreSQL test fixtures were unchanged.

## Coverage

| Area | Result |
| --- | --- |
| Branding and packaging | Feature branch carries the CompanionOS display name. Existing imports, compatibility headers, environment names, database paths and records retain their interfaces. Whole-tree, staged and reachable Git-history secret checks run before commits. |
| Persistence and migration | Revision 0005 adds nine tables for goals, plans, habits, habit logs, check-ins, messages, suggestions, preferences and action history. Round-trip tests preserve an existing task on both databases. |
| Goal and coaching | Four sequential questions, editable plan and explicit approval, daily habit logging, historical streaks and pause/resume/end. Dashboard and WhatsApp exercise the same single-owner state. |
| Suggestions | The server validates four action types, requires an owner approval and records undo data. Tested expired, rejected, replayed, invalid and forged action requests. |
| Daily loop | Mock end-to-end test covers initial goal, morning brief, owner check-in, explicit task completion, evening prompt, pending suggestion, and WhatsApp approval. Weekly recap has a separate end-to-end approval check. Tested quiet hours including both DST folds, cap, pause, duplicate scheduling and abandoned send leases. |
| Provider and delivery | Existing forged, duplicate and out-of-order WhatsApp webhook checks ran with the full regression suite. Mock provider failures and invalid JSON fall back to a local message. Untrusted task text is excluded from provider context. Crisis test validates one supportive reply and a durable pause. |
| Browser and database | Existing desktop and 320/390 px flows passed. Coach desktop and 390 px paths passed for goal setup, plan approval, habit, check-in, settings and responsive navigation. The PostgreSQL suite uses a disposable loopback instance. |
| Data controls | Coach export includes its own state, logs and usage. Confirmed deletion clears coach records and scheduled coach deliveries. Existing workspace tasks and inbound deduplication identifiers are preserved. |

### Endpoint and data review

- All routes under `/v1/coach` use the owner dependency and the existing mutation request controls. Trusted preview has no coach instance. The public webhook must pass the existing signature, sender, phone and age checks.
- Goal, answer and check-in payloads are length-bounded. Plan output is parsed against strict enum-only AI schemas and mapped to application-owned templates. User-editable plans and workspace content are displayed as escaped text.
- Suggestion actions are validated twice. The initial request establishes the allowlist and shape. Approval validates the stored payload again, checks the decision state and performs the SQL mutation and audit write in one transaction.
- Coach context can include up to six due-date, priority and category tuples, up to four bounded redacted goal answers, bounded plan themes, and up to three numeric or categorical check-in summaries. Goal and check-in sharing are disabled by default. Task titles, provider records, raw check-in notes, IDs and credentials are excluded.
- AI usage logs contain purpose, outcome, token counts and optional estimated cost. Provider responses, authentication headers and exception bodies are excluded. The owner export contains workspace data and should stay private.
- Explicit coach pauses and crisis holds cancel pending proactive coach jobs. A provider send that is already in flight may complete. WhatsApp copies already delivered to a device are outside local deletion.

### Measurements

The previous dashboard baseline was **71.7 ms p95**. On the same 3,600 synthetic rows, 40 requests and eight concurrent clients, this run measured **67.2 ms p95**, with all 40 responses successful and a median **941-byte** dashboard response. Both runs used loopback Uvicorn and SQLite with workers disabled. The difference is within the scope of these local runs. It does not establish a production speedup.

The synthetic plan and morning-brief failure test recorded two attempted model calls under a cap of two. The modeled usage was four input tokens and three output tokens from the controlled failure fixture. The default mock reports zero provider tokens and zero cost. An independent transport fixture reported 25 input and five output tokens and made no network call. Real-adapter costs are computed from configured input and output rates and remain unknown when those rates are unset.

### Findings and release checks

| Priority | Finding |
| --- | --- |
| P0 | No P0 issue was observed in local verification. |
| P1 | Live OAuth, Meta template approval, handset delivery, and the live OpenAI adapter are **NOT TESTED**. Use the dedicated staging test accounts before enabling them for the owner. |
| P2 | The crisis check is a limited phrase detector and may miss paraphrases or other languages. Clinical effectiveness is **NOT TESTED**. |
| P2 | AI usage is recorded in the initiating transaction. A process termination between provider acceptance and commit may leave the attempt unrecorded. Provider-side spending limits and recovery for this window are **NOT TESTED**. |
| P2 | An app pause or deletion cannot recall a message already submitted to Meta. Live process interruption, delivery timing and quiet-hour boundary races are **NOT TESTED**. |
| P3 | Chromium was tested at desktop and mobile viewport sizes. Real-device, screen-reader, Safari, and Firefox checks are **NOT TESTED**. |

Sources [coach domain boundary](../app/coach.py), [coach scheduler](../app/coach_schedule.py), [suggestion rules](../app/coach_suggestions.py), [owner API](../app/coach_routes.py), [unit tests](../tests/test_coach.py), [acceptance tests](tests/test_coach_phase1.py), [benchmark runner](tests/benchmark.py), [previous baseline](evidence/fixes/04-benchmark-after.json).
