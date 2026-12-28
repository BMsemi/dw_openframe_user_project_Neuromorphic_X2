"""Quantify stripe voltage variation with one active level and with all levels.

Maintain both GPIOs and all distribution metal. Open the taps on every
other level in the model only. Sweep every available single level.
"""
import argparse
import csv
import json
from pathlib import Path
import estimate_x2_resistance as rc


def compare(routes):
    _, pins = rc.placed_pins(rc.LEF, routes)
    frame = rc._frame(rc.TEMPLATE)
    key = "worst_stripe_spread_mV_per_mA"
    for name, route in routes.items():
        axis = 1 if name in rc.NORTH else 0
        coords = [point[axis] for point in route["taps"]]
        levels = sorted(set(coords))
        assert len(levels) == (6 if axis else 2)
        network = rc.model(name, route, pins[name], frame)
        all_report = network.report(0)
        full = all_report[key]
        single_drops = []
        cases = []
        for level in levels:
            test = rc.model(name, route, pins[name], frame)
            chosen = []
            for pos, branch in zip(coords, test.taps):
                if pos == level:
                    chosen.append(branch)
                else:
                    test.edges.remove(branch)
            assert len(chosen) == len(pins[name][1])
            test.taps = chosen
            value = test.report(0)
            cases.append(value[key])
            single_drops.append(value["max_mV_per_mA"])
        entry = cases[-1] if axis else cases[0]
        yield [name, "vertical" if axis else "horizontal", len(levels), entry,
               min(cases), full, round(100*(1-full/entry), 1), round(100*(1-full/min(cases)), 1),
               single_drops[-1 if axis else 0], min(single_drops), all_report["max_mV_per_mA"]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = list(compare(json.loads(args.plan.read_bytes())))
    with args.output.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["signal", "stripe_direction", "taps_per_stripe",
                    "north_or_west_only_mV_per_mA", "best_single_level_mV_per_mA",
                    "all_levels_mV_per_mA", "reduction_vs_near_edge_percent",
                    "reduction_vs_best_level_percent", "near_edge_peak_drop_mV_per_mA",
                    "best_single_peak_drop_mV_per_mA", "all_levels_peak_drop_mV_per_mA"])
        w.writerows(rows)
