// CPU SVD timing against whatever LAPACK this binary is linked to (recorded by the driver).
// Complex single (c) and double (z), routines gesdd and gesvd, jobz/jobu = 'S' (thin U, V^H),
// which is what an MPS two-site update needs. Square random matrices with fixed seeds.
// Reconstruction error ||A - U S V^H||_F / ||A||_F is checked for n <= 512.

#include "bench_util.hpp"

#include <cmath>
#include <complex>
#include <random>
#include <sstream>

using namespace qgbench;
using cf = std::complex<float>;
using cd = std::complex<double>;

extern "C" {
void cgesdd_(const char* jobz, const int* m, const int* n, cf* a, const int* lda, float* s, cf* u, const int* ldu,
             cf* vt, const int* ldvt, cf* work, const int* lwork, float* rwork, int* iwork, int* info, size_t);
void zgesdd_(const char* jobz, const int* m, const int* n, cd* a, const int* lda, double* s, cd* u,
             const int* ldu, cd* vt, const int* ldvt, cd* work, const int* lwork, double* rwork, int* iwork,
             int* info, size_t);
void cgesvd_(const char* jobu, const char* jobvt, const int* m, const int* n, cf* a, const int* lda, float* s,
             cf* u, const int* ldu, cf* vt, const int* ldvt, cf* work, const int* lwork, float* rwork, int* info,
             size_t, size_t);
void zgesvd_(const char* jobu, const char* jobvt, const int* m, const int* n, cd* a, const int* lda, double* s,
             cd* u, const int* ldu, cd* vt, const int* ldvt, cd* work, const int* lwork, double* rwork, int* info,
             size_t, size_t);
}

template <class C, class R>
static int call_svd(const std::string& routine, int n, C* a, R* s, C* u, C* vt) {
  int info = 0, lwork = -1;
  C wq;
  std::vector<R> rwork(size_t(5) * n * n + 7 * size_t(n));
  std::vector<int> iwork(8 * size_t(n));
  const char job = 'S';
  auto dispatch = [&](C* work, int lw) {
    if constexpr (std::is_same_v<C, cf>) {
      if (routine == "gesdd")
        cgesdd_(&job, &n, &n, a, &n, s, u, &n, vt, &n, work, &lw, rwork.data(), iwork.data(), &info, 1);
      else
        cgesvd_(&job, &job, &n, &n, a, &n, s, u, &n, vt, &n, work, &lw, rwork.data(), &info, 1, 1);
    } else {
      if (routine == "gesdd")
        zgesdd_(&job, &n, &n, a, &n, s, u, &n, vt, &n, work, &lw, rwork.data(), iwork.data(), &info, 1);
      else
        zgesvd_(&job, &job, &n, &n, a, &n, s, u, &n, vt, &n, work, &lw, rwork.data(), &info, 1, 1);
    }
  };
  dispatch(&wq, lwork);
  if (info != 0) return info;
  lwork = int(std::real(wq)) + 1;
  std::vector<C> work(lwork);
  dispatch(work.data(), lwork);
  return info;
}

template <class C, class R>
static void bench(const char* type, const std::string& routine, int n, int reps, bool& first) {
  std::mt19937_64 rng(1000 + n);
  std::normal_distribution<double> nd;
  std::vector<C> a0(size_t(n) * n);
  for (auto& x : a0) x = C(R(nd(rng)), R(nd(rng)));
  std::vector<C> a(a0.size()), u(a0.size()), vt(a0.size());
  std::vector<R> s(n);
  std::vector<double> times;
  int info = 0;
  for (int it = 0; it <= reps; ++it) {
    a = a0;  // LAPACK destroys A
    const double t0 = now_s();
    info = call_svd<C, R>(routine, n, a.data(), s.data(), u.data(), vt.data());
    const double t = now_s() - t0;
    if (info != 0) break;
    if (it > 0) times.push_back(t);
  }
  double rel_err = -1.0;
  if (info == 0 && n <= 512) {  // column-major: A(i,j) = sum_k U(i,k) s_k VT(k,j)
    double num = 0, den = 0;
    for (int j = 0; j < n; ++j)
      for (int i = 0; i < n; ++i) {
        cd acc = 0;
        for (int k = 0; k < n; ++k)
          acc += cd(u[size_t(k) * n + i]) * double(s[k]) * cd(vt[size_t(j) * n + k]);
        const cd ref = cd(a0[size_t(j) * n + i]);
        num += std::norm(acc - ref);
        den += std::norm(ref);
      }
    rel_err = std::sqrt(num / den);
  }
  if (!first) std::printf(",\n");
  first = false;
  if (info != 0 || times.empty()) {
    std::printf("  {\"type\": \"%s\", \"routine\": \"%s\", \"n\": %d, \"info\": %d}", type, routine.c_str(), n, info);
    return;
  }
  Stats st = stats(times);
  std::printf("  {\"type\": \"%s\", \"routine\": \"%s\", \"n\": %d, \"median_s\": %.6f, \"best_s\": %.6f, "
              "\"rel_reconstruction_err\": %.3e, \"s_max\": %.6e, \"s_min\": %.6e}",
              type, routine.c_str(), n, st.median, st.best, rel_err, double(s[0]), double(s[n - 1]));
  std::fflush(stdout);
}

int main(int argc, char** argv) {
  std::stringstream sizes(arg_str(argc, argv, "--sizes", "128,256,512"));
  const int reps = int(arg_int(argc, argv, "--reps", 3));
  std::vector<int> ns;
  for (std::string tok; std::getline(sizes, tok, ',');) ns.push_back(std::stoi(tok));
  std::printf("{\n \"tool\": \"svd_lapack\",\n \"reps\": %d,\n \"results\": [\n", reps);
  bool first = true;
  for (int n : ns)
    for (const char* r : {"gesdd", "gesvd"}) {
      bench<cf, float>("c64", r, n, reps, first);
      bench<cd, double>("c128", r, n, reps, first);
    }
  std::printf("\n ]\n}\n");
  return 0;
}
