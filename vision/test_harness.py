"""Run a small comparison including a notebook import and integrity failures."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import numpy as np
import harness as h
from test_training import sample

def run():
    assert h.ARMS==h.report.ARMS
    with TemporaryDirectory() as temp:
        base=Path(temp)
        items=[]
        arr=sample()
        for i in range(6):
            p=base/f"part-{i}.npz"
            np.savez(p,parent=np.full(32,i,dtype="u1"),
                     **{k:arr[k][2*i:2*i+2] for k in ("rgb","faces","normals","depth")})
            items.append(p)
        roles=[[p] for p in items[:4]]
        study=base/"run"
        def plan(test):
            h.prepare(study,roles,test,["tiny-plates","links-mix"],[17],2,1,"pq","smoke")
        for invalid in [items[3:],items[4:5],[items[4],items[4]]]:
            with np.testing.assert_raises(ValueError):
                plan(invalid)
            assert not study.exists()
        plan(items[4:])
        assert not (study/"evaluation").exists()
        with np.testing.assert_raises(FileNotFoundError):
            h.score(study)
        planfile=study/"plan.json"
        original=planfile.read_bytes()
        planfile.write_bytes(original+b" ")
        with np.testing.assert_raises(ValueError):
            h.fit(study,"cpu")
        planfile.write_bytes(original)
        folder=base/"notebook"
        h.train(study/"training.npz",folder,"tiny-plates",17,2,1,"cpu")
        target=base/"import.zip"
        with ZipFile(target,"w") as z:
            z.write(folder/"weights.pt","model/member-0.pt")
            z.write(folder/"run.json","run.json")
            z.write(folder/"curve.json","curve.json")
            z.writestr("train.py","raise RuntimeError()")
        h.receive(study,target)
        assert not (study/"tiny-plates-17/train.py").exists()
        with np.testing.assert_raises(FileExistsError):
            h.receive(study,target)
        h.fit(study,"cpu")
        frozen=study/"models/links-mix-17/model.json"
        raw=frozen.read_bytes()
        frozen.write_bytes(raw+b" ")
        with np.testing.assert_raises(ValueError):
            h.score(study)
        assert not (study/"evaluation").exists()
        frozen.write_bytes(raw)
        h.score(study)
        with np.testing.assert_raises(FileExistsError):
            h.score(study)
        data=h.report.read(study/"evaluation/scores.json")
        assert data["views"]==[2,2] and data["comparisons"]==[["links-mix","tiny-plates","pq"]]
        assert len(data["scores"]["links-mix"][0][0])==5
        h.report.publish(data,base/"review")
        assert (base/"review/review.zip").is_file()
        assert "Execution check only" in (base/"review/README.md").read_text(encoding="utf8")
        assert "COVERING" in (base/"review/README.md").read_text(encoding="utf8")
        with np.testing.assert_raises(ValueError):
            h.prepare(base/"invalid",roles,items[4:],["tiny-plates","links-mix"],
                      [17],2,1,"covering","smoke")
        print("PASS: isolated training payload, locked study, notebook intake, evaluation and review")
if __name__=="__main__":
    run()
