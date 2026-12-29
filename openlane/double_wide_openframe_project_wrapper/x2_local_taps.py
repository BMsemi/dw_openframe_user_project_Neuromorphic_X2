"""Contact isolated cell wells on the standalone X2 reference after global routing.

This site and spacing policy is specific to the sparse SKY130 HD reference.
Revisit well ties and placement legalization after adding customer cells.
"""
import argparse
import json
from pathlib import Path

import odb
import openroad


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(exist_ok=True, parents=True)
    state = json.loads(args.state.read_text())
    tech = openroad.Tech()
    design = openroad.Design(tech)
    design.readDb(state["odb"])
    block = design.getBlock()
    db = tech.getDB()

    # A CTS dummy sinks a clock without driving anything in this wrapper.
    dummy = block.findInst("clkload0")
    if dummy:
        assert dummy.getMaster().getName() == "sky130_fd_sc_hd__inv_6"
        assert dummy.findITerm("Y").getNet() is None
        odb.dbInst_destroy(dummy)
        print("Removed open-output CTS dummy")
    # Keep the unused scalar output visible to Netgen, just as the
    # unconnected Wishbone data bus is. No sink, load, route or frame pin.
    ack = block.findInst("mprj.u_wb_slave").findITerm("wbs_ack_o")
    assert ack.getIoType() == "OUTPUT"
    if ack.getNet() is None:
        ack.connect(odb.dbNet_create(block, "X2_unloaded_ack"))
    assert len(ack.getNet().getITerms()) == 1 and not list(ack.getNet().getBTerms())
    rows = {}
    for c in block.getInsts():
        if not c.getMaster().getName().startswith("sky130_fd_sc_hd__"):
            continue
        b = c.getBBox()
        rows.setdefault(b.yMin(), []).append((b.xMin(), b.xMax(), c))
    site = 460
    tap = db.findMaster("sky130_fd_sc_hd__tapvpwrvgnd_1")
    assert tap.getWidth() == site
    taps = []
    def contact(x, y, neighbor):
        name = "X2_PWR_TAP_%03d" % len(taps)
        taps.append((x,y))
        cell = odb.dbInst_create(block, tap, name)
        cell.setOrient(neighbor.getOrient())
        cell.setLocation(x,y)
        cell.setPlacementStatus("FIRM")
        for t in cell.getITerms():
            n = {"POWER": "vccd1", "GROUND": "vssd1"}[t.getSigType()]
            t.connect(block.findNet(n))
            t.setSpecial()

    for y, cells in sorted(rows.items()):
        cells.sort()
        last = -99999
        i = 0
        while i < len(cells):
            a,b,c = cells[i]
            i += 1
            if (c.getMaster().getName().endswith("__conb_1") and i < len(cells)
                and cells[i][2].getMaster().getName().endswith("__conb_1")
                and cells[i][0] - b <= site*6):
                # Closely spaced tie cells share a body contact between them.
                h,j,d = cells[i]
                i += 1
                shift = (h - b - site) // (2*site) * site
                c.setLocation(a+shift,y)
                d.setLocation(b+shift+site,y)
                contact(b+shift,y,c)
                start,stop = a+shift, b+shift+site+j-h
            else:
                while i < len(cells) and cells[i][0] == b:
                    b = cells[i][1]
                    i += 1
                contact(b,y,c)
                start,stop = a,b+site
            assert start - last >= 4*site, (y,start,last)
            last = stop
    print("Local supply and well ties:",len(taps))
    for command in ("check_placement -verbose",):
        err = design.evalTclString("catch {" + command + "} msg")
        print(command, err, design.evalTclString("set msg"))
        if str(err) != "0":
            raise RuntimeError(command)
    for view, cmd, ext in (("odb", "write_db", "odb"), ("def", "write_def", "def"),
                           ("nl", "write_verilog", "nl.v"),
                           ("pnl", "write_verilog -include_pwr_gnd", "pnl.v")):
        filename = out / (block.getName() + "." + ext)
        design.evalTclString(f"{cmd} {filename}")
        if not filename.is_file() or not filename.stat().st_size:
            raise RuntimeError(f"Cannot write {filename}")
        state[view] = str(filename)
    (out / "state.json").write_text(json.dumps(state, indent=2) + "\n")
    print("X2_TAPS_COMPLETE")


if __name__ == "__main__":
    main()
