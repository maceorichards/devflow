---
name: model-tiers
description: "Devflow building block: resolve a cheap, standard, or capable subagent tier to this machine's model slug. Use only when a workflow or skill dispatches a subagent, or the user asks for it by name."
---

# Model tiers

Every subagent dispatch names one tier: `cheap`, `standard`, or `capable`. This skill maps that tier to the slug the current provider expects. Never invent a product model name.

## Lookup

1. Published table: `$XDG_CONFIG_HOME/devflow/models.json` when `XDG_CONFIG_HOME` is set, otherwise `~/.config/devflow/models.json`.
2. Read the row for the provider you are running as: `claude`, `codex`, `gemini`, or `cursor`.
3. If the file, the row, or the named tier is missing, **stop**. Tell the user to run `./sync.sh models` in the devflow clone. Do not guess a model and do not fall back to the session model unless the table says `inherit`.
4. Dispatch with that tier's value. `inherit` means the session model.

Skills choose the tier. This file chooses the slug.
