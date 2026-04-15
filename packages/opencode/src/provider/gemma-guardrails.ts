/**
 * Gemma 4 31B IT guardrail layer.
 *
 * Three responsibilities:
 *   1. RateLimiter — 14 RPM token-bucket for Google AI Studio's free tier.
 *   2. isMalformedToolCall + retryPromptFor — detect Zod-validation failures
 *      on tool-call args and build a terse retry prompt.
 *   3. coerceJsonToolCall — parse a `responseSchema`-forced JSON string to
 *      `{ tool, args }`, stripping the markdown fence that Gemma sometimes
 *      appends even in JSON mode.
 *   4. stripThoughtParts — Gemma 4 always emits `parts[].thought === true`
 *      reasoning blocks. Strip them before assembling user-visible output.
 *
 * See doc/SLM/04-sampling-and-guardrails.md and
 * doc/Score/02-live-findings.md for the empirical justification of each
 * knob.
 */

/**
 * Token-bucket limiter. Keeps the 15 RPM ceiling on Google AI Studio's
 * Gemma free tier from becoming a 429. `burst` tokens refill one every
 * `refillMs` milliseconds; callers `await acquire()` and are queued on
 * empty.
 */
export class RateLimiter {
  private bucket: number
  private readonly max: number
  private readonly refillMs: number
  private queue: Array<() => void> = []

  constructor(burst = 15, refillMs = 4000) {
    this.max = burst
    this.bucket = burst
    this.refillMs = refillMs
    const interval = setInterval(() => {
      if (this.bucket < this.max) this.bucket++
      const next = this.queue.shift()
      if (next) {
        this.bucket = Math.max(0, this.bucket - 1)
        next()
      }
    }, this.refillMs)
    // Don't keep Node alive just for this timer.
    if (typeof (interval as any)?.unref === "function") (interval as any).unref()
  }

  acquire(): Promise<void> {
    if (this.bucket > 0) {
      this.bucket--
      return Promise.resolve()
    }
    return new Promise((resolve) => this.queue.push(resolve))
  }

  get available(): number {
    return this.bucket
  }
}

/** Shared limiter for Gemma requests in this process. */
export const gemmaLimiter = new RateLimiter(15, 4000)

/**
 * Heuristic: does this error look like a Zod/JSON-schema validation
 * failure on tool-call arguments, as opposed to a transport-level error?
 */
export function isMalformedToolCall(err: unknown): boolean {
  if (!err) return false
  const name = (err as any)?.name as string | undefined
  if (name === "ZodError" || name === "AI_NoObjectGeneratedError") return true
  const msg = String((err as any)?.message ?? err)
  if (/invalid.*(argument|parameter|schema)/i.test(msg)) return true
  if (/function.?call.*malformed/i.test(msg)) return true
  return false
}

/**
 * Compose the single retry system message fed back to Gemma after a
 * malformed tool call. Counts against the rate-limit bucket.
 */
export function retryPromptFor(err: unknown): string {
  const raw = (err as any)?.errors ?? (err as any)?.message ?? String(err)
  const detail = typeof raw === "string" ? raw : JSON.stringify(raw)
  return (
    "Your last tool call was malformed. Errors: " +
    detail.slice(0, 500) +
    " Re-emit only the corrected tool call JSON. Match the schema exactly. No prose."
  )
}

/**
 * Strip Gemma's `thought: true` reasoning parts from a candidate's content.
 * Returns just the parts the user / adapter should actually consume.
 */
export function stripThoughtParts<T extends { thought?: boolean }>(parts: T[]): T[] {
  return parts.filter((p) => !(p as any)?.thought)
}

/**
 * Parse a `responseSchema`-forced JSON string into a `{ tool, args }`
 * tuple. Tolerant of leading / trailing markdown fences (` ``` ` or
 * ` ```json `) which Gemma occasionally emits even in JSON mode.
 */
export function coerceJsonToolCall(raw: string): { tool: string; args: Record<string, unknown> } | null {
  if (!raw) return null
  let text = raw.trim()
  // Strip a single leading ```json or ``` fence.
  text = text.replace(/^```(?:json)?\s*/i, "")
  // Strip a trailing ``` fence.
  text = text.replace(/\s*```\s*$/i, "")
  // Grab the first {...} block.
  const start = text.indexOf("{")
  const end = text.lastIndexOf("}")
  if (start < 0 || end <= start) return null
  try {
    const parsed = JSON.parse(text.slice(start, end + 1))
    if (typeof parsed?.tool !== "string") return null
    return { tool: parsed.tool, args: (parsed.args as Record<string, unknown>) ?? {} }
  } catch {
    return null
  }
}
