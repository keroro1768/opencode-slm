#!/usr/bin/env bash
# Live probes against Gemma 4 31B IT via Google AI Studio.
# Requires GOOGLE_AI_STUDIO_API_KEY in env. Uses ~7 quota slots.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/doc/Score/raw"
mkdir -p "$OUT"

KEY="${GOOGLE_AI_STUDIO_API_KEY:-}"
if [ -z "$KEY" ]; then echo "GOOGLE_AI_STUDIO_API_KEY not set"; exit 1; fi
M="gemma-4-31b-it"
URL="https://generativelanguage.googleapis.com/v1beta/models/$M:generateContent?key=$KEY"
PASS=0; FAIL=0
call() { curl -s -X POST "$URL" -H "Content-Type: application/json" -d "$2" > "$OUT/$1"; }
check_pass() { echo "  PASS  $1"; PASS=$((PASS+1)); }
check_fail() { echo "  FAIL  $1  $2"; FAIL=$((FAIL+1)); }
PARSE="$ROOT/scripts/slm-tests/parse.py"
get_text() { python "$PARSE" text "$1"; }
has_call() { python "$PARSE" call "$1"; }
tool_name() { python "$PARSE" name "$1"; }

echo "== L1.1 systemInstruction honored =="
call T2-system.json '{"systemInstruction":{"parts":[{"text":"Answer in <=3 words."}]},"contents":[{"parts":[{"text":"What is 2+2?"}]}]}'
T=$(get_text "$OUT/T2-system.json")
if [ "$(echo -n "$T" | wc -w)" -le 3 ]; then check_pass L1.1; else check_fail L1.1 "got: $T"; fi

echo "== L4.1 native function calling =="
call T4-tools.json '{"tools":[{"functionDeclarations":[{"name":"edit","description":"Edit a file","parameters":{"type":"object","properties":{"file_path":{"type":"string"},"old_string":{"type":"string"},"new_string":{"type":"string"}},"required":["file_path","old_string","new_string"]}}]}],"contents":[{"parts":[{"text":"In /a.ts, change `let x=1` to `let x=2`. Call the tool."}]}]}'
if [ "$(has_call "$OUT/T4-tools.json")" = "True" ]; then check_pass L4.1; else check_fail L4.1 "no functionCall"; fi

echo "== L2.1 correct tool under ambiguity =="
call T6-ambig.json '{"tools":[{"functionDeclarations":[{"name":"grep","description":"Search file contents","parameters":{"type":"object","properties":{"pattern":{"type":"string"}},"required":["pattern"]}},{"name":"read","description":"Read file","parameters":{"type":"object","properties":{"file_path":{"type":"string"}},"required":["file_path"]}},{"name":"edit","description":"Edit a file","parameters":{"type":"object","properties":{"file_path":{"type":"string"},"old_string":{"type":"string"},"new_string":{"type":"string"}},"required":["file_path","old_string","new_string"]}}]}],"contents":[{"parts":[{"text":"Rename foo to bar in this repo."}]}]}'
TN=$(tool_name "$OUT/T6-ambig.json")
if [ "$TN" = "grep" ]; then check_pass L2.1; else check_fail L2.1 "got: $TN"; fi

echo "== L4.4 multi-turn read after grep =="
call T7-multiturn.json '{"tools":[{"functionDeclarations":[{"name":"grep","description":"Search","parameters":{"type":"object","properties":{"pattern":{"type":"string"}},"required":["pattern"]}},{"name":"read","description":"Read","parameters":{"type":"object","properties":{"file_path":{"type":"string"}},"required":["file_path"]}}]}],"contents":[{"role":"user","parts":[{"text":"Rename foo to bar in src/util.ts."}]},{"role":"model","parts":[{"functionCall":{"name":"grep","args":{"pattern":"foo"}}}]},{"role":"user","parts":[{"functionResponse":{"name":"grep","response":{"matches":["src/util.ts:12:export function foo() {"]}}}]}]}'
TN=$(tool_name "$OUT/T7-multiturn.json")
if [ "$TN" = "read" ]; then check_pass L4.4; else check_fail L4.4 "got: $TN"; fi

echo "== L4.3 thinkingBudget:0 expected to be rejected =="
call T3-nothink.json '{"generationConfig":{"thinkingConfig":{"thinkingBudget":0}},"contents":[{"parts":[{"text":"hi"}]}]}'
if grep -q "not supported" "$OUT/T3-nothink.json"; then check_pass L4.3-documented; else check_fail L4.3-documented "unexpected response"; fi

echo "---"
echo "live: $PASS/$((PASS+FAIL))"
exit 0
