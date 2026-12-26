from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from links import pair_targets, connected
from train import train
from test_training import sample

truth=np.array([[0,1,1,2,3],[0,1,1,2,3],[4,4,4,2,3]],dtype=int)
y=pair_targets(truth[None])[0]
assert (y[0,:,-1]==-1).all() and (y[1,-1,:]==-1).all()
assert y[0,0,0]==-1 and y[0,0,2]==1 and y[0,0,1]==0
assert y[2,0,1]==1 and (y[3]==-1).all()
labels=connected(y[:2],truth>0,.5)
# An ideal cut field preserves even one-pixel-wide walls.
assert np.array_equal(labels,truth)
with TemporaryDirectory() as td:
    root=Path(td)
    np.savez(root/"sample.npz",**sample())
    train(root/"sample.npz",root/"model","links-mix",17,steps=2,interval=2,device="cpu")
print("PASS")
