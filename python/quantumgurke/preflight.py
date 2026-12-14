"""Admission check for dense CPU states. Does not allocate a state."""
from dataclasses import dataclass

from .memory import GIB, dense_limit, memory_snapshot


@dataclass(frozen=True)
class Plan:
    qubits: int
    required: int
    budget: int
    max_qubits: int
    seconds: float | None
    needs_confirmation: bool
    reserve_reduced: bool


def preflight(qubits: int, *, precision="complex64", passes=1, max_memory=None,
              bytes_per_second=None, threshold=600, memory=None) -> Plan:
    if type(qubits) is not int or not 1 <= qubits <= 1_000_000:
        raise ValueError("Invalid qubit count")
    if type(passes) is not int or passes < 1 or threshold < 0:
        raise ValueError("Invalid pass count or time limit")
    if precision not in ("complex64", "complex128"):
        raise ValueError("Precision must be complex64 or complex128")
    mem = memory_snapshot(max_memory) if memory is None else memory
    size = mem["budget"]
    width = 8 if precision == "complex64" else 16
    limit = dense_limit(size, width)
    if qubits > limit:
        need = f"{(width << qubits) / GIB:g} GiB" if qubits <= 63 else f"{width} × 2^{qubits} bytes"
        alternative = f"Try at most {limit} qubits" if limit > 0 else "Free some RAM first"
        raise MemoryError(f"{qubits} qubits ({precision}) need {need}. "
                          f"Budget is {size / GIB:.3g} GiB. {alternative}.")
    required = width << qubits
    seconds = (2 * required * passes / bytes_per_second) if bytes_per_second else None
    return Plan(qubits, required, size, limit, seconds, seconds is not None and seconds > threshold,
                mem["reserve_reduced"])
