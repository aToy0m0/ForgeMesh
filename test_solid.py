from tempfile import TemporaryDirectory
from parts import *
from solid import Solids,load
from compare import world

a=Assembly()
a.material("a","aaaaaa")
a.material("b","222222")
a.group("plate")
a.block("seat","a",[0,0,0],[4,4,2])
a.barrel("CUT_socket","b",-Z*2,Z*2,.55,0,32)
a.group("wheel",[0,0,0],"plate")
a.barrel("spindle","b",-Z*2,Z*2,.50,0,32)
a.barrel("flange","a",Z*.9,Z*1.4,1,0,32)
with TemporaryDirectory() as tmp:
    path=Path(tmp)
    a.export(path/"source")
    m=Solids(path/"source.glb")
    assert len(m.overlaps())==1
    m.recess("wheel","plate")
    assert not m.overlaps()
    metrics=m.write(path/"out.glb")
    assert metrics["plate"]["components"]==1
    assert len(list(world(*load(path/"out.glb"))))==4
    doc,_=load(path/"out.glb")
    assert all("extras" not in p for mesh in doc["meshes"] for p in mesh["primitives"])
    m.write(path/"with_sources.glb",face_sources=True)
    tagged,tag_data=load(path/"with_sources.glb")
    labels=set()
    for i,v,idx,p,n in world(tagged,tag_data,True):
        first=0
        for label,offset,count in p["extras"]["forgeMeshFaceSources"]:
            assert offset==first and count>0
            labels.add(label)
            first+=count
        assert first*3==idx.size
        del p["extras"]
    assert "plate_CUT_socket" in labels and "wheel_spindle" in labels
    assert tagged==doc and tag_data==load(path/"out.glb")[1]
    strip=Assembly()
    strip.material("blue","114488")
    strip.material("white","eeeeee")
    strip.group("case")
    strip.block("face","blue",[0,0,0],[10,8,6])
    strip.block("inner","blue",[0,0,0],[2,2,2])
    strip.block("PAINT_stripe","white",[0,0,3],[3,20,2])
    strip.export(path/"stripe")
    masked=Solids(path/"stripe.glb")
    info=masked.write(path/"masked.glb",face_sources=True)["case"]
    assert np.isclose(info["volume_cm3"],480)
    assert info["components"]==1 and info["no_surviving_faces"]==["case_inner"]
    doc,data=load(path/"masked.glb")
    colors={p["material"]:v for i,v,idx,p,n in world(doc,data,True)}
    assert len(colors)==2 and np.isclose(colors[1][:,1].max(),.03)
    assert np.isclose(np.abs(colors[1][:,0]).max(),.015)
    assert {s[0] for p in doc["meshes"][0]["primitives"]
            for s in p["extras"]["forgeMeshFaceSources"]}=={"case_face","case_PAINT_stripe"}
    print("PASS")
