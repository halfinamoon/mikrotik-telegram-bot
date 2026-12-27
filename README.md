# Hotspot Users — MikroTik Telegram Bot

Admin-only Telegram bot to manage MikroTik hotspot users: search a user, browse all users, see who is active now, and open one user to deactivate, disable/enable, or delete them. Only the Telegram user IDs listed in `ADMIN_IDS` can use it, and only in a private chat.

Based on [SamoTech/mikrotik-telegram-bot](https://github.com/SamoTech/mikrotik-telegram-bot) (MIT, see `LICENSE`). It runs as a Render web service and is reached by Telegram via webhook.

## What it does

One command: `/start` opens the Home menu with three inline buttons.

The four jobs:

- **Search user** — type a name or its first letters; matches users whose name starts with that prefix.
- **All users** — browse everybody, newest first, 10 per page with a pager.
- **Active now** — see who is online right now.
- **Open one user** — tap a name for the detail screen (status, uptimes, IP/session, data used).

The three actions on the detail screen:

- **📴 Deactivate** — ends the current session(s) only; the account stays usable and can log in again.
- **⛔ Disable / ✅ Enable** — toggles login (Disable also ends sessions first; Enable never kicks).
- **🗑 Delete** — behind a confirm screen; it cannot be undone.

Protected/built-in accounts and duplicate names are read-only. Inline taps edit one message in place; buttons are stateless (no database) and RouterOS is the source of truth.

## How it works

```
Telegram  ──webhook POST──▶  Render (Flask app, gunicorn)
                                   │  RouterOS API (TCP)
                                   ▼
                              MikroTik RouterOS : 8728
```

- Webhook path: `POST /{BOT_TOKEN}`
- Health check: `GET /health`
- The router is reached through a public tunnel host/port that forwards to the router API.

## Environment variables

| Key | What |
|---|---|
| `BOT_TOKEN` | Telegram bot token from @BotFather |
| `ROUTER_HOST` | Public tunnel host that forwards to the router API |
| `ROUTER_PORT` | Public tunnel port that forwards to the router API port |
| `ROUTER_USER` | RouterOS API user |
| `ROUTER_PASS` | RouterOS API password |
| `ADMIN_IDS` | Comma-separated numeric Telegram user IDs of the admins. Fail-closed: empty means nobody is admin and the bot denies everyone — **never leave empty in production** |
| `TELEGRAM_WEBHOOK_SECRET` | Telegram webhook secret (32–64 chars `[A-Za-z0-9_-]`). Must match the `secret_token` passed to `setWebhook`. Fail-closed: a missing/unset env var makes every webhook POST return 403, as does a missing/wrong `X-Telegram-Bot-Api-Secret-Token` header. `/health` stays open |
| `PYTHON_VERSION` | `3.12.11` |
| `WEB_CONCURRENCY` | `1` — a single worker is required by the module-level cache; do not raise it |

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export BOT_TOKEN=... ROUTER_HOST=... ROUTER_PORT=... ROUTER_USER=... ROUTER_PASS=... ADMIN_IDS=... TELEGRAM_WEBHOOK_SECRET=... WEB_CONCURRENCY=1
gunicorn app:app --bind 0.0.0.0:8000 --timeout 120
```

## Render settings

| Setting | Value |
|---|---|
| Runtime | Python 3 |
| Region | Singapore |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn app:app --bind 0.0.0.0:$PORT --timeout 120` |
| Instance Type | Free |
| Health Check Path | `/health` |

Set `WEB_CONCURRENCY=1` in the environment (see above). Slow router list/action operations can exceed gunicorn's 30 s default timeout, hence `--timeout 120`.

## Connect Telegram (after the service is live)

```bash
curl -s "https://api.telegram.org/bot<BOT_TOKEN>/setWebhook" \
  -d "url=https://<service>.onrender.com/<BOT_TOKEN>" \
  -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>" \
  -d 'allowed_updates=["message","callback_query"]'
curl -s "https://api.telegram.org/bot<BOT_TOKEN>/getWebhookInfo"
```

Register the single command so it shows in the bot menu:

```bash
curl -s "https://api.telegram.org/bot<BOT_TOKEN>/setMyCommands" \
  -d '{"commands":[{"command":"start","description":"Open Hotspot Users menu"}]}'
```

Set the webhook (with its secret token) before/with deploying the code that enforces it, so `/health` remains the only open route.

**Webhook hardening:** `setWebhook` uses `secret_token` plus `allowed_updates=["message","callback_query"]`; the `X-Telegram-Bot-Api-Secret-Token` header is verified before the body is parsed, failures return 403, and `/health` stays open.

**One-time keyboard cleanup:** the bot is inline-only now. A chat that still shows an old bottom keyboard gets a one-time `remove_keyboard` message to clear it — just send `/start` for the new menu.

## Notes

- Render Free sleeps after 15 minutes without inbound traffic; the first Telegram message wakes it in about a minute (resend if it is late).
- The `use_ssl=False` RouterOS API connection is unencrypted; it travels inside the encrypted tunnel to the router. The API password is the main lock — keep it long and random.
