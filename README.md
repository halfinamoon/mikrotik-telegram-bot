# Router Daging — MikroTik Telegram Bot

Telegram bot to monitor and manage a MikroTik RouterOS router through its API.

`app.py` is copied unchanged from [SamoTech/mikrotik-telegram-bot](https://github.com/SamoTech/mikrotik-telegram-bot) (MIT). It is deployed here as a Render web service and reached by Telegram via webhook.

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
| `ADMIN_IDS` | Your numeric Telegram user ID (admin commands). **Never leave empty** — empty means everyone is admin |
| `PYTHON_VERSION` | `3.12.11` |

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export BOT_TOKEN=... ROUTER_HOST=... ROUTER_PORT=... ROUTER_USER=... ROUTER_PASS=... ADMIN_IDS=...
gunicorn app:app --bind 0.0.0.0:8000
```

## Render settings

| Setting | Value |
|---|---|
| Runtime | Python 3 |
| Region | Singapore |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn app:app --bind 0.0.0.0:$PORT` |
| Instance Type | Free |
| Health Check Path | `/health` |

## Connect Telegram (after the service is live)

```
https://api.telegram.org/bot<BOT_TOKEN>/setWebhook?url=https://<service>.onrender.com/<BOT_TOKEN>
https://api.telegram.org/bot<BOT_TOKEN>/getWebhookInfo
```

## Commands

| Command | What |
|---|---|
| `/status` | CPU, uptime, memory, RouterOS version |
| `/devices` | Connected DHCP leases |
| `/speed` | Bandwidth per simple queue |
| `/top5` | Top 5 consumers by queue rate |
| `/traffic` | RX/TX totals for interfaces |
| `/logs` | Last 5 router log entries |
| `/help` | Command list |
| `/checklist` 🔒 | Full health report |
| `/backup` 🔒 | Save a backup on the router |
| `/firewall` 🔒 | First 10 firewall filter rules |
| `block <ip>` / `unblock <ip>` 🔒 | Add/remove IP in address-list `blocked` |
| `terminal <path> print` 🔒 | Read-only RouterOS print (e.g. `/system/resource`) |

🔒 = admin only (`ADMIN_IDS`).

## Notes

- Render Free sleeps after 15 minutes without inbound traffic; the first Telegram message wakes it in about a minute (resend if it is late).
- The repo's `use_ssl=False` talks to RouterOS API unencrypted; the tunnel to FreeDDNS is OpenVPN-encrypted between router and provider. The API password is the main lock — keep it long and random.
