# Adapter contract

Part of #5. This is the written interface only; the current Pi/`hc` and GitHub
implementations stay where they are. No adapter source, lane or pr-watch refactor,
new backend, wire-format promise, external connector, or future tool is delivered here.
Supported today are Pi via `hc` and GitHub via `gh`, as implemented in
[scripts/lane](../scripts/lane) and [scripts/pr-watch](../scripts/pr-watch). Everything
else is manual and unverified; see [platforms](platforms.md).

## Agent terminal adapter

Minimal responsibilities, in the order a lane uses them:

- **Start** a named agent terminal at an absolute worktree with a pinned model, prompt,
  argv and labels. A start must be recorded before side effects, and a repeated start
  must refuse rather than create a second terminal. It returns an address that can be
  re-observed, not a handle trusted once.
- **Readiness and settlement** mean the terminal is live, its app is the expected
  agent, its status is `idle` or `done`, and its foreground cwd is the recorded
  worktree. This is only transport settlement, never task evidence: a settled
  terminal says nothing about tests, commits, or review. Evidence remains the result
  file, git SHA and captured check log.
- **Send** one ordinary-text prompt to a settled, identity-verified terminal, returning
  whether work actually started. A false or missing acknowledgement is ambiguous: persist
  a stalled state and never replay the prompt. Reconciliation reads the terminal,
  session, result and git first.
- **Immutable identity** binds the recorded address, name, cwd, argv, labels and
  non-parent-lifetime flag to every read, send, wait and close. Any difference stops
  control; a replacement terminal at the same name or address is never adopted.
- **Close** is explicitly destructive: kill only the exact recorded identity, confirm
  it is finished, remove the terminal, retain worktrees and sessions, and make a
  repeated successful close a no-op. Partial crash state is handled manually.
- **Recovery** keeps the same terminal and pinned session. Provider-limit resume is
  an ordinary send after a timer; an exited terminal is reconciled manually from its
  recorded session and cwd. Creating a second terminal or implicitly selecting a
  latest session is forbidden, and no automatic resume exists.

## Forge adapter

Minimal responsibilities:

- **Snapshot** returns the current head OID and every check's name, conclusion/state
  and URL from one forge response, so a head and its checks cannot be paired across
  a push. `--gate` names are reporting labels only.
- **Verdict rules.** Head moved during the watch, no checks configured, and an expected
  check never registered all mean no pass; the message reports the move or missing
  data and the exit status is non-zero where applicable. A failed or gate-dependent
  check is reported, never smoothed into success.
- **Exit statuses** separate usage errors, forge/tool errors, missing checks and
  head movement from a definite success. Any blocked, error, timeout or unknown
  observation requires inspection; only an observed settled success counts.
  Current codes: 0 reported (including a moved head), 1 reported with failed checks,
  2 usage, 3 forge/tool error, 4 no checks configured, 5 expected check not
  registered. Lane errors exit non-zero without a success status.
- **No merge primitive.** The contract defines no generic forge merge operation that
  could bypass a protected gate. Integration is local git on approved heads; publishing,
  draft PR creation and pushing belong to a separately authorized, manual publisher.
  Where branch protection or an agent identity is absent, publishing stays manual.
  Automatic approval and self-approval do not exist; approval is never emitted by an
  adapter, lane or watcher.

## Conformance matrix

| Area | Existing offline coverage | New cases / second fake (not delivered) |
|---|---|---|
| Lane/hc | [tests/fake-hc](../tests/fake-hc) drives `run`, `get`, `wait`, `send`, `kill`, `rm`, `keep`, `exec` for [test_lane.py](../tests/test_lane.py): pinned argv/session/labels, message waits, timeout, stalled no-replay, immutable identity fields, blocked wait, close idempotence, remote address. | A second agent-terminal fake implementing only the interface above; acknowledgement false vs true; status app mismatch; kill unconfirmed; crash between kill and `rm`; recovery path. |
| Forge/pr-watch | Inline `gh`/`hc`/`sleep` fake in [test_pr_watch.py](../tests/test_pr_watch.py): single-response snapshot, delayed checks, head move before checks and during final watch, custom check name, gate label, no checks, missing expected check, forge errors, usage. | A second forge fake with different snapshot encoding; checks changing within one watch; head move while checks pass; blocked/unknown conclusions; explicit assertion that no merge/approve call exists. |
| Cross-family suite | Tests currently import `lane` and shell out to one fake `hc`/`gh` pair. | Run the same suite against a second fake adapter pair to prove the interface, not just the current tools. |

Manual and unverified today: non-Pi agent CLIs, non-GitHub forges, remote or native
Windows controllers ([platforms](platforms.md)), automatic same-session recovery,
and any adapter beyond the current scripts. See [operations](operations.md) for the
operator procedures this contract describes.
