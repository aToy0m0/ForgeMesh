"""Render pivot-local meshes at the same parent-relative keys used by Unreal."""
from pathlib import Path

import numpy as np

from mesh import check
from studio import Scene
from ue_rig import read_rig


def authored(row):
    """Reflect the Unreal Y axis and convert cm back to studio meters."""
    x,y,z,a,b,c,w = row
    skew = np.array([[0,c,b],[-c,0,a],[-b,-a,0]])
    m = np.eye(4)
    m[:3,:3] += 2*w*skew+2*skew@skew
    m[:3,3] = np.array([x,-y,z])/100
    return m


class RigScene(Scene):
    """Cache local geometry and texture layers once for an entire shot."""
    def __init__(self,source):
        folder = Path(source)
        self.rig = read_rig(folder)
        self.spans = []
        triangles, colors, maps, layers = [], [], [], []
        start = 0
        for i,part in enumerate(self.rig["parts"]):
            scene = Scene(folder/f"SM_Part_{i:04d}.glb")
            count = len(scene.triangles)
            self.spans.append(slice(start,start+count))
            start += count
            triangles.append(scene.triangles)
            colors.append(scene.materials)
            if scene.surface_args:
                local, atlas = scene.surface_args[:2]
                # A material's local texture indices can differ across meshes.
                ids = local[:,18].copy()
                for j,tile in enumerate(atlas):
                    index = next((k for k,v in enumerate(layers) if np.array_equal(tile,v)),None)
                    if index is None:
                        check(not layers or layers[0].shape==tile.shape,"different tile sizes")
                        check(len(layers)<16 and (len(layers)+1)*len(tile)**2<=16777216,
                              "too many texture layers")
                        index = len(layers)
                        layers.append(tile)
                    local[ids==j,18] = index
            else:
                local = np.zeros((count,20),np.float32)
                local[:,18] = -1
            maps.append(local)
        self.local = np.ascontiguousarray(np.vstack(triangles))
        self.triangles = self.local.copy()
        self.points = self.triangles[:,:,:3].reshape(-1,3)
        self.materials = np.ascontiguousarray(np.vstack(colors))
        self.surface_args = ()
        if layers:
            self.mapping = np.ascontiguousarray(np.vstack(maps))
            self.surface_args = self.mapping.copy(),np.stack(layers),len(layers[0]),len(layers)
        self.seek()

    def seek(self,pose=None,step=-1):
        frames = self.rig["poses"]
        if pose is None:
            rows = self.rig["rest"]
        else:
            check(pose in frames and type(step) is int and -1<=step<len(frames[pose]),
                  "unknown pose or frame")
            rows = frames[pose][step]
        matrices = []
        for part,row,span in zip(self.rig["parts"],rows,self.spans):
            parent = part["parent"]
            matrix = authored(row)
            if parent is not None:
                matrix = matrices[parent]@matrix
            matrices.append(matrix)
            rot = matrix[:3,:3].T.astype(np.float32)
            self.triangles[span,:,:3] = self.local[span,:,:3]@rot+matrix[:3,3]
            self.triangles[span,:,3:] = self.local[span,:,3:]@rot
            if self.surface_args:
                for k in (2,8,14):
                    self.surface_args[0][span,k:k+3] = self.mapping[span,k:k+3]@rot
        return self
