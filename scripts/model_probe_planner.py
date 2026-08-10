#!/usr/bin/env python3
"""Create a bounded, profile-driven NVIDIA probe plan from JSON evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from dynamic_model_matching import plan_model_probe


def load_object(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain one JSON object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan a safe NVIDIA probe from dynamic evidence")
    parser.add_argument("--model-profile", required=True, type=Path)
    parser.add_argument("--project-profile", required=True, type=Path)
    parser.add_argument("--reasoning-mode", choices=("auto", "on", "off"), default="auto")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        plan = plan_model_probe(load_object(args.model_profile), load_object(args.project_profile), reasoning_mode=args.reasoning_mode)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    else:
        for key in sorted(plan):
            print(f"{key} = {json.dumps(plan[key], ensure_ascii=False) if isinstance(plan[key], (dict, list)) else plan[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
