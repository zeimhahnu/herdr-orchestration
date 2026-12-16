# Lean rules

The task file is the design. Follow it; raise a wrong design once, with evidence.
No scope improvisation, repeated testing or back-and-forth review loops.

- Coder: targeted tests while editing. Commit locally. Run one full check at the
  final commit, with git rev-parse HEAD logged first. Report once to a file.
- Reviewer: one pass, read-only. Do not rerun the full check. Confirm the coder
  log starts with the exact HEAD and is newer than the commit. Run targeted tests,
  plus at most five serial, time-bounded mutants in a scratch copy. Kill all
  mutant processes afterwards.
- Verdict: APPROVE, or FIX with every blocking finding as an exact unified patch.
  Major means wrong or unsafe behavior. Style and nits never block.
- At most one fix round: coder applies patches verbatim, runs targeted tests,
  commits, then runs one full check. Reviewer checks only that delta against
  its own patches, without new hunting. New minor items go to follow-ups.
- Wait with hc wait, not sleep or polling. No duplicate full checks.
  Send one report line and put the details in a result file.
