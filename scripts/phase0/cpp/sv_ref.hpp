// Shared reference helpers for the Phase 0 kernel benchmarks (CPU and HIP).
// Qubit q <-> bit q of the amplitude index (little-endian, DECISIONS.md D-003).
#pragma once

#include <cmath>
#include <complex>
#include <cstdint>
#include <random>
#include <vector>

namespace qgref {

using cd = std::complex<double>;

// Haar-ish random unitary (row-major, d x d) via Gram-Schmidt with one re-orthogonalisation.
inline std::vector<cd> random_unitary(int d, uint64_t seed) {
  std::mt19937_64 rng(seed);
  std::normal_distribution<double> nd(0.0, 1.0);
  std::vector<cd> m(size_t(d) * d);
  for (auto& x : m) x = cd(nd(rng), nd(rng));
  for (int c = 0; c < d; ++c) {
    for (int pass = 0; pass < 2; ++pass) {
      for (int p = 0; p < c; ++p) {
        cd dot = 0;
        for (int r = 0; r < d; ++r) dot += std::conj(m[r * d + p]) * m[r * d + c];
        for (int r = 0; r < d; ++r) m[r * d + c] -= dot * m[r * d + p];
      }
    }
    double nrm = 0;
    for (int r = 0; r < d; ++r) nrm += std::norm(m[r * d + c]);
    nrm = std::sqrt(nrm);
    for (int r = 0; r < d; ++r) m[r * d + c] /= nrm;
  }
  return m;
}

// Offsets of the 2^k basis states of the (ascending) targets: bit j of r -> qubit targets[j].
inline std::vector<size_t> target_offsets(const std::vector<int>& targets) {
  const int k = int(targets.size());
  std::vector<size_t> off(size_t(1) << k);
  for (size_t r = 0; r < off.size(); ++r) {
    size_t o = 0;
    for (int j = 0; j < k; ++j)
      if (r >> j & 1) o |= size_t(1) << targets[j];
    off[r] = o;
  }
  return off;
}

// Naive reference: apply the d x d matrix m to every group whose target bits are zero.
inline void apply_reference(std::vector<cd>& psi, int n, const std::vector<int>& targets,
                            const std::vector<cd>& m) {
  const int d = 1 << targets.size();
  size_t tmask = 0;
  for (int t : targets) tmask |= size_t(1) << t;
  const std::vector<size_t> off = target_offsets(targets);
  std::vector<cd> v(d);
  for (size_t idx = 0; idx < (size_t(1) << n); ++idx) {
    if (idx & tmask) continue;
    for (int r = 0; r < d; ++r) v[r] = psi[idx + off[r]];
    for (int r = 0; r < d; ++r) {
      cd w = 0;
      for (int c = 0; c < d; ++c) w += m[size_t(r) * d + c] * v[c];
      psi[idx + off[r]] = w;
    }
  }
}

// Deterministic pseudo-random value in [-1, 1) (splitmix64).
inline double hash_unit(uint64_t x) {
  x += 0x9E3779B97F4A7C15ull;
  x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
  x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
  x ^= x >> 31;
  return double(x >> 11) * (2.0 / 9007199254740992.0) - 1.0;
}

}  // namespace qgref
