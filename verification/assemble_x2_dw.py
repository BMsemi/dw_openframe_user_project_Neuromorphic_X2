#!/usr/bin/env python3
"""Cell-swap and check an X2 wrapper in the matched 63-GPIO DW frame.

Requires verify_x2_analog.py alongside this script. Run its standalone wrapper
checks first. This additional check traces analog and power interfaces. The
padframe's internal digital circuits and device currents are outside its scope.

python assemble_x2_dw.py double_wide_chip_io.gds wrapper.gds pin_template.def \
    Neuromorphic_X2_wb.lef x2_routes.json integrated.gds --report integrated.json
"""
import argparse
import gc
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

from klayout import db
from verify_x2_analog import (TOP, MACRO, LAYERS, METALS, PINS, analyze_power,
                              extract_components, read_lef, read_plan, read_template, require)

CHIP = "double_wide_chip_io"
GPIO = "sky130_ef_io__gpiov2_pad"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def read(path):
    layout = db.Layout()
    layout.read(str(path))
    require(abs(layout.dbu - .001) < 1e-12, "expected 1 nm GDS units")
    return layout


def only_instance(parent, name):
    refs = [i for i in parent.each_inst() if i.cell.name == name]
    require(len(refs) == 1 and refs[0].size() == 1 and not refs[0].cplx_trans.is_complex(),
            "expected one unscaled instance of " + name)
    return refs[0]


def leaf_key(cell):
    """Conservative identity test. Include all layers, text, shape types and properties."""
    layout = cell.layout()
    return sorted((str(layout.get_info(i)), str(s), str(s.properties()))
                  for i in layout.layer_indexes() for s in cell.shapes(i).each())


def assemble(harness, wrapper, path):
    dst, src = read(harness), read(wrapper)
    chip, user = dst.cell(CHIP), src.cell(TOP)
    require(chip is not None and user is not None, "missing DW chip or wrapper")
    slot = only_instance(chip, TOP).cell
    require(slot.parent_cells() == 1, "unexpected second parent of original wrapper")
    only_instance(user, MACRO)
    slot.prune_subcells(-1)
    slot.clear()
    require(dst.cell(MACRO) is None, "unexpected preexisting X2 in harness")
    # Give every colliding descendant a distinct name before copying. Reuse a
    # shared leaf only if the complete geometry and labels match exactly.
    renamed, same = {}, {}
    for idx in user.called_cells():
        cell = src.cell(idx)
        old = dst.cell(cell.name)
        if old is None:
            continue
        new = "X2__" + cell.name
        while dst.cell(new) is not None or src.cell(new) is not None:
            new = "X2__" + new
        # A common decap may have a million references. Avoid retaining
        # Python handles to all of them. Keep its separate, renamed copy.
        physical_only = any(s in cell.name for s in ("__fill_", "__decap_", "__tapvpwrvgnd_"))
        if (not physical_only and not cell.child_cells() and not old.child_cells()
                and leaf_key(old) == leaf_key(cell)):
            same[new] = old.name
        else:
            renamed[cell.name] = new
        src.rename_cell(idx, new)
    slot.copy_tree(user)
    replace = {dst.cell(k).cell_index(): dst.cell(v).cell_index() for k, v in same.items()}
    parents = {i for k in replace for i in dst.cell(k).each_parent_cell()}
    for idx in parents:
        changes = [(i, replace[i.cell_index]) for i in dst.cell(idx).each_inst() if i.cell_index in replace]
        for inst, target in changes:
            inst.cell_index = target
    for idx in replace:
        require(not dst.cell(idx).parent_cells(), "duplicate reference survived remapping")
    if replace:
        dst.delete_cells(list(replace))
    require([c.name for c in dst.top_cells()] == [CHIP], "orphan cells after wrapper swap")
    require(sum(1 for _ in slot.each_inst()) == sum(1 for _ in user.each_inst()), "instance count changed")
    dst.write(str(path))
    return {"reused_leaves": sorted(same.values()), "renamed_conflicts": renamed}


def labels(layout, cell):
    for i, name in enumerate(METALS):
        ly = layout.find_layer(67 + i, 5)
        if ly is not None:
            for s in cell.shapes(ly).each(db.Shapes.STexts):
                yield s.text.string, (name, db.Point(s.text.trans.disp))


def resistor_sites(cell, trans):
    for inst in cell.each_inst():
        for t in inst.cell_inst.each_trans():
            if inst.cell.name == "sky130_fd_io__res75only_small":
                yield inst.cell, trans * t
            elif inst.cell.child_cells():
                yield from resistor_sites(inst.cell, trans * t)


def analyze_master(layout, master):
    """Extract one complete pad. All 63 instances reference this same master."""
    l2n, metal = extract_components(layout, master)
    pins = dict(labels(layout, master))

    def component(layer, p):
        net = l2n.probe_net(metal[layer], p)
        require(net is not None, "missing pad marker on " + layer)
        return net.cluster_id

    a = component(*pins["PAD_A_ESD_0_H"])
    b = component(*pins["PAD"])
    require(a != b and b == component(*pins["PAD_A_NOESD_H"]), "GPIO ESD bypass or pad open")
    links = []
    for cell, t in resistor_sites(master, db.Trans()):
        nodes = {k: component(layer, t * p) for k, (layer, p) in labels(layout, cell)}
        links.append((nodes["PAD"], nodes["ROUT"]))
    paths = [mid for start, mid in links if start == a and mid not in (a, b) and (mid, b) in links]
    require(len(paths) == 1, "unexpected pad ESD resistor path")
    # Some frame wires hit the inside of the terminal, beyond the top-level
    # pin-purpose marker. Include the real, contiguous met2 terminal metal.
    net = l2n.probe_net(metal["met2"], pins["PAD_A_ESD_0_H"][1])
    edge = l2n.shapes_of_net(net, metal["met2"], True).merged()
    require(edge.count() == 1, "ESD terminal met2 must be a single continuous conductor")
    return pins, edge


def interconnect(layout, chip, slot, offset, gpio, edge):
    """Extract only frame routing, pad terminals, supply clamps and wrapper metal.

    Avoid flattening transistor hierarchies and all standard cells. Include top
    and direct-child via stacks, plus the macro pin metal inside the wrapper.
    """
    extractor = db.LayoutToNetlist(CHIP, layout.dbu)
    metal = {}
    clamps = [i for i in chip.each_inst() if "clamped" in i.cell.name]
    require(len(clamps) == 24, "expected 24 supply pad instances")
    for name, spec in LAYERS.items():
        if name in ("li1", "via0"):
            continue
        idx = layout.find_layer(*spec)
        require(idx is not None, "missing layer " + name)
        it = chip.begin_shapes_rec(idx)
        it.max_depth = 1
        it.unselect_cells(TOP)
        region = db.Region(it)
        if name in ("met3", "via3", "met4", "via4", "met5"):
            for i in clamps:
                region += db.Region(i.cell.begin_shapes_rec(idx)).transformed(i.trans)
        if name == "met2":
            for i in gpio:
                region += edge.transformed(i.trans)
        inner = slot.begin_shapes_rec(idx)
        inner.max_depth = 1
        inner.unselect_cells("*sky130_*_sc_*")
        region += db.Region(inner).transformed(offset)
        region.flatten()
        extractor.register(region, name)
        extractor.connect(region)
        metal[name] = region
    for i in range(1, 5):
        extractor.connect(metal[METALS[i]], metal[f"via{i}"])
        extractor.connect(metal[f"via{i}"], metal[METALS[i + 1]])
    extractor.extract_netlist()
    return extractor, metal


def verify(path, frame_def, macro_lef, plan):
    layout = read(path)
    chip = layout.cell(CHIP)
    require(chip is not None and len(list(layout.top_cells())) == 1, "invalid integrated top")
    ref = only_instance(chip, TOP)
    slot, offset = ref.cell, ref.trans
    macro = only_instance(slot, MACRO)
    ports, _ = read_lef(macro_lef, offset * macro.trans)
    windows = read_template(frame_def)
    routes = read_plan(plan)
    require(len(windows) == 1248, "expected the 1248-port DW template")
    access_counts = {}
    for layer in ("met2", "met3"):
        idx = layout.find_layer(*LAYERS[layer])
        frame = db.Region(chip.shapes(idx))
        user = db.Region(slot.shapes(idx)).transformed(offset)
        contacts = [b.transformed(offset) for boxes in windows.values() for ln, b in boxes if ln == layer]
        areas = db.Region(contacts)
        require((areas - frame).is_empty(), "missing frame-side access on " + layer)
        require((areas - user).is_empty(), "missing wrapper-side access on " + layer)
        access_counts[layer] = len(contacts)
    require(access_counts == {"met2": 680, "met3": 606}, "unexpected frame access counts")
    gpio = [i for i in chip.each_inst() if i.cell.name == GPIO]
    require(len(gpio) == 63, "expected 63 GPIOs")
    pad_pins, edge = analyze_master(layout, layout.cell(GPIO))
    extract, layers = interconnect(layout, chip, slot, offset, gpio, edge)

    def net(layer, p):
        n = extract.probe_net(layers[layer], p)
        return n.cluster_id if n is not None else None

    bonds = dict(labels(layout, chip))
    gp = {int(m[1]): pt for k, (_, pt) in bonds.items() if (m := re.fullmatch(r"gpio_pad\[(\d+)\]", k))}
    require(set(gp) == set(range(63)), "invalid GPIO bond labels")
    pad_ids = {k: [net(ln, offset * box.center()) for ln, box in boxes] for k, boxes in windows.items()}
    pin_ids = {k: [net(ln, box.center()) for ln, box in boxes] for k, boxes in ports.items()}
    errors, esd, raw = [], {}, {}
    for inst in gpio:
        matches = [i for i, point in gp.items() if inst.bbox().contains(point)]
        require(len(matches) == 1 and matches[0] not in esd, "ambiguous pad instance")
        i = matches[0]
        for suffix, label, group in (("", "PAD_A_ESD_0_H", esd), ("_noesd", "PAD_A_NOESD_H", raw)):
            ln, pt = pad_pins[label]
            cluster = net(ln, inst.trans * pt)
            group[i] = cluster
            key = f"analog{suffix}_io[{i}]"
            if cluster is None or pad_ids[key] != [cluster]:
                errors.append(f"{key} does not reach {label}")
    if len(set(raw.values())) != 63 or set(raw.values()) & set(esd.values()):
        errors.append("unprotected analog tap shorted to another pad or protected path")
    if len(set(esd.values())) != 52:
        errors.append("expected 11 paired and 41 independent protected analog paths")

    analog = {}
    for pin in PINS:
        pair = routes[pin]["pads"]
        expected = esd[pair[0]]
        hits = [i for i, k in esd.items() if k == expected]
        wanted = {f"analog_io[{i}]" for i in pair}
        bad = [k for k, ids in pad_ids.items() if k not in wanted and expected in ids]
        bad += [k for k, ids in pin_ids.items() if k != pin and expected in ids]
        count = pin_ids[pin].count(expected) if expected is not None else 0
        if sorted(hits) != sorted(pair) or count != PINS[pin] or bad:
            errors.append(f"{pin}: ESD pads {hits}, {count}/{PINS[pin]} contacts, foreign terminals {bad}")
        analog[pin] = {"pads": pair, "bond_centers_nm": [[gp[i].x, gp[i].y] for i in pair],
                       "protected_terminal_cluster": expected, "connected": count, "expected": PINS[pin]}
    power = analyze_power(ports, pin_ids, pad_ids, errors)
    external = {}
    for k, (ln, point) in bonds.items():
        m = re.fullmatch(r"(v\w+)_pad(?:\[\d+\])?", k)
        if not m:
            continue
        rail = m[1]
        actual = net(ln, point)
        if actual is None or set(pad_ids[rail]) != {actual}:
            errors.append(f"{k} does not reach all {rail} frame accesses")
        external[k] = actual
    require(len(external) == 24, "expected 24 power bonds")
    return {"scope": "DW padframe analog and power interface connectivity only", "top": CHIP,
            "wrapper_transform_nm": str(offset), "frame_accesses": access_counts,
            "pad_master": GPIO, "protected_path": "PAD through two sky130_fd_io__res75only_small elements to PAD_A_ESD_0_H",
            "gpio_count": len(gpio), "analog": analog, "power": power, "supply_bonds": external,
            "errors": errors, "passed": not errors}


def run(args):
    output = args.output
    report = args.report or output.with_suffix(".json")
    require(output.suffix.lower() == ".gds", "use a new .gds output path")
    require(output.resolve() != report.resolve() and not output.exists() and not report.exists(),
            "use separate, new output and report paths")
    require(output.parent.is_dir() and report.parent.is_dir(), "missing output directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        scratch = Path(tmp) / "chip.gds"
        copied = assemble(args.harness, args.wrapper, scratch)
        gc.collect()
        result = verify(scratch, args.frame_def, args.macro_lef, args.plan)
        result["mapping"] = copied
        result["sha256"] = {"harness": digest(args.harness), "wrapper": digest(args.wrapper),
                            "assembly": digest(scratch)}
        with report.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
        if result["errors"]:
            for error in result["errors"]:
                print("ERROR", error, file=sys.stderr)
            return 1
        with scratch.open("rb") as src, output.open("xb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
    print("PASS 63 protected and 63 unprotected GPIO paths, 22 ESD terminals, 56 X2 analog shapes")
    print("PASS 24 supply bonds, 14 separate supply rails, 52 supply windows, 470 X2 supply shapes")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("harness", "wrapper", "frame_def", "macro_lef", "plan", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--report", type=Path)
    try:
        return run(parser.parse_args())
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        print(f"Assembly/check error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
