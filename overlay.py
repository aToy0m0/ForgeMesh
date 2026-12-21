"""Create an offline alignment review from a GLB, calibrated masks and optional sheet."""
import argparse
import base64
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from compare import views,camera_axes
from mesh import check,load
from studio import Scene,zup


def uri(data,kind="png"):
    return "data:image/"+kind+";base64,"+base64.b64encode(data).decode("ascii")


def png(image):
    buf=BytesIO()
    image.save(buf,format="PNG")
    return uri(buf.getvalue())


def render(scene,view,w,h):
    # Render at square pixels. The displayed frame uses the calibrated aspect.
    sx,sy=np.broadcast_to(np.array(view["px_per_unit"],float),(2,))
    right,down,eye=zup(camera_axes(view))
    x,y=view["origin"]
    center=right*((w/2-x)/sx)+down*((h/2-y)/sy)
    width=max(1,round(w*sy/sx))
    aa=2 if max(width,h)<=6000 and width*h<=7500000 else 1
    return scene.render(eye,(width,h),center=center,scale=sy,up=-down,bg="edf1f2",aa=aa,rays=6)


def overlay(source,config,output,sheet=None,language="en",title=None):
    source,output=Path(source),Path(output)
    check(output.suffix.lower()==".html" and not output.exists(),"need a fresh HTML file")
    check(language in ("en","ja"),"unknown language")
    doc,data=load(source)
    scene=Scene((doc,data))
    nodes=[n.get("name",str(i)) for i,n in enumerate(doc["nodes"])]
    check(len(nodes)<2**24,"too many nodes for a color ID map")
    payload=dict(title=title or source.stem,lang=language,nodes=nodes,views=[])
    if sheet is not None:
        with Image.open(sheet) as image:
            check(image.format in ("PNG","JPEG"),"expected a PNG or JPEG sheet")
            sw,sh=image.size
            payload["sheet"]=dict(w=sw,h=sh,url=uri(Path(sheet).read_bytes(),image.format.lower()))
    reports=[]
    for view,report,target,ids,diff in views(doc,data,config):
        h,w=target.shape
        tile=dict(report=report,w=w,h=h,scale=view["px_per_unit"],diff=png(diff))
        if sheet is not None:
            panel=view.get("panel",[])
            check(len(panel)==6 and all(type(v) is int and v>=0 for v in panel),"expected panel rectangle and offset")
            x,y,pw,ph,left,top=panel
            check(pw>0 and ph>0 and x+pw<=sw and y+ph<=sh and left+pw<=w and top+ph<=h,
                  "panel outside sheet or mask")
            tile["panel"]=panel
        else:
            tile["mask"]=png(Image.fromarray(np.where(target,80,241).astype("u1")))
        tile["render"]=png(render(scene,view,w,h))
        # Encode visible ownership including background (id zero).
        rgb=((ids[:,:,None]+1)>>np.array([0,8,16]))&255
        tile["owners"]=png(Image.fromarray(rgb.astype("u1")))
        payload["views"].append(tile)
        reports.append(report)
    check(reports,"expected at least one calibrated view")
    page=Path(__file__).with_name("overlay.html").read_text(encoding="utf-8")
    encoded=json.dumps(payload,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    with output.open("x",encoding="utf-8",newline="\n") as f:
        f.write(page.replace("<!-- comparison -->",encoded))
    return reports


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("config",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--sheet",type=Path,help="embed the full original reference sheet")
    parser.add_argument("--language",choices=["en","ja"],default="en")
    parser.add_argument("--title")
    args=parser.parse_args()
    print(json.dumps(overlay(args.source,args.config,args.output,args.sheet,args.language,args.title)))
