import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from mesh import load, array

root = Path(__file__).resolve().parent
sample = json.loads((root/"probe.json").read_text())
section = [[0,0],[4,0],[4,4],[2,2],[0,4]]
with TemporaryDirectory() as tmp:
    source = Path(tmp)/"input.json"
    output = source.with_suffix(".glb")
    def build(p, valid=True):
        source.write_text(json.dumps(dict(materials=sample["materials"],parts=[p])))
        proc = subprocess.run([root/"forge.exe",source,output],capture_output=True)
        assert (proc.returncode==0)==valid, proc.stdout
        return load(output) if valid else None
    for sign in (1,-1):
        part = dict(id="shell", material="ceramic",
                    sections=[[[x*sign,y,z] for x,y in section] for z in (0,2)])
        doc,data = build(part)
        p = doc["meshes"][0]["primitives"][0]
        indices = array(doc,data,p["indices"]).reshape(-1,3)
        v = array(doc,data,p["attributes"]["POSITION"])
        a,b,c = v[indices].transpose(1,0,2)
        assert len(indices)==16 and np.isclose((np.cross(a,b)*c).sum()/6,24e-6)
    part["sections"][0].pop()
    build(part,False)
    print("PASS")
