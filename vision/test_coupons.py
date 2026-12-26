"""Check actual C++ captures, including independent paint and camera randomness."""
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from coupons import generate
from field import boundaries


with TemporaryDirectory() as tmp:
    root=Path(tmp)
    for i,(profile,style) in enumerate([("flat","stripe"),("peak","double"),("cap","dashed")]):
        base=root/f"{i}-base"
        painted=root/f"{i}-paint"
        generate(base,profile,4+i,17+i,4,"none")
        generate(painted,profile,4+i,17+i,4,style)
        with np.load(base/"views.npz") as a, np.load(painted/"views.npz") as b:
            for key in ("parent","faces","normals","depth"):
                assert np.array_equal(a[key],b[key])
            for x,y,g in zip(a["rgb"],b["rgb"],b["faces"]):
                assert (np.abs(x.astype(float)-y)[g>0]>15).any()
                assert bool(boundaries(g).any())==(profile!="flat")
        with np.testing.assert_raises(FileExistsError):
            generate(base,profile,4+i,17+i,1,style)
print("PASS: clean and painted views have identical camera labels")
