from __future__ import annotations

import collections
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Literal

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
    forbidden_directed_fixtures: frozenset[Edge] = field(default_factory=frozenset)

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

        self.forbidden_directed_fixtures = frozenset(
            self.forbidden_directed_fixtures
        )
        malformed_forbidden = [
            edge
            for edge in self.forbidden_directed_fixtures
            if not isinstance(edge, tuple) or len(edge) != 2
        ]
        if malformed_forbidden:
            raise ValueError(
                "Forbidden directed fixtures must be (home_team, away_team) pairs."
            )
        unknown_forbidden = {
            club
            for edge in self.forbidden_directed_fixtures
            for club in edge
            if club not in self.team_index
        }
        if unknown_forbidden:
            raise ValueError(
                "Forbidden directed fixtures contain unknown teams: "
                f"{sorted(unknown_forbidden)}"
            )
        forbidden_self_matches = [
            edge
            for edge in self.forbidden_directed_fixtures
            if edge[0] == edge[1]
        ]
        if forbidden_self_matches:
            raise ValueError(
                "Forbidden directed fixtures contain self-matches: "
                f"{sorted(forbidden_self_matches)}"
            )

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

    def eligible_opponents(
        self,
        team: str,
        opponent_pot: int,
        *,
        venue: Literal["home", "away"] | None = None,
    ) -> list[str]:
        """Return legal pool opponents for one team, pot, and venue.

        ``venue=None`` preserves the venue-neutral sporting pool used before the
        repeat-rule scenario. The eligible-pool benchmark always requests the
        home and away pools separately so a ban is applied only in its direction.
        """

        if venue not in (None, "home", "away"):
            raise ValueError("venue must be 'home', 'away', or None")
        eligible = [
            opponent
            for opponent in self.instance.team_list
            if self.instance.pot[opponent] == opponent_pot
            and opponent != team
            and self.instance.country[opponent] != self.instance.country[team]
        ]
        if venue == "home":
            eligible = [
                opponent
                for opponent in eligible
                if (team, opponent)
                not in self.instance.forbidden_directed_fixtures
            ]
        elif venue == "away":
            eligible = [
                opponent
                for opponent in eligible
                if (opponent, team)
                not in self.instance.forbidden_directed_fixtures
            ]
        return eligible

    def _build_eligible_pool_baseline(self) -> dict[str, float]:
        baseline: dict[str, float] = {}
        for team in self.instance.team_list:
            value = 0.0
            for opponent_pot in range(1, 5):
                eligible_home = self.eligible_opponents(
                    team, opponent_pot, venue="home"
                )
                eligible_away = self.eligible_opponents(
                    team, opponent_pot, venue="away"
                )
                if not eligible_home:
                    raise ValueError(
                        f"No eligible home opponents for {team} in pot "
                        f"{opponent_pot}."
                    )
                if not eligible_away:
                    raise ValueError(
                        f"No eligible away opponents for {team} in pot "
                        f"{opponent_pot}."
                    )
                value += float(
                    np.mean(
                        [
                            self.xpts_home[(team, opponent)]
                            for opponent in eligible_home
                        ]
                    )
                )
                value += float(
                    np.mean(
                        [
                            self.xpts_away[(opponent, team)]
                            for opponent in eligible_away
                        ]
                    )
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
    """Validate the UEFA draw constraints represented by ``instance``."""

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
        if (home, away) in instance.forbidden_directed_fixtures:
            issues.append(
                "Three-season directed-repeat violation: "
                f"{home} home against {away}."
            )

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


def load_historical_directed_fixtures(
    path: str | Path,
    *,
    expected_season: str,
) -> Schedule:
    """Load and validate one season's canonical league-phase fixture matrix."""

    history_path = Path(path)
    frame = pd.read_csv(history_path)
    required = {"season", "home_team", "away_team"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(
            f"{history_path.name} is missing history columns: {sorted(missing)}"
        )
    if frame[list(required)].isna().any().any():
        raise ValueError(f"{history_path.name} contains blank fixture fields.")
    seasons = set(frame["season"].astype(str))
    if seasons != {expected_season}:
        raise ValueError(
            f"{history_path.name} must contain only season {expected_season}; "
            f"found {sorted(seasons)}."
        )
    fixtures = list(
        zip(
            frame["home_team"].astype(str),
            frame["away_team"].astype(str),
        )
    )
    if any(home == away for home, away in fixtures):
        raise ValueError(f"{history_path.name} contains a self-match.")
    if len(fixtures) != len(set(fixtures)):
        raise ValueError(f"{history_path.name} contains duplicate directed fixtures.")
    return frozenset(fixtures)


def derive_forbidden_directed_fixtures(
    directed_2024_25: Iterable[Edge],
    directed_2025_26: Iterable[Edge],
    participating_teams: Iterable[str],
) -> frozenset[Edge]:
    """Intersect two directed histories and restrict them to 2026/27 clubs."""

    participants = set(participating_teams)
    intersection = set(directed_2024_25).intersection(directed_2025_26)
    return frozenset(
        (home, away)
        for home, away in intersection
        if home in participants and away in participants
    )


def load_three_season_forbidden_fixtures(
    history_directory: str | Path,
    participating_teams: Iterable[str],
) -> frozenset[Edge]:
    """Derive 2026/27 directed bans from the two prior league phases."""

    directory = Path(history_directory)
    directed_2024_25 = load_historical_directed_fixtures(
        directory / "ucl_league_phase_2024_25.csv",
        expected_season="2024/25",
    )
    directed_2025_26 = load_historical_directed_fixtures(
        directory / "ucl_league_phase_2025_26.csv",
        expected_season="2025/26",
    )
    return derive_forbidden_directed_fixtures(
        directed_2024_25,
        directed_2025_26,
        participating_teams,
    )


def forbidden_directed_fixtures_to_frame(
    fixtures: Iterable[Edge],
) -> pd.DataFrame:
    """Return the auditable derived-evidence table for the scenario output."""

    rows = [
        {
            "home_team": home,
            "away_team": away,
            "seen_2024_25": True,
            "seen_2025_26": True,
            "reason": (
                "same directed league-phase fixture occurred in both 2024/25 "
                "and 2025/26"
            ),
        }
        for home, away in sorted(fixtures)
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "home_team",
            "away_team",
            "seen_2024_25",
            "seen_2025_26",
            "reason",
        ],
    )


def load_instance(
    data_directory: str | Path,
    *,
    include_three_season_rule: bool = False,
    history_directory: str | Path | None = None,
) -> DrawInstance:
    """Load the 2026/27 instance.

    The repeat-rule scenario is deliberately opt-in so adding history inputs does
    not silently reinterpret the repository's frozen baseline evidence.
    """

    directory = Path(data_directory)
    teams = pd.read_csv(directory / "teams_2026_27.csv")
    schedule_frame = pd.read_csv(directory / "official_schedule_2026_27.csv")
    forbidden: frozenset[Edge] = frozenset()
    if include_three_season_rule:
        history = (
            Path(history_directory)
            if history_directory is not None
            else directory / "history"
        )
        forbidden = load_three_season_forbidden_fixtures(
            history,
            teams["team"].astype(str),
        )
    return DrawInstance(
        teams=teams,
        official_schedule=frame_to_schedule(schedule_frame),
        forbidden_directed_fixtures=forbidden,
    )
