"""Reconstruct a shared bend from drawings, then compare the exported bytes."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from parts import Assembly

engine = Path(__file__).with_name("forge.exe")


def example():
    # The ridge runs parallel to Y. A point in the front view fixes Y,Z.
    return dict(views={
        "front": dict(origin=[50, 70], px_per_cm=2),
        "left": dict(origin=[120, 90], px_per_cm=4),
        "back": dict(origin=[180, 70], px_per_cm=2),
        "right": dict(origin=[230, 90], px_per_cm=4),
        "top": dict(origin=[40, 30], px_per_cm=1),
    }, tolerance_px=.6, parts=[dict(id="Bend", back=[0, 0, -.4], traces=[
        dict(front=[50, 70], left=[120, 90]),
        dict(front=[50, 66], left=[100, 82, 108, 82], top=[40, 34]),
        dict(back=[180, 70], right=[262, 86, 262, 94]),
        dict(left=[120, 90], guide=3),
        dict(front=[56, 66], left=[104, 82]),
        dict(front=[56, 70], plane=[1, 2, 4]),
    ], facets=[[0, 1, 4, 3], [1, 2, 5, 4]])])


def run(folder, data, *args, bad=False):
    src = folder / "test.json"
    src.write_text(json.dumps(data))
    p = subprocess.run([engine, src, *args], capture_output=True)
    result = json.loads(p.stdout)
    assert p.returncode == int(bad) and result["ok"] == (not bad), result
    return result


def test(folder):
    data = example()
    result = run(folder, data, "--sketch")
    assert "triangles" not in result and not list(folder.glob("*.glb"))
    plate, = result["sketch"]
    expected = [[0, 0, 0], [4, 0, 2], [8, 0, 0], [0, 3, 0], [4, 3, 2], [8, 3, 0]]
    assert np.allclose(plate["points"], expected)
    assert [q["source"] for q in plate["vertices"]] == ["views"]*3+["guide", "views", "plane"]
    crease, = [e for e in plate["fold"]["edges"] if e["kind"] != "rim"]
    assert crease["kind"] == "ridge" and np.isclose(crease["angle_deg"], 53.1301)
    assert max(x for q in plate["vertices"] for x in q["error_px"].values()) < 1e-8
    assert plate["facets"] == data["parts"][0]["facets"]

    a = Assembly()
    a.material("steel", "a3b0c2")
    data["materials"] = a.materials
    part = data["parts"][0]
    part["material"] = "steel"
    output = folder / "direct.glb"
    measured = run(folder, data, output, "--measure-folds")
    assert measured["parts"][0]["fold"] == plate["fold"]
    hand = deepcopy(data)
    hand["parts"][0].pop("traces")
    hand["parts"][0]["points"] = expected
    run(folder, hand, folder / "explicit.glb")
    assert output.read_bytes() == (folder / "explicit.glb").read_bytes()

    # Reprojection errors use each view's own scale and distance to finite segments.
    tri = deepcopy(data)
    tri["parts"][0].update(traces=deepcopy(part["traces"][:2]+part["traces"][3:4]),
                           facets=[[0, 1, 2]])
    tri["parts"][0]["traces"][0]["front"][1] += .5
    item = run(folder, tri, "--sketch")["sketch"][0]
    assert np.isclose(item["points"][0][2], -.05)
    assert np.isclose(item["vertices"][0]["error_px"]["front"], .4)

    def reject(data, message):
        target = folder / "bad.glb"
        for args in (["--sketch"], [target]):
            bad = run(folder, data, *args, bad=True)
            assert message in bad["error"] and not target.exists(), bad
        return bad

    def reject_point(i, val, message):
        bad = deepcopy(data)
        bad["parts"][0]["traces"][i] = val
        assert reject(bad, message)["where"] == f"Bend vertex {i}"

    reject_point(0, dict(front=[0, 0]), "underdetermined")
    reject_point(0, dict(front=[50, 70], back=[180, 70]), "underdetermined")
    reject_point(0, dict(front=[50, 70], left=[120, 99]), "reprojection")
    reject_point(0, dict(front=[50, 70], left=[120, 97, 120, 99]), "reprojection")
    reject_point(0, dict(front=[50, 70], left=[120, 90, 120, 90]), "zero length")
    reject_point(0, dict(front=[0, 0, 1, 1], guide=1), "one pixel point")
    reject_point(0, dict(front=[0, 0], guide=1, left=[1, 1]), "one pixel point")
    reject_point(0, dict(front=[0, 0], plane=[1, 2, 3]), "invalid plane")
    reject_point(0, dict(front=[0, 0], bottom=[1, 2]), "missing calibration")
    reject_point(5, dict(front=[56, 70], plane=[1, 2, 1]), "collinear")
    reject_point(5, dict(front=[56, 70], plane=[0, 1, 2]), "underdetermined")
    reject_point(5, dict(front=[56, 70], plane=[0, 2, 5]), "invalid plane")
    reject_point(0, dict(front=[1, 2], guide=4, plane=[1, 2, 3]), "either")
    reject_point(0, dict(left="1", guide=0), "expected pixel")
    reject_point(0, dict(left=[1, 2], guide=1e12), "coordinate")
    reject_point(0, {}, "missing vertex")
    reject(dict(data, tolerance_px=-1), "invalid tolerance")
    reject(dict(data, parts=[]), "nonempty")
    reject(dict(data, views=[]), "object")
    reject(dict(data, parts=2*data["parts"]), "duplicate")
    reject(dict(data, parts=[dict(part, points=[])]), "unknown")
    reject(dict(data, parts=[dict(part, facets=[[0, 1, 3]])]), "unused")
    reject(dict(data, parts=[dict(part, back=[0, 1, 0])]), "collapses")
    reject(dict(data, views={"front": dict(origin=[1], px_per_cm=1)}), "origin")
    reject(dict(data, views={"left": dict(origin=[0, 0], px_per_cm=0)}), "pixels")

    # The plan view supplies only a perimeter and a crease, in mixed directions.
    drawing = deepcopy(data)
    graph = drawing["parts"][0]
    graph.pop("facets")
    graph.update(layout="top", edges=[[0, 1], [2, 1], [5, 2], [5, 4], [3, 4], [0, 3], [4, 1]])
    graph["traces"] = [dict(top=[40+y, 30+x], guide=z) for x, y, z in expected]
    preview = run(folder, drawing, "--sketch")["sketch"][0]
    assert {frozenset(f) for f in preview["facets"]} == {frozenset(f) for f in part["facets"]}
    folds = run(folder, drawing, folder / "graph.glb", "--measure-folds")
    assert preview["fold"] == folds["parts"][0]["fold"]
    fold, = [e for e in preview["fold"]["edges"] if e["kind"] != "rim"]
    assert fold["kind"] == "ridge" and set(fold["vertices"]) == {1, 4}

    def bad_graph(text, **fields):
        reject(dict(drawing, parts=[dict(graph, **fields)]), text)

    rim = graph["edges"][:-1]
    bad_graph("non-planar", edges=rim)
    bad_graph("duplicate", edges=rim+[[1, 0]])
    bad_graph("unsplit", edges=rim+[[0, 2]])
    bad_graph("endpoints", edges=rim+[[2, 9]])
    bad_graph("endpoints", edges=rim+[[1, 1]])
    bad_graph("crossing", edges=rim+[[0, 4], [1, 3]])
    bad_graph("either", facets=part["facets"])
    bad_graph("open end", edges=rim[1:]+[[1, 4]])
    bad_graph("single connected", edges=[[0, 1], [1, 3], [3, 0], [2, 4], [4, 5], [5, 2]])
    bad_graph("layout must", layout="guide")
    bad_graph("missing left", layout="left")
    # A drawing can meet at an interior vertex rather than an outline vertex.
    fan = dict(graph, traces=[dict(top=p, guide=z) for p, z in
               [([0, 0], 0), ([3, 0], 0), ([3, 3], 0), ([0, 3], 0), ([1, 1], 2)]],
               edges=[[0, 1], [1, 2], [2, 3], [3, 0], [0, 4], [4, 1], [2, 4], [4, 3]])
    assert len(run(folder, dict(drawing, parts=[fan]), "--sketch")["sketch"][0]["facets"]) == 4


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        test(Path(tmp))
    print("PASS native vertex sketch, finite observations, guides, plane constraints and direct export")
