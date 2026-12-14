"""Live limits. Neither swap nor file cache in constrained cgroups is budgeted."""
from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

import psutil

GIB = 1 << 30


def parse_size(text: str) -> int:
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*([KMGT]?)(i?B)?", text.strip(), re.I)
    if not match:
        raise ValueError("Speicher z. B. als 512MiB oder 2GiB angeben")
    number, unit, suffix = match.groups()
    base = 1000 if suffix and suffix.lower() == "b" else 1024
    value = float(number) * base ** " KMGT".index(unit.upper())
    if not math.isfinite(value) or value < 1:
        raise ValueError("Ungültige Speichergröße")
    return int(value)


def cgroup_limits(root=Path("/sys/fs/cgroup"), membership=Path("/proc/self/cgroup")):
    """Return smallest capacity and smallest remaining headroom across ancestors."""
    try:
        lines = membership.read_text().splitlines()
    except OSError:
        return None, None
    caps, remaining = [], []
    for line in lines:
        _, controllers, name = line.split(":", 2)
        if controllers == "":
            mount, maximum, usage = root, "memory.max", "memory.current"
        elif "memory" in controllers.split(","):
            mount, maximum, usage = root / "memory", "memory.limit_in_bytes", "memory.usage_in_bytes"
        else:
            continue
        path = mount
        for part in ("", *Path(name.lstrip("/")).parts):
            if part == "..":
                break
            path /= part
            try:
                raw = (path / maximum).read_text().strip()
            except FileNotFoundError:
                continue
            except OSError:
                remaining.append(0)
                continue
            if raw == "max":
                continue
            try:
                cap = int(raw)
                if cap >= 1 << 60:  # unlimited on v1
                    continue
                caps.append(cap)
                used = int((path / usage).read_text())
                remaining.append(max(0, cap - used))
            except (OSError, ValueError):
                remaining.append(0)
    return min(caps, default=None), min(remaining, default=None)


def process_headroom():
    if os.name != "posix":
        return {}
    import resource

    info = psutil.Process().memory_info()
    limits = {}
    for key, used in (("AS", info.vms), ("DATA", getattr(info, "data", info.vms))):
        soft, _ = resource.getrlimit(getattr(resource, f"RLIMIT_{key}"))
        if soft != resource.RLIM_INFINITY:
            limits[key] = max(0, soft - used)
    return limits


def budget(total, available, cap=None, remaining=None, process=None, max_memory=None):
    effective = min(total, cap) if cap is not None else total
    limits = [effective, available, *(process or {}).values()]
    if remaining is not None:
        limits.append(remaining)
    free = min(limits)
    reserve = max(GIB, (effective * 15 + 99) // 100)
    safe = max(0, free - reserve)
    if max_memory is not None and max_memory <= 0:
        raise ValueError("Speicherlimit muss positiv sein")
    chosen = safe if max_memory is None else min(free, max_memory)
    return dict(total=total, available=available, effective=effective, headroom=free,
                cgroup_limit=cap, cgroup_remaining=remaining, process_remaining=process or {},
                reserve=reserve, budget=chosen, reserve_reduced=chosen > safe)


def memory_snapshot(max_memory=None):
    vm = psutil.virtual_memory()
    cap, remaining = cgroup_limits() if sys.platform == "linux" else (None, None)
    return dict(**budget(vm.total, vm.available, cap, remaining, process_headroom(), max_memory),
                swap_total=psutil.swap_memory().total)


def dense_limit(size: int, amplitude_bytes: int):
    return (size // amplitude_bytes).bit_length() - 1


def engine_limits(size: int, qubits: int = 100):
    """Planning estimates for future engines, with temporary workspace included."""
    if qubits < 1:
        raise ValueError("Mindestens ein Qubit erforderlich")
    return {
        "complex64": dense_limit(size, 8),
        "complex128": dense_limit(size, 16),
        "mps_qubits": qubits,
        "mps_bond_estimate": math.isqrt(size // (16 * qubits + 256)),
        "pauli_terms_estimate": size // 80,
        "frame_entries_estimate": size // 96,
    }
