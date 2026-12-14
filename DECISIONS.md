# Engineering decisions

Append new decisions with their rationale and evidence. Supersede an earlier
decision with a new entry. The [original German entries D-001 through D-019](https://github.com/re133/quantumgurke/blob/9fedf3352939a78ebb930e495fabbcbbf053b736/DECISIONS.md)
remain available with their original wording. Dates refer to the decisions.

## D-001 · Phase 0 code is disposable (2026-12-08)

Keep measurement programs, Python drivers and reference runs under `scripts/phase0/`.
Defer the actual engines, `src/`, `include/qg/` and `pyproject.toml` until Phase 1.
The simple CPU and GPU kernels in Phase 0 establish a hardware baseline.
Their throughput is not a prediction of E-SV performance.

## D-002 · Development environment (2026-12-08)

Use a uv virtual environment with system Python 3.14.10. Exact versions are in
`scripts/phase0/requirements-lock.txt`. Retain Python 3.11 as the minimum.
The development machine imported Stim 1.16.0, Qiskit 2.6.3, Aer 0.18.4, quimb
1.16.0, cotengra 0.8.4, PyZX 0.10.9 and pauli-prop 0.2.1 from Python 3.14 wheels.

## D-003 · Little-endian qubit ordering (2026-12-08)

Qubit q corresponds to bit q of the amplitude index. Write bitstrings with qubit 0
on the right, as in Qiskit. Use this convention in HQ-IR, every engine and all
comparisons. Qiskit and Aer already follow it. Use Stim's
`state_vector(endian="little")` and index samples by qubit. Reverse qubit order
in the adapters for quimb dense vectors and PyZX matrices.

In `refs_crosscheck` → `conventions`, setting qubit 0 of three gives index 1 in
Aer and little-endian Stim, and index 4 in quimb and PyZX.

## D-004 · Phase 0 reference tolerances (2026-12-08)

Compare 12-qubit reference outputs with Aer statevector complex128. Require
infidelity ≤ 1e-12 and max |Δψ| ≤ 1e-10 for double-precision Qiskit Statevector,
quimb dense and initially Aer MPS (updated in D-008). Single-precision Aer and
Stim complex64 require infidelity ≤ 1e-6. Expectation error must be ≤ 1e-10.
These checks compare reference tools with each other. Engine tolerances belong
in `tests/thresholds.toml` from Phase 1.

The amplitude comparison includes global phase. Expand RZZ as CX·RZ·CX for quimb,
whose QASM parser lacks RZZ. A Qiskit decomposition through CP changes the global
phase, which OpenQASM 2 cannot encode.

## D-005 · Pauli propagation reference (2026-12-08)

Use IBM pauli-prop 0.2.1. The installed source identifies the Qiskit project, IBM
copyright for 2025 and Apache-2.0 licensing. Author and URL were absent from PyPI
metadata. Julia was unavailable, so PauliPropagation.jl remains an optional
second baseline. Without truncation, expectation values matched the 12-qubit
statevector to about 5e-15 in `refs_crosscheck` → `pauli_prop_exact`.

## D-006 · Measure LAPACK implementations separately (2026-12-08)

FindLAPACK selects the locally installed Intel MKL under `/opt/intel/oneapi`.
The system library is reference LAPACK 3.12.1. SciPy wheels use OpenBLAS.
Compare all three with rocSOLVER using the same seeds and matrices to reflect
the SVD choices available to users of E-MPS.

## D-007 · Host registration precautions (2026-12-08)

Use a fresh process for each allocation. Require MemAvailable to exceed the
requested size by at least 16 GiB. Record each result immediately and stop at
the first failure. Record RLIMIT_MEMLOCK (8 MiB) and `ttm.pages_limit`.
Keep system limits unchanged and run without sudo. The machine lacks ECC.

## D-008 · Aer MPS accuracy and LAPACK crash (2026-12-08)

With its default SVD, Aer matrix_product_state reached infidelity around 5e-15
against Aer statevector at 12 qubits. Individual amplitudes differed by up to
4.9e-9 on kicked Ising and QFT. Neither `chop_threshold=0` nor
`matrix_product_state_truncation_threshold=1e-30` resolved this.
For Aer MPS only, change the maximum amplitude tolerance from 1e-10 to 1e-7.
Keep the infidelity limit at 1e-12.

`mps_lapack=True` exits with SIGSEGV (139) as bond dimension grows.
The [reproducer](scripts/phase0/repro/aer_mps_lapack_segfault.py) fails for 12
qubits and five kicked Ising steps. It runs with one to four steps at 12 qubits
or five steps at up to ten qubits. Use the default mode for comparison.
In Phase 5, use Aer statevector and dense or fully contracted quimb as exact references.

## D-009 · Aer extended-stabilizer sampling (2026-12-08)

The default `resampled_metropolis` sampler produced nearly random strings for
20- and 40-qubit hidden shift despite a deterministic statevector answer.
Many outputs have zero probability, a documented limitation of the sampler.
Preliminary runs with `norm_estimation` gave 10/10 correct shots, taking 39 s
at 8 qubits (28 T) and 942 s at 20 qubits (14 T). See `refs_baseline` for the
recorded comparison.

Check correctness with `norm_estimation` and label both methods in benchmarks.
The proposed Phase 7 comparison at 40–60 qubits and 20–60 T gates may take too
long. Consider smaller instances or probabilities for nondegenerate outputs.

## D-010 · Disable Aer light-cone truncation for throughput (2026-12-08)

Aer removes qubits outside the saved observable's light cone by default.
The first 30-qubit run took 0.3 ms and reported `required_memory_mb = 1`.
Set `enable_truncation=False` for full-state benchmarks. Evaluate the same
light-cone optimization for expectation values in the Phase 8 router.

## D-011 · Bandwidth accounting (2026-12-08)

On CachyOS, `/usr/bin/stream` is ImageMagick. Detect and skip it.
Use `numpy.copyto` as an independent cross-check. Its single-core memcpy with
non-temporal stores reached 42.0 GB/s. The `mem_bw` copy reached 26.6 GB/s
excluding write allocation per STREAM convention, or about 40 GB/s of bus
traffic when multiplied by 1.5.

The early `cpu_membw`, `cpu_placement` and `cpu_svkernel` results suggest:

* In-place read-modify-write reached 34.5 GB/s with all 32 threads and about
  38–40 GB/s with 1–8 threads across both L3 domains.
* A single-qubit gate reached memory bandwidth with SSE4.2 and AVX2. SIMD
  selection matters more for compute-heavy fused gates.
* Consider non-temporal stores for out-of-place writes and E-OOC compression.
  Write allocation can consume a third of the bandwidth.

## D-012 · Initial findings on Monster (2026-12-08)

These are provisional directions based on the [hardware baseline](HARDWARE_BASELINE.md).
Recheck them with production kernels. D-014 corrects two interpretations below.
D-015 identifies the authoritative data set.

1. **CPU threads, Phase 2.** Two threads, one per L3 domain, achieved 42.5 GB/s
   for in-place RMW versus 34.5 GB/s with 32 threads. Measure the best count
   for bandwidth-bound passes and spread physical cores across L3 domains.
   Dense four-qubit fusion achieved 15.9 GB/s with eight threads and 27–29 GB/s
   with 32.
2. **CPU fusion.** The simple dense FP32 kernels maintained about 30 GB/s
   through k = 4 on low target indices, then dropped to 20–24 GB/s at k = 5.
   Start at four and measure with Highway. The generic AVX2 v3 kernel at k = 1–2
   gave 23–27 GB/s versus 32 GB/s with SSE4.2 in two runs. Investigate code generation.
3. **GPU, Phase 3.** Single-qubit passes reached about 590 GB/s, roughly 17 times
   CPU RAM throughput even in FP64. The FP64:FP32 GEMM ratio was about 1:19
   (0.65 vs. 12.2 TFLOP/s). Revisit the CPU-only FP64 policy for bandwidth-bound
   passes. At k = 3 FP64 fell to 194 GB/s, then to 27–42 GB/s at k = 4. FP32
   also fell to 100–140 GB/s for k ≥ 4. Consider tiling and investigate register
   pressure (D-014).
4. **E-OOC, Phase 6.** PCIe 4.0 gave 28.4 GB/s per direction and 39.5 GB/s
   bidirectionally on B550, similar for registered and ordinary memory.
   Derived lower bounds for a pass over 64 GiB of compressed state are
   2 × 64 GiB / 39.5 GB/s ≈ 3.5 s via GPU and 2 × 64 GiB / 34.5–42.5 GB/s ≈
   3.2–4.0 s in place on CPU. Favor CPU provisionally. Reassess GPU offload
   when decompression and fusion dominate.
5. **Registration.** Both hipHostRegister and hipHostMalloc succeeded through
   the 96 GiB test ceiling. Registration cost about 9 ms/GiB and allocation
   about 0.12 s/GiB. Neither the 62.9 GiB TTM limit nor the 8 MiB memlock
   limit blocked these runs. The initial inference that the whole 35-qubit
   12-bit state could stay pinned without staging is superseded by D-014.
6. **SVD, Phase 5.** CPU won at all tested sizes through 2048. MKL gesdd
   was fastest. SciPy OpenBLAS gesdd took 1.1–2.3 times as long. With OpenBLAS
   at n = 2048 in complex64, gesvd took 43.6 s versus 1.28 s for gesdd.
   The slowdown appeared from n = 1024. Reference LAPACK took 10–20 times
   as long as MKL. rocSOLVER was slower than MKL with complex64 reconstruction
   error of 5e-5 to 1.2e-4 versus about 2e-6 on CPU. Prefer CPU gesdd and
   avoid reference LAPACK for production. Revisit for larger matrices.
7. **Phase 2 reference.** Aer statevector ran depth-10 random brickwork on
   30 qubits (445 gates, fusion enabled, 32 threads) in 59.3 s for single
   precision and 82.9 s for double.

## D-013 · Stim packaging on Linux ARM64 (2026-12-08)

PyPI file listings and binary-only installation checks for Python 3.11–3.13
showed no Linux aarch64 wheel for Stim 1.16.0. Linux x86-64, macOS arm64 and
Windows had wheels. A source build on the Pi needs a C++ compiler and time.
Pauli-prop had a manylinux-aarch64 wheel.

This contradicts the original plan for lightweight dependencies on all targets.
Consider a `clifford` extra with E-SV/E-LM fallback or an explicit refusal, or
maintain ARM wheels separately. Phase 0 records missing optional tools in
`skipped_tools` (quimb, Stim, PyZX and pauli-prop) and attempts a source build
of Stim on the Pi. D-017 defers this packaging choice.

## D-014 · Corrections to D-012 and D-013 (2026-12-08)

* Register pressure is a hypothesis. The k = 5 GPU result of 140 GB/s exceeded
  the k = 4 result of 100–111 GB/s. Check register and scratch use with a profiler.
* Registration and allocation succeeded up to 96 GiB. DMA from the last GiB
  reached full PCIe speed. This does not establish residency. During registration
  VmPin stayed at zero and Unevictable remained unchanged in both modes
  (`gpu_pin` → `while_pinned_kb`). HMM notifications for user pointers and TTM
  accounting outside these counters are possible explanations. Test under memory
  pressure in Phase 6. Monster has 125 GiB of swap, which the state must never
  rely on. Keep staging buffers as a fallback.
* Windows win_amd64 wheels were confirmed for cp310–cp314, along with macOS
  x86-64 wheels. Linux aarch64 was the missing target.
* Known-answer checks now require both the correct argmax and probability
  ≥ 1 − 1e-10 for the expected string, including return to zero for mirrors.
  Failure terminates the script with a nonzero exit code.

## D-015 · Authoritative end-to-end run at 3df0335 (2026-12-08)

A clean clone ran `scripts/phase0/run_phase0.sh --with-pin` through environment
creation, build, all suites and report generation with exit code zero.
All 12 raw files came from clean commit `3df0335`. At acceptance, the checked-in
report matched that run byte for byte. Older runs are in `benchmarks/raw/superseded/`.

The earlier measurements in D-011 and D-012 largely reproduced within 0–4%.
RMW reached 35.6 vs. 34.5 GB/s on 32 threads and 43.7 vs. 42.5 GB/s on two.
NumPy copy reached 42.2 vs. 42.0 GB/s. GPU, GEMM, rocSOLVER and Aer timings
agreed within ±2%. SciPy gesvd at n = 2048 complex64 took 36.9 vs. 43.6 s.
Generic FP32 v3 was again slower than SSE4.2 for k = 1–2 (30.8/26.3 vs.
33.7 GB/s). The qualitative conclusions held.

## D-016 · Baseline handover (2026-12-14)

Retain D-015. The Pi was unavailable, initially blocking Phase 1 until D-017.
A separate reference check in the existing Python environment passed with
`all_pass = true` and `skipped_tools = []`. Store such checks in a temporary
directory because the report selects the latest file per suite and would mix
single-suite results with the complete run. The original data stayed unchanged.

## D-017 · Prioritize x86-64 (2026-12-14)

The maintainer deferred ARM64. This supersedes the block in D-016. D-015
satisfies Phase 0 on x86-64. Start Phase 1 on Linux and Windows including
low-memory tests. Defer the Pi baseline, ARM CI, Apple Silicon macOS and ARM
wheels. BIOS details remain unknown. Keep Stim required on x86-64 and revisit
D-013 before the ARM port.

## D-018 · Memory budgets and calibration (2026-12-14)

Base the reserve on the smaller of physical and cgroup capacity. Also account
for the smallest remaining allowance across visible parent groups. A reserve
based on host capacity alone could exceed the entire container.

Dense estimates count the statevector. Add workspace when building the engine.
Estimate time from a measured single-thread Hadamard pass on qubit 0.
Thread selection remains open for Phase 2 (D-012).

For planning, assume 16 N χ² bytes plus 256 χ² workspace for MPS, 80 bytes per
Pauli term including hash overhead through 127 qubits and 96 bytes per frame
entry. Validate these assumptions before using them to admit runs. Hold back
1 GiB of VRAM provisionally. The isolated GPU probe counts operations in its
own test kernel.

## D-019 · Interfaces and portability (2026-12-14)

HQ-IR stores bound unitary gates, indices and global phase. Keep the Phase 0
generators as a reference. Phase 1 adds a mirror of every base circuit and
checks both QASM versions against Aer complex128. Qiskit's QASM 3 output
defines CCZ and RZZ as macros. Accept only the known decompositions.

Build C++20 with nanobind and the stable ABI from CPython 3.12. Use psutil and
NumPy for basic information when hwloc or Highway is missing at build time.
GPU probes are optional source builds. Preflight checks memory without reserving
a state. Phase 2 allocates and touches every page immediately before simulation.

## D-020 · Phase 1 accepted on x86-64 (2026-12-14)
The [first GitHub Actions run](https://github.com/re133/quantumgurke/actions/runs/49386024304)
passed on Linux and Windows with Python 3.11, 3.12 and 3.14. The 2, 4 and 8 GiB container checks
and both wheel jobs passed. Together with the local ROCm and Linux checks, this meets the
Phase 1 criteria under D-017. The next phase is the CPU statevector engine and Stim integration.

The repository is public at [re133/quantumgurke](https://github.com/re133/quantumgurke).
Use English for repository content, CLI messages and contributions. Preserve measurement
records in their original form.
