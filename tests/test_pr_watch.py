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
else:
    s['polls'] += 1
    if s.get('move_poll') and s['polls'] >= 2:
        s['head'] = 'bbbbbbbbbbbbbbbb'
    print(s['head'])
    if s['polls'] > s.get('empty', 0):
        for name, conclusion in s.get('checks', [['ci', 'SUCCESS']]):
            print(name + '\\t' + conclusion + '\\thttps://example.org/' + name)
p.write_text(json.dumps(s))
'''


class PrWatchTest(unittest.TestCase):
    def run_watch(self, extra=(), **state):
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
                                     '--gate', 'merge gate', *extra], env=env, capture_output=True, text=True)
            return result, json.loads(path.read_text())

    def test_delayed_success(self):
        result, state = self.run_watch(empty=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(state['polls'], 4)  # initial, two empty polls, final snapshot
        self.assertEqual(state['watched'], 1)
        self.assertEqual(state['messages'], [['send', 't1', 'PR-WATCH owner/repo#12 head aaaaaaa: ci=SUCCESS https://example.org/ci']])

    def test_failure_and_gate(self):
        result, state = self.run_watch(watch_status=1, checks=[['ci', 'FAILURE'], ['merge gate', 'FAILURE']])
        self.assertEqual(result.returncode, 1)
        self.assertIn('ci=FAILURE merge gate=FAILURE(needs approval?)', state['messages'][0][2])

    def test_push_during_final_report_is_a_move_not_evidence(self):
        result, state = self.run_watch(move_watch=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(state['messages']), 1)
        message = state['messages'][0][2]
        self.assertIn('head aaaaaaa -> bbbbbbb', message)
        self.assertNotIn('SUCCESS', message)
        self.assertNotIn('ci=', message)

    def test_head_moved_before_checks(self):
        result, state = self.run_watch(move_poll=True, empty=5)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(state['watched'], 0)
        self.assertIn('aaaaaaa -> bbbbbbb', state['messages'][0][2])

    def test_custom_check_name(self):
        result, state = self.run_watch(('--check', 'build'), checks=[['build', 'SUCCESS']])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('build=SUCCESS https://example.org/build', state['messages'][0][2])

    def test_no_job_named_ci(self):
        result, state = self.run_watch(checks=[['build', 'SUCCESS']])
        self.assertEqual(result.returncode, 5)
        self.assertIn('not registered', result.stderr)
        self.assertIn('build', result.stderr)
        self.assertEqual(state['messages'], [])

    def test_no_checks_configured(self):
        result, state = self.run_watch(checks=[])
        self.assertEqual(result.returncode, 4)
        self.assertIn('No checks configured', result.stderr)
        self.assertEqual(state['messages'], [])

    def test_forge_errors(self):
        for options in ({'error': True}, {'watch_error': True}):
            with self.subTest(options=options):
                result, state = self.run_watch(**options)
                self.assertEqual(result.returncode, 3)
                self.assertEqual(state['messages'], [])

    def test_usage(self):
        result = subprocess.run([str(SCRIPT)], capture_output=True)
        self.assertEqual(result.returncode, 2)
