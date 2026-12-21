import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parent
scene = json.loads((root/"probe.json").read_text(encoding="utf-8-sig"))
with TemporaryDirectory() as directory:
    src = Path(directory)/"試作 λ 01.json"
    dst = src.with_suffix(".glb")

    def run(valid=True):
        src.write_text(json.dumps(scene))
        p = subprocess.run([root/"forge.exe",src,dst],capture_output=True)
        report = json.loads(p.stdout)
        assert report["ok"] == valid and p.returncode == int(not valid), report
        return report

    assert run()["triangles"] == 4608
    first = dst.read_bytes()
    run()
    assert dst.read_bytes() == first
    head = next(p for p in scene["parts"] if p["id"]=="head")
    head["rings"][-1][0] += 4
    assert abs(next(p for p in run()["parts"] if p["id"]=="head")["size_cm"][2]-31)<.001
    last = dst.read_bytes()
    for key,value in [("id","band"),("material","missing"),("segments",2),("rings",[[1,2,3],[1,2,3]]),("rotate",[0]),("typo",1)]:
        original = head.copy()
        head[key]=value
        print(run(False)["error"])
        assert dst.read_bytes()==last
        head.clear()
        head.update(original)
print("PASS")
