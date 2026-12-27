"""MikroTik Hotspot Telegram bot - pure helpers and constants (Task 1)."""
import hmac
import html
import logging
import os
import re
import time
import requests
from datetime import datetime, timedelta, timezone
from routeros_api.exceptions import (FatalRouterOsApiError, RouterOsApiCommunicationError,
                                     RouterOsApiConnectionClosedError, RouterOsApiConnectionError,
                                     RouterOsApiFatalCommunicationError, RouterOsApiParsingError)

logger = logging.getLogger(__name__)

PAGE_SIZE = 10
PROTECTED_NAMES = {"default-trial", "admin"}
WIB = timezone(timedelta(hours=7))
CODE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,23}$")
PREFIX_RE = re.compile(r"^[a-z0-9]{1,24}$")
ID_RE = re.compile(r"^\*[0-9A-Fa-f]+$")
_UPTIME_RE = re.compile(r"(\d+)([wdhms])")

FIND_PROMPT = "🔎 Search user\nType the name or the first letters, then send.\nExample: ab → matches abc123, ab9k2m"
FIND_MARKER = FIND_PROMPT[:20]
FIND_PLACEHOLDER = "Name starts with…"
TOAST_ADMIN = "Admin only"
TOAST_PRIVATE = "Private chat only"
TOAST_MENU = "Menu changed — send /start"
TEXT_ADMIN = "🔒 Admin only"
TEXT_PRIVATE = "Open a private chat with the bot"


def to_bool(v) -> bool:
    return str(v).lower() in {"true", "yes"}


def esc(s) -> str:
    return html.escape(str(s), quote=False)


def is_protected(row: dict) -> bool:
    if row.get("name") in PROTECTED_NAMES:
        return True
    if to_bool(row.get("dynamic")):
        return True
    return not row.get("profile") or not row.get("password")


def fmt_wib(wall_ts: float) -> str:
    return datetime.fromtimestamp(wall_ts, WIB).strftime("%H:%M")


def fmt_uptime(s) -> str:
    if s is None:
        return ""
    text = str(s)
    units = _UPTIME_RE.findall(text)
    if not units:
        return text
    first_value, first_unit = units[0]
    if len(units) == 1:
        return f"{int(first_value)}{first_unit}"
    second_value, second_unit = units[1]
    second = f"{int(second_value):02d}" if second_unit in "hms" else str(int(second_value))
    return f"{int(first_value)}{first_unit}{second}{second_unit}"


def fmt_mb(n) -> str:
    try:
        size = int(n or 0)
    except (TypeError, ValueError):
        size = 0
    if size >= 1024 ** 3:
        return f"{size / 1024 ** 3:.1f} GB"
    return f"{size / 1024 ** 2:.1f} MB"


def _uptime_seconds(s) -> int:
    scale = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    return sum(int(n) * scale[u] for n, u in _UPTIME_RE.findall(str(s or '')))


def _page_num(s):
    if 1 <= len(s) <= 5 and s.isascii() and s.isdigit():
        page = int(s)
        return page or None
    return None


def _parse_origin(parts):
    if parts == ["h"]:
        return "h"
    if len(parts) == 2 and parts[0] in ("a", "u") and _page_num(parts[1]) is not None:
        return ":".join(parts)
    if len(parts) == 3 and parts[0] == "s":
        prefix = parts[1].lower()
        if PREFIX_RE.fullmatch(prefix) and _page_num(parts[2]) is not None:
            return f"s:{prefix}:{parts[2]}"
    return None


def _parse_plain(data):
    parts = data.split(":")
    head = parts[0]
    if len(parts) == 1 and head in ("home", "find"):
        return {"cmd": head}
    if head in ("act", "usr") and len(parts) == 3 and parts[1] == "p":
        page = _page_num(parts[2])
        return {"cmd": head, "page": page} if page is not None else None
    if head == "usr" and len(parts) == 5 and parts[3] == "p":
        page = _page_num(parts[4])
        if page is None:
            return None
        if parts[1] == "pre":
            prefix = parts[2].lower()
            if PREFIX_RE.fullmatch(prefix):
                return {"cmd": "usr_pre", "prefix": prefix, "page": page}
        return None
    if head == "u" and len(parts) >= 3 and CODE_RE.fullmatch(parts[1]):
        origin = _parse_origin(parts[2:])
        return {"cmd": "detail", "code": parts[1], "origin": origin} if origin is not None else None
    if head in ("kick", "dis", "en", "del") and len(parts) >= 3 and CODE_RE.fullmatch(parts[1]):
        origin = _parse_origin(parts[2:])
        return {"cmd": head, "code": parts[1], "origin": origin} if origin is not None else None
    if head == "delyes" and len(parts) >= 4 and CODE_RE.fullmatch(parts[1]) and ID_RE.fullmatch(parts[2]):
        origin = _parse_origin(parts[3:])
        return {"cmd": "delyes", "code": parts[1], "id": parts[2], "origin": origin} if origin is not None else None
    return None


_RF_ALLOWED = {"home", "act", "usr", "usr_pre", "detail"}


def parse_callback(data) -> dict | None:
    if not isinstance(data, str):
        return None
    try:
        if len(data.encode("utf-8")) > 64:
            return None
    except (UnicodeEncodeError, ValueError):
        return None
    if data.startswith("rf:"):
        parsed = _parse_plain(data[3:])
        if parsed is None or parsed["cmd"] not in _RF_ALLOWED:
            return None
        parsed["refresh"] = True
        return parsed
    return _parse_plain(data)


def origin_to_callback(origin: str) -> str:
    parts = origin.split(":") if isinstance(origin, str) else []
    if parts == ["h"]:
        return "home"
    if len(parts) == 2 and parts[0] == "a":
        return f"act:p:{parts[1]}"
    if len(parts) == 2 and parts[0] == "u":
        return f"usr:p:{parts[1]}"
    if len(parts) == 3 and parts[0] == "s":
        return f"usr:pre:{parts[1]}:p:{parts[2]}"
    return "home"


def btn(text, data=None, style=None, disabled=False) -> dict:
    assert style in (None, "primary", "success", "danger")
    if disabled:
        return {"text": text, "disabled": {}}
    out = {"text": text}
    if data is not None:
        assert isinstance(data, str) and data and data.isascii() and len(data.encode("utf-8")) <= 64
        out["callback_data"] = data
    if style is not None:
        out["style"] = style
    return out


def kb(rows) -> dict:
    assert all(len(row) <= 12 for row in rows)
    assert sum(len(row) for row in rows) <= 300
    return {"inline_keyboard": rows}


def page_slice(rows, page, size=10):
    total = len(rows)
    pages = max(1, (total + size - 1) // size)
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    page = max(1, min(page, pages))
    start = (page - 1) * size
    return list(rows[start:start + size]), page, pages, total


def filter_users(rows, prefix) -> list:
    prefix = str(prefix or "").lower()
    return [r for r in rows if str(r.get("name") or "").startswith(prefix)]


def _finalize(text, kb_):
    if len(text) > 4096:
        return "⚠️ Screen too long — open a smaller list.", kb([[btn("🏠 Home", "home")]])
    return text, kb_


def _pager_row(page, pages, make_data):
    row = []
    if page > 1:
        row.append(btn("⏮", make_data(1)))
        row.append(btn("◀", make_data(page - 1)))
    row.append(btn(f"{page} / {pages}", disabled=True))
    if page < pages:
        row.append(btn("▶", make_data(page + 1)))
        row.append(btn("⏭", make_data(pages)))
    return row


POOL = None
BOT_TOKEN = ''
ADMIN_IDS = set()
BOT_ID = 0
_cache = {}


def invalidate_caches():
    _cache.pop('users', None)


def configure(pool, bot_token, admin_ids):
    global POOL, BOT_TOKEN, ADMIN_IDS, BOT_ID
    POOL = pool
    BOT_TOKEN = bot_token or ''
    ADMIN_IDS = set(admin_ids or ())
    prefix = str(bot_token or '').split(':', 1)[0]
    BOT_ID = int(prefix) if prefix.isdigit() else 0
    invalidate_caches()


def is_admin_user(user_id) -> bool:
    return isinstance(user_id, int) and bool(ADMIN_IDS) and user_id in ADMIN_IDS
