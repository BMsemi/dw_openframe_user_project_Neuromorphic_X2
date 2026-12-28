"""Run with python3 -B verification/test_x2_resistance.py."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estimate_x2_resistance as er
from x2_plan import plan


class ResistanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = json.loads((er.CFG / "x2_pad_map.json").read_text())
        cls.routes = plan(er.LEF, er.TEMPLATE, (1350000, 600000), {}, cls.mapping)
        cls.origin, cls.pins = er.placed_pins(er.LEF, cls.routes)
        cls.frame = er._frame(er.TEMPLATE)

    def mesh(self, pin, access=2500):
        return er.model(pin, self.routes[pin], self.pins[pin], self.frame, access)

    def test_current_split_and_series_resistance(self):
        # Two source paths with 1 and 2 ohms. Both feed the same point load.
        m = er.Mesh()
        a, b, load = ("pad", 1, 0), ("pad", 2, 0), ("met4", 3, 0)
        m.sources = [a, b]
        m.edges = m.taps = [(load, a, 1.), (load, b, 2.)]
        m.loads[load] = 1.
        self.assertEqual(m.report(0)["pad_share_percent"], [66.67, 33.33])
        self.assertEqual(m.report(0)["max_mV_per_mA"], 0.667)
        self.assertEqual(m.report(1)["pad_share_percent"], [60., 40.])
        self.assertEqual(m.report(1)["max_mV_per_mA"], 1.2)
        with self.assertRaises(ValueError):
            m.report(float("nan"))

    def test_placements_and_tap_balance(self):
        shifted = plan(er.LEF, er.TEMPLATE, (1340000, 560000), {}, self.mapping)
        report = er.estimate(shifted)
        self.assertEqual(report["origin_nm"], [1340000, 560000])
        for name, entry in report["pins"].items():
            self.assertAlmostEqual(sum(entry["pad_share_percent"]), 100., delta=.02)
            taps = entry["tap_share_percent_in_plan_order"]
            self.assertEqual(len(taps), len(shifted[name]["taps"]))
            self.assertAlmostEqual(sum(taps), 100., delta=.003)
            self.assertLessEqual(entry["worst_stripe_spread_mV_per_mA"], entry["spread_mV_per_mA"])

    def test_width_transition_at_both_lef_edges(self):
        for name, native, ext in [("Vbias", 1130, 1200), ("Iref", 1300, 1300)]:
            m = self.mesh(name)
            (left, y), (right, _) = self.routes[name]["taps"][:2]
            actual = sum(r for u, v, r in m.edges if u[:2] == v[:2] == ("met3", y))
            expected = er.SHEET["met3"] * (3900000 / native + (right - left - 3900000) / ext)
            self.assertAlmostEqual(actual, expected, places=9)

    def test_frame_overlap_is_a_single_conductor(self):
        for access, overlap in [(0, 280), (2500, 2500)]:
            m = self.mesh("Vcc_read", access)
            key = m.sources[0][:2]
            resistance = sum(r for u, v, r in m.edges if u[:2] == v[:2] == key)
            self.assertAlmostEqual(resistance, er.SHEET["met2"] *
                                   ((6500 - overlap) / 500 + overlap / 640), places=10)

    def test_array_geometry_and_missing_cut(self):
        boxes = self.routes["VCC_SNEAK"]["shapes"]["via4"]
        for _, _, r in er.arrays("via4", boxes):
            self.assertAlmostEqual(r, er.VIA["via4"] / 4)
        with self.assertRaises(ValueError):
            list(er.arrays("via4", boxes[1:]))

    def test_reordering_and_missing_contact(self):
        name = "Vcc_set"
        original = self.mesh(name).report(0.)
        route = copy.deepcopy(self.routes[name])
        for boxes in route["shapes"].values():
            boxes.reverse()
        actual = er.model(name, route, self.pins[name], self.frame).report(0.)
        self.assertEqual(original, actual)
        route["taps"][0][0] += 5
        with self.assertRaisesRegex(ValueError, "missing .* tap"):
            er.model(name, route, self.pins[name], self.frame)


if __name__ == "__main__":
    unittest.main()
