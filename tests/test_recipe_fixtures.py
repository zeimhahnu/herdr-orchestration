import os
import shutil
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

FIXTURES = ROOT / "tests/fixtures/test-recipes"
FAIL_SWITCH = "RECIPE_FIXTURE_FAIL"
TIMEOUT = 60


def inert_env(root):
    """Build a small offline environment with per-run caches under root."""
    directories = [root / "home", root / "tmp", root / "cache"]
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
    cache = root / "cache"
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(root / "home"),
        "TMPDIR": str(root / "tmp"),
        "LC_ALL": "C.UTF-8",
        "LANG": "C.UTF-8",
        "NO_COLOR": "1",
        "CI": "true",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPYCACHEPREFIX": str(cache / "pycache"),
        "PYTHONNOUSERSITE": "1",
        "PYTHONHASHSEED": "0",
        "NODE_ENV": "test",
        "NODE_OPTIONS": "",
        "GOPROXY": "off",
        "GOSUMDB": "off",
        "GOTOOLCHAIN": "local",
        "GOENV": "off",
        "GOFLAGS": "-mod=mod",
        "GOPATH": str(cache / "go-path"),
        "GOCACHE": str(cache / "go-build"),
        "GOMODCACHE": str(cache / "go-mod"),
        "npm_config_cache": str(cache / "npm"),
        "npm_config_userconfig": str(root / "npmrc"),
        "npm_config_globalconfig": str(root / "npmrc-global"),
        "npm_config_offline": "true",
        "npm_config_audit": "false",
        "npm_config_fund": "false",
        "npm_config_update_notifier": "false",
        "npm_config_package_lock": "false",
    }


class RecipeFixtureTests(unittest.TestCase):
    def run_recipe(self, stack, command, fail=False):
        with tempfile.TemporaryDirectory(prefix=f"recipe-{stack}-") as directory:
            root = Path(directory)
            repo = root / "repo"
            shutil.copytree(
                FIXTURES / stack,
                repo,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules", ".cache"),
            )
            env = inert_env(root)
            if fail:
                env[FAIL_SWITCH] = "1"
            log_path = root / "check.log"
            timed_out = False
            with log_path.open("wb") as log:
                process = subprocess.Popen(
                    command,
                    cwd=repo,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                try:
                    returncode = process.wait(timeout=TIMEOUT)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    if os.name == "posix":
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                    process.wait(timeout=10)
            output = log_path.read_text(errors="replace")
            if timed_out:
                self.fail(f"{stack} recipe exceeded {TIMEOUT}s:\n{output[-2000:]}")
            self.assertTrue(output.strip(), f"{stack} recipe wrote no log output")
            return returncode, output

    @unittest.skipUnless(shutil.which("python3"), "python3 absent; Python recipe not demonstrated")
    def test_python_recipe_passes_and_fails(self):
        command = [
            "python3",
            "-B",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-t",
            ".",
            "-p",
            "test_*.py",
            "-v",
        ]
        code, output = self.run_recipe("python", command)
        self.assertEqual(code, 0, output)
        code, output = self.run_recipe("python", command, fail=True)
        self.assertNotEqual(code, 0, output)

    @unittest.skipUnless(
        shutil.which("npm") and shutil.which("node"),
        "npm or node absent; npm recipe not demonstrated",
    )
    def test_npm_recipe_passes_and_fails(self):
        command = ["npm", "test"]
        code, output = self.run_recipe("node", command)
        self.assertEqual(code, 0, output)
        code, output = self.run_recipe("node", command, fail=True)
        self.assertNotEqual(code, 0, output)

    @unittest.skipUnless(shutil.which("go"), "go absent; Go recipe not demonstrated")
    def test_go_recipe_passes_and_fails(self):
        command = ["go", "test", "./..."]
        code, output = self.run_recipe("go", command)
        self.assertEqual(code, 0, output)
        code, output = self.run_recipe("go", command, fail=True)
        self.assertNotEqual(code, 0, output)


if __name__ == "__main__":
    unittest.main()
