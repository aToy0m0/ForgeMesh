"""Apply a local surface recipe to a baked mesh and embed repeated PNG maps."""
import argparse
import ctypes as ct
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from mesh import array, check, load, save
from parts import bytes_to_rgb

# Grain amplitude, directional brushing and scratch density response.
PATTERNS = {"satin":(.23,.15,.12), "brushed":(.66,.96,.22),
            "cast":(.91,.04,.36), "weathered":(.67,.22,.97)}
PRESETS = {
    "titanium":dict(color="9d9ca3",metal=.92,rough=.42,pattern="brushed",relief=.39,repeat=1.5),
    "steel":dict(color="bbc2cb",metal=.98,rough=.29,pattern="brushed",relief=.25,repeat=2.0),
    "gunmetal":dict(color="565d66",metal=.87,rough=.49,pattern="cast",relief=.48,repeat=1.3),
    "aluminium":dict(color="d8d9da",metal=.93,rough=.39,pattern="satin",relief=.21,repeat=1.4),
    "bronze":dict(color="c39361",metal=.89,rough=.45,pattern="weathered",relief=.34,repeat=1.2),
    "enamel":dict(color="ab5241",metal=.24,rough=.48,pattern="weathered",relief=.39,repeat=1.15)}


def tile(pattern, size, seed):
    check(pattern in PATTERNS and type(size) is int and 32<=size<=2048
          and not size & (size-1), "invalid pattern or size")
    check(type(seed) is int and 0<=seed<=0xffffffff, "invalid seed")
    native = ct.CDLL(str(Path(__file__).resolve().with_name("finish.dll")))
    generate = native.finish_tile
    generate.argtypes = [ct.c_int,ct.c_uint32,ct.c_float,ct.c_float,ct.c_float,
                         np.ctypeslib.ndpointer(dtype=np.uint8,flags="C_CONTIGUOUS")]
    fields = np.empty((size,size,9),np.uint8)
    check(generate(size,seed,*PATTERNS[pattern],fields)==0,"cannot generate tile")
    images = []
    for rgb in np.split(fields,3,axis=2):
        buf = BytesIO()
        Image.fromarray(rgb).save(buf,format="PNG",compress_level=5)
        images.append(buf.getvalue())
    return images


def linear(color):
    check(isinstance(color,str) and len(color)==6 and
          all(c in "0123456789abcdefABCDEF" for c in color),"expected RRGGBB")
    rgb = np.array(bytes_to_rgb(color))
    return np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4).tolist()


def resolve(material, values):
    check(isinstance(values,dict) and not set(values)-{"preset","color","metal","rough",
          "pattern","relief","repeat"},"unknown surface property")
    p = material["pbrMetallicRoughness"]
    color = np.array(p["baseColorFactor"][:3])
    srgb = np.where(color<=.0031308,12.92*color,1.055*color**(1/2.4)-.055)
    defaults = dict(color="".join(f"{round(255*x):02x}" for x in srgb),
                    metal=p.get("metallicFactor",1),rough=p.get("roughnessFactor",1),
                    pattern="none",relief=0.,repeat=1.)
    if "preset" in values:
        check(values["preset"] in PRESETS,"unknown preset")
        defaults.update(PRESETS[values["preset"]])
    style = {**defaults,**values}
    style.pop("preset",None)
    linear(style["color"])
    check(style["pattern"]=="none" or style["pattern"] in PATTERNS,"unknown pattern")
    for k,low,high in [("rough",0,1),("metal",0,1),("relief",0,2),("repeat",.05,20)]:
        check(type(style[k]) in (int,float) and low<=style[k]<=high, "invalid "+k)
    return style


def add_maps(doc, data, pattern, images):
    start = len(doc.setdefault("textures",[]))
    for channel,png in zip(["color","orm","normal"],images):
        name = pattern+"_"+channel
        entries = doc.setdefault("images",[])
        doc["textures"].append(dict(source=len(entries),name=name))
        entries.append(dict(name=name,bufferView=len(doc["bufferViews"]),mimeType="image/png"))
        doc["bufferViews"].append(dict(buffer=0,byteOffset=len(data),byteLength=len(png)))
        data.extend(png)
        data.extend(bytes(-len(data)%4))
    return start


def baked_slots(doc):
    check(doc["asset"].get("generator")=="ForgeMesh" and not doc.get("textures")
          and not doc.get("images") and len(doc["meshes"])==1,"expected untextured bake")
    slots = doc["materials"]
    names = [m["name"] for m in slots]
    check(len(names)==len(set(names)), "duplicate material names")
    uv = {}
    for p in doc["meshes"][0]["primitives"]:
        m = p["material"]
        attr = p["attributes"]
        check(m not in uv and {"TANGENT","TEXCOORD_0"}<=set(attr),"bake the mesh first")
        uv[m] = attr["TEXCOORD_0"]
    check(set(uv)==set(range(len(slots))) and len(set(uv.values()))==len(slots),
          "expected one UV accessor per material")
    return names,uv


def apply(doc,raw,uv,names,recipe,output,swatch):
    styles = {i:resolve(doc["materials"][i],recipe[n]) for i,n in enumerate(names) if n in recipe}
    maps = {}
    data = bytearray(raw)
    for i,style in styles.items():
        m = doc["materials"][i]
        p = m["pbrMetallicRoughness"]
        p.update(metallicFactor=style["metal"],roughnessFactor=style["rough"])
        p["baseColorFactor"][:3] = linear(style["color"])
        key = style["pattern"]
        if key=="none":
            continue
        if key not in maps:
            maps[key] = add_maps(doc,data,key,swatch(key))
        index = maps[key]
        p.update(baseColorTexture=dict(index=index), metallicRoughnessTexture=dict(index=index+1))
        m["normalTexture"] = dict(index=index+2,scale=style["relief"])
        array(doc,data,uv[i])[:] *= style["repeat"]
    save(output,doc,data)
    return dict(materials=len(styles),patterns=list(maps),images=len(maps)*3)


def finish(source,output,recipe,size=512,seed=17):
    doc,raw = load(source)
    names,uv = baked_slots(doc)
    check(isinstance(recipe,dict) and recipe and set(recipe)<=set(names),"unknown or empty material set")
    return apply(doc,raw,uv,names,recipe,output,lambda k:tile(k,size,seed))


def finish_rig(source,output,recipe,size=512,seed=17):
    """Apply a shared recipe to pivot-local meshes and keep the checked motion keys."""
    from ue_rig import read_rig
    source,output = Path(source),Path(output)
    check(not output.exists(),"output directory already exists")
    check(isinstance(recipe,dict) and recipe,"empty material set")
    rig = read_rig(source)
    cache = {}
    def swatch(key):
        if key not in cache:
            cache[key] = tile(key,size,seed)
        return cache[key]
    found = set()
    changed = 0
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)/"rig"
        stage.mkdir()
        for i in range(len(rig["parts"])):
            name = f"SM_Part_{i:04d}.glb"
            doc,raw = load(source/name)
            names,uv = baked_slots(doc)
            common = set(names) & recipe.keys()
            if common:
                apply(doc,raw,uv,names,recipe,stage/name,swatch)
                found.update(common)
                changed += 1
            else:
                (stage/name).write_bytes((source/name).read_bytes())
        check(found==set(recipe),"unknown material in rig recipe")
        (stage/"rig.json").write_bytes((source/"rig.json").read_bytes())
        stage.rename(output)
    return dict(parts=len(rig["parts"]),changed=changed,materials=len(found),patterns=list(cache))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--recipe",type=Path,required=True)
    parser.add_argument("--size",type=int,default=512)
    parser.add_argument("--seed",type=int,default=17)
    args = parser.parse_args()
    settings = json.loads(args.recipe.read_text(encoding="utf-8-sig"))
    run = finish_rig if Path(args.source).is_dir() else finish
    print(json.dumps(run(args.source,args.output,settings,args.size,args.seed)))
