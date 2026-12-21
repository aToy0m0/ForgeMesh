"""Bake a ForgeMesh scene or static pose to one mesh, one section per material."""
import argparse
import json
import numpy as np
from mesh import check, load, save, append_array
from compare import world


def bake(source,output,name="Assembly"):
    scene,data=load(source)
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
        attr=dict(POSITION=append_array(doc,binary,p,True),NORMAL=append_array(doc,binary,n))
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
