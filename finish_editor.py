"""Package a baked static mesh and procedural swatches in an offline material editor."""
import argparse
from base64 import b64encode
import json
from pathlib import Path

import numpy as np
from alloy import PATTERNS, PRESETS, baked_slots, resolve, tile
from mesh import array, check, load


def editor(source, output, recipe=None, *, size=512, seed=17, language="en"):
    check(language in ("en","ja"),"unknown language")
    doc, raw = load(source)
    names,_ = baked_slots(doc)
    nodes = doc["nodes"]
    check(len(nodes)==1 and nodes[0].get("mesh")==0 and
          not {"matrix","rotation","scale"} & set(nodes[0]) and
          nodes[0].get("translation",[0,0,0])==[0,0,0], "expected one static bake")
    if recipe is None:
        recipe = {}
    check(isinstance(recipe,dict) and set(recipe)<=set(names), "unknown material")
    styles = [resolve(m,recipe.get(m["name"],{})) for m in doc["materials"]]
    lo,hi = np.full(3,np.inf),np.full(3,-np.inf)
    count = 0
    for p in doc["meshes"][0]["primitives"]:
        attr = p["attributes"]
        check(p.get("mode",4)==4 and {"POSITION","NORMAL","TANGENT","TEXCOORD_0"}<=set(attr),
              "expected a triangle mesh with UVs and tangents")
        xyz = array(doc,raw,attr["POSITION"])
        for key,cols in [("POSITION",3),("NORMAL",3),("TANGENT",4),("TEXCOORD_0",2)]:
            values = array(doc,raw,attr[key])
            check(values.dtype==np.float32 and values.shape==(len(xyz),cols) and
                  np.isfinite(values).all(), "invalid "+key)
        ix = array(doc,raw,p["indices"])
        check(ix.dtype==np.uint32 and ix.shape[1]==1 and len(ix)%3==0 and ix.max()<len(xyz),
              "invalid bake indices")
        count += len(ix)//3
        lo,hi = np.minimum(lo,xyz.min(0)),np.maximum(hi,xyz.max(0))
    check((hi-lo).max()>0 and len(raw)%4==0,"empty or unaligned bake")
    def pack(b):
        return b64encode(b).decode("ascii")
    payload = dict(doc=doc,raw=pack(raw),styles=styles,presets=PRESETS,
                   bounds=[lo.tolist(),hi.tolist()],count=count,lang=language,
                   tiles={k:list(map(pack,tile(k,size,seed))) for k in PATTERNS})
    root = Path(__file__).resolve().parent
    page = (root/"finish.html").read_text(encoding="utf-8")
    script = (root/"finish.js").read_text(encoding="utf-8")
    data = json.dumps(payload,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    page = page.replace("__EDITOR__",script).replace("__MODEL__",data)
    check(Path(source).resolve()!=Path(output).resolve(),"choose a different output")
    check(Path(output).suffix.lower()==".html","expected .html output")
    with Path(output).open("x",encoding="utf-8",newline="\n") as f:
        f.write(page)
    return dict(materials=len(names),triangles=count,tile_size=size,seed=seed)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--recipe",type=Path)
    parser.add_argument("--size",type=int,default=512)
    parser.add_argument("--seed",type=int,default=17)
    parser.add_argument("--language",choices=["en","ja"],default="en")
    args = parser.parse_args()
    recipe = json.loads(args.recipe.read_text(encoding="utf-8-sig")) if args.recipe else None
    print(json.dumps(editor(args.source,args.output,recipe,size=args.size,seed=args.seed,
                            language=args.language)))
