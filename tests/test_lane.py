import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from helpers import ROOT, module

lane = module("lane", ROOT / "scripts/lane")


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), "-c", "user.name=Offline",
                           "-c", "user.email=offline.invalid",
                           "-c", "commit.gpgsign=false", *args],
                          text=True, capture_output=True, check=True).stdout.strip()


class LaneTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "file").write_text("fixture")
        git(self.repo, "init", "-qb", "main")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "fixture")
        self.kit = self.root / "kit"
        (self.kit / "extensions").mkdir(parents=True)
        (self.kit / "extensions/guard-rails.ts").write_text("// trusted")
        git(self.kit, "init", "-qb", "main")
        git(self.kit, "add", ".")
        git(self.kit, "commit", "-qm", "fixture")
        self.fake = self.root / "fake.json"
        self.fake.write_text("{}")
        bindir = self.root / "bin"
        bindir.mkdir()
        (bindir / "hc").symlink_to(ROOT / "tests/fake-hc")
        self.enterContext(patch.dict(os.environ, {"PATH": str(bindir)+os.pathsep+os.environ["PATH"],
                                                "FAKE_HC_STATE": str(self.fake)}))
        self.enterContext(patch.object(lane, "ROOT", self.kit))
        self.state = self.root / "run"
        self.state.mkdir()
        self.prompt = self.root / "brief.md"
        self.prompt.write_text("Implement ordinary text; `backticks` and $(data) are data.")
        self.args = argparse.Namespace(state=self.state, name="demo-api-coder", prompt=self.prompt,
                                       checkout=str(self.repo), worktree=str(self.root / "wt"),
                                       branch="agent/api", base="main", model="family/model",
                                       existing=False, on=None, ext=[])

    def fake_data(self):
        return json.loads(self.fake.read_text())

    def update(self, **changes):
        data = self.fake_data()
        data.update(changes)
        self.fake.write_text(json.dumps(data))

    def settle(self):
        data = self.fake_data()
        data["terminal"]["status"]["state"] = "idle"
        self.fake.write_text(json.dumps(data))

    def calls(self, action):
        return [call for call in self.fake_data().get("calls", []) if call[0] == action]

    def test_start_pins_session_guard_labels_and_argv(self):
        lane.start(self.args)
        data = lane.load(self.args)
        self.assertEqual(data["status"], "prompted")
        self.assertEqual(data["labels"], {"lane.run": "run", "lane.role": "coder"})
        self.assertIn("--session", data["argv"])
        self.assertIn(str(self.kit / "extensions/guard-rails.ts"), data["argv"])
        self.assertEqual(git(self.root / "wt", "branch", "--show-current"), "agent/api")
        self.assertEqual(self.calls("send")[0][-1], self.prompt.read_text())
        self.assertNotIn("sh", data["argv"])

    def test_start_reentry_never_duplicates(self):
        lane.start(self.args)
        with self.assertRaisesRegex(RuntimeError, "already recorded"):
            lane.start(self.args)
        self.assertEqual(len(self.calls("run")), 1)

    def test_messages_before_start_and_wait_do_not_resend(self):
        self.update(messages=2)
        lane.start(self.args)
        self.update(messages=2)
        with patch("sys.argv", ["lane", "--state", str(self.state), "wait", self.args.name]), \
                contextlib.redirect_stdout(io.StringIO()):
            lane.main()
        self.assertEqual(len(self.calls("wait")), 6)
        self.assertEqual(len(self.calls("send")), 1)

    def test_message_deadline_is_not_reset(self):
        with patch.object(lane, "hc", return_value={"terminal": "t1", "reason": "message"}), patch.object(
                lane.time, "monotonic", side_effect=[0, 0, 61]):
            with self.assertRaisesRegex(RuntimeError, "timeout"):
                lane.wait_terminal("t1")

    def test_wait_subprocess_timeout_covers_the_whole_deadline(self):
        # A quiet task that settles after 180 s; the fake transport enforces the
        # subprocess timeout without sleeping.
        seen = []

        def run(argv, text, capture_output, timeout):
            seen.append((argv, timeout))
            if argv[2] == "wait":
                if timeout < 180:
                    raise subprocess.TimeoutExpired(argv, timeout)
                return subprocess.CompletedProcess(argv, 0, json.dumps(
                    {"terminal": "t1", "reason": "status", "status": "idle"}), "")
            return subprocess.CompletedProcess(argv, 0, "{}", "")

        with patch.object(lane.subprocess, "run", run):
            self.assertEqual(lane.wait_terminal("t1", 3600)["reason"], "status")
            lane.hc("get", "t1")
        wait, get = seen
        self.assertIn("3600", wait[0])
        self.assertGreaterEqual(wait[1], 3600)
        self.assertEqual(get[1], lane.SHORT_TIMEOUT)

    def test_wait_rejects_other_target_and_blocked(self):
        with patch.object(lane, "hc", return_value={"terminal": "t2", "reason": "status"}):
            with self.assertRaisesRegex(RuntimeError, "target changed"):
                lane.wait_terminal("t1")
        lane.start(self.args)
        self.update(wait_reason="blocked")
        with patch("sys.argv", ["lane", "--state", str(self.state), "wait", self.args.name]), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "not settled"):
                lane.main()

    def test_send_stalled_is_not_replayed(self):
        lane.start(self.args)
        self.settle()
        self.update(stalled=True)
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            lane.send(self.args)
        with self.assertRaisesRegex(RuntimeError, "ambiguous prior"):
            lane.send(self.args)
        self.assertEqual(len(self.calls("send")), 2)
        self.assertEqual(lane.load(self.args)["status"], "prompt-stalled")

    def test_followup_file_is_sent_once(self):
        lane.start(self.args)
        self.settle()
        self.prompt.write_text("Continue this exact session.")
        lane.send(self.args)
        self.assertEqual(self.calls("send")[-1][-1], self.prompt.read_text())

    def test_prompt_command_and_blank_rejected_before_tools(self):
        for text in ("", "  ", "!echo no", "\n /quit", " !!no"):
            self.prompt.write_text(text)
            with self.subTest(text=text), patch.object(lane, "hc") as hc, patch.object(lane, "execute") as execute:
                with self.assertRaises(ValueError):
                    lane.start(self.args)
                with self.assertRaises(ValueError):
                    lane.send(self.args)
                hc.assert_not_called()
                execute.assert_not_called()

    def test_existing_reviewer_checks_branch_and_clean_tree(self):
        lane.start(self.args)
        self.settle()
        self.args.name = "demo-api-review"
        self.args.existing = True
        self.args.branch = "agent/wrong"
        with self.assertRaisesRegex(RuntimeError, "branch mismatch"):
            lane.start(self.args)
        self.assertEqual(len(self.calls("run")), 1)

    def test_existing_reviewer_shares_only_settled_coder(self):
        lane.start(self.args)
        self.args.name = "demo-api-review"
        self.args.existing = True
        with self.assertRaisesRegex(RuntimeError, "not settled"):
            lane.start(self.args)
        self.settle()
        lane.start(self.args)
        self.assertEqual(lane.load(self.args)["role"], "review")

    def test_existing_dirty_worktree_refused(self):
        lane.start(self.args)
        self.settle()
        (self.root / "wt/file").write_text("dirty")
        self.args.name = "demo-api-review"
        self.args.existing = True
        with self.assertRaisesRegex(RuntimeError, "dirty"):
            lane.start(self.args)

    def test_invalid_branch_before_creation(self):
        for branch in ("main", "agent/../bad", "-option"):
            self.args.branch = branch
            with self.assertRaises((RuntimeError, ValueError)):
                lane.start(self.args)
        self.assertFalse((self.root / "wt").exists())

    def test_name_validation_via_cli(self):
        for name in ("../bad-coder", "Upper-coder", "a"*33+"-coder", "coder", "-x-review"):
            with patch("sys.argv", ["lane", "--state", str(self.state), "close", name]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    lane.main()

    def test_close_not_settled_is_kill_rm_closed_and_idempotent(self):
        lane.start(self.args)  # Fake is still working, not settled.
        lane.close(self.args)
        self.assertEqual(lane.load(self.args)["status"], "closed")
        self.assertEqual([c[0] for c in self.fake_data()["calls"] if c[0] in ("kill", "rm")], ["kill", "rm"])
        lane.close(self.args)
        self.assertEqual(len(self.calls("kill")), 1)
        self.assertTrue((self.root / "wt/file").exists())
        self.assertEqual(git(self.root / "wt", "branch", "--show-current"), "agent/api")

    def test_close_absent_is_noop(self):
        lane.close(self.args)
        self.assertEqual(self.calls("kill"), [])

    def test_changed_identity_never_killed_or_prompted(self):
        for field, value in (("name", "other"), ("cwd", "/wrong"), ("argv", ["other"]),
                             ("labels", {}), ("address", "t2"), ("die_with_parent", True)):
            with self.subTest(field=field):
                # Restore the original before each independent identity mutation.
                if not (self.state / (self.args.name+".json")).exists():
                    lane.start(self.args)
                data = self.fake_data()
                original = json.loads(json.dumps(data["terminal"]))
                data["terminal"][field] = value
                self.fake.write_text(json.dumps(data))
                with self.assertRaisesRegex(RuntimeError, "identity"):
                    lane.close(self.args)
                self.assertEqual(self.calls("kill"), [])
                self.update(terminal=original)

    def test_reviewer_record_blocks_coder_followup(self):
        lane.start(self.args)
        self.settle()
        reviewer = {**lane.load(self.args), "role": "review", "status": "prompted"}
        (self.state / "demo-api-review.json").write_text(json.dumps(reviewer))
        with self.assertRaisesRegex(RuntimeError, "reviewer still owns"):
            lane.send(self.args)
        self.assertEqual(len(self.calls("send")), 1)

    def test_existing_subdirectory_is_not_worktree_root(self):
        self.args.worktree = str(self.repo / "subdir")
        Path(self.args.worktree).mkdir()
        self.args.branch = "agent/api"
        git(self.repo, "checkout", "-qb", "agent/api")
        self.args.name = "demo-api-review"
        self.args.existing = True
        with self.assertRaisesRegex(RuntimeError, "worktree root"):
            lane.start(self.args)

    def test_foreground_cwd_blocks_send(self):
        lane.start(self.args)
        self.settle()
        data = self.fake_data()
        data["terminal"]["foreground"]["cwd"] = "/wrong"
        self.update(terminal=data["terminal"])
        with self.assertRaisesRegex(RuntimeError, "cwd changed"):
            lane.send(self.args)
        self.assertEqual(len(self.calls("send")), 1)

    def test_ls_outputs_recorded_lanes(self):
        lane.start(self.args)
        stream = io.StringIO()
        with patch("sys.argv", ["lane", "--state", str(self.state), "ls"]), contextlib.redirect_stdout(stream):
            lane.main()
        self.assertEqual(json.loads(stream.getvalue())["name"], self.args.name)

    def test_remote_exec_and_qualified_address(self):
        self.args.on = "remote"
        self.args.ext = [str(self.kit / "extensions/guard-rails.ts")]
        lane.start(self.args)
        self.assertEqual(lane.load(self.args)["terminal"], "remote/t1")
        self.assertTrue(self.calls("exec"))
        self.assertIn("--on", self.calls("run")[0])
        lane.close(self.args)
        self.assertEqual(self.calls("kill")[0][1], "remote/t1")

    def test_remote_requires_guard_and_absolute_paths(self):
        self.args.on = "remote"
        with self.assertRaisesRegex(ValueError, "require --ext"):
            lane.start(self.args)
        self.args.ext = ["relative.ts"]
        with self.assertRaisesRegex(ValueError, "absolute"):
            lane.start(self.args)

    def test_extension_integrity_dirty_staged_untracked_ignored(self):
        for kind in ("dirty", "staged", "untracked", "ignored"):
            with self.subTest(kind=kind):
                hook = self.kit / "extensions/guard-rails.ts"
                hook.write_text("// trusted")
                git(self.kit, "reset", "-q", "HEAD", "--", ".")
                extra = self.kit / "extensions/extra"
                if extra.exists():
                    extra.unlink()
                if kind in ("dirty", "staged"):
                    hook.write_text("// changed")
                    if kind == "staged":
                        git(self.kit, "add", ".")
                else:
                    extra.write_text("extra")
                    if kind == "ignored":
                        (self.kit / ".git/info/exclude").write_text("extensions/extra\n")
                with self.assertRaises(RuntimeError):
                    lane.verify_extensions(None, [str(hook)])
                self.assertEqual(self.calls("run"), [])
