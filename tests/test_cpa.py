import contextlib, http.server, io, json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'lib'))
import t3lead_quota as quota

class Server(http.server.BaseHTTPRequestHandler):
    secret = 'example-management-secret'
    mode = 'ok'
    requests = []
    def log_message(self, *args): pass
    def reply(self, body, status=200):
        self.send_response(status); self.end_headers(); self.wfile.write(json.dumps(body).encode())
    def do_GET(self):
        if self.headers.get('Authorization') != 'Bearer '+self.secret or self.mode == 'reject': return self.reply({},401)
        self.reply({'files':[{'type':'claude','email':'nd@example.test','auth_index':'one'}, {'type':'codex','auth_index':'two'}]})
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.requests.append(body)
        if self.headers.get('Authorization') != 'Bearer '+self.secret: return self.reply({},401)
        self.reply({'status_code':200,'body':json.dumps({'five_hour':{'utilization':85,'resets_at':'2026-12-01T00:00:00Z'},'seven_day':{'utilization':30,'resets_at':'2026-12-02T00:00:00Z'}})})

class CpaTests(unittest.TestCase):
    def test_cpa_priority_output_and_secret_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            key = os.path.join(d,'key')
            with open(key,'w') as f: f.write(Server.secret)
            httpd=http.server.HTTPServer(('127.0.0.1',0),Server); thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
            cfg={'cpa_management_url':'http://127.0.0.1:%d'%httpd.server_port,'cpa_management_key_file':key,
                 'models':{'verifier':{'instance':'claude'}},'claude_quota_low_percent':20,'real_home':d}
            output=io.StringIO(); errors=io.StringIO()
            try:
                with contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors): status=quota.report(cfg)
                self.assertEqual(status,10);self.assertIn('ND: session 15%',output.getvalue())
                self.assertNotIn(Server.secret,output.getvalue()+errors.getvalue())
                self.assertEqual(Server.requests[-1]['header']['Authorization'],'Bearer $TOKEN$')
                Server.mode='reject';output=io.StringIO();errors=io.StringIO()
                with contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors): status=quota.report(cfg)
                self.assertEqual(status,0);self.assertIn('CPA quota unavailable',errors.getvalue())
                self.assertNotIn(Server.secret,output.getvalue()+errors.getvalue())
            finally:
                Server.mode='ok'; httpd.shutdown();thread.join();httpd.server_close()

if __name__ == '__main__': unittest.main()
