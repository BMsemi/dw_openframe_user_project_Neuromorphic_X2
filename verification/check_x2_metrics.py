"""Fail a build on residual physical or electrical violations, including those
that the base Classic flow reports only as warnings. Use the final post-STA
state including the preceding post-detailed-route antenna check.
"""
import argparse
import json
from pathlib import Path

REQUIRED = (
    "design__critical_disconnected_pin__count",
    "design__power_grid_violation__count",
    "route__drc_errors",
    "antenna__violating__nets",
    "antenna__violating__pins",
    "timing__hold_vio__count",
    "timing__setup_vio__count",
    "timing__unannotated_net_filtered__count",
    "design__max_slew_violation__count",
    "design__max_cap_violation__count",
    "design__max_fanout_violation__count",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    metrics = json.loads(args.state.read_text())["metrics"]
    failed = False
    for key in REQUIRED:
        value = metrics.get(key)
        print(key, value if value is not None else "MISSING")
        if value != 0:
            failed = True
    if failed:
        print("Review nonzero or missing metrics before accepting the build.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
