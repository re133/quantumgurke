# QuantumGurke: Masterplan v3

> **Quantensimulation, die auf jeder Gurke läuft und auf einem Monster skaliert.**
> *(Gurke, deutsch: Gurke. Umgangssprachlich auch: alte, lahme Kiste.)*

**Rolle:** Du bist Principal Systems & Quantum Software Engineer. Du arbeitest phasenweise, misst statt zu schätzen und verifizierst ausschließlich gegen unabhängige Referenzen.

**Ziel:** Ein Open-Source-Quanten-Simulator (GitHub, `pip install quantumgurke`), der
1. auf praktisch jedem 64-Bit-Rechner ab 2 GB RAM läuft,
2. beim Start die Hardware erkennt und daraus **pro Engine** sichere Grenzen ableitet,
3. auf großer Hardware (Entwicklungsmaschine: Ryzen 9 5900XT, RX 9070, 128 GB DDR4) bis an die physikalischen Grenzen skaliert,
4. für jede Schaltkreisklasse den größten Bereich (Qubits × Tiefe) mit **nachgewiesener** Genauigkeit erreicht.

"Maximale Qubits" ist keine Kennzahl. Jeder Simulator schafft eine Million Qubits im Produktzustand. Die Kennzahl ist: *welche Schaltkreisklasse, welche Tiefe, welcher Fehler, welche Zeit, welcher Ergebnis-Typ, auf welcher Hardware*.

### Namen und Bezeichner

| Was | Name |
|---|---|
| Projekt / Repo | QuantumGurke / `quantumgurke` |
| PyPI-Paket, Python-Import | `quantumgurke` (Konvention: `import quantumgurke as qg`) |
| CLI | `qgurke` (`gurke` ist auf PyPI bereits vergeben) |
| C++-Namespace | `qg` |

---

## 0. Änderungen gegenüber v2

| v2 | v3 | Grund |
|---|---|---|
| Nur für eine Maschine gebaut | Läuft überall, skaliert nach oben | Öffentliches Release |
| `-march=znver3` | Basis-Build + Runtime-SIMD-Dispatch (Google Highway) | Ein Binary mit AVX2-Pflicht stürzt auf älteren CPUs mit "Illegal instruction" ab |
| Nur HIP/ROCm | CPU immer; GPU optional: HIP (AMD) und CUDA (NVIDIA) aus einer Kernel-Quelle | Die meisten Nutzer mit dGPU haben NVIDIA |
| Hugepages, CCD-Pinning fest verdrahtet | Topologie per hwloc erkennen, Features nur wenn verfügbar | Linux-only-Features dürfen nirgends Pflicht sein |
| (fehlte) | **Hardware-Probe, `qgurke doctor`, Budgets, Preflight-Check** | Nutzerwunsch: automatisch passende Grenzen |
| (fehlte) | Packaging, CI-Matrix, Release-Zug, Lizenz, Doku | Öffentliches Release |
| Out-of-Core früh | Out-of-Core spät ("Monster-Modus") | Nützt nur Maschinen mit ≥ 64 GB RAM |

Alle inhaltlichen Korrekturen aus v2 gegenüber v1 gelten weiter (Abschnitt 11).

---

## 1. Plattformen und Hardware

**Priorität ab 2026-12-14 (D-017):** Zuerst x86-64 unter Linux und Windows. ARM64, Apple Silicon
und Raspberry Pi 5 folgen später. Bis dahin beziehen sich Abnahme, CI und Release-Gate auf die
x86-64-Matrix. Die ARM-Zielwerte bleiben Planungswerte.

### 1.1 Mindestanforderungen (öffentlich)
* **CPU:** 64 Bit. x86-64 mit SSE4.2 (praktisch alles ab ca. 2010). Später ARM64 (Raspberry Pi 4/5, Apple Silicon, ARM-Server).
* **RAM:** ab 2 GB. Damit sind ca. 26 Qubits dicht möglich.
* **OS:** Linux, Windows 10/11. Später macOS (Apple Silicon). Linux bekommt alle Extras (Hugepages, Pinning), die anderen laufen ohne.
* **Python:** ≥ 3.11 (3.10 ist seit Oktober 2026 End-of-Life).
* **GPU:** optional. AMD per ROCm, NVIDIA per CUDA. Ohne GPU läuft alles auf der CPU.

### 1.2 Referenzgeräte für Tests
* **Monster:** Ryzen 9 5900XT (16C/32T, Zen 3, 2 × 32 MB L3, AVX2), RX 9070 (gfx1201, 16 GB), 128 GB DDR4-3200 (4 Module, Dual-Channel, theoretisch 51,2 GB/s, realistisch ca. 40–45 GB/s), CachyOS.
* **Gurke:** Raspberry Pi 5 (ARM64, NEON, wenig RAM, langsamer Speicher). Messung und Abnahme mit der ARM-Portierung.
* **Mittelklasse (emuliert):** Monster mit per cgroup/Container begrenztem RAM (2, 8, 16 GB) und `--device cpu`.

### 1.3 Hinweise zur Entwicklungsmaschine
* **ROCm auf CachyOS:** kommt aus den Arch-Paketen, nicht aus AMDs offiziellen Repos. In Phase 0 prüfen: hipcc, rocBLAS, rocSOLVER mit gfx1201-Kernels. Notfallplan: offizielles Ubuntu-ROCm-Image per Distrobox/Docker mit `/dev/kfd` und `/dev/dri`.
* **FP64** ist auf Consumer-GPUs (AMD wie NVIDIA) stark beschnitten: FP64 nur auf der CPU. FP16/BF16 nie für Zustandsamplituden.
* **Stabilität:** Kein ECC, PBO mit Curve Optimizer, manuell verschärfte RAM-Timings. Ein gekipptes Bit in einem BFP-Exponenten zerstört 64 Amplituden. Daher Stabilitätstest vor Langläufen, Norm-Check pro Durchlauf, Checksumme pro Chunk. Diese Checks sind auch für alle Nutzer an.

---

## 2. Hardware-Probe, Budgets und Preflight (Kernfeature)

### 2.1 Was beim Start erkannt wird
* **CPU:** Modell, Kerne/Threads, Kerntypen (P/E bei Intel-Hybrid), Cache-Topologie und L3-Domänen (CCDs) per hwloc, SIMD-Stufe (SSE4.2 / AVX2 / AVX-512 / NEON / SVE).
* **RAM:** gesamt, **aktuell verfügbar** (nicht gesamt), Swap, cgroup-Limits (Docker, CI), WSL2-Grenzen, ulimits.
* **GPU:** verfügbare Backends (ROCm, CUDA), Gerät, VRAM gesamt und **frei**, FP64-Rate, kurzer Smoke-Test-Kernel. Scheitert der Smoke-Test: GPU deaktivieren, Grund anzeigen, auf CPU weiterlaufen.
* **Massenspeicher:** freier Platz im Scratch-Verzeichnis (nur relevant für den optionalen Disk-Modus).
* **Mikrobenchmark (ca. 2–5 s, einmalig):** Speicherbandbreite und Kernel-Durchsatz, damit Laufzeiten geschätzt werden können.

Ergebnis wird in `~/.cache/quantumgurke/hardware.json` gespeichert und nur neu erhoben, wenn sich die Hardware ändert (Hash aus CPU, RAM-Größe, GPU-Liste) oder bei `qgurke doctor --refresh`.

### 2.2 Budgets statt einer einzigen Qubit-Zahl
Es gibt keine globale Qubit-Grenze. Die Probe berechnet **pro Engine** ein Budget:

* **Speicherbudget:** `min(verfügbarer RAM, cgroup-Limit) − Reserve`, Reserve = max(1 GiB, 15 % des Gesamt-RAM). Per `--max-memory` überschreibbar (nach unten immer, nach oben nur mit Warnung).
* **Dichter Zustand:** N_max = ⌊log₂(Budget / Bytes pro Amplitude)⌋.
* **MPS:** maximale Bonddimension χ für gegebene Qubitzahl (Speicher ≈ N · χ² · 16 B bei complex64, plus SVD-Arbeitsspeicher).
* **Pauli-Propagation:** maximale Anzahl Terme (ca. 40 B pro Term bei 127 Qubits plus Hashtabellen-Overhead).
* **Clifford-Frame-Sparse:** maximale Größe der Hashmap |S|.
* **Clifford (Stim):** praktisch unbegrenzt, Grenze ist Schaltkreisgröße und Zeit.

**Faustregel für dichte Simulation:** Doppelter RAM bringt genau ein Qubit. Deshalb liegt die Gurke nur 4–5 Qubits hinter dem Monster.

| Speicherbudget | Dicht, complex64 (Standard) | Dicht, complex128 | typisches Gerät |
|---|---|---|---|
| ~0,8 GiB | 26 | 25 | 2 GB RAM |
| 2–4 GiB | 28 | 27 | Raspberry Pi 4 GB, alter Laptop |
| 4–8 GiB | 29 | 28 | 8 GB Laptop, Pi 5 8 GB |
| 8–16 GiB | 30 | 29 | 16 GB Desktop |
| 16–32 GiB | 31 | 30 | 32 GB Desktop |
| 32–64 GiB | 32 | 31 | 64 GB Workstation |
| 64–128 GiB | 33 | 32 | 128 GB Monster |
| ~100 GiB + Kompression | 34 (35 mit 12-Bit-BFP) | | Monster-Modus |

**GPU:** Auf schwacher Hardware bringt die GPU fast nie mehr Qubits, nur Tempo. iGPUs teilen sich den System-RAM, und dichte Simulation ist speicherbandbreitengebunden. Eine dGPU lohnt, wenn der Zustand in den freien VRAM passt (16 GB VRAM: 30 Qubits complex64).

### 2.3 Leistungsklassen (nur Anzeige, die Grenzen kommen aus 2.2)
| Klasse | Speicherbudget |
|---|---|
| 🥒 Gurke | < 6 GiB |
| Desktop | 6–24 GiB |
| Workstation | 24–80 GiB |
| Monster | > 80 GiB |

### 2.4 Preflight vor jedem Lauf
Bevor irgendetwas alloziert wird:
1. Router wählt Engine, Preflight schätzt **Speicher** und **Laufzeit** (aus Mikrobenchmark und Schaltkreisgröße).
2. Passt es nicht ins Budget: **nicht starten**, sondern verständlich erklären und Alternativen anbieten. Beispiel:
   *"34 Qubits dicht brauchen 64 GiB, dein Budget ist 11 GiB. Möglich sind: 30 Qubits dicht; MPS mit χ ≤ 512 (Fehler wird nach dem Lauf ausgewiesen); Erwartungswerte per Pauli-Propagation; oder `--allow-disk` (langsam, schreibt ca. 260 GB auf die SSD)."*
3. Geschätzte Laufzeit über einer Schwelle (Standard 10 min): im interaktiven Modus nachfragen, in Skripten nur mit `--yes`.
4. Speicher wird vollständig alloziert **und angefasst**, bevor gerechnet wird. Unter Linux-Overcommit scheitert ein zu großer Lauf so sofort statt nach 20 Minuten durch den OOM-Killer.
5. **Niemals Swap einplanen.** Ein dichter Zustand im Swap legt den Rechner des Nutzers lahm.
6. Disk-Modus nur per explizitem `--allow-disk`, mit Anzeige des Schreibvolumens (SSD-Verschleiß).

### 2.5 `qgurke doctor`
Zeigt alles aus 2.1 bis 2.3 lesbar an, mit `--json` maschinenlesbar (für Bug-Reports). Format-Skizze (**Mock-up des Ausgabeformats, keine Messwerte**):

```text
$ qgurke doctor
QuantumGurke 0.1.0 · Hardware-Check
CPU     AMD Ryzen 9 5900XT · 16C/32T · AVX2 · 2 L3-Domänen à 32 MB
RAM     125.7 GiB gesamt · 118.2 GiB frei · Budget 100.0 GiB
GPU     Radeon RX 9070 · ROCm · 16 GiB (15.1 frei) · Smoke-Test ok
Klasse  Monster

Grenzen dieser Maschine
  Dicht, FP32          33 Qubits (RAM) · 30 Qubits (GPU)
  Dicht, FP64          32 Qubits
  Dicht, komprimiert   34 Qubits (35 mit --compress=12bit)
  Clifford (Stim)      begrenzt durch Schaltkreis und Zeit
  MPS                  χ ≤ <berechnet> bei 100 Qubits
  Pauli-Propagation    ≤ <berechnet> Terme
Geschätzte Zeit pro Zustandsdurchlauf bei 33 Qubits: <gemessen> s
```

---

## 3. Designregeln

1. **Durchläufe minimieren, nicht FLOPs.** Dichte Simulation ist speicherbandbreitengebunden. Laufzeit ≈ Anzahl Zustandsdurchläufe × (2 × Zustandsgröße / Bandbreite).
2. **Messen vor Bauen.** Keine Architekturentscheidung ohne Messwert aus Phase 0.
3. **Fremde Oracles.** Kein Engine-Test vergleicht nur mit eigenem Code.
4. **Jede Approximation liefert eine Zahl.** Harte Fehlerschranke oder klar markierte Schätzung.
5. **Eigene Engines nur mit Mehrwert.** Selbst bauen, wo es messbar etwas bringt. Sonst einbinden.
6. **Ergebnis-Typ ist Teil der Antwort.** Zustand, Amplituden, Samples oder Erwartungswerte, immer benannt.
7. **Portabel by default.** Jede Optimierung ist ein optionaler Pfad mit Fallback. Kein Feature darf auf einer unterstützten Plattform zum Absturz führen.
8. **Der Rechner des Nutzers gehört dem Nutzer.** Kein Swap, kein ungefragtes Vollauslasten von Disk, keine Telemetrie.

---

## 4. Architektur

```text
Python-Frontend (quantumgurke)
  ├─ Import: OpenQASM 2.0 / 3.0-Teilmenge über bestehende Parser (qiskit.qasm2 / qasm3, openqasm3)
  ├─ Qiskit-Backend (BackendV2), damit Qiskit-Nutzer direkt umsteigen können
  ├─ HQ-IR (Gatterliste, Parameter, Qubit-Indizes)
  ├─ Probe + Budgets + Preflight
  ├─ Router (regelbasiert, später kalibriert)
  └─ CLI qgurke: doctor, run, bench, demo

C++20-Kern (C++23 wo alle Compiler mitspielen), nanobind (Stable ABI ab Python 3.12)
  ├─ SIMD: Google Highway, Runtime-Dispatch (SSE4.2/AVX2/AVX-512/NEON/SVE)
  ├─ Topologie: hwloc
  ├─ GPU: HIP-Quellcode, gebaut für ROCm (AMD) und CUDA (NVIDIA)
  ├─ E-SV    Dense Statevector, CPU + GPU in-core          [eigen]
  ├─ E-PP    Pauli-Propagation                             [eigen]
  ├─ E-MPS   MPS / Tensornetz, Pfade via cotengra          [eigen + cotengra]
  ├─ E-OOC   Monster-Modus: Out-of-Core komprimiert + SF   [eigen]
  ├─ E-CLF   Clifford                                      [Stim]
  ├─ E-LM    Low-Magic: Aer-Baseline + Clifford-Frame-Sparse [eigen, Forschung]
  └─ X-NQS   optionaler Forschungs-Spike                   [eigen, zuletzt]
```

### Abhängigkeiten
* **Pflicht (leicht, Wheels für alle Plattformen):** numpy, stim.
* **Extras:** `quantumgurke[qiskit]` (Qiskit-Backend, Import), `quantumgurke[tn]` (cotengra, quimb), `quantumgurke[zx]` (PyZX), `quantumgurke[oracle]` (qiskit-aer, nur für Tests und Vergleiche).
* **Nur Entwicklung:** PauliPropagation.jl (Julia), Benchmark-Werkzeuge.

### Projektstruktur
```text
quantumgurke/
├── CMakeLists.txt  pyproject.toml          # scikit-build-core
├── README.md  LICENSE  CONTRIBUTING.md  CITATION.cff  CHANGELOG.md
├── STATUS.md  DECISIONS.md  HARDWARE_BASELINE.md
├── .github/workflows/                       # CI, Wheels, Release
├── .github/ISSUE_TEMPLATE/                  # Bug, Hardware-Report (doctor --json)
├── include/qg/
│   ├── ir/  probe/  runtime/  common/
│   └── engines/{sv,pauliprop,mps,ooc,lowmagic}/
├── src/
├── python/quantumgurke/
│   ├── frontend/  router/  preflight/  cli/  bench/  demos/
│   └── adapters/{stim,qiskit,aer,cotengra,pyzx,pauliprop}/
├── tests/{oracle,mirror,crosscheck,lowmem}/  thresholds.toml
├── benchmarks/{circuits,raw,reports}/
└── docs/
```

---

## 5. Engines im Detail

### E-SV: Dense Statevector
* complex64 Standard, complex128 per `--precision double`.
* CPU: Highway-Kernels, Threads pro L3-Domäne pinnen (wo hwloc das erlaubt), Hugepages unter Linux falls verfügbar.
* GPU: in-core, solange der Zustand in den freien VRAM passt.
* Gate-Fusion bis 4–5 Qubits, Fusionsgrad pro Hardware aus dem Mikrobenchmark (schwache CPUs werden bei hohem Fusionsgrad rechengebunden).
* Nach Verifikation gegen Aer: schnelles internes Oracle für die anderen Engines.

### E-PP: Pauli-Propagation (Hauptkandidat für 100+ Qubits)
* Observable O (Pauli-Summe) im Heisenberg-Bild rückwärts durch den Schaltkreis. Clifford-Gatter bilden Pauli-Strings auf Pauli-Strings ab. Unter einer Pauli-Rotation verzweigt jeder antikommutierende String in einen cos- und einen sin-Term, kommutierende bleiben unverändert.
* Pauli-String als zwei Bitmasken (X, Z) in `uint64_t`-Wörtern, reeller Koeffizient in float64.
* Terme per Hash auf Threads partitionieren, gleiche Strings mergen, Antikommutator-Test per SIMD (Parität von popcount((x1 & z2) ^ (z1 & x2))).
* Trunkierung nach Koeffizientenbetrag und/oder Pauli-Gewicht, Termzahl durch Budget begrenzt. Weggeworfene Koeffizientenmasse reporten, Konvergenz in der Schwelle zeigen, als "konvergenzgeprüfte Schätzung" kennzeichnen.
* Liefert Erwartungswerte, keine Samples.
* Baselines: PauliPropagation.jl, IBM `pauli-prop`. Validierung gegen E-SV bis 30 Qubits, danach Reproduktion der publizierten 127-Qubit-Kicked-Ising-Werte (Kim et al. 2023; Begušić & Chan 2023/2024).

### E-MPS / Tensornetz
* MPS mit dynamischer Bonddimension, χ_max aus dem Budget.
* SVD auf CPU (LAPACK, auf allen Plattformen) oder GPU (rocSOLVER / cuSOLVER), Wahl per Messung. QR-Vorreduktion, optional randomisierte SVD.
* Fehler: Schätzung F ≈ Π(1 − ε_k) **und** harte Normschranke über Σ_k √ε_k, beides beschriftet.
* Allgemeine Topologien: Kontraktionspfade mit cotengra, größter Zwischen-Tensor unter dem Budget.
* Benchmarks: 1D/2D-QAOA (p = 1–4), Trotter-Kicked-Ising, QFT auf Produktzuständen. Kein GHZ.

### E-OOC: Monster-Modus (nur bei großem RAM sinnvoll)
* Wird vom Router nur angeboten, wenn das Budget für N Qubits mit Kompression reicht und für unkomprimiert nicht.
* Zustand im RAM, Linux: Hugepages und möglichst vollständig per `hipHostRegister` / `cudaHostRegister` gepinnt (Phase 0 klärt Grenzen; Fallback: gepinnte Staging-Puffer).
* L lokale Qubits pro Chunk (Startwert 28–29, per Messung), G = N − L globale.
* **Scheduler:** Alle Gatter auf lokalen Qubits in **einem** Chunk-Aufenthalt. Gatter auf globalen Qubits erzwingen ein Remapping (ein voller Durchlauf). Remappings minimieren (Prinzip Häner & Steiger 2017).
* Pipeline: H2D, Compute, D2H mit mindestens drei Puffern. Ohne GPU läuft derselbe Scheduler auf der CPU.
* Kompression: Block-Floating-Point, 64 Amplituden pro Block, gemeinsamer Exponent, Mantisse 16 / 12 / 10 Bit. Im Rechenpuffer complex64, Rekompression erst beim Zurückschreiben.
* Fehlerschranke: exakten Quantisierungsfehler ‖δ_k‖ pro Durchlauf messen, ‖ψ − ψ̃‖ ≤ Σ_k ‖δ_k‖ ausgeben.
* Physikalische Grenzen bei 128 GB: 34 Qubits (16 Bit), 35 Qubits (12 Bit, ca. 96 GiB). 36 nur mit `--allow-disk`.
* **Schrödinger-Feynman (40+ Qubits):** liefert Amplituden ausgewählter Bitstrings bzw. Samples. Kosten 2^k Pfade bei k geschnittenen Zwei-Qubit-Gattern. Gegen cotengra prüfen.

### E-CLF: Clifford via Stim
* Reine Clifford-Schaltkreise gehen an Stim. Eigene Tableau-Engine nur, wenn sie Stim schlägt.

### E-LM: Low-Magic (Clifford + wenige Nicht-Clifford-Gatter)
* Baseline: Qiskit Aer `extended_stabilizer` (nur als Vergleich in Tests).
* Eigene Engine "Clifford-Frame-Sparse":
  * |ψ⟩ = C|φ⟩, C Clifford (Tableau), φ dünnbesetzt (Robin-Hood-Hashmap). Keine Walsh-Flags, Hadamard steckt bereits in C.
  * Clifford-Gatter: nur C aktualisieren.
  * Rotation exp(−iθ Z_q / 2): P = C† Z_q C. Ohne X-Anteil wirkt P diagonal, |S| bleibt. Mit X-Anteil verdoppelt sich |S| höchstens.
  * Schranke |S| ≤ 2^r, r = GF(2)-Rang der X-Anteile aller bisherigen P. r und |S| reporten.
  * Refocus-Heuristik ist die Forschungsfrage. Erfolg = kleineres |S| bei gleicher Fidelity als ohne Refocus und als die Aer-Baseline.
  * Pruning mit Schranke ‖ψ − ψ̃‖ ≤ Σ_k ‖δ_k‖.
  * Messen/Samplen sequenziell per Projektor (I ± P)/2 auf S.
* ZX / PyZX-T-Count-Reduktion nur für diese Route, jede Umschreibung auf Äquivalenz geprüft.

### X-NQS (optional, zuletzt)
* Für |ψ⟩ = C|φ_NN⟩ ist eine Amplitude eine Summe über bis zu 2^k Terme. Bitstring-Sampling per Metropolis geht so nicht. Machbar: Pauli-Erwartungswerte per Monte Carlo.
* Hypothese: "Auf Clifford + k Rotationen mit 20–30 Qubits erreicht CD-NQS bei gleichem Budget kleinere Fehler in Pauli-Erwartungswerten als E-PP und E-LM."
* Abbruchkriterium: kein Vorteil nach festgelegtem Budget → dokumentieren, beenden.

---

## 6. Verifikationsstrategie

1. **Exakte Oracles:** Qiskit Aer Statevector complex128 (Routine bis 28 Qubits), Stim für Clifford bei beliebigem N, quimb für Tensornetze.
2. **Spiegel-Schaltkreise (U, dann U†):** Rückkehrwahrscheinlichkeit zu |0…0⟩ muss 1 sein. Prüft Präzision bei beliebigem N, erkennt aber keine konsistent falschen Gatterdefinitionen, daher immer mit Punkt 1 kombinieren.
3. **Bekannte Ergebnisse:** Hidden Shift, Bernstein-Vazirani, QFT auf Basiszuständen, GHZ-Paritäten.
4. **Kreuzvalidierung:** E-OOC vs. cotengra, E-PP vs. E-MPS, E-LM vs. Aer.
5. **Zufällige Eingangszustände**, nicht nur |0…0⟩.
6. **Plattform-Parität:** Dieselbe Testbibliothek auf x86-64 (mit und ohne AVX2) unter Linux und Windows. Später ARM64 und macOS. Ergebnisse müssen innerhalb der Toleranz übereinstimmen.
7. **Low-Memory-Tests:** Tests in Containern mit 2 / 4 / 8 GB Limit. Erwartet: Probe erkennt das Limit, Preflight lehnt zu große Läufe sauber ab, nichts wird vom OOM-Killer beendet.
8. **Integrität bei Langläufen:** Norm pro Durchlauf, Checksumme pro Chunk, Abbruch bei Abweichung.

---

## 7. Phasenplan und Release-Zug

Strikt sequenziell. Eine Phase gilt erst als abgeschlossen, wenn ihre Abnahmekriterien mit Rohdaten belegt sind. Jede Phase mit Release-Tag muss zusätzlich das **Release-Gate** (Abschnitt 8) bestehen.

### Phase 0: Messen & Baselines
* ROCm auf CachyOS verifizieren.
* Messen auf dem Monster (Pi 5 später): Speicherbandbreite (STREAM), Kernel-Durchsatz; auf dem Monster zusätzlich H2D/D2H/bidirektional, maximal pinnbare Größe, SVD-Zeiten CPU vs. GPU, Effekt von CCD-Pinning.
* Referenzwerkzeuge auf der Testbibliothek laufen lassen: Stim, Qiskit Aer (statevector, matrix_product_state, extended_stabilizer), quimb + cotengra, PyZX, PauliPropagation.jl bzw. `pauli-prop`.
* **Abnahme:** `HARDWARE_BASELINE.md` und `benchmarks/raw/baseline_*.json`, alles per Skript reproduzierbar.

### Phase 1: Fundament
* Repo-Gerüst, Lizenz, scikit-build-core, nanobind, Highway, hwloc.
* CI: Build und Tests auf Linux und Windows auf x86-64. Wheels per cibuildwheel.
* QASM-Import über bestehende Parser, HQ-IR, Testbibliothek mit Generatoren (Clifford-Zufall, Hidden Shift, QAOA 1D/2D, Kicked Ising, QFT auf Produktzuständen, Random Circuits, jeweils mit Spiegelvariante), Oracle-Harness.
* **Hardware-Probe, Budgets, Preflight, `qgurke doctor`** (Abschnitt 2).
* **Abnahme:** Roundtrip QASM → IR → Aer identisch für alle Generatoren; `qgurke doctor` liefert auf allen CI-Plattformen und in den Low-Memory-Containern plausible Werte; Preflight lehnt einen absichtlich zu großen Lauf im 2-GB-Container sauber ab.

### Phase 2: E-SV (CPU) + Stim → **Release v0.1 "Gurke"**
* Portabler CPU-Statevector, Stim-Anbindung, einfacher Router (Clifford → Stim, sonst E-SV), CLI `run` und `demo` (Bell, GHZ, Grover, QFT, Teleportation).
* **Abnahme:** Fidelity gegen Aer complex128 ≥ 1 − 10⁻⁶ bis 28 Qubits (bzw. bis zum Budget) auf allen Plattformen; Durchsatz gegen Aer-CPU auf derselben Maschine dokumentiert. Der Pi-Budgettest folgt mit ARM64.

### Phase 3: GPU in-core → **v0.2**
* HIP-Kernels für ROCm und CUDA, automatische Erkennung, Fallback auf CPU, Qiskit-Backend.
* **Abnahme:** gleiche Fidelity-Kriterien auf GPU; GPU-Pfad nur aktiv, wenn er laut Messung schneller ist; ROCm-Tests auf dem Monster, CUDA-Tests auf mindestens einem NVIDIA-System (eigenes oder Community-Tester).

### Phase 4: E-PP → **v0.3**
* **Abnahme:** ohne Trunkierung identisch mit E-SV bis 20 Qubits; mit Trunkierung konvergent gegen E-SV bis 30 Qubits; schneller als PauliPropagation.jl / `pauli-prop` bei gleicher Trunkierung; 127-Qubit-Kicked-Ising reproduziert publizierte Werte innerhalb deren Genauigkeit; Termbudget wird auf der Gurke korrekt begrenzt.

### Phase 5: E-MPS / Tensornetz → **v0.4**
* **Abnahme:** F ≥ 0,9999 gegen E-SV bei 24–28 Qubits mit Schranke; 100+ Qubits auf QAOA / Kicked Ising mit Konvergenz in χ; Vergleich mit quimb und Aer-MPS; χ_max folgt dem Budget.

### Phase 6: E-OOC (Monster-Modus) → **v0.5**
* **Abnahme:** 34 Qubits (16-Bit-BFP) und 35 Qubits (12-Bit-BFP) auf Spiegel-Schaltkreisen mit Fehlerschranke; 33-Qubit-Lauf komprimiert vs. unkomprimiert innerhalb der Schranke; Durchläufe, Zeit pro Durchlauf, PCIe-Auslastung reportet; CPU-vs-GPU-Entscheidung in `DECISIONS.md`; Schrödinger-Feynman 40+ Qubits gegen cotengra; auf kleinen Maschinen bietet der Router den Modus nicht an.

### Phase 7: E-LM → **v0.6**
* Clifford-Frame-Sparse, Aer-Vergleich, ZX nur hier.
* **Abnahme:** exakt gegen E-SV bis 28 Qubits; |S| vs. 2^r reportet; Vergleich mit Aer bei 40–60 Qubits und 20–60 T-Gattern.

### Phase 8: Router, Benchmarks, Doku → **v1.0**
* Router-Reihenfolge:
  1. Reines Clifford → E-CLF
  2. Nur Erwartungswerte, kleine Winkel → E-PP
  3. Dicht passt ins VRAM-Budget → E-SV (GPU), passt ins RAM-Budget → E-SV (CPU)
  4. Passt komprimiert ins RAM-Budget → E-OOC
  5. Kleine Kontraktionsbreite laut cotengra → E-MPS / TN
  6. Wenige Nicht-Clifford-Gatter → E-LM
  7. Sonst Schrödinger-Feynman-Amplituden oder begründete Ablehnung mit Alternativen (Preflight)
* Kostenmodelle mit Probe- und Laufzeitdaten kalibrieren.
* Benchmark-Report pro Klasse und Hardwareklasse: größtes (N, Tiefe) bei Zielgenauigkeit, Laufzeit, Ergebnis-Typ, Fehlerschranke, Peak-RAM/VRAM, Vergleich mit der besten Baseline.
* Doku: Installation, Quickstart, "Was geht auf meiner Hardware?", Engine-Übersicht, ehrliche Grenzen.

### Phase 9 (optional)
* 36 Qubits mit `--allow-disk` (NVMe).
* X-NQS-Spike.
* Weitere GPU-Backends (Metal, Vulkan), nur bei echter Nachfrage.

---

## 8. Release-Gate und Open-Source-Betrieb

### Release-Gate (für jeden Tag)
* CI grün auf allen Plattformen der Matrix.
* Low-Memory-Tests grün (2 / 4 / 8 GB).
* Ab ARM-Freigabe zusätzlich Pi 5 manuell getestet.
* GPU-Tests lokal auf dem Monster grün (Skript `scripts/gpu_selftest.sh`).
* README-Tabelle "Was geht auf meiner Hardware?" stimmt mit aktuellen Messungen überein.
* CHANGELOG aktualisiert, Version nach SemVer.

### CI und Sicherheit
* GitHub-gehostete Runner für CPU-Tests und Wheels.
* GPU-Tests **nicht** über einen Self-hosted Runner, der auf Pull Requests aus Forks reagiert. Bei öffentlichen Repos kann fremder Code sonst auf deinem Rechner laufen. GPU-Tests lokal per Skript vor jedem Release oder per manuell ausgelöstem Workflow, der nur Maintainer-Commits baut.
* Parser-Limits für QASM-Eingaben (Qubits, Gatter, Dateigröße), damit eine bösartige Datei nicht den Speicher sprengt. Preflight greift vor jeder Allokation.

### Distribution
* PyPI: CPU-Wheels für Linux und Windows (x86-64). Später Linux aarch64 und macOS arm64.
* GPU: Build aus dem Quellcode mit CMake-Flags (`-DQG_ROCM=ON`, `-DQG_CUDA=ON`) plus fertige Docker-Images für ROCm und CUDA. Eigene GPU-Wheels erst, wenn sich der Aufwand lohnt.
* Lokaler Turbo-Build für die eigene Maschine: `-DQG_NATIVE=ON` (`-march=native`), nie für Releases.

### Lizenz und Community
* Apache-2.0 (passt zu Stim, Qiskit und PyZX; Lizenzen aller Abhängigkeiten vor dem ersten Release prüfen).
* Keine Telemetrie. Stattdessen Issue-Vorlage "Hardware-Report" mit `qgurke doctor --json` und `qgurke bench --quick`, um die Kostenmodelle mit echter Community-Hardware zu kalibrieren.
* CONTRIBUTING mit Code-Stil, Test-Pflicht und dem Hinweis, dass Toleranzen nur mit Begründung geändert werden.

---

## 9. Arbeitsregeln für den Agenten

1. **Eine Phase pro Session.** Start: `STATUS.md` und `DECISIONS.md` lesen. Ende: beide aktualisieren.
2. **Toleranzen in `tests/thresholds.toml`.** Lockern nur mit Eintrag in `DECISIONS.md` (was, warum, welcher Messwert).
3. **Kein skip/xfail ohne Eintrag.** Roter Test heißt: stoppen und berichten.
4. **Keine Zahl ohne Rohdaten.** `benchmarks/raw/*.json` mit Git-Hash, Datum, Plattform, Kernel, ROCm-/CUDA-Version, BIOS-/Takt-Einstellungen. Reports nur aus diesen JSONs generieren. Mock-ups (wie in 2.5) sind als solche gekennzeichnet und landen nie in Reports.
5. **Physikalisch unerreichbares Ziel** → dokumentieren und korrigieren, nicht schönrechnen.
6. **Portabilität zuerst.** Keine plattformspezifische Optimierung ohne Fallback und ohne grünen Test auf allen Plattformen.
7. **Kleine Commits**, jede Engine hinter einem gemeinsamen Interface mit eigener Testsuite.
8. **ROCm-/CUDA-Bug:** minimalen Reproducer, Eintrag in `DECISIONS.md`, CPU-Pfad weiter nutzen.

---

## 10. Realistische Zielwerte (Monster; Gurke siehe Tabelle in 2.2)

| Klasse | Monster (128 GB) | Gurke (Pi 5, 8 GB) | Ergebnis-Typ | Engine |
|---|---|---|---|---|
| Reines Clifford | 10.000+ Qubits | 1.000+ Qubits | Messungen / Samples | Stim |
| Dicht, FP32 | 30 (GPU), 33 (RAM) | 29 | voller Zustand | E-SV |
| Dicht, FP64 | 32 | 28 | voller Zustand | E-SV |
| Dicht, komprimiert | 34, knapp 35 | nicht angeboten | Zustand + Schranke | E-OOC |
| Moderate Tiefe, große N | 40–50, tiefenabhängig | deutlich weniger | Amplituden / Samples | Schrödinger-Feynman |
| Niedrige Verschränkung | 100–1000+ | 100+ bei kleinerem χ | MPS + Schranke | E-MPS |
| Wenige Nicht-Clifford | Grenze ist T-Anzahl (Literatur: ~60 T) | weniger T | Amplituden / Samples | E-LM |
| Erwartungswerte, kleine Winkel | 100+ Qubits | 100+, gröbere Trunkierung | Erwartungswerte | E-PP |
| Tiefe Random Circuits | 33–35 | 29 | voller Zustand | E-SV / E-OOC |

Die Werte für die Gurke sind Erwartungen, keine Messungen. Phase 0 und die Release-Gates ersetzen sie durch echte Zahlen.

---

## 11. Gestrichen oder verschoben (gilt seit v2)

* Globaler ZX-Pass vor jedem Tier
* FP16/BF16 für Zustandsamplituden
* Walsh-Flags in der Sparse-Engine
* Bitstring-Sampling aus C·φ_NN
* Eigene Tableau-Engine statt Stim
* Vollständiger eigener OpenQASM-3.0-Parser
* Selbstgeschriebene complex64-Ground-Truth
* GHZ als Leistungsbenchmark, "Max Qubits" als Schlagzeile
* Vulkan-Backend (verschoben auf Phase 9: iGPUs bringen keine zusätzlichen Qubits, dGPU-Nutzer haben ROCm oder CUDA)
* `-march=znver3` in Release-Builds
