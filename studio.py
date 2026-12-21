"""Render a static GLB with authored Z-up cameras, in world meters."""
import argparse
import ctypes as ct
import os
from pathlib import Path

import numpy as np
from PIL import Image
from compare import world
from mesh import load,check,f32
from parts import unit, X, Y, Z, bytes_to_rgb

native_studio=ct.CDLL(str(Path(__file__).resolve().with_name("studio.dll")))
native_studio.studio.argtypes=[f32,f32,ct.c_int,f32,ct.c_float]+[ct.c_int]*5+[f32]
native_studio.studio.restype=ct.c_int


def zup(v):
    return v[:,[0,2,1]]*[1,-1,1]


class Scene:
    def __init__(self,source,include=None,offsets=None,overrides=None):
        doc,data=load(source) if isinstance(source,(str,Path)) else source
        chunks=[]
        colors=[]
        for i,v,idx,primitive,normals in world(doc,data,attributes=True):
            name=doc["nodes"][i].get("name",str(i))
            if include is not None and name not in include:
                continue
            pos=zup(v)+(offsets or {}).get(name,0)
            material=doc["materials"][primitive["material"]]
            p=material["pbrMetallicRoughness"]
            color=[*p["baseColorFactor"][:3],*material.get("emissiveFactor",[0]*3),
                   p.get("metallicFactor",1),p.get("roughnessFactor",1)]
            if overrides and name in overrides:
                color[:3]=overrides[name]
            triangles=np.column_stack((pos,zup(normals)))[idx.reshape(-1,3)]
            chunks.append(triangles)
            colors.append(np.tile(color,(len(triangles),1)))
        check(chunks,"empty selection")
        self.triangles=np.ascontiguousarray(np.vstack(chunks),dtype="f4")
        self.materials=np.ascontiguousarray(np.vstack(colors),dtype="f4")
        check(np.isfinite(self.triangles).all() and np.isfinite(self.materials).all(),"nonfinite mesh")
        check(self.materials.shape==(len(self.triangles),8),"invalid materials")
        self.points=self.triangles[:,:,:3].reshape(-1,3)

    def render(self,eye=(1,.8,.42),size=(960,960),rays=4,aa=1,ground=False,
               bg="e0e5e9",center=None,scale=None,margin=.09,up=None,threads=None):
        eye=unit(eye)
        if up is None:
            up=Z if abs(eye[2])<.999 else -X
        right=unit(np.cross(up,eye))
        down=np.cross(right,eye)
        axes=np.array([right,down,eye])
        w,h=[int(k*aa) for k in size]
        check(0<w<=12000 and 0<h<=12000 and w*h<=30000000 and 0<=rays<=512,"render limits")
        if center is None or scale is None:
            extent=self.points@axes.T
            lo,hi=extent.min(0),extent.max(0)
            if center is None:
                center=(lo+hi)*.5@axes
            if scale is None:
                scale=(1-margin)*min(np.array(size)/np.maximum(hi[:2]-lo[:2],1e-9))
        bg=np.array(bytes_to_rgb(bg))**2.2
        params=np.ascontiguousarray([center,right,down,eye,bg],dtype="f4")
        check(params.shape==(5,3) and np.isfinite(params).all() and 0<scale<1e8,"invalid camera")
        arr=np.zeros((h,w,3),np.float32)
        threads=threads or min(6,os.cpu_count() or 1)
        check(1<=threads<=64,"invalid thread count")
        ret=native_studio.studio(self.triangles,self.materials,len(self.triangles),params,
                                 scale*aa,w,h,rays,int(ground),threads,arr)
        check(ret==0,"renderer failed")
        bright=arr>.82
        arr[bright]=1-.18*np.exp(-((arr[bright]-.82)/.18))
        img=Image.fromarray((np.maximum(arr,0)**(1/2.2)*255+.5).astype("u1"))
        return img.resize(size,Image.Resampling.LANCZOS) if aa!=1 else img


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--eye",nargs=3,type=float,default=(1,.8,.42))
    parser.add_argument("--size",nargs=2,type=int,default=(960,960))
    parser.add_argument("--rays",type=int,default=4)
    parser.add_argument("--aa",type=int,default=1)
    parser.add_argument("--ground",action="store_true")
    options=vars(parser.parse_args())
    scene=Scene(options.pop("source"))
    out=options.pop("output")
    with Path(out).open("xb") as stream:
        scene.render(**options).save(stream,format="PNG")
