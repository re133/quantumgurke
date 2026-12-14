#include <cuda_runtime.h>
using DeviceProperties = cudaDeviceProp;
#define GPU(name) cuda##name
#include "probe_gpu.hpp"
