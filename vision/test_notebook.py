"""Check that the distributed notebook is clean and embeds the exact CLI sources."""
import ast
import json
from pathlib import Path
from notebook import build, FILES

root=Path(__file__).resolve().parent
notebook=json.loads((root/"surface-lab.ipynb").read_text(encoding="utf8"))
assert notebook==build()==build()
assert set(notebook["metadata"])=={"kernelspec"}
embedded={}
for cell in notebook["cells"]:
    assert not cell["metadata"]
    if cell["cell_type"]!="code":
        continue
    assert cell["outputs"]==[] and cell["execution_count"] is None
    source="".join(cell["source"])
    tree=ast.parse(source)
    if source.startswith("(work / "):
        call=tree.body[0].value
        filename=ast.literal_eval(call.func.value.right)
        assert filename in FILES and filename not in embedded
        embedded[filename]=ast.literal_eval(call.args[0])
assert tuple(embedded)==FILES
for name in FILES:
    assert embedded[name]==(root/name).read_text(encoding="utf8")
print("PASS: empty outputs, clean metadata, parseable cells, exact CLI sources")
