import os, unittest, hotspot
from unittest.mock import patch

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
