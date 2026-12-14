#include <hip/hip_runtime.h>
using DeviceProperties = hipDeviceProp_t;
#define GPU(name) hip##name
#include "probe_gpu.hpp"
