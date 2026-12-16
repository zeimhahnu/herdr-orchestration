# Optional remote machine

The remote runs its own orchestrator near its checkout. The parent assigns work
and is the only integration-branch writer. Both sides use herdr-core and Pi.

Configure an SSH host alias yourself, then:
```sh
hc machine add <ssh-host-alias> --name <machine>
hc machine ls
hc exec --on <machine> -- hc --version
hc exec --on <machine> -- pi --version
```

hc must be available remotely; `hc machine add --install` can copy it with the
owner's permission. Install this kit in a trusted durable checkout remotely.
Authenticate model access there without putting credentials in briefs.

Write a remote brief from prompts/remote-orchestrator.md. Include the parent's
explicit machine-qualified address, remote paths, scope, caps, budgets and result
protocol. Transfer the brief with hc put or an owner-approved file copy.
Start a protected interactive remote Pi:
```sh
hc run --on <machine> --bg --outlive-parent --name remote-orch \
  --cwd <remote-repo> -- pi -e <remote-kit>/extensions/guard-rails.ts
```
Wait until ready, verify its identity and hook self-test, then send the brief.
For helper-managed remote lanes use:
```sh
lane --state <local-state> start demo-api-coder --on <machine> \
  --checkout <absolute-remote-repo> --worktree <absolute-remote-worktree> \
  --branch agent/api --base main --model '<provider>/<model>' \
  --prompt <local-brief-file> --ext <remote-kit>/extensions/guard-rails.ts
```
All filesystem paths except the prompt and local state belong to the target
machine. The helper uses hc exec argv for Git operations, not shell strings.
Remote extensions must be tracked clean sources. The first --ext should be the
trusted remote guard rail. Capacity is a parent allocation, never a local guess.

## Messages back from a remote machine

A remote terminal may only message laptop terminals that started a terminal there;
otherwise hc reports `may only reach the terminals here that started its own`.
After the orchestrator restarts, start a tiny link terminal:
`hc run --on M --bg --outlive-parent --name link-<t> -- cat`.
Run `hc exec --on M -- hc get <remote-t>` (on the remote side) and use its `parent` field to give the remote
orchestrator the laptop address as seen remotely, `<core-id>/<t>`. Put that
address in the remote brief, not a bare `tN`.

## Reports and restarts

Send one line per started/blocked/review/ready/done milestone, naming a remote
absolute result path and full SHA. Parent reads:
`hc file read --on <machine> <result-path>`.
Keep OUTBOX.md with delivery status; if offline, keep working within the assigned
scope and budgets. Reconcile outbox, state, git and terminals after reconnect.

Terminal addresses can change after core or agent restarts. Obtain current
addresses with hc ls --all and hc get, verify names/labels/cwd/argv against state,
then explicitly update the parent address in the brief. Never send to a stale
address just because it used to belong to the parent. The lane helper deliberately
refuses a replaced terminal; it does not automatically adopt or relaunch one.

--outlive-parent keeps children alive after the parent program ends, not across
host shutdown. Test host process persistence/logout policy before overnight use.
Remote publishing is off by default. Any grant is explicit, limited to review
branches, with exact-SHA evidence and the same protected merge rules.
