import json, os, sqlite3, subprocess, tempfile, unittest

CLI = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'bin', 't3lead'))

class CapacityTests(unittest.TestCase):
    def test_running_and_waiting_ledger_and_fallback_instance(self):
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, 'state'); os.makedirs(os.path.join(state, 'tasks')); os.makedirs(os.path.join(state, 'roles'))
            db = sqlite3.connect(os.path.join(d, 'statev2.sqlite'))
            db.execute('CREATE TABLE orchestration_v2_projection_runs (thread_id TEXT, ordinal INT, status TEXT, provider_instance_id TEXT)')
            db.executemany('INSERT INTO orchestration_v2_projection_runs VALUES (?, ?, ?, ?)', [('a',1,'completed','claude'), ('b',1,'completed','gpt')]); db.commit(); db.close()
            for tid in ('a', 'b'):
                with open(os.path.join(state, 'tasks', tid+'.json'), 'w') as f: json.dump({'id':tid,'state':'working','verifier':tid,'created':'2026'}, f)
            cfg = os.path.join(d,'config.json')
            with open(cfg,'w') as f: json.dump({'home':d, 't3_settings':os.path.join(d,'settings.json'), 'claude_verifier_max':1, 'models':{'verifier':{'instance':'claude','model':'test'}}}, f)
            result = subprocess.run([CLI,'verifier-capacity'], env={**os.environ,'T3_LEAD_CONFIG':cfg,'T3_LEAD_HOME':d}, capture_output=True, text=True)
            self.assertEqual(result.returncode, 10, result.stderr)
            self.assertIn('1/1', result.stdout)

if __name__ == '__main__': unittest.main()
