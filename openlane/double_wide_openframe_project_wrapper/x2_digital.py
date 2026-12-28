"""Repair long TM access, overloaded CTS leaves and specific digital antenna sinks.

Run under OpenROAD Python on the post-CTS database, before global routing.
Only digital inputs may be moved to equivalent buffer outputs.
"""
import argparse
import json
from pathlib import Path

import odb
import openroad


def rewire(iterm, net):
    if iterm.getIoType() != "INPUT" or iterm.getSigType() in ("POWER", "GROUND"):
        raise RuntimeError("Only signal inputs can be redistributed")
    iterm.disconnect()
    iterm.connect(net)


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

    def add(master, name, xy):
        cell = odb.dbInst_create(block, master, name)
        cell.setLocation(*xy)
        cell.setPlacementStatus("PLACED")
        for terminal in cell.getITerms():
            rail = {"POWER": "vccd1", "GROUND": "vssd1"}.get(terminal.getSigType())
            if rail:
                terminal.connect(block.findNet(rail))
        return cell

    def buffer(master, name, xy, feed, sinks):
        cell = add(master, name, xy)
        cell.findITerm("A").connect(feed)
        net = odb.dbNet_create(block, name + "_out")
        cell.findITerm("X").connect(net)
        for pin in sinks:
            rewire(pin, net)
        print("Buffered", len(sinks), "loads on", feed.getName(), "at", xy)

    split = 0
    for cell in list(block.getInsts()):
        if not cell.getName().startswith("clkbuf_"):
            continue
        net = cell.findITerm("X").getNet()
        sinks = [t for t in net.getITerms() if t.getIoType() == "INPUT"]
        if len(sinks) <= 16:
            continue
        master = cell.getMaster()
        assert master.getName().startswith("sky130_fd_sc_hd__clkbuf_")
        sinks.sort(key=lambda t: (*t.getInst().getLocation(), t.getInst().getName()))
        moved = sinks[len(sinks)//2:]
        xy = moved[len(moved)//2].getInst().getLocation()
        feed = cell.findITerm("A").getNet()
        buffer(master, "x2_clk_copy_" + str(split), xy, feed, moved)
        split += 1
    print("Split", split, "overloaded clock leaves")
    tm = block.findInst("mprj.u_wb_slave").findITerm("TM")
    ok, x, y = tm.getAvgXY()
    assert ok and y < 605000
    buffer(db.findMaster("sky130_fd_sc_hd__clkbuf_16"), "x2_tm_feed",
           (x + 400000, 482000), tm.getNet(), [tm])

    # The failing mux input is on the write-frame bit 7 net.
    for i, (name, term) in enumerate([("_0801_", "A1")]):
        cell = block.findInst(name)
        net = cell.findITerm(term).getNet()
        assert "wr_frame_data_spi" in net.getName()
        x, y = cell.getLocation()
        diode = add(db.findMaster("sky130_fd_sc_hd__diode_2"),
                    "x2_protection_" + str(i), (x - 2000, y))
        diode.findITerm("DIODE").connect(net)
        print("Added diode to", net.getName())
    for command in ("detailed_placement", "check_placement -verbose"):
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
    print("X2_DIGITAL_COMPLETE")


if __name__ == "__main__":
    main()
