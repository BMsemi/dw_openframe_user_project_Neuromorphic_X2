"""Make an optional local tiled copy of the pinned SKY130A KLayout runset.

Only the execution mode for the hole, width and length queries changes.
The original rules, outputs, thresholds and input layers are preserved.
"""
import argparse
from hashlib import sha256
from pathlib import Path

SOURCE = "6cbb73fc445eae75e7827a7eaa94d79dd107205dbef28b01c9a15685746919e2"


def tiled_runset(raw):
    if sha256(raw).hexdigest() != SOURCE:
        raise ValueError("Unrecognized sky130A_mr.drc. Use the stock runset or the pinned PDK.")
    lines = raw.splitlines(keepends=True)
    # Execute the three expensive queries in 200 um windows with 2 um overlap.
    # Return to hierarchical mode for the rest of the original deck.
    for first, last in ((521, 521), (529, 530)):
        lines[first-1] = b"tiles(200.um)\ntile_borders(2.um)\n" + lines[first-1]
        lines[last-1] += b"deep\n"
    return b"".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = tiled_runset(args.source.read_bytes())
    with args.output.open("xb") as out:
        out.write(data)
    print("KLayout tiled runset", args.output, sha256(data).hexdigest())
