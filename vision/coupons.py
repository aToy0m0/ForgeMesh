"""Make a synthetic flat control or creased polygon with optional paint distractors."""
import argparse
from hashlib import sha256
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter
from capture import Scene, camera, shot, patches
from parts import Assembly

PROFILES=("flat","peak","cap")
PAINT=("none","stripe","double","dashed")


def part(sides,profile,seed):
    """A planar polygon, an off-center peak or a smaller raised polygon."""
    if not 3<=sides<=12 or profile not in PROFILES:
        raise ValueError("invalid coupon geometry")
    rng=np.random.default_rng(seed)
    radius=rng.uniform(5.1,7.6)
    t=(np.arange(sides)+rng.uniform(-.18,.18,sides))*2*np.pi/sides
    outline=np.column_stack([np.cos(t)*radius,np.sin(t)*rng.uniform(3.6,5.1),np.zeros(sides)])
    m=Assembly()
    m.material("enamel",str(rng.choice(["ede8e4","d2d8db","cfc3ba","8c9eb1"])),
               rng.uniform(.18,.62),rng.uniform(.25,.56))
    m.group("coupon")
    faces=[]
    points=outline
    if profile=="flat":
        faces.append(list(range(sides)))
    else:
        crest=np.array([rng.uniform(-.9,.9),rng.uniform(-.36,.36),rng.uniform(1.88,3.2)])
        if profile=="peak":
            points=np.vstack([outline,crest])
        else:
            points=np.vstack([outline,crest+outline*rng.uniform(.29,.52)])
        for i in range(sides):
            j=(i+1)%sides
            faces.append([i,j,sides] if profile=="peak" else [i,j,j+sides,i+sides])
        if profile=="cap":
            faces.append(list(range(sides,2*sides)))
    m.fold("plate","enamel",points,faces,[0,0,-.75])
    return m


def paint(rgb,mask,style,rng):
    """Perturb RGB in screen space. A stripe never creates a geometry label."""
    if style=="none":
        return rgb
    if style not in PAINT or not mask.any():
        raise ValueError("invalid paint or empty crop")
    y,x=np.indices(mask.shape)-np.argwhere(mask).mean(0)[:,None,None]
    theta=rng.uniform(0,np.pi)
    a,b=np.cos(theta),np.sin(theta)
    u,v=y*a+x*b+rng.uniform(-4,4),x*a-y*b
    width=rng.uniform(.6,2.1)
    band=np.abs(u)<width
    if style=="double":
        band|=np.abs(u-3*width-2)<width*.8
    if style=="dashed":
        band&=((v+rng.uniform(0,8))%11)<7
    kept=band&mask&(np.abs(v)<rng.uniform(8,34))
    shades=np.array([[126,39,35],[67,80,105],[31,49,55],[241,239,231],[82,152,165]])
    color=shades[rng.integers(len(shades))]
    pixels=rgb.astype(float)
    alpha=rng.uniform(.56,.91)
    pixels[kept]=(1-alpha)*pixels[kept]+alpha*color
    pixels=gaussian_filter(pixels,(.53,.53,0))
    return np.clip(pixels+rng.normal(0,1.1,pixels.shape),0,255).astype(np.uint8)


def generate(root,profile,sides,seed,views,style):
    if not 1<=views<=4096 or seed<0 or style not in PAINT:
        raise ValueError("invalid capture settings")
    model=part(sides,profile,seed)
    root.mkdir(parents=True,exist_ok=False)
    model.export(root/"coupon")
    glb=root/"coupon.glb"
    scene=Scene(glb)
    ids=patches(scene.triangles)
    rng=np.random.default_rng(100003+seed)
    color_rng=np.random.default_rng(200003+seed)
    rows=[]
    for _ in range(views):
        pose=camera(rng)
        if profile=="flat":
            a=rng.uniform(-np.pi,np.pi)
            pose.update(eye=[0.,0.,1.],up=[np.cos(a),np.sin(a),0.])
        else:
            while pose["eye"][2]<.54:
                pose=camera(rng)
        d=shot(scene,ids,pose)
        if (d["faces"].max()==1)!=(profile=="flat"):
            raise ValueError("unexpected visible patch count")
        image=scene.render(**pose,size=(88,88),aa=2,rays=6,bg="828282",threads=3)
        d["rgb"]=paint(np.asarray(image),d["faces"]>0,style,color_rng)
        rows.append(d)
    parent=np.frombuffer(sha256(glb.read_bytes()).digest(),dtype="uint8")
    with (root/"views.npz").open("xb") as f:
        np.savez_compressed(f,parent=parent,**{k:np.stack([r[k] for r in rows]) for k in rows[0]})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--profile",choices=PROFILES,default="flat")
    p.add_argument("--sides",type=int,default=5)
    p.add_argument("--seed",type=int,default=17)
    p.add_argument("--views",type=int,default=24)
    p.add_argument("--paint",choices=PAINT,default="stripe")
    args=p.parse_args()
    generate(args.output,args.profile,args.sides,args.seed,args.views,args.paint)
