import fcntl
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT


FAKE_HC = r'''#!/usr/bin/env python3
import fcntl
import json
import os
import sys
from pathlib import Path

state_path = Path(os.environ["FAKE_HC_STATE"])
calls_path = Path(os.environ["FAKE_HC_CALLS"])
args = sys.argv[1:]
if args[:1] == ["--json"]:
    args = args[1:]
action, *args = args

line = json.dumps([action, *args]) + "\n"
fd = os.open(str(calls_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
os.write(fd, line.encode())
os.close(fd)

lock_path = state_path.with_name(state_path.name + ".lock")
wait_marker = os.environ.get("FAKE_WAIT_MARKER")

def read_locked():
    lock = open(lock_path, "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    data = json.loads(state_path.read_text()) if state_path.exists() else {}
    return lock, data

def save_unlock(lock, data, answer):
    temp = state_path.with_name(state_path.name + ".tmp")
    temp.write_text(json.dumps(data))
    temp.replace(state_path)
    fcntl.flock(lock, fcntl.LOCK_UN)
    lock.close()
    print(json.dumps(answer))

def barrier(terminal, ready_name, release_name):
    ready = os.environ.get(ready_name)
    release = os.environ.get(release_name)
    if ready and release:
        with open(ready, "w") as stream:
            stream.write(terminal + "\n")
        with open(release, "r") as stream:
            stream.read(1)

if action == "run":
    lock, data = read_locked()
    on = args[args.index("--on") + 1] + "/" if "--on" in args else ""
    labels = dict(args[i + 1].split("=", 1) for i, arg in enumerate(args) if arg == "--label")
    cwd = args[args.index("--cwd") + 1]
    terminal = dict(address=on + "t1", name=args[args.index("--name") + 1], cwd=cwd,
                    argv=args[args.index("--") + 1:], labels=labels, state="live",
                    status={"app": "pi", "state": "idle"}, foreground={"cwd": cwd})
    data["terminal"] = terminal
    save_unlock(lock, data, terminal)
elif action == "get":
    lock, data = read_locked()
    if wait_marker and Path(wait_marker).exists():
        barrier(args[0], "FAKE_GET_READY", "FAKE_GET_RELEASE")
    save_unlock(lock, data, data["terminal"])
elif action == "wait":
    barrier(args[0], "FAKE_WAIT_READY", "FAKE_WAIT_RELEASE")
    lock, data = read_locked()
    if data.get("wait_reason"):
        answer = {"reason": data["wait_reason"], "terminal": args[0]}
    else:
        data.setdefault("terminal", {})["status"] = {"app": "pi", "state": "idle"}
        answer = {"reason": "status", "status": "idle", "terminal": args[0]}
    save_unlock(lock, data, answer)
    if wait_marker:
        Path(wait_marker).write_text("1\n")
elif action == "send":
    lock, data = read_locked()
    answer = {"started": not data.get("stalled", False)}
    if answer["started"]:
        data["terminal"]["status"]["state"] = "working"
    save_unlock(lock, data, answer)
elif action == "keep":
    lock, data = read_locked()
    save_unlock(lock, data, {})
elif action == "kill":
    lock, data = read_locked()
    data["terminal"]["state"] = "finished"
    save_unlock(lock, data, {})
elif action == "rm":
    lock, data = read_locked()
    save_unlock(lock, data, {})
else:
    raise SystemExit("unsupported fake action: " + action)
'''

GATED_LANE = r'''#!/usr/bin/env python3
import os
import sys
with open(os.environ["GATE_READY"], "w") as stream:
    stream.write("ready\n")
with open(os.environ["GATE_RELEASE"], "r") as stream:
    stream.read(1)
os.execv(sys.executable, [sys.executable, os.environ["GATE_LANE"], *sys.argv[1:]])
'''


class Barrier:
    def __init__(self, root):
        directory = Path(tempfile.mkdtemp(dir=root, prefix="barrier-"))
        self.ready_path = directory / "ready"
        self.release_path = directory / "release"
        os.mkfifo(self.ready_path)
        os.mkfifo(self.release_path)
        self.ready_fd = os.open(self.ready_path, os.O_RDWR | os.O_NONBLOCK)
        self.release_fd = os.open(self.release_path, os.O_RDWR | os.O_NONBLOCK)

    def wait_ready(self, timeout=10):
        readable, _, _ = select.select([self.ready_fd], [], [], timeout)
        if not readable:
            raise AssertionError("timed out waiting for wait barrier")
        return os.read(self.ready_fd, 4096).decode()

    def release(self, byte=b"x"):
        os.write(self.release_fd, byte)

    def close(self):
        os.close(self.ready_fd)
        os.close(self.release_fd)


class WaitLockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "file").write_text("fixture")
        self.git("init", "-qb", "main", cwd=self.repo)
        self.git("add", ".", cwd=self.repo)
        self.git("commit", "-qm", "fixture", cwd=self.repo)
        self.fake = self.root / "fake.json"
        self.fake.write_text("{}")
        self.calls_log = self.root / "calls.jsonl"
        self.calls_log.write_text("")
        self.prompt = self.root / "brief.md"
        self.prompt.write_text("Ordinary text only.")
        bindir = self.root / "bin"
        bindir.mkdir()
        fake_hc = bindir / "hc"
        fake_hc.write_text(FAKE_HC)
        fake_hc.chmod(0o755)
        self.env = os.environ.copy()
        self.env["PATH"] = str(bindir) + os.pathsep + self.env["PATH"]
        self.env["FAKE_HC_STATE"] = str(self.fake)
        self.env["FAKE_HC_CALLS"] = str(self.calls_log)

    def git(self, *args, cwd=None):
        return subprocess.run(
            ["git", "-C", str(cwd or self.repo), "-c", "user.name=Offline",
             "-c", "user.email=offline.invalid", "-c", "commit.gpgsign=false", *args],
            text=True, capture_output=True, check=True).stdout.strip()

    def new_state(self, label):
        state = self.root / f"state-{label}"
        state.mkdir()
        return state

    def lane_argv(self, state, *args):
        return [sys.executable, str(ROOT / "scripts/lane"), "--state", str(state), *args]

    def start_argv(self, state, name, worktree, branch):
        return self.lane_argv(
            state, "start", name, "--worktree", str(worktree), "--branch", branch,
            "--base", "main", "--model", "family/model", "--prompt", str(self.prompt),
            "--checkout", str(self.repo))

    def start_lane(self, state, name, label):
        worktree = self.root / f"wt-{label}"
        branch = f"agent/{label}"
        result = subprocess.run(self.start_argv(state, name, worktree, branch),
                                env=self.env, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return worktree, branch

    def run_lane(self, state, *args, env=None, timeout=10):
        return subprocess.run(self.lane_argv(state, *args), env=env or self.env,
                              text=True, capture_output=True, timeout=timeout)

    def spawn_process(self, argv, env):
        process = subprocess.Popen(argv, env=env, text=True, start_new_session=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def stop():
            if process.poll() is None:
                os.killpg(process.pid, 9)
            process.wait(timeout=10)
            process.stdout.close()
            process.stderr.close()

        self.addCleanup(stop)
        return process

    def spawn_wait(self, state, name, barrier):
        env = dict(self.env, FAKE_WAIT_READY=str(barrier.ready_path),
                   FAKE_WAIT_RELEASE=str(barrier.release_path))
        return self.spawn_process(self.lane_argv(state, "wait", name, "--timeout", "60"), env)

    def block_wait(self, state, name):
        barrier = Barrier(self.root)
        self.addCleanup(barrier.close)
        process = self.spawn_wait(state, name, barrier)
        ready = barrier.wait_ready(10)
        self.assertEqual(ready.strip(), "t1")
        return barrier, process

    def probe_state_lock(self, state):
        with open(state / ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(lock, fcntl.LOCK_UN)

    def calls(self):
        text = self.calls_log.read_text()
        return [json.loads(line) for line in text.splitlines() if line]

    def mutate_fake(self, change):
        lock_path = self.fake.with_name(self.fake.name + ".lock")
        with open(lock_path, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = json.loads(self.fake.read_text())
            change(data)
            temp = self.fake.with_suffix(".tmp")
            temp.write_text(json.dumps(data))
            temp.replace(self.fake)

    def write_record(self, state, name, role="review"):
        record = dict(
            worktree=str(self.root / f"wt-{name}"), branch=f"agent/{name}",
            base="main", model="family/model", role=role, on=None,
            session=str(self.root / ".lane-sessions" / state.name / f"{name}.jsonl"),
            terminal="t1", labels={"lane.run": state.name, "lane.role": role},
            argv=["pi", "--model", "family/model"], status="prompted", generation=1)
        path = state / f"{name}.json"
        path.write_text(json.dumps(record, indent=2) + "\n")
        return path

    def test_lane_b_list_completes_during_a_wait(self):
        state = self.new_state("list")
        name = "demo-api-coder"
        self.start_lane(state, name, "list")
        other = self.write_record(state, "demo-other-review")
        barrier, process = self.block_wait(state, name)
        listed = self.run_lane(state, "ls", timeout=10)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        names = [json.loads(line)["name"] for line in listed.stdout.splitlines()]
        self.assertIn(name, names)
        self.assertEqual(other.stem, "demo-other-review")
        self.assertIn(other.stem, names)
        self.assertIsNone(process.poll())
        barrier.release()
        stdout, stderr = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 0, stderr)
        self.assertEqual(json.loads(stdout)["status"], "idle")

    def test_wait_holds_after_same_status_new_generation_or_replacement(self):
        state = self.new_state("gen")
        name = "demo-api-coder"
        self.start_lane(state, name, "gen")
        self.mutate_fake(lambda data: data["terminal"]["status"].update(state="idle"))
        path = state / f"{name}.json"
        before = json.loads(path.read_text())
        barrier, process = self.block_wait(state, name)
        self.prompt.write_text("Continue this exact session.")
        sent = self.run_lane(state, "send", name, str(self.prompt))
        self.assertEqual(sent.returncode, 0, sent.stderr)
        after_send_bytes = path.read_bytes()
        after_send = json.loads(after_send_bytes)
        self.assertEqual(after_send["status"], before["status"])
        self.assertGreater(after_send["generation"], before["generation"])
        barrier.release()
        stdout, stderr = process.communicate(timeout=10)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(stdout, "")
        self.assertRegex(stderr, "changed during wait")
        self.assertEqual(path.read_bytes(), after_send_bytes)
        self.assertEqual(len([c for c in self.calls() if c[0] == "send"]), 2)

        for kind in ("replacement", "missing", "invalid"):
            with self.subTest(kind=kind):
                state = self.new_state("replace-" + kind)
                name = "demo-api-coder"
                self.start_lane(state, name, "replace-" + kind)
                path = state / f"{name}.json"
                barrier, process = self.block_wait(state, name)
                if kind == "replacement":
                    self.mutate_fake(lambda data: data["terminal"].update(name="replacement"))
                    expected_bytes = path.read_bytes()
                elif kind == "missing":
                    path.unlink()
                    expected_bytes = None
                else:
                    path.write_text("{")
                    expected_bytes = b"{"
                barrier.release()
                stdout, stderr = process.communicate(timeout=10)
                self.assertNotEqual(process.returncode, 0)
                self.assertEqual(stdout, "")
                if kind == "replacement":
                    self.assertRegex(stderr, "identity")
                else:
                    self.assertTrue(stderr.strip())
                if expected_bytes is None:
                    self.assertFalse(path.exists())
                else:
                    self.assertEqual(path.read_bytes(), expected_bytes)

    def test_wait_reacquires_state_lock_before_post_wait_checks(self):
        state = self.new_state("reacquire")
        name = "demo-api-coder"
        self.start_lane(state, name, "reacquire")
        wait_barrier = Barrier(self.root)
        self.addCleanup(wait_barrier.close)
        get_barrier = Barrier(self.root)
        self.addCleanup(get_barrier.close)
        env = dict(self.env,
                   FAKE_WAIT_READY=str(wait_barrier.ready_path),
                   FAKE_WAIT_RELEASE=str(wait_barrier.release_path),
                   FAKE_GET_READY=str(get_barrier.ready_path),
                   FAKE_GET_RELEASE=str(get_barrier.release_path),
                   FAKE_WAIT_MARKER=str(self.root / "wait-done"))
        process = self.spawn_process(
            self.lane_argv(state, "wait", name, "--timeout", "60"), env)
        self.assertEqual(wait_barrier.wait_ready(10).strip(), "t1")
        self.probe_state_lock(state)
        wait_barrier.release()
        self.assertEqual(get_barrier.wait_ready(10).strip(), "t1")
        with self.assertRaises(BlockingIOError):
            self.probe_state_lock(state)
        get_barrier.release()
        stdout, stderr = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 0, stderr)
        self.assertEqual(json.loads(stdout)["status"], "idle")

    def test_two_writer_starts_cannot_share_one_worktree(self):
        # Proves two starts released together never share one worktree: one
        # records the lane and runs hc once, the other sees it and refuses. It
        # cannot prove the state lock alone closes the sibling-scan to
        # "preparing" window, because the gates only align the launchers before
        # main() and there is no hc or git call inside that window to hold a
        # process at; narrowing or dropping the lock there could still pass.
        state = self.new_state("writers")
        gated = self.root / "gated-lane"
        gated.write_text(GATED_LANE)
        gated.chmod(0o755)
        worktree = self.root / "wt-shared"
        processes = []
        gates = []
        for name in ("demo-one-coder", "demo-two-coder"):
            barrier = Barrier(self.root)
            self.addCleanup(barrier.close)
            env = dict(self.env, GATE_READY=str(barrier.ready_path),
                       GATE_RELEASE=str(barrier.release_path),
                       GATE_LANE=str(ROOT / "scripts/lane"))
            process = self.spawn_process(
                [str(gated), "--state", str(state), "start", name,
                 "--worktree", str(worktree), "--branch", "agent/shared",
                 "--base", "main", "--model", "family/model",
                 "--prompt", str(self.prompt), "--checkout", str(self.repo)],
                env)
            processes.append(process)
            gates.append(barrier)
        for barrier in gates:
            self.assertEqual(barrier.wait_ready(10).strip(), "ready")
        for barrier in gates:
            barrier.release()
        results = [process.communicate(timeout=30) for process in processes]
        codes = [process.returncode for process in processes]
        self.assertEqual(sorted(code == 0 for code in codes), [False, True])
        loser = next(i for i, code in enumerate(codes) if code != 0)
        self.assertRegex(results[loser][1], "worktree already in use")
        records = list(state.glob("*.json"))
        self.assertEqual(len(records), 1)
        self.assertEqual(json.loads(records[0].read_text())["status"], "prompted")
        self.assertEqual(len([c for c in self.calls() if c[0] == "run"]), 1)
        self.assertEqual(len([c for c in self.calls() if c[0] == "send"]), 1)

    def test_wait_does_not_send_or_checkpoint(self):
        state = self.new_state("readonly")
        name = "demo-api-coder"
        self.start_lane(state, name, "readonly")
        path = state / f"{name}.json"
        record = json.loads(path.read_text())
        record.pop("generation", None)
        path.write_text(json.dumps(record, indent=2) + "\n")
        before = path.read_bytes()
        calls_before = self.calls()
        barrier, process = self.block_wait(state, name)
        barrier.release()
        stdout, stderr = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 0, stderr)
        self.assertEqual(json.loads(stdout)["status"], "idle")
        self.assertEqual(path.read_bytes(), before)
        new_calls = self.calls()[len(calls_before):]
        self.assertTrue(new_calls)
        self.assertTrue(all(call[0] in ("get", "wait") for call in new_calls))


if __name__ == "__main__":
    unittest.main()
