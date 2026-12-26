"""Predict visible regions and internal boundaries from a masked RGB crop."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
import torch
from field import network, probabilities
from measure import segment
import panels
from train import digest


def load_bundle(folder, device="cpu"):
    manifest = json.loads((folder/"model.json").read_text(encoding="utf8"))
    nets = []
    if not manifest["members"]:
        raise ValueError("empty model bundle")
    for i,expected in enumerate(manifest["members"]):
        path=folder/f"member-{i}.pt"
        if digest(path)!=expected:
            raise ValueError("weight digest mismatch")
        model=network(manifest["architecture"])
        model.load_state_dict(torch.load(path,map_location="cpu",weights_only=True))
        nets.append(model.eval().to(device))
    return nets,manifest


def predict(nets,rgb,mask):
    return np.mean([probabilities(net,rgb,mask) for net in nets],axis=0)


def infer(folder,image,out,device="cpu"):
    nets,info=load_bundle(folder,device)
    with Image.open(image) as im:
        a=np.array(ImageOps.exif_transpose(im).convert("RGBA"))
    mask=a[:,:,3]>0
    if not mask.any() or min(mask.shape)<4:
        raise ValueError("need a nonempty foreground and at least four pixels per side")
    if "cut" in info["regions"]:
        probs=panels.maps(nets,a[None,:,:,:3],mask[None],info["regions"].get("multiview",False))[0]
        score=probs[0]
        labels=panels.split(probs,mask,info["regions"])
    else:
        score=predict(nets,a[None,:,:,:3],mask[None])[0]
        labels=segment(score,mask,info["regions"])
    if labels.max()>=65536:
        raise ValueError("too many regions for the output format")
    out.mkdir(parents=True,exist_ok=False)
    np.save(out/"confidence.npy",score,allow_pickle=False)
    Image.fromarray((255*(score>info["threshold"])).astype("u1")).save(out/"edges.png")
    Image.fromarray(labels.astype("uint16")).save(out/"regions.png")
    return score,labels


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model",type=Path)
    parser.add_argument("image",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    args=parser.parse_args()
    torch.set_num_threads(4)
    infer(args.model,args.image,args.output,args.device)
