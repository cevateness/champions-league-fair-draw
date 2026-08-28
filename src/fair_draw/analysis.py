from __future__ import annotations

import collections
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from .core import (
    DrawInstance,
    MatchModel,
    ModelConfig,
    Schedule,
    forbidden_directed_fixtures_to_frame,
    load_instance,
    schedule_to_frame,
    validate_schedule,
)
from .heuristic import (
    SearchResult,
    fairness_bounded_chain,
    multi_start_anneal,
    random_schedule_chain,
)
from .simulation import simulate_league_phase, total_variation_distance


@dataclass(frozen=True)
class AnalysisConfig:
    heuristic_iterations_per_restart: int = 65_000
    heuristic_seeds: tuple[int, ...] = (102, 106, 110, 100)
    heuristic_trace_every: int = 1_000

    random_chains: int = 4
    random_schedules_per_chain: int = 125
    random_burn_in: int = 2_500
    random_thinning: int = 100

    frontier_caps: tuple[float, ...] = (0.15, 0.20, 0.25, 0.30, 0.40, 0.50)
    frontier_samples: tuple[int, ...] = (100, 100, 150, 300, 200, 200)
    frontier_burn_in: tuple[int, ...] = (300, 600, 800, 1_000, 1_200, 1_200)
    frontier_thinning: tuple[int, ...] = (30, 40, 50, 60, 70, 70)

    probability_baseline_schedules: int = 200
    probability_baseline_simulations_per_schedule: int = 1_500
    official_probability_simulations: int = 80_000
    best_probability_simulations: int = 80_000

    probability_screen_schedules: int = 200
    probability_screen_simulations: int = 1_000
    probability_candidate_simulations: int = 80_000

    random_chain_seed_base: int = 1_000
    probability_baseline_seed_base: int = 10_000
    official_probability_seed: int = 20_260_827
    best_probability_seed: int = 20_260_828
    probability_screen_seed_base: int = 30_000
    probability_candidate_seed: int = 987_654

    @classmethod
    def quick(cls) -> "AnalysisConfig":
        return cls(
            heuristic_iterations_per_restart=8_000,
            heuristic_seeds=(102, 106),
            heuristic_trace_every=500,
            random_chains=2,
            random_schedules_per_chain=20,
            random_burn_in=300,
            random_thinning=20,
            frontier_caps=(0.30, 0.40, 0.50),
            frontier_samples=(20, 20, 20),
            frontier_burn_in=(100, 100, 100),
            frontier_thinning=(15, 15, 15),
            probability_baseline_schedules=20,
            probability_baseline_simulations_per_schedule=300,
            official_probability_simulations=4_000,
            best_probability_simulations=4_000,
            probability_screen_schedules=20,
            probability_screen_simulations=300,
            probability_candidate_simulations=4_000,
        )


def _save_schedule_samples(
    instance: DrawInstance,
    samples: Sequence[tuple[Schedule, float, float]],
    path: Path,
) -> None:
    frames: list[pd.DataFrame] = []
    for schedule_id, (schedule, maximum, mean) in enumerate(samples):
        frame = schedule_to_frame(instance, schedule)
        frame.insert(0, "schedule_id", schedule_id)
        frame["max_abs_xpts_effect"] = maximum
        frame["mean_abs_xpts_effect"] = mean
        frames.append(frame)
    pd.concat(frames, ignore_index=True).to_csv(path, index=False)


def _probability_baseline(
    instance: DrawInstance,
    model: MatchModel,
    random_samples: Sequence[tuple[Schedule, float, float]],
    config: AnalysisConfig,
    results_directory: Path,
) -> tuple[np.ndarray, pd.DataFrame]:
    number = min(config.probability_baseline_schedules, len(random_samples))
    sample_indices = np.linspace(0, len(random_samples) - 1, number, dtype=int)

    baseline = np.zeros((instance.number_of_teams, 3), dtype=float)
    per_schedule_rows: list[dict[str, float | int]] = []
    all_probabilities: list[pd.DataFrame] = []

    for sequence, sample_index in enumerate(sample_indices):
        schedule = random_samples[int(sample_index)][0]
        probability_result = simulate_league_phase(
            instance,
            model,
            schedule,
            simulations=config.probability_baseline_simulations_per_schedule,
            seed=config.probability_baseline_seed_base + sequence,
            batch_size=min(
                config.probability_baseline_simulations_per_schedule,
                2_000,
            ),
        )
        baseline += probability_result.probabilities
        probability_frame = pd.DataFrame(
            {
                "baseline_schedule_id": sequence,
                "source_random_sample_id": int(sample_index),
                "team": instance.team_list,
                "p_top8": probability_result.probabilities[:, 0],
                "p_playoff": probability_result.probabilities[:, 1],
                "p_out": probability_result.probabilities[:, 2],
            }
        )
        all_probabilities.append(probability_frame)

    baseline /= number

    for sequence, probability_frame in enumerate(all_probabilities):
        probabilities = probability_frame[["p_top8", "p_playoff", "p_out"]].to_numpy()
        distortions = total_variation_distance(probabilities, baseline)
        per_schedule_rows.append(
            {
                "baseline_schedule_id": sequence,
                "max_probability_tv": float(distortions.max()),
                "mean_probability_tv": float(distortions.mean()),
            }
        )

    pd.concat(all_probabilities, ignore_index=True).to_csv(
        results_directory / "random_schedule_probabilities.csv",
        index=False,
    )
    baseline_frame = pd.DataFrame(
        {
            "team": instance.team_list,
            "neutral_top8": baseline[:, 0],
            "neutral_playoff": baseline[:, 1],
            "neutral_out": baseline[:, 2],
            "neutral_top24": baseline[:, :2].sum(axis=1),
        }
    )
    baseline_frame.to_csv(
        results_directory / "probability_baseline.csv",
        index=False,
    )
    random_probability_metrics = pd.DataFrame(per_schedule_rows)
    random_probability_metrics.to_csv(
        results_directory / "random_probability_metrics.csv",
        index=False,
    )
    return baseline, random_probability_metrics


def run_analysis(
    repository_root: str | Path,
    *,
    config: AnalysisConfig | None = None,
    output_directory: str | Path | None = None,
    include_three_season_rule: bool = False,
    history_directory: str | Path | None = None,
) -> dict:
    root = Path(repository_root).resolve()
    data_directory = root / "data"
    results_directory = (
        Path(output_directory).resolve()
        if output_directory is not None
        else root / "results"
    )
    results_directory.mkdir(parents=True, exist_ok=True)

    config = config or AnalysisConfig()
    instance = load_instance(
        data_directory,
        include_three_season_rule=include_three_season_rule,
        history_directory=history_directory,
    )

    if include_three_season_rule:
        forbidden_directed_fixtures_to_frame(
            instance.forbidden_directed_fixtures
        ).to_csv(
            results_directory / "forbidden_directed_fixtures_2026_27.csv",
            index=False,
        )

    official_validation = validate_schedule(instance, instance.official_schedule)
    if not official_validation.valid:
        raise RuntimeError(
            "Official schedule is invalid:\n"
            + "\n".join(official_validation.issues)
        )
    model = MatchModel(instance, ModelConfig())

    run_started = time.time()

    # 1. Heuristic fairness search.
    search_started = time.time()
    best_search, restart_results = multi_start_anneal(
        instance,
        model,
        instance.official_schedule,
        iterations=config.heuristic_iterations_per_restart,
        seeds=config.heuristic_seeds,
        trace_every=config.heuristic_trace_every,
    )
    search_seconds = time.time() - search_started

    best_validation = validate_schedule(instance, best_search.schedule)
    if not best_validation.valid:
        raise RuntimeError("Best schedule is invalid:\n" + "\n".join(best_validation.issues))

    schedule_to_frame(instance, best_search.schedule).to_csv(
        results_directory / "best_schedule_found.csv",
        index=False,
    )

    restart_summary = pd.DataFrame(
        [
            {
                "seed": result.seed,
                "max_abs_xpts_effect": result.maximum_effect,
                "mean_abs_xpts_effect": result.mean_effect,
                "accepted_moves": result.accepted_moves,
            }
            for result in restart_results
        ]
    )
    restart_summary.to_csv(results_directory / "search_restarts.csv", index=False)

    search_trace = pd.concat(
        [
            pd.DataFrame(result.trace).assign(seed=result.seed)
            for result in restart_results
        ],
        ignore_index=True,
    )
    search_trace.to_csv(results_directory / "search_trace.csv", index=False)

    # 2. Heuristic random valid schedule benchmark.
    random_samples: list[tuple[Schedule, float, float]] = []
    for chain_id in range(config.random_chains):
        random_samples.extend(
            random_schedule_chain(
                instance,
                model,
                instance.official_schedule,
                number_of_samples=config.random_schedules_per_chain,
                burn_in_accepted_moves=config.random_burn_in,
                thinning_accepted_moves=config.random_thinning,
                seed=config.random_chain_seed_base + chain_id,
            )
        )

    random_metrics = pd.DataFrame(
        [
            {
                "schedule_id": schedule_id,
                "max_abs_xpts_effect": maximum,
                "mean_abs_xpts_effect": mean,
            }
            for schedule_id, (_, maximum, mean) in enumerate(random_samples)
        ]
    )
    random_metrics.to_csv(results_directory / "random_xpts_metrics.csv", index=False)
    _save_schedule_samples(
        instance,
        random_samples,
        results_directory / "random_valid_schedules.csv",
    )

    # 3. Fairness-bounded schedule pools and ceremony-diversity proxy.
    fair_samples_by_cap: dict[float, list[tuple[Schedule, float, float]]] = {}
    frontier_rows: list[dict[str, float | int]] = []

    for cap, number_of_samples, burn_in, thinning in zip(
        config.frontier_caps,
        config.frontier_samples,
        config.frontier_burn_in,
        config.frontier_thinning,
        strict=True,
    ):
        if best_search.maximum_effect > cap + 1e-12:
            continue
        cap_samples = fairness_bounded_chain(
            instance,
            model,
            best_search.schedule,
            maximum_effect_cap=cap,
            number_of_samples=number_of_samples,
            burn_in_accepted_moves=burn_in,
            thinning_accepted_moves=thinning,
            seed=int(cap * 10_000),
        )
        fair_samples_by_cap[cap] = cap_samples

        slot_opponents: dict[tuple[str, str, int], set[str]] = collections.defaultdict(set)
        changed_matches: list[int] = []
        for schedule, _, _ in cap_samples:
            for home, away in schedule:
                slot_opponents[(home, "H", instance.pot[away])].add(away)
                slot_opponents[(away, "A", instance.pot[home])].add(home)
            changed_matches.append(
                len(schedule.symmetric_difference(best_search.schedule)) // 2
            )

        distinct_counts = np.array(
            [len(opponents) for opponents in slot_opponents.values()], dtype=float
        )
        frontier_rows.append(
            {
                "xpts_cap": cap,
                "n_samples": len(cap_samples),
                "median_distinct_opponents": float(np.median(distinct_counts)),
                "p10_distinct_opponents": float(np.quantile(distinct_counts, 0.10)),
                "minimum_distinct_opponents": int(distinct_counts.min()),
                "mean_distinct_opponents": float(distinct_counts.mean()),
                "median_changed_matches": float(np.median(changed_matches)),
                "median_realised_max_xpts": float(
                    np.median([sample[1] for sample in cap_samples])
                ),
            }
        )

        sample_frames: list[pd.DataFrame] = []
        for schedule_id, (schedule, maximum, mean) in enumerate(cap_samples):
            frame = schedule_to_frame(instance, schedule)
            frame.insert(0, "schedule_id", schedule_id)
            frame["max_abs_xpts_effect"] = maximum
            frame["mean_abs_xpts_effect"] = mean
            sample_frames.append(frame)
        pd.concat(sample_frames, ignore_index=True).to_csv(
            results_directory / f"fair_schedules_cap_{cap:.2f}.csv",
            index=False,
        )

    frontier = pd.DataFrame(frontier_rows)
    frontier.to_csv(results_directory / "fairness_ceremony_frontier.csv", index=False)

    # 4. Probability baseline and full official/best evaluation.
    baseline_probability, random_probability_metrics = _probability_baseline(
        instance,
        model,
        random_samples,
        config,
        results_directory,
    )

    official_probability = simulate_league_phase(
        instance,
        model,
        instance.official_schedule,
        simulations=config.official_probability_simulations,
        seed=config.official_probability_seed,
    )
    best_probability = simulate_league_phase(
        instance,
        model,
        best_search.schedule,
        simulations=config.best_probability_simulations,
        seed=config.best_probability_seed,
    )
    official_probability_tv = total_variation_distance(
        official_probability.probabilities,
        baseline_probability,
    )
    best_probability_tv = total_variation_distance(
        best_probability.probabilities,
        baseline_probability,
    )
    np.save(
        results_directory / "official_probabilities.npy",
        official_probability.probabilities,
    )
    np.save(
        results_directory / "best_probabilities.npy",
        best_probability.probabilities,
    )

    # 5. Probability screen within the ±0.30 xPts region.
    cap_for_screen = 0.30
    screen_pool = fair_samples_by_cap.get(cap_for_screen, [])
    screen_pool = screen_pool[: config.probability_screen_schedules]
    probability_screen_rows: list[dict[str, float | int]] = []

    for schedule_id, (schedule, maximum, mean) in enumerate(screen_pool):
        probability_result = simulate_league_phase(
            instance,
            model,
            schedule,
            simulations=config.probability_screen_simulations,
            seed=config.probability_screen_seed_base + schedule_id,
            batch_size=min(config.probability_screen_simulations, 2_000),
        )
        distortion = total_variation_distance(
            probability_result.probabilities,
            baseline_probability,
        )
        probability_screen_rows.append(
            {
                "schedule_id": schedule_id,
                "max_abs_xpts_effect": maximum,
                "mean_abs_xpts_effect": mean,
                "max_probability_tv": float(distortion.max()),
                "mean_probability_tv": float(distortion.mean()),
            }
        )

    probability_screen = pd.DataFrame(probability_screen_rows)
    probability_screen.to_csv(
        results_directory / "fair_pool_probability_screen.csv",
        index=False,
    )

    if not probability_screen.empty:
        candidate_row = probability_screen.sort_values(
            ["max_probability_tv", "mean_probability_tv"]
        ).iloc[0]
        candidate_id = int(candidate_row["schedule_id"])
        candidate_schedule = screen_pool[candidate_id][0]
        candidate_probability = simulate_league_phase(
            instance,
            model,
            candidate_schedule,
            simulations=config.probability_candidate_simulations,
            seed=config.probability_candidate_seed,
        )
        candidate_probability_tv = total_variation_distance(
            candidate_probability.probabilities,
            baseline_probability,
        )
        candidate_maximum, candidate_mean = model.fairness_metrics(candidate_schedule)
        schedule_to_frame(instance, candidate_schedule).to_csv(
            results_directory / "probability_screened_schedule.csv",
            index=False,
        )
    else:
        candidate_id = -1
        candidate_schedule = best_search.schedule
        candidate_probability = best_probability
        candidate_probability_tv = best_probability_tv
        candidate_maximum = best_search.maximum_effect
        candidate_mean = best_search.mean_effect

    np.save(
        results_directory / "probability_screened_probabilities.npy",
        candidate_probability.probabilities,
    )

    # 6. Team-level output.
    official_points = model.schedule_points(instance.official_schedule)
    best_points = best_search.points
    team_results = instance.teams.copy()
    team_results["baseline_xpts"] = model.baseline_array
    team_results["official_xpts"] = official_points
    team_results["official_draw_effect"] = official_points - model.baseline_array
    team_results["best_found_xpts"] = best_points
    team_results["best_found_draw_effect"] = best_points - model.baseline_array

    team_results["neutral_top8"] = baseline_probability[:, 0]
    team_results["neutral_top24"] = baseline_probability[:, :2].sum(axis=1)
    team_results["official_top8"] = official_probability.probabilities[:, 0]
    team_results["official_top24"] = official_probability.probabilities[:, :2].sum(axis=1)
    team_results["best_found_top8"] = best_probability.probabilities[:, 0]
    team_results["best_found_top24"] = best_probability.probabilities[:, :2].sum(axis=1)
    team_results["official_probability_tv"] = official_probability_tv
    team_results["best_found_probability_tv"] = best_probability_tv
    team_results.to_csv(results_directory / "team_level_results.csv", index=False)

    # 7. Summary.
    official_maximum, official_mean = model.fairness_metrics(instance.official_schedule)
    gs = team_results.set_index("team").loc["Galatasaray"]
    fb = team_results.set_index("team").loc["Fenerbahçe"]

    frontier_by_cap = frontier.set_index("xpts_cap").to_dict(orient="index")
    modeled_constraints = [
        "eight opponents per club",
        "one home and one away opponent from every pot",
        "no same-association fixture",
        "maximum two opponents from any one foreign association",
        "no repeated or reverse fixture",
    ]
    not_modeled = [
        "calendar and stadium/city clash constraints",
        "disciplinary-points tie-breaker",
    ]
    if include_three_season_rule:
        modeled_constraints.append(
            "no directed fixture repeated with the same home team for a third "
            "consecutive league phase"
        )
    else:
        not_modeled.insert(0, "three-season directed-fixture repeat restriction")

    headline_results = {
        "artifact_version": "3.0",
        "configuration": {
            **asdict(model.config),
            "heuristic_restarts": len(config.heuristic_seeds),
            "iterations_per_restart": config.heuristic_iterations_per_restart,
            "random_valid_schedules": len(random_samples),
            "probability_baseline_schedules": min(
                config.probability_baseline_schedules, len(random_samples)
            ),
            "simulations_per_baseline_schedule": (
                config.probability_baseline_simulations_per_schedule
            ),
            "official_simulations": config.official_probability_simulations,
            "best_found_simulations": config.best_probability_simulations,
            "fair_pool_screen_schedules": len(screen_pool),
            "screen_simulations_per_schedule": config.probability_screen_simulations,
            "candidate_simulations": config.probability_candidate_simulations,
            "seeds": {
                "heuristic": list(config.heuristic_seeds),
                "random_chain_base": config.random_chain_seed_base,
                "fair_chain_rule": "int(xpts_cap * 10000)",
                "probability_baseline_base": config.probability_baseline_seed_base,
                "official_probability": config.official_probability_seed,
                "best_probability": config.best_probability_seed,
                "probability_screen_base": config.probability_screen_seed_base,
                "probability_candidate": config.probability_candidate_seed,
            },
        },
        "scope": {
            "teams": instance.number_of_teams,
            "matches": instance.number_of_matches,
            "three_season_directed_repeat_rule_enabled": (
                include_three_season_rule
            ),
            "forbidden_directed_fixture_count": len(
                instance.forbidden_directed_fixtures
            ),
            "modeled_constraints": modeled_constraints,
            "not_modeled": not_modeled,
        },
        "official": {
            "max_abs_xpts_effect": official_maximum,
            "mean_abs_xpts_effect": official_mean,
            "max_probability_tv": float(official_probability_tv.max()),
            "mean_probability_tv": float(official_probability_tv.mean()),
        },
        "random_valid": {
            "sample_count": len(random_samples),
            "median_max_abs_xpts_effect": float(
                random_metrics["max_abs_xpts_effect"].median()
            ),
            "p05_max_abs_xpts_effect": float(
                random_metrics["max_abs_xpts_effect"].quantile(0.05)
            ),
            "p95_max_abs_xpts_effect": float(
                random_metrics["max_abs_xpts_effect"].quantile(0.95)
            ),
            "fraction_better_than_official_on_max_xpts": float(
                (random_metrics["max_abs_xpts_effect"] < official_maximum).mean()
            ),
            "median_max_probability_tv": float(
                random_probability_metrics["max_probability_tv"].median()
            ),
            "sampling_note": "constraint-preserving switch chains; not proven uniform",
        },
        "best_found": {
            "max_abs_xpts_effect": best_search.maximum_effect,
            "mean_abs_xpts_effect": best_search.mean_effect,
            "max_probability_tv": float(best_probability_tv.max()),
            "mean_probability_tv": float(best_probability_tv.mean()),
            "global_optimality_certified": False,
        },
        "fairness_ceremony": {
            "cap_0_30": frontier_by_cap.get(0.30),
            "cap_0_40": frontier_by_cap.get(0.40),
        },
        "probability_screened_candidate": {
            "max_abs_xpts_effect": candidate_maximum,
            "mean_abs_xpts_effect": candidate_mean,
            "max_probability_tv": float(candidate_probability_tv.max()),
            "mean_probability_tv": float(candidate_probability_tv.mean()),
            "coarse_candidates": len(probability_screen),
            "coarse_candidates_at_or_below_4pp": int(
                (probability_screen["max_probability_tv"] <= 0.04).sum()
            )
            if not probability_screen.empty
            else 0,
        },
        "galatasaray_fenerbahce": {
            "galatasaray": {
                "baseline_xpts": float(gs["baseline_xpts"]),
                "official_xpts": float(gs["official_xpts"]),
                "official_draw_effect": float(gs["official_draw_effect"]),
                "best_found_xpts": float(gs["best_found_xpts"]),
                "best_found_draw_effect": float(gs["best_found_draw_effect"]),
                "neutral_top8": float(gs["neutral_top8"]),
                "neutral_top24": float(gs["neutral_top24"]),
                "official_top8": float(gs["official_top8"]),
                "official_top24": float(gs["official_top24"]),
                "best_found_top8": float(gs["best_found_top8"]),
                "best_found_top24": float(gs["best_found_top24"]),
                "official_probability_tv": float(gs["official_probability_tv"]),
                "best_found_probability_tv": float(gs["best_found_probability_tv"]),
            },
            "fenerbahce": {
                "baseline_xpts": float(fb["baseline_xpts"]),
                "official_xpts": float(fb["official_xpts"]),
                "official_draw_effect": float(fb["official_draw_effect"]),
                "best_found_xpts": float(fb["best_found_xpts"]),
                "best_found_draw_effect": float(fb["best_found_draw_effect"]),
                "neutral_top8": float(fb["neutral_top8"]),
                "neutral_top24": float(fb["neutral_top24"]),
                "official_top8": float(fb["official_top8"]),
                "official_top24": float(fb["official_top24"]),
                "best_found_top8": float(fb["best_found_top8"]),
                "best_found_top24": float(fb["best_found_top24"]),
                "official_probability_tv": float(fb["official_probability_tv"]),
                "best_found_probability_tv": float(fb["best_found_probability_tv"]),
            },
        },
    }

    with (results_directory / "headline_results.json").open(
        "w", encoding="utf-8"
    ) as output:
        json.dump(headline_results, output, ensure_ascii=False, indent=2)

    run_metadata = {
        "artifact_version": "3.0",
        "runtime_seconds": time.time() - run_started,
        "search_seconds": search_seconds,
        "best_search_seed": best_search.seed,
        "candidate_schedule_id": candidate_id,
        "configuration": asdict(config),
    }
    with (results_directory / "run_metadata.json").open(
        "w", encoding="utf-8"
    ) as output:
        json.dump(run_metadata, output, ensure_ascii=False, indent=2)

    return headline_results
