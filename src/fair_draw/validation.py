from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .core import MatchModel, Schedule, frame_to_schedule, load_instance, validate_schedule
from .simulation import total_variation_distance


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _close(label: str, actual: float, expected: float, *, atol: float = 1e-9) -> None:
    if not np.isclose(actual, expected, rtol=0.0, atol=atol):
        raise ValueError(f"{label}: expected {expected!r}, recomputed {actual!r}")


def _load_probabilities(path: Path, number_of_teams: int) -> np.ndarray:
    probabilities = np.load(path, allow_pickle=False)
    _require(
        probabilities.shape == (number_of_teams, 3),
        f"{path.name}: expected shape {(number_of_teams, 3)}, found {probabilities.shape}",
    )
    _require(np.isfinite(probabilities).all(), f"{path.name}: non-finite values")
    _require(
        bool(np.all((probabilities >= 0.0) & (probabilities <= 1.0))),
        f"{path.name}: probabilities outside [0, 1]",
    )
    _require(
        bool(np.allclose(probabilities.sum(axis=1), 1.0, atol=1e-12)),
        f"{path.name}: state probabilities do not sum to one",
    )
    return probabilities


def _validate_schedule(instance, schedule: Schedule, label: str) -> None:
    validation = validate_schedule(instance, schedule)
    _require(validation.valid, f"{label}: {'; '.join(validation.issues)}")


def _validate_sample_file(
    instance,
    model: MatchModel,
    path: Path,
    *,
    maximum_effect_cap: float | None = None,
) -> list[tuple[int, Schedule, float, float]]:
    frame = pd.read_csv(path)
    required = {
        "schedule_id",
        "home_team",
        "away_team",
        "max_abs_xpts_effect",
        "mean_abs_xpts_effect",
    }
    _require(required.issubset(frame.columns), f"{path.name}: incomplete schema")

    samples: list[tuple[int, Schedule, float, float]] = []
    for schedule_id, group in frame.groupby("schedule_id", sort=True):
        schedule = frame_to_schedule(group)
        label = f"{path.name} schedule {schedule_id}"
        _validate_schedule(instance, schedule, label)
        maximum, mean = model.fairness_metrics(schedule)
        stored_maximum = float(group["max_abs_xpts_effect"].iloc[0])
        stored_mean = float(group["mean_abs_xpts_effect"].iloc[0])
        _require(
            group["max_abs_xpts_effect"].nunique() == 1
            and group["mean_abs_xpts_effect"].nunique() == 1,
            f"{label}: inconsistent repeated metrics",
        )
        _close(f"{label} maximum", maximum, stored_maximum)
        _close(f"{label} mean", mean, stored_mean)
        if maximum_effect_cap is not None:
            _require(
                maximum <= maximum_effect_cap + 1e-9,
                f"{label}: {maximum:.6f} exceeds cap {maximum_effect_cap:.2f}",
            )
        samples.append((int(schedule_id), schedule, maximum, mean))
    return samples


def validate_frozen_results(
    repository_root: str | Path,
    *,
    results_directory: str | Path | None = None,
    include_three_season_rule: bool = False,
) -> dict[str, Any]:
    """Validate one evidence directory without rerunning the experiment.

    Defaults preserve validation of the original frozen ``results/`` evidence.
    The opt-in arguments validate a scenario directory against the corrected
    three-season feasibility model.
    """

    root = Path(repository_root).resolve()
    results_directory = (
        Path(results_directory).resolve()
        if results_directory is not None
        else root / "results"
    )
    instance = load_instance(
        root / "data",
        include_three_season_rule=include_three_season_rule,
    )
    model = MatchModel(instance)
    headline = json.loads(
        (results_directory / "headline_results.json").read_text(encoding="utf-8")
    )

    required_headline_sections = {
        "configuration",
        "scope",
        "official",
        "random_valid",
        "best_found",
        "fairness_ceremony",
        "probability_screened_candidate",
        "galatasaray_fenerbahce",
    }
    _require(
        required_headline_sections.issubset(headline),
        "headline_results.json: missing required top-level sections",
    )
    _require(
        headline.get("artifact_version") == "3.0",
        "headline_results.json: unsupported or missing artifact_version",
    )
    _require(
        isinstance(headline["configuration"].get("seeds"), dict),
        "headline_results.json: frozen seeds are missing",
    )
    _require(
        headline["best_found"].get("global_optimality_certified") is False,
        "headline_results.json: best-found result must not claim certified optimality",
    )
    _require(
        "not proven uniform" in headline["random_valid"].get("sampling_note", ""),
        "headline_results.json: random-sampler limitation is missing",
    )
    scenario_enabled = headline["scope"].get(
        "three_season_directed_repeat_rule_enabled",
        False,
    )
    _require(
        bool(scenario_enabled) is include_three_season_rule,
        "headline_results.json: repeat-rule scope does not match validator mode",
    )
    _require(
        int(headline["scope"].get("forbidden_directed_fixture_count", 0))
        == len(instance.forbidden_directed_fixtures),
        "headline_results.json: forbidden-fixture count differs from inputs",
    )
    if include_three_season_rule:
        forbidden_frame = pd.read_csv(
            results_directory / "forbidden_directed_fixtures_2026_27.csv"
        )
        _require(
            {"home_team", "away_team", "seen_2024_25", "seen_2025_26", "reason"}
            .issubset(forbidden_frame.columns),
            "forbidden_directed_fixtures_2026_27.csv: incomplete schema",
        )
        stored_forbidden = frozenset(
            zip(forbidden_frame["home_team"], forbidden_frame["away_team"])
        )
        _require(
            stored_forbidden == instance.forbidden_directed_fixtures,
            "forbidden_directed_fixtures_2026_27.csv: differs from history intersection",
        )
        _require(
            bool(forbidden_frame["seen_2024_25"].all())
            and bool(forbidden_frame["seen_2025_26"].all()),
            "forbidden_directed_fixtures_2026_27.csv: incomplete occurrence flags",
        )

    _validate_schedule(instance, instance.official_schedule, "official schedule")
    best_frame = pd.read_csv(results_directory / "best_schedule_found.csv")
    best_schedule = frame_to_schedule(best_frame)
    _validate_schedule(instance, best_schedule, "best-found schedule")

    official_maximum, official_mean = model.fairness_metrics(instance.official_schedule)
    best_maximum, best_mean = model.fairness_metrics(best_schedule)
    _close(
        "official maximum xPts effect",
        official_maximum,
        headline["official"]["max_abs_xpts_effect"],
    )
    _close(
        "official mean xPts effect",
        official_mean,
        headline["official"]["mean_abs_xpts_effect"],
    )
    _close(
        "best maximum xPts effect",
        best_maximum,
        headline["best_found"]["max_abs_xpts_effect"],
    )
    _close(
        "best mean xPts effect",
        best_mean,
        headline["best_found"]["mean_abs_xpts_effect"],
    )

    random_samples = _validate_sample_file(
        instance,
        model,
        results_directory / "random_valid_schedules.csv",
    )
    random_metrics = pd.read_csv(results_directory / "random_xpts_metrics.csv")
    _require(
        len(random_samples) == len(random_metrics),
        "random schedule and metric counts differ",
    )
    _require(
        len(random_samples) == int(headline["random_valid"]["sample_count"]),
        "random sample count differs from headline",
    )
    sample_metric_frame = pd.DataFrame(
        [
            {
                "schedule_id": schedule_id,
                "max_abs_xpts_effect": maximum,
                "mean_abs_xpts_effect": mean,
            }
            for schedule_id, _, maximum, mean in random_samples
        ]
    )
    merged_metrics = random_metrics.merge(
        sample_metric_frame,
        on="schedule_id",
        suffixes=("_stored", "_recomputed"),
        validate="one_to_one",
    )
    _require(
        bool(
            np.allclose(
                merged_metrics["max_abs_xpts_effect_stored"],
                merged_metrics["max_abs_xpts_effect_recomputed"],
                atol=1e-9,
            )
        ),
        "random xPts maximum metrics do not match stored schedules",
    )
    _require(
        bool(
            np.allclose(
                merged_metrics["mean_abs_xpts_effect_stored"],
                merged_metrics["mean_abs_xpts_effect_recomputed"],
                atol=1e-9,
            )
        ),
        "random xPts mean metrics do not match stored schedules",
    )
    random_maxima = random_metrics["max_abs_xpts_effect"]
    random_headline = headline["random_valid"]
    _close(
        "random median maximum xPts effect",
        float(random_maxima.median()),
        random_headline["median_max_abs_xpts_effect"],
    )
    _close(
        "random p05 maximum xPts effect",
        float(random_maxima.quantile(0.05)),
        random_headline["p05_max_abs_xpts_effect"],
    )
    _close(
        "random p95 maximum xPts effect",
        float(random_maxima.quantile(0.95)),
        random_headline["p95_max_abs_xpts_effect"],
    )
    _close(
        "random fraction better than official",
        float((random_maxima < official_maximum).mean()),
        random_headline["fraction_better_than_official_on_max_xpts"],
    )

    frontier = pd.read_csv(results_directory / "fairness_ceremony_frontier.csv")
    frontier_caps: list[float] = []
    fair_schedule_count = 0
    for frontier_row in frontier.itertuples(index=False):
        cap = float(frontier_row.xpts_cap)
        frontier_caps.append(cap)
        path = results_directory / f"fair_schedules_cap_{cap:.2f}.csv"
        samples = _validate_sample_file(
            instance,
            model,
            path,
            maximum_effect_cap=cap,
        )
        fair_schedule_count += len(samples)
        _require(
            len(samples) == int(frontier_row.n_samples),
            f"{path.name}: sample count differs from frontier",
        )

        slot_opponents: dict[tuple[str, str, int], set[str]] = {}
        changed_matches: list[int] = []
        for _, schedule, _, _ in samples:
            for home, away in schedule:
                slot_opponents.setdefault((home, "H", instance.pot[away]), set()).add(away)
                slot_opponents.setdefault((away, "A", instance.pot[home]), set()).add(home)
            changed_matches.append(len(schedule.symmetric_difference(best_schedule)) // 2)
        distinct = np.array([len(value) for value in slot_opponents.values()])
        realised = np.array([maximum for _, _, maximum, _ in samples])
        _close(
            f"frontier {cap:.2f} median options",
            float(np.median(distinct)),
            float(frontier_row.median_distinct_opponents),
        )
        _close(
            f"frontier {cap:.2f} p10 options",
            float(np.quantile(distinct, 0.10)),
            float(frontier_row.p10_distinct_opponents),
        )
        _close(
            f"frontier {cap:.2f} minimum options",
            float(distinct.min()),
            float(frontier_row.minimum_distinct_opponents),
        )
        _close(
            f"frontier {cap:.2f} mean options",
            float(distinct.mean()),
            float(frontier_row.mean_distinct_opponents),
        )
        _close(
            f"frontier {cap:.2f} changed matches",
            float(np.median(changed_matches)),
            float(frontier_row.median_changed_matches),
        )
        _close(
            f"frontier {cap:.2f} realised maximum",
            float(np.median(realised)),
            float(frontier_row.median_realised_max_xpts),
        )

    baseline_frame = pd.read_csv(results_directory / "probability_baseline.csv")
    _require(len(baseline_frame) == instance.number_of_teams, "probability baseline row count")
    neutral_probabilities = baseline_frame[
        ["neutral_top8", "neutral_playoff", "neutral_out"]
    ].to_numpy()
    _require(
        bool(np.allclose(neutral_probabilities.sum(axis=1), 1.0, atol=1e-12)),
        "probability baseline rows do not sum to one",
    )
    official_probabilities = _load_probabilities(
        results_directory / "official_probabilities.npy", instance.number_of_teams
    )
    best_probabilities = _load_probabilities(
        results_directory / "best_probabilities.npy", instance.number_of_teams
    )
    candidate_probabilities = _load_probabilities(
        results_directory / "probability_screened_probabilities.npy",
        instance.number_of_teams,
    )

    official_tv = total_variation_distance(official_probabilities, neutral_probabilities)
    best_tv = total_variation_distance(best_probabilities, neutral_probabilities)
    candidate_tv = total_variation_distance(candidate_probabilities, neutral_probabilities)
    for label, values, section in (
        ("official", official_tv, headline["official"]),
        ("best", best_tv, headline["best_found"]),
        ("screened candidate", candidate_tv, headline["probability_screened_candidate"]),
    ):
        _close(f"{label} maximum probability TV", float(values.max()), section["max_probability_tv"])
        _close(f"{label} mean probability TV", float(values.mean()), section["mean_probability_tv"])

    random_probability_metrics = pd.read_csv(
        results_directory / "random_probability_metrics.csv"
    )
    _close(
        "random median maximum probability TV",
        float(random_probability_metrics["max_probability_tv"].median()),
        random_headline["median_max_probability_tv"],
    )
    screen = pd.read_csv(results_directory / "fair_pool_probability_screen.csv")
    candidate_headline = headline["probability_screened_candidate"]
    _require(
        len(screen) == int(candidate_headline["coarse_candidates"]),
        "probability screen count differs from headline",
    )
    _require(
        int((screen["max_probability_tv"] <= 0.04).sum())
        == int(candidate_headline["coarse_candidates_at_or_below_4pp"]),
        "probability screen threshold count differs from headline",
    )
    candidate_schedule = frame_to_schedule(
        pd.read_csv(results_directory / "probability_screened_schedule.csv")
    )
    _validate_schedule(instance, candidate_schedule, "probability-screened schedule")
    candidate_maximum, candidate_mean = model.fairness_metrics(candidate_schedule)
    _close(
        "screened candidate maximum xPts effect",
        candidate_maximum,
        candidate_headline["max_abs_xpts_effect"],
    )
    _close(
        "screened candidate mean xPts effect",
        candidate_mean,
        candidate_headline["mean_abs_xpts_effect"],
    )

    team_results = pd.read_csv(results_directory / "team_level_results.csv")
    _require(
        team_results["team"].tolist() == instance.team_list,
        "team-level rows are not in input-team order",
    )
    official_points = model.schedule_points(instance.official_schedule)
    best_points = model.schedule_points(best_schedule)
    checks = {
        "baseline_xpts": model.baseline_array,
        "official_xpts": official_points,
        "official_draw_effect": official_points - model.baseline_array,
        "best_found_xpts": best_points,
        "best_found_draw_effect": best_points - model.baseline_array,
        "neutral_top8": neutral_probabilities[:, 0],
        "neutral_top24": neutral_probabilities[:, :2].sum(axis=1),
        "official_top8": official_probabilities[:, 0],
        "official_top24": official_probabilities[:, :2].sum(axis=1),
        "best_found_top8": best_probabilities[:, 0],
        "best_found_top24": best_probabilities[:, :2].sum(axis=1),
        "official_probability_tv": official_tv,
        "best_found_probability_tv": best_tv,
    }
    for column, expected in checks.items():
        _require(
            bool(np.allclose(team_results[column], expected, atol=1e-9)),
            f"team_level_results.csv: {column} differs from source evidence",
        )

    return {
        "status": "valid",
        "results_directory": str(results_directory),
        "three_season_directed_repeat_rule_enabled": include_three_season_rule,
        "forbidden_directed_fixture_count": len(
            instance.forbidden_directed_fixtures
        ),
        "teams": instance.number_of_teams,
        "matches_per_schedule": len(instance.official_schedule),
        "random_valid_schedules": len(random_samples),
        "fair_schedules": fair_schedule_count,
        "fairness_caps": frontier_caps,
        "official_max_abs_xpts_effect": official_maximum,
        "best_found_max_abs_xpts_effect": best_maximum,
        "official_max_probability_tv": float(official_tv.max()),
        "best_found_max_probability_tv": float(best_tv.max()),
    }
