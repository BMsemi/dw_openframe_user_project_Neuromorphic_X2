"""Regression tests for single-X2 physical integration, no EDA runtime required."""
import collections
import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "openlane/double_wide_openframe_project_wrapper"
sys.path.insert(0, str(CFG))
from x2_merge_pads import load_map, validate_map
from x2_plan import plan, NORTH, WEST
from x2_power_feeds import _parse_ports

class SingleX2Tests(unittest.TestCase):
    def setUp(self):
        self.pairs = load_map()
        self.template = CFG / "pin_template.def"
        self.lef = ROOT / "lef/Neuromorphic_X2_wb.lef"

    def test_base(self):
        cfg = json.loads((CFG / "config.json").read_text())
        self.assertEqual(set(cfg["MACROS"]), {"dw_vccd1_connection", "dw_vssd1_connection", "Neuromorphic_X2_wb"})
        self.assertEqual(set(cfg["MACROS"]["Neuromorphic_X2_wb"]["instances"]), {"mprj.u_wb_slave"})
        self.assertEqual(hashlib.sha256(self.template.read_bytes()).hexdigest(),
                         "23e72272e77045f0396b5ec6edfb9d8721be6f65865efeea7c2a661f00b8a810")
        self.assertEqual(len(_parse_ports(self.template)[2]), 52)
        for name, view in json.loads((CFG / "x2_fixed.json").read_text()).items():
            data = (CFG / "fixed_dont_change" / (name + ".gds")).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), view["sha256"])

    def test_pair_exclusions(self):
        validate_map(self.pairs)
        for invalid in ([18, 18], [55, 21], [19, 63], [18, 29], [19]):
            bad = copy.deepcopy(self.pairs)
            bad["Vcc_read"] = invalid
            with self.assertRaises(ValueError):
                validate_map(bad)

    def routes(self, obstacles):
        return plan(self.lef, self.template, (1350000, 600000), obstacles, self.pairs)

    def test_common_bars_and_taps(self):
        routes = self.routes({})
        cuts = collections.Counter()
        for pin, route in routes.items():
            bar = route["join"]
            self.assertEqual(len(set(bar["entries_nm"])), 2)
            self.assertEqual(len(set(bar["outputs_nm"])), 2)
            north = pin in NORTH
            self.assertEqual(bar["layer"], "met5" if north else "met4")
            if north:
                self.assertGreater(bar["axis_nm"], 4350000)
            else:
                self.assertLess(bar["axis_nm"], 1350000)
            stripes = collections.Counter(p[0 if north else 1] for p in route["taps"])
            self.assertEqual(set(stripes.values()), {6 if north else 2})
            for name, rects in route["shapes"].items():
                if name.startswith('via'):
                    cuts[name] += len(rects)
        self.assertEqual(sum(len(routes[k]["taps"]) for k in NORTH), 144)
        self.assertEqual(sum(len(routes[k]["taps"]) for k in WEST), 64)
        self.assertEqual(cuts, {"via2":44, "via3":1874, "via4":1090})

    def test_blocked_lanes_fail_closed(self):
        with self.assertRaises(ValueError):
            self.routes({"met5":[[0,0,6754630,4766630]]})

if __name__ == "__main__":
    unittest.main()
