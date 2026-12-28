"""Create an optional DRC-only GDS with repeated physical cells in arrays.

Instance names on the grouped physical-only cells are not preserved. Verify
the exact placement multiset and every cell's mask geometry after reloading.
Keep the original stream for assembly, extraction and release.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import klayout.db as db

PHYSICAL = ("__tapvpwrvgnd_", "__fill_", "__decap_")


def runs(values):
    """Yield (start, step, count) for runs of equal spacing."""
    first = previous = step = None
    count = 0
    for value in sorted(values):
        if count > 1 and value - previous != step:
            yield first, step, count
            count = 0
        if not count:
            first, step = value, 0
        elif count == 1:
            step = value - previous
        count += 1
        previous = value
    if count:
        yield first, step, count


def pack(original, path):
    layout = db.Layout()
    layout.read(str(original))
    top = layout.top_cell()
    rows = defaultdict(list)
    keep = []
    for inst in top.each_inst():
        if any(key in inst.cell.name for key in PHYSICAL):
            if inst.is_regular_array() or inst.is_complex():
                raise ValueError("Expected simple individual SKY130 filler placements")
            t = inst.trans
            rows[inst.cell_index, t.rot, t.disp.y].append(t.disp.x)
        else:
            keep.append((inst.cell_inst, inst.prop_id))
    groups = defaultdict(list)
    for (master, rot, y), xs in rows.items():
        for x, dx, n in runs(xs):
            groups[master, rot, x, dx, n].append(y)
    top.clear_insts()
    for inst, prop in keep:
        top.insert(inst, prop)
    arrays = 0
    for (master, rot, x, dx, nx), ys in groups.items():
        for y, dy, ny in runs(ys):
            if not (0 < nx < 32000 and 0 < ny < 32000):
                raise ValueError("Array size out of range")
            trans = db.Trans(rot % 4, rot >= 4, x, y)
            top.insert(db.CellInstArray(master, trans, db.Vector(dx, 0), db.Vector(0, dy), nx, ny))
            arrays += 1
    print("Physical placements", sum(map(len, rows.values())), "array records", arrays)
    layout.write(str(path))


def placements(cell):
    groups = defaultdict(list)
    for inst in cell.each_inst():
        for t in inst.cell_inst.each_trans():
            groups[inst.cell.name, t.rot, t.disp.y].append(t.disp.x)
    for xs in groups.values():
        xs.sort()
    return groups


def verify(original, path):
    a, b = db.Layout(), db.Layout()
    a.read(str(original))
    b.read(str(path))
    if a.dbu != b.dbu or a.cells() != b.cells() or a.top_cell().name != b.top_cell().name:
        raise ValueError("Layout header mismatch")
    if set(map(str, a.layer_infos())) != set(map(str, b.layer_infos())):
        raise ValueError("Layer list mismatch")
    for cell in a.each_cell():
        peer = b.cell(cell.name)
        if peer is None or placements(cell) != placements(peer):
            raise ValueError(f"Instance placement mismatch in {cell.name}")
        for i in a.layer_indices():
            layer = a.get_info(i)
            j = b.find_layer(layer)
            if j is None or not (db.Region(cell.shapes(i)) ^ db.Region(peer.shapes(j))).is_empty():
                raise ValueError(f"Shape mismatch in {cell.name} on {layer}")
            def labels(shapes):
                return sorted(str(shape.text) for shape in shapes.each() if shape.is_text())
            if labels(cell.shapes(i)) != labels(peer.shapes(j)):
                raise ValueError(f"Label mismatch in {cell.name} on {layer}")
    print("Verified all cell geometry, labels and expanded placements", sha256(path.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.suffix != ".gds":
        parser.error("Choose a new .gds path")
    with TemporaryDirectory(dir=args.output.parent) as work:
        candidate = Path(work) / "compact.gds"
        pack(args.original, candidate)
        verify(args.original, candidate)
        with args.output.open("xb") as file:
            file.write(candidate.read_bytes())


if __name__ == "__main__":
    main()
