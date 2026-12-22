#pragma once
// A piecewise planar sheet closed by a translated copy and walls along its outer rim.
// Its projection along the backing direction must be a single, non-overlapping disk.
namespace folded {
using sections::Face;
using sections::dot;
using Edge=pair<unsigned,unsigned>;

inline void checkRim(const vector<V>& p,const map<unsigned,unsigned>& rim,V axis){
    require(rim.size()>=3,"missing outer rim");
    auto start=rim.begin()->first;
    unsigned i=start;
    for(size_t j=0;j<rim.size();j++){
        require(rim.count(i)&&(!j||i!=start),"expected one closed boundary");
        i=rim.at(i);
    }
    require(i==start,"open boundary");
    auto side=[&](V a,V b,V c){return dot((b-a).cross(c-a),axis);};
    auto between=[&](V a,V b,V c){
        V u=(c-a).cross(axis),v=(c-b).cross(axis);
        return dot(u,v)<=1e-14;
    };
    for(auto [a,b]:rim){
        unsigned c=rim.at(b);
        if(abs(side(p[a],p[b],p[c]))<1e-12)
            require(!between(p[a],p[b],p[c])&&!between(p[b],p[c],p[a]),"folded rim doubles back");
        for(auto [j,k]:rim){
            if(j<=a||j==b||k==a)continue;
            double x=side(p[a],p[b],p[j]),y=side(p[a],p[b],p[k]);
            double s=side(p[j],p[k],p[a]),t=side(p[j],p[k],p[b]);
            bool touch=(abs(x)<1e-12&&between(p[a],p[b],p[j]))||
                       (abs(y)<1e-12&&between(p[a],p[b],p[k]))||
                       (abs(s)<1e-12&&between(p[j],p[k],p[a]))||
                       (abs(t)<1e-12&&between(p[j],p[k],p[b]));
            require(!touch&&!(x*y<0&&s*t<0),"self-intersecting folded rim");
        }
    }
}

// Validate the open surface once, before either preview or solid construction.
struct Sheet {
    vector<V> vertices;
    vector<Face> triangles;
    map<unsigned,unsigned> rim;
    V delta;
};
inline Sheet surface(const J& p,size_t budget){
    keys(p,{"id","group","material","points","facets","back","crease"});
    auto& points=field(p,"points");
    auto& cells=field(p,"facets");
    require(points.IsArray()&&points.Size()>=3&&points.Size()<=1024&&
            2*points.Size()<=budget,"invalid folded plate point count");
    unsigned n=points.Size();
    require(cells.IsArray()&&cells.Size()&&cells.Size()<=2*n,"invalid facet count");
    auto convert=[](V a){return V{a.x,a.z,-a.y}*.01f;};
    V delta=convert(vec(field(p,"back"))),axis=delta.unit();
    vector<V> v;
    for(auto& pt:points.GetArray())v.push_back(convert(vec(pt)));
    vector<Face> faces;
    set<Edge> seen;
    set<unsigned> used;
    double sign=0;
    for(auto& cell:cells.GetArray()){
        require(cell.IsArray()&&cell.Size()>=3&&cell.Size()<=128,"invalid facet width");
        vector<unsigned> ids;
        vector<V> local;
        for(auto& ref:cell.GetArray()){
            require(ref.IsUint()&&ref.GetUint()<n,"invalid facet index");
            unsigned id=ref.GetUint();
            require(find(ids.begin(),ids.end(),id)==ids.end(),"duplicate facet vertex");
            used.insert(id);ids.push_back(id);local.push_back(v[id]);
        }
        vector<Face> pieces;
        sections::cap(local,pieces,0,unsigned(ids.size()),false);
        auto first=pieces.front();
        V origin=local[first[0]];
        V normal=(local[first[1]]-origin).cross(local[first[2]]-origin).unit();
        for(auto x:local)
            require(abs(dot(normal,x-origin))<=1e-5,"non-planar facet: split at a fold");
        for(auto [a,b,c]:pieces){
            double area=dot((local[b]-local[a]).cross(local[c]-local[a]),axis);
            if(!sign)sign=area>0?1:-1;
            require(sign*area>1e-12,"facet reverses or collapses along backing direction");
            Face tri={ids[a],ids[b],ids[c]};
            for(int k=0;k<3;k++)
                require(seen.emplace(tri[k],tri[(k+1)%3]).second,"duplicate directed edge");
            faces.push_back(tri);
        }
        require(faces.size()<=2*n,"too many triangles in folded plate");
    }
    require(used.size()==n,"unused folded plate point");
    map<unsigned,unsigned> rim;
    for(auto [a,b]:seen)if(!seen.count({b,a})){
        require(rim.emplace(a,b).second,"branching boundary");
    }
    require(2*n==2+seen.size()/3+rim.size(),"expected one sheet without holes");
    checkRim(v,rim,axis);
    return {move(v),move(faces),move(rim),delta};
}

inline Bounds build(const J& p,Mesh& mesh,size_t& budget){
    auto [v,front,rim,delta]=surface(p,budget);
    unsigned n=unsigned(v.size());
    for(unsigned i=0;i<n;i++)v.push_back(v[i]+delta);
    Bounds box;
    for(auto point:v)box.add(point);
    vector<Face> faces;
    for(auto tri:front){
        faces.push_back(tri);
        faces.push_back({tri[2]+n,tri[1]+n,tri[0]+n});
    }
    for(auto [a,b]:rim){
        faces.push_back({b,a,a+n});faces.push_back({b,a+n,b+n});
    }
    sections::emit(p,mesh,budget,v,faces);
    return box;
}

// Inspect the source polygons only. A triangulation diagonal is not a crease.
inline J measure(const J& p,Doc::AllocatorType& a){
    vector<V> v,normals;
    for(auto& pt:p["points"].GetArray())v.push_back(vec(pt));
    V back=vec(p["back"]);
    J report(rapidjson::kObjectType),panels(rapidjson::kArrayType),edges(rapidjson::kArrayType);
    map<Edge,unsigned> owner;
    for(auto& cell:p["facets"].GetArray()){
        V origin=v[cell[0].GetUint()],sum{};
        vector<Edge> rim;
        for(unsigned i=0;i<cell.Size();i++){
            unsigned u=cell[i].GetUint(),w=cell[(i+1)%cell.Size()].GetUint();
            sum=sum+(v[u]-origin).cross(v[w]-origin);
            rim.emplace_back(u,w);
        }
        // Orient each loop away from the back, including in reflected frames.
        bool flip=dot(sum,back)>0;
        V normal=sum.unit()*(flip?-1.f:1.f);
        for(auto [u,w]:rim)owner[flip?Edge{w,u}:Edge{u,w}]=unsigned(normals.size());
        normals.push_back(normal);
        J row(rapidjson::kObjectType);
        row.AddMember("normal",triple(normal,a),a)
           .AddMember("area_cm2",sqrt(dot(sum,sum))*.5,a)
           .AddMember("perpendicular_cm",abs(dot(normal,back)),a);
        panels.PushBack(row,a);
    }
    for(auto [edge,first]:owner){
        auto [u,w]=edge;
        auto other=owner.find({w,u});
        if(other!=owner.end()&&first>other->second)continue;
        J row(rapidjson::kObjectType),pairIds(rapidjson::kArrayType),faces(rapidjson::kArrayType);
        V line=v[w]-v[u];
        pairIds.PushBack(u,a).PushBack(w,a);
        faces.PushBack(first,a);
        const char* kind="rim";
        if(other!=owner.end()){
            unsigned second=other->second;
            faces.PushBack(second,a);
            V x=normals[first],y=normals[second];
            double angle=atan2(dot(x.cross(y),line.unit()),dot(x,y))*180/acos(-1.);
            if(abs(angle)<1e-4)angle=0.;
            kind=angle>0?"ridge":angle<0?"valley":"flat";
            row.AddMember("angle_deg",angle,a);
        }
        row.AddMember("kind",J(kind,a),a).AddMember("vertices",pairIds,a)
           .AddMember("facets",faces,a).AddMember("length_cm",sqrt(dot(line,line)),a);
        edges.PushBack(row,a);
    }
    report.AddMember("facets",panels,a).AddMember("edges",edges,a);
    return report;
}
}
