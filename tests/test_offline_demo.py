import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
import unittest

from helpers import ROOT

OUTWARD_TOOLS = ("pi", "gh", "curl", "wget", "ssh", "scp", "npm", "npx", "pip", "pip3", "hc")
EXPECTED_STEPS = [
    "start-coder",
    "coder-evidence",
    "wait-coder",
    "close-coder",
    "start-reviewer",
    "reviewer-evidence",
    "wait-reviewer",
    "ambiguous-send",
    "retry-refused",
    "close-reviewer",
    "worktree-retained",
]
SHA = r"[0-9a-f]{40}"


def snapshot(directory):
    entries = {}
    for path in sorted(directory.rglob("*")):
        relative = str(path.relative_to(directory))
        entries[relative] = path.read_bytes() if path.is_file() else None
    return entries


class OfflineDemoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.deny_bin = self.root / "deny-bin"
        self.deny_bin.mkdir()
        self.outward_log = self.root / "outward.log"
        script = (
            "#!/bin/sh\n"
            f"printf '%s\\n' \"$(basename \"$0\")\" >> {self.outward_log}\n"
            "exit 99\n"
        )
        for name in OUTWARD_TOOLS:
            path = self.deny_bin / name
            path.write_text(script)
            path.chmod(0o755)
        self.home = self.root / "home"
        (self.home / ".pi").mkdir(parents=True)
        (self.home / ".pi/settings.json").write_text('{"sentinel": true}\n')
        (self.home / ".config").mkdir()
        (self.home / ".config/sentinel").write_text("untouched\n")
        self.object_store = self.home / "external-objects"
        self.object_store.mkdir()
        self.demo_tmp = self.home / "demo-temp"
        self.demo_tmp.mkdir()
        self.env = os.environ.copy()
        self.env.update({
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / "xdg-config"),
            "XDG_STATE_HOME": str(self.home / "xdg-state"),
            "XDG_CACHE_HOME": str(self.home / "xdg-cache"),
            "TMPDIR": str(self.demo_tmp),
            "GIT_OBJECT_DIRECTORY": str(self.object_store),
            "PATH": str(self.deny_bin) + os.pathsep + self.env.get("PATH", ""),
        })

    def run_demo(self, trace_path, deadline=60):
        env = {**self.env, "OFFLINE_DEMO_TRACE": str(trace_path)}
        started = time.monotonic()
        proc = subprocess.Popen(
            ["python3", "examples/offline-demo.py"], cwd=ROOT, env=env,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True)
        try:
            stdout, stderr = proc.communicate(timeout=deadline)
        except subprocess.TimeoutExpired:
            try:
                proc.terminate()  # Let the demo kill its active child group.
            except ProcessLookupError:
                pass
            try:
                proc.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.communicate()
            self.fail("offline demo exceeded its 60s process deadline")
        elapsed = time.monotonic() - started
        return proc.returncode, stdout, stderr, elapsed

    def assert_output(self, stdout, stderr):
        self.assertEqual(stderr, "")
        self.assertGreaterEqual(stdout.count("SIMULATED"), 2)
        self.assertNotIn(str(ROOT), stdout)
        self.assertNotIn(str(self.root), stdout)
        self.assertIsNone(re.search(r"(?:^|\s)/(?:tmp|home|var|usr|etc)/\S*", stdout))
        self.assertIsNone(re.search(r"\b\d{4}-\d{2}-\d{2}\b", stdout))
        self.assertIsNone(re.search(r"\b\d{2}:\d{2}:\d{2}\b", stdout))
        steps = re.findall(r"^step (\d+) ([a-z-]+): (.+)$", stdout, re.M)
        self.assertEqual([number for number, _, _ in steps],
                         [str(index) for index in range(1, len(EXPECTED_STEPS) + 1)])
        self.assertEqual([name for _, name, _ in steps], EXPECTED_STEPS)
        detail = {name: text for _, name, text in steps}
        self.assertEqual(detail["start-coder"], "status=prompted")
        self.assertRegex(detail["coder-evidence"],
                         rf"^sha=({SHA}) check=pass artifact=yes result=yes$")
        sha = re.fullmatch(rf"sha=({SHA}) check=pass artifact=yes result=yes",
                           detail["coder-evidence"]).group(1)
        self.assertEqual(detail["wait-coder"], "settled=idle")
        self.assertEqual(detail["close-coder"], "status=closed worktree_retained=yes")
        self.assertEqual(detail["start-reviewer"], "status=prompted mode=read-only-existing")
        self.assertEqual(detail["reviewer-evidence"],
                         f"sha={sha} match=yes check_log=yes verdict=APPROVE")
        self.assertEqual(detail["wait-reviewer"], "settled=idle")
        self.assertEqual(detail["ambiguous-send"],
                         "started=false activity=none attempted_delivery=1 status=prompt-stalled")
        self.assertEqual(detail["retry-refused"], "blocked=ambiguous-prior-send replay=0")
        self.assertEqual(detail["close-reviewer"],
                         "status=closed fixture_owned=only worktree_retained=yes")
        self.assertEqual(detail["worktree-retained"],
                         f"retained=yes branch=agent/api head={sha}")
        self.assertRegex(
            stdout.splitlines()[-1],
            rf"^SIMULATED complete: checked_sha=({SHA}) reviewed_sha=({SHA})$")
        final = re.fullmatch(
            rf"SIMULATED complete: checked_sha=({SHA}) reviewed_sha=({SHA})",
            stdout.splitlines()[-1])
        self.assertEqual(final.group(1), sha)
        self.assertEqual(final.group(2), sha)

    def test_demo_is_deterministic_offline_and_bounded(self):
        before = snapshot(self.home)
        outputs = []
        traces = []
        for index in (1, 2):
            trace = self.root / f"trace-{index}.json"
            code, stdout, stderr, elapsed = self.run_demo(trace)
            self.assertEqual(code, 0, stderr)
            self.assertLess(elapsed, 60)
            self.assertTrue(trace.exists())
            self.assert_output(stdout, stderr)
            outputs.append(stdout)
            traces.append(json.loads(trace.read_text()))

        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(list(self.object_store.iterdir()), [])
        self.assertEqual(list(self.demo_tmp.iterdir()), [])
        self.assertEqual(snapshot(self.home), before)
        self.assertFalse(self.outward_log.exists() and self.outward_log.read_text().strip())

        for trace in traces:
            calls = trace["calls"]
            actions = [call[0] for call in calls]
            self.assertTrue(set(actions) <= {"exec", "run", "get", "wait", "send", "kill", "rm", "keep"})
            self.assertEqual(actions.count("run"), 2)
            self.assertEqual(actions.count("wait"), 4)
            sends = [call for call in calls if call[0] == "send"]
            self.assertEqual(len(sends), 3)
            self.assertEqual(len({call[-1] for call in sends}), 3)
            kills = [call for call in calls if call[0] == "kill"]
            removes = [call for call in calls if call[0] == "rm"]
            self.assertEqual(len(kills), 2)
            self.assertEqual(len(removes), 2)
            self.assertEqual({call[1] for call in kills + removes}, {"t1"})
            self.assertTrue(trace["stalled"])
            self.assertEqual(trace["terminal"]["name"], "demo-review")
            self.assertEqual(trace["terminal"]["state"], "finished")
