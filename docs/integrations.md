# Google and WhatsApp setup

CompanionOS supports up to three Google accounts with separate OAuth consent. Connect them from **Connections** after signing in to the server. Google credentials and the integration key belong in your server environment or secret manager.

## Google

1. In Google Cloud, enable the Gmail API, Google Drive API, and Google Calendar API in the same project.
2. Configure the OAuth consent screen and create a **Web application** OAuth client. For local development, register `http://localhost:3000/v1/google/callback` under authorized redirect URIs. For hosted use, register the exact HTTPS callback on your app domain, set `LIFEOS_SECURE_COOKIE=1`, and serve the app with TLS.
3. Generate a Fernet key with `docker compose run --rm --no-deps app python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` after building the app image. For a Python virtual environment that already has the dependency, run the same Python command directly.
4. Set `LIFEOS_GOOGLE_CLIENT_ID`, `LIFEOS_GOOGLE_CLIENT_SECRET`, `LIFEOS_GOOGLE_REDIRECT_URI`, and `LIFEOS_INTEGRATION_KEY` in your private `.env`. Keep the encryption key with your secret backups. Losing it requires reconnecting the Google accounts.
5. Restart the app with `docker compose up -d --build --wait`. Open CompanionOS from the same origin as the registered callback and choose **Connections → Connect Google**. Repeat for each account and select the intended account on Google's consent screen.

Google OAuth testing mode can expire refresh tokens after seven days for these scopes. A durable deployment depends on your app's OAuth consent configuration, Google requirements for restricted scopes, and any Google Workspace administrator policies. A disconnect revokes the provider grant and clears that account's saved mail and queued alerts in CompanionOS.

### What syncs

- **Gmail** — Browse the account's mail, including archived messages, with Gmail search. Open a message to read its available text. Gmail Spam and Trash are excluded from the normal listing. Use `in:spam`, `in:trash`, or `in:anywhere` in Gmail search when you need them. CompanionOS pages through Google’s Important and Starred mail to build **Important mail**, and you can save other messages manually. Subsequent changes use the Gmail history checkpoint. Existing mail at connection time can populate Important mail without producing WhatsApp alerts.
- **Google Drive** — List and search accessible file names, including files in shared drives returned by Google, and open Google links. Drive access is read-only metadata access. The activity monitor uses Drive changes and batches them to avoid multiple notifications for the same file in one page.
- **Calendar** — Combine upcoming events from connected accounts and their selected calendars. Pick an individual calendar to browse a longer range or load further pages. The activity monitor checks for new or changed events on each account's primary calendar in the next 14 days.

By default Gmail polls every 60 seconds. Drive and primary Calendar checks run every five minutes when WhatsApp is configured. Initial imports and provider limits can extend that delay. After a prolonged outage, Google may expire its Gmail history checkpoint. CompanionOS reimports important mail from a fresh checkpoint. Alerts from the expired history window cannot be reconstructed reliably.

## WhatsApp

Use an official WhatsApp Business Cloud API sender with a Meta app. Your WhatsApp number is the recipient and command sender. The Meta sender and your personal recipient number are separate unless your business configuration explicitly supports another arrangement. Configure an always-on HTTPS deployment for the webhook. A local browser or static Sites demo cannot receive production webhooks.

Set these values privately on the server:

| Variable | Value |
| --- | --- |
| `LIFEOS_WHATSAPP_APP_SECRET` | Meta app secret used for signed webhook validation |
| `LIFEOS_WHATSAPP_VERIFY_TOKEN` | Your random webhook verification token, at least 24 characters |
| `LIFEOS_WHATSAPP_ACCESS_TOKEN` | Business Cloud API token authorised to send messages |
| `LIFEOS_WHATSAPP_PHONE_ID` | Meta sender phone-number ID |
| `LIFEOS_WHATSAPP_OWNER_NUMBER` | Your recipient number in international format |
| `LIFEOS_WHATSAPP_API_VERSION` | A Graph API version supported by your Meta app |
| `LIFEOS_WHATSAPP_TEMPLATE` | Exact approved name of a template with one text parameter in its body |
| `LIFEOS_WHATSAPP_LANGUAGE` | Exact approved template language, such as `en_US` |

In Meta, set the callback to `https://<lifeos-host>/v1/whatsapp/webhook`, use the same verify token, and subscribe to the `messages` webhook field for your WhatsApp Business Account. Allow unauthenticated routing to that webhook endpoint at the reverse proxy so Meta can reach it. CompanionOS verifies the webhook handshake and POST signature itself. Keep application sign-in enabled for other routes.

Send **Help** from your configured personal number to check the setup. CompanionOS accepts signed messages from that number only. New incoming Gmail alerts include the sender, subject, and an excerpt. WhatsApp is a separate service, so enable the connection only if you want those excerpts delivered there. You can turn off Drive and Calendar change alerts with `LIFEOS_GOOGLE_ACTIVITY_ALERTS=0`.

Within WhatsApp’s active conversation window, CompanionOS can send ordinary text replies and notifications. Outside that window, it uses the approved template. If no template is configured, alerts wait until you message CompanionOS. The Connections screen shows queued, waiting, and failed deliveries.

### Supported commands

| Message | Result |
| --- | --- |
| `Summary` | Open tasks, FYP deadlines, and the latest important mail |
| `Tasks` | Current open CompanionOS tasks |
| `Important mail` | Recent saved mail across linked accounts |
| `Find mail from:supervisor@example.com` | Gmail results across linked accounts |
| `Calendar` | The next seven days from linked primary calendars |
| `Find files prototype` | Recent matching Drive files across linked accounts |
| `Add task Prepare for supervisor meeting` | Creates a CompanionOS task |
| `Completed DevOps Day 13` | Saves DevOps progress once |
| `Completed MLOps Day 8` | Saves MLOps progress once |

Use a separate test sender, Google test accounts, and an approved test template for acceptance testing. The integration suite uses simulated provider responses.

## Provider documentation

- [Google OAuth for web server applications](https://developers.google.com/identity/protocols/oauth2/web-server)
- [Gmail mailbox synchronisation](https://developers.google.com/workspace/gmail/api/guides/sync)
- [Google Drive change tracking](https://developers.google.com/workspace/drive/api/guides/manage-changes)
- [WhatsApp Cloud API](https://developers.facebook.com/docs/whatsapp/cloud-api/)
