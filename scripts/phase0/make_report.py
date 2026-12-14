"""Generate HARDWARE_BASELINE.md exclusively from benchmarks/raw/baseline_*.json (Roadmap rule 9.4).

Every number in the report comes from a raw JSON; derived values (e.g. time per state pass for
qubit counts that were not run) are computed from measured values and labelled "derived".
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import common as C

GIB = 1 << 30
SUITES = ["topology", "cpu_membw", "cpu_stream_ref", "cpu_svkernel", "cpu_placement", "cpu_svd",
          "gpu_rocm_check", "gpu_bench", "gpu_svd", "gpu_pin", "refs_crosscheck", "refs_baseline"]


def load_all() -> dict[str, dict[str, tuple[Path, dict]]]:
    """machine -> suite -> (path, doc) of the latest file."""
    out: dict[str, dict[str, tuple[Path, dict]]] = {}
    for p in sorted(C.RAW_DIR.glob("baseline_*.json")):
        try:
            doc = json.loads(p.read_text())
        except json.JSONDecodeError:
            continue
        m, s = doc.get("machine"), doc.get("suite")
        if m and s:
            out.setdefault(m, {})[s] = (p, doc)  # sorted by name -> last timestamp wins
    return out


def table(header: list[str], rows: list[list]) -> str:
    def cell(x):
        if x is None:
            return "–"
        if isinstance(x, float):
            if x != 0 and (abs(x) < 1e-3 or abs(x) >= 1e6):
                return f"{x:.2e}"
            return f"{x:.3g}" if abs(x) < 100 else f"{x:.0f}"
        return str(x)

    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def gib(b) -> str:
    return "–" if b is None else f"{b / GIB:.1f} GiB"


def fmt_gbps(k: dict | None) -> str:
    if not k:
        return "–"
    return f"{k['gbps_median']:.1f} ({k['gbps_best']:.1f})"


# ----------------------------------------------------------------------------- sections

def sec_sources(machines) -> str:
    rows = []
    for m, suites in sorted(machines.items()):
        for s in SUITES:
            if s in suites:
                p, d = suites[s]
                g = d["env"]["git"]
                dirty = "no"
                if g["dirty"]:
                    dirty = "yes: " + ", ".join(f.split()[-1] for f in g.get("dirty_files", []))
                rows.append([m, s, p.name, (g["commit"] or "–")[:10], dirty,
                             d["env"]["timestamp_utc"]])
    return "## Sources\n\n" + table(["Machine", "Suite", "File", "Commit", "dirty", "Time (UTC)"], rows)


def sec_system(suites) -> str:
    any_doc = next(iter(suites.values()))[1]
    e = any_doc["env"]
    cpu, mem, plat = e["cpu"], e["memory"], e["platform"]
    rocm = e.get("rocm") or {}
    lines = [
        "### System",
        "",
        f"* **CPU:** {cpu['model']} · {cpu['logical_cpus']} logical CPUs · SIMD: {', '.join(cpu['simd_flags'])}",
        f"* **L3 domains (sysfs):** " + "; ".join(f"CPUs {d['cpus']} ({d['size']})" for d in cpu["l3_domains"]),
        f"* **Clock:** Governor `{cpu['governor']}`, driver `{cpu['scaling_driver']}`, Boost `{cpu['boost']}`, "
        f"amd_pstate `{cpu['amd_pstate_status']}`",
        f"* **RAM:** {gib(mem['MemTotal'])} total, {gib(mem['MemAvailable'])} available during the run, "
        f"Swap {gib(mem['SwapTotal'])}; cgroup memory.max `{e.get('cgroup_memory_max')}`; "
        f"RLIMIT_MEMLOCK {e.get('rlimit_memlock')}",
        f"* **THP:** `{e.get('thp_enabled')}` · defrag `{e.get('thp_defrag')}`",
        f"* **OS/Kernel:** {', '.join(plat['os_release'] or [])} · {plat['kernel']} · Python {plat['python']}",
        f"* **Board/BIOS:** {e['board']['vendor']} {e['board']['name']} · BIOS {e['board']['bios_version']} "
        f"({e['board']['bios_date']})" + (f" · {e['board']['device_tree_model']}" if e['board'].get(
            'device_tree_model') else ""),
        f"* **BIOS settings (PBO/Curve Optimizer, RAM frequency and timings)** {e['bios_settings']['ram_timings']}",
        f"* **ROCm:** {rocm.get('rocm_version', '–')} · HIP {rocm.get('hip_version', '–')} · "
        f"ttm.pages_limit {rocm.get('ttm_pages_limit', '–')} pages"
        + (f" (= {int(rocm['ttm_pages_limit']) * 4096 / GIB:.1f} GiB)" if rocm.get("ttm_pages_limit") else ""),
        f"* **CUDA:** {'present' if e.get('cuda') else 'absent'}",
        f"* **Compiler:** {e['compiler'].get('cxx')} · {e['compiler'].get('cmake')}",
    ]
    if "topology" in suites:
        t = suites["topology"][1]["results"]
        sets = t.get("l3_cpu_sets", t.get("l3_cpu_sets_hwloc"))
        lines.append(f"* **hwloc:** {t.get('hwloc_version', '–')} · L3 CPU sets (from "
                     f"{t.get('l3_source', 'hwloc-calc')}): {sets}")
    return "\n".join(lines)


def sec_membw(suites) -> str:
    out = ["### Memory bandwidth (STREAM-style, all threads, excluding write allocation)", ""]
    if "cpu_membw" in suites:
        r = suites["cpu_membw"][1]["results"]
        rows = []
        for run in r["runs"]:
            k = run.get("kernels", {})
            rows.append([run["build"], run.get("simd_build"), run.get("threads"),
                         *[fmt_gbps(k.get(x)) for x in ("copy", "scale", "add", "triad", "rmw", "read")],
                         "yes" if run.get("validated") else "NO"])
        out.append(f"Arrays: {r['sizes']['mib_per_array']} MiB per array, median (best) GB/s over 10 runs.")
        out.append("")
        out.append(table(["Build", "SIMD", "Threads", "copy", "scale", "add", "triad", "rmw (in-place)", "read",
                          "validated"], rows))
    if "cpu_stream_ref" in suites:
        s = suites["cpu_stream_ref"][1]["results"]
        out += ["", "**Independent cross-check:**", ""]
        mc = s.get("mccalpin_stream")
        if mc and "kernels" in mc:
            rows = [[k, v["best_rate_mb_s"] / 1000] for k, v in mc["kernels"].items()]
            out += [f"McCalpin-STREAM `{mc['binary']}` ({mc['array_elements']} elements per array):", "",
                    table(["Kernel", "GB/s (best)"], rows), ""]
        elif mc:
            out.append(f"* McCalpin-STREAM: skipped. `{mc['binary']}` is {mc['skipped']}.")
        npc, mb = s.get("numpy_copy_1thread"), s.get("mem_bw_1thread", {}).get("kernels", {}).get("copy")
        if npc and mb:
            out.append(f"* 1 thread, {npc['mib_per_array']} MiB: `numpy.copyto` (memcpy, non-temporal stores) "
                       f"**{npc['gbps_median']:.1f} GB/s**, mem_bw copy (regular stores, excluding write "
                       f"allocation) **{mb['gbps_median']:.1f} GB/s**, including write allocation (×1.5) "
                       f"*derived* {1.5 * mb['gbps_median']:.1f} GB/s estimated bus traffic.")
    return "\n".join(out)


def sec_placement(suites) -> str:
    if "cpu_placement" not in suites:
        return ""
    r = suites["cpu_placement"][1]["results"]
    rows = []
    for p in r["placements"]:
        bw = p["mem_bw"].get("kernels", {})
        sv = {(v["kind"], v["k"]): v for v in p["sv_kernel_subset"].get("variants", [])}
        cpus = p["mem_bw"].get("thread_cpus", [])
        rows.append([p["name"], p["mem_bw"].get("threads"), _cpu_ranges(cpus),
                     fmt_gbps(bw.get("triad")), fmt_gbps(bw.get("rmw")),
                     sv.get(("1q", 1), {}).get("eff_gbps_median"), sv.get(("kq", 4), {}).get("eff_gbps_median")])
    out = ["### Thread placement (L3/CCD pinning)", "",
           f"Build `{r['build']}`; complex64 gate kernels with {r['sizes']['qubits_f32']} qubits "
           "(1q on qubit 16, dense 4-qubit gate on qubits 0–3), effective GB/s = 2 × state size / time.",
           "", table(["Placement", "Threads", "CPUs (observed)", "triad GB/s", "rmw GB/s", "1q eff. GB/s",
                      "4q dense eff. GB/s"], rows)]
    rows = []
    for s in r["scaling"]:
        k = s["mem_bw"].get("kernels", {})
        rows.append([s["threads"], _cpu_ranges(s["mem_bw"].get("thread_cpus", [])), fmt_gbps(k.get("triad")),
                     fmt_gbps(k.get("rmw")), fmt_gbps(k.get("read"))])
    out += ["", "**Scaling** (one thread per core, alternating between L3 domains):", "",
            table(["Threads", "CPUs", "triad", "rmw", "read"], rows)]
    return "\n".join(out)


def _cpu_ranges(cpus: list[int]) -> str:
    if not cpus:
        return "–"
    s = sorted(set(cpus))
    parts, start, prev = [], s[0], s[0]
    for c in s[1:] + [None]:
        if c is not None and c == prev + 1:
            prev = c
            continue
        parts.append(f"{start}-{prev}" if prev != start else f"{start}")
        if c is not None:
            start = prev = c
    return ",".join(parts)


def sec_svkernel(suites) -> str:
    if "cpu_svkernel" not in suites:
        return ""
    r = suites["cpu_svkernel"][1]["results"]
    out = ["### CPU gate kernels (Phase 0 microbenchmarks, before E-SV)", "",
           "Effective GB/s = 2 × state size / time per pass (median of 5). Checked against a "
           "simple double-precision reference on 16 qubits (max |Δ|)."]
    for run in r["runs"]:
        if "variants" not in run:
            out += ["", f"**{run.get('build')}**: error `{run.get('error')}`"]
            continue
        rows = [[v["kind"], v["k"], ",".join(map(str, v["targets"])), v["median_s"], v["eff_gbps_median"],
                 v["gflops_median"], v["verify_max_abs_err"]] for v in run["variants"]]
        out += ["", f"**Build `{run['build']}` ({run['simd_build']}), {run['precision']}, {run['qubits']} qubits "
                    f"({run['state_bytes'] / GIB:.0f} GiB), {run['threads']} threads** · Norm drift after all "
                    f"passes: {run['final_norm_deviation']:.1e}", "",
                table(["Kind", "k", "Target qubits", "Median s", "eff. GB/s", "GFLOP/s", "Max abs. error"], rows)]
    return "\n".join(out)


def sec_derived(suites) -> str:
    if "cpu_membw" not in suites:
        return ""
    e = suites["cpu_membw"][1]["env"]
    runs = suites["cpu_membw"][1]["results"]["runs"]
    cands = [(r["kernels"]["rmw"]["gbps_median"], f"{r.get('threads')} threads, Build {r['build']}")
             for r in runs if "kernels" in r]
    if "cpu_placement" in suites:
        pl = suites["cpu_placement"][1]["results"]
        for p in pl["placements"]:
            k = p["mem_bw"].get("kernels", {})
            if "rmw" in k:
                cands.append((k["rmw"]["gbps_median"], f"{p['mem_bw'].get('threads')} threads, {p['name']}"))
        for p in pl["scaling"]:
            k = p["mem_bw"].get("kernels", {})
            if "rmw" in k:
                cands.append((k["rmw"]["gbps_median"], f"{p['threads']} threads, scaling series"))
    if not cands:
        return ""
    rmw, rmw_src = max(cands)
    all_threads = f"{e['cpu']['logical_cpus']} threads,"
    rmw_all = max((rate for rate, src in cands if src.startswith(all_threads)), default=None)
    total = e["memory"]["MemTotal"]
    avail = e["memory"]["MemAvailable"]
    cg = e.get("cgroup_memory_max")
    limit = avail if not cg or cg == "max" else min(avail, int(cg))
    reserve = max(GIB, 0.15 * total)
    budget = limit - reserve
    n32 = int(math.floor(math.log2(budget / 8)))
    n64 = int(math.floor(math.log2(budget / 16)))
    rows = []
    for n in range(26, 36):
        b32, b64 = (1 << n) * 8, (1 << n) * 16
        rows.append([n, gib(b32), 2 * b32 / (rmw * 1e9), "yes" if b32 <= budget else "no", gib(b64),
                     2 * b64 / (rmw * 1e9), "yes" if b64 <= budget else "no"])
    return "\n".join([
        "### Derived memory budget and time per statevector pass",
        "",
        f"*Derived* from the best measured in-place RMW rate of {rmw:.1f} GB/s (median, {rmw_src})."
        + (f" Using all threads gave {rmw_all:.1f} GB/s, or {rmw / rmw_all:.2f}× the time per pass."
           if rmw_all else ""),
        "",
        f"Budget at measurement time (section 2.2) = min(MemAvailable, cgroup) − max(1 GiB, 15% RAM) = "
        f"{gib(limit)} − {gib(reserve)} = **{gib(budget)}** → dense complex64 N_max = **{n32}**, complex128 "
        f"N_max = **{n64}**. Time per pass = 2 × state size / bandwidth. This estimate assumes "
        "the best measured rate.",
        "",
        table(["N", "complex64", "s/pass", "fits", "complex128", "s/pass", "fits"], rows),
    ])


def sec_gpu(suites) -> str:
    out = []
    if "gpu_rocm_check" in suites:
        r = suites["gpu_rocm_check"][1]["results"]
        if "device0" in r:
            d = r["device0"]
            s, dd = r.get("rocblas_sgemm", {}), r.get("rocblas_dgemm", {})
            sv = r.get("rocsolver_cgesvd_vs_lapack", {})
            ratio = (s.get("tflops_median") or 0) / (dd.get("tflops_median") or float("nan"))
            out += ["### ROCm verification", "",
                    f"* **Device:** {d['name']} ({d['arch']}), {gib(d['total_mem'])} VRAM, {gib(d['free_mem'])} free, "
                    f"multiProcessorCount {d['compute_units']}, HIP-Runtime {d['hip_runtime_version']}",
                    f"* **Smoke kernel:** {r['smoke_kernel']['elements']} elements, "
                    f"{r['smoke_kernel']['mismatches']} mismatches",
                    f"* **rocBLAS sgemm** n={s.get('n')}: {s.get('tflops_median'):.2f} TFLOP/s, max. rel. error "
                    f"vs. host {s.get('max_rel_err_vs_host'):.1e}",
                    f"* **rocBLAS dgemm** n={dd.get('n')}: {dd.get('tflops_median'):.3f} TFLOP/s, max. rel. error "
                    f"{dd.get('max_rel_err_vs_host'):.1e} → **FP32:FP64 ≈ {ratio:.0f}:1**",
                    f"* **rocSOLVER cgesvd** n={sv.get('n')} vs. system LAPACK (MKL, see build info): "
                    f"status {sv.get('rocsolver_status')}, info {sv.get('rocsolver_info')}, "
                    f"max |Δσ|/σ_max = {sv.get('max_abs_diff_rel_to_smax'):.1e}"]
        else:
            out += ["### ROCm verification", "", f"error: `{r.get('error')}`"]
    if "gpu_bench" in suites:
        r = suites["gpu_bench"][1]["results"]
        rows = [[t["mode"], t["mib"], f"{t['h2d_gbps_median']:.1f}", f"{t['d2h_gbps_median']:.1f}",
                 f"{t['bidir_total_gbps_median']:.1f}" if "bidir_total_gbps_median" in t else "–"]
                for t in r.get("transfers", [])]
        out += ["", "### Host ↔ GPU", "", "Median GB/s over 5 runs. Bidirectional throughput combines both directions "
                "(two concurrent streams).", "",
                table(["host memory", "MiB", "H2D", "D2H", "bidirectional"], rows)]
        if "d2d_copy" in r:
            out += ["", f"**VRAM copy (D2D, 1 GiB):** {r['d2d_copy']['rw_gbps_median']:.0f} GB/s (read + write)"]
        rows = [[k["precision"], k["qubits"], k["kind"], k["k"], ",".join(map(str, k["targets"])),
                 k["median_s"], k["eff_gbps_median"], k["gflops_median"], k["verify_max_abs_err"]]
                for k in r.get("kernels", [])]
        out += ["", "### GPU gate kernels (Phase 0 microbenchmarks)", "",
                f"State in VRAM, size = free VRAM × {r.get('vram_fraction')}. Checked against the "
                "double-precision reference on 16 qubits.", "",
                table(["Precision", "N", "Kind", "k", "Targets", "Median s", "eff. GB/s", "GFLOP/s", "Max abs. error"],
                      rows)]
    return "\n".join(out)


def sec_svd(suites) -> str:
    cpu = suites.get("cpu_svd", (None, None))[1]
    gpu = suites.get("gpu_svd", (None, None))[1]
    if not cpu and not gpu:
        return ""
    data: dict[tuple, dict] = {}

    def put(src, results, key="median_s"):
        for x in results or []:
            if key in x:
                data.setdefault((x["n"], x["type"]), {})[f"{src} {x['routine']}"] = x[key]

    libs = []
    if cpu:
        r = cpu["results"]
        if "findlapack" in r:
            put("FindLAPACK", r["findlapack"].get("results"))
            libs.append(f"FindLAPACK = `{r['findlapack'].get('library', '').split(';')[0]}`")
        if "system" in r:
            put("System", r["system"].get("results"))
            libs.append(f"System = `{r['system']['library']['lapack']}`")
        if "scipy" in r:
            put("scipy", r["scipy"].get("results"))
            pools = [f"{p.get('internal_api')} {p.get('version')} ({p.get('num_threads')} threads)"
                     for p in r["scipy"].get("threadpools", []) if p.get("user_api") == "blas"]
            libs.append(f"scipy = {', '.join(pools)}")
    if gpu:
        put("rocSOLVER", gpu["results"].get("results"), "solver_median_s")
    cols = sorted({c for v in data.values() for c in v})
    rows = [[n, t] + [data[(n, t)].get(c) for c in cols] for (n, t) in sorted(data)]
    out = ["### SVD: CPU vs. GPU (median seconds, square random matrix, thin U/Vᴴ)", "",
           "Libraries: " + "; ".join(libs) + ". rocSOLVER timings exclude transfers. The matrix resides in VRAM.", "",
           table(["n", "Type"] + cols, rows)]
    errs = []
    for src, res in (("FindLAPACK", (cpu or {}).get("results", {}).get("findlapack", {}).get("results")),
                     ("scipy", (cpu or {}).get("results", {}).get("scipy", {}).get("results")),
                     ("rocSOLVER", (gpu or {}).get("results", {}).get("results"))):
        for x in res or []:
            if x.get("n") == 512 and x.get("rel_reconstruction_err", -1) >= 0:
                errs.append([src, x["type"], x["routine"], x["rel_reconstruction_err"]])
    if errs:
        out += ["", "Reconstruction error ‖A − UΣVᴴ‖/‖A‖ at n = 512:", "",
                table(["Source", "Type", "Routine", "rel. error"], errs)]
    return "\n".join(out)


def sec_pin(suites) -> str:
    if "gpu_pin" not in suites:
        return ""
    r = suites["gpu_pin"][1]["results"]
    out = ["### Host memory registration limits", "",
           f"Reserve {r['reserve_gib']} GiB, RLIMIT_MEMLOCK {r['rlimit_memlock']}; one process per size, stop "
           "at the first failure."]
    for mode, series in r["series"].items():
        rows = []
        for s in series:
            if s.get("skipped"):
                rows.append([s["gib"], "skipped", "–", "–", "–", s["reason"]])
            else:
                held = s.get("while_pinned_kb")
                before = s.get("before_kb", {})
                held_txt = "–" if not held else (f"VmPin {held['VmPin']} kB, Unevictable "
                                                 f"{held['Unevictable'] - before.get('Unevictable', 0):+d} kB")
                rows.append([s.get("gib"), "yes" if s.get("ok") else "NO", s.get("pin_s"),
                             s.get("tail_slice_h2d_gbps_best"), held_txt, s.get("hip_error", s.get("error"))])
        ok = [s["gib"] for s in series if s.get("ok")]
        out += ["", f"**{mode}** largest successful allocation **{max(ok) if ok else '–'} GiB**", "",
                table(["GiB", "ok", "Pin time s", "H2D last GiB GB/s", "pinning counters", "Message"], rows)]
    return "\n".join(out)


def sec_refs(suites) -> str:
    out = []
    if "refs_crosscheck" in suites:
        r = suites["refs_crosscheck"][1]["results"]
        v = r.get("versions", {})
        out += ["### Reference tool cross-checks (12 qubits, Oracle Aer statevector complex128)", "",
                "Versions: " + ", ".join(f"{k} {x}" for k, x in v.items()), "",
                f"**Overall: {'all passed' if r['all_pass'] else 'FAILED'}** · Bit order: "
                f"{'as expected' if r['conventions']['pass'] else 'MISMATCH'} ({r['conventions']})", ""]
        tools = ["qiskit_statevector", "quimb_dense", "aer_mps", "aer_statevector_single", "stim_state_vector_c64"]
        rows = []
        for c in r["cases"]:
            row = [c["name"], c["gates"]]
            for t in tools:
                x = c["checks"].get(t)
                row.append("–" if x is None else f"{x['infidelity']:.0e} / {x['max_abs_diff']:.0e} "
                                                 f"{'✔' if x['pass'] else '✘'}")
            ka = c.get("known_answer")
            ok = ka.get("pass", ka["aer_argmax"] == ka["expected"]) if ka else None
            row.append("–" if not ka else ("✔" if ok else "✘") + f" p = 1 − {max(0.0, 1 - ka['aer_prob']):.0e}" +
                       (f", Stim {ka['stim_hits']}/{ka['stim_shots']}" if "stim_hits" in ka else ""))
            rows.append(row)
        out.append("Cells show infidelity / max |Δψ|, including global phase. Passing requires infidelity ≤ "
                   f"{r['tolerances']['double_infidelity']:.0e} and max |Δψ| ≤ {r['tolerances']['double_max_abs_diff']:.0e} "
                   f"(Aer MPS: ≤ {r['tolerances'].get('aer_mps_max_abs_diff', float('nan')):.0e}, DECISIONS D-008). "
                   f"Aer single and Stim use only the infidelity threshold (≤ {r['tolerances']['single_infidelity']:.0e}) "
                   "for validation. Stim ignores global phase, so "
                   "max |Δψ| can be large even when infidelity is 0.")
        out.append("")
        out.append(table(["Case", "Gates", "Qiskit SV", "quimb", "Aer MPS", "Aer single", "Stim (c64)",
                          "known answer"], rows))
        if r.get("skipped_tools"):
            out += ["", f"**Skipped because unavailable:** {', '.join(r['skipped_tools'])}"]
        pp = r.get("pauli_prop_exact", [])
        out += ["", "**pauli-prop without truncation vs. statevector:** " + "; ".join(
            f"{p['case']} {p['observable']}: |Δ| = {p['abs_diff']:.1e} ({p['terms']} terms)" for p in pp)]
        es = r.get("extended_stabilizer_known_answer", {})
        out.append(f"**Aer extended_stabilizer** {es.get('case')}: {es.get('hits')}/{es.get('shots')} shots = "
                   f"known answer, {es.get('seconds', 0):.1f} s")
        z = r.get("pyzx")
        if z:
            out.append(f"**PyZX** {z.get('case')}: translation max |Δ| = {z.get('translation_max_abs_diff', 0):.1e}, "
                       f"T-Count {z.get('tcount_before')} → {z.get('tcount_after_full_reduce')}, "
                       f"equivalence check: {z.get('optimised_equals_original')}")
    if "refs_baseline" in suites:
        r = suites["refs_baseline"][1]["results"]
        rows = []
        for c in r["cases"]:
            o = c["out"]
            t = o.get("wall_s", o.get("contract_s", o.get("sample_s")))
            if c["tool"] == "stim":
                res = (f"Samples: {c.get('shots')} shots; compile_sampler {o.get('compile_sampler_s', 0):.3f} s; "
                       f"TableauSimulator {o.get('tableau_do_s', 0):.3f} s (including Qiskit to Stim conversion "
                       f"{o.get('convert_s', 0):.3f} s)")
            elif c["tool"] == "aer_sv":
                res = f"Aer time_taken {o.get('aer_time_taken_s', 0):.2f} s, fusion {o.get('fusion', {}).get('applied')}"
            elif c["tool"] in ("aer_mps", "quimb", "pauli_prop"):
                res = f"⟨{o.get('observable')}⟩ = {o.get('value')}"
                if "max_bond_dim" in o:
                    res += f", χ_max {o['max_bond_dim']}"
                if "contraction_width_log2" in o:
                    res += f", width 2^{o['contraction_width_log2']:.0f}"
                if "truncated_one_norm" in o:
                    res += f", discarded 1-norm {o['truncated_one_norm']:.1e}, {o.get('final_terms')} terms"
            elif c["tool"] == "aer_extstab":
                res = f"{o.get('hits_known_answer')}/{o.get('shots')} correct shots, T = {o.get('t_count')}"
            elif c["tool"] == "pyzx":
                res = f"T-Count {o.get('tcount_before')} → {o.get('tcount_after')}"
            else:
                res = ""
            if "error" in o:
                res = f"**{o['error']}**"
            rows.append([c["id"], o.get("gates"), t, o.get("total_wall_s"), res])
        out += ["", "### Reference tool baselines on this machine", "",
                f"Each case runs in its own process with a timeout of {r['timeout_s']:.0f} s. Tool time excludes startup. "
                "Wall time includes Python startup and imports.", "",
                table(["Case", "Gates", "Tool time (s)", "Wall time (s)", "Result"], rows)]
        # agreement of the three expectation-value tools at 100 qubits
        by = {c["id"]: c["out"] for c in r["cases"]}
        agree = []
        for steps in (5, 10):
            vals = {"Aer MPS": by.get(f"aer_mps_kicked_ising_n100_s{steps}", {}).get("value"),
                    "quimb": by.get(f"quimb_kicked_ising_n100_s{steps}", {}).get("value")}
            pps = [c for c in r["cases"] if c["tool"] == "pauli_prop" and c["steps"] == steps and "value" in c["out"]]
            if pps:
                best = max(pps, key=lambda c: c["max_terms"])
                vals[f"pauli-prop (max_terms {best['max_terms']:.0e})"] = best["out"]["value"]
            vals = {k: x for k, x in vals.items() if x is not None}
            if len(vals) >= 2:
                spread = max(vals.values()) - min(vals.values())
                agree.append([f"Kicked Ising 1D, n=100, {steps} steps, ⟨Z_50⟩",
                              ", ".join(f"{k}: {x:.12f}" for k, x in vals.items()), spread])
        if agree:
            out += ["", "**Agreement across independent tools at 100 qubits:**", "",
                    table(["Case", "Values", "max − min"], agree)]
    return "\n".join(out)


def main() -> None:
    machines = load_all()
    parts = [
        "# HARDWARE_BASELINE",
        "",
        "> **Generated** by `scripts/phase0/make_report.py` from `benchmarks/raw/baseline_*.json`. "
        "Run `scripts/phase0/run_phase0.sh` to repeat the measurements and regenerate the report. "
        "Values marked *derived* are calculated from measurements.",
        "",
    ]
    if not machines:
        parts.append("No raw data found.")
    for m, suites in sorted(machines.items()):
        parts += [f"## Machine `{m}`", "", sec_system(suites), ""]
        for fn in (sec_membw, sec_placement, sec_svkernel, sec_derived, sec_gpu, sec_svd, sec_pin, sec_refs):
            s = fn(suites)
            if s:
                parts += [s, ""]
    missing = []
    if "pi5" not in machines:
        missing.append("**Raspberry Pi 5** deferred until the ARM port (D-017). Run "
                       "`QG_MACHINE=pi5 scripts/phase0/run_phase0.sh` on the Pi.")
    missing += ["BIOS settings (PBO/Curve Optimizer, RAM frequency and timings) require "
                "manual confirmation.",
                "CUDA/NVIDIA: no device available for testing.",
                "PauliPropagation.jl: Julia unavailable. Only IBM `pauli-prop` was benchmarked."]
    parts += ["## Open items", ""] + [f"* {x}" for x in missing] + ["", sec_sources(machines), ""]
    (C.REPO / "HARDWARE_BASELINE.md").write_text("\n".join(parts), encoding="utf-8")
    print("wrote", C.REPO / "HARDWARE_BASELINE.md")


if __name__ == "__main__":
    main()
