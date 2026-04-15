# Chapter 05 — Config & Provider Wiring

## Problem recap

The four workstreams are only effective when opencode actually dispatches to Gemma 4 31B IT on Google AI Studio. This chapter covers the concrete `opencode.jsonc` block and the provider registration.

## Files to touch

- **NEW or edit** `opencode.jsonc` at the repo root (user config).
- `packages/opencode/src/provider/provider.ts:28-50, 1225, 1526-1529` — confirm Google provider covers AI Studio or add a custom entry.

## `opencode.jsonc` block

```jsonc
{
  "$schema": "https://opencode.ai/config.json",

  "model": "google/gemma-4-31b-it",

  "provider": {
    "google": {
      "npm": "@ai-sdk/google",
      "options": {
        "apiKey": "{env:GOOGLE_AI_STUDIO_API_KEY}",
        "baseURL": "https://generativelanguage.googleapis.com/v1beta"
      },
      "models": {
        "gemma-4-31b-it": {
          "name":    "Gemma 4 31B IT",
          "context": 128000,
          "limit":   { "input": 32000, "output": 8192 },
          "tool_call": true,
          "forceJsonToolCalls": false
        }
      }
    }
  },

  "agent": {
    "primary": "gemma-default"
  }
}
```

Notes:

- `apiKey` uses opencode's env-var expansion — set `GOOGLE_AI_STUDIO_API_KEY` in your shell / `.env`.
- `context: 128000` is the nominal ceiling. Compaction (Chapter 04) triggers far earlier at 24 K so we stay in the sweet spot.
- `limit.input: 32000` is a deliberate soft cap; Gemma degrades past this point on multi-tool reasoning.
- `tool_call: true` turns on the native function-calling path. If empirical results drop below 95 % valid tool calls (see Chapter 06), flip `forceJsonToolCalls: true` to switch to grammar-forced JSON output.

## Env var

Create `.env` (or export in shell):

```
GOOGLE_AI_STUDIO_API_KEY=<your key>
```

Never commit this file.

## Model-id confirmation

"Gemma 4 31B IT" does not map cleanly to a publicly-released Google AI Studio id as of writing. Before running:

```bash
curl -H "x-goog-api-key: $GOOGLE_AI_STUDIO_API_KEY" \
  https://generativelanguage.googleapis.com/v1beta/models \
  | jq '.models[] | select(.name | contains("gemma")) | .name'
```

Use the returned id (e.g., `models/gemma-4-31b-it`) as the `models` key. The system-prompt routing in `system.ts` matches on substring `"gemma"` so any id containing that token works.

## Verification steps

1. `bun run dev`.
2. Status line should show `model: google/gemma-4-31b-it` and `agent: gemma-default`.
3. First prompt — any trivial question. If the response comes back, wiring is live.
4. Inspect the outgoing HTTP request (via a local proxy or debug log): confirm it hits `generativelanguage.googleapis.com` with the Gemma model id.

## Rollback

Remove or comment out the `"model"` override — opencode falls back to its previous default model. The Google provider entry is harmless if unused.
