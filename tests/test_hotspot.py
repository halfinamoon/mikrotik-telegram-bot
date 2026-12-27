import os, unittest, hotspot
from unittest.mock import patch
from routeros_api.exceptions import RouterOsApiCommunicationError, RouterOsApiConnectionError, RouterOsApiParsingError

class TestPure(unittest.TestCase):
    def test_to_bool_and_esc(self):
        for v in ('true', 'True', 'yes', 'YES'): self.assertTrue(hotspot.to_bool(v))
        for v in ('false', 'no', '', None, '0'): self.assertFalse(hotspot.to_bool(v))
        self.assertEqual(hotspot.esc('<b>&"'), '&lt;b&gt;&amp;"')

    def test_is_protected(self):
        self.assertTrue(hotspot.is_protected({'name': 'default-trial', 'profile': None, 'password': None}))
        self.assertTrue(hotspot.is_protected({'name': 'admin', 'profile': 'default', 'password': 'x'}))
        self.assertTrue(hotspot.is_protected({'name': 'ab3k9m', 'profile': 'p', 'password': 'x', 'dynamic': 'true'}))
        self.assertTrue(hotspot.is_protected({'name': 'ab3k9m', 'profile': '', 'password': 'x'}))
        self.assertTrue(hotspot.is_protected({'name': 'ab3k9m', 'profile': 'p', 'password': ''}))
        self.assertFalse(hotspot.is_protected({'name': 'ab3k9m', 'profile': 'p', 'password': 'x', 'dynamic': 'false'}))

    def test_fmt(self):
        self.assertEqual(hotspot.fmt_wib(0), '07:00')
        self.assertEqual(hotspot.fmt_uptime('1h2m3s'), '1h02m')
        self.assertEqual(hotspot.fmt_uptime('1w2d03h'), '1w2d')
        self.assertEqual(hotspot.fmt_uptime('3d4h5m'), '3d04h')
        self.assertEqual(hotspot.fmt_uptime('40m'), '40m')
        self.assertEqual(hotspot.fmt_uptime(''), '')
        self.assertEqual(hotspot.fmt_uptime(None), '')
        self.assertEqual(hotspot.fmt_uptime('weird'), 'weird')
        self.assertEqual(hotspot._uptime_seconds('1h2m3s'), 3723)
        self.assertEqual(hotspot._uptime_seconds('1w2d'), 9 * 86400)
        self.assertEqual(hotspot._uptime_seconds(None), 0)
        self.assertEqual(hotspot.fmt_mb(0), '0.0 MB')
        self.assertEqual(hotspot.fmt_mb(5 * 1024 * 1024), '5.0 MB')
        self.assertEqual(hotspot.fmt_mb(1024 ** 3), '1.0 GB')

    def test_literals(self):
        self.assertEqual(hotspot.FIND_PROMPT, '🔎 Search user\nType the name or the first letters, then send.\nExample: ab → matches abc123, ab9k2m')
        self.assertEqual(hotspot.FIND_MARKER, hotspot.FIND_PROMPT[:20])
        self.assertEqual(hotspot.FIND_PLACEHOLDER, 'Name starts with…')
        self.assertEqual((hotspot.TOAST_ADMIN, hotspot.TOAST_PRIVATE, hotspot.TOAST_MENU, hotspot.TEXT_ADMIN, hotspot.TEXT_PRIVATE),
                         ('Admin only', 'Private chat only', 'Menu changed — send /start', '🔒 Admin only', 'Open a private chat with the bot'))

class TestParse(unittest.TestCase):
    def test_shapes(self):
        pc = hotspot.parse_callback
        self.assertEqual(pc('home'), {'cmd': 'home'})
        self.assertEqual(pc('find'), {'cmd': 'find'})
        self.assertEqual(pc('act:p:2'), {'cmd': 'act', 'page': 2})
        self.assertEqual(pc('usr:p:1'), {'cmd': 'usr', 'page': 1})
        self.assertEqual(pc('usr:pre:ab:p:3'), {'cmd': 'usr_pre', 'prefix': 'ab', 'page': 3})
        self.assertEqual(pc('u:ab3k9m:h'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 'h'})
        self.assertEqual(pc('u:ab3k9m:u:2'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 'u:2'})
        self.assertEqual(pc('u:ab3k9m:a:1'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 'a:1'})
        self.assertEqual(pc('u:ab3k9m:s:ab:3'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 's:ab:3'})
        self.assertEqual(pc('kick:ab3k9m:s:ab:3'), {'cmd': 'kick', 'code': 'ab3k9m', 'origin': 's:ab:3'})
        self.assertEqual(pc('dis:ab3k9m:a:2'), {'cmd': 'dis', 'code': 'ab3k9m', 'origin': 'a:2'})
        self.assertEqual(pc('en:ab3k9m:h'), {'cmd': 'en', 'code': 'ab3k9m', 'origin': 'h'})
        self.assertEqual(pc('del:ab3k9m:u:5'), {'cmd': 'del', 'code': 'ab3k9m', 'origin': 'u:5'})
        self.assertEqual(pc('delyes:ab3k9m:*353B:u:2'), {'cmd': 'delyes', 'code': 'ab3k9m', 'id': '*353B', 'origin': 'u:2'})
        self.assertEqual(pc('rf:home'), {'cmd': 'home', 'refresh': True})
        self.assertEqual(pc('rf:act:p:2'), {'cmd': 'act', 'page': 2, 'refresh': True})
        self.assertEqual(pc('rf:usr:p:3'), {'cmd': 'usr', 'page': 3, 'refresh': True})
        self.assertEqual(pc('rf:usr:pre:ab:p:1'), {'cmd': 'usr_pre', 'prefix': 'ab', 'page': 1, 'refresh': True})
        self.assertEqual(pc('rf:u:ab3k9m:u:2'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 'u:2', 'refresh': True})

    def test_rejects(self):
        for bad in ['', 'nope', 'pkg', 'newmenu', 'rf:pkg', 'new:pk:4000-24Jam', 'new:go:4000-24Jam:1', 'new:go:4000-24Jam:1:m',
                    'usr:pkg:4000-24Jam:p:1', 'rf:usr:pkg:4000-24Jam:p:1', 'u:ab3k9m:k:4000-24Jam:12', 'kick:ab3k9m:k:x:1',
                    'usr:p:-5', 'usr:p:999999', 'usr:p:abc', 'usr:p:0', 'delyes:code:bad-id', 'delyes:code:*1',
                    'u:ab3k9m', 'u:ab3k9m:z:1', 'rf:kick:ab3k9m:h', 'rf:delyes:ab3k9m:*1:h', 'rf:find', 'rf:del:ab3k9m:h',
                    'x' * 65, 'u:AB3K9M:h', 'u:ab3k9m:a:999999', 'u:ab3k9m:s:has-dash:1', 'kick:ab3k9m',
                    'delyes:ab3k9m:353B:h', 'delyes:ab3k9m:*35G:h', 'usr:pre::p:1', 'usr:pre:ab:1', 'home:x']:
            self.assertIsNone(hotspot.parse_callback(bad), bad)
        for bad in (None, b'home', 123): self.assertIsNone(hotspot.parse_callback(bad))
        self.assertIsNotNone(hotspot.parse_callback('usr:p:99999'))       # 5-digit page parses; clamped later

    def test_edges_and_origin(self):
        pc = hotspot.parse_callback
        self.assertEqual(pc('usr:pre:AB:p:1'), {'cmd': 'usr_pre', 'prefix': 'ab', 'page': 1})
        self.assertEqual(pc('u:ab3k9m:s:AB:3'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 's:ab:3'})
        self.assertIsNone(pc('rf:rf:usr:p:1')); self.assertIsNone(pc('rf:')); self.assertIsNone(pc('rf'))
        long_ok = 'u:' + 'a' * 24 + ':s:' + 'b' * 24 + ':99999'
        self.assertEqual(len(long_ok.encode()), 59); self.assertIsNotNone(pc(long_ok))
        self.assertEqual(len(('rf:' + long_ok).encode()), 62); self.assertIsNotNone(pc('rf:' + long_ok))
        oc = hotspot.origin_to_callback
        self.assertEqual(oc('h'), 'home'); self.assertEqual(oc('a:2'), 'act:p:2'); self.assertEqual(oc('u:2'), 'usr:p:2')
        self.assertEqual(oc('s:ab:1'), 'usr:pre:ab:p:1'); self.assertEqual(oc('k:4000-24Jam:3'), 'home'); self.assertEqual(oc('junk'), 'home')

class TestKeys(unittest.TestCase):
    def test_btn_kb_page(self):
        self.assertEqual(hotspot.btn('📴 Offline', disabled=True), {'text': '📴 Offline', 'disabled': {}})
        self.assertEqual(hotspot.btn('⛔ Disable', 'dis:a:h'), {'text': '⛔ Disable', 'callback_data': 'dis:a:h'})
        self.assertEqual(hotspot.btn('🗑 Delete', 'del:a:h', style='danger'), {'text': '🗑 Delete', 'callback_data': 'del:a:h', 'style': 'danger'})
        self.assertEqual(hotspot.btn('x', 'a' * 64)['callback_data'], 'a' * 64)
        for bad in (lambda: hotspot.btn('x', 'a' * 65), lambda: hotspot.btn('x', 'y', style='red'), lambda: hotspot.btn('x', 'café'),
                    lambda: hotspot.kb([[hotspot.btn('x', 'a')] * 13])):
            with self.assertRaises(AssertionError): bad()
        self.assertEqual(hotspot.page_slice(list(range(23)), 3), ([20, 21, 22], 3, 3, 23))
        self.assertEqual(hotspot.page_slice(list(range(23)), 99), ([20, 21, 22], 3, 3, 23))
        self.assertEqual(hotspot.filter_users([{'name': 'abc123'}, {'name': 'xabc'}, {'name': 'AB9'}], 'ab'), [{'name': 'abc123'}])

class TestConfigure(unittest.TestCase):
    def test_configure_admin_cache(self):
        hotspot._cache['users'] = (0, 0, [])
        hotspot.invalidate_caches(); self.assertNotIn('users', hotspot._cache)
        hotspot.configure(None, '123:TEST', {7})
        self.assertEqual(hotspot.BOT_ID, 123)
        self.assertTrue(hotspot.is_admin_user(7)); self.assertFalse(hotspot.is_admin_user(8))
        for bad in ([], {}, None, '7'): self.assertFalse(hotspot.is_admin_user(bad))
        hotspot._cache['users'] = (0, 0, []); hotspot.configure(None, 'bad', set())
        self.assertEqual((hotspot.BOT_ID, hotspot._cache.get('users')), (0, None)); self.assertFalse(hotspot.is_admin_user(7))

def flat(k):
    return [b for row in k['inline_keyboard'] for b in row]

def users_ctx(n=12, ts=0):
    return {'users': [{'name': f'u{i:02d}', 'disabled': 'false'} for i in range(n)], 'users_ts': ts}

def active_ctx(ts=0):
    return {'active': [{'user': 'u00', 'address': '172.20.20.1', 'uptime': '5m'},
                       {'user': 'u00', 'address': '172.20.20.2', 'uptime': '1h02m'},
                       {'user': 'u01', 'address': '172.20.20.3', 'uptime': '40m'}], 'active_ts': ts}

class TestListScreens(unittest.TestCase):
    def test_home_and_prompt(self):
        t, k = hotspot.screen_home()
        self.assertEqual(t, '🤖 Hotspot Users')
        self.assertEqual([[b['text'] for b in r] for r in k['inline_keyboard']], [['🔎 Search user'], ['👥 All users'], ['🟢 Active now']])
        self.assertEqual([b['callback_data'] for b in flat(k)], ['find', 'usr:p:1', 'act:p:1'])
        t, k = hotspot.screen_find_prompt()
        self.assertEqual(t, hotspot.FIND_PROMPT); self.assertEqual(k, {'force_reply': True, 'input_field_placeholder': 'Name starts with…'})
        ti, ki = hotspot.screen_search_invalid()
        self.assertEqual(ti, 'Use letters and numbers only (max 24).'); self.assertEqual([b['callback_data'] for b in flat(ki)], ['home'])

    def test_users_all(self):
        ctx = users_ctx(); ctx['users'][11]['disabled'] = 'true'; ctx['users'].append({'name': 'x' * 25, 'disabled': 'false'})
        t, k = hotspot.screen_users(ctx, 1)
        self.assertEqual(t, '👥 All users — 13 users · Page 1 / 2\nNewest first · Updated 07:00 WIB')
        rows = k['inline_keyboard']
        self.assertEqual(rows[0], [{'text': '1. ' + 'x' * 25, 'disabled': {}}])           # name fails CODE_RE -> disabled
        self.assertEqual(rows[1], [{'text': '2. ⛔ u11', 'callback_data': 'u:u11:u:1'}])
        self.assertEqual(rows[2][0]['callback_data'], 'u:u10:u:1')
        self.assertEqual(rows[10], [{'text': '1 / 2', 'disabled': {}}, {'text': '▶', 'callback_data': 'usr:p:2'}, {'text': '⏭', 'callback_data': 'usr:p:2'}])
        self.assertEqual([b['callback_data'] for b in rows[11]], ['find', 'rf:usr:p:1', 'home'])
        t2, k2 = hotspot.screen_users(ctx, 2)
        self.assertIn('Page 2 / 2', t2)
        self.assertEqual((k2['inline_keyboard'][0][0]['text'], k2['inline_keyboard'][0][0]['callback_data']), ('11. u02', 'u:u02:u:2'))
        self.assertEqual([b['text'] for b in k2['inline_keyboard'][3]], ['⏮', '◀', '2 / 2'])
        self.assertEqual([b['text'] for b in k2['inline_keyboard'][4]], ['🔎 Search', '🔄 Refresh', '🏠 Home'])
        t0, k0 = hotspot.screen_users({'users': [], 'users_ts': 0}, 1)
        self.assertEqual(t0, '👥 No users yet.'); self.assertEqual([b['callback_data'] for b in flat(k0)], ['rf:usr:p:1', 'home'])
        self.assertIn('1,234 users · Page 1 / 124', hotspot.screen_users(users_ctx(1234), 1)[0])

    def test_users_search(self):
        ctx = users_ctx()
        ctx['users'] += [{'name': 'ab1', 'disabled': 'false'}, {'name': 'ab2', 'disabled': 'true'}, {'name': 'zz9', 'disabled': 'false'}]
        t, k = hotspot.screen_users(ctx, 1, 'ab')
        self.assertEqual(t, '🔎 "ab" — 2 users · Page 1 / 1\nUpdated 07:00 WIB')
        rows = k['inline_keyboard']
        self.assertEqual((rows[0][0]['text'], rows[0][0]['callback_data']), ('1. ⛔ ab2', 'u:ab2:s:ab:1'))
        self.assertEqual((rows[1][0]['text'], rows[1][0]['callback_data']), ('2. ab1', 'u:ab1:s:ab:1'))
        self.assertEqual([b['callback_data'] for b in rows[-1]], ['find', 'rf:usr:pre:ab:p:1', 'home'])
        tn, kn = hotspot.screen_users(ctx, 1, 'qq')
        self.assertEqual(tn, '🔎 No users starting "qq".'); self.assertEqual([b['callback_data'] for b in flat(kn)], ['find', 'usr:p:1', 'home'])

    def test_online(self):
        t, k = hotspot.screen_online(active_ctx(), 1)
        self.assertEqual(t, '🟢 Active now — 3 online · Page 1 / 1\nUpdated 07:00 WIB')
        rows = k['inline_keyboard']
        self.assertEqual((rows[0][0]['text'], rows[0][0]['callback_data']), ('1. u00 - (5m)', 'u:u00:a:1'))
        self.assertEqual(rows[1][0]['text'], '2. u00 - (1h02m)')                       # second session, same name
        self.assertEqual((rows[2][0]['text'], rows[2][0]['callback_data']), ('3. u01 - (40m)', 'u:u01:a:1'))
        self.assertEqual([b['callback_data'] for b in rows[3]], ['find', 'rf:act:p:1', 'home'])
        odd = {'active': [{'user': 'u00', 'address': '1.1.1.1', 'uptime': '5m'}, {'user': 'BAD NAME', 'address': '2.2.2.2', 'uptime': '1h02m'},
                          {'user': 'u02', 'address': '3.3.3.3', 'uptime': ''}], 'active_ts': 0}
        _, ko = hotspot.screen_online(odd, 1)
        self.assertEqual(ko['inline_keyboard'][0], [{'text': '1. BAD NAME - (1h02m)', 'disabled': {}}])
        self.assertEqual(ko['inline_keyboard'][2][0]['text'], '3. u02 - (—)')
        t0, k0 = hotspot.screen_online({'active': [], 'active_ts': 0}, 1)
        self.assertEqual(t0, '🟢 No one is online right now.'); self.assertEqual([b['callback_data'] for b in flat(k0)], ['rf:act:p:1', 'home'])

    def test_finalize_guard(self):
        t, k = hotspot._finalize('x' * 5000, {'inline_keyboard': []})
        self.assertEqual(t, '⚠️ Screen too long — open a smaller list.'); self.assertEqual([b['callback_data'] for b in flat(k)], ['home'])

ROW = {'name': 'ab3k9m', 'password': 'ab3k9m', 'profile': '4000-24Jam', 'comment': 'vc-tg-27.12.26',
       'disabled': 'false', 'dynamic': 'false', 'id': '*353B', 'uptime': '5h40m03s', 'bytes-in': '629145600', 'bytes-out': '629145600'}

def detail_ctx(row=None, sessions=()):
    return {'rows': [dict(row or ROW)], 'active': list(sessions)}

def sess(addr, uptime, sid='*A1'):
    return {'id': sid, 'user': ROW['name'], 'address': addr, 'uptime': uptime}

class TestDetailScreens(unittest.TestCase):
    def test_detail_online_multi(self):
        t, k = hotspot.screen_detail(detail_ctx(sessions=[sess('172.20.20.9', '40m', '*A1'), sess('172.20.20.5', '2h15m03s', '*A2')]), 'ab3k9m', 'u:2')
        lines = t.split('\n')
        self.assertEqual(lines, ['👤 ab3k9m', '', '🔑 Password: <code>ab3k9m</code>', '📦 Package: 4000-24Jam', '📶 Status: 🟢 Online · 2 sessions',
                                 '⏱️ Current Uptime: 2h15m', '📈 Total Uptime: 5h40m', '🌐 Sessions:', '   • 172.20.20.5 — 2h15m',
                                 '   • 172.20.20.9 — 40m', '📊 Used: 1.2 GB', '💬 Comment: vc-tg-27.12.26'])
        self.assertNotIn('Updated', t)
        self.assertEqual([b['text'] for b in flat(k)], ['📴 Deactivate', '⛔ Disable', '🗑 Delete', '⬅ Back', '🔄 Refresh', '🏠 Home'])
        self.assertEqual(k['inline_keyboard'][0][0], {'text': '📴 Deactivate', 'callback_data': 'kick:ab3k9m:u:2'})
        self.assertEqual([b['callback_data'] for b in k['inline_keyboard'][3]], ['usr:p:2', 'rf:u:ab3k9m:u:2', 'home'])

    def test_detail_single_offline_disabled_notice(self):
        t, k = hotspot.screen_detail(detail_ctx(sessions=[sess('172.20.20.5', '2h15m')]), 'ab3k9m', 'h')
        self.assertIn('📶 Status: 🟢 Online\n⏱️ Current Uptime: 2h15m\n📈 Total Uptime: 5h40m\n🌐 IP: 172.20.20.5\n📊 Used: 1.2 GB', t)
        self.assertNotIn('Sessions:', t)
        t2, k2 = hotspot.screen_detail(detail_ctx(), 'ab3k9m', 'h', notice='✅ Disabled — 1 session ended')
        self.assertIn('👤 ab3k9m\n✅ Disabled — 1 session ended\n\n🔑 Password:', t2)
        self.assertNotIn('Current Uptime', t2); self.assertNotIn('🌐', t2)
        self.assertEqual(k2['inline_keyboard'][0], [{'text': '📴 Offline', 'disabled': {}}])
        self.assertEqual(k2['inline_keyboard'][1], [{'text': '⛔ Disable', 'callback_data': 'dis:ab3k9m:h'}])
        self.assertEqual(k2['inline_keyboard'][2], [{'text': '🗑 Delete', 'callback_data': 'del:ab3k9m:h', 'style': 'danger'}])
        t3, k3 = hotspot.screen_detail(detail_ctx({**ROW, 'disabled': 'true'}), 'ab3k9m', 'h')
        self.assertIn('📶 Status: ⛔ Disabled · ⚪ Offline', t3)
        self.assertEqual(k3['inline_keyboard'][1], [{'text': '✅ Enable', 'callback_data': 'en:ab3k9m:h', 'style': 'success'}])
        self.assertEqual(k3['inline_keyboard'][3][1], {'text': '🔄 Refresh', 'callback_data': 'rf:u:ab3k9m:h'})

    def test_detail_protected_and_missing_values(self):
        prot = {'name': 'default-trial', 'password': None, 'profile': None, 'comment': 'counters', 'disabled': 'false', 'dynamic': 'false', 'id': '*1'}
        t, k = hotspot.screen_detail(detail_ctx(prot), 'default-trial', 'h', notice='ignored')
        self.assertEqual(t, '👤 default-trial\n🛡️ Built-in router account — read-only')
        self.assertEqual([b['text'] for b in flat(k)], ['⬅ Back', '🔄 Refresh', '🏠 Home'])
        t2, k2 = hotspot.screen_detail(detail_ctx({**ROW, 'dynamic': 'true'}), 'ab3k9m', 'h')
        self.assertEqual(t2, '👤 ab3k9m\n🛡️ Protected account — read-only')
        self.assertFalse(any(b.get('callback_data', '').split(':')[0] in ('kick', 'dis', 'en', 'del') for b in flat(k2)))
        t3, _ = hotspot.screen_detail(detail_ctx({**ROW, 'comment': '', 'uptime': '', 'bytes-in': '', 'bytes-out': 'x'}), 'ab3k9m', 'h')
        self.assertIn('📈 Total Uptime: —', t3); self.assertIn('📊 Used: 0.0 MB', t3); self.assertIn('💬 Comment: —', t3)
        self.assertEqual(hotspot.screen_detail(detail_ctx({**ROW, 'password': ''}), 'ab3k9m', 'h')[0], '👤 ab3k9m\n🛡️ Protected account — read-only')

    def test_detail_escaping(self):
        row = {**ROW, 'password': '<b>&p', 'profile': '<i>p', 'comment': '</code><b>&"' + 'x' * 300}
        t, _ = hotspot.screen_detail(detail_ctx(row, sessions=[sess('<x>', '5m')]), 'ab3k9m', 'h')
        self.assertIn('🔑 Password: <code>&lt;b&gt;&amp;p</code>', t)
        self.assertIn('📦 Package: &lt;i&gt;p', t); self.assertIn('🌐 IP: &lt;x&gt;', t)
        self.assertIn('&lt;/code&gt;&lt;b&gt;&amp;"', t); self.assertNotIn('<b>', t); self.assertNotIn('x' * 121, t)

    def test_confirm(self):
        t, k = hotspot.screen_confirm(detail_ctx(sessions=[sess('1.1.1.1', '5m')]), 'ab3k9m', 'u:2')
        self.assertEqual(t, '⚠️ Delete ab3k9m?\nThis cannot be undone.\n\n🔑 Password: ab3k9m\n📦 Package: 4000-24Jam\n📶 Status: 🟢 Online · 1 session')
        self.assertEqual(flat(k), [{'text': '❌ Cancel', 'callback_data': 'u:ab3k9m:u:2'},
                                    {'text': '🗑 Yes, delete', 'callback_data': 'delyes:ab3k9m:*353B:u:2', 'style': 'danger'}])
        long_row = {**ROW, 'name': 'a' * 24, 'id': '*ABCDEF12'}
        _, k2 = hotspot.screen_confirm(detail_ctx(long_row), 'a' * 24, 's:' + 'p' * 24 + ':12345')
        self.assertIn('delyes:' + 'a' * 24 + ':*ABCDEF12:h', [b.get('callback_data') for b in flat(k2)])
        self.assertEqual(k2['inline_keyboard'][0][0]['callback_data'], 'u:' + 'a' * 24 + ':s:' + 'p' * 24 + ':12345')
        _, k3 = hotspot.screen_confirm(detail_ctx({**long_row, 'id': '*' + 'A' * 34}), 'a' * 24, 'h')
        self.assertEqual(k3['inline_keyboard'][0][1], {'text': '🗑 Yes, delete', 'disabled': {}})

    def test_detail_mismatched_row_never_substituted(self):
        other = {**ROW, 'name': 'other', 'password': 'otherpw', 'profile': 'otherpkg', 'id': '*9999'}
        ctx = {'rows': [other], 'active': []}
        t, k = hotspot.screen_detail(ctx, 'ab3k9m', 'h')
        self.assertEqual(t, '👤 ab3k9m\n🛡️ Protected account — read-only')
        self.assertNotIn('otherpw', t); self.assertNotIn('otherpkg', t)
        self.assertFalse(any(b.get('callback_data', '').split(':')[0] in ('kick', 'dis', 'en', 'del') for b in flat(k)))
        tc, kc = hotspot.screen_confirm(ctx, 'ab3k9m', 'h')
        self.assertNotIn('otherpw', tc); self.assertNotIn('*9999', tc)
        self.assertEqual(kc['inline_keyboard'][0][1], {'text': '🗑 Yes, delete', 'disabled': {}})

    def test_edge_screens(self):
        self.assertEqual(hotspot.screen_deleted('abc'), ('🗑 Deleted abc', hotspot.kb([[{'text': '👥 All users', 'callback_data': 'usr:p:1'}, {'text': '🏠 Home', 'callback_data': 'home'}]])))
        self.assertEqual(hotspot.screen_notfound('abc')[0], 'User abc not found')
        self.assertEqual([b['callback_data'] for b in flat(hotspot.screen_notfound('abc')[1])], ['usr:p:1', 'home'])
        td, kd = hotspot.screen_duplicate('abc', 2)
        self.assertEqual(td, '⚠️ 2 records share this name — fix in Winbox'); self.assertEqual([b['callback_data'] for b in flat(kd)], ['home'])
        te, ke = hotspot.screen_error('❌ Router not reachable', retry_data='rf:usr:p:2')
        self.assertEqual(flat(ke), [{'text': '🔄 Try again', 'callback_data': 'rf:usr:p:2'}, {'text': '🏠 Home', 'callback_data': 'home'}])
        self.assertEqual(hotspot.screen_error('boom', retry_data='x' * 65, retry_label='🔄 Refresh')[1]['inline_keyboard'][0], [{'text': '🏠 Home', 'callback_data': 'home'}])
        self.assertEqual(hotspot.screen_error('a<b', retry_data='del:ab3k9m:h')[0], 'a&lt;b')

class FakeRes:
    def __init__(self, api, path): self.api = api; self.path = path
    def call(self, command, arguments=None, queries=None): return self.api.handle(self.path, command, arguments, queries)

class FakePool:
    def __init__(self, api): self.api = api
    def get_api(self): return self.api

class FakeApi:
    def __init__(self, users=None, active=None):
        self.users = list(users or []); self.active = list(active or [])
        self.calls = []; self.fail = None; self.set_hook = None; self.remove_hook = None; self._counts = {'set': 0, 'remove': 0}
    def get_resource(self, path): return FakeRes(self, path)
    def _rows_for(self, path):
        if path.endswith('/user'): return self.users
        if path.endswith('/active'): return self.active
        return []
    def handle(self, path, command, arguments, queries=None):
        self.calls.append((path, command, arguments, queries))
        if self.fail is not None: self.fail(path, command, arguments, queries)
        if command in ('set', 'remove'):
            self._counts[command] += 1
            hook = getattr(self, f'{command}_hook')
            if hook is not None: hook(self._counts[command])
        rows = self._rows_for(path)
        if command == 'print':
            if queries:
                matched = [dict(r) for r in rows if all(r.get(k) == v for k, v in queries.items())]
                if not matched: raise RouterOsApiParsingError('Malformed sentence', [b'!empty'])
                return matched
            return [dict(r) for r in rows]
        if command == 'set':
            target = (arguments or {}).get('.id', (arguments or {}).get('id'))
            for row in rows:
                if row.get('id') == target:
                    for k, v in (arguments or {}).items():
                        if k in ('.id', 'id'): continue
                        row[k] = {'yes': 'true', 'no': 'false'}.get(str(v).lower(), v) if k == 'disabled' else v
                    return []
            raise RouterOsApiCommunicationError('Error "no such item" executing command set', b'no such item')
        if command == 'remove':
            target = (arguments or {}).get('.id', (arguments or {}).get('id'))
            for i, row in enumerate(rows):
                if row.get('id') == target:
                    del rows[i]; return []
            raise RouterOsApiCommunicationError('Error "no such item" executing command remove', b'no such item')
        return []

class TestRouter(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[dict(ROW)], active=[])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})

    def test_empty_vs_real_errors(self):
        self.assertEqual(hotspot.hs_user_fresh('nope')[0], [])                       # !empty -> []
        self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiConnectionError('x'))
        with self.assertRaises(hotspot.RouterError) as cm: hotspot.hs_active_fresh()
        self.assertEqual(cm.exception.kind, 'transport')
        self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiParsingError('bad', [b'boom']))
        with self.assertRaises(hotspot.RouterError) as cm2: hotspot.hs_active_fresh()
        self.assertEqual(cm2.exception.kind, 'other')
        hotspot.configure(None, '123:TEST', {7})
        with self.assertRaises(hotspot.RouterError): hotspot.hs_users_cached()

    def test_cache_ttl_refresh_proplist(self):
        clock = [1000.0]
        with patch.object(hotspot, '_now_mono', lambda: clock[0]), patch.object(hotspot, '_now_wall', lambda: 500.0):
            rows, ts = hotspot.hs_users_cached(); self.assertEqual((len(rows), ts), (1, 500.0))
            self.assertEqual(self.api.calls[-1][2], {'.proplist': 'name,disabled'})
            n = len(self.api.calls)
            hotspot.hs_users_cached(); self.assertEqual(len(self.api.calls), n)       # cached
            clock[0] += 31
            hotspot.hs_users_cached(); self.assertGreater(len(self.api.calls), n)    # expired
            n2 = len(self.api.calls)
            hotspot.hs_users_cached(); hotspot.load_ctx('users', {}, refresh=True)
            self.assertEqual(len(self.api.calls), n2 + 1)                             # rf bypasses
            n3 = len(self.api.calls); hotspot.invalidate_caches(); hotspot.hs_users_cached()
            self.assertEqual(len(self.api.calls), n3 + 1)

    def test_load_ctx_home_zero_calls_and_detail(self):
        self.assertEqual(hotspot.load_ctx('home', {})['users'], None)
        self.assertEqual(self.api.calls, [])                                          # Home: zero router calls
        self.api.active = [{'id': '*A1', 'user': 'ab3k9m', 'address': '1.1.1.1', 'uptime': '5m'},
                           {'id': '*A2', 'user': 'other', 'address': '2.2.2.2', 'uptime': '1m'}]
        self.api.calls.clear()
        ctx = hotspot.load_ctx('detail', {'code': 'ab3k9m'})
        self.assertEqual(ctx['rows'][0]['name'], 'ab3k9m'); self.assertEqual([s['id'] for s in ctx['active']], ['*A1'])
        self.assertEqual([c for c in self.api.calls if c[0].endswith('/user')], [('/ip/hotspot/user', 'print', None, {'name': 'ab3k9m'})])
        ctx = hotspot.load_ctx('online', {})
        self.assertEqual(len(ctx['active']), 2); self.assertIsNotNone(ctx['active_ts'])
        self.assertEqual(len(hotspot.load_ctx('usr_pre', {'prefix': 'ab'})['users']), 1)

class TestActions(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[dict(ROW)], active=[{'id': '*A1', 'user': 'ab3k9m', 'address': '172.20.20.9', 'uptime': '5m'},
                                                       {'id': '*A2', 'user': 'ab3k9m', 'address': '172.20.20.10', 'uptime': '1m'}])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})
        self.cq = {'id': 'q', 'from': {'id': 7}, 'message': {'message_id': 1, 'chat': {'id': 7, 'type': 'private'}}}

    def test_kick_and_disable_enable_notices(self):
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'kick')
        self.assertEqual((st, banner, active), ('ok', '✅ Disconnected — 2 sessions ended', []))
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'kick')[:2], ('ok', 'Not online'))
        self.api.active = [{'id': '*A3', 'user': 'ab3k9m', 'address': '1.1.1.1', 'uptime': '1m'}]
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'kick')[1], '✅ Disconnected — 1 session ended')
        self.api.active = [{'id': '*A4', 'user': 'ab3k9m', 'address': '1.1.1.1', 'uptime': '1m'},
                           {'id': '*A5', 'user': 'ab3k9m', 'address': '2.2.2.2', 'uptime': '1m'}]
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'disable')
        self.assertEqual((st, banner, rows[0]['disabled'], active), ('ok', '✅ Disabled — 2 sessions ended', 'true', []))
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'disable')[:2], ('ok', 'Already disabled'))
        self.api.active = [{'id': '*A6', 'user': 'ab3k9m', 'address': '1.1.1.1', 'uptime': '1m'}]
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'disable')[:2], ('ok', 'Already disabled — 1 session ended'))
        self.api.active = [{'id': '*A7', 'user': 'ab3k9m', 'address': '1.1.1.1', 'uptime': '1m'}]
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'enable')
        self.assertEqual((st, banner, rows[0]['disabled'], len(active)), ('ok', '✅ Enabled', 'false', 1))   # enable never kicks
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'enable')[:2], ('ok', 'Already enabled'))
        self.api.active = []; self.api.users[0]['disabled'] = 'false'
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'disable')[:2], ('ok', '✅ Disabled'))

    def test_refusals_before_any_write(self):
        self.api.users.append({'name': 'admin', 'password': 'x', 'profile': 'default', 'comment': '', 'disabled': 'false', 'dynamic': 'false', 'id': '*9'})
        self.api.active.append({'id': '*A9', 'user': 'admin', 'address': '2.2.2.2', 'uptime': '1m'})
        st, _, _, active = hotspot.hs_apply_action('admin', 'kick')
        self.assertEqual((st, len(active)), ('protected', 1))
        self.assertEqual(hotspot.hs_apply_action('admin', 'delete', expect_id='*9')[0], 'protected')
        self.api.users.append({**ROW, 'id': '*353C'})
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'disable')[0], 'duplicate')
        self.api.users.pop()
        st, _, _, _ = hotspot.hs_apply_action('ab3k9m', 'delete', expect_id='*OLD')
        self.assertEqual(st, 'changed')
        self.assertTrue(any(u['name'] == 'ab3k9m' for u in self.api.users))
        self.assertEqual([c for c in self.api.calls if c[1] in ('set', 'remove')], [])        # zero writes on refusals

    def test_vanish_trap_partial_error_delete(self):
        def vanish(n):
            if n == 1:
                self.api.active = [a for a in self.api.active if a['id'] != '*A1']
                raise RouterOsApiCommunicationError('Error "no such item" executing command remove', b'no such item')
        self.api.remove_hook = vanish
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'kick')[:2], ('ok', '✅ Disconnected — 2 sessions ended'))
        self.api.remove_hook = None
        self.api.users[0]['disabled'] = 'false'
        self.api.active = [{'id': '*A8', 'user': 'ab3k9m', 'address': '1.1.1.1', 'uptime': '1m'}, {'id': '*A9', 'user': 'ab3k9m', 'address': '2.2.2.2', 'uptime': '1m'}]
        self.api.set_hook = lambda n: (_ for _ in ()).throw(RouterOsApiCommunicationError('trap', b'failure')) if n == 1 else None
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'disable')                 # kick ok, set fails -> partial
        self.assertEqual((st, banner, rows[0]['disabled'], active), ('partial', '⚠️ Partly applied — showing current state', 'false', []))
        self.api.set_hook = None; self.api.users[0]['disabled'] = 'true'
        self.api.active = [{'id': '*B1', 'user': 'ab3k9m', 'address': '3.3.3.3', 'uptime': '1m'}]
        self.api.set_hook = lambda n: (_ for _ in ()).throw(RouterOsApiCommunicationError('trap', b'failure'))
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'enable')                  # fails before any mutation -> error
        self.assertEqual((st, len(active)), ('error', 1))
        self.api.set_hook = None; self.api.users[0]['disabled'] = 'false'
        st, banner, rows, _ = hotspot.hs_apply_action('ab3k9m', 'delete', expect_id='*353B')
        self.assertEqual((st, banner, rows), ('ok', None, []))

    def test_run_action_notices_and_audit_outcomes(self):
        with self.assertLogs(hotspot.logger, level='WARNING') as cm:
            t, _ = hotspot.run_action(self.cq, hotspot.parse_callback('kick:ab3k9m:h'))
            self.assertTrue(t.startswith('👤 ab3k9m\n✅ Disconnected — 2 sessions ended\n\n'))
            self.assertIn('action=kick target=ab…m outcome=ok', cm.output[-1])
            t, _ = hotspot.run_action(self.cq, hotspot.parse_callback('kick:ab3k9m:h'))
            self.assertTrue(t.startswith('👤 ab3k9m\nNot online\n\n')); self.assertIn('outcome=refused', cm.output[-1])
            t, _ = hotspot.run_action(self.cq, hotspot.parse_callback('dis:ab3k9m:h'))
            self.assertTrue(t.startswith('👤 ab3k9m\n✅ Disabled\n\n')); self.assertIn('outcome=ok', cm.output[-1])
            t, _ = hotspot.run_action(self.cq, hotspot.parse_callback('dis:ab3k9m:h'))
            self.assertTrue(t.startswith('👤 ab3k9m\nAlready disabled\n\n')); self.assertIn('outcome=refused', cm.output[-1])
            t, _ = hotspot.run_action(self.cq, hotspot.parse_callback('en:ab3k9m:h'))
            self.assertTrue(t.startswith('👤 ab3k9m\n✅ Enabled\n\n')); self.assertIn('outcome=ok', cm.output[-1])
            t, _ = hotspot.run_action(self.cq, hotspot.parse_callback('en:ab3k9m:h'))
            self.assertTrue(t.startswith('👤 ab3k9m\nAlready enabled\n\n')); self.assertIn('outcome=refused', cm.output[-1])

    def test_run_action_screens_audit_and_error_retry(self):
        self.api.users.append({'name': 'admin', 'password': 'x', 'profile': 'default', 'comment': '', 'disabled': 'false', 'dynamic': 'false', 'id': '*9'})
        with self.assertLogs(hotspot.logger, level='WARNING') as cm:
            t, k = hotspot.run_action(self.cq, hotspot.parse_callback('del:ab3k9m:u:2'))
            self.assertIn('⚠️ Delete ab3k9m?', t); self.assertIn('delyes:ab3k9m:*353B:u:2', str(k))
            tp, _ = hotspot.run_action(self.cq, hotspot.parse_callback('del:admin:h'))
            self.assertEqual(tp, '👤 admin\n🛡️ Built-in router account — read-only')
            self.assertIn('action=delete target=ad…n outcome=refused', cm.output[-1])
            ts, _ = hotspot.run_action(self.cq, hotspot.parse_callback('delyes:ab3k9m:*DEAD:u:2'))
            self.assertIn('⚠️ Changed since this screen — refreshed', ts); self.assertIn('outcome=refused', cm.output[-1])
            t2, k2 = hotspot.run_action(self.cq, hotspot.parse_callback('delyes:ab3k9m:*353B:u:2'))
            self.assertEqual(t2, '🗑 Deleted ab3k9m'); self.assertIn('usr:p:1', str(k2))
            self.assertIn('action=delete target=ab…m outcome=ok', cm.output[-1])
            t3, _ = hotspot.run_action(self.cq, hotspot.parse_callback('kick:ab3k9m:h'))
            self.assertEqual(t3, 'User ab3k9m not found'); self.assertIn('outcome=refused', cm.output[-1])
            t4, _ = hotspot.run_action(self.cq, hotspot.parse_callback('kick:admin:h'))
            self.assertEqual(t4, '👤 admin\n🛡️ Built-in router account — read-only'); self.assertIn('outcome=refused', cm.output[-1])
        self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiConnectionError('x'))
        with self.assertLogs(hotspot.logger, level='WARNING') as cm2:
            te, ke = hotspot.run_action(self.cq, hotspot.parse_callback('delyes:ab3k9m:*353B:s:ab:2'))
            self.assertEqual(te, '❌ Router not reachable')
            self.assertEqual(flat(ke), [{'text': '🔄 Refresh', 'callback_data': 'rf:u:ab3k9m:s:ab:2'}, {'text': '🏠 Home', 'callback_data': 'home'}])
            self.assertIn('outcome=error', cm2.output[-1])

    def test_run_action_del_open_paths_audit_refusals_and_error(self):
        with self.assertLogs(hotspot.logger, level='WARNING') as cm:
            t, _ = hotspot.run_action(self.cq, hotspot.parse_callback('del:nope:h'))
            self.assertEqual(t, 'User nope not found')
            self.assertIn('action=delete target=no…e outcome=refused', cm.output[-1])
            self.api.users.append({**ROW, 'id': '*353C'})
            t, _ = hotspot.run_action(self.cq, hotspot.parse_callback('del:ab3k9m:h'))
            self.assertIn('2 records share this name', t)
            self.assertIn('action=delete target=ab…m outcome=refused', cm.output[-1])
            self.api.users.pop()
            self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiConnectionError('x'))
            t, k = hotspot.run_action(self.cq, hotspot.parse_callback('del:ab3k9m:h'))
            self.assertEqual(t, '❌ Router not reachable')
            self.assertEqual(flat(k), [{'text': '🔄 Try again', 'callback_data': 'del:ab3k9m:h'}, {'text': '🏠 Home', 'callback_data': 'home'}])
            self.assertIn('action=delete target=ab…m outcome=error', cm.output[-1])
        self.assertEqual([c for c in self.api.calls if c[1] in ('set', 'remove')], [])

class TestTransport(unittest.TestCase):
    def test_tg_error_paths_and_no_raise(self):
        import requests
        hotspot.configure(None, '123:TEST', {7})
        with patch('hotspot.requests.post', side_effect=requests.ConnectionError('https://api.telegram.org/bot123:TEST/secret')):
            self.assertEqual(hotspot.tg('editMessageText', {}, 10), {'ok': False, 'description': 'ConnectionError'})
        class Resp:
            status_code = 400
            def json(self): return {'ok': False, 'description': 'Bad Request: message is not modified'}
        with patch('hotspot.requests.post', return_value=Resp()):
            self.assertEqual(hotspot.edit_message(1, 2, 't', None)['description'], 'Bad Request: message is not modified')

    def test_payload_shapes_limits_and_edit_fallback(self):
        seen = []
        def fake_post(url, json=None, timeout=None):
            seen.append((url, json, timeout)); return type('R', (), {'status_code': 200, 'json': lambda s: {'ok': True}})()
        with patch('hotspot.requests.post', fake_post):
            hotspot.answer_callback('q1', 'x' * 500)
            hotspot.edit_message(5, 6, 'hi', {'inline_keyboard': []})
            hotspot.delete_message(5, 6)
            hotspot._edit_or_send(5, 6, 'new screen', {'inline_keyboard': []})
        self.assertTrue(seen[0][0].endswith('/answerCallbackQuery')); self.assertEqual(len(seen[0][1]['text']), 200)
        self.assertEqual(seen[1][0].split('/')[-1], 'editMessageText'); self.assertEqual(seen[1][1]['parse_mode'], 'HTML'); self.assertEqual(seen[1][2], 10)
        self.assertEqual(seen[2][0].split('/')[-1], 'deleteMessage'); self.assertEqual(seen[2][2], 5)
        self.assertEqual(seen[3][0].split('/')[-1], 'editMessageText')
        sent = []
        with patch.object(hotspot, 'edit_message', lambda *a, **k: {'ok': False, 'description': 'Bad Request: message to edit not found'}), \
             patch.object(hotspot, 'send_screen', lambda c, t, rm=None: sent.append(t) or {'ok': True}):
            hotspot._edit_or_send(5, 6, 'fallback', None)
        self.assertEqual(sent, ['fallback'])
        with patch.object(hotspot, 'edit_message', lambda *a, **k: {'ok': False, 'description': 'Bad Request: message is not modified'}), \
             patch.object(hotspot, 'send_screen', lambda *a, **k: (_ for _ in ()).throw(AssertionError('must not send'))):
            hotspot._edit_or_send(5, 6, 'same', None)
        with patch.object(hotspot, 'answer_callback', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('x'))):
            hotspot._answer_best_effort('q', 't')                                        # never raises

class TestCallbackRouter(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[dict(ROW)], active=[])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})
        self.marks = []
        self.cq = {'id': 'q1', 'data': 'home', 'from': {'id': 7}, 'message': {'message_id': 5, 'chat': {'id': 7, 'type': 'private'}}}
        for name, fn in (('answer_callback', lambda qid, text=None: self.marks.append(('answer', text)) or {'ok': True}),
                         ('edit_message', lambda c, m, t, k=None: self.marks.append(('edit', t)) or {'ok': True}),
                         ('send_screen', lambda c, t, rm=None: self.marks.append(('send', t)) or {'ok': True})):
            p = patch.object(hotspot, name, fn); p.start(); self.addCleanup(p.stop)

    def test_answer_once_before_any_router_call(self):
        order = []; orig = self.api.handle
        self.api.handle = lambda *a, **k: (order.append('router'), orig(*a, **k))[1]
        self.cq['data'] = 'usr:p:1'
        with patch.object(hotspot, 'answer_callback', lambda qid, text=None: (order.append('answer'), {'ok': True})[1]), \
             patch.object(hotspot, 'edit_message', lambda c, m, t, k=None: (order.append('edit'), {'ok': True})[1]):
            hotspot.handle_callback(self.cq)
        self.assertEqual(order[0], 'answer'); self.assertEqual(order.count('answer'), 1)
        self.assertLess(order.index('answer'), order.index('router')); self.assertIn('edit', order)

    def test_gates_and_toasts(self):
        hotspot.handle_callback({**self.cq, 'from': {'id': 8}}); self.assertEqual(self.marks, [('answer', 'Admin only')])
        self.marks.clear(); hotspot.handle_callback({**self.cq, 'message': {'message_id': 5, 'chat': {'id': -100, 'type': 'group'}}})
        self.assertEqual(self.marks, [('answer', 'Private chat only')])
        self.marks.clear(); hotspot.handle_callback({**self.cq, 'from': {'id': []}})
        self.assertEqual(self.marks, [('answer', 'Admin only')]); self.assertEqual(self.api.calls, [])
        self.marks.clear(); hotspot.handle_callback({**self.cq, 'message': None}); self.assertEqual(self.marks, [('answer', 'Private chat only')])
        for bad in ('bogus', 'pkg', 'newmenu', 'new:go:4000-24Jam:1', 'usr:pkg:4000-24Jam:p:1', 'u:ab3k9m:k:4000-24Jam:1', 'rf:pkg', 'x' * 65):
            self.marks.clear(); hotspot.handle_callback({**self.cq, 'data': bad})
            self.assertEqual(self.marks, [('answer', 'Menu changed — send /start')], bad)
        self.assertEqual(self.api.calls, [])

    def test_router_error_retry_is_readonly(self):
        self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiConnectionError('x'))
        for data, retry in (('usr:p:2', 'rf:usr:p:2'), ('act:p:1', 'rf:act:p:1'), ('u:ab3k9m:u:2', 'rf:u:ab3k9m:u:2'), ('del:ab3k9m:s:ab:2', 'del:ab3k9m:s:ab:2')):
            self.marks.clear(); self.cq['data'] = data
            with patch.object(hotspot, 'edit_message', lambda c, m, t, k=None: self.marks.append(('edit', t, k)) or {'ok': True}):
                hotspot.handle_callback(self.cq)
            self.assertEqual([m for m in self.marks if m[0] == 'answer'], [('answer', 'Loading…')], data)
            edits = [m for m in self.marks if m[0] == 'edit']
            self.assertEqual(edits[-1][1], '❌ Router not reachable', data)
            self.assertEqual(flat(edits[-1][2]), [{'text': '🔄 Try again', 'callback_data': retry}, {'text': '🏠 Home', 'callback_data': 'home'}], data)

    def test_find_detail_old_buttons_edit_fallback(self):
        self.cq['data'] = 'find'; hotspot.handle_callback(self.cq)
        self.assertEqual(self.marks[0], ('answer', 'Loading…')); self.assertEqual(self.marks[1], ('send', hotspot.FIND_PROMPT))
        self.marks.clear(); self.cq['data'] = 'u:nope:h'; hotspot.handle_callback(self.cq); self.assertEqual(self.marks[-1][1], 'User nope not found')
        self.api.users.append({**ROW, 'id': '*353C'}); self.marks.clear(); self.cq['data'] = 'u:ab3k9m:u:2'; hotspot.handle_callback(self.cq)
        self.assertIn('2 records share this name', self.marks[-1][1]); self.api.users.pop()
        for data, expect in (('home', '🤖 Hotspot Users'), ('rf:home', '🤖 Hotspot Users'), ('usr:p:1', '👥 All users — 1 users'),
                             ('usr:pre:ab:p:1', '🔎 "ab" — 1 users'), ('act:p:1', '🟢 No one is online right now.'),
                             ('u:ab3k9m:u:2', '📈 Total Uptime: 5h40m')):
            self.marks.clear(); self.cq['data'] = data; hotspot.handle_callback(self.cq)
            self.assertEqual(self.marks[0], ('answer', 'Loading…'), data)
            self.assertEqual(self.marks[-1][0], 'edit'); self.assertIn(expect, self.marks[-1][1], data)
        self.marks.clear(); self.cq['data'] = 'home'
        with patch.object(hotspot, 'edit_message', lambda *a, **k: {'ok': False, 'description': 'Bad Request: message to edit not found'}):
            hotspot.handle_callback(self.cq)
        self.assertEqual(self.marks[-1], ('send', '🤖 Hotspot Users'))

class TestMessagesAndSecret(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[dict(ROW)], active=[])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})
        self.sent, self.deleted = [], []
        for name, fn in (('answer_callback', lambda *a, **k: {'ok': True}), ('edit_message', lambda *a, **k: {'ok': True})):
            p = patch.object(hotspot, name, fn); p.start(); self.addCleanup(p.stop)
        p = patch.object(hotspot, 'send_screen', lambda c, t, rm=None: self.sent.append((c, t, rm)) or {'ok': True}); p.start(); self.addCleanup(p.stop)
        p = patch.object(hotspot, 'delete_message', lambda c, m: self.deleted.append(m) or {'ok': True}); p.start(); self.addCleanup(p.stop)

    def test_verify_secret(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('TELEGRAM_WEBHOOK_SECRET', None)
            self.assertFalse(hotspot.verify_secret('x'))
        with patch.dict(os.environ, {'TELEGRAM_WEBHOOK_SECRET': 's3cr3t'}):
            self.assertTrue(hotspot.verify_secret('s3cr3t')); self.assertFalse(hotspot.verify_secret('no'))
            self.assertFalse(hotspot.verify_secret(None)); self.assertFalse(hotspot.verify_secret('s3cr3té'))

    def test_start_and_text_routing(self):
        admin = {'text': ' /start ', 'from': {'id': 7}, 'chat': {'id': 7, 'type': 'private'}}
        self.assertTrue(hotspot.handle_update({'message': admin}))
        self.assertEqual(self.sent[-1][0], 7); self.assertEqual(self.sent[-1][1], '🤖 Hotspot Users')
        self.assertEqual([b['callback_data'] for b in flat(self.sent[-1][2])], ['find', 'usr:p:1', 'act:p:1'])
        self.assertTrue(hotspot.handle_update({'message': {**admin, 'from': {'id': 8}}}))
        self.assertEqual(self.sent[-1], (8, '🔒 Admin only', None))
        self.assertTrue(hotspot.handle_update({'message': {**admin, 'chat': {'id': -5, 'type': 'group'}}}))
        self.assertEqual(self.sent[-1], (-5, 'Open a private chat with the bot', None))
        for txt in ('📱 Devices', '/status', '/help', 'hello'):
            self.assertTrue(hotspot.handle_update({'message': {**admin, 'text': txt}}))
            self.assertEqual(self.sent[-1][1], '🤖 Hotspot Users')
        self.assertFalse(hotspot.handle_update({'message': {**admin, 'from': {'id': 8}, 'text': 'hello'}}))
        self.assertFalse(hotspot.handle_update({'message': {**admin, 'chat': {'id': -5, 'type': 'group'}, 'text': 'hello'}}))
        self.assertFalse(hotspot.handle_update({'message': {**admin, 'text': ''}}))
        self.assertFalse(hotspot.handle_update({'message': {'from': {'id': 7}, 'chat': {'id': 7, 'type': 'private'}, 'photo': []}}))
        self.assertFalse(hotspot.handle_update({'edited_message': {}})); self.assertFalse(hotspot.handle_update('nope'))
        self.assertEqual(self.api.calls, [])

    def test_find_reply_flow(self):
        prompt = {'message_id': 44, 'from': {'id': 123, 'is_bot': True}, 'text': hotspot.FIND_PROMPT}
        msg = {'message_id': 45, 'from': {'id': 7}, 'chat': {'id': 7, 'type': 'private'}, 'text': ' AB ', 'reply_to_message': prompt}
        self.assertTrue(hotspot.is_find_reply(msg))
        self.assertTrue(hotspot.handle_update({'message': msg}))
        self.assertEqual(self.deleted, [44]); self.assertEqual(self.sent[-1][0], 7)
        self.assertIn('🔎 "ab" — 1 users · Page 1 / 1', self.sent[-1][1]); self.assertNotIn('🤖', self.sent[-1][1])
        self.sent.clear(); self.deleted.clear()
        self.assertTrue(hotspot.handle_update({'message': {**msg, 'text': 'ab!'}}))
        self.assertEqual(self.deleted, [44]); self.assertEqual(self.sent[-1][:2], (7, 'Use letters and numbers only (max 24).'))
        self.assertEqual([b['callback_data'] for b in flat(self.sent[-1][2])], ['home'])
        old_prompt = {**prompt, 'text': '🔎 Find user — type the first letters of the code (e.g. ab) and send it as a reply.'}
        old_msg = {**msg, 'reply_to_message': old_prompt}
        self.sent.clear(); self.deleted.clear()
        self.assertFalse(hotspot.is_find_reply(old_msg))
        self.assertTrue(hotspot.handle_update({'message': old_msg}))                     # old prompt reply -> plain text -> Home
        self.assertEqual(self.deleted, []); self.assertEqual(self.sent[-1][1], '🤖 Hotspot Users')
        self.assertFalse(hotspot.is_find_reply({**msg, 'reply_to_message': {**prompt, 'from': {'id': 999}}}))
        self.assertFalse(hotspot.is_find_reply({k: v for k, v in msg.items() if k != 'reply_to_message'}))
        self.assertFalse(hotspot.is_find_reply({**msg, 'reply_to_message': {**prompt, 'text': 'some other bot message'}}))
        self.sent.clear(); self.deleted.clear()
        self.assertTrue(hotspot.handle_update({'message': {**msg, 'from': {'id': 8}}}))
        self.assertEqual((self.deleted, self.sent[-1]), ([], (7, '🔒 Admin only', None)))
        hotspot.invalidate_caches(); self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiConnectionError('x'))
        self.sent.clear(); self.deleted.clear()
        self.assertTrue(hotspot.handle_update({'message': msg}))
        self.assertEqual(self.deleted, [44]); self.assertEqual(self.sent[-1][:2], (7, '❌ Router not reachable'))
        self.assertEqual(flat(self.sent[-1][2]), [{'text': '🔄 Try again', 'callback_data': 'rf:usr:pre:ab:p:1'}, {'text': '🏠 Home', 'callback_data': 'home'}])
        self.sent.clear(); self.assertTrue(hotspot.handle_update({'callback_query': {'id': 'q', 'data': 'bogus', 'from': {'id': 7}, 'message': {'message_id': 1, 'chat': {'id': 7, 'type': 'private'}}}}))
        self.assertEqual(self.sent, [])

class TestAppWebhook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.update({'BOT_TOKEN': '123:TEST', 'ROUTER_HOST': 'x', 'ROUTER_PORT': '8728', 'ROUTER_USER': 'u', 'ROUTER_PASS': 'p', 'ADMIN_IDS': '7'})
        import logging; logging.disable(logging.CRITICAL)
        import app as botapp; cls.botapp = botapp; cls.client = botapp.app.test_client()

    def test_health_and_secret(self):
        self.assertEqual(self.client.get('/health').status_code, 200)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('TELEGRAM_WEBHOOK_SECRET', None)
            self.assertEqual(self.client.post('/123:TEST', json={'update_id': 1}).status_code, 403)
        with patch.dict(os.environ, {'TELEGRAM_WEBHOOK_SECRET': 's3'}), \
             patch.object(self.botapp.hotspot, 'handle_update', return_value=True) as hu:
            self.assertEqual(self.client.post('/123:TEST', json={'update_id': 1}).status_code, 403)
            self.assertEqual(self.client.post('/123:TEST', json={'update_id': 1}, headers={'X-Telegram-Bot-Api-Secret-Token': 'bad'}).status_code, 403)
            self.assertEqual(hu.call_count, 0)
            r = self.client.post('/123:TEST', json={'update_id': 2}, headers={'X-Telegram-Bot-Api-Secret-Token': 's3'})
            self.assertEqual((r.status_code, r.get_json()), (200, {'ok': True})); self.assertEqual(hu.call_count, 1)

    def test_start_and_no_legacy_surface(self):
        sent = []
        def fake_send(chat_id, text, rm=None): sent.append((chat_id, text)); return {'ok': True}
        with patch.dict(os.environ, {'TELEGRAM_WEBHOOK_SECRET': 's3'}), \
             patch.object(self.botapp.hotspot, 'send_screen', fake_send), \
             patch.object(self.botapp.hotspot, 'answer_callback', lambda *a, **k: {'ok': True}), \
             patch.object(self.botapp.hotspot, 'edit_message', lambda *a, **k: {'ok': True}):
            admin = {'from': {'id': 7}, 'chat': {'id': 7, 'type': 'private'}}
            h = {'X-Telegram-Bot-Api-Secret-Token': 's3'}
            r = self.client.post('/123:TEST', json={'update_id': 3, 'message': {**admin, 'text': '/start'}}, headers=h)
            self.assertEqual((r.status_code, sent[-1]), (200, (7, '🤖 Hotspot Users')))
            for legacy in ('📱 Devices', '/status', '/speed', '/devices', '/help', '/checklist', '/backup', '/logs', '/top5',
                           '/traffic', '/firewall', 'block 1.2.3.4', 'terminal /system/resource', '/hotspot'):
                sent.clear()
                r = self.client.post('/123:TEST', json={'update_id': 4, 'message': {**admin, 'text': legacy}}, headers=h)
                self.assertEqual((r.status_code, sent), (200, [(7, '🤖 Hotspot Users')]), legacy)
            sent.clear()
            r = self.client.post('/123:TEST', json={'update_id': 5, 'message': {'from': {'id': 8}, 'chat': {'id': 8, 'type': 'private'}, 'text': '/status'}}, headers=h)
            self.assertEqual((r.status_code, sent), (200, []))
        for gone in ('cmd_status', 'cmd_help', 'ADMIN_KB', 'KB', 'send_message', 'is_admin', 'format_bytes'):
            self.assertFalse(hasattr(self.botapp, gone), gone)
