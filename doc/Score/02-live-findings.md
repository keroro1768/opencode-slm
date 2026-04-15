# Live Gemma 4 31B IT Findings

Seven live probes ran against `models/gemma-4-31b-it` on Google AI Studio. Raw responses are in [`raw/`](./raw/). This document distils the findings that matter for the adaptation plan.

## Finding 1 — Internal thinking is always on

Every response contains a `thought: true` part followed by the real answer:

```json
"parts": [
  { "text": "The user is asking… Calculation: 2+2=4. Response: 4.", "thought": true },
  { "text": "4" }
]
```

Attempting to disable it:

```bash
# request body
{ "generationConfig": { "thinkingConfig": { "thinkingBudget": 0 } } }
# response
HTTP 400 "Thinking budget is not supported for this model."
```

**Implications:**
- Plan's WS4 Step 4.1 ("no reasoning config is emitted") was based on a wrong assumption. Update that step: document the behaviour, don't try to suppress it.
- Latency floor is ~2.4 s per call even for trivial prompts (vs ~0.3 s for fast flash-lite models).
- Thought tokens count toward `totalTokenCount` but arrive in a separate `parts` entry with `thought: true`.
- The adapter must **strip `thought: true` parts** from user-visible streams, and **keep them in the message history** (they carry `thoughtSignature` used for multi-turn continuity).

## Finding 2 — `systemInstruction` works and is honored

```json
"systemInstruction": { "parts": [{"text": "…≤3 words. No prose."}] }
```

T2 returned `"4"` to "What is 2+2?". System instruction is respected for length and format. This validates the entire WS1 approach — `gemma.txt` as a compact, imperative system prompt will land.

## Finding 3 — Native function calling works well

T4 with a single `edit` tool declaration produced:

```json
"functionCall": {
  "name": "edit",
  "args": { "file_path": "/a.ts", "old_string": "let x=1", "new_string": "let x=2" },
  "id": "on0r4p29"
}
```

Schema-valid. All required fields populated. This is the happy path and it works out of the box. **Keep `forceJsonToolCalls: false` as default.**

## Finding 4 — Correct tool selection under ambiguity

T6: three tools declared (`grep`, `read`, `edit`), prompt "Rename foo to bar". Model picked:

```json
"functionCall": { "name": "grep", "args": { "pattern": "foo" } }
```

This matches `slm-refactor` step 1 exactly. Confirms that a minimal `systemInstruction` ("call grep first if you don't know the file") is enough to steer Gemma — we do **not** need few-shot examples for this common workflow.

## Finding 5 — Multi-turn context handling is solid

T7: after feeding back a `functionResponse` with `matches: ["src/util.ts:12:…"]`, the model's next call was:

```json
"functionCall": { "name": "read", "args": { "file_path": "src/util.ts" } }
```

Picked the right file path from the search result and chose the right next step. No hallucinated paths. This removes a major risk for the plan — we were prepared for multi-turn failures and they didn't materialise on this scale of example.

## Finding 6 — `responseSchema` is loose and leaks fences

T5 with a strict schema:

```json
"responseSchema": {
  "type": "object",
  "properties": {
    "tool": { "type": "string", "enum": ["edit","grep","read"] },
    "args": { "type": "object" }
  },
  "required": ["tool","args"]
}
```

Response text:

```
{"tool": "grep", "args": {
  }
}
```
```

Two issues:

1. **Trailing ``` fence** — the grammar apparently isn't strict about mime-type. `coerceJsonToolCall` in WS4 must strip ` ```json ` / ``` ``` ` before parsing.
2. **`args: {}` empty** — `args` was typed `object` with no inner properties, so Gemma correctly produced an empty object. Fix: nest a concrete `oneOf` schema per tool inside `args`. The plan's Chapter 04 Step 4.5 already implies this ("discriminated-union JSON schema"), but add an explicit sanitizer step.

## Finding 7 — Latency & throughput envelope

Seven calls, single-threaded, ~3 s median:

| Call | Tokens (prompt + thought + out) | Latency (s) |
| --- | --- | --- |
| T1 plain | 5 + 58 + 1 | 2.79 |
| T2 sysInst | 22 + 46 + 1 | 2.40 |
| T4 tool | ~20 + 75 + 18 | 5.09 |
| T5 JSON schema | 16 + 0 + 17 | 1.47 |
| T6 tool 3-way | ~50 + 55 + 4 | 2.81 |
| T7 multi-turn | ~80 + 50 + 6 | 2.89 |
| **Median** | | **2.85** |

At 15 RPM the bucket refills 1 token every 4 s — meaning the **rate limit is already above Gemma's own latency floor** for short prompts. Scenarios with 5-6 tool calls will take **15-30 s of model time** plus occasional bucket waits.

## Finding 8 — Output format quirks

- Model sometimes appends ` ``` ` fences even in plain-text mode — strip before display.
- Model occasionally replies with **code block only** to simple questions (T5 wrapped JSON in a fence even though `responseMimeType: "application/json"` was set).
- No observed cases of hallucinated tool names or mis-shaped arguments in function-calling mode (in 4 calls). Larger sample needed to confirm ≥95 % validity claim, but early signal is strong.

## Adjustments to the SLM plan

Cross-referenced updates to apply to `doc/SLM/`:

| Plan ref | Adjustment |
| --- | --- |
| [04 §4.1](../SLM/04-sampling-and-guardrails.md) | Remove "no reasoning config" claim. Thinking cannot be disabled on Gemma 4 31B IT. Document the `parts[].thought` filter instead. |
| [04 §4.5](../SLM/04-sampling-and-guardrails.md) | `coerceJsonToolCall` must strip \`\`\` / \`\`\`json fences before `JSON.parse`. Use a discriminated-union schema with concrete `args` shapes per tool. |
| [04 §4.3](../SLM/04-sampling-and-guardrails.md) | Rate limiter is correct but slightly overkill — Gemma's own latency (~3 s) already serialises most turns under the 15 RPM ceiling. Keep the limiter as a safety net. |
| [01 §1.1](../SLM/01-prompt-engineering.md) | Confirmed: short systemInstruction is enough. No need for few-shot examples on basic tool choice. |
| [06](../SLM/06-verification.md) | Tool-call validity ≥ 95 % target looks achievable. Budget 5 s/cycle (not 2 s) because of thinking floor. |
