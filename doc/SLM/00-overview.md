# Running Gemma 4 31B IT as opencode's Primary Model — Overview

## Why this guide exists

Opencode is tuned for frontier models (Claude 4.x, GPT-5, Gemini 2.5). Its prompts, 26-tool surface, skill catalog, and reasoning modes all assume a model that plans silently, self-regulates verbosity, and produces structured tool calls at >99% validity. Gemma 4 31B IT is a capable but smaller model; running it against that same surface fails in predictable ways:

- **Tool-call schema errors** from a weaker native function-calling layer.
- **Over-long reasoning stalls** — the model keeps "thinking" past the useful point.
- **Ignored constraints** when the system prompt exceeds ~8 KB.
- **Rate-limit exhaustion** on Google AI Studio's free tier (15 RPM).

This guide is a four-workstream adaptation that makes Gemma 4 31B IT a first-class opencode model.

## The 15 RPM constraint dominates everything

Google AI Studio's free tier allows **15 requests per minute** for Gemma 4 31B IT. That ceiling dictates every design choice:

| Impact area | Consequence |
| --- | --- |
| Tool calls per turn | Must batch / pre-fetch; no chatty `grep→read→grep→read→edit` |
| Subagents | Max 1 active at a time — parallel exploration blows the budget |
| Retries | At most 1 corrective retry on a malformed tool call |
| Interactive feel | Plan for 4s minimum between model calls (bucket refill) |

## Architecture at a glance

```
                    ┌─────────────────────────────────┐
                    │   opencode.jsonc (user config)  │
                    │   model: "google/gemma-4-31b-it"│
                    └──────────────┬──────────────────┘
                                   │
          ┌────────────────────────┴───────────────────────┐
          │                                                │
  ┌───────▼────────┐                              ┌────────▼────────┐
  │ system.ts      │                              │ transform.ts     │
  │ → gemma.txt    │                              │ → gemma sampling │
  │ (Chapter 01)   │                              │   + rate limiter │
  └───────┬────────┘                              │   + tool retry   │
          │                                        │  (Chapter 04)   │
          │                                        └────────┬────────┘
  ┌───────▼────────┐   ┌─────────────────┐        ┌────────▼────────┐
  │ tool/registry  │   │ skill/ (SKILL.md)│       │ provider/google │
  │ gemma filter   │   │ SLM-decomposed   │       │ grammar-forced  │
  │ (Chapter 02)   │   │ skills (Chap 03)│        │ JSON output     │
  └────────────────┘   └─────────────────┘        └─────────────────┘
```

## The four workstreams

| # | Workstream | Chapter | Risk reduced |
| --- | --- | --- | --- |
| WS1 | Prompt engineering — a dedicated, compact `gemma.txt` | [01](01-prompt-engineering.md) | Ignored instructions, over-long output |
| WS2 | Tool surface reduction & description simplification | [02](02-tool-surface.md) | Wrong-tool selection, ambiguous picks |
| WS3 | SLM-tuned skills for task decomposition | [03](03-skills.md) | Open-ended reasoning failures |
| WS4 | Sampling, context, rate limit & grammar-forced decoding | [04](04-sampling-and-guardrails.md) | Malformed tool calls, 429s, context blow-up |

Supporting chapters:

- [05 Config](05-config.md) — the exact `opencode.jsonc` and provider wiring.
- [06 Verification](06-verification.md) — how to prove each workstream works end-to-end.
- [assets/gemma-architecture.md](assets/gemma-architecture.md) — standalone architecture diagram.

## Recommended rollout order

Workstream 4's **sampling and rate limiter** must come first — without them, nothing is testable. Then WS1 (prompt), WS2 (tool surface), WS3 (skills). The grammar-forced JSON fallback from WS4 is last, only applied if WS1–3 don't hit the ≥95% valid-tool-call target.

1. **WS4a** — sampling + token-bucket rate limiter.
2. **WS1** — gemma.txt + routing patch.
3. **WS2** — gemma agent permission map + short tool descriptions.
4. **WS3** — SLM skills + slm-explore/slm-plan subagents.
5. **WS4b** — structured-output + retry guardrails (only if needed).

## Scope and non-goals

**In scope:**
- A dedicated prompt, tool subset, skill pack, and guardrail layer for Gemma 4 31B IT.
- Deep refactor allowed — we may touch `provider/`, `transform.ts`, and `llm.ts`.
- Minimal changes to shared code paths — additive where possible.

**Out of scope:**
- Fine-tuning or LoRA adapters for Gemma.
- Multi-provider failover (Gemma → Claude when rate-limited).
- A new UI for rate-limit visualisation (brief status line text is enough).

## Open item

"Gemma 4 31B IT" does not map cleanly to a publicly-released Google model id as of writing — the closest is Gemma 3 27B IT. Confirm the exact AI Studio model id string before execution. The routing branch in `system.ts` uses a substring match on `"gemma"` so it picks up whichever id is correct.
