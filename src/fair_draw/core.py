from __future__ import annotations

import collections
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

Edge = tuple[str, str]
Schedule = frozenset[Edge]


@dataclass(frozen=True)
class ModelConfig:
    home_advantage_elo: float = 90.0
    total_expected_goals: float = 2.8
    elo_goal_share_scale: float = 475.0
    maximum_goals: int = 12


@dataclass
class DrawInstance:
    teams: pd.DataFrame
    official_schedule: Schedule

    def __post_init__(self) -> None:
        required_team_columns = {"team", "pot", "country", "elo"}
        missing = required_team_columns.difference(self.teams.columns)
        if missing:
            raise ValueError(f"Missing team columns: {sorted(missing)}")
        if self.teams["team"].duplicated().any():
            raise ValueError("Team names must be unique.")

        self.team_list: list[str] = self.teams["team"].tolist()
        self.team_index: dict[str, int] = {
            team: index for index, team in enumerate(self.team_list)
        }
        self.pot: dict[str, int] = (
            self.teams.set_index("team")["pot"].astype(int).to_dict()
        )
        self.country: dict[str, str] = (
            self.teams.set_index("team")["country"].astype(str).to_dict()
        )
        self.elo: dict[str, float] = (
            self.teams.set_index("team")["elo"].astype(float).to_dict()
        )
        self.elo_array = self.teams["elo"].to_numpy(dtype=float)

        unknown = {
            club
            for edge in self.official_schedule
            for club in edge
            if club not in self.team_index
        }
        if unknown:
            raise ValueError(f"Official schedule contains unknown teams: {sorted(unknown)}")

    @property
    def number_of_teams(self) -> int:
        return len(self.team_list)

    @property
    def number_of_matches(self) -> int:
        return len(self.official_schedule)


class MatchModel:
    """Transparent Elo-to-Poisson model used by the proof of concept.

    The model is intentionally simple. It converts an Elo difference plus a home
    advantage into a share of a fixed expected-goals total, then evaluates match
    outcome probabilities from independent Poisson score distributions.
    """

    def __init__(self, instance: DrawInstance, config: ModelConfig | None = None):
        self.instance = instance
        self.config = config or ModelConfig()
        self.xpts_home: dict[Edge, float] = {}
        self.xpts_away: dict[Edge, float] = {}
        self.goal_lambdas: dict[Edge, tuple[float, float]] = {}
        self._build_pairwise_model()
        self.baseline_xpts = self._build_eligible_pool_baseline()
        self.baseline_array = np.array(
            [self.baseline_xpts[team] for team in self.instance.team_list],
            dtype=float,
        )

    def _poisson_probabilities(self, rate: float) -> np.ndarray:
        probabilities = np.array(
            [
                math.exp(-rate) * rate**goals / math.factorial(goals)
                for goals in range(self.config.maximum_goals + 1)
            ],
            dtype=float,
        )
        probabilities[-1] += 1.0 - probabilities.sum()
        return probabilities

    def _build_pairwise_model(self) -> None:
        for home in self.instance.team_list:
            for away in self.instance.team_list:
                if home == away:
                    continue
                adjusted_difference = (
                    self.instance.elo[home]
                    - self.instance.elo[away]
                    + self.config.home_advantage_elo
                )
                home_share = 1.0 / (
                    1.0
                    + 10.0
                    ** (-adjusted_difference / self.config.elo_goal_share_scale)
                )
                lambda_home = self.config.total_expected_goals * home_share
                lambda_away = self.config.total_expected_goals * (1.0 - home_share)

                home_probabilities = self._poisson_probabilities(lambda_home)
                away_probabilities = self._poisson_probabilities(lambda_away)
                score_matrix = np.outer(home_probabilities, away_probabilities)

                probability_home_win = float(np.tril(score_matrix, -1).sum())
                probability_draw = float(np.trace(score_matrix))
                probability_away_win = float(np.triu(score_matrix, 1).sum())

                edge = (home, away)
                self.xpts_home[edge] = 3.0 * probability_home_win + probability_draw
                self.xpts_away[edge] = 3.0 * probability_away_win + probability_draw
                self.goal_lambdas[edge] = (float(lambda_home), float(lambda_away))

    def eligible_opponents(self, team: str, opponent_pot: int) -> list[str]:
        return [
            opponent
            for opponent in self.instance.team_list
            if self.instance.pot[opponent] == opponent_pot
            and opponent != team
            and self.instance.country[opponent] != self.instance.country[team]
        ]

    def _build_eligible_pool_baseline(self) -> dict[str, float]:
        baseline: dict[str, float] = {}
        for team in self.instance.team_list:
            value = 0.0
            for opponent_pot in range(1, 5):
                eligible = self.eligible_opponents(team, opponent_pot)
                if not eligible:
                    raise ValueError(
                        f"No eligible opponents for {team} in pot {opponent_pot}."
                    )
                value += float(
                    np.mean([self.xpts_home[(team, opponent)] for opponent in eligible])
                )
                value += float(
                    np.mean([self.xpts_away[(opponent, team)] for opponent in eligible])
                )
            baseline[team] = value
        return baseline

    def schedule_points(self, schedule: Schedule) -> np.ndarray:
        points = np.zeros(self.instance.number_of_teams, dtype=float)
        for home, away in sorted(schedule):
            points[self.instance.team_index[home]] += self.xpts_home[(home, away)]
            points[self.instance.team_index[away]] += self.xpts_away[(home, away)]
        return points

    def draw_effects(self, schedule: Schedule) -> np.ndarray:
        return self.schedule_points(schedule) - self.baseline_array

    def fairness_metrics(self, schedule: Schedule) -> tuple[float, float]:
        absolute_effects = np.abs(self.draw_effects(schedule))
        return float(absolute_effects.max()), float(absolute_effects.mean())


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    issues: tuple[str, ...]


def validate_schedule(instance: DrawInstance, schedule: Schedule) -> ValidationResult:
    """Validate the core UEFA draw constraints represented in this repository.

    The 2026/27 administrative rule preventing the same directed fixture in three
    consecutive seasons is not modeled because the repository does not include the
    prior two seasons' complete directed-fixture history. The article and methods
    notes disclose this scope explicitly.
    """

    issues: list[str] = []
    expected_matches = instance.number_of_teams * 8 // 2
    if len(schedule) != expected_matches:
        issues.append(
            f"Expected {expected_matches} fixtures, found {len(schedule)}."
        )

    for home, away in schedule:
        unknown = [team for team in (home, away) if team not in instance.team_index]
        if unknown:
            issues.append(f"Unknown team in fixture {home}–{away}: {unknown}.")
            continue
        if home == away:
            issues.append(f"Self-match: {home}.")
        if instance.country[home] == instance.country[away]:
            issues.append(f"Same-association match: {home}–{away}.")
        if (away, home) in schedule:
            issues.append(f"Reverse duplicate: {home}–{away}.")

    for team in instance.team_list:
        home_opponents = [
            away
            for home, away in schedule
            if home == team and away in instance.team_index
        ]
        away_opponents = [
            home
            for home, away in schedule
            if away == team and home in instance.team_index
        ]

        if len(home_opponents) != 4 or len(away_opponents) != 4:
            issues.append(
                f"Degree error for {team}: {len(home_opponents)} home and "
                f"{len(away_opponents)} away."
            )

        home_pots = collections.Counter(instance.pot[opponent] for opponent in home_opponents)
        away_pots = collections.Counter(instance.pot[opponent] for opponent in away_opponents)
        if any(home_pots[pot] != 1 for pot in range(1, 5)):
            issues.append(f"Home-pot composition error for {team}: {dict(home_pots)}.")
        if any(away_pots[pot] != 1 for pot in range(1, 5)):
            issues.append(f"Away-pot composition error for {team}: {dict(away_pots)}.")

        opponents = home_opponents + away_opponents
        if len(set(opponents)) != 8:
            issues.append(f"Repeated opponent for {team}.")

        association_counts = collections.Counter(
            instance.country[opponent] for opponent in opponents
        )
        if any(count > 2 for count in association_counts.values()):
            issues.append(
                f"Association cap exceeded for {team}: {dict(association_counts)}."
            )

    return ValidationResult(valid=not issues, issues=tuple(issues))


def schedule_to_frame(instance: DrawInstance, schedule: Schedule) -> pd.DataFrame:
    frame = pd.DataFrame(sorted(schedule), columns=["home_team", "away_team"])
    frame["home_pot"] = frame["home_team"].map(instance.pot)
    frame["away_pot"] = frame["away_team"].map(instance.pot)
    return frame


def frame_to_schedule(frame: pd.DataFrame) -> Schedule:
    required = {"home_team", "away_team"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Missing schedule columns: {sorted(missing)}")
    return frozenset(zip(frame["home_team"], frame["away_team"]))


def load_instance(data_directory: str | Path) -> DrawInstance:
    directory = Path(data_directory)
    teams = pd.read_csv(directory / "teams_2026_27.csv")
    schedule_frame = pd.read_csv(directory / "official_schedule_2026_27.csv")
    return DrawInstance(teams=teams, official_schedule=frame_to_schedule(schedule_frame))
