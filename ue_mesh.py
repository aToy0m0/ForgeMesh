"""Optional Unreal Editor Python helper for a single baked static mesh."""
from pathlib import Path


def import_static(source,destination,save=False):
    """Use a fresh /Game subfolder. Never replace existing content."""
    import unreal as ue
    source=Path(source).resolve(strict=True)
    if not source.is_file() or source.suffix.lower()!=".glb":
        raise ValueError("expected a local GLB file")
    if not destination.startswith("/Game/") or not all(
            s and s.replace("_","").isalnum() for s in destination.split("/")[2:]):
        raise ValueError("expected a new /Game subfolder")
    if ue.EditorAssetLibrary.does_directory_exist(destination):
        raise ValueError("destination already exists")
    pipeline=ue.InterchangeGenericAssetsPipeline()
    pipeline.get_editor_property("mesh_pipeline").set_editor_property("build_nanite",False)
    shared=pipeline.get_editor_property("common_meshes_properties")
    shared.set_editor_property("recompute_normals",False)
    shared.set_editor_property("recompute_tangents",False)
    shared.set_editor_property("use_full_precision_u_vs",True)
    shared.set_editor_property("use_high_precision_tangent_basis",True)
    stack=ue.InterchangePipelineStackOverride()
    stack.set_editor_property("override_pipelines",[ue.SoftObjectPath(pipeline.get_path_name())])
    task=ue.AssetImportTask()
    task.filename=str(source)
    task.destination_path=destination
    task.options=stack
    task.automated=True
    task.replace_existing=False
    task.save=save
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    meshes=[obj for obj in task.get_objects() if isinstance(obj,ue.StaticMesh)]
    if len(meshes)!=1 or meshes[0].get_num_triangles(0)<1:
        raise RuntimeError("expected one nonempty static mesh, inspect the import log")
    return meshes[0]
