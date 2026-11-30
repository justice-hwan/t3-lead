import datetime, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'lib'))
import t3lead_quota as quota

class CooldownTests(unittest.TestCase):
    def test_active_expired_and_other_model(self):
        with tempfile.NamedTemporaryFile(mode='w') as f:
            f.write('[2026-11-30T08:30:00Z] All credentials for model claude-sonnet are cooling down (reset after 1h2m3s)\n')
            f.write('[2026-11-30T08:30:00Z] All credentials for model gpt-test are cooling down (reset after 9h)\n')
            f.flush()
            now = datetime.datetime(2026,11,30,9,0,tzinfo=datetime.timezone.utc)
            self.assertEqual(quota.cooldown([f.name], now)[0].isoformat(), '2026-11-30T09:32:03+00:00')
            self.assertIsNone(quota.cooldown([f.name], now + datetime.timedelta(hours=1)))
    def test_unknown(self):
        self.assertIsNone(quota.cooldown(['/missing']))

if __name__ == '__main__': unittest.main()
