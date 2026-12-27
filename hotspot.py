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


def _page_num(s):
    return int(s) if 1 <= len(s) <= 5 and s.isascii() and s.isdigit() else None


def _parse_origin(parts):
    if parts == ["h"]:
        return "h"
    if len(parts) == 2 and parts[0] in ("a", "u") and _page_num(parts[1]) is not None:
        return ":".join(parts)
    if len(parts) == 3 and parts[0] == "k" and PACKAGE_RE.fullmatch(parts[1]) and _page_num(parts[2]) is not None:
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
        if parts[1] == "pkg" and PACKAGE_RE.fullmatch(parts[2]):
            return {"cmd": "usr_pkg", "pkg": parts[2], "page": page}
        if parts[1] == "pre":
            prefix = parts[2].lower()
            if PREFIX_RE.fullmatch(prefix):
                return {"cmd": "usr_pre", "prefix": prefix, "page": page}
        return None
    if head == "new" and len(parts) == 3 and parts[1] == "pk" and PACKAGE_RE.fullmatch(parts[2]):
        return {"cmd": "new_pk", "pkg": parts[2]}
    if head == "new" and len(parts) in (4, 5) and parts[1] == "go":
        if not PACKAGE_RE.fullmatch(parts[2]) or parts[3] not in COUNTS:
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
        if not PACKAGE_RE.fullmatch(name):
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
