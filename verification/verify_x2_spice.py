"""Audit the unedited top-level Magic SPICE before accepting a DW run.

Netgen also checks electrical equivalence. This check additionally requires
the full frame pin list and an exact match between the eleven extracted
zero-ohm port links and the approved analog pair map.
"""
from argparse import ArgumentParser
from collections import Counter
from decimal import Decimal
from pathlib import Path
import json
import re

TOP = "double_wide_openframe_project_wrapper"
CFG = Path(__file__).resolve().parents[1] / "openlane" / TOP


def audit(lines, pins, pairs):
    expected = Counter(tuple(sorted(f"analog_io[{n}]" for n in pair))
                       for pair in pairs.values())
    if len(expected) != 11 or len({p for pair in expected for p in pair}) != 22:
        raise ValueError("The GEN1 analog map must contain 11 disjoint pad pairs")
    actual = Counter()
    ports = []
    inside = header = False
    for line in lines:
        if not inside:
            if line.lower().startswith(".subckt ") and line.split()[1] == TOP:
                inside = header = True
                ports.extend(line.split()[2:])
        elif header and line.startswith("+"):
            ports.extend(line[1:].split())
        else:
            header = False
            if line.lower().startswith(".ends"):
                break
            if line[:1].upper() == "R":
                row = line.split()
                if len(row) != 4 or Decimal(row[3]) != 0:
                    raise ValueError(f"Unexpected top-level resistor {line.strip()}")
                actual[tuple(sorted(row[1:3]))] += 1
    else:
        raise ValueError(f"Incomplete or missing {TOP} in Magic SPICE")
    if len(set(pins)) != 1248 or Counter(ports) != Counter(pins):
        raise ValueError(f"Frame pin mismatch, missing {Counter(pins)-Counter(ports)}, "
                         f"extra {Counter(ports)-Counter(pins)}")
    if actual != expected:
        raise ValueError(f"Wrong shorted ports, missing {expected-actual}, extra {actual-expected}")
    print(f"PASS Magic SPICE, {len(ports)} frame pins, {len(actual)} intended zero-ohm pairs")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("spice", type=Path)
    args = parser.parse_args()
    template = (CFG / "pin_template.def").read_text()
    pins = re.findall(r"(?m)^\s*-\s+(\S+)\s+\+\s+NET\s", template)
    pairs = json.loads((CFG / "x2_pad_map.json").read_text())
    with args.spice.open() as f:
        audit(f, pins, pairs)
