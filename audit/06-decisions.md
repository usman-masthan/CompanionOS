# Phase 1 decisions

- Keep the existing request header, environment variable names, database identifiers, and stored records. CompanionOS is the display name. Fresh demo milestones use generic names and relative dates.
- Use a deterministic offline mock by default. The optional OpenAI adapter needs explicit runtime configuration. Developer verification uses mocks even when a real adapter is available.
- Treat signed, explicit owner commands as consent to record check-ins, log habits, change coach preferences, and mark a displayed task done. The model cannot execute an action.
- Scope the coach to the existing single authenticated owner. Keep external account content out of the model request. Provide independently switchable task, goal and check-in context.
