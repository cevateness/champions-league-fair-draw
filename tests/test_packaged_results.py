from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from fair_draw.core import frame_to_schedule, load_instance, validate_schedule
from fair_draw.validation import validate_frozen_results

ROOT = Path(__file__).resolve().parents[1]


def test_packaged_best_schedule_and_headline_results() -> None:
    instance = load_instance(ROOT / "data")
    best_frame = pd.read_csv(ROOT / "results" / "best_schedule_found.csv")
    best_schedule = frame_to_schedule(best_frame)
    validation = validate_schedule(instance, best_schedule)
    assert validation.valid, validation.issues

    headline = json.loads((ROOT / "results" / "headline_results.json").read_text())
    assert headline["best_found"]["global_optimality_certified"] is False
    assert headline["best_found"]["max_abs_xpts_effect"] < 0.15
    assert headline["official"]["max_abs_xpts_effect"] > 1.0
    assert headline["best_found"]["max_probability_tv"] < 0.03


def test_frozen_evidence_is_internally_consistent() -> None:
    report = validate_frozen_results(ROOT)
    assert report["status"] == "valid"
    assert report["random_valid_schedules"] == 500
    assert report["fair_schedules"] == 1050
