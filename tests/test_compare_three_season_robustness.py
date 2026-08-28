from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.compare_three_season_robustness import (
    DECISION_MATERIAL,
    DECISION_NO_CHANGE,
    DECISION_NUMBERS_CHANGED,
    build_comparison,
    write_outputs,
)



def _headlines() -> tuple[dict, dict]:
    baseline = json.loads(
        (ROOT / "results" / "headline_results.json").read_text(encoding="utf-8")
    )
    scenario = copy.deepcopy(baseline)
    scenario["scope"]["three_season_directed_repeat_rule_enabled"] = True
    scenario["scope"]["forbidden_directed_fixture_count"] = 1
    return baseline, scenario


def test_identical_publication_values_are_no_material_change(tmp_path: Path) -> None:
    baseline, scenario = _headlines()
    # Prove that the output is derived from the input rather than a task-number table.
    baseline["official"]["max_abs_xpts_effect"] = 0.9
    scenario["official"]["max_abs_xpts_effect"] = 0.9

    report = build_comparison(baseline, scenario)

    assert report["decision"] == DECISION_NO_CHANGE
    assert report["fired_warning_ids"] == []
    official_row = next(
        row
        for row in report["metric_comparison"]
        if row["key"] == "official_worst_xpts"
    )
    assert official_row["baseline"] == 0.9
    assert official_row["three_season_rule"] == 0.9

    json_path, markdown_path = write_outputs(report, tmp_path)
    assert json.loads(json_path.read_text(encoding="utf-8"))["decision"] == (
        DECISION_NO_CHANGE
    )
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "| Official worst xPts distortion | 0.900000 | 0.900000 | 0.000000 |" in markdown
    assert f"**{DECISION_NO_CHANGE}**" in markdown


def test_rounded_headline_change_keeps_conclusion_when_no_warning_fires() -> None:
    baseline, scenario = _headlines()
    scenario["best_found"]["max_abs_xpts_effect"] = 0.133

    report = build_comparison(baseline, scenario)

    assert report["decision"] == DECISION_NUMBERS_CHANGED
    assert report["fired_warning_ids"] == []
    assert any(
        change["key"] == "best_found_worst_xpts"
        for change in report["publication_rounded_changes"]
    )


def test_explicit_reduction_warning_makes_decision_material() -> None:
    baseline, scenario = _headlines()
    scenario["best_found"]["max_abs_xpts_effect"] = 0.4

    report = build_comparison(baseline, scenario)

    assert report["decision"] == DECISION_MATERIAL
    assert "worst_xpts_reduction_below_70_percent" in report["fired_warning_ids"]
    assert "existing_v4_graphics_materially_misleading" in report["fired_warning_ids"]


def test_team_direction_reversal_is_material() -> None:
    baseline, scenario = _headlines()
    scenario["galatasaray_fenerbahce"]["galatasaray"][
        "official_draw_effect"
    ] = 0.1

    report = build_comparison(baseline, scenario)

    assert report["decision"] == DECISION_MATERIAL
    assert "galatasaray_fenerbahce_illustration_reversed" in report[
        "fired_warning_ids"
    ]
