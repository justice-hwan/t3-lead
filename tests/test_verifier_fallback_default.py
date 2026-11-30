import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'lib'))
import t3lead_config


class VerifierFallbackDefault(unittest.TestCase):
    def load(self, raw):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'config.json')
            with open(path, 'w') as f:
                json.dump(raw, f)
            old = os.environ.get('T3_LEAD_CONFIG')
            os.environ['T3_LEAD_CONFIG'] = path
            try:
                return t3lead_config.load()
            finally:
                if old is None:
                    os.environ.pop('T3_LEAD_CONFIG', None)
                else:
                    os.environ['T3_LEAD_CONFIG'] = old

    def test_defaults_to_first_gpt_lane(self):
        cfg = self.load({'models': {'gpt_lanes': [{'instance': 'codex_personal', 'model': 'm1'}]}})
        self.assertEqual(cfg['verifier_fallback'], {'instance': 'codex_personal', 'model': 'm1'})

    def test_explicit_value_wins(self):
        cfg = self.load({'models': {'gpt_lanes': [{'instance': 'a', 'model': 'm1'}]},
                         'verifier_fallback': {'instance': 'b', 'model': 'm2'}})
        self.assertEqual(cfg['verifier_fallback'], {'instance': 'b', 'model': 'm2'})


if __name__ == '__main__':
    unittest.main()
