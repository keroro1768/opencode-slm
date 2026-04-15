---
name: slm-explore
description: Find where something lives in the codebase.
trigger: ["where is", "find", "locate", "which file"]
max_steps: 4
models: ["gemma-*"]
---

Steps:
1. grep for the symbol or literal.
2. If >10 matches, narrow with a glob filter.
3. Answer in one sentence with the file path.

Constraints:
- Do not read the file unless the user asked.
- One successful grep is enough — stop.

Stop and report if:
- Two greps in a row return 0 matches. Report "not found".
