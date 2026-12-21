"""Orthographic comparison with fixed camera calibration and visible part attribution."""
import json
import sys
import ctypes as ct
from pathlib import Path
import numpy as np
from PIL import Image
from mesh import load, positions, array, native, f32, check

native.raster.argtypes = [ct.c_int,ct.c_int,ct.c_int,f32,
    np.ctypeslib.ndpointer(dtype=np.uint32,flags="C_CONTIGUOUS"),f32,
    np.ctypeslib.ndpointer(dtype=np.int32,flags="C_CONTIGUOUS"),ct.c_int]
native.raster.restype = None


def transforms(doc):
    """Walk scene nodes in parent-first order with their world transforms."""
    def walk(i,parent,seen):
        check(i not in seen,"cyclic hierarchy")
        node = doc["nodes"][i]
        m = np.eye(4)
        if "matrix" in node:
            m = np.array(node["matrix"]).reshape(4,4).T
        else:
            x,y,z,w = node.get("rotation",[0,0,0,1])
            r = np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
            m[:3,:3] = (np.eye(3)+2*w*r+2*r@r) @ np.diag(node.get("scale",[1]*3))
            m[:3,3] = node.get("translation",[0]*3)
        m = parent @ m
        yield i,m
        for child in node.get("children",[]):
            yield from walk(child,m,seen|{i})
    for root in doc["scenes"][doc.get("scene",0)]["nodes"]:
        yield from walk(root,np.eye(4),set())


def world(doc,data,attributes=False):
    for i,m in transforms(doc):
        node=doc["nodes"][i]
        if "mesh" in node:
            mesh = doc["meshes"][node["mesh"]]
            for p,v in zip(mesh["primitives"],positions(doc,data,mesh)):
                idx = array(doc,data,p["indices"])
                check(idx.dtype.kind=="u" and idx.shape[1]==1 and idx.size%3==0
                      and idx.max()<len(v),"invalid indices")
                result=i,v@m[:3,:3].T+m[:3,3],idx.astype(np.uint32)
                if attributes:
                    normals=array(doc,data,p["attributes"]["NORMAL"])
                    check(normals.shape==v.shape,"invalid normal shape")
                    transformed=normals@np.linalg.inv(m[:3,:3])
                    length=np.linalg.norm(transformed,axis=1,keepdims=True)
                    check(np.all(length>0),"invalid normals")
                    yield (*result,p,transformed/length)
                else:
                    yield result


def camera_axes(view):
    axes=dict(zip("xyz",np.eye(3)))
    axes.update({"-"+k:-v for k,v in list(axes.items())})
    direction=view["eye"]
    vertical=view.get("up","-x" if direction in ("y","-y") else "y")
    check(direction in axes and vertical in axes,"invalid view axis")
    eye,up=axes[direction],axes[vertical]
    check(up@eye==0,"view up must be perpendicular to eye")
    return np.array([np.cross(up,eye),-up,eye])


def project(parts,view,size):
    w,h = size
    basis=camera_axes(view).T
    scale=np.asarray(view["px_per_unit"],float)
    check(scale.shape in ((),(2,)) and np.isfinite(scale).all() and
          (scale>0).all(),"expected a positive scale or [horizontal, vertical] pair")
    scale=np.r_[np.broadcast_to(scale,(2,)),1.]
    depth = np.full((h,w),-np.inf,np.float32)
    ids = np.full((h,w),-1,np.int32)
    for i,v,idx in parts:
        screen = (v @ basis)*scale+[*view["origin"],0]
        screen = np.ascontiguousarray(screen,np.float32)
        check(np.isfinite(screen).all() and np.max(np.abs(screen))<1e8,"invalid projection")
        native.raster(w,h,idx.size//3,screen,idx,depth,ids,i)
    return ids,depth


def views(doc,data,config):
    parts = list(world(doc,data))
    for view in json.loads(Path(config).read_text(encoding="utf-8-sig")):
        target = np.asarray(Image.open(Path(config).parent/view["mask"]).convert("L"))>127
        h,w = target.shape
        ids,depth = project(parts,view,(w,h))
        hit = ids>=0
        check(hit.any() and target.any(),"empty reference or projection")
        extra = hit & ~target
        missing = target & ~hit
        counts = np.bincount(ids[extra])
        report = dict(eye=view["eye"],iou=float((hit&target).sum()/(hit|target).sum()),
            extra=int(extra.sum()),missing=int(missing.sum()),
            clipped=bool(hit[[0,-1]].any() or hit[:,[0,-1]].any()),
            extra_by_node={doc["nodes"][i].get("name",str(i)):int(counts[i])
                           for i in counts.argsort()[::-1][:8] if counts[i]})
        rgb = np.full((h,w,3),[15,22,35],np.uint8)
        rgb[hit]=[154,174,194]
        rgb[extra]=[255,104,66]
        rgb[missing]=[32,222,223]
        yield view,report,target,ids,Image.fromarray(rgb)


def compare(path,config,output):
    results = []
    tiles = []
    for view,report,target,ids,image in views(*load(path),config):
        results.append(report)
        tiles.append(image)
    check(tiles,"expected at least one view")
    canvas = Image.new("RGB",(sum(t.width for t in tiles),max(t.height for t in tiles)),"#0f1623")
    x=0
    for tile in tiles:
        canvas.paste(tile,(x,0))
        x+=tile.width
    with Path(output).open("xb") as out:
        canvas.save(out,format="PNG")
    return results


if __name__=="__main__":
    print(json.dumps(compare(*sys.argv[1:])))
