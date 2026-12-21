"""Build a Level Sequence for an imported ue_rig.RigidSet in Unreal Editor."""


def make_sequence(rig,pose,folder,name,fps=None):
    """One constant transform key per checked sample. Never overwrite or save packages."""
    import unreal as ue
    if fps is None:
        fps=rig.data.get("fps",24)
    if not (type(fps) is int and 1<=fps<=120):
        raise ValueError("expected 1 to 120 frames per second")
    if not folder.startswith("/Game/") or not all(
            s and s.replace("_","").isalnum() for s in [name,*folder.split("/")[2:]]):
        raise ValueError("invalid sequence path")
    if ue.EditorAssetLibrary.does_asset_exist(folder+"/"+name):
        raise ValueError("sequence already exists")
    frames=rig.data["poses"][pose]
    tools=ue.AssetToolsHelpers.get_asset_tools()
    seq=tools.create_asset(name,folder,ue.LevelSequence,ue.LevelSequenceFactoryNew())
    if not seq:
        raise RuntimeError("cannot create Level Sequence")
    seq.set_display_rate(ue.FrameRate(numerator=fps,denominator=1))
    seq.set_playback_start(0)
    seq.set_playback_end(len(frames))
    for i,actor in enumerate(rig.actors):
        binding=seq.add_possessable(actor)
        track=binding.add_track(ue.MovieScene3DTransformTrack)
        section=track.add_section()
        section.set_range(0,len(frames))
        channels=section.get_channels_by_type(ue.MovieSceneScriptingDoubleChannel)
        if len(channels)<9:
            raise RuntimeError("expected nine transform channels")
        for k,frame in enumerate(frames):
            row=frame[i]
            r=ue.Quat(*row[3:]).rotator()
            values=[*row[:3],r.roll,r.pitch,r.yaw,1,1,1]
            for channel,value in zip(channels,values):
                channel.add_key(ue.FrameNumber(k),value,interpolation=ue.MovieSceneKeyInterpolation.CONSTANT)
    return seq
