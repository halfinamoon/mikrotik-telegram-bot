import unittest, hotspot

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


if __name__ == '__main__':
    unittest.main()
