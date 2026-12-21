import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bake import bake
from finish_editor import editor
from mesh import load, save
from parts import Assembly
from solid import Solids

a = Assembly()
a.group("body")
a.material("paint","2b7476")
a.material("rim","969595")
a.block("case","paint",[0,0,3],[12,7,6])
a.block("trim","rim",[0,0,6],[13,7,1])
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    a.export(root/"raw")
    Solids(root/"raw.glb").write(root/"part.glb")
    src = root/"sample.glb"
    bake(root/"part.glb",src)
    doc, raw = load(src)
    doc["nodes"][0]["name"] = "</script><em>test</em>"
    mesh = root/"baked.glb"
    save(mesh,doc,raw)
    page = root/"test.html"
    info = editor(mesh,page,{"rim":dict(preset="steel",rough=.21)},size=64,language="ja")
    assert info["materials"]==2 and info["triangles"]>0
    html = page.read_text(encoding="utf-8")
    assert str(root) not in html and "http:" not in html and "https:" not in html
    assert "<em>test" not in html and "__EDITOR__" not in html
    data = json.loads(html.split('id="payload" type="application/json">')[1].split("</script>")[0])
    assert data["doc"]==doc and base64.b64decode(data["raw"])==raw
    assert data["lang"]=="ja" and len(data["tiles"])==4
    for images in data["tiles"].values():
        assert len(images)==3 and all(base64.b64decode(s).startswith(b"\x89PNG") for s in images)
    slots = dict(zip([m["name"] for m in doc["materials"]],data["styles"]))
    assert slots["rim"]["rough"]==.21 and slots["paint"]["color"]=="2b7476"
    for options in [dict(language="it"),dict(size=37),dict(recipe={"missing":{}}),
                    dict(recipe={"paint":{"metal":-1}})]:
        try:
            editor(src,root/"bad.html",**options)
        except ValueError:
            continue
        raise AssertionError(options)
    try:
        editor(src,page,size=32)
    except FileExistsError:
        pass
    else:
        raise AssertionError("replaced editor")
print("PASS stored swatches, clean local bake, overrides and escaped markup")
