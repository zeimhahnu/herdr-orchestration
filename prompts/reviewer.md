# Reviewer: <slice>

Read <task>, <coder result>, <kit>/prompts/lean.md>.
Worktree: <absolute path>. Base: <ref>. Exact SHA: <full SHA copied from git>.
Coder model/family: <model/family>. Your family: <different family>.
Parent: <current hc address>. Result: <result path>.

Stop if git HEAD differs or the families are the same.
Read-only: never edit or commit in the lane, never write the forge.
Check every acceptance item and touched trust boundary against real code.
Verify the full check log begins with this SHA and is newer than its commit.
Do NOT rerun the full check. Run targeted tests only.
Try at most five serial, bounded mutants in a scratch copy; remove them and kill
their processes afterwards. Record commands, results, survivors and unverified items.

One pass. Verdict APPROVE or FIX at the exact SHA.
For FIX, every blocker includes file:line, reproducer, impact and an exact unified
patch the coder can apply verbatim. Major means wrong or unsafe behavior.
Minor findings and style are non-blocking follow-ups.
At most one fix round: check only your patch delta, without new hunting.
Local APPROVE is evidence, never a forge approval or owner decision.

Final line: done: <result path>
Then: hc send <parent> "<slice> review: <verdict> at <full SHA>; <result path>"
