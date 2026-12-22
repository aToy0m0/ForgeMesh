"""Parametric hard-surface construction. Coordinates and pivots are in centimeters."""
import json
import math
import subprocess
from pathlib import Path
from contextlib import contextmanager
import numpy as np

X,Y,Z=np.eye(3)


def unit(v):
    v=np.asarray(v,float)
    length=np.linalg.norm(v)
    if length<1e-10 or not np.isfinite(length):
        raise ValueError("invalid direction")
    return v/length


def basis(axis, up=None):
    n=unit(axis)
    ref=np.eye(3)[np.argmin(abs(n))] if up is None else up
    u=unit(np.cross(n,ref))
    return np.array([u,np.cross(n,u),n])


def rotation(axis,angle):
    x,y,z=unit(axis)
    k=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    a=math.radians(angle)
    return np.eye(3)+math.sin(a)*k+(1-math.cos(a))*(k@k)


def chamfered(w,h,c=0):
    x,y=w*.5,h*.5
    if min(w,h)<=0 or c<0:
        raise ValueError("invalid profile dimensions")
    if not c:
        return [(-x,-y),(x,-y),(x,y),(-x,y)]
    c=min(c,x*.96,y*.96)
    return [(-x+c,-y),(x-c,-y),(x,-y+c),(x,y-c),
            (x-c,y),(-x+c,y),(-x,y-c),(-x,-y+c)]


def within(name,arg,value,most):
    """Return the dimension, or raise above its maximum (shown rounded down so it is accepted).

    A value within 1e-12 relative of the maximum counts as the maximum.
    """
    if not value:
        return value
    if not np.isfinite(value) or value<0:
        raise ValueError("%s: invalid %s %s"%(name,arg,value))
    if value>most*(1+1e-12):
        shown=math.floor(most*1e6)/1e6
        if shown>most:
            shown=np.nextafter(shown,0)
        raise ValueError("%s: %s %s exceeds the maximum %s"%(name,arg,value,float(shown)))
    return min(value,most)


def pattern(a,b,count):
    if count<1:
        raise ValueError("empty array")
    return np.linspace(a,b,count) if count>1 else np.array([(np.asarray(a)+b)*.5])


def surface_anchor(rings,edge,u,v,outward):
    """Point and oriented normal on a side strip of an open section loft.

    u follows one edge. v follows the ring index from first to last. Split
    each cell along its real mesh diagonal, including on nonplanar panels.
    """
    p=np.asarray(rings,float)
    if (p.ndim!=3 or p.shape[2]!=3 or p.shape[0]<2 or p.shape[1]<3 or
        not 0<=edge<p.shape[1] or not (0<=u<=1 and 0<=v<=1)):
        raise ValueError("invalid anchor")
    t=v*(len(p)-1)
    row=min(int(t),len(p)-2)
    t-=row
    j=(edge+1)%p.shape[1]
    a,b=p[row,[edge,j]]
    d,c=p[row+1,[edge,j]]
    if u>=t:
        pos=a*(1-u)+b*(u-t)+c*t
        normal=unit(np.cross(b-a,c-a))
    else:
        pos=a*(1-t)+c*u+d*(t-u)
        normal=unit(np.cross(c-a,d-a))
    side=normal@unit(outward)
    if abs(side)<1.e-7:
        raise ValueError("anchor orientation is tangent to face")
    return pos,normal if side>0 else -normal


def pitch_path(points,count):
    """Equally spaced centers and tangents on a closed polyline."""
    p=np.asarray(points,float)
    v=np.roll(p,-1,axis=0)-p
    length=np.linalg.norm(v,axis=1)
    if count<3 or min(length)<1e-8:
        raise ValueError("invalid pitch path")
    distances=np.r_[0,np.cumsum(length)]
    def sample(t):
        t=t%distances[-1]
        k=np.searchsorted(distances,t,side="right")-1
        return p[k]+v[k]*((t-distances[k])/length[k])
    step=distances[-1]/count
    for i in range(count):
        a,b=sample(i*step),sample((i+1)*step)
        yield (a+b)*.5,unit(b-a),np.linalg.norm(b-a)


class Assembly:
    def __init__(self):
        self.materials=[]
        self.parts=[]
        self.groups=[]
        self.active=None
        self.linear=np.eye(3)
        self.offset=np.zeros(3)
        self.ids=set()

    def material(self,name,color,metal=.35,rough=.42,glow=None):
        rgb=np.array(bytes_to_rgb(color))
        linear=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
        m=dict(name=name,pbrMetallicRoughness=dict(
            baseColorFactor=[*linear,1],metallicFactor=metal,roughnessFactor=rough))
        if glow is not None:
            m["emissiveFactor"]=list(glow)
        self.materials.append(m)

    def points(self,xyz):
        return np.asarray(xyz,float)@self.linear.T+self.offset

    @contextmanager
    def frame(self,origin=(0,0,0),axes=np.eye(3)):
        """Axes are rows. Frames nest, including reflections."""
        saved=self.linear,self.offset
        self.offset=self.points(origin)
        self.linear=self.linear@np.asarray(axes,float).T
        try:
            yield self
        finally:
            self.linear,self.offset=saved

    def group(self,name,pivot=(0,0,0),parent=None):
        node=dict(name=name,pivot=self.points(pivot).round(6).tolist())
        if parent is not None:
            node["parent"]=parent
        self.groups.append(node)
        self.active=name
        return name

    def use(self,name):
        self.active=name

    def skin(self,name,mat,rings,crease=32,loop=False):
        if self.active is None:
            raise ValueError("select group first")
        key=self.active+"_"+name
        if key in self.ids:
            raise ValueError("duplicate "+key)
        self.ids.add(key)
        rows=self.points(rings).round(5)
        if rows.ndim!=3 or rows.shape[-1]!=3 or not np.isfinite(rows).all():
            raise ValueError("invalid sections "+key)
        self.parts.append(dict(id=key,group=self.active,material=mat,
                               sections=rows.tolist(),crease=crease,loop=loop))

    def fold(self,name,mat,points,facets,back,crease=1):
        """Close a connected sheet of planar polygons with a common backing vector."""
        if self.active is None:
            raise ValueError("select group first")
        key=self.active+"_"+name
        if key in self.ids:
            raise ValueError("duplicate "+key)
        vertices=self.points(points).round(5)
        delta=np.asarray(back,float)@self.linear.T
        if (vertices.ndim!=2 or vertices.shape[1]!=3 or delta.shape!=(3,) or
                not np.isfinite(vertices).all() or not np.isfinite(delta).all()):
            raise ValueError("invalid folded plate "+key)
        cells=[list(row) for row in facets]
        if not all(isinstance(i,(int,np.integer)) and not isinstance(i,bool)
                   for row in cells for i in row):
            raise ValueError("expected integer facet indices")
        self.parts.append(dict(id=key,group=self.active,material=mat,
                               points=vertices.tolist(),back=delta.round(5).tolist(),
                               facets=[list(map(int,row)) for row in cells],crease=crease))
        self.ids.add(key)

    def panel(self,name,mat,polygon,vector,bevel=0,crease=28):
        """Extrude an outline in any plane. Optional inset at both ends."""
        p=np.asarray(polygon,float)
        v=np.asarray(vector,float)
        if not bevel:
            self.skin(name,mat,[p,p+v],crease)
            return
        most=.45*np.linalg.norm(v)
        # Offset corners using the two edge normals in the panel plane.
        edge=np.roll(p,-1,axis=0)-p
        normal=unit(np.sum(np.cross(p-p[0],edge),axis=0))
        lengths=np.linalg.norm(edge,axis=1)
        if min(lengths)<1e-7:
            raise ValueError("duplicate outline point "+name)
        inside=np.cross(normal,edge/lengths[:,None])
        bisector=inside+np.roll(inside,1,axis=0)
        denom=np.sum(bisector*inside,axis=1)
        if min(denom)<1e-6:
            raise ValueError("collapsed outline "+name)
        offset=bisector/denom[:,None]
        rate=np.sum((offset-np.roll(offset,-1,axis=0))*edge,axis=1)/lengths
        shrinking=rate>1e-9
        if np.any(shrinking):
            most=min(most,.85*np.min(lengths[shrinking]/rate[shrinking]))
        bevel=within(name,"bevel",bevel,most)
        t=min(bevel/np.linalg.norm(v),.45)
        inset=p+offset*bevel
        self.skin(name,mat,[inset,p+t*v,p+(1-t)*v,inset+v],crease)

    def block(self,name,mat,center,size,bevel=0,corner=0,axes=np.eye(3)):
        w,h,d=size
        if min(w,h)<=0:
            raise ValueError("%s: invalid profile dimensions"%name)
        within(name,"corner",corner,.48*min(w,h))
        with self.frame(center,axes):
            self.panel(name,mat,[(x,y,-d*.5) for x,y in chamfered(w,h,corner)],Z*d,bevel)

    def turn(self,name,mat,origin,axis,profile,n=24,loop=False,crease=40,phase=0):
        """Revolve an ordered (station, radius) profile about an axis."""
        if n<3 or min(r for z,r in profile)<=0:
            raise ValueError("invalid revolved profile")
        u,v,w=basis(axis)
        a=np.arange(n)*2*math.pi/n+math.radians(phase)
        circle=np.outer(np.cos(a),u)+np.outer(np.sin(a),v)
        self.skin(name,mat,[origin+w*z+circle*r for z,r in profile],crease,loop)

    def barrel(self,name,mat,a,b,r,edge=0,n=24,bore=0,phase=0):
        vec=np.subtract(b,a)
        h=np.linalg.norm(vec)
        if not 0<=bore<r:
            raise ValueError("invalid bore")
        f=within(name,"edge",edge,.4*min(h,r-bore))
        profile=[(0,r-f),(f,r),(h-f,r),(h,r-f)] if f else [(0,r),(h,r)]
        if bore:
            profile.extend([(h,bore),(0,bore)])
        self.turn(name,mat,a,vec,profile,n,bool(bore),38 if n>=12 else 12,phase)

    def rod(self,name,mat,a,b,width,depth,up=Y,bevel=0,corner=0):
        axes=basis(np.subtract(b,a),up)
        self.block(name,mat,np.add(a,b)*.5,[width,depth,np.linalg.norm(np.subtract(b,a))],
                   bevel,corner,axes)

    def groove(self, name, mat, path, normal, width, depth, lift=None, floor_ratio=.45):
        """Cut a tapered panel seam through surface stations. Dimensions in cm.

        The cut direction is opposite the supplied normal. The mouth has the
        requested width at the path, with an overrun above it for booleans.
        """
        p = np.asarray(path, float)
        lift = depth if lift is None else lift
        if (p.ndim != 2 or p.shape[1:] != (3,) or len(p) < 2 or
                not np.isfinite(p).all() or not np.isfinite([width,depth,lift]).all()
                or min(width,depth,lift) <= 0 or not 0 < floor_ratio <= 1):
            raise ValueError("invalid groove "+name)
        n = unit(normal)
        edges = np.diff(p, axis=0)
        planar = edges - (edges @ n)[:, None]*n
        length = np.linalg.norm(planar, axis=1)
        if np.any(length < 1.e-7):
            raise ValueError("collapsed groove segment "+name)
        faces = np.cross(n, planar/length[:,None])
        left = np.vstack([faces[:1], faces])
        right = np.vstack([faces, faces[-1:]])
        denom = 1 + np.sum(left*right, axis=1)
        if np.any(denom < .08):
            raise ValueError("folded groove "+name)
        offsets = (left+right)/denom[:,None]*(width*.5)
        flare = 1 + (1-floor_ratio)*lift/depth
        loss = abs(np.sum(np.diff(offsets,axis=0)*planar,axis=1))*flare
        if np.any(loss >= length**2):
            raise ValueError("groove too wide for turn "+name)
        foot, top = p-depth*n, p+lift*n
        self.skin("CUT_"+name, mat, np.stack([
            foot-floor_ratio*offsets, foot+floor_ratio*offsets,
            top+flare*offsets, top-flare*offsets], axis=1), 18)

    def tube(self,name,mat,path,radius,bend,n=12,steps=6):
        """Solid round bar along a polyline with tangent circular bends."""
        p=np.asarray(path,float)
        if p.ndim!=2 or p.shape[1]!=3 or len(p)<2 or n<3 or steps<2 or not 0<radius<bend:
            raise ValueError("invalid tube "+name)
        edges=np.diff(p,axis=0)
        direction=[unit(edge) for edge in edges]
        rings=[]
        u,v,_=basis(direction[0])
        angles=np.arange(n)*math.tau/n
        def ring(center):
            circle=np.outer(np.cos(angles),u)+np.outer(np.sin(angles),v)
            rings.append(center+radius*circle)
        ring(p[0])
        previous=0
        for i,(a,b) in enumerate(zip(direction,direction[1:])):
            normal=np.cross(a,b)
            angle=math.atan2(np.linalg.norm(normal),a@b)
            if angle<1.e-7:
                raise ValueError("redundant tube station "+name)
            offset=bend*math.tan(angle*.5)
            if previous+offset>=np.linalg.norm(edges[i])-1.e-6:
                raise ValueError("tube bends exceed segment "+name)
            previous=offset
            start=p[i+1]-a*offset
            center=start+np.cross(unit(normal),a)*bend
            ring(start)
            u0,v0=u,v
            for j in range(1,steps+1):
                r=rotation(normal,math.degrees(angle)*j/steps)
                u,v=r@u0,r@v0
                ring(center+r@(start-center))
        if previous>=np.linalg.norm(edges[-1])-1.e-6:
            raise ValueError("tube bend exceeds last segment "+name)
        ring(p[-1])
        self.skin(name,mat,rings,50)

    def definition(self):
        return dict(materials=self.materials,groups=self.groups,parts=self.parts)

    def export(self,stem,executable=None,*,measure_folds=False):
        stem=Path(stem)
        stem.parent.mkdir(parents=True,exist_ok=True)
        src=stem.with_suffix(".json")
        src.write_text(json.dumps(self.definition(),separators=(",",":"),allow_nan=False),encoding="utf-8")
        exe=executable or Path(__file__).resolve().with_name("forge.exe")
        command=[exe,src,stem.with_suffix(".glb")]
        if measure_folds:
            command.append("--measure-folds")
        proc=subprocess.run(command,capture_output=True)
        if proc.returncode:
            raise ValueError(proc.stdout.decode(errors="replace")[:300])
        stats=json.loads(proc.stdout)
        return stats


def bytes_to_rgb(color):
    return [x/255 for x in bytes.fromhex(color.lstrip("#"))]
