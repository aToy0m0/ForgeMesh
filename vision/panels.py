"""Restore directed link coordinates and group isolated plates without fixing a face count."""
from itertools import product
import numpy as np
from scipy import ndimage as nd
from skimage.segmentation import watershed
from links import cut_maps, connected
from measure import region_metrics


def transform(a, swap, flip_y, flip_x):
    """Transform a batch whose first three axes are sample, row and column."""
    if swap:
        a=a.swapaxes(1,2)
    if flip_y:
        a=a[:,::-1]
    if flip_x:
        a=a[:,:,::-1]
    return np.ascontiguousarray(a)


def restore(p, swap, flip_y, flip_x):
    """Undo a view transform on boundary, right-cut, down-cut predictions."""
    if flip_x:
        p=p[:,:,:,::-1].copy()
        p[:,1]=np.roll(p[:,1],-1,axis=-1)
    if flip_y:
        p=p[:,:,::-1,:].copy()
        p[:,2]=np.roll(p[:,2],-1,axis=-2)
    if swap:
        p=p[:,[0,2,1]].swapaxes(-1,-2)
    return p


def maps(nets, rgb, mask, multiview=False):
    if not multiview:
        return cut_maps(nets,rgb,mask)
    total=np.zeros((len(rgb),3,*mask.shape[1:]),np.float32)
    for flags in product([False,True],repeat=3):
        p=cut_maps(nets,transform(rgb,*flags),transform(mask,*flags))
        total+=restore(p,*flags)
    total[:,1,:,-1]=0
    total[:,2,-1,:]=0
    return total/8


def flood(cuts,mask,cut,fraction):
    """Use large low-cut components as seeds. Flood only via horizontal/vertical links."""
    if fraction==0:
        return connected(cuts,mask,cut)
    h,w=mask.shape
    if cuts.shape!=(2,h,w) or not mask.any() or not 0<fraction<=1 or not 0<cut<1:
        raise ValueError("invalid panel parameters")
    # Even cells are pixels. The cells between them hold costs of crossing links.
    shape=(2*h-1,2*w-1)
    allowed=np.zeros(shape,bool)
    cost=np.zeros(shape,np.float32)
    allowed[::2,::2]=mask
    allowed[::2,1::2]=mask[:,:-1]&mask[:,1:]
    allowed[1::2,::2]=mask[:-1]&mask[1:]
    cost[::2,1::2]=cuts[0,:,:-1]
    cost[1::2,::2]=cuts[1,:-1]
    components,n=nd.label(allowed & (cost<cut))
    seeds=components[::2,::2].copy()
    keep=np.bincount(seeds.ravel(),minlength=n+1)>=max(2,round(fraction*mask.sum()))
    keep[0]=False
    seeds[~keep[seeds]]=0
    if np.any(mask & (seeds==0)):
        # A separate island without any surviving seed gets its own ID.
        islands,count=nd.label(mask)
        missing=np.ones(count+1,bool)
        missing[0]=False
        missing[islands[seeds>0]]=False
        take=missing[islands]
        seeds[take]=n+islands[take]
        markers=np.zeros(shape,np.int32)
        markers[::2,::2]=seeds
        seeds=watershed(cost,markers=markers,connectivity=1,mask=allowed)[::2,::2]
    # Make the IDs contiguous even when the crop has no background.
    ids=np.zeros(int(seeds.max())+1,np.int32)
    present=np.unique(seeds[mask])
    ids[present]=np.arange(1,len(present)+1)
    return ids[seeds]


def split(p,mask,config):
    return flood(p[1:],mask,config["cut"],config.get("fraction",0.))


def calibrate(p,truth,multiview=False,objective="pq"):
    """Choose a grouping rule on a dedicated validation split."""
    if objective not in ("pq","covering"):
        raise ValueError("unsupported calibration metric")
    if len(p)!=len(truth) or not len(truth):
        raise ValueError("expected paired validation views")
    trials=[]
    for fraction in (0.,.003,.012,.025):
        thresholds=range(10,91,5) if not fraction else range(10,71,10)
        for k in thresholds:
            config=dict(cut=k/100,fraction=fraction,multiview=multiview)
            scores=[region_metrics(split(v,y>0,config),y) for v,y in zip(p,truth)]
            trials.append(dict(**config,validation_pq=float(np.mean([s["pq"] for s in scores])),
                               validation_covering=float(np.mean([s["covering"] for s in scores]))))
    return max(trials,key=lambda c:c["validation_"+objective]),trials
