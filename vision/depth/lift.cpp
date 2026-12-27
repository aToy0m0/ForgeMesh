// Reconstruct a single sheet directly from observations in a calibrated image.
// Each authored polygon owns exactly one plane. All incident planes meet at
// the same point on a vertex ray. No triangle connectivity enters the fit.
#include <Eigen/Core>
#include <Eigen/Geometry>
#include <Eigen/LU>
#include <algorithm>
#include <cmath>
#include <vector>

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif

namespace {
using Eigen::MatrixXd;
using Eigen::VectorXd;
using Eigen::Vector2d;
using Eigen::Vector3d;
using Eigen::Matrix3d;

struct Camera {
    double cx, cy, sx, sy, distance;
    Vector3d ray(const Vector2d& uv) const {
        return {(uv.x() - cx) / sx, (cy - uv.y()) / sy, 1.};
    }
    // A perspective image of a plane is affine in q = z / (1 - z/d).
    double q(double z) const { return distance ? z / (1. - z / distance) : z; }
    double denominator(double v) const { return distance ? 1. + v / distance : 1.; }
    Vector3d point(const Vector3d& r, double v) const {
        return Vector3d(r.x(), r.y(), v) / denominator(v);
    }
};

struct Observation {
    Vector3d ray;
    double target, weight;
    int pixel;
};

struct Face {
    std::vector<int> ids;
    std::vector<Observation> samples;
};

// Even-odd rule with a margin in input pixels. This works on concave outlines.
bool inside(const Vector2d& p, const std::vector<Vector2d>& uv, const Face& face, double margin) {
    bool odd = false;
    int last = face.ids.back();
    for (int id : face.ids) {
        const auto& a = uv[last];
        const auto& b = uv[id];
        const Vector2d ab = b - a;
        const double t = std::clamp((p - a).dot(ab) / ab.squaredNorm(), 0., 1.);
        if ((p - a - t * ab).squaredNorm() <= margin * margin) return false;
        if ((a.y() > p.y()) != (b.y() > p.y()) &&
            p.x() < a.x() + ab.x() * (p.y() - a.y()) / ab.y()) odd = !odd;
        last = id;
    }
    return odd;
}

// Solve only in the nullspace of the shared corners, symmetry and hard pins.
// Each reweighting pass needs a 3 by 3 block per face, independent of image size.
int fit(const std::vector<Face>& faces, const MatrixXd& constraints, const VectorXd& target,
        const MatrixXd& soft, const VectorXd& values, double huber, VectorXd& x, int* stats) {
    const int n = int(x.size());
    VectorXd base = VectorXd::Zero(n);
    MatrixXd basis;
    if (constraints.rows()) {
        Eigen::FullPivLU<MatrixXd> lu(constraints);
        lu.setThreshold(1e-10);
        base = lu.solve(target);
        if (!base.allFinite() || (constraints * base - target).lpNorm<Eigen::Infinity>() >
                1e-8 * (1 + target.lpNorm<Eigen::Infinity>())) return 3;
        if (!lu.dimensionOfKernel()) return 4;
        basis = lu.kernel();
    } else {
        basis = MatrixXd::Identity(n, n);
    }
    stats[0] = int(basis.cols());
    const MatrixXd prior = soft * basis;
    const MatrixXd gram = prior.transpose() * prior;
    const VectorXd rhs = prior.transpose() * (values - soft * base);
    x = base;
    for (int pass = 0; pass < 40; ++pass) {
        MatrixXd A = gram;
        VectorXd b = rhs;
        int i = 0;
        for (const auto& face : faces) {
            Matrix3d H = Matrix3d::Zero();
            Vector3d g = Vector3d::Zero();
            for (const auto& s : face.samples) {
                const double error = std::abs(s.ray.dot(x.segment<3>(i)) - s.target);
                const double w = (pass && error > huber) ? s.weight * huber / error : s.weight;
                H.noalias() += w * s.ray * s.ray.transpose();
                g.noalias() += (w * s.target) * s.ray;
            }
            const auto B = basis.middleRows<3>(i);
            A.noalias() += B.transpose() * H * B;
            b.noalias() += B.transpose() * (g - H * base.segment<3>(i));
            i += 3;
        }
        if (!A.allFinite() || !b.allFinite() || (A.diagonal().array() <= 0.).any()) return 5;
        const VectorXd scale = A.diagonal().array().rsqrt();
        const MatrixXd scaled = scale.asDiagonal() * A * scale.asDiagonal();
        Eigen::FullPivLU<MatrixXd> lu(scaled);
        lu.setThreshold(1e-11);
        if (lu.rank() < basis.cols()) return 5;
        const VectorXd step = scale.asDiagonal() * lu.solve(scale.asDiagonal() * b);
        const VectorXd next = base + basis * step;
        if (!next.allFinite()) return 5;
        const double change = (next - x).norm();
        x = next;
        stats[1] = pass + 1;
        if (pass && change < 1e-8 * (1. + x.norm())) break;
    }
    return 0;
}
} // namespace

// buffers: (height,width) height and reliability maps, flattened face loops,
// camera [cx,cy,sx,sy,distance], ties [i,j], pins [i,height,weight] (zero is hard).
// All buffers are caller owned. Outputs are valid on return code 0 only.
API int fm_lift_depth(int width, int height, const double* depth, const double* weight,
        int n, const double* coords, int m, const int* sizes, int count, const int* ids,
        const double* camera, double margin, double huber, int nt, const int* ties,
        int np, const double* pins, double* xyz, double* metrics, int* owner, int* stats) {
    if (width < 1 || width > 4096 || height < 1 || height > 4096 ||
        n < 3 || n > 512 || m < 1 || m > 256 || count < 3*m || count > 4096 ||
        nt < 0 || nt > n || np < 0 || np > n || !depth || !weight || !coords ||
        !sizes || !ids || !camera || !xyz || !metrics || !owner || !stats ||
        (nt && !ties) || (np && !pins) || !(huber > 0 && std::isfinite(huber)) ||
        !(margin >= 0 && margin < 4096)) return 1;
    for (int i = 0; i < 5; ++i) if (!std::isfinite(camera[i])) return 1;
    const Camera cam{camera[0], camera[1], camera[2], camera[3], camera[4]};
    if (cam.sx <= 0 || cam.sy <= 0 || cam.distance < 0) return 1;
    try {
        std::vector<Vector2d> uv(n);
        std::vector<int> first(n, -1);
        std::vector<Face> faces(m);
        std::fill_n(owner, width * height, -1);
        for (int i = 0; i < n; ++i) {
            uv[i] = {coords[2*i], coords[2*i+1]};
            if (!uv[i].allFinite() || uv[i].cwiseAbs().maxCoeff() > 1e6) return 1;
        }
        MatrixXd C = MatrixXd::Zero(count + nt + np, 3*m);
        VectorXd y = VectorXd::Zero(C.rows());
        MatrixXd soft = MatrixXd::Zero(np, 3*m);
        VectorXd values = VectorXd::Zero(np);
        int k = 0, rows = 0, priors = 0, samples = 0;
        for (int j = 0; j < m; ++j) {
            auto& f = faces[j];
            if (sizes[j] < 3 || sizes[j] > 128 || k + sizes[j] > count) return 1;
            f.ids.assign(ids + k, ids + k + sizes[j]);
            k += sizes[j];
            Vector2d lo(width, height), hi(0, 0);
            int last = f.ids.back();
            for (int i : f.ids) {
                if (i < 0 || i >= n || last < 0 || last >= n ||
                    (uv[i] - uv[last]).squaredNorm() < 1e-16) return 1;
                lo = lo.cwiseMin(uv[i]);
                hi = hi.cwiseMax(uv[i]);
                if (first[i] < 0) first[i] = j;
                else {
                    const Vector3d r = cam.ray(uv[i]);
                    C.block<1,3>(rows, 3*first[i]) = r.transpose();
                    C.block<1,3>(rows++, 3*j) = -r.transpose();
                }
                last = i;
            }
            for (int v = std::max(0, int(lo.y())); v < std::min(height, int(std::ceil(hi.y()))); ++v)
                for (int u = std::max(0, int(lo.x())); u < std::min(width, int(std::ceil(hi.x()))); ++u) {
                    const int p = v * width + u;
                    if (weight[p] == 0) continue;
                    const Vector2d pos(u + .5, v + .5);
                    if (!inside(pos, uv, f, margin)) continue;
                    if (owner[p] >= 0) return 2;
                    if (!(weight[p] > 0 && std::isfinite(weight[p])) || !std::isfinite(depth[p]) ||
                        (cam.distance && depth[p] >= cam.distance)) return 1;
                    f.samples.push_back({cam.ray(pos), cam.q(depth[p]), weight[p], p});
                    owner[p] = j;
                    ++samples;
                }
        }
        if (k != count || std::find(first.begin(), first.end(), -1) != first.end()) return 1;
        if (!samples) return 5;
        for (int t = 0; t < nt; ++t) {
            const int i = ties[2*t], j = ties[2*t+1];
            if (i < 0 || j < 0 || i >= n || j >= n || i == j) return 1;
            C.block<1,3>(rows, 3*first[i]) += cam.ray(uv[i]).transpose();
            C.block<1,3>(rows++, 3*first[j]) -= cam.ray(uv[j]).transpose();
        }
        for (int p = 0; p < np; ++p) {
            const double index = pins[3*p], z = pins[3*p+1], w = pins[3*p+2];
            if (!(index >= 0 && index < n && index == std::floor(index)) ||
                !std::isfinite(z) || (cam.distance && z >= cam.distance) ||
                !(w >= 0 && std::isfinite(w))) return 1;
            const int i = int(index);
            if (w == 0) {
                C.block<1,3>(rows, 3*first[i]) = cam.ray(uv[i]).transpose();
                y[rows++] = cam.q(z);
            } else {
                soft.block<1,3>(priors, 3*first[i]) = std::sqrt(w) * cam.ray(uv[i]).transpose();
                values[priors++] = std::sqrt(w) * cam.q(z);
            }
        }
        VectorXd planes(3*m);
        int code = fit(faces, C.topRows(rows), y.head(rows), soft.topRows(priors),
                       values.head(priors), huber, planes, stats);
        if (code) return code;
        for (int i = 0; i < n; ++i) {
            const Vector3d ray = cam.ray(uv[i]);
            const double q = ray.dot(planes.segment<3>(3 * first[i]));
            if (!(cam.denominator(q) > 1e-8)) return 6;
            const Vector3d pt = cam.point(ray, q);
            if (!pt.allFinite()) return 6;
            std::copy_n(pt.data(), 3, xyz + 3*i);
        }
        for (int j = 0; j < m; ++j) {
            const Vector3d plane = planes.segment<3>(3*j);
            const Vector3d normal = Vector3d(-plane.x(), -plane.y(), cam.denominator(plane.z())).normalized();
            double sum = 0;
            for (const auto& s : faces[j].samples) {
                const double q = s.ray.dot(plane);
                if (!(cam.denominator(q) > 1e-8)) return 6;
                const double e = q / cam.denominator(q) - depth[s.pixel];
                sum += e * e;
            }
            auto out = metrics + 5*j;
            std::copy_n(normal.data(), 3, out);
            out[3] = double(faces[j].samples.size());
            out[4] = out[3] ? std::sqrt(sum / out[3]) : 0.;
        }
        return 0;
    } catch (...) {
        return 7;
    }
}
