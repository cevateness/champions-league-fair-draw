# Frozen results

## Schedule fairness

| Metric | Official draw | Median sampled valid schedule | Best valid schedule found |
|---|---:|---:|---:|
| Worst absolute xPts effect | 1.121 | 1.342 | 0.123 |
| Mean absolute xPts effect | 0.490 | — | 0.059 |
| Worst outcome-state distortion | 11.24 pp | 14.98 pp | 2.29 pp |
| Mean outcome-state distortion | 5.10 pp | — | 0.95 pp |

The best schedule is the strongest feasible incumbent found by the stored multi-start simulated-annealing search. Global optimality is not certified. The 500 comparison schedules come from constraint-preserving switch chains and are not proven uniform over the complete feasible schedule space.

## Fairness-bounded diversity

| xPts cap | Schedules | Median options/slot | 10th percentile | Minimum observed | Median changed fixtures |
|---:|---:|---:|---:|---:|---:|
| ±0.15 | 100 | 2 | 1 | 1 | 48/144 |
| ±0.20 | 100 | 5 | 2 | 1 | 99.5/144 |
| ±0.25 | 150 | 7 | 3 | 1 | 112/144 |
| ±0.30 | 300 | 8 | 6 | 1 | 119/144 |
| ±0.40 | 200 | 8 | 6 | 5 | 125/144 |
| ±0.50 | 200 | 8 | 7 | 4 | 126/144 |

Options per slot are the distinct opponents observed for a club/home-away/pot slot across sampled fair schedules. This is an ex-ante diversity proxy, not an exact live conditional branching factor or entropy measure.

## Same-pot illustration

- Galatasaray official effect: -0.589 xPts.
- Fenerbahçe official effect: +0.672 xPts.
- Relative xPts treatment swing: 1.261 xPts.
- Official Top-24 treatment gap relative to baseline: approximately 13.9 percentage points.
- Best-found Top-24 treatment gap relative to baseline: approximately 0.3 percentage points.

All values above are checked against the stored schedules and probability arrays by `python scripts/validate_results.py`.
