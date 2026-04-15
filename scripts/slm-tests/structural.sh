#!/usr/bin/env bash
# Structural checks for the Gemma 4 31B IT adaptation plan.
# Runs fast. No API calls. Safe to run on every commit.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PASS=0; FAIL=0
check() {
  local id="$1"; local desc="$2"; local cmd="$3"
  if eval "$cmd" >/dev/null 2>&1; then echo "  PASS  $id  $desc"; PASS=$((PASS+1))
  else echo "  FAIL  $id  $desc"; FAIL=$((FAIL+1)); fi
}

echo "== WS1 prompt =="
check S1.1 "gemma.txt exists"            "[ -f packages/opencode/src/session/prompt/gemma.txt ]"
check S1.2 "gemma.txt <= 4096 bytes"     "[ $(wc -c < packages/opencode/src/session/prompt/gemma.txt 2>/dev/null || echo 99999) -le 4096 ]"
check S1.3 "gemma.txt has bugfix/feature/refactor/review" \
  "grep -qE '## bugfix|## feature|## refactor|## review' packages/opencode/src/session/prompt/gemma.txt"
check S1.4 "system.ts has gemma branch"  "grep -q 'gemma' packages/opencode/src/session/system.ts"
check S1.5 "compaction.gemma.txt exists" "[ -f packages/opencode/src/agent/prompt/compaction.gemma.txt ]"

echo "== WS2 tool surface =="
check S2.1 "gemma-default agent"         "grep -q 'gemma-default' packages/opencode/src/agent/agent.ts"
check S2.3 "descriptions/gemma dir"      "[ -d packages/opencode/src/tool/descriptions/gemma ]"
check S2.4 "9 short desc files"          "[ $(ls packages/opencode/src/tool/descriptions/gemma/*.txt 2>/dev/null | wc -l) -eq 9 ]"

echo "== WS3 skills =="
for s in slm-bugfix slm-feature slm-refactor slm-review slm-explore slm-commit; do
  check "S3.$s" "SKILL.md for $s" "[ -f packages/opencode/skills/slm/$s/SKILL.md ]"
done
check S3.4 "slm-explore agent"  "grep -q 'slm-explore' packages/opencode/src/agent/agent.ts"
check S3.5 "slm-plan agent"     "grep -q 'slm-plan' packages/opencode/src/agent/agent.ts"

echo "== WS4 guardrails =="
check S4.1 "transform.ts gemma branch"   "grep -q 'gemma' packages/opencode/src/provider/transform.ts"
check S4.2 "gemma-guardrails.ts exists"  "[ -f packages/opencode/src/provider/gemma-guardrails.ts ]"
check S4.3 "truncate.ts gemma branch"    "grep -q 'gemma' packages/opencode/src/tool/truncate.ts"
check S4.4 "llm.ts retry wrapper"        "grep -q 'retryPromptFor\\|isMalformedToolCall' packages/opencode/src/provider/llm.ts"

echo "---"
echo "structural: $PASS/$((PASS+FAIL))"
exit 0
