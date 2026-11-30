import datetime, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'lib'))
import t3lead_quota as quota

class CooldownTests(unittest.TestCase):
    def test_active_expired_and_other_model(self):
        with tempfile.NamedTemporaryFile(mode='w') as f:
            def event(message, provider='claudeAgent', payload_type='result'):
                return '[2026-11-30T08:30:00Z] ' + json.dumps({'provider':provider, 'event': {'direction':'incoming', 'stage':'decoded', 'payload': {'type':payload_type, 'is_error':True, 'api_error_status':429, 'result':message}}}) + '\n'
            f.write(event('All credentials for model claude-sonnet are cooling down (reset after 1h2m3s)'))
            f.write(event('All credentials for model claude-opus are cooling down (reset after 9h)', 'codex'))
            f.write(event('All credentials for model claude-opus are cooling down (reset after 9h)', payload_type='tool_output'))
            f.flush()
            now = datetime.datetime(2026,11,30,9,0,tzinfo=datetime.timezone.utc)
            self.assertEqual(quota.cooldown([f.name], now)[0].isoformat(), '2026-11-30T09:32:03+00:00')
            self.assertIsNone(quota.cooldown([f.name], now + datetime.timedelta(hours=1)))
    def test_unknown(self):
        self.assertIsNone(quota.cooldown(['/missing']))

if __name__ == '__main__': unittest.main()
