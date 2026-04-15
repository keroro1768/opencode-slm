# Chapter 04 — Sampling, Context, Rate Limit & Grammar-Forced Decoding

## Problem recap

Three concrete failure modes demand a guardrail layer:

1. **Meandering outputs** — Gemma's default sampling (T≈0.7, no top_p cap) produces long, divergent responses that ignore the prompt's length constraints.
2. **Rate-limit bursts** — 15 RPM on Google AI Studio means any uncontrolled tool loop hits a 429 within seconds.
3. **Malformed tool calls** — occasional schema-violating JSON from Gemma needs detection + a single constrained retry, not a user-facing failure.

This chapter is the "deep refactor" piece.

## Files to touch

- `packages/opencode/src/provider/transform.ts:324-360` — Gemma sampling branch.
- `packages/opencode/src/provider/transform.ts:364-743` — ensure no reasoning config is emitted for Gemma.
- `packages/opencode/src/provider/llm.ts:211-230` — hook in the retry loop.
- **NEW** `packages/opencode/src/provider/gemma-guardrails.ts` — rate limiter, tool-call validator, structured-output coercion.
- `packages/opencode/src/tool/truncate.ts` — lower thresholds when Gemma is active.

## Implementation steps

### Step 4.1 — Sampling config

In `transform.ts` where model-specific hyperparameters are resolved (see existing `qwen`/`gemini`/`kimi` branches ~lines 324-360), add:

```ts
if (id.toLowerCase().includes("gemma")) {
  return {
    temperature: 0.3,
    topP:        0.9,
    topK:        40,
    frequencyPenalty: 0.1,
  }
}
```

Also ensure the reasoning-config switch (lines 364-743) explicitly returns `{}` for Gemma. No extended thinking, no `thinkingConfig`, no `reasoningEffort`.

**Acceptance check:** a log or unit test asserts that a call to `transform(gemmaModel)` yields `temperature: 0.3` and `reasoning: undefined`.

### Step 4.2 — Central guardrail module

Create `packages/opencode/src/provider/gemma-guardrails.ts` as a self-contained module that exports three things: the rate limiter, the tool-call validator, and the JSON-coercion helper.

```ts
// token bucket: 15 tokens, refill 1 every 4s.
export class RateLimiter {
  private bucket = 15
  private readonly max = 15
  private readonly refillMs = 4000
  private queue: Array<() => void> = []
  constructor() {
    setInterval(() => {
      if (this.bucket < this.max) this.bucket++
      const next = this.queue.shift()
      if (next) { this.bucket--; next() }
    }, this.refillMs)
  }
  acquire(): Promise<void> {
    if (this.bucket > 0) { this.bucket--; return Promise.resolve() }
    return new Promise((resolve) => this.queue.push(resolve))
  }
}

export const gemmaLimiter = new RateLimiter()

export function isMalformedToolCall(err: unknown): boolean { /* detect Zod validation errors */ }

export function retryPromptFor(err: unknown): string {
  return `Your last tool call was malformed. Errors: ${formatZodErrors(err)}. Re-emit only the corrected tool call JSON. No prose.`
}

export function coerceJsonToolCall(raw: string, schema: Zod.ZodType): { tool: string; args: unknown } | null {
  // extract first {...} block, parse, validate against the discriminated-union schema.
}
```

**Acceptance check:** `gemmaLimiter.acquire()` called 20 times in a tight loop yields 15 immediate resolutions and 5 queued, refilling over ~20s.

### Step 4.3 — Wire the rate limiter into the request path

In `packages/opencode/src/provider/llm.ts` (around line 211-230 where tool flow is handled), insert `await gemmaLimiter.acquire()` **only when the active model id contains `"gemma"`**. Don't put it at module top-level — keep the limiter opt-in per request.

Add per-session concurrency cap of 1 (no parallel subagents for Gemma). The simplest implementation: a `Promise` chain stored on the session object — each `generate` call awaits the previous one when Gemma is active.

Surface waits >3s to the UI as a status-line string: `"rate-limited — waiting Xs"`. Read the existing status-line API (search for `statusLine` in `packages/opencode/src/`); do not build a new UI.

**Acceptance check:** fire 20 rapid-ish tool calls — none return 429; the UI shows the wait indicator when the bucket drains.

### Step 4.4 — Tool-call validation & single retry

In the same `llm.ts` path, wrap the tool-dispatch step:

```ts
try {
  return dispatch(toolCall)
} catch (err) {
  if (!isMalformedToolCall(err)) throw err
  if (alreadyRetriedThisTurn) throw err
  markRetried()
  const retry = await model.generate({
    messages: [...prior, { role: "system", content: retryPromptFor(err) }],
  })
  return dispatch(retry.toolCall)     // re-validate; throw on second failure
}
```

The retry counts against the rate-limit bucket (via `gemmaLimiter.acquire()`). Cap at exactly 1 retry. A second failure surfaces a structured error and ends the turn gracefully.

**Acceptance check:** injecting a deliberately malformed tool call produces exactly one retry, then succeeds (or fails cleanly).

### Step 4.5 — Structured-output fallback

If Gemma via AI Studio does not expose function-calling reliably (verify empirically on the target model id), add a `forceJsonToolCalls` flag to the Gemma provider config:

- Build a discriminated-union JSON schema from the enabled tool set.
- Pass it as `responseSchema` + `responseMimeType: "application/json"` in the Google AI Studio request.
- Parse the model's JSON output via `coerceJsonToolCall` and dispatch.

Gate the whole path behind `opencode.jsonc`:

```jsonc
{
  "provider": {
    "google": {
      "models": {
        "gemma-4-31b-it": {
          "forceJsonToolCalls": true
        }
      }
    }
  }
}
```

Default = `false`. Only enable if native function-calling fails the ≥95% validity target (see Chapter 06).

**Acceptance check:** with the flag on, the Google API receives a `responseSchema` payload and the raw text response is valid JSON matching that schema.

### Step 4.6 — Context tuning

In `packages/opencode/src/tool/truncate.ts`, add a Gemma branch:

```ts
const LIMITS = modelId.includes("gemma")
  ? { lines: 800, bytes: 20_000 }
  : { lines: 2000, bytes: 50_000 }
```

Compaction trigger: find where compaction fires (search for `compaction` in session service). Lower the trigger for Gemma to **24 000 tokens** (vs default ~150 000).

Environment block: already addressed in Chapter 01, Step 1.4.

**Acceptance check:** a `bash` command producing 1500 lines is truncated to 800 when Gemma is active.

## Verification steps

1. **Sampling** — log the outgoing request params; confirm `temperature: 0.3`, no `thinkingConfig`.
2. **Rate limiter** — fire 20 tool calls over 5s; verify none fail, and total elapsed ≥ 20s (bucket refill dominated).
3. **Retry** — monkeypatch the tool schema to reject a known good call once; observe exactly one retry and successful completion.
4. **Structured fallback** — toggle `forceJsonToolCalls: true`; confirm valid JSON in every response over a 10-task run.
5. **Truncation** — produce a 1500-line `ls -R /` output; confirm the model sees ≤800 lines and an overflow pointer.

## Rollback

- Revert `transform.ts` Gemma branch → default sampling returns.
- Delete `gemma-guardrails.ts` and remove its imports → rate limiter and retry disabled.
- Remove the Gemma branch in `truncate.ts` → default thresholds return.
- Set `forceJsonToolCalls: false` in config → native function-calling path resumes.

Each of the five changes is independently revertable. Revert whichever subsystem regresses.
