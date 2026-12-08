"""CPU SVD timings for the E-MPS CPU-vs-GPU decision (portable).

Three LAPACK sources, each recorded by name:
  * svd_lapack         C++ against what CMake's FindLAPACK picked (here: Intel MKL if installed)
  * svd_lapack_system  C++ against the plain system liblapack/libblas
  * numpy / scipy      the LAPACK shipped in the PyPI wheels (scipy-openblas) - what pip users get
Same seeds and matrix sizes as svd_gpu.hip.
"""

from __future__ import annotations

import argparse
import json
import time

import common as C


def scipy_svd(sizes: list[int], reps: int) -> dict:
    import numpy as np
    import scipy
    import scipy.linalg as sla

    try:
        from threadpoolctl import threadpool_info
        pools = threadpool_info()
    except Exception as exc:  # pragma: no cover
        pools = [{"error": str(exc)}]
    out = {"numpy": np.__version__, "scipy": scipy.__version__, "threadpools": pools, "results": []}
    for n in sizes:
        rng = np.random.default_rng(1000 + n)
        for dtype, label in ((np.complex64, "c64"), (np.complex128, "c128")):
            a = (rng.standard_normal((n, n)) + 1j * rng.standard_normal((n, n))).astype(dtype)
            for driver in ("gesdd", "gesvd"):
                times = []
                for it in range(reps + 1):
                    t0 = time.perf_counter()
                    u, s, vh = sla.svd(a, full_matrices=False, lapack_driver=driver, check_finite=False)
                    t = time.perf_counter() - t0
                    if it > 0:
                        times.append(t)
                rec = (u * s) @ vh
                err = float(np.linalg.norm(rec - a) / np.linalg.norm(a))
                times.sort()
                out["results"].append({"type": label, "routine": driver, "n": n,
                                       "median_s": times[len(times) // 2], "best_s": times[0],
                                       "rel_reconstruction_err": err})
                print(f"  scipy {label} {driver} n={n}: {times[len(times) // 2]:.4f} s err {err:.1e}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--machine", default=C.machine_label())
    ap.add_argument("--sizes", default="128,256,512,1024,2048")
    ap.add_argument("--system-sizes", default="128,256,512,1024")
    ap.add_argument("--reps", type=int, default=3)
    args = ap.parse_args()
    info = json.loads((C.BUILD_DIR / "build_info.json").read_text())
    res = {"build_info": info}
    if (C.BUILD_DIR / "svd_lapack").exists():
        res["findlapack"] = C.run_json([str(C.BUILD_DIR / "svd_lapack"), "--sizes", args.sizes,
                                        "--reps", str(args.reps)], timeout=7200)
        res["findlapack"]["library"] = info.get("lapack_libraries")
        print("  findlapack done")
    if (C.BUILD_DIR / "svd_lapack_system").exists():
        res["system"] = C.run_json([str(C.BUILD_DIR / "svd_lapack_system"), "--sizes", args.system_sizes,
                                    "--reps", "1"], timeout=7200)
        res["system"]["library"] = {"lapack": info.get("system_lapack"), "blas": info.get("system_blas")}
        print("  system lapack done")
    res["scipy"] = scipy_svd([int(x) for x in args.sizes.split(",")], args.reps)
    print("cpu_svd ->", C.write_raw("cpu_svd", res, args.machine))


if __name__ == "__main__":
    main()
