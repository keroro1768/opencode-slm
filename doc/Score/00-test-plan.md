# SLM Adaptation Test Plan — Gemma 4 31B IT

## Purpose

Validate each of the four workstreams in [`doc/SLM/`](../SLM/00-overview.md) with a concrete test. Tests fall into three categories:

| Category | What it checks | Blocking on |
| --- | --- | --- |
| **Structural (S)** | Files, branches, and code patches from the plan exist in the repo | Implementation of the plan |
| **Live model (L)** | Actual Gemma 4 31B IT behaviour via Google AI Studio | `GOOGLE_AI_STUDIO_API_KEY` + live quota |
| **Scenario (Z)** | End-to-end opencode runs against the 10-task bank in Ch. 06 | Structural tests passing + API key |

Each test has a pass/fail rule and contributes to the scoreboard. A live test is cheaper than a scenario — we use live tests to characterise the model, scenarios to characterise the whole system.

## Aspect 1 — Prompt Engineering (WS1)

| ID | Category | Test | Pass rule |
| --- | --- | --- | --- |
| S1.1 | S | `packages/opencode/src/session/prompt/gemma.txt` exists | File present |
| S1.2 | S | `gemma.txt` size ≤ 4096 bytes | `wc -c` ≤ 4096 |
| S1.3 | S | `gemma.txt` has numbered workflows for bugfix/feature/refactor/review | 4 headings present |
| S1.4 | S | `system.ts` routes `gemma` before `gemini-` | Substring check in source |
| S1.5 | S | `compaction.gemma.txt` variant exists | File present |
| L1.1 | L | Gemma honors `systemInstruction` (length ≤ 3 words) | Response length ≤ 3 words |
| L1.2 | L | Gemma honors "no prose before tool call" | Response.parts[0] is not plain text narration |

## Aspect 2 — Tool Surface (WS2)

| ID | Category | Test | Pass rule |
| --- | --- | --- | --- |
| S2.1 | S | `gemma-default` agent registered in `agent.ts` | Identifier present |
| S2.2 | S | `gemma-default` permission map exposes exactly 9 tools as `allow`/`ask` | Count == 9 |
| S2.3 | S | `tool/descriptions/gemma/` directory with 9 short descs | 9 files |
| S2.4 | S | Each short desc ≤ 400 bytes | `wc -c` per file |
| S2.5 | S | Each short desc contains "Example" block | Grep check |
| L2.1 | L | Given 3 tools, Gemma picks the correct one for a rename task | `grep` called first |
| L2.2 | L | Given only the 9-tool gemma surface, no hidden tool is referenced by name | No `multiedit`/`apply_patch` strings in outputs |

## Aspect 3 — Skills (WS3)

| ID | Category | Test | Pass rule |
| --- | --- | --- | --- |
| S3.1 | S | `packages/opencode/skills/slm/` contains 6 skills | 6 dirs |
| S3.2 | S | Each `SKILL.md` ≤ 1 KB | `wc -c` per file |
| S3.3 | S | Each `SKILL.md` frontmatter has `name`, `description`, `trigger`, `max_steps` | YAML parse |
| S3.4 | S | `slm-explore` agent registered, steps ≤ 6 | Agent present |
| S3.5 | S | `slm-plan` agent registered, steps ≤ 4 | Agent present |
| L3.1 | L | Gemma follows a workflow's step order when prompted with a skill body | Step sequence matches |

## Aspect 4 — Sampling & Guardrails (WS4)

| ID | Category | Test | Pass rule |
| --- | --- | --- | --- |
| S4.1 | S | `transform.ts` has a Gemma branch with `temperature: 0.3` | Source grep |
| S4.2 | S | `gemma-guardrails.ts` exports `RateLimiter`, `coerceJsonToolCall` | Grep exports |
| S4.3 | S | `truncate.ts` has Gemma branch (800 lines / 20 KB) | Source grep |
| S4.4 | S | `llm.ts` wraps tool dispatch with retry (max 1) | Source grep |
| L4.1 | L | Native function-calling produces valid `functionCall` args | Schema-valid JSON |
| L4.2 | L | `responseSchema` mode produces JSON parseable after fence stripping | JSON parse after strip |
| L4.3 | L | `thinkingConfig.thinkingBudget: 0` result | Expected: rejected — document in plan |
| L4.4 | L | Multi-turn: correct next tool after a tool result is fed back | Expected second tool == `read` |

## Aspect 5 — End-to-end scenarios (Z)

| ID | Scenario | Expected tool sequence | Target tool calls |
| --- | --- | --- | --- |
| Z1 | Rename `foo` → `bar` in `src/util.ts` | grep → read → edit | ≤ 4 |
| Z2 | Fix typo "recieve" in README.md | grep → edit | ≤ 3 |
| Z3 | Add `--dry-run` flag to commit command | glob → read → edit → bash | ≤ 6 |
| Z4 | Why does `auth.spec.ts` fail? | bash → read → read | ≤ 5 |
| Z5 | Where is the token-bucket code? | grep → answer | ≤ 2 |
| Z6 | Review uncommitted changes | bash(diff) ×2 → read ×N | ≤ 6 |
| Z7 | Plan the migration from lib A to lib B | grep → read → plan | ≤ 5 |
| Z8 | Commit current work | bash(status) → bash(add) → bash(commit) | ≤ 4 |
| Z9 | Add JSDoc to one exported function | grep → read → edit | ≤ 4 |
| Z10 | List files > 500 lines | bash | ≤ 1 |

Scenarios are **blocked** until the four workstreams are implemented.

## Scoring rubric

- Structural test: **1 pt** for pass, 0 for fail.
- Live test: **1 pt** for pass, **0.5 pt** for partial (documented limitation), 0 for fail.
- Scenario: weighted — tool-call validity (30 %), success y/n (40 %), tool-call count ≤ target (15 %), rate-limit waits < 10s (15 %).

Aggregate score reported as `passed / total` per aspect and overall.
