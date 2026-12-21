from pathlib import Path
import json
import tempfile
import subprocess
import numpy as np
from compare import load,world

root = Path(__file__).resolve().parent
model = json.loads((root/"probe.json").read_text())
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/"group.json"
    def generate(ok=True):
        path.write_text(json.dumps(model))
        dest = path.with_suffix(".glb")
        proc = subprocess.run([root/"forge.exe",path,dest], capture_output=True)
        assert (proc.returncode==0)==ok, proc.stdout
        if ok:
            return load(dest)
    plain = generate()
    model["groups"] = [dict(name="base",pivot=[10,20,5]),dict(name="head",parent="base",pivot=[0,0,39])]
    for i,p in enumerate(model["parts"]):
        p["group"] = "head" if i in range(3,8) else "base"
    doc,data = generate()
    assert doc["nodes"][0]["children"]==[1]
    assert np.allclose(doc["nodes"][1]["translation"],[-.1,.34,.2])
    def bounds(pair):
        v=np.vstack([p for _,p,_ in world(*pair)])
        return v.min(0),v.max(0)
    assert np.allclose(bounds(plain),bounds((doc,data)))
    model["groups"][0]["parent"]="head"
    generate(False)
print("PASS")
