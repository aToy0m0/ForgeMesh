"""Measure a planar section of a finished assembly or pose. Coordinates in cm."""
import argparse
from html import escape
import itertools
import json
from pathlib import Path

from manifold3d import CrossSection
import numpy as np

from compare import world
from mesh import load,check
from solid import geometry,local


COLORS=("#267984","#e79b42","#575a8a","#819842","#3d689b","#ae6d99","#6d858d")


def cut(source,axis,at,groups=(),bounds=None):
    """Return nonempty sections in author-space millimeters. Keep openings hollow."""
    check(axis in ("x","y","z") and np.isfinite(at),"expected a finite cut position")
    # A left elevation keeps +X to the right. Negate the plane normal to
    # preserve handedness when placing that section on the horizontal plane.
    order={"x":[1,2,0],"y":[0,2,1],"z":[0,1,2]}[axis]
    sign=-1 if axis=="y" else 1
    clip=None
    if bounds is not None:
        r=np.asarray(bounds,float)*10
        check(r.shape==(4,) and np.isfinite(r).all() and (r[:2]<r[2:]).all(),"invalid crop")
        clip=CrossSection.square(r[2:]-r[:2]).translate(r[:2])
    doc,data=load(source)
    selected=set(groups)
    chunks={}
    for i,v,idx in world(doc,data):
        name=doc["nodes"][i]["name"]
        if not selected or name in selected:
            points=local(v)[:,order]*[1000.,1000.,sign*1000.]
            chunks.setdefault(name,[]).append(points[idx.reshape(-1,3)])
    check(not selected-set(chunks),"unknown section group")
    sections={}
    for name,triangles in chunks.items():
        section=geometry(np.vstack(triangles),name).slice(at*sign*10.)
        if clip is not None:
            section=section^clip
        if not section.is_empty():
            sections[name]=section
    check(sections,"plane or crop misses the selected groups")
    return sections


def path(section,color,title):
    rings=[]
    for polygon in section.to_polygons():
        ring=" ".join(f"{x:.7f},{-y:.7f}" for x,y in polygon)
        rings.append("M"+ring+"Z")
    return (f'<path fill="{color}" fill-rule="evenodd" d="{"".join(rings)}">'
            f'<title>{escape(title)}</title></path>')


def measure(source,destination,axis,at,groups=(),bounds=None):
    """Report areas within the crop only. Red regions belong to both groups."""
    dest=Path(destination)
    check(dest.suffix.lower()==".svg" and not dest.exists(),"expected a new SVG file")
    sections=cut(source,axis,at,groups,bounds)
    boxes=np.array([s.bounds() for s in sections.values()])
    x0,y0=boxes[:,:2].min(0)
    x1,y1=boxes[:,2:].max(0)
    if bounds is not None:
        x0,y0,x1,y1=np.asarray(bounds)*10.
    pad=.035*max(x1-x0,y1-y0)
    box=" ".join(f"{v:.7f}" for v in (x0-pad,-y1-pad,x1-x0+2*pad,y1-y0+2*pad))
    labels={"x":"YZ","y":"XZ","z":"XY"}[axis]
    extent=np.array([x1-x0,y1-y0])+2*pad
    w,h=np.maximum(1,np.rint(extent*1200/extent.max()).astype(int))
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{box}">',
         f'<title>{labels}  /  {axis.upper()} = {at:g} cm</title>']
    report=dict(axis=axis,at_cm=at,plane=labels,bounds_cm=[float(x)/10 for x in (x0,y0,x1,y1)],
                groups={},overlaps=[])
    for i,(name,section) in enumerate(sections.items()):
        color=COLORS[i%len(COLORS)]
        area=section.area()
        report["groups"][name]=dict(area_mm2=area,contours=section.num_contour(),color=color)
        svg.append(path(section,color,f"{name}  /  {area:.4f} mm²"))
    for a,b in itertools.combinations(sections,2):
        overlap=sections[a]^sections[b]
        if not overlap.is_empty() and overlap.area()>0:
            area=overlap.area()
            report["overlaps"].append(dict(pair=[a,b],area_mm2=area))
            svg.append(path(overlap,"#e33029",f"{a} × {b}  /  {area:.4f} mm²"))
    dest.parent.mkdir(exist_ok=True,parents=True)
    with dest.open("x",encoding="utf-8") as output:
        output.write("\n".join(svg+["</svg>",""]))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("--axis",choices=("x","y","z"),required=True)
    p.add_argument("--at",type=float,required=True,help="cut position along the selected axis")
    p.add_argument("--groups",nargs="+",default=())
    p.add_argument("--bounds",nargs=4,type=float,metavar=("U0","V0","U1","V1"))
    args=p.parse_args()
    try:
        result=dict(ok=True,**measure(**vars(args)))
    except (OSError,ValueError,RuntimeError,TypeError,KeyError,IndexError) as e:
        result=dict(ok=False,error=str(e))
    print(json.dumps(result,allow_nan=False))
    raise SystemExit(0 if result["ok"] else 1)
