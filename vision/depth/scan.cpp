// Cross the same observed points in both image directions. A masked-out
// pixel ends a run, even if a valid sample is visible immediately beyond it.
#include "camera.h"
#include <Eigen/Geometry>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif

namespace {
using depth::Camera;
using Eigen::Vector3d;

struct Line {
    double intercept, gradient, variance;
};

// Fit the open half-window. Leaving the center out lets the two predictions
// constrain its depth without voting for the original value twice.
bool halfLine(const double* z, const double* w, int p, int stride, int count,
              int sign, const Camera& cam, Line& line, const int* owner=nullptr) {
    double a=0., b=0., c=0., d=0., e=0., f=0.;
    int used=0;
    for (int k=1; k<=count; ++k) {
        const int i=p+sign*k*stride;
        if (w[i]==0. || (owner && owner[i]!=owner[p])) break;
        const double x=sign*k, y=cam.q(z[i]);
        a+=w[i]; b+=x*w[i]; c+=x*x*w[i];
        d+=y*w[i]; e+=x*y*w[i]; f+=y*y*w[i];
        ++used;
    }
    const double det=a*c-b*b;
    if (used<2 || !(det>1e-12*a*c)) return false;
    const double h=(c*d-b*e)/det, g=(a*e-b*d)/det;
    line={h,g,std::max(0.,(f-h*d-g*e)/a)};
    return std::isfinite(h) && std::isfinite(g) && cam.denominator(h)>1e-8;
}

// Derivative of the inverse projection along a fitted line at the center ray.
Vector3d tangent(const Camera& cam, const Vector3d& ray, int axis, const Line& line) {
    const double slope=line.gradient;
    Vector3d t=axis ? Vector3d(0.,-1./cam.sy,0.) : Vector3d(1./cam.sx,0.,0.);
    t*=cam.denominator(line.intercept);
    if (cam.distance) t-=Vector3d(ray.x(),ray.y(),0.)*(slope/cam.distance);
    t.z()=slope;
    return t;
}
} // namespace

// Per valid pixel: observed XYZ, filtered height, fit weight, then signed
// bend (degrees) and step (cm) along the row and column. Missing fits are NaN.
// Four rim bits identify starts and ends of runs in the same axis order.
API int fm_scan_profiles(int width, int height, const double* z, const double* w,
                         const double* camera, int radius, double noise, const int* owner,
                         double* values, std::uint8_t* rim) {
    if (width<1 || height<1 || width>4096 || height>4096 || !z || !w || !camera ||
        !values || !rim || radius<2 || radius>32 || !std::isfinite(noise) || noise<=0.) return 1;
    for (int i=0;i<5;++i) if (!std::isfinite(camera[i])) return 1;
    const Camera cam{camera[0],camera[1],camera[2],camera[3],camera[4]};
    if (cam.sx<=0. || cam.sy<=0. || cam.distance<0.) return 1;
    int valid=0;
    for (int p=0;p<width*height;++p) {
        if (w[p]==0.) continue;
        if (!(w[p]>0.) || !std::isfinite(w[p]) || !std::isfinite(z[p]) ||
            (cam.distance && z[p]>=cam.distance) || !std::isfinite(cam.q(z[p])) ||
            !(cam.denominator(cam.q(z[p]))>1e-8)) return 1;
        ++valid;
    }
    if (!valid) return 2;
    const double missing=std::numeric_limits<double>::quiet_NaN();
    for (int v=0;v<height;++v) for (int u=0;u<width;++u) {
        const int p=v*width+u;
        double* out=values+p*9;
        std::fill_n(out,9,missing);
        rim[p]=0;
        out[4]=0.;
        if (!w[p]) continue;
        const Vector3d ray=cam.ray({u+.5,v+.5});
        const Vector3d pt=cam.point(ray,cam.q(z[p]));
        if (!pt.allFinite()) return 1;
        std::copy_n(pt.data(),3,out);
        double total=cam.q(z[p]), mass=1.;
        int directions=0;
        for (int axis=0;axis<2;++axis) {
            const int stride=axis ? width : 1;
            const int left=axis ? v : u, right=(axis ? height : width)-1-left;
            if (!left || !w[p-stride]) rim[p]|=1<<(2*axis);
            if (!right || !w[p+stride]) rim[p]|=2<<(2*axis);
            Line a{},b{};
            if (!halfLine(z,w,p,stride,std::min(left,radius),-1,cam,a) ||
                !halfLine(z,w,p,stride,std::min(right,radius),1,cam,b)) continue;
            const Vector3d ta=tangent(cam,ray,axis,a), tb=tangent(cam,ray,axis,b);
            const double turn=std::atan2(ta.cross(tb).norm(),ta.dot(tb))*57.29577951308232;
            out[5+2*axis]=std::copysign(turn,a.gradient-b.gradient);
            out[6+2*axis]=b.intercept/cam.denominator(b.intercept)-a.intercept/cam.denominator(a.intercept);
            // Measure the bend across a fold, but use only the center face
            // to refine height. Keep margin samples available for inspection.
            if (owner && (owner[p]<0 ||
                !halfLine(z,w,p,stride,std::min(left,radius),-1,cam,a,owner) ||
                !halfLine(z,w,p,stride,std::min(right,radius),1,cam,b,owner))) continue;
            // Do not smooth across a jump or past the end of a run.
            const double diff=b.intercept-a.intercept;
            const double error=(diff*diff+a.variance+b.variance)/(noise*noise);
            ++directions;
            if (error>9.) continue;
            const double trust=1./(1.+error);
            total+=trust*(a.intercept+b.intercept);
            mass+=2.*trust;
        }
        const double q=total/mass;
        out[3]=q/cam.denominator(q);
        out[4]=w[p]*mass/(1.+2.*directions);
        if (!std::isfinite(out[3]) || !std::isfinite(out[4])) return 1;
    }
    return 0;
}
