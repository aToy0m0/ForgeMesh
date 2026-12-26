// Fit one shared vector of bounded shape controls across calibrated cameras.
#include <ceres/ceres.h>
#include <ceres/version.h>
#include <algorithm>
#include <cmath>
#include <numeric>

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif

namespace {
// Each 3D point is affine in the controls. The three rows give homogeneous
// image coordinates, with a constant followed by one coefficient per control.
class Reprojection final : public ceres::CostFunction {
    int n;
    const double* rows;
    const double* target;
public:
    Reprojection(int n, const double* rows, const double* target)
        : n(n), rows(rows), target(target) {
        set_num_residuals(2);
        mutable_parameter_block_sizes()->push_back(n);
    }

    bool Evaluate(double const* const* params, double* residual,
                  double** jacobians) const override {
        const double* x = params[0];
        auto value = [&](const double* row) {
            return std::inner_product(x, x + n, row + 1, row[0]);
        };
        const double* w = rows + 2 * (n + 1);
        const double depth = value(w);
        if (!(depth > 1e-8) || !std::isfinite(depth)) return false;
        for (int k = 0; k != 2; ++k) {
            const double* r = rows + k * (n + 1);
            const double predicted = value(r) / depth;
            if (!std::isfinite(predicted)) return false;
            residual[k] = predicted - target[k];
            if (jacobians && jacobians[0]) {
                double* j = jacobians[0] + k * n;
                for (int a = 0; a < n; ++a)
                    j[a] = (r[a+1] - predicted * w[a+1]) / depth;
            }
        }
        return true;
    }
};

class RestShape final : public ceres::CostFunction {
    int n;
    double weight;
public:
    RestShape(int n, double weight) : n(n), weight(weight) {
        set_num_residuals(n);
        mutable_parameter_block_sizes()->push_back(n);
    }
    bool Evaluate(double const* const* params, double* residual,
                  double** jacobians) const override {
        if (jacobians && jacobians[0])
            std::fill_n(jacobians[0], n * n, 0.);
        for (int i = 0; i < n; ++i) {
            residual[i] = weight * params[0][i];
            if (jacobians && jacobians[0])
                jacobians[0][i * (n + 1)] = weight;
        }
        return true;
    }
};

bool finite_array(const double* values, int count) {
    return values && std::all_of(values, values + count,
                                  [](double v) { return std::isfinite(v); });
}
}

API const char* fm_ceres_version() { return CERES_VERSION_STRING; }

// All input buffers live until Solve finishes. The caller owns their storage.
API int fm_reproject_weighted(int n, int count, const double* rows, const double* targets,
                     const double* weights, double huber_px, double prior_px, double* x, double* stats) {
    if (n < 1 || n > 96 || count < 1 || count > 32768 || !stats ||
        !finite_array(rows, count * 3 * (n + 1)) ||
        !finite_array(weights, count) || !finite_array(targets, 2 * count) || !finite_array(x, n) ||
        !(huber_px > 0 && huber_px <= 1e5) || !(prior_px > 0 && prior_px <= 1e5))
        return 1;
    for (int i = 0; i < n; ++i)
        if (std::abs(x[i]) > 1) return 1;
    for (int i = 0; i < count; ++i)
        if (!(weights[i] > 0 && weights[i] <= 1e4)) return 1;
    try {
        ceres::HuberLoss huber(huber_px);
        ceres::Problem problem;
        problem.AddResidualBlock(new RestShape(n, prior_px), nullptr, x);
        for (int i = 0; i < count; ++i) {
            auto* cost = new Reprojection(n, rows + i * 3 * (n + 1), targets + 2 * i);
            auto* loss = new ceres::ScaledLoss(&huber, weights[i], ceres::DO_NOT_TAKE_OWNERSHIP);
            problem.AddResidualBlock(cost, loss, x);
        }
        for (int i = 0; i < n; ++i) {
            problem.SetParameterLowerBound(x, i, -1.);
            problem.SetParameterUpperBound(x, i, 1.);
        }
        ceres::Solver::Options options;
        options.linear_solver_type = ceres::DENSE_QR;
        options.max_num_iterations = 20;
        options.num_threads = 1;
        options.logging_type = ceres::SILENT;
        ceres::Solver::Summary summary;
        ceres::Solve(options, &problem, &summary);
        if (!summary.IsSolutionUsable() || !finite_array(x, n) ||
            !std::isfinite(summary.final_cost)) return 2;
        stats[0] = summary.initial_cost;
        stats[1] = summary.final_cost;
        stats[2] = summary.num_successful_steps;
        stats[3] = summary.termination_type == ceres::CONVERGENCE ? 1. : 0.;
        return 0;
    } catch (...) {
        return 3;
    }
}
