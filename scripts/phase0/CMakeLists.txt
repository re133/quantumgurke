# Phase 0 measurement programs (throwaway; not the QuantumGurke build).
# CPU part builds on x86-64 and aarch64 (Raspberry Pi 5). HIP part only if ROCm is found.
cmake_minimum_required(VERSION 3.24)
project(qg_phase0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_CXX_FLAGS_RELEASE "-O3")

find_package(OpenMP REQUIRED COMPONENTS CXX)
find_package(LAPACK)

# SIMD build variants. "base" is the portable release floor of the masterplan
# (x86-64: SSE4.2 = x86-64-v2; aarch64: NEON is part of armv8-a).
if(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64")
  set(QG_VARIANTS base v3 native)
  set(QG_FLAGS_base "-march=x86-64-v2")
  set(QG_FLAGS_v3 "-march=x86-64-v3")
  set(QG_FLAGS_native "-march=native")
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "aarch64|arm64")
  set(QG_VARIANTS base native)
  set(QG_FLAGS_base "-march=armv8-a")
  set(QG_FLAGS_native "-mcpu=native")
else()
  set(QG_VARIANTS base)
  set(QG_FLAGS_base "")
endif()

set(QG_BUILD_INFO "")
foreach(v IN LISTS QG_VARIANTS)
  separate_arguments(_flags UNIX_COMMAND "${QG_FLAGS_${v}}")
  foreach(tool mem_bw sv_kernel)
    add_executable(${tool}_${v} cpp/${tool}.cpp)
    target_compile_options(${tool}_${v} PRIVATE ${_flags})
    target_link_libraries(${tool}_${v} PRIVATE OpenMP::OpenMP_CXX)
  endforeach()
  string(APPEND QG_BUILD_INFO "\"${v}\": \"-O3 ${QG_FLAGS_${v}} ${OpenMP_CXX_FLAGS}\", ")
endforeach()

# Plain system LAPACK/BLAS (on CachyOS: reference LAPACK 3.12; on Raspberry Pi OS often OpenBLAS).
find_library(QG_SYSTEM_LAPACK NAMES lapack)
find_library(QG_SYSTEM_BLAS NAMES blas openblas)
if(QG_SYSTEM_LAPACK AND QG_SYSTEM_BLAS)
  add_executable(svd_lapack_system cpp/svd_lapack.cpp)
  target_compile_options(svd_lapack_system PRIVATE ${QG_FLAGS_base})
  target_link_libraries(svd_lapack_system PRIVATE ${QG_SYSTEM_LAPACK} ${QG_SYSTEM_BLAS} OpenMP::OpenMP_CXX)
endif()

# Whatever FindLAPACK prefers (may be MKL or OpenBLAS).
if(LAPACK_FOUND)
  add_executable(svd_lapack cpp/svd_lapack.cpp)
  target_compile_options(svd_lapack PRIVATE ${QG_FLAGS_base})
  target_link_libraries(svd_lapack PRIVATE ${LAPACK_LIBRARIES} OpenMP::OpenMP_CXX)
endif()

# ----------------------------------------------------------------------------- HIP (optional)
option(QG_BENCH_HIP "Build the HIP/ROCm measurement programs" ON)
set(QG_HIP_BUILT OFF)
if(QG_BENCH_HIP)
  include(CheckLanguage)
  check_language(HIP)
  if(CMAKE_HIP_COMPILER)
    enable_language(HIP)
    find_package(hip CONFIG)
    find_package(rocblas CONFIG)
    find_package(rocsolver CONFIG)
    if(hip_FOUND AND rocblas_FOUND AND rocsolver_FOUND)
      set(QG_HIP_BUILT ON)
      set(CMAKE_HIP_FLAGS_RELEASE "-O3")
      foreach(tool rocm_check gpu_bench svd_gpu pin_probe)
        add_executable(${tool} hip/${tool}.hip)
        set_source_files_properties(hip/${tool}.hip PROPERTIES LANGUAGE HIP)
        target_link_libraries(${tool} PRIVATE hip::host roc::rocblas roc::rocsolver)
      endforeach()
      if(LAPACK_FOUND)
        target_link_libraries(rocm_check PRIVATE ${LAPACK_LIBRARIES})
      endif()
    endif()
  endif()
endif()

string(REPLACE "\"" "\\\"" _lapack_libs "${LAPACK_LIBRARIES}")
file(WRITE ${CMAKE_BINARY_DIR}/build_info.json
  "{\"cxx_compiler\": \"${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}\", "
  "\"system_processor\": \"${CMAKE_SYSTEM_PROCESSOR}\", "
  "\"variant_flags\": {${QG_BUILD_INFO}\"_\": \"\"}, "
  "\"lapack_found\": \"${LAPACK_FOUND}\", \"lapack_libraries\": \"${_lapack_libs}\", "
  "\"system_lapack\": \"${QG_SYSTEM_LAPACK}\", \"system_blas\": \"${QG_SYSTEM_BLAS}\", "
  "\"hip_built\": \"${QG_HIP_BUILT}\", \"hip_compiler\": \"${CMAKE_HIP_COMPILER}\", "
  "\"hip_compiler_version\": \"${CMAKE_HIP_COMPILER_VERSION}\", "
  "\"hip_architectures\": \"${CMAKE_HIP_ARCHITECTURES}\", \"hip_flags\": \"-O3 ${CMAKE_HIP_FLAGS}\"}\n")
