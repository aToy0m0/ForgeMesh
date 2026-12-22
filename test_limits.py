"""Out-of-range dimensions fail loudly with names, and build errors carry `where`."""
import json
import math
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from assemble import build
from parts import Assembly

FORGE=Path(__file__).with_name("forge.exe")
MAX=re.compile(r"maximum (\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)")


def fresh():
    a=Assembly()
    a.material("paint","577082")
    a.group("g")
    return a


def recipe():
    a=fresh()
    a.block("plate","paint",[0,0,0],[6,4,2])
    return a.definition()


def forge_error(path):
    out=Path(path).with_suffix(".glb")
    proc=subprocess.run([FORGE,path,out],capture_output=True)
    assert proc.returncode
    return json.loads(proc.stdout)


def c1_where_in_build_errors():
    """1: build errors carry the forge.exe `where` and error, and leave no output."""
    def bad_part(d): d["parts"][0]["sections"]=[[[0,0,0]]]
    def bad_material(d): d["materials"].append(d["materials"][0])
    def bad_group(d): d["groups"].append(d["groups"][0])
    def bad_empty(d):
        d.pop("groups")
        d["parts"]=[]
        d["materials"]=[dict(name="m",color=[.5,.5,.5])]
    cases=[(bad_part,"g_plate"),(bad_material,"paint"),(bad_group,"g"),(bad_empty,"")]
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        for i,(mutate,where) in enumerate(cases):
            d=recipe()
            mutate(d)
            src=folder/("bad%d.json"%i)
            src.write_text(json.dumps(d),encoding="utf-8")
            engine=forge_error(src)
            assert engine["where"]==where and engine["error"],engine
            dest=folder/("out%d"%i)
            try:
                build(src,dest,preview=False)
                raise AssertionError("accepted a bad recipe")
            except ValueError as error:
                expected=where+": "+engine["error"] if where else engine["error"]
                assert str(error)==expected,(str(error),expected)
            assert not dest.exists()
        logs=[json.loads(p.read_text()) for p in (folder/"history").glob("*/log.json")]
        assert len(logs)==len(cases) and all(log["status"]=="error" for log in logs)


def c2_plate_bevel_message():
    """2: the 1 cm, 20 x 20 cm plate with bevel=3."""
    a=fresh()
    try:
        a.block("plate","paint",[0,0,0],[20,20,1],bevel=3)
        raise AssertionError("accepted an oversized bevel")
    except ValueError as error:
        message=str(error)
        assert "plate" in message and "bevel" in message and "0.45" in message,message


Z10=[0,0,10]
# (label, argument name, limit, call). Every call builds the part named "slab".
CASES=[
    ("block corner",   "corner",.48*4,
     lambda a,v: a.block("slab","paint",[0,0,0],[4,6,2],corner=v)),
    ("panel bevel by thickness","bevel",.45,
     lambda a,v: a.panel("slab","paint",[[0,0,0],[20,0,0],[20,20,0],[0,20,0]],[0,0,1],v)),
    ("panel bevel by outline","bevel",.85,
     lambda a,v: a.panel("slab","paint",[[0,0,0],[2,0,0],[2,2,0],[0,2,0]],[0,0,20],v)),
    ("block bevel by thickness","bevel",.45*1,
     lambda a,v: a.block("slab","paint",[0,0,0],[20,20,1],bevel=v)),
    ("block bevel by outline","bevel",.85*1.5,
     lambda a,v: a.block("slab","paint",[0,0,0],[3,8,20],bevel=v)),
    ("rod bevel by thickness","bevel",.45,
     lambda a,v: a.rod("slab","paint",[0,0,0],[0,0,1],4,6,bevel=v)),
    ("rod bevel by outline","bevel",.85*2,
     lambda a,v: a.rod("slab","paint",[0,0,0],Z10,4,6,bevel=v)),
    ("rod corner",     "corner",.48*4,
     lambda a,v: a.rod("slab","paint",[0,0,0],Z10,4,6,corner=v)),
    ("barrel plain, by length","edge",.4*2,
     lambda a,v: a.barrel("slab","paint",[0,0,0],[0,0,2],5,edge=v)),
    ("barrel plain, by wall","edge",.4*1,
     lambda a,v: a.barrel("slab","paint",[0,0,0],Z10,1,edge=v)),
    ("barrel bored, by length","edge",.4*2,
     lambda a,v: a.barrel("slab","paint",[0,0,0],[0,0,2],5,edge=v,bore=1)),
    ("barrel bored, by wall","edge",.4*.5,
     lambda a,v: a.barrel("slab","paint",[0,0,0],Z10,2,edge=v,bore=1.5)),
]


def exceed(call,limit):
    """Return the message of the ValueError raised for a value over the limit."""
    try:
        call(fresh(),limit*1.01+1e-9)
    except ValueError as error:
        return str(error)
    raise AssertionError("accepted a value above the maximum")


def c3_over_limit_fails_with_max():
    """3: every limited argument rejects values above the maximum, naming both."""
    for label,arg,limit,call in CASES:
        for value in (limit*1.01+1e-9,limit*10+1):
            try:
                call(fresh(),value)
                raise AssertionError(label+": accepted "+str(value))
            except ValueError as error:
                message=str(error)
                assert "slab" in message and arg in message,(label,message)
                found=MAX.search(message)
                assert found,(label,message)
                shown=float(found.group(1))
                assert limit*.99<=shown<=limit*(1+1e-9),(label,shown,limit)


def c4_stated_max_succeeds():
    """4: the stated maximum, anything below it, and 0 succeed."""
    for label,arg,limit,call in CASES:
        shown=float(MAX.search(exceed(call,limit)).group(1))
        for value in (shown,limit*.99,limit*.5,0):
            a=fresh()
            call(a,value)
            assert len(a.parts)==1,(label,value)


def c5_invalid_numbers():
    """5: negative, NaN and infinite values name the part and the argument."""
    for label,arg,limit,call in CASES:
        for value in (-1,-1e-9,math.nan,math.inf,-math.inf):
            try:
                call(fresh(),value)
                raise AssertionError(label+": accepted "+str(value))
            except ValueError as error:
                assert "slab" in str(error) and arg in str(error),(label,value,str(error))


# Limits written as the exact decimal value, where float arithmetic lands just below it.
EXACT=[
    ("barrel bored, by wall","edge",.04,
     lambda a,v: a.barrel("slab","paint",[0,0,0],[0,0,1],1,edge=v,bore=.9)),
    ("barrel by length, oblique","edge",.2,
     lambda a,v: a.barrel("slab","paint",[0,0,0],[.3,.4,0],5,edge=v)),
    ("barrel by length","edge",.28,
     lambda a,v: a.barrel("slab","paint",[0,0,0],[0,0,.7],5,edge=v)),
    ("block corner","corner",.144,
     lambda a,v: a.block("slab","paint",[0,0,0],[.3,1,2],corner=v)),
    ("block corner 2","corner",.336,
     lambda a,v: a.block("slab","paint",[0,0,0],[.7,1.3,2],corner=v)),
    ("panel bevel by thickness","bevel",.315,
     lambda a,v: a.panel("slab","paint",[[0,0,0],[20,0,0],[20,20,0],[0,20,0]],[0,0,.7],v)),
    ("block bevel by thickness","bevel",.315,
     lambda a,v: a.block("slab","paint",[0,0,0],[20,20,.7],bevel=v)),
    ("panel bevel by outline","bevel",.2975,
     lambda a,v: a.panel("slab","paint",[[0,0,0],[.7,0,0],[.7,.7,0],[0,.7,0]],[0,0,20],v)),
    ("block bevel by outline","bevel",.2975,
     lambda a,v: a.block("slab","paint",[0,0,0],[.7,2.3,20],bevel=v)),
    ("oblique rod bevel by thickness","bevel",.225,
     lambda a,v: a.rod("slab","paint",[0,0,0],[.3,.4,0],4,6,bevel=v)),
    ("oblique rod bevel by outline","bevel",.2975,
     lambda a,v: a.rod("slab","paint",[0,0,0],[3,4,5],.7,6,bevel=v)),
    ("oblique rod corner","corner",.336,
     lambda a,v: a.rod("slab","paint",[0,0,0],[3,4,5],.7,6,corner=v)),
]


def c6_exact_limit_is_accepted():
    """Float error must not reject the exact maximum; 1e-6 over it still fails."""
    for label,arg,limit,call in EXACT:
        a=fresh()
        call(a,limit)
        assert len(a.parts)==1,label
        try:
            call(fresh(),limit*(1+1e-6))
            raise AssertionError(label+": accepted a value above the maximum")
        except ValueError as error:
            shown=MAX.search(str(error))
            assert shown and float(shown.group(1))<=limit*(1+1e-12),(label,str(error))


def c7_degenerate_profile():
    """A non-positive width or height is a bad profile, not a negative maximum."""
    for size in ([0,4,2],[-2,4,2],[4,0,2],[4,-2,2],[0,0,2]):
        for options in (dict(corner=1),dict(bevel=.1),dict(corner=1,bevel=.1)):
            try:
                fresh().block("slab","paint",[0,0,0],size,**options)
                raise AssertionError("accepted %s %s"%(size,options))
            except ValueError as error:
                message=str(error)
                assert "slab" in message and "invalid profile dimensions" in message,(size,options,message)
                assert not re.search(r"maximum\s+-",message),message


# --- run
c1_where_in_build_errors()
c2_plate_bevel_message()
c3_over_limit_fails_with_max()
c4_stated_max_succeeds()
c5_invalid_numbers()
c6_exact_limit_is_accepted()
c7_degenerate_profile()
print("PASS")
