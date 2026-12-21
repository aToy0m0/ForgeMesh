#include <rapidjson/document.h>
#include <rapidjson/writer.h>
#include <rapidjson/stringbuffer.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <string>
#include <vector>
using namespace std;
using J=rapidjson::Value;
using Doc=rapidjson::Document;
string dump(const J& v){
    rapidjson::StringBuffer s;
    rapidjson::Writer<rapidjson::StringBuffer> w(s);
    v.Accept(w);
    return s.GetString();
}
void require(bool ok,string msg){ if(!ok) throw runtime_error(msg); }
void keys(const J& obj,set<string> valid){
    require(obj.IsObject(),"expected object");
    for(auto& m:obj.GetObject()){
        string k(m.name.GetString(),m.name.GetStringLength());
        require(valid.erase(k)==1,"unknown or duplicate field "+k);
    }
}
const J& field(const J& obj,const char* k){
    require(obj.HasMember(k),string("missing ")+k);
    return obj[k];
}
string nameOf(const J& v){
    require(v.IsString() && v.GetStringLength()>0 && v.GetStringLength()<=64,"invalid name");
    string s(v.GetString(),v.GetStringLength());
    require(s.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")==string::npos,"use ASCII letters, digits, underscore");
    return s;
}
float num(const J& j,float lo=-100000,float hi=100000){
    require(j.IsNumber() && j.GetDouble()>=lo && j.GetDouble()<=hi,"number out of range");
    return j.GetFloat();
}
struct V {
    float x,y,z;
    V operator+(V b)const{return {x+b.x,y+b.y,z+b.z};}
    V operator-(V b)const{return {x-b.x,y-b.y,z-b.z};}
    V operator*(float a)const{return {x*a,y*a,z*a};}
    V cross(V b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    V unit()const{
        float d=sqrt(x*x+y*y+z*z);
        require(isfinite(d)&&d>1e-12f,"degenerate triangle or normal");
        return *this*(1/d);
    }
};
V vec(const J& j){
    require(j.IsArray()&&j.Size()==3,"expected triple");
    return {num(j[0]),num(j[1]),num(j[2])};
}
J triple(V v,Doc::AllocatorType& a){
    J arr(rapidjson::kArrayType);
    arr.PushBack(v.x,a).PushBack(v.y,a).PushBack(v.z,a);
    return arr;
}
struct Bounds {
    V low{1e9,1e9,1e9},high{-1e9,-1e9,-1e9};
    void add(V p){
        low={min(low.x,p.x),min(low.y,p.y),min(low.z,p.z)};
        high={max(high.x,p.x),max(high.y,p.y),max(high.z,p.z)};
    }
};
struct Mesh {
    vector<V> pos,norm;
    vector<uint32_t> idx;
    Bounds bounds;
    void vertex(V p,V n={}){
        pos.push_back(p);norm.push_back(n);bounds.add(p);
    }
    void face(unsigned i,unsigned j,unsigned k){
        V n=(pos[j]-pos[i]).cross(pos[k]-pos[i]).unit();
        for(auto t:{i,j,k}){idx.push_back(t);norm[t]=norm[t]+n;}
    }
};
constexpr float pi=3.14159265359f;
void rotatePair(float& x,float& y,float deg){
    float r=deg*pi/180,c=cos(r),s=sin(r),a=x;
    x=a*c-y*s;y=a*s+y*c;
}
// Right-handed centimeter coordinates, Z up. Export meters, Y up.
Bounds loft(const J& p,Mesh& m,size_t& budget){
    keys(p,{"id","material","at","rotate","segments","power","rings"});
    V at=vec(field(p,"at")),rot=p.HasMember("rotate")?vec(p["rotate"]):V{};
    auto transform=[&](V v){
        rotatePair(v.y,v.z,rot.x);rotatePair(v.z,v.x,rot.y);rotatePair(v.x,v.y,rot.z);
        v=v+at;
        return V{v.x,v.z,-v.y}*.01f;
    };
    const J& rings=field(p,"rings");
    require(rings.IsArray()&&rings.Size()>=2,"need two or more rings");
    unsigned n=32;
    if(p.HasMember("segments")){
        require(p["segments"].IsUint(),"segments must be integer");
        n=p["segments"].GetUint();
    }
    require(n>=3&&n<=512,"segments outside 3..512");
    size_t count=size_t(n)*(rings.Size()+2ull)+2;
    require(count<=budget,"vertex budget exceeded");budget-=count;
    float power=p.HasMember("power")?num(p["power"],1,16):2;
    unsigned start=unsigned(m.pos.size());
    Bounds box;
    float last=-1e9f;
    for(auto& r:rings.GetArray()){
        require(r.IsArray()&&(r.Size()==3||r.Size()==5),"ring expects [z,rx,ry,dx?,dy?]");
        float z=num(r[0]),rx=num(r[1],.001f),ry=num(r[2],.001f);
        require(z>last,"ring heights must increase");last=z;
        float dx=r.Size()==5?num(r[3]):0,dy=r.Size()==5?num(r[4]):0;
        auto shape=[&](float x){return abs(x)<1e-6f?0.f:copysign(pow(abs(x),2.f/power),x);};
        for(unsigned i=0;i<n;i++){
            float t=2*pi*i/n;
            V q=transform({dx+rx*shape(cos(t)),dy+ry*shape(sin(t)),z});
            m.vertex(q);box.add(q);
        }
    }
    unsigned end=unsigned(m.pos.size())-n;
    for(unsigned row=start;row<end;row+=n)
        for(unsigned i=0;i<n;i++){
            unsigned a=row+i,b=row+(i+1)%n;
            m.face(a,b,b+n);m.face(a,b+n,a+n);
        }
    // Duplicate cap rims for a hard edge.
    for(unsigned row:{start,end}){
        unsigned c=unsigned(m.pos.size());
        V center{};
        for(unsigned i=0;i<n;i++)center=center+m.pos[row+i]*(1.f/n);
        m.vertex(center);
        for(unsigned i=0;i<n;i++)m.vertex(m.pos[row+i]);
        for(unsigned i=0;i<n;i++){
            unsigned a=c+1+i,b=c+1+(i+1)%n;
            if(row==start)swap(a,b);
            m.face(c,a,b);
        }
    }
    return box;
}
#include "sections.h"
struct Glb {
    Doc d;
    Doc::AllocatorType& a=d.GetAllocator();
    string bin;
    Glb(){
        d.Parse(R"({"asset":{"version":"2.0","generator":"ForgeMesh"},"scene":0,"scenes":[{"nodes":[0]}],"nodes":[{"mesh":0,"name":"Model"}],"meshes":[{"name":"Model","primitives":[]}],"materials":[],"accessors":[],"bufferViews":[],"buffers":[{}]})");
    }
    template<class T> unsigned append(const vector<T>& data,Bounds* bounds=nullptr){
        constexpr bool points=is_same_v<T,V>;
        unsigned id=d["accessors"].Size();
        J view(rapidjson::kObjectType),acc(rapidjson::kObjectType);
        view.AddMember("buffer",0,a).AddMember("byteOffset",unsigned(bin.size()),a).AddMember("byteLength",unsigned(data.size()*sizeof(T)),a);
        bin.append(reinterpret_cast<const char*>(data.data()),data.size()*sizeof(T));
        d["bufferViews"].PushBack(view,a);
        acc.AddMember("bufferView",id,a).AddMember("componentType",points?5126:5125,a).AddMember("count",unsigned(data.size()),a);
        acc.AddMember("type",J(points?"VEC3":"SCALAR",a),a);
        if(bounds)acc.AddMember("min",triple(bounds->low,a),a).AddMember("max",triple(bounds->high,a),a);
        d["accessors"].PushBack(acc,a);
        return id;
    }
    void add(Mesh& m,const J& mat){
        for(auto& n:m.norm)n=n.unit();
        J attr(rapidjson::kObjectType),prim(rapidjson::kObjectType);
        attr.AddMember("POSITION",append(m.pos,&m.bounds),a);
        attr.AddMember("NORMAL",append(m.norm),a);
        prim.AddMember("attributes",attr,a).AddMember("indices",append(m.idx),a).AddMember("material",d["materials"].Size(),a);
        d["meshes"][0]["primitives"].PushBack(prim,a);
        d["materials"].PushBack(J(mat,a),a);
    }
    void save(const char* path){
        static_assert(sizeof(V)==12);
        d["buffers"][0].AddMember("byteLength",unsigned(bin.size()),a);
        string json=dump(d);
        while(json.size()%4)json+=' ';
        ofstream out(path,ios::binary);
        out.exceptions(ios::failbit|ios::badbit);
        auto word=[&](uint32_t v){out.write(reinterpret_cast<char*>(&v),4);};
        word(0x46546c67);word(2);word(uint32_t(28+json.size()+bin.size()));
        word(unsigned(json.size()));word(0x4e4f534a);out<<json;
        word(unsigned(bin.size()));word(0x004e4942);out<<bin;
        out.close();
    }
};
int main(int argc,char** argv){
    Doc result(rapidjson::kObjectType);
    auto& a=result.GetAllocator();
    string current;
    try{
        require(argc==2||argc==3,"usage: forge input.json [output.glb]");
        ifstream in(argv[1],ios::binary|ios::ate);
        require(in.good()&&in.tellg()<=64000000,"cannot open input or exceeds 64 MB");
        in.seekg(0);
        string src((istreambuf_iterator<char>(in)),{});Doc j;
        require(src.find('\0')==string::npos,"NUL in input");
        j.Parse<rapidjson::kParseValidateEncodingFlag>(src.c_str());
        require(!j.HasParseError(),"invalid JSON at byte "+to_string(j.GetErrorOffset()));
        keys(j,{"materials","parts"});
        auto& mats=field(j,"materials");auto& parts=field(j,"parts");
        require(mats.IsArray()&&parts.IsArray()&&!parts.Empty(),"expected materials and nonempty parts arrays");
        map<string,Mesh> meshes;
        for(auto& mat:mats.GetArray()){
            keys(mat,{"name","pbrMetallicRoughness"});
            current=nameOf(field(mat,"name"));
            require(meshes.try_emplace(current).second,"duplicate material");
            auto& p=field(mat,"pbrMetallicRoughness");
            keys(p,{"baseColorFactor","metallicFactor","roughnessFactor"});
            auto& color=field(p,"baseColorFactor");
            require(color.IsArray()&&color.Size()==4,"expected RGBA");
            for(auto& c:color.GetArray())num(c,0,1);
            require(color[3].GetDouble()==1,"only opaque materials supported");
            num(field(p,"metallicFactor"),0,1);num(field(p,"roughnessFactor"),0,1);
        }
        set<string> ids;size_t budget=2000000;unsigned tris=0;
        J stats(rapidjson::kArrayType);
        for(auto& p:parts.GetArray()){
            current="part "+to_string(ids.size());
            require(p.IsObject(),"expected part object");
            current=nameOf(field(p,"id"));
            require(ids.insert(current).second,"duplicate id");
            string mat=nameOf(field(p,"material"));
            require(meshes.count(mat),"unknown material "+mat);
            Mesh& mesh=meshes.at(mat);
            auto before=mesh.idx.size();
            Bounds b=p.HasMember("sections")?sections::build(p,mesh,budget):loft(p,mesh,budget);
            unsigned t=unsigned((mesh.idx.size()-before)/3);tris+=t;
            J s(rapidjson::kObjectType);
            s.AddMember("id",J(current.c_str(),a),a).AddMember("triangles",t,a);
            s.AddMember("size_cm",triple({100*(b.high.x-b.low.x),100*(b.high.z-b.low.z),100*(b.high.y-b.low.y)},a),a);
            stats.PushBack(s,a);
        }
        current="export";Glb glb;
        for(auto& mat:mats.GetArray()){
            auto& mesh=meshes.at(nameOf(mat["name"]));
            if(!mesh.idx.empty())glb.add(mesh,mat);
        }
        if(argc==3){
            string out=argv[2];
            require(out.ends_with(".glb")&&!string(argv[1]).ends_with(".glb"),"expected .json input and .glb output");
            glb.save(argv[2]);
        }
        result.AddMember("ok",true,a).AddMember("triangles",tris,a).AddMember("parts",stats,a);
        cout<<dump(result)<<endl;
    }catch(const exception& e){
        result.AddMember("ok",false,a).AddMember("where",J(current.c_str(),a),a).AddMember("error",J(e.what(),a),a);
        cout<<dump(result)<<endl;return 1;
    }
}
