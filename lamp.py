"""Create a small, articulated inspection lamp and its mechanical checks."""
import argparse
import json
import math
from pathlib import Path

from parts import Assembly, X, Y, Z


def lamp():
    m=Assembly()
    m.material("slate","263747",.65,.34)
    m.material("rubber","17252c",.11,.57)
    m.material("alloy","acbac0",.72,.28)
    m.material("titanium","627887",.72,.33)
    m.material("enamel","e87a32",.36,.32)
    m.material("ivory","f1e8d2",.28,.36)
    m.material("reflector","186c76",.68,.24)
    m.material("led","d4fcff",.12,.23,[.30,.80,.82])
    m.group("Base")
    m.block("Sole","rubber",[0,0,.48],[18,20,.96],.22,3.1)
    m.block("Body","slate",[0,0,1.47],[18.8,20.8,1.74],.34,3.3)
    m.block("Trim","titanium",[0,0,1.32],[18.94,20.94,.19],.04,3.4)
    for i in range(4):
        x,y=(1 if i&1 else -1)*6.9,(1 if i&2 else -1)*8.1
        m.barrel("Screw"+str(i),"alloy",[x,y,2.2],[x,y,2.45],.55,.045,6)
        m.barrel("CUT_Slot"+str(i),"rubber",[x,y,2.34],[x,y,2.8],.245,0,6)
    m.barrel("Seat","titanium",2.2*Z,3.1*Z,8,.14,64)
    m.barrel("Pivot","alloy",2.8*Z,5.46*Z,3,.1,48)

    m.group("Yoke",[0,0,4],"Base")
    m.barrel("Bearing","slate",3.19*Z,4.53*Z,7.96,.17,64)
    m.barrel("Stripe","enamel",3.54*Z,3.98*Z,8.04,.045,64,7.55)
    m.block("Bridge","titanium",[0,0,5.17],[6.4,17.5,1.74],.24,1.22)
    m.barrel("CUT_Socket","rubber",2*Z,5.68*Z,3.08,0,48)
    for sign,tag in [(-1,"A"),(1,"B")]:
        m.use("Yoke")
        xz=[(-3.8,4.65),(3.8,4.65),(2.48,12.5),(2.55,18.3),(1.5,20.46),
            (-1.65,20.46),(-2.55,18.3),(-2.51,11.5)]
        m.panel("Fork"+tag,"slate",[[x,7.25*sign,z] for x,z in xz],1.4*sign*Y,.16)
        m.barrel("Boss"+tag,"titanium",[0,7.8*sign,18],[0,9*sign,18],2.91,.15,36)
        m.barrel("CUT_Hole"+tag,"rubber",[0,6*sign,18],[0,10*sign,18],1.52,0,32)
        profile=[(-1.5,7),(1.31,7),(.93,13.3),(-1.07,13.3)]
        m.panel("Inset"+tag,"titanium",[[x,8.3*sign,z] for x,z in profile],.55*sign*Y,.09)
        for j in range(3):
            m.block("Mark"+tag+str(j),"enamel",[0,8.84*sign,8.3+j*.85],[1.45,.19,.37],.0307,.08)

    m.group("Head",[0,0,18],"Yoke")
    hub=18*Z
    def ring(name,color,start,end,r,bore=0,edge=.075):
        m.barrel(name,color,hub+start*X,hub+end*X,r,edge,56,bore)
    ring("Barrel","enamel",-5.7,5.74,6.42)
    ring("Gasket","rubber",-6.1,-5.44,6.52)
    ring("Back","slate",-7.8,-5.87,5.92)
    for j in range(5):
        ring("Fin"+str(j),"titanium",-7.73+j*.34,-7.57+j*.34,6.29,5.66,.0639)
    for j in range(7):
        m.block("CUT_Louvre"+str(j),"rubber",[-7.86,0,15+j],[1.6,6.5,.55],.08,.19)
    for start,length in [(3.36,.82),(4.52,.27)]:
        m.block("PAINT_Band"+str(int(start*100)),"ivory",[start,0,18],[length,14,14])
    ring("Lip","slate",5.53,7.25,6.64,5.79)
    ring("Trim","alloy",6.38,6.63,6.74,6.34)
    ring("Dish","titanium",5.57,6.16,5.96)
    ring("Reflector","reflector",6.05,6.55,5.57)
    for i in range(19):
        count=6 if i<7 else 12
        angle=math.tau*i/count
        r=0 if i==0 else 2.2 if i<7 else 4.33
        center=hub+r*(math.cos(angle)*Y+math.sin(angle)*Z)
        m.barrel("Cone"+str(i),"alloy",center+6.45*X,center+6.79*X,.95,.08,20)
        m.barrel("Lens"+str(i),"led",center+6.7*X,center+6.93*X,.73,.08,20)
    for s,tag in [(1,"A"),(-1,"B")]:
        def side(name,color,a,b,r,n=32):
            m.barrel(name+tag,color,hub+s*a*Y,hub+s*b*Y,r,.08,n)
        side("Pad","slate",5.31,7.1,2.95)
        side("Pin","alloy",6.32,9.74,1.44)
        side("Knob","enamel",9.12,9.88,2.3)
        side("Crown","slate",9.77,10.14,1.62)
        side("Bolt","alloy",10,10.47,.95,6)
    m.tube("Handle","slate",[[-4.4,0,24],[-4.4,0,26.7],[1.9,0,26.7],[1.9,0,24]],.54,1.05)
    m.barrel("Grip","rubber",[-3.2,0,26.7],[.7,0,26.7],.76,.1,20)
    checks=dict(
        anchor="Base",
        links=[["Base","Yoke",.35,1.2],["Yoke","Head",.35,1.2]],
        limits=dict(Yoke=dict(type="hinge",axis=[0,0,1],range=[-75,75]),
                    Head=dict(type="hinge",axis=[0,1,0],range=[-36,34])),
        poses={name:dict(Yoke=dict(angle=yaw),Head=dict(axis=[0,1,0],angle=tilt))
               for name,yaw,tilt in [("Survey",48,-32),("Focus",-34,26),("Stow",75,0)]})
    return m,checks


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    out=p.parse_args().folder
    out.mkdir(parents=True)
    model,checks=lamp()
    (out/"lamp.json").write_text(json.dumps(model.definition(),indent=2),encoding="utf-8")
    (out/"checks.json").write_text(json.dumps(checks,indent=2),encoding="utf-8")
