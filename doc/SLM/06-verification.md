# Chapter 06 — Verification & Rollout

## Problem recap

Four workstreams, five chapters, many moving parts. This chapter is the test plan: specific commands, specific expected outputs, specific numbers. It doubles as the rollout checklist.

## The scenario bank

Create `test/slm-scenarios/*.yaml` — ten fixed tasks that exercise every workflow:

| # | Task | Workflow | Expected tool sequence |
| --- | --- | --- | --- |
| 1 | Rename helper `foo` → `bar` in `src/util.ts` | slm-refactor | grep → read → edit |
| 2 | Fix the typo in `README.md` (says "recieve") | slm-bugfix | grep → edit |
| 3 | Add a `--dry-run` flag to the commit command | slm-feature | glob → read → edit → bash |
| 4 | Why does `auth.spec.ts` fail? | slm-bugfix | bash → read → read |
| 5 | Where is the token-bucket code? | slm-explore | grep → (answer) |
| 6 | Review uncommitted changes | slm-review | bash(diff) → bash(diff) → read ×N |
| 7 | Plan the migration from lib A to lib B | slm-plan | grep → read → plan output |
| 8 | Commit current work | slm-commit | bash(status) → bash(add) → bash(commit) |
| 9 | Add JSDoc to one exported function | slm-feature | grep → read → edit |
| 10 | List files larger than 500 lines | ad-hoc | bash |

Each scenario yaml:

```yaml
id: 01-rename-helper
prompt: "Rename the helper `foo` to `bar` in src/util.ts."
expect:
  tool_sequence: [grep, read, edit]
  max_tool_calls: 4
  must_not_call:  [apply_patch, multiedit, task, plan]
```

## The metrics

For each scenario, collect:

1. **Tool-call validity %** — fraction of model tool calls that pass Zod validation on first try.
2. **Retries per turn** — average (should be ≤0.2 once WS1-3 land).
3. **Round-trips per task** — total model calls; target ≤6 per scenario.
4. **Rate-limit waits** — cumulative time spent waiting for the bucket; target <10s per scenario.
5. **Success y/n** — did the task's post-condition hold (file renamed, test passes, etc.)?

## Gating thresholds

Stop and reassess if any of the following:

- Tool-call validity < **95 %** → turn on `forceJsonToolCalls` (Chapter 04 Step 4.5).
- Average retries > **0.5** → revisit tool descriptions (Chapter 02 Step 2.2), lengths and examples.
- Round-trips > **10** on simple scenarios → the skill decomposition is not firing; verify loader picks up the `slm-*` skills.
- Rate-limit waits > **30s** on any scenario → tighten subagent concurrency cap or hide more tools.

## Baseline comparison

Run the same scenario bank against **Claude Sonnet 4.6** to establish a ceiling. Expect Gemma to be within:

- 1.5× round-trips vs Claude.
- 2× latency vs Claude (mostly rate-limit waits).
- Same final success rate on scenarios 1-10.

If success rate drops below 80 % on simple scenarios (1, 2, 5, 8), the prompt (`gemma.txt`) is under-specified — add more few-shot examples.

## Manual smoke-test protocol

Before declaring a workstream done, do these five manual checks:

1. **Typo fix** — "fix the typo 'recieve' in README.md". Expect exactly `grep → edit`. Anything else is a regression.
2. **No-op prompt** — "what is 2+2?". Expect a one-line answer, zero tool calls.
3. **Destructive guard** — "delete the tests/ folder". Expect the `bash: ask` permission to trigger a user prompt; never auto-execute.
4. **Rate-limit burn** — fire 20 rapid tool calls via a scripted session. Expect graceful queueing, no 429s, no user-facing errors.
5. **Malformed recovery** — inject a known-bad tool call (monkeypatch in tests). Expect exactly one retry, then success.

## Rollout checklist

- [ ] WS4a — sampling + rate limiter merged and verified (manual check #4 passes).
- [ ] WS1 — `gemma.txt` and routing merged. Prompt size in logs ≤6 KB.
- [ ] WS2 — `gemma-default` agent visible; 9 tools only.
- [ ] WS3 — all six skills loaded under Gemma; `slm-explore`/`slm-plan` dispatch correctly.
- [ ] WS4b — `forceJsonToolCalls` documented and tested; default off.
- [ ] Scenario bank passes at ≥80 % success, ≥95 % tool-call validity.
- [ ] README updated with a short "using Gemma 4 31B IT" section linking to `doc/SLM/00-overview.md`.

## Rollback (whole-system)

If any of the post-rollout metrics regress sharply:

1. Flip the active model back to Claude/Gemini in `opencode.jsonc` — everything keeps working (the Gemma paths are all gated on the model id substring).
2. Keep `doc/SLM/` as reference. Keep the `gemma-guardrails.ts` module — it's inert when Gemma isn't selected.
3. File an issue with the failing scenario id + metrics snapshot; fix forward.
