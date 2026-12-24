# Scorecard cases

Each case is a real regression in an open-source repo that maintainers have already fixed.

What makes a good case:

- **Fixed after the model cutoff** you score against (`fixed_at`, the date the final fix landed). Older cases still run with `--include-pre-cutoff`, but are never counted.
- **A known culprit** taken from the maintainers' own history: the commit their fix or discussion names, not one redhanded found.
- **A repro test** in `cases/<id>.py` that fails the way the issue describes. Set `repro_source` to `agent` if a coding agent wrote it from the issue alone, or `human` if a person did, so the scorecard can report both.
- **Deterministic**: no network, clocks or randomness.

Run:

```bash
redhanded bench --cases bench/cases.json --cutoff 2026-06-30 --out bench/SCORECARD.md
redhanded bench --cases bench/cases.json --cutoff 2026-06-30 --include-pre-cutoff   # smoke run
```

The scorecard reports right culprits, honest "unsure" answers and wrong culprits as separate numbers.
