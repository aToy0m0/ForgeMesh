"""Static GLB editor. All edits are local to named mesh nodes."""
import ctypes as ct
import json
import struct
import sys
from pathlib import Path
import numpy as np

native = ct.CDLL(str(Path(__file__).resolve().with_name("surface.dll")))
f32 = np.ctypeslib.ndpointer(dtype=np.float32, flags="C_CONTIGUOUS")
native.profile.argtypes = [ct.c_int, f32, f32, ct.c_int, ct.c_int, ct.c_float, ct.c_int, f32]
native.profile.restype = None


def check(valid, message):
    if not valid:
        raise ValueError(message)


def load(path):
    data = Path(path).read_bytes()
    magic, version, size, n, kind = struct.unpack_from("<5I", data)
    check((magic, version, size, kind) == (0x46546C67, 2, len(data), 0x4E4F534A), "invalid GLB")
    doc = json.loads(data[20:20+n])
    size, kind = struct.unpack_from("<II", data, 20+n)
    check(kind == 0x004E4942 and size == len(data)-28-n, "expected embedded binary")
    check(len(doc["buffers"]) == 1 and "uri" not in doc["buffers"][0], "external buffers")
    check(not doc.get("skins") and not doc.get("animations"), "static meshes only")
    return doc, data[28+n:]


def array(doc, data, index):
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    check("sparse" not in acc and view.get("buffer", 0) == 0, "unsupported accessor")
    dtype = np.dtype({5126:"<f4", 5125:"<u4", 5123:"<u2", 5121:"u1"}[acc["componentType"]])
    channels = {"VEC2":2, "VEC3":3, "VEC4":4, "SCALAR":1}[acc["type"]]
    step = channels*dtype.itemsize
    start = acc.get("byteOffset", 0)
    count = acc["count"]
    check(view.get("byteStride", step) == step and count > 0 and
          0 <= start <= view["byteLength"]-count*step, "expected packed data")
    return np.frombuffer(data, dtype, count*channels, view.get("byteOffset",0)+start).reshape(count,channels)


def append_array(doc,binary,values,positions=False):
    v=np.ascontiguousarray(values)
    is_indices=v.ndim==1
    acc=dict(bufferView=len(doc["bufferViews"]),componentType=5125 if is_indices else 5126,
             count=len(v),type="SCALAR" if is_indices else {2:"VEC2",3:"VEC3",4:"VEC4"}[v.shape[1]])
    if positions:
        acc.update(min=v.min(0).tolist(),max=v.max(0).tolist())
    doc["accessors"].append(acc)
    doc["bufferViews"].append(dict(buffer=0,byteLength=v.nbytes,byteOffset=len(binary),
                                   target=34963 if is_indices else 34962))
    binary.extend(v.tobytes())
    return len(doc["accessors"])-1


def save(path, doc, data):
    check(Path(path).suffix.lower() == ".glb", "expected .glb output")
    doc["buffers"][0]["byteLength"] = len(data)
    raw = json.dumps(doc, separators=(",",":"), allow_nan=False).encode()
    raw += b" " * (-len(raw)%4)
    header = struct.pack("<5I", 0x46546C67, 2, 28+len(raw)+len(data), len(raw), 0x4E4F534A)
    with Path(path).open("xb") as out:
        out.write(header + raw + struct.pack("<II", len(data), 0x004E4942))
        out.write(data)


def positions(doc, data, mesh):
    for p in mesh["primitives"]:
        check(p.get("mode",4)==4 and not p.get("targets"), "static triangles only")
        xyz = array(doc,data,p["attributes"]["POSITION"])
        check(xyz.shape[1]==3 and xyz.dtype==np.float32 and np.isfinite(xyz).all(), "invalid positions")
        yield xyz


def inventory(doc, data):
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        xyz = np.vstack(list(positions(doc,data,doc["meshes"][node["mesh"]])))
        yield dict(node=node.get("name"), vertices=len(xyz), low=xyz.min(0).tolist(), high=xyz.max(0).tolist())


def transform(pos, normals, op, pivot):
    check(not set(op)-{"node","pivot","scale","rotate","move","profile"}, "unknown operation")
    if "profile" in op:
        spec = op["profile"]
        check(set(spec)=={"along","across","knots"}, "invalid profile")
        axis, across = ["xyz".index(spec[k]) for k in ("along","across") if spec[k] in ("x","y","z")]
        knots = np.ascontiguousarray(spec["knots"], np.float32)
        check(axis!=across and knots.ndim==2 and knots.shape[1]==2 and len(knots)>=2
              and np.isfinite(knots).all() and np.all(np.diff(knots[:,0])>0)
              and np.all(knots[:,1]>0), "invalid stations")
        native.profile(len(pos),pos,normals,axis,across,pivot[across],len(knots),knots)
    scale, rotate, move = [np.asarray(op.get(k,[d]*3),float) for k,d in
                           (("scale",1),("rotate",0),("move",0))]
    check(all(v.shape==(3,) and np.isfinite(v).all() for v in (scale,rotate,move,pivot))
          and (scale>0).all(), "invalid transform")
    matrix = np.diag(scale)
    for axis, angle in enumerate(np.radians(rotate)):
        i,j = (axis+1)%3,(axis+2)%3
        c,s = np.cos(angle),np.sin(angle)
        matrix[[i,j]] = np.array([[c,-s],[s,c]]) @ matrix[[i,j]]
    if not np.array_equal(matrix,np.eye(3)) or move.any():
        pos[:] = (pos-pivot) @ matrix.T + pivot + move
    normals[:] = normals @ np.linalg.inv(matrix)
    normals[:] /= np.linalg.norm(normals,axis=1,keepdims=True)
    check(np.isfinite(pos).all() and np.isfinite(normals).all(), "nonfinite geometry")


def edit(doc, data, ops):
    check(isinstance(ops,list) and ops, "expected nonempty operations")
    binary = bytearray(data)
    changed = {}
    for op in ops:
        name = op["node"]
        matches = [n for n in doc["nodes"] if n.get("name")==name and "mesh" in n]
        check(len(matches)==1 and name not in changed, "missing or ambiguous node: "+str(name))
        idx = matches[0]["mesh"]
        check(sum(n.get("mesh")==idx for n in doc["nodes"])==1, "shared mesh")
        mesh = doc["meshes"][idx]
        parts = list(positions(doc,data,mesh))
        all_pos = np.vstack(parts)
        pivot = np.asarray(op.get("pivot",(all_pos.min(0)+all_pos.max(0))/2),float)
        check(pivot.shape==(3,) and np.isfinite(pivot).all(), "invalid pivot")
        changed[name] = 0
        for p,orig in zip(mesh["primitives"],parts):
            attr = p["attributes"]
            check("TANGENT" not in attr, "tangents require regeneration")
            normals = array(doc,data,attr["NORMAL"]).copy()
            check(normals.shape==orig.shape and normals.dtype==np.float32, "invalid normals")
            pos = orig.copy()
            transform(pos,normals,op,pivot)
            changed[name] += int(np.any(pos!=orig,axis=1).sum())
            # Never mutate a buffer shared by other nodes or materials.
            for key,values in (("POSITION",pos),("NORMAL",normals)):
                view = dict(buffer=0,byteOffset=len(binary),byteLength=values.nbytes,target=34962)
                acc = dict(bufferView=len(doc["bufferViews"]),componentType=5126,
                           count=len(values),type="VEC3")
                if key=="POSITION":
                    acc.update(min=values.min(0).tolist(),max=values.max(0).tolist())
                attr[key]=len(doc["accessors"])
                doc["accessors"].append(acc)
                doc["bufferViews"].append(view)
                binary.extend(values.tobytes())
        check(changed[name]>0, "no change: "+name)
    return binary,changed


def main(args):
    doc,data = load(args[0])
    if len(args)==1:
        return list(inventory(doc,data))
    if len(args)==3:
        ops = json.loads(Path(args[1]).read_text(encoding="utf-8-sig"))
        output,changes = edit(doc,data,ops)
        save(args[2],doc,output)
        return changes
    raise ValueError("mesh.py input.glb [edits.json output.glb]")


if __name__=="__main__":
    try:
        print(json.dumps(main(sys.argv[1:])))
    except (ValueError,KeyError,IndexError,TypeError,OSError,struct.error) as e:
        print(json.dumps({"error":str(e)}))
        sys.exit(1)
