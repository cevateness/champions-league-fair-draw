#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fair_draw.analysis import AnalysisConfig, run_analysis  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the Champions League fair-draw proof-of-concept analysis."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="Repository root (default: inferred from this script).",
    )
    parser.add_argument(
        "--profile",
        choices=("quick", "full"),
        default="quick",
        help=(
            "quick runs a small deterministic smoke study; full uses the settings "
            "documented for the packaged evidence and may take substantial time."
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=(
            "Directory for outputs. By default quick writes to scratch/quick_results "
            "and full writes to scratch/full_results, preserving packaged evidence."
        ),
    )
    parser.add_argument(
        "--seed-offset",
        type=int,
        default=0,
        help="Add this value to every configured seed (default: 0, the frozen study).",
    )
    parser.add_argument(
        "--three-season-rule",
        action="store_true",
        help=(
            "Enable the 2026/27 directed-repeat rule derived from "
            "data/history. It is opt-in so the frozen baseline remains "
            "reproducible."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = AnalysisConfig.quick() if args.profile == "quick" else AnalysisConfig()
    if args.seed_offset:
        config = replace(
            config,
            heuristic_seeds=tuple(
                seed + args.seed_offset for seed in config.heuristic_seeds
            ),
            random_chain_seed_base=config.random_chain_seed_base + args.seed_offset,
            probability_baseline_seed_base=(
                config.probability_baseline_seed_base + args.seed_offset
            ),
            official_probability_seed=(
                config.official_probability_seed + args.seed_offset
            ),
            best_probability_seed=config.best_probability_seed + args.seed_offset,
            probability_screen_seed_base=(
                config.probability_screen_seed_base + args.seed_offset
            ),
            probability_candidate_seed=(
                config.probability_candidate_seed + args.seed_offset
            ),
        )
    output_dir = args.output_dir
    if output_dir is None:
        output_dir = args.root / "scratch" / f"{args.profile}_results"
    results = run_analysis(
        args.root,
        config=config,
        output_directory=output_dir,
        include_three_season_rule=args.three_season_rule,
    )
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
