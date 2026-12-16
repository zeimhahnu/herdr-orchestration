# Coder: <slice>

Read <task/spec path> and <kit>/prompts/lean.md.
Worktree: <absolute path>. Branch: <agent/branch>. Base: <ref>.
Model/family: <model>/<family>. Parent: <current hc address>.

Goal: <one observable behavior>.
Acceptance: <start state → action → observed result, including failure>.
Out of scope: <explicit list>.
Files: <owned paths>. Dependencies: <full SHAs or none>.

Commit locally; NEVER push or write to the forge. Offline tests/fakes only.
No secrets, live services, weakened checks or unrelated changes.
Run targeted tests while editing. At the final commit run exactly once:
```sh
{ git rev-parse HEAD; <check command>; } > <check-log path> 2>&1
```
Record the check exit code; do not hide failure behind a pipeline.
Use check-slots -- <command> when the check is CPU-heavy.

Write <result path>: full SHA, diff stat, acceptance → test/command → observed
result, check-log path, limitations and follow-ups.
Final line: done: <result path>
Then: hc send <parent> "<slice> done: <full SHA>"
Fix requests reuse this session. At most one fix round; apply supplied patches
verbatim and report a design conflict instead of silently rewriting them.
