from __future__ import annotations

from pathlib import Path

import numpy as np

from fair_draw.core import MatchModel, load_instance, validate_schedule

ROOT = Path(__file__).resolve().parents[1]


def test_official_schedule_is_valid() -> None:
    instance = load_instance(ROOT / "data")
    validation = validate_schedule(instance, instance.official_schedule)
    assert validation.valid, validation.issues
    assert instance.number_of_teams == 36
    assert instance.number_of_matches == 144


def test_validator_rejects_self_match() -> None:
    instance = load_instance(ROOT / "data")
    modified = set(instance.official_schedule)
    removed = next(iter(modified))
    modified.remove(removed)
    modified.add((removed[0], removed[0]))
    validation = validate_schedule(instance, frozenset(modified))
    assert not validation.valid
    assert any("Self-match" in issue for issue in validation.issues)


def test_match_model_is_finite_and_bounded() -> None:
    instance = load_instance(ROOT / "data")
    model = MatchModel(instance)
    effects = model.draw_effects(instance.official_schedule)
    assert effects.shape == (36,)
    assert np.isfinite(effects).all()
    maximum, mean = model.fairness_metrics(instance.official_schedule)
    assert 0.0 < mean <= maximum < 3.0
