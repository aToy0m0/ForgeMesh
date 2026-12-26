"""Smoke tests run on CPU or, when supplied, the target CUDA device."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import torch
from field import boundaries
from train import read_data, schedule, train


def sample():
    rng = np.random.default_rng(10)
    shape = (12,88,88)
    faces = np.zeros(shape,dtype="u2")
    faces[:,8:80,8:80]=1
    faces[:,8:80,44:80]=2
    return dict(faces=faces, rgb=rng.integers(0,256,shape+(3,),dtype="u1"),
                depth=np.zeros(shape,dtype="f2"),normals=np.zeros(shape+(3,),dtype="i1"),
                group=np.arange(12),source=np.repeat(np.arange(4),3))


def compare(device):
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        path=root/"sample.npz"
        for key in ("group","rgb","depth","faces"):
            data=sample()
            if key=="depth":
                data[key][0,0,0]=np.nan
            elif key=="faces":
                data[key][0]=0
            else:
                data[key][-1]=data[key][0]
            np.savez(path,**data)
            with np.testing.assert_raises(ValueError):
                read_data(path)
        data=sample()
        np.savez(path,**data)
        assert np.array_equal(schedule(42,5,data["source"],"geometry"),
                              schedule(42,5,data["source"],"mix"))
        assert not (data["source"][schedule(17,100,data["source"],"mix")]==3).any()
        assert not boundaries(np.array([1,1,0,3,3])[None]).any()
        assert boundaries(data["faces"]).sum()==12*72*2
        def run(name,seed=42,**kwargs):
            return train(path,root/name,"context-geometry",seed,6,3,device,**kwargs)
        a=run("full")
        assert run("split",stop=3) is None
        with np.testing.assert_raises(ValueError):
            run("split",seed=41,resume=True)
        b=run("split",resume=True)
        def state(name):
            return torch.load(root/name/"latest.pt",weights_only=True,map_location="cpu")
        full,split=state("full"),state("split")
        for key in ("model","selected"):
            for k,v in full[key].items():
                torch.testing.assert_close(v,split[key][k],rtol=0,atol=0)
        assert a["selected"]["validation_f1"]==b["selected"]["validation_f1"]
        with np.testing.assert_raises(FileExistsError):
            run("full")
        print("PASS", device, "exact final and selected weights, restart, split integrity")


if __name__=="__main__":
    compare(sys.argv[1] if len(sys.argv)>1 else "cpu")
