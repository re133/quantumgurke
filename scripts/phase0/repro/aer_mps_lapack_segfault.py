"""Reproducer: qiskit-aer 0.18.4 (PyPI wheel), method="matrix_product_state" with mps_lapack=True
crashes with SIGSEGV (exit 139) on the monster (CachyOS, Python 3.14.10).

Circuit: 12-qubit kicked Ising, 5 steps of RX(0.3) on all qubits + RZZ(-pi/2) on even then odd bonds.
Bisection (2026-12-08): n=12 with 1..4 steps and n=3..10 with 5 steps run fine; n=12, 5 steps crashes.
The default (mps_lapack=False) does not crash. Run: .venv/bin/python scripts/phase0/repro/aer_mps_lapack_segfault.py
"""
import math

from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator

n, steps = 12, 5
qc = QuantumCircuit(n)
for _ in range(steps):
    for q in range(n):
        qc.rx(0.3, q)
    for start in (0, 1):
        for a in range(start, n - 1, 2):
            qc.rzz(-math.pi / 2, a, a + 1)
qc.save_statevector()
print(AerSimulator(method="matrix_product_state", mps_lapack=True).run(qc).result().status)
