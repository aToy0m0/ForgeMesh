"""Bake a ForgeMesh scene or static pose to one mesh, one section per material."""
import argparse
import json
import numpy as np
from mesh import check, load, save, append_array
from compare import world


def box_uv(p,n,idx):
    """Dominant-axis tiling in meters, splitting seams on projection changes."""
    a,b,c=p[idx.reshape(-1,3)].astype(float).transpose(1,0,2)
    face=np.cross(b-a,c-a)
    dominant=np.argmax(np.abs(face),axis=1)
    signed=face[np.arange(len(face)),dominant]
    check(np.all(signed!=0),"collapsed triangle after world transform")
    chart=dominant*2+(signed<0)
    # A face projects to one signed plane. Share vertices only on that plane.
    vertices,index=np.unique(idx.astype(np.int64)*6+np.repeat(chart,3),return_inverse=True)
    original,chart=divmod(vertices,6)
    p,n=p[original],n[original]
    u=np.eye(3)[(chart//2+1)%3]
    v=np.eye(3)[(chart//2+2)%3]*(1-2*(chart%2))[:,None]
    uv=np.column_stack(((u*p).sum(1),(v*p).sum(1)))
    tangent=np.cross(v,n)
    length=np.linalg.norm(tangent,axis=1)
    check(length.min()>1.e-8,"undefined tangent on a projection seam")
    tangent/=length[:,None]
    sign=np.where((tangent*u).sum(1)<0,-1.,1.)
    tangent=np.column_stack((tangent*sign[:,None],sign))
    return p,n,uv.astype("<f4"),tangent.astype("<f4"),index.astype("<u4").ravel()


def bake(source,output,name="Assembly"):
    scene,data=load(source)
    return bake_scene(scene,data,output,name)


def bake_scene(scene,data,output,name):
    check(scene["asset"].get("generator")=="ForgeMesh" and not scene.get("textures"),
          "expected a ForgeMesh file without textures")
    check(name and all(c.isalnum() or c=="_" for c in name),"invalid mesh name")
    groups={}
    for _,v,ix,primitive,n in world(scene,data,True):
        check(set(primitive["attributes"])=={"POSITION","NORMAL"},"unexpected vertex channels")
        check(not primitive.get("extras",{}).get("solids"),"finish the assembly before baking")
        groups.setdefault(primitive["material"],[]).append((v,n,ix))
    check(groups,"empty scene")
    primitives=[]
    doc=dict(asset=scene["asset"],scene=0,scenes=[dict(nodes=[0])],
             nodes=[dict(mesh=0,name=name,translation=[0,0,0])],
             meshes=[dict(name=name,primitives=primitives)],materials=[],
             buffers=[{}],accessors=[],bufferViews=[])
    binary=bytearray()
    count=0
    for tag,parts in sorted(groups.items()):
        positions,normals,indices=zip(*parts)
        offset=0
        chunks=[]
        for vertices,ix in zip(positions,indices):
            chunks.append(ix.ravel()+offset)
            offset+=len(vertices)
            count+=ix.size//3
        p=np.vstack(positions).astype("<f4")
        n=np.vstack(normals).astype("<f4")
        idx=np.concatenate(chunks).astype("<u4")
        check(np.isfinite(p).all() and np.isfinite(n).all(),"non-finite geometry")
        p,n,uv,tangent,idx=box_uv(p,n,idx)
        attr=dict(POSITION=append_array(doc,binary,p,True),NORMAL=append_array(doc,binary,n),
                  TEXCOORD_0=append_array(doc,binary,uv),TANGENT=append_array(doc,binary,tangent))
        primitives.append(dict(material=len(doc["materials"]),attributes=attr,
                               indices=append_array(doc,binary,idx)))
        doc["materials"].append(scene["materials"][tag])
    save(output,doc,binary)
    return dict(triangles=count,sections=len(groups))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--name",default="Assembly")
    args=parser.parse_args()
    print(json.dumps(bake(args.source,args.output,args.name)))
