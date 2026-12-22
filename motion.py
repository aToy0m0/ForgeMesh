"""Validate the saved assembly and export independent static poses."""
import argparse
import copy
import itertools
import json
from pathlib import Path

import numpy as np

from mesh import load,save,check
from parts import rotation,unit
from compare import world
from inspect_mesh import topology
from solid import geometry,Error


def vector(v):
    v=np.asarray(v,float)
    check(v.shape==(3,) and np.isfinite(v).all(),"invalid XYZ")
    return v


def y_up(xyz):
    x,y,z=vector(xyz)
    return np.array([x,z,-y])


def copies_touch(a,b,tol=0):
    return all(
        max(a[i],b[i])<=min(a[i+3],b[i+3])+tol for i in range(3))


def inner_shells(t):
    """Find closed inward-facing surfaces, even when part of one solid."""
    # Weld by positions including material and normal seams. Each triangle
    # links its three vertices to the smallest current component label.
    xyz,index=np.unique(t.reshape(-1,3),axis=0,return_inverse=True)
    ix=index.reshape(-1,3)
    parent=np.arange(len(xyz))
    while True:
        before=parent.copy()
        labels=before[ix]
        np.minimum.at(parent,labels,labels.min(1)[:,None])
        parent=parent[parent]
        if np.array_equal(before,parent):
            break
    ids=parent[ix[:,0]]
    result=[]
    for label in np.unique(ids):
        tri=t[ids==label]
        a,b,c=(tri-tri[0,0]).transpose(1,0,2)
        volume=np.sum(a*np.cross(b,c))/6
        if volume<0:
            result.append(dict(volume_mm3=float(-volume*1e9),
                               min_m=tri.min((0,1)).tolist(),max_m=tri.max((0,1)).tolist()))
    return result


def check_attachments(bodies,links):
    """Check a maximum gap or an inclusive [minimum, maximum] band in mm."""
    result=[]
    for link in links:
        check(len(link) in (3,4),"expected a pair and one or two gap limits")
        a,b=link[:2]
        minimum=link[2] if len(link)==4 else 0
        limit=link[-1]
        check(a in bodies and b in bodies and a!=b,"invalid attachment")
        check(np.isfinite([minimum,limit]).all() and 0<=minimum<=limit,"invalid gap limit")
        # Start at the requested tolerance or the AABB lower bound. Expand
        # only when the kernel returns the search cap instead of a distance.
        box=np.array([bodies[k].bounding_box() for k in (a,b)])
        lower=np.maximum(0,box[:,:3].max(0)-box[:,3:].min(0))
        radius=float(max(np.linalg.norm(lower),limit/1000)+1.e-5)
        upper=float(np.linalg.norm(box[:,3:].max(0)-box[:,:3].min(0)))
        while True:
            value=bodies[a].min_gap(bodies[b],radius)
            if value<radius or radius>=upper:
                break
            radius=min(radius*4,upper)
        gap=value*1000
        row=dict(pair=[a,b],gap_mm=round(gap,6),limit_mm=limit,within=minimum<=gap<=limit)
        if len(link)==4:
            row["minimum_mm"]=minimum
        result.append(row)
    return result


def mount_paths(names,anchor,attachments):
    """Only passing, measured links can support another group."""
    adjacent={k:[] for k in names}
    check(anchor in adjacent,"missing anchor body")
    for link in attachments:
        if link["within"]:
            a,b=link["pair"]
            adjacent[a].append(b)
            adjacent[b].append(a)
    parents={anchor:None}
    queue=[anchor]
    for current in queue:
        for peer in adjacent[current]:
            if peer not in parents:
                parents[peer]=current
                queue.append(peer)
    return dict(anchor=anchor,via=parents,unmounted=sorted(set(adjacent)-set(parents)))


def inspect_pose(bodies,tolerance_mm=1,ignore_static=None):
    """Return actual overlaps and nearby pairs. Distances use millimeters."""
    check(tolerance_mm>0,"positive proximity threshold required")
    bounds={k:v.bounding_box() for k,v in bodies.items()}
    pairs=[]
    regions=[]
    near=[]
    for a,b in itertools.combinations(bodies,2):
        if ignore_static is not None and a in ignore_static and b in ignore_static:
            continue
        if not copies_touch(bounds[a],bounds[b],tolerance_mm/1000):
            continue
        p,q=bodies[a],bodies[b]
        if copies_touch(bounds[a],bounds[b]):
            overlap=p^q
            check(overlap.status()==Error.NoError,"intersection failed")
            volume=overlap.volume()*1e9
            if volume>1.e-3:
                pairs.append([a,b,round(volume,6)])
                bounds_m=np.array(overlap.bounding_box()).reshape(2,3)
                # Return author-space bounds so an editor can zoom to the interference.
                cm=bounds_m[:,[0,2,1]]*[100,-100,100]
                regions.append(dict(pair=[a,b],min_cm=cm.min(0).round(6).tolist(),
                                    max_cm=cm.max(0).round(6).tolist()))
                continue
        d=p.min_gap(q,tolerance_mm/1000)*1000
        if d<tolerance_mm:
            near.append([a,b,round(d,6)])
    return dict(overlaps_mm3=pairs,overlap_bounds=regions,near_mm=near)


def fraction(operations,t):
    """Scale each local rotation and translation from the bind pose."""
    check(np.isfinite(t) and 0<=t<=1,"expected a fraction from 0 to 1")
    result=copy.deepcopy(operations)
    for op in result.values():
        if "angle" in op:
            op["angle"]=float(op["angle"])*t
        if "move" in op:
            op["move"]=(vector(op["move"])*t).tolist()
    return result


def joint_limits(spec,groups):
    """One fixed local axis per hinge or slide. Unlisted groups stay fixed."""
    check(isinstance(spec,dict) and set(spec)<=set(groups),"unknown joint")
    result={}
    for name,item in spec.items():
        check(set(item)=={"type","axis","range"} and item["type"] in ("hinge","slide"),
              "invalid joint "+name)
        bounds=np.asarray(item["range"],float)
        check(bounds.shape==(2,) and np.isfinite(bounds).all() and bounds[0]<=0<=bounds[1],
              "range must include the bind pose for "+name)
        result[name]=item["type"],unit(y_up(item["axis"])),bounds
    return result


def joint_operation(item,value):
    """Build an author-space command in degrees or centimeters."""
    if item["type"]=="hinge":
        return dict(axis=item["axis"],angle=value)
    check(item["type"]=="slide","expected a hinge or slide")
    return dict(move=(unit(vector(item["axis"]))*value).tolist())


def enforce(limits,name,axis,angle,shift):
    if angle==0 and not shift.any():
        return
    check(name in limits,"fixed joint "+name)
    kind,d,bounds=limits[name]
    if kind=="hinge":
        check(not shift.any() and abs(axis@d)>1-1.e-10,"off-axis hinge "+name)
        value=angle if axis@d>0 else -angle
    else:
        value=shift@d*100
        check(angle==0 and np.linalg.norm(shift*100-value*d)<1.e-8,"off-axis slide "+name)
    check(bounds[0]-1.e-8<=value<=bounds[1]+1.e-8,"outside joint range "+name)


class Rig:
    @classmethod
    def from_checks(cls,source,checks,inspect=True):
        check(isinstance(checks,dict) and set(checks)<={"links","limits","poses","struts","ground","anchor","normal_angle_degrees","followers","face_sources"},
              "unknown check specification")
        check(type(checks.get("face_sources",False)) is bool,"face_sources must be boolean")
        return cls(source,inspect,checks.get("limits"),checks.get("struts",()),
                   checks.get("ground"),checks.get("anchor"),checks.get("followers",{}))

    def __init__(self,source,inspect=True,limits=None,struts=(),ground=None,anchor=None,followers=None):
        self.doc,self.data=load(source)
        self.origins={}
        self.parents={}
        self.bodies={}
        self.inspected=inspect
        self.issues={}
        self.inner={}
        self.parts={}
        self.count=0
        def visit(i,parent):
            n=self.doc["nodes"][i]
            name=n["name"]
            check(name not in self.parents and not any(k in n for k in ("scale","rotation","matrix")),
                  "expected unique translated groups at bind pose")
            self.parents[name]=parent
            self.origins[name]=vector(n["translation"])+self.origins.get(parent,0)
            for child in n.get("children",[]):
                visit(child,name)
        for i in self.doc["scenes"][0]["nodes"]:
            visit(i,None)
        self.limits=None if limits is None else joint_limits(limits,self.parents)
        self.driven={}
        for item in struts:
            check(set(item)=={"sleeve","rod","axis","range_cm"},"invalid strut")
            a,b=item["sleeve"],item["rod"]
            axis=unit(y_up(item["axis"]))
            lo,hi=item["range_cm"]
            check(np.isfinite([lo,hi]).all() and 0<lo<hi,"invalid strut travel")
            for name,peer in ((a,b),(b,a)):
                check(name in self.parents and name not in self.parents.values()
                      and name not in self.driven and name not in (self.limits or {}),
                      "expected a unique driven leaf "+name)
                self.driven[name]=(peer,axis,lo,hi)
        self.followers={}
        if followers is not None:
            check(isinstance(followers,dict),"expected a follower map")
            for name,item in followers.items():
                check(name in self.parents and name not in self.driven and
                      name not in (self.limits or {}),"invalid follower "+name)
                check(isinstance(item,dict) and set(item)=={"source","axis","ratio"},
                      "invalid follower settings for "+name)
                master=item["source"]
                check(isinstance(master,str) and master in (self.limits or {}) and
                      self.limits[master][0]=="hinge",
                      "a follower needs a declared hinge")
                ratio=item["ratio"]
                check(type(ratio) in (int,float) and np.isfinite(ratio) and ratio!=0,
                      "invalid follower ratio")
                self.followers[name]=(master,unit(vector(item["axis"])),ratio)
        self.order=sorted(self.parents,key=lambda name:name in self.driven)
        groups={}
        for i,v,idx,p,n in world(self.doc,self.data,True):
            ix=idx.reshape(-1,3)
            self.count+=len(ix)
            groups.setdefault(self.doc["nodes"][i]["name"],[]).append((v[ix],n[ix]))
        for name,surfaces in groups.items():
            t,n=[np.vstack(values) for values in zip(*surfaces)]
            if inspect:
                errors=topology(t,n)
                if errors:
                    self.issues[name]=errors
                else:
                    shells=inner_shells(t)
                    if shells:
                        self.inner[name]=shells
            self.bodies[name]=geometry(t,name)
            self.parts[name]=len(self.bodies[name].decompose())
        self.anchor=anchor
        check(anchor is None or anchor in self.bodies,"missing anchor body")
        self.ground=ground
        if ground is not None:
            roots=[n for n,p in self.parents.items() if p is None]
            check(len(roots)==1,"ground contact needs a single root")
            check(isinstance(ground,list) and ground and set(ground)<=self.bodies.keys(),
                  "expected ground contact groups")
            self.root=roots[0]
            self.floor=min(self.bodies[k].bounding_box()[1] for k in ground)
        if self.driven or ground is not None:
            self.pose({})

    def _follow(self,name,matrices):
        peer,axis,lo,hi=self.driven[name]
        pivot=self.origins[name]
        end=self.origins[peer]
        base=matrices.get(self.parents[name],np.eye(4))
        target=matrices.get(self.parents[peer],np.eye(4))
        delta=(target@np.r_[end,1]-base@np.r_[pivot,1])[:3]
        length=np.linalg.norm(delta)*100
        check(lo-1.e-5<=length<=hi+1.e-5,
              f"outside strut travel {name} at {length:.5f} cm")
        # Convert the other endpoint back into this mount's local frame.
        bind=unit(end-pivot)
        aim=unit(base[:3,:3].T@delta)
        check(max(abs(axis@aim),abs(axis@bind))<1.e-5,"out-of-plane strut "+name)
        angle=np.degrees(np.arctan2(axis@np.cross(bind,aim),bind@aim))
        return axis,angle,length

    def coupled_ops(self,operations):
        """Expand one-way local hinge ratios without modifying the input pose."""
        if not self.followers:
            return operations
        check(not self.followers.keys() & operations.keys(),"cannot move a follower directly")
        expanded=dict(operations)
        for name,(master,axis,ratio) in self.followers.items():
            op=operations.get(master,{})
            sign=1 if unit(y_up(op.get("axis",[0,0,1]))) @ self.limits[master][1]>0 else -1
            expanded[name]=dict(axis=axis.tolist(),angle=sign*ratio*float(op.get("angle",0)))
        return expanded

    def placements(self,operations,travel=None,nodes=None):
        """Rest-to-world matrices before any common ground compensation."""
        operations=self.coupled_ops(operations)
        matrices={}
        check(not set(operations)-set(self.parents),"unknown group")
        if self.ground is not None:
            check("move" not in operations.get(self.root,{}),"ground contact drives root translation")
        check(not set(operations).intersection(self.driven),"cannot move driven endpoints")
        for name in self.order:
            parent=self.parents[name]
            op=operations.get(name,{})
            check(not set(op)-{"axis","angle","move"},"unknown motion field")
            axis=unit(y_up(op.get("axis",[0,0,1])))
            angle=float(op.get("angle",0))
            check(np.isfinite(angle),"invalid angle")
            shift=y_up(op.get("move",[0,0,0]))/100
            if name in self.driven:
                axis,angle,length=self._follow(name,matrices)
                if travel is not None:
                    travel[name]=round(float(length),6)
            elif self.limits is not None and name not in self.followers:
                enforce(self.limits,name,axis,angle,shift)
            local=np.eye(4)
            local[:3,:3]=rotation(axis,angle)
            pivot=self.origins[name]
            local[:3,3]=pivot+shift-local[:3,:3]@pivot
            matrix=matrices.get(parent,np.eye(4))@local
            matrices[name]=matrix
            if nodes is not None:
                node=nodes[name]
                if angle:
                    r=np.radians(angle)*.5
                    node["rotation"]=[*(axis*np.sin(r)),np.cos(r)]
                if shift.any():
                    node["translation"]=(np.asarray(node["translation"])+shift).tolist()
        return matrices

    def pose(self,operations,travel=None):
        """Local right-handed Z-up axes, degrees and translations in cm."""
        doc=copy.deepcopy(self.doc)
        nodes={n["name"]:n for n in doc["nodes"]}
        matrices=self.placements(operations,travel,nodes)
        moved={}
        static=set()
        for name,body in self.bodies.items():
            matrix=matrices[name]
            if np.max(np.abs(matrix-np.eye(4)))<1e-12:
                moved[name]=body
                static.add(name)
            else:
                moved[name]=body.transform(matrix[:3].copy())
        if self.ground is not None:
            root=nodes[self.root]
            low=min(moved[k].bounding_box()[1] for k in self.ground)
            for name,body in moved.items():
                check(body.bounding_box()[1]>=low-1.e-6,"below support plane "+name)
            lift=self.floor-low
            if lift:
                root["translation"][1]+=float(lift)
                moved={k:b.translate((0,lift,0)) for k,b in moved.items()}
                # A common shift preserves all pairwise gaps of the static set.
        return (doc,self.data),moved,static

    def report(self,tolerance_mm=1,links=()):
        check(self.inspected,"construct Rig with inspection enabled for full reports")
        result=dict(triangles=self.count,topology=self.issues,components=self.parts,
                    enclosed_voids=self.inner,attachments=check_attachments(self.bodies,links),
                    **inspect_pose(self.bodies,tolerance_mm))
        if self.anchor is not None:
            result["mounts"]=mount_paths(self.bodies,self.anchor,result["attachments"])
        return result

    def sample(self,operations,tolerance_mm=1):
        _,moved,static=self.pose(operations)
        return inspect_pose(moved,tolerance_mm,static)

    def check_step(self,operations,t,links=(),tolerance_mm=1):
        travel={}
        (doc,_),bodies,_=self.pose(fraction(operations,t),travel)
        contacts=check_attachments(bodies,links)
        row=dict(fraction=t,travel_cm=travel,detached=[p for p in contacts if not p["within"]],
                 **inspect_pose(bodies,tolerance_mm))
        if self.anchor is not None:
            row["unmounted"]=mount_paths(self.bodies,self.anchor,contacts)["unmounted"]
        if contacts:
            row["gaps_mm"]=[p["gap_mm"] for p in contacts]
        if self.ground is not None:
            root=doc["scenes"][0]["nodes"][0]
            row["root_lift_cm"]=round(
                (doc["nodes"][root]["translation"][1]-self.origins[self.root][1])*100,6)
        return row

    def sweep(self,operations,steps,links=(),tolerance_mm=1):
        """Test both endpoints and intermediate steps, not a continuous proof."""
        check(isinstance(steps,int) and steps>0,"positive step count required")
        return [dict(step=k,**self.check_step(operations,k/steps,links,tolerance_mm))
                for k in range(steps+1)]

    def refine_failure(self,operations,samples,links=(),rounds=10):
        """Narrow the first sampled pass-to-fail interval. No monotonicity assumed elsewhere."""
        def failed(row):
            return row["overlaps_mm3"] or row["detached"]
        for i,bad in enumerate(samples):
            if not failed(bad):
                continue
            if i==0:
                return dict(last_pass=None,failed=bad)
            lo=samples[i-1]["fraction"]
            for _ in range(rounds):
                t=(lo+bad["fraction"])/2
                mid=self.check_step(operations,t,links)
                if failed(mid):
                    bad=mid
                else:
                    lo=t
            return dict(last_pass=lo,failed=bad)
        return None


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("--poses")
    parser.add_argument("--links",help="JSON list of pairs with maximum or minimum and maximum gap in mm")
    parser.add_argument("--limits",help="JSON object of local hinges and linear slides")
    parser.add_argument("--struts",help="JSON array of driven sleeve and rod endpoints")
    parser.add_argument("--ground",nargs="+",help="keep the lowest named support at its bind height")
    parser.add_argument("--out")
    parser.add_argument("--mm",type=float,default=1)
    parser.add_argument("--steps",type=int,help="intervals to sample from rest to each pose")
    args=parser.parse_args()
    if args.steps is not None and (not args.poses or args.steps<1):
        parser.error("--steps needs --poses and a positive integer")
    limits=json.loads(Path(args.limits).read_text(encoding="utf-8-sig")) if args.limits else None
    struts=json.loads(Path(args.struts).read_text(encoding="utf-8-sig")) if args.struts else []
    rig=Rig(args.source,limits=limits,struts=struts,ground=args.ground)
    links=json.loads(Path(args.links).read_text(encoding="utf-8-sig")) if args.links else []
    result=dict(bind=rig.report(args.mm,links))
    if args.poses:
        result["poses"]={}
        for key,op in json.loads(Path(args.poses).read_text(encoding="utf-8-sig")).items():
            check(key and all(c.isalnum() or c in "_-" for c in key),"invalid pose name")
            pair,bodies,_=rig.pose(op)
            result["poses"][key]=inspect_pose(bodies,args.mm)
            result["poses"][key]["attachments"]=check_attachments(bodies,links)
            if args.steps:
                result["poses"][key]["sweep"]=rig.sweep(op,args.steps,links,args.mm)
            if args.out:
                save(Path(args.out)/(key+".glb"),*pair)
    print(json.dumps(result))
