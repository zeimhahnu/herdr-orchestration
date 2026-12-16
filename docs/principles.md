# Principles

1. Evidence is a command and observed result at a full SHA copied from git.
   Idle is not done. A plan is not test output. List unverified claims plainly.
2. The task file is the design: one behavior, acceptance and explicit exclusions.
   Ask once with evidence if the design is wrong.
3. Separate powers. Coders write, other-family reviewers judge, the orchestrator
   integrates, and branch protection decides merges. The owner sets authority.
4. Review must cross model families, not just provider IDs. No second family:
   stop and ask. A reviewer does not modify the lane or approve on the forge.
5. State lives in durable files. Reconcile with git and hc after restart.
   Ambiguous side effects must never be blindly replayed.
6. One writer per worktree. One integrator per integration branch.
7. Capacity and budgets are integers, recorded before launch. Count orchestrators
   and idle agents. Global family/model slots have one allocator across machines.
8. Credentials enforce identity. Use least privilege and branch protection.
   Pattern hooks are bypassable guard rails, not authorization or isolation.
9. Use event-driven waits. Messages are short pointers to files, not log dumps.
10. Clean exactly what you started. Preserve evidence and never force-remove
    worktrees. Turn repeated failures into checks, not longer prompts.

Tests are offline. Lanes never touch live services. Never weaken a gate or check
to clear a failure. Publishing requires explicit authority and exact-head evidence.
