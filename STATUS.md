# STATUS

**Phase 1 – Fundament** · Stand 2026-12-14. Phase 0 für x86-64 abgenommen (D-017).
Linux x86-64 ist lokal geprüft. Windows und die Ausführung der GitHub-Actions-Matrix sind offen.
ARM64 einschließlich Pi 5 und Apple Silicon folgt später.

## Phase 1

| Bereich | Ergebnis |
|---|---|
| Paket und CLI | C++20, scikit-build-core und nanobind. Linux-Wheel lokal mit und ohne Highway/hwloc gebaut. |
| QASM und HQ-IR | Acht Basisschaltungen und acht Spiegelungen jeweils über QASM 2 und 3 gegen Aer complex128 geprüft. |
| Hardware | `qgurke doctor` mit JSON, Kalibrierung, Speichergrenzen und isolierter ROCm-Probe auf der RX 9070 geprüft. CUDA ungeprüft. |
| Preflight | In Bubblewrap mit realen cgroup-Limits von 2, 4 und 8 GiB geprüft. Jede Umgebung hat den zu großen Zustand abgelehnt. |
| Tests | `.venv/bin/python -m pytest -q`. Rohdaten für die Linux-Hardwareprüfung und Container unter `benchmarks/raw/phase1_linux_*.json`. |
| CI | `.github/workflows/x86.yml` für Linux und Windows, Container und cibuildwheel angelegt. Noch kein CI-Lauf. |

**Nächster Schritt:** Windows-Build, CI-Matrix und Wheels prüfen. Phase 2 beginnt nach Abnahme des
Fundaments mit dem portablen CPU-Statevector und Stim. Die Speicherwerte aus `doctor` sind
Planungsgrenzen. Die Simulationsengine ist noch ausstehend.

Siehe `masterplan_quantumgurke.md` (v3) für Ziele und Abnahmekriterien, `DECISIONS.md` für Entscheidungen und
`HARDWARE_BASELINE.md` (generiert) für alle Messwerte.

**Stand 2026-12-14:** Der Pi 5 ist derzeit nicht verfügbar. Auf dem Monster ließ sich der Bericht aus
allen 12 Rohdateien von D-015 bytegenau reproduzieren. Die SHA-256-Prüfsummen aller 11 QASM-Dateien
stimmen mit `benchmarks/circuits/manifest.json` überein. Die separat wiederholte Kreuzvalidierung
bestand ohne ausgelassene Werkzeuge (D-016).

## Phase 0 – Abnahme: `HARDWARE_BASELINE.md` + `benchmarks/raw/baseline_*.json`, per Skript reproduzierbar

| Punkt | Stand |
|---|---|
| ROCm auf CachyOS verifiziert (hipcc, rocBLAS, rocSOLVER, gfx1201) | ✔ ROCm 10.2 aus den Arch-Paketen reicht, kein Distrobox nötig (`gpu_rocm_check`) |
| Monster: Speicherbandbreite, Kernel-Durchsatz, CCD-Pinning | ✔ `cpu_membw`, `cpu_stream_ref`, `cpu_svkernel`, `cpu_placement` |
| Monster: H2D/D2H/bidirektional, max. pinnbare Größe | ✔ `gpu_bench`, `gpu_pin` (≥ 96 GiB, Obergrenze nicht weiter getestet) |
| Monster: SVD CPU vs. GPU | ✔ `cpu_svd` (MKL, Referenz-LAPACK, OpenBLAS), `gpu_svd` (rocSOLVER) |
| Referenzwerkzeuge auf der Testbibliothek | ✔ Stim, Aer (statevector, MPS, extended_stabilizer), quimb + cotengra, PyZX, pauli-prop: Kreuzvalidierung bestanden (`refs_crosscheck`), Baselines in `refs_baseline` |
| Raspberry Pi 5: dieselben Messungen | mit ARM64 zurückgestellt (D-017) |
| Reproduzierbar per Skript | ✔ `scripts/phase0/run_phase0.sh --with-pin` lief aus einem frischen Clone komplett durch (Exit 0). Der Report stammt aus genau diesem Lauf (D-015) |

## Zurückgestellte Aufgaben

1. **Pi 5 messen.** Auf dem Pi (64-Bit-OS, Git, CMake ≥ 3.24, `g++` mit OpenMP, `python3-venv`, optional `hwloc`, `liblapack-dev`,
   Internet für pip): das Repo vom Monster holen (z. B. `git clone ssh://<monster>/<pfad>/QuantumGurke`), dann
   `QG_MACHINE=pi5 scripts/phase0/run_phase0.sh`.
   Das Skript erkennt ohne ROCm automatisch, dass die GPU-Suiten entfallen, und skaliert die Zustandsgrößen an
   MemAvailable. Danach `benchmarks/raw/baseline_pi5_*.json` und den neu generierten `HARDWARE_BASELINE.md`
   committen. **Stim hat kein Linux-aarch64-Wheel** (D-013): pip baut es aus dem Quellcode, das dauert auf dem
   Pi lange. Scheitert der Build, überspringt die Kreuzvalidierung Stim sichtbar, und die Stim-Baselines
   werden als Fehler protokolliert. pauli-prop hat ein aarch64-Wheel.

   **Übertragung ohne Git-Server** (lokal getestet). Auf dem Monster im Repo mit
   `git bundle create ../QuantumGurke.bundle main` den eingecheckten Stand sichern. Die Datei auf den Pi
   kopieren, dort mit `git clone -b main QuantumGurke.bundle QuantumGurke` auspacken und im neuen
   Projektverzeichnis den obigen Lauf starten. So bleibt der Git-Hash für die Messprotokolle erhalten.
2. **BIOS-Einstellungen des Monsters nachtragen** (PBO/Curve Optimizer, RAM-Takt und -Timings). Ohne root
   nicht lesbar. In den JSONs steht "not recorded, user to supply".
3. Optional: Julia + PauliPropagation.jl als zweite Pauli-Propagation-Baseline (Masterplan Phase 4).

Die Entscheidung zu FP64 auf der GPU folgt in Phase 3 (D-012 Nr. 3). Das Pinning für E-OOC
bleibt zu prüfen (D-014). Vor der ARM-Portierung die Verfügbarkeit von Stim erneut prüfen (D-013).

## Bekannte Werkzeugprobleme (Details in DECISIONS.md)
* Aer MPS `mps_lapack=True` stürzt ab (Reproducer `scripts/phase0/repro/`), Standardmodus hat ~5e-9
  Amplitudenfehler (D-008).
* Aer extended_stabilizer: Der Standard-Sampler ist bei deterministischen Ausgaben falsch, `norm_estimation`
  ist korrekt, aber sehr langsam (D-009).
* Aer statevector kürzt per Lichtkegel, Durchsatz-Baselines brauchen `enable_truncation=False` (D-010).
