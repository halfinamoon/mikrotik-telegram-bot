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


if __name__ == '__main__':
    unittest.main()
