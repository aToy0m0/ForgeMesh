#include <algorithm>
#include <cmath>
#include <cstdint>
using namespace std;

// Local axis profile. Each station holds coordinate and transverse scale.
// The Jacobian accounts for the slope of the taper at each vertex.
extern "C" __declspec(dllexport) void profile(int count,float* pos,float* normals,
    int axis,int across,float center,int rows,const float* knots){
    for(int i=0;i<count;i++){
        float* p=pos+3*i;
        float t=p[axis],s=knots[1],slope=0;
        for(int j=1;j<rows;j++){
            const float* k=knots+2*j;
            if(t<=k[-2])break;
            s=k[1];
            if(t<=k[0]){
                slope=(k[1]-k[-1])/(k[0]-k[-2]);
                s=k[-1]+slope*(t-k[-2]);
                break;
            }
        }
        float d=p[across]-center;
        p[across]=center+d*s;
        float* n=normals+3*i;
        n[across]/=s;
        n[axis]-=slope*d*n[across];
        float len=sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);
        if(len>0)for(int j=0;j<3;j++) n[j]/=len;
    }
}

// Vertices are projected to pixel space. Larger Z is closer to the viewer.
extern "C" __declspec(dllexport) void raster(int w,int h,int count,const float* pos,
    const uint32_t* indices,float* depth,int* owner,int id){
    for(int i=0;i<count;i++){
        const float* a=pos+3*indices[3*i];
        const float* b=pos+3*indices[3*i+1];
        const float* c=pos+3*indices[3*i+2];
        float dx=b[0]-a[0],dy=b[1]-a[1],ex=c[0]-a[0],ey=c[1]-a[1];
        float det=dx*ey-dy*ex;
        if(abs(det)<1e-8f)continue;
        int x0=int(clamp(floor(min({a[0],b[0],c[0]})),0.f,float(w)));
        int x1=int(clamp(ceil(max({a[0],b[0],c[0]})),0.f,float(w)));
        int y0=int(clamp(floor(min({a[1],b[1],c[1]})),0.f,float(h)));
        int y1=int(clamp(ceil(max({a[1],b[1],c[1]})),0.f,float(h)));
        for(int y=y0;y<y1;y++)for(int x=x0;x<x1;x++){
            float u=((x+.5f-a[0])*ey-(y+.5f-a[1])*ex)/det;
            float v=((y+.5f-a[1])*dx-(x+.5f-a[0])*dy)/det;
            if(u<0||v<0||u+v>1)continue;
            float z=a[2]+u*(b[2]-a[2])+v*(c[2]-a[2]);
            int k=y*w+x;
            if(z>depth[k]){depth[k]=z;owner[k]=id;}
        }
    }
}
