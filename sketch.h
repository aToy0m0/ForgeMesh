#pragma once
// Orthographic observations in drawing pixels. Solve in authored Z-up centimeters.
namespace sketch {
using A=Doc::AllocatorType;
using Point=array<double,3>;
using Row=array<double,4>;
struct View {
    int u,v,depth;  // signed one-based axes, depth is an unsigned world coordinate
    double x,y,scale;
};

inline double number(const J& j){
    require(j.IsNumber()&&abs(j.GetDouble())<=1e7,"invalid drawing coordinate");
    return j.GetDouble();
}
inline map<string,View> cameras(const J& views){
    keys(views,{"front","back","left","right","top","bottom"});
    require(views.MemberCount()>0,"no drawing views");
    map<string,View> table={{"front",{2,-3,1}},{"back",{-2,-3,1}},
        {"left",{-1,-3,2}},{"right",{1,-3,2}},{"top",{2,1,3}},{"bottom",{-2,1,3}}};
    map<string,View> result;
    for(auto& m:views.GetObject()){
        auto name=nameOf(m.name);
        View view=table.at(name);
        keys(m.value,{"origin","px_per_cm"});
        auto& origin=field(m.value,"origin");
        require(origin.IsArray()&&origin.Size()==2,"expected pixel origin");
        view.x=number(origin[0]);view.y=number(origin[1]);
        view.scale=number(field(m.value,"px_per_cm"));
        require(view.scale>=1e-4&&view.scale<=1e4,"invalid pixels per centimeter");
        result.emplace(name,view);
    }
    return result;
}

// Fold each measurement into an upper triangular least-squares system with
// Givens rotations. A parallel set of views must not silently supply depth.
struct Solve {
    array<Row,3> r{};
    void add(Row row){
        for(int i=0;i<3;i++){
            if(row[i]==0)continue;
            double d=hypot(r[i][i],row[i]),c=r[i][i]/d,s=row[i]/d;
            for(int j=i;j<4;j++){
                double x=r[i][j],y=row[j];
                r[i][j]=c*x+s*y;
                row[j]=c*y-s*x;
            }
        }
    }
    Point finish() const {
        Point p{};
        double scale=max({r[0][0],r[1][1],r[2][2]});
        for(int i=2;i>=0;i--){
            require(r[i][i]>scale*1e-7,"underdetermined vertex: supply a crossing view, plane or guide");
            double x=r[i][3];
            for(int j=i+1;j<3;j++)x-=r[i][j]*p[j];
            p[i]=x/r[i][i];
            require(isfinite(p[i])&&abs(p[i])<=100000,"vertex outside work space");
        }
        return p;
    }
};

struct Observation {
    View view;
    double x,y,dx=0,dy=0;
    void add(Solve& solve) const {
        auto row=[&](double a,double b){
            Row r{};
            r[abs(view.u)-1]=a*view.scale*(view.u>0?1:-1);
            r[abs(view.v)-1]=b*view.scale*(view.v>0?1:-1);
            r[3]=a*(x-view.x)+b*(y-view.y);
            solve.add(r);
        };
        double len=hypot(dx,dy);
        if(!len){row(1,0);row(0,1);}
        else row(-dy/len,dx/len);
    }
    double error(const Point& p) const {
        auto coord=[&](int axis){return p[abs(axis)-1]*view.scale*(axis>0?1:-1);};
        double u=coord(view.u)+view.x-x,v=coord(view.v)+view.y-y;
        double length2=dx*dx+dy*dy;
        double t=length2?clamp((u*dx+v*dy)/length2,0.,1.):0.;
        return hypot(u-t*dx,v-t*dy);
    }
};

inline Row plane(const J& indices,const vector<Point>& vertices){
    require(indices.IsArray()&&indices.Size()==3,"plane needs three earlier vertices");
    auto vertex=[&](unsigned i){
        auto& n=indices[i];
        require(n.IsUint()&&n.GetUint()<vertices.size(),"invalid plane anchor");
        return vertices[n.GetUint()];
    };
    Point a=vertex(0),b=vertex(1),c=vertex(2);
    for(int i=0;i<3;i++){b[i]-=a[i];c[i]-=a[i];}
    Row r={b[1]*c[2]-b[2]*c[1],b[2]*c[0]-b[0]*c[2],b[0]*c[1]-b[1]*c[0],0};
    double len=hypot(r[0],r[1],r[2]);
    require(len>1e-9,"collinear plane anchors");
    for(int i=0;i<3;i++){r[i]/=len;r[3]+=a[i]*r[i];}
    return r;
}

inline J vertex(const J& trace,const map<string,View>& views,double limit,vector<Point>& vertices,A& a){
    keys(trace,{"front","back","left","right","top","bottom","guide","plane"});
    Solve solve;
    map<string,Observation> rays;
    for(auto& m:trace.GetObject()){
        auto key=nameOf(m.name);
        if(key=="guide"||key=="plane")continue;
        require(views.count(key),"missing calibration for "+key);
        auto& t=m.value;
        require(t.IsArray()&&(t.Size()==2||t.Size()==4),"expected pixel point or segment");
        Observation o{views.at(key),number(t[0]),number(t[1])};
        if(t.Size()==4){
            o.dx=number(t[2])-o.x;o.dy=number(t[3])-o.y;
            require(hypot(o.dx,o.dy)>1e-6,"zero length segment");
        }
        o.add(solve);
        rays.emplace(key,o);
    }
    require(!rays.empty(),"missing vertex observations");
    bool guide=trace.HasMember("guide"),inPlane=trace.HasMember("plane");
    if(guide||inPlane){
        auto& o=rays.begin()->second;
        require(guide!=inPlane&&rays.size()==1&&!o.dx&&!o.dy,
                "use either guide or plane with one pixel point");
        if(guide){
            Row r{};
            r[o.view.depth-1]=1;
            r[3]=number(trace["guide"]);
            solve.add(r);
        }else solve.add(plane(trace["plane"],vertices));
    }
    auto p=solve.finish();
    J info(rapidjson::kObjectType),errors(rapidjson::kObjectType);
    for(auto& [key,o]:rays){
        double error=o.error(p);
        require(error<=limit+1.e-7,key+" reprojection error "+to_string(error)+" px exceeds tolerance");
        errors.AddMember(J(key.c_str(),a),J(error),a);
    }
    vertices.push_back(p);
    info.AddMember("source",J(guide?"guide":inPlane?"plane":"views",a),a)
        .AddMember("error_px",errors,a);
    return info;
}

// Recover the bounded loops in one unobstructed drawing. Each directed edge
// belongs to exactly one walk; the clockwise outer walk is not a face.
inline J regions(const J& traces,const J& edges,const J& layout,A& a){
    using Edge=pair<unsigned,unsigned>;
    struct Pixel {double x,y;};
    auto view=nameOf(layout);
    require(view!="guide"&&view!="plane","layout must be a view");
    unsigned n=traces.Size();
    require(edges.IsArray()&&edges.Size()>=n&&edges.Size()<=3*n-6,"invalid edge count");
    vector<Pixel> v;
    for(auto& vertex:traces.GetArray()){
        auto& q=field(vertex,view.c_str());
        require(q.IsArray()&&q.Size()==2,"layout needs a pixel point at every vertex");
        v.push_back({number(q[0]),number(q[1])});
    }
    vector<vector<unsigned>> adj(n);
    vector<Edge> lines;
    auto side=[&](unsigned i,unsigned j,unsigned k){
        Pixel p=v[i],q=v[j],r=v[k];
        return (q.x-p.x)*(r.y-p.y)-(q.y-p.y)*(r.x-p.x);
    };
    // Also catches coincident vertices, a T without a shared index, or
    // overlapping collinear segments. Split a line wherever another joins it.
    auto touches=[&](unsigned i,unsigned j,unsigned k){
        Pixel p=v[i],q=v[j],r=v[k];
        return abs(side(i,j,k))<=1e-8&&(r.x-p.x)*(r.x-q.x)+(r.y-p.y)*(r.y-q.y)<=1e-8;
    };
    for(auto& edge:edges.GetArray()){
        require(edge.IsArray()&&edge.Size()==2&&edge[0].IsUint()&&edge[1].IsUint(),"invalid edge");
        unsigned i=edge[0].GetUint(),j=edge[1].GetUint();
        require(i<n&&j<n&&i!=j&&hypot(v[i].x-v[j].x,v[i].y-v[j].y)>1e-6,"invalid edge endpoints");
        require(find(adj[i].begin(),adj[i].end(),j)==adj[i].end(),"duplicate edge");
        for(unsigned k=0;k<n;k++)if(k!=i&&k!=j&&touches(i,j,k))
            throw runtime_error("vertex "+to_string(k)+" on an unsplit edge");
        for(auto [u,w]:lines)
            if(side(i,j,u)*side(i,j,w)<0&&side(u,w,i)*side(u,w,j)<0)
                throw runtime_error("crossing edges in layout");
        adj[i].push_back(j);
        adj[j].push_back(i);
        lines.emplace_back(i,j);
    }

    map<Edge,unsigned> next;
    for(unsigned i=0;i<n;i++){
        auto& ring=adj[i];
        require(ring.size()>=2,"open end at vertex "+to_string(i));
        auto angle=[&](unsigned j){return atan2(v[j].y-v[i].y,v[j].x-v[i].x);};
        sort(ring.begin(),ring.end(),[&](unsigned u,unsigned w){return angle(u)<angle(w);});
        unsigned prev=ring.back();
        for(unsigned j:ring){
            next[{j,i}]=prev;
            prev=j;
        }
    }
    J faces(rapidjson::kArrayType);
    unsigned outside=0;
    for(auto [u,w]:lines)for(Edge start:{Edge{u,w},Edge{w,u}}){
        if(!next.count(start))continue;
        J loop(rapidjson::kArrayType);
        set<unsigned> used;
        Edge e=start;
        double area=0;
        do{
            require(used.insert(e.first).second,"face boundary revisits a vertex");
            loop.PushBack(e.first,a);
            area+=side(start.first,e.first,e.second);
            unsigned k=next.at(e);
            next.erase(e);
            e={e.second,k};
        }while(e!=start);
        require(abs(area)>1e-8,"zero area in drawing");
        if(area>0)faces.PushBack(loop,a);
        else outside++;
    }
    require(outside==1&&faces.Size()+n==lines.size()+1,"expected a single connected drawing");
    return faces;
}

// Replace observations with the exact point list consumed by folded::build.
// Preview and export deliberately share the solve and sheet checks.
inline J resolve(J& part,const map<string,View>& views,double limit,string& current,A& a){
    keys(part,{"id","group","material","traces","facets","layout","edges","back","crease"});
    if(part.HasMember("group"))nameOf(part["group"]);
    if(part.HasMember("material"))nameOf(part["material"]);
    if(part.HasMember("crease"))num(part["crease"],0,180);
    bool graph=part.HasMember("edges")||part.HasMember("layout");
    require(graph!=part.HasMember("facets"),"specify either facets or edges with layout");
    auto& traces=field(part,"traces");
    require(traces.IsArray()&&traces.Size()>=3&&traces.Size()<=1024,"invalid trace count");
    J rows(rapidjson::kArrayType),points(rapidjson::kArrayType);
    vector<Point> vertices;
    auto id=current;
    for(auto& item:traces.GetArray()){
        current=id+" vertex "+to_string(vertices.size());
        rows.PushBack(vertex(item,views,limit,vertices,a),a);
        J point(rapidjson::kArrayType);
        for(double n:vertices.back())point.PushBack(n,a);
        points.PushBack(point,a);
    }
    current=id;
    if(graph){
        J faces=regions(traces,field(part,"edges"),field(part,"layout"),a);
        part.RemoveMember("edges");
        part.RemoveMember("layout");
        part.AddMember("facets",faces,a);
    }
    part.RemoveMember("traces");
    part.AddMember("points",points,a);
    return rows;
}

struct Drawing {
    map<string,View> views;
    double limit=0;
    explicit Drawing(const J& root,bool required){
        if(required||root.HasMember("views")||root.HasMember("tolerance_px")){
            views=cameras(field(root,"views"));
            limit=number(field(root,"tolerance_px"));
            require(limit>=0&&limit<=100,"invalid tolerance in pixels");
        }
    }
};

inline J preview(J& parts,const Drawing& drawing,string& current,A& a){
    J out(rapidjson::kArrayType);
    set<string> ids;
    size_t budget=200000;
    for(auto& part:parts.GetArray()){
        require(part.IsObject(),"expected sketch part");
        current=nameOf(field(part,"id"));
        require(ids.insert(current).second,"duplicate part");
        J rows=resolve(part,drawing.views,drawing.limit,current,a);
        auto sheet=folded::surface(part,budget);
        budget-=2*sheet.vertices.size();
        J entry(rapidjson::kObjectType);
        entry.AddMember("id",J(current.c_str(),a),a)
             .AddMember("vertices",rows,a)
             .AddMember("fold",folded::measure(part,a),a)
             .AddMember("points",J(part["points"],a),a)
             .AddMember("facets",J(part["facets"],a),a);
        out.PushBack(entry,a);
    }
    return out;
}
}
