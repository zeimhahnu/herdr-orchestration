#!/bin/sh
# Resource links only, unless settings changes were explicitly requested.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
dry=0
apply=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) dry=1 ;;
        --apply-settings) apply=1 ;;
        *) echo "usage: ./install.sh [--dry-run] [--apply-settings]" >&2; exit 2 ;;
    esac
done
# Refuse ephemeral linked worktrees: installed links must survive lane cleanup.
if [ "$(git -C "$root" rev-parse --git-dir)" != "$(git -C "$root" rev-parse --git-common-dir)" ]; then
    echo "Install from a durable primary checkout, not a linked worktree." >&2
    exit 2
fi
link() {
    source=$1
    target=$2
    if [ -e "$target" ] || [ -L "$target" ]; then
        if [ -L "$target" ] && [ "$(readlink "$target")" = "$source" ]; then return; fi
        echo "Refusing to replace $target" >&2
        exit 2
    fi
    printf 'link %s -> %s\n' "$target" "$source"
    if [ "$dry" = 0 ]; then
        mkdir -p "$(dirname "$target")"
        ln -s "$source" "$target"
    fi
}
link "$root/skills/orchestrator" "$HOME/.pi/agent/skills/orchestrator"
for script in lane check-slots half-compact pr-watch; do
    link "$root/scripts/$script" "$HOME/.local/bin/$script"
done
# Outside auto-discovery: ordinary Pi sessions stay unchanged.
link "$root/extensions" "$HOME/.pi/agent/orchestration-extensions"
if [ "$apply" = 1 ]; then
    if [ "$dry" = 1 ]; then
        echo "would run half-compact openai anthropic"
    else
        "$root/scripts/half-compact" openai anthropic
    fi
fi
