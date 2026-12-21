"""Estimate center of mass and flat-floor support from finished rigid solids."""
import argparse
import json
from pathlib import Path

import numpy as np
from compare import world
from mesh import check
from motion import Rig


def centroid(triangles):
    """Integrate oriented tetrahedra relative to a nearby origin. Input in meters."""
    ref = triangles[0,0]
    a,b,c = (triangles-ref).transpose(1,0,2)
    det = np.sum(a*np.cross(b,c),axis=1)
    total = det.sum()
    check(np.isfinite(total) and total>0, "expected positive solid volume")
    return total/6, ref + det @ (a+b+c)/(4*total)


def hull(points):
    """Convex hull of contacts in ground XY. Collinear contacts keep both ends."""
    p = np.unique(np.asarray(points, float), axis=0)
    check(p.ndim==2 and p.shape[1]==2 and len(p)>0 and np.isfinite(p).all(),
          "expected ground points")
    if len(p)<3:
        return p

    def chain(order):
        line = []
        for point in order:
            while len(line)>1:
                x,y = line[-1]-line[-2]
                u,v = point-line[-1]
                if x*v-y*u > 1.e-8:
                    break
                line.pop()
            line.append(point)
        return line[:-1]
    return np.array(chain(p)+chain(p[::-1]))


def margin(polygon, point):
    """Signed distance from a point to the boundary of a CCW support hull."""
    if len(polygon)==1:
        return -float(np.linalg.norm(point-polygon[0]))
    edge = np.roll(polygon,-1,axis=0)-polygon
    delta = point-polygon
    t = np.clip(np.sum(edge*delta,axis=1)/np.sum(edge*edge,axis=1),0,1)
    d = float(np.linalg.norm(delta-t[:,None]*edge,axis=1).min())
    inside = len(polygon)>2 and np.all(edge[:,0]*delta[:,1] >= edge[:,1]*delta[:,0])
    return d if inside else -d


def authored_cm(points):
    return points[..., [0,2,1]]*[100,-100,100]


class Balance:
    """One density per rigid body. Use a full kg table or equal density."""
    def __init__(self, rig, masses_kg=None, contact_mm=.1):
        check(rig.ground and rig.inspected and not rig.issues and not rig.inner
              and all(n==1 for n in rig.parts.values()), "need inspected solids and ground groups")
        check(np.isfinite(contact_mm) and contact_mm>=0, "invalid contact tolerance")
        self.rig = rig
        self.tolerance = contact_mm/1000
        self.centers = {}
        self.soles = {}
        self.volumes = {}
        groups = {}
        for i,v,ix in world(rig.doc,rig.data):
            name = rig.doc["nodes"][i]["name"]
            groups.setdefault(name,[]).append(v[ix.reshape(-1,3)])
        for name,chunks in groups.items():
            t = np.vstack(chunks)
            volume,center = centroid(t)
            self.centers[name] = np.r_[center,1]
            self.volumes[name] = volume
            if name in rig.ground:
                self.soles[name] = np.unique(t.reshape(-1,3),axis=0)
        weights = self.volumes if masses_kg is None else masses_kg
        check(isinstance(weights,dict) and set(weights)==set(groups), "need a weight per group")
        self.weights = np.array([weights[n] for n in groups],float)
        check(self.weights.shape==(len(groups),) and np.isfinite(self.weights).all()
              and self.weights.min()>0 and np.isfinite(self.weights.sum()), "invalid masses")
        self.mass_kg = None if masses_kg is None else float(self.weights.sum())

    def measure(self, operations, offset_xy_cm=(0,0)):
        """External horizontal actor motion is common to all parts and contacts."""
        xy = np.asarray(offset_xy_cm,float)
        check(xy.shape==(2,) and np.isfinite(xy).all(), "invalid actor offset")
        matrices = self.rig.placements(operations)
        centers = [matrices[n][:3] @ center for n, center in self.centers.items()]
        center = authored_cm(np.average(centers,axis=0,weights=self.weights))
        feet = {}
        for name,v in self.soles.items():
            m = matrices[name]
            feet[name] = v @ m[:3,:3].T + m[:3,3]
        low = {n:p[:,1].min() for n,p in feet.items()}
        plane = min(low.values())
        contacts = []
        support = []
        for name,points in feet.items():
            on = points[points[:,1] <= plane+self.tolerance]
            if len(on):
                contacts.append(name)
                support.extend(authored_cm(on)[:,:2]+xy)
        polygon = hull(support)
        center += [*xy,-100*plane]
        return dict(center_cm=center.tolist(),contacts=contacts,hull_cm=polygon.tolist(),
                    lift_cm={n:float((v-plane)*100) for n,v in low.items()},
                    root_lift_cm=float((self.rig.floor-plane)*100),
                    margin_cm=margin(polygon,center[:2]))


def pressure_track(rows,fps):
    """Point-mass pressure proxy on level ground, ignoring net angular momentum."""
    check(len(rows)>=3 and np.isfinite(fps) and fps>0, "need three frames and a positive rate")
    c = np.array([row["center_cm"] for row in rows])
    accel = np.diff(c,2,axis=0)*fps**2
    result = [None]
    for pos,a,row in zip(c[1:-1],accel,rows[1:-1]):
        normal = 980.665 + a[2]
        if normal <= 0:
            result.append(None)
            continue
        xy = pos[:2] - (pos[2]/normal)*a[:2]
        result.append(dict(xy_cm=xy.tolist(),margin_cm=margin(np.array(row["hull_cm"]),xy)))
    return result+[None]


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("checks", type=Path)
    parser.add_argument("--masses", type=Path)
    parser.add_argument("--contact-mm", type=float, default=.1)
    options = parser.parse_args()
    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig"))
    spec = read(options.checks)
    rig = Rig.from_checks(options.source,spec)
    b = Balance(rig,read(options.masses) if options.masses else None,options.contact_mm)
    result = dict(mass_kg=b.mass_kg, bind=b.measure({}),
                  poses={k:b.measure(op) for k,op in spec.get("poses",{}).items()})
    print(json.dumps(result,allow_nan=False))
