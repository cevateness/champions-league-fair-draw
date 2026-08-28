#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fair_draw.core import MatchModel, load_instance, validate_schedule  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate packaged draw inputs.")
    parser.add_argument("--root", type=Path, default=ROOT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    instance = load_instance(args.root / "data")
    validation = validate_schedule(instance, instance.official_schedule)
    if not validation.valid:
        raise SystemExit("\n".join(validation.issues))

    model = MatchModel(instance)
    official_maximum, official_mean = model.fairness_metrics(instance.official_schedule)
    output = {
        "status": "valid",
        "teams": instance.number_of_teams,
        "matches": instance.number_of_matches,
        "official_max_abs_xpts_effect": official_maximum,
        "official_mean_abs_xpts_effect": official_mean,
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
