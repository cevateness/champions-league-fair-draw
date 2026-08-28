from __future__ import annotations

import collections
import math
import random
from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np

from .core import DrawInstance, Edge, MatchModel, Schedule


@dataclass(frozen=True)
class TwoSwitch:
    removed_1: Edge
    removed_2: Edge
    added_1: Edge
    added_2: Edge


@dataclass
class SearchResult:
    schedule: Schedule
    points: np.ndarray
    maximum_effect: float
    mean_effect: float
    seed: int
    accepted_moves: int
    trace: list[dict[str, float | int]]


def edge_groups(instance: DrawInstance, schedule: Schedule) -> dict[tuple[int, int], list[Edge]]:
    groups: dict[tuple[int, int], list[Edge]] = collections.defaultdict(list)
    for edge in sorted(schedule):
        groups[(instance.pot[edge[0]], instance.pot[edge[1]])].append(edge)
    return groups


def update_edge_group(
    groups: dict[tuple[int, int], list[Edge]],
    block: tuple[int, int],
    move: TwoSwitch,
) -> None:
    """Update a cached pot-block edge list after accepting a two-switch."""

    edges = groups[block]
    edges.remove(move.removed_1)
    edges.remove(move.removed_2)
    edges.extend((move.added_1, move.added_2))


def _affected_teams_respect_core_constraints(
    instance: DrawInstance,
    schedule: Schedule,
    affected_teams: set[str],
) -> bool:
    for team in affected_teams:
        opponents: list[str] = []
        for home, away in schedule:
            if home == team:
                opponents.append(away)
            elif away == team:
                opponents.append(home)

        if len(opponents) != 8 or len(set(opponents)) != 8:
            return False
        association_counts = collections.Counter(
            instance.country[opponent] for opponent in opponents
        )
        if any(count > 2 for count in association_counts.values()):
            return False
    return True


def _require_no_forbidden_fixtures(
    instance: DrawInstance,
    schedule: Schedule,
    *,
    label: str,
) -> None:
    forbidden = schedule.intersection(instance.forbidden_directed_fixtures)
    if forbidden:
        raise ValueError(
            f"{label} contains forbidden directed fixtures: {sorted(forbidden)}"
        )


def propose_two_switch(
    instance: DrawInstance,
    schedule: Schedule,
    candidate_edges: Sequence[Edge],
    rng: random.Random,
) -> TwoSwitch | None:
    """Propose a directed 2-switch inside one pot-to-pot block.

    (h1 -> a1, h2 -> a2) becomes (h1 -> a2, h2 -> a1).
    Home/away degrees and pot composition are therefore preserved automatically.
    """

    if len(candidate_edges) < 2:
        return None
    edge_1, edge_2 = rng.sample(list(candidate_edges), 2)
    home_1, away_1 = edge_1
    home_2, away_2 = edge_2
    new_1 = (home_1, away_2)
    new_2 = (home_2, away_1)

    if (
        new_1 in instance.forbidden_directed_fixtures
        or new_2 in instance.forbidden_directed_fixtures
    ):
        return None

    if home_1 == away_2 or home_2 == away_1:
        return None
    if instance.country[home_1] == instance.country[away_2]:
        return None
    if instance.country[home_2] == instance.country[away_1]:
        return None

    remaining = set(schedule)
    remaining.remove(edge_1)
    remaining.remove(edge_2)
    if new_1 in remaining or new_2 in remaining or new_1 == new_2:
        return None
    if (away_2, home_1) in remaining or (away_1, home_2) in remaining:
        return None

    candidate_schedule = frozenset(remaining | {new_1, new_2})
    affected = {home_1, away_1, home_2, away_2}
    if not _affected_teams_respect_core_constraints(
        instance, candidate_schedule, affected
    ):
        return None

    return TwoSwitch(edge_1, edge_2, new_1, new_2)


def apply_switch(schedule: Schedule, move: TwoSwitch) -> Schedule:
    updated = set(schedule)
    updated.remove(move.removed_1)
    updated.remove(move.removed_2)
    updated.add(move.added_1)
    updated.add(move.added_2)
    return frozenset(updated)


def update_points_for_switch(
    instance: DrawInstance,
    model: MatchModel,
    points: np.ndarray,
    move: TwoSwitch,
) -> np.ndarray:
    updated = points.copy()
    for edge, sign in (
        (move.removed_1, -1.0),
        (move.removed_2, -1.0),
        (move.added_1, 1.0),
        (move.added_2, 1.0),
    ):
        home, away = edge
        updated[instance.team_index[home]] += sign * model.xpts_home[edge]
        updated[instance.team_index[away]] += sign * model.xpts_away[edge]
    return updated


def points_fairness_metrics(model: MatchModel, points: np.ndarray) -> tuple[float, float]:
    effects = np.abs(points - model.baseline_array)
    return float(effects.max()), float(effects.mean())


def anneal(
    instance: DrawInstance,
    model: MatchModel,
    start_schedule: Schedule,
    *,
    iterations: int,
    seed: int,
    start_temperature: float = 0.22,
    end_temperature: float = 0.00025,
    mean_weight: float = 0.015,
    trace_every: int = 1_000,
) -> SearchResult:
    _require_no_forbidden_fixtures(
        instance, start_schedule, label="Annealing start schedule"
    )
    rng = random.Random(seed)
    schedule = start_schedule
    points = model.schedule_points(schedule)
    current_maximum, current_mean = points_fairness_metrics(model, points)
    current_objective = current_maximum + mean_weight * current_mean

    best_schedule = schedule
    best_points = points.copy()
    best_maximum = current_maximum
    best_mean = current_mean
    accepted_moves = 0
    trace: list[dict[str, float | int]] = [
        {
            "iteration": 0,
            "current_maximum": current_maximum,
            "best_maximum": best_maximum,
            "current_mean": current_mean,
            "best_mean": best_mean,
            "accepted_moves": accepted_moves,
        }
    ]

    block_keys = [
        (home_pot, away_pot)
        for home_pot in range(1, 5)
        for away_pot in range(1, 5)
    ]
    groups = edge_groups(instance, schedule)

    for iteration in range(1, iterations + 1):
        fraction = iteration / max(1, iterations)
        temperature = start_temperature * (
            end_temperature / start_temperature
        ) ** fraction

        block = rng.choice(block_keys)
        move = propose_two_switch(instance, schedule, groups[block], rng)
        if move is None:
            if trace_every and iteration % trace_every == 0:
                trace.append(
                    {
                        "iteration": iteration,
                        "current_maximum": current_maximum,
                        "best_maximum": best_maximum,
                        "current_mean": current_mean,
                        "best_mean": best_mean,
                        "accepted_moves": accepted_moves,
                    }
                )
            continue

        candidate_points = update_points_for_switch(instance, model, points, move)
        candidate_maximum, candidate_mean = points_fairness_metrics(
            model, candidate_points
        )
        candidate_objective = candidate_maximum + mean_weight * candidate_mean
        delta = candidate_objective - current_objective

        if delta <= 0.0 or rng.random() < math.exp(
            -delta / max(temperature, 1e-12)
        ):
            schedule = apply_switch(schedule, move)
            update_edge_group(groups, block, move)
            points = candidate_points
            current_maximum = candidate_maximum
            current_mean = candidate_mean
            current_objective = candidate_objective
            accepted_moves += 1

            if (candidate_maximum, candidate_mean) < (best_maximum, best_mean):
                best_schedule = schedule
                best_points = points.copy()
                best_maximum = candidate_maximum
                best_mean = candidate_mean

        if trace_every and iteration % trace_every == 0:
            trace.append(
                {
                    "iteration": iteration,
                    "current_maximum": current_maximum,
                    "best_maximum": best_maximum,
                    "current_mean": current_mean,
                    "best_mean": best_mean,
                    "accepted_moves": accepted_moves,
                }
            )

    return SearchResult(
        schedule=best_schedule,
        points=best_points,
        maximum_effect=best_maximum,
        mean_effect=best_mean,
        seed=seed,
        accepted_moves=accepted_moves,
        trace=trace,
    )


def multi_start_anneal(
    instance: DrawInstance,
    model: MatchModel,
    start_schedule: Schedule,
    *,
    iterations: int,
    seeds: Sequence[int],
    trace_every: int = 1_000,
) -> tuple[SearchResult, list[SearchResult]]:
    results = [
        anneal(
            instance,
            model,
            start_schedule,
            iterations=iterations,
            seed=seed,
            trace_every=trace_every,
        )
        for seed in seeds
    ]
    best = min(
        results,
        key=lambda result: (result.maximum_effect, result.mean_effect),
    )
    return best, results


def random_valid_move(
    instance: DrawInstance,
    schedule: Schedule,
    rng: random.Random,
    *,
    attempts: int = 100,
    groups: dict[tuple[int, int], list[Edge]] | None = None,
) -> TwoSwitch | None:
    groups = groups or edge_groups(instance, schedule)
    keys = sorted(groups)
    for _ in range(attempts):
        block = rng.choice(keys)
        move = propose_two_switch(instance, schedule, groups[block], rng)
        if move is not None:
            return move
    return None


def random_schedule_chain(
    instance: DrawInstance,
    model: MatchModel,
    start_schedule: Schedule,
    *,
    number_of_samples: int,
    burn_in_accepted_moves: int,
    thinning_accepted_moves: int,
    seed: int,
) -> list[tuple[Schedule, float, float]]:
    _require_no_forbidden_fixtures(
        instance, start_schedule, label="Random-chain start schedule"
    )
    rng = random.Random(seed)
    schedule = start_schedule
    groups = edge_groups(instance, schedule)

    accepted = 0
    while accepted < burn_in_accepted_moves:
        move = random_valid_move(instance, schedule, rng, groups=groups)
        if move is not None:
            schedule = apply_switch(schedule, move)
            block = (
                instance.pot[move.removed_1[0]],
                instance.pot[move.removed_1[1]],
            )
            update_edge_group(groups, block, move)
            accepted += 1

    samples: list[tuple[Schedule, float, float]] = []
    for _ in range(number_of_samples):
        accepted = 0
        while accepted < thinning_accepted_moves:
            move = random_valid_move(instance, schedule, rng, groups=groups)
            if move is not None:
                schedule = apply_switch(schedule, move)
                block = (
                    instance.pot[move.removed_1[0]],
                    instance.pot[move.removed_1[1]],
                )
                update_edge_group(groups, block, move)
                accepted += 1
        maximum, mean = model.fairness_metrics(schedule)
        samples.append((schedule, maximum, mean))
    return samples


def fairness_bounded_chain(
    instance: DrawInstance,
    model: MatchModel,
    start_schedule: Schedule,
    *,
    maximum_effect_cap: float,
    number_of_samples: int,
    burn_in_accepted_moves: int,
    thinning_accepted_moves: int,
    seed: int,
) -> list[tuple[Schedule, float, float]]:
    _require_no_forbidden_fixtures(
        instance, start_schedule, label="Fairness-chain start schedule"
    )
    rng = random.Random(seed)
    schedule = start_schedule
    points = model.schedule_points(schedule)
    groups = edge_groups(instance, schedule)

    start_maximum, _ = points_fairness_metrics(model, points)
    if start_maximum > maximum_effect_cap + 1e-12:
        raise ValueError(
            f"Starting schedule has maximum effect {start_maximum:.4f}, "
            f"above cap {maximum_effect_cap:.4f}."
        )

    accepted = 0
    while accepted < burn_in_accepted_moves:
        move = random_valid_move(instance, schedule, rng, groups=groups)
        if move is None:
            continue
        candidate_points = update_points_for_switch(instance, model, points, move)
        candidate_maximum, _ = points_fairness_metrics(model, candidate_points)
        if candidate_maximum <= maximum_effect_cap + 1e-12:
            schedule = apply_switch(schedule, move)
            block = (
                instance.pot[move.removed_1[0]],
                instance.pot[move.removed_1[1]],
            )
            update_edge_group(groups, block, move)
            points = candidate_points
            accepted += 1

    samples: list[tuple[Schedule, float, float]] = []
    for _ in range(number_of_samples):
        accepted = 0
        while accepted < thinning_accepted_moves:
            move = random_valid_move(instance, schedule, rng, groups=groups)
            if move is None:
                continue
            candidate_points = update_points_for_switch(instance, model, points, move)
            candidate_maximum, candidate_mean = points_fairness_metrics(
                model, candidate_points
            )
            if candidate_maximum <= maximum_effect_cap + 1e-12:
                schedule = apply_switch(schedule, move)
                block = (
                    instance.pot[move.removed_1[0]],
                    instance.pot[move.removed_1[1]],
                )
                update_edge_group(groups, block, move)
                points = candidate_points
                accepted += 1
        maximum, mean = points_fairness_metrics(model, points)
        samples.append((schedule, maximum, mean))
    return samples
