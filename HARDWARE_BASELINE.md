# HARDWARE_BASELINE

> **Generiert** von `scripts/phase0/make_report.py` ausschließlich aus `benchmarks/raw/baseline_*.json`. Nicht von Hand bearbeiten, sondern neu messen (`scripts/phase0/run_phase0.sh`) und neu generieren. Mit *abgeleitet* markierte Werte sind aus Messwerten berechnet, nicht selbst gemessen.

## Maschine `monster`

### System

* **CPU:** AMD Ryzen 9 5900XT 16-Core Processor · 32 logische CPUs · SIMD: sse4_2, avx, avx2, fma
* **L3-Domänen (sysfs):** CPUs 0-7,16-23 (32768K); CPUs 8-15,24-31 (32768K)
* **Takt:** Governor `performance`, Treiber `amd-pstate-epp`, Boost `1`, amd_pstate `active`
* **RAM:** 125.7 GiB gesamt, 120.1 GiB verfügbar beim Lauf, Swap 125.7 GiB; cgroup memory.max `max`; RLIMIT_MEMLOCK [8388608, 8388608]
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
| base | sse4.2 | 32 | 23.8 (23.9) | 23.2 (23.6) | 26.3 (26.6) | 26.2 (26.4) | 34.5 (35.2) | 34.8 (36.7) | ja |
| v3 | avx2_fma | 32 | 23.7 (24.0) | 23.2 (23.6) | 26.4 (26.4) | 26.3 (26.7) | 34.4 (35.0) | 35.5 (37.9) | ja |
| native | avx2_fma | 32 | 23.8 (24.0) | 23.3 (23.6) | 26.2 (26.5) | 26.3 (26.7) | 34.4 (34.8) | 35.0 (36.3) | ja |

**Unabhängige Gegenprobe:**

* McCalpin-STREAM: übersprungen. `/usr/bin/stream` ist not McCalpin STREAM (first line: Version: ImageMagick 7.1.2-37 Q16-HDRI x86_64 184dd4e82:20261206 https://imagema).
* 1 Thread, 1024 MiB: `numpy.copyto` (memcpy, Non-Temporal-Stores) **42.0 GB/s**, mem_bw-Kopie (normale Stores, ohne Write-Allocate gezählt) **26.6 GB/s**, mit Write-Allocate (×1,5) *abgeleitet* 39.9 GB/s echter Bus-Traffic.

### Thread-Platzierung (L3/CCD-Pinning)

Build `native`; Gatter-Kernels complex64 bei 30 Qubits (1q auf Qubit 16, dichtes 4-Qubit-Gatter auf Qubits 0–3), effektive GB/s = 2 × Zustandsgröße / Zeit.

| Platzierung | Threads | CPUs (tatsächlich) | triad GB/s | rmw GB/s | 1q eff. GB/s | 4q dicht eff. GB/s |
|---|---|---|---|---|---|---|
| all_pus_unbound | 32 | 0-4,6-8,10-30 | 26.3 (26.5) | 34.2 (34.6) | 34 | 27.1 |
| all_pus_close | 32 | 0-31 | 26.6 (26.7) | 35.0 (35.2) | 34.1 | 29.1 |
| one_per_core_all_l3 | 16 | 0-15 | 26.8 (27.1) | 36.0 (37.0) | 34.8 | 26.4 |
| one_l3_one_per_core | 8 | 0-7 | 26.1 (26.2) | 35.9 (36.2) | 34.7 | 15.9 |
| one_l3_all_pus | 16 | 0-7,16-23 | 25.6 (25.7) | 35.3 (35.4) | 34.3 | 19.3 |
| same_count_split_over_l3 | 8 | 0-3,8-11 | 27.7 (28.4) | 37.8 (38.2) | 35.6 | 15.9 |

**Skalierung** (ein Thread pro Kern, abwechselnd über die L3-Domänen verteilt):

| Threads | CPUs | triad | rmw | read |
|---|---|---|---|---|
| 1 | 0 | 28.3 (28.4) | 39.9 (40.1) | 40.4 (40.8) |
| 2 | 0,8 | 30.5 (30.6) | 42.5 (42.8) | 43.4 (43.5) |
| 4 | 0-1,8-9 | 29.4 (29.6) | 40.0 (40.6) | 42.3 (43.5) |
| 8 | 0-3,8-11 | 28.3 (28.3) | 38.3 (38.7) | 40.6 (40.8) |
| 16 | 0-15 | 27.3 (27.4) | 36.9 (37.0) | 38.8 (38.9) |

### Gatter-Kernels CPU (naive Phase-0-Kernels, keine E-SV-Leistung)

Effektive GB/s = 2 × Zustandsgröße / Zeit pro Durchlauf (Median über 5). Verifiziert gegen eine naive double-Referenz auf 16 Qubits (max |Δ|).

**Build `base` (sse4.2), f32, 30 Qubits (8 GiB), 32 Threads** · Norm-Drift nach allen Durchläufen: 1.1e-06

| Art | k | Ziel-Qubits | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|
| 1q | 1 | 0 | 0.5 | 34.4 | 34.4 | 2.12e-07 |
| 1q | 1 | 1 | 0.499 | 34.4 | 34.5 | 1.97e-07 |
| 1q | 1 | 2 | 0.501 | 34.3 | 34.3 | 2.18e-07 |
| 1q | 1 | 3 | 0.504 | 34.1 | 34.1 | 2.34e-07 |
| 1q | 1 | 4 | 0.502 | 34.2 | 34.2 | 2.16e-07 |
| 1q | 1 | 8 | 0.503 | 34.1 | 34.1 | 2.31e-07 |
| 1q | 1 | 12 | 0.504 | 34.1 | 34.1 | 2.12e-07 |
| 1q | 1 | 16 | 0.507 | 33.9 | 33.9 | 2.13e-07 |
| 1q | 1 | 20 | 0.507 | 33.9 | 33.9 | 2.10e-07 |
| 1q | 1 | 24 | 0.509 | 33.7 | 33.7 | 2.07e-07 |
| 1q | 1 | 29 | 0.509 | 33.8 | 33.8 | 2.40e-07 |
| kq | 1 | 0 | 0.533 | 32.2 | 32.2 | 2.20e-07 |
| kq | 1 | 29 | 0.528 | 32.5 | 32.5 | 1.80e-07 |
| kq | 2 | 0,1 | 0.533 | 32.2 | 64.5 | 2.48e-07 |
| kq | 2 | 28,29 | 0.596 | 28.8 | 57.6 | 2.72e-07 |
| kq | 3 | 0,1,2 | 0.531 | 32.4 | 130 | 2.64e-07 |
| kq | 3 | 27,28,29 | 0.685 | 25.1 | 100 | 2.48e-07 |
| kq | 4 | 0,1,2,3 | 0.569 | 30.2 | 241 | 2.72e-07 |
| kq | 4 | 26,27,28,29 | 0.776 | 22.1 | 177 | 2.57e-07 |
| kq | 5 | 0,1,2,3,4 | 0.863 | 19.9 | 319 | 3.06e-07 |
| kq | 5 | 25,26,27,28,29 | 1.08 | 15.9 | 255 | 2.81e-07 |

**Build `base` (sse4.2), f64, 29 Qubits (8 GiB), 32 Threads** · Norm-Drift nach allen Durchläufen: 8.4e-15

| Art | k | Ziel-Qubits | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|
| 1q | 1 | 0 | 0.5 | 34.4 | 17.2 | 3.14e-16 |
| 1q | 1 | 1 | 0.5 | 34.4 | 17.2 | 3.14e-16 |
| 1q | 1 | 2 | 0.5 | 34.3 | 17.2 | 4.58e-16 |
| 1q | 1 | 3 | 0.5 | 34.4 | 17.2 | 3.14e-16 |
| 1q | 1 | 4 | 0.5 | 34.4 | 17.2 | 3.14e-16 |
| 1q | 1 | 8 | 0.502 | 34.2 | 17.1 | 3.14e-16 |
| 1q | 1 | 12 | 0.507 | 33.9 | 16.9 | 3.14e-16 |
| 1q | 1 | 16 | 0.512 | 33.5 | 16.8 | 3.14e-16 |
| 1q | 1 | 20 | 0.507 | 33.9 | 16.9 | 4.44e-16 |
| 1q | 1 | 24 | 0.522 | 32.9 | 16.5 | 4.47e-16 |
| 1q | 1 | 28 | 0.519 | 33.1 | 16.6 | 3.14e-16 |
| kq | 1 | 0 | 0.514 | 33.4 | 16.7 | 0 |
| kq | 1 | 28 | 0.56 | 30.7 | 15.3 | 0 |
| kq | 2 | 0,1 | 0.506 | 33.9 | 33.9 | 4.96e-16 |
| kq | 2 | 27,28 | 0.533 | 32.2 | 32.2 | 4.58e-16 |
| kq | 3 | 0,1,2 | 0.516 | 33.3 | 66.6 | 6.67e-16 |
| kq | 3 | 26,27,28 | 0.571 | 30.1 | 60.2 | 6.67e-16 |
| kq | 4 | 0,1,2,3 | 0.521 | 33 | 132 | 8.95e-16 |
| kq | 4 | 25,26,27,28 | 0.561 | 30.6 | 122 | 9.15e-16 |
| kq | 5 | 0,1,2,3,4 | 0.673 | 25.5 | 204 | 1.33e-15 |
| kq | 5 | 24,25,26,27,28 | 0.84 | 20.5 | 164 | 1.33e-15 |

**Build `v3` (avx2_fma), f32, 30 Qubits (8 GiB), 32 Threads** · Norm-Drift nach allen Durchläufen: 1.1e-06

| Art | k | Ziel-Qubits | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|
| 1q | 1 | 0 | 0.503 | 34.2 | 34.2 | 1.98e-07 |
| 1q | 1 | 1 | 0.501 | 34.3 | 34.3 | 1.90e-07 |
| 1q | 1 | 2 | 0.5 | 34.4 | 34.4 | 1.88e-07 |
| 1q | 1 | 3 | 0.5 | 34.4 | 34.4 | 2.02e-07 |
| 1q | 1 | 4 | 0.499 | 34.5 | 34.5 | 2.14e-07 |
| 1q | 1 | 8 | 0.501 | 34.3 | 34.3 | 2.11e-07 |
| 1q | 1 | 12 | 0.501 | 34.3 | 34.3 | 2.01e-07 |
| 1q | 1 | 16 | 0.504 | 34.1 | 34.1 | 1.89e-07 |
| 1q | 1 | 20 | 0.506 | 34 | 34 | 1.61e-07 |
| 1q | 1 | 24 | 0.506 | 33.9 | 34 | 1.82e-07 |
| 1q | 1 | 29 | 0.511 | 33.6 | 33.6 | 2.18e-07 |
| kq | 1 | 0 | 0.628 | 27.4 | 27.4 | 1.83e-07 |
| kq | 1 | 29 | 0.709 | 24.2 | 24.2 | 1.70e-07 |
| kq | 2 | 0,1 | 0.729 | 23.6 | 47.1 | 2.16e-07 |
| kq | 2 | 28,29 | 0.775 | 22.2 | 44.3 | 2.29e-07 |
| kq | 3 | 0,1,2 | 0.546 | 31.5 | 126 | 2.82e-07 |
| kq | 3 | 27,28,29 | 0.687 | 25 | 100 | 3.29e-07 |
| kq | 4 | 0,1,2,3 | 0.567 | 30.3 | 242 | 2.95e-07 |
| kq | 4 | 26,27,28,29 | 0.736 | 23.3 | 187 | 3.68e-07 |
| kq | 5 | 0,1,2,3,4 | 0.711 | 24.2 | 387 | 3.31e-07 |
| kq | 5 | 25,26,27,28,29 | 0.916 | 18.8 | 300 | 3.43e-07 |

**Build `v3` (avx2_fma), f64, 29 Qubits (8 GiB), 32 Threads** · Norm-Drift nach allen Durchläufen: 9.3e-15

| Art | k | Ziel-Qubits | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|
| 1q | 1 | 0 | 0.497 | 34.6 | 17.3 | 3.14e-16 |
| 1q | 1 | 1 | 0.497 | 34.6 | 17.3 | 3.14e-16 |
| 1q | 1 | 2 | 0.496 | 34.6 | 17.3 | 3.14e-16 |
| 1q | 1 | 3 | 0.496 | 34.6 | 17.3 | 3.14e-16 |
| 1q | 1 | 4 | 0.497 | 34.6 | 17.3 | 3.14e-16 |
| 1q | 1 | 8 | 0.497 | 34.6 | 17.3 | 3.14e-16 |
| 1q | 1 | 12 | 0.503 | 34.2 | 17.1 | 3.14e-16 |
| 1q | 1 | 16 | 0.502 | 34.2 | 17.1 | 3.14e-16 |
| 1q | 1 | 20 | 0.502 | 34.2 | 17.1 | 3.14e-16 |
| 1q | 1 | 24 | 0.509 | 33.8 | 16.9 | 3.14e-16 |
| 1q | 1 | 28 | 0.505 | 34 | 17 | 2.48e-16 |
| kq | 1 | 0 | 0.511 | 33.7 | 16.8 | 0 |
| kq | 1 | 28 | 0.523 | 32.9 | 16.4 | 0 |
| kq | 2 | 0,1 | 0.513 | 33.5 | 33.5 | 4.44e-16 |
| kq | 2 | 27,28 | 0.566 | 30.3 | 30.3 | 6.66e-16 |
| kq | 3 | 0,1,2 | 0.509 | 33.8 | 67.5 | 6.68e-16 |
| kq | 3 | 26,27,28 | 0.553 | 31.1 | 62.1 | 6.75e-16 |
| kq | 4 | 0,1,2,3 | 0.512 | 33.5 | 134 | 9.04e-16 |
| kq | 4 | 25,26,27,28 | 0.591 | 29.1 | 116 | 8.88e-16 |
| kq | 5 | 0,1,2,3,4 | 0.537 | 32 | 256 | 1.12e-15 |
| kq | 5 | 24,25,26,27,28 | 0.682 | 25.2 | 202 | 1.11e-15 |

### Abgeleitet: Budget und Zeit pro Zustandsdurchlauf

*Abgeleitet* aus der besten gemessenen in-place-RMW-Bandbreite 42.5 GB/s (Median; 2 Threads, Skalierungsreihe); mit allen Threads 35.0 GB/s, also ×1.21 länger und MemAvailable beim Lauf. Budget nach Masterplan 2.2: min(MemAvailable, cgroup) − max(1 GiB, 15 % RAM) = 120.1 GiB − 18.9 GiB = **101.2 GiB** → dicht complex64 N_max = **33**, complex128 N_max = **32**. Zeit pro Durchlauf = 2 × Zustandsgröße / Bandbreite: Ein Durchlauf wird auf dieser Maschine nicht schneller als die gemessene Bestrate.

| N | complex64 | s/Durchlauf | im Budget | complex128 | s/Durchlauf | im Budget |
|---|---|---|---|---|---|---|
| 26 | 0.5 GiB | 0.0253 | ja | 1.0 GiB | 0.0506 | ja |
| 27 | 1.0 GiB | 0.0506 | ja | 2.0 GiB | 0.101 | ja |
| 28 | 2.0 GiB | 0.101 | ja | 4.0 GiB | 0.202 | ja |
| 29 | 4.0 GiB | 0.202 | ja | 8.0 GiB | 0.405 | ja |
| 30 | 8.0 GiB | 0.405 | ja | 16.0 GiB | 0.809 | ja |
| 31 | 16.0 GiB | 0.809 | ja | 32.0 GiB | 1.62 | ja |
| 32 | 32.0 GiB | 1.62 | ja | 64.0 GiB | 3.24 | ja |
| 33 | 64.0 GiB | 3.24 | ja | 128.0 GiB | 6.47 | nein |
| 34 | 128.0 GiB | 6.47 | nein | 256.0 GiB | 12.9 | nein |
| 35 | 256.0 GiB | 12.9 | nein | 512.0 GiB | 25.9 | nein |

### ROCm-Verifikation

* **Gerät:** AMD Radeon RX 9070 (gfx1201), 15.9 GiB VRAM, 15.8 GiB frei, multiProcessorCount 28, HIP-Runtime 71700000
* **Smoke-Kernel:** 1048576 Elemente, 0 Abweichungen
* **rocBLAS sgemm** n=4096: 12.17 TFLOP/s, max. rel. Fehler gegen Host 8.6e-08
* **rocBLAS dgemm** n=4096: 0.651 TFLOP/s, max. rel. Fehler 1.7e-16 → **FP32:FP64 ≈ 19:1**
* **rocSOLVER cgesvd** n=256 gegen System-LAPACK (MKL, siehe Build-Info): status 0, info 0, max |Δσ|/σ_max = 2.6e-05

### Host ↔ GPU

GB/s Median über 5; bidirektional = Summe beider Richtungen (zwei Streams gleichzeitig).

| Host-Speicher | MiB | H2D | D2H | bidirektional |
|---|---|---|---|---|
| pageable | 64 | 28.2 | 27.9 | – |
| pinned | 64 | 28.2 | 28.0 | 40.7 |
| registered | 64 | 28.2 | 28.0 | 40.3 |
| pageable | 256 | 28.3 | 28.0 | – |
| pinned | 256 | 28.4 | 28.2 | 39.7 |
| registered | 256 | 28.4 | 28.2 | 39.7 |
| pageable | 1024 | 28.3 | 28.1 | – |
| pinned | 1024 | 28.4 | 28.1 | 39.4 |
| registered | 1024 | 28.4 | 28.2 | 39.3 |
| pageable | 4096 | 28.3 | 28.1 | – |
| pinned | 4096 | 28.4 | 28.2 | 39.5 |
| registered | 4096 | 28.4 | 28.2 | 39.8 |

**VRAM-Kopie (D2D, 1 GiB):** 484 GB/s (Lesen + Schreiben)

### Gatter-Kernels GPU (naive Phase-0-Kernels)

Zustand in VRAM, Größe aus freiem VRAM × 0.6; verifiziert gegen die double-Referenz auf 16 Qubits.

| Präzision | N | Art | k | Ziele | Median s | eff. GB/s | GFLOP/s | Verify max|Δ| |
|---|---|---|---|---|---|---|---|---|
| f32 | 30 | 1q | 1 | 0 | 0.029 | 592 | 592 | 1.90e-07 |
| f32 | 30 | 1q | 1 | 1 | 0.029 | 592 | 592 | 2.16e-07 |
| f32 | 30 | 1q | 1 | 4 | 0.0292 | 588 | 588 | 1.95e-07 |
| f32 | 30 | 1q | 1 | 8 | 0.029 | 593 | 593 | 1.73e-07 |
| f32 | 30 | 1q | 1 | 12 | 0.0291 | 591 | 590 | 2.29e-07 |
| f32 | 30 | 1q | 1 | 16 | 0.0293 | 587 | 587 | 2.07e-07 |
| f32 | 30 | 1q | 1 | 20 | 0.0298 | 576 | 576 | 1.85e-07 |
| f32 | 30 | 1q | 1 | 29 | 0.0298 | 576 | 576 | 1.90e-07 |
| f32 | 30 | kq | 1 | 0 | 0.0292 | 589 | 589 | 1.84e-07 |
| f32 | 30 | kq | 1 | 29 | 0.0299 | 574 | 574 | 1.76e-07 |
| f32 | 30 | kq | 2 | 0,1 | 0.0292 | 588 | 1177 | 2.25e-07 |
| f32 | 30 | kq | 2 | 28,29 | 0.0296 | 581 | 1162 | 2.23e-07 |
| f32 | 30 | kq | 3 | 0,1,2 | 0.0292 | 589 | 2354 | 2.91e-07 |
| f32 | 30 | kq | 3 | 27,28,29 | 0.0299 | 575 | 2300 | 3.07e-07 |
| f32 | 30 | kq | 4 | 0,1,2,3 | 0.171 | 101 | 804 | 3.73e-07 |
| f32 | 30 | kq | 4 | 26,27,28,29 | 0.155 | 111 | 888 | 4.12e-07 |
| f32 | 30 | kq | 5 | 0,1,2,3,4 | 0.121 | 142 | 2275 | 5.97e-07 |
| f32 | 30 | kq | 5 | 25,26,27,28,29 | 0.123 | 140 | 2236 | 6.25e-07 |
| f64 | 29 | 1q | 1 | 0 | 0.0291 | 590 | 295 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 1 | 0.0291 | 591 | 295 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 4 | 0.0291 | 591 | 296 | 4.47e-16 |
| f64 | 29 | 1q | 1 | 8 | 0.0291 | 590 | 295 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 12 | 0.0292 | 588 | 294 | 4.96e-16 |
| f64 | 29 | 1q | 1 | 16 | 0.031 | 555 | 278 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 20 | 0.0294 | 584 | 292 | 4.58e-16 |
| f64 | 29 | 1q | 1 | 28 | 0.0295 | 582 | 291 | 4.58e-16 |
| f64 | 29 | kq | 1 | 0 | 0.0294 | 584 | 292 | 4.47e-16 |
| f64 | 29 | kq | 1 | 28 | 0.0297 | 579 | 290 | 4.52e-16 |
| f64 | 29 | kq | 2 | 0,1 | 0.0378 | 454 | 454 | 4.58e-16 |
| f64 | 29 | kq | 2 | 27,28 | 0.0376 | 458 | 458 | 4.58e-16 |
| f64 | 29 | kq | 3 | 0,1,2 | 0.0886 | 194 | 388 | 4.96e-16 |
| f64 | 29 | kq | 3 | 26,27,28 | 0.0853 | 201 | 403 | 6.66e-16 |
| f64 | 29 | kq | 4 | 0,1,2,3 | 0.626 | 27.4 | 110 | 6.70e-16 |
| f64 | 29 | kq | 4 | 25,26,27,28 | 0.412 | 41.7 | 167 | 8.90e-16 |
| f64 | 29 | kq | 5 | 0,1,2,3,4 | 0.369 | 46.6 | 373 | 8.95e-16 |
| f64 | 29 | kq | 5 | 24,25,26,27,28 | 0.33 | 52.1 | 417 | 8.01e-16 |

### SVD: CPU vs. GPU (Sekunden, Median; quadratische Zufallsmatrix, dünne U/Vᴴ)

Bibliotheken: FindLAPACK = `/opt/intel/oneapi/mkl/latest/lib/libmkl_intel_lp64.so`; System = `/usr/lib/liblapack.so`; scipy = openblas 0.3.31.dev (32 Threads), openblas 0.3.34.237.2 (32 Threads). rocSOLVER-Zeit ohne Transfers (Matrix liegt im VRAM).

| n | Typ | FindLAPACK gesdd | FindLAPACK gesvd | System gesdd | System gesvd | rocSOLVER gesvd | rocSOLVER gesvdj | scipy gesdd | scipy gesvd |
|---|---|---|---|---|---|---|---|---|---|
| 128 | c128 | 0.00337 | 0.00415 | 0.00714 | 0.0121 | 0.0648 | 0.0211 | 0.00639 | 0.0195 |
| 128 | c64 | 0.00209 | 0.00275 | 0.00878 | 0.0143 | 0.0399 | 0.00839 | 0.00344 | 0.0125 |
| 256 | c128 | 0.0121 | 0.0177 | 0.0553 | 0.126 | 0.22 | 0.0653 | 0.024 | 0.133 |
| 256 | c64 | 0.00678 | 0.0104 | 0.0657 | 0.116 | 0.123 | 0.0216 | 0.0139 | 0.088 |
| 512 | c128 | 0.0525 | 0.0886 | 0.398 | 0.968 | 0.924 | 0.319 | 0.0915 | 0.692 |
| 512 | c64 | 0.031 | 0.0539 | 0.492 | 0.969 | 0.462 | 0.0812 | 0.0687 | 0.55 |
| 1024 | c128 | 0.31 | 0.542 | 2.99 | 8.87 | 2.85 | 1.83 | 0.376 | 6.1 |
| 1024 | c64 | 0.172 | 0.268 | 3.77 | 7.59 | 1.42 | 0.383 | 0.402 | 3.87 |
| 2048 | c128 | 1.91 | 3.49 | – | – | 11.2 | 14.7 | 3.35 | 78.7 |
| 2048 | c64 | 0.92 | 1.61 | – | – | 5.63 | 1.53 | 1.28 | 43.6 |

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
| 1 | ja | 0.0211 | 28.5 | – | no error |
| 2 | ja | 0.0305 | 28.5 | – | no error |
| 4 | ja | 0.0482 | 28.5 | – | no error |
| 8 | ja | 0.0846 | 28.5 | – | no error |
| 16 | ja | 0.159 | 28.5 | – | no error |
| 32 | ja | 0.301 | 28.5 | – | no error |
| 48 | ja | 0.447 | 28.5 | – | no error |
| 56 | ja | 0.52 | 28.5 | – | no error |
| 60 | ja | 0.555 | 28.5 | – | no error |
| 62 | ja | 0.572 | 28.5 | – | no error |
| 64 | ja | 0.593 | 28.5 | – | no error |
| 72 | ja | 0.661 | 28.5 | – | no error |
| 80 | ja | 0.738 | 28.5 | – | no error |
| 96 | ja | 0.879 | 28.5 | – | no error |

**hostmalloc** – größte erfolgreiche Größe: **96.0 GiB**

| GiB | ok | Pin-Zeit s | H2D letzte GiB GB/s | wirklich festgehalten? | Meldung |
|---|---|---|---|---|---|
| 1 | ja | 0.132 | 28.3 | – | no error |
| 2 | ja | 0.252 | 28.5 | – | no error |
| 4 | ja | 0.492 | 28.5 | – | no error |
| 8 | ja | 0.971 | 28.5 | – | no error |
| 16 | ja | 1.94 | 28.5 | – | no error |
| 32 | ja | 3.85 | 28.5 | – | no error |
| 48 | ja | 5.77 | 28.5 | – | no error |
| 56 | ja | 6.74 | 28.5 | – | no error |
| 60 | ja | 7.22 | 28.5 | – | no error |
| 62 | ja | 7.46 | 28.5 | – | no error |
| 64 | ja | 7.69 | 28.5 | – | no error |
| 72 | ja | 8.67 | 28.5 | – | no error |
| 80 | ja | 9.61 | 28.5 | – | no error |
| 96 | ja | 11.5 | 28.5 | – | no error |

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
**Aer extended_stabilizer** hidden_shift_n8_ccz2_seed11: 5/5 Shots = bekannte Antwort, 12.0 s
**PyZX** hidden_shift_n8_ccz2_seed11: Übersetzung max |Δ| = 4.0e-16, T-Count 28 → 16, Äquivalenz geprüft: True

### Referenzwerkzeuge: Baselines auf dieser Maschine

Jeder Fall im eigenen Prozess, Timeout 1200 s. Zeit = Kernzeit des Werkzeugs, Wand = inkl. Python-Start und Import.

| Fall | Gatter | Zeit s | Wand s | Ergebnis |
|---|---|---|---|---|
| stim_clifford_n1000_d100 | 135597 | 0.00398 | 5.25 | Samples: 1000 Shots; compile_sampler 0.027 s; TableauSimulator 2.232 s (inkl. Qiskit→Stim-Konvertierung 2.255 s) |
| stim_clifford_n10000_d10 | 135574 | 0.0247 | 20.6 | Samples: 1000 Shots; compile_sampler 15.222 s; TableauSimulator 2.299 s (inkl. Qiskit→Stim-Konvertierung 2.289 s) |
| aer_sv_single_brickwork_n20_d10 | 295 | 0.0415 | 0.376 | Aer time_taken 0.04 s, fusion True |
| aer_sv_single_brickwork_n24_d10 | 355 | 0.725 | 1.08 | Aer time_taken 0.72 s, fusion True |
| aer_sv_single_brickwork_n26_d10 | 385 | 3.33 | 3.67 | Aer time_taken 3.32 s, fusion True |
| aer_sv_single_brickwork_n28_d10 | 415 | 14.1 | 14.4 | Aer time_taken 14.05 s, fusion True |
| aer_sv_single_brickwork_n30_d10 | 445 | 59.3 | 59.6 | Aer time_taken 59.27 s, fusion True |
| aer_sv_double_brickwork_n20_d10 | 295 | 0.0457 | 0.412 | Aer time_taken 0.04 s, fusion True |
| aer_sv_double_brickwork_n24_d10 | 355 | 0.927 | 1.26 | Aer time_taken 0.92 s, fusion True |
| aer_sv_double_brickwork_n26_d10 | 385 | 4.59 | 4.93 | Aer time_taken 4.58 s, fusion True |
| aer_sv_double_brickwork_n28_d10 | 415 | 19.8 | 20.2 | Aer time_taken 19.82 s, fusion True |
| aer_sv_double_brickwork_n30_d10 | 445 | 82.9 | 83.3 | Aer time_taken 82.93 s, fusion True |
| aer_sv_double_qft_product_n28 | 476 | 24.9 | 25.2 | Aer time_taken 24.86 s, fusion True |
| aer_mps_qaoa1d_n50_p1 | 150 | 0.00293 | 0.297 | ⟨ZZ on [25, 26]⟩ = -0.042994797251243805, χ_max 4 |
| quimb_qaoa1d_n50_p1 | 150 | 0.108 | 0.949 | ⟨ZZ on [25, 26]⟩ = -0.04299479725124293, Breite 2^1 |
| aer_mps_qaoa1d_n50_p2 | 250 | 0.0138 | 0.321 | ⟨ZZ on [25, 26]⟩ = 0.09919859385924995, χ_max 16 |
| quimb_qaoa1d_n50_p2 | 250 | 0.741 | 1.98 | ⟨ZZ on [25, 26]⟩ = 0.09919859385959662, Breite 2^4 |
| aer_mps_qaoa1d_n100_p1 | 300 | 0.00493 | 0.29 | ⟨ZZ on [50, 51]⟩ = -0.04299479725124372, χ_max 4 |
| quimb_qaoa1d_n100_p1 | 300 | 0.152 | 1.05 | ⟨ZZ on [50, 51]⟩ = -0.0429947972512424, Breite 2^1 |
| aer_mps_qaoa1d_n100_p2 | 500 | 0.0286 | 0.329 | ⟨ZZ on [50, 51]⟩ = 0.09919859386239804, χ_max 16 |
| quimb_qaoa1d_n100_p2 | 500 | 1.06 | 2.54 | ⟨ZZ on [50, 51]⟩ = 0.09919859385960228, Breite 2^4 |
| aer_mps_kicked_ising_n100_s5 | 995 | 0.0237 | 0.308 | ⟨Z on [50]⟩ = 0.954290862427788, χ_max 13 |
| quimb_kicked_ising_n100_s5 | 995 | 0.602 | 2.08 | ⟨Z on [50]⟩ = 0.9542908624134498, Breite 2^8 |
| aer_mps_kicked_ising_n100_s10 | 1990 | 0.205 | 0.492 | ⟨Z on [50]⟩ = 0.9301956029163685, χ_max 29 |
| quimb_kicked_ising_n100_s10 | 1990 | 2.8 | 5.54 | ⟨Z on [50]⟩ = 0.9301956027967434, Breite 2^21 |
| pauliprop_kicked_ising_n100_s5_mt10000 | 995 | 0.318 | 0.629 | ⟨Z on [50]⟩ = 0.9542908624134653, verworfene 1-Norm 3.4e-22, 10000 Terme |
| pauliprop_kicked_ising_n100_s5_mt100000 | 995 | 0.318 | 0.623 | ⟨Z on [50]⟩ = 0.9542908624134653, verworfene 1-Norm 0.0e+00, 16796 Terme |
| pauliprop_kicked_ising_n100_s5_mt1000000 | 995 | 0.314 | 0.605 | ⟨Z on [50]⟩ = 0.9542908624134653, verworfene 1-Norm 0.0e+00, 16796 Terme |
| pauliprop_kicked_ising_n100_s10_mt10000 | 1990 | 0.734 | 1.03 | ⟨Z on [50]⟩ = 0.9299032747891193, verworfene 1-Norm 1.3e-01, 10000 Terme |
| pauliprop_kicked_ising_n100_s10_mt100000 | 1990 | 2.49 | 2.79 | ⟨Z on [50]⟩ = 0.9301947873866645, verworfene 1-Norm 1.4e-03, 100000 Terme |
| pauliprop_kicked_ising_n100_s10_mt1000000 | 1990 | 19.2 | 19.5 | ⟨Z on [50]⟩ = 0.9301956025109316, verworfene 1-Norm 1.3e-06, 1000000 Terme |
| pauliprop_kicked_ising_n100_s20_mt10000 | 3980 | 1.6 | 1.92 | ⟨Z on [50]⟩ = 0.6454816161690964, verworfene 1-Norm 1.3e+02, 10000 Terme |
| pauliprop_kicked_ising_n100_s20_mt100000 | 3980 | 6.97 | 7.27 | ⟨Z on [50]⟩ = 0.8202433828514003, verworfene 1-Norm 9.6e+01, 100000 Terme |
| pauliprop_kicked_ising_n100_s20_mt1000000 | 3980 | 65.2 | 65.5 | ⟨Z on [50]⟩ = 0.8734929328266308, verworfene 1-Norm 2.7e+01, 1000000 Terme |
| aer_extstab_metropolis_hidden_shift_n20_ccz1 | 100 | 0.309 | 0.606 | 0/10 Shots korrekt, T = 14 |
| aer_extstab_metropolis_hidden_shift_n20_ccz2 | 102 | 0.943 | 1.24 | 1/10 Shots korrekt, T = 28 |
| aer_extstab_metropolis_hidden_shift_n20_ccz3 | 104 | 3.62 | 3.92 | 3/10 Shots korrekt, T = 42 |
| aer_extstab_metropolis_hidden_shift_n40_ccz2 | 200 | 0.88 | 1.18 | 0/10 Shots korrekt, T = 28 |
| aer_extstab_normest_hidden_shift_n8_ccz2 | 42 | 38.6 | 38.9 | 10/10 Shots korrekt, T = 28 |
| aer_extstab_normest_hidden_shift_n20_ccz1 | 100 | 93.8 | 94.1 | 3/3 Shots korrekt, T = 14 |
| pyzx_hidden_shift_n40_ccz4 | 220 | – | 0.537 | T-Count 56 → 40 |
| pyzx_hidden_shift_n40_ccz8 | 228 | – | 0.655 | T-Count 112 → 80 |
| pyzx_hidden_shift_n60_ccz8 | 328 | – | 0.918 | T-Count 112 → 88 |

**Übereinstimmung unabhängiger Werkzeuge bei 100 Qubits:**

| Fall | Werte | max − min |
|---|---|---|
| Kicked Ising 1D, n=100, 5 Schritte, ⟨Z_50⟩ | Aer MPS: 0.954290862428, quimb: 0.954290862413, pauli-prop (max_terms 1e+06): 0.954290862413 | 1.43e-11 |
| Kicked Ising 1D, n=100, 10 Schritte, ⟨Z_50⟩ | Aer MPS: 0.930195602916, quimb: 0.930195602797, pauli-prop (max_terms 1e+06): 0.930195602511 | 4.05e-10 |

## Offene Punkte

* **Raspberry Pi 5 nicht gemessen** – Phase 0 bleibt offen, bis `QG_MACHINE=pi5 scripts/phase0/run_phase0.sh` auf dem Pi gelaufen ist.
* BIOS-Einstellungen (PBO/Curve Optimizer, RAM-Takt und -Timings) sind ohne root nicht lesbar: vom Nutzer nachzutragen.
* CUDA/NVIDIA: kein Gerät vorhanden, nicht gemessen.
* PauliPropagation.jl: Julia nicht installiert, nur IBM `pauli-prop` als Baseline.

## Quellen

| Maschine | Suite | Datei | Commit | dirty | Zeit (UTC) |
|---|---|---|---|---|---|
| monster | topology | baseline_monster_topology_20261208-194004.json | bfc046a273 | nein | 2026-12-08T18:40:04+00:00 |
| monster | cpu_membw | baseline_monster_cpu_membw_20261208-194024.json | bfc046a273 | nein | 2026-12-08T18:40:24+00:00 |
| monster | cpu_stream_ref | baseline_monster_cpu_stream_ref_20261208-194032.json | bfc046a273 | nein | 2026-12-08T18:40:32+00:00 |
| monster | cpu_svkernel | baseline_monster_cpu_svkernel_20261208-194523.json | bfc046a273 | nein | 2026-12-08T18:45:23+00:00 |
| monster | cpu_placement | baseline_monster_cpu_placement_20261208-194705.json | bfc046a273 | nein | 2026-12-08T18:47:05+00:00 |
| monster | cpu_svd | baseline_monster_cpu_svd_20261208-195816.json | bfc046a273 | nein | 2026-12-08T18:58:16+00:00 |
| monster | gpu_rocm_check | baseline_monster_gpu_rocm_check_20261208-195827.json | bfc046a273 | nein | 2026-12-08T18:58:27+00:00 |
| monster | gpu_bench | baseline_monster_gpu_bench_20261208-195908.json | bfc046a273 | nein | 2026-12-08T18:59:08+00:00 |
| monster | gpu_svd | baseline_monster_gpu_svd_20261208-200446.json | bfc046a273 | nein | 2026-12-08T19:04:46+00:00 |
| monster | gpu_pin | baseline_monster_gpu_pin_20261208-204057.json | 8867dced3f | ja: DECISIONS.md | 2026-12-08T19:44:04+00:00 |
| monster | refs_crosscheck | baseline_monster_refs_crosscheck_20261208-203225.json | 8867dced3f | nein | 2026-12-08T19:32:25+00:00 |
| monster | refs_baseline | baseline_monster_refs_baseline_20261208-203230.json | 8867dced3f | ja: DECISIONS.md | 2026-12-08T19:40:45+00:00 |
