/**
 * LLM request-level integration helpers.
 *
 * At the moment this file exists to host the Gemma retry wrapper. The plan
 * (doc/SLM/04-sampling-and-guardrails.md §4.4) calls for wrapping tool-call
 * dispatch with a single corrective retry when Gemma emits a malformed
 * tool call. The wiring into opencode's actual request pipeline is pending
 * — this module supplies the reusable primitive.
 */
import { Provider } from "./provider"
import {
  gemmaLimiter,
  isMalformedToolCall,
  retryPromptFor,
} from "./gemma-guardrails"

export type ToolDispatcher<TArgs, TResult> = (args: TArgs) => Promise<TResult>

/**
 * Generic single-retry guard. If the first attempt fails with what looks
 * like a Zod/function-call schema error, the caller is invoked once more
 * after `onMalformed` runs (typically: ask the model to re-emit the tool
 * call). On a second failure the original error is rethrown.
 */
export async function withSingleRetry<T>(
  attempt: () => Promise<T>,
  onMalformed: (err: unknown) => Promise<void> | void,
): Promise<T> {
  try {
    return await attempt()
  } catch (err) {
    if (!isMalformedToolCall(err)) throw err
    await onMalformed(err)
    return await attempt()
  }
}

/**
 * Rate-limited Gemma caller. Wraps the inner `fn` with `gemmaLimiter`
 * acquisition — the limiter queues rather than throws on empty bucket.
 */
export async function withGemmaRateLimit<T>(fn: () => Promise<T>): Promise<T> {
  await gemmaLimiter.acquire()
  return fn()
}

/**
 * Should guardrails be applied for the given model?
 */
export function isGemma(model: Provider.Model): boolean {
  return model.api.id.toLowerCase().includes("gemma")
}

export { isMalformedToolCall, retryPromptFor }
