"""Exercise the separate well label and rail assignment checks."""
import unittest
from klayout import db
from verify_x2_connections import check_well_terminals


class WellAssignments(unittest.TestCase):
    def setUp(self):
        self.layout = db.Layout()
        self.cell = self.layout.create_cell("unit")
        self.placed = {"m": ("unit", db.Trans())}
        self.nets = {"vccd1": [("m", "VPB"), ("m", "VPWR")],
                     "vssd1": [("m", "VNB"), ("m", "VGND")]}
        for layer, text in ((5, "VPB"), (59, "VNB")):
            self.cell.shapes(self.layout.layer(64, layer)).insert(db.Text(text, 0, 0))

    def audit(self):
        return check_well_terminals(self.layout, self.placed, self.nets)

    def test_separate_body_and_metal(self):
        self.assertEqual([r["terminal"] for r in self.audit()], ["VPB", "VNB"])

    def test_rail_swap(self):
        self.nets["vccd1"][0], self.nets["vssd1"][0] = ("m", "VNB"), ("m", "VPB")
        with self.assertRaisesRegex(ValueError, "body or rail"):
            self.audit()

    def test_missing_metal(self):
        self.nets["vssd1"].pop()
        with self.assertRaisesRegex(ValueError, "body or rail"):
            self.audit()

    def test_missing_label(self):
        self.cell.shapes(self.layout.layer(64, 5)).clear()
        with self.assertRaisesRegex(ValueError, "GDS body label"):
            self.audit()


if __name__ == "__main__":
    unittest.main()
