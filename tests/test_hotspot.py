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
