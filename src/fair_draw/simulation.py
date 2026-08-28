from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .core import DrawInstance, MatchModel, Schedule


@dataclass(frozen=True)
class ProbabilityResult:
    probabilities: np.ndarray
    simulations: int
    seed: int

    @property
    def top8(self) -> np.ndarray:
        return self.probabilities[:, 0]

    @property
    def playoff(self) -> np.ndarray:
        return self.probabilities[:, 1]

    @property
    def out(self) -> np.ndarray:
        return self.probabilities[:, 2]

    @property
    def top24(self) -> np.ndarray:
        return self.probabilities[:, :2].sum(axis=1)


def _schedule_arrays(
    instance: DrawInstance,
    model: MatchModel,
    schedule: Schedule,
):
    edges = sorted(schedule)
    home_index = np.array(
        [instance.team_index[home] for home, _ in edges], dtype=int
    )
    away_index = np.array(
        [instance.team_index[away] for _, away in edges], dtype=int
    )
    lambda_home = np.array([model.goal_lambdas[edge][0] for edge in edges])
    lambda_away = np.array([model.goal_lambdas[edge][1] for edge in edges])

    home_incidence = np.zeros(
        (len(edges), instance.number_of_teams), dtype=np.int8
    )
    away_incidence = np.zeros(
        (len(edges), instance.number_of_teams), dtype=np.int8
    )
    home_incidence[np.arange(len(edges)), home_index] = 1
    away_incidence[np.arange(len(edges)), away_index] = 1

    opponent_matrix = np.zeros(
        (instance.number_of_teams, instance.number_of_teams), dtype=np.int8
    )
    for home, away in edges:
        home_id = instance.team_index[home]
        away_id = instance.team_index[away]
        opponent_matrix[home_id, away_id] = 1
        opponent_matrix[away_id, home_id] = 1

    return (
        edges,
        lambda_home,
        lambda_away,
        home_incidence,
        away_incidence,
        opponent_matrix,
    )


def _stable_rank_descending(keys: list[np.ndarray], number_of_teams: int) -> np.ndarray:
    """Lexicographically rank rows using stable sorts.

    Keys must be ordered from least significant to most significant.
    """

    order = np.tile(np.arange(number_of_teams), (keys[0].shape[0], 1))
    for key in keys:
        values = np.take_along_axis(key, order, axis=1)
        sorting = np.argsort(-values, axis=1, kind="stable")
        order = np.take_along_axis(order, sorting, axis=1)
    return order


def simulate_league_phase(
    instance: DrawInstance,
    model: MatchModel,
    schedule: Schedule,
    *,
    simulations: int,
    seed: int,
    batch_size: int = 4_000,
) -> ProbabilityResult:
    """Simulate the complete 144-match league phase.

    The ranking implements the published sporting tie-breakers available from the
    schedule data: points, goal difference, goals, away goals, wins, away wins,
    and collective opponent performance. Disciplinary points are not modeled.
    Remaining exact ties use pre-draw Elo as a deterministic final key.
    """

    (
        edges,
        lambda_home,
        lambda_away,
        home_incidence,
        away_incidence,
        opponent_matrix,
    ) = _schedule_arrays(instance, model, schedule)

    rng = np.random.default_rng(seed)
    top8_counts = np.zeros(instance.number_of_teams, dtype=np.int64)
    top24_counts = np.zeros(instance.number_of_teams, dtype=np.int64)

    completed = 0
    while completed < simulations:
        batch = min(batch_size, simulations - completed)
        home_goals = rng.poisson(
            lambda_home, size=(batch, len(edges))
        )
        away_goals = rng.poisson(
            lambda_away, size=(batch, len(edges))
        )

        home_win = (home_goals > away_goals).astype(np.int16)
        away_win = (away_goals > home_goals).astype(np.int16)
        draw = (home_goals == away_goals).astype(np.int16)

        points = (3 * home_win + draw) @ home_incidence + (
            3 * away_win + draw
        ) @ away_incidence
        goals_for = home_goals @ home_incidence + away_goals @ away_incidence
        goals_against = away_goals @ home_incidence + home_goals @ away_incidence
        goal_difference = goals_for - goals_against
        away_goals_total = away_goals @ away_incidence
        wins = home_win @ home_incidence + away_win @ away_incidence
        away_wins = away_win @ away_incidence

        opponent_points = points @ opponent_matrix.T
        opponent_goal_difference = goal_difference @ opponent_matrix.T
        opponent_goals = goals_for @ opponent_matrix.T
        elo_key = np.broadcast_to(
            instance.elo_array,
            (batch, instance.number_of_teams),
        )

        order = _stable_rank_descending(
            [
                elo_key,
                opponent_goals,
                opponent_goal_difference,
                opponent_points,
                away_wins,
                wins,
                away_goals_total,
                goals_for,
                goal_difference,
                points,
            ],
            instance.number_of_teams,
        )

        top8_counts += np.bincount(
            order[:, :8].ravel(), minlength=instance.number_of_teams
        )
        top24_counts += np.bincount(
            order[:, :24].ravel(), minlength=instance.number_of_teams
        )
        completed += batch

    probability_top8 = top8_counts / simulations
    probability_top24 = top24_counts / simulations
    probabilities = np.column_stack(
        [
            probability_top8,
            probability_top24 - probability_top8,
            1.0 - probability_top24,
        ]
    )
    return ProbabilityResult(probabilities=probabilities, simulations=simulations, seed=seed)


def total_variation_distance(
    probabilities: np.ndarray,
    baseline_probabilities: np.ndarray,
) -> np.ndarray:
    return 0.5 * np.abs(probabilities - baseline_probabilities).sum(axis=1)
