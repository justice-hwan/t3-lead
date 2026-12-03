import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'lib'))
import t3lead_config

RULES = os.path.join(os.path.dirname(__file__), '..', 'rules', 'verifier.md')


class LaneDefault(unittest.TestCase):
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

    def rule5(self, cfg):
        text = t3lead_config.render(open(RULES, encoding='utf-8').read(), cfg)
        self.assertNotIn('{{', text)
        lines = [l for l in text.splitlines() if l.startswith('5. ')]
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_gpt_is_the_default(self):
        cfg = self.load({})
        self.assertEqual(cfg['lane_default'], 'gpt')
        self.assertIn('default to GPT lanes', self.rule5(cfg))

    def test_claude_default_renders_claude_rule(self):
        line = self.rule5(self.load({'lane_default': 'claude'}))
        self.assertIn('Claude lanes as the default', line)

    def test_invalid_value_is_rejected(self):
        with self.assertRaises(t3lead_config.ConfigError):
            self.load({'lane_default': 'both'})


if __name__ == '__main__':
    unittest.main()
