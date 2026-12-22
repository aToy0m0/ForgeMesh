from pathlib import Path
import json
from tempfile import TemporaryDirectory

from project import package

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    dest=root/"lamp"
    result=package(dest,name="Lamp",steps=2,axes=True)
    assert result["ok"] and result["viewer"]["frames"]==21
    assert result["static"]["triangles"]==result["rig"]["triangles"]
    assert not result["viewer"]["flagged_steps"]
    assert json.loads((dest/"summary.json").read_text())==result
    assert (dest/"assembly/model.glb").is_file() and (dest/"rig/rig.json").is_file()
    snapshot,=(root/"history").iterdir()
    assert (snapshot/"model.glb").read_bytes()==(dest/"assembly/model.glb").read_bytes()
    assert not (dest/"history").exists()
    page=(dest/"review.html").read_text(encoding="utf8")
    assert "id=\"explode\"" in page and (dest/"SM_Lamp.glb").is_file()
    for args in [dict(name="../escape"),dict(steps=0),dict(checks=dest/"checks.json"),
                 dict(sheet=root/"sheet.png")]:
        try:
            package(root/"invalid",**args)
            raise AssertionError("invalid job accepted")
        except ValueError:
            assert not (root/"invalid").exists()
    bad=root/"bad.json"
    bad.write_text(json.dumps(dict(anchor="Base")))
    failure=package(root/"missing",recipe=dest/"recipe.json",checks=bad)
    assert failure["stage"]=="assembly" and failure["report"]["failures"]==["unmounted"]
    assert not (root/"missing").exists()
    try:
        package(dest)
        raise AssertionError("reused destination")
    except ValueError:
        pass
print("PASS")
