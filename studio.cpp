// CPU studio: depth-tested triangles, soft shadows and local occlusion.
#include <cmath>
#include <algorithm>
#include <cstdint>
#include <vector>
#include <array>
#include <thread>
using namespace std;
namespace {
constexpr float tau=6.283185307f;
struct P {
    float x,y,z;
    P operator+(P b)const{return {x+b.x,y+b.y,z+b.z};}
    P operator-(P b)const{return {x-b.x,y-b.y,z-b.z};}
    P operator*(P b)const{return {x*b.x,y*b.y,z*b.z};}
    P operator*(float f)const{return {x*f,y*f,z*f};}
    float dot(P b)const{return x*b.x+y*b.y+z*b.z;}
    P cross(P b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    P unit()const{return *this*(1.f/sqrtf(max(dot(*this),1e-30f)));}
    float at(int i)const{return i==0?x:i==1?y:z;}
};
struct Color { P albedo,glow;float metal,rough; };
struct Vertex { P p,n; };
struct Tri { Vertex a,b,c; };
static_assert(sizeof(Tri)==72&&sizeof(Color)==32);
float sat(float x){return clamp(x,0.f,1.f);}
struct Ray {
    P p,d,inv;
    float farClip;
    Ray(P origin,P dir,float length):p(origin),d(dir),farClip(length){
        auto r=[](float v){return abs(v)>1.e-12f?1.f/v:1.e12f;};
        inv={r(d.x),r(d.y),r(d.z)};
    }
};
struct ShadowFace {
    P a,u,v,center;
    bool hit(const Ray& ray)const{
        P w=ray.d.cross(v);
        float det=u.dot(w);
        if(abs(det)<1e-16f)return false;
        P s=ray.p-a;
        float f=1/det;
        float b=s.dot(w)*f;
        if(b<0||b>1)return false;
        P q=s.cross(u);
        float c=ray.d.dot(q)*f;
        if(c<0||b+c>1)return false;
        float t=v.dot(q)*f;
        return t>0&&t<ray.farClip;
    }
};
struct Box {
    P lo{1e20f,1e20f,1e20f},hi{-1e20f,-1e20f,-1e20f};
    void add(P p){
        lo={min(lo.x,p.x),min(lo.y,p.y),min(lo.z,p.z)};
        hi={max(hi.x,p.x),max(hi.y,p.y),max(hi.z,p.z)};
    }
    bool hit(const Ray& r)const{
        P a=(lo-r.p)*r.inv,b=(hi-r.p)*r.inv;
        float start=max(max(min(a.x,b.x),min(a.y,b.y)),max(0.f,min(a.z,b.z)));
        float end=min(min(max(a.x,b.x),max(a.y,b.y)),min(r.farClip,max(a.z,b.z)));
        return start<=end;
    }
};
struct Node {
    Box box;
    int l=0,r=0,next=0;
};
struct Tree {
    vector<ShadowFace> items;
    vector<Node> nodes;
    void build(int l,int r){
        int index=int(nodes.size());
        Node node;Box bounds;
        for(int i=l;i<r;i++){
            auto& f=items[i];
            node.box.add(f.a);node.box.add(f.a+f.u);node.box.add(f.a+f.v);
            bounds.add(f.center);
        }
        nodes.push_back(node);
        if(r-l<=5){
            nodes[index].l=l;nodes[index].r=r;
        }else{
            P d=bounds.hi-bounds.lo;
            int k=d.x>d.y?0:1;
            if(d.z>d.at(k))k=2;
            int mid=(l+r)/2;
            nth_element(items.begin()+l,items.begin()+mid,items.begin()+r,[k](auto& a,auto& b){
                return a.center.at(k)<b.center.at(k);
            });
            build(l,mid);build(mid,r);
        }
        nodes[index].next=int(nodes.size());
    }
    bool hit(const Ray& ray)const{
        for(int i=0;i<int(nodes.size());){
            const Node& n=nodes[i];
            if(!n.box.hit(ray)){i=n.next;continue;}
            for(int j=n.l;j<n.r;j++)if(items[j].hit(ray))return true;
            ++i;
        }
        return false;
    }
};
struct Pixel {
    float depth=-1e15f;
    P point{},normal{},geometric{};
    int index=-1;
    float u{},v{};
};
// A packed mapping per triangle. All channels in a tile use the same repeating UVs.
struct Sample { P color; float rough,metal; P normal; };
struct TexelVertex { float u,v; P t; float sign; };
struct Mapping { TexelVertex a,b,c; float tile,strength; };
static_assert(sizeof(Mapping)==20*sizeof(float)&&sizeof(Sample)==8*sizeof(float));
Sample blend(const Sample& a,const Sample& b,float f){
    return {a.color*(1-f)+b.color*f,lerp(a.rough,b.rough,f),
            lerp(a.metal,b.metal,f),a.normal*(1-f)+b.normal*f};
}
void texture(Pixel& pixel,Color& material,const Mapping& m,const Sample* atlas,int size){
    float b=pixel.u,c=pixel.v,a=1-b-c;
    float u=(m.a.u*a+m.b.u*b+m.c.u*c),v=(m.a.v*a+m.b.v*b+m.c.v*c);
    float x=(u-floorf(u))*size-.5f,y=(v-floorf(v))*size-.5f;
    int i=int(floorf(x)),j=int(floorf(y));
    auto get=[&](int s,int t)->const Sample&{
        int mask=size-1;
        return atlas[(int(m.tile)*size+(t&mask))*size+(s&mask)];
    };
    auto first=blend(get(i,j),get(i+1,j),x-i);
    auto next=blend(get(i,j+1),get(i+1,j+1),x-i);
    auto tex=blend(first,next,y-j);
    material.albedo=material.albedo*tex.color;
    material.rough*=tex.rough;
    material.metal*=tex.metal;
    P n=pixel.normal,t=m.a.t*a+m.b.t*b+m.c.t*c;
    t=(t-n*n.dot(t)).unit();
    float sign=m.a.sign*a+m.b.sign*b+m.c.sign*c;
    P bitangent=n.cross(t)*(sign<0?-1.f:1.f);
    P detail=n*tex.normal.z+(t*tex.normal.x+bitangent*tex.normal.y)*m.strength;
    if(detail.dot(pixel.geometric)>0)pixel.normal=detail.unit();
}
struct Camera {
    P center,right,down,eye;
    float scale,distance;
    int w,h;
    P map(P p,float& q)const{
        P s=p-center;
        float z=s.dot(eye);
        // Zero marks a vertex on or beyond the pinhole plane.
        q=distance==0 ? 1.f : (z<distance ? distance/(distance-z) : 0.f);
        return {s.dot(right)*scale*q+w*.5f,s.dot(down)*scale*q+h*.5f,z};
    }
    bool draw(const Tri& t,int index,vector<Pixel>& pixels)const{
        float qa,qb,qc;
        P a=map(t.a.p,qa),b=map(t.b.p,qb),c=map(t.c.p,qc),ab=b-a,ac=c-a;
        float det=ab.x*ac.y-ab.y*ac.x;
        if(distance>0 && (!isfinite(det)||min({qa,qb,qc})<=0))return false;
        if(det>=-1e-8f)return true;
        P face=(t.b.p-t.a.p).cross(t.c.p-t.a.p).unit();
        int l=int(clamp(min({a.x,b.x,c.x}),0.f,float(w)));
        int r=int(clamp(max({a.x,b.x,c.x})+1,0.f,float(w)));
        int top=int(clamp(min({a.y,b.y,c.y}),0.f,float(h)));
        int bot=int(clamp(max({a.y,b.y,c.y})+1,0.f,float(h)));
        for(int y=top;y<bot;y++)for(int x=l;x<r;x++){
            float u=((x+.5f-a.x)*ac.y-(y+.5f-a.y)*ac.x)/det;
            float v=(ab.x*(y+.5f-a.y)-ab.y*(x+.5f-a.x))/det;
            float s=1-u-v;
            if(min({u,v,s})<-1e-6f)continue;
            if(distance>0){
                // Convert screen barycentrics to surface weights for depth, normals and UVs.
                s=max(s,0.f)*qa;u=max(u,0.f)*qb;v=max(v,0.f)*qc;
                float sum=s+u+v;
                s/=sum;u/=sum;v/=sum;
            }
            auto& pixel=pixels[w*y+x];
            float z=a.z+ab.z*u+ac.z*v;
            if(z<=pixel.depth)continue;
            pixel={z,t.a.p*s+t.b.p*u+t.c.p*v,(t.a.n*s+t.b.n*u+t.c.n*v).unit(),face,index,u,v};
        }
        return true;
    }
};
float rand01(uint32_t& state){
    state^=state<<13;state^=state>>17;state^=state<<5;
    return (state>>8)*(1.f/16777216);
}
// Reflected studio panels give polished curved edges a readable contour.
P panels(P reflection,P right,P up,P view,float rough){
    float x=reflection.dot(right),y=reflection.dot(up),z=reflection.dot(view);
    float blur=.008f+rough*rough*.6f;
    auto band=[blur](float d,float halfWidth){
        float t=sat(.5f+(halfWidth-abs(d))/(2*blur));
        return t*t*(3-2*t);
    };
    float front=band(z-.55f,.54f);
    float left=band(x+.69f,.13f)*band(y-.16f,.87f)*front;
    float center=band(x+.28f,.028f)*band(y,.81f)*front;
    float side=band(x-.82f,.068f)*band(y-.12f,.74f)*front;
    float sky=band(y-.73f,.21f);
    float edge=band(z+.44f,.13f)*band(y-.2f,.79f);
    float fill=.13f+.20f*sat(y+.5f)+.25f*band(y+.7f,.18f);
    return P{1.f,1.f,1.f}*fill+P{1.f,.98f,.92f}*(2.9f*left+1.05f*center)+
           P{.80f,.90f,1.f}*(2.3f*side+.95f*sky+1.3f*edge);
}
P shade(const Pixel& p,const Color& m,const Camera& cam,const Tree& tree,int rays,
        unsigned seed,float radius,bool floor,P background,int lighting,P softKey,P stripAxis){
    bool softbox=lighting!=0;
    P n=p.normal;
    // Only the view varies per fragment. The studio lights stay fixed in camera space.
    P v=cam.distance>0?(cam.eye-(p.point-cam.center)*(1.f/cam.distance)).unit():cam.eye;
    P right=cam.right,up=cam.down*(-1.f);
    P key=(cam.eye*.86f+right*(-1.3f)+P{0,0,2.5f}+up*.35f).unit();
    if(softbox)key=softKey;
    P cross=(abs(n.z)<.9f?P{0,0,1}:P{1,0,0}).cross(n).unit(),other=n.cross(cross);
    P offset=p.point+p.geometric*(radius*1.e-4f);
    int blocked=0,dark=0;
    float ndl=sat(n.dot(key));
    float irradiance=0;
    if(rays){
        seed=(seed^61u)^(seed>>16);seed*=9u;seed^=seed>>4;seed*=0x27d4eb2du;seed^=seed>>15;
        float phase=rand01(seed)*tau;
        float shift=rand01(seed);
        for(int i=0;i<rays;i++){
            float t=(i+shift)/rays,theta=phase+i*2.39996323f;
            float x=sqrtf(t)*cosf(theta),y=sqrtf(t)*sinf(theta);
            P l=cross*x+other*y+n*sqrtf(1-t);
            if(l.dot(p.geometric)>0&&tree.hit(Ray(offset,l,radius)))blocked++;
            if(softbox){
                P s=(key+(up*y+right*x)*.82f).unit();
                if(s.dot(p.geometric)<=0||tree.hit(Ray(offset,s,radius*24)))dark++;
                else irradiance+=sat(n.dot(s));
            }else if(ndl>0||floor){
                P s=(key+(up*x+right*y)*.26f).unit();
                if(tree.hit(Ray(offset,s,radius*24)))dark++;
            }
        }
    }
    float ao=1.f-float(blocked)/max(1,rays),sun=1.f-float(dark)/max(1,rays);
    if(floor){
        float fade=sat((16.f-abs(p.depth)/radius)*.125f);
        fade=fade*fade*(3.f-2.f*fade);
        return background*(1-fade*(.23f*(1-sun)+.52f*(1-ao)));
    }
    P diffuse=P{.76f,.84f,1.f}*(.34f+.18f*n.z)+P{1,.94f,.87f}*(1.12f*ndl*(.08f+.92f*sun));
    P reflect=n*(2*n.dot(v))-v;
    float shine=1.f-m.rough;
    float strip=powf(sat(reflect.dot((right*.38f+up*.84f-cam.eye*.34f).unit())),8+36*shine);
    float rim=powf(sat(n.dot((right*.67f+up*.67f-cam.eye*.46f).unit())),4.f);
    float glint=powf(sat(n.dot((key+v).unit())),10+120*shine*shine);
    float fresnel=powf(1-sat(v.dot(n)),4.f);
    P spec=P{1,.91f,.8f}*(glint*sun*(.13f+.44f*shine))+
           P{.76f,.84f,1.f}*((strip*.7f+rim*.45f)*shine+fresnel*.11f);
    float strength=.64f+.6f*m.metal;
    float metal=sat(m.metal),gloss=sat(1.f-m.rough);
    P white{1,1,1};
    P response=m.albedo*(metal*.96f)+white*(.04f+.12f*fresnel);
    P reflection=panels(reflect,right,up,cam.eye,m.rough)*response;
    float polished=gloss*gloss*metal;
    if(softbox){
        // Broad key plus frontal fill. Preserve low-contrast changes of plane in pale paint.
        float light=rays?irradiance/rays:ndl;
        P fill=P{.99f,.96f,.98f}*(.44f+.12f*n.z+.08f*sat(n.dot(v)));
        diffuse=fill+P{1,.96f,.94f}*(.56f*light);
        float sheen=gloss*gloss;
        P glossColor=white*(1-metal)+m.albedo*metal;
        P highlights=glossColor*(.22f*glint*sun+.095f*strip+.08f*rim)*sheen;
        P reflected=reflection*(.024f+.86f*polished);
        if(lighting==2){
            // A pair of tall, narrow light panels. Measure the mirror direction
            // in the rotated camera basis to track each change of normal.
            float x=reflect.dot(stripAxis),z=reflect.dot(cam.eye);
            float width=.048f+.36f*m.rough*m.rough;
            float distance=min(abs(x-.24f),abs(x+.64f));
            float band=expf(-.5f*distance*distance/(width*width))*sat(4.f*z);
            if(band>1e-4f&&reflect.dot(p.geometric)>0&&
               (!rays||!tree.hit(Ray(offset,reflect,radius*24))))
                reflected=reflected+glossColor*((.72f+.55f*metal)*band*sheen);
        }
        return (m.albedo*diffuse*(1-.63f*polished)+highlights+reflected)*(.19f+.81f*ao)+m.glow;
    }
    return (m.albedo*diffuse*(1.f-.72f*polished)+spec*strength+
            reflection*(.035f+1.34f*polished))*(.13f+.87f*ao)+m.glow;
}
int render(const Tri* tris,const Color* mats,int count,
    const P* params,float scale,int w,int h,int rays,int floor,int threads,P* output,
    const Mapping* mappings,const Sample* atlas,int size,int layers,int lighting,float angle,
    int32_t* triangle,float* depth,P* geometric,float distance){
    if(!tris||!mats||!params||!output||count<=0||w<=0||h<=0||w>12000||h>12000||
       int64_t(w)*h>30000000||!(scale>0)||!isfinite(scale)||rays<0||rays>512)return 1;
    if(lighting<0||lighting>2||!isfinite(angle))return 1;
    if(mappings){
        if(!atlas||size<32||size>2048||(size&(size-1))||layers<1||layers>16)return 1;
        for(int i=0;i<count;i++){
            float tile=mappings[i].tile;
            if(!(tile>=-1 && tile<layers && floorf(tile)==tile))return 1;
        }
    }
    try{
        Camera cam{params[0],params[1],params[2],params[3],scale,distance,w,h};
        // Rotate the key in the camera plane. This changes neither the camera nor the fill.
        float c=cosf(angle),s=sinf(angle);
        P stripAxis=cam.right*c-cam.down*s;
        P key=(cam.eye*1.4f+cam.right*(-.92f*c-1.64f*s)+cam.down*(.92f*s-1.64f*c)).unit();
        vector<Pixel> pixels(size_t(w)*h);
        Tree tree;
        for(int i=0;i<count;i++){
            const auto& t=tris[i];
            if(!cam.draw(t,i,pixels))return 2;
            if(rays)tree.items.push_back({t.a.p,t.b.p-t.a.p,t.c.p-t.a.p,(t.a.p+t.b.p+t.c.p)*(1.f/3)});
        }
        if(rays)tree.build(0,count);
        float radius=min(w,h)/scale*.13f;
        if(threads<1||threads>64)return 1;
        // Each worker owns disjoint rows and shares the immutable ray tree.
        auto shadeRows=[&](int start){
            for(int y=start;y<h;y+=threads)for(int x=0;x<w;x++){
                int j=y*w+x;
                auto p=pixels[j];
                // Capture the winning fragment before normal maps, lighting or ground shadows.
                if(triangle)triangle[j]=p.index;
                if(depth)depth[j]=p.index<0?0.f:p.depth;
                if(geometric)geometric[j]=p.geometric;
                P color=params[4];
                if(p.index>=0){
                    Color material=mats[p.index];
                    if(mappings&&mappings[p.index].tile>=0)
                        texture(p,material,mappings[p.index],atlas,size);
                    color=shade(p,material,cam,tree,rays,j+1,radius,false,color,lighting,key,stripAxis);
                }else if(floor&&rays&&cam.eye.z>.01f){
                    P origin=cam.center+cam.right*((x+.5f-w*.5f)/scale)+cam.down*((y+.5f-h*.5f)/scale);
                    float depth=-origin.z/cam.eye.z;
                    if(abs(depth)<radius*16){
                        Pixel ground{depth,origin+cam.eye*depth,{0,0,1},{0,0,1},0};
                        color=shade(ground,{},cam,tree,min(8,rays),j+1,radius,true,color,lighting,key,stripAxis);
                    }
                }
                output[j]=color;
            }
        };
        vector<jthread> workers;
        for(int i=1;i<threads;i++)workers.emplace_back(shadeRows,i);
        shadeRows(0);
        return 0;
    }catch(...){return 1;}
}
}
extern "C" __declspec(dllexport) int studio_perspective(const Tri* tris,const Color* mats,int count,
    const P* params,float scale,int w,int h,int rays,int floor,int threads,P* output,
    const Mapping* mappings,const Sample* atlas,int size,int layers,int lighting,float angle,
    int32_t* triangle,float* depth,P* geometric,float distance){
    if(!isfinite(distance)||distance<=0||floor)return 1;
    return render(tris,mats,count,params,scale,w,h,rays,floor,threads,output,
                  mappings,atlas,size,layers,lighting,angle,triangle,depth,geometric,distance);
}
extern "C" __declspec(dllexport) int studio_capture(const Tri* tris,const Color* mats,int count,
    const P* params,float scale,int w,int h,int rays,int floor,int threads,P* output,
    const Mapping* mappings,const Sample* atlas,int size,int layers,int lighting,float angle,
    int32_t* triangle,float* depth,P* geometric){
    return render(tris,mats,count,params,scale,w,h,rays,floor,threads,output,
                  mappings,atlas,size,layers,lighting,angle,triangle,depth,geometric,0.f);
}
extern "C" __declspec(dllexport) int studio_lit(const Tri* tris,const Color* mats,int count,
    const P* params,float scale,int w,int h,int rays,int floor,int threads,P* output,
    const Mapping* mappings,const Sample* atlas,int size,int layers,int lighting,float angle){
    return studio_capture(tris,mats,count,params,scale,w,h,rays,floor,threads,output,
                          mappings,atlas,size,layers,lighting,angle,nullptr,nullptr,nullptr);
}
extern "C" __declspec(dllexport) int studio_maps(const Tri* tris,const Color* mats,int count,
    const P* params,float scale,int w,int h,int rays,int floor,int threads,P* output,
    const Mapping* mappings,const Sample* atlas,int size,int layers){
    return studio_lit(tris,mats,count,params,scale,w,h,rays,floor,threads,output,
                      mappings,atlas,size,layers,0,0.f);
}
extern "C" __declspec(dllexport) int studio(const Tri* tris,const Color* mats,int count,
    const P* params,float scale,int w,int h,int rays,int floor,int threads,P* output){
    return studio_maps(tris,mats,count,params,scale,w,h,rays,floor,threads,output,
                       nullptr,nullptr,0,0);
}
