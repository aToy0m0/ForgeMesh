"""Geometric edge and visible-region evaluation. All scores are per image."""
import numpy as np
from scipy import ndimage as nd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_flow
from skimage.segmentation import watershed
from field import boundaries


def f1(tp, predicted, actual):
    if not predicted and not actual:
        return 1.
    return 2. * tp / (predicted + actual)


def matched_pixels(pred, truth):
    """Maximum-cardinality matching in a 3x3 neighborhood, including the center."""
    if not pred.any() or not truth.any():
        return 0
    y, x = np.where(pred)
    ids = np.full((truth.shape[0]+2,truth.shape[1]+2), -1, dtype=np.int32)
    ids[1:-1,1:-1][truth] = np.arange(truth.sum(),dtype=np.int32)
    cand = np.stack([ids[y+i,x+j] for i,j in
                     ((1,1),(0,1),(1,0),(2,1),(1,2),(0,0),(0,2),(2,0),(2,2))],axis=1)
    row, col = np.where(cand >= 0)
    # Unit network: source -> predicted -> reference -> sink.
    # Dinic avoids pathological augmenting-path search on dense grid masks.
    n, m = len(x), int(truth.sum())
    source, sink = n+m, n+m+1
    u = np.r_[np.full(n, source),row,n+np.arange(m)]
    v = np.r_[np.arange(n),n+cand[row,col],np.full(m,sink)]
    graph = csr_matrix((np.ones(len(u),dtype=np.int32),(u,v)),shape=(sink+1,sink+1))
    return int(maximum_flow(graph,source,sink,method="dinic").flow_value)


def edge_metrics(pred, truth):
    a,b = int(pred.sum()),int(truth.sum())
    tp = int((pred & truth).sum())
    loose = matched_pixels(pred,truth)
    return dict(f1=f1(tp,a,b),bf1=f1(loose,a,b),precision=tp/a if a else float(not b),
                recall=tp/b if b else float(not a),coverage=a,targets=b,
                edge_tp=tp,edge_tp1=loose)


def partition(p, mask, threshold, gap, fraction):
    """Seed low-response interiors and flood foreground only. No requested count."""
    field = nd.maximum_filter(p,3) if gap else p
    seeds, n = nd.label(mask & (field < threshold))
    sizes = np.bincount(seeds.ravel())
    good = sizes >= max(2, round(fraction * mask.sum()))
    good[0] = False
    seeds[~good[seeds]] = 0
    # A disconnected silhouette without seeds remains its own region.
    cc, count = nd.label(mask)
    uncovered = np.ones(count+1, bool)
    uncovered[0] = False
    uncovered[cc[seeds>0]] = False
    missing = uncovered[cc]
    seeds[missing] = n + cc[missing]
    return watershed(p, markers=seeds, connectivity=1, mask=mask)


def overlaps(pred, truth):
    """Compute only observed ID pairs, even if both images contain many slivers."""
    mask = truth > 0
    if not mask.any() or not np.array_equal(pred>0, mask):
        raise ValueError("region supports must agree and be nonempty")
    a, ref, sizes = np.unique(truth[mask],return_inverse=True,return_counts=True)
    b, est, areas = np.unique(pred[mask],return_inverse=True,return_counts=True)
    keys, counts = np.unique(ref.astype(np.int64)*len(b)+est,return_counts=True)
    i,j = np.divmod(keys,len(b))
    iou = counts/(sizes[i]+areas[j]-counts)
    return a,b,i,j,iou,sizes


def region_iou(pred, truth):
    """Dense table for inspecting small crops. Batch metrics use sparse overlaps."""
    a,b,i,j,values,sizes = overlaps(pred,truth)
    table = np.zeros((len(a),len(b)))
    table[i,j] = values
    return a,b,table,sizes


def region_metrics(pred, truth):
    a,b,i,j,iou,sizes = overlaps(pred,truth)
    hit = iou > .5
    matched = int(hit.sum())
    # A strict majority cannot hold for two disjoint regions on either side.
    if len(np.unique(i[hit]))!=matched or len(np.unique(j[hit]))!=matched:
        raise ValueError("overlapping assignments")
    large = sizes >= .01*sizes.sum()
    best = np.zeros(len(a))
    np.maximum.at(best,i,iou)
    covering = float(np.average(best,weights=sizes))
    return dict(covering=covering,pq=float(2*iou[hit].sum()/(len(a)+len(b))),
                rq=f1(matched,len(a),len(b)),matches=matched,
                true_regions=len(a),pred_regions=len(b),
                large_hits=int(large[i[hit]].sum()),large_count=int(large.sum()))


def calibrate_regions(prob, faces):
    """Use validation frames only. Score counts every visible region."""
    trials = []
    for gap in [False,True]:
        for fraction in [.001,.007]:
            for t in [.15,.3,.45,.6,.75]:
                scores = []
                for p, y in zip(prob,faces):
                    pred = partition(p,y>0,t,gap,fraction)
                    scores.append(region_metrics(pred,y)["pq"])
                trials.append(dict(threshold=t,gap=gap,fraction=fraction,
                                   validation_pq=float(np.mean(scores))))
    return max(trials,key=lambda a:a["validation_pq"]), trials


def segment(p,mask,config):
    return partition(p,mask,config["threshold"],config["gap"],config["fraction"])


def measure(p,y,threshold,config):
    mask = y>0
    result = edge_metrics((p>threshold)&mask,boundaries(y))
    result.update(region_metrics(segment(p,mask,config),y))
    return result
