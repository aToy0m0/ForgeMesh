"""Fit horizontal dimensions to calibrated orthographic silhouettes."""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from compare import camera_axes, project, world
from mesh import load, save, check


def fit(source,config,output):
    doc,data=load(source)
    parts=list(world(doc,data))
    factors=np.ones(3)
    summary=[]
    seen=set()
    for view in json.loads(Path(config).read_text(encoding="utf-8-sig")):
        axis=int(np.argmax(np.abs(camera_axes(view)[0])))
        check(axis not in seen, "use one mask per horizontal dimension")
        seen.add(axis)
        mask=np.array(Image.open(Path(config).parent/view["mask"]).convert("L"))>127
        h,w=mask.shape
        hit=project(parts,view,(w,h))[0]>=0
        check(mask.any() and hit.any() and not hit[:,[0,-1]].any()
              and not hit[[0,-1]].any(),"empty or clipped input")
        center=view["origin"][0]
        x=np.arange(w)+.5
        original=int(hit.sum())
        def score(s):
            # Score nearest-neighbor trial masks. Count any overflow as excess.
            indices=np.floor((x-center)/s+center).astype(int)
            valid=(indices>=0)&(indices<w)
            sim=hit[:,indices.clip(0,w-1)]&valid
            intersection=int((sim&mask).sum())
            return intersection/(int(mask.sum())+max(int(sim.sum()),round(original*s))-intersection)
        trial=max(range(75,126),key=lambda n:score(n/100))/100
        if score(trial)>score(1):
            factors[axis]=trial
        summary.append(dict(eye=view["eye"],factor=factors[axis]))
    check(seen,"no views")
    scene=doc["scenes"][doc.get("scene",0)]
    root=dict(name="SilhouetteFit",scale=factors.tolist(),children=scene["nodes"])
    scene["nodes"]=[len(doc["nodes"])]
    doc["nodes"].append(root)
    save(output,doc,data)
    return summary


if __name__=="__main__":
    print(json.dumps(fit(*sys.argv[1:])))
