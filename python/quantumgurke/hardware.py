"""Hardware discovery. Only calibration is cached. Free memory is always live."""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

import psutil

from . import _native
from .memory import GIB, dense_limit, engine_limits, memory_snapshot


def cpu_info():
    info = _native.topology()
    model = platform.processor() or platform.machine()
    if platform.system() == "Linux":
        try:
            fields = dict(line.split(":", 1) for line in
                          Path("/proc/cpuinfo").read_text().split("\n\n")[0].splitlines() if ":" in line)
            model = next((v.strip() for k, v in fields.items() if k.strip() == "model name"), model)
        except OSError:
            pass
    targets = info.get("highway")
    if targets:
        simd = targets[0].replace("AVX3", "AVX-512").replace("SSE4", "SSE4.2")
    else:
        from numpy._core._multiarray_umath import __cpu_features__ as features
        simd = next((flag for flag in ("AVX512F", "AVX2", "SSE42", "NEON") if features.get(flag)),
                    "unknown")
    return dict(model=model, architecture=platform.machine(), simd=simd,
                source=info.get("source", "psutil"), highway=targets,
                threads=info.get("threads") or psutil.cpu_count(),
                cores=info.get("cores") or psutil.cpu_count(logical=False),
                caches=info.get("caches", []), kinds=info.get("kinds", []))


def accelerators():
    results = []
    for backend, binary in (("ROCm", "probe_hip"), ("CUDA", "probe_cuda")):
        path = Path(_native.__file__).with_name(binary + (".exe" if os.name == "nt" else ""))
        if not path.is_file():
            results.append(dict(backend=backend, enabled=False, reason="probe not included in this build"))
            continue
        try:
            proc = subprocess.run([str(path)], capture_output=True, text=True, timeout=10)
            if proc.returncode:
                raise RuntimeError(proc.stderr.strip()[:250] or f"Exit {proc.returncode}")
            devices = json.loads(proc.stdout)
            if not isinstance(devices, list) or not devices:
                raise ValueError("No devices found")
            for dev in devices:
                if not 0 <= dev["free"] <= dev["total"] or not dev["fp64_flops"] > 0:
                    raise ValueError("Invalid GPU data")
                dev["complex64"] = dense_limit(max(0, dev["free"] - GIB), 8)
            results.extend(dict(backend=backend, enabled=True, **device) for device in devices)
        except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as error:
            results.append(dict(backend=backend, enabled=False, reason=str(error)))
    return results


def calibration(cpu, memory, gpus, refresh, cache):
    size = min(128 << 20, memory["budget"] // 8)
    if size < 8 << 20:
        return None
    size = 1 << (size.bit_length() - 1)
    identity = [1, cpu, memory["total"], size, [(d["backend"], d.get("name")) for d in gpus]]
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    if not refresh:
        try:
            doc = json.loads(cache.read_text())
            if doc["key"] == key and all(
                math.isfinite(doc[k]) and doc[k] > 0 for k in ("bandwidth_Bps", "hadamard_Bps")
            ):
                return doc
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            pass
    try:
        data = dict(key=key, size=size, threads=1,
                    bandwidth_Bps=_native.throughput(size, False),
                    hadamard_Bps=_native.throughput(size, True))
    except (MemoryError, RuntimeError):
        return None
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False, mode="w") as f:
            json.dump(data, f)
        os.replace(f.name, cache)
    except OSError:
        pass  # read-only home, e.g. CI or a container
    return data


def doctor(*, refresh=False, max_memory=None, cache=None, scratch=None):
    cpu = cpu_info()
    gpus = accelerators()
    cache = cache or Path(os.environ.get("XDG_CACHE_HOME", Path.home()/".cache")) / "quantumgurke/hardware.json"
    rates = calibration(cpu, memory_snapshot(max_memory), gpus, refresh, cache)
    mem = memory_snapshot(max_memory)
    size = mem["budget"]
    limits = engine_limits(size)
    label = ("Gurke" if size < 6*GIB else "Desktop" if size < 24*GIB else
             "Workstation" if size <= 80*GIB else "Monster")
    elapsed = None
    if rates and limits["complex64"] >= 1:
        elapsed = (16 << limits["complex64"]) / rates["hadamard_Bps"]
    return dict(cpu=cpu, memory=mem, gpu=gpus, limits=limits, performance_class=label,
                scratch_free=shutil.disk_usage(scratch or tempfile.gettempdir()).free,
                os=platform.system(), wsl="microsoft" in platform.release().lower(),
                calibration=rates, max_state_pass_seconds=elapsed)
