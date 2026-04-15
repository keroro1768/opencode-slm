# Chapter 02 — Tool Surface Reduction & Description Simplification

## Problem recap

Opencode exposes 26 tools to every model. A smaller model faced with overlapping tools picks the wrong one:

| Overlap | Ambiguity for an SLM |
| --- | --- |
| `edit` / `multiedit` / `write` / `apply_patch` | Which to use for a 2-line change? |
| `grep` / `codesearch` | Semantic vs literal? |
| `bash` / `task` | Execute vs delegate? |
| `read` / `webfetch` | Local file vs URL? |

Each ambiguous pick costs one round-trip. At 15 RPM, that's expensive. The fix: expose only 9 well-defined tools to Gemma, with concise descriptions and 1-line examples.

## Files to touch

- `packages/opencode/src/agent/agent.ts` — add a native agent `gemma-default` with a trimmed `permission` map.
- `packages/opencode/src/tool/registry.ts` — resolve a short description variant when model id includes `gemma`.
- **NEW** `packages/opencode/src/tool/descriptions/gemma/*.txt` — 9 short descriptions.

## The Gemma tool set (9 tools)

**Keep:** `read`, `write`, `edit`, `bash`, `grep`, `glob`, `ls`, `todowrite`, `webfetch`.

**Hide:** `multiedit`, `apply_patch`, `codesearch`, `lsp`, `task` (subagent-as-tool), `question`, `websearch`, `plan`, `external-directory`, `truncate` (auto-applied only, not exposed), `skill` (skills inlined into prompt), MCP tools (off by default).

## Implementation steps

### Step 2.1 — Define the `gemma-default` agent

In `packages/opencode/src/agent/agent.ts`, register a new native agent:

```ts
{
  name: "gemma-default",
  description: "Default primary agent when running Gemma 4 31B IT.",
  mode: "primary",
  native: true,
  permission: {
    read:       "allow",
    write:      "allow",
    edit:       "allow",
    bash:       "ask",       // keep a human in the loop for shell
    grep:       "allow",
    glob:       "allow",
    ls:         "allow",
    todowrite:  "allow",
    webfetch:   "allow",
    // explicit denies — otherwise defaults leak through
    multiedit:  "deny",
    apply_patch:"deny",
    codesearch: "deny",
    lsp:        "deny",
    task:       "deny",
    question:   "deny",
    websearch:  "deny",
    plan:       "deny",
    "external-directory": "deny",
    skill:      "deny",
  },
}
```

**Why `bash: ask`:** rate-limit pressure means a single bad `bash` call costs both a round-trip and potentially damage. The `ask` permission is cheap insurance.

Wire opencode to select this agent automatically when the active model id contains `gemma`. Do this in the same spot where agent defaults are resolved (search for `default.*agent` in `session/index.ts`).

**Acceptance check:** booting opencode with Gemma shows the enabled tools = exactly the 9 listed.

### Step 2.2 — Short description variants

Create `packages/opencode/src/tool/descriptions/gemma/` with 9 files, one per tool. Each file is ≤400 chars, ≤6 lines.

Example — `edit.txt`:

```
Replace text in a file.

Args:
- file_path: absolute path
- old_string: exact text to find (must appear once)
- new_string: replacement

Rule: Read the file in this turn before editing.

Example:
  edit("/src/a.ts", "let x=1", "let x=2")
```

Example — `bash.txt`:

```
Run a shell command.

Args:
- command: the shell command
- description: one short sentence on intent
- workdir: absolute path

Rule: never run destructive commands unasked.

Example:
  bash({command: "bun test", description: "run tests", workdir: "/repo"})
```

Example — `grep.txt`:

```
Search file contents with a regex.

Args:
- pattern: regex
- glob: optional path filter, e.g. "*.ts"
- output_mode: "files_with_matches" | "content" | "count"

Example:
  grep({pattern: "\\bfoo\\b", glob: "**/*.ts"})
```

Author the remaining six (`read`, `write`, `glob`, `ls`, `todowrite`, `webfetch`) in the same style.

**Acceptance check:** each file ≤400 bytes, and each has a 1-line example block.

### Step 2.3 — Registry: pick the short variant

In `packages/opencode/src/tool/registry.ts`, where the tool description is assembled, add:

```ts
function descriptionFor(toolId: string, modelId: string): string {
  if (modelId.toLowerCase().includes("gemma")) {
    const short = tryLoadShortDescription(toolId)  // reads gemma/{toolId}.txt
    if (short) return short
  }
  return defaultDescriptionFor(toolId)
}
```

`tryLoadShortDescription` can be a simple `import.meta.glob` + string load. Keep it sync and fail-open (missing file → fall back to default).

**Acceptance check:** unit test asserting `descriptionFor("edit", "gemma-4-31b-it")` length < 400.

### Step 2.4 — Schema simplification

For each of the 9 kept tools, produce a Gemma-specific parameter schema that:

- Drops optional params Gemma rarely uses correctly (e.g., `replace_all` on `edit`, `head_limit` on `grep`, `multiline` on `grep`, `-A/-B/-C` context on `grep`).
- Sets `additionalProperties: false` on the root.
- Gives every field a 1-line `description` (grammar-constrained decoding in Chapter 04 relies on these).

Store these alongside `packages/opencode/src/tool/descriptions/gemma/` as `*.schema.ts` and swap them in the same `registry.ts` branch.

**Acceptance check:** JSON schema for `grep` in Gemma mode has ≤3 properties.

## Verification steps

1. Boot opencode with Gemma; call `list-tools` (or equivalent debug command). Expect 9 tools.
2. Fire `edit` without a prior `read` — verify the model is still blocked (existing guard).
3. Run the scenario bank from Chapter 06 with the full tool surface vs the Gemma surface. Expect fewer wrong-tool picks with the reduced surface.

## Rollback

Remove the `gemma-default` agent registration. Agent resolution falls back to `default`, which re-enables all tools. Short descriptions remain inert (they're only read when the Gemma branch is active).
