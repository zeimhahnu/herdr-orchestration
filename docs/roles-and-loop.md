# Roles and loop

| Role | Responsibility | Boundary |
|---|---|---|
| Owner | Scope, budgets, trust decisions | Never silently impersonated |
| Orchestrator | Plan, delegate, verify, integrate, publish if authorized | No self-approval |
| Planner | Dependencies, risk and conflicting files | Read-only |
| Coder | One slice, local commit and final check | No forge writes |
| Reviewer | Exact-SHA adversarial review, other family | Read-only lane |
| Gate | Required CI and protected reviews | Never weakened to clear a hold |
| Remote orchestrator | Assigned work and durable reports | Parent owns integration |

Intake → plan → coder → review → optional one fix → integrate → draft PR → gate.
Independent slices run in parallel. Their review lanes can run alongside unrelated
coders. A reviewer sharing a coder's worktree requires that coder to remain settled.

The task is the design. The coder runs targeted tests during development and one
full check at the final commit, logging HEAD first. The reviewer checks log
freshness and exact SHA, runs targeted tests and at most five bounded mutants,
and does not repeat the full suite. Every blocking FIX is an exact unified patch.
The coder applies it verbatim. One delta-only re-review follows, never a new hunt.
Minor findings remain follow-ups. Unresolved major behavior stops the slice.

The integrator merges only approved heads locally. For a merge with two parents,
compare the result of `git merge-tree --write-tree <parent1> <parent2>` to
`git rev-parse HEAD^{tree}`. Any conflict resolution is new code needing review.
The final integration SHA gets one full check and a combined-diff other-family
review against the target base before publication. Do not reuse a slice approval
as combined-diff approval.

Only the authorized publisher pushes review branches and opens draft PRs.
Its body links acceptance evidence, logs, families, reviewed SHA and unverified
items. Local APPROVE is not a forge review. The owner approves protected changes
at the final head. Only full-head-bound squash auto-merge may be requested.
Any head change invalidates prior approval.
