#pragma once
#include <Eigen/Core>

namespace depth {
struct Camera {
    double cx, cy, sx, sy, distance;
    Eigen::Vector3d ray(const Eigen::Vector2d& uv) const {
        return {(uv.x() - cx) / sx, (cy - uv.y()) / sy, 1.};
    }
    // A perspective image of a plane is affine in q = z / (1 - z/d).
    double q(double z) const { return distance ? z / (1. - z / distance) : z; }
    double denominator(double v) const { return distance ? 1. + v / distance : 1.; }
    Eigen::Vector3d point(const Eigen::Vector3d& r, double v) const {
        return Eigen::Vector3d(r.x(), r.y(), v) / denominator(v);
    }
};
} // namespace depth
