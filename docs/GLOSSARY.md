# devflow

An opinionated set of agent skills and workflows, built from upstream skill repos plus patches and owned skills, and installed for one or more agent tools. Use it as is, or fork it to choose your own skills.

## Language

**Provider**:
An agent tool that devflow installs into, such as Claude Code, Codex CLI, Gemini CLI or Cursor: a skills folder plus, where the tool reads one from disk, a global instructions file. Not the company whose model the tool runs.
_Avoid_: Target, harness, model provider

**Managed skill**:
A skill folder in a provider's skills folder that devflow installed and marked as its own. A sync updates or removes only managed skills, and uninstall removes all of them; any other folder is left alone, even one with the same name.
_Avoid_: Installed skill, devflow skill

**Agent docs**:
The git-ignored working material agents write in a project's main checkout (specs, plans, run state and per-repo conventions), kept in `.devflow/`.
_Avoid_: Agent files, working docs

**Devflow section**:
The managed block that devflow writes into each provider's global instructions file, between `devflow` markers. It is for everyone who uses devflow, so nothing about developing devflow itself belongs in it.
_Avoid_: Global rules, managed block

**Contributor instructions**:
The tracked `AGENTS.md` at the root of the devflow repo, read by agents working on devflow itself (and on forks of it). Never installed anywhere.
_Avoid_: Project rules, dev rules

**Smoke run**:
An unattended end-to-end run of a devflow workflow in a throwaway repo, with a stand-in agent answering the workflow's pauses, used to find defects in the skills.
_Avoid_: Smoke test, e2e test

**Model tier**:
One of `cheap`, `standard`, or `capable`: the capability a subagent dispatch asks for. The machine's published model table maps each tier to a model (a slug, or `inherit`) plus, for providers that take it separately, an optional effort.
_Avoid_: Cheap model, most capable model, mid-tier
