---
name: slm-refactor
description: Rename or move code without behaviour change.
trigger: ["rename", "refactor", "move", "extract"]
max_steps: 6
models: ["gemma-*"]
---

Steps:
1. grep for all call sites of the symbol.
2. read each call-site file once.
3. edit each call site. One file per tool call.
4. bash: run the test suite scoped to the touched directory.

Constraints:
- No behaviour change. No logic tweaks "while we're here".
- One edit per file.
