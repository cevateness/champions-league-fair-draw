#!/usr/bin/env python3
"""Compare the frozen study with the three-season-repeat robustness scenario.

The comparison deliberately consumes only the two headline JSON artifacts.  It
does not recompute either experiment and it never embeds frozen result values in
code.  Probability distortions and qualification probabilities are converted
from proportions to percentage points only when building the report.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "results" / "headline_results.json"
DEFAULT_SCENARIO = (
    ROOT
    / "results"
    / "robustness"
    / "three_season_repeat"
    / "headline_results.json"
)

DECISION_NO_CHANGE = "ROBUST — NO MATERIAL CHANGE"
DECISION_NUMBERS_CHANGED = "ROBUST — NUMBERS CHANGED, CONCLUSION UNCHANGED"
DECISION_MATERIAL = "MATERIAL CHANGE — MEDIUM V4 MUST BE RECONSIDERED"


class ComparisonError(ValueError):
    """Raised when a headline artifact cannot support a valid comparison."""


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    path: tuple[str, ...]
    unit: str
    scale: float = 1.0
    publication_decimals: int = 2


METRIC_SPECS: tuple[FieldSpec, ...] = (
    FieldSpec(
        "official_worst_xpts",
        "Official worst xPts distortion",
        ("official", "max_abs_xpts_effect"),
        "xPts",
    ),
    FieldSpec(
        "random_valid_median_worst_xpts",
        "Random-valid median worst distortion",
        ("random_valid", "median_max_abs_xpts_effect"),
        "xPts",
    ),
    FieldSpec(
        "best_found_worst_xpts",
        "Best-found worst xPts distortion",
        ("best_found", "max_abs_xpts_effect"),
        "xPts",
    ),
    FieldSpec(
        "official_mean_xpts",
        "Official mean xPts distortion",
        ("official", "mean_abs_xpts_effect"),
        "xPts",
    ),
    FieldSpec(
        "best_found_mean_xpts",
        "Best-found mean xPts distortion",
        ("best_found", "mean_abs_xpts_effect"),
        "xPts",
    ),
    FieldSpec(
        "official_worst_outcome_pp",
        "Official worst outcome distortion",
        ("official", "max_probability_tv"),
        "percentage_points",
        scale=100.0,
        publication_decimals=1,
    ),
    FieldSpec(
        "random_valid_median_worst_outcome_pp",
        "Random-valid median worst outcome distortion",
        ("random_valid", "median_max_probability_tv"),
        "percentage_points",
        scale=100.0,
        publication_decimals=1,
    ),
    FieldSpec(
        "best_found_worst_outcome_pp",
        "Best-found worst outcome distortion",
        ("best_found", "max_probability_tv"),
        "percentage_points",
        scale=100.0,
        publication_decimals=1,
    ),
    FieldSpec(
        "official_mean_outcome_pp",
        "Official mean outcome distortion",
        ("official", "mean_probability_tv"),
        "percentage_points",
        scale=100.0,
        publication_decimals=1,
    ),
    FieldSpec(
        "best_found_mean_outcome_pp",
        "Best-found mean outcome distortion",
        ("best_found", "mean_probability_tv"),
        "percentage_points",
        scale=100.0,
        publication_decimals=1,
    ),
    FieldSpec(
        "cap_0_30_median_alternatives",
        "±0.30 median alternatives",
        ("fairness_ceremony", "cap_0_30", "median_distinct_opponents"),
        "opponents_per_slot",
        publication_decimals=0,
    ),
    FieldSpec(
        "cap_0_30_p10_alternatives",
        "±0.30 p10 alternatives",
        ("fairness_ceremony", "cap_0_30", "p10_distinct_opponents"),
        "opponents_per_slot",
        publication_decimals=0,
    ),
    FieldSpec(
        "cap_0_30_minimum_alternatives",
        "±0.30 minimum alternatives",
        ("fairness_ceremony", "cap_0_30", "minimum_distinct_opponents"),
        "opponents_per_slot",
        publication_decimals=0,
    ),
    FieldSpec(
        "cap_0_40_median_alternatives",
        "±0.40 median alternatives",
        ("fairness_ceremony", "cap_0_40", "median_distinct_opponents"),
        "opponents_per_slot",
        publication_decimals=0,
    ),
    FieldSpec(
        "cap_0_40_p10_alternatives",
        "±0.40 p10 alternatives",
        ("fairness_ceremony", "cap_0_40", "p10_distinct_opponents"),
        "opponents_per_slot",
        publication_decimals=0,
    ),
    FieldSpec(
        "cap_0_40_minimum_alternatives",
        "±0.40 minimum alternatives",
        ("fairness_ceremony", "cap_0_40", "minimum_distinct_opponents"),
        "opponents_per_slot",
        publication_decimals=0,
    ),
)


TEAM_SPECS: tuple[FieldSpec, ...] = (
    FieldSpec("baseline_xpts", "Eligible-pool benchmark", ("baseline_xpts",), "xPts"),
    FieldSpec(
        "official_draw_effect",
        "Official draw effect",
        ("official_draw_effect",),
        "xPts",
    ),
    FieldSpec(
        "best_found_draw_effect",
        "Best-found draw effect",
        ("best_found_draw_effect",),
        "xPts",
    ),
    FieldSpec(
        "neutral_top24_pp",
        "Sampled-schedule baseline Top-24 probability",
        ("neutral_top24",),
        "percentage_points",
        scale=100.0,
        publication_decimals=1,
    ),
    FieldSpec(
        "official_top24_pp",
        "Official Top-24 probability",
        ("official_top24",),
        "percentage_points",
        scale=100.0,
        publication_decimals=1,
    ),
    FieldSpec(
        "best_found_top24_pp",
        "Best-found Top-24 probability",
        ("best_found_top24",),
        "percentage_points",
        scale=100.0,
        publication_decimals=1,
    ),
)


TEAM_LABELS = {
    "galatasaray": "Galatasaray",
    "fenerbahce": "Fenerbahçe",
}


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ComparisonError(f"Headline artifact not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ComparisonError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ComparisonError(f"Expected a JSON object in {path}.")
    return payload


def _portable_path(path: Path) -> str:
    """Prefer repository-relative POSIX paths in committed evidence."""

    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _lookup(document: Mapping[str, Any], path: Sequence[str], label: str) -> Any:
    value: Any = document
    traversed: list[str] = []
    for key in path:
        traversed.append(key)
        if not isinstance(value, Mapping) or key not in value:
            dotted = ".".join(traversed)
            raise ComparisonError(f"{label}: missing required field {dotted!r}.")
        value = value[key]
    return value


def _number(document: Mapping[str, Any], path: Sequence[str], label: str) -> float:
    value = _lookup(document, path, label)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ComparisonError(f"{label}: {'.'.join(path)} must be numeric.")
    result = float(value)
    if not math.isfinite(result):
        raise ComparisonError(f"{label}: {'.'.join(path)} must be finite.")
    return result


def _comparison_row(
    baseline: Mapping[str, Any],
    scenario: Mapping[str, Any],
    spec: FieldSpec,
    *,
    label_prefix: str = "headline",
) -> dict[str, Any]:
    baseline_value = _number(baseline, spec.path, f"baseline {label_prefix}") * spec.scale
    scenario_value = _number(scenario, spec.path, f"scenario {label_prefix}") * spec.scale
    baseline_rounded = round(baseline_value, spec.publication_decimals)
    scenario_rounded = round(scenario_value, spec.publication_decimals)
    return {
        "key": spec.key,
        "label": spec.label,
        "unit": spec.unit,
        "baseline": baseline_value,
        "three_season_rule": scenario_value,
        "difference": scenario_value - baseline_value,
        "publication_decimals": spec.publication_decimals,
        "baseline_publication_rounded": baseline_rounded,
        "three_season_rule_publication_rounded": scenario_rounded,
        "publication_rounded_unchanged": baseline_rounded == scenario_rounded,
    }


def _team_rows(
    baseline: Mapping[str, Any],
    scenario: Mapping[str, Any],
    team_key: str,
) -> list[dict[str, Any]]:
    root = ("galatasaray_fenerbahce", team_key)
    baseline_team = _lookup(baseline, root, "baseline headline")
    scenario_team = _lookup(scenario, root, "scenario headline")
    if not isinstance(baseline_team, Mapping) or not isinstance(scenario_team, Mapping):
        raise ComparisonError(f"Team section {team_key!r} must be an object.")
    return [
        _comparison_row(
            baseline_team,
            scenario_team,
            spec,
            label_prefix=TEAM_LABELS[team_key],
        )
        for spec in TEAM_SPECS
    ]


def _percentage_reduction(official: float, best: float, label: str) -> float:
    if official <= 0.0:
        raise ComparisonError(f"{label}: official distortion must be positive.")
    return 100.0 * (official - best) / official


def _reduction_rows(
    baseline: Mapping[str, Any], scenario: Mapping[str, Any]
) -> list[dict[str, Any]]:
    definitions = (
        (
            "worst_xpts",
            "Worst xPts distortion reduction",
            ("official", "max_abs_xpts_effect"),
            ("best_found", "max_abs_xpts_effect"),
        ),
        (
            "mean_xpts",
            "Mean xPts distortion reduction",
            ("official", "mean_abs_xpts_effect"),
            ("best_found", "mean_abs_xpts_effect"),
        ),
        (
            "worst_outcome",
            "Worst outcome distortion reduction",
            ("official", "max_probability_tv"),
            ("best_found", "max_probability_tv"),
        ),
        (
            "mean_outcome",
            "Mean outcome distortion reduction",
            ("official", "mean_probability_tv"),
            ("best_found", "mean_probability_tv"),
        ),
    )
    rows: list[dict[str, Any]] = []
    for key, label, official_path, best_path in definitions:
        baseline_reduction = _percentage_reduction(
            _number(baseline, official_path, "baseline headline"),
            _number(baseline, best_path, "baseline headline"),
            f"baseline {label}",
        )
        scenario_reduction = _percentage_reduction(
            _number(scenario, official_path, "scenario headline"),
            _number(scenario, best_path, "scenario headline"),
            f"scenario {label}",
        )
        rows.append(
            {
                "key": key,
                "label": label,
                "unit": "percent",
                "baseline": baseline_reduction,
                "three_season_rule": scenario_reduction,
                "difference_percentage_points": scenario_reduction - baseline_reduction,
            }
        )
    return rows


def _same_profile(baseline: Mapping[str, Any], scenario: Mapping[str, Any]) -> bool:
    return baseline.get("configuration") == scenario.get("configuration") and (
        _number(baseline, ("scope", "teams"), "baseline headline")
        == _number(scenario, ("scope", "teams"), "scenario headline")
    ) and (
        _number(baseline, ("scope", "matches"), "baseline headline")
        == _number(scenario, ("scope", "matches"), "scenario headline")
    )


def _sign(value: float) -> int:
    return (value > 0.0) - (value < 0.0)


def _warning_rows(
    baseline: Mapping[str, Any],
    scenario: Mapping[str, Any],
    reductions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    reduction_by_key = {row["key"]: row for row in reductions}
    scenario_worst_xpts_reduction = float(
        reduction_by_key["worst_xpts"]["three_season_rule"]
    )
    scenario_worst_probability_reduction = float(
        reduction_by_key["worst_outcome"]["three_season_rule"]
    )
    cap_040_minimum = _number(
        scenario,
        ("fairness_ceremony", "cap_0_40", "minimum_distinct_opponents"),
        "scenario headline",
    )

    baseline_official = _number(
        baseline, ("official", "max_abs_xpts_effect"), "baseline headline"
    )
    scenario_official = _number(
        scenario, ("official", "max_abs_xpts_effect"), "scenario headline"
    )
    baseline_random_median = _number(
        baseline,
        ("random_valid", "median_max_abs_xpts_effect"),
        "baseline headline",
    )
    scenario_random_median = _number(
        scenario,
        ("random_valid", "median_max_abs_xpts_effect"),
        "scenario headline",
    )
    scenario_random_p95 = _number(
        scenario,
        ("random_valid", "p95_max_abs_xpts_effect"),
        "scenario headline",
    )
    official_extreme_opposite = (
        baseline_official <= baseline_random_median
        and scenario_official > scenario_random_p95
    )

    baseline_gs = _number(
        baseline,
        ("galatasaray_fenerbahce", "galatasaray", "official_draw_effect"),
        "baseline headline",
    )
    baseline_fb = _number(
        baseline,
        ("galatasaray_fenerbahce", "fenerbahce", "official_draw_effect"),
        "baseline headline",
    )
    scenario_gs = _number(
        scenario,
        ("galatasaray_fenerbahce", "galatasaray", "official_draw_effect"),
        "scenario headline",
    )
    scenario_fb = _number(
        scenario,
        ("galatasaray_fenerbahce", "fenerbahce", "official_draw_effect"),
        "scenario headline",
    )
    baseline_gap = baseline_fb - baseline_gs
    scenario_gap = scenario_fb - scenario_gs
    team_illustration_reversed = (
        _sign(baseline_gs) != _sign(scenario_gs)
        or _sign(baseline_fb) != _sign(scenario_fb)
        or _sign(baseline_gap) != _sign(scenario_gap)
    )

    baseline_relative_position = _sign(baseline_official - baseline_random_median)
    scenario_relative_position = _sign(scenario_official - scenario_random_median)
    scenario_best_xpts = _number(
        scenario, ("best_found", "max_abs_xpts_effect"), "scenario headline"
    )
    scenario_best_probability = _number(
        scenario, ("best_found", "max_probability_tv"), "scenario headline"
    )
    scenario_official_probability = _number(
        scenario, ("official", "max_probability_tv"), "scenario headline"
    )
    qualitative_change = (
        baseline_relative_position != scenario_relative_position
        or scenario_best_xpts >= scenario_official
        or scenario_best_probability >= scenario_official_probability
    )

    profile_changed = not _same_profile(baseline, scenario)

    warnings: list[dict[str, Any]] = [
        {
            "id": "worst_xpts_reduction_below_70_percent",
            "triggered": scenario_worst_xpts_reduction < 70.0,
            "threshold": 70.0,
            "observed": scenario_worst_xpts_reduction,
            "detail": "Worst-xPts improvement must remain at least 70%.",
        },
        {
            "id": "worst_probability_reduction_below_60_percent",
            "triggered": scenario_worst_probability_reduction < 60.0,
            "threshold": 60.0,
            "observed": scenario_worst_probability_reduction,
            "detail": "Worst-probability improvement must remain at least 60%.",
        },
        {
            "id": "cap_0_40_minimum_below_three",
            "triggered": cap_040_minimum < 3.0,
            "threshold": 3.0,
            "observed": cap_040_minimum,
            "detail": (
                "The ±0.40 region must retain at least three observed alternatives "
                "per slot."
            ),
        },
        {
            "id": "official_draw_extreme_outlier_in_opposite_direction",
            "triggered": official_extreme_opposite,
            "observed": {
                "baseline_official": baseline_official,
                "baseline_random_median": baseline_random_median,
                "scenario_official": scenario_official,
                "scenario_random_p95": scenario_random_p95,
            },
            "detail": (
                "Fires if the baseline official draw was no worse than its random median "
                "but the corrected official draw is worse than the corrected random p95."
            ),
        },
        {
            "id": "galatasaray_fenerbahce_illustration_reversed",
            "triggered": team_illustration_reversed,
            "observed": {
                "baseline_galatasaray_effect": baseline_gs,
                "baseline_fenerbahce_effect": baseline_fb,
                "scenario_galatasaray_effect": scenario_gs,
                "scenario_fenerbahce_effect": scenario_fb,
            },
            "detail": (
                "Fires if either club changes harder/easier sign or their relative "
                "ordering reverses."
            ),
        },
        {
            "id": "corrected_feasible_space_qualitatively_different",
            "triggered": qualitative_change,
            "observed": {
                "baseline_official_minus_random_median": (
                    baseline_official - baseline_random_median
                ),
                "scenario_official_minus_random_median": (
                    scenario_official - scenario_random_median
                ),
                "scenario_best_minus_official_xpts": (
                    scenario_best_xpts - scenario_official
                ),
                "scenario_best_minus_official_probability": (
                    scenario_best_probability - scenario_official_probability
                ),
            },
            "detail": (
                "Fires if the official-vs-random-median ordering flips or the best-found "
                "schedule ceases to improve the official result."
            ),
        },
        {
            "id": "experimental_profile_changed",
            "triggered": profile_changed,
            "observed": {
                "configuration_equal": (
                    baseline.get("configuration") == scenario.get("configuration")
                ),
                "baseline_teams": _number(
                    baseline, ("scope", "teams"), "baseline headline"
                ),
                "scenario_teams": _number(
                    scenario, ("scope", "teams"), "scenario headline"
                ),
                "baseline_matches": _number(
                    baseline, ("scope", "matches"), "baseline headline"
                ),
                "scenario_matches": _number(
                    scenario, ("scope", "matches"), "scenario headline"
                ),
            },
            "detail": (
                "The configuration, team count, and match count must match so the new "
                "constraint is the only scientific change."
            ),
        },
    ]

    substantive_ids = {
        "worst_xpts_reduction_below_70_percent",
        "worst_probability_reduction_below_60_percent",
        "cap_0_40_minimum_below_three",
        "official_draw_extreme_outlier_in_opposite_direction",
        "galatasaray_fenerbahce_illustration_reversed",
        "corrected_feasible_space_qualitatively_different",
    }
    graphics_misleading = any(
        warning["triggered"] and warning["id"] in substantive_ids
        for warning in warnings
    )
    warnings.append(
        {
            "id": "existing_v4_graphics_materially_misleading",
            "triggered": graphics_misleading,
            "detail": (
                "Aggregate qualitative warning. Ordinary publication-rounding changes "
                "alone require regenerated labels but are not classified as material."
            ),
        }
    )
    return warnings


def build_comparison(
    baseline: Mapping[str, Any],
    scenario: Mapping[str, Any],
    *,
    baseline_path: str | None = None,
    scenario_path: str | None = None,
) -> dict[str, Any]:
    """Build a complete, JSON-serialisable comparison report."""

    scenario_rule_enabled = _lookup(
        scenario,
        ("scope", "three_season_directed_repeat_rule_enabled"),
        "scenario headline",
    )
    if scenario_rule_enabled is not True:
        raise ComparisonError(
            "Scenario headline does not confirm that the three-season directed-repeat "
            "rule was enabled."
        )
    baseline_scope = _lookup(baseline, ("scope",), "baseline headline")
    if not isinstance(baseline_scope, Mapping):
        raise ComparisonError("Baseline scope must be an object.")
    baseline_rule_enabled = baseline_scope.get(
        "three_season_directed_repeat_rule_enabled", False
    )
    if baseline_rule_enabled is not False:
        raise ComparisonError(
            "Baseline headline unexpectedly enables the three-season directed-repeat "
            "rule."
        )
    forbidden_count = _number(
        scenario,
        ("scope", "forbidden_directed_fixture_count"),
        "scenario headline",
    )
    if forbidden_count < 0.0 or not forbidden_count.is_integer():
        raise ComparisonError(
            "Scenario forbidden_directed_fixture_count must be a non-negative integer."
        )

    metric_rows = [
        _comparison_row(baseline, scenario, spec) for spec in METRIC_SPECS
    ]
    team_rows = {
        key: {
            "team": label,
            "metrics": _team_rows(baseline, scenario, key),
        }
        for key, label in TEAM_LABELS.items()
    }
    reductions = _reduction_rows(baseline, scenario)
    warnings = _warning_rows(baseline, scenario, reductions)

    rounded_changes = [
        {
            "section": "headline",
            "key": row["key"],
            "label": row["label"],
            "baseline": row["baseline_publication_rounded"],
            "three_season_rule": row["three_season_rule_publication_rounded"],
            "unit": row["unit"],
        }
        for row in metric_rows
        if not row["publication_rounded_unchanged"]
    ]
    for team_key, team_section in team_rows.items():
        rounded_changes.extend(
            {
                "section": team_key,
                "key": row["key"],
                "label": f"{team_section['team']}: {row['label']}",
                "baseline": row["baseline_publication_rounded"],
                "three_season_rule": row["three_season_rule_publication_rounded"],
                "unit": row["unit"],
            }
            for row in team_section["metrics"]
            if not row["publication_rounded_unchanged"]
        )

    fired_warning_ids = [
        warning["id"] for warning in warnings if warning["triggered"]
    ]
    if fired_warning_ids:
        decision = DECISION_MATERIAL
    elif not rounded_changes:
        decision = DECISION_NO_CHANGE
    else:
        decision = DECISION_NUMBERS_CHANGED

    return {
        "artifact_version": "1.0",
        "comparison": "three-season directed-fixture repeat robustness",
        "inputs": {
            "baseline_headline": baseline_path,
            "three_season_rule_headline": scenario_path,
        },
        "scenario_rule": {
            "three_season_directed_repeat_rule_enabled": True,
            "forbidden_directed_fixture_count": int(forbidden_count),
        },
        "metric_comparison": metric_rows,
        "team_comparison": team_rows,
        "reduction_percentages": reductions,
        "warning_triggers": warnings,
        "fired_warning_ids": fired_warning_ids,
        "publication_rounded_unchanged": not rounded_changes,
        "publication_rounded_changes": rounded_changes,
        "decision": decision,
    }


def _format_number(value: float, unit: str, *, difference: bool = False) -> str:
    sign = "+" if difference and value > 0.0 else ""
    if unit == "xPts":
        return f"{sign}{value:.6f}"
    if unit == "percentage_points":
        return f"{sign}{value:.5f} pp"
    if unit == "opponents_per_slot":
        if float(value).is_integer():
            return f"{sign}{int(value)}"
        return f"{sign}{value:.6f}"
    if unit == "percent":
        return f"{sign}{value:.2f}%"
    return f"{sign}{value:.6f}"


def render_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Three-season directed-fixture repeat robustness comparison",
        "",
        "All values are derived from the two headline JSON artifacts. Probability "
        "distortions and Top-24 probabilities are displayed in percentage points.",
        "",
        "## Before/after headline metrics",
        "",
        "| Metric | Existing V4 evidence | + three-season rule | Difference |",
        "|---|---:|---:|---:|",
    ]
    for row in report["metric_comparison"]:
        unit = row["unit"]
        lines.append(
            "| {label} | {baseline} | {scenario} | {difference} |".format(
                label=row["label"],
                baseline=_format_number(row["baseline"], unit),
                scenario=_format_number(row["three_season_rule"], unit),
                difference=_format_number(row["difference"], unit, difference=True),
            )
        )

    lines.extend(["", "## Galatasaray and Fenerbahçe", ""])
    for team_section in report["team_comparison"].values():
        lines.extend(
            [
                f"### {team_section['team']}",
                "",
                "| Metric | Existing V4 evidence | + three-season rule | Difference |",
                "|---|---:|---:|---:|",
            ]
        )
        for row in team_section["metrics"]:
            unit = row["unit"]
            lines.append(
                "| {label} | {baseline} | {scenario} | {difference} |".format(
                    label=row["label"],
                    baseline=_format_number(row["baseline"], unit),
                    scenario=_format_number(row["three_season_rule"], unit),
                    difference=_format_number(row["difference"], unit, difference=True),
                )
            )
        lines.append("")

    lines.extend(
        [
            "## Fairness reductions",
            "",
            "| Reduction | Existing V4 evidence | + three-season rule | Difference |",
            "|---|---:|---:|---:|",
        ]
    )
    for row in report["reduction_percentages"]:
        lines.append(
            "| {label} | {baseline} | {scenario} | {difference} |".format(
                label=row["label"],
                baseline=_format_number(row["baseline"], "percent"),
                scenario=_format_number(row["three_season_rule"], "percent"),
                difference=_format_number(
                    row["difference_percentage_points"],
                    "percentage_points",
                    difference=True,
                ),
            )
        )

    lines.extend(
        [
            "",
            "## Warning-trigger evaluation",
            "",
            "| Trigger | Status | Detail |",
            "|---|---|---|",
        ]
    )
    for warning in report["warning_triggers"]:
        status = "**FIRED**" if warning["triggered"] else "clear"
        lines.append(f"| `{warning['id']}` | {status} | {warning['detail']} |")

    lines.extend(["", "## Publication-rounded changes", ""])
    changes = report["publication_rounded_changes"]
    if changes:
        for change in changes:
            lines.append(
                "- {label}: {baseline} → {scenario} {unit}".format(
                    label=change["label"],
                    baseline=change["baseline"],
                    scenario=change["three_season_rule"],
                    unit=change["unit"],
                )
            )
    else:
        lines.append("- None.")

    lines.extend(
        [
            "",
            "## Decision",
            "",
            f"**{report['decision']}**",
            "",
        ]
    )
    return "\n".join(lines)


def write_outputs(
    report: Mapping[str, Any], output_directory: Path
) -> tuple[Path, Path]:
    output_directory.mkdir(parents=True, exist_ok=True)
    json_path = output_directory / "comparison_to_baseline.json"
    markdown_path = output_directory / "comparison_to_baseline.md"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, markdown_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Compare frozen headline evidence with the three-season-repeat scenario."
        )
    )
    parser.add_argument(
        "--baseline-headline",
        type=Path,
        default=DEFAULT_BASELINE,
        help=f"Frozen headline JSON (default: {DEFAULT_BASELINE})",
    )
    parser.add_argument(
        "--scenario-headline",
        type=Path,
        default=DEFAULT_SCENARIO,
        help=f"Corrected scenario headline JSON (default: {DEFAULT_SCENARIO})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Output directory (default: the scenario headline directory).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    baseline_path = args.baseline_headline.resolve()
    scenario_path = args.scenario_headline.resolve()
    output_directory = (
        args.output_dir.resolve() if args.output_dir else scenario_path.parent
    )
    try:
        baseline = _read_json(baseline_path)
        scenario = _read_json(scenario_path)
        report = build_comparison(
            baseline,
            scenario,
            baseline_path=_portable_path(baseline_path),
            scenario_path=_portable_path(scenario_path),
        )
        json_path, markdown_path = write_outputs(report, output_directory)
    except ComparisonError as exc:
        raise SystemExit(f"comparison failed: {exc}") from exc

    print(report["decision"])
    print(json_path)
    print(markdown_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
