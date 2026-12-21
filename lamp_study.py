"""Try a surface recipe and a timed motion on the inspection lamp."""
import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from alloy import finish, finish_rig
from clip import export_clip
from finish_editor import editor
from mesh import check
from project import package, record
from rig_studio import RigScene


def study(destination,language="en"):
    out = Path(destination)
    check(not out.exists(),"choose a new output folder")
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/"lamp"
        result = package(folder,name="Lamp",language=language,axes=True)
        check(result["ok"],"could not build lamp")
        style = dict(enamel=dict(preset="bronze",repeat=4),
                     slate=dict(preset="gunmetal",color="243b49",repeat=8),
                     alloy=dict(preset="steel",repeat=6),
                     titanium=dict(preset="titanium",repeat=7))
        record(folder/"finish.json",style)
        src = folder/"SM_Lamp.glb"
        finish(src,folder/"SM_Lamp_Finish.glb",style)
        editor(src,folder/"finish.html",style,language=language)
        # Keep a separate copy of the checks used for the planted base.
        checks = json.loads((folder/"checks.json").read_text(encoding="utf-8"))
        checks["ground"] = ["Base"]
        record(folder/"stand.json",checks)
        frames = []
        for i in range(49):
            t = math.sin(math.pi*i/48)**2
            ops = dict(Yoke=dict(angle=42*t),Head=dict(axis=[0,1,0],angle=-24*t))
            frames.append(dict(ops=ops))
        motion = dict(fps=24,frames=frames)
        record(folder/"motion.json",motion)
        clip = folder/"swing"
        report = export_clip(folder/"assembly/model.glb",clip,checks,motion,
                             name="Swing",language=language)
        check(report["ok"],"lamp did not pass the motion check")
        finish_rig(clip/"rig",clip/"coated",style,256)
        scene = RigScene(clip/"coated").seek("Swing",24)
        scene.render(eye=(1,-.45,.38),ground=True,aa=2).save(folder/"swing.png")
        folder.rename(out)
    return report


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--language",choices=["en","ja"],default="en")
    args = parser.parse_args()
    print(json.dumps(study(args.destination,args.language),allow_nan=False))
