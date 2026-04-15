# Running the Gemma-4-adapted opencode on a fresh machine

This is the minimum setup for a clone of this repo to run opencode against **Gemma 4 31B IT** (via Google AI Studio) and reproduce the 35/35 scoreboard.

## Prerequisites

| Tool | Why | Install |
| --- | --- | --- |
| **[Bun](https://bun.sh)** ≥ 1.1 | Runtime + package manager used by opencode | `curl -fsSL https://bun.sh/install \| bash` |
| **Node** ≥ 20 | Some transitive build steps | `nvm install 20` or system package |
| **Python** ≥ 3.10 | Runs the scenario / live-probe test harness | `python --version` |
| **ripgrep** | Required by the `grep` tool and the scenario harness | `winget install BurntSushi.ripgrep.MSVC` / `brew install ripgrep` / `apt install ripgrep` |
| **git** ≥ 2.40 | Clone + commit | — |
| **Google AI Studio API key** | Free-tier Gemma access (15 RPM) | https://aistudio.google.com/apikey |

Optional: `gh` (GitHub CLI) if you want to push to your own fork.

## Clone and install

```bash
git clone https://github.com/keroro1768/opencode-slm.git
cd opencode-slm
bun install
```

`bun install` handles the monorepo (`packages/opencode`, `packages/console`, Go TUI, etc.). First run takes a few minutes.

## Configure the API key

Create `opencode.jsonc` at the repo root (**this file is gitignored / untracked — never commit it**):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "model": "google/gemma-4-31b-it",
  "provider": {
    "google": {
      "options": {
        "apiKey": "YOUR_GOOGLE_AI_STUDIO_API_KEY"
      }
    }
  }
}
```

Or export it and reference via env-var expansion:

```bash
export GOOGLE_AI_STUDIO_API_KEY="AIzaSy..."
```

The available Gemma model ids on your key can be listed with:

```bash
curl -s "https://generativelanguage.googleapis.com/v1beta/models?key=$GOOGLE_AI_STUDIO_API_KEY" \
  | python -c "import sys,json; d=json.load(sys.stdin); [print(m['name']) for m in d.get('models',[]) if 'gemma' in m['name'].lower()]"
```

If `gemma-4-31b-it` is not in the list, substitute whichever id is — `system.ts` routes any model id containing `"gemma"` to `gemma.txt`.

## Run opencode

```bash
bun run dev          # from repo root — launches the CLI
```

The status line should show `model: google/gemma-4-31b-it`. Ask it anything; the first reply takes ~3 s (Gemma's always-on internal thinking).

### Known runtime follow-ups

These are intentionally-deferred items flagged in `doc/Score/08-ws4-implementation.md`:

- **`gemma-default` isn't auto-selected.** Use `/agent gemma-default` inside the CLI to switch to the reduced 9-tool surface for gemma models. (A one-line patch to `session/index.ts` can auto-select it when `model.api.id.includes("gemma")` — not yet wired.)
- **Short tool descriptions** under `packages/opencode/src/tool/descriptions/gemma/` are not yet consumed by `tool/registry.ts` at runtime. They are consumed by the scenario harness below — agent behaviour in the CLI uses the full descriptions for now.
- **Rate limiter + retry wrapper** in `packages/opencode/src/provider/{gemma-guardrails,llm}.ts` exist as primitives but aren't wired around the Google adapter's `generateText` yet.

None of these block using opencode with Gemma — they're polish.

## Reproduce the scoreboard

Three scripts under `scripts/slm-tests/` — same harness that produced the 35/35 in the commit history.

```bash
# 1. Structural — fast, no API calls
bash scripts/slm-tests/structural.sh            # expect 20/20

# 2. Live probes — ~7 API calls, confirms Gemma endpoint works
export GOOGLE_AI_STUDIO_API_KEY="AIzaSy..."
bash scripts/slm-tests/live.sh                  # expect 5/5

# 3. End-to-end scenarios — ~5 min wall clock, ~60 API calls
python scripts/slm-tests/scenarios.py           # expect 10/10
```

A/B knobs the harness respects:

- `SLM_PROMPT=minimal` — force the old minimal system prompt instead of `gemma.txt`.
- `SLM_NO_SKILLS=1` — disable the SKILL.md injection step.
- `python scripts/slm-tests/scenarios.py Z5,Z7` — run only specific scenarios.

Raw per-call responses land in `doc/Score/raw/`.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `GOOGLE_AI_STUDIO_API_KEY not set` | Export the env-var (the harness reads it directly even when `opencode.jsonc` has it). |
| `Thinking budget is not supported for this model` (400) | Expected on `gemma-4-31b-it` — the harness doesn't send `thinkingBudget: 0`. If you do, you'll see this error. |
| `UnicodeDecodeError: 'cp950' codec` on Windows | The harness already passes `encoding="utf-8", errors="replace"` to `subprocess.run`. If you're running other Python against this repo, set `PYTHONIOENCODING=utf-8`. |
| `rg: command not found` | Install ripgrep (see prerequisites). The `grep` tool and scenario harness both depend on it. |
| 429 / quota exceeded | You've hit the 15 RPM free tier. The harness rate-limits itself to 14 RPM; back off for 60 s. |
| `bun install` fails with `EACCES` | Re-run without sudo; Bun doesn't want elevated permissions. |
| `warning: a host provider override was set but no such provider 'git' was found` | Harmless git message, ignore. |

## Porting to another Gemma variant

The routing is substring-based — any model id containing `"gemma"` flows through the adaptation:

1. `packages/opencode/src/session/system.ts:provider()` → loads `gemma.txt`
2. `packages/opencode/src/provider/transform.ts:temperature/topP/topK` → returns 0.1 / 0.9 / 40
3. `packages/opencode/src/tool/truncate.ts:limitsFor(agent)` → returns the tighter 800-line / 20 KB limits when the agent name contains "gemma"
4. SKILL.md files gate on `models: ["gemma-*"]` frontmatter (loader-side gating still pending per WS3 follow-up)

So `gemma-3-27b-it`, `gemma-4-26b-a4b-it`, and future Gemma releases pick up the full adaptation with no code changes.

## What's in this repo vs upstream opencode

Diff from the anomalyco/opencode `dev` branch:

```
packages/opencode/src/session/prompt/gemma.txt          NEW
packages/opencode/src/session/system.ts                 +2 lines (routing)
packages/opencode/src/agent/prompt/compaction.gemma.txt NEW
packages/opencode/src/agent/prompt/summary.gemma.txt    NEW
packages/opencode/src/agent/agent.ts                    +gemma-default, slm-explore, slm-plan
packages/opencode/src/tool/descriptions/gemma/*.txt     NEW (9 files)
packages/opencode/skills/slm/slm-*/SKILL.md             NEW (6 skills)
packages/opencode/src/provider/transform.ts             +gemma branches
packages/opencode/src/provider/gemma-guardrails.ts      NEW
packages/opencode/src/provider/llm.ts                   NEW
packages/opencode/src/tool/truncate.ts                  +limitsFor helper
scripts/slm-tests/{structural.sh,live.sh,parse.py,scenarios.py}  NEW
doc/SLM/*                                               NEW (plan)
doc/Score/*                                             NEW (scoreboard)
```

Nothing upstream is deleted or rewritten — the adaptation is purely additive plus four small branches in hot files.

## See also

- [`doc/SLM/00-overview.md`](00-overview.md) — architecture + 4-workstream plan
- [`doc/Score/01-scoreboard.md`](../Score/01-scoreboard.md) — full scoreboard
- [`doc/Score/02-live-findings.md`](../Score/02-live-findings.md) — what Gemma 4 actually does (thinking is always on, function-calling is solid, etc.)
