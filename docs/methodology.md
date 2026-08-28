# Methodology and reproducibility

## Scope

The analysis reconstructs the 36-team, 144-fixture 2026/27 UEFA Champions League league-phase draw. A valid modeled schedule gives each club eight distinct opponents, four home and four away fixtures, and one home and one away opponent from every pot. It prohibits same-association fixtures, repeated or reverse fixtures, and more than two opponents from one foreign association.

The frozen baseline does not include the three-season directed-fixture repeat condition. A separate opt-in robustness scenario adds that condition from the provenance-backed historical inputs in `data/history/`. Calendar and stadium/city constraints and the disciplinary-points tie-breaker remain outside both configurations.

## Strength and match model

The stored ratings are the ClubElo values from the 24 August 2026 pre-draw snapshot. For home club `h` and away club `a`, the model adds 90 Elo points for home advantage, converts the adjusted rating difference into a share of a fixed 2.8 expected goals using a base-10 logistic curve with scale 475, and treats both score counts as independent Poisson variables. Expected match points follow from the win, draw, and loss probabilities.

These parameters are transparent modeling assumptions, not official UEFA or ClubElo forecasts.

## Eligible-opponent benchmark

For each club and each pot, the benchmark averages expected points at home against all independently eligible opponents and expected points away against the same eligible pool. Summing the eight contributions gives the club's baseline `B_i`.

For complete schedule `X`, the draw effect is:

```text
L_i(X) = E_i(X) - B_i
```

The primary objective is `max_i |L_i(X)|`. Mean absolute effect supplies a small secondary pressure during search. This is an eligible-pool benchmark, not the exact probability measure induced by UEFA's proprietary sequential software.

In the directed-repeat scenario the benchmark uses the corrected venue-specific eligible pools. If `team -> opponent` is forbidden, that opponent is excluded only from the team's home pool. If `opponent -> team` is forbidden, the opponent is excluded only from the team's away pool. The reverse venue is not removed unless it independently meets the same historical condition.

## Opt-in three-season directed-repeat scenario

[Article 16.03 of the 2026/27 UEFA Champions League Regulations](https://documents.uefa.com/r/Regulations-of-the-UEFA-Champions-League-2026/27/Article-16-Draw-system-league-phase-Online) permits UEFA to determine alternative draw conditions. UEFA's [2026/27 league-phase draw procedure](https://www.uefa.com/uefachampionsleague/news/02a8-215821715a96-9a3b43fad585-1000--uefa-champions-league-league-phase-draw/) states the applicable condition: an individual fixture cannot recur with the same home team for three consecutive seasons. Both sources were retrieved on 2026-08-28.

The implementation forms directed sets from the complete 2024/25 and 2025/26 league phases, intersects those sets, and restricts both endpoints to 2026/27 participants. Thus `A -> B` is forbidden in 2026/27 only when that same home/away direction occurred in both historical seasons. `B -> A` remains eligible unless it independently belongs to the intersection. Historical fixture provenance, extraction checks, and explicit club aliases are recorded in [`data/history/SOURCES.md`](../data/history/SOURCES.md).

When enabled, the derived restriction is enforced by the schedule validator, every two-switch proposal, the search, the random-valid sampler, and the fairness-bounded sampler. Probability baselines therefore use schedules from the same corrected feasible space as the candidate schedule.

## Directed two-switch

The neighborhood selects two directed fixtures from one home-pot/away-pot block:

```text
(h1 -> a1, h2 -> a2)  ->  (h1 -> a2, h2 -> a1)
```

Because the home endpoints do not move and both away endpoints come from the same pot, the switch preserves:

- each club's number of home and away fixtures;
- each club's home and away opponent-pot composition;
- the number of fixtures in each directed pot block.

The implementation explicitly rejects self-matches, same-association fixtures, repeated or reverse fixtures, repeated opponents, and association-cap violations. The opt-in scenario also rejects a proposal immediately if either newly created directed fixture is forbidden. Expected-points totals are updated only for the four removed or added fixture contributions, and pot-block membership is cached across accepted moves.

## Search and schedule sampling

The frozen search uses four simulated-annealing restarts of 65,000 iterations with seeds `102`, `106`, `110`, and `100`. A worsening move can be accepted early in a run; the acceptance temperature decays geometrically. The reported result is the best feasible incumbent found across those runs. No global-optimality certificate is claimed.

The random-valid benchmark uses four constraint-preserving switch chains with seed base `1000`, a burn-in of 2,500 accepted moves, and thinning of 100 accepted moves. The 500 stored schedules are not proven uniform over the complete UEFA-feasible schedule space.

Fairness-bounded chains begin at the best-found schedule and accept a switch only if the complete result remains within the specified maximum xPts cap. The stored caps are 0.15, 0.20, 0.25, 0.30, 0.40, and 0.50 xPts. Their seeds are `int(cap * 10000)`. Slot diversity counts the distinct opponents observed for each `(club, home/away, opponent pot)` slot across the sample. It is a proxy for remaining draw freedom, not an exact live conditional branching factor or entropy calculation.

## Qualification simulation

Each simulation samples all 144 match scores and ranks the 36 clubs using points, goal difference, goals scored, away goals, wins, away wins, collective opponent points, collective opponent goal difference, and collective opponent goals. Remaining exact ties use pre-draw Elo as a deterministic final key; disciplinary points are not modeled.

The outcome vector is `[P(Top 8), P(places 9–24), P(places 25–36)]`. Its schedule distortion is total variation distance from a baseline that averages 1,500 simulations over each of 200 sampled valid schedules.

Frozen Monte Carlo seeds are:

| Stage | Simulations | Seed |
|---|---:|---:|
| Random-schedule baseline | 200 × 1,500 | `10000 + schedule index` |
| Official schedule | 80,000 | `20260827` |
| Best-found schedule | 80,000 | `20260828` |
| Fair-pool coarse screen | 200 × 1,000 | `30000 + schedule index` |
| Independently evaluated screened candidate | 80,000 | `987654` |

Qualification probabilities are comparative model estimates, not betting forecasts.

## Frozen evidence, regeneration, and validation

`data/` and `results/` contain the inputs and frozen evidence used for the baseline analysis. `scripts/run_analysis.py` regenerates the study into `scratch/` by default and therefore cannot silently overwrite those files. The `quick` profile is a deterministic smoke study; `full` uses the frozen-study scale. Historical inputs do not alter the default run.

Use the opt-in scenario with an explicit output directory:

```bash
python scripts/run_analysis.py --profile quick --three-season-rule --output-dir scratch/three_season_repeat_quick
python scripts/run_analysis.py --profile full --three-season-rule --output-dir results/robustness/three_season_repeat
```

The scenario output includes `forbidden_directed_fixtures_2026_27.csv` plus the normal schedule, sampling, probability, frontier, metadata, and headline artifacts. The baseline files directly under `results/` remain unchanged.

Validate the stored corrected evidence and regenerate its baseline comparison with:

```bash
python scripts/validate_results.py --results-dir results/robustness/three_season_repeat --three-season-rule
python scripts/compare_three_season_robustness.py
```

An independent fixed-seed full rerun reproduced all 23 deterministic analytical artifacts byte-for-byte. `run_metadata.json` also matched after excluding `runtime_seconds` and `search_seconds`, which are wall-clock measurements. The fixed pseudorandom seeds make the stored Monte Carlo arrays reproducible; this does not remove Monte Carlo sampling uncertainty from their interpretation.

The corrected scenario retained large aggregate fairness reductions but crossed the predeclared freedom warning: the minimum observed alternatives per slot at the ±0.40-xPts cap fell from five to two. Its formal decision is **MATERIAL CHANGE — MEDIUM V4 MUST BE RECONSIDERED**. See the scenario comparison artifact for every metric and warning.

The default seed offset is zero. Pass `--seed-offset N` to shift every configured search, chain, and simulation seed by `N` for an independent rerun while keeping the experiment size unchanged.

`scripts/validate_results.py` is the fast validation path. It checks every committed sampled schedule for feasibility and recomputed objective values, reconstructs fairness-frontier statistics, checks probability arrays and total-variation metrics, verifies team-level tables, and enforces the headline result schema. It does not rerun the Monte Carlo study.
