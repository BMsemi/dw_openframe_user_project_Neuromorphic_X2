#!/usr/bin/env python3
"""Lossless hierarchy-only DRC test stream for the X2 DW wrapper.

Individual filler instance names were removed in the arraying step. Filler patterns
are shared between repeated blocks. No mask is clipped or regenerated.
Compare with the original stream on readback.
"""
from array import array
from collections import Counter, defaultdict
import argparse
import gc
import hashlib
import json
from pathlib import Path
from time import monotonic
import klayout.db as db

# SKY130 row-pair and tap pattern in integer nm on this specific DW placement.
DX, DY = 25760, 5440
X0, Y0 = 69460, 587520
PREFIX = "X2DRCTILE_"


def physical(name):
    return any(k in name for k in ("__tapvpwrvgnd_", "__decap_", "__fill_"))


def runs(points):
    """Maximal adjacent occupied grid intervals."""
    start = prev = None
    for x in sorted(points):
        if prev is None or x != prev + 1:
            if prev is not None:
                yield start, prev - start + 1
            start = x
        prev = x
    if prev is not None:
        yield start, prev - start + 1


def arrays(parent, entries, dx, dy, x0=0, y0=0):
    """Rectangular repetition of whole identical child cells."""
    by_row = defaultdict(list)
    for x, y, idx in entries:
        by_row[idx, y].append(x)
    rectangles = defaultdict(list)
    for (idx, y), xs in by_row.items():
        for x, nx in runs(xs):
            rectangles[idx, x, nx].append(y)
    records = 0
    for (idx, x, nx), ys in rectangles.items():
        for y, ny in runs(ys):
            pos = db.Trans(x0 + x * dx, y0 + y * dy)
            if nx == ny == 1:
                parent.insert(db.CellInstArray(idx, pos))
            else:
                parent.insert(db.CellInstArray(idx, pos, db.Vector(dx, 0), db.Vector(0, dy), nx, ny))
            records += 1
    return records


def build(source, output, nx, ny):
    l = db.Layout()
    l.read(str(source))
    assert abs(l.dbu - 0.001) < 1e-12
    top = l.top_cell()
    assert not any(c.name.startswith(PREFIX) for c in l.each_cell())
    motif = defaultdict(list)
    keep = []
    total = 0
    for inst in top.each_inst():
        if not physical(inst.cell.name):
            keep.append((inst.cell_inst.dup(), inst.prop_id))
            continue
        assert not inst.is_complex() and inst.prop_id == 0
        master = inst.cell_index
        # Cell center is used only to choose a bucket. Geometry stays whole.
        width = int(inst.cell.name.rsplit("_", 1)[1]) * 460
        for t in inst.cell_inst.each_trans():
            x, y, r = t.disp.x, t.disp.y, t.rot
            assert r in (0, 2, 4, 6)
            col = (x + (-width//2 if r in (2, 6) else width//2) - X0) // DX
            row = (y - (2720 if r in (2, 4) else 0) - Y0) // DY
            motif[col, row].append((master, r, x - X0 - col * DX, y - Y0 - row * DY))
            total += 1
    top.clear_insts()
    for ref, prop in keep:
        top.insert(ref, prop)
    print("Filler, tap, decap instances", total, "other top instances", len(keep), flush=True)
    units, blocks, block_refs = {}, defaultdict(list), []
    for (col, row), contents in sorted(motif.items()):
        key = tuple(sorted(contents))
        if key not in units:
            c = l.create_cell(PREFIX + "PAIR_%05d" % len(units))
            units[key] = c.cell_index()
            for master, rot, x, y in key:
                c.insert(db.CellInstArray(master, db.Trans(rot % 4, rot >= 4, x, y)))
        blocks[col // nx, row // ny].append((col % nx, row % ny, units[key]))
    pair_count = len(motif)
    del motif
    block_types = {}
    paired_refs = 0
    for (col, row), contents in sorted(blocks.items()):
        key = tuple(sorted(contents))
        if key not in block_types:
            c = l.create_cell(PREFIX + "BLOCK_%05d" % len(block_types))
            block_types[key] = c.cell_index()
            paired_refs += arrays(c, key, DX, DY)
        block_refs.append((col, row, block_types[key]))
    records = arrays(top, block_refs, DX * nx, DY * ny, X0, Y0)
    stats = {"filler_instances": total, "other_top_instances": len(keep),
             "pair_masters": len(units), "pair_occurrences": pair_count,
             "unique_pair_contents": sum(map(len, units)),
             "block_masters": len(block_types), "pair_records_inside_blocks": paired_refs,
             "top_fill_records": records, "top_fill_occurrences": len(block_refs),
             "block_size_nm": [DX * nx, DY * ny]}
    print(json.dumps(stats), flush=True)
    l.write(str(output))
    return stats


def leaf_index(layout):
    """Expand only new, geometry-free tile wrappers into the original named cells."""
    buckets = defaultdict(list)
    cells = {c.cell_index(): c.name for c in layout.each_cell()}

    def visit(parent, tr):
        for inst in parent.each_inst():
            assert not inst.is_complex()
            name = cells[inst.cell_index]
            for local in inst.cell_inst.each_trans():
                pos = tr * local
                if name.startswith(PREFIX):
                    visit(inst.cell, pos)
                else:
                    buckets[name, pos.rot, pos.disp.y].append(pos.disp.x)
    visit(layout.top_cell(), db.Trans())
    for xs in buckets.values():
        xs.sort()
    return buckets


def digest(buckets):
    h = hashlib.sha256()
    for key in sorted(buckets):
        xs = buckets[key]
        h.update((json.dumps([*key, len(xs)]) + "\n").encode())
        x = array("q", xs)
        if __import__("sys").byteorder != "little":
            x.byteswap()
        h.update(x.tobytes())
    return h.hexdigest()


def verify(original, output):
    a, b = db.Layout(), db.Layout()
    a.read(str(original))
    b.read(str(output))
    assert a.dbu == b.dbu and a.top_cell().name == b.top_cell().name
    names = {c.name for c in a.each_cell()}
    assert names == {c.name for c in b.each_cell() if not c.name.startswith(PREFIX)}
    for c in b.each_cell():
        if c.name.startswith(PREFIX):
            assert all(c.shapes(i).is_empty() for i in b.layer_indices())
    left, right = leaf_index(a), leaf_index(b)
    if left != right:
        raise RuntimeError("Expanded cell names, orientations or placement coordinates differ")
    print("Matched every placed instance", sum(map(len, left.values())), flush=True)
    assert {(str(a.get_info(i))) for i in a.layer_indices()} == {str(b.get_info(i)) for i in b.layer_indices()}
    for c in a.each_cell():
        peer = b.cell(c.name)
        if c.name != a.top_cell().name:
            assert c.child_instances() == peer.child_instances() == 0
        for i in a.layer_indices():
            info = a.get_info(i)
            j = b.find_layer(info)
            sa, sb = c.shapes(i), peer.shapes(j)
            if sa.is_empty() and sb.is_empty():
                continue
            if not (db.Region(sa) ^ db.Region(sb)).is_empty():
                raise RuntimeError(f"Mask geometry differs in {c.name} {info}")
            texts = lambda s: Counter(str(q.text) for q in s.each() if q.is_text())
            if texts(sa) != texts(sb):
                raise RuntimeError(f"Label difference in {c.name} {info}")
    return {"expanded_transforms_matched": sum(map(len, left.values())),
            "canonical_placement_sha256": digest(left), "original_cells_checked": len(names),
            "shape_xor_differences": 0, "label_differences": 0,
            "gds_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "gds_bytes": output.stat().st_size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("arrayed", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--nx", type=int, default=5)
    parser.add_argument("--ny", type=int, default=21)
    opts = parser.parse_args()
    if not __debug__ or min(opts.nx, opts.ny) < 1:
        parser.error("Use a non-optimized interpreter and positive block counts")
    if opts.out.exists() or opts.out.with_suffix(".json").exists() or opts.out.suffix != ".gds":
        parser.error("Choose unused GDS and JSON output names")
    assert opts.out.resolve() not in (opts.original.resolve(), opts.arrayed.resolve())
    start = monotonic()
    stats = build(opts.arrayed, opts.out, opts.nx, opts.ny)
    gc.collect()
    stats.update(verify(opts.original, opts.out))
    stats["elapsed_seconds"] = round(monotonic()-start, 2)
    opts.out.with_suffix(".json").write_text(json.dumps(stats, indent=2) + "\n")
    print("PASS", stats, flush=True)


if __name__ == "__main__":
    main()
