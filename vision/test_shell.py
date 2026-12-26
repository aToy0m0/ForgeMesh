"""A calibrated synthetic shell must survive the renderer, solver and a GLB re-read."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PIL import Image
from shell import build, evidence, frames, loft
from turntable import generate, Scene, camera


def run():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        truth = np.array([[-3, -4, 4, -5, 5, .75],
                          [1, -4, 4, -5, 5, .75],
                          [3, -3, 3, -4, 4, .45]])
        loft(truth).export(root/"source")
        capture = root/"input"
        generate(root/"source.glb", capture, views=24, size=144, rays=0)
        for n in [0, 5, 16]:
            with np.testing.assert_raises(ValueError):
                frames(capture, 0, n)
        with np.testing.assert_raises(ValueError):
            frames(capture, -1)
        x, m, a, s = frames(capture, views=4)
        assert list(a) == [0, 90, 180, 270]
        step = evidence(x, m, "gradient")
        assert step.shape == (4, 144, 143) and not step[~(m[:, :, :-1] & m[:, :, 1:])].any()
        with np.testing.assert_raises(ValueError):
            evidence(x, m, "learned")
        with np.testing.assert_raises(ValueError):
            build(root/"bad", m, a, s, "orbit")
        baseline = build(root/"box", m, a, s, "box")
        assert all(row[5] == 0 for row in baseline["sections_cm"])
        for n in (8, 12, 24):
            save = root/str(n)
            x, m, a, s = frames(capture, views=n)
            fit = build(save, m, a, s, "orbit", save_views=n == 8)
            if n == 8:
                assert len(list((save/"views").glob("*.png"))) == n
                for i in range(n):
                    with Image.open(save/"views"/f"{i:03}.png") as image:
                        assert image.mode == "RGBA"
                        predicted = np.asarray(image)[:, :, 3] > 0
                        score = (predicted & m[i]).sum() / (predicted | m[i]).sum()
                    assert fit["input_iou"][i] == score
            else:
                assert not (save/"views").exists()
            assert not fit["audit"]["topology_issues"]
            assert len(fit["input_iou"]) == n and min(fit["input_iou"]) > .95
            assert abs(fit["sections_cm"][0][5] - .75) < .15
            with np.testing.assert_raises(FileExistsError):
                build(save, m, a, s, "orbit")
            assert fit == json.loads((save/"fit.json").read_text())
            # Held-out elevation and yaw. Compare masks in the same coordinate system.
            def mask(shape):
                _, g = Scene(shape).render(eye=camera(34, 22), center=[0,0,0], scale=950,
                                           size=(144,144), rays=0, capture=True)
                return g["triangle"] >= 0
            ref, est = mask(root/"source.glb"), mask(save/"shell.glb")
            assert (ref & est).sum() / (ref | est).sum() > .96
        for case in ("hole", "missing", "border"):
            damaged = m.copy()
            if case == "hole":
                damaged[0, 48:96, 48:96] = False
            elif case == "missing":
                damaged[0] = False
            else:
                damaged[0, 72, 0] = True
            with np.testing.assert_raises_regex(ValueError, "overlap|every angle|margin"):
                build(root/case, damaged, a, s, "orbit")
            assert not (root/case).exists()
        spec = json.loads((capture/"cameras.json").read_text())
        spec["elevation"] = 10
        (capture/"cameras.json").write_text(json.dumps(spec))
        with np.testing.assert_raises(ValueError):
            frames(capture)
    print("PASS: held-out silhouette, section dimensions, topology and invalid cameras")


if __name__ == "__main__":
    run()
