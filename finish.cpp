// Tileable material fields. Output pixels contain sRGB color, ORM and tangent normals.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace {
using namespace std;
uint32_t mixBits(uint32_t x) {
    x ^= x>>16; x *= 0x7feb352du;
    x ^= x>>15; x *= 0x846ca68bu;
    return x^(x>>16);
}
float noise(int x,int y,uint32_t seed) {
    return float(mixBits(uint32_t(x)*65537u+uint32_t(y)*2549u+seed)>>8)/8388608.f-1.f;
}
float smooth(float x) { return x*x*(3-2*x); }
float field(float u,float v,int w,int h,uint32_t key) {
    u*=w; v*=h;
    int x=int(u),y=int(v),x1=(x+1)%w,y1=(y+1)%h;
    float a=smooth(u-x),b=smooth(v-y);
    return lerp(lerp(noise(x,y,key),noise(x1,y,key),a),
                lerp(noise(x,y1,key),noise(x1,y1,key),a),b);
}
uint8_t byte01(float x) { return uint8_t(clamp(x,0.f,1.f)*255+.5f); }
}

extern "C" __declspec(dllexport) int finish_tile(int size,uint32_t seed,
        float grain,float brush,float wear,uint8_t* result) {
    try {
        if(size<32 || size>2048 || (size&(size-1)) || !result) return 1;
        for(float x:{grain,brush,wear}) if(!(x>=0 && x<=1)) return 1;
        int count=size*size;
        vector<float> height(count),scratches(count);
        auto index=[size](int x,int y){return (y&(size-1))*size+(x&(size-1));};
        // Finite streaks wrap in both directions, including the end caps.
        for(int i=0;i<280;i++){
            auto r=[&](int k){ return .5f+.5f*noise(i,k,seed+73); };
            float x=r(0)*size,y=r(1)*size,angle=6.2831853f*r(2)*(1-.93f*brush);
            float length=(.008f+.138f*powf(r(3),4.f))*size;
            float width=.43f+size*(.00055f+.0019f*r(4)),amp=.25f+.75f*r(5);
            int n=int(ceilf(2*length)),radius=int(ceilf(width));
            for(int j=0;j<=n;j++){
                float t=float(j)/n;
                float a=x+t*length*cosf(angle),b=y+t*length*sinf(angle);
                for(int u=int(a)-radius;u<=int(a)+radius;u++)
                for(int v=int(b)-radius;v<=int(b)+radius;v++){
                    float coverage=max(0.f,1-((u-a)*(u-a)+(v-b)*(v-b))/(width*width));
                    float& d=scratches[index(u,v)];
                    d=max(d,amp*coverage*min(1.f,7*min(t,1-t)));
                }
            }
        }
        for(int y=0;y<size;y++) for(int x=0;x<size;x++){
            int k=index(x,y);
            float u=float(x)/size,v=float(y)/size;
            float cloud=field(u,v,5,6,seed)+.51f*field(u,v,19,17,seed+11);
            float sand=noise(x,y,seed+33);
            float lines=field(u,v,9,size,seed+41)+.55f*field(u,v,4,size/3,seed+91);
            float cast=field(u,v,size/4,size/4,seed+3);
            float pits=max(0.f,cast+cloud*.27f+sand*.41f-1.04f);
            float scratch=scratches[k]*wear;
            float fine=grain*lerp(.8f*sand+.55f*cast,lines+.18f*sand,brush);
            float intensity=.925f+.071f*fine+grain*.047f*cloud-.56f*pits*wear+.37f*scratch;
            float rough=.837f+.125f*fine+.085f*grain*cloud-.62f*scratch+.35f*wear*pits;
            height[k]=.22f*fine-.65f*pits*wear-.68f*scratch;
            uint8_t* p=result+9*k;
            p[0]=p[1]=p[2]=byte01(intensity);
            p[3]=255; p[4]=byte01(rough); p[5]=byte01(1-.43f*pits*wear);
        }
        for(int y=0;y<size;y++) for(int x=0;x<size;x++){
            float a=height[index(x-1,y)]-height[index(x+1,y)];
            float b=height[index(x,y-1)]-height[index(x,y+1)];
            float r=.5f/sqrtf(a*a+b*b+1);
            uint8_t* p=result+9*index(x,y)+6;
            p[0]=byte01(.5f+r*a); p[1]=byte01(.5f+r*b); p[2]=byte01(.5f+r);
        }
        return 0;
    } catch(...) { return 1; }
}
