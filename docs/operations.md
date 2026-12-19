# Operations

## Lane commands

```text
lane [--state DIR] start NAME --worktree DIR --branch B --base REF --model M
     --prompt FILE [--checkout REPO] [--existing] [--on MACHINE] [--ext FILE]...
lane [--state DIR] send NAME FILE
lane [--state DIR] wait NAME
lane wait NAME --timeout S (default 3600)
lane [--state DIR] close NAME
lane [--state DIR] ls
lane [--state DIR] inspect NAME
```

Default state is ./.lanes. Use a unique durable directory for real work.
One JSON per lane records terminal, paths, branch, model, session, labels and a
monotonic checkpoint generation. A per-state flock serializes state writes and
other operations; only an explicit wait releases it around the external wait,
then reacquires it and requires the same record generation, qualified address
and live settled terminal before reporting success. A missing, invalid or
changed record holds with no success output and no side effect, and wait never
checkpoints or sends. Another lane can therefore be inspected during a long
wait, though an observation can be superseded and is never equivalent to a
tested result. Names end in -coder or -review, lowercase, at most 32 characters.

Start checkpoints before side effects. Repeated starts refuse, even after failure.
Prompts are local files; leading !, / and blank files are rejected.
Send requires observed started=true; ambiguity leaves prompt-stalled state.
Never replay it. Read hc read, the session, result and git first.
Wait follows message early returns within one fixed deadline; only idle/done
status is success. Blocked/error/exit/timeout requires inspection.
Branch names use agent/*. --existing is a read-only reviewer in a clean worktree.
Do not send a coder more work until its reviewer is finished and closed.

Close is explicitly destructive: it kills even a working or stuck recorded agent,
confirms finished state and removes its terminal, then marks closed.
Name, address, labels, argv and cwd must still match. No replacement is killed.
Repeated successful close is a no-op. A crash between rm and saving closed needs
manual reconciliation (verify absence before marking closed); never recreate it.
Worktrees are never deleted by close. Keep local commits until safely integrated.
`inspect NAME` is read-only: it validates the name, reads one atomic record, calls
only `hc get` for the qualified recorded terminal through the identity seam,
compares the canonical saved metadata, and rereads the record to reject a change
during the request. It prints recorded state, observed status, identity match or
drift, and a manual next check without dumping the prompt or full argv. Exit is 0
for a readable matching identity even when blocked (reported as blocked), 1 for
missing, malformed, mismatched or unreachable state, and 2 for usage. It never
retries, mutates, creates state or takes the wait lock.

## Read-only diagnostics from the controller checkout

This slice does not install `doctor` or `inspect` as PATH aliases. Run the
checked-out scripts from a known controller checkout, for example:

```sh
scripts/doctor --state /path/to/state
scripts/lane --state /path/to/state inspect demo-api-coder
```

`scripts/doctor` is a simple POSIX stdlib inventory of OS/shell and the bounded
`--version` argv of required `hc`, Pi, Git, plus optional `gh`. A missing `gh` is
not a blocker and reports forge-free operation guidance. It checks the trusted
`extensions/guard-rails.ts` file is tracked and clean using only read-only Git
metadata, and checks the state path shape and access: missing state is allowed
for a fresh run, while an existing wrong path or invalid lane record is reported
as an actionable blocker. Exit is 0 when useful/ready, 1 on a blocker (reporting
the first blocker and every blocker found), and 2 for argparse misuse. It never
creates state, writes fixes, installs anything, reads credentials or auth/settings
contents, launches a model, probes login, or calls `hc exec`; diagnostics are
normalized and bounded instead of raw tool or environment output.

These checks are manual and bounded. There is no port or recovery automation:
after a drift, mismatch or blocker, inspect the terminal, record, session, result
and git yourself before taking any action. `inspect` does not change `wait` lock
semantics or any start, send, close or ls behavior.

## Watch every PR you open

Immediately after opening or pushing a PR, start
`hc run --bg --name prw-<n> -- pr-watch <owner>/<repo> <n> <notify> [--check NAME]`.
The expected check defaults to `ci`; pass `--check` when the repo's job has another
name. Head and checks come from one response; if the head moves, the message reports
`old -> new` and gives no verdict. Exit codes: 0 reported, 1 reported with failed
checks, 2 usage, 3 forge or tool error, 4 no checks configured (the PR reports none),
5 checks not registered (the named check never appeared before the timeout; the
checks that did appear are listed on stderr).
Use `--gate <name>` for an approval-dependent check. If the line reports CI
failure, dispatch a fix lane at once. A moved head needs a new watcher.
CI is the reference environment: if local checks skip a CI step, such as browser
scenarios, run it locally before pushing UI changes. Timing-based UI checks can
flake under parallel load; compare against `main` run alone before blaming a change.

## Usage-limit resume

Keep the same live terminal and pinned session/model. Record provider reset time.
Start one timer with `hc run --bg --rm -- sleep <seconds>` and wait with hc wait.
Then send an ordinary-text continue brief via lane send. Bound retries.
If the terminal has exited, stop helper operations and reconcile its recorded
session header/cwd. An operator may relaunch protected Pi with the recorded
--session and --session-dir after verifying the old terminal is finished.
No automatic helper resume exists in this initial version; do not use lane start
to create a duplicate or select the latest session implicitly.

## Check slots and bounded mutation tests

`CHECK_SLOTS=2 check-slots -- ./check.sh` caps heavy checks per user/machine.
All callers must share CHECK_SLOTS and CHECK_SLOTS_DIR (default ~/.cache/check-slots).
The helper holds a flock through the child, lowers CPU/IO priority when tools exist,
and returns its exit status. When full, it blocks on a slot, never polls.
The blocking fallback may wait for slot zero while another slot becomes free.
Use one slot on small machines; coordinate separate OS users externally.
Do not nest wrappers using the same slot pool.

Review mutants are serial, at most five, in disposable scratch copies.
Use subprocess timeouts and process groups; terminate the entire group on expiry.
Do not mutate the reviewed worktree or live services. Report surviving mutants.
Review does not rerun the full suite: verify the coder's SHA-first final log.

## Orphans and worktrees

Sweep hc ls --all with the run labels, then reconcile each exact address against
its JSON, name, cwd and argv. Missing state or changed identity means stop and ask.
Only close recorded owned terminals. Never bulk-kill terminals by a name prefix.
After merge/integration, remove a worktree only if clean, all users are closed,
and its HEAD is reachable from the retained integration history or proven delivered.
Use git worktree remove without force. Preserve sessions and result files.

## Cherry-pick carry-over

A new SHA is new evidence. For any proposed review carry-over, record old/new base,
old/new full SHA, diff --binary output, touched paths and git ls-tree blob IDs.
Prove byte-identical patches and file contents with cmp and blob equality, including
file modes and deletions. Compare the resulting full trees when claiming full
equivalence. Changed dependencies/context require fresh combined-diff review.
Never claim a new SHA was tested by a log naming the old one. Run its final check.
If byte identity is uncertain, obtain fresh cross-family review rather than carry.
