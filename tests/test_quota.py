import datetime, http.server, json, os, sys, tempfile, threading, unittest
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
    def test_account_threshold_uses_best_complete_account(self):
        def account(label, session, weekly):
            return {'label':label, 'providerInstanceId':'claude', 'windows':[
                {'kind':'session', 'usedPercent':session, 'resetsAt':'2026-11-30T12:00:00Z'},
                {'kind':'weekly', 'usedPercent':weekly, 'resetsAt':'2026-12-01T12:00:00Z'}]}
        data = {'version':1, 'accounts':[account('A', 99, 0), account('B', 80, 30)]}
        self.assertEqual(quota.account_status(data, 'claude', 20)[1], 10)
        data['accounts'][1]['windows'][0]['usedPercent'] = 79
        self.assertEqual(quota.account_status(data, 'claude', 20)[1], 0)
        data['accounts'][1]['windows'][0]['usedPercent'] = 100
        data['accounts'][0]['windows'][0]['usedPercent'] = 100
        self.assertEqual(quota.account_status(data, 'claude', 20)[1], 20)
        data['accounts'][0]['windows'].pop()
        self.assertIsNone(quota.account_status(data, 'claude', 20))

    def test_http_source_end_to_end(self):
        payload = json.dumps({'version':1, 'accounts':[{'id':'a', 'label':'A', 'providerInstanceId':'claude', 'windows':[
            {'kind':'session', 'usedPercent':85, 'resetsAt':'2026-12-01T00:00:00Z'},
            {'kind':'weekly', 'usedPercent':60, 'resetsAt':'2026-12-02T00:00:00Z'}]}]}).encode()
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200); self.end_headers(); self.wfile.write(payload)
            def log_message(self, *args): pass
        server = http.server.HTTPServer(('127.0.0.1',0),Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            cfg = {'claude_quota_url':'http://127.0.0.1:%d/usage' % server.server_port,
                   'models':{'verifier':{'instance':'claude'}}, 'claude_quota_low_percent':20}
            self.assertEqual(quota.read_accounts(cfg)[1], 10)
        finally:
            server.shutdown(); thread.join(); server.server_close()

    def test_unknown(self):
        self.assertIsNone(quota.cooldown(['/missing']))

if __name__ == '__main__': unittest.main()
