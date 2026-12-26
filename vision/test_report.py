"""Exercise the aggregate allowlist and deterministic publication boundary."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import numpy as np
from report import checked, differences, publish, read

a,b="links-fixtures","links-mix"
first=[[.6,.7,.4,.5],[.3,.4,.4,.5]]
second=[[.5,.6,.3,.4],[.5,.7,.5,.6]]
data=dict(scope="smoke",pooling="separate",members=2,steps=10,
          train=[12,12,12,12],views=[3,3],
          scores={a:[first,first],b:[second,second]},
          comparisons=[[b,a,"f1"],[b,a,"pq"]],
          diagnostic={b:[2,3,2,.34,.7]},flats={a:[2,1,.02],b:[2,0,.03]})
assert checked(data)==data
one,two=list(differences(data))
np.testing.assert_allclose(one[3:8],[.05,-.1,.2,-.1,.2])
assert one[-1]==1 and abs(two[3])<1e-8
for path,v in [
    (["note"],"arbitrary"),(["scope"],"../../unsafe"),(["steps"],True),
    (["steps"],np.inf),(["train",2],-1),(["members"],0),(["scores",a,0,1,0],np.nan),
    (["scores",b,0,0,1],1.01),(["scores",b,0,0,2],"0.5"),(["scores",a,0],[]),
    (["scores","foreign"],[first,first]),(["comparisons",0,0],"foreign"),
    (["comparisons",0,2],"foreign"),(["diagnostic",b,2],4),(["diagnostic",b,4],.9),
    (["flats",b,1],4),(["flats",a,0],3),(["flats",a,2],False)]:
    bad=deepcopy(data)
    obj=bad
    for k in path[:-1]:
        obj=obj[k]
    obj[path[-1]]=v
    with np.testing.assert_raises(ValueError):
        checked(bad)
full=deepcopy(data)
for arm in [a,b]:
    full["scores"][arm]=[[r[:4]+[.9] for r in rep] for rep in data["scores"][arm]]
full["comparisons"]=[[b,a,"covering"]]
assert list(differences(checked(full)))[0][3]==0
mixed=deepcopy(full)
mixed["scores"][b][0][0].pop()
with np.testing.assert_raises(ValueError):
    checked(mixed)
with TemporaryDirectory() as tmp:
    base=Path(tmp)
    src=base/"notes.json"
    src.write_text('{"steps":5,"steps":9}',encoding="utf8")
    with np.testing.assert_raises(ValueError):
        read(src)
    src.write_text(json.dumps(data),encoding="utf8")
    for dest in ["a","b"]:
        publish(read(src),base/dest)
        assert read(base/dest/"scores.json")==data
    with np.testing.assert_raises(FileExistsError):
        publish(data,base/"a")
    x=(base/"a/review.zip").read_bytes()
    assert x==(base/"b/review.zip").read_bytes()
    assert tmp.encode() not in x
    with ZipFile(base/"a/review.zip") as z:
        assert z.testzip() is None
        assert sorted(z.namelist())==["README.md","SHA256SUMS","ja.md","scores.json"]
        assert all(e.date_time==(1980,1,1,0,0,0) and e.create_system==0 for e in z.infolist())
        for line in z.read("SHA256SUMS").decode().splitlines():
            digest,name=line.split("  ")
            assert hashlib.sha256(z.read(name)).hexdigest()==digest
        assert "実行経路" in z.read("ja.md").decode()
print("PASS: allowlist, invalid fields, paired statistics, archives and reproducible bytes")
