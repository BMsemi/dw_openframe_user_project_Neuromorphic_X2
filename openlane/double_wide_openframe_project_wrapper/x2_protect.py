"""Place local antenna protection on post-global-route digital sinks."""
from collections import defaultdict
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

    def add(master, name, xy):
        cell = odb.dbInst_create(block, master, name)
        cell.setLocation(*xy)
        cell.setPlacementStatus("PLACED")
        for terminal in cell.getITerms():
            rail = {"POWER": "vccd1", "GROUND": "vssd1"}.get(terminal.getSigType())
            if rail:
                terminal.connect(block.findNet(rail))
        return cell

    # The first RC extraction showed excessive loading on GPIO 49.
    # Translate the scan input buffer and its antenna diode together
    # by 10 global-route grid cells (150 placement sites).
    pad = block.findNet("gpio_in[49]")
    shift = 69000
    driver = next(t.getInst() for t in pad.getITerms() if t.getMTerm().getName() == "A")
    output = driver.findITerm("X").getNet()
    if driver.getName() != "wire58" or output.getName() != "net58":
        raise ValueError("Re-evaluate the scan input stage for this netlist")
    for pin in pad.getITerms():
        inst = pin.getInst()
        x, y = inst.getLocation()
        if y != 315520 or x not in (1742480, 1743400):
            raise ValueError("Changed GPIO 49 buffer or antenna site")
        inst.setLocation(x-shift, y)
        print("Moved", inst.getName(), x-shift, y)
    count = 0
    for net in (pad, output):
        for guide in list(net.getGuides()):
            box = guide.getBox()
            x1, y1 = box.xMin(), box.yMin()
            x2, y2 = box.xMax(), box.yMax()
            if y1 != 310500 or y2 != 317400:
                continue
            if x1 == 1745700 or x2 == 1745700:
                a = x1-shift if x1 >= 1738800 else x1
                b = x2-shift if x2 <= 1752600 else x2
                odb.dbGuide_create(net, guide.getLayer(), guide.getViaLayer(), odb.Rect(a,y1,b,y2))
                odb.dbGuide_destroy(guide)
                count += 1
    if count != 4:
        raise ValueError("Unexpected GPIO 49 guide topology")

    rows = defaultdict(list)
    for instance in block.getInsts():
        box = instance.getBBox()
        if box.yMin() < 600000:
            rows[box.yMin()].append((box.xMin(), box.xMax()))
    # Keep cell order fixed. Net checks prevent applying this ECO silently
    # to different Yosys numbering or an unrelated synthesized design.
    sites = [
        ("_0801_", "A1", "R", "mprj.u_ctrl.wr_frame_data_spi[7]"),
        ("_1300_", "D", "L", "_0395_"),
        ("_1383_", "D", "L", "_0475_"),
        ("_1391_", "D", "AUTO", "_0483_"),
        ("_0693_", "A1", "R", "mprj.rd_data_wb[9]"),
        ("_1309_", "D", "R", "_0404_"),
        ("_0676_", "A1", "R", "mprj.rd_data_wb[26]"),
        ("_1170_", "D", "AUTO", "_0275_"),
        ("_0718_", "A0", "AUTO", "mprj.u_wb_master.wb_dat_o[16]"),
        ("_0671_", "A1", "AUTO", "mprj.rd_data_wb[31]"),
    ]
    for i, (name, term, side, expected) in enumerate(sites):
        cell = block.findInst(name)
        pin = cell and cell.findITerm(term)
        net = pin and pin.getNet()
        if not net or net.getName().replace("\\", "") != expected:
            raise ValueError(f"Expected {name}/{term} on {expected}. Recheck antenna targets.")
        assert cell.getMaster().getName().startswith("sky130_fd_sc_hd__")
        assert net.getSigType() == "SIGNAL"
        x, y = cell.getLocation()
        dx = cell.getMaster().getWidth() if side == "R" else -920
        if side == "AUTO":
            # Stay in the global router's M1 guide. Each adjacent row flips
            # orientation and every site is on the 460 nm placement grid.
            ok,px,py = cell.findITerm(term).getAvgXY()
            assert ok
            ranges = [g.getBox() for g in net.getGuides() if g.getLayer().getName() == "met1"]
            options = []
            for r in range(-5,6):
                v = y + 2720*r
                if v < 50000 or v > 594000:
                    continue
                for isite in range(-32,42):
                    site = x + 460*isite
                    if all(site+920<=lo or site>=hi for lo,hi in rows[v]) and any(
                            rect.xMin()<=site+460<=rect.xMax() and rect.yMin()<=v+1360<=rect.yMax() for rect in ranges):
                        weight = 1600
                        options.append((abs(v+1360-py)+abs(site+460-px)+abs(r)*weight,site,v,r))
            if not options:
                raise ValueError("No free diode site for " + name)
            _,u,v,r = min(options)
            flip = {"MX":"R0","R0":"MX","MY":"R180","R180":"MY"}
            orient = flip[cell.getOrient()] if r%2 else cell.getOrient()
            x,dx,y = u,0,v
        else:
            orient = cell.getOrient()
        for offset in range(0, 128):
            u = x + dx + (1 if side == "R" else -1)*460*offset
            if all(u+920 <= lo or u >= hi for lo,hi in rows[y]):
                break
        else:
            raise RuntimeError("No local row site")
        rows[y].append((u, u+920))
        diode = add(db.findMaster("sky130_fd_sc_hd__diode_2"),
                    "x2_local_ant_" + str(i), (u, y))
        diode.setOrient(orient)
        diode.setLocation(u, y)
        print("Diode site", u,y,offset)
        diode.findITerm("DIODE").connect(net)
        print("Added local antenna cell to", name, term, net.getName())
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
    print("X2_PROTECT_COMPLETE")


if __name__ == "__main__":
    main()
