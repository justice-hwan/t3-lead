import datetime, importlib.util, json, pathlib, subprocess, sys, tempfile, unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('role', ROOT / 'hooks/role.py')
role = importlib.util.module_from_spec(spec); spec.loader.exec_module(role)

class LeadWarningTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.patch = patch.object(role, 'ROLES', self.temp.name); self.patch.start(); self.addCleanup(self.patch.stop)
        self.now = datetime.datetime.now(datetime.timezone.utc)
        self.a = (self.now + datetime.timedelta(hours=2)).isoformat()
        self.b = (self.now + datetime.timedelta(days=2)).isoformat()
    def row(self, session, weekly, a=None, b=None):
        return ('A', {'session': (session, a or self.a), 'weekly': (weekly, b or self.b)})
    def test_all_accounts_must_be_constrained(self):
        self.assertIsNone(role.lead_decision([self.row(10, 80), self.row(11, 6)], 10, 5))
        self.assertEqual(role.lead_decision([self.row(10, 80), self.row(80, 5)], 10, 5), [self.a, self.b])
        self.assertIsNone(role.lead_decision([self.row(11, 6)], 10, 5))
    def test_dedupe_and_new_reset(self):
        def reply(resets): return subprocess.CompletedProcess([], 0, json.dumps({'resets': resets}), '')
        with patch.object(role.subprocess, 'run', return_value=reply([self.a])) as run:
            self.assertIn(self.a, role.lead_warning('lead'))
            self.assertIsNone(role.lead_warning('lead')); self.assertEqual(run.call_count, 1)
        with patch.object(role.time, 'time', return_value=role.time.time()+301), patch.object(role.subprocess, 'run', return_value=reply([self.b])):
            self.assertIn(self.b, role.lead_warning('lead'))
    def test_timeout_and_error_are_silent(self):
        for error in (subprocess.TimeoutExpired('worker', 2), OSError('failure'), ValueError('bad')):
            with patch.object(role.subprocess, 'run', side_effect=error): self.assertIsNone(role.lead_warning('lead'))
    def test_missing_or_expired_reset(self):
        self.assertIsNone(role.lead_decision([('x', {'session': (1, None), 'weekly': (50, self.b)})], 10, 5))
        self.assertIsNone(role.lead_decision([self.row(1, 50, a=(self.now-datetime.timedelta(seconds=1)).isoformat())], 10, 5))

if __name__ == '__main__': unittest.main()
