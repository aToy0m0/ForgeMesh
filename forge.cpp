#include <rapidjson/document.h>
#include <rapidjson/writer.h>
#include <rapidjson/stringbuffer.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <filesystem>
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
    struct Component {string label;unsigned start,count;};
    vector<Component> solids;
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
    keys(p,{"id","material","at","rotate","segments","power","rings","group"});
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
#include "folded.h"
#include "sketch.h"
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
    void add(Mesh& m,unsigned material,unsigned meshId){
        for(auto& n:m.norm)n=n.unit();
        J attr(rapidjson::kObjectType),prim(rapidjson::kObjectType);
        attr.AddMember("POSITION",append(m.pos,&m.bounds),a);
        attr.AddMember("NORMAL",append(m.norm),a);
        prim.AddMember("attributes",attr,a).AddMember("indices",append(m.idx),a).AddMember("material",material,a);
        if(!m.solids.empty()){
            J extras(rapidjson::kObjectType),parts(rapidjson::kArrayType);
            for(auto& c:m.solids){
                J row(rapidjson::kArrayType);
                row.PushBack(J(c.label.c_str(),a),a).PushBack(c.start,a).PushBack(c.count,a);
                parts.PushBack(row,a);
            }
            extras.AddMember("solids",parts,a);
            prim.AddMember("extras",extras,a);
        }
        d["meshes"][meshId]["primitives"].PushBack(prim,a);
    }
    void node(const string& name,int parent,V translation){
        auto& nodes=d["nodes"];
        unsigned index=nodes.Size();
        J n(rapidjson::kObjectType);
        n.AddMember("name",J(name.c_str(),a),a).AddMember("translation",triple(translation,a),a);
        nodes.PushBack(n,a);
        if(parent<0)d["scenes"][0]["nodes"].PushBack(index,a);
        else{
            J& p=nodes[unsigned(parent)];
            if(!p.HasMember("children"))p.AddMember("children",J(rapidjson::kArrayType),a);
            p["children"].PushBack(index,a);
        }
    }
    unsigned newMesh(unsigned nodeIndex,const string& name){
        J m(rapidjson::kObjectType);
        m.AddMember("name",J(name.c_str(),a),a).AddMember("primitives",J(rapidjson::kArrayType),a);
        unsigned index=d["meshes"].Size();
        d["meshes"].PushBack(m,a);
        d["nodes"][nodeIndex].AddMember("mesh",index,a);
        return index;
    }
    void save(const filesystem::path& path){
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
int wmain(int argc,wchar_t** argv){
    Doc result(rapidjson::kObjectType);
    auto& a=result.GetAllocator();
    string current;
    try{
        bool measure=argc>=3&&wstring(argv[argc-1])==L"--measure-folds";
        bool preview=argc==3&&wstring(argv[2])==L"--sketch";
        int paths=argc-1-int(measure)-int(preview);
        require(paths==1||paths==2,"usage: forge input.json [output.glb] [--measure-folds] | forge drawing.json --sketch");
        ifstream in(filesystem::path(argv[1]),ios::binary|ios::ate);
        require(in.good()&&in.tellg()<=64000000,"cannot open input or exceeds 64 MB");
        in.seekg(0);
        string src((istreambuf_iterator<char>(in)),{});Doc j;
        require(src.find('\0')==string::npos,"NUL in input");
        j.Parse<rapidjson::kParseValidateEncodingFlag>(src.c_str());
        require(!j.HasParseError(),"invalid JSON at byte "+to_string(j.GetErrorOffset()));
        keys(j,{"materials","parts","groups","views","tolerance_px"});
        require(j.HasMember("parts")&&j["parts"].IsArray()&&!j["parts"].Empty(),"expected nonempty parts");
        sketch::Drawing drawing(j,preview);
        auto& parts=j["parts"];
        if(preview){
            J drawings=sketch::preview(parts,drawing,current,a);
            result.AddMember("ok",true,a).AddMember("sketch",drawings,a);
            cout<<dump(result)<<endl;
            return 0;
        }
        auto& mats=field(j,"materials");
        require(mats.IsArray(),"expected materials array");
        Glb glb;
        map<string,unsigned> groups;
        vector<V> origins;
        vector<string> names;
        if(j.HasMember("groups")){
            auto& g=j["groups"];
            require(g.IsArray()&&!g.Empty(),"expected ordered groups");
            glb.d["nodes"].Clear();glb.d["meshes"].Clear();glb.d["scenes"][0]["nodes"].Clear();
            for(auto& item:g.GetArray()){
                keys(item,{"name","pivot","parent"});
                current=nameOf(field(item,"name"));
                int parent=-1;
                if(item.HasMember("parent")){
                    string key=nameOf(item["parent"]);
                    require(groups.count(key),"declare parent first");
                    parent=int(groups.at(key));
                }
                require(groups.emplace(current,unsigned(origins.size())).second,"duplicate group");
                V pivot=vec(field(item,"pivot"));
                V origin=V{pivot.x,pivot.z,-pivot.y}*.01f;
                glb.node(current,parent,parent<0?origin:origin-origins[parent]);
                origins.push_back(origin);names.push_back(current);
            }
        }else{
            origins.push_back({});names.push_back("Model");
        }
        vector<map<string,Mesh>> meshes(origins.size());
        set<string> materials;
        for(auto& mat:mats.GetArray()){
            keys(mat,{"name","pbrMetallicRoughness","emissiveFactor","doubleSided"});
            current=nameOf(field(mat,"name"));
            require(materials.insert(current).second,"duplicate material");
            if(mat.HasMember("emissiveFactor")){
                vec(mat["emissiveFactor"]);
                for(auto& c:mat["emissiveFactor"].GetArray())num(c,0,1);
            }
            if(mat.HasMember("doubleSided"))require(mat["doubleSided"].IsBool(),"invalid doubleSided");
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
            require(materials.count(mat),"unknown material "+mat);
            unsigned group=0;
            if(!groups.empty()||p.HasMember("group")){
                string key=nameOf(field(p,"group"));
                require(groups.count(key),"unknown group "+key);
                group=groups.at(key);
            }
            Mesh& mesh=meshes[group][mat];
            auto before=mesh.idx.size();
            Bounds b;
            if(p.HasMember("traces"))sketch::resolve(p,drawing.views,drawing.limit,current,j.GetAllocator());
            if(p.HasMember("facets"))b=folded::build(p,mesh,budget);
            else if(p.HasMember("sections"))b=sections::build(p,mesh,budget);
            else b=loft(p,mesh,budget);
            unsigned t=unsigned((mesh.idx.size()-before)/3);tris+=t;
            if(!groups.empty())mesh.solids.push_back({current,unsigned(before/3),t});
            J s(rapidjson::kObjectType);
            s.AddMember("id",J(current.c_str(),a),a).AddMember("triangles",t,a);
            if(!groups.empty())s.AddMember("first_triangle",unsigned(before/3),a);
            s.AddMember("size_cm",triple({100*(b.high.x-b.low.x),100*(b.high.z-b.low.z),100*(b.high.y-b.low.y)},a),a);
            if(measure&&p.HasMember("facets"))s.AddMember("fold",folded::measure(p,a),a);
            stats.PushBack(s,a);
        }
        current="export";
        map<string,unsigned> indices;
        for(auto& mat:mats.GetArray()){
            string name=nameOf(mat["name"]);
            if(groups.empty()&&!meshes[0].count(name))continue;
            indices[name]=glb.d["materials"].Size();
            glb.d["materials"].PushBack(J(mat,glb.a),glb.a);
        }
        for(unsigned i=0;i<meshes.size();i++){
            if(meshes[i].empty())continue;
            unsigned meshId=groups.empty()?0:glb.newMesh(i,names[i]);
            for(auto& [name,mesh]:meshes[i]){
                mesh.bounds={};
                for(auto& point:mesh.pos){
                    point=point-origins[i];
                    mesh.bounds.add(point);
                }
                glb.add(mesh,indices.at(name),meshId);
            }
        }
        if(paths==2){
            wstring out=argv[2];
            require(out.ends_with(L".glb")&&!wstring(argv[1]).ends_with(L".glb"),"expected .json input and .glb output");
            glb.save(argv[2]);
        }
        result.AddMember("ok",true,a).AddMember("triangles",tris,a).AddMember("parts",stats,a);
        cout<<dump(result)<<endl;
    }catch(const exception& e){
        result.AddMember("ok",false,a).AddMember("where",J(current.c_str(),a),a).AddMember("error",J(e.what(),a),a);
        cout<<dump(result)<<endl;return 1;
    }
}
