"""HQ-IR for bound, unitary circuits. Qubit zero is the least significant bit."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

MAX_BYTES = 2 << 20
MAX_QUBITS = 100_000
MAX_GATES = 100_000

# Qiskit operation names grouped by (arity, number of real parameters).
_SIGNATURES = {
    (1, 0): "id x y z h s sdg t tdg sx sxdg",
    (1, 1): "rx ry rz p u1",
    (1, 2): "u2",
    (1, 3): "u u3",
    (2, 0): "cx cy cz ch swap iswap ecr csx",
    (2, 1): "cp crx cry crz rxx ryy rzz rzx cu1",
    (2, 3): "cu3",
    (2, 4): "cu",
    (3, 0): "ccx ccz cswap",
}
GATES = {name: sig for sig, names in _SIGNATURES.items() for name in names.split()}
_QASM_NAMES = GATES.keys() | {"CX", "U", "barrier"}


@dataclass(frozen=True, slots=True)
class Gate:
    name: str
    qubits: tuple[int, ...]
    params: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class Circuit:
    qubits: int
    gates: tuple[Gate, ...]
    global_phase: float = 0.0

    def __post_init__(self):
        if type(self.qubits) is not int or not 1 <= self.qubits <= MAX_QUBITS:
            raise ValueError("Ungültige Registergröße")
        if len(self.gates) > MAX_GATES or not math.isfinite(self.global_phase):
            raise ValueError("Ungültige Schaltungsgröße oder Phase")
        for gate in self.gates:
            if GATES.get(gate.name) != (len(gate.qubits), len(gate.params)):
                raise ValueError(f"Gatter nicht unterstützt oder ungültig: {gate.name}")
            if len(set(gate.qubits)) != len(gate.qubits) or any(
                type(q) is not int or not 0 <= q < self.qubits for q in gate.qubits
            ):
                raise ValueError("Ungültige Qubit-Indizes")
            if not all(map(math.isfinite, gate.params)):
                raise ValueError("Nicht endlicher Winkel")

    def to_qiskit(self):
        from qiskit import QuantumCircuit
        from qiskit.circuit.library.standard_gates import get_standard_gate_name_mapping

        mapping = get_standard_gate_name_mapping()
        result = QuantumCircuit(self.qubits, global_phase=self.global_phase)
        for g in self.gates:
            op = mapping[g.name].base_class(*g.params)
            result.append(op, g.qubits)
        return result


def from_qiskit(qc) -> Circuit:
    from qiskit.circuit.library.standard_gates import get_standard_gate_name_mapping

    if qc.num_parameters or qc.num_clbits:
        raise ValueError("Nur gebundene Schaltungen ohne klassische Bits werden unterstützt")
    if len(qc.data) > MAX_GATES:
        raise ValueError("Zu viele Gatter")
    mapping = get_standard_gate_name_mapping()
    gates = []
    for item in qc.data:
        op = item.operation
        if op.name == "barrier":
            continue
        if (op.name not in GATES or op.name not in mapping
                or op.base_class is not mapping[op.name].base_class):
            raise ValueError(f"Unbekanntes Gatter: {op.name}")
        indices = tuple(qc.find_bit(q).index for q in item.qubits)
        gates.append(Gate(op.name, indices, tuple(map(float, op.params))))
    return Circuit(qc.num_qubits, tuple(gates), float(qc.global_phase))


def _bounded_source(source: str):
    """Bound allocation before invoking Qiskit. Only indexed scalar operands are allowed."""
    if len(source) > MAX_BYTES or len(source.encode()) > MAX_BYTES:
        raise ValueError("QASM-Datei zu groß")
    text = re.sub(r"//[^\n]*", "", source)
    header = re.match(r"\s*OPENQASM\s+([23])(?:\.0)?\s*;", text)
    if not header:
        raise ValueError("OPENQASM 2.0 oder 3.0 erwartet")
    version = int(header[1])
    body = text[header.end():]
    lib = "qelib1.inc" if version == 2 else "stdgates.inc"
    body = re.sub(r'^\s*include\s+"' + re.escape(lib) + r'"\s*;', "", body, count=1)
    # Permit the two fixed macros emitted by Qiskit. Match parameter and
    # operand order as well as names, so custom semantics cannot be lost.
    body = re.sub(r"\bgate\s+ccz\s+(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*\{\s*h\s+\3\s*;"
                  r"\s*ccx\s+\1\s*,\s*\2\s*,\s*\3\s*;\s*h\s+\3\s*;\s*\}", "", body)
    if version == 3:
        body = re.sub(r"\bgate\s+rzz\s*\(\s*(\w+)\s*\)\s*(\w+)\s*,\s*(\w+)\s*\{"
                      r"\s*cx\s+\2\s*,\s*\3\s*;\s*rz\s*\(\s*\1\s*\)\s*\3\s*;"
                      r"\s*cx\s+\2\s*,\s*\3\s*;\s*\}", "", body)
    registers = {}
    count = 0
    for stmt in body.split(";"):
        stmt = stmt.strip()
        if not stmt:
            continue
        decl = re.fullmatch(r"qreg\s+(\w+)\s*\[\s*([0-9]+)\s*\]", stmt)
        decl3 = re.fullmatch(r"qubit\s*\[\s*([0-9]+)\s*\]\s*(\w+)", stmt)
        if decl or decl3:
            name, width = decl.groups() if decl else (decl3[2], decl3[1])
            if name in registers or not 0 < int(width) <= MAX_QUBITS:
                raise ValueError("Ungültige Registergröße")
            registers[name] = int(width)
            continue
        op = re.fullmatch(r"(\w+)\s*(?:\(([0-9.eEpi+*/(),\s-]{1,256})\))?\s*(.+)", stmt, re.S)
        if not op or op[1] not in _QASM_NAMES or "**" in (op[2] or ""):
            raise ValueError("Anweisung außerhalb der unterstützten QASM-Teilmenge")
        for operand in op[3].split(","):
            bit = re.fullmatch(r"\s*(\w+)\s*\[\s*([0-9]+)\s*\]\s*", operand)
            if not bit or int(bit[2]) >= registers.get(bit[1], 0):
                raise ValueError("Einzeln indizierte Qubits erwartet")
        count += 3 if version == 3 and op[1] in {"ccz", "rzz"} else 1
        if count > MAX_GATES:
            raise ValueError("Zu viele Gatter")
    if not 0 < sum(registers.values()) <= MAX_QUBITS:
        raise ValueError("Ungültige Registergröße")
    return version


def loads_qasm(source: str) -> Circuit:
    """Import the supported OpenQASM 2/3 subset via the optional Qiskit parsers."""
    version = _bounded_source(source)
    if version == 2:
        from qiskit import qasm2
        from qiskit.circuit.library import CCZGate

        instructions = [*qasm2.LEGACY_CUSTOM_INSTRUCTIONS,
                        qasm2.CustomInstruction("ccz", 0, 3, CCZGate, builtin=False)]
        qc = qasm2.loads(source, custom_instructions=instructions)
    else:
        from qiskit import qasm3

        qc = qasm3.loads(source).decompose(gates_to_decompose=["ccz", "rzz"])
    return from_qiskit(qc)
