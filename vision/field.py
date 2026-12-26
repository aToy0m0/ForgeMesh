"""Inputs and networks for internal geometric boundaries in masked RGB crops."""
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


def boundaries(labels):
    """Mark both sides of a visible transition. Never wrap or mark silhouettes."""
    edges = np.zeros_like(labels, dtype=bool)
    for axis in (-1, -2):
        z = labels.swapaxes(axis, -1)
        e = edges.swapaxes(axis, -1)
        a, b = z[..., :-1], z[..., 1:]
        changed = (a != b) & (a != 0) & (b != 0)
        e[..., :-1] |= changed
        e[..., 1:] |= changed
    return edges


def features(rgb, mask):
    """Float NCHW RGB in [0,1] and an independent foreground mask."""
    m = mask[:, None].float()
    mean = F.avg_pool2d(rgb * m, 7, 1, 3) / F.avg_pool2d(m, 7, 1, 3).clamp_min(.001)
    return torch.cat(((rgb - .7) * m, (rgb - mean) * m * 10, m), 1)


def block(in_channels, out_channels, stride=1):
    return nn.Sequential(
        nn.Conv2d(in_channels, out_channels, 3, stride, 1, bias=False),
        nn.GroupNorm(4, out_channels), nn.SiLU(),
        nn.Conv2d(out_channels, out_channels, 3, padding=1, bias=False),
        nn.GroupNorm(4, out_channels), nn.SiLU())


class Context(nn.Module):
    """Two spatial scales plus a full-resolution path. Heads share the decoder."""
    def __init__(self):
        super().__init__()
        self.detail = block(7, 16)
        self.half_scale = block(16, 24, 2)
        self.quarter = block(24, 40, 2)
        self.up = nn.Sequential(nn.Conv2d(40, 96, 1), nn.PixelShuffle(2))
        self.mid = block(48, 24)
        self.restore = nn.Sequential(nn.Conv2d(24, 64, 1), nn.PixelShuffle(2))
        self.fuse = block(32, 16)
        self.head = nn.Conv2d(16, 5, 1)

    def forward(self, x):
        h, w = x.shape[-2:]
        a = self.detail(F.pad(x, (0, -w % 4, 0, -h % 4)))
        b = self.half_scale(a)
        y = self.mid(torch.cat([self.up(self.quarter(b)), b], 1))
        z = self.fuse(torch.cat([self.restore(y), a], 1))
        return self.head(z)[:, :, :h, :w]


def network(kind):
    if kind == "context":
        return Context()
    if kind == "tiny":
        return nn.Sequential(nn.Conv2d(7,12,3,padding=1),nn.ReLU(),
                             nn.Conv2d(12,16,3,padding=1),nn.ReLU(),
                             nn.Conv2d(16,16,3,padding=2,dilation=2),nn.ReLU(),
                             nn.Conv2d(16,12,3,padding=1),nn.ReLU(),nn.Conv2d(12,1,1))
    raise ValueError("unknown architecture")


@torch.inference_mode()
def probabilities(model, rgb, mask, batch=24):
    model.eval()
    result = []
    device = next(model.parameters()).device
    for start in range(0, len(rgb), batch):
        sl = slice(start, start + batch)
        x = torch.as_tensor(rgb[sl], device=device).permute(0,3,1,2).float()/255
        m = torch.as_tensor(mask[sl], device=device)
        p = model(features(x,m))[:,0].sigmoid() * m
        result.append(p.cpu().numpy())
    return np.concatenate(result)


def tune_threshold(p, target):
    """Mean exact pixel F1. Return the smallest threshold on ties."""
    def metric(t):
        pred = p > t
        tp = (pred & target).sum((1,2))
        den = pred.sum((1,2)) + target.sum((1,2))
        return float(np.where(den == 0, 1., 2 * tp / np.maximum(den, 1)).mean())
    score, neg = max((metric(t/100), -t) for t in range(20, 91, 5))
    return score, -neg/100
