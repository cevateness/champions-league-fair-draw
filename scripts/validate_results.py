#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fair_draw.validation import validate_frozen_results  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate the committed schedules, metrics, simulations, and schemas."
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=None,
        help="Evidence directory (default: <root>/results).",
    )
    parser.add_argument(
        "--three-season-rule",
        action="store_true",
        help="Validate against the repeat-rule scenario instance.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = validate_frozen_results(
        args.root,
        results_directory=args.results_dir,
        include_three_season_rule=args.three_season_rule,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
