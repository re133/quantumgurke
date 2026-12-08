"""CPU measurements for Phase 0 (portable: x86-64 and aarch64).

Suites (each writes its own raw JSON as soon as it finishes):
  topology       hwloc view of the machine (L3 domains, cores, SMT siblings)
  cpu_membw      STREAM-style bandwidth incl. in-place RMW, all build variants, all threads
  cpu_stream_ref the distribution's STREAM binary (/usr/bin/stream) as an independent cross-check
  cpu_svkernel   gate-kernel throughput, full variant set, f32 and f64, per SIMD build
  cpu_placement  thread placement study (L3/CCD pinning) and thread scaling
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess

import common as C


def binary(name: str) -> str:
    return str(C.BUILD_DIR / name)


def variants() -> list[str]:
    out = []
    for v in ("base", "v3", "native"):
        if (C.BUILD_DIR / f"sv_kernel_{v}").exists():
            out.append(v)
    return out


def pick_sizes() -> dict:
    avail = C.mem_available_bytes()
    cap_state = min(8 << 30, avail // 4)
    n32 = n64 = 20
    while (1 << (n32 + 1)) * 8 <= cap_state:
        n32 += 1
    while (1 << (n64 + 1)) * 16 <= cap_state:
        n64 += 1
    mib = int(min(1024, avail / 12 / (1 << 20)))
    mib = 1 << (mib.bit_length() - 1)  # power of two
    return {"mem_available": avail, "state_cap_bytes": cap_state, "qubits_f32": n32, "qubits_f64": n64,
            "mib_per_array": mib}


def placements() -> list[dict]:
    """Thread placements from the hwloc L3 domains (masterplan: CCD pinning effect)."""
    l3 = C.l3_cpu_sets()
    cores = C.physical_core_first_threads()  # core index -> [pu, smt sibling, ...]
    first_pu = {min(pus): pus for pus in cores.values()}
    ncpu = os.cpu_count() or 1
    ncores = len(cores) or ncpu

    def places(pus: list[int]) -> str:
        return ",".join("{%d}" % p for p in pus)

    def first_threads(domain: list[int]) -> list[int]:
        return sorted(p for p in domain if p in first_pu)

    out = [
        {"name": "all_pus_unbound", "env": {"OMP_NUM_THREADS": str(ncpu)}},
        {"name": "all_pus_close", "env": {"OMP_NUM_THREADS": str(ncpu), "OMP_PLACES": "threads",
                                          "OMP_PROC_BIND": "close"}},
    ]
    all_first = sorted(first_pu)
    if ncores < ncpu:
        out.append({"name": "one_per_core_all_l3", "env": {"OMP_NUM_THREADS": str(len(all_first)),
                                                           "OMP_PLACES": places(all_first),
                                                           "OMP_PROC_BIND": "true"}})
    if len(l3) > 1:
        d0 = first_threads(l3[0])
        out.append({"name": "one_l3_one_per_core", "env": {"OMP_NUM_THREADS": str(len(d0)),
                                                           "OMP_PLACES": places(d0), "OMP_PROC_BIND": "true"}})
        out.append({"name": "one_l3_all_pus", "env": {"OMP_NUM_THREADS": str(len(l3[0])),
                                                      "OMP_PLACES": places(sorted(l3[0])),
                                                      "OMP_PROC_BIND": "true"}})
        half = []
        for dom in l3:
            ft = first_threads(dom)
            half += ft[: max(1, len(ft) // len(l3))]
        half = sorted(half)[: len(d0)]
        out.append({"name": "same_count_split_over_l3", "env": {"OMP_NUM_THREADS": str(len(half)),
                                                                "OMP_PLACES": places(half),
                                                                "OMP_PROC_BIND": "true"}})
    return out


def scaling_orders() -> list[int]:
    """Core first-threads interleaved over L3 domains (so 2 threads use 2 domains)."""
    l3 = C.l3_cpu_sets()
    cores = C.physical_core_first_threads()
    first = {min(p) for p in cores.values()}
    per_dom = [sorted(p for p in dom if p in first) for dom in l3]
    order = []
    for i in range(max(len(d) for d in per_dom)):
        for d in per_dom:
            if i < len(d):
                order.append(d[i])
    return order


def suite_topology(machine: str) -> None:
    res = {"l3_cpu_sets": C.l3_cpu_sets(), "l3_source": C.L3_SOURCE["source"],
           "cores": C.physical_core_first_threads()}
    if shutil.which("lstopo-no-graphics"):
        out = subprocess.run(["lstopo-no-graphics", "--no-io", "-p"], capture_output=True, text=True)
        res["lstopo"] = out.stdout.splitlines()
    if shutil.which("hwloc-info"):
        out = subprocess.run(["hwloc-info", "--version"], capture_output=True, text=True)
        res["hwloc_version"] = out.stdout.strip()
    print("topology ->", C.write_raw("topology", res, machine))


def suite_membw(machine: str, sizes: dict) -> None:
    res = {"sizes": sizes, "runs": []}
    ncpu = str(os.cpu_count())
    for v in variants():
        r = C.run_json([binary(f"mem_bw_{v}"), "--mib-per-array", str(sizes["mib_per_array"]), "--reps", "10"],
                       env={"OMP_NUM_THREADS": ncpu})
        r["build"] = v
        r["placement"] = "all_pus_unbound"
        res["runs"].append(r)
        print(f"  mem_bw {v}: triad {r.get('kernels', {}).get('triad', {}).get('gbps_median')} GB/s, "
              f"rmw {r.get('kernels', {}).get('rmw', {}).get('gbps_median')} GB/s")
    print("cpu_membw ->", C.write_raw("cpu_membw", res, machine))


def suite_stream_ref(machine: str) -> None:
    """Independent cross-check of the bandwidth numbers, not using mem_bw.cpp.

    1. McCalpin's STREAM if a binary that really is STREAM is on PATH (on CachyOS /usr/bin/stream is
       ImageMagick's 'stream', which is detected and ignored).
    2. numpy single-thread copy (np.copyto, memcpy underneath) against mem_bw's 1-thread copy.
    """
    import time

    import numpy as np

    res: dict = {}
    exe = shutil.which("stream")
    if exe:
        out = subprocess.run([exe], capture_output=True, text=True, timeout=600,
                             env={**os.environ, "OMP_NUM_THREADS": str(os.cpu_count())})
        if "STREAM version" in out.stdout:
            rates = {}
            for line in out.stdout.splitlines():
                m = re.match(r"^(Copy|Scale|Add|Triad):\s+([\d.]+)", line)
                if m:
                    rates[m.group(1).lower()] = {"best_rate_mb_s": float(m.group(2))}
            size = re.search(r"Array size = (\d+)", out.stdout)
            res["mccalpin_stream"] = {"binary": exe, "array_elements": int(size.group(1)) if size else None,
                                      "kernels": rates}
        else:
            res["mccalpin_stream"] = {"binary": exe, "skipped": "not McCalpin STREAM (first line: "
                                      + (out.stdout.splitlines() or [""])[0][:80] + ")"}
    n = (sizes_mib := min(1024, C.mem_available_bytes() // (8 << 20))) * (1 << 20) // 8
    a = np.ones(n)
    b = np.zeros(n)
    times = []
    pre = C.pre_run_snapshot()
    for it in range(11):
        t0 = time.perf_counter()
        np.copyto(b, a)
        t = time.perf_counter() - t0
        if it > 0:
            times.append(t)
    times.sort()
    res["numpy_copy_1thread"] = {"mib_per_array": sizes_mib, "gbps_median": 16 * n / times[5] / 1e9,
                                 "gbps_best": 16 * n / times[0] / 1e9, "counted_bytes_per_elem": 16,
                                 "numpy": np.__version__, "_pre_run": pre}
    env = {"OMP_NUM_THREADS": "1", "OMP_PLACES": "{0}", "OMP_PROC_BIND": "true"}
    r = C.run_json([binary("mem_bw_base"), "--mib-per-array", str(sizes_mib), "--reps", "10"], env=env)
    res["mem_bw_1thread"] = r
    print(f"  numpy copy 1 thread {res['numpy_copy_1thread']['gbps_median']:.1f} GB/s vs mem_bw copy 1 thread "
          f"{r.get('kernels', {}).get('copy', {}).get('gbps_median')} GB/s")
    print("cpu_stream_ref ->", C.write_raw("cpu_stream_ref", res, machine))


def suite_svkernel(machine: str, sizes: dict) -> None:
    res = {"sizes": sizes, "runs": []}
    ncpu = str(os.cpu_count())
    for v in variants():
        if v == "native" and "v3" in variants():
            continue  # native == v3 class on the monster; v3 is what runtime dispatch would pick
        for prec, n in (("f32", sizes["qubits_f32"]), ("f64", sizes["qubits_f64"])):
            r = C.run_json([binary(f"sv_kernel_{v}"), "--qubits", str(n), "--precision", prec, "--reps", "5"],
                           env={"OMP_NUM_THREADS": ncpu})
            r["build"] = v
            r["placement"] = "all_pus_unbound"
            res["runs"].append(r)
            best = [x for x in r.get("variants", []) if x["kind"] == "1q"]
            print(f"  sv_kernel {v} {prec} n={n}: 1q median eff GB/s "
                  f"{[round(x['eff_gbps_median'], 1) for x in best]}")
    print("cpu_svkernel ->", C.write_raw("cpu_svkernel", res, machine))


def suite_placement(machine: str, sizes: dict) -> None:
    build = "native" if "native" in variants() else "base"
    res = {"sizes": sizes, "build": build, "placements": [], "scaling": []}
    mib = str(min(sizes["mib_per_array"], 1024))
    for pl in placements():
        bw = C.run_json([binary(f"mem_bw_{build}"), "--mib-per-array", mib, "--reps", "6"], env=pl["env"])
        sv = C.run_json([binary(f"sv_kernel_{build}"), "--qubits", str(sizes["qubits_f32"]), "--precision", "f32",
                         "--reps", "5", "--suite", "subset"], env=pl["env"])
        res["placements"].append({"name": pl["name"], "env": pl["env"], "mem_bw": bw, "sv_kernel_subset": sv})
        print(f"  placement {pl['name']}: rmw {bw.get('kernels', {}).get('rmw', {}).get('gbps_median')} GB/s, "
              f"sv {[round(x['eff_gbps_median'], 1) for x in sv.get('variants', [])]}")
    order = scaling_orders()
    counts = sorted({c for c in (1, 2, 4, 8, 16, 32, 64, 128) if c <= len(order)} | {len(order)})
    for c in counts:
        env = {"OMP_NUM_THREADS": str(c), "OMP_PLACES": ",".join("{%d}" % p for p in order[:c]),
               "OMP_PROC_BIND": "true"}
        bw = C.run_json([binary(f"mem_bw_{build}"), "--mib-per-array", mib, "--reps", "4"], env=env)
        res["scaling"].append({"threads": c, "env": env, "mem_bw": bw})
        print(f"  scaling {c} cores: triad {bw.get('kernels', {}).get('triad', {}).get('gbps_median')} GB/s")
    print("cpu_placement ->", C.write_raw("cpu_placement", res, machine))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--machine", default=C.machine_label())
    ap.add_argument("suites", nargs="*", default=["topology", "membw", "stream_ref", "svkernel", "placement"])
    args = ap.parse_args()
    sizes = pick_sizes()
    print("sizes:", sizes)
    for s in args.suites:
        if s == "topology":
            suite_topology(args.machine)
        elif s == "membw":
            suite_membw(args.machine, sizes)
        elif s == "stream_ref":
            suite_stream_ref(args.machine)
        elif s == "svkernel":
            suite_svkernel(args.machine, sizes)
        elif s == "placement":
            suite_placement(args.machine, sizes)
        else:
            raise SystemExit(f"unknown suite {s}")


if __name__ == "__main__":
    main()
