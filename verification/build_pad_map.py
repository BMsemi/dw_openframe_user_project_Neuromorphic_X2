#!/usr/bin/env python3
"""Generate a portable, offline analog route viewer.

Run from the wrapper repository root with a route plan from x2_seed.py:
    python3 -B verification/build_pad_map.py path/to/x2_routes.json
Supply --grid path/to/grid.json to extract the ring outlines from a new OpenDB
geometry dump. This drawing is a route plan, not an extraction of the final GDS.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / 'openlane' / 'double_wide_openframe_project_wrapper'
IP = 'Neuromorphic_X2_wb'
sys.path.insert(0, str(CFG))
from x2_plan import _frame, _nm

# nm. Snapped ring leg bounds from the stock ChipFoundry core grid on this run.
# Each tuple gives west outer x, east outer x, south outer y and north outer y.
RINGS = {'vccd1': [24020, 6730620, 24800, 4740640],
         'vssd1': [1620, 6753020, 2400, 4763040]}


def ring_metal(grid, config):
    result = {}
    for net, (x, u, y, v) in RINGS.items():
        w = _nm(str(config['FP_PDN_CORE_RING_VWIDTH']))
        h = _nm(str(config['FP_PDN_CORE_RING_HWIDTH']))
        if grid:
            xs = [b for b in grid[net]['met4'] if b[2]-b[0] == w and b[3]-b[1] > 4000000]
            ys = [b for b in grid[net]['met5'] if b[3]-b[1] == h and b[2]-b[0] > 6000000]
            if len(xs) != 2 or len(ys) != 2:
                raise ValueError(f'Cannot locate {net} ring in the supplied grid')
            result[net] = sorted(xs) + sorted(ys)
        else:
            if (w, h) != (20000, 20000):
                raise ValueError('Primary ring configuration changed. Please supply --grid.')
            result[net] = [[x, y, x+w, v], [u-w, y, u, v],
                           [x, y, u, y+h], [x, v-h, u, v]]
    return result


def generate(routes, grid):
    config = json.loads((CFG / 'config.json').read_text())
    mapping = json.loads((CFG / 'x2_pad_map.json').read_text())
    if {k: v['pads'] for k, v in routes.items()} != mapping:
        raise ValueError('Route file does not match the current pad assignment')
    instance, = config['MACROS'][IP]['instances'].values()
    if instance['orientation'] != 'N':
        raise ValueError('Expected a GEN1 macro in orientation N')
    dx, dy = [_nm(str(t)) for t in instance['location']]
    lef = (ROOT / 'lef' / (IP + '.lef')).read_text()
    width, height = map(_nm, re.search(r'\bSIZE\s+([\d.]+)\s+BY\s+([\d.]+)', lef).groups())
    die, frame = _frame(CFG / 'pin_template.def')
    if list(die) != [6754630, 4766630] or (width, height) != (3900000, 3750000):
        raise ValueError('Unexpected wrapper or macro dimensions')

    def rect(s):
        l, b, r, t = map(_nm, s.split())
        return [dx+l, dy+b, dx+r, dy+t]

    def rects(block, layer):
        return [rect(r) for part in block.split('LAYER')[1:] if part.split()[0] == layer
                for r in re.findall(r'\bRECT\s+([^;]+);', part)]

    blocked = rects(lef.split('OBS')[-1], 'met5')
    pads = [frame[f'analog_io[{k}]'][1] for k in range(63)]
    sites = cuts = stripes = 0
    nets = {}
    for name, pad_ids in mapping.items():
        node = routes[name]
        join = node['join']
        north = join['layer'] == 'met5'
        target = 'met4' if north else 'met3'
        part = re.search(r'\bPIN\s+' + name + r'\s+(.*?)\bEND\s+' + name + r'\b', lef, re.S)[1]
        pins = sorted(rects(part, target))
        taps = node['taps']
        side = 'met2' if north else 'met3'
        if any(frame[f'analog_io[{p}]'][0] != side for p in pad_ids):
            raise ValueError(f'Unexpected pad layer for {name}')
        per_pin = Counter()
        for x, y in taps:
            centers = [i for i, (a, b, c, d) in enumerate(pins)
                       if ((a+c == 2*x and b <= y <= d) if north else b+d == 2*y)]
            if len(centers) != 1:
                raise ValueError(f'Cannot identify stripe at {x}, {y}')
            per_pin[centers[0]] += 1
        if len(per_pin) != len(pins) or len(set(per_pin.values())) != 1:
            raise ValueError(f'Unexpected tap count on {name}')
        shape = node['shapes']
        tap_via = 'via4' if north else 'via3'
        via_count = 0
        for x, y in taps:
            array = [(a, b, c, d) for a, b, c, d in shape[tap_via]
                     if abs(a+c-2*x) <= 2850 and abs(b+d-2*y) <= (2850 if north else 840)]
            nx = len({b[0] for b in array})
            ny = len({b[1] for b in array})
            if len(array) != nx*ny or not array or via_count not in [0, nx*ny]:
                raise ValueError(f'Unexpected {tap_via} pattern at {name} {x}, {y}')
            via_count = len(array)
        nets[name] = dict(node, pins=pins, array=[nx, ny], target=target)
        sites += len(taps)
        cuts += sum(len(v) for k, v in shape.items() if k.startswith('via'))
        stripes += len(pins)
    return dict(routes=nets, die=die, pins=pads, macro=[dx, dy, dx+width, dy+height],
                blocked=blocked, rings=ring_metal(grid, config),
                totals=[len(routes), len(set(sum(mapping.values(), []))), sites, stripes, cuts])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('routes', type=Path)
    p.add_argument('--grid', type=Path)
    p.add_argument('--output', type=Path, default=ROOT/'docs'/'X2_analog_map.html')
    args = p.parse_args()
    raw = args.routes.read_bytes()
    grid = json.loads(args.grid.read_text()) if args.grid else None
    payload = generate(json.loads(raw), grid)
    payload['digest'] = hashlib.sha256(raw).hexdigest()
    data = json.dumps(payload, ensure_ascii=True, separators=(',', ':')).replace('<', r'\u003c')
    args.output.write_bytes(TEMPLATE.replace('%%DATA%%', data).encode('utf-8'))
    print(args.output, payload['totals'], payload['digest'])


TEMPLATE = r'''<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>X2 · Analog routing plan</title>
<style>
:root{--paper:#f4f6f8;--ink:#12273a;--muted:#52667a;--line:#d9e1e8;--teal:#006c61;
--mint:#4de3c4;--gold:#ffcb64;--blue:#88bfff;--coral:#ff9275;--mono:Consolas,"SFMono-Regular",monospace}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:14px/1.45 "Segoe UI",system-ui,sans-serif}
main{margin:auto;max-width:1700px;padding:22px 34px 18px}
header,.row,.tools,.actions,.legend,.tapnav,.compact-title{display:flex;align-items:center;gap:10px}
header,.row,.tools{justify-content:space-between}header{margin-bottom:18px}
h1,h2,p{margin:0}h1{font-size:clamp(23px,2.05vw,36px);line-height:1.17;letter-spacing:-.045em;font-weight:650}
.tag{font-size:11px;text-transform:uppercase;letter-spacing:.14em;font-weight:700;color:var(--teal);margin-bottom:6px}
.metric{font-size:13px;color:var(--muted);padding:0 20px;border-left:1px solid #ccd6dd;font-variant-numeric:tabular-nums}
.metric:last-child{padding-right:0}.metric b{display:block;color:var(--ink);line-height:1.2;font-size:24px;font-weight:600}
.metrics{display:flex}.shell{display:grid;grid-template-columns:255px minmax(0,1fr);border:1px solid #cdd8e0;background:white;border-radius:16px;box-shadow:0 5px 17px #00182e06;overflow:hidden}
aside{padding:20px 16px 16px;display:flex;flex-direction:column;gap:10px;border-right:1px solid var(--line)}
aside h2{font-size:16px;font-weight:650}aside p{font-size:13px;color:var(--muted)}.menu{display:flex;flex-direction:column;gap:4px}
.band{color:#5b7285;font-size:10px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;margin:10px 7px 3px}
button,select{font:inherit;color:inherit;cursor:pointer;border:1px solid var(--line);background:white;border-radius:7px;transition:background .15s}
button{min-height:34px;font-size:13px;font-weight:600;padding:6px 12px}button:hover{background:#eef4f6}
:focus-visible{outline:3px solid #20acac;outline-offset:2px}
.menu button{display:flex;align-items:center;justify-content:space-between;padding:8px 9px;gap:6px;min-height:37px;text-align:left;
font-size:13.5px;border:1px solid transparent;font-weight:550}
.menu button span{font:12px var(--mono);color:#4e6376;white-space:nowrap}
.menu button[aria-pressed=true]{background:#e1f6ef;color:#005e54;border-color:#9fd8cd}
.menu button[aria-pressed=true] span{color:#005e54;font-weight:700}
.warning{font-size:12.5px;margin-top:auto;padding:13px 8px 1px;border-top:1px solid var(--line);line-height:1.48}
.warning strong{display:block;color:var(--ink);margin-bottom:3px}
section{min-width:0}.plot{position:relative;background:#091926;overflow:hidden}
canvas{position:relative;width:100%;display:block;height:clamp(410px,calc(100vh - 352px),835px);cursor:grab;touch-action:none}
canvas:focus-visible{outline-offset:-3px}canvas:active{cursor:grabbing}
.tools,.legend{background:#0f2233;color:#d4e3ed;min-height:46px;flex-wrap:wrap;padding:8px 17px;gap:8px;font-size:12px}
.tools{border-bottom:1px solid #23394b}.tools b{font:600 15px var(--mono);color:#fff}
#plotSub{color:#92abba;margin-left:9px}.tools button{font-size:12px;min-height:30px;background:#1a3145;border-color:#385065;padding:4px 10px}
.tools button:hover,.tools button[aria-pressed=true]{background:#294c60;border-color:#639b9f;color:white}
#zoom{font:12px var(--mono);min-width:47px;text-align:center}.actions{gap:5px;flex-wrap:wrap}
#minus,#plus{min-width:31px;font-size:17px;line-height:1}
.legend{min-height:43px;border-top:1px solid #23394b;gap:8px 15px;flex-wrap:wrap}
.legend span{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}.swatch{display:inline-block;border-radius:2px;width:17px;height:3px}
.hatch{background:repeating-linear-gradient(-45deg,#405970 0 1px,#24384b 1px 4px);height:11px;border:1px solid #52697e}
.dot{border-radius:50%;border:2px solid #fff;background:#0e2937;width:9px;height:9px}
.ring{border:1px solid #8397ad;height:9px;background:#425668}
#rings{display:flex;align-items:center;gap:5px;background:none;padding:2px 5px;min-height:auto;color:inherit;font-size:12px;border:1px solid #536b7c;font-weight:400}#rings:hover{background:#23405a}#rings[aria-pressed=false]{opacity:.55}
.detail{padding:16px 20px 18px}.compact-title{gap:9px;flex-wrap:wrap}
.detail h2{font-size:18px;font-weight:650;letter-spacing:-.018em}
#tapCount{background:#e1f6ef;color:#005e54;padding:3px 9px;font-weight:650;font-size:12px;border-radius:14px}
#description{font-size:13px;color:var(--muted);margin:4px 0 12px}.controls{display:flex;flex-wrap:wrap;align-items:center;gap:7px}
.tapnav{gap:3px}.tapnav button{padding-inline:9px}.tapnav select{height:34px;padding:0 8px;font-size:13px;font-weight:600}
.controls button[aria-pressed=true],.tapnav.active select{color:#fff;background:#006c61;border-color:#006c61}
.sizes{margin-top:11px;font-size:12px;color:var(--muted);display:flex;gap:6px 17px;flex-wrap:wrap}
.sizes b{color:var(--ink);font-weight:600}
footer{display:flex;justify-content:space-between;gap:18px;margin-top:12px;font-size:12px;color:#607184;flex-wrap:wrap}
footer code{font:12px var(--mono)}#mobile{display:none}#hint{color:#536a7e;font-size:12px}
@media(min-width:1550px) and (min-height:1000px){.shell{grid-template-columns:285px minmax(0,1fr)}.menu button{font-size:15px;min-height:45px}}
@media(max-width:1150px){main{padding:16px}.shell{grid-template-columns:220px minmax(0,1fr)}
aside{padding:16px 9px}.metric{padding:0 13px}.metric b{font-size:21px}.tools,.legend{padding:7px 12px}.detail{padding:14px}.menu button{font-size:13px}
#hint{display:none}#plotSub{display:none}canvas{height:clamp(407px,calc(100vh - 350px),670px)}}
@media(max-width:850px){main{padding:13px}.shell{display:block}.metrics{display:none}header{margin-bottom:13px}
aside{display:block;padding:12px 14px}.menu,aside h2,.intro{display:none}#mobile{display:flex;align-items:center;gap:10px}#net{flex:1;min-width:0;padding:7px;font-weight:600}
.warning{padding:9px 0 0;border:0;font-size:12px}.warning strong{display:inline;margin-right:6px}canvas{height:clamp(350px,68vw,570px)}
.tools{gap:8px}.tools b{display:none}.tools .actions{width:100%;justify-content:center}.legend{gap:8px 12px}.detail h2{font-size:16px}
footer{gap:4px}}@media(max-width:500px){main{padding:10px}.shell{border-radius:11px}.tag{font-size:10px}.tools button{padding:4px 7px}
.controls{gap:8px 5px}.controls button{font-size:12px;padding:5px 9px}.sizes{gap:5px 12px}.tools,.legend{padding:7px 9px}.legend{font-size:11px}
.tools .actions{gap:4px}.swatch{width:13px}.detail{padding:12px}.warning{font-size:11.5px}#tapCount{font-size:11px}.tools #zoom{min-width:38px}
canvas{height:317px}.legend span{gap:4px}.legend{gap:7px 10px}}
</style></head>
<body><main>
<header>
<div><div class="tag">GEN1 &nbsp; / &nbsp; 512 × 512 &nbsp; / &nbsp; Double-Wide OpenFrame</div><h1>X2 analog routing plan</h1></div>
<div class="metrics" id="totals"></div>
</header>
<div class="shell">
<aside>
<h2>Analog inputs</h2><p class="intro">Choose a signal to trace its paired GPIOs through the wrapper.</p>
<div id="mobile"><label for="net">Signal</label><select id="net"></select></div>
<nav class="menu" aria-label="Analog inputs" id="menu"></nav>
<p class="warning"><strong>Use one source per pair.</strong>The two protected pads are shorted on-chip. Current capacity and sharing require electrical verification.</p>
</aside>
<section>
<div class="tools">
<div><b id="signal"></b><span id="plotSub"></span></div>
<div class="actions">
<button id="others" aria-pressed="false">Other nets</button>
<button id="obs" aria-pressed="true">M5 OBS</button>
<button id="minus" aria-label="Zoom out">−</button><span id="zoom"></span><button id="plus" aria-label="Zoom in">+</button>
<button id="fit">Fit frame</button>
</div></div>
<div class="plot"><canvas id="map" role="img" aria-label="X2 analog route diagram" tabindex="0">Use the route buttons to inspect geometry.</canvas></div>
<div class="legend">
<span><i class="swatch" style="background:var(--blue)"></i>M2</span>
<span><i class="swatch" style="background:var(--coral)"></i>M3</span>
<span><i class="swatch" style="background:var(--gold)"></i>M4</span>
<span><i class="swatch" style="background:var(--mint)"></i>M5</span>
<span><i class="dot"></i>Tap</span><span><i class="swatch hatch"></i>M5 keepout</span>
<button id="rings" aria-pressed="true" title="Visible vccd1 and vssd1 core rings on M4 and M5"><i class="swatch ring"></i>Core rings</button></div>
<div class="detail">
<div class="row"><div class="compact-title"><h2 id="routeName"></h2><span id="tapCount"></span></div><span id="hint">Drag to pan · scroll to zoom · click a tap</span></div>
<p id="description"></p>
<div class="controls">
<button id="padA"></button><button id="padB"></button><button id="join">Pair join</button>
<div id="tapNav" class="tapnav"><button id="prev" aria-label="Previous tap">‹</button><select id="tap" aria-label="Select a tap"></select><button id="next" aria-label="Next tap">›</button></div>
<button id="detail">Inspect tap</button>
</div>
<div id="sizes" class="sizes"></div>
</div>
</section></div>
<footer><span id="source"></span><span id="hash"></span></footer>
</main>
<script>
"use strict";
const d=%%DATA%%;
const $=id=>document.getElementById(id), c=$("map"), ctx=c.getContext("2d");
const names=Object.keys(d.routes), [W,H]=d.die, [L,B,R,T]=d.macro;
const colors={met2:"#88bfff",met3:"#ff9275",met4:"#ffcb64",met5:"#4de3c4",via2:"#88bfff",via3:"#ff9275",via4:"#4de3c4"};
const fmt=n=>Number((n/1000).toFixed(3)).toLocaleString("en-US",{maximumFractionDigits:3,useGrouping:false});
const m=l=>l.replace("met","M"), mid=b=>[(b[0]+b[2])/2,(b[1]+b[3])/2];
const padPos=id=>{const [x,y]=mid(d.pins[id]);return [Math.min(W,Math.max(x,0)),Math.min(H,Math.max(y,0))]};
const hot=new Map();names.forEach(n=>d.routes[n].pads.forEach((p,i)=>hot.set(p,[n,i])));
let selected=names[0], w=1,h=1,base=1,z=1,cx=W/2,cy=H/2,mode="fit",cur=0,port=0,showRings=true,showOthers=false,showObs=true,targets=[],pattern,step;
const route=()=>d.routes[selected], north=()=>route().target==="met4", X=x=>w/2+(x-cx)*base*z, Y=y=>h/2+(cy-y)*base*z;
const clamp=(v,a,b)=>Math.min(Math.max(v,a),b);
const totals=d.totals;
$("totals").innerHTML=totals.map((x,i)=>'<div class="metric"><b>'+x.toLocaleString("en-US")+'</b>'+["Inputs","GPIOs","Tap sites","Stripes","Via cuts"][i]+'</div>').join("");
$("source").textContent="Route plan · Frame "+fmt(W)+" × "+fmt(H)+" µm · Symbols and lines enlarged at low zoom. Digital routing and secondary supplies omitted.";
$("hash").textContent="Plan SHA-256  "+d.digest.slice(0,12);$("hash").title=d.digest;
for(const side of ["met4","met3"]){
 const band=document.createElement("div");band.className="band";band.textContent=side==="met4"?"North  /  M4 stripes":"West  /  M3 stripes";$("menu").append(band);
 for(const n of names.filter(n=>d.routes[n].target===side)){
  const b=document.createElement("button");b.dataset.n=n;b.textContent=n;const pair=document.createElement("span");pair.textContent=d.routes[n].pads.join(" + ");b.append(pair);
  b.onclick=()=>select(n);$("menu").append(b);$("net").add(new Option(n+"   ·   "+pair.textContent,n));
 }
}
function rect(q,fill,min=0,edge=null){
 const s=base*z,u=Math.max(min,s*(q[2]-q[0])),v=Math.max(min,s*(q[3]-q[1]));
 const a=X((q[0]+q[2])/2)-u/2,b=Y((q[1]+q[3])/2)-v/2;
 if(a>w||b>h||a+u<0||b+v<0)return;
 if(fill){ctx.fillStyle=fill;ctx.fillRect(a,b,u,v)}
 if(edge){ctx.strokeStyle=edge;ctx.lineWidth=1;ctx.strokeRect(a,b,u,v)}
}
function line(x,y,a,b,color,dash=[]){
 ctx.strokeStyle=color;ctx.lineWidth=1;ctx.setLineDash(dash);
 ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(a,b);ctx.stroke();ctx.setLineDash([]);
}
function circle(x,y,r,fill,stroke=null,l=1.5){
 ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);ctx.fillStyle=fill;ctx.fill();
 if(stroke){ctx.lineWidth=l;ctx.strokeStyle=stroke;ctx.stroke()}
}
function label(x,y,s,color="#b2c7d9",size=11,bold=500,align="center"){
 ctx.font=bold+" "+size+"px Segoe UI, sans-serif";ctx.textBaseline="middle";ctx.textAlign=align;ctx.fillStyle=color;ctx.fillText(s,x,y);
}
function pill(x,y,s,col,align="center"){
 const size=w<470?10:11;ctx.font="600 "+size+"px Segoe UI, sans-serif";
 const width=ctx.measureText(s).width+16; x+=align==="left"?width/2:align==="right"?-width/2:0;
 x=clamp(x,width/2+4,w-width/2-4);y=clamp(y,14,h-14);
 ctx.fillStyle=col;ctx.beginPath();ctx.roundRect(x-width/2,y-10,width,20,5);ctx.fill();
 label(x,y,s,"#09202d",size,650);return [x,y,width];
}
function screenGrid(){
 ctx.clearRect(0,0,w,h);step=[1,2,5,10,20,50,100,200,500,1000,2000,5000,10000,20000,50000,100000,200000,500000,1000000,2000000].find(a=>a*base*z>=47);
 if(!step)return;
 const gap=base*z*step;
 for(let x=(X(0)%gap+gap)%gap;x<w;x+=gap)line(x,0,x,h,"#102433");
 for(let y=(Y(0)%gap+gap)%gap;y<h;y+=gap)line(0,y,w,y,"#102433");

}
function drawBase(){
 screenGrid();
 rect([0,0,W,H],"#142c3c66",0,"#4b6173");
 rect(d.macro,"#193248",0,"#6d8799");
 if(showObs)for(const b of d.blocked)rect(b,pattern,0);
 if(showRings)for(const [n,boxes] of Object.entries(d.rings))for(const b of boxes)rect(b,n==="vccd1"?"#64798c":"#435b70",.7);
 if(z<1.85){
  const x=(X(L)+X(R))/2,y=Y(B+265000);
  if(x>0&&x<w&&y>0&&y<h){
   label(x,y-(w<570?0:9),"X2   /   512 × 512","#d9e5ee",w<570?11:14,650);
   if(w>=570) label(x,y+10,fmt(R-L)+" × "+fmt(T-B)+" µm","#aac0d3",12,500);
  }
 }
 for(let i=0;i<d.pins.length;i++){
  const [a,b]=padPos(i),x=X(a),y=Y(b);
  if(x<0||y<0||x>w||y>h)continue;
  if(z<8){
   const fill=hot.has(i)?"#7f9ba9":"#3d5366";
   ctx.fillStyle=fill;ctx.fillRect(x-2.2,y-2.2,4.4,4.4);
  } else rect(d.pins[i],"#849cad",1);
  if(hot.has(i))targets.push([x,y,7,()=>select(hot.get(i)[0])]);
 }
}
function wires(q,on){
 ctx.globalAlpha=on?1:.2;
 for(const b of q.pins)rect(b,colors[q.target],on?1.5:1);
 for(const l of ["met2","met3","met4","met5"])for(const b of q.shapes[l]||[])rect(b,colors[l],on?1.75:.8);
 for(const l of ["via2","via3","via4"])for(const b of q.shapes[l]||[]){
  const size=(b[2]-b[0])*base*z;
  if(size>1.5)rect(b,"#0c1925",0,"#fbffff");
  else if(on&&z>4)rect(b,"#fff",1);
 }
 ctx.globalAlpha=1;
}
function markers(){
 const q=route(),j=q.join,vert=north(),tapR=w<560?2.25:3.3;
 const viaSize=(vert?800:200)*base*z;
 q.taps.forEach(([a,b],i)=>{
  const x=X(a),y=Y(b);if(x<-8||x>w+8||y<-8||y>h+8)return;
  if(viaSize<1.5){
   if(mode==="tap"&&cur===i)circle(x,y,9,"#fff3","#fff");
   circle(x,y,tapR,"#14273c","#fff",1.25);
  }
  targets.push([x,y,Math.max(7,Math.min(60,viaSize*2)),()=>{cur=i;tapZoom()}]);
 });
 const entries=j.entries_nm.map(a=>vert?[a,j.axis_nm]:[j.axis_nm,a]);
 const points=[...entries,...j.outputs_nm.map(a=>vert?[a,j.axis_nm]:[j.axis_nm,a])];
 points.forEach(([a,b],i)=>{
  const x=X(a),y=Y(b);if(x<-6||y<-6||x>w+6||y>h+6)return;
  if(viaSize<1.5)circle(x,y,i<2?3.7:2.6,i<2?"#091926":colors[j.layer],colors[j.layer],1.7);
  targets.push([x,y,8,()=>{port=i;joinZoom(i)}]);
 });
 for(const [i,k] of q.pads.entries()){
  const [a,b]=padPos(k);const x=X(a),y=Y(b);if(x<-1||x>w+1||y<0||y>h)continue;
  if(z<30){
   const small=w<550;
   const [oa,ob]=padPos(q.pads[1-i]);
   const dist=vert?x-X(oa):y-Y(ob), space=vert?(small?35:65):26;
   const adjust=Math.sign(dist)*Math.max(0,space-Math.abs(dist))/2;
   const [u,v,e]=pill(vert?x+adjust:x-(small?9:15),vert?y-(small?23:25):y+adjust,(small?"":"GPIO ")+k,"#edf6fa",vert?"center":"right");
   line(vert?u:u+e/2,vert?v+10:v,x,y,"#ebf5fc");circle(x,y,4.2,"#fff","#0e2637",1.7);
   targets.push([u,v,e/2,()=>padZoom(i),11]);
  }
  if(z>5)rect(d.pins[k],null,.5,"#fff");
 }
 if(mode==="fit"&&w>=550){
  const axis=j.axis_nm;
  if(vert){
   const x=X(j.outputs_nm[1]),y=Y(axis);
   line(x+3,y,x+15,y,"#9dd9de");pill(x+15,y,"M5 join",colors.met5,"left");
  }else{
   const x=X(axis),y=Y((Math.min(...j.entries_nm,...j.outputs_nm)+Math.max(...j.entries_nm,...j.outputs_nm))/2);
   line(x+2,y,x+18,y,"#eec473");pill(x+18,y,"M4 join",colors.met4,"left");
  }
 }
 if(mode==="tap"||mode==="join"||mode==="pad"){
  const p=mode==="tap"?q.taps[cur]:mode==="join"?points[port]:padSite(port);
  if(p){
   const prefix=mode==="tap"?"Tap "+(cur+1):mode==="pad"?"GPIO "+q.pads[port]:port<2?"GPIO "+q.pads[port]+" at join":"Distribution "+(port-1);
   const s=prefix+"    ·    ("+fmt(p[0])+", "+fmt(p[1])+") µm";
   ctx.font="12px Consolas, monospace";const measure=ctx.measureText(s).width;
   ctx.fillStyle="#082030f2";ctx.fillRect(10,10,Math.min(w-20,measure+26),29);
   label(20,24,s,"#eef8fa",w<500?10:12,600,"left");
   if(mode==="tap"){
    const x=X(p[0]),y=Y(p[1]),dx=(vert?1740:1700)*base*z,dy=(vert?1740:720)*base*z;
    if(x+dx>0&&x-dx<w&&y+dy>0&&y-dy<h){
     ctx.strokeStyle="#fff9";ctx.lineWidth=1;ctx.setLineDash([4,4]);ctx.strokeRect(x-dx,y-dy,dx*2,dy*2);ctx.setLineDash([]);
    }
   }
  }
 }
}
function draw(){
 targets=[];drawBase();if(showOthers)for(const n of names)if(n!==selected)wires(d.routes[n],false);
 wires(route(),true);markers();
 if(step){
  const span=base*z*step, x=w-16-span, y=h-12;
  ctx.fillStyle="#081b2acc";ctx.fillRect(x-7,y-24,span+14,32);
  line(x,y,x+span,y,"#bdd2e0");line(x,y-4,x,y+2,"#bdd2e0");line(x+span,y-4,x+span,y+2,"#bdd2e0");
  label(x+span/2,y-13,fmt(step)+" µm","#d7edf6",10);
 }
 $("join").textContent=mode==="join"?(port<2?"Entry "+(port+1):"Branch "+(port-1))+"  ›":"Pair join";
 $("join").setAttribute("aria-label",mode==="join"?"Next point on the join":"Inspect the pair join");
 $("zoom").textContent=Number(z.toFixed(z<10?1:0))+"×";
 $("tapNav").classList.toggle("active",mode==="tap");
 for(const id of ["padA","padB","join","detail"])$(id).setAttribute("aria-pressed",String(
  mode==="pad"&&id===(port?"padB":"padA")||mode==="join"&&id==="join"||mode==="tap"&&id==="detail"));
}
function jump(point,span,newMode){
 mode=newMode;cx=point[0];cy=point[1];z=clamp(Math.min(w,h)/(base*span),1,2000);
 draw();
}
function padSite(i){
 const q=route(),[a,b]=padPos(q.pads[i]);
 const cuts=q.shapes[north()?"via2":"via3"];
 const row=cuts.map(mid).filter(([x,y])=>north()?Math.abs(x-a)<900:Math.abs(y-b)<650&&x<L/2);
 const mean=axis=>row.reduce((s,p)=>s+p[axis],0)/row.length;
 return row.length?[mean(0),mean(1)]:[a,b];
}
function padZoom(i){port=i;jump(padSite(i),north()?17000:12000,"pad")}
function joinZoom(i=0){
 const j=route().join;port=i;
 const u=[...j.entries_nm,...j.outputs_nm][i];
 jump(north()?[u,j.axis_nm]:[j.axis_nm,u],11000,"join");
}
function tapZoom(){$("tap").value=cur;jump(route().taps[cur],10000,"tap")}
function fit(){cx=W/2;cy=H/2;z=1;mode="fit";draw()}
function select(n){
 selected=n;cur=0;port=0;$("net").value=n;
 for(const b of document.querySelectorAll("#menu button"))b.setAttribute("aria-pressed",String(b.dataset.n===n));
 const q=route(),vert=north(),j=q.join;
 const stripe=vert?q.pins[0][2]-q.pins[0][0]:q.pins[0][3]-q.pins[0][1];
 const ncuts=["via2","via3","via4"].reduce((v,k)=>v+(q.shapes[k]||[]).length,0);
 const widths=Array.from(new Set(q.shapes.met5.map(b=>fmt(b[3]-b[1])))).join(" / ");
 $("signal").textContent=n;
 $("plotSub").textContent="GPIO "+q.pads.join(" + ");
 $("routeName").textContent="GPIO "+q.pads.join(" + ")+"  →  "+n;
 $("tapCount").textContent=q.taps.length+" tap sites";
 $("padA").textContent="GPIO "+q.pads[0];$("padB").textContent="GPIO "+q.pads[1];
 $("description").textContent=vert?
 "The two north pads join on M5. Both side rails feed "+q.taps.length/q.pins.length+" crossbars through the three clear bands. Each crossbar taps all "+q.pins.length+" vertical M4 stripes.":
 "The two west pads join on M4. Two M5 crossbars feed both ends of each of the "+q.pins.length+" horizontal M3 stripes.";
 $("sizes").innerHTML=[["Pin width",fmt(stripe)+" µm"],["M5 width",widths+" µm"],["At each tap",q.array.join(" × ")+" "+(vert?"via4":"via3")],["Total cuts",ncuts],["Join",m(j.layer)+" · "+(vert?"Y ":"X ")+fmt(j.axis_nm)+" µm"]].map(([k,v])=>"<span>"+k+" <b>"+v+"</b></span>").join("");
 $("join").textContent="Pair join";$("join").title="Cycle through both entry points, then both distribution points";
 $("tap").replaceChildren();q.taps.forEach((p,i)=>$("tap").add(new Option("Tap "+(i+1)+" / "+q.taps.length,i)));
 c.setAttribute("aria-label",$("routeName").textContent+". "+$("description").textContent);
 fit();
}
function scale(f,x=w/2,y=h/2){
 const old=base*z;z=clamp(z*f,1,2000);const dif=1/old-1/(base*z);
 if(z===1){fit();return}
 cx+=(x-w/2)*dif;cy-=(y-h/2)*dif;mode="free";draw();
}
function resize(){
 const b=c.getBoundingClientRect(),ratio=window.devicePixelRatio||1;
 w=b.width;h=b.height;
 c.width=Math.round(w*ratio);c.height=Math.round(h*ratio);
 ctx.setTransform(ratio,0,0,ratio,0,0);
 const tile=document.createElement("canvas");tile.width=tile.height=9;
 const p=tile.getContext("2d");
 p.fillStyle="#213d53";p.fillRect(0,0,9,9);p.strokeStyle="#345369";p.beginPath();p.moveTo(0,9);p.lineTo(9,0);p.stroke();
 pattern=ctx.createPattern(tile,"repeat");
 base=Math.min((w-(w<550?85:141))/W,(h-74)/H);
 if(mode==="tap")tapZoom();else if(mode==="pad")padZoom(port);else if(mode==="join")joinZoom(port);else draw();
}
$("net").onchange=e=>select(e.target.value);
$("others").onclick=()=>{showOthers=!showOthers;$("others").setAttribute("aria-pressed",String(showOthers));draw()};
$("rings").onclick=()=>{showRings=!showRings;$("rings").setAttribute("aria-pressed",String(showRings));draw()};
$("obs").onclick=()=>{showObs=!showObs;$("obs").setAttribute("aria-pressed",String(showObs));draw()};
$("padA").onclick=()=>padZoom(0);$("padB").onclick=()=>padZoom(1);$("join").onclick=()=>joinZoom(mode==="join"?(port+1)%4:0);
$("fit").onclick=fit;$("minus").onclick=()=>scale(.625);$("plus").onclick=()=>scale(1.6);
$("detail").onclick=tapZoom;$("tap").onchange=e=>{cur=Number(e.target.value);tapZoom()};
$("prev").onclick=()=>{cur=(cur-1+route().taps.length)%route().taps.length;tapZoom()};
$("next").onclick=()=>{cur=(cur+1)%route().taps.length;tapZoom()};
const fromEvent=e=>{const b=c.getBoundingClientRect();return [e.clientX-b.left,e.clientY-b.top]};
let points=new Map(),moved=false,start=null;
function hit(x,y){
 let best=null,dist=Infinity;
 for(const [a,b,r,f,t] of targets){
  if(Math.abs(x-a)>r||Math.abs(y-b)>(t||r))continue;
  const q=Math.hypot(x-a,y-b);if(q<=dist){best=f;dist=q}
 }
 return best;
}
c.addEventListener("wheel",e=>{e.preventDefault();scale(Math.exp(-Math.max(-300,Math.min(300,e.deltaY))*.003),...fromEvent(e))},{passive:false});
c.onpointerdown=e=>{
 c.setPointerCapture(e.pointerId);const p=fromEvent(e);points.set(e.pointerId,p);
 if(points.size===1){start=p;moved=false}else moved=true;
};
c.onpointermove=e=>{
 const p=fromEvent(e),old=points.get(e.pointerId);
 if(!old){c.style.cursor=hit(...p)?"pointer":"grab";return}
 points.set(e.pointerId,p);
 if(points.size>1){
  const other=[...points].find(([a])=>a!==e.pointerId)[1];
  const distance=q=>Math.hypot(q[0]-other[0],q[1]-other[1]);
  scale(distance(p)/Math.max(1,distance(old)),(other[0]+p[0])/2,(other[1]+p[1])/2);return
 }
 if(!moved&&Math.hypot(p[0]-start[0],p[1]-start[1])<3)return;
 moved=true;mode="free";c.style.cursor="grabbing";
 cx=clamp(cx-(p[0]-old[0])/(base*z),0,W);cy=clamp(cy+(p[1]-old[1])/(base*z),0,H);
 draw();
};
c.onpointerup=e=>{
 points.delete(e.pointerId);c.style.cursor="grab";
 if(!moved&&points.size===0){const f=hit(...fromEvent(e));if(f)f()}
};
c.onpointercancel=e=>{points.delete(e.pointerId);moved=true};
c.ondblclick=e=>scale(3,...fromEvent(e));
c.onkeydown=e=>{
 if(e.key==="Home"||e.key==="Escape")fit();
 else if(e.key==="+"||e.key==="=")scale(1.5);
 else if(e.key==="-")scale(2/3);
 else if(e.key.startsWith("Arrow")){
  const dx=Number(e.key==="ArrowRight")-Number(e.key==="ArrowLeft");
  const dy=Number(e.key==="ArrowUp")-Number(e.key==="ArrowDown");
  cx=clamp(cx+dx*65/(base*z),0,W);cy=clamp(cy+dy*65/(base*z),0,H);mode="free";draw();
 }else return;
 e.preventDefault();
};
resize();select(selected);new ResizeObserver(resize).observe(c);
</script></body></html>
'''


if __name__ == '__main__':
    main()
