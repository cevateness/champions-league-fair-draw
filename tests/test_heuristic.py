from __future__ import annotations

import random
from pathlib import Path

import numpy as np

from fair_draw.core import MatchModel, load_instance, validate_schedule
from fair_draw.heuristic import (
    anneal,
    apply_switch,
    edge_groups,
    propose_two_switch,
    update_points_for_switch,
)

ROOT = Path(__file__).resolve().parents[1]


def test_constraint_preserving_switch_produces_valid_schedule() -> None:
    instance = load_instance(ROOT / "data")
    model = MatchModel(instance)
    schedule = instance.official_schedule
    groups = edge_groups(instance, schedule)
    rng = random.Random(20260828)

    move = None
    for block in sorted(groups):
        for _ in range(50):
            move = propose_two_switch(instance, schedule, groups[block], rng)
            if move is not None:
                break
        if move is not None:
            break

    assert move is not None
    candidate = apply_switch(schedule, move)
    validation = validate_schedule(instance, candidate)
    assert validation.valid, validation.issues

    # Incremental and full point calculations agree after the valid move.
    incremental_points = update_points_for_switch(
        instance,
        model,
        model.schedule_points(schedule),
        move,
    )
    assert np.allclose(incremental_points, model.schedule_points(candidate))
    maximum, mean = model.fairness_metrics(candidate)
    assert maximum >= mean >= 0.0


def test_seeded_search_is_deterministic() -> None:
    instance = load_instance(ROOT / "data")
    model = MatchModel(instance)
    first = anneal(
        instance,
        model,
        instance.official_schedule,
        iterations=250,
        seed=20260828,
        trace_every=50,
    )
    second = anneal(
        instance,
        model,
        instance.official_schedule,
        iterations=250,
        seed=20260828,
        trace_every=50,
    )
    assert first.schedule == second.schedule
    assert first.maximum_effect == second.maximum_effect
    assert first.mean_effect == second.mean_effect
    assert first.trace == second.trace
