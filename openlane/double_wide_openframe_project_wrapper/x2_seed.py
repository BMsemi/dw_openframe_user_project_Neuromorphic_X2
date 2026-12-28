"""Seed X2 analog and supply feeds in the placed OpenDB database, in nm."""
import argparse
import json
from pathlib import Path
import re
import sys
from collections import defaultdict
import odb
import openroad

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from x2_merge_pads import merge_pads, load_map
from x2_plan import plan

SUPPLIES = {'VDDC1':'vccd1', 'VDDC2':'vccd2', 'VDDA1':'vdda', 'VDDA2':'vdda1', 'VSS':'vssd1'}
VIAS = {'via2':('M2M3_PR',200), 'via3':('M3M4_PR',200), 'via4':('M4M5_PR',800)}
LEF = HERE.parents[1] / 'lef/Neuromorphic_X2_wb.lef'
FRAME = HERE / 'pin_template.def'

def coords(box):
    return [box.xMin(), box.yMin(), box.xMax(), box.yMax()]

def metal_obstacles(block):
    """Restrict obstacle enumeration to PDN stripes and the upper via stacks."""
    obs = defaultdict(list)
    rails = defaultdict(list)
    for net in block.getNets():
        if net.getSigType() not in ('POWER','GROUND'):
            continue
        for wire in net.getSWires():
            for b in wire.getWires():
                if b.isVia():
                    via = b.getBlockVia() or b.getTechVia()
                    if via.getTopLayer().getName() in ('met3','met4','met5'):
                        lo = via.getBottomLayer().getName()
                        hi = via.getTopLayer().getName()
                        obs[hi].append(coords(b))
                        obs[lo].append(coords(b))
                    continue
                layer = b.getTechLayer().getName()
                if layer in ('met2','met3','met4','met5'):
                    r = coords(b)
                    obs[layer].append(r)
                    if layer == 'met5' and b.getWireShapeType() == 'STRIPE':
                        rails[net.getName()].append(r)
    return obs,rails

def add_shapes(block,tech,net,shapes):
    net.setSpecial()
    wire = odb.dbSWire.create(net,'FIXED')
    for layer, rects in shapes.items():
        for x,y,u,v in rects:
            if not (x<u and y<v) or any(i%5 for i in (x,y,u,v)):
                raise ValueError(f'{layer} invalid coordinates: {(x,y,u,v)}')
            if layer in VIAS:
                name,size = VIAS[layer]
                via = tech.findVia(name)
                if not via or u-x != size or v-y != size:
                    raise ValueError(f'{name} cut mismatch')
                shape = odb.dbSBox.create(wire,via,(x+u)//2,(y+v)//2,'STRIPE')
            else:
                shape = odb.dbSBox.create(wire,tech.findLayer(layer),x,y,u,v,'STRIPE')
            if not shape:
                raise RuntimeError(f'OpenDB rejected {layer} on {net.getName()}')

def east_power(block,tech,rails,origin):
    """Tie every horizontal macro supply stripe to a dedicated met4 collector in the halo."""
    left,bottom = origin
    edge = left + 3900000
    text = LEF.read_text()
    feeds = {}
    for index,(pin,net) in enumerate(SUPPLIES.items()):
        body = re.search(r'\bPIN\s+'+pin+r'\s+(.*?)\bEND\s+'+pin+r'\b', text, re.S)[1]
        ports = re.findall(r'LAYER met3\s*;\s*RECT\s+([^;]+);',body)
        if not ports:
            continue
        # Stay inside the macro halo, clear of the via ladders that feed
        # standard cell rails. Crossing those ladders on met3 causes shorts.
        x = edge + 3200 + 4000*index
        ys = sorted({(b+d)//2 for a,b,c,d in rails[net] if a<=x-800 and c>=x+800
                     and bottom<=b<d<=bottom+3750000 and d-b>=1600})
        if len(ys)<2:
            raise RuntimeError(f'No redundant met5 feeds for {net}')
        shapes = {'met3':[], 'via3':[],
                  'met4':[[x-800,bottom,x+800,bottom+3750000]],
                  'via4':[[x-400,y-400,x+400,y+400] for y in ys]}
        for row in ports:
            a,b,c,d = [round(1000*float(i)) for i in row.split()]
            if c!=3900000 or d-b<1000:
                raise ValueError(f'Unexpected supply landing {pin} {row}')
            y = bottom + ((b+d+5)//10)*5
            shapes['met3'].append([edge,bottom+b,x+800,bottom+d])
            rows = min(4,(d-b)//400)
            for i in range(4):
                for j in range(rows):
                    cx,cy = x-600+i*400,y-200*(rows-1)+j*400
                    shapes['via3'].append([cx-100,cy-100,cx+100,cy+100])
        add_shapes(block,tech,block.findNet(net),shapes)
        feeds[pin] = shapes
        print('East supply',pin,net,len(ports),'ports to',x)
    if sum(len(v['met3']) for v in feeds.values())!=161:
        raise ValueError('GEN1 requires 161 M3 power contacts')
    return feeds

def include_fixed_for_analysis(block,tech):
    """Expose the two pinless standard cells to PSM after writing the actual design.

    x2_fixed.json mirrors the GDS met3, met4 and via3 origin of each
    50 x 59 array. A changed cell requires fresh geometry extraction.
    """
    import hashlib
    fixed=json.loads((HERE/'x2_fixed.json').read_text())
    for name,d in fixed.items():
        path=HERE/'fixed_dont_change'/(name+'.gds')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=d['sha256']:
            raise ValueError(f'Unexpected fixed GDS {path}')
        inst=block.findInst(name)
        if inst.getOrient()!='R0':
            raise ValueError(name)
        dx,dy=inst.getLocation()
        shapes={k:[[dx+x,dy+y,dx+u,dy+v] for x,y,u,v in d[k]] for k in ('met3','met4')}
        shapes['via3']=[[dx+i,dy+j,dx+i+200,dy+j+200] for a,b in d['via3']
                        for i in range(a,a+20000,400) for j in range(b,b+23600,400)]
        add_shapes(block,tech,block.findNet(name.split('_')[1]),shapes)
        print('PSM only: included fixed GDS', name, len(shapes['via3']), 'via3 cuts')

def clear_fixed_cells(block):
    """The stock PDN adds these blocks after the tap/endcap step."""
    cells = [coords(block.findInst('dw_'+n+'_connection').getBBox()) for n in ('vccd1','vssd1')]
    def hit(a,b):
        return a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]
    moved=[]
    occupied=[]
    for inst in block.getInsts():
        if inst.getMaster().isBlock() or not inst.isFixed():
            continue
        box=coords(inst.getBBox())
        if box[2]<6700000:
            continue
        if any(hit(box,b) for b in cells):
            if not inst.getName().startswith(('PHY_EDGE_ROW_', 'TAP_TAPCELL_')):
                raise ValueError('Unexpected fixed conflict: '+inst.getName())
            x,y=inst.getLocation()
            status=inst.getPlacementStatus()
            inst.setPlacementStatus('PLACED')
            inst.setLocation(x-10*460,y)
            inst.setPlacementStatus(status)
            moved.append(coords(inst.getBBox()))
        else:
            occupied.append(box)
    for i,a in enumerate(moved):
        if any(hit(a,b) for b in cells+occupied+moved[:i]):
            raise ValueError(f'Endcap clearance conflict at {a}')
    print('Moved',len(moved),'peripheral endcap/tap cells 10 sites west')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('state',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    dest=args.output.resolve()
    dest.mkdir(exist_ok=True,parents=True)
    state=json.loads(args.state.read_text())
    t=openroad.Tech()
    design=openroad.Design(t)
    design.readDb(state['odb'])
    block=design.getBlock()
    tech=block.getTech()
    macro=block.findInst('mprj.u_wb_slave')
    if block.getDbUnitsPerMicron()!=1000 or macro.getOrient()!='R0':
        raise ValueError('Expected 1000 DBU/um and N orientation')
    origin=tuple(macro.getLocation())
    print('GEN1 placement',origin)
    for pin,net in SUPPLIES.items():
        if macro.findITerm(pin).getNet().getName()!=net:
            raise ValueError(f'{pin} expected on {net}')
    from x2_grid import build, PRIMARY, AUX
    from x2_plan import _Grid
    if {a.getMaster().getName() for a in block.getInsts() if a.getMaster().isBlock()} != {
        'Neuromorphic_X2_wb','dw_vccd1_connection','dw_vssd1_connection'}:
        raise ValueError("Unexpected macro set")
    for name,xy in [('dw_vccd1_connection',(6710515,4327510)),('dw_vssd1_connection',(6710515,2088510))]:
        if tuple(block.findInst(name).getLocation())!=xy:
            raise ValueError(f"Moved power connection {name}")
    # The two standard core rings are unchanged. Mark every other supply
    # before adding the separate straps for the X2 and spare frame ports.
    for n in PRIMARY+AUX:
        rail=block.findNet(n)
        rail.setSpecial()
        typ='GROUND' if n.startswith('vss') else 'POWER'
        rail.setSigType(typ)
        for term in rail.getBTerms():term.setSigType(typ)
    # Copy the December interior landing dimensions into OpenDB. Preserve
    # the original outward overlap, name, center and layer of each port.
    extended=0
    for term in block.getBTerms():
        if term.getName() in PRIMARY+AUX:continue
        pins=list(term.getBPins())
        if len(pins)!=1 or len(pins[0].getBoxes())!=1:raise ValueError(term.getName())
        b=list(pins[0].getBoxes())[0]
        x,y,u,v=coords(b)
        layer=b.getTechLayer()
        if x<0:u=2500
        elif y<0:v=2500
        elif u>6754630:x=6754630-2500
        elif v>4766630:y=4766630-2500
        else:raise ValueError(f'Not a boundary pin: {term.getName()}')
        odb.dbBPin.destroy(pins[0])
        p=odb.dbBPin.create(term)
        odb.dbBox.create(p,layer,x,y,u,v)
        p.setPlacementStatus('FIRM')
        extended+=1
    if extended!=1234:raise ValueError("Expected 1234 signal windows")
    print('Inward access',extended)
    clear_fixed_cells(block)
    mapping=load_map()
    nets=merge_pads(block,mapping)
    initial={}
    for n in PRIMARY:
        initial[n]=defaultdict(list)
        for w in block.findNet(n).getSWires():
            for b in w.getWires():
                if not b.isVia() and b.getTechLayer().getName() in ('met4','met5'):
                    initial[n][b.getTechLayer().getName()].append(coords(b))
    power=build(FRAME,LEF,origin,initial)
    for name,shapes in power.items():
        add_shapes(block,tech,block.findNet(name),shapes)
    (dest/'power_feeds.json').write_text(json.dumps(power))
    obs,rails=metal_obstacles(block)
    pwr=east_power(block,tech,rails,origin)
    (dest/'east_power.json').write_text(json.dumps(pwr))
    obs,_=metal_obstacles(block)
    print('Obstacle counts',{k:len(v) for k,v in obs.items()})
    routes=plan(LEF,FRAME,origin,obs,mapping)
    (dest/'x2_routes.json').write_text(json.dumps(routes,indent=2)+'\n')
    for pin,route in routes.items():
        add_shapes(block,tech,nets[pin],route['shapes'])
        print('Added',pin,mapping[pin],{k:len(v) for k,v in route['shapes'].items()})
    for kind,command in [('odb','write_db'),('def','write_def'),('nl','write_verilog'),('pnl','write_verilog -include_pwr_gnd')]:
        ext=kind+'.v' if kind in ('nl','pnl') else kind
        p=dest/(block.getName()+'.'+ext)
        design.evalTclString(f'{command} {p}')
        if not p.is_file() or not p.stat().st_size:
            raise RuntimeError(f'Cannot write {p}')
        state[kind]=str(p)
    include_fixed_for_analysis(block,tech)
    # Re-measure after the M3 supply feeders are present.
    metrics=state['metrics']
    metric='design__power_grid_violation__count'
    count=0
    for net in PRIMARY+AUX:
        key=metric+'__net:'+net
        report=dest/(net+'-grid-errors.rpt')
        report.write_text('violation type: check did not run\n')
        ret=design.evalTclString(f'catch {{check_power_grid -net {net} -error_file {report}}}')
        errors=report.read_text().count('violation type:')
        if str(ret)=='1' and not errors:
            raise RuntimeError(f'Power grid check failed on {net}')
        metrics[key]=errors
        count+=errors
        print('Power grid',net,'errors',errors)
    metrics[metric]=count
    (dest/'state.json').write_text(json.dumps(state,indent=2)+'\n')
    if count:
        raise RuntimeError(f'{count} disconnected grid nodes after seeding')
    print('X2_ROUTE_COMPLETE')

if __name__=='__main__':
    main()
