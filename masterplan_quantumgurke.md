# QuantumGurke roadmap v3

QuantumGurke aims to simulate quantum circuits on machines ranging from a 2 GB laptop
to a workstation with a discrete GPU. *Gurke* is German for cucumber and also slang
for a slow computer.

The question for a benchmark is how deep a circuit of a given family can go on a
specific machine, for a given result type, accuracy and runtime. A million qubits
in a product state say little about the cost of a deep random circuit.

This is a plan. See [STATUS.md](STATUS.md) for what works today and the
[German original](https://github.com/re133/quantumgurke/blob/9fedf3352939a78ebb930e495fabbcbbf053b736/masterplan_quantumgurke.md)
for the previous text. Follow the phases in order, use measurements for engineering
decisions and check results against independent references.

| Interface | Name |
|---|---|
| Repository, PyPI package, Python import | `quantumgurke` (usually `import quantumgurke as qg`) |
| CLI | `qgurke` (`gurke` was taken on PyPI) |
| C++ namespace | `qg` |

## 0. Changes since v2

The public release needs a portable baseline with runtime SIMD dispatch in place
of a Zen 3 build. Requiring AVX2 would fail on older CPUs. Keep a CPU path and build
optional AMD and NVIDIA backends from shared kernels. Detect topology with hwloc.
Enable huge pages and CCD pinning only where available. Add hardware discovery,
budgets, preflight, packaging, CI, staged releases, licensing and documentation.
Move out-of-core work later since it mainly benefits machines with at least 64 GB
of RAM. Section 11 retains the earlier exclusions.

## 1. Platforms and hardware

### 1.1 Requirements

As of 2026-12-14, development, CI and release criteria apply to x86-64 on Linux
and Windows 10/11 (D-017). Target SSE4.2, Python 3.11+ and at least 2 GB of RAM
(roughly 26 dense qubits). GPU support is optional via ROCm or CUDA.
ARM64 Linux, Raspberry Pi 4/5, ARM servers and Apple Silicon macOS follow later.

### 1.2 Reference machines

* **Monster** runs CachyOS on a Ryzen 9 5900XT with 16 cores, 32 threads, two
  32 MB L3 domains and AVX2. It has an RX 9070 (gfx1201, 16 GB) and 128 GB of
  dual-channel DDR4-3200 across four modules. Theoretical bandwidth is 51.2 GB/s.
  Expected sustained bandwidth is around 40–45 GB/s.
* **Gurke** is a Raspberry Pi 5 with NEON and limited memory. Test it during the ARM port.
* Use CPU-only runs on Monster with 2, 8 and 16 GB cgroup limits to model smaller machines.

### 1.3 Development constraints

Verify packaged ROCm, hipcc, rocBLAS, rocSOLVER and gfx1201 support in Phase 0.
An official Ubuntu ROCm image under Distrobox or Docker with `/dev/kfd` and `/dev/dri`
is the fallback. The original FP64 policy favored CPU execution given consumer GPU
throughput. Revisit bandwidth-bound passes in Phase 3 using D-012 and D-014.
Never store amplitudes in FP16 or BF16.

The development system lacks ECC and uses tuned PBO, Curve Optimizer and RAM
settings. A flipped exponent bit can corrupt 64 block-floating-point amplitudes.
Check stability before long runs, norms after every pass and checksums for every
chunk. Keep integrity checks on for all users.

## 2. Discovery, budgets and preflight

### 2.1 Hardware discovery

* Collect CPU model, physical and logical core counts, hybrid core types, cache
  topology, L3 domains and SIMD capabilities (SSE4.2, AVX2, AVX-512, NEON, SVE).
* Read total and available RAM, swap, cgroup and WSL2 limits and process limits.
* For ROCm and CUDA, record device, total and free VRAM and FP64 rate. Run a small
  test kernel. Disable a failing backend, show the reason and continue on the CPU.
* Check free scratch space for optional disk use.
* Spend about 2–5 seconds measuring memory bandwidth and kernel throughput to
  estimate runtimes. Cache calibration in `~/.cache/quantumgurke/hardware.json`.
  Refresh when CPU, RAM capacity or GPU list changes or on `qgurke doctor --refresh`.
  Always recheck available resources.

### 2.2 Per-engine limits

Take the minimum of available RAM and remaining memory limits. Reserve the larger
of 1 GiB and 15% of effective RAM (D-018). Allow `--max-memory` to lower the budget,
or to raise it within physical limits with a warning.

* Dense states fit up to floor(log₂(budget / bytes per amplitude)) qubits.
* Budget MPS bond dimension χ for N qubits at roughly 16 N χ² bytes in complex64
  plus SVD workspace.
* Budget Pauli terms at roughly 40 bytes per term for 127 qubits plus hash table
  overhead. Budget sparse Clifford frames by maximum map size |S|.
* Stim capacity depends on circuit size and runtime.

Doubling memory adds one dense qubit. Approximate planning values follow.

| Budget | complex64 | complex128 | Example |
|---|---:|---:|---|
| ~0.8 GiB | 26 | 25 | 2 GB system |
| 2–4 GiB | 28 | 27 | 4 GB Pi or older laptop |
| 4–8 GiB | 29 | 28 | 8 GB laptop or Pi |
| 8–16 GiB | 30 | 29 | 16 GB desktop |
| 16–32 GiB | 31 | 30 | 32 GB desktop |
| 32–64 GiB | 32 | 31 | 64 GB workstation |
| 64–128 GiB | 33 | 32 | 128 GB Monster |
| ~100 GiB with compression | 34, possibly 35 with 12-bit BFP | — | Monster |

Integrated GPUs share system RAM. A discrete GPU helps when the state fits in
free VRAM and runs faster there. A 16 GB card typically has room for 30 complex64 qubits.

### 2.3 Display classes

Use Gurke below 6 GiB, Desktop from 6 to below 24 GiB, Workstation from 24 through
80 GiB and Monster above 80 GiB. Compute limits directly from the budget.

### 2.4 Before a run

1. Select the engine and estimate memory and time from circuit size and calibration.
2. Reject an oversized state before allocation. Explain the required and available
   bytes, show the dense limit and suggest viable alternatives such as MPS,
   Pauli propagation for expectation values or explicit disk use.
3. For estimates over ten minutes, prompt interactively or require `--yes` in scripts.
4. Allocate and touch all state memory before computing to expose overcommit problems early.
5. Never budget swap. Require `--allow-disk` and report expected write volume before
   using disk, including the implications for SSD wear.

### 2.5 Hardware report

`qgurke doctor` should present the information from sections 2.1–2.3, backend test
results, limits by engine and precision and time per state pass. Provide `--json`
for scripts and issue reports. Keep examples separate from measured results.

## 3. Design rules

1. Minimize passes over dense states. Estimate time as passes × 2 × state size / bandwidth.
2. Measure before committing to an architecture.
3. Compare every engine with independent references.
4. Report a bound or clearly labeled estimate for every approximation.
5. Implement a new engine only where the gain can be measured. Reuse existing tools elsewhere.
6. Identify the result as a state, amplitudes, samples or expectation values.
7. Provide a portable fallback for every optimization.
8. Respect the user's hardware. Avoid swap, unexpected disk usage and telemetry.

## 4. Architecture

The Python frontend imports an OpenQASM 2/3 subset through Qiskit or openqasm3.
Plan a Qiskit BackendV2 adapter. The internal representation (HQ-IR) stores gates,
parameters and qubit indices. Discovery, preflight and a rule-based router precede
execution. Calibrate routing later. CLI commands are `doctor`, `run`, `bench` and `demo`.

Use C++20 with nanobind and the stable ABI from Python 3.12. Adopt C++23 features
when all target compilers support them. Use Highway for runtime SIMD dispatch,
hwloc for topology and shared HIP/CUDA sources for GPU kernels.

NumPy, Stim and psutil are core dependencies on x86-64. Reconsider Stim packaging
for ARM (D-013). Extras cover Qiskit import and integration, Aer reference tests,
tensor networks (cotengra, quimb) and ZX (PyZX). Julia, PauliPropagation.jl and
benchmark tools are development dependencies.

Keep Python code under `python/quantumgurke/`, C++ under `src/` and public headers
under `include/qg/`. Group engines, adapters, runtime, discovery, router, CLI and
demos by function. Keep reference, mirror, cross-check and low-memory tests under
`tests/`. Store circuits, raw data and reports in `benchmarks/`. Keep workflows
and issue templates in `.github/` and project documentation in the root and `docs/`.

## 5. Engines

### E-SV — dense statevector

Default to complex64 and offer complex128. Use Highway kernels, per-L3 thread
placement when supported and optional Linux huge pages. Use a GPU when the full
state fits. Tune fusion up to four or five qubits by measurement. Larger fusion
can become compute-bound on smaller CPUs. Once verified against Aer, E-SV can
serve as a fast additional reference for other engines.

### E-PP — Pauli propagation

Propagate a Pauli-sum observable backwards in the Heisenberg picture. Clifford
gates map strings to strings. Under a Pauli rotation, anticommuting strings branch
into sine and cosine terms. Commuting strings stay unchanged.

Store X and Z as arrays of 64-bit masks and coefficients as real doubles.
Partition terms by hash across threads and merge equal strings. Test commutation
using SIMD parity of `popcount((x1 & z2) ^ (z1 & x2))`. Truncate by coefficient
magnitude or Pauli weight within the term budget. Report discarded coefficient
mass, demonstrate convergence as the threshold changes and label the estimate.
Return expectation values only.

Compare with PauliPropagation.jl and IBM pauli-prop, validate against E-SV up to
30 qubits, then reproduce 127-qubit kicked Ising results from Kim et al. (2023)
and Begušić and Chan (2023/2024).

### E-MPS — matrix product states and tensor networks

Adapt χ within the memory budget. Choose LAPACK, rocSOLVER or cuSOLVER by measurement.
Consider QR reduction and optional randomized SVD. Report both the fidelity estimate
F ≈ Π(1 − εₖ) and the norm bound Σ√εₖ. For general topologies choose contraction
paths with cotengra and constrain the largest intermediate tensor. Benchmark 1D and
2D QAOA at p = 1–4, Trotterized kicked Ising and QFT on product states. Exclude
GHZ from throughput comparisons.

### E-OOC — compressed and out-of-core states

Offer this route when only the compressed state fits in RAM. Consider Linux huge
pages and host registration with `hipHostRegister` or `cudaHostRegister`, retaining
pinned staging buffers as a fallback (D-014). Start with 28–29 local qubits L
per chunk and G = N − L global qubits. Tune L by measurement.

Apply all local gates during one visit to a chunk. Global gates require remapping
and a full pass. Minimize remappings following Häner and Steiger (2017).
Pipeline host-to-device transfers, compute and return transfers with at least
three buffers. Use the same scheduler on CPU-only machines.

Use block floating point with one exponent per 64 amplitudes and 16-, 12- or
10-bit mantissas. Compute in complex64 and recompress on writeback. Measure the
quantization error ‖δₖ‖ each pass and report ‖ψ − ψ̃‖ ≤ Σ‖δₖ‖. On 128 GB machines
target 34 qubits at 16 bits and 35 at 12 bits (about 96 GiB). Require explicit
disk use for 36.

For selected amplitudes or samples at 40+ qubits, evaluate Schrödinger–Feynman
cuts. The planning model assumes 2ᵏ paths for k cut two-qubit gates. Verify against cotengra.

### E-CLF — Clifford circuits

Route Clifford circuits to Stim. Consider a custom tableau only if it beats Stim.

### E-LM — low magic

Use Aer extended_stabilizer as a test baseline. Represent |ψ⟩ = C|φ⟩ with Clifford
tableau C and sparse φ in a Robin Hood hash map. Hadamards belong in C.
Clifford gates update C alone. For exp(−iθ Z_q / 2), form P = C† Z_q C. A diagonal
P keeps support size |S| fixed. With an X component the support can at most double.
Report |S| and the bound 2ʳ, where r is the GF(2) rank of the X components so far.

Test whether refocusing reduces support at equal fidelity relative to the
unmodified algorithm and Aer. Bound pruning error by Σ‖δₖ‖. Sample sequentially
with projectors (I ± P)/2 on S. Restrict ZX or PyZX T-count reduction to this route
and verify each rewrite for equivalence.

### X-NQS — optional research

For C|φ_NN⟩ a single amplitude may sum up to 2ᵏ terms. Focus on Monte Carlo Pauli
expectations. At equal cost, test whether CD-NQS improves over E-PP and E-LM on
20–30 qubits with Clifford gates and k rotations. Set a budget beforehand and
document a negative result if there is no advantage.

## 6. Verification

Use Aer complex128 routinely up to 28 qubits, Stim for Clifford circuits and
quimb for tensor networks. Mirror U with U† and check return probability one
alongside independent tests. Use known answers for hidden shift, Bernstein–Vazirani,
QFT on basis states and GHZ parity. Include random input states. Cross-check
E-OOC with cotengra, E-PP with E-MPS and E-LM with Aer.

Run the same circuits on Linux and Windows x86-64 with and without AVX2, adding
ARM64 later. In 2, 4 and 8 GB containers verify limit detection and clean refusal
without an OOM kill. Check the norm each pass and the checksum of each chunk in
long runs. Abort on a mismatch.

## 7. Milestones

Work sequentially. Every phase needs evidence for its acceptance criteria.
Every release tag must also pass section 8.

### Phase 0 — measurements

Verify ROCm on CachyOS. Measure STREAM bandwidth, gate throughput, CCD placement,
PCIe transfers in both directions, host registration and CPU/GPU SVD. Run Stim,
Aer (statevector, MPS and extended stabilizer), quimb with cotengra, PyZX and
PauliPropagation.jl or pauli-prop. Require a reproducible report and raw JSON
files. Repeat bandwidth and gate tests on the Pi during the ARM port.

### Phase 1 — foundations

Set up the repository, license, scikit-build-core, nanobind, Highway and hwloc.
Build and test Linux and Windows x86-64 and produce wheels with cibuildwheel.
Implement section 2 and the import path. Test random Clifford, hidden shift,
1D and 2D QAOA, kicked Ising, QFT on product states and random circuits, each
with a mirror. Require matching QASM → IR → Aer round trips, plausible hardware
reports across CI and low-memory containers and clean refusal in a 2 GB container.

### Phase 2 — CPU E-SV and Stim, v0.1 “Gurke”

Build the portable statevector, Stim adapter and a router choosing Stim for Clifford
circuits and E-SV otherwise. Add `run` and `demo` for Bell, GHZ, Grover, QFT and
teleportation. Require fidelity ≥ 1 − 10⁻⁶ against Aer complex128 up to 28 qubits
or the memory limit on each platform. Compare CPU throughput on the same machine.
Check the maximum Pi budget during the ARM port.

### Phase 3 — GPU E-SV, v0.2

Add HIP/CUDA kernels, discovery, CPU fallback and Qiskit integration. Require the
same fidelity on GPU. Enable GPU execution only with a measured advantage. Test
ROCm on Monster and CUDA on at least one NVIDIA system, including community hardware.

### Phase 4 — E-PP, v0.3

Match E-SV without truncation up to 20 qubits and demonstrate convergence up to
30. Beat PauliPropagation.jl or pauli-prop with matching truncation. Reproduce
published 127-qubit kicked Ising results within their precision. Enforce the
term budget on small machines.

### Phase 5 — E-MPS and tensor networks, v0.4

Achieve F ≥ 0.9999 against E-SV at 24–28 qubits with a bound. Demonstrate χ
convergence for 100+ qubits on QAOA and kicked Ising. Compare with quimb and
Aer MPS. Derive maximum χ from the budget.

### Phase 6 — E-OOC, v0.5

Run mirrors at 34 and 35 qubits with 16- and 12-bit BFP respectively. Report
error bounds and compare compressed and uncompressed states at 33 qubits within
the bound. Report passes, time per pass and PCIe utilization. Record CPU versus
GPU selection. Check 40+ qubit Schrödinger–Feynman results against cotengra.
Disable this route on machines without the required memory.

### Phase 7 — E-LM, v0.6

Implement sparse Clifford frames with optional ZX reduction. Require exact agreement
with E-SV through 28 qubits. Report |S| versus 2ʳ. Target comparisons against Aer
at 40–60 qubits and 20–60 T gates, subject to the limitations in D-009.

### Phase 8 — router, benchmarks and documentation, v1.0

Evaluate routes in order, respecting the requested output.

1. Pure Clifford circuits use E-CLF.
2. Small angles and expectation values only favor E-PP.
3. Dense states use E-SV on GPU or CPU when they fit.
4. A state fitting only with compression uses E-OOC.
5. Small contraction width according to cotengra favors E-MPS or tensor networks.
6. Few non-Clifford gates favor E-LM.
7. Try Schrödinger–Feynman amplitudes or decline with an explanation and alternatives.

Calibrate costs with discovery and runtime data. For each circuit and hardware
class report the largest verified size and depth at target accuracy, runtime,
result type, error bound, peak RAM/VRAM and best baseline. Document installation,
a quick start, hardware capabilities, engine choice and limits.

### Phase 9 — optional

Try 36 qubits with explicit NVMe storage, evaluate X-NQS and consider Metal or
Vulkan if users need them.

## 8. Releases and distribution

Every tag requires passing CI, 2/4/8 GB tests, local GPU checks with
`scripts/gpu_selftest.sh`, current measured hardware examples in the README,
a changelog and semantic versioning. Add manual Pi checks when ARM support ships.

Use GitHub-hosted runners for CPU builds and tests. Run GPU checks locally or
through a manual workflow restricted to maintainer commits. Never run fork pull
requests on the development machine. Limit QASM input size, qubits and gates.
Apply preflight before allocating simulation buffers.

Plan PyPI CPU wheels for x86-64 Linux and Windows, then ARM64 Linux and macOS.
Build GPU variants with `-DQG_ROCM=ON` or `-DQG_CUDA=ON`. Provide ROCm and CUDA
containers and consider GPU wheels later. Keep `-DQG_NATIVE=ON` and `-march=native`
local to development.

Use Apache-2.0 and review dependency licenses before release. Provide contribution
guidelines, tests and a hardware issue template for voluntary reports from
`qgurke doctor --json` and eventually `qgurke bench --quick`. No telemetry.

## 9. Working rules

1. Work on one phase per session. Read STATUS.md and DECISIONS.md at the start
   and update both at the end.
2. Keep tolerances in tests/thresholds.toml. Record any relaxation, rationale and
   measurement in DECISIONS.md.
3. Document every skip or xfail. Stop and report failing tests.
4. Keep benchmark evidence in benchmarks/raw/*.json with commit, date, platform,
   kernel, GPU runtime versions, BIOS settings and clocks. Generate reports only
   from raw JSON. Keep labeled mock-ups out of reports.
5. Document and correct physically unattainable goals.
6. Require portable fallbacks and passing platform tests for optimizations.
7. Use small commits, a common engine interface and separate engine test suites.
8. For ROCm/CUDA bugs, provide a minimal reproducer, log the decision and continue
   on CPU.

## 10. Planning targets

These are targets for the 128 GB desktop and 8 GB Pi. Pi estimates await measurement.
Replace them with verified results at the relevant milestones.

| Circuit | Monster | Pi 5 | Output | Engine |
|---|---|---|---|---|
| Clifford | 10,000+ qubits | 1,000+ | measurements or samples | Stim |
| Dense FP32 | 30 GPU, 33 RAM | 29 | full state | E-SV |
| Dense FP64 | 32 | 28 | full state | E-SV |
| Compressed | 34, possibly 35 | unavailable | state and bound | E-OOC |
| Moderate depth | 40–50 depending on depth | substantially fewer | amplitudes or samples | Schrödinger–Feynman |
| Low entanglement | 100–1,000+ | 100+ with lower χ | MPS and bound | E-MPS |
| Few non-Clifford gates | limited by T count, roughly 60 T in prior work | fewer T gates | amplitudes or samples | E-LM |
| Small angles | 100+ | 100+ with more truncation | expectation values | E-PP |
| Deep random | 33–35 | 29 | full state | E-SV or E-OOC |

## 11. Exclusions and deferrals since v2

Exclude global ZX passes, FP16/BF16 amplitudes, Walsh flags in the sparse engine,
bitstring sampling from C·φ_NN, a replacement tableau for Stim, a full in-house
OpenQASM 3 parser, self-written complex64 ground truth, GHZ throughput headlines,
a single maximum qubit count and Zen 3-specific release builds. Defer Vulkan to Phase 9.
