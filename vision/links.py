"""Learn directed cuts. Thresholded one-pixel links form a foreground graph."""
import numpy as np
import torch
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from torch.nn import functional as F
from field import features
from measure import region_metrics


def pair_targets(faces):
    """0 = same patch, 1 = cut, -1 = at least one endpoint is outside."""
    out = np.full((len(faces),4,*faces.shape[1:]), -1, dtype=np.int8)
    for c,(axis,step) in enumerate(((-1,1),(-2,1),(-1,3),(-2,3))):
        y=faces.swapaxes(axis,-1)
        a,b=y[...,:-step],y[...,step:]
        out[:,c].swapaxes(axis,-1)[...,:-step]=np.where((a>0)&(b>0),a!=b,-1)
    return out


def pair_loss(logits, targets):
    valid=targets>=0
    err=F.binary_cross_entropy_with_logits(logits,targets.clamp_min(0).float(),reduction="none")
    return ((err*valid).sum((1,2,3))/valid.sum((1,2,3)).clamp_min(1)).mean()


@torch.inference_mode()
def cut_maps(nets,rgb,mask,batch=24):
    device=next(nets[0].parameters()).device
    predictions=[]
    for i in range(0,len(rgb),batch):
        sl=slice(i,i+batch)
        x=torch.as_tensor(rgb[sl],device=device).permute(0,3,1,2).float()/255
        m=torch.as_tensor(mask[sl],device=device)
        feat=features(x,m)
        prob=torch.stack([net.eval()(feat)[:,:3].sigmoid() for net in nets]).mean(0)
        predictions.append((prob*m[:,None]).cpu().numpy())
    return np.concatenate(predictions)


def connected(cuts,mask,threshold):
    """Join foreground neighbors. Edges to the exterior or across crop ends are absent."""
    if not mask.any() or cuts.shape!=(2,*mask.shape):
        raise ValueError("invalid cut map")
    grid=np.zeros(mask.shape,dtype=np.int32)
    n=int(mask.sum())
    grid[mask]=np.arange(n,dtype=np.int32)
    right=mask[:,:-1]&mask[:,1:]&(cuts[0,:,:-1]<threshold)
    down=mask[:-1]&mask[1:]&(cuts[1,:-1]<threshold)
    i=np.r_[grid[:,:-1][right],grid[:-1][down]]
    j=np.r_[grid[:,1:][right],grid[1:][down]]
    graph=coo_matrix((np.ones(len(i),dtype=bool),(i,j)),shape=(n,n)).tocsr()
    grid[mask]=connected_components(graph,directed=False)[1]+1
    return grid


def calibrate_cuts(cuts,truth):
    trials=[]
    for k in range(10,91,5):
        t=k/100
        scores=[region_metrics(connected(p,y>0,t),y)["pq"] for p,y in zip(cuts,truth)]
        trials.append(dict(cut=t,validation_pq=float(np.mean(scores))))
    return max(trials,key=lambda s:s["validation_pq"]),trials
