from __future__ import annotations

from pathlib import Path

import numpy as np

from fair_draw.core import MatchModel, load_instance
from fair_draw.simulation import simulate_league_phase, total_variation_distance

ROOT = Path(__file__).resolve().parents[1]


def test_small_probability_simulation_is_well_formed() -> None:
    instance = load_instance(ROOT / "data")
    model = MatchModel(instance)
    result = simulate_league_phase(
        instance,
        model,
        instance.official_schedule,
        simulations=250,
        seed=12345,
        batch_size=250,
    )
    assert result.probabilities.shape == (36, 3)
    assert np.allclose(result.probabilities.sum(axis=1), 1.0)
    assert np.all((result.probabilities >= 0.0) & (result.probabilities <= 1.0))
    assert int(round(result.top8.sum())) == 8
    assert int(round(result.top24.sum())) == 24


def test_total_variation_is_zero_against_itself() -> None:
    probabilities = np.array([[0.2, 0.5, 0.3], [0.1, 0.2, 0.7]])
    assert np.allclose(total_variation_distance(probabilities, probabilities), 0.0)
