# Chapter 01 — Prompt Engineering (`gemma.txt`)

## Problem recap

Opencode ships six model-specific prompts — `anthropic.txt` (8 KB), `gpt.txt` (9 KB), `gemini.txt` (15 KB), `beast.txt` (11 KB), `kimi.txt`, `default.txt`. All assume a model that self-regulates and parses prose rules reliably. Gemma 4 31B IT is a literal instruction-follower: it thrives on short imperative sentences, numbered steps, and worked examples. It degrades quickly on:

- Prompts over ~4 KB (instruction leakage).
- Implicit reasoning cues ("consider…", "think about…").
- Overlapping guidance between sections.

A dedicated `gemma.txt` of ≤4 KB, structured as imperative rules + numbered workflows + few-shot examples, is the single highest-leverage change.

## Files to touch

- **NEW** `packages/opencode/src/session/prompt/gemma.txt`
- `packages/opencode/src/session/system.ts:19-32` — add routing branch.
- `packages/opencode/src/agent/prompt/compaction.txt` — branch an SLM variant for shorter summaries.
- `packages/opencode/src/agent/prompt/summary.txt` — branch an SLM variant.

## Implementation steps

### Step 1.1 — Author `gemma.txt`

Create `packages/opencode/src/session/prompt/gemma.txt` with the following structure. Keep total size ≤4 KB.

```
You are a coding agent. You use tools to read, edit, and run code in this repository.

# How you work
1. Read before you write. Never edit a file you have not Read in this turn.
2. One tool call per message unless two calls are fully independent.
3. Do not narrate what you are about to do. Just call the tool.
4. After the last tool call, answer in <=3 sentences. No summaries of your own work.

# Tool rules
- Emit tool calls as JSON exactly matching the schema. No surrounding prose.
- If you do not know which file holds a symbol, call grep first. Do not guess paths.
- bash: always pass `description` and `workdir`. Never run destructive commands unasked.

# Workflows (pick the matching one; follow the steps)

## bugfix
1. grep for the error message or broken symbol.
2. read the matching file(s).
3. edit exactly one file.
4. bash: run the smallest repro or test.
5. If still broken: go to step 1. Max 3 loops.

## feature
1. grep/glob to locate the nearest existing pattern.
2. read the 1-2 files that define the pattern.
3. write or edit one file.
4. bash: run the smoke test.

## refactor
1. grep for all call sites.
2. read each call site once.
3. edit each site; batch into multiedit only if schema is available.
4. bash: run the test suite scoped to the touched area.

## review
1. bash: `git diff --stat` then `git diff`.
2. read files with non-trivial diffs.
3. write findings as bullet points.

# Examples

User: "rename the helper `foo` to `bar`."
Correct tool sequence:
  grep({pattern: "\\bfoo\\b"})
  read({file_path: ".../a.ts"})
  edit({file_path: ".../a.ts", old_string: "foo", new_string: "bar"})

User: "why does the test `auth.spec.ts` fail?"
Correct tool sequence:
  bash({command: "bun test auth.spec.ts", description: "reproduce failure"})
  read({file_path: ".../auth.spec.ts"})
  read({file_path: ".../auth.ts"})

# Hard stops
- Do not produce more than 10 tool calls in a single turn without user confirmation.
- Do not write new files if editing an existing one suffices.
- Do not add comments unless the user asked. Do not add emoji.
- Do not apologise.
```

**Acceptance check:** file exists, size ≤4096 bytes, `wc -l` ≤ 80 lines.

### Step 1.2 — Add routing in `system.ts`

In `packages/opencode/src/session/system.ts` inside the `provider(model)` function (~line 19-32), add the Gemma branch **before** the generic Gemini branch (so `gemma-…` does not match `gemini-`):

```ts
if (model.api.id.toLowerCase().includes("gemma")) return [PROMPT_GEMMA]
if (model.api.id.includes("gemini-")) return [PROMPT_GEMINI]
```

Add the import at the top of the file:

```ts
import PROMPT_GEMMA from "./prompt/gemma.txt"
```

**Acceptance check:** `opencode` started with `model: google/gemma-4-31b-it` logs the resolved prompt file name as `gemma.txt` (add a `console.debug` behind the existing debug flag if needed; remove before merge).

### Step 1.3 — Shorten compaction + summary prompts for Gemma

Opencode uses `compaction.txt` when context fills. Its current text assumes a model that can produce a structured multi-section summary. For Gemma:

- Duplicate `packages/opencode/src/agent/prompt/compaction.txt` → `compaction.gemma.txt` and rewrite to ≤1 KB:

  ```
  Summarise the conversation so far.
  Output:
    # Goal
    <one sentence>
    # Files touched
    <bullet list of absolute paths>
    # Open tasks
    <bullet list, or "none">
  Rules: no prose outside these sections. No quotes. No code blocks.
  ```

- Do the same for `summary.txt` → `summary.gemma.txt` (≤500 B, 1-2 sentence PR-style summary, first person).

- Where these prompts are loaded, select the `.gemma.txt` variant when the active model id contains `gemma`. Centralise via a tiny helper to avoid repeating the check.

**Acceptance check:** triggering compaction with Gemma produces a summary ≤800 tokens with the three sections above.

### Step 1.4 — Environment block trim

Opencode injects an environment block (model id, cwd, platform, git status, skills catalog). For Gemma, omit the skills catalog (skills are inlined into gemma.txt via workflows — see Chapter 03). Trim to:

```
<env>
model: gemma-4-31b-it
cwd:   <abs path>
os:    <platform>
git:   <branch>
</env>
```

Gate on `model.api.id.includes("gemma")`.

**Acceptance check:** env block ≤400 bytes when Gemma is active.

## Verification steps

1. `bun run dev` → start opencode with `model: google/gemma-4-31b-it`.
2. Ask: "what is 2+2?" — expect one short sentence, no tool calls.
3. Ask: "rename `foo` to `bar` in src/util.ts" — expect exactly `grep → read → edit`.
4. Compare the logged system prompt size: should be ≤6 KB total (gemma.txt + env, no skills bloat).

## Rollback

Revert the routing branch in `system.ts` and delete `gemma.txt`. The default prompt kicks back in.
