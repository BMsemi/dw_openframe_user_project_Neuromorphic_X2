"""Simulate an OpenROAD unpowered wrapper netlist against the GEN1 X2 model.

Pass the raw .nl.v file, not the powered netlist. Only unconnected physical
fill, decap and tap instances are omitted from the temporary compile input.
No timing annotation is applied. Gate-level pad aliases are directional
Verilog assignments. The GDS extraction independently checks both pad paths.
"""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
cfg = root / "openlane" / "double_wide_openframe_project_wrapper"
sys.path.insert(0, str(cfg))
from x2_merge_pads import load_map, validate_map

PHYSICAL = re.compile(
    rb"\s*(sky130_(?:fd|ef)_sc_hd__(?:tapvpwrvgnd|decap|fill)_\d+)"
    rb"\s+\S+\s*\(\s*\)\s*;\s*"
)
ALIAS = re.compile(rb"\s*assign\s+analog_io\[(\d+)\]\s*=\s*analog_io\[(\d+)\]\s*;\s*")


def logical_netlist(source, target, pairs):
    digest = hashlib.sha256()
    dropped = Counter()
    kept = 0
    aliases = []
    with source.open("rb") as src, target.open("wb") as dst:
        for line in src:
            digest.update(line)
            physical = PHYSICAL.fullmatch(line)
            if physical:
                dropped[physical[1].decode()] += 1
                continue
            if line.lstrip().startswith(b"sky130_"):
                kept += 1
            edge = ALIAS.fullmatch(line)
            if edge:
                aliases.append((int(edge[2]), int(edge[1])))
            dst.write(line)
    print("Unpowered netlist SHA256", digest.hexdigest(), flush=True)
    print("Kept standard cells", kept, "omitted empty physical instances",
          dict(sorted(dropped.items())), flush=True)
    if not kept or sorted(aliases) != sorted(map(tuple, pairs.values())):
        raise ValueError(f"Expected a gate netlist with all 11 primary-to-mate aliases, got {aliases}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist", type=Path, help="OpenROAD .nl.v wrapper netlist")
    parser.add_argument("pdk", type=Path, help="Sky130A directory containing libs.ref")
    parser.add_argument("--model", type=Path, default=root / "verilog/beh_model/Neuromorphic_X2_wb_beh.v")
    args = parser.parse_args()
    std = args.pdk / "libs.ref/sky130_fd_sc_hd/verilog"
    pairs = load_map()
    validate_map(pairs)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        nl = work / "logical.nl.v"
        logical_netlist(args.netlist, nl, pairs)
        calls = [f"    check_pair({i},{a},{b});" for i, (a,b) in enumerate(pairs.values())]
        signals = ", ".join("`X2_INST ." + p for p in reversed(pairs))
        (work / "x2_test_map.vh").write_text(
            "wire [10:0] analog_pins = {" + signals + "};\n"
            "task automatic check_all_pairs;\n  begin\n" +
            "\n".join(calls) + "\n  end\nendtask\n"
        )
        sim = work / "gl.vvp"
        subprocess.run(["iverilog", "-g2012", "-s", "x2_dual_pad_tb",
                        "-DX2_GATE", "-DFUNCTIONAL", "-DUNIT_DELAY=#0",
                        "-DNEUROMORPHIC_X2_WB_BEH_AS_RTL", "-I", work, "-o", sim,
                        std / "primitives.v", std / "sky130_fd_sc_hd.v",
                        root / "verilog/gl/dw_vccd1_connection.v",
                        root / "verilog/gl/dw_vssd1_connection.v",
                        args.model, nl, root / "verification/x2_dual_pad_tb.sv"], check=True)
        subprocess.run(["vvp", sim], check=True)


if __name__ == "__main__":
    main()
