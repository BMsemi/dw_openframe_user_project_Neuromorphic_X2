"""X2 GEN1 joined pad pairs and distributed taps in integer nm."""
import argparse
import json
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


WEST = ("Vbias", "Iref", "Vcomp", "Bias_comp2", "dc_bias")
NORTH = ("VCC_SNEAK", "Vcc_read", "Vcc_set", "Vcc_wl_read",
         "Vcc_wl_set", "Vcc_wl_reset")
SPACE = {"met2": 200, "met3": 400, "met4": 400, "met5": 1700,
         "via2": 200, "via3": 200, "via4": 800}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _nm(s):
    n = Decimal(s) * 1000
    _require(n == int(n), f"coordinate below 1 nm: {s}")
    return int(n)


def _lef(path, origin):
    source = Path(path).read_text()
    _require(re.search(r"\bMACRO\s+Neuromorphic_X2_wb\s", source),
             "expected Neuromorphic_X2_wb")
    dims = re.search(r"\bSIZE\s+([\d.]+)\s+BY\s+([\d.]+)", source)
    _require(dims and tuple(map(_nm, dims.groups())) == (3900000, 3750000),
             "expected GEN1 3900 x 3750 um macro")
    ox, oy = origin
    ports = {}
    for name in WEST + NORTH:
        pat = r"\bPIN\s+%s\s+(.*?)\bEND\s+%s\b" % (name, name)
        match = re.search(pat, source, re.S)
        _require(match, f"missing X2 pin {name}")
        pin = match.group(1)
        boxes = re.findall(r"\bLAYER\s+(\w+)\s*;\s*RECT\s+([^;]+);", pin)
        _require(len(boxes) == len(re.findall(r"\bRECT\b", pin)) > 0,
                 f"unsupported pin geometry: {name}")
        ports[name] = []
        for layer, rect in boxes:
            l, b, r, t = map(_nm, rect.split())
            if name in WEST:
                _require(layer == "met3" and l == 0 and r == 3900000 and t-b in (1130, 1300),
                         f"bad west landing {name}: {rect}")
                ports[name].append((oy+(t+b)//2, max(t-b, 1200)))
            else:
                _require(layer == "met4" and b == 587070 and t == 3750000 and r-l == 3100,
                         f"bad north landing {name}: {rect}")
                ports[name].append((ox+(l+r)//2, r-l))
        ports[name].sort()
    _require(sum(map(len, ports.values())) == 56, "expected 56 X2 analog ports")
    return ports


def _frame(path):
    data = Path(path).read_text()
    _require(re.search(r"UNITS\s+DISTANCE\s+MICRONS\s+1000\s*;", data),
             "expected 1000 DBU/um DEF")
    die = re.search(r"DIEAREA\s*\(\s*0\s+0\s*\)\s*\(\s*(\d+)\s+(\d+)\s*\)", data)
    _require(die, "invalid frame outline")
    pins = {}
    for name, desc in re.findall(r"(?m)^\s*-\s+(\S+)\s+\+\s+NET\s+([^;]+);", data):
        match = re.search(r"\+\s+LAYER\s+(met[2-5])\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)"
                          r"\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*\+\s+(?:PLACED|FIXED)"
                          r"\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+N\b", desc)
        if match:
            x1,y1,x2,y2,x,y = map(int, match.groups()[1:])
            pins[name] = (match.group(1), (x1+x, y1+y, x2+x, y2+y))
    return tuple(map(int, die.groups())), pins


def _near(a, b, distance):
    return (a[0] < b[2]+distance and a[2]+distance > b[0]
            and a[1] < b[3]+distance and a[3]+distance > b[1])


class _Grid:
    """Layer-indexed spatial hash for the live PDN, ports and accepted routes."""
    def __init__(self):
        self.cells = defaultdict(list)

    @staticmethod
    def _keys(layer, box, margin):
        for x in range((box[0]-margin)//50000, (box[2]+margin)//50000+1):
            for y in range((box[1]-margin)//50000, (box[3]+margin)//50000+1):
                yield (layer, x, y)

    def add(self, layer, box, owner=None):
        if layer in SPACE:
            for key in self._keys(layer, box, 0):
                self.cells[key].append((box, owner))

    def conflict(self, layer, box, net):
        gap = SPACE[layer]
        for key in self._keys(layer, box, gap):
            for other, owner in self.cells.get(key, ()):
                if owner != net and _near(box, other, gap):
                    return layer, box, other, owner
        return None


def _vertical(x, y0, y1, width):
    return [x-width//2, min(y0,y1), x+width//2, max(y0,y1)]


def _horizontal(y, x0, x1, width):
    return [min(x0,x1), y-width//2, max(x0,x1), y+width//2]


def _array(layer, x, y, cols, rows):
    # The OpenDB adapter instantiates one standard tech via per cut.
    size = 800 if layer == "via4" else 200
    for col in range(cols):
        for row in range(rows):
            cx = x + size*(2*col-cols+1)
            cy = y + size*(2*row-rows+1)
            yield layer, [cx-size//2, cy-size//2, cx+size//2, cy+size//2]


def _offsets(step, limit):
    yield 0
    for i in range(step, limit+1, step):
        yield i
        yield -i


def plan(lef_path, def_path, origin_nm, obstacles, pad_map):
    """Return {pin: {pads: [index,index], shapes: {layer: [box,...]}}}.

    obstacles is a mapping of layer names to [xl,yl,xh,yh] rectangles from
    the existing grid and any additional feed wires. Input names use met2
    through met5 or via2 through via4. No EDA-specific Python packages needed.
    """
    _require(set(pad_map) == set(WEST + NORTH), "wrong X2 analog pin set")
    _require(all(len(v) == 2 for v in pad_map.values()), "two pads per input")
    pad_owners = {f"analog_io[{i}]": pin for pin, pads in pad_map.items() for i in pads}
    _require(len(pad_owners) == 22, "duplicate analog pad")
    ports = _lef(lef_path, origin_nm)
    (die_x, die_y), frame = _frame(def_path)
    mx, my = origin_nm
    top = my + 3750000
    macro = [mx, my, mx+3900000, top]
    grid = _Grid()
    for layer, boxes in (obstacles or {}).items():
        for box in boxes:
            grid.add(layer, box)
    for label, (layer, box) in frame.items():
        grid.add(layer, box, pad_owners.get(label))
    pads = {}
    # Do not enlarge or move any original frame port. Add only interior route
    # metal and read the pin center from the actual standard template.
    for label, name in pad_owners.items():
        layer,(l,b,r,t)=frame[label]
        if name in WEST:
            _require(layer=="met3" and l<=0<r and t-b>=600, f"bad west port {label}")
            pads[label]=(b+t)//2
        else:
            _require(layer=="met2" and b<die_y<=t and r-l>=500, f"bad north port {label}")
            pads[label]=(l+r)//2
    data=Path(lef_path).read_text()
    obstacles5=[]
    for section in data.split("OBS")[-1].split("LAYER")[1:]:
        if section.split()[0]!="met5":continue
        for rect in re.findall(r"RECT\s+([^;]+);",section):
            l,b,r,t=map(_nm,rect.split())
            obstacles5.append([mx+l,my+b,mx+r,my+t])
    _require(len(obstacles5)==3,"unrecognized M5 windows")
    for box in obstacles5:
        grid.add("met5",box,"X2 OBS")
    routes={n:{"pads":list(pad_map[n]),"shapes":{},"taps":[],"join":{}} for n in pad_map}

    def accept(n,items):
        for layer,box in items:
            _require(0<=box[0]<box[2]<=die_x and 0<=box[1]<box[3]<=die_y
                     and all(t%5==0 for t in box), f"{n} illegal {layer} {box}")
            if _near(box,macro,0):
                if layer in ("met4","via4"):
                    _require(n in NORTH and any(x-w//2<=box[0]<box[2]<=x+w//2 and
                             my+587070<=box[1]<box[3]<=top for x,w in ports[n]),
                             f"{n} landing outside its M4 pin")
                else:
                    _require(layer=="met5",f"Forbidden {n} {layer} crossing")
            c=grid.conflict(layer,box,n)
            _require(not c,f"{n} blocked: {c}")
            grid.add(layer,box,n)
            routes[n]["shapes"].setdefault(layer,[]).append(box)
    def put(n,l,b):accept(n,[(l,b)])
    def cut(n,l,x,y,c,r):accept(n,_array(l,x,y,c,r))
    def lane(n,y,left,right,w,margin=18000):
        for dy in _offsets(250,margin):
            box=_horizontal(y+dy,left,right,w)
            if not grid.conflict("met5",box,n):
                put(n,"met5",box)
                return y+dy
        raise ValueError(f"No legal M5 lane for {n} near {y}")
    def riser(n,x,ys,w=3200):
        put(n,"met4",_vertical(x,min(ys)-2000,max(ys)+2000,w))
    east=mx+3900000
    # Each west pair first joins on its own M4 conductor in the west
    # clearance. Two M5 lines distribute to both ends of every M3 stripe.
    for i,n in enumerate(WEST):
        left=mx-5000-4200*i
        right=east+23000+4200*i
        bridge=140000+i*19000
        lift=22820 # center of the 2.40 um gap between the two stock rails
        pylist=[]
        for pad in pad_map[n]:
            py=pads[f"analog_io[{pad}]"]
            put(n,"met3",_horizontal(py,0,lift+800,1300))
            cut(n,"via3",lift,py,4,3)
            for shift in _offsets(250,65000):
                y=py+shift
                stub=_vertical(lift,min(py,y)-800,max(py,y)+800,1600)
                line=_horizontal(y,lift-800,bridge+1600,1600)
                if not grid.conflict("met4",stub,n) and not grid.conflict("met5",line,n):
                    break
            else:raise ValueError(f"No legal pad entry at {n}/{pad}")
            put(n,"met4",stub)
            put(n,"met5",line)
            cut(n,"via4",lift,y,1,1)
            cut(n,"via4",bridge,y,2,1)
            pylist.append(y)
        # Both pad-via arrays lie on this one conductor before the two
        # branches leave it. Verify this even with the macro removed.
        levels=[lane(n,my+y+6200*i,bridge-1600,right+1600,3200)
                for y in (1100000,2450000)]
        riser(n,bridge,pylist+levels)
        routes[n]["join"]={"layer":"met4","axis_nm":bridge,"entries_nm":pylist,"outputs_nm":levels}
        for y in levels:
            for x in (bridge,left,right):cut(n,"via4",x,y,2,2)
        for x in (left,right):
            riser(n,x,levels+[y for y,w in ports[n]])
        for y,w in ports[n]:
            put(n,"met3",_horizontal(y,left-1600,mx,w))
            put(n,"met3",_horizontal(y,east,right+1600,w))
            for x in (left,right):
                cut(n,"via3",x,y,8,3)
                routes[n]["taps"].append([x,y])

    # Join the two north pads before either side rail feeds the macro.
    # Each side rail then drives six crossbars. Only pin metal receives
    # vias. No landing uses the obstructed part of M4 or any M5 OBS.
    for i,n in enumerate(NORTH):
        sneak=n=="VCC_SNEAK"
        w3,w4,bus=(3000,3000,4000) if sneak else (1300,1600,3200)
        left,right=mx-44000-4200*i,east+44000+4200*i
        join_y=top+100000+7800*i
        launches=[]
        for pad in pad_map[n]:
            px=pads[f"analog_io[{pad}]"]
            py=die_y-6500
            for dx in _offsets(250,90000):
                x=px+dx
                items=[("met2",_vertical(px,py-1500,die_y,500)),
                       ("met3",_horizontal(py,min(px-250,x-w4//2),max(px+250,x+w4//2),w3)),
                       ("met4",_vertical(x,join_y-bus//2,py+w4//2,w4))]
                if not any(grid.conflict(l,b,n) for l,b in items):break
            else:raise ValueError(f"No legal north feeder {n}/{pad}")
            accept(n,items)
            cut(n,"via2",px,py,1,7 if sneak else 3)
            cut(n,"via3",x,py,7 if sneak else 4,7 if sneak else 3)
            cut(n,"via4",x,join_y,2 if sneak else 1,2)
            launches.append(x)
        put(n,"met5",_horizontal(join_y,min(launches+[left])-bus//2,
                                 max(launches+[right])+bus//2,bus))
        routes[n]["join"]={"layer":"met5","axis_nm":join_y,"entries_nm":launches,"outputs_nm":[left,right]}
        for x in (left,right):cut(n,"via4",x,join_y,2,2)
        levels=[]
        # Two levels in each wide opening. Keep the y-limits inside every
        # actual pin below. The narrow 15.86 um bottom sliver is unnecessary.
        for y in (1190000,1400000,2530000,2720000,3340000,3660000):
            level=lane(n,my+y+5800*i,left-1600,right+1600,bus)
            levels.append(level)
            for x in (left,right):
                cut(n,"via4",x,level,2,2)
            for x,w in ports[n]:
                put(n,"met4",_horizontal(level,x-w//2,x+w//2,3200))
                cut(n,"via4",x,level,2,2)
                routes[n]["taps"].append([x,level])
        for x in [left,right]:riser(n,x,levels+[join_y])
    return routes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lef")
    parser.add_argument("frame_def")
    parser.add_argument("pad_map")
    parser.add_argument("output")
    parser.add_argument("--origin-nm", type=int, nargs=2, default=(1350000,600000))
    parser.add_argument("--obstacles", help="JSON map from layer to rectangles in nm")
    args = parser.parse_args()
    result = plan(args.lef, args.frame_def, args.origin_nm,
                  json.loads(Path(args.obstacles).read_text()) if args.obstacles else {},
                  json.loads(Path(args.pad_map).read_text()))
    Path(args.output).write_text(json.dumps(result, indent=2)+"\n")
