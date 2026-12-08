// GPU measurements for Phase 0:
//   * host<->device transfers: pageable, pinned (hipHostMalloc), registered (hipHostRegister),
//     H2D, D2H and bidirectional (two streams),
//   * device-to-device copy bandwidth,
//   * statevector gate kernels in VRAM (1q specialised, dense k-qubit k=1..5), complex64 and complex128,
//     each variant verified against the double-precision host reference (sv_ref.hpp).
// Buffer sizes are derived from hipMemGetInfo free VRAM (the card may also drive the desktop).
// Output: one JSON document on stdout.

#include "hip_util.hpp"
#include "../cpp/bench_util.hpp"
#include "../cpp/sv_ref.hpp"

#include <cmath>
#include <sstream>
#include <vector>

using qgbench::now_s;
using qgbench::stats;
using qgref::cd;

// ----------------------------------------------------------------------------- transfers

static double time_copy(void* dst, const void* src, size_t bytes, hipMemcpyKind kind) {
  HIP_OK(hipDeviceSynchronize());
  const double t0 = now_s();
  HIP_OK(hipMemcpy(dst, src, bytes, kind));
  HIP_OK(hipDeviceSynchronize());
  return now_s() - t0;
}

static void touch(void* p, size_t bytes) {
  char* c = static_cast<char*>(p);
#pragma omp parallel for schedule(static)
  for (size_t i = 0; i < bytes; i += 4096) c[i] = char(i);
}

static void transfers(size_t mib, int reps, bool& first) {
  const size_t bytes = mib << 20;
  void *d1, *d2;
  HIP_OK(hipMalloc(&d1, bytes));
  HIP_OK(hipMalloc(&d2, bytes));
  HIP_OK(hipMemset(d1, 1, bytes));
  HIP_OK(hipMemset(d2, 2, bytes));
  for (const char* mode : {"pageable", "pinned", "registered"}) {
    void *h1 = nullptr, *h2 = nullptr;
    const std::string m = mode;
    if (m == "pinned") {
      HIP_OK(hipHostMalloc(&h1, bytes, hipHostMallocDefault));
      HIP_OK(hipHostMalloc(&h2, bytes, hipHostMallocDefault));
    } else {
      h1 = std::aligned_alloc(4096, bytes);
      h2 = std::aligned_alloc(4096, bytes);
    }
    touch(h1, bytes);
    touch(h2, bytes);
    if (m == "registered") {
      HIP_OK(hipHostRegister(h1, bytes, hipHostRegisterDefault));
      HIP_OK(hipHostRegister(h2, bytes, hipHostRegisterDefault));
    }
    std::vector<double> th2d, td2h, tbi;
    for (int it = 0; it <= reps; ++it) {
      const double a = time_copy(d1, h1, bytes, hipMemcpyHostToDevice);
      const double b = time_copy(h1, d1, bytes, hipMemcpyDeviceToHost);
      double c = -1;
      if (m != "pageable") {
        hipStream_t s1, s2;
        HIP_OK(hipStreamCreate(&s1));
        HIP_OK(hipStreamCreate(&s2));
        HIP_OK(hipDeviceSynchronize());
        const double t0 = now_s();
        HIP_OK(hipMemcpyAsync(d1, h1, bytes, hipMemcpyHostToDevice, s1));
        HIP_OK(hipMemcpyAsync(h2, d2, bytes, hipMemcpyDeviceToHost, s2));
        HIP_OK(hipStreamSynchronize(s1));
        HIP_OK(hipStreamSynchronize(s2));
        c = now_s() - t0;
        HIP_OK(hipStreamDestroy(s1));
        HIP_OK(hipStreamDestroy(s2));
      }
      if (it > 0) {
        th2d.push_back(a);
        td2h.push_back(b);
        if (c > 0) tbi.push_back(c);
      }
    }
    auto sa = stats(th2d), sb = stats(td2h);
    if (!first) std::printf(",\n");
    first = false;
    std::printf("   {\"mode\": \"%s\", \"mib\": %zu, \"h2d_gbps_median\": %.3f, \"h2d_gbps_best\": %.3f, "
                "\"d2h_gbps_median\": %.3f, \"d2h_gbps_best\": %.3f",
                mode, mib, bytes / sa.median / 1e9, bytes / sa.best / 1e9, bytes / sb.median / 1e9,
                bytes / sb.best / 1e9);
    if (!tbi.empty()) {
      auto sc = stats(tbi);
      std::printf(", \"bidir_total_gbps_median\": %.3f, \"bidir_total_gbps_best\": %.3f", 2.0 * bytes / sc.median / 1e9,
                  2.0 * bytes / sc.best / 1e9);
    }
    std::printf("}");
    std::fflush(stdout);
    if (m == "pinned") {
      (void)hipHostFree(h1);
      (void)hipHostFree(h2);
    } else {
      if (m == "registered") {
        (void)hipHostUnregister(h1);
        (void)hipHostUnregister(h2);
      }
      std::free(h1);
      std::free(h2);
    }
  }
  (void)hipFree(d1);
  (void)hipFree(d2);
}

// ----------------------------------------------------------------------------- gate kernels

template <class T>
struct Vec2;
template <>
struct Vec2<float> {
  using type = float2;
};
template <>
struct Vec2<double> {
  using type = double2;
};

template <class T>
struct M2 {
  T m[8];  // m00 re, im, m01 re, im, m10 re, im, m11 re, im
};

template <class T>
__global__ void k_1q(typename Vec2<T>::type* psi, size_t half, int q, M2<T> g) {
  const size_t stride = size_t(1) << q;
  for (size_t i = blockIdx.x * size_t(blockDim.x) + threadIdx.x; i < half; i += size_t(gridDim.x) * blockDim.x) {
    const size_t i0 = ((i >> q) << (q + 1)) | (i & (stride - 1));
    const auto a = psi[i0];
    const auto b = psi[i0 + stride];
    typename Vec2<T>::type na, nb;
    na.x = g.m[0] * a.x - g.m[1] * a.y + g.m[2] * b.x - g.m[3] * b.y;
    na.y = g.m[0] * a.y + g.m[1] * a.x + g.m[2] * b.y + g.m[3] * b.x;
    nb.x = g.m[4] * a.x - g.m[5] * a.y + g.m[6] * b.x - g.m[7] * b.y;
    nb.y = g.m[4] * a.y + g.m[5] * a.x + g.m[6] * b.y + g.m[7] * b.x;
    psi[i0] = na;
    psi[i0 + stride] = nb;
  }
}

struct Targets {
  int t[5];
  unsigned long long off[32];
};

template <class T, int K>
__global__ void k_kq(typename Vec2<T>::type* psi, size_t ngroups, Targets tg, const T* mre, const T* mim) {
  constexpr int D = 1 << K;
  __shared__ T sre[D * D], sim[D * D];
  for (int i = threadIdx.x; i < D * D; i += blockDim.x) {
    sre[i] = mre[i];
    sim[i] = mim[i];
  }
  __syncthreads();
  for (size_t gi = blockIdx.x * size_t(blockDim.x) + threadIdx.x; gi < ngroups;
       gi += size_t(gridDim.x) * blockDim.x) {
    size_t base = gi;
#pragma unroll
    for (int j = 0; j < K; ++j) {
      const int t = tg.t[j];
      base = ((base >> t) << (t + 1)) | (base & ((size_t(1) << t) - 1));
    }
    typename Vec2<T>::type v[D];
#pragma unroll
    for (int r = 0; r < D; ++r) v[r] = psi[base + tg.off[r]];
#pragma unroll
    for (int r = 0; r < D; ++r) {
      T wr = 0, wi = 0;
#pragma unroll
      for (int c = 0; c < D; ++c) {
        wr += sre[r * D + c] * v[c].x - sim[r * D + c] * v[c].y;
        wi += sre[r * D + c] * v[c].y + sim[r * D + c] * v[c].x;
      }
      typename Vec2<T>::type w;
      w.x = wr;
      w.y = wi;
      psi[base + tg.off[r]] = w;
    }
  }
}

template <class T>
struct DevGate {
  std::vector<int> targets;
  std::vector<cd> exact;
  M2<T> m2;
  Targets tg;
  T *mre = nullptr, *mim = nullptr;
};

template <class T>
static DevGate<T> make_dev_gate(const std::vector<int>& targets, uint64_t seed) {
  DevGate<T> g;
  g.targets = targets;
  const int k = int(targets.size()), d = 1 << k;
  g.exact = qgref::random_unitary(d, seed);
  std::vector<T> re, im;
  for (const cd& x : g.exact) {
    re.push_back(T(x.real()));
    im.push_back(T(x.imag()));
  }
  if (k == 1)
    for (int i = 0; i < 4; ++i) {
      g.m2.m[2 * i] = re[i];
      g.m2.m[2 * i + 1] = im[i];
    }
  const auto off = qgref::target_offsets(targets);
  for (int j = 0; j < k; ++j) g.tg.t[j] = targets[j];
  for (int r = 0; r < d; ++r) g.tg.off[r] = off[r];
  HIP_OK(hipMalloc(&g.mre, d * d * sizeof(T)));
  HIP_OK(hipMalloc(&g.mim, d * d * sizeof(T)));
  HIP_OK(hipMemcpy(g.mre, re.data(), d * d * sizeof(T), hipMemcpyHostToDevice));
  HIP_OK(hipMemcpy(g.mim, im.data(), d * d * sizeof(T), hipMemcpyHostToDevice));
  return g;
}

template <class T>
static void launch(typename Vec2<T>::type* psi, int n, bool specialised, const DevGate<T>& g) {
  const int k = int(g.targets.size());
  const int block = 256;
  if (specialised) {
    const size_t half = size_t(1) << (n - 1);
    const unsigned grid = unsigned(std::min<size_t>((half + block - 1) / block, 1u << 20));
    k_1q<T><<<grid, block>>>(psi, half, g.targets[0], g.m2);
    return;
  }
  const size_t ngroups = size_t(1) << (n - k);
  const unsigned grid = unsigned(std::min<size_t>((ngroups + block - 1) / block, 1u << 20));
  switch (k) {
    case 1: k_kq<T, 1><<<grid, block>>>(psi, ngroups, g.tg, g.mre, g.mim); break;
    case 2: k_kq<T, 2><<<grid, block>>>(psi, ngroups, g.tg, g.mre, g.mim); break;
    case 3: k_kq<T, 3><<<grid, block>>>(psi, ngroups, g.tg, g.mre, g.mim); break;
    case 4: k_kq<T, 4><<<grid, block>>>(psi, ngroups, g.tg, g.mre, g.mim); break;
    case 5: k_kq<T, 5><<<grid, block>>>(psi, ngroups, g.tg, g.mre, g.mim); break;
  }
}

// Same matrix (same seed), targets shifted so the highest is nv-1 if necessary.
static std::vector<int> verify_targets(std::vector<int> t, int nv) {
  const int hi = *std::max_element(t.begin(), t.end());
  if (hi >= nv)
    for (int& x : t) x -= hi - (nv - 1);
  return t;
}

template <class T>
static double verify_gpu(bool specialised, const DevGate<T>& g, int nv) {
  using V = typename Vec2<T>::type;
  const size_t dim = size_t(1) << nv;
  std::vector<cd> ref(dim);
  std::vector<V> h(dim);
  for (size_t i = 0; i < dim; ++i) {
    ref[i] = cd(qgref::hash_unit(5 * i + 1), qgref::hash_unit(5 * i + 2));
    h[i].x = T(ref[i].real());
    h[i].y = T(ref[i].imag());
  }
  V* d;
  HIP_OK(hipMalloc(&d, dim * sizeof(V)));
  HIP_OK(hipMemcpy(d, h.data(), dim * sizeof(V), hipMemcpyHostToDevice));
  launch<T>(d, nv, specialised, g);
  HIP_OK(hipGetLastError());
  HIP_OK(hipMemcpy(h.data(), d, dim * sizeof(V), hipMemcpyDeviceToHost));
  (void)hipFree(d);
  qgref::apply_reference(ref, nv, g.targets, g.exact);
  double err = 0;
  for (size_t i = 0; i < dim; ++i) err = std::max(err, std::abs(cd(h[i].x, h[i].y) - ref[i]));
  return err;
}

template <class T>
static void kernels(const char* prec, int n, int reps, bool& first) {
  using V = typename Vec2<T>::type;
  const size_t dim = size_t(1) << n;
  const double state_bytes = double(dim) * sizeof(V);
  V* psi;
  HIP_OK(hipMalloc(&psi, dim * sizeof(V)));
  {  // deterministic init on host in slices, then normalise implicitly (norm only reported)
    const size_t slice = size_t(1) << 24;
    std::vector<V> h(slice);
    for (size_t s0 = 0; s0 < dim; s0 += slice) {
      const size_t len = std::min(slice, dim - s0);
      for (size_t i = 0; i < len; ++i) {
        h[i].x = T(qgref::hash_unit(2 * (s0 + i)) / std::sqrt(double(dim)));
        h[i].y = T(qgref::hash_unit(2 * (s0 + i) + 1) / std::sqrt(double(dim)));
      }
      HIP_OK(hipMemcpy(psi + s0, h.data(), len * sizeof(V), hipMemcpyHostToDevice));
    }
  }
  struct Var {
    bool spec;
    std::vector<int> t;
  };
  std::vector<Var> vars;
  for (int q : {0, 1, 4, 8, 12, 16, 20, n - 1})
    if (q < n) vars.push_back({true, {q}});
  for (int k = 1; k <= 5; ++k) {
    std::vector<int> lo, hi;
    for (int j = 0; j < k; ++j) {
      lo.push_back(j);
      hi.push_back(n - k + j);
    }
    vars.push_back({false, lo});
    vars.push_back({false, hi});
  }
  hipEvent_t e0, e1;
  HIP_OK(hipEventCreate(&e0));
  HIP_OK(hipEventCreate(&e1));
  uint64_t seed = 777;
  for (const Var& v : vars) {
    const int nv = 16;
    DevGate<T> gv = make_dev_gate<T>(verify_targets(v.t, nv), seed);
    const double verr = verify_gpu<T>(v.spec, gv, nv);
    (void)hipFree(gv.mre);
    (void)hipFree(gv.mim);
    DevGate<T> g = make_dev_gate<T>(v.t, seed++);
    std::vector<double> times;
    for (int it = 0; it <= reps; ++it) {
      HIP_OK(hipEventRecord(e0, nullptr));
      launch<T>(psi, n, v.spec, g);
      HIP_OK(hipEventRecord(e1, nullptr));
      HIP_OK(hipEventSynchronize(e1));
      HIP_OK(hipGetLastError());
      float ms = 0;
      HIP_OK(hipEventElapsedTime(&ms, e0, e1));
      if (it > 0) times.push_back(ms / 1e3);
    }
    auto st = stats(times);
    const int k = int(v.t.size()), d = 1 << k;
    const double flops = double(dim >> k) * d * d * 8.0;
    std::string tg = "[";
    for (size_t j = 0; j < v.t.size(); ++j) tg += std::to_string(v.t[j]) + (j + 1 < v.t.size() ? "," : "");
    tg += "]";
    if (!first) std::printf(",\n");
    first = false;
    std::printf("   {\"precision\": \"%s\", \"qubits\": %d, \"kind\": \"%s\", \"k\": %d, \"targets\": %s, "
                "\"median_s\": %.6f, \"best_s\": %.6f, \"eff_gbps_median\": %.2f, \"eff_gbps_best\": %.2f, "
                "\"gflops_median\": %.1f, \"verify_max_abs_err\": %.3e}",
                prec, n, v.spec ? "1q" : "kq", k, tg.c_str(), st.median, st.best, 2 * state_bytes / st.median / 1e9,
                2 * state_bytes / st.best / 1e9, flops / st.median / 1e9, verr);
    std::fflush(stdout);
    (void)hipFree(g.mre);
    (void)hipFree(g.mim);
  }
  (void)hipFree(psi);
}

int main(int argc, char** argv) {
  const int reps = int(qgbench::arg_int(argc, argv, "--reps", 5));
  const int max_qubits = int(qgbench::arg_int(argc, argv, "--max-qubits", 30));
  const double vram_fraction = std::atof(qgbench::arg_str(argc, argv, "--vram-fraction", "0.6"));
  std::stringstream ss(qgbench::arg_str(argc, argv, "--transfer-mib", "64,256,1024"));

  int count = 0;
  if (hipGetDeviceCount(&count) != hipSuccess || count == 0) {
    std::printf("{\"tool\": \"gpu_bench\", \"error\": \"no HIP device\"}\n");
    return 1;
  }
  size_t free_b = 0, total_b = 0;
  HIP_OK(hipMemGetInfo(&free_b, &total_b));
  std::printf("{\n \"tool\": \"gpu_bench\",\n \"device0\": %s,\n \"reps\": %d,\n \"vram_fraction\": %.2f,\n",
              device_json(0).c_str(), reps, vram_fraction);

  std::printf(" \"transfers\": [\n");
  bool first = true;
  for (std::string tok; std::getline(ss, tok, ',');) transfers(std::stoul(tok), reps, first);
  std::printf("\n ],\n");

  {  // device-to-device copy bandwidth
    const size_t bytes = size_t(1) << 30;
    void *a, *b;
    HIP_OK(hipMalloc(&a, bytes));
    HIP_OK(hipMalloc(&b, bytes));
    HIP_OK(hipMemset(a, 0, bytes));
    std::vector<double> t;
    for (int it = 0; it <= reps; ++it) {
      const double x = time_copy(b, a, bytes, hipMemcpyDeviceToDevice);
      if (it > 0) t.push_back(x);
    }
    auto st = stats(t);
    std::printf(" \"d2d_copy\": {\"bytes\": %zu, \"rw_gbps_median\": %.2f, \"rw_gbps_best\": %.2f},\n", bytes,
                2.0 * bytes / st.median / 1e9, 2.0 * bytes / st.best / 1e9);
    (void)hipFree(a);
    (void)hipFree(b);
  }

  HIP_OK(hipMemGetInfo(&free_b, &total_b));
  auto pick = [&](size_t amp_bytes) {
    int n = 14;
    while (n + 1 <= max_qubits && double(size_t(1) << (n + 1)) * amp_bytes <= vram_fraction * double(free_b)) ++n;
    return n;
  };
  const int n32 = pick(sizeof(float2)), n64 = pick(sizeof(double2));
  std::printf(" \"free_vram_before_kernels\": %zu,\n \"kernels\": [\n", free_b);
  first = true;
  kernels<float>("f32", n32, reps, first);
  kernels<double>("f64", n64, reps, first);
  std::printf("\n ]\n}\n");
  return 0;
}
