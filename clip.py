"""Check a timed, planted-foot clip and export an offline viewer and Unreal keys."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from balance import Balance, authored_cm, hull, pressure_track
from compare import transforms
from mesh import check, save
from copy import deepcopy
from motion import Rig
from present import frame_matrices, save_view
from rigid import export_rigid, unreal_trs


def contacts(balance, matrices, offset, sample, planted):
    """Track the original contact patch until that foot leaves the floor."""
    drift = {}
    patches = {}
    for name, points in balance.soles.items():
        if name not in sample["contacts"]:
            planted.pop(name, None)
            continue
        m = matrices[name]
        world = authored_cm(points @ m[:3,:3].T + m[:3,3])
        world[:,:2] += offset
        if name not in planted:
            ids = world[:,2] <= world[:,2].min()+100*balance.tolerance
            planted[name] = ids, world[ids,:2].copy()
        ids, start = planted[name]
        delta = world[ids,:2]-start
        drift[name] = float(np.linalg.norm(delta,axis=1).max()*10)
        patches[name] = hull(world[ids,:2]).tolist()
    sample.update(drift_mm=drift,patches_cm=patches)


def sample_clip(rig, links, clip, masses=None, slip_mm=.5, contact_mm=.1, *, local_keys=None):
    check(isinstance(clip,dict) and set(clip)=={"fps","frames"}, "expected fps and frames")
    rate, samples = clip["fps"], clip["frames"]
    check(type(rate) is int and 1<=rate<=120 and isinstance(samples,list) and len(samples)>=3,
          "expected at least three frames at 1 to 120 fps")
    check(np.isfinite(slip_mm) and slip_mm>=0, "invalid slip threshold")
    balance = Balance(rig,masses,contact_mm)
    bind = rig.report(1,links)
    check(not bind["overlaps_mm3"] and all(x["within"] for x in bind["attachments"])
          and not bind.get("mounts",{}).get("unmounted"), "invalid bind pose")
    frames, rows, keys = [], [], []
    planted = {}
    lo, hi = np.full(3,np.inf), np.full(3,-np.inf)
    for i,sample in enumerate(samples):
        check(isinstance(sample,dict) and "ops" in sample and isinstance(sample["ops"],dict)
              and set(sample)<={"ops","offset_xy_cm"}, f"invalid frame {i}")
        op = sample["ops"]
        offset = np.asarray(sample.get("offset_xy_cm",[0,0]),float)
        try:
            measured = balance.measure(op,offset)
            contacts(balance,rig.placements(op),offset,measured,planted)
            frame = rig.check_step(op,1,links)
            (doc,data),bodies,_ = rig.pose(op)
        except ValueError as exc:
            raise ValueError(f"frame {i} | {exc}") from exc
        # The common translation is applied after testing relative part placements.
        root = doc["nodes"][doc["scenes"][0]["nodes"][0]]
        delta = np.array([offset[0],0,-offset[1]])/100
        root["translation"] = (root["translation"]+delta).tolist()
        if not i:
            preview = doc,data
        for body in bodies.values():
            box = np.array(body.bounding_box()).reshape(2,3)+delta
            lo = np.minimum(lo,box[0])
            hi = np.maximum(hi,box[1])
        measured["offset_xy_cm"] = offset.tolist()
        rows.append(measured)
        if local_keys is not None:
            local_keys.append([(n["translation"], n.get("rotation", [0,0,0,1])) for n in doc["nodes"]])
        keys.append([unreal_trs(doc["nodes"][j]) for j,_ in transforms(doc)])
        del frame["near_mm"]
        frame.update(step=i,fraction=i/(len(samples)-1),matrices=frame_matrices(doc),balance=measured)
        frames.append(frame)
    pressure = pressure_track(rows,rate)
    failed = {}
    for i,(frame,point) in enumerate(zip(frames,pressure)):
        row = rows[i]
        row["pressure"] = point
        flags = [k for k in ("overlaps_mm3","detached","unmounted") if frame.get(k)]
        if max(row["drift_mm"].values()) > slip_mm:
            flags.append("slip")
        if row["margin_cm"] < 0:
            flags.append("support")
        if 0 < i < len(rows)-1 and (not point or point["margin_cm"] < 0):
            flags.append("pressure")
        if flags:
            failed[i] = flags
    report = dict(ok=not failed,frames=len(rows),fps=rate,seconds=(len(rows)-1)/rate,
                  contact_mm=contact_mm,slip_limit_mm=slip_mm,mass_kg=balance.mass_kg,
                  min_margin_cm=min(r["margin_cm"] for r in rows),
                  min_pressure_cm=min((p["margin_cm"] for p in pressure if p),default=None),
                  max_drift_mm=max(max(r["drift_mm"].values()) for r in rows),
                  failures=failed)
    return report,rows,frames,keys,preview,bind,[lo.tolist(),hi.tolist()]


def animated_glb(path, rig, name, fps, local_keys):
    """Append glTF node tracks to the bind mesh, in its original parent space."""
    doc = deepcopy(rig.doc)
    binary = bytearray(rig.data)
    samples = []
    channels = []

    def accessor(values, kind):
        data = np.asarray(values, dtype="<f4")
        check(np.isfinite(data).all(), "non-finite animation data")
        binary.extend(bytes(-len(binary) % 4))
        view = dict(buffer=0, byteOffset=len(binary), byteLength=data.nbytes)
        acc = dict(bufferView=len(doc["bufferViews"]), componentType=5126,
                   count=len(data), type=kind)
        if kind == "SCALAR":
            check(np.all(np.diff(data)>0), "animation times exceed float precision")
            acc.update(min=[float(data[0])], max=[float(data[-1])])
        doc["bufferViews"].append(view)
        doc["accessors"].append(acc)
        binary.extend(data.tobytes())
        return len(doc["accessors"])-1

    times = accessor(np.arange(len(local_keys))/fps, "SCALAR")
    for i,node in enumerate(doc["nodes"]):
        for j,(prop,kind) in enumerate((("translation","VEC3"),("rotation","VEC4"))):
            track = np.array([row[i][j] for row in local_keys],float)
            if np.all(track == node.get(prop,[0,0,0,1])):
                continue
            if prop == "rotation":
                # q and -q encode the same orientation. Keep adjacent keys on one hemisphere.
                for k in range(1,len(track)):
                    if track[k-1] @ track[k] < 0:
                        track[k] *= -1
            channels.append(dict(sampler=len(samples), target=dict(node=i,path=prop)))
            samples.append(dict(input=times, output=accessor(track,kind), interpolation="LINEAR"))
    if not channels:
        # A hold still has a duration.
        root = doc["scenes"][0]["nodes"][0]
        offset = [doc["nodes"][root]["translation"]] * len(local_keys)
        channels.append(dict(sampler=0, target=dict(node=root,path="translation")))
        samples.append(dict(input=times, output=accessor(offset,"VEC3"), interpolation="LINEAR"))
    doc["animations"] = [dict(name=name, samplers=samples, channels=channels)]
    save(path,doc,binary)


def export_clip(source, destination, checks, animation, *, name="Motion", language="en",
                masses=None, slip_mm=.5, contact_mm=.1):
    """Only a passing sampled path becomes a new clip folder."""
    out = Path(destination)
    check(not out.exists(), "output directory already exists")
    check(name and name.isascii() and name.replace("_","").isalnum() and len(name)<=60,
          "invalid clip name")
    check(language in ("en","ja"),"unknown language")
    rig = Rig.from_checks(source,checks)
    local_keys = []
    result = sample_clip(rig,checks.get("links",[]),animation,masses,slip_mm,contact_mm,
                         local_keys=local_keys)
    report, rows, frames, keys, preview, bind, bounds = result
    if not report["ok"]:
        return report
    out.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp)/"clip"
        stage.mkdir()
        def dump(path,value):
            path.write_text(json.dumps(value,allow_nan=False,separators=(",",":")),encoding="utf-8")
        dump(stage/"report.json",report)
        dump(stage/"balance.json",rows)
        animated_glb(stage/"motion.glb",rig,name,report["fps"],local_keys)
        pose = dict(name=name,fps=report["fps"],frames=frames)
        save_view(rig,stage/"review.html",checks,language,name,[pose],frames[0],bind,preview,bounds)
        export_rigid(source,stage/"rig",dict(checks,poses={}))
        manifest = stage/"rig"/"rig.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data.update(poses={name:keys},fps=report["fps"])
        dump(manifest,data)
        stage.rename(out)
    return report


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("checks",type=Path)
    parser.add_argument("animation",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--masses",type=Path)
    parser.add_argument("--slip-mm",type=float,default=.5)
    parser.add_argument("--contact-mm",type=float,default=.1)
    parser.add_argument("--name",default="Motion")
    parser.add_argument("--language",choices=["en","ja"],default="en")
    args = parser.parse_args()
    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig"))
    result = export_clip(args.source,args.destination,read(args.checks),read(args.animation),
                         name=args.name,language=args.language,slip_mm=args.slip_mm,
                         contact_mm=args.contact_mm,masses=read(args.masses) if args.masses else None)
    print(json.dumps(result,allow_nan=False))
    raise SystemExit(0 if result["ok"] else 1)
