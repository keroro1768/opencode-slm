# Chapter 03 — SLM-Tuned Skills for Task Decomposition

## Problem recap

Skills in opencode are short `SKILL.md` files that get injected into the system prompt. They turn open-ended requests into prescribed tool sequences. For a large model, skills are nice-to-have. For Gemma 4 31B IT, they are the mechanism that converts "implement feature X" (which the model handles badly) into "follow steps 1-6" (which it handles well).

The existing subagents (`explore`, `plan`, `general`) assume a strong model too: `general` is open-ended, `explore` can produce dozens of tool calls, and `plan` expects the model to synthesise a coherent multi-step strategy. All three need SLM-tuned replacements.

## Files to touch

- **NEW** `packages/opencode/skills/slm/slm-{bugfix,feature,refactor,review,explore,commit}/SKILL.md` — 6 skills.
- `packages/opencode/src/agent/agent.ts` — add `slm-explore` and `slm-plan` subagents (replacing `explore`/`plan`/`general` when Gemma is active).
- `packages/opencode/src/skill/index.ts` — reuse existing discovery; no code changes expected.

## Design principles for SLM skills

1. **Every skill is a numbered workflow**, never prose advice.
2. **Hard step caps** — if the workflow exceeds N steps, the skill tells the model to stop and report.
3. **One tool per step** — never "read and grep in parallel".
4. **Triggers are simple keyword lists** — no regex, no semantic matching.
5. **Skill body ≤1 KB** — the total skill pack must fit under ~2 KB when all skills are inlined.

## Implementation steps

### Step 3.1 — Skill template

All six skills share this YAML+markdown template:

```yaml
---
name: slm-<kind>
description: <one sentence on when to use>
trigger: ["<keyword>", "<keyword>", ...]
max_steps: 6
---

Steps:
1. <imperative, one tool call>
2. ...

Constraints:
- <hard rule>
- <hard rule>

Stop and report if:
- <condition>
```

### Step 3.2 — Author the six skills

Create each `SKILL.md` under `packages/opencode/skills/slm/`:

**`slm-bugfix/SKILL.md`**
```
---
name: slm-bugfix
description: Fix a described bug. Use when the user reports broken behaviour or an error.
trigger: ["bug", "fix", "broken", "error", "crash", "fails"]
max_steps: 6
---

Steps:
1. grep for the symptom string or error message.
2. read the file(s) that match.
3. State the root cause in one sentence.
4. edit exactly one file.
5. bash: run the failing test or repro.
6. If still broken, restart at step 1. Max 3 loops total.

Constraints:
- Never edit more than 1 file per loop.
- Never run bash without a clear expected outcome.

Stop and report if:
- After 3 loops the bug persists.
- The root cause is outside the repository.
```

**`slm-feature/SKILL.md`**
```
---
name: slm-feature
description: Add a small new capability to the codebase.
trigger: ["add", "implement", "feature", "support"]
max_steps: 6
---

Steps:
1. glob for files matching the feature domain.
2. read the 1-2 closest existing patterns.
3. write or edit one file to add the feature.
4. bash: run the smoke test for the touched module.
5. If tests fail, read the failure output and edit once more.

Constraints:
- Reuse existing helpers; do not introduce new dependencies.
- Keep the diff under 80 lines.

Stop and report if:
- The feature needs changes in more than 3 files.
```

**`slm-refactor/SKILL.md`**
```
---
name: slm-refactor
description: Rename or move code without behaviour change.
trigger: ["rename", "refactor", "move", "extract"]
max_steps: 6
---

Steps:
1. grep for all call sites of the symbol.
2. read each call-site file once.
3. edit each call site. One file per tool call.
4. bash: run the full test suite scoped to the touched directory.

Constraints:
- No behaviour change. No logic tweaks "while we're here".
```

**`slm-review/SKILL.md`**
```
---
name: slm-review
description: Review uncommitted or branched changes.
trigger: ["review", "check diff", "look at changes"]
max_steps: 5
---

Steps:
1. bash: git diff --stat
2. bash: git diff
3. read files with non-trivial diffs (>10 lines).
4. Write findings as bullet points, grouped: correctness / style / risk.
```

**`slm-explore/SKILL.md`**
```
---
name: slm-explore
description: Find where something lives in the codebase.
trigger: ["where is", "find", "locate", "which file"]
max_steps: 4
---

Steps:
1. grep for the symbol or literal.
2. If >10 matches, narrow with glob filter.
3. read the top-ranked match.
4. Answer in one sentence with the file path.
```

**`slm-commit/SKILL.md`**
```
---
name: slm-commit
description: Stage and commit current changes.
trigger: ["commit", "save work"]
max_steps: 4
---

Steps:
1. bash: git status
2. bash: git diff --staged (if empty, git add the relevant files by name)
3. bash: git commit -m "<type>: <subject>"
4. bash: git status to confirm clean tree.

Constraints:
- Never use `git add -A` or `git add .`
- Never use --no-verify or --amend unless asked.
```

**Acceptance check:** each `SKILL.md` ≤1 KB, frontmatter valid YAML, `max_steps` present.

### Step 3.3 — Gate skills to Gemma only

The SLM skill pack should be loaded only when the active model is Gemma. Two options:

1. Put all six skills under `packages/opencode/skills/slm/` and, in the skill loader, filter on `model.api.id.includes("gemma")`.
2. Add a `models: ["gemma-*"]` frontmatter field to each SKILL.md and extend the loader to honour it.

Option 2 is cleaner long-term (it generalises to other SLMs). Prefer it.

**Acceptance check:** when model is Claude, `skills.list()` does not include `slm-*`.

### Step 3.4 — SLM subagent replacements

In `packages/opencode/src/agent/agent.ts`, add two native agents:

**`slm-explore`** — replacement for `explore`:
```ts
{
  name: "slm-explore",
  mode: "subagent",
  native: true,
  description: "Find files and definitions in the codebase. Use for simple locate-this queries.",
  steps: 6,
  permission: { glob: "allow", grep: "allow", read: "allow" /* all others deny */ },
  prompt: `You find where things live. Steps: glob/grep → read 1 match → answer in one sentence with the path. Never produce prose. Max 6 tool calls.`,
}
```

**`slm-plan`** — replacement for `plan`:
```ts
{
  name: "slm-plan",
  mode: "subagent",
  native: true,
  description: "Produce a numbered 3-7 step implementation plan. Read-only.",
  steps: 4,
  permission: { glob: "allow", grep: "allow", read: "allow" /* all others deny */ },
  prompt: `You produce plans. Output format: a numbered list, 3-7 steps, each step is imperative and names a file. No prose. No alternatives. Max 4 tool calls before emitting the plan.`,
}
```

Do **not** register an SLM `general` subagent — the skills cover the same ground with less open-ended reasoning.

When the active model is Gemma, route the built-in `explore`/`plan` agent requests to `slm-explore`/`slm-plan`. A simple alias map in the agent resolver is enough.

**Acceptance check:** invoking "plan this refactor" with Gemma dispatches to `slm-plan` and returns a numbered list in ≤4 model turns.

## Verification steps

1. Boot opencode with Gemma. Ask "where is the token bucket code?" — expect `slm-explore` to fire with 1-2 tool calls and answer with a single path.
2. Ask "add a --dry-run flag to the commit command" — expect `slm-feature` workflow (glob → read → write/edit → bash).
3. Ask "plan the migration from X to Y" — expect `slm-plan` output: a numbered list, no prose headers.
4. Count tool calls per scenario: target ≤6 per task (matches the skill `max_steps`).

## Rollback

Remove `packages/opencode/skills/slm/` and the two new agent registrations. Default skill + subagent set takes over.
