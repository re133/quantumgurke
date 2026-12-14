#include <nanobind/nanobind.h>

#include <chrono>
#include <memory>
#include <stdexcept>
#include <vector>
#ifdef QG_HIGHWAY
#include <hwy/targets.h>
#endif
#ifdef QG_HWLOC
#include <hwloc.h>
#include <hwloc/cpukinds.h>
#endif

namespace nb = nanobind;
namespace qg {
#ifdef QG_HWLOC
nb::list cpus(hwloc_const_bitmap_t mask) {
    nb::list ids;
    for (int i = hwloc_bitmap_first(mask); i >= 0; i = hwloc_bitmap_next(mask, i))
        ids.append(i);
    return ids;
}
#endif

nb::dict topology() {
    nb::dict out;
#ifdef QG_HIGHWAY
    nb::list targets;
    for (auto target : hwy::SupportedAndGeneratedTargets())
        targets.append(hwy::TargetName(target));
    out["highway"] = targets;
#endif
#ifdef QG_HWLOC
    hwloc_topology_t t;
    if (hwloc_topology_init(&t) != 0)
        return out;
    std::unique_ptr<hwloc_topology, decltype(&hwloc_topology_destroy)> guard(
        t, hwloc_topology_destroy);
    hwloc_topology_set_io_types_filter(t, HWLOC_TYPE_FILTER_KEEP_NONE);
    if (hwloc_topology_load(t) != 0)
        return out;
    out["source"] = "hwloc";
    out["cores"] = hwloc_get_nbobjs_by_type(t, HWLOC_OBJ_CORE);
    out["threads"] = hwloc_get_nbobjs_by_type(t, HWLOC_OBJ_PU);
    nb::list caches, kinds;
    for (auto type : {HWLOC_OBJ_L1CACHE, HWLOC_OBJ_L2CACHE, HWLOC_OBJ_L3CACHE}) {
        hwloc_obj_t obj = nullptr;
        while ((obj = hwloc_get_next_obj_by_type(t, type, obj))) {
            nb::dict d;
            d["level"] = obj->attr->cache.depth;
            d["bytes"] = obj->attr->cache.size;
            d["cpus"] = cpus(obj->cpuset);
            caches.append(d);
        }
    }
    out["caches"] = caches;
    auto mask = hwloc_bitmap_alloc();
    std::unique_ptr<hwloc_bitmap_s, decltype(&hwloc_bitmap_free)> bitmap(mask, hwloc_bitmap_free);
    for (int i = 0; mask && i < hwloc_cpukinds_get_nr(t, 0); ++i) {
        int efficiency;
        unsigned n;
        hwloc_info_s *info;
        if (hwloc_cpukinds_get_info(t, i, mask, &efficiency, &n, &info, 0))
            continue;
        nb::dict kind;
        kind["cpus"] = cpus(mask);
        kind["efficiency"] = efficiency;
        for (unsigned j = 0; j < n; ++j)
            kind[info[j].name] = info[j].value;
        kinds.append(kind);
    }
    out["kinds"] = kinds;
#endif
    return out;
}

// Single-thread in-place passes. Count both reads and writes, matching D-011.
double throughput(size_t bytes, bool hadamard) {
    if (bytes < 4096 || bytes > (256u << 20))
        throw std::invalid_argument("invalid probe size");
    std::vector<float> state(bytes / sizeof(float), 1.0f);
    using clock = std::chrono::steady_clock;
    const auto start = clock::now();
    double elapsed;
    size_t passes = 0;
    do {
        if (hadamard) {
            for (size_t i = 0; i + 3 < state.size(); i += 4) {
                for (size_t j = i; j < i + 2; ++j) {
                    const float a = state[j], b = state[j + 2];
                    state[j] = (a + b) * 0.70710678f;
                    state[j + 2] = (a - b) * 0.70710678f;
                }
            }
        } else {
            for (float &x : state)
                x = 1.0f - x;
        }
        ++passes;
        elapsed = std::chrono::duration<double>(clock::now() - start).count();
    } while (elapsed < 1.0);
    if (!(state[0] >= 0))
        throw std::runtime_error("invalid probe result");
    return 2.0 * state.size() * sizeof(float) * passes / elapsed;
}
} // namespace qg

NB_MODULE(_native, m) {
    m.def("topology", &qg::topology);
    m.def("throughput", &qg::throughput, nb::call_guard<nb::gil_scoped_release>());
}
