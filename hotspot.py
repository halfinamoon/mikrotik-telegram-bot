"""MikroTik Hotspot Telegram bot - pure helpers and constants (Task 1)."""
import hashlib
import hmac
import html
import logging
import os
import re
import requests
import time
from datetime import datetime, timedelta, timezone
from routeros_api.exceptions import (FatalRouterOsApiError, RouterOsApiCommunicationError,
                                     RouterOsApiConnectionClosedError, RouterOsApiConnectionError,
                                     RouterOsApiFatalCommunicationError, RouterOsApiParsingError)

logger = logging.getLogger(__name__)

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


def _page_num(s):
    return int(s) if 1 <= len(s) <= 5 and s.isascii() and s.isdigit() else None


def _parse_origin(parts):
    if parts == ["h"]:
        return "h"
    if len(parts) == 2 and parts[0] in ("a", "u") and _page_num(parts[1]) is not None:
        return ":".join(parts)
    if len(parts) == 3 and parts[0] == "k" and parts[1].isascii() and PACKAGE_RE.fullmatch(parts[1]) and _page_num(parts[2]) is not None:
        return ":".join(parts)
    if len(parts) == 3 and parts[0] == "s":
        prefix = parts[1].lower()
        if PREFIX_RE.fullmatch(prefix) and _page_num(parts[2]) is not None:
            return f"s:{prefix}:{parts[2]}"
    return None


def _parse_plain(data):
    parts = data.split(":")
    head = parts[0]
    if len(parts) == 1 and head in ("home", "pkg", "newmenu", "find"):
        return {"cmd": head}
    if head in ("act", "usr") and len(parts) == 3 and parts[1] == "p":
        page = _page_num(parts[2])
        return {"cmd": head, "page": page} if page is not None else None
    if head == "usr" and len(parts) == 5 and parts[3] == "p":
        page = _page_num(parts[4])
        if page is None:
            return None
        if parts[1] == "pkg" and parts[2].isascii() and PACKAGE_RE.fullmatch(parts[2]):
            return {"cmd": "usr_pkg", "pkg": parts[2], "page": page}
        if parts[1] == "pre":
            prefix = parts[2].lower()
            if PREFIX_RE.fullmatch(prefix):
                return {"cmd": "usr_pre", "prefix": prefix, "page": page}
        return None
    if head == "new" and len(parts) == 3 and parts[1] == "pk" and parts[2].isascii() and PACKAGE_RE.fullmatch(parts[2]):
        return {"cmd": "new_pk", "pkg": parts[2]}
    if head == "new" and len(parts) in (4, 5) and parts[1] == "go":
        if not parts[2].isascii() or not PACKAGE_RE.fullmatch(parts[2]) or parts[3] not in COUNTS:
            return None
        if len(parts) == 5 and parts[4] != "m":
            return None
        return {"cmd": "new_go", "pkg": parts[2], "count": int(parts[3]), "variant": "m" if len(parts) == 5 else None}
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


_RF_ALLOWED = {"home", "act", "usr", "usr_pkg", "usr_pre", "pkg", "detail"}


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
    if len(parts) == 3 and parts[0] == "k":
        return f"usr:pkg:{parts[1]}:p:{parts[2]}"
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


def filter_users(rows, kind, value) -> list:
    if kind == "pkg":
        return [r for r in rows if r.get("profile") == value]
    if kind == "pre":
        prefix = str(value or "").lower()
        return [r for r in rows if str(r.get("name") or "").startswith(prefix)]
    return []


def _finalize(text, kb_):
    if len(text) > 4096:
        return "⚠️ Screen too long — open a smaller list.", kb([[btn("🏠 Menu", "home")]])
    return text, kb_


def _oldest_ts(ctx, *keys):
    vals = [ctx[k] for k in keys if ctx.get(k) is not None]
    return min(vals) if vals else ctx.get("now_ts", 0)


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


def _profile_display(row) -> str:
    profile = str(row.get("profile") or "—")
    return profile[:18] + "…" if len(profile) > 18 else profile


def screen_empty(kind, value):
    if kind == "act":
        return _finalize("🟢 No one is online right now.", kb([[btn("🏠 Menu", "home")]]))
    if kind == "pkg":
        text = f"👥 No users in package {esc(value)}."
        rows = [[btn("👥 All users", "usr:p:1"), btn("🏠 Menu", "home")]]
        return _finalize(text, kb(rows))
    if kind == "pre":
        text = f'🔎 No users starting "{esc(value)}".'
        rows = [[btn("👥 All users", "usr:p:1"), btn("🏠 Menu", "home")]]
        return _finalize(text, kb(rows))
    return _finalize("👥 No users yet.", kb([[btn("🏠 Menu", "home")]]))


def screen_home(ctx):
    users = ctx.get("users") or []
    active = ctx.get("active") or []
    profiles = ctx.get("profiles") or []
    updated = fmt_wib(_oldest_ts(ctx, "users_ts", "profiles_ts", "active_ts"))
    text = f"👥 Hotspot\n{len(users)} users · {len(active)} online · {len(profiles)} packages\nUpdated {updated} WIB"
    rows = [
        [btn(f"🟢 Online · {len(active)}", "act:p:1"), btn(f"👥 All users · {len(users)}", "usr:p:1")],
        [btn(f"📦 Packages · {len(profiles)}", "pkg"), btn("🎟️ Make voucher", "newmenu")],
        [btn("🔄 Refresh", "rf:home")],
    ]
    return _finalize(text, kb(rows))


def screen_online(ctx, page):
    rows_data = sorted(ctx.get("active") or [], key=lambda r: (str(r.get("user") or ""), str(r.get("address") or "")))
    if not rows_data:
        return screen_empty("act", "")
    page_rows, page, pages, total = page_slice(rows_data, page)
    text = f"🟢 Online now — {total} · Page {page} / {pages}\nUpdated {fmt_wib(ctx.get('active_ts', 0))} WIB"
    rows = []
    for idx, row in enumerate(page_rows):
        global_i = (page - 1) * PAGE_SIZE + idx + 1
        user = str(row.get("user") or "")
        label = f"{global_i}. {user} · {fmt_uptime(row.get('uptime'))}"
        rows.append([btn(label, f"u:{user[:24]}:a:{page}")])
    if pages > 1:
        rows.append(_pager_row(page, pages, lambda p: f"act:p:{p}"))
    rows.append([btn("🔄 Refresh", f"rf:act:p:{page}"), btn("🏠 Menu", "home")])
    return _finalize(text, kb(rows))


def screen_users(ctx, page, kind=None, value=None):
    all_rows = ctx.get("users") or []
    prefix = str(value or "").lower() if kind == "pre" else value
    if kind == "pkg":
        filtered = filter_users(all_rows, "pkg", value)
    elif kind == "pre":
        filtered = filter_users(all_rows, "pre", prefix)
    elif kind is None:
        filtered = list(all_rows)
    else:
        filtered = []
    ordered = list(reversed(filtered))
    if not ordered:
        if kind in ("pkg", "pre"):
            return screen_empty(kind, prefix if kind == "pre" else value)
        return _finalize("👥 No users yet.", kb([[btn("🏠 Menu", "home")]]))
    page_rows, page, pages, total = page_slice(ordered, page)
    updated = fmt_wib(ctx.get("users_ts", 0))
    if kind == "pkg":
        header = f"👥 Package: {esc(value)} — {total} · Page {page} / {pages}\nUpdated {updated} WIB"
        own = lambda p: f"usr:pkg:{value}:p:{p}"
        row_data = lambda code: f"u:{code}:k:{value}:{page}"
    elif kind == "pre":
        header = f'🔎 Users starting "{esc(prefix)}" — {total} · Page {page} / {pages}\nUpdated {updated} WIB'
        own = lambda p: f"usr:pre:{prefix}:p:{p}"
        row_data = lambda code: f"u:{code}:s:{prefix}:{page}"
    else:
        header = f"👥 Hotspot users — {total} · Page {page} / {pages}\nNewest first · Updated {updated} WIB"
        own = lambda p: f"usr:p:{p}"
        row_data = lambda code: f"u:{code}:u:{page}"
    rows = []
    for idx, row in enumerate(page_rows):
        global_i = (page - 1) * PAGE_SIZE + idx + 1
        name = str(row.get("name") or "")
        label = f"{global_i}. {name} · {_profile_display(row)} · {short_comment(row)}"
        rows.append([btn(label, row_data(name[:24]))])
    if pages > 1:
        rows.append(_pager_row(page, pages, own))
    rows.append([btn("🔎 Find", "find"), btn("🔄 Refresh", f"rf:{own(page)}"), btn("🏠 Menu", "home")])
    return _finalize(header, kb(rows))


def screen_packages(ctx):
    profiles = ctx.get("profiles") or []
    counts = {}
    for user in ctx.get("users") or []:
        profile = user.get("profile")
        if profile:
            counts[profile] = counts.get(profile, 0) + 1
    entries = []
    invalid_lines = []
    for prof in profiles:
        name = str(prof.get("name") or "")
        count = counts.get(name, 0)
        entries.append((count, name, prof))
    entries.sort(key=lambda e: (-e[0], e[1]))
    rows = []
    for count, name, prof in entries:
        if not name.isascii() or not PACKAGE_RE.fullmatch(name):
            invalid_lines.append(esc(name))
            continue
        label = f"{name} · {count}"
        if not eligible(profile_validity(prof.get("on-login"))):
            label += " · validity unknown"
        if count > 0:
            rows.append([btn(label, f"usr:pkg:{name}:p:1")])
        else:
            rows.append([btn(label, disabled=True)])
    updated = fmt_wib(_oldest_ts(ctx, "users_ts", "profiles_ts"))
    lines = [f"📦 Packages — {len(profiles)}", f"Tap a package to see its users · Updated {updated} WIB"]
    lines.extend(invalid_lines)
    rows.append([btn("🔄 Refresh", "rf:pkg"), btn("🏠 Menu", "home")])
    return _finalize("\n".join(lines), kb(rows))


_SHORT_VALIDITY = {"8 hours": "8h", "1 day": "1d", "7 days": "7d", "30 days": "30d", "60 days": "60d", "no expiry": "no expiry"}


def _prof_of(ctx, name):
    return next((p for p in ctx.get("profiles") or [] if str(p.get("name") or "") == name), None)


def _shared_users(prof) -> str:
    try:
        return str(int((prof or {}).get("shared-users")))
    except (TypeError, ValueError):
        return "1"


def _round_count(n) -> str:
    for c in COUNTS:
        if n <= int(c):
            return c
    return COUNTS[-1]


def _fresh_ts(ctx):
    if ctx.get("now_ts") is not None:
        return ctx.get("now_ts")
    return _oldest_ts(ctx, "users_ts", "profiles_ts", "active_ts")


def screen_make1(ctx):
    rows = []
    for prof in ctx.get("profiles") or []:
        name = str(prof.get("name") or "")
        if not name.isascii() or not PACKAGE_RE.fullmatch(name):
            continue
        validity = profile_validity(prof.get("on-login"))
        if not eligible(validity):
            continue
        rows.append([btn(f"{name} · {_SHORT_VALIDITY.get(validity, validity)}", f"new:pk:{name}")])
    rows.append([btn("🏠 Menu", "home")])
    return _finalize("🎟️ Make voucher — Step 1 of 2\nTap a package", kb(rows))


def screen_make2(ctx, pkg):
    prof = _prof_of(ctx, pkg)
    validity = profile_validity(prof.get("on-login")) if prof else "unknown"
    count = sum(1 for u in ctx.get("users") or [] if u.get("profile") == pkg)
    text = f"🎟️ {esc(pkg)} — valid {esc(validity)} · {_shared_users(prof)} device(s)\n{count} users · Step 2 of 2 — how many vouchers?"
    rows = [[btn(n, f"new:go:{pkg}:{n}") for n in COUNTS[:3]],
            [btn(n, f"new:go:{pkg}:{n}") for n in COUNTS[3:]],
            [btn("⬅ Back", "newmenu"), btn("🏠 Menu", "home")]]
    return _finalize(text, kb(rows))


def screen_created(ctx, pkg, codes, failed_n, unknown_codes):
    codes = list(codes or [])
    unknown_codes = list(unknown_codes or [])
    a, f, u = len(codes), int(failed_n or 0), len(unknown_codes)
    total = a + f + u
    prof = _prof_of(ctx, pkg)
    validity = profile_validity(prof.get("on-login")) if prof else "unknown"
    suffix = (f" · {f} failed" if f > 0 else "") + (f" · {u} unknown" if u > 0 else "")
    if f == 0 and u == 0:
        head = f"✅ {total} vouchers created — {esc(pkg)} (valid {esc(validity)})"
    elif a > 0:
        head = f"⚠️ Created {a} of {total} — {esc(pkg)}{suffix}"
    else:
        head = f"❌ None created — {esc(pkg)}{suffix}"
    lines = [head, f"Tag: {COMMENT_TAG}{fmt_tag(ctx.get('now_ts', 0))} · login = password · tap a code to copy"]
    lines.extend(f"<code>{esc(c)}</code>" for c in codes)
    if u > 0:
        lines.append("❓ May exist in Winbox: " + " ".join(f"<code>{esc(c)}</code>" for c in unknown_codes))
    footer = []
    if f == 0 and u == 0 and total > 0:
        n = _round_count(total)
        footer.append(btn(f"🔁 Make {n} more", f"new:go:{pkg}:{n}:m", style="success"))
    elif f > 0:
        n = _round_count(f)
        footer.append(btn(f"🔁 Try {n} again" if a == 0 else f"🔁 Make {n} more", f"new:go:{pkg}:{n}:m", style="success"))
    footer.append(btn("🏠 Menu", "home"))
    return _finalize("\n".join(lines), kb([footer]))


def screen_detail(ctx, code, origin, notice=None):
    row = (ctx.get("rows") or [{}])[0]
    active = list(ctx.get("active") or [])
    protected = is_protected(row)
    lines = [f"👤 {esc(code)}"]
    if protected:
        lines.append("🛡 protected — read-only")
    if notice:
        lines.append(esc(notice))
    lines.append("Password: —" if protected else f"Password: {esc(code)} (login = password)")
    if protected:
        lines.append("Package: —")
    else:
        pkg = str(row.get("profile") or "—")
        prof = _prof_of(ctx, pkg)
        validity = profile_validity(prof.get("on-login")) if prof else "unknown"
        lines.append(f"Package: {esc(pkg)} · valid {esc(validity)} · {_shared_users(prof)} device(s)")
    lines.append(f"Comment: {esc(str(row.get('comment') or '')[:120] or '—')}")
    try:
        total_bytes = int(row.get("bytes-in") or 0) + int(row.get("bytes-out") or 0)
    except (TypeError, ValueError):
        total_bytes = 0
    lines.append(f"Used: {esc(fmt_uptime(row.get('uptime')) or '—')} · {fmt_mb(total_bytes) if total_bytes > 0 else '0 MB'}")
    flags = []
    if to_bool(row.get("disabled")):
        flags.append("⛔ disabled")
    flags.append("⚪ offline" if not active else f"🟢 online ({len(active)} session)" if len(active) == 1 else f"🟢 online ({len(active)} sessions)")
    lines.append(f"Status: {' · '.join(flags)}")
    for s in active:
        lines.append(f"• {esc(s.get('address') or '—')} · {esc(fmt_uptime(s.get('uptime')) or '—')}")
    lines.append(f"Updated {fmt_wib(_fresh_ts(ctx))} WIB")
    footer = [btn("⬅ Back", origin_to_callback(origin)), btn("🔄 Refresh", f"rf:u:{code}:{origin}"), btn("🏠 Menu", "home")]
    if protected:
        rows = [footer]
    else:
        if not active:
            kick = btn("🦵 Kick", disabled=True)
        elif len(active) == 1:
            kick = btn("🦵 Kick", f"kick:{code}:{origin}")
        elif len(active) == 2:
            kick = btn("🦵 Kick both", f"kick:{code}:{origin}")
        else:
            kick = btn(f"🦵 Kick all ({len(active)})", f"kick:{code}:{origin}")
        toggle = btn("✅ Enable", f"en:{code}:{origin}", style="success") if to_bool(row.get("disabled")) else btn("⛔ Disable", f"dis:{code}:{origin}")
        rows = [[kick], [toggle], [btn("🗑 Delete", f"del:{code}:{origin}", style="danger")], footer]
    return _finalize("\n".join(lines), kb(rows))


def screen_confirm(ctx, code, origin):
    row = (ctx.get("rows") or [{}])[0]
    pkg = str(row.get("profile") or "—")
    state = []
    if to_bool(row.get("disabled")):
        state.append("⛔ disabled")
    state.append("🟢 online — session will be kicked" if ctx.get("active") else "⚪ offline")
    text = "\n".join([
        f"⚠️ Delete voucher {esc(code)}?",
        f"Package: {esc(pkg)} · {' · '.join(state)} · Updated {fmt_wib(_fresh_ts(ctx))} WIB",
        "⚠️ This cannot be undone.",
    ])
    rid = str(row.get("id") or "")
    data = f"delyes:{code}:{rid}:{origin}"
    if len(data.encode("utf-8")) > 64:
        data = f"delyes:{code}:{rid}:h"
    rows = [[btn(f"🗑 Yes, delete {code}", data, style="danger")], [btn("❌ Cancel", f"u:{code}:{origin}")]]
    return _finalize(text, kb(rows))


def screen_deleted(code):
    rows = [[btn("👥 All users", "usr:p:1"), btn("🏠 Menu", "home")]]
    return _finalize(f"🗑 Deleted {esc(code)}", kb(rows))


def screen_find_prompt():
    return FIND_PROMPT, {"force_reply": True, "input_field_placeholder": FIND_PLACEHOLDER}


def screen_notfound(code):
    rows = [[btn("👥 All users", "usr:p:1"), btn("🏠 Menu", "home")]]
    return _finalize(f"User {esc(code)} not found", kb(rows))


def screen_duplicate(code, n):
    return _finalize(f"⚠️ {n} records share this name — fix in Winbox", kb([[btn("🏠 Menu", "home")]]))


def screen_error(msg):
    return _finalize(esc(msg), kb([[btn("🏠 Menu", "home")]]))


POOL = None
BOT_TOKEN = ''
ADMIN_IDS = set()
BOT_ID = 0
_cache = {}

_TRANSPORT_ERRORS = (RouterOsApiConnectionError, RouterOsApiConnectionClosedError,
                     FatalRouterOsApiError, RouterOsApiFatalCommunicationError, OSError, TimeoutError)


class RouterError(Exception):
    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind
        self.message = message


def _now_mono():
    return time.monotonic()


def _now_wall():
    return time.time()


def invalidate_caches():
    _cache.pop('users', None)
    _cache.pop('profiles', None)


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


def _is_empty_parsing(e) -> bool:
    # !empty may hide in str(e) or in (bytes) args, e.g. [b'!empty'].
    if '!empty' in str(e):
        return True
    stack = list(getattr(e, 'args', ()) or ())
    while stack:
        item = stack.pop()
        if isinstance(item, (bytes, bytearray)):
            if b'!empty' in item:
                return True
        elif isinstance(item, str):
            if '!empty' in item:
                return True
        elif isinstance(item, (list, tuple, set)):
            stack.extend(item)
    return False


def _err_message(e) -> str:
    # Never store raw str(e) (may embed secrets); keep only the no-such-item marker callers need.
    return 'no such item' if 'no such item' in str(e).lower() else type(e).__name__


def _router_call(path, command, arguments=None, queries=None):
    if POOL is None:
        raise RouterError('other', 'offline')
    try:
        return POOL.get_api().get_resource(path).call(command, arguments, queries=queries)
    except RouterError:
        raise
    except RouterOsApiParsingError as e:
        if command == 'print' and _is_empty_parsing(e):
            return []
        raise RouterError('other', _err_message(e)) from None
    except RouterOsApiCommunicationError as e:
        raise RouterError('trap', _err_message(e)) from None
    except _TRANSPORT_ERRORS as e:
        raise RouterError('transport', _err_message(e)) from None
    except Exception as e:
        raise RouterError('other', _err_message(e)) from None


def _fresh(key, fetch):
    rows = fetch() or []
    wall_ts = _now_wall()
    if key is not None:
        _cache[key] = (_now_mono(), wall_ts, rows)
    return rows, wall_ts


def _cached(key, ttl, fetch):
    entry = _cache.get(key)
    if entry is not None and _now_mono() - entry[0] < ttl:
        return entry[2], entry[1]
    return _fresh(key, fetch)


def hs_users_fresh():
    return _fresh('users', lambda: _router_call('/ip/hotspot/user', 'print', {'.proplist': 'name,profile,comment,disabled'}))


def hs_users_cached():
    return _cached('users', 30, lambda: _router_call('/ip/hotspot/user', 'print', {'.proplist': 'name,profile,comment,disabled'}))


def hs_profiles_fresh():
    return _fresh('profiles', lambda: _router_call('/ip/hotspot/user/profile', 'print'))


def hs_profiles_cached():
    return _cached('profiles', 300, lambda: _router_call('/ip/hotspot/user/profile', 'print'))


def hs_active_fresh():
    return _fresh(None, lambda: _router_call('/ip/hotspot/active', 'print'))


def hs_user_fresh(code):
    return _fresh(None, lambda: _router_call('/ip/hotspot/user', 'print', None, queries={'name': code}))


_REPLAY_TTL = 8.0
_last_create = {}


def _prune_replay(now_mono):
    for key in [k for k, v in _last_create.items() if now_mono - v[0] >= _REPLAY_TTL]:
        del _last_create[key]


def _expected_row(row, code, pkg):
    return (row.get('profile') == pkg and row.get('password') == code
            and str(row.get('comment') or '').startswith(COMMENT_TAG))


def hs_create_vouchers(cq_id, pkg, n, date_tag):
    """Create n deterministic vouchers; never raises (§7.3)."""
    created, unknown_codes = [], []
    failed_n = 0
    try:
        if POOL is None:
            raise RouterError('other', 'offline')
        resource = POOL.get_api().get_resource('/ip/hotspot/user')
        rows = resource.call('print', {'.proplist': 'name'})
    except RouterOsApiParsingError as e:
        if not _is_empty_parsing(e):
            return ('ok', [], n, [])
        rows = []
    except Exception:
        return ('ok', [], n, [])
    names = {r['name'] for r in (rows or []) if isinstance(r, dict) and r.get('name')}
    batch_created = set()

    def classify(code):
        # -> 'created' | 'failed' | 'unknown'; never raises.
        try:
            found, _ = hs_user_fresh(code)
        except Exception:
            return 'unknown'
        found = found or []
        if not found:
            return 'failed'
        if len(found) == 1 and _expected_row(found[0], code, pkg):
            return 'created'
        return 'unknown'

    def settle(code, outcome):
        nonlocal failed_n
        if outcome == 'created':
            created.append(code); batch_created.add(code)
        elif outcome == 'failed':
            failed_n += 1
        else:
            unknown_codes.append(code)

    slot = 0
    while slot < n:
        done = abort = False
        for attempt in range(5):
            code = code_for(cq_id, pkg, slot, attempt, BOT_TOKEN)
            if code in batch_created:
                continue
            if code in names:
                try:
                    found, _ = hs_user_fresh(code)
                except RouterError as e:
                    settle(code, classify(code)); done = True; abort = e.kind != 'trap'; break
                except Exception:
                    settle(code, classify(code)); done = True; abort = True; break
                found = found or []
                if len(found) == 1 and _expected_row(found[0], code, pkg):
                    created.append(code); batch_created.add(code); done = True; break
                continue
            try:
                resource.call('add', {'name': code, 'password': code, 'profile': pkg,
                                      'comment': date_tag, 'disabled': 'no'})
            except RouterOsApiCommunicationError:
                settle(code, classify(code)); done = True; break
            except RouterError as e:
                settle(code, classify(code)); done = True; abort = e.kind != 'trap'; break
            except Exception:
                settle(code, classify(code)); done = True; abort = True; break
            names.add(code); batch_created.add(code); created.append(code); done = True; break
        if abort:
            failed_n += n - slot - 1
            break
        if not done:
            failed_n += 1
        slot += 1
    return ('ok', created, failed_n, unknown_codes)


def run_create(cq, parsed):
    parsed = parsed or {}
    pkg, count = parsed.get('pkg'), parsed.get('count') or 0
    is_m = parsed.get('variant') == 'm'
    now_mono = _now_mono()
    _prune_replay(now_mono)
    message = cq.get('message') or {}
    chat_id = (message.get('chat') or {}).get('id')
    data = cq.get('data') or f"new:go:{pkg}:{count}" + (":m" if is_m else "")
    key = (chat_id, message.get('message_id'), data)
    if not is_m:
        hit = _last_create.get(key)
        if hit is not None and now_mono - hit[0] < _REPLAY_TTL:
            return hit[1], hit[2]
    profs, _ = hs_profiles_fresh()
    prof = _prof_of({'profiles': profs}, pkg)
    if not pkg or not PACKAGE_RE.fullmatch(pkg) or not pkg.isascii() or prof is None or not eligible(profile_validity(prof.get('on-login'))):
        return screen_error('❌ Package changed or not available')
    now_ts = _now_wall()
    try:
        _status, codes, failed, unknown = hs_create_vouchers(cq.get('id'), pkg, count, COMMENT_TAG + fmt_tag(now_ts))
    finally:
        invalidate_caches()
    text, kb_ = screen_created({'profiles': profs, 'now_ts': now_ts}, pkg, codes, failed, unknown)
    if not is_m:
        _last_create[key] = (_now_mono(), text, kb_)
    outcome = 'ok' if failed == 0 and not unknown else ('partial' if codes else 'error')
    logger.warning("hs admin=%s action=create target=%s outcome=%s requested=%d created=%d failed=%d unknown=%d",
                   (cq.get('from') or {}).get('id'), pkg, outcome, count, len(codes), failed, len(unknown))
    return text, kb_


def load_ctx(screen, parsed, refresh=False):
    parsed = parsed or {}
    ctx = {'users': None, 'profiles': None, 'active': None, 'rows': None,
           'users_ts': None, 'profiles_ts': None, 'active_ts': None, 'now_ts': _now_wall()}
    users_fn = hs_users_fresh if refresh else hs_users_cached
    profiles_fn = hs_profiles_fresh if refresh else hs_profiles_cached
    if screen == 'home':
        ctx['users'], ctx['users_ts'] = users_fn()
        ctx['profiles'], ctx['profiles_ts'] = profiles_fn()
        ctx['active'], ctx['active_ts'] = hs_active_fresh()
    elif screen == 'online':
        ctx['active'], ctx['active_ts'] = hs_active_fresh()
    elif screen == 'users':
        ctx['users'], ctx['users_ts'] = users_fn()
    elif screen in ('packages', 'make'):
        ctx['profiles'], ctx['profiles_ts'] = profiles_fn()
        ctx['users'], ctx['users_ts'] = users_fn()
    elif screen == 'detail':
        code = parsed.get('code', '')
        ctx['rows'], _ = hs_user_fresh(code)
        active, ctx['active_ts'] = hs_active_fresh()
        ctx['active'] = [row for row in active if row.get('user') == code]
        ctx['profiles'], ctx['profiles_ts'] = profiles_fn()
    elif screen == 'created':
        pass
    return ctx


def _is_no_such_item(e) -> bool:
    parts = []
    try:
        parts.append(str(e))
    except Exception:
        pass
    original = getattr(e, 'original_message', None)
    if original is not None:
        parts.append(original.decode('utf-8', 'ignore') if isinstance(original, (bytes, bytearray)) else str(original))
    stack = list(getattr(e, 'args', ()) or ())
    while stack:
        item = stack.pop()
        if isinstance(item, (bytes, bytearray)):
            parts.append(item.decode('utf-8', 'ignore'))
        elif isinstance(item, str):
            parts.append(item)
        elif isinstance(item, (list, tuple, set)):
            stack.extend(item)
        elif item is not None:
            parts.append(str(item))
    return any('no such item' in p.lower() for p in parts)


def _kick_sessions(sessions):
    # -> (kicked, failed); a vanished session ('no such item' trap) counts as kicked.
    kicked = 0
    for session in sessions or []:
        try:
            POOL.get_api().get_resource('/ip/hotspot/active').call('remove', {'.id': session.get('id')})
            kicked += 1
        except RouterOsApiCommunicationError as e:
            if _is_no_such_item(e):
                kicked += 1
                continue
            return kicked, True
        except Exception:
            return kicked, True
    return kicked, False


def _reread_user_active(code):
    try:
        rows, _ = hs_user_fresh(code)
        rows = list(rows or [])
    except Exception:
        rows = []
    try:
        active_rows, _ = hs_active_fresh()
        active = [a for a in (active_rows or []) if a.get('user') == code]
    except Exception:
        active = []
    return rows, active


def hs_apply_action(code, action, expect_id=None):
    try:
        try:
            rows, _ = hs_user_fresh(code)
            active_rows, _ = hs_active_fresh()
        except Exception:
            return 'error', None, [], []
        rows = list(rows or [])
        sessions = [a for a in (active_rows or []) if a.get('user') == code]
        if not rows:
            return 'not_found', None, [], sessions
        if len(rows) > 1:
            return 'duplicate', None, rows, sessions
        row = rows[0]
        if is_protected(row):
            return 'protected', None, rows, sessions
        if action == 'delete' and row.get('id') != expect_id:
            return 'changed', None, rows, sessions
        if action not in ('kick', 'disable', 'enable', 'delete'):
            return 'error', None, rows, sessions

        def finish(status, banner):
            fresh_rows, fresh_active = _reread_user_active(code)
            return status, banner, fresh_rows, fresh_active

        def failed_result(mutations):
            if mutations:
                return finish('partial', '⚠️ Partly applied — showing current state')
            return finish('error', None)

        if action == 'kick':
            if not sessions:
                return finish('ok', 'Not online')
            kicked, failed = _kick_sessions(sessions)
            if failed:
                return failed_result(kicked)
            return finish('ok', f'Kicked {kicked} session(s)')

        if action == 'enable':
            if not to_bool(row.get('disabled')):
                return finish('ok', 'Already enabled')
            try:
                POOL.get_api().get_resource('/ip/hotspot/user').call('set', {'.id': row['id'], 'disabled': 'no'})
            except Exception:
                return finish('error', None)
            return finish('ok', 'Enabled')

        # disable / delete: kick all sessions first.
        kicked, failed = _kick_sessions(sessions)
        if failed:
            return failed_result(kicked)
        suffix = f' · kicked {kicked} session(s)' if kicked else ''
        if action == 'disable':
            if to_bool(row.get('disabled')):
                return finish('ok', 'Already disabled' + suffix)
            try:
                POOL.get_api().get_resource('/ip/hotspot/user').call('set', {'.id': row['id'], 'disabled': 'yes'})
            except Exception:
                return failed_result(kicked)
            return finish('ok', 'Disabled' + suffix)
        # delete
        try:
            POOL.get_api().get_resource('/ip/hotspot/user').call('remove', {'.id': row['id']})
        except Exception:
            return failed_result(kicked)
        return finish('ok', None)
    finally:
        invalidate_caches()


def run_action(cq, parsed):
    parsed = parsed or {}
    cmd = parsed.get('cmd')
    code = parsed.get('code') or ''
    origin = parsed.get('origin') or 'h'
    admin_id = (cq.get('from') or {}).get('id') if isinstance(cq, dict) else None
    target = code[:2] + '…' + code[-1:] if code else ''
    if cmd == 'del':
        try:
            ctx = load_ctx('detail', {'code': code})
        except RouterError:
            return screen_error('❌ Router not reachable')
        rows = ctx.get('rows') or []
        if not rows:
            return screen_notfound(code)
        if len(rows) > 1:
            return screen_duplicate(code, len(rows))
        if is_protected(rows[0]):
            logger.warning("hs admin=%s action=%s target=%s outcome=%s", admin_id, 'delete', target, 'refused')
            return screen_detail(ctx, code, origin, notice=None)
        return screen_confirm(ctx, code, origin)
    action = {'kick': 'kick', 'dis': 'disable', 'en': 'enable', 'delyes': 'delete'}.get(cmd)
    if action is None:
        return screen_error('❌ Router not reachable')
    expect_id = parsed.get('id') if cmd == 'delyes' else None
    status, banner, rows, active = hs_apply_action(code, action, expect_id=expect_id)
    try:
        profiles, _ = hs_profiles_cached()
        profiles = list(profiles or [])
    except Exception:
        profiles = []
    ctx = {'rows': rows, 'active': active, 'profiles': profiles, 'now_ts': _now_wall()}
    if status == 'partial':
        outcome = 'partial'
    elif status == 'error':
        outcome = 'error'
    elif status in ('not_found', 'duplicate', 'protected', 'changed'):
        outcome = 'refused'
    elif banner in ('Already enabled', 'Already disabled', 'Not online'):
        outcome = 'refused'
    else:
        outcome = 'ok'
    logger.warning("hs admin=%s action=%s target=%s outcome=%s", admin_id, action, target, outcome)
    if status == 'ok' and action == 'delete':
        return screen_deleted(code)
    if status == 'ok':
        return screen_detail(ctx, code, origin, notice=banner)
    if status == 'partial':
        if rows:
            return screen_detail(ctx, code, origin, notice=banner or '⚠️ Partly applied — showing current state')
        return screen_notfound(code)
    if status == 'error':
        if rows:
            return screen_detail(ctx, code, origin, notice='❌ Router error — showing current state')
        return screen_error('❌ Router not reachable')
    if status == 'changed':
        return screen_detail(ctx, code, origin, notice='⚠️ Changed since this screen — refreshed')
    if status == 'protected':
        return screen_detail(ctx, code, origin, notice=None)
    if status == 'not_found':
        return screen_notfound(code)
    if status == 'duplicate':
        return screen_duplicate(code, len(rows))
    return screen_error('❌ Router not reachable')


def tg(method, payload, timeout=10) -> dict:
    try:
        resp = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}", json=payload, timeout=timeout)
    except Exception as e:
        description = type(e).__name__
        logger.warning("tg %s failed: %s", method, description)
        return {'ok': False, 'description': description}
    status = resp.status_code
    try:
        body = resp.json()
    except Exception:
        body = None
    if status != 200:
        if isinstance(body, dict) and 'description' in body:
            logger.warning("tg %s failed: %s", method, body.get('description'))
            return body
        description = f'HTTP {status}'
        logger.warning("tg %s failed: %s", method, description)
        return {'ok': False, 'description': description}
    if not isinstance(body, dict):
        description = f'HTTP {status}'
        logger.warning("tg %s failed: %s", method, description)
        return {'ok': False, 'description': description}
    if body.get('ok') is not True:
        logger.warning("tg %s failed: %s", method, body.get('description', f'HTTP {status}'))
    return body


def answer_callback(cq_id, text=None) -> dict:
    payload = {'callback_query_id': cq_id}
    if text is not None:
        payload['text'] = str(text)[:200]
    return tg('answerCallbackQuery', payload, timeout=5)


def edit_message(chat_id, msg_id, text, keyboard=None) -> dict:
    payload = {'chat_id': chat_id, 'message_id': msg_id, 'text': text, 'parse_mode': 'HTML'}
    if keyboard is not None:
        payload['reply_markup'] = keyboard
    return tg('editMessageText', payload, timeout=10)


def send_screen(chat_id, text, reply_markup=None) -> dict:
    payload = {'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML'}
    if reply_markup is not None:
        payload['reply_markup'] = reply_markup
    return tg('sendMessage', payload, timeout=10)


def delete_message(chat_id, msg_id) -> dict:
    payload = {'chat_id': chat_id, 'message_id': msg_id}
    return tg('deleteMessage', payload, timeout=5)


def _edit_or_send(chat_id, message_id, text, kb_):
    res = edit_message(chat_id, message_id, text, kb_)
    if isinstance(res, dict):
        desc = str(res.get('description') or '').lower()
        if 'message to edit not found' in desc or "message can't be edited" in desc:
            send_screen(chat_id, text, kb_)
        elif 'message is not modified' in desc:
            logger.warning('hs edit not modified')
    return res


def _answer_best_effort(cq_id, text):
    try:
        answer_callback(cq_id, text)
    except Exception as e:
        logger.warning('hs answer failed %s', type(e).__name__)


def handle_callback(cq) -> None:
    is_dict = isinstance(cq, dict)
    p = parse_callback(cq.get('data')) if is_dict else None
    cq_id = cq.get('id') if is_dict else None
    if p is None:
        _answer_best_effort(cq_id, TOAST_UNKNOWN)
        return
    from_obj = cq.get('from') if is_dict else None
    from_id = from_obj.get('id') if isinstance(from_obj, dict) else None
    if not is_admin_user(from_id):
        _answer_best_effort(cq_id, TOAST_ADMIN)
        return
    message = cq.get('message') if is_dict else None
    if not isinstance(message, dict):
        message = {}
    chat = message.get('chat') if isinstance(message.get('chat'), dict) else {}
    if chat.get('type') != 'private' or chat.get('id') != from_id:
        _answer_best_effort(cq_id, TOAST_PRIVATE)
        return
    chat_id = chat.get('id')
    message_id = message.get('message_id')
    _answer_best_effort(cq_id, 'Loading…')
    try:
        refresh = bool(p.get('refresh'))
        if refresh:
            invalidate_caches()
        cmd = p.get('cmd')
        if cmd == 'home':
            text, kb_ = screen_home(load_ctx('home', p, refresh=refresh))
        elif cmd == 'act':
            text, kb_ = screen_online(load_ctx('online', p, refresh=refresh), p['page'])
        elif cmd == 'usr':
            text, kb_ = screen_users(load_ctx('users', p, refresh=refresh), p['page'])
        elif cmd == 'usr_pkg':
            text, kb_ = screen_users(load_ctx('users', p, refresh=refresh), p['page'], 'pkg', p['pkg'])
        elif cmd == 'usr_pre':
            text, kb_ = screen_users(load_ctx('users', p, refresh=refresh), p['page'], 'pre', p['prefix'])
        elif cmd == 'pkg':
            text, kb_ = screen_packages(load_ctx('packages', p, refresh=refresh))
        elif cmd == 'newmenu':
            text, kb_ = screen_make1(load_ctx('make', p))
        elif cmd == 'new_pk':
            ctx = load_ctx('make', p)
            pkg = p['pkg']
            prof = _prof_of(ctx, pkg)
            if (prof is None or not eligible(profile_validity(prof.get('on-login')))
                    or not PACKAGE_RE.fullmatch(pkg) or not pkg.isascii()):
                text, kb_ = screen_error('❌ Package changed or not available')
            else:
                text, kb_ = screen_make2(ctx, pkg)
        elif cmd == 'new_go':
            text, kb_ = run_create(cq, p)
        elif cmd == 'detail':
            ctx = load_ctx('detail', p, refresh=refresh)
            rows = ctx.get('rows') or []
            if not rows:
                text, kb_ = screen_notfound(p['code'])
            elif len(rows) > 1:
                text, kb_ = screen_duplicate(p['code'], len(rows))
            else:
                text, kb_ = screen_detail(ctx, p['code'], p['origin'])
        elif cmd in ('kick', 'dis', 'en', 'del', 'delyes'):
            text, kb_ = run_action(cq, p)
        elif cmd == 'find':
            send_screen(chat_id, *screen_find_prompt())
            return
        else:
            text, kb_ = screen_error('❌ Router not reachable')
        _edit_or_send(chat_id, message_id, text, kb_)
    except RouterError:
        try:
            _edit_or_send(chat_id, message_id, *screen_error('❌ Router not reachable'))
        except Exception:
            pass
    except Exception as e:
        logger.warning('hs callback error=%s', type(e).__name__)
        try:
            _edit_or_send(chat_id, message_id, *screen_error('❌ Router not reachable'))
        except Exception:
            pass


_secret_warned = False


def verify_secret(header_value) -> bool:
    global _secret_warned
    secret = os.getenv('TELEGRAM_WEBHOOK_SECRET')
    if not secret:
        if not _secret_warned:
            _secret_warned = True
            logger.warning('hs webhook secret missing')
        return False
    try:
        return hmac.compare_digest(header_value if isinstance(header_value, str) else '', secret)
    except TypeError:  # non-ASCII forged header/secret: fail closed, never raise
        return False


def is_find_reply(msg) -> bool:
    if not isinstance(msg, dict):
        return False
    reply = msg.get('reply_to_message')
    if not isinstance(reply, dict):
        return False
    frm = reply.get('from')
    frm_id = frm.get('id') if isinstance(frm, dict) else None
    return frm_id == BOT_ID and str(reply.get('text') or '').startswith(FIND_MARKER)


def _msg_gate(msg):
    # -> (chat_id, gate_text or None); gate_text None means admin+private passed.
    if not isinstance(msg, dict):
        msg = {}
    frm = msg.get('from') if isinstance(msg.get('from'), dict) else {}
    from_id = frm.get('id')
    chat = msg.get('chat') if isinstance(msg.get('chat'), dict) else {}
    chat_id = chat.get('id')
    if not is_admin_user(from_id):
        return chat_id, TEXT_ADMIN
    if not (chat.get('type') == 'private' and chat.get('id') == from_id):
        return chat_id, TEXT_PRIVATE
    return chat_id, None


def handle_entry(msg, kind) -> None:
    chat_id, gate = _msg_gate(msg)
    if gate is not None:
        send_screen(chat_id, gate, None)
        return
    try:
        if kind == 'hub':
            send_screen(chat_id, *screen_home(load_ctx('home', {})))
        elif kind == 'make':
            send_screen(chat_id, *screen_make1(load_ctx('make', {})))
    except RouterError:
        send_screen(chat_id, *screen_error('❌ Router not reachable'))
    except Exception as e:
        logger.warning('hs entry error=%s', type(e).__name__)
        try:
            send_screen(chat_id, *screen_error('❌ Router not reachable'))
        except Exception:
            pass


def handle_find_reply(msg) -> None:
    if not isinstance(msg, dict):
        msg = {}
    chat_id, gate = _msg_gate(msg)
    if gate is not None:
        send_screen(chat_id, gate, None)
        return
    prefix = (msg.get('text') if isinstance(msg.get('text'), str) else '').strip().lower()
    prompt = msg.get('reply_to_message') if isinstance(msg.get('reply_to_message'), dict) else {}
    prompt_id = prompt.get('message_id')
    if PREFIX_RE.fullmatch(prefix) is None:
        if prompt_id is not None:
            delete_message(chat_id, prompt_id)
        send_screen(chat_id, FIND_INVALID, None)
        return
    if prompt_id is not None:
        delete_message(chat_id, prompt_id)
    try:
        ctx = load_ctx('users', {})
        send_screen(chat_id, *screen_users(ctx, 1, 'pre', prefix))
    except RouterError:
        send_screen(chat_id, *screen_error('❌ Router not reachable'))
    except Exception as e:
        logger.warning('hs find error=%s', type(e).__name__)
        try:
            send_screen(chat_id, *screen_error('❌ Router not reachable'))
        except Exception:
            pass


def handle_update(update) -> bool:
    matched = False
    try:
        if not isinstance(update, dict):
            return False
        if 'callback_query' in update:
            matched = True
            cq = update.get('callback_query')
            handle_callback(cq if isinstance(cq, dict) else {})
            return True
        msg = update.get('message')
        if not isinstance(msg, dict):
            return False
        raw = msg.get('text')
        text = raw.strip() if isinstance(raw, str) else ''
        if text in ('👥 Hotspot', '/hotspot'):
            matched = True
            handle_entry(msg, 'hub')
            return True
        if text == '🎟️ Voucher':
            matched = True
            handle_entry(msg, 'make')
            return True
        if is_find_reply(msg):
            matched = True
            handle_find_reply(msg)
            return True
        return False
    except Exception as e:
        logger.warning('hs update error=%s', type(e).__name__)
        return matched
