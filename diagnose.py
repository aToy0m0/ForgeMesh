"""Pinpoint surface problems after GLB export. Positions are author-space cm."""
import argparse
import json
from collections import Counter

import numpy as np
from compare import world
from mesh import array,check,load


def cm(x):
    return (np.asarray(x)[...,[0,2,1]]*[100,-100,100]).round(6).tolist()


def edges(t):
    # Weld exact position seams without blending normals or merging close layers.
    v,ix=np.unique(t.reshape(-1,3),axis=0,return_inverse=True)
    ix=ix.reshape(-1,3)
    pairs=Counter(zip(ix.ravel(),np.roll(ix,-1,axis=1).ravel()))
    bad=[(a,b) for (a,b),n in pairs.items() if n!=1 or pairs[b,a]!=1]
    unique=sorted(set((min(a,b),max(a,b)) for a,b in bad))
    faces=np.sort(ix,axis=1)
    return dict(problem_edges=len(unique),edge_samples=[cm(v[[a,b]]) for a,b in unique[:8]],
                duplicate_faces=len(ix)-len(np.unique(faces,axis=0)))


def inspect_channels(doc,data,p,indices):
    attr=p["attributes"]
    # The world-space renderer normalizes after transforming. Audit the
    # original accessor so a non-unit normal cannot be silently repaired here.
    n=array(doc,data,attr["NORMAL"])
    length=np.linalg.norm(n,axis=1)
    result=dict(invalid_normals=int((~np.isfinite(length)|(np.abs(length-1)>1.e-4)).sum()))
    if "TEXCOORD_0" in attr:
        uv=array(doc,data,attr["TEXCOORD_0"]).astype(float)
        check(uv.shape==(len(n),2),"invalid UV shape")
        a,b,c=uv[indices].transpose(1,0,2)
        area=np.linalg.det(np.stack([b-a,c-a],axis=1))
        result["collapsed_uv"]=int((~np.isfinite(area)|(area==0)).sum())
    if "TANGENT" in attr:
        t=array(doc,data,attr["TANGENT"])
        check(t.shape==(len(n),4),"invalid tangent shape")
        ok=np.isfinite(t).all(1)&(np.abs(t[:,3])==1)
        ok&=np.abs(np.linalg.norm(t[:,:3],axis=1)-1)<1.e-4
        ok&=np.abs((n*t[:,:3]).sum(1))<1.e-4
        result["invalid_tangents"]=int((~ok).sum())
    return result


def diagnose(source,mm=.001):
    check(mm>=0 and np.isfinite(mm),"invalid altitude threshold")
    doc,data=load(source)
    groups={}
    stats=[]
    for i,v,idx,p,n in world(doc,data,True):
        key=doc["nodes"][i].get("name",str(i))
        ix=idx.reshape(-1,3)
        t=v[ix]
        groups.setdefault(key,[]).append(t)
        a,b,c=t.transpose(1,0,2)
        face=np.cross(b-a,c-a)
        area2=np.linalg.norm(face,axis=1)
        longest=np.linalg.norm(np.roll(t,-1,axis=1)-t,axis=2).max(1)
        height=1000*area2/np.maximum(longest,1.e-30)
        opposed=np.sum(face[:,None,:]*n[ix],axis=2)<-area2[:,None]*1.e-5
        stats.append(dict(node=key,material=p.get("material"),triangles=len(t),
                          min_height_mm=float(height.min()),thin_triangles=int((height<mm).sum()),
                          min_triangle_xyz_cm=cm(t[height.argmin()]),
                          opposed_faces=int(opposed.any(axis=1).sum()),
                          **inspect_channels(doc,data,p,ix)))
    check(stats,"no mesh primitives")
    return dict(threshold_mm=mm,nodes={k:edges(np.vstack(v)) for k,v in groups.items()},
                primitives=sorted(stats,key=lambda s:s["min_height_mm"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("--mm",type=float,default=.001)
    args=p.parse_args()
    print(json.dumps(diagnose(args.source,args.mm),allow_nan=False))
