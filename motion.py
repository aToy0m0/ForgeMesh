"""Validate the saved assembly and export independent static poses."""
import argparse
import copy
import itertools
import json
from pathlib import Path

import numpy as np

from mesh import load,save,check
from parts import rotation,unit
from compare import world
from inspect_mesh import topology
from solid import geometry,Error


def vector(v):
    v=np.asarray(v,float)
    check(v.shape==(3,) and np.isfinite(v).all(),"invalid XYZ")
    return v


def y_up(xyz):
    x,y,z=vector(xyz)
    return np.array([x,z,-y])


def copies_touch(a,b,tol=0):
    return all(
        max(a[i],b[i])<=min(a[i+3],b[i+3])+tol for i in range(3))


def inspect_pose(bodies,tolerance_mm=1,ignore_static=None):
    """Return actual overlaps and nearby pairs. Distances use millimeters."""
    check(tolerance_mm>0,"positive proximity threshold required")
    bounds={k:v.bounding_box() for k,v in bodies.items()}
    pairs=[]
    near=[]
    for a,b in itertools.combinations(bodies,2):
        if ignore_static is not None and a in ignore_static and b in ignore_static:
            continue
        if not copies_touch(bounds[a],bounds[b],tolerance_mm/1000):
            continue
        p,q=bodies[a],bodies[b]
        if copies_touch(bounds[a],bounds[b]):
            overlap=p^q
            check(overlap.status()==Error.NoError,"intersection failed")
            volume=overlap.volume()*1e9
            if volume>1.e-3:
                pairs.append([a,b,round(volume,6)])
                continue
        d=p.min_gap(q,tolerance_mm/1000)*1000
        if d<tolerance_mm:
            near.append([a,b,round(d,6)])
    return dict(overlaps_mm3=pairs,near_mm=near)


class Rig:
    def __init__(self,source,inspect=True):
        self.doc,self.data=load(source)
        self.origins={}
        self.parents={}
        self.bodies={}
        self.issues={}
        self.parts={}
        self.count=0
        def visit(i,parent):
            n=self.doc["nodes"][i]
            name=n["name"]
            check(name not in self.parents and not any(k in n for k in ("scale","rotation","matrix")),
                  "expected unique translated groups at bind pose")
            self.parents[name]=parent
            self.origins[name]=vector(n["translation"])+self.origins.get(parent,0)
            for child in n.get("children",[]):
                visit(child,name)
        for i in self.doc["scenes"][0]["nodes"]:
            visit(i,None)
        groups={}
        for i,v,idx,p,n in world(self.doc,self.data,True):
            ix=idx.reshape(-1,3)
            self.count+=len(ix)
            groups.setdefault(self.doc["nodes"][i]["name"],[]).append((v[ix],n[ix]))
        for name,surfaces in groups.items():
            t,n=[np.vstack(values) for values in zip(*surfaces)]
            if inspect:
                errors=topology(t,n)
                if errors:
                    self.issues[name]=errors
            self.bodies[name]=geometry(t,name)
            self.parts[name]=len(self.bodies[name].decompose())

    def pose(self,operations):
        """Local right-handed Z-up axes, degrees and translations in cm."""
        doc=copy.deepcopy(self.doc)
        nodes={n["name"]:n for n in doc["nodes"]}
        matrices={}
        moved={}
        static=set()
        check(not set(operations)-set(nodes),"unknown group")
        for name,parent in self.parents.items():
            op=operations.get(name,{})
            check(not set(op)-{"axis","angle","move"},"unknown motion field")
            node=nodes[name]
            axis=unit(y_up(op.get("axis",[0,0,1])))
            angle=float(op.get("angle",0))
            check(np.isfinite(angle),"invalid angle")
            shift=y_up(op.get("move",[0,0,0]))/100
            local=np.eye(4)
            local[:3,:3]=rotation(axis,angle)
            pivot=self.origins[name]
            local[:3,3]=pivot+shift-local[:3,:3]@pivot
            matrix=matrices.get(parent,np.eye(4))@local
            matrices[name]=matrix
            if angle:
                r=np.radians(angle)*.5
                node["rotation"]=[*(axis*np.sin(r)),np.cos(r)]
            if shift.any():
                node["translation"]=(np.asarray(node["translation"])+shift).tolist()
            if name in self.bodies:
                if np.max(np.abs(matrix-np.eye(4)))<1e-12:
                    moved[name]=self.bodies[name]
                    static.add(name)
                else:
                    moved[name]=self.bodies[name].transform(matrix[:3].copy())
        return (doc,self.data),moved,static

    def report(self,tolerance_mm=1):
        return dict(triangles=self.count,topology=self.issues,components=self.parts,
                    **inspect_pose(self.bodies,tolerance_mm))

    def sample(self,operations,tolerance_mm=1):
        _,moved,static=self.pose(operations)
        return inspect_pose(moved,tolerance_mm,static)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("--poses")
    parser.add_argument("--out")
    parser.add_argument("--mm",type=float,default=1)
    args=parser.parse_args()
    rig=Rig(args.source)
    result=dict(bind=rig.report(args.mm))
    if args.poses:
        result["poses"]={}
        for key,op in json.loads(Path(args.poses).read_text(encoding="utf-8-sig")).items():
            check(key and all(c.isalnum() or c in "_-" for c in key),"invalid pose name")
            pair,bodies,_=rig.pose(op)
            result["poses"][key]=inspect_pose(bodies,args.mm)
            if args.out:
                save(Path(args.out)/(key+".glb"),*pair)
    print(json.dumps(result))
