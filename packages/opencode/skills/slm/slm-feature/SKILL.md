---
name: slm-feature
description: Add a small new capability to the codebase.
trigger: ["add", "implement", "feature", "support"]
max_steps: 6
models: ["gemma-*"]
---

Steps:
1. glob for files matching the feature domain.
2. read the 1-2 closest existing patterns.
3. write or edit one file to add the feature.
4. bash: run the smoke test for the touched module.
5. If tests fail, read the failure output and edit once more.

Constraints:
- Reuse existing helpers; do not introduce new dependencies.
- Keep the diff under 80 lines.

Stop and report if:
- The feature needs changes in more than 3 files.
