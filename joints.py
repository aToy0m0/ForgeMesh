"""Sample mechanical clearances in world coordinates."""
import ctypes as ct
import json
import sys
from pathlib import Path
import numpy as np
from compare import world
from mesh import load, check, native

triangles = np.ctypeslib.ndpointer(dtype=np.float64, ndim=3, flags="C_CONTIGUOUS")
native.clearance.argtypes = [triangles,ct.c_int,triangles,ct.c_int]
native.clearance.restype = ct.c_double


def gap(a,b):
    a,b = (np.ascontiguousarray(v,dtype=np.float64) for v in (a,b))
    for v in (a,b):
        check(v.shape[1:]==(3,3) and 0<len(v)<2**30 and np.isfinite(v).all(),"invalid triangles")
    d = native.clearance(a,len(a),b,len(b))
    check(np.isfinite(d) and d>=0,"distance failed")
    return d


def vector(x):
    v = np.asarray(x,float)
    check(v.shape==(3,) and np.isfinite(v).all(),"expected finite XYZ")
    return v


def sweep(doc,data,spec):
    check(not set(spec)-{"moving","mount","obstacles","pivot","axis","motion","samples",
                         "min_gap","max_mount_gap"},"unknown setting")
    axis = vector(spec["axis"])
    check(np.linalg.norm(axis)>0,"zero axis")
    axis = axis/np.linalg.norm(axis)
    pivot = vector(spec["pivot"])
    rotation = spec["motion"]=="hinge"
    check(rotation or spec["motion"]=="slide","unknown motion")
    values = spec["samples"]
    check(isinstance(values,list) and 0<len(values)<=1000 and
          np.isfinite(np.asarray(values,float)).all(),"invalid samples")
    low,high = float(spec["min_gap"]),float(spec["max_mount_gap"])
    check(np.isfinite([low,high]).all() and low>0 and high>=0,"invalid tolerance")
    parts = {}
    for i,v,idx in world(doc,data):
        parts.setdefault(i,[]).append(v[idx.reshape(-1,3)])

    def node(name):
        ids = [i for i,n in enumerate(doc["nodes"]) if n.get("name")==name]
        check(len(ids)==1,"missing or duplicate node: "+str(name))
        return ids[0]

    moving = set()
    def include(i):
        if i not in moving:
            moving.add(i)
            for child in doc["nodes"][i].get("children",[]):
                include(child)
    check(isinstance(spec["moving"],list) and spec["moving"],"expected moving nodes")
    for name in spec["moving"]:
        include(node(name))
    group = {i:np.vstack(parts[i]) for i in sorted(moving) if i in parts}
    check(group,"empty moving group")
    root = node(spec["moving"][0])
    check(root in group,"first moving node must have geometry")
    mount = node(spec["mount"])
    check(mount in parts and mount not in moving,"invalid fixed mount")
    fixed = np.vstack(parts[mount])
    obstacles = {}
    for name in spec["obstacles"]:
        i = node(name)
        check(i in parts and i not in moving and i!=mount,"invalid obstacle")
        obstacles[name] = np.vstack(parts[i])
    check(obstacles,"no obstacles")
    x,y,z = axis
    k = np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    report = []
    for sample in values:
        angle = np.radians(float(sample))
        r = np.eye(3)+np.sin(angle)*k+(1-np.cos(angle))*(k@k)
        moved = {i:((p-pivot)@r.T+pivot if rotation else p+axis*float(sample))
                 for i,p in group.items()}
        mounting = gap(moved[root],fixed)
        distances = {name:min(gap(p,q) for p in moved.values()) for name,q in obstacles.items()}
        report.append(dict(sample=sample,mount_gap=mounting,mount_near=mounting<=high,
                           gaps=distances,blocked=[n for n,d in distances.items() if d<low]))
    return report


if __name__=="__main__":
    specs = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig"))
    doc,data = load(sys.argv[1])
    print(json.dumps({name:sweep(doc,data,spec) for name,spec in specs.items()}))
