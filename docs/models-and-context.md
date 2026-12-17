# Models and context

Choose real IDs from `pi --list-models`. The kit does not pin a changing catalog.

| Tier | Use |
|---|---|
| Small capable | Chores, simple docs and measurements |
| Standard | Small code and ordinary code review |
| Strong reasoning | Complex code and orchestration |
| Strongest review | Credentials, signing, workflows and other trust boundaries |

Do not use a shallow chores model for judgment or evidence grading.
Pair different families, such as OpenAI coder with Anthropic reviewer, or the
reverse. Two providers serving the same family are not independent review.
If either family is unavailable, stop rather than silently substituting.

## Half-context compaction

Use `half-compact` at 50% of the window to reduce context rot. Raise a model's
window using a `models.json` `modelOverrides` entry only to a provider-documented limit.

```sh
half-compact --dry-run openai anthropic
half-compact openai anthropic
half-compact --dry-run '<provider>/<exact-model>'
```

The script reads the context column from `pi --list-models`, accepts numeric,
K and M windows, and writes per-model `reserveTokens = floor(context / 2)` in
settings.json. Other model settings are preserved. No matching models is an error.
Preview before applying. This is a threshold, not an exact timing guarantee:
tool results and model requests can cross it before compaction runs.

For a provider-supported 1M context window, an owner may configure
`~/.pi/agent/models.json` first (substitute an actual supported model ID):

```json
{
  "providers": {
    "<provider>": {
      "modelOverrides": {
        "<model-id>": { "contextWindow": 1000000 }
      }
    }
  }
}
```

This changes Pi's metadata, not the provider's real limits. Verify support and
confirm the listed context before applying half-compact; the reserve becomes
500000. Changing settings does not retroactively configure a running session.

## Usage caps

Record per-model live-agent and spend limits, as well as family and machine caps.
The parent allocates global slots across all machines; idle agents count.
Usage windows may be shared across machines and providers backed by one account.
A model limit is a hold, not permission to start replacements.

Record the provider's reset/retry evidence. Wait with a one-shot timer terminal
and hc wait, then continue the same session and model within the retry budget.
Do not infer quotas from a successful probe. Stop when any budget is exhausted.
