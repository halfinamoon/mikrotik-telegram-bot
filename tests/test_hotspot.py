import unittest, os, hotspot
from unittest.mock import patch
from routeros_api.exceptions import RouterOsApiCommunicationError, RouterOsApiConnectionError, RouterOsApiParsingError

class TestPure1(unittest.TestCase):
    def test_to_bool(self):
        for v in ('true', 'True', 'yes', 'YES'): self.assertTrue(hotspot.to_bool(v))
        for v in ('false', 'no', '', None, '0'): self.assertFalse(hotspot.to_bool(v))

    def test_esc_and_short_comment(self):
        self.assertEqual(hotspot.esc('<b>&"'), '&lt;b&gt;&amp;"')
        self.assertEqual(hotspot.short_comment({'disabled': 'false', 'comment': 'vc-tg-27.12.26'}), 'vc-tg-27.12.26')
        self.assertEqual(hotspot.short_comment({'disabled': 'true', 'comment': 'vc-tg-27.12.26'}), '⛔ disabled')
        self.assertEqual(hotspot.short_comment({'disabled': 'false', 'comment': ''}), '—')

    def test_is_protected(self):
        self.assertTrue(hotspot.is_protected({'name': 'default-trial', 'profile': None, 'password': None}))
        self.assertTrue(hotspot.is_protected({'name': 'admin', 'profile': 'default', 'password': 'x'}))
        self.assertTrue(hotspot.is_protected({'name': 'ab3k9m', 'profile': '4000-24Jam', 'password': 'ab3k9m', 'dynamic': 'true'}))
        self.assertFalse(hotspot.is_protected({'name': 'ab3k9m', 'profile': '4000-24Jam', 'password': 'ab3k9m', 'dynamic': 'false'}))

    def test_profile_validity(self):
        self.assertEqual(hotspot.profile_validity(':put (",remc,3000,1d,4000,,Disable,,mikhmon,2608001,"); :local x 1'), '1 day')
        self.assertEqual(hotspot.profile_validity(':put (",,0,,,noexp,Disable,")'), 'no expiry')
        self.assertEqual(hotspot.profile_validity(''), 'unknown')
        self.assertEqual(hotspot.profile_validity(':put (",remc,0,99x,0,")'), 'unknown')
        self.assertTrue(hotspot.eligible('1 day')); self.assertFalse(hotspot.eligible('unknown'))

    def test_code_for(self):
        a = hotspot.code_for('12345', '4000-24Jam', 0, 0, 'KEY')
        self.assertEqual(len(a), 6)
        self.assertTrue(all(c in hotspot.ALPHABET for c in a))
        self.assertEqual(a, hotspot.code_for('12345', '4000-24Jam', 0, 0, 'KEY'))
        self.assertNotEqual(a, hotspot.code_for('12346', '4000-24Jam', 0, 0, 'KEY'))
        self.assertNotEqual(a, hotspot.code_for('12345', '4000-24Jam', 1, 0, 'KEY'))
        self.assertNotEqual(a, hotspot.code_for('12345', '4000-24Jam', 0, 1, 'KEY'))

    def test_fmt(self):
        self.assertEqual(hotspot.fmt_wib(0), '07:00')
        self.assertEqual(hotspot.fmt_tag(0), '01.01.70')
        self.assertEqual(hotspot.fmt_uptime('1h2m3s'), '1h02m')
        self.assertEqual(hotspot.fmt_mb(5 * 1024 * 1024), '5.0 MB')


class TestParse(unittest.TestCase):
    def test_shapes(self):
        pc = hotspot.parse_callback
        self.assertEqual(pc('home'), {'cmd': 'home'})
        self.assertEqual(pc('act:p:2'), {'cmd': 'act', 'page': 2})
        self.assertEqual(pc('usr:pkg:4000-24Jam:p:157'), {'cmd': 'usr_pkg', 'pkg': '4000-24Jam', 'page': 157})
        self.assertEqual(pc('usr:pre:ab:p:1'), {'cmd': 'usr_pre', 'prefix': 'ab', 'page': 1})
        self.assertEqual(pc('new:pk:4000-24Jam'), {'cmd': 'new_pk', 'pkg': '4000-24Jam'})
        self.assertEqual(pc('new:go:4000-24Jam:5'), {'cmd': 'new_go', 'pkg': '4000-24Jam', 'count': 5, 'variant': None})
        self.assertEqual(pc('new:go:4000-24Jam:20:m'), {'cmd': 'new_go', 'pkg': '4000-24Jam', 'count': 20, 'variant': 'm'})
        self.assertEqual(pc('u:ab3k9m:k:4000-24Jam:12'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 'k:4000-24Jam:12'})
        self.assertEqual(pc('kick:ab3k9m:s:ab:3'), {'cmd': 'kick', 'code': 'ab3k9m', 'origin': 's:ab:3'})
        self.assertEqual(pc('delyes:ab3k9m:*353B:h'), {'cmd': 'delyes', 'code': 'ab3k9m', 'id': '*353B', 'origin': 'h'})
        self.assertEqual(pc('rf:pkg'), {'cmd': 'pkg', 'refresh': True})
        self.assertEqual(pc('rf:u:ab3k9m:u:2'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 'u:2', 'refresh': True})

    def test_rejects(self):
        for bad in ['', 'nope', 'new:go:pkg:999', 'new:go:pkg:5:x', 'new:go:pkg:5:m:x', 'usr:p:-5',
                    'usr:p:999999', 'usr:p:abc', 'usr:pkg:has space:p:1', 'usr:pkg:' + 'x'*22 + ':p:1',
                    'delyes:code:bad-id', 'delyes:code:*1', 'u:ab3k9m', 'u:ab3k9m:z:1', 'rf:newmenu',
                    'rf:new:pk:pkg', 'rf:new:go:pkg:1', 'rf:kick:ab3k9m:h', 'rf:delyes:ab3k9m:*1:h', 'rf:find',
                    'x' * 65, 'usr:pkg:' + ':'.join(['a'])]:
            self.assertIsNone(hotspot.parse_callback(bad), bad)
        self.assertIsNotNone(hotspot.parse_callback('usr:p:99999'))  # valid 5-digit page, clamped later

    def test_non_ascii_packages_rejected(self):
        for bad in ['usr:pkg:café:p:1', 'new:pk:café', 'new:go:café:1', 'new:go:café:1:m',
                    'u:ab3k9m:k:café:1', 'kick:ab3k9m:k:café:1', 'rf:usr:pkg:café:p:1']:
            self.assertIsNone(hotspot.parse_callback(bad), bad)

    def test_origin(self):
        oc = hotspot.origin_to_callback
        self.assertEqual(oc('h'), 'home'); self.assertEqual(oc('a:2'), 'act:p:2')
        self.assertEqual(oc('u:2'), 'usr:p:2'); self.assertEqual(oc('k:4000-24Jam:3'), 'usr:pkg:4000-24Jam:p:3')
        self.assertEqual(oc('s:ab:1'), 'usr:pre:ab:p:1')

    def test_edges(self):
        pc = hotspot.parse_callback
        self.assertIsNone(pc(None)); self.assertIsNone(pc(b'home')); self.assertIsNone(pc(123))
        self.assertEqual(pc('usr:pre:AB:p:1'), {'cmd': 'usr_pre', 'prefix': 'ab', 'page': 1})
        self.assertEqual(pc('u:ab3k9m:s:AB:3'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 's:ab:3'})
        self.assertEqual(pc('pkg'), {'cmd': 'pkg'}); self.assertEqual(pc('newmenu'), {'cmd': 'newmenu'})
        self.assertEqual(pc('find'), {'cmd': 'find'}); self.assertEqual(pc('usr:p:1'), {'cmd': 'usr', 'page': 1})
        self.assertEqual(pc('rf:home'), {'cmd': 'home', 'refresh': True})
        self.assertEqual(pc('rf:act:p:2'), {'cmd': 'act', 'page': 2, 'refresh': True})
        self.assertEqual(pc('rf:usr:pkg:4000-24Jam:p:3'), {'cmd': 'usr_pkg', 'pkg': '4000-24Jam', 'page': 3, 'refresh': True})
        self.assertIsNone(pc('rf:rf:pkg')); self.assertIsNone(pc('rf:')); self.assertIsNone(pc('rf'))
        self.assertIsNone(pc('rf:dis:ab3k9m:h')); self.assertIsNone(pc('rf:en:ab3k9m:h')); self.assertIsNone(pc('rf:del:ab3k9m:h'))
        self.assertEqual(pc('dis:ab3k9m:a:2'), {'cmd': 'dis', 'code': 'ab3k9m', 'origin': 'a:2'})
        self.assertEqual(pc('en:ab3k9m:h'), {'cmd': 'en', 'code': 'ab3k9m', 'origin': 'h'})
        self.assertEqual(pc('del:ab3k9m:u:5'), {'cmd': 'del', 'code': 'ab3k9m', 'origin': 'u:5'})
        self.assertEqual(pc('u:ab3k9m:h'), {'cmd': 'detail', 'code': 'ab3k9m', 'origin': 'h'})
        self.assertEqual(pc('delyes:ab3k9m:*353B:k:4000-24Jam:12'), {'cmd': 'delyes', 'code': 'ab3k9m', 'id': '*353B', 'origin': 'k:4000-24Jam:12'})
        for bad in ['home:x', 'act:p:', 'act:x:1', 'act:p:1:x', 'usr:pre::p:1', 'usr:pkg::p:1',
                    'new:pk:', 'new:go::1', 'new:go:pkg:01', 'new:go:pkg:1:M', 'u:AB3K9M:h',
                    'u:ab3k9m:a:999999', 'u:ab3k9m:k:has space:1', 'u:ab3k9m:s:has-dash:1',
                    'kick:ab3k9m', 'kick:ab3k9m:h:x', 'delyes:ab3k9m:353B:h', 'delyes:ab3k9m:*35G:h']:
            self.assertIsNone(pc(bad), bad)


def make_ctx(n_users=12, n_active=11):
    users = [{'name': f'u{i:02d}', 'profile': '4000-24Jam' if i % 2 else 'free-2M',
              'comment': 'vc-tg-27.12.26' if i % 3 else '', 'disabled': 'false'} for i in range(n_users)]
    active = [{'user': u['name'], 'address': f'172.20.20.{i+1}', 'uptime': '5m'} for i, u in enumerate(users[:n_active])]
    profs = [{'name': '4000-24Jam', 'on-login': ':put (",remc,3000,1d,4000,,")', 'rate-limit': '4M/4M', 'shared-users': '1'},
             {'name': 'free-2M', 'on-login': ':put (",,0,,,noexp,")', 'rate-limit': '2M/2M', 'shared-users': '1'},
             {'name': 'default', 'on-login': '', 'rate-limit': '', 'shared-users': '1'}]
    return {'users': users, 'profiles': profs, 'active': active, 'users_ts': 0, 'profiles_ts': 0, 'active_ts': 0, 'now_ts': 0}

class TestListScreens(unittest.TestCase):
    def test_btn_and_kb_rules(self):
        b = hotspot.btn('🦵 Kick', disabled=True)
        self.assertEqual(b, {'text': '🦵 Kick', 'disabled': {}})
        self.assertEqual(hotspot.btn('x', 'a' * 64)['callback_data'], 'a' * 64)
        with self.assertRaises(AssertionError): hotspot.btn('x', 'a' * 65)
        with self.assertRaises(AssertionError): hotspot.btn('x', 'y', style='red')
        with self.assertRaises(AssertionError): hotspot.kb([[hotspot.btn('x', 'a')] * 13])

    def test_home(self):
        text, k = hotspot.screen_home(make_ctx())
        self.assertIn('👥 Hotspot', text); self.assertIn('12 users', text); self.assertIn('Updated 07:00 WIB', text)
        datas = [b['callback_data'] for row in k['inline_keyboard'] for b in row]
        for d in ('act:p:1', 'usr:p:1', 'pkg', 'newmenu', 'rf:home'): self.assertIn(d, datas)

    def test_online_paging_and_rows(self):
        text, k = hotspot.screen_online(make_ctx(), 1)
        self.assertIn('Online now — 11 · Page 1 / 2', text)
        flat = [b for r in k['inline_keyboard'] for b in r]
        row_btns = [b for b in flat if b.get('callback_data', '').startswith('u:')]
        self.assertEqual(len(row_btns), 10)
        self.assertEqual((row_btns[0]['text'], row_btns[0]['callback_data']), ('1. u00 · 5m', 'u:u00:a:1'))
        nav = [b['text'] for b in flat if b['text'] in ('⏮', '◀', '▶', '⏭') or b['text'].endswith(' / 2')]
        self.assertEqual(nav, ['1 / 2', '▶', '⏭'])                    # ⏮ ◀ hidden on page 1
        self.assertEqual([b for b in flat if b['text'] == '1 / 2'][0]['disabled'], {})
        text2, k2 = hotspot.screen_online(make_ctx(), 2)               # page 2: 1 row, numbered 11
        flat2 = [b for r in k2['inline_keyboard'] for b in r]
        self.assertEqual((flat2[0]['text'], flat2[0]['callback_data']), ('11. u10 · 5m', 'u:u10:a:2'))
        self.assertEqual([b['text'] for b in flat2 if b['text'] in ('⏮', '◀', '▶', '⏭')], ['⏮', '◀'])   # ▶ ⏭ hidden
        t0, k0 = hotspot.screen_online({**make_ctx(0, 0)}, 1)          # zero rows -> empty template
        self.assertIn('No one is online', t0)
        self.assertEqual([b['callback_data'] for r in k0['inline_keyboard'] for b in r], ['home'])

    def test_users_filters_and_disabled_pkg(self):
        ctx = make_ctx()
        t, k = hotspot.screen_users(ctx, 1)
        self.assertIn('Page 1 / 2', t); self.assertIn('Newest first', t)
        self.assertIn('🔎 Find', str(k)); self.assertEqual(k['inline_keyboard'][0][0]['callback_data'], 'u:u11:u:1')
        tp, kp = hotspot.screen_users(ctx, 1, 'pkg', 'free-2M')
        self.assertIn('Package: free-2M — 6', tp); self.assertEqual(kp['inline_keyboard'][0][0]['callback_data'], 'u:u10:k:free-2M:1')
        tpre, _ = hotspot.screen_users(ctx, 1, 'pre', 'u0')
        self.assertIn('Users starting "u0" — 10', tpre)
        ctx['profiles'].append({'name': 'empty-pkg', 'on-login': ':put (",,0,,,noexp,")', 'shared-users': '1'})
        tp2, kp2 = hotspot.screen_packages(ctx)
        flat = [b for row in kp2['inline_keyboard'] for b in row]
        dis = [b for b in flat if b['text'].startswith('empty-pkg')]
        self.assertEqual(dis[0], {'text': 'empty-pkg · 0', 'disabled': {}})
        self.assertIn('usr:pkg:4000-24Jam:p:1', [b.get('callback_data') for b in flat])

    def test_packages_unicode_profile_is_text_line(self):
        ctx = make_ctx()
        ctx['profiles'].append({'name': 'café', 'on-login': ':put (",,0,,,noexp,")', 'shared-users': '1'})
        ctx['users'].append({'name': 'zz1', 'profile': 'café', 'comment': '', 'disabled': 'false'})
        t, k = hotspot.screen_packages(ctx)  # must not raise
        self.assertIn('café', t)
        datas = [b.get('callback_data', '') for r in k['inline_keyboard'] for b in r]
        self.assertFalse(any('café' in d for d in datas))


def detail_ctx(row, sessions=(), profs=None):
    return {'users': [], 'profiles': profs or [{'name': '4000-24Jam', 'on-login': ':put (",remc,3000,1d,4000,,")', 'shared-users': '1'}],
            'active': list(sessions), 'rows': [row], 'now_ts': 0, 'users_ts': 0, 'profiles_ts': 0, 'active_ts': 0}

ROW = {'name': 'ab3k9m', 'password': 'ab3k9m', 'profile': '4000-24Jam', 'comment': 'vc-tg-27.12.26',
       'disabled': 'false', 'dynamic': 'false', 'id': '*353B', 'uptime': '0s', 'bytes-in': '0', 'bytes-out': '0'}

class TestMoreScreens(unittest.TestCase):
    def _flat(self, k): return [b for r in k['inline_keyboard'] for b in r]

    def test_make1_only_eligible(self):
        t, k = hotspot.screen_make1(make_ctx())
        self.assertIn('Step 1 of 2', t); flat = self._flat(k)
        self.assertIn('new:pk:4000-24Jam', [b.get('callback_data') for b in flat])
        self.assertNotIn('default', str(flat))

    def test_make2_counts(self):
        t, k = hotspot.screen_make2(make_ctx(), '4000-24Jam')
        datas = [b.get('callback_data') for b in self._flat(k)]
        for n in hotspot.COUNTS: self.assertIn(f'new:go:4000-24Jam:{n}', datas)
        self.assertIn('newmenu', datas); self.assertIn('home', datas)

    def test_created_variants(self):
        ctx = make_ctx()
        t, k = hotspot.screen_created(ctx, '4000-24Jam', ['aaaaaa', 'bbbbbb'], 0, [])
        self.assertIn('✅ 2 vouchers created — 4000-24Jam (valid 1 day)', t)
        self.assertIn('new:go:4000-24Jam:2:m', [b.get('callback_data') for b in self._flat(k)])
        t2, k2 = hotspot.screen_created(ctx, '4000-24Jam', ['aaaaaa'], 1, ['cccccc'])
        self.assertIn('Created 1 of 3', t2); self.assertIn('1 failed', t2); self.assertIn('1 unknown', t2)
        self.assertIn('❓ May exist in Winbox', t2); self.assertIn('cccccc', t2)
        self.assertIn('new:go:4000-24Jam:1:m', [b.get('callback_data') for b in self._flat(k2)])
        t3, k3 = hotspot.screen_created(ctx, '4000-24Jam', ['aaaaaa'], 0, ['cccccc'])
        self.assertNotIn(':m', str(k3)); self.assertIn('cccccc', t3)      # no make button
        t4, k4 = hotspot.screen_created(ctx, '4000-24Jam', [], 5, [])
        self.assertIn('None created', t4); self.assertIn('new:go:4000-24Jam:5:m', [b.get('callback_data') for b in self._flat(k4)])

    def test_created_rounds_failed_count(self):
        t, k = hotspot.screen_created(make_ctx(), '4000-24Jam', ['aaaaaa'], 3, [])
        flat = self._flat(k)
        self.assertIn('🔁 Make 5 more', [b['text'] for b in flat])
        self.assertIn('new:go:4000-24Jam:5:m', [b.get('callback_data') for b in flat])

    def test_detail_states(self):
        ctx = detail_ctx(ROW, [{'user': 'ab3k9m', 'address': '172.20.20.9', 'uptime': '5m', 'id': '*A1'},
                               {'user': 'ab3k9m', 'address': '172.20.20.10', 'uptime': '1m', 'id': '*A2'}])
        t, k = hotspot.screen_detail(ctx, 'ab3k9m', 'u:2')
        self.assertIn('🟢 online (2 sessions)', t); flat = self._flat(k)
        self.assertIn('kick:ab3k9m:u:2', [b.get('callback_data') for b in flat])
        self.assertIn('🦵 Kick both', [b['text'] for b in flat if b.get('callback_data', '').startswith('kick:')])
        self.assertIn('usr:p:2', [b.get('callback_data') for b in flat])               # Back -> origin list page
        self.assertIn('rf:u:ab3k9m:u:2', [b.get('callback_data') for b in flat])       # Refresh detail
        # offline -> disabled Kick
        t2, k2 = hotspot.screen_detail(detail_ctx({**ROW, 'disabled': 'true'}), 'ab3k9m', 'h', notice='Already disabled')
        self.assertIn('⚪ offline', t2); self.assertIn('⛔ disabled', t2); self.assertIn('Already disabled', t2)
        self.assertIn({'text': '🦵 Kick', 'disabled': {}}, self._flat(k2))
        self.assertIn('✅ Enable', [b['text'] for b in self._flat(k2)])
        # protected -> read-only, placeholders
        prot = {'name': 'default-trial', 'password': None, 'profile': None, 'comment': 'counters and limits for trial users', 'disabled': 'false', 'dynamic': 'false', 'id': '*1'}
        t3, k3 = hotspot.screen_detail(detail_ctx(prot), 'default-trial', 'h')
        self.assertIn('🛡 protected — read-only', t3); self.assertIn('Password: —', t3); self.assertIn('Package: —', t3)
        datas3 = [b.get('callback_data') for b in self._flat(k3)]
        self.assertFalse(any(d and d.split(':')[0] in ('kick', 'dis', 'en', 'del') for d in datas3))
        # HTML escaping + trim
        t4, _ = hotspot.screen_detail(detail_ctx({**ROW, 'comment': '<b>&"' + 'x' * 300}), 'ab3k9m', 'h')
        self.assertIn('&lt;b&gt;&amp;', t4); self.assertNotIn('<b>', t4)

    def test_confirm_and_overflow(self):
        ctx = detail_ctx(ROW)
        t, k = hotspot.screen_confirm(ctx, 'ab3k9m', 'u:2')
        flat = self._flat(k)
        self.assertIn('delyes:ab3k9m:*353B:u:2', [b.get('callback_data') for b in flat])
        self.assertIn('u:ab3k9m:u:2', [b.get('callback_data') for b in flat])         # Cancel
        long_row = {**ROW, 'name': 'a' * 24, 'id': '*ABCDEF12'}
        t2, k2 = hotspot.screen_confirm(detail_ctx(long_row), 'a' * 24, 'k:' + 'p' * 21 + ':317')
        self.assertIn('delyes:' + 'a' * 24 + ':*ABCDEF12:h', [b.get('callback_data') for b in self._flat(k2)])

    def test_outcome_screens(self):
        t, k = hotspot.screen_find_prompt()
        self.assertEqual(k, {'force_reply': True, 'input_field_placeholder': 'Code starts with…'})
        self.assertEqual(t, hotspot.FIND_PROMPT)
        nt, nk = hotspot.screen_notfound('abc')
        self.assertEqual([b['callback_data'] for r in nk['inline_keyboard'] for b in r], ['usr:p:1', 'home'])
        self.assertIn('2 records share this name', hotspot.screen_duplicate('abc', 2)[0])
        self.assertEqual([b['callback_data'] for r in hotspot.screen_duplicate('abc', 2)[1]['inline_keyboard'] for b in r], ['home'])
        self.assertEqual([b['callback_data'] for r in hotspot.screen_error('x')[1]['inline_keyboard'] for b in r], ['home'])
        self.assertIn('👥 All users', str(hotspot.screen_empty('pkg', '4000-24Jam')[1]))
        self.assertNotIn('All users', str(hotspot.screen_empty('act', '')[1]))
        self.assertEqual(hotspot.screen_deleted('abc')[1]['inline_keyboard'][0][0]['callback_data'], 'usr:p:1')


class FakeRes:
    def __init__(self, api, path):
        self.api = api; self.path = path
    def call(self, command, arguments=None, queries=None):
        return self.api.handle(self.path, command, arguments, queries)

class FakePool:
    def __init__(self, api):
        self.api = api
    def get_api(self):
        return self.api

def _norm_disabled(v):
    return {'yes': 'true', 'no': 'false'}.get(str(v).lower(), v)

class FakeApi:
    def __init__(self, users=None, profiles=None, active=None):
        self.users = list(users or []); self.profiles = list(profiles or []); self.active = list(active or [])
        self.calls = []; self.fail = None
        self.add_hook = None; self.set_hook = None; self.remove_hook = None
        self._counts = {'add': 0, 'set': 0, 'remove': 0}; self._next_id = 0xA000
    def get_resource(self, path):
        return FakeRes(self, path)
    def _rows_for(self, path):
        if path.endswith('/user/profile'):
            return self.profiles
        if path.endswith('/user'):
            return self.users
        if path.endswith('/active'):
            return self.active
        return []
    def handle(self, path, command, arguments, queries=None):
        self.calls.append((path, command, arguments, queries))
        if self.fail is not None:
            self.fail(path, command, arguments, queries)
        if command in ('add', 'set', 'remove'):
            self._counts[command] += 1
            hook = getattr(self, f'{command}_hook')
            if hook is not None:
                hook(self._counts[command])
        rows = self._rows_for(path)
        if command == 'print':
            if queries:
                matched = [dict(r) for r in rows if all(r.get(k) == v for k, v in queries.items())]
                if not matched:
                    raise RouterOsApiParsingError('Malformed sentence', [b'!empty'])
                return matched
            return [dict(r) for r in rows]
        if command == 'add':
            row = dict(arguments or {})
            if 'disabled' in row:
                row['disabled'] = _norm_disabled(row['disabled'])
            elif path.endswith('/user'):
                row['disabled'] = 'false'
            if path.endswith('/user'):
                row.setdefault('dynamic', 'false')
            row['id'] = f"*{self._next_id:X}"; self._next_id += 1
            rows.append(row)
            return [{'ret': row['id']}]
        if command == 'set':
            target = (arguments or {}).get('.id', (arguments or {}).get('id'))
            for row in rows:
                if row.get('id') == target:
                    for k, v in (arguments or {}).items():
                        if k in ('.id', 'id'):
                            continue
                        row[k] = _norm_disabled(v) if k == 'disabled' else v
                    return []
            raise RouterOsApiCommunicationError('Error "no such item" executing command set', b'no such item')
        if command == 'remove':
            target = (arguments or {}).get('.id', (arguments or {}).get('id'))
            for i, row in enumerate(rows):
                if row.get('id') == target:
                    del rows[i]
                    return []
            raise RouterOsApiCommunicationError('Error "no such item" executing command remove', b'no such item')
        return []

class TestRouterHelpers(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[ROW], profiles=[{'name': '4000-24Jam', 'on-login': ':put (",remc,3000,1d,4000,,")', 'shared-users': '1'}], active=[])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})

    def test_configure_and_admin(self):
        self.assertEqual(hotspot.BOT_ID, 123)
        self.assertTrue(hotspot.is_admin_user(7)); self.assertFalse(hotspot.is_admin_user(8))
        hotspot.configure(FakePool(self.api), '123:TEST', set())
        self.assertFalse(hotspot.is_admin_user(7))                      # fail-closed when ADMIN_IDS empty
        hotspot.configure(FakePool(self.api), '123:TEST', {7})

    def test_unhashable_admin_id_fails_closed(self):
        self.assertFalse(hotspot.is_admin_user([]))
        self.assertFalse(hotspot.is_admin_user({}))
        self.assertFalse(hotspot.is_admin_user(None))

    def test_empty_is_not_error_and_errors_raise(self):
        self.assertEqual(hotspot.hs_user_fresh('nope')[0], [])         # !empty -> []
        self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiConnectionError('x'))
        with self.assertRaises(hotspot.RouterError) as cm: hotspot.hs_active_fresh()
        self.assertEqual(cm.exception.kind, 'transport')
        self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiParsingError('bad', [b'boom']))
        with self.assertRaises(hotspot.RouterError) as cm2: hotspot.hs_active_fresh()
        self.assertEqual(cm2.exception.kind, 'other')

    def test_cache_ttl_and_refresh(self):
        clock = [1000.0]
        with patch.object(hotspot, '_now_mono', lambda: clock[0]), patch.object(hotspot, '_now_wall', lambda: 500.0):
            rows, ts = hotspot.hs_users_cached(); self.assertEqual(ts, 500.0)
            n = len(self.api.calls)
            hotspot.hs_users_cached(); self.assertEqual(len(self.api.calls), n)      # served from cache
            clock[0] += 31
            hotspot.hs_users_cached(); self.assertGreater(len(self.api.calls), n)   # expired
            n2 = len(self.api.calls)
            hotspot.hs_users_cached(); hotspot.load_ctx('users', {}, refresh=True)
            self.assertEqual(len(self.api.calls), n2 + 1)                            # rf bypasses cache
            last = self.api.calls[-1]
            self.assertEqual(last[2], {'.proplist': 'name,profile,comment,disabled'})
            n3 = len(self.api.calls); hotspot.invalidate_caches(); hotspot.hs_users_cached()
            self.assertEqual(len(self.api.calls), n3 + 1)

    def test_load_ctx_detail_and_offline(self):
        ctx = hotspot.load_ctx('detail', {'code': 'ab3k9m'})
        self.assertEqual(ctx['rows'][0]['name'], 'ab3k9m'); self.assertEqual(ctx['active'], [])
        self.assertIn('profiles', ctx)
        hotspot.configure(None, '123:TEST', {7})
        with self.assertRaises(hotspot.RouterError): hotspot.load_ctx('home', {})


class TestTransport(unittest.TestCase):
    def test_tg_error_paths_and_no_raise(self):
        import requests
        hotspot.configure(None, '123:TEST', {7})
        with patch('hotspot.requests.post', side_effect=requests.ConnectionError('https://api.telegram.org/bot123:TEST/secret')):
            r = hotspot.tg('editMessageText', {}, 10)
            self.assertEqual(r, {'ok': False, 'description': 'ConnectionError'})   # no token/url in description
        class Resp:
            status_code = 400
            def json(self): return {'ok': False, 'description': 'Bad Request: message is not modified'}
        with patch('hotspot.requests.post', return_value=Resp()):
            self.assertEqual(hotspot.edit_message(1, 2, 't', None)['description'], 'Bad Request: message is not modified')

    def test_payload_shapes_and_limits(self):
        seen = []
        def fake_post(url, json=None, timeout=None):
            seen.append((url, json, timeout)); return type('R', (), {'status_code': 200, 'json': lambda s: {'ok': True}})()
        with patch('hotspot.requests.post', fake_post):
            hotspot.answer_callback('q1', 'x' * 500)
            hotspot.edit_message(5, 6, 'hi', {'inline_keyboard': []})
            hotspot.delete_message(5, 6)
        self.assertTrue(seen[0][0].endswith('/answerCallbackQuery')); self.assertEqual(len(seen[0][1]['text']), 200)
        self.assertEqual(seen[1][1]['parse_mode'], 'HTML'); self.assertEqual(seen[1][2], 10)
        self.assertEqual(seen[2][2], 5)


class TestCreate(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[], profiles=[{'name': '4000-24Jam', 'on-login': ':put (",remc,3000,1d,4000,,")', 'shared-users': '1'}], active=[])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})

    def test_same_cq_twice_is_idempotent(self):
        cq = {'id': 'cq1', 'data': 'new:go:4000-24Jam:5', 'from': {'id': 7},
              'message': {'message_id': 9, 'chat': {'id': 7, 'type': 'private'}}}
        p = hotspot.parse_callback(cq['data'])
        t1, _ = hotspot.run_create(cq, p)
        n1 = len(self.api.users); self.assertEqual(n1, 5)
        t2, _ = hotspot.run_create(cq, p)                       # replay window hit OR presence check
        self.assertEqual(len(self.api.users), 5)                # no duplicate users
        self.assertEqual(t1, t2)

    def test_presence_skip_after_window(self):
        cq = {'id': 'cq2', 'data': 'new:go:4000-24Jam:2', 'from': {'id': 7},
              'message': {'message_id': 10, 'chat': {'id': 7, 'type': 'private'}}}
        p = hotspot.parse_callback(cq['data'])
        hotspot.run_create(cq, p); codes = sorted(u['name'] for u in self.api.users)
        with patch.object(hotspot, '_now_mono', lambda: 10**9):   # past replay window
            hotspot.run_create(cq, p)                             # same cq id => same codes => skipped
        self.assertEqual(sorted(u['name'] for u in self.api.users), codes)

    def test_m_variant_never_replayed(self):
        cq = {'id': 'cq3', 'data': 'new:go:4000-24Jam:1:m', 'from': {'id': 7},
              'message': {'message_id': 11, 'chat': {'id': 7, 'type': 'private'}}}
        p = hotspot.parse_callback(cq['data'])
        hotspot.run_create(cq, p)
        hotspot.run_create({**cq, 'id': 'cq3b'}, p)              # a second tap always has a fresh cq id
        self.assertEqual(len(self.api.users), 2)                # fresh batch per tap, never replayed

    def test_trap_continue_transport_and_unknown(self):
        # trap on the 2nd add -> classified (failed), remaining slots continue
        self.api.add_hook = lambda n: (_ for _ in ()).throw(RouterOsApiCommunicationError('trap', b'failure')) if n == 2 else None
        status, codes, failed, unknown = hotspot.hs_create_vouchers('cq4', '4000-24Jam', 5, 'vc-tg-27.12.26')
        self.assertEqual(status, 'ok')
        self.assertEqual((len(codes), failed, len(unknown)), (4, 1, 0))
        # transport on add AND the classifying query fails -> slot unknown; remaining slots count as failed (not attempted)
        self.api.add_hook = None
        def fail_all(path, command, arguments, queries=None):
            if command == 'add' or queries: raise RouterOsApiConnectionError('reset')
        self.api.fail = fail_all
        status, codes, failed, unknown = hotspot.hs_create_vouchers('cq5', '4000-24Jam', 3, 'vc-tg-27.12.26')
        self.assertEqual((codes, failed, len(unknown)), ([], 2, 1))

    def test_unicode_pkg_creates_nothing(self):
        self.api.profiles = [{'name': 'café', 'on-login': ':put (",remc,3000,1d,4000,,")', 'shared-users': '1'}]
        self.api.users = []
        cq = {'id': 'cqU', 'from': {'id': 7}, 'message': {'message_id': 99, 'chat': {'id': 7, 'type': 'private'}}}
        t, k = hotspot.run_create(cq, {'cmd': 'new_go', 'pkg': 'café', 'count': 1, 'variant': None})
        self.assertIn('Package changed or not available', t)
        self.assertEqual(self.api.users, [])

    def test_package_gone_semantic_error(self):
        self.api.profiles = []
        cq = {'id': 'cq6', 'from': {'id': 7}, 'message': {'message_id': 12, 'chat': {'id': 7, 'type': 'private'}}}
        t, k = hotspot.run_create(cq, hotspot.parse_callback('new:go:4000-24Jam:1'))
        self.assertIn('Package changed or not available', t)


class TestActions(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[dict(ROW)], profiles=[{'name': '4000-24Jam', 'on-login': ':put (",remc,3000,1d,4000,,")', 'shared-users': '1'}],
                           active=[{'id': '*A1', 'user': 'ab3k9m', 'address': '172.20.20.9', 'uptime': '5m'},
                                   {'id': '*A2', 'user': 'ab3k9m', 'address': '172.20.20.10', 'uptime': '1m'}])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})

    def test_kick_all_sessions(self):
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'kick')
        self.assertEqual((st, banner), ('ok', 'Kicked 2 session(s)')); self.assertEqual(active, [])
        st2, banner2, _, _ = hotspot.hs_apply_action('ab3k9m', 'kick')
        self.assertEqual(banner2, 'Not online')

    def test_disable_kicks_then_disables_and_enable_skips_kick(self):
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'disable')
        self.assertEqual(st, 'ok'); self.assertEqual(rows[0]['disabled'], 'true'); self.assertEqual(active, [])
        self.assertIn('Disabled', banner); self.assertIn('kicked 2 session(s)', banner)
        self.api.active = [{'id': '*A3', 'user': 'ab3k9m', 'address': '1.1.1.1', 'uptime': '1m'}]
        st2, banner2, rows2, active2 = hotspot.hs_apply_action('ab3k9m', 'enable')
        self.assertEqual((st2, banner2), ('ok', 'Enabled')); self.assertEqual(rows2[0]['disabled'], 'false')
        self.assertEqual(len(active2), 1)                           # enable never kicks

    def test_protected_duplicate_changed_refuse_before_kick(self):
        self.api.users.append({'name': 'admin', 'password': 'x', 'profile': 'default', 'comment': '', 'disabled': 'false', 'dynamic': 'false', 'id': '*9'})
        self.api.active.append({'id': '*A9', 'user': 'admin', 'address': '2.2.2.2', 'uptime': '1m'})
        st, _, _, active = hotspot.hs_apply_action('admin', 'kick')
        self.assertEqual(st, 'protected'); self.assertEqual(len(active), 1)
        st, _, _, active = hotspot.hs_apply_action('admin', 'delete', expect_id='*9')
        self.assertEqual(st, 'protected'); self.assertTrue(any(u['name'] == 'admin' for u in self.api.users))
        self.api.users.append({**ROW, 'id': '*353C'})               # duplicate
        self.assertEqual(hotspot.hs_apply_action('ab3k9m', 'disable')[0], 'duplicate')
        self.api.users.pop()
        st, _, rows, _ = hotspot.hs_apply_action('ab3k9m', 'delete', expect_id='*OLD')
        self.assertEqual(st, 'changed'); self.assertEqual(len(self.api.users), 2)   # admin + untouched ab3k9m
        self.assertTrue(any(u['name'] == 'ab3k9m' for u in self.api.users))

    def test_vanish_remove_trap_treated_as_kicked(self):
        def vanish(n):
            if n == 1:
                self.api.active = [a for a in self.api.active if a['id'] != '*A1']
                raise RouterOsApiCommunicationError('Error "no such item" executing command remove', b'no such item')
        self.api.remove_hook = vanish
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'kick')
        self.assertEqual((st, banner), ('ok', 'Kicked 2 session(s)'))
        self.assertEqual(active, [])
        self.assertTrue(any(u['name'] == 'ab3k9m' for u in self.api.users))

    def test_partial_vs_error_and_delete(self):
        # disable: kick succeeds (2 sessions removed), then set fails -> partial
        self.api.set_hook = lambda n: (_ for _ in ()).throw(RouterOsApiCommunicationError('trap', b'failure')) if n == 1 else None
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'disable')
        self.assertEqual(st, 'partial'); self.assertIn('Partly applied', banner)
        self.assertEqual(rows[0]['disabled'], 'false'); self.assertEqual(active, [])
        # enable: skips kick; set fails before any mutation -> error, active session untouched
        self.api.users[0]['disabled'] = 'true'
        self.api.active = [{'id': '*A5', 'user': 'ab3k9m', 'address': '3.3.3.3', 'uptime': '1m'}]
        self.api.set_hook = lambda n: (_ for _ in ()).throw(RouterOsApiCommunicationError('trap', b'failure'))
        st, banner, rows, active = hotspot.hs_apply_action('ab3k9m', 'enable')
        self.assertEqual(st, 'error'); self.assertEqual(len(active), 1)
        self.api.set_hook = None; self.api.users[0]['disabled'] = 'false'
        st, _, rows, _ = hotspot.hs_apply_action('ab3k9m', 'delete', expect_id='*353B')
        self.assertEqual(st, 'ok'); self.assertEqual(rows, [])

    def test_run_action_screens(self):
        cq = {'id': 'q', 'from': {'id': 7}, 'message': {'message_id': 1, 'chat': {'id': 7, 'type': 'private'}}}
        t, k = hotspot.run_action(cq, hotspot.parse_callback('del:ab3k9m:u:2'))
        self.assertIn('Delete voucher ab3k9m?', t); self.assertIn('delyes:ab3k9m:*353B:u:2', str(k))
        t2, k2 = hotspot.run_action(cq, hotspot.parse_callback('delyes:ab3k9m:*353B:u:2'))
        self.assertIn('Deleted ab3k9m', t2); self.assertIn('usr:p:1', str(k2))


class TestCallbackRouter(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[dict(ROW)], profiles=[{'name': '4000-24Jam', 'on-login': ':put (",remc,3000,1d,4000,,")', 'shared-users': '1'}], active=[])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})
        self.marks = []
        self.cq = {'id': 'q1', 'data': 'home', 'from': {'id': 7}, 'message': {'message_id': 5, 'chat': {'id': 7, 'type': 'private'}}}
        p_ans = patch.object(hotspot, 'answer_callback', lambda qid, text=None: self.marks.append(('answer', text)) or {'ok': True})
        p_edit = patch.object(hotspot, 'edit_message', lambda c, m, t, k=None: self.marks.append(('edit', t)) or {'ok': True})
        p_send = patch.object(hotspot, 'send_screen', lambda c, t, rm=None: self.marks.append(('send', t)) or {'ok': True})
        for p in (p_ans, p_edit, p_send): p.start(); self.addCleanup(p.stop)

    def test_answer_once_before_any_router_call(self):
        order = []
        orig = self.api.handle
        self.api.handle = lambda *a, **k: (order.append('router'), orig(*a, **k))[1]
        with patch.object(hotspot, 'answer_callback', lambda qid, text=None: (order.append('answer'), {'ok': True})[1]), \
             patch.object(hotspot, 'edit_message', lambda c, m, t, k=None: (order.append('edit'), {'ok': True})[1]):
            hotspot.handle_callback(self.cq)
        self.assertEqual(order[0], 'answer')
        self.assertEqual(order.count('answer'), 1)
        self.assertIn('edit', order)
        self.assertLess(order.index('answer'), order.index('router'))

    def test_gates(self):
        hotspot.handle_callback({**self.cq, 'from': {'id': 8}})
        self.assertEqual(self.marks, [('answer', 'Admin only')])
        self.marks.clear()
        hotspot.handle_callback({**self.cq, 'message': {'message_id': 5, 'chat': {'id': -100, 'type': 'group'}}})
        self.assertEqual(self.marks, [('answer', 'Private chat only')])
        self.marks.clear(); hotspot.handle_callback({**self.cq, 'data': 'bogus'})
        self.assertEqual(self.marks, [('answer', 'Unknown action')])

    def test_unhashable_from_id_answers_admin_only(self):
        hotspot.handle_callback({**self.cq, 'from': {'id': []}})
        self.assertEqual(self.marks, [('answer', 'Admin only')])
        self.assertEqual(self.api.calls, [])

    def test_router_error_is_edit_not_second_answer(self):
        self.api.fail = lambda *a: (_ for _ in ()).throw(RouterOsApiConnectionError('x'))
        hotspot.handle_callback(self.cq)
        self.assertEqual(sum(1 for m in self.marks if m[0] == 'answer'), 1)
        self.assertEqual(self.marks[-1][0], 'edit'); self.assertIn('Router', self.marks[-1][1])

    def test_detail_notfound_duplicate_and_semantic_package(self):
        self.cq['data'] = 'u:nope:h'; hotspot.handle_callback(self.cq); self.assertIn('not found', self.marks[-1][1])
        self.cq['data'] = 'new:pk:default'; hotspot.handle_callback(self.cq); self.assertIn('Package changed', self.marks[-1][1])
        self.cq['data'] = 'u:ab3k9m:u:7'; hotspot.handle_callback(self.cq)
        self.assertIn('👤 ab3k9m', self.marks[-1][1])

    def test_edit_fallback_and_find_prompt(self):
        with patch.object(hotspot, 'edit_message', lambda *a, **k: {'ok': False, 'description': 'Bad Request: message to edit not found'}):
            hotspot.handle_callback(self.cq)
        self.assertEqual(self.marks[-1][0], 'send')
        self.marks.clear(); self.cq['data'] = 'find'; hotspot.handle_callback(self.cq)
        self.assertEqual(self.marks[0], ('answer', 'Loading…')); self.assertEqual(self.marks[1], ('send', hotspot.FIND_PROMPT))


class TestUpdateAndSecret(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(users=[dict(ROW)], profiles=[{'name': '4000-24Jam', 'on-login': ':put (",remc,3000,1d,4000,,")', 'shared-users': '1'}], active=[])
        hotspot.configure(FakePool(self.api), '123:TEST', {7})
        self.sent, self.deleted, self.edited = [], [], []
        for name, rec in (('answer_callback', lambda *a, **k: {'ok': True}), ('edit_message', lambda *a, **k: {'ok': True})):
            p = patch.object(hotspot, name, rec); p.start(); self.addCleanup(p.stop)
        p = patch.object(hotspot, 'send_screen', lambda c, t, rm=None: self.sent.append(t) or {'ok': True}); p.start(); self.addCleanup(p.stop)
        p = patch.object(hotspot, 'delete_message', lambda c, m: self.deleted.append(m) or {'ok': True}); p.start(); self.addCleanup(p.stop)

    def test_verify_secret(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('TELEGRAM_WEBHOOK_SECRET', None)
            self.assertFalse(hotspot.verify_secret('x'))
        with patch.dict(os.environ, {'TELEGRAM_WEBHOOK_SECRET': 's3cr3t'}):
            self.assertTrue(hotspot.verify_secret('s3cr3t')); self.assertFalse(hotspot.verify_secret('no')); self.assertFalse(hotspot.verify_secret(None))

    def test_entries_and_return_table(self):
        msg = {'text': ' /hotspot ', 'from': {'id': 7}, 'chat': {'id': 7, 'type': 'private'}}
        self.assertTrue(hotspot.handle_update({'message': msg})); self.assertIn('👥 Hotspot', self.sent[-1])
        self.assertTrue(hotspot.handle_update({'message': {**msg, 'from': {'id': 8}}})); self.assertEqual(self.sent[-1], hotspot.TEXT_ADMIN)
        self.assertTrue(hotspot.handle_update({'message': {**msg, 'chat': {'id': -5, 'type': 'group'}}})); self.assertEqual(self.sent[-1], hotspot.TEXT_PRIVATE)
        self.assertFalse(hotspot.handle_update({'message': {'text': '/status', 'from': {'id': 7}, 'chat': {'id': 7, 'type': 'private'}}}))
        self.assertFalse(hotspot.handle_update({'edited_message': {}}))

    def test_find_reply_flow(self):
        prompt = {'message_id': 44, 'from': {'id': 123, 'is_bot': True}, 'text': hotspot.FIND_PROMPT}
        ok = {'message_id': 45, 'from': {'id': 7}, 'chat': {'id': 7, 'type': 'private'}, 'text': ' AB ', 'reply_to_message': prompt}
        self.assertTrue(hotspot.is_find_reply(ok))
        self.assertTrue(hotspot.handle_update({'message': ok}))
        self.assertEqual(self.deleted, [44]); self.assertIn('Users starting "ab"', self.sent[-1])
        bad = {**ok, 'text': 'ab!'}; self.sent.clear(); self.deleted.clear()
        self.assertTrue(hotspot.handle_update({'message': bad}))
        self.assertEqual(self.deleted, [44]); self.assertEqual(self.sent[-1], hotspot.FIND_INVALID)
        self.assertFalse(hotspot.is_find_reply({**ok, 'reply_to_message': {**prompt, 'from': {'id': 999}}}))   # not the bot
        self.assertFalse(hotspot.is_find_reply({k: v for k, v in ok.items() if k != 'reply_to_message'}))
        self.assertFalse(hotspot.is_find_reply({**ok, 'reply_to_message': {**prompt, 'text': 'some other bot message'}}))


class TestAppWebhook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for k, v in {'BOT_TOKEN': '123:TEST', 'ROUTER_HOST': 'x', 'ROUTER_PORT': '8728', 'ROUTER_USER': 'u', 'ROUTER_PASS': 'p', 'ADMIN_IDS': '7'}.items():
            os.environ.setdefault(k, v)
        import logging; logging.disable(logging.CRITICAL)
        import app as botapp; cls.botapp = botapp; cls.client = botapp.app.test_client()

    def test_health_open_and_secret_required(self):
        self.assertEqual(self.client.get('/health').status_code, 200)
        with patch.dict(os.environ, {'TELEGRAM_WEBHOOK_SECRET': 's3'}):
            r = self.client.post('/123:TEST', json={'update_id': 1}); self.assertEqual(r.status_code, 403)
            with patch.object(self.botapp.hotspot, 'handle_update', return_value=False) as hu:
                r2 = self.client.post('/123:TEST', json={'update_id': 1}, headers={'X-Telegram-Bot-Api-Secret-Token': 'bad'}); self.assertEqual(r2.status_code, 403); hu.assert_not_called()
                with patch.object(self.botapp, 'send_message', lambda *a, **k: None):
                    r3 = self.client.post('/123:TEST', json={'update_id': 1, 'message': {'text': '/help', 'from': {'id': 7}, 'chat': {'id': 7, 'type': 'private'}}}, headers={'X-Telegram-Bot-Api-Secret-Token': 's3'})
                self.assertEqual(r3.status_code, 200); hu.assert_called_once()
            with patch.object(self.botapp.hotspot, 'handle_update', return_value=True) as hu2:
                r4 = self.client.post('/123:TEST', json={'update_id': 2}, headers={'X-Telegram-Bot-Api-Secret-Token': 's3'})
            self.assertEqual((r4.status_code, r4.get_json()), (200, {'ok': True}))

    def test_admin_kb_help_and_fail_closed(self):
        labels = [b['text'] for row in self.botapp.ADMIN_KB['keyboard'] for b in row]
        self.assertIn('🎟️ Voucher', labels); self.assertIn('👥 Hotspot', labels)
        self.assertIn('👥 Hotspot', self.botapp.cmd_help(7)); self.assertNotIn('Hotspot', self.botapp.cmd_help(99))
        with patch.object(self.botapp, 'ADMIN_IDS', set()):
            self.assertFalse(self.botapp.is_admin(7))
        self.assertTrue(self.botapp.is_admin(7))


if __name__ == '__main__':
    unittest.main()
