#!/usr/bin/env python3
"""Check X2 routed DEF endpoints against streamed DW wrapper connectivity.

Run beside verify_x2_analog.py with Python and klayout.db installed.
The macro is a black box. Probes use the GEN1 LEF, the DEF PINS section,
and signal labels on the actual SKY130 GDS standard cells. This is a
wrapper interconnect check, excluding devices and implicit supply pins.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from klayout import db
import verify_x2_analog as v

ORIENT = {"N": 0, "S": 2, "FS": 4, "FN": 6}
SECTIONS = ("COMPONENTS", "PINS", "SPECIALNETS", "NETS")
SECTION = re.compile(r"(COMPONENTS|PINS|SPECIALNETS|NETS)\s+(\d+)\s*;")
PLACED = re.compile(r"\+\s+(?:FIXED|PLACED)\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\w+)")
ENDPOINT = re.compile(r"\(\s+(\S+)\s+(\S+)\s+\)")
# Without a Wishbone master, only these macro outputs are intentionally open.
OPEN_OUTPUTS = {"wbs_ack_o"} | {f"wbs_dat_o[{bit}]" for bit in range(32)}


def records(path, counts):
    """Stream OpenROAD DEF records, including multiline NETS and COMPONENTS."""
    units = False
    section = None
    pending = []
    with path.open(encoding="utf-8") as stream:
        for raw in stream:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if section is None:
                if line.startswith("UNITS "):
                    units = bool(re.fullmatch(r"UNITS\s+DISTANCE\s+MICRONS\s+1000\s*;", line))
                header = SECTION.fullmatch(line)
                if header:
                    section = header[1]
                    v.require(section not in counts, "duplicate DEF section " + section)
                    counts[section] = {"declared": int(header[2]), "read": 0}
                continue
            if line == "END " + section:
                stats = counts[section]
                v.require(not pending and stats["declared"] == stats["read"],
                          f"DEF {section} count mismatch or incomplete entry: {stats}")
                section = None
                continue
            if not pending:
                v.require(line.startswith("- "), "unexpected DEF record in " + section)
            pending.append(line)
            if line.endswith(";"):
                counts[section]["read"] += 1
                yield section, "\n".join(pending)
                pending.clear()
    v.require(units, "DEF must use 1000 units per micron")
    v.require(section is None and set(counts) == set(SECTIONS), "missing or unfinished DEF section")


def read_def(path):
    counts, cells, nets, specials, frame = {}, {}, {}, {}, {}
    macro = None
    with TemporaryDirectory(prefix="x2_pins_") as work:
        pinfile = Path(work) / "pins.def"
        with pinfile.open("w", encoding="utf-8") as out:
            out.write("UNITS DISTANCE MICRONS 1000 ;\n")
            for section, entry in records(path, counts):
                if section == "COMPONENTS":
                    if "__fill_" in entry or "__decap_" in entry or "__tapvpwrvgnd_" in entry:
                        continue
                    _, inst, master, rest = entry.split(None, 3)
                    pos = PLACED.search(rest)
                    v.require(pos and pos[3] in ORIENT, "unsupported placement of " + inst)
                    v.require(inst not in cells, "duplicate DEF component " + inst)
                    cells[inst] = (master, int(pos[1]), int(pos[2]), ORIENT[pos[3]])
                    if master == v.MACRO:
                        v.require(macro is None, "multiple X2 DEF instances")
                        macro = inst
                elif section == "PINS":
                    if not frame:
                        out.write(f"PINS {counts['PINS']['declared']} ;\n")
                    match = re.match(r"-\s+(\S+)\s+\+\s+NET\s+(\S+)", entry)
                    v.require(match and match[1] not in frame, "invalid or duplicate DEF pin")
                    frame[match[1]] = match[2]
                    out.write(entry + "\n")
                else:
                    header = entry.split("+", 1)[0].rstrip(";").strip()
                    name = header.split()[1]
                    ports = ENDPOINT.findall(header)
                    v.require(header.count("(") == len(ports), "unsupported endpoint syntax on " + name)
                    table = nets if section == "NETS" else specials
                    v.require(name not in table, f"duplicate {section} entry {name}")
                    if section == "SPECIALNETS":
                        v.require(all(c == "PIN" or c == "*" and p in ("VPWR", "VGND", "VPB", "VNB")
                                      for c, p in ports), "unexpected special endpoint on " + name)
                        ports = [(c, p) for c, p in ports if c == "PIN"]
                    table[name] = ports
            out.write("END PINS\n")
        v.require(len(frame) == 1248, "expected DW template with 1248 PINS")
        pads = v.read_template(pinfile)
    v.require(macro is not None, "no X2 DEF component")
    regular_names = set(nets)
    for name, ports in specials.items():
        if name in nets:
            v.require(set(ports).issubset(nets[name]), "inconsistent special pins on " + name)
        else:
            nets[name] = ports
    owner = {}
    for name, ports in nets.items():
        v.require(ports, "no DEF endpoints for " + name)
        for endpoint in ports:
            c, p = endpoint
            v.require(endpoint not in owner, f"duplicate DEF endpoint {c}/{p} on {name}")
            owner[endpoint] = name
            if c == "PIN":
                v.require(frame.get(p) == name, f"PINS net mismatch for {p} on {name}")
            else:
                v.require(c in cells, "unknown DEF component " + c)
    v.require(all(("PIN", p) in owner for p in pads), "frame pin missing from NETS and SPECIALNETS")
    return counts, cells, macro, nets, regular_names, pads


def label_points(layout, top, cells):
    """Match by master, placed lower-left corner, and actual GDS orientation."""
    boundary = layout.find_layer(236, 0)
    v.require(boundary is not None, "missing SKY130 cell boundary layer 236/0")
    wanted = {master for master, x, y, rot in cells.values()}
    masters = {c.cell_index(): c for c in layout.each_cell() if c.name in wanted}
    placed = {}
    for inst in top.each_inst():
        cell = masters.get(inst.cell_index)
        if cell is None:
            continue
        v.require(not inst.is_complex(), "unsupported standard-cell transform")
        for tr in inst.cell_inst.each_trans():
            box = cell.bbox(boundary).transformed(tr)
            key = (cell.name, box.left, box.bottom, tr.rot)
            v.require(key not in placed, f"duplicate GDS cell at {key}")
            placed[key] = tr
    labels = defaultdict(list)
    for cell in masters.values():
        for layer in v.METALS:
            index = layout.find_layer(v.LAYERS[layer][0], 5)
            if index is None:
                continue
            for shape in cell.shapes(index).each():
                if shape.is_text():
                    text = shape.text
                    labels[cell.name, text.string].append((layer, db.Point(text.x, text.y)))
    points = {}
    missing = []
    for inst, key in cells.items():
        transform = placed.pop(key, None)
        if transform is None:
            missing.append(inst)
            continue
        points[inst] = (key[0], transform)
    v.require(not missing, f"{len(missing)} DEF placements absent in GDS: {missing[:8]}")
    return points, labels


def check_well_terminals(layout, placed, nets):
    """Check explicit body assignments and GDS well labels separately from metal.

    The SKY130 cells have VPB on 64/5 and VNB on 64/59. Neither is an
    interconnect pin. Magic extraction and Netgen LVS check the body paths.
    """
    body = {"VPB": ("vccd1", "VPWR", 5), "VNB": ("vssd1", "VGND", 59)}
    audit = []
    names = {inst for entries in nets.values() for inst, p in entries
             if inst in placed and p in body}
    for name in sorted(names):
        master, _ = placed[name]
        cell = layout.cell(master)
        for p, (rail, companion, datatype) in body.items():
            v.require((name, p) in nets[rail] and (name, companion) in nets[rail],
                      f"Missing or incorrect body or rail assignment on {name}/{p}")
            layer = layout.find_layer(64, datatype)
            v.require(layer is not None and any(shape.is_text() and shape.text.string == p
                                               for shape in cell.shapes(layer).each()),
                      f"Missing GDS body label on {master}/{p}")
            audit.append({"instance": name, "master": master, "terminal": p, "rail": rail,
                          "companion_metal_terminal": companion, "label": f"64/{datatype}"})
    return audit


def verify(args):
    counts, cells, macro, nets, regular, pads = read_def(args.routed_def)
    print(f"Read {len(regular)} ordinary nets and {len(nets)-len(regular)} special-only nets", flush=True)
    layout, top, trans = v.prepare_layout(args.wrapper_gds, None, None, None)
    v.require(cells.pop(macro) == (v.MACRO, trans.disp.x, trans.disp.y, trans.rot),
              "DEF and GDS macro transforms differ")
    pins, _ = v.read_lef(args.macro_lef, trans)
    macro_pins = {p for ports in nets.values() for c, p in ports if c == macro}
    # DEF may omit a floating output or retain it on a one-terminal net.
    diff = (macro_pins | OPEN_OUTPUTS) ^ set(pins)
    v.require(not diff, f"X2 terminal mismatch: {sorted(diff)}")
    for name, ports in nets.items():
        if any(c == macro and p in OPEN_OUTPUTS for c, p in ports):
            v.require(len(ports) == 1, f"Unused Wishbone output connected on {name}: {ports}")
    std = {(c, p) for a in nets.values() for c, p in a if c not in ("PIN", macro)}
    placed, labels = label_points(layout, top, {c: cells[c] for c, p in std})
    print(f"Matched {len(placed)} DEF standard-cell placements against GDS", flush=True)
    errors = []
    missing = []
    # Include direct edge contacts. Exclude the macro itself during this step.
    window = layout.cell(v.MACRO).bbox().transformed(trans).enlarged(10000)
    for layer in sorted({layer for a in pins.values() for layer, b in a}):
        metal = v.collect(layout, top, layer, obs_window=window)
        for pin, shapes in pins.items():
            for k, b in shapes:
                if k != layer:
                    continue
                touches = not metal.interacting(db.Region(b)).is_empty()
                if pin in OPEN_OUTPUTS:
                    if touches:
                        errors.append(f"Wrapper metal contacts unused X2 output {pin} on {k}")
                elif not touches:
                    missing.append([pin, k, v.box_coords(b)])
    if missing:
        errors.append(f"Wrapper metal misses {len(missing)} X2 contact(s): {missing[:4]}")
    extract, regions = v.extract_components(layout, top)

    def probe(points):
        clusters = set()
        for layer, point in points:
            net = extract.probe_net(regions[layer], point)
            clusters.add(net.cluster_id if net is not None else None)
        return sorted(clusters, key=str)

    ids = {}
    for c, entries in [(macro, pins), ("PIN", pads)]:
        for p, shapes in entries.items():
            ids[c, p] = probe((layer, b.center()) for layer, b in shapes)
    wells = check_well_terminals(layout, placed, nets)
    bodies = {(e["instance"], e["terminal"]) for e in wells}
    print(f"Checked {len(wells)} explicit well terminal assignments and GDS labels separately")
    for c, p in std - bodies:
        master, tr = placed[c]
        ids[c, p] = probe((layer, tr * point) for layer, point in labels[master, p])

    by_cluster = defaultdict(set)
    broken, detail = {}, {}
    totals = Counter()
    for name, ports in nets.items():
        probes = [[c, p, ids[c, p]] for c, p in ports if (c, p) not in bodies]
        clusters = set()
        for c, p, hits in probes:
            for i in hits:
                if i is not None:
                    by_cluster[i].add(name)
                    clusters.add(i)
        if len(clusters) != 1 or any(len(hits) != 1 or None in hits for c, p, hits in probes):
            broken[name] = probes
            errors.append(f"Missing or disconnected endpoint(s) on {name}: {probes[:5]}")
        if any(c == macro for c, p in ports):
            detail[name] = {"endpoints": probes, "clusters": sorted(clusters)}
            for c, p in ports:
                totals["macro" if c == macro else "frame" if c == "PIN" else "stdcell"] += 1
    bridges = {i: sorted(names) for i, names in by_cluster.items() if len(names) > 1}
    for i, names in bridges.items():
        errors.append(f"Short at GDS cluster {i}: {names}")
    digital = set(pins) - set(v.PINS) - set(v.POWER)
    special_only = sorted(set(nets) - regular)
    checked = sum(len(shapes) for pin, shapes in pins.items() if pin not in OPEN_OUTPUTS)
    print(f"X2: {len(pins)} terminals ({len(digital)} digital, {len(OPEN_OUTPUTS)} intentionally open), "
          f"{checked-len(missing)}/{checked} "
          f"wrapper contacts, {len(detail)} logical nets")
    print(f"DEF: {len(std)} standard-cell terminals, {len(pads)} frame pins, "
          f"{len(nets)} logical nets, {len(by_cluster)} extracted clusters")
    print(f"Missing or split nets: {len(broken)}, shorted clusters: {len(bridges)}")
    return {
        "passed": not errors, "errors": errors,
        "scope": "X2 wrapper metal from LI through met5. Macro internals, devices, implicit "
                 "standard-cell supply pins and filler/tap/decap LI through met1 excluded.",
        "well_assignments": wells, "well_scope": "DEF rail assignments and GDS well labels. "
        "Substrate and well connectivity are checked by Magic and Netgen separately.",
        "sections": counts, "logical_nets": len(nets), "ordinary_nets": len(regular),
        "special_only_nets": special_only, "physical_clusters": len(by_cluster),
        "std_cell_transforms_checked": len(placed), "std_cell_terminals": len(std),
        "std_cell_metal_terminals": len(std - bodies), "std_cell_well_terminals": len(bodies),
        "frame_pins": len(pads), "frame_rectangles": sum(map(len, pads.values())),
        "macro_terminals": len(pins), "digital_terminals": len(digital),
        "macro_rectangles": sum(map(len, pins.values())), "required_macro_rectangles": checked,
        "intentionally_open_macro_outputs": sorted(OPEN_OUTPUTS), "missed_macro_rectangles_nm": missing,
        "macro_net_count": len(detail), "macro_net_endpoints": dict(totals),
        "split_or_missing_nets": broken, "shorted_clusters": bridges, "macro_nets": detail,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wrapper_gds", type=Path, metavar="WRAPPER.gds")
    parser.add_argument("routed_def", type=Path, metavar="ROUTED.def")
    parser.add_argument("macro_lef", type=Path, metavar="MACRO.lef")
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    v.require(args.report.resolve() not in {p.resolve() for p in
              (args.wrapper_gds, args.routed_def, args.macro_lef)}, "report would overwrite input")
    try:
        report = verify(args)
    except (OSError, ValueError, RuntimeError) as exc:
        report = {"passed": False, "errors": [str(exc)]}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if not report["passed"]:
        for error in report["errors"][:10]:
            print("FAIL", error)
        raise SystemExit(f"{len(report['errors'])} error(s). See {args.report}")
    print(f"PASS: {args.report}")


if __name__ == "__main__":
    main()
