"""Audit the unedited top-level Magic SPICE before accepting a DW run.

Netgen also checks electrical equivalence. This check additionally requires
the full frame pin list and an exact match between the eleven extracted
analog links and the approved pad map, plus each GPIO control short.
"""
from argparse import ArgumentParser
from collections import Counter
from decimal import Decimal
from pathlib import Path
import json
import re

TOP = "double_wide_openframe_project_wrapper"
CFG = Path(__file__).resolve().parents[1] / "openlane" / TOP


def controls(pairs):
    analog = {n for pair in pairs.values() for n in pair}
    for i in range(63):
        scan_out = i == 57
        settings = {f: False for f in ('slow_sel','vtrip_sel','analog_en','analog_pol',
                                       'analog_sel','holdover','ib_mode_sel')}
        settings.update(dm0=i not in analog and not scan_out,
                        dm1=scan_out, dm2=scan_out, oeb=not scan_out,
                        inp_dis=i in analog or scan_out)
        if not scan_out:
            settings['out'] = False
        for pin, one in settings.items():
            yield (f"gpio_loopback_{'one' if one else 'zero'}[{i}]", f"gpio_{pin}[{i}]")


def groups(links):
    nets = {}
    for pair, count in links.items():
        a, b = pair
        if count != 1 or a == b or a in nets and b in nets[a]:
            raise ValueError("Repeated or circular port short " + str(pair))
        group = nets.get(a, {a}) | nets.get(b, {b})
        for pin in group:
            nets[pin] = group
    return {tuple(sorted(g)) for g in nets.values()}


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
    expected.update(tuple(sorted(e)) for e in controls(pairs))
    if groups(actual) != groups(expected):
        raise ValueError(f"Wrong port groups, missing {groups(expected)-groups(actual)}, extra {groups(actual)-groups(expected)}")
    print(f"PASS Magic SPICE, {len(ports)} frame pins, 11 analog pairs and 818 static GPIO settings")

if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("spice", type=Path)
    args = parser.parse_args()
    template = (CFG / "pin_template.def").read_text()
    pins = re.findall(r"(?m)^\s*-\s+(\S+)\s+\+\s+NET\s", template)
    pairs = json.loads((CFG / "x2_pad_map.json").read_text())
    with args.spice.open() as f:
        audit(f, pins, pairs)
