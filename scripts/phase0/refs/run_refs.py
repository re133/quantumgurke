"""Phase 0: run the reference tools on the test library.

  crosscheck  small instances (12 qubits): every exact reference against Aer statevector complex128,
              known answers, endianness checks  -> raw JSON suite "refs_crosscheck"
  baseline    larger instances per tool (time, result, error measure), every case in its own
              subprocess with a timeout -> raw JSON suite "refs_baseline" (rewritten after each case)
  circuits    write the crosscheck library as OpenQASM 2.0 to benchmarks/circuits + manifest

Convention (DECISIONS.md D-003): little-endian, qubit q <-> bit q of the index, as Qiskit/Aer.
quimb dense vectors and PyZX matrices are big-endian and are converted explicitly here.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import common as C  # noqa: E402
import generators as G  # noqa: E402

TOL = {  # pass criteria for the cross-check (documented in DECISIONS.md D-004)
    "double_infidelity": 1e-12,
    "double_max_abs_diff": 1e-10,
    "single_infidelity": 1e-6,
    # Aer MPS (default internal SVD): measured max |dpsi| 4.9e-9 at infidelity 5e-15 (D-008)
    "aer_mps_max_abs_diff": 1e-7,
    "expectation_abs_diff": 1e-10,
    "known_answer_prob": 1e-10,  # P(expected bitstring) >= 1 - this (mirror: return probability 1)
}


# ----------------------------------------------------------------------------- helpers

def to_little_endian(psi_big, n):
    return psi_big.reshape([2] * n).transpose(list(reversed(range(n)))).ravel()


def compare(ref, psi) -> dict:
    import numpy as np

    psi = np.asarray(psi, dtype=np.complex128)
    ov = np.vdot(ref, psi)
    fid = float(abs(ov) ** 2 / (np.vdot(ref, ref).real * np.vdot(psi, psi).real))
    return {"infidelity": max(0.0, 1.0 - fid), "max_abs_diff": float(np.max(np.abs(ref - psi)))}


def rzz_as_cx_rz_cx(qc):
    """Exact (phase-preserving) rewrite RZZ(t) a,b -> CX a,b; RZ(t) b; CX a,b (quimb's QASM parser lacks rzz)."""
    from qiskit import QuantumCircuit

    out = QuantumCircuit(qc.num_qubits)
    for inst in qc.data:
        qs = [qc.find_bit(b).index for b in inst.qubits]
        if inst.operation.name == "rzz":
            out.cx(qs[0], qs[1])
            out.rz(float(inst.operation.params[0]), qs[1])
            out.cx(qs[0], qs[1])
        else:
            out.append(inst.operation, qs)
    return out


def quimb_circuit(qc):
    import quimb.tensor as qtn
    from qiskit import qasm2

    return qtn.Circuit.from_openqasm2_str(qasm2.dumps(rzz_as_cx_rz_cx(qc)))


def to_stim(qc):
    import stim

    names = {"h": "H", "s": "S", "sdg": "S_DAG", "x": "X", "y": "Y", "z": "Z", "cx": "CX", "cz": "CZ",
             "swap": "SWAP"}
    sc = stim.Circuit()
    for inst in qc.data:
        qs = [qc.find_bit(b).index for b in inst.qubits]
        sc.append(names[inst.operation.name], qs)
    return sc


def to_pyzx(qc):
    import pyzx as zx

    names = {"h": "HAD", "x": "NOT", "z": "Z", "s": "S", "cz": "CZ", "cx": "CNOT", "ccz": "CCZ"}
    zc = zx.Circuit(qc.num_qubits)
    for inst in qc.data:
        zc.add_gate(names[inst.operation.name], *[qc.find_bit(b).index for b in inst.qubits])
    return zc


def aer_state(qc, method="statevector", precision="double"):
    import numpy as np
    from qiskit import transpile
    from qiskit_aer import AerSimulator

    sim = AerSimulator(method=method, precision=precision)
    c = qc.copy()
    c.save_statevector()
    res = sim.run(transpile(c, sim, optimization_level=0)).result()
    return np.asarray(res.get_statevector(), dtype=np.complex128), res.results[0].metadata


def z_on_zero_state(op) -> float:
    """<0...0| O |0...0> for a SparsePauliOp: sum of coefficients of terms without X/Y."""
    import numpy as np

    mask = ~np.any(op.paulis.x, axis=1)
    return float(np.sum(op.coeffs[mask]).real)


# ----------------------------------------------------------------------------- crosscheck

def available(module: str) -> bool:
    """Optional reference tools may be missing on some platforms (e.g. no Stim wheel for Linux aarch64)."""
    import importlib.util

    return importlib.util.find_spec(module) is not None


OPTIONAL = ("quimb", "stim", "pyzx", "pauli_prop")


def convention_checks() -> dict:
    """Pin down every tool's bit order with |q0 = 1> on 3 qubits (expected little-endian index 1)."""
    import numpy as np
    from qiskit import QuantumCircuit

    qc = QuantumCircuit(3)
    qc.x(0)
    out = {}
    expected = {"aer_index_of_q0": 1}
    a, _ = aer_state(qc)
    out["aer_index_of_q0"] = int(np.argmax(np.abs(a)))
    if available("quimb"):
        q = quimb_circuit(qc)
        out["quimb_dense_index_of_q0"] = int(np.argmax(np.abs(q.psi.to_dense().ravel())))
        expected["quimb_dense_index_of_q0"] = 4
    if available("stim"):
        import stim

        sim = stim.TableauSimulator()
        sim.do(to_stim(qc))
        out["stim_little_index_of_q0"] = int(np.argmax(np.abs(sim.state_vector(endian="little"))))
        expected["stim_little_index_of_q0"] = 1
    if available("pyzx"):
        import pyzx as zx

        zc = zx.Circuit(3)
        zc.add_gate("NOT", 0)
        out["pyzx_matrix_col0_index_of_q0"] = int(np.argmax(np.abs(zc.to_matrix()[:, 0])))
        expected["pyzx_matrix_col0_index_of_q0"] = 4
    out["expected"] = expected
    out["pass"] = all(out[k] == v for k, v in expected.items())
    return out


def crosscheck(machine: str) -> None:
    import numpy as np
    from qiskit import transpile
    from qiskit.quantum_info import Operator, SparsePauliOp, Statevector
    from qiskit_aer import AerSimulator

    have = {m: available(m) for m in OPTIONAL}
    res = {"tolerances": TOL, "conventions": convention_checks(), "cases": [],
           "skipped_tools": [m for m, ok in have.items() if not ok]}
    if res["skipped_tools"]:
        print("  not installed, skipped:", res["skipped_tools"])
    print("conventions:", res["conventions"])
    for case in G.crosscheck_library(12):
        n = case.circuit.num_qubits
        rec = {"name": case.name, "qubits": n, "gates": case.circuit.size(),
               "ops": {k: int(v) for k, v in case.circuit.count_ops().items()}, "checks": {}}
        ref, _ = aer_state(case.circuit)
        chk = rec["checks"]
        chk["qiskit_statevector"] = compare(ref, Statevector(case.circuit).data)
        if have["quimb"]:
            chk["quimb_dense"] = compare(ref, to_little_endian(quimb_circuit(case.circuit).psi.to_dense().ravel(), n))
        chk["aer_mps"] = compare(ref, aer_state(case.circuit, "matrix_product_state")[0])
        chk["aer_statevector_single"] = compare(ref, aer_state(case.circuit, precision="single")[0])
        if case.clifford and have["stim"]:
            import stim

            sim = stim.TableauSimulator()
            sim.do(to_stim(case.circuit))
            chk["stim_state_vector_c64"] = compare(ref, sim.state_vector(endian="little"))
        if case.known_bitstring is not None:
            probs = np.abs(ref) ** 2
            rec["known_answer"] = {"expected": case.known_bitstring, "aer_argmax": int(np.argmax(probs)),
                                   "aer_prob": float(probs[case.known_bitstring])}
            if case.clifford and have["stim"]:
                sc = to_stim(case.circuit)
                sc.append("M", range(n))
                shots = sc.compile_sampler(seed=5).sample(64)
                vals = [int(sum(int(b) << i for i, b in enumerate(row))) for row in shots]
                rec["known_answer"]["stim_hits"] = sum(v == case.known_bitstring for v in vals)
                rec["known_answer"]["stim_shots"] = len(vals)
        for name, c in chk.items():
            single = name in ("aer_statevector_single", "stim_state_vector_c64")
            lim = TOL["single_infidelity"] if single else TOL["double_infidelity"]
            diff_lim = TOL["aer_mps_max_abs_diff"] if name == "aer_mps" else TOL["double_max_abs_diff"]
            c["pass"] = c["infidelity"] <= lim and (single or c["max_abs_diff"] <= diff_lim)
        res["cases"].append(rec)
        print(f"  {case.name}: " + ", ".join(f"{k}={'ok' if v['pass'] else 'FAIL'}" for k, v in chk.items()))

    # Pauli propagation (exact, no truncation) vs Aer expectation values
    pp = []
    pp_cases = ()
    if have["pauli_prop"]:
        from pauli_prop import propagate_through_circuit

        pp_cases = ((G.kicked_ising_1d(12, 5, 0.3), [("Z", [6])]), (G.qaoa_1d(12, 2, seed=4), [("ZZ", [5, 6])]))
    for case, paulis in pp_cases:
        obs = SparsePauliOp.from_sparse_list([(p, q, 1.0) for p, q in paulis], 12)
        ref = float(Statevector(case.circuit).expectation_value(obs).real)
        t0 = time.perf_counter()
        op, trunc = propagate_through_circuit(obs, case.circuit, max_terms=2**22, atol=0.0, frame="h")
        val = z_on_zero_state(op)
        pp.append({"case": case.name, "observable": str(paulis), "statevector": ref, "pauli_prop": val,
                   "abs_diff": abs(ref - val), "terms": len(op), "truncated_one_norm": trunc,
                   "seconds": time.perf_counter() - t0, "pass": abs(ref - val) <= TOL["expectation_abs_diff"]})
    res["pauli_prop_exact"] = pp
    print("  pauli_prop:", [(p["case"], p["abs_diff"], p["pass"]) for p in pp])

    # Extended stabilizer: known-answer sampling on a small non-Clifford hidden shift
    hs = G.hidden_shift(4, 2, seed=11)
    # norm_estimation: the default Metropolis sampler is documented to fail on circuits with many
    # zero-probability outcomes, which is exactly the hidden-shift case (D-009)
    es = AerSimulator(method="extended_stabilizer", extended_stabilizer_sampling_method="norm_estimation")
    qm = hs.circuit.copy()
    qm.measure_all()
    t0 = time.perf_counter()
    cnt = es.run(transpile(qm, es, optimization_level=0), shots=5, seed_simulator=3).result().get_counts()
    hits = sum(v for k, v in cnt.items() if int(k, 2) == hs.known_bitstring)
    res["extended_stabilizer_known_answer"] = {"case": hs.name, "sampling_method": "norm_estimation", "shots": 5,
                                               "hits": hits, "seconds": time.perf_counter() - t0, "pass": hits == 5}
    print("  ext-stab hidden shift:", hits, "/ 5")

    # PyZX: translation checked against Qiskit's unitary (big-endian -> bit reversal), then full_reduce
    if have["pyzx"]:
        import pyzx as zx

        zc = to_pyzx(hs.circuit)
        U = Operator(hs.circuit).data
        nq = hs.circuit.num_qubits
        perm = [int(format(i, f"0{nq}b")[::-1], 2) for i in range(2**nq)]
        Ubig = U[np.ix_(perm, perm)]
        M = zc.to_matrix()
        idx = np.unravel_index(np.argmax(np.abs(Ubig)), Ubig.shape)
        phase = M[idx] / Ubig[idx]
        g = zc.to_graph()
        zx.full_reduce(g)
        opt = zx.extract_circuit(g.copy()).to_basic_gates()
        res["pyzx"] = {"case": hs.name, "translation_max_abs_diff": float(np.max(np.abs(Ubig * phase - M))),
                       "tcount_before": zx.tcount(zc), "tcount_after_full_reduce": zx.tcount(opt),
                       "optimised_equals_original": bool(zx.compare_tensors(zc, opt, preserve_scalar=False))}
        res["pyzx"]["pass"] = res["pyzx"]["translation_max_abs_diff"] < 1e-10 and res["pyzx"]["optimised_equals_original"]
        print("  pyzx:", res["pyzx"])

    flat = [c["pass"] for r in res["cases"] for c in r["checks"].values()]
    flat += [p["pass"] for p in pp] + [res["extended_stabilizer_known_answer"]["pass"], res["conventions"]["pass"]]
    if "pyzx" in res:
        flat.append(res["pyzx"]["pass"])
    for r in res["cases"]:
        ka = r.get("known_answer")
        if ka:
            ka["pass"] = (ka["aer_argmax"] == ka["expected"] and ka["aer_prob"] >= 1 - TOL["known_answer_prob"]
                          and ka.get("stim_hits", 0) == ka.get("stim_shots", 0))
            flat.append(ka["pass"])
    res["all_pass"] = all(flat)
    res["versions"] = tool_versions()
    print("refs_crosscheck all_pass =", res["all_pass"], "->", C.write_raw("refs_crosscheck", res, machine))
    if not res["all_pass"]:
        # Masterplan 9.3: a red check means stop and report, so the driver script must not continue
        raise SystemExit("refs_crosscheck FAILED - see the raw JSON")


def tool_versions() -> dict:
    import importlib.metadata as md

    out = {}
    for d in ("numpy", "scipy", "stim", "qiskit", "qiskit-aer", "quimb", "cotengra", "pyzx", "pauli-prop"):
        try:
            out[d] = md.version(d)
        except md.PackageNotFoundError:
            out[d] = "not installed"
    return out


# ----------------------------------------------------------------------------- baseline cases

def baseline_cases() -> list[dict]:
    """Per tool: the instances measured on this machine. Dense sizes follow MemAvailable."""
    avail = C.mem_available_bytes()
    cases = [
        {"id": "stim_clifford_n1000_d100", "tool": "stim", "n": 1000, "d": 100, "shots": 1000},
        {"id": "stim_clifford_n10000_d10", "tool": "stim", "n": 10000, "d": 10, "shots": 1000},
    ]
    for prec, amp in (("single", 8), ("double", 16)):
        for n in (20, 24, 26, 28, 30):
            if (1 << n) * amp * 3 <= avail:  # Aer state + headroom
                cases.append({"id": f"aer_sv_{prec}_brickwork_n{n}_d10", "tool": "aer_sv", "precision": prec,
                              "family": "random_brickwork", "n": n, "d": 10})
    if (1 << 28) * 16 * 3 <= avail:
        cases.append({"id": "aer_sv_double_qft_product_n28", "tool": "aer_sv", "precision": "double",
                      "family": "qft_product", "n": 28})
    for n, p in ((50, 1), (50, 2), (100, 1), (100, 2)):
        cases.append({"id": f"aer_mps_qaoa1d_n{n}_p{p}", "tool": "aer_mps", "family": "qaoa_1d", "n": n, "p": p})
        cases.append({"id": f"quimb_qaoa1d_n{n}_p{p}", "tool": "quimb", "family": "qaoa_1d", "n": n, "p": p})
    for steps in (5, 10):
        cases.append({"id": f"aer_mps_kicked_ising_n100_s{steps}", "tool": "aer_mps", "family": "kicked_ising_1d",
                      "n": 100, "steps": steps})
        cases.append({"id": f"quimb_kicked_ising_n100_s{steps}", "tool": "quimb", "family": "kicked_ising_1d",
                      "n": 100, "steps": steps})
    for steps in (5, 10, 20):
        for mt in (10**4, 10**5, 10**6):
            cases.append({"id": f"pauliprop_kicked_ising_n100_s{steps}_mt{mt}", "tool": "pauli_prop",
                          "n": 100, "steps": steps, "max_terms": mt})
    for m, ccz in ((10, 1), (10, 2), (10, 3), (20, 2)):  # default sampler: fast, but wrong here (D-009)
        cases.append({"id": f"aer_extstab_metropolis_hidden_shift_n{2 * m}_ccz{ccz}", "tool": "aer_extstab",
                      "m": m, "ccz": ccz, "shots": 10, "sampling": "resampled_metropolis"})
    for m, ccz, shots in ((4, 2, 10), (10, 1, 3)):  # correct for deterministic output, but slow
        cases.append({"id": f"aer_extstab_normest_hidden_shift_n{2 * m}_ccz{ccz}", "tool": "aer_extstab",
                      "m": m, "ccz": ccz, "shots": shots, "sampling": "norm_estimation"})
    for m, ccz in ((20, 4), (20, 8), (30, 8)):
        cases.append({"id": f"pyzx_hidden_shift_n{2 * m}_ccz{ccz}", "tool": "pyzx", "m": m, "ccz": ccz})
    return cases


def run_one(case: dict) -> dict:
    import numpy as np

    tool = case["tool"]
    out: dict = {}
    if tool == "stim":
        c = G.clifford_random(case["n"], case["d"], seed=21)
        t0 = time.perf_counter()
        sc = to_stim(c.circuit)
        sc.append("M", range(case["n"]))
        t1 = time.perf_counter()
        sampler = sc.compile_sampler(seed=1)
        t2 = time.perf_counter()
        sampler.sample(case["shots"])
        t3 = time.perf_counter()
        import stim

        ts = stim.TableauSimulator()
        t4 = time.perf_counter()
        ts.do(to_stim(c.circuit))
        t5 = time.perf_counter()
        out = {"gates": c.circuit.size(), "convert_s": t1 - t0, "compile_sampler_s": t2 - t1,
               "sample_s": t3 - t2, "tableau_do_s": t5 - t4, "result_type": "samples"}
    elif tool == "aer_sv":
        from qiskit import transpile
        from qiskit_aer import AerSimulator

        if case["family"] == "random_brickwork":
            c = G.random_brickwork(case["n"], case["d"], seed=31)
        else:
            c = G.qft_product(case["n"], seed=32)
        # enable_truncation=False: otherwise Aer simulates only the light cone of the saved observable
        # (first run: 30 qubits in 0.3 ms, required_memory_mb 1) and the full-state throughput is not measured.
        sim = AerSimulator(method="statevector", precision=case["precision"], enable_truncation=False)
        from qiskit.quantum_info import SparsePauliOp

        qc = c.circuit.copy()
        qc.save_expectation_value(SparsePauliOp("Z"), [0], label="z0")
        tq = transpile(qc, sim, optimization_level=0)
        t0 = time.perf_counter()
        r = sim.run(tq).result()
        wall = time.perf_counter() - t0
        md = r.results[0].metadata
        out = {"gates": c.circuit.size(), "wall_s": wall, "aer_time_taken_s": r.results[0].time_taken,
               "z0": float(r.data(0)["z0"]), "fusion": md.get("fusion"), "parallel_state_update":
               md.get("parallel_state_update"), "required_memory_mb": md.get("required_memory_mb"),
               "result_type": "expectation (full state simulated)"}
    elif tool == "aer_mps":
        from qiskit import transpile
        from qiskit.quantum_info import SparsePauliOp
        from qiskit_aer import AerSimulator

        n = case["n"]
        if case["family"] == "qaoa_1d":
            c = G.qaoa_1d(n, case["p"], seed=41)
            obs, qubits = SparsePauliOp("ZZ"), [n // 2, n // 2 + 1]
        else:
            c = G.kicked_ising_1d(n, case["steps"], 0.3)
            obs, qubits = SparsePauliOp("Z"), [n // 2]
        sim = AerSimulator(method="matrix_product_state")
        qc = c.circuit.copy()
        qc.save_expectation_value(obs, qubits, label="obs")
        qc.save_matrix_product_state(label="mps")
        t0 = time.perf_counter()
        # no transpile(): the simulator target reports 63 qubits and transpile() refuses n=100; the circuits
        # only contain gates the MPS method supports natively (h, rx, rzz)
        r = sim.run(qc).result()
        wall = time.perf_counter() - t0
        mps = r.data(0)["mps"]
        bonds = [len(l) for l in mps[1]]
        out = {"gates": c.circuit.size(), "wall_s": wall, "value": float(r.data(0)["obs"]),
               "observable": f"{obs.paulis[0]} on {qubits}", "max_bond_dim": max(bonds) if bonds else 1,
               "truncation_threshold": "default", "result_type": "expectation"}
    elif tool == "quimb":
        n = case["n"]
        if case["family"] == "qaoa_1d":
            c = G.qaoa_1d(n, case["p"], seed=41)
            import quimb as qu

            op, where = qu.pauli("Z") & qu.pauli("Z"), (n // 2, n // 2 + 1)
            label = f"ZZ on {list(where)}"
        else:
            c = G.kicked_ising_1d(n, case["steps"], 0.3)
            import quimb as qu

            op, where = qu.pauli("Z"), (n // 2,)
            label = f"Z on {list(where)}"
        t0 = time.perf_counter()
        qcirc = quimb_circuit(c.circuit)
        t1 = time.perf_counter()
        # quimb indexes qubits like Qiskit (qubit i = register index i); only dense vectors are big-endian
        val = qcirc.local_expectation(op, where, optimize="auto-hq", simplify_sequence="ADCRS")
        t2 = time.perf_counter()
        rehs = qcirc.local_expectation_rehearse(op, where, optimize="auto-hq", simplify_sequence="ADCRS")
        out = {"gates": c.circuit.size(), "build_s": t1 - t0, "contract_s": t2 - t1, "value": float(np.real(val)),
               "observable": label, "contraction_width_log2": float(rehs["W"]),
               "contraction_cost_log10": float(rehs["C"]), "result_type": "expectation (exact contraction)"}
    elif tool == "pauli_prop":
        from qiskit.quantum_info import SparsePauliOp
        from pauli_prop import propagate_through_circuit

        n = case["n"]
        c = G.kicked_ising_1d(n, case["steps"], 0.3)
        obs = SparsePauliOp.from_sparse_list([("Z", [n // 2], 1.0)], n)
        t0 = time.perf_counter()
        op, trunc = propagate_through_circuit(obs, c.circuit, max_terms=case["max_terms"], atol=0.0, frame="h")
        out = {"gates": c.circuit.size(), "wall_s": time.perf_counter() - t0, "value": z_on_zero_state(op),
               "observable": f"Z on [{n // 2}]", "final_terms": len(op), "truncated_one_norm": float(trunc),
               "result_type": "expectation (truncated Heisenberg propagation; truncated_one_norm is the "
                              "1-norm of discarded coefficients, not a rigorous error bound)"}
    elif tool == "aer_extstab":
        from qiskit import transpile
        from qiskit_aer import AerSimulator

        c = G.hidden_shift(case["m"], case["ccz"], seed=51)
        sim = AerSimulator(method="extended_stabilizer", extended_stabilizer_sampling_method=case["sampling"])
        qm = c.circuit.copy()
        qm.measure_all()
        t0 = time.perf_counter()
        cnt = sim.run(transpile(qm, sim, optimization_level=0), shots=case["shots"],
                      seed_simulator=7).result().get_counts()
        hits = sum(v for k, v in cnt.items() if int(k, 2) == c.known_bitstring)
        out = {"gates": c.circuit.size(), "t_count": c.extras["t_count"], "wall_s": time.perf_counter() - t0,
               "shots": case["shots"], "hits_known_answer": hits, "sampling_method": case["sampling"],
               "result_type": "samples"}
    elif tool == "pyzx":
        import pyzx as zx

        c = G.hidden_shift(case["m"], case["ccz"], seed=61)
        zc = to_pyzx(c.circuit)
        t0 = time.perf_counter()
        g = zc.to_graph()
        zx.full_reduce(g)
        t1 = time.perf_counter()
        opt = zx.extract_circuit(g.copy()).to_basic_gates()
        t2 = time.perf_counter()
        out = {"gates": c.circuit.size(), "tcount_before": zx.tcount(zc), "tcount_after": zx.tcount(opt),
               "full_reduce_s": t1 - t0, "extract_s": t2 - t1, "result_type": "rewritten circuit (T-count)",
               "equivalence_checked": "only at small n in refs_crosscheck (tensor comparison)"}
    else:
        raise ValueError(tool)
    return out


def baseline(machine: str, timeout: float, only: str | None) -> None:
    cases = [c for c in baseline_cases() if only is None or only in c["id"]]
    res = {"versions": tool_versions(), "threads": os.cpu_count(), "timeout_s": timeout, "cases": []}
    path = None
    for case in cases:
        t0 = time.perf_counter()
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "one", json.dumps(case)],
                                  capture_output=True, text=True, timeout=timeout)
            if proc.returncode == 0:
                out = json.loads(proc.stdout.strip().splitlines()[-1])
            else:
                out = {"error": f"exit {proc.returncode}", "stderr": proc.stderr[-3000:]}
        except subprocess.TimeoutExpired:
            out = {"error": f"timeout after {timeout} s"}
        out["total_wall_s"] = round(time.perf_counter() - t0, 3)
        res["cases"].append({**case, **{"out": out}})
        short = {k: out.get(k) for k in ("wall_s", "contract_s", "sample_s", "value", "error", "hits_known_answer",
                                         "tcount_after", "max_bond_dim") if k in out}
        print(f"  {case['id']}: {short}")
        if path is None:
            path = C.write_raw("refs_baseline", res, machine)
        else:
            doc = {"suite": "refs_baseline", "machine": machine, "env": C.collect_env(), "results": res}
            path.write_text(json.dumps(doc, indent=1, default=str))
    print("refs_baseline ->", path)


def write_circuits() -> None:
    out_dir = C.REPO / "benchmarks" / "circuits"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for case in G.crosscheck_library(12):
        txt = G.qasm_text(case)
        path = out_dir / f"{case.name}.qasm"
        path.write_text(txt)
        manifest.append({"file": path.name, "family": case.family, "params": case.params,
                         "qubits": case.circuit.num_qubits, "gates": case.circuit.size(),
                         "clifford": case.clifford, "known_bitstring": case.known_bitstring,
                         "sha256": G.sha256(txt)})
    (out_dir / "manifest.json").write_text(json.dumps({"convention": "little-endian (qubit q = bit q)",
                                                       "generator": "scripts/phase0/refs/generators.py",
                                                       "circuits": manifest}, indent=1))
    print(f"wrote {len(manifest)} circuits to {out_dir}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["crosscheck", "baseline", "circuits", "one"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--machine", default=C.machine_label())
    ap.add_argument("--timeout", type=float, default=900.0)
    args = ap.parse_args()
    if args.cmd == "crosscheck":
        crosscheck(args.machine)
    elif args.cmd == "baseline":
        baseline(args.machine, args.timeout, args.arg)
    elif args.cmd == "circuits":
        write_circuits()
    else:
        print(json.dumps(run_one(json.loads(args.arg)), default=float))


if __name__ == "__main__":
    main()
