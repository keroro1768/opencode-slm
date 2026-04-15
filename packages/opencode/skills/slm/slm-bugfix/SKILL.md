---
name: slm-bugfix
description: Fix a described bug. Use when the user reports broken behaviour or an error.
trigger: ["bug", "fix", "broken", "error", "crash", "fails"]
max_steps: 6
models: ["gemma-*"]
---

Steps:
1. grep for the symptom string or error message.
2. read the file(s) that match.
3. State the root cause in one sentence.
4. edit exactly one file.
5. bash: run the failing test or repro.
6. If still broken, restart at step 1. Max 3 loops total.

Constraints:
- Never edit more than 1 file per loop.
- Never run bash without a clear expected outcome.
- Trust tool results. Do not verify an edit with grep or bash.

Stop and report if:
- After 3 loops the bug persists.
- The root cause is outside the repository.
