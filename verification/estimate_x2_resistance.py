"""DC estimate for X2 dual-pad routes. Run with Python 3 and the generated plan.

Use the actual plan and the translated LEF rectangles, including different
widths on either side of each IP boundary. Model wire centerlines at nominal
sheet resistance and each rectangular array as parallel cuts at its center.
Place two equal voltage sources at the wrapper boundary. Sample a 1 mA load
at 64 equally spaced midpoints on each stripe, sharing it equally among
stripes. This evaluates voltage variation for an assumed uniform load.
It cannot establish a safe current or the actual load inside the macro.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "openlane" / "double_wide_openframe_project_wrapper"
sys.path.insert(0, str(CFG))
from x2_plan import NORTH, WEST, _frame, _nm

LEF = ROOT / "lef" / "Neuromorphic_X2_wb.lef"
TEMPLATE = CFG / "pin_template.def"
SOURCE = "https://skywater-pdk.readthedocs.io/en/main/rules/rcx.html#resistance-values"
# Nominal SKY130 values in ohms per square or per cut.
SHEET = {"met2": 0.125, "met3": 0.047, "met4": 0.047, "met5": 0.029}
VIA = {"via2": 3.410, "via3": 3.410, "via4": 0.380}
SAMPLES = 64


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def vertical(layer):
    return layer in ("met2", "met4")


def point(layer, x, y):
    """Node key = (metal, centerline coordinate, position along centerline)."""
    return (layer, x, y) if vertical(layer) else (layer, y, x)


def track(layer, rect):
    x1, y1, x2, y2 = rect
    if vertical(layer):
        return (layer, (x1 + x2) // 2), (y1, y2, x2 - x1)
    return (layer, (y1 + y2) // 2), (x1, x2, y2 - y1)


def placed_pins(lef, routes):
    """Recover the actual N placement from both orthogonal sets of taps."""
    source = lef.read_text()
    pins = {}
    origin = [None, None]
    require(set(routes) == set(NORTH + WEST), "incomplete X2 route set")
    require(len({p for r in routes.values() for p in r["pads"]}) == 22, "duplicate or missing pad")
    for pin, route in routes.items():
        body = re.search(r"\bPIN\s+" + pin + r"\s+(.*?)\bEND\s+" + pin + r"\b", source, re.S)
        require(body, f"{pin} missing in LEF")
        cells = re.findall(r"\bLAYER\s+(\w+)\s*;\s*RECT\s+([^;]+);", body[1])
        layer = "met4" if pin in NORTH else "met3"
        require(cells and len(cells) == len(re.findall(r"\bRECT\b", body[1]))
                and all(l == layer for l, _ in cells), f"unsupported LEF ports on {pin}")
        boxes = [tuple(map(_nm, rect.split())) for _, rect in cells]
        pins[pin] = (layer, boxes)
        axis = 0 if vertical(layer) else 1
        local = sorted(track(layer, b)[0][1] for b in boxes)
        require(len(route["taps"]) == len(set(map(tuple, route["taps"]))), f"duplicate {pin} tap")
        actual = sorted({t[axis] for t in route["taps"]})
        require(len(actual) == len(local), f"missing stripe on {pin}")
        if origin[axis] is None:
            origin[axis] = actual[0] - local[0]
        require(actual == [v + origin[axis] for v in local], f"{pin} taps disagree with LEF placement")
    ox, oy = origin
    return origin, {p: (layer, [(x + ox, y + oy, u + ox, v + oy) for x, y, u, v in boxes])
                    for p, (layer, boxes) in pins.items()}


def arrays(layer, cuts):
    """Return the actual array centers and parallel resistance, independent of list order."""
    side = 800 if layer == "via4" else 200
    pitch = 2 * side
    centers = set()
    for l, b, r, t in cuts:
        require(r - l == t - b == side, f"invalid {layer} cut")
        centers.add(((l + r) // 2, (b + t) // 2))
    require(len(centers) == len(cuts), f"duplicate {layer} cut")
    while centers:
        todo = [centers.pop()]
        xs, ys = set(), set()
        count = 0
        while todo:
            x, y = todo.pop()
            xs.add(x)
            ys.add(y)
            count += 1
            for n in ((x - pitch, y), (x + pitch, y), (x, y - pitch), (x, y + pitch)):
                if n in centers:
                    centers.remove(n)
                    todo.append(n)
        require(len(xs) * len(ys) == count, f"incomplete {layer} array")
        yield (min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2, VIA[layer] / count


def solve(rows, rhs):
    """Symmetric sparse elimination of the grounded resistive network."""
    order = []
    while rows:
        i = min(rows, key=lambda n: len(rows[n]))
        row = rows.pop(i)
        diag = row.pop(i)
        require(diag > 1e-12, "floating conductor in resistance network")
        order.append((i, row, diag))
        for j, g in row.items():
            rows[j].pop(i)
            factor = g / diag
            rhs[j] -= factor * rhs[i]
            for k, h in row.items():
                rows[j][k] -= factor * h
    drop = {}
    for i, row, diag in reversed(order):
        drop[i] = (rhs[i] - sum(g * drop[j] for j, g in row.items())) / diag
    return drop


class Mesh:
    def __init__(self):
        self.edges = []
        self.sources = []
        self.loads = {}
        self.taps = []
        self.spans = defaultdict(list)
        self.stations = defaultdict(set)

    def metal(self, layer, rect):
        key, span = track(layer, rect)
        self.spans[key].append(span)

    def connect(self):
        """Split at every contact and width transition. Coextensive pin and
        wire metal is a single conductor of their union width.
        """
        for key, spans in self.spans.items():
            sites = self.stations[key]
            require(sites, f"no stations on {key}")
            lo, hi = min(sites), max(sites)
            require(all(any(a <= p <= b for a, b, _ in spans) for p in sites),
                    f"uncovered station on {key}")
            points = sorted(sites | {p for a, b, _ in spans for p in (a, b) if lo < p < hi})
            for a, b in zip(points, points[1:]):
                width = max((w for l, r, w in spans if l <= a and b <= r), default=0)
                if not width:  # Distinct pad launches can share the same centerline.
                    continue
                self.edges.append(((*key, a), (*key, b), SHEET[key[0]] * (b - a) / width))
        require(set(self.stations) == set(self.spans), "a contact is missing its metal")

    def report(self, pad_r):
        require(math.isfinite(pad_r) and pad_r >= 0, "invalid per-pad series resistance")
        require(len(set(self.sources)) == 2, "two distinct pad sources required")
        # Unit current gives numerical drops in mV for one mA total.
        rows = defaultdict(lambda: defaultdict(float))
        for u, v, r in self.edges:
            g = 1 / r
            rows[u][u] += g
            rows[v][v] += g
            rows[u][v] -= g
            rows[v][u] -= g
        require(set(self.loads).issubset(rows) and set(self.sources).issubset(rows),
                "open source or load")
        for src in self.sources:
            if pad_r:
                rows[src][src] += 1 / pad_r
            else:
                # Ideal pad node is the reference for all voltage drops.
                del rows[src]
                for row in rows.values():
                    row.pop(src, None)
        drops = solve(rows, defaultdict(float, self.loads))
        if not pad_r:
            drops.update(dict.fromkeys(self.sources, 0.0))
        fractions = []
        for src in self.sources:
            current = sum((drops[v] - drops[u]) / r for a, b, r in self.edges
                          for u, v in ((a, b), (b, a)) if u == src)
            fractions.append(current)
        injection = [(drops[u] - drops[v]) / r for u, v, r in self.taps]
        require(abs(sum(fractions) - 1) < 1e-6 and min(fractions) > 0
                and abs(sum(injection) - 1) < 1e-6, "current balance failed")
        loads = [drops[q] for q in self.loads]
        stripes = defaultdict(list)
        for q in self.loads:
            stripes[q[:2]].append(drops[q])
        return {"pad_share_percent": [round(f * 100, 2) for f in fractions],
                "min_mV_per_mA": round(min(loads), 3),
                "max_mV_per_mA": round(max(loads), 3),
                "spread_mV_per_mA": round(max(loads) - min(loads), 3),
                "worst_stripe_spread_mV_per_mA": round(max(max(v) - min(v) for v in stripes.values()), 3),
                "tap_share_percent_in_plan_order": [round(f * 100, 4) for f in injection]}


def model(pin, route, placed, frame, pin_access_nm=2500):
    """Read only the actual routed geometry and the matching macro/frame views."""
    mesh = Mesh()
    by_site = {}
    for layer, boxes in route["shapes"].items():
        if layer in SHEET:
            for box in boxes:
                mesh.metal(layer, box)
        else:
            require(layer in VIA, f"unknown layer {layer}")
            i = int(layer[-1])
            for x, y, r in sorted(arrays(layer, boxes)):
                u, v = (point(f"met{k}", x, y) for k in (i, i + 1))
                mesh.edges.append((u, v, r))
                by_site[layer, x, y] = (u, v, r)
                for q in (u, v):
                    mesh.stations[q[:2]].add(q[2])
    # x2_seed extends frame pin metal inward to pin_access_nm. Setting
    # this to zero models the stock DEF's original overlap instead.
    (_, top), pads = frame
    for pad in route["pads"]:
        layer, (l, b, r, t) = pads[f"analog_io[{pad}]"]
        if pin in NORTH:
            require(layer == "met2" and b < top <= t, f"unexpected north port {pad}")
            mesh.metal(layer, (l, min(b, top - pin_access_nm), r, top))
            src = point(layer, (l + r) // 2, top)
        else:
            require(layer == "met3" and l <= 0 < r, f"unexpected west port {pad}")
            mesh.metal(layer, (0, b, max(r, pin_access_nm), t))
            src = point(layer, 0, (b + t) // 2)
        mesh.sources.append(src)
        mesh.stations[src[:2]].add(src[2])
    layer, stripes = placed
    for box in stripes:
        mesh.metal(layer, box)
        key, (start, end, _) = track(layer, box)
        for i in range(SAMPLES):
            p = start + (i + 0.5) * (end - start) / SAMPLES
            mesh.stations[key].add(p)
            mesh.loads[(*key, p)] = 1 / (len(stripes) * SAMPLES)
    via = "via4" if vertical(layer) else "via3"
    for x, y in route["taps"]:
        require((via, x, y) in by_site, f"missing {pin} {via} tap at {(x, y)}")
        mesh.taps.append(by_site[via, x, y])
    mesh.connect()
    return mesh


def estimate(routes, lef=LEF, template=TEMPLATE, pad_r=0., pin_access_nm=2500):
    require(pin_access_nm >= 0, "negative frame pin access length")
    origin, pins = placed_pins(lef, routes)
    frame = _frame(template)
    return {
        "source": SOURCE,
        "lef_sha256": hashlib.sha256(lef.read_bytes()).hexdigest(),
        "template_sha256": hashlib.sha256(template.read_bytes()).hexdigest(),
        "origin_nm": origin,
        "pin_access_nm": pin_access_nm,
        "series_ohm_per_pad": pad_r,
        "sheet_ohms": SHEET,
        "cut_ohms": VIA,
        "model": ("Equal source voltages at the wrapper boundary. 1 mA TOTAL per input, "
                  "uniformly distributed over the LEF stripes. Signed tap shares are positive "
                  "into the stripe. Excludes package, pad circuitry, macro devices, local current "
                  "crowding and process or temperature changes. No current rating is implied."),
        "pins": {pin: {"pads": route["pads"],
                       **model(pin, route, pins[pin], frame, pin_access_nm).report(pad_r)}
                 for pin, route in routes.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--lef", type=Path, default=LEF)
    parser.add_argument("--template", type=Path, default=TEMPLATE)
    parser.add_argument("--pin-access-nm", type=int, default=2500,
                        help="inward pin length used by x2_seed, 0 for unmodified DEF")
    parser.add_argument("--pad-ohm", type=float, default=0., help="series resistance per GPIO, both identical")
    args = parser.parse_args()
    raw = args.plan.read_bytes()
    data = estimate(json.loads(raw), args.lef, args.template, args.pad_ohm, args.pin_access_nm)
    data["plan_sha256"] = hashlib.sha256(raw).hexdigest()
    for name, result in data["pins"].items():
        print(name, result["pads"], result["pad_share_percent"], result["max_mV_per_mA"])
    args.out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
