// Statevector gate-kernel throughput (Phase 0 measurement code, not the E-SV engine).
//
// Measures one full state pass for
//   * a specialised 1-qubit kernel (2x2 complex matrix) on various target qubits,
//   * a generic dense k-qubit kernel (k = 1..5, 2^k x 2^k matrix) on low and high targets,
// in complex64 (f32) or complex128 (f64). Qubit q <-> bit q of the amplitude index
// (little-endian, same as Qiskit/Aer; see DECISIONS.md D-003).
//
// Every kernel variant is first checked against a naive double-precision reference
// implementation on a small random state; the maximum absolute deviation is reported.
// The big state is initialised in a parallel first-touch loop; one warm-up pass per
// variant is discarded. Output: one JSON document on stdout.

#include "bench_util.hpp"
#include "sv_ref.hpp"

#include <cmath>
#include <complex>
#include <cstdint>
#include <random>

using namespace qgbench;
using qgref::cd;
using qgref::hash_unit;

template <class T>
struct Gate {
  int k = 1, d = 2;
  std::vector<int> targets;  // ascending
  std::vector<size_t> off;   // offset of each basis state of the k targets
  std::vector<T> re, im;     // row-major d x d
  std::vector<cd> exact;     // double copy for the reference implementation
};

template <class T>
static Gate<T> make_gate(std::vector<int> targets, uint64_t seed) {
  Gate<T> g;
  std::sort(targets.begin(), targets.end());
  g.targets = targets;
  g.k = int(targets.size());
  g.d = 1 << g.k;
  g.exact = qgref::random_unitary(g.d, seed);
  for (const cd& x : g.exact) {
    g.re.push_back(T(x.real()));
    g.im.push_back(T(x.imag()));
  }
  g.off = qgref::target_offsets(targets);
  return g;
}

// Specialised single-qubit kernel. psi is interleaved (re, im).
template <class T>
static void apply_1q(T* psi, int n, int q, const Gate<T>& g) {
  const size_t half = size_t(1) << (n - 1);
  const size_t stride = size_t(1) << q;
  const T m00r = g.re[0], m00i = g.im[0], m01r = g.re[1], m01i = g.im[1];
  const T m10r = g.re[2], m10i = g.im[2], m11r = g.re[3], m11i = g.im[3];
  if (stride >= 16) {
    const size_t L = std::min(stride, size_t(2048));
    const size_t ntiles = half / L;
#pragma omp parallel for schedule(static)
    for (size_t t = 0; t < ntiles; ++t) {
      const size_t i = t * L;
      const size_t i0 = ((i >> q) << (q + 1)) | (i & (stride - 1));
      T* __restrict a = psi + 2 * i0;
      T* __restrict b = psi + 2 * (i0 + stride);
#pragma omp simd
      for (size_t j = 0; j < L; ++j) {
        const T ar = a[2 * j], ai = a[2 * j + 1], br = b[2 * j], bi = b[2 * j + 1];
        a[2 * j] = m00r * ar - m00i * ai + m01r * br - m01i * bi;
        a[2 * j + 1] = m00r * ai + m00i * ar + m01r * bi + m01i * br;
        b[2 * j] = m10r * ar - m10i * ai + m11r * br - m11i * bi;
        b[2 * j + 1] = m10r * ai + m10i * ar + m11r * bi + m11i * br;
      }
    }
  } else {
    const size_t tile = 4096;  // amplitudes per tile, multiple of 2*stride
    const size_t ntiles = (size_t(1) << n) / tile;
#pragma omp parallel for schedule(static)
    for (size_t t = 0; t < ntiles; ++t) {
      T* p = psi + 2 * t * tile;
      for (size_t blk = 0; blk < tile; blk += 2 * stride) {
        for (size_t j = 0; j < stride; ++j) {
          T* a = p + 2 * (blk + j);
          T* b = a + 2 * stride;
          const T ar = a[0], ai = a[1], br = b[0], bi = b[1];
          a[0] = m00r * ar - m00i * ai + m01r * br - m01i * bi;
          a[1] = m00r * ai + m00i * ar + m01r * bi + m01i * br;
          b[0] = m10r * ar - m10i * ai + m11r * br - m11i * bi;
          b[1] = m10r * ai + m10i * ar + m11r * bi + m11i * br;
        }
      }
    }
  }
}

// Generic dense k-qubit kernel (gather 2^k amplitudes, 2^k x 2^k mat-vec, scatter).
template <class T>
static void apply_k(T* psi, int n, const Gate<T>& g) {
  const int k = g.k, d = g.d;
  const size_t ngroups = size_t(1) << (n - k);
  const int* tg = g.targets.data();
  const size_t* off = g.off.data();
  const T* mre = g.re.data();
  const T* mim = g.im.data();
#pragma omp parallel for schedule(static)
  for (size_t gi = 0; gi < ngroups; ++gi) {
    size_t base = gi;
    for (int j = 0; j < k; ++j) {
      const int t = tg[j];
      base = ((base >> t) << (t + 1)) | (base & ((size_t(1) << t) - 1));
    }
    T vr[32], vi[32];
    for (int r = 0; r < d; ++r) {
      const size_t idx = 2 * (base + off[r]);
      vr[r] = psi[idx];
      vi[r] = psi[idx + 1];
    }
    for (int r = 0; r < d; ++r) {
      T wr = 0, wi = 0;
      const T* rr = mre + size_t(r) * d;
      const T* ri = mim + size_t(r) * d;
#pragma omp simd reduction(+ : wr, wi)
      for (int c = 0; c < d; ++c) {
        wr += rr[c] * vr[c] - ri[c] * vi[c];
        wi += rr[c] * vi[c] + ri[c] * vr[c];
      }
      const size_t idx = 2 * (base + off[r]);
      psi[idx] = wr;
      psi[idx + 1] = wi;
    }
  }
}

template <class T>
static void init_state(T* psi, int n) {
  const size_t dim = size_t(1) << n;
  double nrm = 0.0;
#pragma omp parallel for schedule(static) reduction(+ : nrm)
  for (size_t i = 0; i < dim; ++i) {
    const double re = hash_unit(2 * i), im = hash_unit(2 * i + 1);
    psi[2 * i] = T(re);
    psi[2 * i + 1] = T(im);
    nrm += re * re + im * im;
  }
  const T s = T(1.0 / std::sqrt(nrm));
#pragma omp parallel for schedule(static)
  for (size_t i = 0; i < 2 * dim; ++i) psi[i] *= s;
}

template <class T>
static double norm2(const T* psi, int n) {
  double nrm = 0.0;
  const size_t len = size_t(2) << n;
#pragma omp parallel for schedule(static) reduction(+ : nrm)
  for (size_t i = 0; i < len; ++i) nrm += double(psi[i]) * double(psi[i]);
  return nrm;
}

struct Variant {
  std::string kind;  // "1q" (specialised) or "kq" (generic)
  std::vector<int> targets;
};

// Targets of the small verification state: same matrix, targets shifted down so that the
// highest one is nv-1 if necessary. The kernels only branch on stride >= 16 and on
// min(stride, 2048), both of which are preserved for nv >= 13.
static std::vector<int> verify_targets(std::vector<int> t, int nv) {
  const int hi = *std::max_element(t.begin(), t.end());
  if (hi >= nv)
    for (int& x : t) x -= hi - (nv - 1);
  return t;
}

template <class T>
static double verify(const Variant& v, int nv, uint64_t seed) {
  Gate<T> g = make_gate<T>(verify_targets(v.targets, nv), seed);
  const size_t dim = size_t(1) << nv;
  std::vector<T> psi(2 * dim);
  std::vector<cd> ref(dim);
  for (size_t i = 0; i < dim; ++i) {
    ref[i] = cd(hash_unit(7 * i + 1), hash_unit(7 * i + 2));
    psi[2 * i] = T(ref[i].real());
    psi[2 * i + 1] = T(ref[i].imag());
  }
  if (v.kind == "1q")
    apply_1q(psi.data(), nv, g.targets[0], g);
  else
    apply_k(psi.data(), nv, g);
  qgref::apply_reference(ref, nv, g.targets, g.exact);
  double err = 0.0;
  for (size_t i = 0; i < dim; ++i)
    err = std::max(err, std::abs(cd(psi[2 * i], psi[2 * i + 1]) - ref[i]));
  return err;
}

template <class T>
static int run(int argc, char** argv, const char* prec) {
  const int n = int(arg_int(argc, argv, "--qubits", 26));
  const int reps = int(arg_int(argc, argv, "--reps", 5));
  const std::string suite = arg_str(argc, argv, "--suite", "full");
  const int nv = 16;  // qubits of the verification state

  std::vector<Variant> variants;
  if (suite == "subset") {
    variants.push_back({"1q", {std::min(16, n - 1)}});
    variants.push_back({"kq", {0, 1, 2, 3}});
  } else {
    for (int q : {0, 1, 2, 3, 4, 8, 12, 16, 20, 24, n - 1})
      if (q < n && std::none_of(variants.begin(), variants.end(),
                                [&](const Variant& x) { return x.targets[0] == q; }))
        variants.push_back({"1q", {q}});
    for (int k = 1; k <= 5; ++k) {
      std::vector<int> low, high;
      for (int j = 0; j < k; ++j) {
        low.push_back(j);
        high.push_back(n - k + j);
      }
      variants.push_back({"kq", low});
      variants.push_back({"kq", high});
    }
  }

  const size_t dim = size_t(1) << n;
  const double state_bytes = double(dim) * 2 * sizeof(T);
  T* psi = static_cast<T*>(big_alloc(size_t(state_bytes)));
  const double t0 = now_s();
  init_state(psi, n);
  const double t_init = now_s() - t0;

  std::printf("{\n \"tool\": \"sv_kernel\",\n \"precision\": \"%s\",\n \"simd_build\": \"%s\",\n", prec,
              simd_build_tag());
  std::printf(" \"qubits\": %d,\n \"state_bytes\": %.0f,\n \"reps\": %d,\n \"suite\": \"%s\",\n", n,
              state_bytes, reps, suite.c_str());
  std::printf(" \"threads\": %d,\n \"thread_cpus\": %s,\n \"init_s\": %.4f,\n", num_threads(),
              json_int_list(thread_cpus()).c_str(), t_init);
  std::printf(" \"verify_qubits\": %d,\n \"variants\": [\n", nv);
  uint64_t seed = 12345;
  for (size_t vi = 0; vi < variants.size(); ++vi) {
    const Variant& v = variants[vi];
    const double verr = verify<T>(v, nv, seed);
    Gate<T> g = make_gate<T>(v.targets, seed++);
    std::vector<double> times;
    for (int it = 0; it <= reps; ++it) {
      const double a = now_s();
      if (v.kind == "1q")
        apply_1q(psi, n, v.targets[0], g);
      else
        apply_k(psi, n, g);
      const double t = now_s() - a;
      if (it > 0) times.push_back(t);
    }
    Stats st = stats(times);
    const double flops = double(dim >> g.k) * double(g.d) * double(g.d) * 8.0;
    std::string tg = "[";
    for (size_t j = 0; j < v.targets.size(); ++j)
      tg += std::to_string(v.targets[j]) + (j + 1 < v.targets.size() ? "," : "");
    tg += "]";
    std::printf("  {\"kind\": \"%s\", \"k\": %d, \"targets\": %s, \"median_s\": %.6f, \"best_s\": %.6f, "
                "\"worst_s\": %.6f, \"eff_gbps_median\": %.3f, \"eff_gbps_best\": %.3f, "
                "\"gflops_median\": %.2f, \"verify_max_abs_err\": %.3e}%s\n",
                v.kind.c_str(), g.k, tg.c_str(), st.median, st.best, st.worst, 2 * state_bytes / st.median / 1e9,
                2 * state_bytes / st.best / 1e9, flops / st.median / 1e9, verr,
                vi + 1 < variants.size() ? "," : "");
    std::fflush(stdout);
  }
  const double nrm = norm2(psi, n);
  std::printf(" ],\n \"final_norm_deviation\": %.3e\n}\n", std::abs(nrm - 1.0));
  std::free(psi);
  return 0;
}

int main(int argc, char** argv) {
  const std::string prec = arg_str(argc, argv, "--precision", "f32");
  if (prec == "f64") return run<double>(argc, argv, "f64");
  return run<float>(argc, argv, "f32");
}
