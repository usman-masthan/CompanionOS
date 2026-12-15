# Manual test checklist

Run this checklist against an isolated CompanionOS instance with a fresh database, synthetic records, a separate test Google identity and an allowlisted WhatsApp test handset. Leave the AI provider on the deterministic mock for the first run. Store environment values privately. The [staging runbook](audit/03-staging-runbook.md) describes test-only provider setup.

## Goal and dashboard

- [ ] Sign in as the owner. In a separate browser session, confirm the coach endpoints require sign-in.
- [ ] Open **Coach → Goal**, start a synthetic goal and answer the four prompts one at a time. Reload during the interview and verify that it resumes at the right question.
- [ ] Review the four weekly themes, three to five habits and task connections. Edit the draft. Check that habits only become active after approval.
- [ ] Approve the plan. Log a habit on two different days. After a missed day, confirm the best streak and this-week count remain visible. Pause, resume and end the goal. Confirm it remains in history.

## WhatsApp and scheduling

- [ ] Confirm the verified test sender and public HTTPS callback with the separate test handset. Start a conversation from the handset.
- [ ] Create synthetic tasks due today. Set the brief times in **Coach → Settings** around the test window. Confirm the morning brief matches **Coach → Today**, sends once, and lists up to three numbered tasks.
- [ ] Reply **Energy 3**, **Sleep ok**, **Done 1**, **Win: Wrote an outline**, and **Blocker: A meeting ran long**. Confirm each action and its dashboard state.
- [ ] Try **Later**, **Skip**, **Coach tone direct**, **Coach tone gentle**, **Pause coach**, and **Resume coach**. Confirm the daily cap and quiet hours. Record **Energy 1** or **Sleep bad** and check that the next eligible brief is lighter.
- [ ] At evening time, confirm the bot asks for wins and blockers and leaves suggested due-date changes pending. Replay a synthetic callback using the staging runbook. Check for duplicate task changes or duplicate sends.
- [ ] Exercise the approved template outside the conversation window. Without a template, confirm the job waits and can proceed after the test owner reopens the conversation, subject to coach quiet hours.
- [ ] Send a prearranged synthetic crisis test phrase through the allowlisted handset. Confirm one supportive response and a pause, including after a replay. Resume manually after the exercise. Keep real personal or health information out of test evidence.

## Approvals, review and data

- [ ] Draft all four suggestion types in the dashboard. Confirm that **Suggestions** lists pending items in WhatsApp with a reason.
- [ ] Approve one in the dashboard and another via **Approve N**. Reject one via **Reject N**. Confirm only approved actions change data. Undo the approved actions in the dashboard. Try undo after a separate edit and confirm that the newer work is preserved.
- [ ] Check a suggestion older than 48 hours. It should show expired and leave the task unchanged.
- [ ] On Sunday evening, review the weekly recap. Edit next week’s draft and approve it. Check that the approved focus appears in a brief during the following week.
- [ ] Open **Coach → Activity** and export coach data. Check for message, approval and action records and numeric AI usage. Keep the export private.
- [ ] On the disposable database, test **Delete all coach data** with confirmation. Confirm that coach history and scheduled jobs are removed while ordinary tasks remain. Previously delivered WhatsApp copies remain on the test handset.

## Optional live AI validation

- [ ] With separate authorisation and a capped test credential, enable the real adapter. Send only synthetic goal and check-in data. Verify the context switches, small daily cap, structured output and reported usage.
- [ ] Disable the real adapter after testing. Rotate any temporary credential according to the staging runbook.
