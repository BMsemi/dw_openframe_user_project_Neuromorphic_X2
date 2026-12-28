"""Read the 52 supply contacts from the unmodified DW template (nm)."""
import re
from pathlib import Path

SUPPLIES = {
    "vddio", "vssio", "vccd", "vssd", "vdda", "vssa", "vccd1", "vssd1",
    "vccd2", "vssd2", "vdda1", "vssa1", "vdda2", "vssa2",
}


def _parse_ports(template_path):
    text = Path(template_path).read_text()
    if not re.search(r"UNITS\s+DISTANCE\s+MICRONS\s+1000\s*;", text):
        raise ValueError("DW frame must use 1000 DBU/um")
    die = re.search(r"DIEAREA\s*\(\s*0\s+0\s*\)\s*\(\s*(\d+)\s+(\d+)\s*\)", text)
    if not die:
        raise ValueError("Expected zero-origin DW die")
    dx, dy = map(int, die.groups())
    ports = []
    for name, desc in re.findall(r"(?m)^\s*-\s+(\S+)\s+\+\s+NET\s+([^;]+);", text):
        if name not in SUPPLIES:
            continue
        for match in re.finditer(
                r"\+\s+LAYER\s+met3\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)"
                r"\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*\+\s+(?:PLACED|FIXED)"
                r"\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+N\b", desc):
            a, b, c, d, x, y = map(int, match.groups())
            box = [a+x, b+y, c+x, d+y]
            l, bot, r, top = box
            sides = [s for s, hit in zip("WESN",
                     (l <= 0 < r, l < dx <= r, bot <= 0 < top, bot < dy <= top)) if hit]
            if len(sides) != 1:
                raise ValueError(f"Invalid power window {name} {box}")
            ports.append((name, sides[0], box))
    if len(ports) != 52 or {p[0] for p in ports} != SUPPLIES:
        raise ValueError(f"Expected 52 met3 power windows on 14 nets, got {len(ports)}")
    return dx, dy, ports


def _center(lo, hi):
    return 5*((lo+hi+5)//10)
