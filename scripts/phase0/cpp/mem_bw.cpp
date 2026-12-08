// STREAM-style memory bandwidth plus the access patterns a statevector pass uses.
//
// Kernels (bytes counted as in STREAM, i.e. without write-allocate traffic):
//   copy   c = a            16 B/elem
//   scale  b = s*c          16 B/elem
//   add    c = a + b        24 B/elem
//   triad  a = b + s*c      24 B/elem
//   rmw    a = 0.5*a + 0.25 16 B/elem   (in-place read-modify-write: what a gate pass does)
//   read   sum += a         8 B/elem
//
// First touch happens in a parallel loop with the same schedule as the kernels;
// iteration 0 is a warm-up and is discarded. Output: one JSON document on stdout.

#include "bench_util.hpp"

#include <cmath>

using namespace qgbench;

int main(int argc, char** argv) {
  const size_t mib = static_cast<size_t>(arg_int(argc, argv, "--mib-per-array", 1024));
  const int reps = static_cast<int>(arg_int(argc, argv, "--reps", 10));
  const size_t n = mib * 1024 * 1024 / sizeof(double);

  double* a = static_cast<double*>(big_alloc(n * sizeof(double)));
  double* b = static_cast<double*>(big_alloc(n * sizeof(double)));
  double* c = static_cast<double*>(big_alloc(n * sizeof(double)));

  const double t_init0 = now_s();
#pragma omp parallel for schedule(static)
  for (size_t i = 0; i < n; ++i) {
    a[i] = 1.0;
    b[i] = 2.0;
    c[i] = 0.0;
  }
  const double t_init = now_s() - t_init0;

  const double s = 3.0;
  const char* names[] = {"copy", "scale", "add", "triad", "rmw", "read"};
  const double bytes_per_elem[] = {16, 16, 24, 24, 16, 8};
  std::vector<std::vector<double>> times(6);
  volatile double sink = 0.0;

  for (int it = 0; it <= reps; ++it) {
    double t[6];
    double t0 = now_s();
#pragma omp parallel for schedule(static)
    for (size_t i = 0; i < n; ++i) c[i] = a[i];
    t[0] = now_s() - t0;

    t0 = now_s();
#pragma omp parallel for schedule(static)
    for (size_t i = 0; i < n; ++i) b[i] = s * c[i];
    t[1] = now_s() - t0;

    t0 = now_s();
#pragma omp parallel for schedule(static)
    for (size_t i = 0; i < n; ++i) c[i] = a[i] + b[i];
    t[2] = now_s() - t0;

    t0 = now_s();
#pragma omp parallel for schedule(static)
    for (size_t i = 0; i < n; ++i) a[i] = b[i] + s * c[i];
    t[3] = now_s() - t0;

    t0 = now_s();
#pragma omp parallel for schedule(static)
    for (size_t i = 0; i < n; ++i) a[i] = 0.5 * a[i] + 0.25;
    t[4] = now_s() - t0;

    double sum = 0.0;
    t0 = now_s();
#pragma omp parallel for simd schedule(static) reduction(+ : sum)
    for (size_t i = 0; i < n; ++i) sum += a[i];
    t[5] = now_s() - t0;
    sink = sink + sum;

    if (it > 0)
      for (int k = 0; k < 6; ++k) times[k].push_back(t[k]);
  }

  // Validation in the spirit of STREAM: all elements of each array must be equal and finite.
  bool ok = std::isfinite(a[0]) && std::isfinite(b[0]) && std::isfinite(c[0]);
  for (size_t i = 0; i < n && ok; i += 4093) ok = (a[i] == a[0]) && (b[i] == b[0]) && (c[i] == c[0]);

  std::printf("{\n \"tool\": \"mem_bw\",\n \"simd_build\": \"%s\",\n", simd_build_tag());
  std::printf(" \"threads\": %d,\n \"thread_cpus\": %s,\n", num_threads(), json_int_list(thread_cpus()).c_str());
  std::printf(" \"mib_per_array\": %zu,\n \"reps\": %d,\n \"first_touch_s\": %.6f,\n", mib, reps, t_init);
  std::printf(" \"validated\": %s,\n \"kernels\": {\n", ok ? "true" : "false");
  for (int k = 0; k < 6; ++k) {
    Stats st = stats(times[k]);
    const double bytes = bytes_per_elem[k] * double(n);
    std::printf("  \"%s\": {\"median_s\": %.6f, \"best_s\": %.6f, \"worst_s\": %.6f, "
                "\"gbps_median\": %.3f, \"gbps_best\": %.3f}%s\n",
                names[k], st.median, st.best, st.worst, bytes / st.median / 1e9, bytes / st.best / 1e9,
                k < 5 ? "," : "");
  }
  std::printf(" },\n \"checksum\": %.6e\n}\n", static_cast<double>(sink));
  std::free(a);
  std::free(b);
  std::free(c);
  return ok ? 0 : 2;
}
