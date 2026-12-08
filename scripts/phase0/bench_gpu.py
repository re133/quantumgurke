"""GPU measurements for Phase 0 (ROCm on the monster; skipped cleanly elsewhere).

Suites:
  gpu_rocm_check  toolchain verification: device, smoke kernel, rocBLAS s/dgemm (FP32:FP64 rate), rocSOLVER vs LAPACK
  gpu_bench       H2D / D2H / bidirectional (pageable, pinned, registered), D2D, gate kernels in VRAM
  gpu_svd         rocSOLVER gesvd / gesvdj timings (E-MPS CPU-vs-GPU SVD decision)
  gpu_pin         maximum pinnable host memory (hipHostRegister, hipHostMalloc); run LAST
"""

from __future__ import annotations

import argparse
import time

import common as C

GIB = 1 << 30


def have(tool: str) -> bool:
    return (C.BUILD_DIR / tool).exists()


def suite_rocm_check(machine: str) -> None:
    r = C.run_json([str(C.BUILD_DIR / "rocm_check")], timeout=900)
    print("  rocm_check:", {k: r.get(k) for k in ("devices", "smoke_kernel", "rocsolver_cgesvd_vs_lapack")})
    print("gpu_rocm_check ->", C.write_raw("gpu_rocm_check", r, machine))


def suite_gpu_bench(machine: str) -> None:
    r = C.run_json([str(C.BUILD_DIR / "gpu_bench"), "--reps", "5", "--max-qubits", "30",
                    "--transfer-mib", "64,256,1024,4096"], timeout=3600)
    print("  gpu_bench transfers:", [(t["mode"], t["mib"], t["h2d_gbps_median"]) for t in r.get("transfers", [])])
    print("gpu_bench ->", C.write_raw("gpu_bench", r, machine))


def suite_gpu_svd(machine: str) -> None:
    r = C.run_json([str(C.BUILD_DIR / "svd_gpu"), "--sizes", "128,256,512,1024,2048", "--reps", "3"],
                   timeout=7200)
    print("gpu_svd ->", C.write_raw("gpu_svd", r, machine))


def suite_pin(machine: str, reserve_gib: float, steps: list[float]) -> None:
    """One subprocess per size; check MemAvailable first; persist after every step; stop at first failure."""
    import resource

    res = {"reserve_gib": reserve_gib, "steps_planned": steps,
           "rlimit_memlock": resource.getrlimit(resource.RLIMIT_MEMLOCK), "series": {}}
    path = None
    for mode in ("register", "hostmalloc"):
        series = []
        res["series"][mode] = series
        for gib in steps:
            avail = C.mem_available_bytes() / GIB
            if avail < gib + reserve_gib:
                series.append({"gib": gib, "skipped": True,
                               "reason": f"MemAvailable {avail:.1f} GiB < {gib} + reserve {reserve_gib} GiB"})
                print(f"  pin {mode} {gib} GiB: skipped (MemAvailable {avail:.1f} GiB)")
                break
            t0 = time.time()
            r = C.run_json([str(C.BUILD_DIR / "pin_probe"), "--gib", str(gib), "--mode", mode], timeout=900)
            r["wall_s"] = round(time.time() - t0, 2)
            r["mem_available_before_gib"] = round(avail, 2)
            series.append(r)
            ok = r.get("ok", False)
            print(f"  pin {mode} {gib} GiB: ok={ok} {r.get('hip_error', r.get('error'))} "
                  f"tail H2D {r.get('tail_slice_h2d_gbps_best')} GB/s")
            # persist after every step (overwrite the same file)
            path = C.write_raw("gpu_pin", res, machine) if path is None else _rewrite(path, res, machine)
            if not ok:
                break
            time.sleep(2)  # let the kernel settle page accounting
    path = C.write_raw("gpu_pin", res, machine) if path is None else _rewrite(path, res, machine)
    print("gpu_pin ->", path)


def _rewrite(path, res, machine):
    import json

    doc = {"suite": "gpu_pin", "machine": machine, "env": C.collect_env(), "results": res}
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=1, default=str))
    tmp.replace(path)
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--machine", default=C.machine_label())
    ap.add_argument("--pin-reserve-gib", type=float, default=16.0)
    ap.add_argument("--pin-steps", default="1,2,4,8,16,32,48,56,60,62,64,72,80,96")
    ap.add_argument("suites", nargs="*", default=["rocm_check", "gpu_bench", "gpu_svd"])
    args = ap.parse_args()
    if not have("rocm_check"):
        print("HIP programs not built (no ROCm) - GPU suites skipped")
        return
    for s in args.suites:
        if s == "rocm_check":
            suite_rocm_check(args.machine)
        elif s == "gpu_bench":
            suite_gpu_bench(args.machine)
        elif s == "gpu_svd":
            suite_gpu_svd(args.machine)
        elif s == "pin":
            suite_pin(args.machine, args.pin_reserve_gib, [float(x) for x in args.pin_steps.split(",")])
        else:
            raise SystemExit(f"unknown suite {s}")


if __name__ == "__main__":
    main()
