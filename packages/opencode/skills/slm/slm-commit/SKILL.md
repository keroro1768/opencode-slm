---
name: slm-commit
description: Stage and commit current changes.
trigger: ["commit", "save work"]
max_steps: 4
models: ["gemma-*"]
---

Steps:
1. bash: git status
2. bash: git diff --staged. If empty, git add the relevant files by name.
3. bash: git commit -m "<type>: <subject>"
4. bash: git status to confirm clean tree.

Constraints:
- Never use `git add -A` or `git add .`
- Never use --no-verify or --amend unless asked.
- Stop immediately after commit succeeds.
