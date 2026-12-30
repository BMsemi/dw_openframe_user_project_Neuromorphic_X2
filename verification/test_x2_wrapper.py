"""Check the direct X2 wrapper, idle Wishbone pins and dual-pad connections."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
cfg = root / "openlane" / "double_wide_openframe_project_wrapper"
sys.path.insert(0, str(cfg))
from x2_merge_pads import load_map, validate_map


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="GEN1 hdl/beh_model/Neuromorphic_X2_wb_beh.v")
    args = parser.parse_args()
    pairs = load_map()
    validate_map(pairs)
    config = json.loads((cfg / "config.json").read_text())
    sdc = cfg / (config["DESIGN_NAME"] + ".sdc")
    if not all(config[key] == "dir::" + sdc.name for key in ("PNR_SDC_FILE", "SIGNOFF_SDC_FILE")):
        raise ValueError(f"Expected shared wrapper constraints in {sdc}")
    pads = [number for pair in pairs.values() for number in pair]
    if sorted(int(n) for n in re.findall(r"analog_io\[(\d+)\]", sdc.read_text())) != sorted(pads * 2):
        raise ValueError(f"Analog map does not match {sdc}")
    top = root / "verilog/rtl/double_wide_openframe_project_wrapper.v"
    wrapper = root / "verilog/rtl/x2_macro_wrapper.v"
    bb = root / "verilog/gl/Neuromorphic_X2_wb.v"
    subprocess.run(["iverilog", "-g2012", "-Wall", "-tnull", "-s",
                    "double_wide_openframe_project_wrapper", "-DUSE_POWER_PINS",
                    top, root / "verilog/rtl/CF_gpio_config.v", wrapper, bb], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        calls = []
        for i, (a, b) in enumerate(pairs.values()):
            calls.extend((f"    check_pair({i},{a},{b});", f"    check_pair({i},{b},{a});"))
        signals = ", ".join("dut.mprj.u_wb_slave." + p for p in reversed(pairs))
        (tmp / "x2_test_map.vh").write_text(
            "wire [10:0] analog_pins = {" + signals + "};\n"
            "task automatic check_all_pairs;\n  begin\n" +
            "\n".join(calls) + "\n  end\nendtask\n"
        )
        sim = tmp / "x2.vvp"
        subprocess.run(["iverilog", "-g2012", "-Wall", "-s", "x2_dual_pad_tb",
                        "-DUSE_POWER_PINS", "-DX2_SIM_PAD_SHORTS",
                        "-DNEUROMORPHIC_X2_WB_BEH_AS_RTL", "-I", tmp, "-o", sim,
                        top, root / "verilog/rtl/CF_gpio_config.v", wrapper,
                        args.model, root / "verification/x2_dual_pad_tb.sv"],
                       check=True)
        subprocess.run(["vvp", sim], check=True)


if __name__ == "__main__":
    main()
