---
name: model-tiers
description: "Devflow building block: resolve a cheap, standard, or capable subagent tier to this machine's model and effort. Use only when a workflow or skill dispatches a subagent, or the user asks for it by name."
---

# Model tiers

Every subagent dispatch names one tier: `cheap`, `standard`, or `capable`. This skill maps that tier to the model, and the effort where the provider takes one, that this machine set for the current provider. Never invent a product model name or an effort.

## Lookup

1. Published table: `$XDG_CONFIG_HOME/devflow/models.json` when `XDG_CONFIG_HOME` is set, otherwise `~/.config/devflow/models.json`.
2. Read the row for the provider you are running as: `claude`, `codex`, `gemini`, or `cursor`.
3. If the file, the row, or the named tier is missing, **stop**. Tell the user to run `./sync.sh models` in the devflow clone. Do not guess a model and do not fall back to the session model unless the table says `inherit`.
4. The tier is an object: `{"model": "<slug>"}`, plus `"effort": "<level>"` when one is set. Dispatch as your provider's rule below says.

## Dispatch, per provider

- **Claude:** pass `model` as the subagent tool's model. If the model is `inherit`, pass no model: the subagent runs on the session model. If the tier has an `effort`, pass it as the subagent tool's effort: this table is the explicit instruction to set it. With no `effort`, pass none.
- **Codex:** spawn the subagent with `model` as its model and `effort` as its reasoning effort. `inherit` means pass no model; no `effort` means pass none.
- **Cursor:** effort is part of the model name (e.g. `claude-opus-5[effort=high]`, `grok-4.7-xhigh-fast`), so `model` is the whole setting: pass it exactly as written. `inherit` means pass no model.
- **Gemini:** the parent can't set a subagent's effort; it comes from `thinkingLevel` in Gemini's own settings. Pass `model` if your dispatch accepts one; `inherit` means pass no model.

Skills choose the tier. This table chooses the model and effort.
