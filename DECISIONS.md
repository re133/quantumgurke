# DECISIONS

Entscheidungen mit Begründung und Messwert (Masterplan Abschnitt 9). Neue Einträge unten anhängen,
alte nicht umschreiben, sondern per neuem Eintrag ablösen.

---

## D-001 · Phase-0-Code ist Wegwerf-Messcode (2026-12-08)
**Was:** Alle Phase-0-Programme liegen unter `scripts/phase0/` (C++/HIP-Mikrobenchmarks, Python-Treiber,
Referenz-Läufe). Kein `src/`, `include/qg/`, kein `pyproject.toml`, kein Engine-Code vor Phase 1.
**Warum:** Regel 3.2 "Messen vor Bauen" und strikt sequenzielle Phasen. Die Kernels in
`sv_kernel.cpp` / `gpu_bench.hip` sind bewusst naiv: Sie messen Hardware und Ausgangslage, nicht die
spätere E-SV-Leistung.

## D-002 · Entwicklungsumgebung (2026-12-08)
**Was:** `uv`-venv `.venv` mit dem System-Python 3.14.10; exakte Versionen in
`scripts/phase0/requirements-lock.txt`. Die Paket-Untergrenze bleibt Python ≥ 3.11 (Masterplan 1.1).
**Warum:** Alle Referenzwerkzeuge (Stim 1.16.0, Qiskit 2.6.3, Aer 0.18.4, quimb 1.16.0, cotengra 0.8.4,
PyZX 0.10.9, pauli-prop 0.2.1) haben Wheels für 3.14 und importieren dort (geprüft durch echten Import,
nicht nur durch Auflösen der Abhängigkeiten).

## D-003 · Qubit- und Bit-Reihenfolge: little-endian (2026-12-08)
**Was:** Qubit q ↔ Bit q des Amplitudenindex. Bitstrings werden wie bei Qiskit mit Qubit 0 ganz rechts
geschrieben. Das gilt für die HQ-IR, für alle Engines und für jeden Oracle-Vergleich.
**Werkzeuge:** Qiskit/Aer verwenden dieselbe Konvention. Bei Stim gilt sie mit `state_vector(endian="little")`,
Samples sind pro Qubit indiziert. quimb-Dense-Vektoren und PyZX-Matrizen sind big-endian (Qubit 0 =
höchstwertiges Bit) und werden in den Adaptern explizit umsortiert.
**Beleg:** `refs_crosscheck` → `conventions` (|q0 = 1⟩ auf 3 Qubits: Aer-Index 1, quimb-Index 4,
Stim-little-Index 1, PyZX-Index 4).

## D-004 · Toleranzen der Phase-0-Kreuzvalidierung (2026-12-08)
**Was:** Für Referenz-gegen-Referenz-Vergleiche bei 12 Qubits (Oracle: Aer statevector complex128):
Infidelity ≤ 1e-12 und max |Δψ| ≤ 1e-10 für Werkzeuge mit doppelter Genauigkeit (Qiskit `Statevector`,
quimb dense, Aer MPS). Infidelity ≤ 1e-6 für Werkzeuge mit einfacher Genauigkeit (Aer single, Stim
`state_vector` liefert complex64). Erwartungswerte: |Δ| ≤ 1e-10.
**Warum:** Diese Werte prüfen die Werkzeuge gegeneinander, nicht QuantumGurke. Die Engine-Toleranzen
(z. B. Phase 2: Fidelity ≥ 1 − 1e-6) kommen in Phase 1 nach `tests/thresholds.toml`.
**Hinweis:** Die Phase ist global-phasen-genau verglichen (max |Δψ|), nicht nur bis auf eine globale Phase.
Deshalb wird RZZ für quimb exakt als CX·RZ·CX umgeschrieben (quimbs QASM-Parser kennt `rzz` nicht).
Qiskits eigene Zerlegung über `cp` ändert die globale Phase, und QASM 2 überträgt diese nicht.

## D-005 · Baseline für Pauli-Propagation: IBM `pauli-prop` (2026-12-08)
**Was:** PyPI `pauli-prop` 0.2.1 ist das IBM/Qiskit-Projekt. Beleg aus dem installierten Quelltext:
"This code is a Qiskit project. (C) Copyright IBM 2025", Apache-2.0. Die PyPI-Metadaten selbst enthalten
weder Autor noch URL. PauliPropagation.jl wird **nicht** eingesetzt, weil Julia nicht installiert ist.
Der Punkt bleibt offen (siehe STATUS.md).
**Beleg:** Exakte Propagation ohne Trunkierung stimmt bei 12 Qubits bis auf ~5e-15 mit dem Statevector überein
(`refs_crosscheck` → `pauli_prop_exact`).

## D-006 · LAPACK-Quellen werden getrennt gemessen (2026-12-08)
**Was:** CMakes `FindLAPACK` wählt auf dem Monster **Intel MKL** (`/opt/intel/oneapi`, vom Nutzer
installiert). Die System-`liblapack` ist **Referenz-LAPACK 3.12.1**. pip-Nutzer bekommen OpenBLAS aus den
scipy-Wheels. Alle drei Quellen und rocSOLVER werden mit denselben Matrizen und Seeds gemessen.
**Warum:** Für E-MPS (SVD auf CPU oder GPU) zählt, was ein normaler Nutzer hat, nicht nur die Entwicklerkiste.

## D-007 · Pinning-Probe: Schutzregeln (2026-12-08)
**Was:** Ein Prozess pro Größe. Vor jedem Schritt muss MemAvailable ≥ Größe + 16 GiB Reserve sein. Jedes
Ergebnis wird sofort geschrieben, beim ersten Fehlschlag ist Schluss. Es gibt kein `sudo`, und Limits werden
nicht geändert. RLIMIT_MEMLOCK (8 MiB) und `ttm.pages_limit` werden mitprotokolliert.
**Warum:** Masterplan 3.8 "Der Rechner des Nutzers gehört dem Nutzer" und Stabilität (kein ECC).
