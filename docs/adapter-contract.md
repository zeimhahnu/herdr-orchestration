# Adapter contract

Part of #5. This is the written interface only; the current Pi/`hc` and GitHub
implementations stay where they are. No adapter source, lane or pr-watch refactor,
new backend, wire-format promise, external connector, or future tool is delivered here.
The proposed responsibilities below are informed by [scripts/lane](../scripts/lane)
(Pi via `hc`) and [scripts/pr-watch](../scripts/pr-watch) (GitHub via `gh`).

## Agent terminal adapter

- **Start** a named agent terminal at an absolute worktree with a pinned model and
  session, argv and labels. Record the start before worktree or terminal mutations;
  refuse repeated starts rather than create a duplicate. Return a re-observable
  address. `lane start` waits for readiness before sending the initial prompt.
- **Readiness and settlement** mean the terminal is live, its app is the expected
  agent, its status is `idle` or `done`, and its foreground cwd is the recorded
  worktree. This is only transport settlement, never task evidence: a settled
  terminal says nothing about tests, commits, or review. Evidence remains the result
  file, git SHA and captured check log. Blocked, exit, timeout, error and unknown
  wait outcomes do not count as settlement.
- **Send** one ordinary-text prompt to a settled, identity-verified terminal.
  Checkpoint as stalled **before** sending and clear that state only on positive
  acknowledgement that work started. False, missing or interrupted acknowledgement
  leaves the send ambiguous: never replay it. Reconcile the terminal, session,
  result and Git first. `lane` uses `prompt-stalled` and requires `started: true`.
- **Immutable identity.** Before control, re-observe the recorded address, name,
  cwd, argv, required labels and outlive-parent policy. Stop on mismatch; never
  adopt a terminal because its name or address alone matches. Today `lane` checks
  recorded label values and rejects `die_with_parent`; it does not prove a
  generation ID or revalidate on every internal wait wake-up.
- **Close** is explicitly destructive: kill only the verified terminal, confirm
  it is finished before removing it, and retain worktrees and sessions. Repeated
  successful close is a no-op. A crash after removal but before the closed
  checkpoint requires manual reconciliation; never recreate the terminal.
- **Recovery today** is manual. After a provider-limit timer, continue in the same
  live terminal and pinned session/model with an ordinary prompt. If it exited,
  stop helper operations and reconcile the recorded session and cwd. After
  verifying the old terminal is finished, an operator may relaunch protected Pi
  with those explicit session paths. Never duplicate a live terminal or select the
  latest session implicitly. No automatic resume exists; see [operations](operations.md).

## Forge adapter

- **Snapshot** returns the current full head OID and every check's name,
  conclusion/state and URL from the same forge response. This binds checks to
  the observed head, not to a later push. Today `pr-watch` takes an initial
  snapshot and, after `gh pr checks --watch`, a fresh final snapshot. `--gate`
  labels are for reporting only.
- **Proposed verdicts** distinguish an observed pass on the intended full head
  from head movement, missing checks, blocked/failed checks, errors, timeouts and
  unknown states. Pass requires the expected check to be present and explicit
  success in the final same-head snapshot under the configured check policy.
  Neither a moved head nor the absence of failures is evidence of a pass.
- **Current exit statuses are not that verdict.** `pr-watch` returns 0 for a
  report without a recognized failure, or for a moved-head report with no
  verdict. It does not recheck expected-check presence after the final fetch;
  a missing, pending or unknown final check can still yield 0. Other codes:
  1 reported with recognized failed checks, 2 usage, 3 forge/tool error,
  4 no checks seen at the registration deadline, 5 expected check never observed
  by that deadline (other checks seen). Inspect the report and match the full
  head and required checks independently; abbreviated heads and exit 0 alone
  are not evidence. Lane errors exit non-zero without a settlement result.
- **No merge primitive.** The proposed interface has no merge or approve call.
  Local Git integration of approved heads does not authorize publication,
  approval or a forge merge. Authentication and draft publication belong to a
  separately authorized publisher; without repository gates or a separate agent
  identity, keep the agent workflow forge-free and defer any publishing to the
  owner. The owner decides on the exact final head; local review is not forge
  approval. See [roles and loop](roles-and-loop.md).

## Conformance matrix

| Area | Existing offline coverage | New cases / second fake (not delivered) |
|---|---|---|
| Lane/hc | [tests/fake-hc](../tests/fake-hc) and [test_lane.py](../tests/test_lane.py): pinned argv/session/labels, message waits, deadlines, positive acknowledgement and stalled no-replay, identity mismatches on close, blocked wait, close idempotence, remote address. | A second agent-terminal fake; missing or interrupted acknowledgement; status app mismatch; unconfirmed kill; crash after `rm` but before checkpoint; manual recovery boundaries. |
| Forge/pr-watch | Inline `gh`/`hc`/`sleep` fake in [test_pr_watch.py](../tests/test_pr_watch.py): reports from fixture snapshots, delayed checks, head move before registration and while the watch reports success, custom check name, gate label, no checks, missing expected check, forge errors, usage. | A second forge fake with different snapshot encoding; assert the head and check fields are requested together (the current fake does not inspect the query); expected check vanishes after registration; pending/unknown final states; assert no merge/approve call. |
| Shared suite | Lane tests import `lane` and invoke fake `hc`; watcher tests execute `pr-watch` against their inline fakes. | Run the same contract suite against current and second fake adapter pairs. |

Other agent CLIs and forges are not integrated. Linux/WSL can target remote `hc`
workers via `--on` ([remote machines](remote-machine.md)); fixture coverage is
not a live remote smoke test. Native Windows is viewer-only; see
[platforms](platforms.md) for other unverified environments.
