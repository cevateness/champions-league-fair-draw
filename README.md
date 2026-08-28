# Fair Draw for Incomplete Round-Robin Tournaments

The UEFA Champions League league phase puts 36 clubs in one table, but each club plays only eight opponents. Every club receives one home and one away opponent from each of four pots. That formal symmetry does not make the realised schedules equally difficult: clubs within the same pot differ in strength, and home/away placement also matters.

This repository contains a reproducible proof of concept based on the 2026/27 draw.

## Research question

Can schedules satisfying the core UEFA draw constraints be made materially fairer while retaining a large set of alternatives for random selection?

## Approach

The analysis combines:

- a pre-draw ClubElo snapshot and a transparent Elo-to-Poisson match model;
- an eligible-opponent expected-points benchmark for each club;
- validation of pot, home/away, association, and opponent constraints;
- a directed two-switch neighbourhood and multi-start simulated annealing;
- constraint-preserving random valid schedule chains;
- complete league-phase Monte Carlo simulation for Top 8, play-off, and elimination probabilities;
- fairness-bounded schedule chains used to measure observed schedule diversity.

An opt-in robustness scenario adds UEFA's 2026/27 restriction against repeating the same directed fixture, with the same home club, for a third consecutive league phase. It derives the restriction from the official 2024/25 and 2025/26 fixture matrices rather than from a hardcoded list.

The primary objective is minimax schedule distortion: the largest absolute difference between a club's expected points under a complete schedule and its eligible-opponent benchmark.

## Headline proof-of-concept results

| Metric | Official draw | Median sampled valid schedule | Best valid schedule found |
|---|---:|---:|---:|
| Worst absolute xPts effect | 1.121 | 1.342 | 0.123 |
| Mean absolute xPts effect | 0.490 | — | 0.059 |
| Worst outcome-state probability distortion | 11.24 pp | 14.98 pp | 2.29 pp |
| Mean outcome-state probability distortion | 5.10 pp | — | 0.95 pp |

The official draw was better than 87.2% of the 500 sampled valid schedules on the worst-club xPts metric. The result is therefore not that the official draw was an unusually poor random outcome. It is that the modeled constraints admit schedules with much lower distortion.

Fairness-bounded sampling also retained substantial observed diversity. At a ±0.30-xPts cap, the median club/home-away/pot slot contained eight opponents and the 10th percentile contained six, although one slot was fixed in the sample. At ±0.40, the median and 10th percentile remained eight and six, and the minimum observed count rose to five.

These are frozen results from the stored experiment. The reported schedule is the **best valid schedule found**, not a proven global optimum.

The table and all files already stored in `results/` are the unchanged baseline experiment. The directed-repeat scenario is opt-in so adding the historical inputs does not silently alter or overwrite that frozen evidence.

## Three-season-rule robustness result

The full opt-in scenario derives two forbidden 2026/27 directed fixtures from UEFA's prior league phases: `Inter -> Arsenal` and `Liverpool -> Real Madrid`. The official 2026/27 schedule passes the corrected validator.

The main fairness reductions remain large: the best-found schedule reduces the official worst xPts distortion by 87.0% and the worst outcome-state distortion by 79.1%. However, the predeclared freedom warning fires: at the ±0.40-xPts cap, the minimum observed alternatives per club/venue/pot slot falls from five to two, below the review threshold of three. The scenario decision is therefore **MATERIAL CHANGE — MEDIUM V4 MUST BE RECONSIDERED**.

The complete before/after table, club examples, reduction calculations, and trigger evaluation are in [`results/robustness/three_season_repeat/comparison_to_baseline.md`](results/robustness/three_season_repeat/comparison_to_baseline.md). This is a scenario-specific result; the baseline table above remains frozen.

## Reproduction

Python 3.11 or later is required.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Fast validation checks the inputs, every committed sampled schedule, objective calculations, probability arrays, frozen schemas, and headline consistency:

```bash
python -m pytest
python scripts/validate_inputs.py
python scripts/validate_results.py
```

A deterministic smoke study writes regenerated outputs outside the frozen evidence directory:

```bash
python scripts/run_analysis.py --profile quick
```

The full profile reruns four 65,000-iteration searches, schedule sampling, and the Monte Carlo study. It is substantially more expensive:

```bash
python scripts/run_analysis.py --profile full --output-dir scratch/full_results
```

The three-season directed-repeat robustness scenario is enabled explicitly. A quick smoke run remains in `scratch/`; the full scenario has its own output directory and does not overwrite baseline `results/` files:

```bash
python scripts/run_analysis.py --profile quick --three-season-rule --output-dir scratch/three_season_repeat_quick
python scripts/run_analysis.py --profile full --three-season-rule --output-dir results/robustness/three_season_repeat
```

With `--three-season-rule`, the runner derives prohibited directed fixtures from `data/history/` and writes `forbidden_directed_fixtures_2026_27.csv` alongside the normal analysis artifacts in the selected output directory. Omitting the flag reproduces the baseline constraint set.

Validate and compare the full scenario with:

```bash
python scripts/validate_results.py --results-dir results/robustness/three_season_repeat --three-season-rule
python scripts/compare_three_season_robustness.py
```

Default seeds and simulation counts are recorded in [`docs/methodology.md`](docs/methodology.md) and in the analysis configuration. Promote regenerated files into `results/` only after reviewing them; the default commands do not overwrite frozen evidence.

## Repository layout

```text
data/               frozen teams, schedules, historical fixtures, and source records
docs/               methodology and reproducibility details
results/            frozen schedules, samples, probabilities, and summaries
scripts/            validation and regeneration entry points
src/fair_draw/      model, constraints, heuristic, sampling, and simulation code
tests/              deterministic and frozen-evidence checks
```

The Medium article, previews, publication graphics, and figure-building code are intentionally excluded from this repository.

## How the move works

Two fixtures from the same home-pot/away-pot block are switched:

```text
(h1 -> a1, h2 -> a2)  ->  (h1 -> a2, h2 -> a1)
```

This preserves every club's home/away degree and opponent-pot composition by construction. Each proposal must still be checked for same-association fixtures, repeated opponents, reverse duplicates, and the maximum of two opponents from any one foreign association. In the opt-in robustness scenario it must also avoid each derived forbidden directed fixture. See [`src/fair_draw/heuristic.py`](src/fair_draw/heuristic.py).

## Status and limitations

- The best schedule is a heuristic incumbent; global optimality is not certified.
- Random comparison schedules come from constraint-preserving switch chains, not a proven uniform sample of UEFA's full feasible draw space.
- The xPts baseline averages independently eligible opponents. It is not UEFA's proprietary sequential draw probability distribution.
- The Elo-to-Poisson model is deliberately simple and transparent. Qualification probabilities are comparative model estimates, not betting forecasts.
- The fairness–ceremony measure is observed slot diversity across sampled fair schedules, not exact live conditional entropy.
- The frozen baseline omits the three-season directed-fixture repeat condition; the opt-in robustness scenario adds it from the provenance-backed historical inputs in [`data/history/`](data/history/).
- Calendar/stadium constraints and disciplinary-points tie-breaking remain outside both configurations.

The full design and scope are documented in [`docs/methodology.md`](docs/methodology.md).

## References

- [UEFA Champions League Regulations 2026/27, Article 16.03](https://documents.uefa.com/r/Regulations-of-the-UEFA-Champions-League-2026/27/Article-16-Draw-system-league-phase-Online) (retrieved 2026-08-28)
- [UEFA 2026/27 Champions League league-phase draw procedure](https://www.uefa.com/uefachampionsleague/news/02a8-215821715a96-9a3b43fad585-1000--uefa-champions-league-league-phase-draw/) (retrieved 2026-08-28)
- [UEFA: all 36 clubs and their 2026/27 league-phase opponents](https://www.uefa.com/uefachampionsleague/news/02a8-216cd740d41f-fd3b45ac4a0f-1000--champions-league-league-phase-draw-all-36-teams-learn-their/)
- [Wessel and Spieksma, *Finding Fair Draws for Incomplete Round Robin Tournaments*](https://arxiv.org/abs/2607.17901)
- [Csató et al., *Does the Draw Matter in an Incomplete Round-Robin Tournament?*](https://arxiv.org/abs/2507.15320)

## License and citation

Code is released under the MIT License. UEFA competition data and third-party ratings remain subject to their respective owners' terms and are included for analytical reproducibility. Citation metadata is provided in [`CITATION.cff`](CITATION.cff).
