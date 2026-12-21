#include <algorithm>
#include <cmath>
#include <vector>
#include <array>
#include <limits>
using namespace std;

namespace {
struct V {
    double x,y,z;
    V operator+(V v)const{return {x+v.x,y+v.y,z+v.z};}
    V operator-(V v)const{return {x-v.x,y-v.y,z-v.z};}
    V operator*(double a)const{return {a*x,a*y,a*z};}
    double dot(V v)const{return x*v.x+y*v.y+z*v.z;}
    double norm2()const{return dot(*this);}
    V cross(V v)const{return {y*v.z-z*v.y,z*v.x-x*v.z,x*v.y-y*v.x};}
    double get(int i)const{return i==0?x:(i==1?y:z);}
};
using Tri=array<V,3>;
static_assert(sizeof(Tri)==9*sizeof(double));

double pointEdge(V p,V a,V b){
    V d=b-a;
    double t=d.norm2()?clamp((p-a).dot(d)/d.norm2(),0.,1.):0;
    return (p-a-d*t).norm2();
}
// Endpoint candidates are evaluated separately. Only test interior minima here.
double edges(V a,V b,V c,V d){
    V u=b-a,v=d-c,w=c-a,n=u.cross(v);
    double den=n.norm2();
    if(!den)return INFINITY;
    double s=w.cross(v).dot(n)/den,t=w.cross(u).dot(n)/den;
    if(s<0||s>1||t<0||t>1)return INFINITY;
    return (u*s-v*t-w).norm2();
}
bool inside(V p,const Tri& t,V n){
    for(int k=0;k<3;k++)
        if((t[(k+1)%3]-t[k]).cross(p-t[k]).dot(n)<0)return false;
    return true;
}
double face(const Tri& a,const Tri& b,double best){
    V n=(b[1]-b[0]).cross(b[2]-b[0]);
    for(int i=0;i<3;i++){
        V p=a[i],q=a[(i+1)%3];
        for(int j=0;j<3;j++)best=min(best,pointEdge(p,b[j],b[(j+1)%3]));
        if(!n.norm2())continue;
        double h=(p-b[0]).dot(n),g=(q-b[0]).dot(n);
        if(h*g<=0 && h!=g && inside(p+(q-p)*(h/(h-g)),b,n))return 0;
        if(inside(p,b,n))best=min(best,h*h/n.norm2());
    }
    return best;
}
double distance2(const Tri& a,const Tri& b,double best){
    best=face(a,b,face(b,a,best));
    if(best==0)return 0;
    for(int i=0;i<3;i++)for(int j=0;j<3;j++)
        best=min(best,edges(a[i],a[(i+1)%3],b[j],b[(j+1)%3]));
    return best;
}
struct Box {
    double lo[3]={INFINITY,INFINITY,INFINITY},hi[3]={-INFINITY,-INFINITY,-INFINITY};
    void add(const Tri& t){
        for(auto p:t)for(int i=0;i<3;i++){
            lo[i]=min(lo[i],p.get(i));hi[i]=max(hi[i],p.get(i));
        }
    }
    double gap(const Box& b)const{
        double sum=0;
        for(int i=0;i<3;i++){
            double d=max({0.,lo[i]-b.hi[i],b.lo[i]-hi[i]});
            sum+=d*d;
        }
        return sum;
    }
};
struct Node {Box box;int begin,end,left=-1,right=-1;};
struct Tree {
    vector<Tri> tris;
    vector<Node> nodes;
    int build(int l,int r){
        int index=int(nodes.size());
        Node node{{},l,r};
        for(int i=l;i<r;i++)node.box.add(tris[i]);
        nodes.push_back(node);
        if(r-l>4){
            int k=0;
            for(int j=1;j<3;j++)if(node.box.hi[j]-node.box.lo[j]>node.box.hi[k]-node.box.lo[k])k=j;
            int mid=l+(r-l)/2;
            auto center=[k](const Tri& t){return (t[0]+t[1]+t[2]).get(k);};
            nth_element(tris.begin()+l,tris.begin()+mid,tris.begin()+r,
                [&](const Tri& a,const Tri& b){return center(a)<center(b);});
            nodes[index].left=build(l,mid);
            nodes[index].right=build(mid,r);
        }
        return index;
    }
    Tree(const Tri* p,int n):tris(p,p+n){build(0,n);}
};
double query(const Tree& a,int i,const Tree& b,int j,double best){
    auto& x=a.nodes[i];auto& y=b.nodes[j];
    if(x.box.gap(y.box)>=best)return best;
    if(x.left<0&&y.left<0){
        for(int p=x.begin;p<x.end;p++)for(int q=y.begin;q<y.end;q++){
            best=distance2(a.tris[p],b.tris[q],best);
            if(best==0)return 0;
        }
        return best;
    }
    if(x.end-x.begin<y.end-y.begin)return query(b,j,a,i,best);
    int l=x.left,r=x.right;
    if(a.nodes[l].box.gap(y.box)>a.nodes[r].box.gap(y.box))swap(l,r);
    best=query(a,l,b,j,best);
    return query(a,r,b,j,best);
}
}
extern "C" __declspec(dllexport) double clearance(const Tri* a,int na,const Tri* b,int nb){
    try{
        if(na<=0||nb<=0)return -1;
        return sqrt(query(Tree(a,na),0,Tree(b,nb),0,INFINITY));
    }catch(...){return -1;}
}
