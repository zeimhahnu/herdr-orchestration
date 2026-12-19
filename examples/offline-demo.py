#!/usr/bin/env python3
"""SIMULATED offline demo of the lane lifecycle. No accounts, network or install.

Runs in one TemporaryDirectory with a toy git repo, a disposable tracked toy
kit, the unchanged tests/fake-hc and scripted fake agents. It invokes the
existing lane CLI, never real Pi, a forge, a provider or the installer.

Set OFFLINE_DEMO_TRACE=/path to copy the final fake-hc trace JSON for evidence.
"""
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import textwrap
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANE = ROOT / "scripts/lane"
FAKE_HC = ROOT / "tests/fake-hc"
FIXED_DATE = "2001-01-01T00:00:00 +0000"
OUTWARD_TOOLS = ("pi", "gh", "curl", "wget", "ssh", "scp", "npm", "npx", "pip", "pip3")


class DemoError(RuntimeError):
    pass


def run(argv, *, env, cwd=None, timeout=20, check=True, expected=None):
    with subprocess.Popen(argv, env=env, cwd=cwd, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=True) as child:
        try:
            stdout, stderr = child.communicate(timeout=timeout)
        except BaseException as error:  # Also clean up the group on interrupt.
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.communicate()
            if isinstance(error, subprocess.TimeoutExpired):
                raise DemoError(f"timeout running {Path(argv[0]).name}") from error
            raise
    proc = subprocess.CompletedProcess(argv, child.returncode, stdout, stderr)
    if expected is not None:
        if proc.returncode != expected:
            raise DemoError(f"{Path(argv[0]).name} exited {proc.returncode}, expected {expected}")
    elif check and proc.returncode:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise DemoError(f"{Path(argv[0]).name} failed ({proc.returncode}): {detail}")
    return proc


def git(args, env, cwd):
    return run(["git", *args], env=env, cwd=cwd).stdout.strip()


def write_deny_stubs(directory, log_path):
    directory.mkdir(parents=True)
    script = (
        "#!/bin/sh\n"
        f"printf '%s\\n' \"${{0##*/}}\" >> {shlex.quote(str(log_path))}\n"
        "exit 97\n"
    )
    for name in OUTWARD_TOOLS:
        path = directory / name
        path.write_text(script)
        path.chmod(0o755)


def write_fixture(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


AGENT = textwrap.dedent('''\
    """Scripted fake agent for the SIMULATED offline demo. No Pi, network or forge."""
    import subprocess
    import sys
    from pathlib import Path


    def run(argv, cwd):
        result = subprocess.run(argv, cwd=cwd, text=True, capture_output=True, timeout=20)
        if result.returncode:
            raise SystemExit(f"fixture command failed: {argv[0]}")
        return result.stdout.strip()


    def main():
        mode, worktree, state = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
        if mode == "coder":
            (worktree / "app.txt").write_text("status=ready\\n")
            run(["git", "add", "app.txt"], worktree)
            run(["git", "commit", "-q", "-m", "Offline demo fixture change"], worktree)
            sha = run(["git", "rev-parse", "HEAD"], worktree)
            check = subprocess.run([sys.executable, "check.py"], cwd=worktree,
                                   text=True, capture_output=True, timeout=20)
            check_text = check.stdout.strip()
            (state / "coder-check.log").write_text(
                f"{sha}\\n{check_text}\\nexit={check.returncode}\\n")
            if check.returncode:
                raise SystemExit("toy check failed")
            (state / "coder-result.md").write_text(
                "SIMULATED coder result\\n"
                f"sha: {sha}\\n"
                "check: pass\\n"
                "artifact: coder-check.log\\n")
        elif mode == "reviewer":
            sha = run(["git", "rev-parse", "HEAD"], worktree)
            result = (state / "coder-result.md").read_text()
            check_log = (state / "coder-check.log").read_text()
            recorded = next(line.split(": ", 1)[1] for line in result.splitlines()
                            if line.startswith("sha: "))
            if sha != recorded:
                raise SystemExit("review SHA mismatch")
            if not check_log.startswith(sha + "\\n") or "exit=0" not in check_log:
                raise SystemExit("check log mismatch")
            if run(["git", "status", "--porcelain"], worktree):
                raise SystemExit("review worktree is not clean")
            (state / "review-result.md").write_text(
                "SIMULATED reviewer result\\n"
                f"sha: {sha}\\n"
                "coder_result: match\\n"
                "check_log: match\\n"
                "verdict: APPROVE\\n")
        else:
            raise SystemExit("unknown agent mode")


    if __name__ == "__main__":
        main()
''')


def prepare_environment(tmp):
    home = tmp / "home"
    home.mkdir()
    for name in ("xdg-config", "xdg-state", "xdg-cache", "xdg-data"):
        (tmp / name).mkdir()
    gitconfig = tmp / "gitconfig"
    gitconfig.write_text(
        "[user]\n"
        "\tname = Offline Demo\n"
        "\temail = offline-demo@example.invalid\n"
        "[init]\n"
        "\tdefaultBranch = main\n"
        "[commit]\n"
        "\tgpgsign = false\n"
        "[core]\n\thooksPath = /dev/null\n")
    fixture_bin = tmp / "bin"
    fixture_bin.mkdir()
    (fixture_bin / "hc").symlink_to(FAKE_HC)
    (fixture_bin / "python3").symlink_to(Path(sys.executable).absolute())
    for name in ("git", "test", "mkdir"):
        executable = shutil.which(name)
        if executable is None:
            raise DemoError(f"required local tool is missing: {name}")
        (fixture_bin / name).symlink_to(Path(executable).absolute())
    deny_bin = tmp / "deny-bin"
    deny_log = tmp / "deny.log"
    write_deny_stubs(deny_bin, deny_log)
    # An allowlist keeps Git object, template, trace and other inherited paths
    # (and unrelated Python/tool settings) outside the child environment.
    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(tmp / "xdg-config"),
        "XDG_STATE_HOME": str(tmp / "xdg-state"),
        "XDG_CACHE_HOME": str(tmp / "xdg-cache"),
        "XDG_DATA_HOME": str(tmp / "xdg-data"),
        "TMPDIR": str(tmp),
        "GIT_CONFIG_GLOBAL": str(gitconfig),
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Offline Demo",
        "GIT_AUTHOR_EMAIL": "offline-demo@example.invalid",
        "GIT_COMMITTER_NAME": "Offline Demo",
        "GIT_COMMITTER_EMAIL": "offline-demo@example.invalid",
        "GIT_AUTHOR_DATE": FIXED_DATE,
        "GIT_COMMITTER_DATE": FIXED_DATE,
        "FAKE_HC_STATE": str(tmp / "fake-hc.json"),
        "PATH": os.pathsep.join((str(fixture_bin), str(deny_bin))),
    }
    resolved = shutil.which("hc", path=env["PATH"])
    if resolved is None or Path(resolved).resolve() != FAKE_HC.resolve():
        raise DemoError("fixture fake hc is not first on PATH")
    return env, deny_log


def prepare_fixtures(tmp, env):
    (tmp / "fake-hc.json").write_text("{}")
    kit = tmp / "kit"
    write_fixture(kit / "scripts/lane", LANE.read_text(), 0o755)
    write_fixture(kit / "extensions/guard-rails.ts",
                  "// SIMULATED tracked toy guard fixture for the offline demo.\n")
    git(["init", "-q", "--template=", "-b", "main"], env, kit)
    git(["add", "scripts/lane", "extensions/guard-rails.ts"], env, kit)
    git(["commit", "-q", "-m", "Offline demo kit fixture"], env, kit)

    repo = tmp / "repo"
    write_fixture(repo / "app.txt", "status=baseline\n")
    write_fixture(repo / "check.py",
                  "from pathlib import Path\n"
                  "text = Path('app.txt').read_text().strip()\n"
                  "if text != 'status=ready':\n"
                  "    raise SystemExit('fixture check failed')\n"
                  "print('fixture check ok: status=ready')\n")
    git(["init", "-q", "--template=", "-b", "main"], env, repo)
    git(["add", "app.txt", "check.py"], env, repo)
    git(["commit", "-q", "-m", "Offline demo fixture base"], env, repo)

    agent = tmp / "fake-agent.py"
    write_fixture(agent, AGENT)
    state = tmp / "offline-demo"
    state.mkdir()
    (tmp / "worktrees").mkdir()
    coder_prompt = tmp / "coder-brief.md"
    coder_prompt.write_text(
        "Offline simulation brief for the coder lane.\n"
        "Commit the toy fixture change locally, run the toy check and write the\n"
        "result at the exact commit SHA. No Pi, network, forge or provider.\n")
    reviewer_prompt = tmp / "reviewer-brief.md"
    reviewer_prompt.write_text(
        "Offline simulation brief for the read-only reviewer lane.\n"
        "Verify the exact commit SHA and the coder result and check log without\n"
        "editing the worktree. No Pi, network, forge or provider.\n")
    followup_prompt = tmp / "followup-brief.md"
    followup_prompt.write_text(
        "Offline follow-up brief for the ambiguous-send check; it must not be replayed.\n")
    return dict(kit=kit, repo=repo, state=state, agent=agent,
                worktree=tmp / "worktrees/api", coder_prompt=coder_prompt,
                reviewer_prompt=reviewer_prompt, followup_prompt=followup_prompt)


def lane(fx, env, *args, check=True, expected=None):
    argv = [sys.executable, str(fx["kit"] / "scripts/lane"),
            "--state", str(fx["state"]), *args]
    return run(argv, env=env, cwd=fx["repo"], check=check, expected=expected)


def load_json(path):
    return json.loads(path.read_text())


def save_json(path, data):
    path.write_text(json.dumps(data))


def main():
    with tempfile.TemporaryDirectory(prefix="offline-demo-") as directory:
        tmp = Path(directory)
        env, deny_log = prepare_environment(tmp)
        fx = prepare_fixtures(tmp, env)
        state = fx["state"]
        worktree = fx["worktree"]
        result_path = state / "coder-result.md"
        check_path = state / "coder-check.log"
        review_path = state / "review-result.md"
        fake_state = tmp / "fake-hc.json"

        print("SIMULATED offline demo (fake hc + scripted agent; no Pi, provider, forge, network or install)")

        lane(fx, env, "start", "demo-coder",
             "--checkout", str(fx["repo"]), "--worktree", str(worktree),
             "--branch", "agent/api", "--base", "main",
             "--model", "offline/fake-coder", "--prompt", str(fx["coder_prompt"]))
        coder = load_json(state / "demo-coder.json")
        if coder["status"] != "prompted":
            raise DemoError("coder did not start prompted")
        print("step 1 start-coder: status=prompted")

        run([sys.executable, str(fx["agent"]), "coder", str(worktree), str(state)],
            env=env, cwd=worktree)
        sha = git(["rev-parse", "HEAD"], env, worktree)
        if len(sha) != 40 or result_path.read_text().find(f"sha: {sha}") < 0:
            raise DemoError("coder evidence does not match HEAD")
        if not check_path.read_text().startswith(sha + "\n"):
            raise DemoError("check artifact is not SHA-first")
        print(f"step 2 coder-evidence: sha={sha} check=pass artifact=yes result=yes")

        lane(fx, env, "wait", "demo-coder")
        if load_json(state / "demo-coder.json")["status"] != "prompted":
            raise DemoError("coder state changed unexpectedly")
        print("step 3 wait-coder: settled=idle")

        lane(fx, env, "close", "demo-coder")
        if load_json(state / "demo-coder.json")["status"] != "closed":
            raise DemoError("coder close was not recorded")
        if not worktree.is_dir() or not (worktree / "app.txt").is_file():
            raise DemoError("coder close removed the worktree")
        print("step 4 close-coder: status=closed worktree_retained=yes")

        lane(fx, env, "start", "demo-review", "--existing",
             "--checkout", str(fx["repo"]), "--worktree", str(worktree),
             "--branch", "agent/api", "--base", "main",
             "--model", "offline/fake-reviewer", "--prompt", str(fx["reviewer_prompt"]))
        reviewer = load_json(state / "demo-review.json")
        if reviewer["status"] != "prompted" or reviewer["role"] != "review":
            raise DemoError("reviewer did not start prompted")
        print("step 5 start-reviewer: status=prompted mode=read-only-existing")

        run([sys.executable, str(fx["agent"]), "reviewer", str(worktree), str(state)],
            env=env, cwd=worktree)
        review_text = review_path.read_text()
        if f"sha: {sha}\n" not in review_text or "verdict: APPROVE\n" not in review_text:
            raise DemoError("reviewer evidence does not match checked SHA")
        if git(["rev-parse", "HEAD"], env, worktree) != sha:
            raise DemoError("reviewer changed HEAD")
        print(f"step 6 reviewer-evidence: sha={sha} match=yes check_log=yes verdict=APPROVE")

        lane(fx, env, "wait", "demo-review")
        print("step 7 wait-reviewer: settled=idle")

        before = load_json(fake_state)
        sends_before = sum(1 for call in before.get("calls", []) if call[0] == "send")
        before["stalled"] = True
        save_json(fake_state, before)
        ambiguous = lane(fx, env, "send", "demo-review", str(fx["followup_prompt"]),
                         check=False)
        after_attempt = load_json(fake_state)
        sends_after = sum(1 for call in after_attempt.get("calls", []) if call[0] == "send")
        if ambiguous.returncode == 0 or "ambiguous" not in ambiguous.stderr:
            raise DemoError("ambiguous send was not refused")
        if sends_after != sends_before + 1:
            raise DemoError("ambiguous send did not record exactly one delivery attempt")
        if after_attempt["terminal"]["status"]["state"] != "idle":
            raise DemoError("ambiguous send showed activity")
        reviewer = load_json(state / "demo-review.json")
        if reviewer["status"] != "prompt-stalled":
            raise DemoError("ambiguous send did not persist prompt-stalled")
        print("step 8 ambiguous-send: started=false activity=none attempted_delivery=1 status=prompt-stalled")

        retry = lane(fx, env, "send", "demo-review", str(fx["followup_prompt"]),
                     check=False)
        after_retry = load_json(fake_state)
        sends_retry = sum(1 for call in after_retry.get("calls", []) if call[0] == "send")
        if retry.returncode == 0 or "ambiguous prior" not in retry.stderr:
            raise DemoError("retry after ambiguous send was not refused")
        if sends_retry != sends_after:
            raise DemoError("refused retry replayed the delivery")
        print("step 9 retry-refused: blocked=ambiguous-prior-send replay=0")

        lane(fx, env, "close", "demo-review")
        final_state = load_json(fake_state)
        if load_json(state / "demo-review.json")["status"] != "closed":
            raise DemoError("reviewer close was not recorded")
        owned = {coder["terminal"], reviewer["terminal"]}
        kills = [call for call in final_state["calls"] if call[0] == "kill"]
        removes = [call for call in final_state["calls"] if call[0] == "rm"]
        if len(kills) != 2 or len(removes) != 2:
            raise DemoError("unexpected close calls")
        if any(call[1] not in owned for call in kills + removes):
            raise DemoError("close touched a terminal not owned by the fixtures")
        if not worktree.is_dir() or git(["rev-parse", "HEAD"], env, worktree) != sha:
            raise DemoError("reviewer close did not retain the worktree")
        if deny_log.exists() and deny_log.read_text().strip():
            raise DemoError("an outward tool was invoked: " + deny_log.read_text().strip())
        print("step 10 close-reviewer: status=closed fixture_owned=only worktree_retained=yes")
        print(f"step 11 worktree-retained: retained=yes branch=agent/api head={sha}")

        trace_out = os.environ.get("OFFLINE_DEMO_TRACE")
        if trace_out:
            Path(trace_out).write_text(fake_state.read_text())
        print(f"SIMULATED complete: checked_sha={sha} reviewed_sha={sha}")


def terminate(signum, _frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, terminate)
    try:
        main()
    except (DemoError, OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"offline-demo failed: {error}", file=sys.stderr)
        raise SystemExit(1)
