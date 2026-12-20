# Test-tool recipes

Three offline check commands for common stacks. Each uses local tools and
standard-library test runners only: no installers, package downloads, dependency
changes, workflows or new reporter. Pick the row matching the repository and use
its cwd and command as the single check command in the task file.

Fixtures under `tests/fixtures/test-recipes/` mirror each row and are run by
`tests/test_recipe_fixtures.py`.

| Stack | cwd | Check command | Result record (full SHA, command, exit, log) | Bounded timeout and output | Independent cache (never proof) |
|---|---|---|---|---|---|
| Python | Repository root (fixture: `tests/fixtures/test-recipes/python`) | `python3 -B -m unittest discover -s tests -t . -p 'test_*.py' -v` | `sha=<40-hex HEAD> cmd="python3 -B -m unittest discover -s tests -t . -p 'test_*.py' -v" exit=<process status> log=<log path>` | Run under a bounded timeout such as `timeout 600`; exit 124 means timeout, never pass. Redirect stdout+stderr to the log file; read only a bounded tail when reporting. | `PYTHONPYCACHEPREFIX` must be set to a fresh per-run directory. `-B` prevents writes but can still read existing bytecode; neither cached bytecode nor an earlier pass is evidence. |
| Node | Repository root (fixture: `tests/fixtures/test-recipes/node`) | `npm test` (the fixture's `package.json` script is `node --test tests/*.test.js`) | `sha=<40-hex HEAD> cmd="npm test" exit=<process status> log=<log path>` | Same: `timeout 600`, one combined log file, bounded tail for display, exit 124 is failure. | Point `npm_config_cache` at a per-run temp directory and set `npm_config_offline=true`; there are no dependencies and no `npm install`/`npx`. A cached pass is not evidence. |
| Go | Module root (fixture: `tests/fixtures/test-recipes/go`) | `go test ./...` | `sha=<40-hex HEAD> cmd="go test ./..." exit=<process status> log=<log path>` | Same: `timeout 600`, one combined log file, bounded tail for display, exit 124 is failure. | Use independent per-run `GOCACHE`, `GOMODCACHE` and `GOPATH` directories with `GOPROXY=off`, `GOSUMDB=off` and `GOTOOLCHAIN=local`; standard library only. A cached pass is not evidence. |

## Boilerplate result

Record all four fields for every run: the full commit SHA from `git rev-parse
HEAD` (never abbreviated), the exact command, the process exit status and the log
path. For the Python row, for example:

```sh
sha=$(git rev-parse HEAD) || exit 1
cmd="python3 -B -m unittest discover -s tests -t . -p 'test_*.py' -v"
cache=$(mktemp -d) || exit 1
export PYTHONPYCACHEPREFIX="$cache"
log="/tmp/check-python.log"
{
  printf 'sha=%s\ncmd=%s\n' "$sha" "$cmd"
  timeout 600 python3 -B -m unittest discover -s tests -t . -p 'test_*.py' -v
} >"$log" 2>&1
status=$?
rm -rf -- "$cache"
printf 'sha=%s cmd=%s exit=%s log=%s\n' "$sha" "$cmd" "$status" "$log"
exit "$status"
```

Use the row's command in place of the Python command for the other stacks.

## Preserving exit status

The command's own exit status is the result: zero only for a passing run, nonzero
for test failures, setup errors or timeouts. Take `$?` immediately after the
command and exit with it. Do not pipe the check command through `tee`, `tail`,
`grep` or another filter unless pipefail preserves the failure, and never append
`|| true` or rewrite a failure as success. Output handling reads the saved log
separately so filtering cannot change the status.

## Fixture failure switch

Each fixture accepts `RECIPE_FIXTURE_FAIL=1` to trigger one controlled assertion
failure. The fixture tests run the passing case in a fresh temporary copy and
cache directory and require exit zero, then repeat with that switch and require a
nonzero exit: a runner that only reports success or swallows the status fails the
test. The tests use bounded subprocess timeouts (60 seconds) and an inert
environment; they never resolve dependencies over the network.

If a local tool is missing, the corresponding test is explicitly skipped. A skip
is not a demonstration: run the unverified recipe on a host with that toolchain
before claiming all three recipes work.
