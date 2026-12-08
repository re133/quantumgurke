// ROCm toolchain verification on this machine (Masterplan Phase 0, Abschnitt 1.3):
//   1. device visible, smoke kernel exact,
//   2. rocBLAS sgemm / dgemm run, are correct and give the FP32 : FP64 rate,
//   3. rocSOLVER cgesvd runs and agrees with the system LAPACK (independent oracle).
// Output: one JSON document on stdout.

#include "hip_util.hpp"
#include "../cpp/bench_util.hpp"

#include <rocblas/rocblas.h>
#include <rocsolver/rocsolver.h>

#include <cmath>
#include <complex>
#include <random>
#include <vector>

using cf = std::complex<float>;

extern "C" void cgesvd_(const char* jobu, const char* jobvt, const int* m, const int* n, cf* a, const int* lda,
                        float* s, cf* u, const int* ldu, cf* vt, const int* ldvt, cf* work, const int* lwork,
                        float* rwork, int* info, size_t, size_t);

__global__ void saxpy(int n, float a, const float* x, float* y) {
  int i = blockIdx.x * blockDim.x + threadIdx.x;
  if (i < n) y[i] = a * x[i] + y[i];
}

template <class T>
static void gemm_bench(rocblas_handle h, int n, int reps, const char* label) {
  std::mt19937_64 rng(7);
  std::uniform_real_distribution<double> ud(-1.0, 1.0);
  std::vector<T> A(size_t(n) * n), B(size_t(n) * n), C(size_t(n) * n, T(0));
  for (auto& x : A) x = T(ud(rng));
  for (auto& x : B) x = T(ud(rng));
  T *dA, *dB, *dC;
  HIP_OK(hipMalloc(&dA, A.size() * sizeof(T)));
  HIP_OK(hipMalloc(&dB, B.size() * sizeof(T)));
  HIP_OK(hipMalloc(&dC, C.size() * sizeof(T)));
  HIP_OK(hipMemcpy(dA, A.data(), A.size() * sizeof(T), hipMemcpyHostToDevice));
  HIP_OK(hipMemcpy(dB, B.data(), B.size() * sizeof(T), hipMemcpyHostToDevice));
  const T alpha = 1, beta = 0;
  hipEvent_t e0, e1;
  HIP_OK(hipEventCreate(&e0));
  HIP_OK(hipEventCreate(&e1));
  std::vector<double> times;
  rocblas_status st = rocblas_status_success;
  for (int it = 0; it <= reps; ++it) {
    HIP_OK(hipEventRecord(e0, nullptr));
    if constexpr (std::is_same_v<T, float>)
      st = rocblas_sgemm(h, rocblas_operation_none, rocblas_operation_none, n, n, n, &alpha, dA, n, dB, n, &beta,
                         dC, n);
    else
      st = rocblas_dgemm(h, rocblas_operation_none, rocblas_operation_none, n, n, n, &alpha, dA, n, dB, n, &beta,
                         dC, n);
    HIP_OK(hipEventRecord(e1, nullptr));
    HIP_OK(hipEventSynchronize(e1));
    float ms = 0;
    HIP_OK(hipEventElapsedTime(&ms, e0, e1));
    if (it > 0) times.push_back(ms / 1e3);
  }
  HIP_OK(hipMemcpy(C.data(), dC, C.size() * sizeof(T), hipMemcpyDeviceToHost));
  // Verify 64 random entries against a double-precision host dot product (column-major).
  double max_rel = 0;
  std::mt19937_64 pick(99);
  for (int s = 0; s < 64; ++s) {
    const int i = int(pick() % n), j = int(pick() % n);
    double ref = 0, scale = 0;
    for (int k = 0; k < n; ++k) {
      const double p = double(A[size_t(k) * n + i]) * double(B[size_t(j) * n + k]);
      ref += p;
      scale += std::fabs(p);
    }
    max_rel = std::max(max_rel, std::fabs(double(C[size_t(j) * n + i]) - ref) / scale);
  }
  auto stt = qgbench::stats(times);
  const double flops = 2.0 * double(n) * n * n;
  std::printf("  \"%s\": {\"n\": %d, \"status\": %d, \"median_s\": %.6f, \"tflops_median\": %.4f, "
              "\"tflops_best\": %.4f, \"max_rel_err_vs_host\": %.3e},\n",
              label, n, int(st), stt.median, flops / stt.median / 1e12, flops / stt.best / 1e12, max_rel);
  (void)hipFree(dA);
  (void)hipFree(dB);
  (void)hipFree(dC);
}

int main() {
  int count = 0;
  if (hipGetDeviceCount(&count) != hipSuccess || count == 0) {
    std::printf("{\"tool\": \"rocm_check\", \"devices\": 0, \"error\": \"no HIP device\"}\n");
    return 1;
  }
  std::printf("{\n \"tool\": \"rocm_check\",\n \"devices\": %d,\n \"device0\": %s,\n", count,
              device_json(0).c_str());

  // 1. smoke kernel
  const int n = 1 << 20;
  std::vector<float> x(n), y(n, 1.0f);
  for (int i = 0; i < n; ++i) x[i] = float(i % 1000) * 0.5f;
  float *dx, *dy;
  HIP_OK(hipMalloc(&dx, n * sizeof(float)));
  HIP_OK(hipMalloc(&dy, n * sizeof(float)));
  HIP_OK(hipMemcpy(dx, x.data(), n * sizeof(float), hipMemcpyHostToDevice));
  HIP_OK(hipMemcpy(dy, y.data(), n * sizeof(float), hipMemcpyHostToDevice));
  saxpy<<<(n + 255) / 256, 256>>>(n, 2.0f, dx, dy);
  HIP_OK(hipGetLastError());
  HIP_OK(hipMemcpy(y.data(), dy, n * sizeof(float), hipMemcpyDeviceToHost));
  int bad = 0;
  for (int i = 0; i < n; ++i) bad += (y[i] != 2.0f * x[i] + 1.0f);
  std::printf(" \"smoke_kernel\": {\"elements\": %d, \"mismatches\": %d},\n", n, bad);
  (void)hipFree(dx);
  (void)hipFree(dy);

  // 2. rocBLAS
  rocblas_handle h;
  rocblas_status cs = rocblas_create_handle(&h);
  std::printf(" \"rocblas_create_handle_status\": %d,\n", int(cs));
  gemm_bench<float>(h, 4096, 5, "rocblas_sgemm");
  gemm_bench<double>(h, 4096, 3, "rocblas_dgemm");

  // 3. rocSOLVER cgesvd vs system LAPACK cgesvd (singular values only)
  const int m = 256;
  std::mt19937_64 rng(3);
  std::normal_distribution<double> nd;
  std::vector<cf> A(size_t(m) * m);
  for (auto& v : A) v = cf(float(nd(rng)), float(nd(rng)));
  std::vector<cf> Ah = A;
  std::vector<float> s_cpu(m), s_gpu(m), rwork(5 * m);
  std::vector<cf> u(size_t(m) * m), vt(size_t(m) * m);
  int info = 0, lwork = -1;
  cf wq;
  const char jn = 'N';
  cgesvd_(&jn, &jn, &m, &m, Ah.data(), &m, s_cpu.data(), u.data(), &m, vt.data(), &m, &wq, &lwork, rwork.data(),
          &info, 1, 1);
  lwork = int(wq.real()) + 1;
  std::vector<cf> work(lwork);
  cgesvd_(&jn, &jn, &m, &m, Ah.data(), &m, s_cpu.data(), u.data(), &m, vt.data(), &m, work.data(), &lwork,
          rwork.data(), &info, 1, 1);
  rocblas_float_complex *dA, *dU = nullptr, *dV = nullptr;
  float *dS, *dE;
  rocblas_int* dinfo;
  HIP_OK(hipMalloc(&dA, A.size() * sizeof(cf)));
  HIP_OK(hipMalloc(&dS, m * sizeof(float)));
  HIP_OK(hipMalloc(&dE, m * sizeof(float)));
  HIP_OK(hipMalloc(&dinfo, sizeof(rocblas_int)));
  HIP_OK(hipMemcpy(dA, A.data(), A.size() * sizeof(cf), hipMemcpyHostToDevice));
  rocblas_status ss = rocsolver_cgesvd(h, rocblas_svect_none, rocblas_svect_none, m, m, dA, m, dS, dU, m, dV, m,
                                       dE, rocblas_outofplace, dinfo);
  HIP_OK(hipDeviceSynchronize());
  rocblas_int ginfo = -1;
  HIP_OK(hipMemcpy(&ginfo, dinfo, sizeof(rocblas_int), hipMemcpyDeviceToHost));
  HIP_OK(hipMemcpy(s_gpu.data(), dS, m * sizeof(float), hipMemcpyDeviceToHost));
  double max_rel = 0;
  for (int i = 0; i < m; ++i)
    max_rel = std::max(max_rel, std::fabs(double(s_gpu[i]) - double(s_cpu[i])) / double(s_cpu[0]));
  std::printf(" \"rocsolver_cgesvd_vs_lapack\": {\"n\": %d, \"rocsolver_status\": %d, \"rocsolver_info\": %d, "
              "\"lapack_info\": %d, \"max_abs_diff_rel_to_smax\": %.3e}\n}\n",
              m, int(ss), int(ginfo), info, max_rel);
  rocblas_destroy_handle(h);
  return (bad == 0 && ss == rocblas_status_success && ginfo == 0) ? 0 : 2;
}
