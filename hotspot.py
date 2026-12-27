"""MikroTik Hotspot Telegram bot - pure helpers and constants (Task 1)."""
import hashlib
import hmac
import html
import re
from datetime import datetime, timedelta, timezone

ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
PAGE_SIZE = 10
COUNTS = ("1", "2", "5", "10", "20")
PROTECTED_NAMES = {"default-trial", "admin"}
COMMENT_TAG = "vc-tg-"
WIB = timezone(timedelta(hours=7))
CODE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,23}$")
PREFIX_RE = re.compile(r"^[a-z0-9]{1,24}$")
PACKAGE_RE = re.compile(r"^[^\s:]{1,21}$")
ID_RE = re.compile(r"^\*[0-9A-Fa-f]+$")

FIND_PROMPT = "🔎 Find user — type the first letters of the code (e.g. ab) and send it as a reply."
FIND_MARKER = FIND_PROMPT[:20]
FIND_INVALID = "Use letters and numbers only (max 24). Tap 🔎 Find again."
FIND_PLACEHOLDER = "Code starts with…"
TOAST_ADMIN = "Admin only"
TOAST_PRIVATE = "Private chat only"
TOAST_UNKNOWN = "Unknown action"
TEXT_ADMIN = "🔒 Admin only"
TEXT_PRIVATE = "Open a private chat with the bot"
HELP_LINES = ["👥 Hotspot — open the Hotspot app (buttons: online, users, packages, make voucher)", "🎟️ Voucher — make vouchers (buttons)"]
ROLLOUT_TEXT = "👥 Hotspot app ready — tap 👥 Hotspot or send /hotspot · 🎟️ Voucher to make vouchers"

_VALIDITY_MAP = {"8h": "8 hours", "1d": "1 day", "7d": "7 days", "30d": "30 days", "60d": "60 days"}
_ONLOGIN_RE = re.compile(r'^:put\s*\("([^"]*)"\)')
_UPTIME_RE = re.compile(r"(\d+)([wdhms])")


def to_bool(v) -> bool:
    return str(v).lower() in {"true", "yes"}


def esc(s) -> str:
    return html.escape(str(s), quote=False)


def short_comment(row: dict) -> str:
    if to_bool(row.get("disabled")):
        return "⛔ disabled"
    comment = str(row.get("comment") or "")
    return comment[:14] if comment else "—"


def is_protected(row: dict) -> bool:
    if row.get("name") in PROTECTED_NAMES:
        return True
    if to_bool(row.get("dynamic")):
        return True
    return not row.get("profile") or not row.get("password")


def profile_validity(on_login) -> str:
    if not on_login:
        return "unknown"
    m = _ONLOGIN_RE.match(str(on_login).strip())
    if not m:
        return "unknown"
    parts = m.group(1).split(",")
    if "noexp" in parts:
        return "no expiry"
    if len(parts) > 3:
        return _VALIDITY_MAP.get(parts[3], "unknown")
    return "unknown"


def eligible(validity: str) -> bool:
    return validity != "unknown"


def code_for(cq_id: str, pkg: str, slot: int, attempt: int, key: str) -> str:
    chars = []
    block = 0
    while len(chars) < 6:
        msg = f"{cq_id}|{pkg}|{slot}|{attempt}|{block}".encode()
        digest = hmac.new(key.encode(), msg, hashlib.sha256).digest()
        for b in digest:
            if b < 248:
                chars.append(ALPHABET[b % 31])
                if len(chars) == 6:
                    break
        block += 1
    return "".join(chars)


def fmt_wib(wall_ts: float) -> str:
    return datetime.fromtimestamp(wall_ts, WIB).strftime("%H:%M")


def fmt_tag(wall_ts: float) -> str:
    return datetime.fromtimestamp(wall_ts, WIB).strftime("%d.%m.%y")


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
    return f"{int(first_value)}{first_unit}{int(second_value):02d}{second_unit}"


def fmt_mb(n) -> str:
    try:
        size = int(n or 0)
    except (TypeError, ValueError):
        size = 0
    if size >= 1024 ** 3:
        return f"{size / 1024 ** 3:.1f} GB"
    return f"{size / 1024 ** 2:.1f} MB"
