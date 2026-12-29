---
name: dev-single
description: "Build a single-ticket feature end to end in its own worktree: grill-with-docs → to-spec → your review → implement (or --rigor: plan + subagent-driven development) → final review → PR."
argument-hint: "<feature description | #N> [--fast | --rigor] [--auto]"
disable-model-invocation: true
---

# /dev-single

Arguments: `$ARGUMENTS`

## 1. Parse arguments (strictly)

- **Allowed flags:** `--fast` (the default for a new run, accepted for symmetry with `/dev-multi`), `--rigor`, `--auto`. `--fast` and `--rigor` are mutually exclusive.
  - Any other token starting with `-` (for example `--rigour`) → reply `Unknown flag <token>. /dev-single accepts --fast, --rigor, --auto.` and **stop**.
  - Both `--fast` and `--rigor` → say so and stop.
- **`--auto`:** the user's permission for this run to make the calls it would otherwise stop for. Follow `align`'s [AUTO.md](../align/AUTO.md).
- **Resume or upgrade issue N** only when the sole non-flag argument is `#N`; otherwise the non-flag text is the description, and issue numbers in it are references.
- No description and no `#N` → ask for a one-line feature description and stop.
- State the mode in one line first (on `#N`, once the state file is read), for example: `/dev-single, FAST mode, new feature: "<description>"`, `/dev-single, FAST mode, AUTO, new feature: "<description>"` or `/dev-single, RIGOR mode, resuming #42`.

**Resuming (`#N`):** follow the Resume section of the `align` skill, whose report states the changes below; then make them and continue from the recorded stage.
- A flagless resume keeps the recorded mode (FAST if none or MIXED); only `--fast` or `--rigor` changes it.
- `--auto` turns auto mode on from the current stage. If the state has `auto: true` and this invocation lacks `--auto`, reset it to `false`.
- If the run already has tickets (it was a `/dev-multi` run), stop and tell the user to continue with `/dev-multi #N`.

## 2. Align

Call the Skill tool with `align` (workflow `dev-single`, this mode, whether auto mode is on, the description). It returns once the user has approved the spec. The spec issue #N **is** the ticket.

## 3. Build (stage `building`), inside the feature worktree

**FAST (default):** call the Skill tool with `implement`. Pass the absolute spec path and `#N`.
- `tdd` runs in main-session mode, so it launches its own tester subagent.
- `implement` ends with `spec-review`. Set `spec_review_ran: true` in the state file.

**RIGOR (`--rigor`):**
1. Call the Skill tool with `writing-plans`. Pass the absolute spec path, and the plan path `$MAIN/.devflow/plans/<YYYY-MM-DD>-iss-N-<slug>.md`. The execution method is already chosen: subagent-driven development.
2. Show the user the plan path. **End your turn and wait for approval.** Apply any requested changes to the plan first. (Auto mode: approve it and log the plan path, as in `align`'s AUTO.md.)
3. Call the Skill tool with `subagent-driven-development`. Pass the plan path and the working directory (the feature worktree). It runs a tester before each task, then the implementer, then the task review, and finally its whole-branch review.
4. When it reaches its Finish step, it **returns here** rather than running `finishing-a-development-branch`.
5. Carry its "Rulings I made" list into your final report.

Set stage `built`.

## 4. Final review (stage `reviewed`; by absolute path, never `cd`)

Let `BASE=$(git -C "$WT" merge-base origin/<base> HEAD)`, where `$WT` is the feature worktree.

1. If the state file's `spec_review_ran` is `false` (RIGOR mode), call the Skill tool with `spec-review`. Use fixed point `BASE` and the absolute spec path. Then set it to `true`.
2. If the `spec-review` run on the branch (step 1, or the one `implement` ran when `spec_review_ran` was already `true`) found Critical or Important issues on any axis, dispatch **one** fix subagent on the `standard` tier (`../model-tiers/SKILL.md`) with the spec path and those findings, except any that target acceptance tests: those go under `## Follow-ups` as rulings for the user and don't count as remaining below. Minor findings go into the PR description under "Follow-ups". (Auto mode: if Critical or Important findings remain after that one fix, finish as a draft PR, as in `align`'s AUTO.md.)
3. Call the Skill tool with `verification-before-completion`: full suite, every failure by name, compared with the baseline in the state file.

## 5. Finish (stage `finished`)

Call the Skill tool with `finishing-a-development-branch`, preselecting **option 2 (push + PR)** against `<base>`.
- It asks the user **one confirmation** before pushing; the user may pick merge or keep instead. (Auto mode: no confirmation; push and open the PR. A draft PR if verification failed or findings remain.)
- The PR body follows the `pr` skill's sections, then appends a `## Follow-ups` section (the Minor findings and any rulings left open) and the line `Closes #N`. In auto mode, add `## Auto decisions` after `## Follow-ups` (see `align`'s AUTO.md).

Record the PR URL in the state file. Report: the PR URL, test evidence, rulings (RIGOR mode), and follow-ups.
