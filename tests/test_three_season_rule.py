from __future__ import annotations

import itertools
from collections import Counter
from pathlib import Path

import pandas as pd

from fair_draw.core import (
    DrawInstance,
    MatchModel,
    derive_forbidden_directed_fixtures,
    load_historical_directed_fixtures,
    load_instance,
    load_three_season_forbidden_fixtures,
    validate_schedule,
)
from fair_draw.heuristic import (
    anneal,
    edge_groups,
    fairness_bounded_chain,
    propose_two_switch,
    random_schedule_chain,
)

ROOT = Path(__file__).resolve().parents[1]


class _FixedSample:
    def __init__(self, edges):
        self.edges = list(edges)

    def sample(self, population, number):
        assert number == 2
        assert all(edge in population for edge in self.edges)
        return self.edges


def _write_history(path: Path, season: str, fixtures: list[tuple[str, str]]) -> None:
    pd.DataFrame(
        [
            {"season": season, "home_team": home, "away_team": away}
            for home, away in fixtures
        ]
    ).to_csv(path, index=False)


def test_historical_intersection_forbids_pair_seen_in_both_seasons() -> None:
    forbidden = derive_forbidden_directed_fixtures(
        {("A", "B"), ("C", "D")},
        {("A", "B"), ("C", "A")},
        {"A", "B", "C", "D"},
    )
    assert ("A", "B") in forbidden


def test_one_season_only_occurrence_remains_allowed() -> None:
    forbidden = derive_forbidden_directed_fixtures(
        {("A", "B"), ("C", "D")},
        {("A", "B")},
        {"A", "B", "C", "D"},
    )
    assert ("C", "D") not in forbidden


def test_reverse_direction_is_not_implicitly_forbidden() -> None:
    forbidden = derive_forbidden_directed_fixtures(
        {("A", "B")},
        {("A", "B")},
        {"A", "B"},
    )
    assert ("A", "B") in forbidden
    assert ("B", "A") not in forbidden


def test_history_loader_restricts_intersection_to_participants(
    tmp_path: Path,
) -> None:
    history = tmp_path / "history"
    history.mkdir()
    _write_history(
        history / "ucl_league_phase_2024_25.csv",
        "2024/25",
        [("A", "B"), ("B", "A"), ("C", "D"), ("X", "Y")],
    )
    _write_history(
        history / "ucl_league_phase_2025_26.csv",
        "2025/26",
        [("A", "B"), ("C", "A"), ("X", "Y")],
    )

    forbidden = load_three_season_forbidden_fixtures(
        history, {"A", "B", "C", "D"}
    )

    assert forbidden == frozenset({("A", "B")})
    assert ("C", "D") not in forbidden  # Appeared in only one season.
    assert ("B", "A") not in forbidden  # Direction is not inferred.
    assert ("X", "Y") not in forbidden  # Not a 2026/27 participant pair.


def test_packaged_history_is_complete_and_derives_expected_bans() -> None:
    for season, filename in (
        ("2024/25", "ucl_league_phase_2024_25.csv"),
        ("2025/26", "ucl_league_phase_2025_26.csv"),
    ):
        frame = pd.read_csv(ROOT / "data" / "history" / filename)
        fixtures = list(zip(frame["home_team"], frame["away_team"]))
        clubs = set(frame["home_team"]).union(frame["away_team"])
        home_counts = frame["home_team"].value_counts().to_dict()
        away_counts = frame["away_team"].value_counts().to_dict()

        assert set(frame["season"].astype(str)) == {season}
        assert len(frame) == len(set(fixtures)) == 144
        assert len(clubs) == 36
        assert all(home_counts.get(club) == 4 for club in clubs)
        assert all(away_counts.get(club) == 4 for club in clubs)
        assert len({frozenset(fixture) for fixture in fixtures}) == 144

    corrected = load_instance(ROOT / "data", include_three_season_rule=True)
    assert corrected.forbidden_directed_fixtures == frozenset(
        {("Inter", "Arsenal"), ("Liverpool", "Real Madrid")}
    )
    assert validate_schedule(corrected, corrected.official_schedule).valid


def test_load_instance_requires_explicit_repeat_rule_opt_in(tmp_path: Path) -> None:
    data = tmp_path / "data"
    history = data / "history"
    history.mkdir(parents=True)
    pd.DataFrame(
        [
            {"team": "A", "pot": 1, "country": "AAA", "elo": 1600},
            {"team": "B", "pot": 1, "country": "BBB", "elo": 1600},
        ]
    ).to_csv(data / "teams_2026_27.csv", index=False)
    pd.DataFrame(
        [{"home_team": "B", "away_team": "A"}]
    ).to_csv(data / "official_schedule_2026_27.csv", index=False)
    _write_history(
        history / "ucl_league_phase_2024_25.csv",
        "2024/25",
        [("A", "B")],
    )
    _write_history(
        history / "ucl_league_phase_2025_26.csv",
        "2025/26",
        [("A", "B")],
    )

    baseline = load_instance(data)
    corrected = load_instance(data, include_three_season_rule=True)

    assert baseline.forbidden_directed_fixtures == frozenset()
    assert corrected.forbidden_directed_fixtures == frozenset({("A", "B")})


def test_packaged_history_is_complete_and_official_schedule_obeys_rule() -> None:
    history = ROOT / "data" / "history"
    for filename, season in (
        ("ucl_league_phase_2024_25.csv", "2024/25"),
        ("ucl_league_phase_2025_26.csv", "2025/26"),
    ):
        fixtures = load_historical_directed_fixtures(
            history / filename,
            expected_season=season,
        )
        home_counts = Counter(home for home, _ in fixtures)
        away_counts = Counter(away for _, away in fixtures)
        clubs = set(home_counts).union(away_counts)
        assert len(fixtures) == 144
        assert len(clubs) == 36
        assert all(home_counts[club] == 4 for club in clubs)
        assert all(away_counts[club] == 4 for club in clubs)

    instance = load_instance(ROOT / "data", include_three_season_rule=True)
    assert len(instance.forbidden_directed_fixtures) == 2
    validation = validate_schedule(instance, instance.official_schedule)
    assert validation.valid, validation.issues


def test_validator_rejects_forbidden_directed_fixture_only() -> None:
    baseline = load_instance(ROOT / "data")
    forbidden = next(iter(baseline.official_schedule))
    instance = DrawInstance(
        teams=baseline.teams,
        official_schedule=baseline.official_schedule,
        forbidden_directed_fixtures=frozenset({forbidden}),
    )

    result = validate_schedule(instance, instance.official_schedule)

    assert not result.valid
    assert any(
        "Three-season directed-repeat violation" in issue
        for issue in result.issues
    )
    reverse_only = DrawInstance(
        teams=baseline.teams,
        official_schedule=baseline.official_schedule,
        forbidden_directed_fixtures=frozenset({forbidden[::-1]}),
    )
    assert validate_schedule(
        reverse_only, reverse_only.official_schedule
    ).valid


def test_two_switch_rejects_a_new_forbidden_directed_fixture() -> None:
    baseline = load_instance(ROOT / "data")
    valid_pair = None
    valid_move = None
    for edges in edge_groups(baseline, baseline.official_schedule).values():
        for pair in itertools.combinations(edges, 2):
            move = propose_two_switch(
                baseline,
                baseline.official_schedule,
                pair,
                _FixedSample(pair),
            )
            if move is not None:
                valid_pair = pair
                valid_move = move
                break
        if valid_move is not None:
            break

    assert valid_pair is not None
    assert valid_move is not None
    constrained = DrawInstance(
        teams=baseline.teams,
        official_schedule=baseline.official_schedule,
        forbidden_directed_fixtures=frozenset({valid_move.added_1}),
    )

    rejected = propose_two_switch(
        constrained,
        constrained.official_schedule,
        valid_pair,
        _FixedSample(valid_pair),
    )

    assert rejected is None


def test_eligible_pool_excludes_only_the_forbidden_venue_direction() -> None:
    baseline = load_instance(ROOT / "data")
    forbidden = ("Paris", "Bayern München")
    instance = DrawInstance(
        teams=baseline.teams,
        official_schedule=baseline.official_schedule,
        forbidden_directed_fixtures=frozenset({forbidden}),
    )
    model = MatchModel(instance)

    assert "Bayern München" not in model.eligible_opponents(
        "Paris", 1, venue="home"
    )
    assert "Bayern München" in model.eligible_opponents(
        "Paris", 1, venue="away"
    )
    assert "Paris" not in model.eligible_opponents(
        "Bayern München", 1, venue="away"
    )
    assert "Paris" in model.eligible_opponents(
        "Bayern München", 1, venue="home"
    )


def test_search_and_sampling_stay_inside_corrected_feasible_space() -> None:
    baseline = load_instance(ROOT / "data")
    forbidden = next(
        (home, away)
        for home in baseline.team_list
        for away in baseline.team_list
        if home != away
        and baseline.country[home] != baseline.country[away]
        and (home, away) not in baseline.official_schedule
        and (away, home) not in baseline.official_schedule
    )
    instance = DrawInstance(
        teams=baseline.teams,
        official_schedule=baseline.official_schedule,
        forbidden_directed_fixtures=frozenset({forbidden}),
    )
    model = MatchModel(instance)

    search = anneal(
        instance,
        model,
        instance.official_schedule,
        iterations=100,
        seed=91,
        trace_every=0,
    )
    random_samples = random_schedule_chain(
        instance,
        model,
        instance.official_schedule,
        number_of_samples=2,
        burn_in_accepted_moves=2,
        thinning_accepted_moves=1,
        seed=92,
    )
    bounded_samples = fairness_bounded_chain(
        instance,
        model,
        instance.official_schedule,
        maximum_effect_cap=3.0,
        number_of_samples=2,
        burn_in_accepted_moves=2,
        thinning_accepted_moves=1,
        seed=93,
    )

    assert forbidden not in search.schedule
    assert all(forbidden not in sample[0] for sample in random_samples)
    assert all(forbidden not in sample[0] for sample in bounded_samples)
