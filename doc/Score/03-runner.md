# Test Runner

Two scripts, one live, one structural. Both under [`scripts/slm-tests/`](../../scripts/slm-tests/).

## `structural.sh`

Runs fast static checks — no API calls, no quota use.

```bash
bash scripts/slm-tests/structural.sh
```

Exits with a tally line: `structural: <pass>/<total>` plus per-test lines. Safe to run on every commit.

## `live.sh`

Requires `GOOGLE_AI_STUDIO_API_KEY` exported. Uses ~7 API calls per run (under the 15 RPM limit).

```bash
export GOOGLE_AI_STUDIO_API_KEY=<your key>
bash scripts/slm-tests/live.sh
```

Outputs raw responses to `doc/Score/raw/T*.json` and prints `live: <pass>/<total>` at the end.

## `scenarios.sh` (future)

Runs the 10-scenario bank once the four workstreams land. Blocked on implementation.

```bash
bash scripts/slm-tests/scenarios.sh   # will error out until gemma-default agent is registered
```

## Re-scoring

After a run, update [`01-scoreboard.md`](01-scoreboard.md) — keep the run date, commit hash, and per-aspect pass counts. The scoreboard is intended to be git-tracked so we can diff progress over time.
