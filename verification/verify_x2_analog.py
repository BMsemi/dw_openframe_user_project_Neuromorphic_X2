#!/usr/bin/env python3
"""Physical X2 pad audit using KLayout. All plan coordinates and report boxes are nm.

Final layout:
  python verify_x2_analog.py wrapper.gds pin_template.def macro.lef plan.json --report checks.json
Geometry preview only:
  python verify_x2_analog.py macro.gds pin_template.def macro.lef plan.json --preview-plan 1350 600

The preview synthesizes pad metal, route metal and via cuts in memory. It excludes
unrelated routes and cannot substitute for checking the final wrapper GDS.
"""
import argparse
from collections import Counter, defaultdict
import json
import gc
from pathlib import Path
import re
import sys

from klayout import db

MACRO = "Neuromorphic_X2_wb"
TOP = "double_wide_openframe_project_wrapper"
# Independent counts from GEN1. Each port must be physically connected.
PINS = {
    "Iref": 8, "Vcomp": 8, "Vbias": 8, "Bias_comp2": 4, "dc_bias": 4,
    "Vcc_read": 6, "Vcc_set": 6, "Vcc_wl_read": 2, "Vcc_wl_reset": 2,
    "Vcc_wl_set": 2, "VCC_SNEAK": 6,
}
POWER = {"VDDC1", "VDDC2", "VDDA1", "VDDA2", "VSS"}
METALS = ["li1"] + ["met%d" % i for i in range(1, 6)]
LAYERS = {name: (67 + i, 20) for i, name in enumerate(METALS)}
LAYERS.update({"via%d" % i: (67 + i, 44) for i in range(5)})
# SKY130A Al stack periphery rules, nm. Via2, via3 and via4.
# https://skywater-pdk.readthedocs.io/en/main/rules/periphery.html
# (cut, cut spacing, lower enclosure, lower extended enclosure, upper enclosure)
VIA_RULES = {2: (200, 200, 40, 85, 65), 3: (200, 200, 60, 90, 65),
             4: (800, 800, 190, 190, 310)}
MIN_SPACE = {"met2": 140, "met3": 300, "met4": 300, "met5": 1600}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def box_coords(box):
    return [box.left, box.bottom, box.right, box.top]


def sample(region):
    return {"pieces": region.count(), "area_um2": region.area() / 1e6,
            "examples_nm": [box_coords(p.bbox()) for i, p in zip(range(6), region.each())]}


def lef_rects(body, trans):
    """GEN1 uses rectangular PORTs and rectangular OBS only."""
    layer = None
    for raw in body.splitlines():
        line = raw.strip().split()
        if not line:
            continue
        if line[0] == "LAYER":
            layer = line[1]
            require(layer in METALS, "unexpected LEF layer " + layer)
        elif line[0] == "RECT":
            require(layer and len(line) == 6, "unsupported LEF rectangle " + raw)
            b = db.Box(*(round(float(p) * 1000) for p in line[1:5]))
            yield layer, b.transformed(trans)
        elif line[0] in ("POLYGON", "PATH", "VIA"):
            raise ValueError("unsupported GEN1 LEF geometry " + raw)


def read_lef(path, trans):
    lef = path.read_text()
    require(re.search(r"(?m)^\s*MACRO\s+Neuromorphic_X2_wb\s*$", lef), "wrong macro LEF")
    pins = {key: list(lef_rects(body, trans)) for key, body in re.findall(
        r"(?ms)^\s*PIN\s+(\S+)\s*$(.*?)^\s*END\s+\1\s*$", lef)}
    require(len(pins) == 129 and sum(map(len, pins.values())) == 639,
            "expected the GEN1 129-pin, 639-rectangle abstract")
    for key, count in PINS.items():
        require(len(pins.get(key, [])) == count, "unexpected port count for " + key)
    m = re.search(r"(?ms)^\s*OBS\s*$(.*?)^\s*END\s*$", lef)
    require(m, "LEF OBS missing")
    obs = defaultdict(db.Region)
    for layer, box in lef_rects(m[1], trans):
        obs[layer].insert(box)
    require(set(obs) == set(METALS) and obs["met5"].count() == 3, "wrong GEN1 OBS layers")
    return pins, obs


def read_template(path):
    """Read the 63-GPIO DW template. Pin boxes can be global or relative to the placed origin."""
    text = path.read_text()
    require(re.search(r"UNITS\s+DISTANCE\s+MICRONS\s+1000\s*;", text), "expected nm DEF")
    body = re.search(r"(?ms)^PINS\s+(\d+)\s*;(.*?)^END PINS", text)
    require(body, "missing DEF PINS")
    pins = {}
    for key, data in re.findall(r"(?ms)^\s*-\s+(\S+)\s+(.*?);", body[2]):
        boxes = []
        for entry in re.split(r"\+\s*PORT\b", data):
            if not re.search(r"\+\s*LAYER\b", entry):
                continue
            pos = re.search(r"\+\s*(?:FIXED|PLACED|COVER)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\w+)", entry)
            require(pos and pos[3] == "N", "expected N-oriented pin geometry on " + key)
            for hit in re.finditer(r"\+\s*LAYER\s+(met[1-5])\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)"
                                   r"\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)", entry):
                box = db.Box(*map(int, hit.groups()[1:])).moved(int(pos[1]), int(pos[2]))
                boxes.append((hit[1], box))
        require(boxes and key not in pins, "missing or duplicate DEF geometry for " + key)
        pins[key] = boxes
    require(len(pins) == int(body[1]), "template PIN count mismatch")
    require(all("analog_io[%d]" % i in pins for i in range(63)), "expected 63 DW analog ports")
    return pins


def read_plan(path):
    plan = json.loads(path.read_text())
    routes = plan.get("routes", plan)
    require(set(routes) == set(PINS), "plan must cover all eleven GEN1 inputs")
    seen = set()
    for pin, route in routes.items():
        pair = route["pads"]
        require(len(pair) == 2 and all(isinstance(p, int) and 0 <= p < 63 for p in pair),
                pin + " needs two DW pad indices")
        seen.update(pair)
        require(route["shapes"], "route has no geometry for " + pin)
        for name, rects in route["shapes"].items():
            require(name in MIN_SPACE or name in ("via2", "via3", "via4"),
                    pin + " unexpected routing layer " + name)
            for b in rects:
                require(len(b) == 4 and all(isinstance(v, int) for v in b)
                        and b[2] > b[0] and b[3] > b[1], pin + " invalid box " + str(b))
    require(len(seen) == 22, "expected 22 unique physical analog pads")
    return routes


def prepare_layout(gds, pads, routes, preview):
    layout = db.Layout()
    layout.read(str(gds))
    require(abs(layout.dbu - .001) < 1e-12, "expected SKY130 GDS with 1 nm units")
    macro = layout.cell(MACRO)
    require(macro is not None, "X2 macro missing from GDS")
    if preview is not None:
        require(layout.cell(TOP) is None, "preview requires a standalone X2 macro GDS")
        top = layout.create_cell(TOP)
        t = db.Trans(*(round(p * 1000) for p in preview))
        top.insert(db.CellInstArray(macro.cell_index(), t))
        for boxes in pads.values():
            for layer, box in boxes:
                top.shapes(layout.layer(*LAYERS[layer])).insert(box)
        for route in routes.values():
            for layer, boxes in route["shapes"].items():
                target = top.shapes(layout.layer(*LAYERS[layer]))
                for b in boxes:
                    target.insert(db.Box(*b))
    top = layout.cell(TOP)
    require(top is not None, "wrapper not found in GDS")
    instances = [i for i in top.each_inst() if i.cell_index == macro.cell_index()]
    require(len(instances) == 1 and instances[0].size() == 1, "expected one X2 instance")
    require(not instances[0].cplx_trans.is_complex(), "unsupported X2 transform")
    return layout, top, instances[0].trans


def collect(layout, top, name, obs_window=None):
    index = layout.find_layer(*LAYERS[name])
    if index is None:
        return db.Region()
    if obs_window is not None:
        # Query before flattening. This still includes every cell that
        # can overlap an OBS, including all physical-only cells.
        it = top.begin_shapes_rec_overlapping(index, obs_window)
        it.unselect_cells(MACRO)
    else:
        it = top.begin_shapes_rec(index)
        # SKY130 physical filler interiors can contain tens of millions
        # of LI/mcon shapes. Analog nets are confined to met2 and above.
        # Keep ALL vias between met1 and met2, met2+ routing, real logic,
        # PDN, and top-level metal. Require a failure on any analog contact
        # to met1. Power tracing requires a path independent of filler.
        if name in ("li1", "via0", "met1"):
            for pattern in ("sky130_*_sc_*__fill_*", "sky130_*_sc_*__decap_*",
                            "sky130_*_sc_*__tapvpwrvgnd_*"):
                it.unselect_cells(pattern)
    r = db.Region(it)
    r.flatten()
    return r


def obs_check(layout, top, ports, obs, errors):
    """Exclude only the macro hierarchy. Include power, signals, cells and via enclosures."""
    contacts = defaultdict(db.Region)
    for pin, shapes in ports.items():
        category = "supply" if pin in POWER else "analog" if pin in PINS else "digital"
        for layer, box in shapes:
            contacts[layer, category].insert(box)
    report = {}
    for layer, blocked in obs.items():
        wrapper = collect(layout, top, layer, obs_window=blocked.bbox())
        inside = wrapper & blocked
        detail = {}
        for category in ("supply", "analog", "digital"):
            legal = contacts[layer, category]
            detail[category + "_contact_um2"] = (inside & legal).area() / 1e6
            inside -= legal
        detail["forbidden"] = sample(inside)
        if not inside.is_empty():
            errors.append("%s: %d wrapper overlap(s) with LEF OBS beyond pins" % (layer, inside.count()))
        report[layer] = detail
    return report


def extract_components(layout, top):
    extract = db.LayoutToNetlist(top.name, layout.dbu)
    regions = {}
    for name in LAYERS:
        r = collect(layout, top, name)
        extract.register(r, name)
        extract.connect(r)
        regions[name] = r
    for i, (lower, upper) in enumerate(zip(METALS, METALS[1:])):
        cuts = regions["via%d" % i]
        extract.connect(regions[lower], cuts)
        extract.connect(cuts, regions[upper])
    extract.extract_netlist()
    return extract, regions


def count_arrays(cuts, pitch):
    """Cluster by adjacent centers at one pitch. Partial arrays fail separately from missing plan cuts."""
    points = {(p.bbox().center().x, p.bbox().center().y) for p in cuts.each()}
    counts = Counter()
    while points:
        todo = [points.pop()]
        group = []
        while todo:
            x, y = todo.pop()
            group.append((x, y))
            for n in ((x - pitch, y), (x + pitch, y), (x, y - pitch), (x, y + pitch)):
                if n in points:
                    points.remove(n)
                    todo.append(n)
        cols = len({x for x, _ in group})
        rows = len({y for _, y in group})
        counts[f"{cols}x{rows}" if cols * rows == len(group) else "partial"] += 1
    return dict(counts)


def expected_arrays(pin):
    if pin in ("Iref", "Vcomp", "Vbias", "Bias_comp2", "dc_bias"):
        return {"via3": {"4x3": 2, "8x3": 2 * PINS[pin]},
                "via4": {"1x1": 2, "2x1": 2, "2x2": 6}}
    if pin == "VCC_SNEAK":
        return {"via2": {"1x7": 2}, "via3": {"7x7": 2},
                "via4": {"2x2": 16 + 6 * PINS[pin]}}
    return {"via2": {"1x3": 2}, "via3": {"4x3": 2},
            "via4": {"1x2": 2, "2x2": 14 + 6 * PINS[pin]}}


def check_taps(pin, route, ports, shapes, errors):
    """Check actual array centers, landings and the common bar outside the IP."""
    vertical = ports[0][0] == "met4"
    layer = "via4" if vertical else "via3"
    offsets_x = (-800, 800) if vertical else range(-1400, 1401, 400)
    offsets_y = (-800, 800) if vertical else (-400, 0, 400)
    centers = {(p.bbox().center().x, p.bbox().center().y) for p in shapes[layer].each()}
    taps = {tuple(pt) for pt in route["taps"]}
    matched = set()
    longest = 0
    for _, box in ports:
        if vertical:
            axis = box.center().x
            positions = sorted(y for x,y in taps if x == axis and box.bottom < y < box.top)
            if len(positions) != 6:
                errors.append(f"{pin} needs six via4 stations per vertical stripe at {axis}")
                continue
            longest = max(longest, positions[0] - box.bottom, box.top - positions[-1],
                          max(b-a for a,b in zip(positions, positions[1:])) / 2)
            matched.update((axis,y) for y in positions)
        else:
            axis = box.center().y
            positions = sorted(x for x,y in taps if abs(y-axis) <= 5)
            if len(positions) != 2 or not positions[0] < box.left < box.right < positions[1]:
                errors.append(f"{pin} missing left or right met3 feed at {axis}")
                continue
            matched.update((x,y) for x,y in taps if abs(y-axis) <= 5)
            longest = max(longest, box.width()/2)
    if taps != matched or len(taps) != PINS[pin] * (6 if vertical else 2):
        errors.append(f"{pin} unexpected tap count or position")
    for x,y in taps:
        if not all((x+a,y+b) in centers for a in offsets_x for b in offsets_y):
            errors.append(f"{pin} incomplete {layer} at {(x,y)}")
    join = route["join"]
    z = join["axis_nm"]
    pts = join["entries_nm"] + join["outputs_nm"]
    bar = (db.Box(min(pts),z-1600,max(pts),z+1600) if vertical
           else db.Box(z-1600,min(pts),z+1600,max(pts)))
    if not (db.Region(bar) - shapes[join["layer"]]).is_empty():
        errors.append(f"{pin} missing continuous common bar")
    for p in pts:
        x,y = (p,z) if vertical else (z,p)
        if not shapes["via4"].interacting(db.Region(db.Box(x-950,y-950,x+950,y+950))).count():
            errors.append(f"{pin} missing via4 junction at {(x,y)}")
    return {"tap_count": len(matched), "join": join, "farthest_point_um": longest/1000}


def check_vias(pin, shapes, expected, errors):
    results = {}
    requirements = expected_arrays(pin)
    for i, (size, gap, low, elong, high) in VIA_RULES.items():
        name = "via%d" % i
        cuts = shapes[name].merged()
        planned = expected[name]
        if cuts.is_empty() and planned.is_empty() and name not in requirements:
            continue
        arrays = count_arrays(cuts, size + gap)
        result = {"cuts": cuts.count(), "expected_cuts": planned.count(), "size_nm": size,
                  "arrays": arrays, "pitch_nm": size + gap}
        if arrays != requirements.get(name, {}):
            errors.append(f"{pin} {name}: expected {requirements.get(name, {})} arrays, got {arrays}")
        delta = cuts ^ planned
        if not delta.is_empty() or cuts.count() != planned.count():
            result["delta"] = sample(delta)
            errors.append(f"{pin} {name}: actual and planned cuts differ")
        if any(not p.is_box() or p.bbox().width() != size or p.bbox().height() != size
               for p in cuts.each()):
            errors.append(f"{pin} {name}: wrong cut size or shape")
        if cuts.space_check(gap).count():
            errors.append(f"{pin} {name}: cut spacing below {gap} nm")
        lower = shapes[METALS[i]]
        upper = shapes[METALS[i + 1]]
        if not (cuts.sized(low) - lower).is_empty() or not (cuts.sized(high) - upper).is_empty():
            errors.append(f"{pin} {name}: insufficient metal enclosure")
        if elong > low:
            # One of the two metal axes needs longer enclosure on both ends.
            for p in cuts.each():
                cut = db.Region(p)
                if (not (cut.sized(low, elong, 2) - lower).is_empty()
                        and not (cut.sized(elong, low, 2) - lower).is_empty()):
                    errors.append(f"{pin} {name}: extended enclosure missing at {p.bbox()}")
                    break
        results[name] = result
    return results


def check_copper(pin, route, shapes, ports, pad_boxes, all_regions, errors):
    """Compare physical route coverage and necks, allowing local tech-via enclosures."""
    expected = defaultdict(db.Region)
    widths = defaultdict(Counter)
    is_sneak = pin == "VCC_SNEAK"
    min_width = {"met2": 140, "met3": 480, "met4": 3000 if is_sneak else 1600,
                 "met5": 2000 if is_sneak else 1600}
    for layer, boxes in route["shapes"].items():
        for coords in boxes:
            b = db.Box(*coords)
            expected[layer].insert(b)
            if layer in MIN_SPACE and max(b.width(), b.height()) >= 5000:
                widths[layer][min(b.width(), b.height())] += 1
    for layer, dist in min_width.items():
        if any(w < dist for w in widths[layer]):
            errors.append(f"{pin}: {layer} planned run below {dist} nm")
    via_checks = check_vias(pin, shapes, expected, errors)
    allowed = {m: expected[m].dup() for m in METALS}
    for layer, box in ports:
        allowed[layer].insert(box)
    for layer, box in pad_boxes:
        # The December inward-access template extends signal pins by up to 2.22 um.
        allowed[layer].insert(box.enlarged(2500, 0) if box.width() > box.height()
                              else box.enlarged(0, 2500))
    for i, (_, _, _, ext, high) in VIA_RULES.items():
        cuts = expected["via%d" % i]
        allowed[METALS[i]] += cuts.sized(ext)
        allowed[METALS[i + 1]] += cuts.sized(high)
    differences = {}
    for layer in METALS:
        missing = expected[layer] - shapes[layer]
        extra = shapes[layer] - allowed[layer]
        if not missing.is_empty():
            differences[layer + "_missing"] = sample(missing)
            errors.append(f"{pin} {layer}: missing planned metal")
        if not extra.is_empty():
            differences[layer + "_extra"] = sample(extra)
            errors.append(f"{pin} {layer}: unplanned connected metal")
        if layer in MIN_SPACE and not shapes[layer].is_empty():
            # Fast geometric clearance screen. Signoff DRC checks all context rules.
            other = all_regions[layer] - shapes[layer]
            violations = shapes[layer].separation_check(other, MIN_SPACE[layer])
            if violations.count():
                differences[layer + "_spacing"] = [box_coords(p.bbox()) for _, p in zip(range(5), violations.each())]
                errors.append(f"{pin} {layer}: {violations.count()} spacing error(s)")
    return {"via_checks": via_checks,
            "covered_run_widths_nm": {m: dict(w) for m, w in widths.items() if w},
            "differences": differences}


def upstream_join(key, route, shapes, boxes, ports, errors):
    """Clip out X2 and its interior crossbars. Require the two pads and
    the external join bar to form one conductor without help from X2."""
    north = ports[0][0] == 'met4'
    x0 = min(b.left for _, b in ports)
    y1 = max(b.top for _, b in ports)
    window = db.Region(db.Box(-10000, y1 if north else -10000,
                              6800000 if north else x0, 4800000))
    layers = ['met2', 'via2', 'met3', 'via3', 'met4', 'via4', 'met5']
    regions = {name: shapes[name] & window for name in layers}
    ex = db.LayoutToNetlist('pad_connection', 0.001)
    for name, region in regions.items():
        ex.register(region, name)
        ex.connect(region)
    for lo, hi in zip(layers, layers[1:]):
        ex.connect(regions[lo], regions[hi])
    ex.extract_netlist()
    join = route['join']
    axis = join['axis_nm']
    picks = [(l, b.center()) for l, b in boxes]
    for p in join['entries_nm'] + join['outputs_nm']:
        pt = db.Point(p, axis) if north else db.Point(axis, p)
        picks.append((join['layer'], pt))
    nets = [ex.probe_net(regions[l], p) for l, p in picks]
    ok = all(n is not None for n in nets) and len({n.cluster_id for n in nets}) == 1
    if not ok:
        errors.append(key + ': cannot trace both pads to the common bar entirely outside X2')
    return ok


def analyze_nets(layout, top, pads, pins, routes, errors):
    extract, regions = extract_components(layout, top)
    nets = {}

    def groups(all_pins):
        by_pin = {}
        for key, boxes in all_pins.items():
            hits = []
            for layer, b in boxes:
                n = extract.probe_net(regions[layer], b.center())
                if n is None:
                    hits.append(None)
                else:
                    nets[n.cluster_id] = n
                    hits.append(n.cluster_id)
            by_pin[key] = hits
        return by_pin

    pad_ids, pin_ids = groups(pads), groups(pins)
    result = {}
    for key in PINS:
        prior = len(errors)
        route = routes[key]
        names = ["analog_io[%d]" % idx for idx in route["pads"]]
        pad_boxes = [box for name in names for box in pads[name]]
        hits = [net for name in names for net in pad_ids[name]]
        all_ids = set(hits) - {None}
        own = hits[0] if len(all_ids) == 1 and None not in hits else None
        count = pin_ids[key].count(own) if own is not None else 0
        if own is None:
            errors.append(f"{key}: two pad accesses missing or disconnected {hits}")
        if count != len(pin_ids[key]):
            errors.append(f"{key}: only {count}/{len(pin_ids[key])} macro shapes reach both pads")
        foreign_pads = [n for n, ids in pad_ids.items() if n not in names and all_ids.intersection(ids)]
        foreign_pins = [n for n, ids in pin_ids.items() if n != key and all_ids.intersection(ids)]
        if foreign_pads or foreign_pins:
            errors.append(f"{key}: short to {foreign_pads + foreign_pins}")
        detail = {"pads": names, "pad_clusters": hits, "macro_clusters": pin_ids[key],
                  "shapes_connected": count, "required_shapes": len(pin_ids[key]),
                  "foreign_pads": foreign_pads, "foreign_macro_pins": foreign_pins,
                  "missed_shapes_nm": [box_coords(b) for (_, b), hit in zip(pins[key], pin_ids[key])
                                       if own is None or hit != own]}
        if own is not None:
            shapes = {name: extract.shapes_of_net(nets[own], region, True)
                      for name, region in regions.items()}
            if not shapes["via1"].is_empty():
                errors.append(f"{key}: unexpected via from met2 down to met1")
            for layer, b in pad_boxes + pins[key]:
                if not (db.Region(b) - shapes[layer]).is_empty():
                    errors.append(f"{key}: incomplete {layer} pin metal at {b}")
            detail["joined_outside_macro"] = upstream_join(key, route, shapes, pad_boxes, pins[key], errors)
            detail.update(check_taps(key, route, pins[key], shapes, errors))
            detail.update(check_copper(key, route, shapes, pins[key], pad_boxes, regions, errors))
        detail["passed"] = len(errors) == prior
        result[key] = detail
        print("%s %-14s pads %s  %d/%d macro shapes  cuts %s" % (
            "PASS" if detail["passed"] else "FAIL", key, route["pads"], count, len(pin_ids[key]),
            {k: v["cuts"] for k, v in detail.get("via_checks", {}).items()}))
    return result, pin_ids, pad_ids


def analyze_power(pins, pin_ids, pad_ids, errors):
    target = {"VDDC1": "vccd1", "VDDC2": "vccd2", "VDDA1": "vdda",
              "VDDA2": "vdda1", "VSS": "vssd1"}
    rails = {k: ids for k, ids in pad_ids.items() if re.fullmatch(r"v(?:ccd|ssd|dda|ssa)[12]?|v(?:dd|ss)io", k)}
    total = sum(len(x) for x in rails.values())
    require(len(rails) == 14 and total == 52, "expected the reference DEF with 52 supply accesses")
    problems = []
    report = {"frame_accesses": total, "rails": {}, "macro": {}}
    clusters = {}
    for k, ids in rails.items():
        net = ids[0] if len(set(ids)) == 1 else None
        short = [n for n, vals in rails.items() if n != k and (set(ids) - {None}).intersection(vals)]
        report["rails"][k] = {"clusters": ids, "shorted_rails": short}
        if net is None or short:
            problems.append(f"{k}: fragmented, missing or shorted supply rail, clusters {ids}, shorts {short}")
        clusters[k] = net
    for pin, rail in target.items():
        net = clusters[rail]
        missed = [{"layer": layer, "box_nm": box_coords(box), "cluster": hit}
                  for (layer, box), hit in zip(pins[pin], pin_ids[pin]) if hit != net or net is None]
        count = len(pins[pin]) - len(missed)
        report["macro"][pin] = {"target": rail, "connected": count, "required": len(pins[pin]),
                                "missed": missed}
        if missed:
            problems.append(f"{pin}: {len(missed)} shapes do not reach all {rail} frame accesses")
        print(f"{pin} to {rail}: {count}/{len(pins[pin])} supply shapes")
    report["connected"] = sum(v["connected"] for v in report["macro"].values())
    report["required"] = sum(v["required"] for v in report["macro"].values())
    report["errors"] = problems
    errors.extend(problems)
    return report


def run(args):
    errors = []
    pads = read_template(args.pin_template)
    routes = read_plan(args.plan)
    layout, top, placement = prepare_layout(args.gds, pads, routes, args.preview_plan)
    pins, obs = read_lef(args.macro_lef, placement)
    coverage = obs_check(layout, top, pins, obs, errors)
    gc.collect()
    print("OBS checked across whole wrapper. Omitting only filler, tap and decap interiors below via1 during connectivity extraction.", flush=True)
    results, pin_ids, pad_ids = analyze_nets(layout, top, pads, pins, routes, errors)
    power = None
    if args.preview_plan is None or args.check_power:
        power = analyze_power(pins, pin_ids, pad_ids, errors)
    report = {
        "scope": "plan preview only" if args.preview_plan is not None else "wrapper GDS",
        "extraction": "All OBS geometry, all met2+ copper and via1. Filler, decap and tap LI through met1 omitted only for net extraction.",
        "gds": str(args.gds), "placement": str(placement),
        "connected_analog_shapes": sum(n["shapes_connected"] for n in results.values()),
        "required_analog_shapes": sum(PINS.values()), "analog": results, "obstructions": coverage,
        "power": power, "errors": errors, "passed": not errors,
    }
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    if args.power_report and power is not None:
        args.power_report.write_text(json.dumps(power, indent=2) + "\n")
    for error in errors:
        print("ERROR", error, file=sys.stderr)
    print("%s %s, %d/56 analog shapes connected, %d issue(s)" % (
        "PASS" if not errors else "FAIL", report["scope"], report["connected_analog_shapes"], len(errors)))
    return int(bool(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("gds", type=Path)
    parser.add_argument("pin_template", type=Path)
    parser.add_argument("macro_lef", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--power-report", type=Path)
    parser.add_argument("--preview-plan", nargs=2, type=float, metavar=("X_UM", "Y_UM"))
    parser.add_argument("--check-power", action="store_true", help="also check power in preview mode")
    try:
        return run(parser.parse_args())
    except (ValueError, RuntimeError, KeyError, OSError) as exc:
        print(f"Input/check error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
