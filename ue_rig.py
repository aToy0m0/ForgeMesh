"""Import a rigid.py package into an Unreal Editor level without replacing assets."""
import json
import math
from pathlib import Path

from ue_mesh import import_static


def read_rig(folder):
    data=json.loads((folder/"rig.json").read_text(encoding="utf-8"))
    if data.get("format")!="ForgeMesh-rigid-1" or not 0<len(data["parts"])<=9999:
        raise ValueError("invalid rigid package")
    names=set()
    for i,part in enumerate(data["parts"]):
        parent=part["parent"]
        if parent is not None and not (isinstance(parent,int) and 0<=parent<i):
            raise ValueError("expected parent-first groups")
        name=part["name"]
        if not name or name in names or not isinstance(name,str):
            raise ValueError("invalid part name")
        names.add(name)
        if not (folder/f"SM_Part_{i:04d}.glb").is_file():
            raise ValueError("missing local mesh for "+name)
    for clip in [[data["rest"]],*data["poses"].values()]:
        if not clip:
            raise ValueError("empty motion path")
        for frame in clip:
            if len(frame)!=len(names):
                raise ValueError("missing transforms")
            for row in frame:
                if len(row)!=7 or not all(math.isfinite(x) for x in row) or abs(math.hypot(*row[3:])-1)>.0001:
                    raise ValueError("invalid rigid transform")
    return data


def relative_transform(row):
    import unreal as ue
    t=ue.Transform()
    t.translation=ue.Vector(*row[:3])
    t.rotation=ue.Quat(*row[3:])
    return t


class RigidSet:
    def __init__(self,actors,data):
        self.actors=actors
        self.data=data

    def show(self,pose=None,step=-1):
        """Apply an exported step. Calling show() restores the bind pose."""
        rowset=self.data["rest"] if pose is None else self.data["poses"][pose][step]
        for actor,row in zip(self.actors,rowset):
            actor.set_actor_relative_transform(relative_transform(row),False,True)


def import_rigid(folder,destination,transient=False):
    """Spawn movable mesh actors. The editor owns the level and asset save decision."""
    import unreal as ue
    folder=Path(folder).resolve(strict=True)
    data=read_rig(folder)
    editor=ue.get_editor_subsystem(ue.EditorActorSubsystem)
    if ue.EditorAssetLibrary.does_directory_exist(destination):
        raise ValueError("destination already exists")
    meshes=[]
    for i,item in enumerate(data["parts"]):
        label=f"SM_Part_{i:04d}"
        mesh=import_static(folder/(label+".glb"),destination+"/"+label)
        if mesh.get_num_triangles(0)!=item["triangles"] or mesh.get_num_sections(0)!=item["sections"]:
            raise RuntimeError("imported geometry differs for "+item["name"])
        meshes.append(mesh)
    actors=[]
    try:
        for mesh,item in zip(meshes,data["parts"]):
            actor=editor.spawn_actor_from_class(ue.StaticMeshActor,ue.Vector(),transient=transient)
            if not actor:
                raise RuntimeError("unable to spawn mesh actor")
            actors.append(actor)
            actor.set_actor_label(item["name"])
            actor.set_mobility(ue.ComponentMobility.MOVABLE)
            actor.static_mesh_component.set_static_mesh(mesh)
            if item["parent"] is not None:
                rule=ue.AttachmentRule.KEEP_RELATIVE
                if not actor.attach_to_actor(actors[item["parent"]],"",rule,rule,rule,False):
                    raise RuntimeError("could not attach "+item["name"])
        rig=RigidSet(actors,data)
        rig.show()
        return rig
    except Exception:
        for actor in reversed(actors):
            editor.destroy_actor(actor)
        raise
