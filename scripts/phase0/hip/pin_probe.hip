// Pinning probe for E-OOC (Masterplan 5, E-OOC: "Phase 0 klärt Grenzen").
// One size per process (the Python driver checks MemAvailable against a reserve before
// each step and stops at the first failure). Modes:
//   register   : aligned_alloc + first touch + hipHostRegister   (how E-OOC would pin the state)
//   hostmalloc : hipHostMalloc                                     (fallback: pinned staging buffers)
// After a successful pin, a 1 GiB slice at the END of the buffer is copied H2D to prove the
// pinned path works across the whole range. Output: one JSON document on stdout.

#include "hip_util.hpp"
#include "../cpp/bench_util.hpp"

#include <cerrno>
#include <cstring>
#include <string>

using qgbench::now_s;

int main(int argc, char** argv) {
  const double gib = std::atof(qgbench::arg_str(argc, argv, "--gib", "1"));
  const std::string mode = qgbench::arg_str(argc, argv, "--mode", "register");
  const size_t bytes = size_t(gib * double(size_t(1) << 30));
  const size_t slice = std::min(bytes, size_t(1) << 30);

  std::printf("{\"tool\": \"pin_probe\", \"mode\": \"%s\", \"gib\": %.3f, ", mode.c_str(), gib);
  void* p = nullptr;
  double t_pin = -1, t_touch = -1;
  hipError_t err = hipSuccess;
  int saved_errno = 0;
  if (mode == "register") {
    p = qgbench::big_alloc(bytes);
    double t0 = now_s();
    char* c = static_cast<char*>(p);
#pragma omp parallel for schedule(static)
    for (size_t i = 0; i < bytes; i += 4096) c[i] = 1;
    t_touch = now_s() - t0;
    errno = 0;
    t0 = now_s();
    err = hipHostRegister(p, bytes, hipHostRegisterDefault);
    t_pin = now_s() - t0;
    saved_errno = errno;
  } else {
    errno = 0;
    const double t0 = now_s();
    err = hipHostMalloc(&p, bytes, hipHostMallocDefault);
    t_pin = now_s() - t0;
    saved_errno = errno;
    if (err == hipSuccess) {
      const double t1 = now_s();
      char* c = static_cast<char*>(p);
#pragma omp parallel for schedule(static)
      for (size_t i = 0; i < bytes; i += 4096) c[i] = 1;
      t_touch = now_s() - t1;
    }
  }
  const bool ok = (err == hipSuccess);
  std::printf("\"ok\": %s, \"hip_error\": \"%s\", \"errno\": %d, \"errno_str\": \"%s\", \"pin_s\": %.4f, "
              "\"touch_s\": %.4f",
              ok ? "true" : "false", json_escape(hipGetErrorString(err)).c_str(), saved_errno,
              json_escape(saved_errno ? std::strerror(saved_errno) : "").c_str(), t_pin, t_touch);
  if (ok) {
    void* d = nullptr;
    if (hipMalloc(&d, slice) == hipSuccess) {
      const char* src = static_cast<const char*>(p) + (bytes - slice);
      double best = 1e30;
      for (int it = 0; it < 4; ++it) {
        (void)hipDeviceSynchronize();
        const double t0 = now_s();
        hipError_t ce = hipMemcpy(d, src, slice, hipMemcpyHostToDevice);
        (void)hipDeviceSynchronize();
        const double t = now_s() - t0;
        if (ce != hipSuccess) {
          best = -1;
          break;
        }
        if (it > 0) best = std::min(best, t);
      }
      std::printf(", \"tail_slice_h2d_gbps_best\": %.3f", best > 0 ? slice / best / 1e9 : -1.0);
      (void)hipFree(d);
    }
    const double t0 = now_s();
    if (mode == "register") {
      (void)hipHostUnregister(p);
      std::printf(", \"unpin_s\": %.4f", now_s() - t0);
      std::free(p);
    } else {
      (void)hipHostFree(p);
      std::printf(", \"unpin_s\": %.4f", now_s() - t0);
    }
  } else if (mode == "register") {
    std::free(p);
  }
  std::printf("}\n");
  return ok ? 0 : 5;
}
