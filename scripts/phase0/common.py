"""Phase 0 helpers: run-condition metadata and raw-JSON output.

Every raw JSON written by Phase 0 carries the metadata collected here
(Masterplan Abschnitt 9, Regel 4). Values that cannot be read without root
(BIOS clock settings, PBO, RAM timings) are recorded as
"not recorded, user to supply" and are never guessed.

Portable: Linux x86-64 and aarch64 (Raspberry Pi 5). No ROCm assumption.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RAW_DIR = REPO / "benchmarks" / "raw"
BUILD_DIR = REPO / "build" / "phase0"
NOT_RECORDED = "not recorded, user to supply"


def _read(path: str | Path, default: str | None = None) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def _run(cmd: list[str], timeout: float = 20.0) -> str | None:
    if shutil.which(cmd[0]) is None and not Path(cmd[0]).exists():
        return None
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip()


def git_info() -> dict:
    head = _run(["git", "-C", str(REPO), "rev-parse", "HEAD"])
    status = _run(["git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=no"])
    return {
        "commit": head,
        "dirty": bool(status) if status is not None else None,
        "dirty_files": status.splitlines() if status else [],
    }


def meminfo() -> dict:
    out = {}
    text = _read("/proc/meminfo", "") or ""
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            out[key] = int(parts[0]) * 1024  # bytes
    keys = ["MemTotal", "MemAvailable", "MemFree", "SwapTotal", "SwapFree",
            "HugePages_Total", "Hugepagesize", "AnonHugePages"]
    return {k: out.get(k) for k in keys}


def mem_available_bytes() -> int:
    return meminfo()["MemAvailable"] or 0


def cgroup_memory_limit() -> str | None:
    # cgroup v2: find own cgroup and read memory.max
    cg = _read("/proc/self/cgroup", "") or ""
    for line in cg.splitlines():
        parts = line.split(":", 2)
        if len(parts) == 3 and parts[0] == "0":
            return _read(f"/sys/fs/cgroup{parts[2]}/memory.max")
    return None


def cpu_info() -> dict:
    model = None
    flags = ""
    for line in (_read("/proc/cpuinfo", "") or "").splitlines():
        if model is None and (line.startswith("model name") or line.startswith("Model")):
            model = line.split(":", 1)[1].strip()
        if not flags and (line.startswith("flags") or line.startswith("Features")):
            flags = line.split(":", 1)[1]
    flagset = set(flags.split())
    simd = [f for f in ("sse4_2", "avx", "avx2", "fma", "avx512f", "avx512vl", "avx512bw",
                        "asimd", "sve", "sve2") if f in flagset]
    # L3 domains from sysfs (hwloc output is recorded separately by the topology suite)
    l3 = {}
    cpu_root = Path("/sys/devices/system/cpu")
    for cpu_dir in sorted(cpu_root.glob("cpu[0-9]*")):
        for idx in cpu_dir.glob("cache/index*"):
            if _read(idx / "level") == "3":
                l3.setdefault(_read(idx / "shared_cpu_list"), _read(idx / "size"))
    return {
        "model": model,
        "machine": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "simd_flags": simd,
        "l3_domains": [{"cpus": k, "size": v} for k, v in l3.items()],
        "governor": _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"),
        "scaling_driver": _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_driver"),
        "boost": _read("/sys/devices/system/cpu/cpufreq/boost"),
        "amd_pstate_status": _read("/sys/devices/system/cpu/amd_pstate/status"),
    }


def rocm_info() -> dict | None:
    version = _read("/opt/rocm/.info/version")
    if version is None and shutil.which("hipconfig") is None:
        return None
    return {
        "rocm_version": version,
        "hip_version": _run(["hipconfig", "--version"]),
        "ttm_pages_limit": _read("/sys/module/ttm/parameters/pages_limit"),
        "amdgpu_no_system_mem_limit": _read("/sys/module/amdgpu/parameters/no_system_mem_limit"),
    }


def compiler_info() -> dict:
    return {
        "cxx": _run(["c++", "--version"]).splitlines()[0] if _run(["c++", "--version"]) else None,
        "cmake": (_run(["cmake", "--version"]) or "").splitlines()[0] or None,
    }


def collect_env(extra: dict | None = None) -> dict:
    uname = platform.uname()
    try:
        load = os.getloadavg()
    except OSError:
        load = None
    try:
        import resource
        memlock = resource.getrlimit(resource.RLIMIT_MEMLOCK)
    except Exception:  # pragma: no cover - non-POSIX
        memlock = None
    env = {
        "timestamp_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "git": git_info(),
        "platform": {
            "system": uname.system,
            "kernel": uname.release,
            "kernel_build": uname.version,
            "machine": uname.machine,
            "os_release": _read("/etc/os-release", "").splitlines()[:2] if _read("/etc/os-release") else None,
            "python": sys.version.split()[0],
        },
        "cpu": cpu_info(),
        "memory": meminfo(),
        "cgroup_memory_max": cgroup_memory_limit(),
        "rlimit_memlock": memlock,
        "thp_enabled": _read("/sys/kernel/mm/transparent_hugepage/enabled"),
        "thp_defrag": _read("/sys/kernel/mm/transparent_hugepage/defrag"),
        "loadavg": load,
        "board": {
            "vendor": _read("/sys/class/dmi/id/board_vendor"),
            "name": _read("/sys/class/dmi/id/board_name"),
            "bios_version": _read("/sys/class/dmi/id/bios_version"),
            "bios_date": _read("/sys/class/dmi/id/bios_date"),
            "device_tree_model": (_read("/proc/device-tree/model") or "").rstrip("\x00") or None,
        },
        "bios_settings": {
            "pbo_curve_optimizer": NOT_RECORDED,
            "ram_timings": NOT_RECORDED,
            "ram_speed": NOT_RECORDED,
        },
        "rocm": rocm_info(),
        "cuda": {"nvcc": _run(["nvcc", "--version"])} if shutil.which("nvcc") else None,
        "compiler": compiler_info(),
    }
    if extra:
        env.update(extra)
    return env


def machine_label() -> str:
    return os.environ.get("QG_MACHINE", platform.node() or "unknown")


def write_raw(suite: str, payload: dict, machine: str | None = None) -> Path:
    """Write one raw JSON immediately (so a later hang loses nothing)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    machine = machine or machine_label()
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = RAW_DIR / f"baseline_{machine}_{suite}_{stamp}.json"
    doc = {"suite": suite, "machine": machine, "env": collect_env(), "results": payload}
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=False, default=str))
    tmp.replace(path)
    return path


def cpu_busy_fraction(interval: float = 0.5) -> float | None:
    """Fraction of all CPUs busy during `interval` seconds (from /proc/stat), i.e. foreign load."""
    def snap():
        line = (_read("/proc/stat", "") or "").splitlines()[0].split()
        vals = [int(x) for x in line[1:]]
        return sum(vals), vals[3] + (vals[4] if len(vals) > 4 else 0)
    try:
        t0, i0 = snap()
        import time
        time.sleep(interval)
        t1, i1 = snap()
    except (IndexError, ValueError):
        return None
    return round(1.0 - (i1 - i0) / max(1, t1 - t0), 4)


def pre_run_snapshot() -> dict:
    """Load right before a measurement (no process names: raw JSONs may be published)."""
    try:
        load1 = os.getloadavg()[0]
    except OSError:
        load1 = None
    return {"loadavg_1m": load1, "cpu_busy_fraction_0p5s": cpu_busy_fraction(),
            "mem_available": mem_available_bytes()}


def run_json(cmd: list[str], env: dict | None = None, timeout: float | None = None) -> dict:
    """Run a benchmark binary that prints exactly one JSON document on stdout."""
    pre = pre_run_snapshot()
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    proc = subprocess.run(cmd, capture_output=True, text=True, env=full_env, timeout=timeout)
    if proc.returncode != 0:
        return {"error": f"exit {proc.returncode}", "stdout": proc.stdout[-4000:], "stderr": proc.stderr[-4000:],
                "cmd": cmd, "_pre_run": pre}
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {"error": f"bad json: {exc}", "stdout": proc.stdout[-4000:], "cmd": cmd}
    if proc.stderr.strip():
        data["_stderr"] = proc.stderr[-2000:]
    data["_pre_run"] = pre
    return data


L3_SOURCE = {"source": None}


def l3_cpu_sets() -> list[list[int]]:
    """CPU sets per L3 domain. Prefers hwloc (as the plan requires), falls back to sysfs.
    The source actually used is left in L3_SOURCE["source"] and recorded by the topology suite."""
    sets: list[list[int]] = []
    if shutil.which("hwloc-calc"):
        n = _run(["hwloc-calc", "--number-of", "L3Cache", "all"])
        if n and n.isdigit():
            for i in range(int(n)):
                pus = _run(["hwloc-calc", "--physical-output", "-I", "pu", f"L3Cache:{i}"])
                if pus:
                    sets.append(sorted(int(x) for x in pus.split(",")))
    if sets:
        L3_SOURCE["source"] = "hwloc-calc"
        return sets
    seen = []
    for cpu_dir in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*")):
        for idx in cpu_dir.glob("cache/index*"):
            if _read(idx / "level") == "3":
                lst = _read(idx / "shared_cpu_list")
                if lst and lst not in seen:
                    seen.append(lst)
    for lst in seen:
        cpus = []
        for part in lst.split(","):
            if "-" in part:
                a, b = part.split("-")
                cpus.extend(range(int(a), int(b) + 1))
            else:
                cpus.append(int(part))
        sets.append(sorted(cpus))
    if sets:
        L3_SOURCE["source"] = "sysfs"
        return sets
    L3_SOURCE["source"] = "fallback: all CPUs as one domain (no L3 information)"
    return [list(range(os.cpu_count() or 1))]


def physical_core_first_threads() -> dict[int, list[int]]:
    """Map core id -> list of logical CPUs (SMT siblings), from sysfs."""
    cores: dict[tuple[str, str], list[int]] = {}
    for cpu_dir in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*")):
        cpu = int(cpu_dir.name[3:])
        core = _read(cpu_dir / "topology/core_id")
        pkg = _read(cpu_dir / "topology/physical_package_id")
        if core is None:
            continue
        cores.setdefault((pkg or "0", core), []).append(cpu)
    return {i: sorted(v) for i, (_, v) in enumerate(sorted(cores.items(), key=lambda kv: min(kv[1])))}
