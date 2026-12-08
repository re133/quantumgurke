// Phase 0 benchmark helpers (throwaway measurement code, not engine code).
#pragma once

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif
#if defined(__linux__)
#include <sched.h>
#include <sys/mman.h>
#endif

namespace qgbench {

inline double now_s() {
  using clk = std::chrono::steady_clock;
  return std::chrono::duration<double>(clk::now().time_since_epoch()).count();
}

inline int num_threads() {
#ifdef _OPENMP
  return omp_get_max_threads();
#else
  return 1;
#endif
}

// Which logical CPU each OpenMP thread actually runs on (recorded in every JSON).
inline std::vector<int> thread_cpus() {
  std::vector<int> cpus(num_threads(), -1);
#ifdef _OPENMP
#pragma omp parallel
  {
#if defined(__linux__)
    cpus[omp_get_thread_num()] = sched_getcpu();
#endif
  }
#endif
  return cpus;
}

inline std::string json_int_list(const std::vector<int>& v) {
  std::string s = "[";
  for (size_t i = 0; i < v.size(); ++i) {
    s += std::to_string(v[i]);
    if (i + 1 < v.size()) s += ",";
  }
  return s + "]";
}

// 2 MiB aligned allocation; on Linux additionally madvise(MADV_HUGEPAGE).
inline void* big_alloc(size_t bytes) {
  const size_t align = size_t(2) << 20;
  size_t rounded = (bytes + align - 1) / align * align;
  void* p = std::aligned_alloc(align, rounded);
  if (!p) {
    std::fprintf(stderr, "allocation of %zu bytes failed\n", rounded);
    std::exit(3);
  }
#if defined(__linux__) && defined(MADV_HUGEPAGE)
  madvise(p, rounded, MADV_HUGEPAGE);
#endif
  return p;
}

struct Stats {
  double median, best, worst;
};

inline Stats stats(std::vector<double> t) {
  std::sort(t.begin(), t.end());
  double med = t.size() % 2 ? t[t.size() / 2] : 0.5 * (t[t.size() / 2 - 1] + t[t.size() / 2]);
  return {med, t.front(), t.back()};
}

inline const char* arg_str(int argc, char** argv, const char* name, const char* def) {
  for (int i = 1; i + 1 < argc; ++i)
    if (std::strcmp(argv[i], name) == 0) return argv[i + 1];
  return def;
}

inline long long arg_int(int argc, char** argv, const char* name, long long def) {
  const char* s = arg_str(argc, argv, name, nullptr);
  return s ? std::atoll(s) : def;
}

inline const char* simd_build_tag() {
#if defined(__AVX512F__)
  return "avx512";
#elif defined(__AVX2__) && defined(__FMA__)
  return "avx2_fma";
#elif defined(__AVX__)
  return "avx";
#elif defined(__SSE4_2__)
  return "sse4.2";
#elif defined(__ARM_FEATURE_SVE)
  return "sve";
#elif defined(__ARM_NEON)
  return "neon";
#else
  return "scalar";
#endif
}

}  // namespace qgbench
