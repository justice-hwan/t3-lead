import importlib.util, json, os, sqlite3, tempfile, unittest

spec = importlib.util.spec_from_file_location('role', os.path.join(os.path.dirname(__file__), '..', 'hooks', 'role.py'))
role = importlib.util.module_from_spec(spec)
spec.loader.exec_module(role)

class CodexThreadTests(unittest.TestCase):
    def test_unique_native_mapping_and_ambiguity(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'statev2.sqlite')
            db = sqlite3.connect(path)
            db.execute('CREATE TABLE orchestration_v2_projection_provider_threads (thread_id TEXT, driver TEXT, payload_json TEXT)')
            payload = json.dumps({'nativeThreadRef': {'nativeId': 'native-1'}})
            db.execute('INSERT INTO orchestration_v2_projection_provider_threads VALUES (?, ?, ?)', ('t3-1', 'codex', payload))
            db.commit()
            self.assertEqual(role.codex_thread_id({'session_id': 'native-1'}, path), 't3-1')
            self.assertEqual(role.codex_thread_id({'session_id': 'other'}, path), '')
            db.execute('INSERT INTO orchestration_v2_projection_provider_threads VALUES (?, ?, ?)', ('t3-2', 'codex', payload))
            db.commit()
            self.assertEqual(role.codex_thread_id({'session_id': 'native-1'}, path), '')
            db.close()
    def test_missing_db(self):
        self.assertEqual(role.codex_thread_id({'thread_id':'x'}, '/missing'), '')

if __name__ == '__main__': unittest.main()
