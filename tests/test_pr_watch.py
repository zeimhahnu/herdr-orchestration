import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/pr-watch'

FAKE = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
p = Path(os.environ['FAKE_STATE'])
s = json.loads(p.read_text())
a = sys.argv[1:]
if Path(sys.argv[0]).name == 'hc':
    s['messages'].append(a)
elif Path(sys.argv[0]).name == 'sleep':
    pass
elif a[:2] == ['pr', 'checks']:
    s['watched'] += 1
    if s.get('watch_error'):
        print('forge error', file=sys.stderr)
        sys.exit(1)
    if s.get('move_watch'):
        s['head'] = 'bbbbbbbbbbbbbbbb'
    p.write_text(json.dumps(s))
    sys.exit(s.get('watch_status', 0))
elif s.get('error'):
    print('forge error', file=sys.stderr)
    sys.exit(1)
elif 'headRefOid,statusCheckRollup' in a:
    s['polls'] += 1
    if s.get('move_poll'):
        s['head'] = 'bbbbbbbbbbbbbbbb'
    print(s['head'] + '\\t' + str(int(s['polls'] > s.get('empty', 0))))
elif 'headRefOid' in a:
    print(s['head'])
elif 'detailsUrl' in a[-1]:
    print('https://example.org/ci')
else:
    for name, conclusion in s.get('checks', [['ci', 'SUCCESS']]):
        print(name + '\\t' + conclusion)
p.write_text(json.dumps(s))
'''


class PrWatchTest(unittest.TestCase):
    def run_watch(self, **state):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('gh', 'hc', 'sleep'):
                f = root / name
                f.write_text(FAKE)
                f.chmod(0o755)
            data = {'head': 'aaaaaaaaaaaaaaaa', 'polls': 0, 'watched': 0, 'messages': []}
            data.update(state)
            path = root / 'state.json'
            path.write_text(json.dumps(data))
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ['PATH'], FAKE_STATE=str(path))
            result = subprocess.run([str(SCRIPT), 'owner/repo', '12', 't1', '--interval', '1',
                                     '--gate', 'merge gate'], env=env, capture_output=True, text=True)
            return result, json.loads(path.read_text())

    def test_delayed_success(self):
        result, state = self.run_watch(empty=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(state['polls'], 3)
        self.assertEqual(state['watched'], 1)
        self.assertEqual(state['messages'], [['send', 't1', 'PR-WATCH owner/repo#12 head aaaaaaa: ci=SUCCESS https://example.org/ci']])

    def test_failure_and_gate(self):
        result, state = self.run_watch(watch_status=1, checks=[['ci', 'FAILURE'], ['merge gate', 'FAILURE']])
        self.assertEqual(result.returncode, 0)
        self.assertIn('ci=FAILURE merge gate=FAILURE(needs approval?)', state['messages'][0][2])

    def test_moved_head(self):
        result, state = self.run_watch(move_watch=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn('head moved to bbbbbbb', state['messages'][0][2])

    def test_head_moved_before_checks(self):
        result, state = self.run_watch(move_poll=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(state['watched'], 0)
        self.assertIn('head moved to bbbbbbb', state['messages'][0][2])

    def test_error_and_timeout(self):
        for options in ({'error': True}, {'watch_error': True}, {'empty': 100}):
            with self.subTest(options=options):
                result, state = self.run_watch(**options)
                self.assertEqual(result.returncode, 3)
                self.assertEqual(state['messages'], [])

    def test_usage(self):
        result = subprocess.run([str(SCRIPT)], capture_output=True)
        self.assertEqual(result.returncode, 2)
