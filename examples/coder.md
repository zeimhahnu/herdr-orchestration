# Coder brief: reject an empty display label

Worktree: <absolute worktree>. Branch: agent/label. Base: <base ref>.
Model: <coder model from family A>. Parent: <current hc address>.
State/result: <absolute state>/coder-result.md.
Check log: <absolute state>/coder-check.log.

Goal: an all-whitespace display label returns a validation error.
Acceptance: valid labels remain unchanged; empty and whitespace-only labels fail
with the documented validation error, proven by offline unit tests.
Owned files: <validator module>, <validator test>.
Out of scope: UI, network, database migrations, other validation rules.

Follow <kit>/prompts/coder.md and <kit>/prompts/lean.md.
Commit locally, never push. Targeted tests while editing; one full
<check command> at the final commit with HEAD logged first.
Report acceptance → observed evidence, full SHA and unverified items.
Finish: done: <result path>; send parent one line with full SHA.
