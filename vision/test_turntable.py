"""Rotation, frame consistency, occlusion and use of a common training parent."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import numpy as np
from PIL import Image
from turntable import catalog, generate, load
from parts import Assembly


def sample(path):
    body = Assembly()
    body.material("shell", "DECBB3")
    body.group("enclosure")
    body.block("housing", "shell", [0, -2, 0], [8, 2, 5], corner=.5)
    body.group("rear")
    body.block("key", "shell", [0, 3, 0], [3, 1, 3])
    body.export(path)
    return path.with_suffix(".glb")


def run():
    with TemporaryDirectory() as tmp:
        src = sample(Path(tmp)/"example")
        out = Path(tmp)/"circle"
        nodes, tags, n = catalog(load(src))
        assert set(nodes) == {"rear", "enclosure"}
        assert set(tags) == {"rear_key", "enclosure_housing"} and n > 0
        for kw in [dict(views=0), dict(size=256, targets=True), dict(elevation=90),
                   dict(nodes=["missing"]), dict(solids=["rear_key"]*2)]:
            with np.testing.assert_raises(ValueError):
                generate(src, out, **kw)
            assert not out.exists()
        cfg = generate(src, out, size=88, views=4, solids=["rear_key"], nodes=["enclosure"],
                       rays=0, targets=True, smooth=True)
        assert cfg["yaw"] == [0, 90, 180, 270]
        np.testing.assert_allclose(cfg["eyes"], [[0,-1,0],[1,0,0],[0,1,0],[-1,0,0]], atol=1e-8)
        assert json.loads((out/"cameras.json").read_text()) == cfg
        assert "__MANIFEST__" not in (out/"index.html").read_text(encoding="utf8")
        for record in cfg["series"]:
            folder = out/record["folder"]
            with np.load(folder/"views.npz", allow_pickle=False) as z:
                assert z["parent"].tobytes() == sha256(src.read_bytes()).digest()
                assert z["rgb"].shape == (4, 88, 88, 3)
                for i in range(4):
                    with Image.open(folder/f"{i:03}.png") as img:
                        rgba = np.asarray(img)
                    assert np.array_equal(rgba[:, :, :3], z["rgb"][i])
                    assert np.array_equal(rgba[:, :, 3] > 0, z["faces"][i] > 0)
        end = cfg["series"][2]
        assert end["frame"]["scale"] > cfg["series"][0]["frame"]["scale"]
        with np.load(out/end["folder"]/"support.npz") as z:
            a, b = z["visible"], z["isolated"]
            assert b.dtype == a.dtype == bool and np.all(a <= b)
            assert not a[0].any() and b[0].any() and np.array_equal(a[2], b[2])
            assert end["visible_pixels"] == a.sum((1,2)).tolist()
            assert end["isolated_pixels"] == b.sum((1,2)).tolist()
        with np.testing.assert_raises(FileExistsError):
            generate(src, out)
        other = Path(tmp)/"preview"
        generate(src, other, views=5, size=48, elevation=12, rays=0)
        assert len(list(other.rglob("*.png"))) == 5 and not list(other.rglob("*.npz"))
    print("PASS: calibrated cameras, aligned part support and isolated training renders")


if __name__ == "__main__":
    run()
