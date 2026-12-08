"""Minimal Phase 0 test-circuit generators (fixed seeds, Qiskit QuantumCircuit output).

Families from the masterplan (Phase 1 turns these into the real test library):
  clifford_random, hidden_shift (Clifford or with CCZ), qaoa_1d, qaoa_2d, kicked_ising_1d,
  qft_product, random_brickwork, plus mirror(U) = U followed by U^dagger.

Convention (DECISIONS.md D-003): qubit q <-> bit q of the amplitude index (little-endian),
identical to Qiskit/Aer. Measured bitstrings in Qiskit notation have qubit 0 rightmost.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

import numpy as np
from qiskit import QuantumCircuit, qasm2


@dataclass
class Case:
    family: str
    params: dict
    circuit: QuantumCircuit
    clifford: bool = False
    known_bitstring: int | None = None  # deterministic outcome index (little-endian), if known
    extras: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        p = "_".join(f"{k}{v}" for k, v in self.params.items())
        return f"{self.family}_{p}"


_C1 = ("h", "s", "sdg", "x", "y", "z", "id")


def clifford_random(n: int, depth: int, seed: int) -> Case:
    rng = np.random.default_rng(seed)
    qc = QuantumCircuit(n)
    for layer in range(depth):
        for q in range(n):
            g = _C1[rng.integers(len(_C1))]
            if g != "id":
                getattr(qc, g)(q)
        perm = rng.permutation(n)
        for a, b in zip(perm[0::2], perm[1::2]):
            qc.cx(int(a), int(b))
    return Case("clifford_random", {"n": n, "d": depth, "seed": seed}, qc, clifford=True)


def hidden_shift(m: int, n_ccz: int, seed: int) -> Case:
    """Bravyi-Gosset style hidden shift on n = 2m qubits with a Maiorana-McFarland bent function.

    f(x, y) = x.y XOR g(y), x = qubits 0..m-1, y = qubits m..2m-1; g = XOR of n_ccz random
    cubic monomials (CCZ, non-Clifford) or, for n_ccz = 0, of m//2 random quadratic ones (CZ).
    g appears in both oracles, so the circuit has 2*n_ccz CCZ = 14*n_ccz T gates.
    Dual: f~(x, y) = x.y XOR g(x).  Circuit H O_{f(.+s)} H O_{f~} H |0> = |s>.
    """
    rng = np.random.default_rng(seed)
    n = 2 * m
    s = int(rng.integers(0, 2**n))
    monos = []
    if n_ccz > 0:
        for _ in range(n_ccz):
            monos.append(tuple(sorted(int(v) for v in rng.choice(m, size=3, replace=False))))
    else:
        for _ in range(max(1, m // 2)):
            monos.append(tuple(sorted(int(v) for v in rng.choice(m, size=2, replace=False))))

    def oracle(qc: QuantumCircuit, g_offset: int) -> None:
        for i in range(m):
            qc.cz(i, m + i)
        for mono in monos:
            qs = [g_offset + v for v in mono]
            if len(qs) == 3:
                qc.ccz(*qs)
            else:
                qc.cz(*qs)

    qc = QuantumCircuit(n)
    qc.h(range(n))
    shift = [q for q in range(n) if s >> q & 1]
    if shift:
        qc.x(shift)
    oracle(qc, m)  # g on y
    if shift:
        qc.x(shift)
    qc.h(range(n))
    oracle(qc, 0)  # dual: g on x
    qc.h(range(n))
    # two oracles with n_ccz CCZ each, 7 T per CCZ
    return Case("hidden_shift", {"n": n, "ccz": n_ccz, "seed": seed}, qc, clifford=(n_ccz == 0),
                known_bitstring=s, extras={"t_count": 14 * n_ccz})


def _qaoa(n: int, edges: list[tuple[int, int]], p: int, seed: int) -> QuantumCircuit:
    rng = np.random.default_rng(seed)
    gammas = rng.uniform(0.1, 0.9, size=p)
    betas = rng.uniform(0.1, 0.9, size=p)
    qc = QuantumCircuit(n)
    qc.h(range(n))
    for layer in range(p):
        for a, b in edges:
            qc.rzz(float(2 * gammas[layer]), a, b)
        for q in range(n):
            qc.rx(float(2 * betas[layer]), q)
    return qc


def qaoa_1d(n: int, p: int, seed: int) -> Case:
    edges = [(i, i + 1) for i in range(n - 1)] + ([(n - 1, 0)] if n > 2 else [])
    return Case("qaoa_1d", {"n": n, "p": p, "seed": seed}, _qaoa(n, edges, p, seed))


def qaoa_2d(rows: int, cols: int, p: int, seed: int) -> Case:
    def q(r: int, c: int) -> int:
        return r * cols + c

    edges = [(q(r, c), q(r, c + 1)) for r in range(rows) for c in range(cols - 1)]
    edges += [(q(r, c), q(r + 1, c)) for r in range(rows - 1) for c in range(cols)]
    return Case("qaoa_2d", {"r": rows, "c": cols, "p": p, "seed": seed}, _qaoa(rows * cols, edges, p, seed))


def kicked_ising_1d(n: int, steps: int, theta_h: float) -> Case:
    """Kim et al. 2023 style: per step RX(theta_h) on all qubits, then RZZ(-pi/2) on even, then odd bonds."""
    qc = QuantumCircuit(n)
    for _ in range(steps):
        for q in range(n):
            qc.rx(theta_h, q)
        for start in (0, 1):
            for a in range(start, n - 1, 2):
                qc.rzz(-math.pi / 2, a, a + 1)
    return Case("kicked_ising_1d", {"n": n, "steps": steps, "th": round(theta_h, 4)}, qc)


def qft_product(n: int, seed: int) -> Case:
    """Random product state (RY, RZ per qubit) followed by an explicit QFT (H, CP, final swaps)."""
    rng = np.random.default_rng(seed)
    qc = QuantumCircuit(n)
    for q in range(n):
        qc.ry(float(rng.uniform(0, math.pi)), q)
        qc.rz(float(rng.uniform(0, 2 * math.pi)), q)
    for j in reversed(range(n)):
        qc.h(j)
        for k in reversed(range(j)):
            qc.cp(math.pi / 2 ** (j - k), k, j)
    for q in range(n // 2):
        qc.swap(q, n - 1 - q)
    return Case("qft_product", {"n": n, "seed": seed}, qc)


def random_brickwork(n: int, depth: int, seed: int) -> Case:
    """Random U3 on every qubit, then CZ on alternating even/odd neighbour pairs (1D brickwork)."""
    rng = np.random.default_rng(seed)
    qc = QuantumCircuit(n)
    for layer in range(depth):
        for q in range(n):
            th, ph, la = rng.uniform(0, 2 * math.pi, size=3)
            qc.u(float(th), float(ph), float(la), q)
        for a in range(layer % 2, n - 1, 2):
            qc.cz(a, a + 1)
    return Case("random_brickwork", {"n": n, "d": depth, "seed": seed}, qc)


def mirror(case: Case) -> Case:
    qc = case.circuit.compose(case.circuit.inverse())
    return Case(case.family + "_mirror", dict(case.params), qc, clifford=case.clifford, known_bitstring=0)


def qasm_text(case: Case) -> str:
    return qasm2.dumps(case.circuit)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def crosscheck_library(n_small: int = 12) -> list[Case]:
    """Small instances (every exact oracle can handle them) for the cross-checks."""
    m = n_small // 2
    cases = [
        clifford_random(n_small, 8, seed=1),
        hidden_shift(m, 0, seed=2),
        hidden_shift(m, 3, seed=3),
        qaoa_1d(n_small, 2, seed=4),
        qaoa_2d(3, 4, 2, seed=5),
        kicked_ising_1d(n_small, 5, 0.3),
        qft_product(n_small, seed=6),
        random_brickwork(n_small, 8, seed=7),
    ]
    cases += [mirror(c) for c in (cases[0], cases[6], cases[7])]
    return cases
