---
name: slm-review
description: Review uncommitted or branched changes.
trigger: ["review", "check diff", "look at changes"]
max_steps: 5
models: ["gemma-*"]
---

Steps:
1. bash: git diff --stat
2. bash: git diff
3. read files with non-trivial diffs (>10 lines).
4. Write findings as bullet points, grouped: correctness / style / risk.

Constraints:
- Do not edit files.
- Stay under 5 bullet points total.
