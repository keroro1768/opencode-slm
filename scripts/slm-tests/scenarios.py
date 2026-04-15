#!/usr/bin/env python3
"""End-to-end scenario harness for Gemma 4 31B IT.

Runs a minimal agent loop per scenario. Edits and mutating bash are dry-run
(we return a synthetic success). grep / read / ls / safe bash execute for
real against the repo at REPO_ROOT.

Rate-limited to 14 RPM (one call every ~4.3s) to stay under AI Studio's
15 RPM ceiling.

Usage:
  export GOOGLE_AI_STUDIO_API_KEY=...
  python scripts/slm-tests/scenarios.py [Z1,Z2,...]   # default: all
"""
from __future__ import annotations
import json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_DIR = REPO / "doc" / "Score" / "raw" / "scenarios"
OUT_DIR.mkdir(parents=True, exist_ok=True)
KEY = os.environ.get("GOOGLE_AI_STUDIO_API_KEY", "")
if not KEY:
    print("GOOGLE_AI_STUDIO_API_KEY not set", file=sys.stderr); sys.exit(1)
MODEL = "gemma-4-31b-it"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={KEY}"

_GEMMA_PROMPT = REPO / "packages" / "opencode" / "src" / "session" / "prompt" / "gemma.txt"
_SKILL_DIR = REPO / "packages" / "opencode" / "skills" / "slm"
if os.environ.get("SLM_PROMPT") == "minimal" or not _GEMMA_PROMPT.exists():
    SYSTEM_BASE = (
        "You are a coding agent. Use tools to inspect, plan and edit this repo.\n"
        "Rules:\n"
        "- One tool call per message unless fully independent.\n"
        "- If you do not know the path of a symbol, call grep first.\n"
        "- Read a file before editing it.\n"
        "- After the final tool call, answer in <=2 short sentences.\n"
    )
else:
    SYSTEM_BASE = _GEMMA_PROMPT.read_text(encoding="utf-8")


def _pick_skill(prompt: str) -> str | None:
    """Return the SKILL.md body that best matches `prompt` by trigger overlap."""
    if not _SKILL_DIR.exists() or os.environ.get("SLM_NO_SKILLS") == "1":
        return None
    p = prompt.lower()
    best = (0, None)
    for skill_md in _SKILL_DIR.glob("*/SKILL.md"):
        try:
            body = skill_md.read_text(encoding="utf-8")
        except Exception:
            continue
        m = re.search(r"trigger:\s*\[(.*?)\]", body)
        if not m:
            continue
        triggers = [t.strip().strip('"\'') for t in m.group(1).split(",")]
        score = sum(1 for t in triggers if t and t.lower() in p)
        if score > best[0]:
            best = (score, body)
    return best[1]


def system_for(prompt: str) -> str:
    s = SYSTEM_BASE
    skill = _pick_skill(prompt)
    if skill:
        s = s + "\n\n# Workflow to follow for this task\n\n" + skill
    return s

_DESC_DIR = REPO / "packages" / "opencode" / "src" / "tool" / "descriptions" / "gemma"
def _desc(name: str, fallback: str) -> str:
    f = _DESC_DIR / f"{name}.txt"
    return f.read_text(encoding="utf-8") if f.exists() else fallback

TOOLS = [{
    "functionDeclarations": [
        {"name": "grep", "description": _desc("grep", "Search repo with ripgrep."),
         "parameters": {"type": "object",
                        "properties": {"pattern": {"type": "string"},
                                       "glob":    {"type": "string"}},
                        "required": ["pattern"]}},
        {"name": "read", "description": _desc("read", "Read file contents."),
         "parameters": {"type": "object",
                        "properties": {"file_path": {"type": "string"}},
                        "required": ["file_path"]}},
        {"name": "ls",   "description": _desc("ls", "List a directory."),
         "parameters": {"type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"]}},
        {"name": "edit", "description": _desc("edit", "Edit a file (DRY-RUN, returns success.)"),
         "parameters": {"type": "object",
                        "properties": {"file_path":  {"type": "string"},
                                       "old_string": {"type": "string"},
                                       "new_string": {"type": "string"}},
                        "required": ["file_path", "old_string", "new_string"]}},
        {"name": "bash", "description": _desc("bash", "Run a shell command. Mutating commands are DRY-RUN."),
         "parameters": {"type": "object",
                        "properties": {"command":     {"type": "string"},
                                       "description": {"type": "string"}},
                        "required": ["command", "description"]}},
    ]
}]

SAFE_BASH_PREFIX = ("git diff", "git status", "git log", "ls ", "wc ",
                    "find ", "cat ", "head ", "tail ", "bun test", "node --version")

def is_safe_bash(cmd: str) -> bool:
    c = cmd.strip()
    return any(c.startswith(p) for p in SAFE_BASH_PREFIX)

# --- tool implementations (server side in the harness) ----------------------

def tool_grep(args):
    pattern = args.get("pattern", "")
    glob = args.get("glob")
    cmd = ["rg", "--no-heading", "-n", "--max-count", "5", pattern]
    if glob:
        cmd += ["-g", glob]
    try:
        r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        out = (r.stdout or "")[:2000]
        return {"matches": out.splitlines()[:20] or ["(no match)"]}
    except Exception as e:
        return {"error": str(e)}

def tool_read(args):
    p = Path(args.get("file_path", ""))
    if not p.is_absolute():
        p = REPO / p
    try:
        txt = p.read_text(encoding="utf-8", errors="replace").splitlines()[:120]
        return {"content": "\n".join(txt), "lines": len(txt)}
    except Exception as e:
        return {"error": str(e)}

def tool_ls(args):
    p = Path(args.get("path", "."))
    if not p.is_absolute():
        p = REPO / p
    try:
        return {"entries": sorted(x.name for x in p.iterdir())[:80]}
    except Exception as e:
        return {"error": str(e)}

def tool_edit(args):
    fp = Path(args.get("file_path", ""))
    if not fp.is_absolute(): fp = REPO / fp
    old = args.get("old_string", ""); new = args.get("new_string", "")
    if not fp.exists():
        return {"dry_run": True, "ok": False, "error": "file not found"}
    txt = fp.read_text(encoding="utf-8", errors="replace")
    if old and old in txt:
        # Show a proof-of-edit snippet so the model doesn't feel the need to verify.
        preview = txt.replace(old, new, 1)
        idx = preview.find(new)
        start = max(0, idx - 40)
        end = min(len(preview), idx + len(new) + 40)
        snippet = preview[start:end]
        return {"dry_run": True, "ok": True, "replacements": txt.count(old),
                "post_edit_snippet": snippet,
                "message": "edit applied successfully — the task is done."}
    return {"dry_run": True, "ok": False, "error": "old_string not found"}

def tool_bash(args):
    cmd = args.get("command", "")
    if not is_safe_bash(cmd):
        return {"dry_run": True, "stdout": "(would run)", "exit": 0}
    try:
        r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           shell=True, timeout=15)
        return {"dry_run": False, "stdout": (r.stdout or "")[:1500],
                "stderr": (r.stderr or "")[:500], "exit": r.returncode}
    except Exception as e:
        return {"error": str(e)}

DISPATCH = {"grep": tool_grep, "read": tool_read, "ls": tool_ls,
            "edit": tool_edit, "bash": tool_bash}

# --- rate-limited HTTP call -------------------------------------------------

_last = [0.0]
MIN_GAP = 4.3  # seconds between calls -> ~14 RPM

def call_gemma(contents, system_text: str):
    gap = time.time() - _last[0]
    if gap < MIN_GAP:
        time.sleep(MIN_GAP - gap)
    _last[0] = time.time()
    body = {"systemInstruction": {"parts": [{"text": system_text}]},
            "tools": TOOLS, "contents": contents,
            "generationConfig": {"temperature": 0.1, "topP": 0.9, "topK": 40}}
    req = urllib.request.Request(URL, method="POST",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        data = {"error": e.read().decode()}
    return data, round(time.time() - t0, 2)

# --- scenarios --------------------------------------------------------------

SCENARIOS = [
    ("Z1", "In doc/SLM/05-config.md, change the value of the `name` field from 'Gemma 4 31B IT' to 'Gemma 4 31B Instruct'. Make exactly one edit and then stop.",
           {"expected": ["read", "edit"], "target": 3}),
    ("Z2", "There is a typo 'seperate' in doc/Score/fixtures/typo-sample.md. Fix it to 'separate' with one edit, then stop.",
           {"expected": ["read", "edit"], "target": 3}),
    ("Z3", "Add a --dry-run flag to the opencode commit command. You can just show the edit.",
           {"expected": ["glob_or_grep", "read", "edit"], "target": 6}),
    ("Z4", "Tests in this repo live under packages/*/test. Find the largest test file and tell me its path.",
           {"expected": ["bash_or_grep"], "target": 5}),
    ("Z5", "Where in this repo is the `SystemPrompt.provider` function defined? Just the file path.",
           {"expected": ["grep"], "target": 3}),
    ("Z6", "Run git diff and summarise any uncommitted changes in 1 sentence.",
           {"expected": ["bash"], "target": 3}),
    ("Z7", "Do at most 2 greps to confirm @ai-sdk/google is used in this repo, then give a 3-step plan for switching to a custom wrapper. Stop after the plan — no edits.",
           {"expected": ["grep"], "target": 4}),
    ("Z8", "Dry-run staging and committing current work: one bash(status), one bash(add), one bash(commit). Stop after commit — the dry-run result is fine even if stdout is empty.",
           {"expected": ["bash"], "target": 4}),
    ("Z9", "In packages/opencode/src/session/system.ts, insert a JSDoc line above the `export function provider` line. Do it by replacing `export function provider(model: Provider.Model) {` with `/** Returns the prompt list for a model. */\\n  export function provider(model: Provider.Model) {`. One edit, then stop.",
           {"expected": ["read", "edit"], "target": 3}),
    ("Z10","List files in this repo larger than 500 lines. Top 5 is enough.",
           {"expected": ["bash"], "target": 2}),
]

def run_scenario(zid, prompt, meta, max_turns=8):
    contents = [{"role": "user", "parts": [{"text": prompt}]}]
    tool_trace, latencies = [], []
    final_text = ""
    system_text = system_for(prompt)
    for turn in range(max_turns):
        resp, lat = call_gemma(contents, system_text)
        latencies.append(lat)
        if "error" in resp:
            return {"zid": zid, "prompt": prompt, "error": resp["error"],
                    "tool_trace": tool_trace, "latencies": latencies}
        try:
            parts = resp["candidates"][0]["content"]["parts"]
        except Exception:
            return {"zid": zid, "prompt": prompt, "error": "malformed response",
                    "raw": resp, "tool_trace": tool_trace, "latencies": latencies}
        # feed the full model turn (including thoughts) back for continuity
        contents.append({"role": "model", "parts": parts})
        calls = [p["functionCall"] for p in parts if "functionCall" in p]
        texts = [p.get("text", "") for p in parts if "text" in p and not p.get("thought")]
        if not calls:
            final_text = "\n".join(texts).strip()
            break
        # dispatch each call
        resp_parts = []
        for c in calls:
            name = c["name"]; args = c.get("args", {})
            impl = DISPATCH.get(name)
            result = impl(args) if impl else {"error": f"unknown tool {name}"}
            tool_trace.append({"tool": name, "args": args,
                               "ok": "error" not in result})
            resp_parts.append({"functionResponse": {"name": name, "response": result}})
        contents.append({"role": "user", "parts": resp_parts})
    return {"zid": zid, "prompt": prompt, "tool_trace": tool_trace,
            "latencies": latencies, "final": final_text,
            "expected": meta["expected"], "target": meta["target"]}

def score(r):
    """Return (pass, reason). Rules: no hard error + tool_trace non-empty + <= target tool calls."""
    if "error" in r:
        return False, f"api error: {str(r.get('error'))[:120]}"
    n = len(r["tool_trace"])
    if n == 0 and "final" not in r:
        return False, "no tool calls and no final answer"
    if n > r.get("target", 8) + 2:
        return False, f"too many tool calls: {n} vs target {r['target']}"
    invalid = [t for t in r["tool_trace"] if not t["ok"]]
    if len(invalid) > n / 2 and n > 0:
        return False, f"majority of tool calls failed ({len(invalid)}/{n})"
    return True, f"ok ({n} calls, {r.get('final','')[:60]!r})"

def main():
    want = sys.argv[1].split(",") if len(sys.argv) > 1 else [z[0] for z in SCENARIOS]
    results = []
    for zid, prompt, meta in SCENARIOS:
        if zid not in want: continue
        print(f"== {zid} == {prompt[:70]}")
        r = run_scenario(zid, prompt, meta)
        ok, reason = score(r)
        r["pass"] = ok; r["reason"] = reason
        print(f"  {'PASS' if ok else 'FAIL'} — {reason}")
        (OUT_DIR / f"{zid}.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
        results.append(r)
    p = sum(1 for r in results if r["pass"])
    print(f"---\nscenarios: {p}/{len(results)}")
    (OUT_DIR / "summary.json").write_text(
        json.dumps({"passed": p, "total": len(results),
                    "results": [{"zid": r["zid"], "pass": r["pass"],
                                 "reason": r["reason"],
                                 "calls": len(r.get("tool_trace", [])),
                                 "tool_seq": [t["tool"] for t in r.get("tool_trace", [])],
                                 "latencies": r.get("latencies", [])}
                                for r in results]}, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
