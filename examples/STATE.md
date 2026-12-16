# Run <unique-name>

## Authority and budgets
- Owner-approved scope: <slice list and exclusions>
- Publishing: disabled / <explicit grant>
- Identity and branch protection verification: <evidence or forge-free boundary>
- Machines: <CPU, free RAM, reserve, measured agent RSS, integer live cap>
- Global family/model slots: <limits, grants, parent allocator>
- Check slots: <integer per machine>
- Elapsed / spend / usage retries: <limits and used amounts>
- Review: one pass, at most one fix round

## Plan and lanes
| Slice | Dependencies | Owned files | Machine | Coder/family | Reviewer/family |
|---|---|---|---|---|---|
| <slice> | <SHAs> | <paths> | <alias> | <model/A> | <model/B> |

- State JSON / terminal address / name / labels: <paths and observed values>
- Worktree / branch / base / session: <paths and exact refs>
- Briefs / results / logs: <paths>
- Tested SHA / reviewed SHA / integration SHA: <full values copied from git>
- Review verdict / patch / fix round: <evidence>
- PR / required owner decision / head-bound auto-merge: <links and full SHA>
- Cleanup / preserved commits / orphan reconciliation: <evidence>

## Checkpoints
- <time>: <command/action> → <observed result>; next <action>
- Ambiguous actions/holds: <what happened, evidence needed before replay>
- OUTBOX delivery: <report, target address, delivered or pending>

## Summary
- Done: <acceptance evidence and SHA>
- Pending: <remaining work>
- Blocked on: <specific owner/parent decision>
- Next: <single next action>
