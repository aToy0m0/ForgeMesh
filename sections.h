#pragma once

// A ribbon of matched polygon sections. Input is in the same centimeter space
// as the original loft. Winding is derived from signed volume, so reflecting
// an entire part does not invert its shading.
namespace sections {
using Face = array<unsigned,3>;
inline double dot(V a,V b){return double(a.x)*b.x+double(a.y)*b.y+double(a.z)*b.z;}
inline void cap(const vector<V>& v,vector<Face>& faces,unsigned first,unsigned count,bool back){
    vector<unsigned> loop;
    V normal{};
    V origin=v[first];
    for(unsigned i=0;i<count;i++){
        loop.push_back(first+i);
        normal=normal+(v[first+i]-origin).cross(v[first+(i+1)%count]-origin);
    }
    normal=normal.unit();
    auto turn=[&](unsigned a,unsigned b,unsigned c){
        return dot((v[b]-v[a]).cross(v[c]-v[a]),normal);
    };
    while(loop.size()>2){
        size_t n=loop.size(),choice=n;
        double best=0;
        for(size_t i=0;i<n;i++){
            unsigned a=loop[(i+n-1)%n],b=loop[i],c=loop[(i+1)%n];
            double area=turn(a,b,c);
            if(area<=best)continue;
            bool ear=true;
            for(auto p:loop){
                if(p==a||p==b||p==c)continue;
                if(turn(a,b,p)>=-1e-14&&turn(b,c,p)>=-1e-14&&turn(c,a,p)>=-1e-14){
                    ear=false;break;
                }
            }
            if(ear){choice=i;best=area;}
        }
        require(choice<n,"non-simple or degenerate cap");
        unsigned a=loop[(choice+n-1)%n],b=loop[choice],c=loop[(choice+1)%n];
        if(back)swap(a,c);
        faces.push_back({a,b,c});
        loop.erase(loop.begin()+choice);
    }
}

inline void emit(const J& p,Mesh& m,size_t& budget,const vector<V>& points,const vector<Face>& faces){
    V origin=points[0];
    double volume=0;
    for(auto [a,b,c]:faces)
        volume+=dot(points[a]-origin,(points[b]-origin).cross(points[c]-origin));
    require(abs(volume)>1e-16,"zero volume");
    float crease=p.HasMember("crease")?num(p["crease"],0,180):38.f;
    double threshold=cos(crease*pi/180);
    struct Corner { V normal;unsigned index; };
    vector<vector<Corner>> clusters(points.size());
    for(auto f:faces){
        if(volume<0)swap(f[1],f[2]);
        V normal=(points[f[1]]-points[f[0]]).cross(points[f[2]]-points[f[0]]).unit();
        for(auto i:f){
            auto& list=clusters[i];
            auto it=find_if(list.begin(),list.end(),[&](const Corner& c){
                return dot(c.normal,normal)>=threshold-1e-6;
            });
            if(it==list.end()){
                require(budget>0,"vertex budget exceeded");budget--;
                list.push_back({normal,unsigned(m.pos.size())});
                m.vertex(points[i]);it=list.end()-1;
            }
            unsigned index=it->index;
            m.norm[index]=m.norm[index]+normal;
            m.idx.push_back(index);
        }
    }
}

inline Bounds build(const J& p,Mesh& m,size_t& budget){
    keys(p,{"id","material","sections","loop","crease","group"});
    auto& rings=field(p,"sections");
    if(p.HasMember("loop"))require(p["loop"].IsBool(),"expected boolean loop");
    bool loop=p.HasMember("loop")&&p["loop"].GetBool();
    require(rings.IsArray()&&rings.Size()>=(loop?3u:2u)&&rings[0].IsArray(),"invalid sections");
    unsigned n=rings[0].Size(),rows=rings.Size();
    require(n>=3&&n<=512&&size_t(n)*rows<=budget,"invalid section width or vertex budget");
    vector<V> points;
    Bounds box;
    for(auto& ring:rings.GetArray()){
        require(ring.IsArray()&&ring.Size()==n,"section widths differ");
        for(auto& pt:ring.GetArray()){
            auto v=vec(pt);
            V q=V{v.x,v.z,-v.y}*.01f;
            points.push_back(q);box.add(q);
        }
    }
    vector<Face> faces;
    for(unsigned r=0;r<(loop?rows:rows-1);r++){
        unsigned next=(r+1)%rows;
        for(unsigned i=0;i<n;i++){
            unsigned j=(i+1)%n,a=r*n+i,b=r*n+j,c=next*n+j,d=next*n+i;
            faces.push_back({a,b,c});faces.push_back({a,c,d});
        }
    }
    if(!loop){
        cap(points,faces,0,n,true);
        cap(points,faces,n*(rows-1),n,false);
    }
    emit(p,m,budget,points,faces);
    return box;
}
}
