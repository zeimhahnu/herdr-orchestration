# Reviewer brief: empty display label

Exact head: <full SHA copied from git>. Base: <base ref>.
Coder: <family A model>. Reviewer: <family B model>.
Worktree: <same worktree, coder must stay idle>.
Read: <coder brief>, <coder result>, <coder check log>.
Result: <absolute state>/review.md. Parent: <current hc address>.

Verify valid labels unchanged, empty/whitespace labels rejected, and no scope growth.
Follow <kit>/prompts/reviewer.md and <kit>/prompts/lean.md.
Read-only. Verify SHA-first log freshness; do not repeat the full check.
Run focused validation tests; at most five serial time-bounded scratch mutants.
APPROVE or FIX at the exact SHA. Every blocker is an exact unified patch.
Minor findings do not block. At most one delta-only fix review.
Finish: done: <result path>; send parent one short verdict line.
