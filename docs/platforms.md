# Platforms: native Windows versus WSL2

The kit has three separate roles. Each can sit on a different platform, so they are separate columns.

- **Viewer:** `hc ls`, `hc attach`, the VS Code terminal or herdr extension. It only shows terminals.
- **Controller:** `scripts/lane`, `pr-watch`, `check-slots`. It starts, prompts, waits for and closes
  lanes. `lane` uses `fcntl`/`flock` for its run lock and runs `hc` and `git` as POSIX subprocesses.
- **Worker:** Pi and the checkout it edits, running in an `hc` terminal.

| Setup | Viewer | Controller | Worker | Status |
|---|---|---|---|---|
| Linux | yes | yes | yes | The documented target. |
| Windows + WSL2 (Pi, `hc`, checkout all inside WSL) | yes | yes | yes | Used by the author; not covered by CI or a published smoke test. |
| Native Windows | yes | **no** | untested | Viewer only. |
| macOS | unverified | unverified | unverified | Not tested; no claim made. |
| Windows controller, Linux worker | – | **no** | – | Not supported. |

## Windows with WSL2: the one supported topology

1. Clone the repo **inside the WSL filesystem** (for example `~/src/herdr-orchestration`), not under
   `/mnt/c`. Worktrees, file modes and `flock` behave correctly there, and line endings stay LF
   (`.gitattributes` also pins LF for the scripts).
2. Install Pi, `hc` and this kit inside WSL, and run `./install.sh` there. Run `lane`, `pr-watch` and
   all `hc` commands from a WSL shell.
3. In VS Code, install the WSL extension and use **WSL: Connect to WSL** (or run `code .` from the
   WSL shell). The window title must read `[WSL: <distro>]`.
4. Open the integrated terminal from that window; its profile must be the WSL bash/zsh, not
   PowerShell. Run `hc ls --table` and `hc attach <t>` there.
5. Check that both views show the same terminal. In the WSL shell where you run `lane`, run
   `hc ls --table` and note the address. Run the same command in the VS Code terminal and attach
   to it. The addresses must match, and a line typed in one view must appear in the other. If the
   lists differ, you are talking to two different `hc` cores (for example one on Windows and one in WSL).

## Native Windows

Use it as a viewer only, for example a Windows VS Code attached to a core you control elsewhere. The
`lane` controller is not supported: it needs `fcntl`/`flock`, and `lane` exits with a clear message
there. A native port would need at least:

- a cross-platform run lock in place of `fcntl.flock`;
- Windows-safe paths and absolute-path checks (`C:\...` versus `/...`), including for `--on` machines;
- `hc` behaviour for Windows terminals (`argv`, `cwd` and `foreground` reporting) verified by tests;
- `sh` scripts (`pr-watch`, `install.sh`, `check.sh`) ported or replaced, and symlink-based install replaced;
- `git worktree` and `--session-dir` paths tested on NTFS.

## Windows controller with a Linux worker

Not supported. `lane` refuses to run on native Windows, so there is no such combination to start
(and `--on` lanes need absolute worker paths that a Windows controller would not validate). If you
need it, run the controller in WSL2 and use `hc machine add` for the Linux worker.

## macOS

Unverified. Nothing here has been run on macOS, so no support is claimed.

## Enforced versus instructed

| Property | Status |
|---|---|
| Lane identity (recorded terminal address, name, cwd, argv, labels) | **Enforced in code** by `lane`; a replacement terminal is never controlled. |
| Reviewer read-only behaviour | **Instructed** in the reviewer prompt; not a sandbox. |
| The Pi guard-rails hook | **Partial**: it covers selected tool events only, and command patterns are bypassable. |
| Spend caps and budgets | **Set by the operator** in the provider; the kit does not enforce them. |
