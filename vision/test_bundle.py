"""Check parent grouping, invalid input, clean output and a full deployment round-trip."""
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
import numpy as np
import torch
from bundle import pack, calibrate
from infer import infer
from train import train, read_data
from test_training import sample


def check():
    torch.set_num_threads(2)
    with TemporaryDirectory() as temp:
        root=Path(temp)
        arrays=sample()
        files=[]
        for i in range(5):
            f=root/f"{i}.npz"
            idx=[2*i,2*i+1]
            # Different captures of the same mesh, including different node subsets.
            np.savez(f,parent=np.full(32,i%4,np.uint8),
                     **{k:arrays[k][idx] for k in ("rgb","faces","normals","depth")})
            files.append([f])
        dest=root/"data.npz"
        for bad in [files[:3]+files[:1],files[:3]+files[4:]]:
            with np.testing.assert_raises(ValueError):
                pack(dest,bad)
            assert not dest.exists()
        roles=[files[0]+files[4]]+files[1:4]
        pack(dest,roles)
        data=read_data(dest)
        assert len(np.unique(data["group"]))==4
        assert set(data)=={"source","group","rgb","faces","depth","normals"}
        with np.testing.assert_raises(FileExistsError):
            pack(dest,roles)
        folder=root/"run"
        train(dest,folder,"links-mix",17,steps=2,interval=1,device="cpu")
        with np.testing.assert_raises(ValueError):
            calibrate(dest,[folder,folder],root/"bad")
        assert not (root/"bad").exists()
        calibrate(dest,[folder],root/"model")
        result=calibrate(dest,[folder],root/"area",covering=True)
        assert 0<=result["regions"]["validation_covering"]<=1
        alpha=255*(arrays["faces"][0]>0).astype("uint8")
        Image.fromarray(np.dstack((arrays["rgb"][0],alpha))).save(root/"crop.png")
        _,lab=infer(root/"model",root/"crop.png",root/"result")
        assert np.array_equal(lab>0,alpha>0)
        assert np.array_equal(np.asarray(Image.open(root/"result/regions.png")),lab)
        (root/"model/member-0.pt").write_bytes(b"edited")
        with np.testing.assert_raises(ValueError):
            infer(root/"model",root/"crop.png",root/"broken")
        assert not (root/"broken").exists()
    print("PASS: parent split, sealed bundle, deployment and corrupted member")


if __name__=="__main__":
    check()
