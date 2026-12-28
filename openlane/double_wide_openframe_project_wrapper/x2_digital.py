"""Place reset and scan buffers, buffer TM and split overloaded CTS leaves.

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

    # Post-extraction limits on the 512x512 wrapper: the reset driver needs
    # a short output branch, and the scan inputs need shorter pad branches.
    # Reuse existing buffers. Verify their connections before moving them.
    macro = block.findInst("mprj.u_wb_slave")
    reset = block.findInst("mprj.u_macro_rst_buf")
    if (not reset or reset.findITerm("A").getNet().getName() != "gpio_in[54]"
            or any(macro.findITerm(port).getNet().getName() != reset.findITerm("X").getNet().getName()
                   for port in ("wb_rst_i", "user_rst"))):
        raise RuntimeError("Unexpected X2 reset topology after CTS")
    moves = [(reset, 2714000, 481440)]
    for gpio, pin, x in ((49, "ScanInDR", 1640360), (58, "ScanInCC", 3916440)):
        net = block.findNet(f"gpio_in[{gpio}]")
        scan = [p.getInst() for p in net.getITerms()
                if p.getMTerm().getName() == "A" and p.getInst().findITerm("X")
                and p.getInst().findITerm("X").getNet().getName() == macro.findITerm(pin).getNet().getName()]
        if len(scan) != 1:
            raise RuntimeError(f"Expected one input buffer between GPIO {gpio} and {pin}")
        moves.append((scan[0], x, 315520))
    for cell, x, y in moves:
        print("Placing", cell.getName(), "near", x, y, "nm before legalization")
        cell.setLocation(x, y)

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
