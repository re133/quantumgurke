// rocSOLVER SVD timings (complex64 / complex128, gesvd and gesvdj, thin U and V^H)
// for the CPU-vs-GPU SVD decision of E-MPS. Times are reported for the solver alone
// (device-resident input) and including H2D of A plus D2H of U, S, V^H.
// Reconstruction error ||A - U S V^H||_F / ||A||_F is checked on the host for n <= 512.
// Output: one JSON document on stdout.

#include "hip_util.hpp"
#include "../cpp/bench_util.hpp"

#include <rocblas/rocblas.h>
#include <rocsolver/rocsolver.h>

#include <cmath>
#include <complex>
#include <random>
#include <sstream>
#include <vector>

using qgbench::now_s;
using qgbench::stats;
using cf = std::complex<float>;
using cd = std::complex<double>;

template <class C>
struct RT;
template <>
struct RT<cf> {
  using real = float;
  using roc = rocblas_float_complex;
};
template <>
struct RT<cd> {
  using real = double;
  using roc = rocblas_double_complex;
};

template <class C>
static rocblas_status solve(rocblas_handle h, const std::string& routine, int n, typename RT<C>::roc* A,
                            typename RT<C>::real* S, typename RT<C>::roc* U, typename RT<C>::roc* V,
                            typename RT<C>::real* E, rocblas_int* info, typename RT<C>::real* residual,
                            rocblas_int* sweeps) {
  using R = typename RT<C>::real;
  const auto sv = rocblas_svect_singular;
  if (routine == "gesvd") {
    if constexpr (std::is_same_v<C, cf>)
      return rocsolver_cgesvd(h, sv, sv, n, n, A, n, S, U, n, V, n, E, rocblas_outofplace, info);
    else
      return rocsolver_zgesvd(h, sv, sv, n, n, A, n, S, U, n, V, n, E, rocblas_outofplace, info);
  }
  const R abstol = 0;  // 0 -> rocSOLVER default tolerance
  if constexpr (std::is_same_v<C, cf>)
    return rocsolver_cgesvdj(h, sv, sv, n, n, A, n, abstol, residual, 100, sweeps, S, U, n, V, n, info);
  else
    return rocsolver_zgesvdj(h, sv, sv, n, n, A, n, abstol, residual, 100, sweeps, S, U, n, V, n, info);
}

template <class C>
static void bench(rocblas_handle h, const char* type, const std::string& routine, int n, int reps, bool& first) {
  using R = typename RT<C>::real;
  using RC = typename RT<C>::roc;
  std::mt19937_64 rng(1000 + n);  // same seed scheme as svd_lapack.cpp
  std::normal_distribution<double> nd;
  std::vector<C> a0(size_t(n) * n);
  for (auto& x : a0) x = C(R(nd(rng)), R(nd(rng)));
  RC *dA, *dA0, *dU, *dV;
  R *dS, *dE, *dRes;
  rocblas_int *dInfo, *dSweeps;
  const size_t mb = size_t(n) * n * sizeof(C);
  HIP_OK(hipMalloc(&dA, mb));
  HIP_OK(hipMalloc(&dA0, mb));
  HIP_OK(hipMalloc(&dU, mb));
  HIP_OK(hipMalloc(&dV, mb));
  HIP_OK(hipMalloc(&dS, n * sizeof(R)));
  HIP_OK(hipMalloc(&dE, n * sizeof(R)));
  HIP_OK(hipMalloc(&dRes, sizeof(R)));
  HIP_OK(hipMalloc(&dInfo, sizeof(rocblas_int)));
  HIP_OK(hipMalloc(&dSweeps, sizeof(rocblas_int)));
  HIP_OK(hipMemcpy(dA0, a0.data(), mb, hipMemcpyHostToDevice));
  std::vector<C> u(size_t(n) * n), vt(size_t(n) * n);
  std::vector<R> s(n);
  std::vector<double> t_solver, t_total;
  rocblas_status st = rocblas_status_success;
  rocblas_int info = 0;
  for (int it = 0; it <= reps; ++it) {
    // solver only: device-resident copy of A (A is overwritten)
    HIP_OK(hipMemcpy(dA, dA0, mb, hipMemcpyDeviceToDevice));
    HIP_OK(hipDeviceSynchronize());
    double t0 = now_s();
    st = solve<C>(h, routine, n, dA, dS, dU, dV, dE, dInfo, dRes, dSweeps);
    HIP_OK(hipDeviceSynchronize());
    const double ts = now_s() - t0;
    // including transfers
    t0 = now_s();
    HIP_OK(hipMemcpy(dA, a0.data(), mb, hipMemcpyHostToDevice));
    st = solve<C>(h, routine, n, dA, dS, dU, dV, dE, dInfo, dRes, dSweeps);
    HIP_OK(hipMemcpy(u.data(), dU, mb, hipMemcpyDeviceToHost));
    HIP_OK(hipMemcpy(vt.data(), dV, mb, hipMemcpyDeviceToHost));
    HIP_OK(hipMemcpy(s.data(), dS, n * sizeof(R), hipMemcpyDeviceToHost));
    const double tt = now_s() - t0;
    if (it > 0) {
      t_solver.push_back(ts);
      t_total.push_back(tt);
    }
  }
  HIP_OK(hipMemcpy(&info, dInfo, sizeof(rocblas_int), hipMemcpyDeviceToHost));
  double rel_err = -1.0;
  if (n <= 512) {
    double num = 0, den = 0;
    for (int j = 0; j < n; ++j)
      for (int i = 0; i < n; ++i) {
        cd acc = 0;
        for (int k = 0; k < n; ++k) acc += cd(u[size_t(k) * n + i]) * double(s[k]) * cd(vt[size_t(j) * n + k]);
        const cd ref = cd(a0[size_t(j) * n + i]);
        num += std::norm(acc - ref);
        den += std::norm(ref);
      }
    rel_err = std::sqrt(num / den);
  }
  auto ss = stats(t_solver), sT = stats(t_total);
  if (!first) std::printf(",\n");
  first = false;
  std::printf("  {\"type\": \"%s\", \"routine\": \"%s\", \"n\": %d, \"status\": %d, \"info\": %d, "
              "\"solver_median_s\": %.6f, \"solver_best_s\": %.6f, \"with_transfers_median_s\": %.6f, "
              "\"rel_reconstruction_err\": %.3e, \"s_max\": %.6e, \"s_min\": %.6e}",
              type, routine.c_str(), n, int(st), int(info), ss.median, ss.best, sT.median, rel_err, double(s[0]),
              double(s[n - 1]));
  std::fflush(stdout);
  for (void* p : {(void*)dA, (void*)dA0, (void*)dU, (void*)dV, (void*)dS, (void*)dE, (void*)dRes, (void*)dInfo,
                  (void*)dSweeps})
    (void)hipFree(p);
}

int main(int argc, char** argv) {
  std::stringstream sizes(qgbench::arg_str(argc, argv, "--sizes", "128,256,512,1024,2048"));
  const int reps = int(qgbench::arg_int(argc, argv, "--reps", 3));
  std::vector<int> ns;
  for (std::string tok; std::getline(sizes, tok, ',');) ns.push_back(std::stoi(tok));
  rocblas_handle h;
  if (rocblas_create_handle(&h) != rocblas_status_success) {
    std::printf("{\"tool\": \"svd_gpu\", \"error\": \"rocblas_create_handle failed\"}\n");
    return 1;
  }
  std::printf("{\n \"tool\": \"svd_gpu\",\n \"device0\": %s,\n \"reps\": %d,\n \"results\": [\n",
              device_json(0).c_str(), reps);
  bool first = true;
  for (int n : ns)
    for (const char* r : {"gesvd", "gesvdj"}) {
      bench<cf>(h, "c64", r, n, reps, first);
      bench<cd>(h, "c128", r, n, reps, first);
    }
  std::printf("\n ]\n}\n");
  rocblas_destroy_handle(h);
  return 0;
}
