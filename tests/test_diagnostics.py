import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT


def git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), "-c", "user.name=Offline",
         "-c", "user.email=offline.invalid", "-c", "commit.gpgsign=false", *args],
        text=True, capture_output=True, check=True).stdout.strip()


def tool_script(name, output):
    return (
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "with open(os.environ['TRACE_FILE'], 'a') as log:\n"
        f"    log.write(json.dumps([{name!r}, sys.argv[1:]]) + '\\n')\n"
        f"print({output!r})\n"
    )


GIT_SHIM = r'''#!/usr/bin/env python3
import json
import os
import sys

with open(os.environ["TRACE_FILE"], "a") as log:
    log.write(json.dumps(["git", sys.argv[1:]]) + "\n")
real = os.environ["REAL_GIT"]
os.execv(real, [real, *sys.argv[1:]])
'''

AUDIT_RUNNER = r'''import json
import os
import runpy
import sys

events = []


def hook(event, args):
    if event == "open":
        try:
            path, mode, flags = args
            events.append(["open", str(path), str(mode), int(flags)])
        except Exception:
            pass
    elif event in ("os.mkdir", "os.remove", "os.rename", "os.rmdir",
                   "os.chmod", "os.chown", "os.symlink", "os.link", "os.truncate"):
        try:
            events.append([event, *[str(arg) for arg in args]])
        except Exception:
            pass


sys.addaudithook(hook)
script = sys.argv[1]
sys.argv = sys.argv[1:]
try:
    runpy.run_path(script, run_name="__main__")
finally:
    with open(os.environ["AUDIT_LOG"], "w") as stream:
        json.dump(events, stream)
'''

READONLY_HC = r'''#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
if args[:1] == ["--json"]:
    args = args[1:]
with open(os.environ["FAKE_HC_CALLS"], "a") as log:
    log.write(json.dumps(args) + "\n")
data = json.loads(Path(os.environ["FAKE_HC_STATE"]).read_text())
if data.get("fail"):
    print("SECRET_UNAVAILABLE_RAW", file=sys.stderr)
    raise SystemExit(1)
if args[:1] != ["get"]:
    raise SystemExit("unexpected fake hc action")
mutate = data.get("mutate_record_on_get")
if mutate:
    path = Path(mutate)
    record = json.loads(path.read_text())
    record["generation"] = int(record.get("generation", 0)) + 1
    replacement = path.with_suffix(".new")
    replacement.write_text(json.dumps(record, indent=2) + "\n")
    replacement.replace(path)
print(json.dumps(data["terminal"]))
'''


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.kit = self.root / "kit"
        (self.kit / "scripts").mkdir(parents=True)
        (self.kit / "extensions").mkdir()
        shutil.copy2(ROOT / "scripts/doctor", self.kit / "scripts/doctor")
        (self.kit / "extensions/guard-rails.ts").write_text("// trusted fixture\n")
        git(self.kit, "init", "-qb", "main")
        git(self.kit, "add", ".")
        git(self.kit, "commit", "-qm", "fixture")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "python3").symlink_to(sys.executable)
        self.trace = self.root / "trace.jsonl"
        self.real_git = shutil.which("git")
        self.write_tool("git", GIT_SHIM)
        self.write_tool("pi", tool_script("pi", "pi 1.10.0\nSECRET_PI_RAW\n"))
        self.write_tool("hc", tool_script("hc", "hc 0.1.23\nSECRET_HC_RAW\n"))
        self.home = self.root / "home"
        (self.home / ".pi/agent").mkdir(parents=True)
        (self.home / ".config/gh").mkdir(parents=True)
        (self.home / ".pi/agent/auth.json").write_text('{"token":"SECRET_AUTH_SENTINEL"}\n')
        (self.home / ".pi/agent/settings.json").write_text('{"theme":"SECRET_SETTINGS_SENTINEL"}\n')
        (self.home / ".config/gh/hosts.yml").write_text("SECRET_GH_HOST_SENTINEL\n")
        self.env = os.environ.copy()
        self.env["PATH"] = str(self.bin)
        self.env["HOME"] = str(self.home)
        self.env["TRACE_FILE"] = str(self.trace)
        self.env["REAL_GIT"] = self.real_git
        self.wrapper = self.root / "audit-run.py"
        self.wrapper.write_text(AUDIT_RUNNER)

    def write_tool(self, name, body):
        path = self.bin / name
        path.write_text(body)
        path.chmod(0o755)
        return path

    def trace_calls(self):
        if not self.trace.exists():
            return []
        return [json.loads(line) for line in self.trace.read_text().splitlines() if line.strip()]

    def reset_trace(self):
        if self.trace.exists():
            self.trace.unlink()

    def run_doctor(self, *args):
        self.reset_trace()
        audit = self.root / "audit.json"
        env = dict(self.env, AUDIT_LOG=str(audit))
        result = subprocess.run(
            [sys.executable, str(self.wrapper), str(self.kit / "scripts/doctor"), *args],
            env=env, text=True, capture_output=True, timeout=30)
        events = json.loads(audit.read_text())
        return result, events, self.trace_calls()

    def assert_no_secret_reads_or_writes(self, events, state):
        sentinels = (str(self.home), str(state))
        write_mask = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC
        existed = state.exists()
        for event in events:
            if event[0] == "open":
                path, _mode, flags = event[1], event[2], event[3]
                self.assertFalse(path.startswith(str(self.home)), f"opened credential path: {path}")
                if path.startswith(str(state)):
                    self.assertTrue(existed, f"opened state path that did not exist: {path}")
                    self.assertFalse(path.endswith(".lock"), f"opened state lock: {path}")
                    self.assertEqual(flags & write_mask, 0, f"write-mode open in state: {path}")
                if path.startswith(str(self.kit)):
                    self.assertEqual(flags & write_mask, 0,
                                     f"write-mode open in checkout: {path}")
            else:
                self.assertFalse(any(sentinel in arg for arg in event[1:] for sentinel in sentinels),
                                 f"mutating event touched protected path: {event}")
        for sentinel in (self.home / ".pi/agent/auth.json", self.home / ".pi/agent/settings.json",
                         self.home / ".config/gh/hosts.yml"):
            self.assertIn("SECRET_", sentinel.read_text())

    def assert_git_read_only(self, calls, complete=True):
        extdir = str(self.kit / "extensions")
        extension_calls = []
        for name, args in calls:
            if name != "git":
                continue
            if args == ["--version"]:
                continue
            self.assertEqual(args[:2], ["-C", extdir], args)
            self.assertIn(args[2], ("ls-files", "diff"), args)
            self.assertNotIn("--write-tree", args)
            extension_calls.append(args)
        self.assertIn(["-C", extdir, "ls-files", "--error-unmatch", "guard-rails.ts"], extension_calls)
        self.assertIn(["-C", extdir, "diff", "--quiet", "HEAD", "--", "."], extension_calls)
        if complete:
            self.assertIn(["-C", extdir, "ls-files", "--others", "--", "."], extension_calls)
        return extension_calls

    def test_doctor_readonly_required_versions_optional_gh_and_first_blocker(self):
        state = self.root / "missing-state"
        result, events, calls = self.run_doctor("--state", str(state))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("hc: ok 0.1.23", result.stdout)
        self.assertIn("pi: ok 1.10.0", result.stdout)
        self.assertRegex(result.stdout, r"git: ok \d+\.\d+")
        self.assertIn("gh: optional missing", result.stdout)
        self.assertIn("forge-free", result.stdout)
        self.assertIn("extensions: ok", result.stdout)
        self.assertIn("state: ok (missing", result.stdout)
        self.assertIn("status: ready", result.stdout)
        self.assertNotIn("SECRET_", result.stdout + result.stderr)
        self.assertFalse(state.exists())
        self.assert_no_secret_reads_or_writes(events, state)
        self.assertEqual([args for name, args in calls if name == "hc"], [["--version"]])
        self.assertEqual([args for name, args in calls if name == "pi"], [["--version"]])
        self.assertEqual([args for name, args in calls if name == "gh"], [])
        self.assert_git_read_only(calls)

        self.write_tool("gh", tool_script("gh", "gh version 2.40.1\nSECRET_GH_RAW\n"))
        result, events, calls = self.run_doctor("--state", str(state))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("gh: optional ok 2.40.1", result.stdout)
        self.assertIn("status: ready", result.stdout)
        self.assertNotIn("SECRET_", result.stdout + result.stderr)
        self.assertEqual([args for name, args in calls if name == "gh"], [["--version"]])
        self.assertFalse(state.exists())
        self.assert_no_secret_reads_or_writes(events, state)

        self.write_tool("hc", (
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            "with open(os.environ['TRACE_FILE'], 'a') as log:\n"
            "    log.write(json.dumps(['hc', sys.argv[1:]]) + '\\n')\n"
            "print('SECRET_HC_FAIL_RAW', file=sys.stderr)\n"
            "raise SystemExit(3)\n"))
        result, events, calls = self.run_doctor("--state", str(state))
        self.assertEqual(result.returncode, 1)
        self.assertIn("hc: blocker hc --version failed", result.stdout)
        self.assertIn("first blocker: hc --version failed", result.stdout)
        self.assertIn("gh: optional ok 2.40.1", result.stdout)
        self.assertNotIn("SECRET_", result.stdout + result.stderr)
        self.assertFalse(state.exists())
        self.assertEqual([args for name, args in calls if name == "hc"], [["--version"]])
        self.assert_no_secret_reads_or_writes(events, state)
        self.write_tool("hc", tool_script("hc", "hc 0.1.23\nSECRET_HC_RAW\n"))

        extension = self.kit / "extensions/guard-rails.ts"
        extension.write_text("// changed fixture\n")
        result, events, calls = self.run_doctor("--state", str(state))
        self.assertEqual(result.returncode, 1)
        self.assertIn("extensions: blocker", result.stdout)
        self.assertIn("uncommitted changes", result.stdout)
        self.assertIn("first blocker: extension directory has uncommitted changes", result.stdout)
        self.assertIn("status: blocked", result.stdout)
        self.assertEqual(extension.read_text(), "// changed fixture\n")
        self.assertFalse(state.exists())
        self.assert_git_read_only(calls, complete=False)
        self.assert_no_secret_reads_or_writes(events, state)

        git(self.kit, "checkout", "--", "extensions/guard-rails.ts")
        (self.bin / "hc").unlink()
        (self.bin / "gh").unlink()
        bad_state = self.root / "bad-state"
        bad_state.mkdir()
        bad_record = bad_state / "broken-coder.json"
        bad_record.write_text("{")
        result, events, calls = self.run_doctor("--state", str(bad_state))
        self.assertEqual(result.returncode, 1)
        self.assertIn("hc: blocker", result.stdout)
        self.assertIn("gh: optional missing", result.stdout)
        self.assertIn("forge-free", result.stdout)
        self.assertIn("state: blocker", result.stdout)
        self.assertIn("invalid lane state", result.stdout)
        self.assertIn("first blocker: hc executable not found on PATH", result.stdout)
        self.assertIn("status: blocked (2 blocker(s)", result.stdout)
        self.assertEqual(bad_record.read_text(), "{")
        self.assertEqual(sorted(path.name for path in bad_state.iterdir()), ["broken-coder.json"])
        self.assertEqual([args for name, args in calls if name == "hc"], [])
        self.assert_no_secret_reads_or_writes(events, bad_state)

        # Valid JSON with invalid lane metadata and a link that is not a lane record.
        self.write_tool("hc", tool_script("hc", "hc 0.1.23"))
        bad_record.write_text('{"status":"prompted"}')
        linked = bad_state / "linked-review.json"
        linked.symlink_to(self.home / ".pi/agent/auth.json")
        result, events, calls = self.run_doctor("--state", str(bad_state))
        self.assertEqual(result.returncode, 1)
        self.assertIn("broken-coder.json, linked-review.json", result.stdout)
        self.assertFalse(any(event[:2] == ["open", str(linked)] for event in events))
        self.assert_no_secret_reads_or_writes(events, bad_state)

        # Early checkpoints are real records even before argv/address exist.
        bad_record.unlink()
        linked.unlink()
        good = dict(status="preparing", role="coder", on=None, terminal=None,
                    worktree="/fixture/api", branch="agent/api", base="main",
                    model="family/model", session="/fixture/api.jsonl",
                    labels={"lane.run": bad_state.name, "lane.role": "coder"})
        bad_record.write_text(json.dumps(good))
        result, _, _ = self.run_doctor("--state", str(bad_state))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        usage = subprocess.run(
            [sys.executable, str(self.kit / "scripts/doctor"), "--bogus"],
            env=self.env, text=True, capture_output=True, timeout=30)
        self.assertEqual(usage.returncode, 2)
        self.assertIn("usage", usage.stderr)


class InspectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "python3").symlink_to(sys.executable)
        hc_path = self.bin / "hc"
        hc_path.write_text(READONLY_HC)
        hc_path.chmod(0o755)
        self.state_file = self.root / "hc-state.json"
        self.calls_file = self.root / "hc-calls.jsonl"
        self.calls_file.write_text("")
        self.env = os.environ.copy()
        self.env["PATH"] = str(self.bin)
        self.env["FAKE_HC_STATE"] = str(self.state_file)
        self.env["FAKE_HC_CALLS"] = str(self.calls_file)

    def calls(self):
        return [json.loads(line) for line in self.calls_file.read_text().splitlines() if line.strip()]

    def reset_calls(self):
        self.calls_file.write_text("")

    def record(self, state, name="demo-api-coder"):
        worktree = str(self.root / "worktrees/api")
        record = dict(
            worktree=worktree, branch="agent/api", base="main", model="family/model",
            role="coder", on="remote",
            session=str(self.root / ".lane-sessions" / state.name / f"{name}.jsonl"),
            terminal="remote/t1",
            labels={"lane.run": state.name, "lane.role": "coder"},
            argv=["pi", "--model", "family/model", "--marker", "ARGV_DO_NOT_PRINT"],
            status="prompted", generation=4)
        path = state / f"{name}.json"
        path.write_text(json.dumps(record, indent=2) + "\n")
        return record, path

    def terminal(self, record, name="demo-api-coder"):
        return dict(address=record["terminal"], name=name, cwd=record["worktree"],
                    argv=record["argv"], labels=record["labels"], state="live",
                    status={"app": "pi", "state": "blocked"},
                    foreground={"cwd": record["worktree"]})

    def run_inspect(self, state, *args, env=None):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/lane"), "--state", str(state), "inspect", *args],
            env=env or self.env, text=True, capture_output=True, timeout=30)

    def test_inspect_reads_only_exact_identity_and_reports_drift(self):
        state = self.root / "run"
        state.mkdir()
        record, path = self.record(state)
        before = path.read_bytes()
        base_terminal = self.terminal(record)
        self.state_file.write_text(json.dumps({"terminal": base_terminal}))

        result = self.run_inspect(state, "demo-api-coder")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recorded:", result.stdout)
        self.assertIn("status=prompted", result.stdout)
        self.assertIn("generation=4", result.stdout)
        self.assertIn("terminal=remote/t1", result.stdout)
        self.assertIn("model=family/model", result.stdout)
        self.assertIn("observed:", result.stdout)
        self.assertIn("status=blocked", result.stdout)
        self.assertIn("(blocked)", result.stdout)
        self.assertIn("identity: match", result.stdout)
        self.assertIn("next: manual check", result.stdout)
        self.assertNotIn("ARGV_DO_NOT_PRINT", result.stdout)
        self.assertNotIn("--marker", result.stdout)
        self.assertEqual(self.calls(), [["get", "remote/t1"]])
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in state.iterdir()), ["demo-api-coder.json"])

        drifts = (("address", "other/t1"), ("name", "replacement"),
                  ("cwd", str(self.root / "wrong")), ("argv", ["other"]),
                  ("labels", {"lane.run": state.name, "lane.role": "review"}),
                  ("die_with_parent", True))
        for field, value in drifts:
            with self.subTest(field=field):
                self.reset_calls()
                terminal = json.loads(json.dumps(base_terminal))
                terminal[field] = value
                self.state_file.write_text(json.dumps({"terminal": terminal}))
                drifted = self.run_inspect(state, "demo-api-coder")
                self.assertEqual(drifted.returncode, 1)
                self.assertIn("recorded:", drifted.stdout)
                self.assertIn("observed:", drifted.stdout)
                self.assertIn("identity: drift", drifted.stdout)
                self.assertIn(field, drifted.stdout)
                self.assertIn("next: manual check", drifted.stdout)
                self.assertNotIn("ARGV_DO_NOT_PRINT", drifted.stdout)
                self.assertNotIn("--marker", drifted.stdout)
                self.assertEqual(self.calls(), [["get", "remote/t1"]])
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(sorted(p.name for p in state.iterdir()), ["demo-api-coder.json"])

    def test_inspect_missing_or_changed_state_does_not_create_lock_or_retry(self):
        absent = self.root / "absent-state"
        result = self.run_inspect(absent, "demo-api-coder")
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing", result.stderr)
        self.assertFalse(absent.exists())
        self.assertEqual(self.calls(), [])

        state = self.root / "run"
        state.mkdir()
        result = self.run_inspect(state, "demo-api-coder")
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing", result.stderr)
        self.assertEqual(list(state.iterdir()), [])
        self.assertEqual(self.calls(), [])

        record, path = self.record(state)
        path.write_text("{")
        malformed_bytes = path.read_bytes()
        result = self.run_inspect(state, "demo-api-coder")
        self.assertEqual(result.returncode, 1)
        self.assertIn("malformed", result.stderr)
        self.assertEqual(path.read_bytes(), malformed_bytes)
        self.assertEqual(sorted(p.name for p in state.iterdir()), ["demo-api-coder.json"])
        self.assertEqual(self.calls(), [])

        path.write_text(json.dumps({"status": "prompted"}))
        wrong_shape = path.read_bytes()
        result = self.run_inspect(state, "demo-api-coder")
        self.assertEqual(result.returncode, 1)
        self.assertIn("malformed", result.stderr)
        self.assertEqual(path.read_bytes(), wrong_shape)
        self.assertEqual(self.calls(), [])

        # Remote records may not resolve a local address or a name selector.
        for address in ("t1", "demo-api-coder", "other/t1"):
            with self.subTest(saved_address=address):
                path.write_text(json.dumps(dict(record, terminal=address)))
                result = self.run_inspect(state, "demo-api-coder")
                self.assertEqual(result.returncode, 1)
                self.assertIn("terminal address", result.stderr)
                self.assertEqual(self.calls(), [])
        path.unlink()
        target = self.root / "outside.json"
        target.write_text(json.dumps(record))
        path.symlink_to(target)
        result = self.run_inspect(state, "demo-api-coder")
        self.assertEqual(result.returncode, 1)
        self.assertIn("malformed", result.stderr)
        self.assertEqual(self.calls(), [])

        changing = self.root / "changing"
        changing.mkdir()
        record, changed_path = self.record(changing)
        before_change = changed_path.read_bytes()
        self.reset_calls()
        self.state_file.write_text(json.dumps({
            "terminal": self.terminal(record),
            "mutate_record_on_get": str(changed_path)}))
        result = self.run_inspect(changing, "demo-api-coder")
        self.assertEqual(result.returncode, 1)
        self.assertIn("changed during inspect", result.stderr)
        self.assertEqual(self.calls(), [["get", "remote/t1"]])
        self.assertNotEqual(changed_path.read_bytes(), before_change)
        self.assertEqual(int(json.loads(changed_path.read_text())["generation"]), 5)
        self.assertEqual(sorted(p.name for p in changing.iterdir()), ["demo-api-coder.json"])

        unreachable = self.root / "unreachable"
        unreachable.mkdir()
        record, unreachable_path = self.record(unreachable)
        unreachable_bytes = unreachable_path.read_bytes()
        self.reset_calls()
        self.state_file.write_text(json.dumps({"terminal": self.terminal(record), "fail": True}))
        result = self.run_inspect(unreachable, "demo-api-coder")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unreachable", result.stderr)
        self.assertNotIn("SECRET_UNAVAILABLE_RAW", result.stdout + result.stderr)
        self.assertEqual(self.calls(), [["get", "remote/t1"]])
        self.assertEqual(unreachable_path.read_bytes(), unreachable_bytes)
        self.assertEqual(sorted(p.name for p in unreachable.iterdir()), ["demo-api-coder.json"])

        self.reset_calls()
        self.state_file.write_text(json.dumps({"terminal": []}))
        result = self.run_inspect(unreachable, "demo-api-coder")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unreadable", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.calls(), [["get", "remote/t1"]])

        self.reset_calls()
        invalid_name = self.run_inspect(absent, "../bad-coder")
        self.assertEqual(invalid_name.returncode, 2)
        self.assertFalse(absent.exists())
        missing_name = self.run_inspect(absent)
        self.assertEqual(missing_name.returncode, 2)
        self.assertFalse(absent.exists())
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
