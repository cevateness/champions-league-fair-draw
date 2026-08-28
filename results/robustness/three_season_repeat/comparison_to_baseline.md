# Three-season directed-fixture repeat robustness comparison

All values are derived from the two headline JSON artifacts. Probability distortions and Top-24 probabilities are displayed in percentage points.

## Before/after headline metrics

| Metric | Existing V4 evidence | + three-season rule | Difference |
|---|---:|---:|---:|
| Official worst xPts distortion | 1.121020 | 1.121020 | +0.000000 |
| Random-valid median worst distortion | 1.341886 | 1.330457 | -0.011429 |
| Best-found worst xPts distortion | 0.123108 | 0.145657 | +0.022549 |
| Official mean xPts distortion | 0.489944 | 0.489840 | -0.000105 |
| Best-found mean xPts distortion | 0.059228 | 0.072511 | +0.013283 |
| Official worst outcome distortion | 11.23975 pp | 11.30875 pp | +0.06900 pp |
| Random-valid median worst outcome distortion | 14.98467 pp | 15.10633 pp | +0.12167 pp |
| Best-found worst outcome distortion | 2.29458 pp | 2.36492 pp | +0.07033 pp |
| Official mean outcome distortion | 5.10355 pp | 5.08207 pp | -0.02148 pp |
| Best-found mean outcome distortion | 0.95467 pp | 1.01645 pp | +0.06178 pp |
| ±0.30 median alternatives | 8 | 8 | 0 |
| ±0.30 p10 alternatives | 6 | 5 | -1 |
| ±0.30 minimum alternatives | 1 | 1 | 0 |
| ±0.40 median alternatives | 8 | 8 | 0 |
| ±0.40 p10 alternatives | 6 | 6 | 0 |
| ±0.40 minimum alternatives | 5 | 2 | -3 |

## Galatasaray and Fenerbahçe

### Galatasaray

| Metric | Existing V4 evidence | + three-season rule | Difference |
|---|---:|---:|---:|
| Eligible-pool benchmark | 10.482383 | 10.482383 | 0.000000 |
| Official draw effect | -0.589312 | -0.589312 | +0.000000 |
| Best-found draw effect | -0.065945 | -0.021424 | +0.044521 |
| Sampled-schedule baseline Top-24 probability | 65.39067 pp | 65.14633 pp | -0.24433 pp |
| Official Top-24 probability | 59.49875 pp | 59.49875 pp | 0.00000 pp |
| Best-found Top-24 probability | 65.36875 pp | 66.01750 pp | +0.64875 pp |

### Fenerbahçe

| Metric | Existing V4 evidence | + three-season rule | Difference |
|---|---:|---:|---:|
| Eligible-pool benchmark | 9.648914 | 9.648914 | 0.000000 |
| Official draw effect | 0.671805 | 0.671805 | -0.000000 |
| Best-found draw effect | -0.025224 | -0.049988 | -0.024764 |
| Sampled-schedule baseline Top-24 probability | 56.34100 pp | 56.17300 pp | -0.16800 pp |
| Official Top-24 probability | 64.32875 pp | 64.32875 pp | 0.00000 pp |
| Best-found Top-24 probability | 56.02500 pp | 55.88125 pp | -0.14375 pp |

## Fairness reductions

| Reduction | Existing V4 evidence | + three-season rule | Difference |
|---|---:|---:|---:|
| Worst xPts distortion reduction | 89.02% | 87.01% | -2.01146 pp |
| Mean xPts distortion reduction | 87.91% | 85.20% | -2.71419 pp |
| Worst outcome distortion reduction | 79.59% | 79.09% | -0.49738 pp |
| Mean outcome distortion reduction | 81.29% | 80.00% | -1.29479 pp |

## Warning-trigger evaluation

| Trigger | Status | Detail |
|---|---|---|
| `worst_xpts_reduction_below_70_percent` | clear | Worst-xPts improvement must remain at least 70%. |
| `worst_probability_reduction_below_60_percent` | clear | Worst-probability improvement must remain at least 60%. |
| `cap_0_40_minimum_below_three` | **FIRED** | The ±0.40 region must retain at least three observed alternatives per slot. |
| `official_draw_extreme_outlier_in_opposite_direction` | clear | Fires if the baseline official draw was no worse than its random median but the corrected official draw is worse than the corrected random p95. |
| `galatasaray_fenerbahce_illustration_reversed` | clear | Fires if either club changes harder/easier sign or their relative ordering reverses. |
| `corrected_feasible_space_qualitatively_different` | clear | Fires if the official-vs-random-median ordering flips or the best-found schedule ceases to improve the official result. |
| `experimental_profile_changed` | clear | The configuration, team count, and match count must match so the new constraint is the only scientific change. |
| `existing_v4_graphics_materially_misleading` | **FIRED** | Aggregate qualitative warning. Ordinary publication-rounding changes alone require regenerated labels but are not classified as material. |

## Publication-rounded changes

- Random-valid median worst distortion: 1.34 → 1.33 xPts
- Best-found worst xPts distortion: 0.12 → 0.15 xPts
- Best-found mean xPts distortion: 0.06 → 0.07 xPts
- Official worst outcome distortion: 11.2 → 11.3 percentage_points
- Random-valid median worst outcome distortion: 15.0 → 15.1 percentage_points
- Best-found worst outcome distortion: 2.3 → 2.4 percentage_points
- ±0.30 p10 alternatives: 6.0 → 5.0 opponents_per_slot
- ±0.40 minimum alternatives: 5.0 → 2.0 opponents_per_slot
- Galatasaray: Best-found draw effect: -0.07 → -0.02 xPts
- Galatasaray: Sampled-schedule baseline Top-24 probability: 65.4 → 65.1 percentage_points
- Galatasaray: Best-found Top-24 probability: 65.4 → 66.0 percentage_points
- Fenerbahçe: Best-found draw effect: -0.03 → -0.05 xPts
- Fenerbahçe: Sampled-schedule baseline Top-24 probability: 56.3 → 56.2 percentage_points
- Fenerbahçe: Best-found Top-24 probability: 56.0 → 55.9 percentage_points

## Decision

**MATERIAL CHANGE — MEDIUM V4 MUST BE RECONSIDERED**
