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


if __name__ == '__main__':
    unittest.main()
