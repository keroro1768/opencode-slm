# Architecture Reference — Gemma 4 31B IT in opencode

Standalone reference diagram for the four-workstream adaptation. See [`../00-overview.md`](../00-overview.md) for the narrative.

```
                    ┌─────────────────────────────────┐
                    │   opencode.jsonc (user config)  │
                    │   model: "google/gemma-4-31b-it"│
                    │   agent: "gemma-default"        │
                    └──────────────┬──────────────────┘
                                   │
        ┌──────────────────────────┼──────────────────────────┐
        │                          │                          │
        ▼                          ▼                          ▼
┌──────────────┐         ┌──────────────────┐       ┌────────────────────┐
│  system.ts   │         │  agent/agent.ts  │       │  transform.ts      │
│  prompt      │         │  permission map  │       │  sampling          │
│  routing     │         │  (9 tools only)  │       │  T=0.3, topP=0.9   │
│  ↓           │         │  ↓               │       │  no reasoning cfg  │
│  gemma.txt   │         │  gemma-default   │       │                    │
│  (WS1, ≤4KB) │         │  slm-explore     │       │  (WS4 sampling)    │
│              │         │  slm-plan        │       └────────────────────┘
└──────────────┘         │  (WS2 + WS3)     │
                         └──────────────────┘
                                   │
        ┌──────────────────────────┼──────────────────────────┐
        ▼                          ▼                          ▼
┌──────────────┐         ┌──────────────────┐       ┌────────────────────┐
│ tool/        │         │ skills/slm/*     │       │ gemma-guardrails.ts│
│ registry     │         │  SKILL.md pack   │       │  ─ RateLimiter     │
│ ↓            │         │  ─ slm-bugfix    │       │    (15/min bucket) │
│ short descs  │         │  ─ slm-feature   │       │  ─ retry on bad    │
│ + trimmed    │         │  ─ slm-refactor  │       │    tool call       │
│ schemas      │         │  ─ slm-review    │       │  ─ JSON coercion   │
│ (WS2)        │         │  ─ slm-explore   │       │    fallback        │
│              │         │  ─ slm-commit    │       │  (WS4 guardrails)  │
└──────────────┘         │  (WS3)           │       └────────────────────┘
                         └──────────────────┘                 │
                                                              ▼
                                                     ┌────────────────────┐
                                                     │ Google AI Studio   │
                                                     │ generativelanguage │
                                                     │ .googleapis.com    │
                                                     │ (15 RPM free tier) │
                                                     └────────────────────┘
```

## Data flow per turn

```
  user ──prompt──▶  session  ──build system prompt──▶  [gemma.txt + env + skills]
                        │
                        ├──▶ transform.ts (sampling: T=0.3, topP=0.9, topK=40)
                        │
                        ├──▶ gemmaLimiter.acquire()   ← blocks if bucket empty
                        │
                        ├──▶ Google AI Studio          ← HTTP
                        │         │
                        │         ▼
                        │   tool call JSON
                        │         │
                        ├──▶ validate (Zod)
                        │         │
                        │       invalid? ──▶ retry once with synthetic "fix it" msg
                        │         │
                        │       valid ──▶ dispatch to tool
                        │
                        └──▶ result ──▶ truncate (800 lines / 20KB) ──▶ next turn
```

## Key numbers

| Knob | Value for Gemma | Default (Claude) |
| --- | --- | --- |
| System prompt size | ≤4 KB | 8-15 KB |
| Exposed tools | 9 | 26 |
| Temperature | 0.3 | model-dependent |
| topP / topK | 0.9 / 40 | 1.0 / unset |
| Reasoning / thinking | disabled | adaptive |
| Truncation lines / bytes | 800 / 20 KB | 2000 / 50 KB |
| Compaction trigger | 24 K tokens | ~150 K |
| Rate limit | 15/min, bucket | provider-native |
| Max tool-call retries | 1 | 0 |
| Subagent concurrency | 1 | unbounded |

## Gating rule

All Gemma-specific behaviour is triggered by:

```ts
model.api.id.toLowerCase().includes("gemma")
```

Every new branch in `system.ts`, `transform.ts`, `truncate.ts`, `registry.ts`, and `llm.ts` uses this same check. Remove the check in any one file to disable that slice of the adaptation.
