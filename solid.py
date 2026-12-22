"""Optional solid finishing for ForgeMesh assemblies. Requires manifold3d 4."""
from pathlib import Path
import json
import argparse
import numpy as np
from manifold3d import Manifold,Mesh64,OpType,Error
from mesh import load, save, check, append_array
from inspect_mesh import solids


def geometry(t,label):
    xyz,ix=np.unique(t.reshape(-1,3),axis=0,return_inverse=True)
    shape=Manifold(Mesh64(xyz,ix.reshape(-1,3).astype(np.uint64)))
    check(shape.status()==Error.NoError and shape.volume()>0,"invalid input "+label)
    return shape.as_original()


def union(items):
    return Manifold.batch_boolean(items,OpType.Add)


def assert_body(body,label):
    check(body.status()==Error.NoError and not body.is_empty() and body.volume()>0,"empty or invalid "+label)


def local(v):
    return v[:,[0,2,1]]*[1,-1,1]


class Solids:
    """World-space work on named rigid nodes from a raw generator output."""
    def __init__(self,source):
        self.doc,data=load(source)
        self.colors={}
        self.labels={}
        self.origins={}
        self.bodies={}
        self.inputs={}
        self.cuts={}
        self.inserts={}
        self.masks={}
        self.names={}
        self.history=[]
        doc=self.doc
        check(doc["asset"].get("generator")=="ForgeMesh","expected a generated assembly")
        def visit(i,base):
            n=doc["nodes"][i]
            check("matrix" not in n and "scale" not in n and "rotation" not in n,
                  "finish before posing")
            center=base+np.array(n["translation"])
            self.origins[n["name"]]=center
            for c in n.get("children",[]):
                visit(c,center)
        for i in doc["scenes"][0]["nodes"]:
            visit(i,np.zeros(3))
        for node in doc["nodes"]:
            if "mesh" not in node:
                continue
            name=node["name"]
            self.inputs[name]=[]
            self.cuts[name]=[]
            self.inserts[name]=[]
            self.masks[name]=[]
            for p in doc["meshes"][node["mesh"]]["primitives"]:
                check("solids" in p.get("extras",{}),"missing component ids")
                for part,_,_ in p["extras"]["solids"]:
                    self.names[part]=p["material"]
        for label,key,t,n in solids(doc,data):
            body=geometry(t,label)
            self.colors[body.original_id()]=self.names[label]
            self.labels[body.original_id()]=label
            bucket=self.cuts if label.startswith(key+"_CUT_") else self.inputs
            if label.startswith(key+"_ADD_"):
                bucket=self.inserts
            if label.startswith(key+"_PAINT_"):
                bucket=self.masks
            bucket[key].append(body)
        for name,items in self.inputs.items():
            shape=union(items)
            if self.cuts[name]:
                shape=shape-union(self.cuts[name])
            if self.inserts[name]:
                shape=union([shape,*self.inserts[name]])
            assert_body(shape,name)
            # Relabel only the surface inside each stencil. Rejoining the
            # halves removes the shared interior without a raised decal.
            for mask in sorted(self.masks[name],key=lambda m:self.labels[m.original_id()]):
                inside,outside=shape.split(mask)
                check(inside.status()==outside.status()==Error.NoError,"failed stencil "+name)
                if inside.is_empty():
                    continue
                painted=inside.as_original(mask.original_id())
                joined=painted if outside.is_empty() else outside+painted
                assert_body(joined,name)
                check(abs(joined.volume()-shape.volume())<max(1.e-14,shape.volume()*1.e-8),
                      "stencil changed volume "+name)
                shape=joined
            self.bodies[name]=shape

    def recess(self,name,other):
        a,b=self.bodies[name],self.bodies[other]
        result=a-b
        assert_body(result,name)
        self.history.append(dict(trim=name,against=other,removed_cm3=(a.volume()-result.volume())*1e6))
        self.bodies[name]=result

    def overlaps(self,threshold=1e-9):
        report=[]
        for i,(name,shape) in enumerate(self.bodies.items()):
            lo=shape.bounding_box()
            for peer,b in list(self.bodies.items())[:i]:
                hi=b.bounding_box()
                if any(lo[k]>=hi[k+3] or hi[k]>=lo[k+3] for k in range(3)):
                    continue
                overlap=shape^b
                check(overlap.status()==Error.NoError,"intersection failed")
                if overlap.volume()>threshold:
                    report.append((name,peer,round(overlap.volume()*1e6,6)))
        return report

    def write(self,path,crease=33,*,face_sources=False):
        check(type(face_sources) is bool,"face_sources must be boolean")
        angles = crease if isinstance(crease,dict) else dict.fromkeys(self.bodies,crease)
        check(not (angles.keys() - self.bodies.keys()), "unknown normal angle group")
        check(all(type(angle) in (int,float) and 0 <= angle <= 180
                  for angle in angles.values()), "normal angle must be in [0, 180]")
        # Keep working coordinates in double precision until the final conversion.
        doc=self.doc
        doc["accessors"]=[]
        doc["bufferViews"]=[]
        binary=bytearray()
        metrics={}
        for node in doc["nodes"]:
            if "mesh" not in node:
                continue
            name=node["name"]
            mesh=doc["meshes"][node["mesh"]]
            body=self.bodies[name].with_precision(1e-6).remove_degenerates().simplify(1e-6)
            assert_body(body,name)
            out=body.calculate_normals(angles.get(name,33)).to_mesh64()
            v=out.vert_properties
            pos=(v[:,:3]-self.origins[name]).astype("<f4")
            normals=v[:,3:6].astype("<f4")
            ix=out.tri_verts.astype("<u4")
            groups={}
            visible=set()
            for j,tag in enumerate(out.run_original_id):
                start,stop=out.run_index[j:j+2]//3
                if start==stop:
                    continue
                visible.add(tag)
                groups.setdefault(self.colors[tag],[]).append((tag,ix[start:stop]))
            mesh["primitives"]=[]
            for material,chunks in sorted(groups.items()):
                unique,index=np.unique(np.vstack([faces for _,faces in chunks]).ravel(),return_inverse=True)
                attrs=dict(POSITION=append_array(doc,binary,pos[unique],True),NORMAL=append_array(doc,binary,normals[unique]))
                p=dict(attributes=attrs,indices=append_array(doc,binary,index.astype("<u4")),
                       material=int(material))
                if face_sources:
                    # Each span addresses triangles in this primitive's index buffer.
                    spans=[]
                    first=0
                    for tag,faces in chunks:
                        spans.append([self.labels[tag],first,len(faces)])
                        first+=len(faces)
                    p["extras"]=dict(forgeMeshFaceSources=spans)
                mesh["primitives"].append(p)
            sources=self.inputs[name]+self.inserts[name]+self.cuts[name]+self.masks[name]
            hidden=[self.labels[b.original_id()] for b in sources if b.original_id() not in visible]
            metrics[name]=dict(triangles=len(ix),volume_cm3=body.volume()*1e6,
                               components=len(body.decompose()),no_surviving_faces=sorted(hidden))
        save(path,doc,binary)
        return metrics


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--trim",nargs=2,action="append",default=[])
    parser.add_argument("--face-sources",action="store_true",help="keep the source of each surviving face")
    args=parser.parse_args()
    model=Solids(args.source)
    before=model.overlaps()
    for a,b in args.trim:
        model.recess(a,b)
    print(json.dumps(dict(initial=before,final=model.overlaps(),changes=model.history,
                          groups=model.write(args.output,face_sources=args.face_sources))))
