# Bootstrap an orchestration run

Read <kit>/README.md and <kit>/skills/orchestrator/SKILL.md.
Ask the owner to fill every placeholder before starting. Stop on unanswered asks.

1. Inventory: repo, AGENTS.md, hc version (0.1.23+), Pi version (1.10+),
   pi --list-models, model families, machine CPUs, free RAM and measured agent RSS.
   Need two families for independent review. Name one offline check command.
2. Ask for scope, authority, a durable state directory, time/spend/retry limits,
   machine caps and global model/family caps. Parent owns global slot allocation.
3. Verify branch protection, CI, required reviews and a separate agent identity
   unable to approve or bypass gates. Otherwise the owner/admin must verify a
   forge-free environment without owner credentials or forge network access.
   Failed auth alone is not proof. Stop if the boundary is not confirmed.
4. Install from a durable primary kit clone: ./install.sh --dry-run, then
   ./install.sh. Do not alter settings without permission. Preview half-compact.
5. Start fresh Pi with -e <kit>/extensions/guard-rails.ts. Use the README's harmless
   bash-tool self-test: it must be blocked. A prompt cannot retrofit the hook.
6. Copy examples/STATE.md, coder.md and reviewer.md into the state directory.
   Ask the owner for one small slice with explicit acceptance and exclusions.
   Create an integration branch locally. Start its coder with lane start.
7. Wait with lane wait. A result needs an actual result file, the exact SHA and
   one successful final check log. Start the other-family reviewer with --existing
   while the coder is settled. Keep the coder idle during review.
8. Follow prompts/lean.md: one read-only review, at most one fix round in the same
   sessions, targeted tests only in review. Stop on unresolved major behavior.
9. Integrate locally, prove the clean merge tree, check the final integration SHA,
   and review the combined diff at that SHA before authorized publication.
   Default forge-free: hand commits and evidence to the owner instead.
10. Write Done / Pending / Blocked on / Next and clean only recorded terminals.
    Scale or add a remote machine only with explicit capacity/authority allocation.
