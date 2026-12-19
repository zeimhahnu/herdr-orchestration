# herdr-orchestration

A small kit for running parallel Pi coding agents through herdr-core.
An orchestrator assigns work, other-family reviewers check it, and a protected
forge decides what can merge. State and evidence stay in files.

```text
owner → orchestrator → coder lanes (parallel) → cross-family review → draft PR → gate
             │                  ↑                    │
             │                  └── one fix round ────┘
             └── optional remote orchestrator → remote lanes → result files
```

## Starting points

- **No accounts: offline demo** — `python3 examples/offline-demo.py` shows the
  lane lifecycle (start, prompt, commit/check evidence, reviewer, ambiguous
  send, close) in under a minute with fake hc and a scripted agent. Everything
  is SIMULATED: no Pi, provider, forge, network or install.
- **Forge-free local Pi + hc / VS Code** — the
  [five-minute quickstart](#five-minute-quickstart) and the
  [VS Code viewer guide](docs/vscode.md), with publishing disabled and an
  owner-verified forge-free boundary.
- **Protected team review (forge)** — the branch-protection and identity
  requirements below, then [the loop](docs/roles-and-loop.md),
  [operations](docs/operations.md) and [principles](docs/principles.md).

## Requirements

- Linux or WSL, Python 3.11+, Git, and herdr-core with hc 0.1.23+.
- Pi 1.10+ and working access to two model families, such as OpenAI and Anthropic.
- VS Code, with its integrated terminal; optionally the herdr integration.
- Node for extension parity tests (tests skip these if Node is absent).
- An owner-approved repository, check command, capacity limits and spend budget.
- Branch protection and a separate least-privilege agent identity before publishing.
  Without that boundary, use an owner-verified forge-free environment.

No desktop application is needed. All runtime operations use hc terminals.

## Five-minute quickstart

Install herdr-core and Pi first; authenticate models yourself. Never give a
coding lane the owner's forge credentials. Use a durable primary clone of this
kit, not a temporary linked worktree.

```sh
./install.sh --dry-run
./install.sh
export PATH="$HOME/.local/bin:$PATH"
hc --version
pi --list-models
half-compact --dry-run openai anthropic
# Optional settings change, after inspecting the preview:
# half-compact openai anthropic
hc run --bg --name orchestrator -- pi -e "$HOME/.pi/agent/orchestration-extensions/guard-rails.ts"
hc attach orchestrator
```

In that Pi session, first ask it to run this harmless command **through its bash
tool**: `echo 'gh pr review 0 --approve # guard self-test'`.
It must be blocked, not printed. If it executes, stop and restart protected.
Then ask Pi to read `<kit>/prompts/bootstrap.md`, fill the placeholders with you,
and invoke `/skill:orchestrator`. The first run is one small offline slice.

Installation links `lane`, `check-slots`, `half-compact`, and `pr-watch` into
`~/.local/bin`, and the orchestrator skill into `~/.pi/agent/skills`.
It does not alter settings unless given
`--apply-settings` (which applies half-context compaction for openai and anthropic).
Existing conflicting paths are never overwritten. Dry-run makes no changes.
The extension link is outside Pi's auto-discovery; load it explicitly with `-e`.

To start a lane after writing its task file:

```sh
lane --state "$HOME/.local/state/orchestration/demo" start demo-api-coder \
  --checkout /path/to/repo --worktree /path/to/worktrees/api \
  --branch agent/api --base main --model '<provider>/<model>' \
  --prompt /path/to/coder.md
lane --state "$HOME/.local/state/orchestration/demo" wait demo-api-coder
```

Copy `examples/coder.md`, then `examples/reviewer.md`; replace every placeholder.
Use another-family model and `--existing` for the read-only reviewer, only while
the coder is settled. Across slices, coders and reviewers may run in parallel.
Never run a coder while its worktree is under review.

## Watch in VS Code

In a VS Code integrated terminal, run `hc ls --table`, then `hc attach <t>`.
Detach with Ctrl+\; this does not stop the program. The optional VS Code herdr
integration connects to the same core. See [the viewer guide](docs/vscode.md).
Terminals live in herdr-core, not in the editor process.

## What to expect

Task files name one observable result and one check command. Coders commit locally.
Reviewers check the exact SHA, targeted tests, and the final check log, once.
At most one fix round follows. An authorized orchestrator publishes a draft PR;
auto-merge is allowed only when bound to its full head SHA and protected by gates.

Platform support (Linux, Windows with WSL2, macOS) is in [platforms](docs/platforms.md).

Read [principles](docs/principles.md), [the loop](docs/roles-and-loop.md),
[models](docs/models-and-context.md), [operations](docs/operations.md) and
[remote machines](docs/remote-machine.md). Templates are under `prompts/`.

## Limits

This kit does not install a forge gate, provision identities, enforce provider
budgets, or replace human decisions. Command-pattern hooks are bypassable guard
rails, not a security sandbox. Branch protection is the merge enforcement.
The lane helper retains worktrees and sessions and fails closed on ambiguous
delivery; recovery requires reconciliation, not a repeated start.

Run `./check.sh` for offline tests. Live provider auth, overnight host persistence,
remote networking and VS Code extension setup still need an owner-run smoke test.
