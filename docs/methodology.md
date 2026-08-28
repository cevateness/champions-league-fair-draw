# Methodology and reproducibility

## Scope

The analysis reconstructs the 36-team, 144-fixture 2026/27 UEFA Champions League league-phase draw. A valid modeled schedule gives each club eight distinct opponents, four home and four away fixtures, and one home and one away opponent from every pot. It prohibits same-association fixtures, repeated or reverse fixtures, and more than two opponents from one foreign association.

The three-season directed-fixture repeat condition, calendar and stadium/city constraints, and disciplinary-points tie-breaker are not modeled because the required historical and administrative inputs are not present.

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

## Directed two-switch

The neighborhood selects two directed fixtures from one home-pot/away-pot block:

```text
(h1 -> a1, h2 -> a2)  ->  (h1 -> a2, h2 -> a1)
```

Because the home endpoints do not move and both away endpoints come from the same pot, the switch preserves:

- each club's number of home and away fixtures;
- each club's home and away opponent-pot composition;
- the number of fixtures in each directed pot block.

The implementation explicitly rejects self-matches, same-association fixtures, repeated or reverse fixtures, repeated opponents, and association-cap violations. Expected-points totals are updated only for the four removed or added fixture contributions, and pot-block membership is cached across accepted moves.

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

`data/` and `results/` contain the inputs and frozen evidence used for the published analysis. `scripts/run_analysis.py` regenerates the study into `scratch/` by default and therefore cannot silently overwrite those files. The `quick` profile is a deterministic smoke study; `full` uses the frozen-study scale.

The default seed offset is zero. Pass `--seed-offset N` to shift every configured search, chain, and simulation seed by `N` for an independent rerun while keeping the experiment size unchanged.

`scripts/validate_results.py` is the fast validation path. It checks every committed sampled schedule for feasibility and recomputed objective values, reconstructs fairness-frontier statistics, checks probability arrays and total-variation metrics, verifies team-level tables, and enforces the headline result schema. It does not rerun the Monte Carlo study.
