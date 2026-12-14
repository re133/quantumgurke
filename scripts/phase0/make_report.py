"""Generate HARDWARE_BASELINE.md exclusively from benchmarks/raw/baseline_*.json (Masterplan Regel 9.4).

Every number in the report comes from a raw JSON; derived values (e.g. time per state pass for
qubit counts that were not run) are computed from measured values and labelled "abgeleitet".
"""

from __future__ import annotations

import json
import math
import os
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
                dirty = "nein"
                if g["dirty"]:
                    dirty = "ja: " + ", ".join(f.split()[-1] for f in g.get("dirty_files", []))
                rows.append([m, s, p.name, (g["commit"] or "–")[:10], dirty,
                             d["env"]["timestamp_utc"]])
    return "## Quellen\n\n" + table(["Maschine", "Suite", "Datei", "Commit", "dirty", "Zeit (UTC)"], rows)


def sec_system(suites) -> str:
    any_doc = next(iter(suites.values()))[1]
    e = any_doc["env"]
    cpu, mem, plat = e["cpu"], e["memory"], e["platform"]
    rocm = e.get("rocm") or {}
    lines = [
        "### System",
        "",
        f"* **CPU:** {cpu['model']} · {cpu['logical_cpus']} logische CPUs · SIMD: {', '.join(cpu['simd_flags'])}",
        f"* **L3-Domänen (sysfs):** " + "; ".join(f"CPUs {d['cpus']} ({d['size']})" for d in cpu["l3_domains"]),
        f"* **Takt:** Governor `{cpu['governor']}`, Treiber `{cpu['scaling_driver']}`, Boost `{cpu['boost']}`, "
        f"amd_pstate `{cpu['amd_pstate_status']}`",
        f"* **RAM:** {gib(mem['MemTotal'])} gesamt, {gib(mem['MemAvailable'])} verfügbar beim Lauf, "
        f"Swap {gib(mem['SwapTotal'])}; cgroup memory.max `{e.get('cgroup_memory_max')}`; "
        f"RLIMIT_MEMLOCK {e.get('rlimit_memlock')}",
        f"* **THP:** `{e.get('thp_enabled')}` · defrag `{e.get('thp_defrag')}`",
        f"* **OS/Kernel:** {', '.join(plat['os_release'] or [])} · {plat['kernel']} · Python {plat['python']}",
        f"* **Board/BIOS:** {e['board']['vendor']} {e['board']['name']} · BIOS {e['board']['bios_version']} "
        f"({e['board']['bios_date']})" + (f" · {e['board']['device_tree_model']}" if e['board'].get(
            'device_tree_model') else ""),
        f"* **BIOS-Einstellungen (PBO/Curve Optimizer, RAM-Takt/Timings):** {e['bios_settings']['ram_timings']}",
        f"* **ROCm:** {rocm.get('rocm_version', '–')} · HIP {rocm.get('hip_version', '–')} · "
        f"ttm.pages_limit {rocm.get('ttm_pages_limit', '–')} Seiten"
        + (f" (= {int(rocm['ttm_pages_limit']) * 4096 / GIB:.1f} GiB)" if rocm.get("ttm_pages_limit") else ""),
        f"* **CUDA:** {'vorhanden' if e.get('cuda') else 'nicht vorhanden'}",
        f"* **Compiler:** {e['compiler'].get('cxx')} · {e['compiler'].get('cmake')}",
    ]
    if "topology" in suites:
        t = suites["topology"][1]["results"]
        sets = t.get("l3_cpu_sets", t.get("l3_cpu_sets_hwloc"))
        lines.append(f"* **hwloc:** {t.get('hwloc_version', '–')} · L3-CPU-Mengen (Quelle: "
                     f"{t.get('l3_source', 'hwloc-calc')}): {sets}")
    return "\n".join(lines)


def sec_membw(suites) -> str:
    out = ["### Speicherbandbreite (STREAM-artig, alle Threads, ohne Write-Allocate gezählt)", ""]
    if "cpu_membw" in suites:
        r = suites["cpu_membw"][1]["results"]
        rows = []
        for run in r["runs"]:
            k = run.get("kernels", {})
            rows.append([run["build"], run.get("simd_build"), run.get("threads"),
                         *[fmt_gbps(k.get(x)) for x in ("copy", "scale", "add", "triad", "rmw", "read")],
                         "ja" if run.get("validated") else "NEIN"])
        out.append(f"Arrays: {r['sizes']['mib_per_array']} MiB je Array, GB/s Median (Best) über 10 Wiederholungen.")
        out.append("")
        out.append(table(["Build", "SIMD", "Threads", "copy", "scale", "add", "triad", "rmw (in-place)", "read",
                          "validiert"], rows))
    if "cpu_stream_ref" in suites:
        s = suites["cpu_stream_ref"][1]["results"]
        out += ["", "**Unabhängige Gegenprobe:**", ""]
        mc = s.get("mccalpin_stream")
        if mc and "kernels" in mc:
            rows = [[k, v["best_rate_mb_s"] / 1000] for k, v in mc["kernels"].items()]
            out += [f"McCalpin-STREAM `{mc['binary']}` ({mc['array_elements']} Elemente je Array):", "",
                    table(["Kernel", "GB/s (best)"], rows), ""]
        elif mc:
            out.append(f"* McCalpin-STREAM: übersprungen. `{mc['binary']}` ist {mc['skipped']}.")
        npc, mb = s.get("numpy_copy_1thread"), s.get("mem_bw_1thread", {}).get("kernels", {}).get("copy")
        if npc and mb:
            out.append(f"* 1 Thread, {npc['mib_per_array']} MiB: `numpy.copyto` (memcpy, Non-Temporal-Stores) "
                       f"**{npc['gbps_median']:.1f} GB/s**, mem_bw-Kopie (normale Stores, ohne Write-Allocate "
                       f"gezählt) **{mb['gbps_median']:.1f} GB/s**, mit Write-Allocate (×1,5) "
                       f"*abgeleitet* {1.5 * mb['gbps_median']:.1f} GB/s echter Bus-Traffic.")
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
    out = ["### Thread-Platzierung (L3/CCD-Pinning)", "",
           f"Build `{r['build']}`; Gatter-Kernels complex64 bei {r['sizes']['qubits_f32']} Qubits "
           "(1q auf Qubit 16, dichtes 4-Qubit-Gatter auf Qubits 0–3), effektive GB/s = 2 × Zustandsgröße / Zeit.",
           "", table(["Platzierung", "Threads", "CPUs (tatsächlich)", "triad GB/s", "rmw GB/s", "1q eff. GB/s",
                      "4q dicht eff. GB/s"], rows)]
    rows = []
    for s in r["scaling"]:
        k = s["mem_bw"].get("kernels", {})
        rows.append([s["threads"], _cpu_ranges(s["mem_bw"].get("thread_cpus", [])), fmt_gbps(k.get("triad")),
                     fmt_gbps(k.get("rmw")), fmt_gbps(k.get("read"))])
    out += ["", "**Skalierung** (ein Thread pro Kern, abwechselnd über die L3-Domänen verteilt):", "",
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
    out = ["### Gatter-Kernels CPU (naive Phase-0-Kernels, keine E-SV-Leistung)", "",
           "Effektive GB/s = 2 × Zustandsgröße / Zeit pro Durchlauf (Median über 5). Verifiziert gegen eine "
           "naive double-Referenz auf 16 Qubits (max |Δ|)."]
    for run in r["runs"]:
        if "variants" not in run:
            out += ["", f"**{run.get('build')}**: Fehler `{run.get('error')}`"]
            continue
        rows = [[v["kind"], v["k"], ",".join(map(str, v["targets"])), v["median_s"], v["eff_gbps_median"],
                 v["gflops_median"], v["verify_max_abs_err"]] for v in run["variants"]]
        out += ["", f"**Build `{run['build']}` ({run['simd_build']}), {run['precision']}, {run['qubits']} Qubits "
                    f"({run['state_bytes'] / GIB:.0f} GiB), {run['threads']} Threads** · Norm-Drift nach allen "
                    f"Durchläufen: {run['final_norm_deviation']:.1e}", "",
                table(["Art", "k", "Ziel-Qubits", "Median s", "eff. GB/s", "GFLOP/s", "Verify max|Δ|"], rows)]
    return "\n".join(out)


def sec_derived(suites) -> str:
    if "cpu_membw" not in suites:
        return ""
    e = suites["cpu_membw"][1]["env"]
    runs = suites["cpu_membw"][1]["results"]["runs"]
    cands = [(r["kernels"]["rmw"]["gbps_median"], f"{r.get('threads')} Threads, Build {r['build']}")
             for r in runs if "kernels" in r]
    if "cpu_placement" in suites:
        pl = suites["cpu_placement"][1]["results"]
        for p in pl["placements"]:
            k = p["mem_bw"].get("kernels", {})
            if "rmw" in k:
                cands.append((k["rmw"]["gbps_median"], f"{p['mem_bw'].get('threads')} Threads, {p['name']}"))
        for p in pl["scaling"]:
            k = p["mem_bw"].get("kernels", {})
            if "rmw" in k:
                cands.append((k["rmw"]["gbps_median"], f"{p['threads']} Threads, Skalierungsreihe"))
    if not cands:
        return ""
    rmw, rmw_src = max(cands)
    rmw_all = max(c for c, src in cands if src.startswith(f"{os.cpu_count()} Threads")) if any(
        src.startswith(f"{os.cpu_count()} Threads") for _, src in cands) else None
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
        rows.append([n, gib(b32), 2 * b32 / (rmw * 1e9), "ja" if b32 <= budget else "nein", gib(b64),
                     2 * b64 / (rmw * 1e9), "ja" if b64 <= budget else "nein"])
    return "\n".join([
        "### Abgeleitet: Budget und Zeit pro Zustandsdurchlauf",
        "",
        f"*Abgeleitet* aus der besten gemessenen in-place-RMW-Bandbreite {rmw:.1f} GB/s (Median; {rmw_src})"
        + (f"; mit allen Threads {rmw_all:.1f} GB/s, also ×{rmw / rmw_all:.2f} länger" if rmw_all else "")
        + " und "
        f"MemAvailable beim Lauf. Budget nach Masterplan 2.2: min(MemAvailable, cgroup) − max(1 GiB, 15 % RAM) = "
        f"{gib(limit)} − {gib(reserve)} = **{gib(budget)}** → dicht complex64 N_max = **{n32}**, complex128 "
        f"N_max = **{n64}**. Zeit pro Durchlauf = 2 × Zustandsgröße / Bandbreite: Ein Durchlauf wird auf dieser "
        "Maschine nicht schneller als die gemessene Bestrate.",
        "",
        table(["N", "complex64", "s/Durchlauf", "im Budget", "complex128", "s/Durchlauf", "im Budget"], rows),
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
            out += ["### ROCm-Verifikation", "",
                    f"* **Gerät:** {d['name']} ({d['arch']}), {gib(d['total_mem'])} VRAM, {gib(d['free_mem'])} frei, "
                    f"multiProcessorCount {d['compute_units']}, HIP-Runtime {d['hip_runtime_version']}",
                    f"* **Smoke-Kernel:** {r['smoke_kernel']['elements']} Elemente, "
                    f"{r['smoke_kernel']['mismatches']} Abweichungen",
                    f"* **rocBLAS sgemm** n={s.get('n')}: {s.get('tflops_median'):.2f} TFLOP/s, max. rel. Fehler "
                    f"gegen Host {s.get('max_rel_err_vs_host'):.1e}",
                    f"* **rocBLAS dgemm** n={dd.get('n')}: {dd.get('tflops_median'):.3f} TFLOP/s, max. rel. Fehler "
                    f"{dd.get('max_rel_err_vs_host'):.1e} → **FP32:FP64 ≈ {ratio:.0f}:1**",
                    f"* **rocSOLVER cgesvd** n={sv.get('n')} gegen System-LAPACK (MKL, siehe Build-Info): "
                    f"status {sv.get('rocsolver_status')}, info {sv.get('rocsolver_info')}, "
                    f"max |Δσ|/σ_max = {sv.get('max_abs_diff_rel_to_smax'):.1e}"]
        else:
            out += ["### ROCm-Verifikation", "", f"Fehler: `{r.get('error')}`"]
    if "gpu_bench" in suites:
        r = suites["gpu_bench"][1]["results"]
        rows = [[t["mode"], t["mib"], f"{t['h2d_gbps_median']:.1f}", f"{t['d2h_gbps_median']:.1f}",
                 f"{t['bidir_total_gbps_median']:.1f}" if "bidir_total_gbps_median" in t else "–"]
                for t in r.get("transfers", [])]
        out += ["", "### Host ↔ GPU", "", "GB/s Median über 5; bidirektional = Summe beider Richtungen "
                "(zwei Streams gleichzeitig).", "",
                table(["Host-Speicher", "MiB", "H2D", "D2H", "bidirektional"], rows)]
        if "d2d_copy" in r:
            out += ["", f"**VRAM-Kopie (D2D, 1 GiB):** {r['d2d_copy']['rw_gbps_median']:.0f} GB/s (Lesen + Schreiben)"]
        rows = [[k["precision"], k["qubits"], k["kind"], k["k"], ",".join(map(str, k["targets"])),
                 k["median_s"], k["eff_gbps_median"], k["gflops_median"], k["verify_max_abs_err"]]
                for k in r.get("kernels", [])]
        out += ["", "### Gatter-Kernels GPU (naive Phase-0-Kernels)", "",
                f"Zustand in VRAM, Größe aus freiem VRAM × {r.get('vram_fraction')}; verifiziert gegen die "
                "double-Referenz auf 16 Qubits.", "",
                table(["Präzision", "N", "Art", "k", "Ziele", "Median s", "eff. GB/s", "GFLOP/s", "Verify max|Δ|"],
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
            pools = [f"{p.get('internal_api')} {p.get('version')} ({p.get('num_threads')} Threads)"
                     for p in r["scipy"].get("threadpools", []) if p.get("user_api") == "blas"]
            libs.append(f"scipy = {', '.join(pools)}")
    if gpu:
        put("rocSOLVER", gpu["results"].get("results"), "solver_median_s")
    cols = sorted({c for v in data.values() for c in v})
    rows = [[n, t] + [data[(n, t)].get(c) for c in cols] for (n, t) in sorted(data)]
    out = ["### SVD: CPU vs. GPU (Sekunden, Median; quadratische Zufallsmatrix, dünne U/Vᴴ)", "",
           "Bibliotheken: " + "; ".join(libs) + ". rocSOLVER-Zeit ohne Transfers (Matrix liegt im VRAM).", "",
           table(["n", "Typ"] + cols, rows)]
    errs = []
    for src, res in (("FindLAPACK", (cpu or {}).get("results", {}).get("findlapack", {}).get("results")),
                     ("scipy", (cpu or {}).get("results", {}).get("scipy", {}).get("results")),
                     ("rocSOLVER", (gpu or {}).get("results", {}).get("results"))):
        for x in res or []:
            if x.get("n") == 512 and x.get("rel_reconstruction_err", -1) >= 0:
                errs.append([src, x["type"], x["routine"], x["rel_reconstruction_err"]])
    if errs:
        out += ["", "Rekonstruktionsfehler ‖A − UΣVᴴ‖/‖A‖ bei n = 512:", "",
                table(["Quelle", "Typ", "Routine", "rel. Fehler"], errs)]
    return "\n".join(out)


def sec_pin(suites) -> str:
    if "gpu_pin" not in suites:
        return ""
    r = suites["gpu_pin"][1]["results"]
    out = ["### Maximal pinnbarer Host-Speicher", "",
           f"Reserve {r['reserve_gib']} GiB, RLIMIT_MEMLOCK {r['rlimit_memlock']}; ein Prozess pro Größe, Abbruch "
           "beim ersten Fehlschlag."]
    for mode, series in r["series"].items():
        rows = []
        for s in series:
            if s.get("skipped"):
                rows.append([s["gib"], "übersprungen", "–", "–", "–", s["reason"]])
            else:
                held = s.get("while_pinned_kb")
                before = s.get("before_kb", {})
                held_txt = "–" if not held else (f"VmPin {held['VmPin']} kB, Unevictable "
                                                 f"{held['Unevictable'] - before.get('Unevictable', 0):+d} kB")
                rows.append([s.get("gib"), "ja" if s.get("ok") else "NEIN", s.get("pin_s"),
                             s.get("tail_slice_h2d_gbps_best"), held_txt, s.get("hip_error", s.get("error"))])
        ok = [s["gib"] for s in series if s.get("ok")]
        out += ["", f"**{mode}** – größte erfolgreiche Größe: **{max(ok) if ok else '–'} GiB**", "",
                table(["GiB", "ok", "Pin-Zeit s", "H2D letzte GiB GB/s", "wirklich festgehalten?", "Meldung"], rows)]
    return "\n".join(out)


def sec_refs(suites) -> str:
    out = []
    if "refs_crosscheck" in suites:
        r = suites["refs_crosscheck"][1]["results"]
        v = r.get("versions", {})
        out += ["### Referenzwerkzeuge: Kreuzvalidierung (12 Qubits, Oracle Aer statevector complex128)", "",
                "Versionen: " + ", ".join(f"{k} {x}" for k, x in v.items()), "",
                f"**Gesamt: {'alle bestanden' if r['all_pass'] else 'FEHLER'}** · Bit-Reihenfolge: "
                f"{'wie erwartet' if r['conventions']['pass'] else 'ABWEICHUNG'} ({r['conventions']})", ""]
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
        out.append("Zellen: Infidelity / max |Δψ|, global-phasen-genau verglichen. Bestanden heißt: Infidelity ≤ "
                   f"{r['tolerances']['double_infidelity']:.0e} und max |Δψ| ≤ {r['tolerances']['double_max_abs_diff']:.0e} "
                   f"(Aer MPS: ≤ {r['tolerances'].get('aer_mps_max_abs_diff', float('nan')):.0e}, DECISIONS D-008). "
                   f"Aer single und Stim werden nur über die Infidelity (≤ {r['tolerances']['single_infidelity']:.0e}) "
                   "beurteilt. Stim rechnet im Stabilizer-Formalismus ohne globale Phase, daher ist dort ein großes "
                   "max |Δψ| bei Infidelity 0 erwartet.")
        out.append("")
        out.append(table(["Fall", "Gatter", "Qiskit SV", "quimb", "Aer MPS", "Aer single", "Stim (c64)",
                          "bekannte Antwort"], rows))
        if r.get("skipped_tools"):
            out += ["", f"**Nicht installiert, übersprungen:** {', '.join(r['skipped_tools'])}"]
        pp = r.get("pauli_prop_exact", [])
        out += ["", "**pauli-prop ohne Trunkierung vs. Statevector:** " + "; ".join(
            f"{p['case']} {p['observable']}: |Δ| = {p['abs_diff']:.1e} ({p['terms']} Terme)" for p in pp)]
        es = r.get("extended_stabilizer_known_answer", {})
        out.append(f"**Aer extended_stabilizer** {es.get('case')}: {es.get('hits')}/{es.get('shots')} Shots = "
                   f"bekannte Antwort, {es.get('seconds', 0):.1f} s")
        z = r.get("pyzx")
        if z:
            out.append(f"**PyZX** {z.get('case')}: Übersetzung max |Δ| = {z.get('translation_max_abs_diff', 0):.1e}, "
                       f"T-Count {z.get('tcount_before')} → {z.get('tcount_after_full_reduce')}, "
                       f"Äquivalenz geprüft: {z.get('optimised_equals_original')}")
    if "refs_baseline" in suites:
        r = suites["refs_baseline"][1]["results"]
        rows = []
        for c in r["cases"]:
            o = c["out"]
            t = o.get("wall_s", o.get("contract_s", o.get("sample_s")))
            if c["tool"] == "stim":
                res = (f"Samples: {c.get('shots')} Shots; compile_sampler {o.get('compile_sampler_s', 0):.3f} s; "
                       f"TableauSimulator {o.get('tableau_do_s', 0):.3f} s (inkl. Qiskit→Stim-Konvertierung "
                       f"{o.get('convert_s', 0):.3f} s)")
            elif c["tool"] == "aer_sv":
                res = f"Aer time_taken {o.get('aer_time_taken_s', 0):.2f} s, fusion {o.get('fusion', {}).get('applied')}"
            elif c["tool"] in ("aer_mps", "quimb", "pauli_prop"):
                res = f"⟨{o.get('observable')}⟩ = {o.get('value')}"
                if "max_bond_dim" in o:
                    res += f", χ_max {o['max_bond_dim']}"
                if "contraction_width_log2" in o:
                    res += f", Breite 2^{o['contraction_width_log2']:.0f}"
                if "truncated_one_norm" in o:
                    res += f", verworfene 1-Norm {o['truncated_one_norm']:.1e}, {o.get('final_terms')} Terme"
            elif c["tool"] == "aer_extstab":
                res = f"{o.get('hits_known_answer')}/{o.get('shots')} Shots korrekt, T = {o.get('t_count')}"
            elif c["tool"] == "pyzx":
                res = f"T-Count {o.get('tcount_before')} → {o.get('tcount_after')}"
            else:
                res = ""
            if "error" in o:
                res = f"**{o['error']}**"
            rows.append([c["id"], o.get("gates"), t, o.get("total_wall_s"), res])
        out += ["", "### Referenzwerkzeuge: Baselines auf dieser Maschine", "",
                f"Jeder Fall im eigenen Prozess, Timeout {r['timeout_s']:.0f} s. Zeit = Kernzeit des Werkzeugs, "
                "Wand = inkl. Python-Start und Import.", "",
                table(["Fall", "Gatter", "Zeit s", "Wand s", "Ergebnis"], rows)]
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
                agree.append([f"Kicked Ising 1D, n=100, {steps} Schritte, ⟨Z_50⟩",
                              ", ".join(f"{k}: {x:.12f}" for k, x in vals.items()), spread])
        if agree:
            out += ["", "**Übereinstimmung unabhängiger Werkzeuge bei 100 Qubits:**", "",
                    table(["Fall", "Werte", "max − min"], agree)]
    return "\n".join(out)


def main() -> None:
    machines = load_all()
    parts = [
        "# HARDWARE_BASELINE",
        "",
        "> **Generiert** von `scripts/phase0/make_report.py` ausschließlich aus `benchmarks/raw/baseline_*.json`. "
        "Nicht von Hand bearbeiten, sondern neu messen (`scripts/phase0/run_phase0.sh`) und neu generieren. "
        "Mit *abgeleitet* markierte Werte sind aus Messwerten berechnet, nicht selbst gemessen.",
        "",
    ]
    if not machines:
        parts.append("Keine Rohdaten gefunden.")
    for m, suites in sorted(machines.items()):
        parts += [f"## Maschine `{m}`", "", sec_system(suites), ""]
        for fn in (sec_membw, sec_placement, sec_svkernel, sec_derived, sec_gpu, sec_svd, sec_pin, sec_refs):
            s = fn(suites)
            if s:
                parts += [s, ""]
    missing = []
    if "pi5" not in machines:
        missing.append("**Raspberry Pi 5** – auf die ARM-Portierung verschoben (D-017). "
                       "`QG_MACHINE=pi5 scripts/phase0/run_phase0.sh` später auf dem Pi ausführen.")
    missing += ["BIOS-Einstellungen (PBO/Curve Optimizer, RAM-Takt und -Timings) sind ohne root nicht lesbar: "
                "vom Nutzer nachzutragen.",
                "CUDA/NVIDIA: kein Gerät vorhanden, nicht gemessen.",
                "PauliPropagation.jl: Julia nicht installiert, nur IBM `pauli-prop` als Baseline."]
    parts += ["## Offene Punkte", ""] + [f"* {x}" for x in missing] + ["", sec_sources(machines), ""]
    (C.REPO / "HARDWARE_BASELINE.md").write_text("\n".join(parts))
    print("wrote", C.REPO / "HARDWARE_BASELINE.md")


if __name__ == "__main__":
    main()
