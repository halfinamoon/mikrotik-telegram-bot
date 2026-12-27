# Router Daging — MikroTik Telegram Bot

Telegram bot to monitor and manage a MikroTik RouterOS router through its API.

Based on [SamoTech/mikrotik-telegram-bot](https://github.com/SamoTech/mikrotik-telegram-bot) (MIT), extended here with an admin-only Hotspot app (see below). It is deployed here as a Render web service and reached by Telegram via webhook.

## How it works

```
Telegram  ──webhook POST──▶  Render (Flask app, gunicorn)
                                  │  RouterOS API (TCP)
                                  ▼
                             MikroTik RouterOS : 8728
```

- Webhook path: `POST /{BOT_TOKEN}`
- Health check: `GET /health`
- The public route to the router is a FreeDDNS VPN Remote forward (public URL:port → tunnel IP:8728).

## Environment variables

| Key | What |
|---|---|
| `BOT_TOKEN` | Telegram bot token from @BotFather |
| `ROUTER_HOST` | Public tunnel host that forwards to the router API |
| `ROUTER_PORT` | Public tunnel port that forwards to 8728 |
| `ROUTER_USER` | RouterOS API user (group with `read,write,api,sensitive`) |
| `ROUTER_PASS` | RouterOS API password |
| `ADMIN_IDS` | Comma-separated numeric Telegram user IDs of the admins. Fail-closed: empty means nobody is admin (admin commands and the Hotspot app are denied) — **never leave empty in production** |
| `TELEGRAM_WEBHOOK_SECRET` | Telegram webhook secret (32–64 chars `[A-Za-z0-9_-]`). Must match the `secret_token` passed to `setWebhook`; a missing/unset env var makes every webhook POST return 403, as does a missing/wrong `X-Telegram-Bot-Api-Secret-Token` header. `/health` stays open |
| `PYTHON_VERSION` | `3.12.11` |

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export BOT_TOKEN=... ROUTER_HOST=... ROUTER_PORT=... ROUTER_USER=... ROUTER_PASS=... ADMIN_IDS=... TELEGRAM_WEBHOOK_SECRET=...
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

Slow router list/create operations can exceed gunicorn's 30 s default timeout, hence `--timeout 120`.

## Connect Telegram (after the service is live)

```bash
curl -s "https://api.telegram.org/bot<BOT_TOKEN>/setWebhook" \
  -d "url=https://<service>.onrender.com/<BOT_TOKEN>" \
  -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>" \
  -d 'allowed_updates=["message","callback_query"]'
curl -s "https://api.telegram.org/bot<BOT_TOKEN>/getWebhookInfo"
```

Set the webhook (with its secret token) before/with deploying the code that enforces it, so `/health` remains the only open route.

## Commands

| Command | What |
|---|---|
| `/status` | CPU, uptime, memory, RouterOS version |
| `/devices` | Connected DHCP leases |
| `/speed` | Bandwidth per simple queue |
| `/top5` | Top 5 consumers by queue rate |
| `/traffic` | RX/TX totals for interfaces |
| `/logs` | Last 5 router log entries |
| `/hotspot` 🔒 | Open the Hotspot app — same as the `👥 Hotspot` reply button |
| `/help` | Command list |
| `/checklist` 🔒 | Full health report |
| `/backup` 🔒 | Save a backup on the router |
| `/firewall` 🔒 | First 10 firewall filter rules |
| `block <ip>` / `unblock <ip>` 🔒 | Add/remove IP in address-list `blocked` |
| `terminal <path> print` 🔒 | Read-only RouterOS print (e.g. `/system/resource`) |

🔒 = admin only (`ADMIN_IDS`).

## Hotspot app (admin buttons)

Admin-only, private chat only. Entry points: the reply keyboard row `🎟️ Voucher` · `👥 Hotspot` (attached by the rollout message) and `/hotspot`; entry text is matched after `strip()`.

- **Home hub:** `🟢 Online`, `👥 All users`, `📦 Packages`, `🎟️ Make voucher`, `🔄 Refresh`.
- **Lists:** 10 rows/page with global numbering and a `⏮ ◀ ▶ ⏭` pager (with a disabled `x / y` page label). Online is A→Z, users are newest first, and tapping a package in Packages shows its filtered users. `🔎 Find` prompts for a code prefix and replies with results as a new message; an invalid prefix gets a hint instead.
- **User detail:** `🦵 Kick` ends all sessions, `⛔ Disable` / `✅ Enable` toggle login (Disable kicks sessions first; Enable never kicks), and `🗑 Delete` sits behind a confirm screen. Protected/built-in or duplicate entries are read-only.
- **Make voucher:** pick an eligible package, then a count (`1 · 2 · 5 · 10 · 20`). Codes are shown in `<code>` (tap to copy), with comment `vc-tg-<dd.mm.yy>` and username = password. A retry button (`🔁 Make N more` / `🔁 Try N again`) creates another batch when appropriate.
- Inline taps edit one message in place; buttons are stateless (no database) and RouterOS is the source of truth.
- **Webhook hardening:** `setWebhook` uses `secret_token` plus `allowed_updates=["message","callback_query"]`; the `X-Telegram-Bot-Api-Secret-Token` header is verified before parsing, failures return 403, and `/health` stays open.

## Notes

- Render Free sleeps after 15 minutes without inbound traffic; the first Telegram message wakes it in about a minute (resend if it is late).
- The repo's `use_ssl=False` talks to RouterOS API unencrypted; the tunnel to FreeDDNS is OpenVPN-encrypted between router and provider. The API password is the main lock — keep it long and random.
