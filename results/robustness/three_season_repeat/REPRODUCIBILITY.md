# Reproducibility check

The corrected full experiment was run twice with the stored full-profile configuration and fixed seeds:

```text
python scripts/run_analysis.py --profile full --three-season-rule --output-dir results/robustness/three_season_repeat
python scripts/run_analysis.py --profile full --three-season-rule --output-dir scratch/full_three_season_repro
```

All 23 deterministic analytical artifacts common to the two output directories had identical SHA-256 hashes, including the headline JSON, schedules, samples, probability arrays, probability tables, search trace, and fairness frontier.

After removing `runtime_seconds` and `search_seconds`, the two `run_metadata.json` objects were also identical. Those two excluded values measure wall-clock performance and are not analytical results.

The stored scenario passed:

```text
python scripts/validate_results.py --results-dir results/robustness/three_season_repeat --three-season-rule
```

That validation checks the official and best-found schedules, all 500 random-valid schedules, all 1,050 fairness-bounded schedules, probability-array schemas, recomputed fairness metrics, headline consistency, and the derived forbidden-fixture evidence under the corrected feasibility model.

The duplicate output remains under ignored `scratch/` and is not part of the committed evidence.
