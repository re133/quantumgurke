// Phase 0 HIP helpers.
#pragma once

#include <hip/hip_runtime.h>

#include <cstdio>
#include <cstdlib>
#include <string>

#define HIP_OK(expr)                                                                          \
  do {                                                                                        \
    hipError_t _e = (expr);                                                                   \
    if (_e != hipSuccess) {                                                                   \
      std::printf("{\"error\": \"%s failed: %s\", \"line\": %d}\n", #expr, hipGetErrorString(_e), \
                  __LINE__);                                                                  \
      std::exit(4);                                                                           \
    }                                                                                         \
  } while (0)

inline std::string json_escape(const char* s) {
  std::string out;
  for (; *s; ++s) {
    if (*s == '"' || *s == '\\') out += '\\';
    if (static_cast<unsigned char>(*s) >= 0x20) out += *s;
  }
  return out;
}

// Device description as a JSON object (no trailing newline).
inline std::string device_json(int dev) {
  hipDeviceProp_t p;
  HIP_OK(hipGetDeviceProperties(&p, dev));
  size_t free_b = 0, total_b = 0;
  HIP_OK(hipMemGetInfo(&free_b, &total_b));
  int runtime = 0, driver = 0;
  (void)hipRuntimeGetVersion(&runtime);
  (void)hipDriverGetVersion(&driver);
  char buf[1024];
  std::snprintf(buf, sizeof buf,
                "{\"name\": \"%s\", \"arch\": \"%s\", \"total_mem\": %zu, \"free_mem\": %zu, "
                "\"compute_units\": %d, \"clock_khz\": %d, \"mem_clock_khz\": %d, \"mem_bus_width\": %d, "
                "\"hip_runtime_version\": %d, \"hip_driver_version\": %d}",
                json_escape(p.name).c_str(), json_escape(p.gcnArchName).c_str(), total_b, free_b,
                p.multiProcessorCount, p.clockRate, p.memoryClockRate, p.memoryBusWidth, runtime, driver);
  return buf;
}
