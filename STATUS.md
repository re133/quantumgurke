# STATUS

**Aktuelle Phase:** 0 – Messen & Baselines · **Zustand:** offen. Der Monster-Teil ist fertig, es fehlt die
Raspberry-Pi-5-Messung.

Siehe `masterplan_quantumgurke.md` (v3) für Ziele und Abnahmekriterien, `DECISIONS.md` für Entscheidungen und
`HARDWARE_BASELINE.md` (generiert) für alle Messwerte.

## Phase 0 – Abnahme: `HARDWARE_BASELINE.md` + `benchmarks/raw/baseline_*.json`, per Skript reproduzierbar

| Punkt | Stand |
|---|---|
| ROCm auf CachyOS verifiziert (hipcc, rocBLAS, rocSOLVER, gfx1201) | ✔ ROCm 10.2 aus den Arch-Paketen reicht, kein Distrobox nötig (`gpu_rocm_check`) |
| Monster: Speicherbandbreite, Kernel-Durchsatz, CCD-Pinning | ✔ `cpu_membw`, `cpu_stream_ref`, `cpu_svkernel`, `cpu_placement` |
| Monster: H2D/D2H/bidirektional, max. pinnbare Größe | ✔ `gpu_bench`, `gpu_pin` (≥ 96 GiB, Obergrenze nicht weiter getestet) |
| Monster: SVD CPU vs. GPU | ✔ `cpu_svd` (MKL, Referenz-LAPACK, OpenBLAS), `gpu_svd` (rocSOLVER) |
| Referenzwerkzeuge auf der Testbibliothek | ✔ Stim, Aer (statevector, MPS, extended_stabilizer), quimb + cotengra, PyZX, pauli-prop: Kreuzvalidierung bestanden (`refs_crosscheck`), Baselines in `refs_baseline` |
| Raspberry Pi 5: dieselben Messungen | **offen**, braucht den Pi |
| Reproduzierbar per Skript | ✔ `scripts/phase0/run_phase0.sh --with-pin` lief aus einem frischen Clone komplett durch (Exit 0). Der Report stammt aus genau diesem Lauf (D-015) |

## Was noch zu tun ist, bevor Phase 0 abgeschlossen ist

1. **Pi 5 messen.** Auf dem Pi (64-Bit-OS, `cmake`, `g++`, `python3-venv`, optional `hwloc`, `liblapack-dev`,
   Internet für pip): das Repo vom Monster holen (z. B. `git clone ssh://<monster>/<pfad>/QuantumGurke`), dann
   `QG_MACHINE=pi5 scripts/phase0/run_phase0.sh`.
   Das Skript erkennt ohne ROCm automatisch, dass die GPU-Suiten entfallen, und skaliert die Zustandsgrößen an
   MemAvailable. Danach `benchmarks/raw/baseline_pi5_*.json` und den neu generierten `HARDWARE_BASELINE.md`
   committen. **Stim hat kein Linux-aarch64-Wheel** (D-013): pip baut es aus dem Quellcode, das dauert auf dem
   Pi lange. Scheitert der Build, überspringt die Kreuzvalidierung Stim sichtbar, und die Stim-Baselines
   werden als Fehler protokolliert. pauli-prop hat ein aarch64-Wheel.
2. **BIOS-Einstellungen des Monsters nachtragen** (PBO/Curve Optimizer, RAM-Takt und -Timings). Ohne root
   nicht lesbar. In den JSONs steht "not recorded, user to supply".
3. Optional: Julia + PauliPropagation.jl als zweite Pauli-Propagation-Baseline (Masterplan Phase 4).

Erst danach Phase 1 (Fundament) beginnen. Vorläufige Richtungsentscheidungen für spätere Phasen stehen in
`DECISIONS.md` D-008 bis D-015. Zwei davon sind Korrekturkandidaten für den Masterplan, über die du entscheiden solltest: FP64 auf der GPU (D-012 Nr. 3) und Stim als Pflichtabhängigkeit (D-013). Außerdem ist das Pinning für E-OOC nicht belegt (D-014).

## Bekannte Werkzeugprobleme (Details in DECISIONS.md)
* Aer MPS `mps_lapack=True` stürzt ab (Reproducer `scripts/phase0/repro/`), Standardmodus hat ~5e-9
  Amplitudenfehler (D-008).
* Aer extended_stabilizer: Der Standard-Sampler ist bei deterministischen Ausgaben falsch, `norm_estimation`
  ist korrekt, aber sehr langsam (D-009).
* Aer statevector kürzt per Lichtkegel, Durchsatz-Baselines brauchen `enable_truncation=False` (D-010).
