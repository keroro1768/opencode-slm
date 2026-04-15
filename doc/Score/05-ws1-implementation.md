# WS1 Implementation Result — Prompt Engineering

## What was done

| File | Change |
| --- | --- |
| `packages/opencode/src/session/prompt/gemma.txt` | **NEW** — 2767 bytes, 6 named workflows (bugfix / feature / refactor / review / locate / shell-recipe), 3 few-shot examples, 5 hard stops |
| `packages/opencode/src/session/system.ts` | Added `import PROMPT_GEMMA` and a `model.api.id.toLowerCase().includes("gemma")` branch in `SystemPrompt.provider()` before the `gemini-` check |
| `packages/opencode/src/agent/prompt/compaction.gemma.txt` | **NEW** — 463 bytes, strict 3-section summary format |
| `packages/opencode/src/agent/prompt/summary.gemma.txt` | **NEW** — 214 bytes, 1-2 sentence PR-style summary |
| `scripts/slm-tests/scenarios.py` | Harness now loads `gemma.txt` as the system prompt (env override `SLM_PROMPT=minimal` to restore the old minimal prompt for A/B comparison) |

## Scoreboard delta

| Aspect | Before WS1 | After WS1 | Delta |
| --- | --- | --- | --- |
| Structural WS1 | 0 / 5 | **5 / 5** | +5 |
| Live | 5 / 5 | 5 / 5 | 0 |
| Scenarios | 4 / 10 | **5 / 10** | **+1** |
| **Total** | 9 / 45 | **15 / 45** | +6 |

## Per-scenario comparison

| ID | Before | After | Call count before → after | Observation |
| --- | --- | --- | --- | --- |
| Z1 | ❌ | ❌ | 8 → 8 | Test-design flaw (`src/util.ts` doesn't exist). Workflow not applicable. |
| Z2 | ❌ | ❌ | 8 → 8 | Still over-greps variants. Workflow fires but the "last 2 zero matches" hard stop isn't tripped because matches DO exist. Needs WS3 `slm-bugfix` with `max_steps: 3`. |
| Z3 | ✅ (grace) | ✅ (grace) | 8 → 8 | Same. Workflow fired but `feature` pattern exploration still runs up to the cap. |
| Z4 | ✅ | ✅ | 3 → 2 | Slight improvement — one less bash probe. |
| Z5 | ❌ | ❌ | 8 → 8 | Test-design flaw (token-bucket code doesn't exist yet). Hard stop for "0 matches in last 2" didn't trip — initial greps returned partial matches. |
| Z6 | ✅ | ✅ | 2 → 3 | Same outcome; one extra `git diff` variant. Marginal regression. |
| Z7 | ❌ | ❌ | 8 → 8 | Plan-before-implementing task. Needs WS3 `slm-plan` subagent cap — prompt alone isn't enough. |
| Z8 | ✅ | ✅ | 2 → 4 | Still passes. Gemma added a `git add` dry-run step for thoroughness — not a regression in quality, just in count. |
| Z9 | ❌ | ❌ | 8 → 8 | JSDoc add — model did `read×2 → grep → bash×5` searching for "exported function" patterns. Needs concrete workflow entry or skill. |
| Z10 | ❌ | **✅** | 6 → **3** | **Direct gemma.txt attribution.** First tool call used `find . -type f -exec wc -l {} + \| sort -rn \| head` — nearly verbatim from the shell-recipe section. Flip from fail to pass. |

## What gemma.txt clearly helped with

**Z10 is the clean win.** The `shell-recipe` section in gemma.txt reads:

```
- List files >N lines: `find . -name '*.ts' -exec wc -l {} + | sort -rn | head`
```

Gemma's first bash call was:

```
find . -type f -exec wc -l {} + | sort -rn | head -n 5
```

Pattern matches exactly. Went from 6 calls to 3, failure → success. This confirms shell-recipe patterns in the system prompt pay off immediately for ambiguous bash tasks.

## What gemma.txt did NOT fix (requires other workstreams)

1. **Over-greps on ambiguous matches (Z2).** The hard stop `"if your last 2 greps returned 0 matches, STOP"` only fires on zero-match runs; Gemma's variant-spraying produces matches each time, so the stop never triggers. Needs the skill-level `max_steps: 3` from WS3's `slm-bugfix`.

2. **Pre-planning over-exploration (Z7).** The prompt has no "plan" workflow. Needs WS3's `slm-plan` subagent with `steps: 4` as a hard cap.

3. **Phantom-target over-search (Z1, Z5).** Test-design flaws in the bank (asking for files/symbols that don't exist). Strictly speaking, the workflow caps should still stop faster — but the prompt's hard stop only triggers on zero-match greps, and initial probes returned partial matches. A stricter stop like "if >4 greps on the same goal, STOP" would catch these.

4. **JSDoc addition (Z9).** No dedicated workflow. Model did `read → grep → bash×5` hunting for an exported function. Best fix is a `slm-feature` skill that says "read file, pick first export, edit — 3 calls max".

## Token cost

| | Before | After |
| --- | --- | --- |
| System prompt bytes | ~280 (minimal harness prompt) | 2767 (`gemma.txt`) |
| Avg thinking tokens per call | ~55 | ~60 (+9%) |
| Avg latency per call | ~3.0 s | ~3.1 s |

The extra prompt length adds almost no measurable latency; gemma.txt is a near-free upgrade.

## Conclusion on WS1

Prompt engineering alone delivers:
- Structural: full 5/5 (expected; this is the scope of WS1).
- Scenarios: +1 flip (Z10) directly attributable to a recipe example.
- No regressions in previously-passing scenarios.

**The remaining failures all map 1-to-1 to WS3 (skills) and WS2 (tool surface).** The prompt set the ceiling it was designed for — further gains need the skill `max_steps` caps to terminate wandering.

## Re-running

```bash
# default: uses gemma.txt
python scripts/slm-tests/scenarios.py

# A/B: force the old minimal prompt
SLM_PROMPT=minimal python scripts/slm-tests/scenarios.py
```

Raw per-scenario JSON is in [`raw/scenarios-ws1/`](./raw/scenarios-ws1/); the pre-WS1 baseline is in [`raw/scenarios/`](./raw/scenarios/).
