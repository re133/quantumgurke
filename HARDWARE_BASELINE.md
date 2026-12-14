# HARDWARE_BASELINE

> **Generiert** von `scripts/phase0/make_report.py` ausschließlich aus `benchmarks/raw/baseline_*.json`. Nicht von Hand bearbeiten, sondern neu messen (`scripts/phase0/run_phase0.sh`) und neu generieren. Mit *abgeleitet* markierte Werte sind aus Messwerten berechnet, nicht selbst gemessen.

## Maschine `monster`

### System

* **CPU:** AMD Ryzen 9 5900XT 16-Core Processor · 32 logische CPUs · SIMD: sse4_2, avx, avx2, fma
* **L3-Domänen (sysfs):** CPUs 0-7,16-23 (32768K); CPUs 8-15,24-31 (32768K)
* **Takt:** Governor `performance`, Treiber `amd-pstate-epp`, Boost `1`, amd_pstate `active`
* **RAM:** 125.7 GiB gesamt, 120.2 GiB verfügbar beim Lauf, Swap 125.7 GiB; cgroup memory.max `max`; RLIMIT_MEMLOCK [8388608, 8388608]
* **THP:** `[always] madvise never` · defrag `always defer [defer+madvise] madvise never`
* **OS/Kernel:** NAME="CachyOS Linux", PRETTY_NAME="CachyOS" · 7.3.8-1-cachyos · Python 3.14.10
* **Board/BIOS:** Micro-Star International Co., Ltd. MAG B550 TOMAHAWK (MS-7C91) · BIOS A.J0 (09/05/2025)
* **BIOS-Einstellungen (PBO/Curve Optimizer, RAM-Takt/Timings):** not recorded, user to supply
* **ROCm:** 10.2.0 · HIP 7.17.0-0000000 · ttm.pages_limit 16476556 Seiten (= 62.9 GiB)
* **CUDA:** nicht vorhanden
* **Compiler:** c++ (GCC) 16.2.1 20261122 · cmake version 4.5.1
* **hwloc:** hwloc-info 2.16.0 · L3-CPU-Mengen (Quelle: hwloc-calc): [[0, 1, 2, 3, 4, 5, 6, 7, 16, 17, 18, 19, 20, 21, 22, 23], [8, 9, 10, 11, 12, 13, 14, 15, 24, 25, 26, 27, 28, 29, 30, 31]]

### Speicherbandbreite (STREAM-artig, alle Threads, ohne Write-Allocate gezählt)

Arrays: 1024 MiB je Array, GB/s Median (Best) über 10 Wiederholungen.

| Build | SIMD | Threads | copy | scale | add | triad | rmw (in-place) | read | validiert |
|---|---|---|---|---|---|---|---|---|---|
| base | sse4.2 | 32 | 23.9 (23.9) | 23.6 (23.6) | 26.8 (26.8) | 26.9 (26.9) | 35.6 (35.6) | 37.0 (37.1) | ja |
| v3 | avx2_fma | 32 | 24.1 (24.1) | 23.7 (23.7) | 26.8 (26.8) | 26.9 (26.9) | 35.5 (35.6) | 37.4 (37.8) | ja |
| native | avx2_fma | 32 | 24.1 (24.1) | 23.7 (23.8) | 26.8 (26.9) | 26.9 (26.9) | 35.6 (35.6) | 37.0 (37.1) | ja |

**Unabhängige Gegenprobe:**

* McCalpin-STREAM: übersprungen. `/usr/bin/stream` ist not McCalpin STREAM (first line: Version: ImageMagick 7.1.2-37 Q16-HDRI x86_64 184dd4e82:20261206 https://imagema).
* 1 Thread, 1024 MiB: `numpy.copyto` (memcpy, Non-Temporal-Stores) **42.2 GB/s**, mem_bw-Kopie (normale Stores, ohne Write-Allocate gezählt) **27.1 GB/s**, mit Write-Allocate (×1,5) *abgeleitet* 40.7 GB/s echter Bus-Traffic.

### Thread-Platzierung (L3/CCD-Pinning)

Build `native`; Gatter-Kernels complex64 bei 30 Qubits (1q auf Qubit 16, dichtes 4-Qubit-Gatter auf Qubits 0–3), effektive GB/s = 2 × Zustandsgröße / Zeit.

| Platzierung | Threads | CPUs (tatsächlich) | triad GB/s | rmw GB/s | 1q eff. GB/s | 4q dicht eff. GB/s |
|---|---|---|---|---|---|---|
| all_pus_unbound | 32 | 0-31 | 26.9 (26.9) | 35.5 (35.6) | 34.4 | 30.9 |
| all_pus_close | 32 | 0-31 | 26.9 (26.9) | 35.6 (35.7) | 34.4 | 31.5 |
| one_per_core_all_l3 | 16 | 0-15 | 27.5 (27.5) | 37.1 (37.1) | 35.3 | 27.7 |
| one_l3_one_per_core | 8 | 0-7 | 26.3 (26.4) | 36.5 (36.5) | 35.1 | 16.4 |
| one_l3_all_pus | 16 | 0-7,16-23 | 25.7 (25.7) | 35.5 (35.5) | 34.3 | 20 |
| same_count_split_over_l3 | 8 | 0-3,8-11 | 28.5 (28.6) | 38.6 (38.9) | 36.6 | 16.2 |

**Skalierung** (ein Thread pro Kern, abwechselnd über die L3-Domänen verteilt):

| Threads | CPUs | triad | rmw | read |
|---|---|---|---|---|
| 1 | 0 | 28.9 (29.0) | 41.4 (41.4) | 40.9 (40.9) |
| 2 | 0,8 | 31.0 (31.1) | 43.7 (43.8) | 43.6 (43.7) |
| 4 | 0-1,8-9 | 29.5 (29.7) | 40.8 (40.9) | 43.1 (43.2) |
| 8 | 0-3,8-11 | 28.5 (28.5) | 38.6 (38.9) | 41.0 (41.4) |
| 16 | 0-15 | 27.5 (27.5) | 37.1 (37.1) | 39.8 (39.9) |

### Gatter-Kernels CPU (naive Phase-0-Kernels, keine E-SV-Leistung)

Effektive GB/s = 2 × Zustandsgröße / Zeit pro Durchlauf (Median über 5). Verifiziert gegen eine naive double-Referenz auf 16 Qubits (max |Δ|).

**Build `base` (sse4.2), f32, 30 Qubits (8 GiB), 32 Threads** · Norm-Drift nach allen Durchläufen: 1.1e-06

| Art | k | Ziel-Qubits | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|
| 1q | 1 | 0 | 0.496 | 34.6 | 34.6 | 2.12e-07 |
| 1q | 1 | 1 | 0.495 | 34.7 | 34.7 | 1.97e-07 |
| 1q | 1 | 2 | 0.494 | 34.8 | 34.8 | 2.18e-07 |
| 1q | 1 | 3 | 0.494 | 34.8 | 34.8 | 2.34e-07 |
| 1q | 1 | 4 | 0.495 | 34.7 | 34.7 | 2.16e-07 |
| 1q | 1 | 8 | 0.494 | 34.8 | 34.8 | 2.31e-07 |
| 1q | 1 | 12 | 0.499 | 34.4 | 34.4 | 2.12e-07 |
| 1q | 1 | 16 | 0.503 | 34.2 | 34.2 | 2.13e-07 |
| 1q | 1 | 20 | 0.503 | 34.2 | 34.2 | 2.10e-07 |
| 1q | 1 | 24 | 0.502 | 34.2 | 34.2 | 2.07e-07 |
| 1q | 1 | 29 | 0.506 | 33.9 | 33.9 | 2.40e-07 |
| kq | 1 | 0 | 0.51 | 33.7 | 33.7 | 2.20e-07 |
| kq | 1 | 29 | 0.522 | 32.9 | 32.9 | 1.80e-07 |
| kq | 2 | 0,1 | 0.509 | 33.7 | 67.5 | 2.48e-07 |
| kq | 2 | 28,29 | 0.537 | 32 | 64 | 2.72e-07 |
| kq | 3 | 0,1,2 | 0.506 | 33.9 | 136 | 2.64e-07 |
| kq | 3 | 27,28,29 | 0.611 | 28.1 | 112 | 2.48e-07 |
| kq | 4 | 0,1,2,3 | 0.525 | 32.7 | 262 | 2.72e-07 |
| kq | 4 | 26,27,28,29 | 0.694 | 24.7 | 198 | 2.57e-07 |
| kq | 5 | 0,1,2,3,4 | 0.774 | 22.2 | 355 | 3.06e-07 |
| kq | 5 | 25,26,27,28,29 | 0.99 | 17.4 | 278 | 2.81e-07 |

**Build `base` (sse4.2), f64, 29 Qubits (8 GiB), 32 Threads** · Norm-Drift nach allen Durchläufen: 7.8e-15

| Art | k | Ziel-Qubits | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|
| 1q | 1 | 0 | 0.495 | 34.7 | 17.4 | 3.14e-16 |
| 1q | 1 | 1 | 0.494 | 34.8 | 17.4 | 3.14e-16 |
| 1q | 1 | 2 | 0.494 | 34.8 | 17.4 | 4.58e-16 |
| 1q | 1 | 3 | 0.495 | 34.7 | 17.3 | 3.14e-16 |
| 1q | 1 | 4 | 0.494 | 34.7 | 17.4 | 3.14e-16 |
| 1q | 1 | 8 | 0.495 | 34.7 | 17.4 | 3.14e-16 |
| 1q | 1 | 12 | 0.5 | 34.4 | 17.2 | 3.14e-16 |
| 1q | 1 | 16 | 0.501 | 34.3 | 17.1 | 3.14e-16 |
| 1q | 1 | 20 | 0.502 | 34.2 | 17.1 | 4.44e-16 |
| 1q | 1 | 24 | 0.502 | 34.2 | 17.1 | 4.47e-16 |
| 1q | 1 | 28 | 0.504 | 34.1 | 17 | 3.14e-16 |
| kq | 1 | 0 | 0.503 | 34.2 | 17.1 | 0 |
| kq | 1 | 28 | 0.511 | 33.6 | 16.8 | 0 |
| kq | 2 | 0,1 | 0.501 | 34.3 | 34.3 | 4.96e-16 |
| kq | 2 | 27,28 | 0.519 | 33.1 | 33.1 | 4.58e-16 |
| kq | 3 | 0,1,2 | 0.504 | 34.1 | 68.1 | 6.67e-16 |
| kq | 3 | 26,27,28 | 0.524 | 32.8 | 65.5 | 6.67e-16 |
| kq | 4 | 0,1,2,3 | 0.51 | 33.7 | 135 | 8.95e-16 |
| kq | 4 | 25,26,27,28 | 0.544 | 31.6 | 126 | 9.15e-16 |
| kq | 5 | 0,1,2,3,4 | 0.667 | 25.8 | 206 | 1.33e-15 |
| kq | 5 | 24,25,26,27,28 | 0.83 | 20.7 | 166 | 1.33e-15 |

**Build `v3` (avx2_fma), f32, 30 Qubits (8 GiB), 32 Threads** · Norm-Drift nach allen Durchläufen: 1.1e-06

| Art | k | Ziel-Qubits | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|
| 1q | 1 | 0 | 0.494 | 34.8 | 34.8 | 1.98e-07 |
| 1q | 1 | 1 | 0.494 | 34.8 | 34.8 | 1.90e-07 |
| 1q | 1 | 2 | 0.494 | 34.8 | 34.8 | 1.88e-07 |
| 1q | 1 | 3 | 0.495 | 34.7 | 34.7 | 2.02e-07 |
| 1q | 1 | 4 | 0.494 | 34.8 | 34.8 | 2.14e-07 |
| 1q | 1 | 8 | 0.495 | 34.7 | 34.7 | 2.11e-07 |
| 1q | 1 | 12 | 0.498 | 34.5 | 34.5 | 2.01e-07 |
| 1q | 1 | 16 | 0.499 | 34.4 | 34.4 | 1.89e-07 |
| 1q | 1 | 20 | 0.501 | 34.3 | 34.3 | 1.61e-07 |
| 1q | 1 | 24 | 0.502 | 34.2 | 34.2 | 1.82e-07 |
| 1q | 1 | 29 | 0.501 | 34.3 | 34.3 | 2.18e-07 |
| kq | 1 | 0 | 0.557 | 30.8 | 30.8 | 1.83e-07 |
| kq | 1 | 29 | 0.623 | 27.6 | 27.6 | 1.70e-07 |
| kq | 2 | 0,1 | 0.654 | 26.3 | 52.6 | 2.16e-07 |
| kq | 2 | 28,29 | 0.748 | 23 | 45.9 | 2.29e-07 |
| kq | 3 | 0,1,2 | 0.505 | 34 | 136 | 2.82e-07 |
| kq | 3 | 27,28,29 | 0.679 | 25.3 | 101 | 3.29e-07 |
| kq | 4 | 0,1,2,3 | 0.547 | 31.4 | 251 | 2.95e-07 |
| kq | 4 | 26,27,28,29 | 0.714 | 24.1 | 193 | 3.68e-07 |
| kq | 5 | 0,1,2,3,4 | 0.677 | 25.4 | 406 | 3.31e-07 |
| kq | 5 | 25,26,27,28,29 | 0.887 | 19.4 | 310 | 3.43e-07 |

**Build `v3` (avx2_fma), f64, 29 Qubits (8 GiB), 32 Threads** · Norm-Drift nach allen Durchläufen: 8.9e-15

| Art | k | Ziel-Qubits | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|
| 1q | 1 | 0 | 0.495 | 34.7 | 17.4 | 3.14e-16 |
| 1q | 1 | 1 | 0.494 | 34.8 | 17.4 | 3.14e-16 |
| 1q | 1 | 2 | 0.494 | 34.8 | 17.4 | 3.14e-16 |
| 1q | 1 | 3 | 0.496 | 34.6 | 17.3 | 3.14e-16 |
| 1q | 1 | 4 | 0.495 | 34.7 | 17.4 | 3.14e-16 |
| 1q | 1 | 8 | 0.497 | 34.6 | 17.3 | 3.14e-16 |
| 1q | 1 | 12 | 0.499 | 34.4 | 17.2 | 3.14e-16 |
| 1q | 1 | 16 | 0.5 | 34.4 | 17.2 | 3.14e-16 |
| 1q | 1 | 20 | 0.5 | 34.3 | 17.2 | 3.14e-16 |
| 1q | 1 | 24 | 0.502 | 34.2 | 17.1 | 3.14e-16 |
| 1q | 1 | 28 | 0.502 | 34.3 | 17.1 | 2.48e-16 |
| kq | 1 | 0 | 0.501 | 34.3 | 17.1 | 0 |
| kq | 1 | 28 | 0.507 | 33.9 | 16.9 | 0 |
| kq | 2 | 0,1 | 0.501 | 34.3 | 34.3 | 4.44e-16 |
| kq | 2 | 27,28 | 0.51 | 33.7 | 33.7 | 6.66e-16 |
| kq | 3 | 0,1,2 | 0.51 | 33.7 | 67.4 | 6.68e-16 |
| kq | 3 | 26,27,28 | 0.522 | 32.9 | 65.9 | 6.75e-16 |
| kq | 4 | 0,1,2,3 | 0.501 | 34.3 | 137 | 9.04e-16 |
| kq | 4 | 25,26,27,28 | 0.536 | 32.1 | 128 | 8.88e-16 |
| kq | 5 | 0,1,2,3,4 | 0.519 | 33.1 | 265 | 1.12e-15 |
| kq | 5 | 24,25,26,27,28 | 0.68 | 25.3 | 202 | 1.11e-15 |

### Abgeleitet: Budget und Zeit pro Zustandsdurchlauf

*Abgeleitet* aus der besten gemessenen in-place-RMW-Bandbreite 43.7 GB/s (Median; 2 Threads, Skalierungsreihe); mit allen Threads 35.6 GB/s, also ×1.23 länger und MemAvailable beim Lauf. Budget nach Masterplan 2.2: min(MemAvailable, cgroup) − max(1 GiB, 15 % RAM) = 120.2 GiB − 18.9 GiB = **101.3 GiB** → dicht complex64 N_max = **33**, complex128 N_max = **32**. Zeit pro Durchlauf = 2 × Zustandsgröße / Bandbreite: Ein Durchlauf wird auf dieser Maschine nicht schneller als die gemessene Bestrate.

| N | complex64 | s/Durchlauf | im Budget | complex128 | s/Durchlauf | im Budget |
|---|---|---|---|---|---|---|
| 26 | 0.5 GiB | 0.0245 | ja | 1.0 GiB | 0.0491 | ja |
| 27 | 1.0 GiB | 0.0491 | ja | 2.0 GiB | 0.0982 | ja |
| 28 | 2.0 GiB | 0.0982 | ja | 4.0 GiB | 0.196 | ja |
| 29 | 4.0 GiB | 0.196 | ja | 8.0 GiB | 0.393 | ja |
| 30 | 8.0 GiB | 0.393 | ja | 16.0 GiB | 0.785 | ja |
| 31 | 16.0 GiB | 0.785 | ja | 32.0 GiB | 1.57 | ja |
| 32 | 32.0 GiB | 1.57 | ja | 64.0 GiB | 3.14 | ja |
| 33 | 64.0 GiB | 3.14 | ja | 128.0 GiB | 6.28 | nein |
| 34 | 128.0 GiB | 6.28 | nein | 256.0 GiB | 12.6 | nein |
| 35 | 256.0 GiB | 12.6 | nein | 512.0 GiB | 25.1 | nein |

### ROCm-Verifikation

* **Gerät:** AMD Radeon RX 9070 (gfx1201), 15.9 GiB VRAM, 15.9 GiB frei, multiProcessorCount 28, HIP-Runtime 71700000
* **Smoke-Kernel:** 1048576 Elemente, 0 Abweichungen
* **rocBLAS sgemm** n=4096: 12.05 TFLOP/s, max. rel. Fehler gegen Host 8.6e-08
* **rocBLAS dgemm** n=4096: 0.652 TFLOP/s, max. rel. Fehler 1.7e-16 → **FP32:FP64 ≈ 18:1**
* **rocSOLVER cgesvd** n=256 gegen System-LAPACK (MKL, siehe Build-Info): status 0, info 0, max |Δσ|/σ_max = 2.6e-05

### Host ↔ GPU

GB/s Median über 5; bidirektional = Summe beider Richtungen (zwei Streams gleichzeitig).

| Host-Speicher | MiB | H2D | D2H | bidirektional |
|---|---|---|---|---|
| pageable | 64 | 28.2 | 27.9 | – |
| pinned | 64 | 28.2 | 28.0 | 40.8 |
| registered | 64 | 28.2 | 28.0 | 40.7 |
| pageable | 256 | 28.3 | 28.0 | – |
| pinned | 256 | 28.4 | 28.2 | 40.0 |
| registered | 256 | 28.4 | 28.2 | 40.0 |
| pageable | 1024 | 28.3 | 28.1 | – |
| pinned | 1024 | 28.4 | 28.2 | 40.1 |
| registered | 1024 | 28.4 | 28.2 | 40.1 |
| pageable | 4096 | 28.3 | 28.1 | – |
| pinned | 4096 | 28.5 | 28.2 | 40.0 |
| registered | 4096 | 28.5 | 28.2 | 40.0 |

**VRAM-Kopie (D2D, 1 GiB):** 474 GB/s (Lesen + Schreiben)

### Gatter-Kernels GPU (naive Phase-0-Kernels)

Zustand in VRAM, Größe aus freiem VRAM × 0.6; verifiziert gegen die double-Referenz auf 16 Qubits.

| Präzision | N | Art | k | Ziele | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|---|---|
| f32 | 30 | 1q | 1 | 0 | 0.029 | 592 | 592 | 1.90e-07 |
| f32 | 30 | 1q | 1 | 1 | 0.029 | 592 | 592 | 2.16e-07 |
| f32 | 30 | 1q | 1 | 4 | 0.0291 | 589 | 589 | 1.95e-07 |
| f32 | 30 | 1q | 1 | 8 | 0.029 | 593 | 593 | 1.73e-07 |
| f32 | 30 | 1q | 1 | 12 | 0.029 | 592 | 592 | 2.29e-07 |
| f32 | 30 | 1q | 1 | 16 | 0.0291 | 589 | 589 | 2.07e-07 |
| f32 | 30 | 1q | 1 | 20 | 0.0297 | 578 | 578 | 1.85e-07 |
| f32 | 30 | 1q | 1 | 29 | 0.0299 | 575 | 575 | 1.90e-07 |
| f32 | 30 | kq | 1 | 0 | 0.029 | 592 | 592 | 1.84e-07 |
| f32 | 30 | kq | 1 | 29 | 0.0299 | 574 | 574 | 1.76e-07 |
| f32 | 30 | kq | 2 | 0,1 | 0.029 | 592 | 1183 | 2.25e-07 |
| f32 | 30 | kq | 2 | 28,29 | 0.0294 | 584 | 1168 | 2.23e-07 |
| f32 | 30 | kq | 3 | 0,1,2 | 0.029 | 592 | 2368 | 2.91e-07 |
| f32 | 30 | kq | 3 | 27,28,29 | 0.0297 | 579 | 2318 | 3.07e-07 |
| f32 | 30 | kq | 4 | 0,1,2,3 | 0.169 | 101 | 812 | 3.73e-07 |
| f32 | 30 | kq | 4 | 26,27,28,29 | 0.153 | 112 | 896 | 4.12e-07 |
| f32 | 30 | kq | 5 | 0,1,2,3,4 | 0.124 | 138 | 2210 | 5.97e-07 |
| f32 | 30 | kq | 5 | 25,26,27,28,29 | 0.123 | 140 | 2238 | 6.25e-07 |
| f64 | 29 | 1q | 1 | 0 | 0.029 | 593 | 297 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 1 | 0.029 | 593 | 296 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 4 | 0.029 | 593 | 296 | 4.47e-16 |
| f64 | 29 | 1q | 1 | 8 | 0.029 | 593 | 296 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 12 | 0.029 | 592 | 296 | 4.96e-16 |
| f64 | 29 | 1q | 1 | 16 | 0.0307 | 559 | 279 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 20 | 0.0292 | 588 | 294 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 28 | 0.0295 | 583 | 292 | 4.58e-16 |
| f64 | 29 | kq | 1 | 0 | 0.0291 | 589 | 295 | 4.47e-16 |
| f64 | 29 | kq | 1 | 28 | 0.0297 | 579 | 289 | 4.52e-16 |
| f64 | 29 | kq | 2 | 0,1 | 0.0378 | 455 | 455 | 4.58e-16 |
| f64 | 29 | kq | 2 | 27,28 | 0.0375 | 458 | 458 | 4.58e-16 |
| f64 | 29 | kq | 3 | 0,1,2 | 0.0874 | 197 | 393 | 4.96e-16 |
| f64 | 29 | kq | 3 | 26,27,28 | 0.0855 | 201 | 402 | 6.66e-16 |
| f64 | 29 | kq | 4 | 0,1,2,3 | 0.644 | 26.7 | 107 | 6.70e-16 |
| f64 | 29 | kq | 4 | 25,26,27,28 | 0.406 | 42.3 | 169 | 8.90e-16 |
| f64 | 29 | kq | 5 | 0,1,2,3,4 | 0.366 | 46.9 | 375 | 8.95e-16 |
| f64 | 29 | kq | 5 | 24,25,26,27,28 | 0.332 | 51.8 | 414 | 8.01e-16 |

### SVD: CPU vs. GPU (Sekunden, Median; quadratische Zufallsmatrix, dünne U/Vᴴ)

Bibliotheken: FindLAPACK = `/opt/intel/oneapi/mkl/latest/lib/libmkl_intel_lp64.so`; System = `/usr/lib/liblapack.so`; scipy = openblas 0.3.34.237.2 (32 Threads), openblas 0.3.31.dev (32 Threads). rocSOLVER-Zeit ohne Transfers (Matrix liegt im VRAM).

| n | Typ | FindLAPACK gesdd | FindLAPACK gesvd | System gesdd | System gesvd | rocSOLVER gesvd | rocSOLVER gesvdj | scipy gesdd | scipy gesvd |
|---|---|---|---|---|---|---|---|---|---|
| 128 | c128 | 0.00295 | 0.00388 | 0.00698 | 0.0119 | 0.0778 | 0.0229 | 0.00593 | 0.0193 |
| 128 | c64 | 0.00194 | 0.00258 | 0.00856 | 0.0141 | 0.0481 | 0.0101 | 0.00295 | 0.0124 |
| 256 | c128 | 0.0108 | 0.0172 | 0.0551 | 0.125 | 0.252 | 0.0639 | 0.0208 | 0.119 |
| 256 | c64 | 0.00694 | 0.0103 | 0.0641 | 0.116 | 0.144 | 0.0223 | 0.013 | 0.087 |
| 512 | c128 | 0.0508 | 0.0833 | 0.405 | 0.935 | 0.959 | 0.317 | 0.0871 | 0.677 |
| 512 | c64 | 0.0296 | 0.0503 | 0.493 | 0.986 | 0.503 | 0.0791 | 0.0598 | 0.528 |
| 1024 | c128 | 0.304 | 0.525 | 2.98 | 8.83 | 2.85 | 1.83 | 0.368 | 5.75 |
| 1024 | c64 | 0.158 | 0.25 | 3.76 | 7.6 | 1.39 | 0.383 | 0.27 | 3.87 |
| 2048 | c128 | 1.89 | 3.46 | – | – | 11.1 | 14.8 | 2.69 | 77.5 |
| 2048 | c64 | 0.916 | 1.68 | – | – | 5.53 | 1.52 | 1.27 | 36.9 |

Rekonstruktionsfehler ‖A − UΣVᴴ‖/‖A‖ bei n = 512:

| Quelle | Typ | Routine | rel. Fehler |
|---|---|---|---|
| FindLAPACK | c64 | gesdd | 1.71e-06 |
| FindLAPACK | c128 | gesdd | 3.27e-15 |
| FindLAPACK | c64 | gesvd | 3.72e-06 |
| FindLAPACK | c128 | gesvd | 7.47e-15 |
| scipy | c64 | gesdd | 1.54e-06 |
| scipy | c64 | gesvd | 3.60e-06 |
| scipy | c128 | gesdd | 3.04e-15 |
| scipy | c128 | gesvd | 7.30e-15 |
| rocSOLVER | c64 | gesvd | 5.45e-05 |
| rocSOLVER | c128 | gesvd | 1.08e-13 |
| rocSOLVER | c64 | gesvdj | 1.18e-04 |
| rocSOLVER | c128 | gesvdj | 1.82e-13 |

### Maximal pinnbarer Host-Speicher

Reserve 16.0 GiB, RLIMIT_MEMLOCK [8388608, 8388608]; ein Prozess pro Größe, Abbruch beim ersten Fehlschlag.

**register** – größte erfolgreiche Größe: **96.0 GiB**

| GiB | ok | Pin-Zeit s | H2D letzte GiB GB/s | wirklich festgehalten? | Meldung |
|---|---|---|---|---|---|
| 1 | ja | 0.0207 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 2 | ja | 0.0303 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 4 | ja | 0.0483 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 8 | ja | 0.085 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 16 | ja | 0.157 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 32 | ja | 0.302 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 48 | ja | 0.447 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 56 | ja | 0.521 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 60 | ja | 0.554 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 62 | ja | 0.575 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 64 | ja | 0.59 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 72 | ja | 0.667 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 80 | ja | 0.754 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 96 | ja | 0.877 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |

**hostmalloc** – größte erfolgreiche Größe: **96.0 GiB**

| GiB | ok | Pin-Zeit s | H2D letzte GiB GB/s | wirklich festgehalten? | Meldung |
|---|---|---|---|---|---|
| 1 | ja | 0.133 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 2 | ja | 0.252 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 4 | ja | 0.491 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 8 | ja | 0.971 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 16 | ja | 1.93 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 32 | ja | 3.93 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 48 | ja | 5.75 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 56 | ja | 6.73 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 60 | ja | 7.21 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 62 | ja | 7.45 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 64 | ja | 7.67 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 72 | ja | 8.66 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 80 | ja | 9.61 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |
| 96 | ja | 11.5 | 28.5 | VmPin 0 kB, Unevictable +0 kB | no error |

### Referenzwerkzeuge: Kreuzvalidierung (12 Qubits, Oracle Aer statevector complex128)

Versionen: numpy 2.5.5, scipy 1.18.1, stim 1.16.0, qiskit 2.6.3, qiskit-aer 0.18.4, quimb 1.16.0, cotengra 0.8.4, pyzx 0.10.9, pauli-prop 0.2.1

**Gesamt: alle bestanden** · Bit-Reihenfolge: wie erwartet ({'aer_index_of_q0': 1, 'quimb_dense_index_of_q0': 4, 'stim_little_index_of_q0': 1, 'pyzx_matrix_col0_index_of_q0': 4, 'expected': {'aer_index_of_q0': 1, 'quimb_dense_index_of_q0': 4, 'stim_little_index_of_q0': 1, 'pyzx_matrix_col0_index_of_q0': 4}, 'pass': True})

Zellen: Infidelity / max |Δψ|, global-phasen-genau verglichen. Bestanden heißt: Infidelity ≤ 1e-12 und max |Δψ| ≤ 1e-10 (Aer MPS: ≤ 1e-07, DECISIONS D-008). Aer single und Stim werden nur über die Infidelity (≤ 1e-06) beurteilt. Stim rechnet im Stabilizer-Formalismus ohne globale Phase, daher ist dort ein großes max |Δψ| bei Infidelity 0 erwartet.

| Fall | Gatter | Qiskit SV | quimb | Aer MPS | Aer single | Stim (c64) | bekannte Antwort |
|---|---|---|---|---|---|---|---|
| clifford_random_n12_d8_seed1 | 131 | 2e-16 / 5e-17 ✔ | 1e-16 / 9e-16 ✔ | 0e+00 / 2e-14 ✔ | 0e+00 / 4e-09 ✔ | 0e+00 / 9e-02 ✔ | – |
| hidden_shift_n12_ccz0_seed2 | 68 | 0e+00 / 3e-15 ✔ | 0e+00 / 7e-15 ✔ | 0e+00 / 3e-15 ✔ | 0e+00 / 1e-07 ✔ | 0e+00 / 1e-15 ✔ | ✔ p = 1 − 2e-16, Stim 64/64 |
| hidden_shift_n12_ccz3_seed3 | 72 | 0e+00 / 3e-15 ✔ | 0e+00 / 7e-15 ✔ | 0e+00 / 9e-12 ✔ | 0e+00 / 1e-07 ✔ | – | ✔ p = 1 − 2e-16 |
| qaoa_1d_n12_p2_seed4 | 60 | 0e+00 / 6e-17 ✔ | 0e+00 / 9e-16 ✔ | 0e+00 / 7e-12 ✔ | 7e-14 / 2e-08 ✔ | – | – |
| qaoa_2d_r3_c4_p2_seed5 | 70 | 0e+00 / 8e-17 ✔ | 2e-16 / 1e-15 ✔ | 8e-16 / 1e-11 ✔ | 9e-14 / 2e-08 ✔ | – | – |
| kicked_ising_1d_n12_steps5_th0.3 | 115 | 0e+00 / 9e-16 ✔ | 0e+00 / 4e-14 ✔ | 5e-15 / 5e-09 ✔ | 5e-14 / 1e-06 ✔ | – | – |
| qft_product_n12_seed6 | 108 | 0e+00 / 1e-16 ✔ | 0e+00 / 2e-15 ✔ | 4e-16 / 2e-09 ✔ | 7e-14 / 4e-08 ✔ | – | – |
| random_brickwork_n12_d8_seed7 | 140 | 0e+00 / 9e-17 ✔ | 1e-16 / 7e-16 ✔ | 0e+00 / 1e-11 ✔ | 2e-13 / 3e-08 ✔ | – | – |
| clifford_random_mirror_n12_d8_seed1 | 262 | 0e+00 / 2e-15 ✔ | 0e+00 / 4e-14 ✔ | 0e+00 / 6e-15 ✔ | 0e+00 / 1e-07 ✔ | 0e+00 / 1e-15 ✔ | ✔ p = 1 − 2e-16, Stim 64/64 |
| qft_product_mirror_n12_seed6 | 216 | 0e+00 / 3e-15 ✔ | 0e+00 / 5e-14 ✔ | 0e+00 / 3e-10 ✔ | 2e-13 / 1e-06 ✔ | – | ✔ p = 1 − 2e-16 |
| random_brickwork_mirror_n12_d8_seed7 | 280 | 0e+00 / 3e-16 ✔ | 0e+00 / 2e-14 ✔ | 0e+00 / 3e-11 ✔ | 3e-13 / 2e-07 ✔ | – | ✔ p = 1 − 0e+00 |

**pauli-prop ohne Trunkierung vs. Statevector:** kicked_ising_1d_n12_steps5_th0.3 [('Z', [6])]: |Δ| = 4.6e-15 (16796 Terme); qaoa_1d_n12_p2_seed4 [('ZZ', [5, 6])]: |Δ| = 1.7e-17 (43 Terme)
**Aer extended_stabilizer** hidden_shift_n8_ccz2_seed11: 5/5 Shots = bekannte Antwort, 11.9 s
**PyZX** hidden_shift_n8_ccz2_seed11: Übersetzung max |Δ| = 4.0e-16, T-Count 28 → 16, Äquivalenz geprüft: True

### Referenzwerkzeuge: Baselines auf dieser Maschine

Jeder Fall im eigenen Prozess, Timeout 900 s. Zeit = Kernzeit des Werkzeugs, Wand = inkl. Python-Start und Import.

| Fall | Gatter | Zeit s | Wand s | Ergebnis |
|---|---|---|---|---|
| stim_clifford_n1000_d100 | 135597 | 0.00391 | 5.25 | Samples: 1000 Shots; compile_sampler 0.027 s; TableauSimulator 2.239 s (inkl. Qiskit→Stim-Konvertierung 2.257 s) |
| stim_clifford_n10000_d10 | 135574 | 0.0247 | 20.5 | Samples: 1000 Shots; compile_sampler 15.049 s; TableauSimulator 2.366 s (inkl. Qiskit→Stim-Konvertierung 2.344 s) |
| aer_sv_single_brickwork_n20_d10 | 295 | 0.0418 | 0.383 | Aer time_taken 0.04 s, fusion True |
| aer_sv_single_brickwork_n24_d10 | 355 | 0.689 | 1.03 | Aer time_taken 0.68 s, fusion True |
| aer_sv_single_brickwork_n26_d10 | 385 | 3.08 | 3.44 | Aer time_taken 3.07 s, fusion True |
| aer_sv_single_brickwork_n28_d10 | 415 | 14 | 14.4 | Aer time_taken 14.03 s, fusion True |
| aer_sv_single_brickwork_n30_d10 | 445 | 59.4 | 59.8 | Aer time_taken 59.42 s, fusion True |
| aer_sv_double_brickwork_n20_d10 | 295 | 0.0843 | 0.472 | Aer time_taken 0.08 s, fusion True |
| aer_sv_double_brickwork_n24_d10 | 355 | 0.921 | 1.28 | Aer time_taken 0.92 s, fusion True |
| aer_sv_double_brickwork_n26_d10 | 385 | 4.98 | 5.35 | Aer time_taken 4.98 s, fusion True |
| aer_sv_double_brickwork_n28_d10 | 415 | 20.1 | 20.5 | Aer time_taken 20.10 s, fusion True |
| aer_sv_double_brickwork_n30_d10 | 445 | 82.7 | 83.1 | Aer time_taken 82.69 s, fusion True |
| aer_sv_double_qft_product_n28 | 476 | 24.8 | 25.2 | Aer time_taken 24.81 s, fusion True |
| aer_mps_qaoa1d_n50_p1 | 150 | 0.00319 | 0.303 | ⟨ZZ on [25, 26]⟩ = -0.042994797251243805, χ_max 4 |
| quimb_qaoa1d_n50_p1 | 150 | 5.92 | 7.15 | ⟨ZZ on [25, 26]⟩ = -0.04299479725124293, Breite 2^1 |
| aer_mps_qaoa1d_n50_p2 | 250 | 0.0141 | 0.307 | ⟨ZZ on [25, 26]⟩ = 0.09919859385924995, χ_max 16 |
| quimb_qaoa1d_n50_p2 | 250 | 2.25 | 3.52 | ⟨ZZ on [25, 26]⟩ = 0.09919859385959666, Breite 2^4 |
| aer_mps_qaoa1d_n100_p1 | 300 | 0.00499 | 0.293 | ⟨ZZ on [50, 51]⟩ = -0.04299479725124372, χ_max 4 |
| quimb_qaoa1d_n100_p1 | 300 | 0.153 | 1.03 | ⟨ZZ on [50, 51]⟩ = -0.0429947972512424, Breite 2^1 |
| aer_mps_qaoa1d_n100_p2 | 500 | 0.0277 | 0.329 | ⟨ZZ on [50, 51]⟩ = 0.09919859386239804, χ_max 16 |
| quimb_qaoa1d_n100_p2 | 500 | 1.17 | 2.65 | ⟨ZZ on [50, 51]⟩ = 0.09919859385960234, Breite 2^4 |
| aer_mps_kicked_ising_n100_s5 | 995 | 0.0241 | 0.328 | ⟨Z on [50]⟩ = 0.954290862427788, χ_max 13 |
| quimb_kicked_ising_n100_s5 | 995 | 1.54 | 3.04 | ⟨Z on [50]⟩ = 0.9542908624134494, Breite 2^8 |
| aer_mps_kicked_ising_n100_s10 | 1990 | 0.206 | 0.512 | ⟨Z on [50]⟩ = 0.9301956029163685, χ_max 29 |
| quimb_kicked_ising_n100_s10 | 1990 | 2.37 | 5.39 | ⟨Z on [50]⟩ = 0.9301956027967453, Breite 2^18 |
| pauliprop_kicked_ising_n100_s5_mt10000 | 995 | 0.317 | 0.625 | ⟨Z on [50]⟩ = 0.9542908624134653, verworfene 1-Norm 3.4e-22, 10000 Terme |
| pauliprop_kicked_ising_n100_s5_mt100000 | 995 | 0.318 | 0.61 | ⟨Z on [50]⟩ = 0.9542908624134653, verworfene 1-Norm 0.0e+00, 16796 Terme |
| pauliprop_kicked_ising_n100_s5_mt1000000 | 995 | 0.321 | 0.629 | ⟨Z on [50]⟩ = 0.9542908624134653, verworfene 1-Norm 0.0e+00, 16796 Terme |
| pauliprop_kicked_ising_n100_s10_mt10000 | 1990 | 0.741 | 1.03 | ⟨Z on [50]⟩ = 0.9299032747891193, verworfene 1-Norm 1.3e-01, 10000 Terme |
| pauliprop_kicked_ising_n100_s10_mt100000 | 1990 | 2.51 | 2.82 | ⟨Z on [50]⟩ = 0.9301947873866645, verworfene 1-Norm 1.4e-03, 100000 Terme |
| pauliprop_kicked_ising_n100_s10_mt1000000 | 1990 | 19 | 19.3 | ⟨Z on [50]⟩ = 0.9301956025109316, verworfene 1-Norm 1.3e-06, 1000000 Terme |
| pauliprop_kicked_ising_n100_s20_mt10000 | 3980 | 1.57 | 1.88 | ⟨Z on [50]⟩ = 0.6454816161690964, verworfene 1-Norm 1.3e+02, 10000 Terme |
| pauliprop_kicked_ising_n100_s20_mt100000 | 3980 | 6.95 | 7.28 | ⟨Z on [50]⟩ = 0.8202433828514003, verworfene 1-Norm 9.6e+01, 100000 Terme |
| pauliprop_kicked_ising_n100_s20_mt1000000 | 3980 | 65.5 | 65.8 | ⟨Z on [50]⟩ = 0.8734929328266308, verworfene 1-Norm 2.7e+01, 1000000 Terme |
| aer_extstab_metropolis_hidden_shift_n20_ccz1 | 100 | 0.309 | 0.608 | 0/10 Shots korrekt, T = 14 |
| aer_extstab_metropolis_hidden_shift_n20_ccz2 | 102 | 0.952 | 1.24 | 1/10 Shots korrekt, T = 28 |
| aer_extstab_metropolis_hidden_shift_n20_ccz3 | 104 | 3.61 | 3.91 | 3/10 Shots korrekt, T = 42 |
| aer_extstab_metropolis_hidden_shift_n40_ccz2 | 200 | 0.878 | 1.18 | 0/10 Shots korrekt, T = 28 |
| aer_extstab_normest_hidden_shift_n8_ccz2 | 42 | 38.5 | 38.8 | 10/10 Shots korrekt, T = 28 |
| aer_extstab_normest_hidden_shift_n20_ccz1 | 100 | 94 | 94.3 | 3/3 Shots korrekt, T = 14 |
| pyzx_hidden_shift_n40_ccz4 | 220 | – | 0.546 | T-Count 56 → 40 |
| pyzx_hidden_shift_n40_ccz8 | 228 | – | 0.674 | T-Count 112 → 80 |
| pyzx_hidden_shift_n60_ccz8 | 328 | – | 0.909 | T-Count 112 → 88 |

**Übereinstimmung unabhängiger Werkzeuge bei 100 Qubits:**

| Fall | Werte | max − min |
|---|---|---|
| Kicked Ising 1D, n=100, 5 Schritte, ⟨Z_50⟩ | Aer MPS: 0.954290862428, quimb: 0.954290862413, pauli-prop (max_terms 1e+06): 0.954290862413 | 1.43e-11 |
| Kicked Ising 1D, n=100, 10 Schritte, ⟨Z_50⟩ | Aer MPS: 0.930195602916, quimb: 0.930195602797, pauli-prop (max_terms 1e+06): 0.930195602511 | 4.05e-10 |

## Offene Punkte

* **Raspberry Pi 5** – auf die ARM-Portierung verschoben (D-017). `QG_MACHINE=pi5 scripts/phase0/run_phase0.sh` später auf dem Pi ausführen.
* BIOS-Einstellungen (PBO/Curve Optimizer, RAM-Takt und -Timings) sind ohne root nicht lesbar: vom Nutzer nachzutragen.
* CUDA/NVIDIA: kein Gerät vorhanden, nicht gemessen.
* PauliPropagation.jl: Julia nicht installiert, nur IBM `pauli-prop` als Baseline.

## Quellen

| Maschine | Suite | Datei | Commit | dirty | Zeit (UTC) |
|---|---|---|---|---|---|
| monster | topology | baseline_monster_topology_20261208-205319.json | 3df0335243 | nein | 2026-12-08T19:53:19+00:00 |
| monster | cpu_membw | baseline_monster_cpu_membw_20261208-205339.json | 3df0335243 | nein | 2026-12-08T19:53:39+00:00 |
| monster | cpu_stream_ref | baseline_monster_cpu_stream_ref_20261208-205346.json | 3df0335243 | nein | 2026-12-08T19:53:46+00:00 |
| monster | cpu_svkernel | baseline_monster_cpu_svkernel_20261208-205828.json | 3df0335243 | nein | 2026-12-08T19:58:28+00:00 |
| monster | cpu_placement | baseline_monster_cpu_placement_20261208-210007.json | 3df0335243 | nein | 2026-12-08T20:00:07+00:00 |
| monster | cpu_svd | baseline_monster_cpu_svd_20261208-211029.json | 3df0335243 | nein | 2026-12-08T20:10:29+00:00 |
| monster | gpu_rocm_check | baseline_monster_gpu_rocm_check_20261208-211031.json | 3df0335243 | nein | 2026-12-08T20:10:31+00:00 |
| monster | gpu_bench | baseline_monster_gpu_bench_20261208-211111.json | 3df0335243 | nein | 2026-12-08T20:11:11+00:00 |
| monster | gpu_svd | baseline_monster_gpu_svd_20261208-211649.json | 3df0335243 | nein | 2026-12-08T20:16:49+00:00 |
| monster | gpu_pin | baseline_monster_gpu_pin_20261208-212545.json | 3df0335243 | nein | 2026-12-08T20:28:53+00:00 |
| monster | refs_crosscheck | baseline_monster_refs_crosscheck_20261208-211715.json | 3df0335243 | nein | 2026-12-08T20:17:15+00:00 |
| monster | refs_baseline | baseline_monster_refs_baseline_20261208-211721.json | 3df0335243 | nein | 2026-12-08T20:25:44+00:00 |
