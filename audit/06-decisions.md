# Phase 1 decisions

- Keep the existing request header, environment variable names, database identifiers, and stored records. CompanionOS is the display name. Fresh demo milestones use generic names and relative dates.
- Use a deterministic offline mock by default. The optional OpenAI adapter needs explicit runtime configuration. Developer verification uses mocks even when a real adapter is available.
- Treat signed, explicit owner commands as consent to record check-ins, log habits, change coach preferences, and mark a displayed task done. The model cannot execute an action.
- Scope the coach to the existing single authenticated owner. Keep external account content out of the model request. Provide independently switchable task, goal and check-in context.
- The provider chooses from approved coaching strategies and brief emphases. The app renders safe templates and editable drafts locally. Task titles, full check-in notes, integration content and identifiers stay outside provider prompts.
- Default schedule is 08:00 and 19:00 in the workspace time zone. Sunday evening adds a weekly review draft. Quiet hours apply when queuing and again at WhatsApp dispatch. Expired nudges do not carry into another day.
- Existing Google and WhatsApp integration preferences and legacy endpoints remain compatible. The coach is unavailable in the trusted demo preview.
- Approved changes include an undo record. Undo stops if an owner edit or habit history would be lost. A coach-data wipe preserves explicitly approved task changes and inbound delivery IDs used for replay protection.
- Phase 1 adds no new repository dependency for AI. The real adapter uses the existing HTTP client and stays disabled in automated tests.
