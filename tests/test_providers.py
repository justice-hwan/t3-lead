import glob, json, os, pathlib, subprocess, sys, tempfile, unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))
import t3lead_providers as p

class ProvidersTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = pathlib.Path(self.temp.name) / 'config.json'
        self.fixture = ROOT / 'tests/fixtures/providers.json'
        self.path.write_text(json.dumps({'t3_settings': str(self.fixture)}))
        self.env = {**os.environ, 'T3_LEAD_CONFIG': str(self.path)}

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / 'bin/t3lead'), *args], env=self.env, capture_output=True, text=True)

    def test_discover_and_recommend(self):
        result = p.discover(self.fixture)
        self.assertTrue(result['codex_cpa_dev']['cpa']); self.assertTrue(result['proxy']['cpa'])
        self.assertFalse(result['disabled']['enabled']); self.assertIn('codex', result)
        self.assertEqual(p.recommend(result, 'codex'), 'codex_cpa_dev')
        self.assertEqual(p.recommend(result, 'claudeAgent'), 'claude_cpa_dev')

    def test_list_schema(self):
        self.fixture = pathlib.Path(self.temp.name) / 'settings.json'
        self.fixture.write_text(json.dumps({'providers': [{'instanceId': 'x', 'driverKind': 'codex', 'enabled': False}]}))
        self.assertFalse(p.discover(self.fixture)['x']['enabled'])

    def test_set_backup_check_and_force(self):
        before = self.path.read_text()
        r = self.cli('models', 'set', 'gpt_lanes', 'codex_cpa_dev', 'one', 'two')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(self.path.read_text())['models']['gpt_lanes'][1]['model'], 'two')
        self.assertEqual(pathlib.Path(glob.glob(str(self.path) + '.bak-t3lead-*')[0]).read_text(), before)
        self.assertEqual(self.cli('models', 'set', 'gpt_lanes', 'codex', 'three', '--append').returncode, 0)
        self.assertEqual(json.loads(self.path.read_text())['models']['gpt_lanes'][2]['instance'], 'codex')
        self.assertEqual(self.cli('models', 'set', 'lead', 'missing', 'a').returncode, 2)
        self.assertEqual(self.cli('models', 'set', 'lead', 'missing', 'a', '--force').returncode, 0)
        self.assertIn('unknown instance missing', self.cli('models', 'check').stdout)
        self.assertIn('unknown instance missing', self.cli('models').stdout)
        self.assertEqual(self.cli('models', 'set', 'lead', 'disabled', 'a').returncode, 0)
        self.assertIn('disabled instance disabled', self.cli('models', 'check').stdout)

    def test_noninteractive_init_only_proposes(self):
        before = self.path.read_text()
        env = {**self.env, 'T3CODE_THREAD_ID': 'test-thread', 'T3_LEAD_HOME': self.temp.name}
        result = subprocess.run([sys.executable, str(ROOT / 'bin/t3lead'), 'init'], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('models set gpt_lanes codex_cpa_dev', result.stdout)
        self.assertIn('models set lead claude_cpa_dev', result.stdout)
        self.assertEqual(self.path.read_text(), before)

    def test_invalid_rows_can_be_checked_and_repaired(self):
        self.path.write_text(json.dumps({'t3_settings': str(self.fixture), 'models': {'lead': {}}, 'verifier_fallback': None}))
        self.assertIn('lead: invalid model row', self.cli('models', 'check').stdout)
        self.assertEqual(self.cli('models', 'set', 'lead', 'claude_cpa_dev', 'model').returncode, 0)
        self.assertEqual(self.cli('models', 'set', 'verifier_fallback', 'codex_cpa_dev', 'model').returncode, 0)
        self.assertNotIn('invalid model row', self.cli('models', 'check').stdout)

    def test_lead_fallback_and_non_cpa_warning(self):
        self.assertIn('lead fallback', self.cli('models').stdout)
        self.assertIn('codex / gpt-6.1-terra', self.cli('models').stdout)
        self.assertIn('non-CPA instance claudeAgent', self.cli('models', 'check').stdout)
        self.assertEqual(self.cli('models', 'set', 'lead_fallback', 'codex_cpa_dev', 'custom').returncode, 0)
        self.assertEqual(json.loads(self.path.read_text())['lead_fallback']['model'], 'custom')
        self.assertIn('codex_cpa_dev / custom', self.cli('models').stdout)
        self.assertEqual(self.cli('models', 'set', 'lead_fallback', 'missing', 'custom', '--force').returncode, 0)
        self.assertIn('lead_fallback: unknown instance missing', self.cli('models', 'check').stdout)

    def test_atomic_failure_preserves_original(self):
        before = self.path.read_text()
        with patch.object(p.os, 'replace', side_effect=OSError('failed')):
            with self.assertRaises(OSError): p.write_config(str(self.path), {'new': True})
        self.assertEqual(self.path.read_text(), before)
        self.assertFalse(list(self.path.parent.glob('.t3lead-config-*')))

if __name__ == '__main__': unittest.main()
