"""Add secondary supply connections around the unchanged ChipFoundry grid.

Coordinates are nm. The primary supply connection cells already cover four
outer windows. Supply the two intervening opposite-net windows separately.
"""
import re
from collections import defaultdict
from x2_plan import _array, _vertical, _horizontal, _offsets, _near
from x2_power_feeds import _parse_ports, _center

AUX = ('vdda','vdda1','vccd2','vssd2','vddio','vssio','vssa1',
       'vccd','vssd','vssa','vdda2','vssa2')
PRIMARY = ('vccd1','vssd1')


def build(template, lef, origin, db_shapes):
    dx,dy,ports=_parse_ports(template)
    x0,y0=origin
    xe=x0+3900000
    nets={n:defaultdict(list) for n in AUX+PRIMARY}
    # Bounds are checked against the actual, snapped core ring.
    slots={}
    for name in PRIMARY:
        for layer in ('met4','met5'):
            i=int(layer=='met5')
            long=sorted(b for b in db_shapes[name][layer] if b[3-i]-b[1-i]>0.9*(dx if i else dy)
                        and b[i+2]-b[i]==20000)
            if len(long)!=2:
                raise ValueError('Expected both intact 20 um ring legs on '+name)
            slots[name,layer]=sorted(long,key=lambda b:b[i])
    wgap=(slots['vccd1','met4'][0][0]+slots['vssd1','met4'][0][2])//2
    egap=(slots['vccd1','met4'][1][2]+slots['vssd1','met4'][1][0])//2
    def array(n,layer,x,y,c,r):
        nets[n][layer].extend(b for _,b in _array(layer,x,y,c,r))
    def track(n,l,b):
        if not (0<=b[0]<b[2]<=dx and 0<=b[1]<b[3]<=dy) or any(t%5 for t in b):
            raise ValueError(f'{n} {l} off-grid {b}')
        nets[n][l].append(b)
    def stripe(n,y,w=3200):
        west,east,b,t,width=legs[n]
        track(n,'met5',_horizontal(y,west-width//2,east+width//2,w))
        for x in [west,east]:
            array(n,'via4',x,y,2,2)
    legs={}
    for i,n in enumerate(AUX):
        inset=[50100,55300,60500][i] if i<3 else 65300+3900*(i-3)
        w=3200 if i<3 else 2000
        west,east,b,t=inset,dx-inset,inset,dy-inset
        legs[n]=(west,east,b,t,w)
        for x in [west,east]:
            track(n,'met4',_vertical(x,b-w//2,t+w//2,w))
        for y in [b,t]:
            track(n,'met5',_horizontal(y,west-w//2,east+w//2,w))
            for x in [west,east]:
                array(n,'via4',x,y,w//1600,w//1600)
    # Feed all other frame terminals. Avoid the M1-to-M4 ladders on the
    # 20 um primary ring by changing layers in the gap between its legs.
    fixed=0
    for n,side,pad in ports:
        l,b,r,t=pad
        center=_center(b,t) if side in 'WE' else _center(l,r)
        if n in PRIMARY:
            if (n=='vccd1' and center>3000000) or (n=='vssd1' and center<3000000):
                fixed+=1
                continue
            leg=slots[n,'met4'][1]
            x=_center(leg[0],leg[2])
            track(n,'met3',_horizontal(center,x-3200,dx,6400))
            track(n,'met3',[dx-1200,b,dx,t])
            array(n,'via3',x,center,14,14)
            continue
        west,east,lower,upper,w=legs[n]
        if side in 'WE':
            launch,x=(wgap,west) if side=='W' else (egap,east)
            for d in _offsets(250,7800):
                y=center+d
                line=_horizontal(y,min(x,launch)-800,max(x,launch)+800,6400)
                if not any(_near(line,q,1700) for rail in PRIMARY for q in db_shapes[rail]['met5']):
                    break
            else: raise ValueError(f'Blocked M5 power access {n} {pad}')
            if side=='W':
                track(n,'met3',[0,b,1200,t])
                track(n,'met3',_horizontal(center,0,launch+800,6400))
            else:
                track(n,'met3',[dx-1200,b,dx,t])
                track(n,'met3',_horizontal(center,launch-800,dx,6400))
            track(n,'met4',_vertical(launch,min(center,y)-3200,max(center,y)+3200,1600))
            array(n,'via3',launch,center,3,14)
            track(n,'met5',line)
            for col in [launch,x]:array(n,'via4',col,y,1,4)
        else:
            launch,y=(6400,lower) if side=='S' else (dy-6400,upper)
            for d in _offsets(250,30000):
                x=center+d
                line=_vertical(x,min(launch,y)-800,max(launch,y)+800,6400)
                if not any(_near(line,q,450) for rail in PRIMARY for q in db_shapes[rail]['met4']):
                    break
            else: raise ValueError(f'Blocked M4 power access {n} {pad}')
            entry=max(l+3200,min(r-3200,x))
            track(n,'met3',[l,0,r,1200] if side=='S' else [l,dy-1200,r,dy])
            track(n,'met3',_vertical(entry,0 if side=='S' else launch-3200,
                                      launch+3200 if side=='S' else dy,6400))
            if entry!=x:
                track(n,'met3',_horizontal(launch,min(entry,x)-3200,max(entry,x)+3200,6400))
            track(n,'met4',line)
            array(n,'via3',x,launch,14,3)
            array(n,'via4',x,y,4,1)
    if fixed!=4:raise ValueError("Wrong primary pad structure")
    # Repeated M5 supply straps in the actual M5 routing windows. Only
    # land a via on an M4 pin belonging to this supply and spanning this row.
    source=lef.read_text()
    for k,(pin,n) in enumerate([('VDDA1','vdda'),('VDDA2','vdda1'),('VDDC2','vccd2')]):
        desc=re.search(r'\bPIN\s+'+pin+r'\s+(.*?)\bEND\s+'+pin+r'\b',source,re.S)[1]
        rects=[[round(float(c)*1000) for c in q.split()]
               for q in re.findall(r'LAYER met4\s*;\s*RECT\s+([^;]+);',desc)]
        rows=[1160000,1350000,2510000,2650000,3430000,3560000]
        counts=[0]*len(rects)
        for yy in rows:
            local_y=yy+k*6000
            y=y0+local_y
            stripe(n,y)
            for i,(l,b,r,t) in enumerate(rects):
                if b+1600<=local_y<=t-1600:
                    if r-l<3100:raise ValueError('Narrow supply contact')
                    array(n,'via4',x0+(l+r)//2,y,2,2)
                    counts[i]+=1
        if min(counts,default=2)<2:raise ValueError(f'Unserved met4 rail {pin}')
    return nets
