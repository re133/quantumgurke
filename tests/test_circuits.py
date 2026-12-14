import json
import tomllib
from pathlib import Path

import numpy as np
import pytest
from qiskit import QuantumCircuit, qasm2, qasm3, transpile
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

import quantumgurke as qg
from scripts.phase0.refs import generators as gen

ROOT = Path(__file__).resolve().parents[1]
TOL = tomllib.loads((ROOT / "tests/thresholds.toml").read_text())["roundtrip"]
CASES = [case for case in gen.crosscheck_library() if not case.family.endswith("_mirror")]
CASES += [gen.mirror(case) for case in CASES]
LIB = ROOT / "benchmarks/circuits"
FILES = {c["file"] for c in json.loads((LIB / "manifest.json").read_text())["circuits"]}


def aer(circuit):
    sim = AerSimulator(method="statevector", precision="double", max_parallel_threads=1)
    qc = circuit.copy()
    qc.save_statevector()
    result = sim.run(transpile(qc, sim, optimization_level=0, num_processes=1)).result()
    return np.asarray(result.get_statevector())


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
@pytest.mark.parametrize("version", [2, 3])
def test_roundtrip(case, version):
    name = case.name + ".qasm"
    if version == 3:
        source = qasm3.dumps(case.circuit)
    else:
        source = (LIB / name).read_text() if name in FILES else qasm2.dumps(case.circuit)
    ir = qg.loads_qasm(source)
    assert ir.qubits == case.circuit.num_qubits
    ops = case.circuit.count_ops()
    extra = 2 * (ops.get("rzz", 0) + ops.get("ccz", 0)) if version == 3 else 0
    assert len(ir.gates) == case.circuit.size() + extra
    ref = aer(case.circuit)
    actual = aer(ir.to_qiskit())
    assert np.max(np.abs(actual - ref)) <= TOL["max_amplitude_error"]
    assert abs(1 - abs(np.vdot(ref, actual)) ** 2) <= TOL["max_infidelity"]
    if case.known_bitstring is not None:
        assert abs(actual[case.known_bitstring]) ** 2 >= 1 - TOL["known_answer_error"]


def test_qasm3_and_endianness():
    ir = qg.loads_qasm('OPENQASM 3.0; include "stdgates.inc"; qubit[3] q; x q[0]; cx q[0], q[2];')
    assert np.argmax(abs(aer(ir.to_qiskit()))) == 5
    assert ir.gates[-1].qubits == (0, 2)


def test_random_input_and_phase():
    qc = QuantumCircuit(3, global_phase=0.25)
    qc.ry(0.6, 1)
    qc.cx(1, 0)
    rng = np.random.default_rng(42)
    data = rng.normal(size=8) + 1j * rng.normal(size=8)
    initial = Statevector(data / np.linalg.norm(data))
    result = initial.evolve(qg.from_qiskit(qc).to_qiskit())
    assert np.max(abs(initial.evolve(qc).data - result.data)) <= TOL["max_amplitude_error"]


@pytest.mark.parametrize("body", [
    "qreg q[100001];", "qreg q[1]; x q[1];", "qreg q[12]; x q;",
    'include "other.inc"; qreg r[1];', "qreg q[3]; reset q[0];",
    "qreg q[1]; " + "x q[0];" * 100001, " " * (2 << 20),
], ids=["width", "index", "broadcast", "include", "reset", "gates", "bytes"])
def test_limits(body):
    with pytest.raises(ValueError):
        qg.loads_qasm("OPENQASM 2.0; " + body)


@pytest.mark.parametrize("gate", [qg.Gate("cx", (1, 1)), qg.Gate("x", (-1,)),
                                  qg.Gate("rz", (0,), (float("nan"),)), qg.Gate("unknown", ())])
def test_bad_ir(gate):
    with pytest.raises(ValueError):
        qg.Circuit(2, (gate,))
