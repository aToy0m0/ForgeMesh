"""Read ForgeMesh GLB output back and render orthographic views with a depth buffer."""
import json
import struct
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

path = Path(sys.argv[1])
data = path.read_bytes()
magic, version, size, length, kind = struct.unpack_from("<5I", data)
assert (magic, version, size, kind) == (0x46546c67, 2, len(data), 0x4e4f534a)
doc = json.loads(data[20:20+length])
offset = length + 28
assert struct.unpack_from("<II", data, offset-8) == (len(data)-offset, 0x004e4942)


def read(index):
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    dtype = {5126: "<f4", 5125: "<u4"}[acc["componentType"]]
    return np.frombuffer(data, dtype, view["byteLength"]//4, offset+view["byteOffset"]).reshape(-1, 3)


chunks = []
for p in doc["meshes"][0]["primitives"]:
    pos = read(p["attributes"]["POSITION"])
    norms = read(p["attributes"]["NORMAL"])
    tris = read(p["indices"])
    assert np.isfinite(pos).all() and np.allclose(np.linalg.norm(norms, axis=1), 1)
    a, b, c = pos[tris].transpose(1, 0, 2)
    assert (np.linalg.norm(np.cross(b-a, c-a), axis=1) > 0).all()
    mat = doc["materials"][p["material"]]["pbrMetallicRoughness"]
    chunks.append((pos, norms, tris, np.array(mat["baseColorFactor"][:3])))

all_pos = np.vstack([chunk[0] for chunk in chunks])
center = (all_pos.max(0)+all_pos.min(0))/2
scale = 215 / np.linalg.norm(all_pos-center, axis=1).max()


def unit(v):
    return v / np.linalg.norm(v)


def render(direction, up):
    eye = unit(direction)
    right = unit(np.cross(up, eye))
    basis = np.array([right, np.cross(right, eye), eye]).T
    pixels = np.full((480, 480, 3), [23, 30, 41], dtype=np.uint8)
    depth = np.full((480, 480), -np.inf)
    for pos, normals, faces, color in chunks:
        xyz = (pos-center) @ basis * scale + [240, 240, 0]
        n = normals @ basis
        for i, j, k in faces:
            a, b, c = xyz[[i,j,k]]
            ab, ac = b-a, c-a
            det = ab[0]*ac[1]-ab[1]*ac[0]
            if det >= -1e-7:
                continue
            x, y = np.ceil(np.minimum(np.minimum(a,b),c)[:2]).astype(int)
            X, Y = np.floor(np.maximum(np.maximum(a,b),c)[:2]).astype(int)+1
            if X<=x or Y<=y:
                continue
            dy, dx = np.ogrid[y:Y, x:X]
            u = ((dx-a[0])*ac[1]-(dy-a[1])*ac[0])/det
            v = ((dy-a[1])*ab[0]-(dx-a[0])*ab[1])/det
            z = a[2]+u*ab[2]+v*ac[2]
            region = depth[y:Y,x:X]
            mask = (u>=-1e-6)&(v>=-1e-6)&(u+v<=1.000001)&(z>region)
            if not mask.any():
                continue
            region[mask] = z[mask]
            normal = n[i]+u[mask,None]*(n[j]-n[i])+v[mask,None]*(n[k]-n[i])
            normal /= np.maximum(1e-9,np.linalg.norm(normal,axis=1,keepdims=True))
            light = .25 + .85*np.maximum(0, normal @ unit([-.45,-.8,.6]))
            gloss = .28*np.maximum(0,normal @ unit([-.3,-.4,1]))**32
            rgb = color*light[:,None]+gloss[:,None]
            pixels[y:Y,x:X][mask] = np.clip(rgb,0,1)**(1/2.2)*255
    return Image.fromarray(pixels)


sheet = Image.new("RGB",(960,960))
for i,(label,eye) in enumerate([("Perspective-free 3/4",[1,.6,1.6]),("Front",[0,0,1]),("Side",[1,0,0]),("Top",[0,1,0])]):
    tile = render(eye, [0,0,-1] if i==3 else [0,1,0])
    ImageDraw.Draw(tile).text((18,16),label,fill="#afc5db")
    sheet.paste(tile,(480*(i%2),480*(i//2)))
sheet.save(path.with_suffix(".png"))
print("cm XYZ",np.ptp(all_pos,axis=0)[[0,2,1]]*100,"triangles",sum(len(c[2]) for c in chunks))
