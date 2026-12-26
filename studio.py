"""Render a static GLB with authored Z-up cameras, in world meters."""
import argparse
import ctypes as ct
import os
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image
from compare import world
from mesh import load,check,f32,array
from parts import unit, X, Y, Z, bytes_to_rgb

LIGHTS=("classic","softbox","strip")

native_studio=ct.CDLL(str(Path(__file__).resolve().with_name("studio.dll")))
float_ptr=ct.POINTER(ct.c_float)
native_studio.studio_lit.argtypes=[f32,f32,ct.c_int,f32,ct.c_float]+[ct.c_int]*5+[
    f32,float_ptr,float_ptr,ct.c_int,ct.c_int,ct.c_int,ct.c_float]
native_studio.studio_lit.restype=ct.c_int
id_ptr=ct.POINTER(ct.c_int32)
capture_types=native_studio.studio_lit.argtypes+[id_ptr,float_ptr,float_ptr]


def zup(v):
    return v[:,[0,2,1]]*[1,-1,1]


def image_map(doc,data,index):
    image=doc["images"][doc["textures"][index]["source"]]
    check(image.get("mimeType")=="image/png" and "bufferView" in image,
          "expected embedded PNG")
    view=doc["bufferViews"][image["bufferView"]]
    start=view.get("byteOffset",0)
    with Image.open(BytesIO(data[start:start+view["byteLength"]])) as raw:
        n=raw.width
        check(raw.format=="PNG" and n==raw.height and 32<=n<=2048 and not n & (n-1),
              "invalid square surface tile")
        return np.asarray(raw.convert("RGB"),np.float32)/255


def mapping(doc,data,p,material,indices,layers):
    result=np.zeros((indices.size//3,20),np.float32)
    params=material["pbrMetallicRoughness"]
    if "baseColorTexture" not in params:
        check(not params.get("metallicRoughnessTexture") and not material.get("normalTexture"),
              "incomplete surface recipe")
        result[:,18]=-1
        return result
    normal=material["normalTexture"]
    maps=[params["baseColorTexture"],params["metallicRoughnessTexture"],normal]
    check(all(m.get("texCoord",0)==0 and "extensions" not in m for m in maps),
          "expected baked texture coordinates")
    key=tuple(m["index"] for m in maps)
    if key not in layers:
        check(len(layers)<16,"too many different surface patterns")
        color,orm,n=[image_map(doc,data,i) for i in key]
        check(color.shape==orm.shape==n.shape and
              (not layers or color.shape[:2]==next(iter(layers.values())).shape[:2]),
              "surface tile sizes differ")
        check(color.shape[0]**2*(1+len(layers))<=16777216,"texture memory limit")
        color=np.where(color<=.04045,color/12.92,((color+.055)/1.055)**2.4)
        layers[key]=np.dstack([color,orm[:,:,1:],2*n-1])
    idx=indices.reshape(-1,3)
    uv=array(doc,data,p["attributes"]["TEXCOORD_0"])
    t=array(doc,data,p["attributes"]["TANGENT"])
    check(t.shape==(len(uv),4) and uv.shape[1]==2 and idx.max()<len(uv),
          "invalid texture channels")
    result[:,:18]=np.column_stack([uv,zup(t),t[:,3]])[idx].reshape(-1,18)
    result[:,18]=list(layers).index(key)
    result[:,19]=normal.get("scale",1.)
    check(np.isfinite(result).all() and abs(result).max()<1.e8,"invalid surface mapping")
    return result


class Scene:
    def __init__(self,source,include=None,offsets=None,overrides=None):
        doc,data=load(source) if isinstance(source,(str,Path)) else source
        chunks=[]
        colors=[]
        layers={}
        maps=[]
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
            if doc.get("textures"):
                maps.append(mapping(doc,data,primitive,material,idx,layers))
            chunks.append(triangles)
            colors.append(np.tile(color,(len(triangles),1)))
        check(chunks,"empty selection")
        self.triangles=np.ascontiguousarray(np.vstack(chunks),dtype="f4")
        self.materials=np.ascontiguousarray(np.vstack(colors),dtype="f4")
        check(np.isfinite(self.triangles).all() and np.isfinite(self.materials).all(),"nonfinite mesh")
        check(self.materials.shape==(len(self.triangles),8),"invalid materials")
        self.surface_args=()
        if layers:
            atlas=np.ascontiguousarray(list(layers.values()),dtype="f4")
            self.surface_args=(np.ascontiguousarray(np.vstack(maps)),atlas,atlas.shape[1],len(layers))
        self.points=self.triangles[:,:,:3].reshape(-1,3)

    def render(self,eye=(1,.8,.42),size=(960,960),rays=4,aa=1,ground=False,
               bg="e0e5e9",center=None,scale=None,margin=.09,up=None,threads=None,
               lighting="classic",light_angle=0,*,capture=False,distance=None):
        """With capture=True return (RGB, maps) for one sample per pixel.

        By default projection is orthographic. Set distance in meters for a
        pinhole at center + distance * unit(eye). Scale is pixels per meter
        on the plane through center perpendicular to eye. All vertices must
        be in front of the pinhole. Ground shadows require orthographic mode.

        Masks use triangle >= 0. Depth is signed meters toward the eye relative
        to the camera center. Geometric normals are in world Z-up coordinates.
        """
        check(not capture or aa==1,"capture requires aa=1")
        if distance is not None:
            check(not ground,"ground requires orthographic projection")
            distance=ct.c_float(distance).value
            check(np.isfinite(distance) and distance>0,"distance must be finite and positive")
            check(hasattr(native_studio,"studio_perspective"),"rebuild studio.dll for perspective")
        check(lighting in LIGHTS,"unknown lighting preset")
        check(np.isfinite(light_angle) and (lighting!="classic" or light_angle==0),
              "light_angle requires softbox or strip lighting and finite degrees")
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
                span=hi[:2]-lo[:2]
                if distance is not None:
                    extent-=np.asarray(center)@axes.T
                    check(np.all(extent[:,2]<distance),"mesh reaches or crosses the camera plane")
                    projected=extent[:,:2]/(1-extent[:,2:]/distance)
                    span=2*np.max(np.abs(projected),axis=0)
                scale=(1-margin)*min(np.array(size)/np.maximum(span,1e-9))
        bg=np.array(bytes_to_rgb(bg))**2.2
        params=np.ascontiguousarray([center,right,down,eye,bg],dtype="f4")
        check(params.shape==(5,3) and np.isfinite(params).all() and 0<scale<1e8,"invalid camera")
        arr=np.zeros((h,w,3),np.float32)
        threads=threads or min(6,os.cpu_count() or 1)
        check(1<=threads<=64,"invalid thread count")
        surfaces=(None,None,0,0)
        if self.surface_args:
            mapping,atlas,n,count=self.surface_args
            surfaces=(mapping.ctypes.data_as(float_ptr),atlas.ctypes.data_as(float_ptr),n,count)
        args=(self.triangles,self.materials,len(self.triangles),params,scale*aa,w,h,
              rays,int(ground),threads,arr,*surfaces,LIGHTS.index(lighting),
              np.deg2rad(light_angle%360))
        buffers=(None,None,None)
        if capture:
            ids=np.empty((h,w),dtype=np.int32)
            depth=np.empty((h,w),dtype="f4")
            normals=np.empty_like(arr)
            buffers=(ids.ctypes.data_as(id_ptr),depth.ctypes.data_as(float_ptr),
                     normals.ctypes.data_as(float_ptr))
        if distance is not None:
            native_studio.studio_perspective.argtypes=capture_types+[ct.c_float]
            ret=native_studio.studio_perspective(*args,*buffers,distance)
            check(ret!=2,"mesh reaches or crosses the camera plane or projection overflowed")
        elif capture:
            native_studio.studio_capture.argtypes=capture_types
            ret=native_studio.studio_capture(*args,*buffers)
        else:
            ret=native_studio.studio_lit(*args)
        check(ret==0,"renderer failed")
        bright=arr>.82
        arr[bright]=1-.18*np.exp(-((arr[bright]-.82)/.18))
        img=Image.fromarray((np.maximum(arr,0)**(1/2.2)*255+.5).astype("u1"))
        if capture:
            maps=dict(triangle=ids,depth=depth,normal=normals,
                      axes=axes,scale=float(scale),center=np.asarray(center))
            if distance is not None:
                maps["distance"]=distance
            return img,maps
        return img.resize(size,Image.Resampling.LANCZOS) if aa!=1 else img


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--eye",nargs=3,type=float,default=(1,.8,.42))
    parser.add_argument("--size",nargs=2,type=int,default=(960,960))
    parser.add_argument("--rays",type=int,default=4)
    parser.add_argument("--aa",type=int,default=1)
    parser.add_argument("--lighting",choices=LIGHTS,default="classic")
    parser.add_argument("--light-angle",type=float,default=0,
                        help="rotate the studio lights counterclockwise in screen degrees")
    parser.add_argument("--ground",action="store_true")
    parser.add_argument("--pose",help="pose name for a rigid directory")
    parser.add_argument("--step",type=int,default=-1,help="sample index (-1 is the last)")
    options=vars(parser.parse_args())
    source=Path(options.pop("source"))
    pose,step=options.pop("pose"),options.pop("step")
    if source.is_dir():
        from rig_studio import RigScene
        scene=RigScene(source).seek(pose,step)
    else:
        check(pose is None and step==-1,"expected a rigid directory for pose controls")
        scene=Scene(source)
    out=options.pop("output")
    with Path(out).open("xb") as stream:
        scene.render(**options).save(stream,format="PNG")
