# Project status

**Phase 1 complete on x86-64, 2026-12-14.** The [first CI run](https://github.com/re133/quantumgurke/actions/runs/49386024304)
passed all 11 jobs. The next step is a portable CPU statevector simulator and Stim integration.
The memory limits printed by `qgurke doctor` are capacity estimates. Simulation accuracy
and throughput still need to be measured.

## What we verified

* Linux and Windows passed the tests on Python 3.11, 3.12 and 3.14. Both wheel builds passed.
* Eight circuits and their eight mirrors went through OpenQASM 2 and 3, the internal circuit
  representation and back to Qiskit. Aer double-precision amplitudes agreed within the
  [test tolerances](tests/thresholds.toml).
* In containers limited to 2, 4 and 8 GiB, the preflight check detected the limit and
  rejected a 32-qubit dense state before allocating it.
* The Linux hardware check ran with and without Highway and hwloc. The ROCm probe passed
  on a Radeon RX 9070. CUDA is untested.

The [Linux verification run](benchmarks/raw/phase1_linux_2026-12-14T203005.json) includes
the hardware report, container results and source hashes. See [Contributing](CONTRIBUTING.md)
for instructions to repeat it.

## Hardware baseline

The [Phase 0 report](HARDWARE_BASELINE.md) uses 12 raw files from a clean checkout of
`3df0335`. The full run completed with `scripts/phase0/run_phase0.sh --with-pin`.
All 11 circuit checksums matched the manifest and the reference checks passed with all
tools present. See D-015 through D-017 in [the decision log](DECISIONS.md).

| Area | Evidence |
|---|---|
| CPU memory, gates and thread placement | `cpu_membw`, `cpu_stream_ref`, `cpu_svkernel`, `cpu_placement` |
| ROCm 10.2 on CachyOS, PCIe transfers and host registration up to 96 GiB | `gpu_rocm_check`, `gpu_bench`, `gpu_pin` |
| SVD with MKL, reference LAPACK, OpenBLAS and rocSOLVER | `cpu_svd`, `gpu_svd` |
| Stim, Aer, quimb, cotengra, PyZX and pauli-prop | `refs_crosscheck`, `refs_baseline` |

## Known issues and deferred work

* Aer MPS crashes with `mps_lapack=True`. The [reproducer](scripts/phase0/repro/aer_mps_lapack_segfault.py)
  and D-008 cover this. For deterministic outputs the extended-stabilizer sampler needs
  `norm_estimation` (D-009). Throughput comparisons need `enable_truncation=False` (D-010).
* BIOS tuning and RAM timings are unrecorded. Revisit GPU double precision in Phase 3
  and test host memory pinning under pressure before relying on it (D-012, D-014).
  PauliPropagation.jl remains an optional second reference for Phase 4.
* ARM64, including Raspberry Pi 5 and Apple Silicon, is deferred. Check Stim wheel availability
  again before starting that work (D-013).

### Raspberry Pi 5 baseline

Use a 64-bit OS with Git, CMake 3.24+, g++ with OpenMP, Python venv support and internet
access for dependencies. hwloc and LAPACK development files are optional.
Run `QG_MACHINE=pi5 scripts/phase0/run_phase0.sh` from a clean clone. Without ROCm the
GPU suites are omitted. If Stim must build from source, allow extra time and check the
reference results for missing tools. Keep the new `benchmarks/raw/baseline_pi5_*.json`
files with the regenerated report.

For offline transfer, run `git bundle create ../QuantumGurke.bundle main` on the source
machine. Copy the file to the Pi and run `git clone -b main QuantumGurke.bundle QuantumGurke`
to preserve the commit ID.
