import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, module

compact = module("compact", ROOT / "scripts/half-compact")


class CompactTests(unittest.TestCase):
    def test_numeric_k_m_and_exact_selectors(self):
        output = "provider model context\na one 200K\nb two 1M\na three 100001\nb four 1.5M\n"
        self.assertEqual(compact.overrides(output, ["a"]), {
            "a/one": {"reserveTokens": 100000}, "a/three": {"reserveTokens": 50000}})
        self.assertEqual(compact.overrides(output, ["b/two", "b/four"]), {
            "b/two": {"reserveTokens": 500000}, "b/four": {"reserveTokens": 750000}})

    def test_missing_and_malformed_models_are_errors(self):
        for output, selectors in [("a one unknown", ["a"]), ("a one 0", ["a"]), ("a one 100K", ["b"])]:
            with self.assertRaises(ValueError):
                compact.overrides(output, selectors)

    def fixture(self, root):
        binary = root / "pi"
        binary.write_text('#!/bin/sh\nprintf "provider model context\\na one 1M\\n"\n')
        binary.chmod(0o755)
        return {**os.environ, "PATH": str(root)+os.pathsep+os.environ["PATH"]}

    def test_dry_run_then_apply_preserves_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "settings.json"
            before = {"theme": "custom", "compaction": {"modelOverrides": {"a/one": {"keepRecentTokens": 123}, "b/two": {"reserveTokens": 10}}}}
            settings.write_text(json.dumps(before))
            argv = [str(ROOT / "scripts/half-compact"), "a", "--settings", str(settings)]
            result = subprocess.run([*argv, "--dry-run"], env=self.fixture(root), text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(settings.read_text()), before)
            preview = json.loads(result.stdout)
            self.assertEqual(preview["modelOverrides"]["a/one"], {"keepRecentTokens": 123, "reserveTokens": 500000})
            result = subprocess.run(argv, env=self.fixture(root), text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(settings.read_text())["compaction"], preview)
            self.assertEqual(json.loads(settings.read_text())["theme"], "custom")
            self.assertNotIn("deviceId", result.stdout)
            self.assertNotIn("theme", result.stdout)

    def test_bad_settings_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "settings.json"
            settings.write_text("broken")
            result = subprocess.run([str(ROOT / "scripts/half-compact"), "a", "--settings", str(settings)], env=self.fixture(root), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(settings.read_text(), "broken")


class CheckSlotTests(unittest.TestCase):
    def test_exit_status_and_argument_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "CHECK_SLOTS_DIR": directory}
            result = subprocess.run([str(ROOT / "scripts/check-slots"), "--", sys.executable, "-c",
                                     "import sys; assert sys.argv[1] == 'a; $(data)'; sys.exit(7)", "a; $(data)"], env=env)
            self.assertEqual(result.returncode, 7)

    def test_invalid_caps_and_missing_separator(self):
        with tempfile.TemporaryDirectory() as directory:
            for value in ("0", "-1", "bad", "257"):
                result = subprocess.run([str(ROOT / "scripts/check-slots"), "--", "true"], env={**os.environ, "CHECK_SLOTS": value, "CHECK_SLOTS_DIR": directory}, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
            result = subprocess.run([str(ROOT / "scripts/check-slots"), "true"], capture_output=True)
            self.assertNotEqual(result.returncode, 0)

    def test_child_keeps_slot_if_waiting_wrapper_is_terminated(self):
        with tempfile.TemporaryDirectory() as directory, selectors.DefaultSelector() as selector:
            env = {**os.environ, "CHECK_SLOTS": "1", "CHECK_SLOTS_DIR": directory}
            argv = [str(ROOT / "scripts/check-slots"), "--", sys.executable, "-c", "import sys; print('acquired', flush=True); sys.stdin.readline()"]
            first = subprocess.Popen(argv, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            second = None
            try:
                selector.register(first.stdout, selectors.EVENT_READ)
                self.assertTrue(selector.select(timeout=10))
                self.assertEqual(first.stdout.readline(), b"acquired\n")
                selector.unregister(first.stdout)
                first.terminate()
                first.wait(timeout=10)
                second = subprocess.Popen(argv, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                selector.register(second.stdout, selectors.EVENT_READ)
                self.assertEqual(selector.select(timeout=0.1), [])
                first.stdin.write(b"release\n")
                first.stdin.flush()
                self.assertTrue(selector.select(timeout=10))
                self.assertEqual(second.stdout.readline(), b"acquired\n")
            finally:
                first.communicate(input=b"release\n", timeout=10)
                if second:
                    second.communicate(input=b"release\n", timeout=10)

    def test_two_slots_block_third_until_release(self):
        with tempfile.TemporaryDirectory() as directory, selectors.DefaultSelector() as selector:
            env = {**os.environ, "CHECK_SLOTS": "2", "CHECK_SLOTS_DIR": directory}
            argv = [str(ROOT / "scripts/check-slots"), "--", sys.executable, "-c", "import sys; print('acquired', flush=True); sys.stdin.readline()"]
            procs = []
            try:
                for index in range(3):
                    proc = subprocess.Popen(argv, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    procs.append(proc)
                    selector.register(proc.stdout, selectors.EVENT_READ, proc)
                acquired = []
                for _ in range(2):
                    events = selector.select(timeout=10)
                    self.assertTrue(events, "slot acquisition timed out")
                    key, _ = events[0]
                    self.assertEqual(key.fileobj.readline(), b"acquired\n")
                    acquired.append(key.data)
                    selector.unregister(key.fileobj)
                self.assertEqual(selector.select(timeout=0.1), [], "third child exceeded cap")
                for proc in acquired:
                    proc.communicate(input=b"release\n", timeout=10)
                events = selector.select(timeout=10)
                self.assertTrue(events)
                key, _ = events[0]
                self.assertEqual(key.fileobj.readline(), b"acquired\n")
                selector.unregister(key.fileobj)
                for proc in procs:
                    if proc not in acquired:
                        proc.communicate(input=b"release\n", timeout=10)
                    self.assertEqual(proc.returncode, 0)
            finally:
                for proc in procs:
                    if proc.poll() is None:
                        proc.communicate(input=b"release\n", timeout=10)


class InstallTests(unittest.TestCase):
    def test_dry_run_idempotence_conflict_and_no_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kit = root / "kit"
            kit.mkdir()
            for name in ("install.sh", "scripts", "skills", "extensions"):
                source = ROOT / name
                if source.is_dir():
                    shutil.copytree(source, kit / name)
                else:
                    shutil.copy2(source, kit / name)
            subprocess.run(["git", "init", "-q", str(kit)], check=True)
            home = root / "home"
            home.mkdir()
            env = {**os.environ, "HOME": str(home)}
            argv = [str(kit / "install.sh")]
            result = subprocess.run([*argv, "--dry-run"], env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(home.iterdir()), [])
            for _ in range(2):
                result = subprocess.run(argv, env=env, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((home / ".local/bin/lane").is_symlink())
            self.assertTrue((home / ".pi/agent/skills/orchestrator").is_symlink())
            self.assertFalse((home / ".pi/agent/settings.json").exists())
            (home / ".local/bin/lane").unlink()
            (home / ".local/bin/lane").write_text("owned by user")
            result = subprocess.run(argv, env=env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((home / ".local/bin/lane").read_text(), "owned by user")
