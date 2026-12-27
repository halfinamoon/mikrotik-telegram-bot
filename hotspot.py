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


def screen_home():
    return _finalize('🤖 Hotspot Users', kb([[btn('🔎 Search user', 'find')], [btn('👥 All users', 'usr:p:1')], [btn('🟢 Active now', 'act:p:1')]]))


def screen_find_prompt():
    return FIND_PROMPT, {'force_reply': True, 'input_field_placeholder': FIND_PLACEHOLDER}


def screen_search_invalid():
    return _finalize('Use letters and numbers only (max 24).', kb([[btn('🏠 Home', 'home')]]))


def screen_search_empty(prefix):
    return _finalize(f'🔎 No users starting "{esc(prefix)}".', kb([[btn('🔎 Search', 'find'), btn('👥 All users', 'usr:p:1'), btn('🏠 Home', 'home')]]))


def screen_users(ctx, page, prefix=None):
    rows = ctx.get('users') or []
    ordered = list(reversed(filter_users(rows, prefix) if prefix is not None else list(rows)))
    if not ordered:
        if prefix is not None:
            return screen_search_empty(prefix)
        return _finalize('👥 No users yet.', kb([[btn('🔄 Refresh', 'rf:usr:p:1'), btn('🏠 Home', 'home')]]))
    items, page, pages, total = page_slice(ordered, page)
    if prefix is None:
        header = f'👥 All users — {total:,} users · Page {page} / {pages}\nNewest first · Updated {fmt_wib(ctx.get("users_ts", 0))} WIB'
        own = lambda p: f'usr:p:{p}'
    else:
        header = f'🔎 "{esc(prefix)}" — {total:,} users · Page {page} / {pages}\nUpdated {fmt_wib(ctx.get("users_ts", 0))} WIB'
        own = lambda p: f'usr:pre:{prefix}:p:{p}'
    rows_out = []
    for i, row in enumerate(items, start=(page - 1) * PAGE_SIZE + 1):
        name = str(row.get('name') or '')
        label = f'{i}. {"⛔ " if to_bool(row.get("disabled")) else ""}{name}'
        if CODE_RE.fullmatch(name):
            rows_out.append([btn(label, f'u:{name}:u:{page}' if prefix is None else f'u:{name}:s:{prefix}:{page}')])
        else:
            rows_out.append([btn(label, disabled=True)])
    if pages > 1:
        rows_out.append(_pager_row(page, pages, own))
    rows_out.append([btn('🔎 Search', 'find'), btn('🔄 Refresh', f'rf:{own(page)}'), btn('🏠 Home', 'home')])
    return _finalize(header, kb(rows_out))


def screen_online(ctx, page):
    rows = sorted(ctx.get('active') or [], key=lambda r: (str(r.get('user') or ''), str(r.get('address') or '')))
    if not rows:
        return _finalize('🟢 No one is online right now.', kb([[btn('🔄 Refresh', 'rf:act:p:1'), btn('🏠 Home', 'home')]]))
    items, page, pages, total = page_slice(rows, page)
    header = f'🟢 Active now — {total:,} online · Page {page} / {pages}\nUpdated {fmt_wib(ctx.get("active_ts", 0))} WIB'
    rows_out = []
    for i, row in enumerate(items, start=(page - 1) * PAGE_SIZE + 1):
        user = str(row.get('user') or '')
        label = f'{i}. {user} - ({fmt_uptime(row.get("uptime")) or "—"})'
        if CODE_RE.fullmatch(user):
            rows_out.append([btn(label, f'u:{user}:a:{page}')])
        else:
            rows_out.append([btn(label, disabled=True)])
    if pages > 1:
        rows_out.append(_pager_row(page, pages, lambda p: f'act:p:{p}'))
    rows_out.append([btn('🔎 Search', 'find'), btn('🔄 Refresh', f'rf:act:p:{page}'), btn('🏠 Home', 'home')])
    return _finalize(header, kb(rows_out))


def _status_text(row, sessions, with_count=False):
    text = ('⛔ Disabled · ' if to_bool(row.get('disabled')) else '') + ('🟢 Online' if sessions else '⚪ Offline')
    if len(sessions) >= 2:
        text += f' · {len(sessions)} sessions'
    elif len(sessions) == 1 and with_count:
        text += ' · 1 session'
    return text


def _detail_row(ctx, code):
    rows = ctx.get('rows') or []
    return next((r for r in rows if r.get('name') == code), {})


def screen_detail(ctx, code, origin, notice=None):
    row = _detail_row(ctx, code)
    footer = [btn('⬅ Back', origin_to_callback(origin)), btn('🔄 Refresh', f'rf:u:{code}:{origin}'), btn('🏠 Home', 'home')]
    if is_protected(row):
        kind = 'Built-in router account' if str(row.get('name') or code) in PROTECTED_NAMES else 'Protected account'
        return _finalize(f'👤 {esc(code)}\n🛡️ {kind} — read-only', kb([footer]))
    sessions = sorted(ctx.get('active') or [], key=lambda s: (-_uptime_seconds(s.get('uptime')), str(s.get('address') or '')))
    def _n(v):
        try:
            return int(v or 0)
        except (TypeError, ValueError):
            return 0
    pw = row.get('password')
    lines = [f'👤 {esc(code)}']
    if notice:
        lines.append(esc(notice))
    lines.append('')
    lines.append(f"🔑 Password: <code>{esc(pw)}</code>" if pw else '🔑 Password: —')
    lines.append(f"📦 Package: {esc(row.get('profile')) if row.get('profile') else '—'}")
    lines.append(f'📶 Status: {_status_text(row, sessions)}')
    if sessions:
        lines.append(f"⏱️ Current Uptime: {fmt_uptime(sessions[0].get('uptime')) or '—'}")
    lines.append(f"📈 Total Uptime: {fmt_uptime(row.get('uptime')) or '—'}")
    if len(sessions) == 1:
        lines.append(f"🌐 IP: {esc(sessions[0].get('address')) if sessions[0].get('address') else '—'}")
    elif len(sessions) >= 2:
        lines.append('🌐 Sessions:')
        for s in sessions:
            lines.append(f"   • {esc(s.get('address')) if s.get('address') else '—'} — {fmt_uptime(s.get('uptime')) or '—'}")
    lines.append(f"📊 Used: {fmt_mb(_n(row.get('bytes-in')) + _n(row.get('bytes-out')))}")
    comment = str(row.get('comment') or '')[:120]
    lines.append(f"💬 Comment: {esc(comment) if comment else '—'}")
    rows_out = [
        [btn('📴 Deactivate', f'kick:{code}:{origin}')] if sessions else [btn('📴 Offline', disabled=True)],
        [btn('✅ Enable', f'en:{code}:{origin}', style='success')] if to_bool(row.get('disabled')) else [btn('⛔ Disable', f'dis:{code}:{origin}')],
        [btn('🗑 Delete', f'del:{code}:{origin}', style='danger')],
        footer,
    ]
    return _finalize('\n'.join(lines), kb(rows_out))


def screen_confirm(ctx, code, origin):
    row = _detail_row(ctx, code)
    sessions = ctx.get('active') or []
    text = (f'⚠️ Delete {esc(code)}?\nThis cannot be undone.\n\n'
            f"🔑 Password: {esc(row.get('password')) if row.get('password') else '—'}\n"
            f"📦 Package: {esc(row.get('profile')) if row.get('profile') else '—'}\n"
            f'📶 Status: {_status_text(row, sessions, with_count=True)}')
    rid = str(row.get('id') or '')
    payload = f'delyes:{code}:{rid}:{origin}'
    if len(payload.encode('utf-8')) > 64:
        payload = f'delyes:{code}:{rid}:h'
    yes = btn('🗑 Yes, delete', disabled=True) if not ID_RE.fullmatch(rid) or len(payload.encode('utf-8')) > 64 else btn('🗑 Yes, delete', payload, style='danger')
    return _finalize(text, kb([[btn('❌ Cancel', f'u:{code}:{origin}'), yes]]))


def screen_deleted(code):
    return _finalize(f'🗑 Deleted {esc(code)}', kb([[btn('👥 All users', 'usr:p:1'), btn('🏠 Home', 'home')]]))


def screen_notfound(code):
    return _finalize(f'User {esc(code)} not found', kb([[btn('👥 All users', 'usr:p:1'), btn('🏠 Home', 'home')]]))


def screen_duplicate(code, n):
    return _finalize(f'⚠️ {n} records share this name — fix in Winbox', kb([[btn('🏠 Home', 'home')]]))


def screen_error(msg, retry_data=None, retry_label='🔄 Try again'):
    row = [btn('🏠 Home', 'home')]
    if isinstance(retry_data, str) and retry_data and retry_data.isascii() and len(retry_data.encode('utf-8')) <= 64:
        row = [btn(retry_label, retry_data), btn('🏠 Home', 'home')]
    return _finalize(esc(msg), kb([row]))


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
    return _fresh('users', lambda: _router_call('/ip/hotspot/user', 'print', {'.proplist': 'name,disabled'}))


def hs_users_cached():
    return _cached('users', 30, lambda: _router_call('/ip/hotspot/user', 'print', {'.proplist': 'name,disabled'}))


def hs_active_fresh():
    return _fresh(None, lambda: _router_call('/ip/hotspot/active', 'print'))


def hs_user_fresh(code):
    return _fresh(None, lambda: _router_call('/ip/hotspot/user', 'print', None, queries={'name': code}))


def load_ctx(screen, parsed, refresh=False):
    parsed = parsed or {}
    ctx = {'users': None, 'active': None, 'rows': None, 'users_ts': None, 'active_ts': None, 'now_ts': _now_wall()}
    if screen == 'online':
        ctx['active'], ctx['active_ts'] = hs_active_fresh()
    elif screen in ('users', 'usr_pre'):
        ctx['users'], ctx['users_ts'] = (hs_users_fresh if refresh else hs_users_cached)()
    elif screen == 'detail':
        code = parsed.get('code', '')
        ctx['rows'], _ = hs_user_fresh(code)
        active_all, ctx['active_ts'] = hs_active_fresh()
        ctx['active'] = [r for r in active_all if r.get('user') == code]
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


def _ended(n):
    return f"{n} session ended" if n == 1 else f"{n} sessions ended"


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
            return finish('ok', f'✅ Disconnected — {_ended(kicked)}')

        if action == 'enable':
            if not to_bool(row.get('disabled')):
                return finish('ok', 'Already enabled')
            try:
                POOL.get_api().get_resource('/ip/hotspot/user').call('set', {'.id': row['id'], 'disabled': 'no'})
            except Exception:
                return finish('error', None)
            return finish('ok', '✅ Enabled')

        # disable / delete: kick all sessions first.
        kicked, failed = _kick_sessions(sessions)
        if failed:
            return failed_result(kicked)
        suffix = f' — {_ended(kicked)}' if kicked else ''
        if action == 'disable':
            if to_bool(row.get('disabled')):
                return finish('ok', 'Already disabled' + suffix)
            try:
                POOL.get_api().get_resource('/ip/hotspot/user').call('set', {'.id': row['id'], 'disabled': 'yes'})
            except Exception:
                return failed_result(kicked)
            return finish('ok', '✅ Disabled' + suffix)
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
            logger.warning("hs admin=%s action=%s target=%s outcome=%s", admin_id, 'delete', target, 'error')
            return screen_error('❌ Router not reachable', retry_data=f'del:{code}:{origin}')
        rows = ctx.get('rows') or []
        if not rows:
            logger.warning("hs admin=%s action=%s target=%s outcome=%s", admin_id, 'delete', target, 'refused')
            return screen_notfound(code)
        if len(rows) > 1:
            logger.warning("hs admin=%s action=%s target=%s outcome=%s", admin_id, 'delete', target, 'refused')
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
    ctx = {'rows': rows, 'active': active, 'now_ts': _now_wall()}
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
        return screen_error('❌ Router not reachable', retry_data=f'rf:u:{code}:{origin}', retry_label='🔄 Refresh')
    if status == 'changed':
        return screen_detail(ctx, code, origin, notice='⚠️ Changed since this screen — refreshed')
    if status == 'protected':
        return screen_detail(ctx, code, origin, notice=None)
    if status == 'not_found':
        return screen_notfound(code)
    if status == 'duplicate':
        return screen_duplicate(code, len(rows))
    return screen_error('❌ Router not reachable', retry_data=f'rf:u:{code}:{origin}', retry_label='🔄 Refresh')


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


def _retry_data(p):
    cmd = (p or {}).get('cmd')
    if cmd == 'act':
        return f"rf:act:p:{p['page']}"
    if cmd == 'usr':
        return f"rf:usr:p:{p['page']}"
    if cmd == 'usr_pre':
        return f"rf:usr:pre:{p['prefix']}:p:{p['page']}"
    if cmd == 'del':
        return f"del:{p['code']}:{p['origin']}"
    if cmd in ('detail', 'kick', 'dis', 'en', 'delyes'):
        return f"rf:u:{p['code']}:{p['origin']}"
    return None


def handle_callback(cq):
    cq = cq if isinstance(cq, dict) else {}
    cq_id = cq.get('id')
    p = parse_callback(cq.get('data'))
    if p is None:
        _answer_best_effort(cq_id, TOAST_MENU)
        return
    frm = cq.get('from')
    from_id = frm.get('id') if isinstance(frm, dict) else None
    if not is_admin_user(from_id):
        _answer_best_effort(cq_id, TOAST_ADMIN)
        return
    msg = cq.get('message')
    msg = msg if isinstance(msg, dict) else {}
    chat = msg.get('chat')
    chat = chat if isinstance(chat, dict) else {}
    if chat.get('type') != 'private' or chat.get('id') != from_id:
        _answer_best_effort(cq_id, TOAST_PRIVATE)
        return
    chat_id = chat.get('id')
    message_id = msg.get('message_id')
    _answer_best_effort(cq_id, 'Loading…')
    try:
        refresh = bool(p.get('refresh'))
        if refresh:
            invalidate_caches()
        cmd = p.get('cmd')
        if cmd == 'home':
            text, kb_ = screen_home()
        elif cmd == 'act':
            text, kb_ = screen_online(load_ctx('online', p), p['page'])
        elif cmd == 'usr':
            text, kb_ = screen_users(load_ctx('users', p, refresh=refresh), p['page'])
        elif cmd == 'usr_pre':
            text, kb_ = screen_users(load_ctx('usr_pre', p, refresh=refresh), p['page'], p['prefix'])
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
    except Exception as e:
        logger.warning('hs callback error=%s', type(e).__name__)
        try:
            _edit_or_send(chat_id, message_id, *screen_error('❌ Router not reachable', retry_data=_retry_data(p)))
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


def handle_home_entry(msg) -> None:
    chat_id, gate = _msg_gate(msg)
    if gate is not None:
        # /start admin gate in a private chat replies to the sender (private chat id == user id).
        if gate == TEXT_ADMIN and isinstance(msg, dict) and isinstance(msg.get('chat'), dict) \
                and msg['chat'].get('type') == 'private' and isinstance(msg.get('from'), dict) \
                and msg['from'].get('id') is not None:
            chat_id = msg['from'].get('id')
        send_screen(chat_id, gate, None)
    else:
        send_screen(chat_id, *screen_home())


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

    def _delete_prompt():
        if prompt_id is not None:
            try:
                delete_message(chat_id, prompt_id)
            except Exception as e:
                logger.warning('hs delete prompt error=%s', type(e).__name__)

    if PREFIX_RE.fullmatch(prefix) is None:
        _delete_prompt()
        send_screen(chat_id, *screen_search_invalid())
        return
    _delete_prompt()
    try:
        ctx = load_ctx('users', {})
        send_screen(chat_id, *screen_users(ctx, 1, prefix))
    except Exception as e:
        logger.warning('hs find error=%s', type(e).__name__)
        try:
            send_screen(chat_id, *screen_error('❌ Router not reachable', retry_data=f'rf:usr:pre:{prefix}:p:1'))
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
        if not text:
            return False
        if text == '/start':
            matched = True
            handle_home_entry(msg)
            return True
        if is_find_reply(msg):
            matched = True
            handle_find_reply(msg)
            return True
        frm = msg.get('from') if isinstance(msg.get('from'), dict) else {}
        from_id = frm.get('id')
        chat = msg.get('chat') if isinstance(msg.get('chat'), dict) else {}
        if is_admin_user(from_id) and chat.get('type') == 'private' and chat.get('id') == from_id:
            matched = True
            send_screen(chat.get('id'), *screen_home())
            return True
        return False
    except Exception as e:
        logger.warning('hs update error=%s', type(e).__name__)
        return matched
