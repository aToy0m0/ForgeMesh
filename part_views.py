"""Evaluate visible source faces against part masks at a fixed camera."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from compare import project, world
from mesh import check, load


def sources(doc,data):
    """Preserve draw order across materials, cuts and multiple spans of a label."""
    for _,vertices,indices,p,_ in world(doc,data,True):
        spans=p.get("extras",{}).get("forgeMeshFaceSources")
        check(p.get("mode",4)==4 and isinstance(spans,list) and spans,
              "expected a triangulated assembly built with face_sources")
        cursor=0
        for entry in spans:
            check(isinstance(entry,list) and len(entry)==3,"invalid face source entry")
            label,first,count=entry
            check(isinstance(label,str) and label and type(first) is type(count) is int
                  and first==cursor and count>0 and (first+count)*3<=indices.size,
                  "invalid face source span")
            cursor+=count
            yield label,vertices,indices[3*first:3*cursor]
        check(cursor*3==indices.size,"incomplete face source coverage")


def visible(parts,view):
    """Return a uint16 label raster. Zero denotes background."""
    size=view.get("size")
    check(isinstance(size,(list,tuple)) and len(size)==2
          and all(type(k) is int and 0<k<=16384 for k in size)
          and size[0]*size[1]<=33554432,"invalid view size")
    parts=list(parts)
    labels=sorted({label for label,_,_ in parts})
    check(0<len(labels)<=65535,"expected 1 to 65535 face sources")
    ids={label:i+1 for i,label in enumerate(labels)}
    pixels,_=project(((ids[key],v,ix) for key,v,ix in parts),view,size)
    check((pixels>0).any(),"empty projection")
    return np.maximum(pixels,0).astype(np.uint16),ids


def reference(root,masks,size):
    width,height=size
    check(isinstance(masks,list) and masks,"expected one or more masks")
    target=np.zeros((height,width),bool)
    for item in masks:
        xy=item.get("offset",[0,0])
        check(isinstance(xy,list) and len(xy)==2 and all(type(n) is int for n in xy),
              "invalid mask offset")
        x,y=xy
        with Image.open(Path(root)/item["file"]) as im:
            w,h=im.size
            check(x>=0 and y>=0 and x+w<=width and y+h<=height,"mask outside view")
            check(im.mode=="L" or "A" in im.getbands(),"expected grayscale or alpha mask")
            region=np.asarray(im.getchannel("A") if "A" in im.getbands() else im)>127
            check(region.any(),"empty mask")
            target[y:y+h,x:x+w]|=region
    return target


def recenter(hit,target,area,ref):
    """Measure shape after a centroid translation. Off-canvas pixels still count."""
    if not area:
        return None,None

    def center(mask,n):
        return np.array([mask.sum(axis=i)@np.arange(mask.shape[1-i])/n for i in (0,1)])

    dx,dy=np.rint(center(target,ref)-center(hit,area)).astype(int).tolist()
    # Crop only the intersection calculation. No wrapping, padding or scale search.
    def crop(mask,x,y):
        h,w=mask.shape
        return mask[max(0,y):h+min(0,y),max(0,x):w+min(0,x)]

    common=np.count_nonzero(crop(hit,-dx,-dy)&crop(target,dx,dy))
    return [dx,dy],common/(ref+area-common)


def evaluate(pixels,ids,groups,root):
    """Compare a union of projected source labels with a union of cutouts."""
    check(isinstance(groups,dict),"expected a part map")
    for name,group in groups.items():
        labels=group["sources"]
        check(isinstance(labels,list) and labels and all(isinstance(key,str) and key in ids for key in labels),
              "unknown or empty sources for "+name)
        target=reference(root,group["masks"],pixels.shape[::-1])
        selected=np.zeros(len(ids)+1,bool)
        selected[[ids[k] for k in labels]]=True
        hit=selected[pixels]
        area=int(hit.sum())
        overlap=int((target&hit).sum())
        ref=int(target.sum())
        shift,shape=recenter(hit,target,area,ref)
        yield name,dict(shift_px=shift,centered_iou=shape,projected=area,reference=ref,overlap=overlap,
                        extra=area-overlap,missing=ref-overlap,iou=overlap/(ref+area-overlap))


def compare_parts(model,config,destination):
    config=Path(config)
    views=json.loads(config.read_text(encoding="utf-8-sig"))
    check(isinstance(views,list) and views,"expected a list of views")
    parts=list(sources(*load(model)))
    destination=Path(destination)
    check(not destination.exists(),"output directory already exists")
    destination.parent.mkdir(parents=True,exist_ok=True)
    result=[]
    with TemporaryDirectory(dir=destination.parent) as tmp:
        folder=Path(tmp)/"result"
        folder.mkdir()
        for i,view in enumerate(views):
            pixels,ids=visible(parts,view)
            scores=dict(evaluate(pixels,ids,view.get("parts",{}),config.parent))
            labels="view-%02d.png"%i
            Image.fromarray(pixels).save(folder/labels)
            counts=np.bincount(pixels.ravel(),minlength=len(ids)+1)
            clipped=bool(pixels[[0,-1]].any() or pixels[:,[0,-1]].any())
            result.append(dict(eye=view["eye"],raster=labels,clipped=clipped,parts=scores,
                               visible_pixels={key:int(counts[n]) for key,n in ids.items()}))
        report=dict(source_ids=ids,views=result)
        (folder/"scores.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        folder.rename(destination)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("config")
    parser.add_argument("destination")
    args=parser.parse_args()
    results=compare_parts(args.model,args.config,args.destination)
    print(json.dumps(dict(views=len(results["views"]),sources=len(results["source_ids"]))))
