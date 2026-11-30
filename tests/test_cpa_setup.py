import json, os, stat, subprocess, tempfile, unittest
CLI = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'bin', 't3lead'))

class SetupTests(unittest.TestCase):
    def test_key_file_and_config_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            source=os.path.join(d,'secret-input'); key='a-test-key-never-printed'
            with open(source,'w') as f: f.write(key)
            config=os.path.join(d,'config.json')
            with open(config,'w') as f: json.dump({'real_home':d,'home':d},f)
            env={**os.environ,'T3_LEAD_HOME':d,'T3_LEAD_CONFIG':config}
            r=subprocess.run([CLI,'cpa-setup','--key-file',source,'--url','http://127.0.0.1:1234'],env=env,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertNotIn(key,r.stdout+r.stderr)
            with open(config) as f: saved=json.load(f)
            path=saved['cpa_management_key_file']
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode),0o600)
            with open(path) as f: self.assertEqual(f.read().strip(),key)
            self.assertNotIn(key,json.dumps(saved))
            r=subprocess.run([CLI,'cpa-setup','--skip'],env=env,capture_output=True,text=True)
            self.assertEqual(r.returncode,0)

if __name__ == '__main__': unittest.main()
