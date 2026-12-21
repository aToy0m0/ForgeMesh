"""Inspect the exported triangles, after applying the scene hierarchy."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import numpy as np

from mesh import load, check, native
from compare import world
from joints import triangles

native.contact.argtypes = [triangles,ct.c_int,triangles,ct.c_int,ct.POINTER(ct.c_double)]
native.contact.restype = ct.c_int


def contact(a,b):
    check(a.shape[1:]==b.shape[1:]==(3,3) and 0<len(a)<2**30 and 0<len(b)<2**30,
          "invalid triangle set")
    d=ct.c_double()
    flag=native.contact(a,len(a),b,len(b),ct.byref(d))
    check(0<=flag<=4,"failed contact test")
    return flag,d.value


def solids(doc,data):
    for i,v,idx,p,n in world(doc,data,attributes=True):
        name=doc["nodes"][i].get("name",str(i))
        ix=idx.reshape(-1,3)
        parts=p.get("extras",{}).get("solids")
        check(parts,"rebuild with named groups for solid inspection")
        cursor=0
        for label,start,count in parts:
            check(start==cursor and count>0 and start+count<=len(ix),"bad solid range")
            cursor+=count
            t=ix[start:cursor]
            yield label,name,np.ascontiguousarray(v[t],dtype=np.float64),n[t]
        check(cursor==len(ix),"incomplete solid ranges")


def connectivity(ix):
    """Find bad edges and vertices with multiple closed fans after exact welding."""
    a=ix.ravel().astype(np.int64,copy=False)
    b=np.roll(ix,-1,axis=1).ravel()
    size=int(a.max())+1
    # Each directed edge must have one and only one reversed counterpart.
    keys,first,counts=np.unique(a*size+b,return_index=True,return_counts=True)
    reverse=b*size+a
    pos=np.minimum(np.searchsorted(keys,reverse),len(keys)-1)
    broken=(a==b)|(keys[pos]!=reverse)|(counts[pos]!=1)
    pairs=np.stack([a[broken],b[broken]],axis=1)
    edges=np.unique(np.sort(pairs,axis=1),axis=0)

    # Walk around each vertex by crossing the outgoing edge and advancing
    # one corner in the adjacent triangle. A closed fan forms one cycle.
    # Skip vertices already reported as endpoints of bad edges.
    skip=np.zeros(size,bool)
    skip[edges]=True
    twin=first[pos]
    step=3*(twin//3)+(twin+1)%3
    corners=np.arange(len(step))
    step[skip[a]]=corners[skip[a]]
    leader=corners
    while True:
        least=np.minimum(leader,leader[step])
        if np.array_equal(least,leader):
            break
        leader=least
        step=step[step]
    fans=np.bincount(a[leader==corners],minlength=size)
    return edges,np.flatnonzero((fans>1)&~skip)


def topology(t,n):
    # Seam-split vertices have the same positions, independent normals.
    _,ids=np.unique(t.reshape(-1,3),axis=0,return_inverse=True)
    ix=ids.reshape(-1,3)
    edges,pinched=connectivity(ix)
    a,b,c=t.transpose(1,0,2)
    face=np.cross(b-a,c-a)
    vol=np.sum(face*(a-a[0]))/6
    errors=[]
    if np.any(np.linalg.norm(face,axis=1)<1.e-13):
        errors.append("collapsed")
    if len(edges):
        errors.append("nonmanifold_or_boundary")
    if len(pinched):
        errors.append("nonmanifold_vertex")
    if vol<=0:
        errors.append("inverted_or_empty")
    if np.any(np.sum(face[:,None,:]*n,axis=2)<-1.e-11):
        errors.append("opposed_normal")
    if contact(t,t)[0]==2:
        errors.append("self_crossing")
    return errors


def inspect(source,tolerance=.001):
    check(0<=tolerance<=1,"invalid tolerance")
    parts=list(solids(*load(source)))
    bad={}
    sets=list(range(len(parts)))
    def root(i):
        while i!=sets[i]:
            sets[i]=sets[sets[i]]
            i=sets[i]
        return i
    low,high=[],[]
    for name,group,t,n in parts:
        e=topology(t,n)
        if e:
            bad[name]=e
        low.append(t.min((0,1)))
        high.append(t.max((0,1)))
    low,high=np.array(low),np.array(high)
    connected=[]
    hidden=[]
    for i,(name,group,t,n) in enumerate(parts):
        candidates=np.where(((low[:i]<=high[i]+tolerance)&(high[:i]>=low[i]-tolerance)).all(axis=1))[0]
        for j in candidates:
            other,g2,t2,_=parts[j]
            kind,d=contact(t,t2)
            if kind in (3,4):
                hidden.append([name,other] if kind==3 else [other,name])
            if d<=tolerance:
                sets[root(i)]=root(int(j))
                connected.append([name,other,kind,round(d*1000,5),group!=g2])
    islands={}
    for i,p in enumerate(parts):
        islands.setdefault(root(i),[]).append(p[0])
    components=sorted(islands.values(),key=len,reverse=True)
    return dict(summary=dict(solids=len(parts),triangles=sum(len(t) for _,_,t,_ in parts),
        topology_issues=len(bad),components=len(components),enclosed=len(hidden),
        crossings=sum(pair[2]==2 for pair in connected),tolerance_mm=tolerance*1000),
        topology=bad,components=components,enclosed=hidden,contacts=connected)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--mm",type=float,default=1)
    args=parser.parse_args()
    result=inspect(args.input,args.mm*.001)
    with Path(args.output).open("x",encoding="utf8") as out:
        json.dump(result,out,indent=2)
    print(json.dumps(result["summary"]))
