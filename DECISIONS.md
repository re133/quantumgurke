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

## D-008 · Aer MPS: eigene Toleranzklasse, `mps_lapack=True` stürzt ab (2026-12-08)
**Was:** Aer `matrix_product_state` (Standard-SVD von Aer) erreicht gegenüber Aer statevector bei 12 Qubits
eine Infidelity von ~5e-15. Einzelne Amplituden weichen aber um bis zu **4.9e-9** ab (Kicked Ising, QFT).
Die Optionen `chop_threshold=0` und `matrix_product_state_truncation_threshold=1e-30` ändern daran nichts.
Für Aer MPS gilt deshalb max |Δψ| ≤ 1e-7 (statt 1e-10), die Infidelity-Schranke bleibt bei 1e-12.
**Werkzeugfehler:** `mps_lapack=True` (LAPACK-SVD) bricht mit SIGSEGV (Exit 139) ab, sobald die Bonddimension
wächst. Reproduzierbar mit Kicked Ising n = 12 und 5 Schritten. Bei n = 12 mit 1–4 Schritten und n ≤ 10 mit
5 Schritten läuft es durch. Reproducer: `scripts/phase0/repro/aer_mps_lapack_segfault.py`. Aer MPS wird nur in
der Standardeinstellung genutzt.
**Folge für Phase 5:** Aer MPS ist Vergleichswerkzeug, kein exaktes Oracle. Exakt bleiben Aer statevector
und quimb (dicht oder vollständige Kontraktion).

## D-009 · Aer extended_stabilizer: Sampling-Methode (2026-12-08)
**Was:** Der Standard-Sampler (`resampled_metropolis`) liefert beim Hidden Shift mit 20 und 40 Qubits fast
nur zufällige Bitstrings, obwohl der Statevector die bekannte Antwort mit p = 1 bestätigt. Die Aer-Doku nennt
genau diese Grenze: Schaltkreise mit vielen Ausgängen der Wahrscheinlichkeit 0. `norm_estimation` liefert
10/10 korrekt, ist aber sehr langsam: 39 s für 10 Shots bei n = 8 (28 T) und 942 s für 10 Shots bei n = 20
(14 T), Vorab-Messung vom 2026-12-08. Die belastbaren Zahlen stehen in `refs_baseline`.
**Entscheidung:** Korrektheitsprüfungen laufen mit `norm_estimation`. Die Baseline enthält beide Methoden,
klar beschriftet.
**Folge für Phase 7:** Der geplante Aer-Vergleich bei 40–60 Qubits und 20–60 T ist mit `norm_estimation`
wahrscheinlich nicht in vertretbarer Zeit machbar. In Phase 7 Vergleichsgrößen wählen, die Aer schnell
liefert (z. B. Wahrscheinlichkeiten nicht-degenerierter Ausgaben), oder den Vergleich auf kleinere N begrenzen.

## D-010 · Aer statevector-Baselines ohne Lichtkegel-Trunkierung (2026-12-08)
**Was:** Aer entfernt standardmäßig Qubits außerhalb des Lichtkegels der gespeicherten Observable
(`enable_truncation=True`). Im ersten Lauf "simulierte" Aer 30 Qubits in 0,3 ms (required_memory_mb = 1).
Durchsatz-Baselines laufen deshalb mit `enable_truncation=False`.
**Folge für den Router (Phase 8):** Lichtkegel-Trunkierung ist ein billiger, wirksamer Vorpass für
Erwartungswerte. Aer macht das bereits, QuantumGurke sollte es auch tun.

## D-011 · Bandbreite: Zählweise und unabhängige Gegenprobe (2026-12-08)
**Was:** `/usr/bin/stream` ist auf CachyOS ImageMagick, nicht McCalpins STREAM. Das wird erkannt und
übersprungen. Als unabhängige Gegenprobe dient `numpy.copyto` (memcpy mit Non-Temporal-Stores) mit
**42,0 GB/s** auf einem Kern, gegenüber **26,6 GB/s** für die mem_bw-Kopie auf einem Kern, die STREAM-üblich
ohne Write-Allocate gezählt wird. Mit Write-Allocate (×1,5) sind das ~40 GB/s echter Bus-Traffic. Beide
Messungen sind also konsistent.
**Folgerungen (Messwerte in `cpu_membw`, `cpu_placement`, `cpu_svkernel`):**
* Ein Gatter-Durchlauf (in-place RMW) erreicht mit allen 32 Threads ~34,5 GB/s. Mit 1–8 Threads, über beide
  L3-Domänen verteilt, sind es ~38–40 GB/s: Mehr Threads machen bandbreitengebundene Durchläufe hier
  *langsamer*.
* Der 1-Qubit-Kernel liegt in jedem Build (SSE4.2 wie AVX2) bei der RMW-Bandbreite. Die SIMD-Stufe ist für
  einzelne Gatter irrelevant und zählt nur für fusionierte (rechenintensive) Gatter.
* Out-of-place-Schreiben (Kompression in E-OOC, Kopien) sollte Non-Temporal-Stores nutzen, sonst kostet
  Write-Allocate ein Drittel der Bandbreite.

## D-012 · Messbefunde Monster und ihre Folgen für spätere Phasen (2026-12-08)
Alle Zahlen stammen aus `HARDWARE_BASELINE.md` bzw. den dort gelisteten Roh-JSONs. Die Punkte sind *vorläufige*
Richtungsentscheidungen. Die endgültige Entscheidung fällt in der jeweiligen Phase mit den echten Kernels.

1. **Threads für Durchläufe (E-SV CPU, Phase 2):** In-place-RMW erreicht 42,5 GB/s mit 2 Threads (einer pro
   L3-Domäne) und 34,5 GB/s mit 32 Threads. Die Probe soll die Threadzahl für bandbreitengebundene Durchläufe
   messen statt pauschal alle Threads zu nehmen, mit einem Thread pro Kern über die L3-Domänen verteilt.
   Fusionierte Gatter brauchen dagegen mehr Threads: dicht 4q mit 8 Threads 15,9 GB/s, mit 32 Threads 27–29 GB/s.
2. **Fusionsgrad CPU:** Die naiven dichten k-Qubit-Kernels halten bei f32 bis k = 4 auf niedrigen Ziel-Qubits
   ≈ 30 GB/s und fallen bei k = 5 auf 20–24 GB/s. Startwert Fusionsgrad 4, mit den Highway-Kernels in Phase 2
   neu messen. Der v3-Build (AVX2) ist beim generischen f32-Kernel für k = 1–2 reproduzierbar *langsamer* als
   SSE4.2 (23–27 statt 32 GB/s, in zwei Läufen gesehen). Das ist ein Codegen-Effekt, auf den man in Phase 2
   achten muss.
3. **GPU in-core (Phase 3):** 1-Qubit-Durchläufe laufen im VRAM mit ≈ 590 GB/s effektiv, ~17× die
   CPU-RAM-Rate, auch in **FP64**: Bandbreitengebunden schadet die FP64-Rate von 1:19 (dgemm 0,65 gegen sgemm
   12,2 TFLOP/s) nicht. Masterplan 1.3 ("FP64 nur auf der CPU") ist für einfache Durchläufe zu streng und gilt
   nur für rechenintensive (fusionierte) Gatter. FP64 bei k = 3 liegt bei 194 GB/s, bei k = 4 bei 27–42 GB/s.
   Korrekturkandidat für den Masterplan, Entscheidung in Phase 3. Der naive dichte GPU-Kernel bricht schon in
   FP32 bei k ≥ 4 ein (100–140 GB/s, Registerdruck). Phase 3 braucht gekachelte Fusions-Kernels.
4. **E-OOC (Phase 6):** PCIe liefert 28,4 GB/s pro Richtung und 39,5 GB/s bidirektional (B550 = PCIe 4.0;
   gepinnter und normaler Host-Speicher gleich schnell). *Abgeleitet:* Ein Durchlauf über 64 GiB komprimierten
   Zustand braucht über die GPU ≥ 2 × 64 GiB / 39,5 GB/s ≈ 3,5 s, auf der CPU in-place
   ≥ 2 × 64 GiB / 34,5–42,5 GB/s ≈ 3,2–4,0 s. Beides ist durch den RAM begrenzt, die GPU bringt pro Durchlauf
   keinen Bandbreitengewinn. Sie lohnt nur, wenn auf der CPU die Rechenarbeit (Dekompression, Fusion)
   limitiert. Vorläufig ist der CPU-Pfad primär, die Entscheidung fällt per Messung in Phase 6.
5. **Pinning (Phase 6):** `hipHostRegister` und `hipHostMalloc` funktionieren bis zur getesteten Obergrenze
   von 96 GiB. Register kostet ~9 ms/GiB, HostMalloc ~0,12 s/GiB. Weder `ttm.pages_limit` (62,9 GiB) noch
   RLIMIT_MEMLOCK (8 MiB) begrenzen das. Der gesamte E-OOC-Zustand (35 Qubits bei 12 Bit ≈ 96 GiB) lässt sich
   also pinnen, Staging-Puffer sind auf dieser Maschine nicht nötig. Für andere Systeme bleibt der Fallback im
   Plan.
6. **SVD für E-MPS (Phase 5):** Die CPU gewinnt bei allen Größen ≤ 2048. MKL `gesdd` ist am schnellsten,
   OpenBLAS aus den pip-Wheels braucht mit `gesdd` das 1,1–2,3-Fache. Mit OpenBLAS ist `gesvd` ab n = 1024
   katastrophal langsam (n = 2048 c64: 43,6 s gegen 1,28 s mit `gesdd`). rocSOLVER ist bei allen Größen
   langsamer als MKL und in complex64 ungenauer (rel. Rekonstruktionsfehler 5e-5 bis 1,2e-4 gegen ~2e-6 auf der
   CPU). System-Referenz-LAPACK ist 10–20× langsamer als MKL. **Vorläufig:** SVD auf der CPU mit `gesdd`, nie
   gegen Referenz-LAPACK linken. Die GPU kommt nur in Frage, wenn Phase 5 bei größeren n etwas anderes zeigt.
7. **Vergleichswerte für Phase 2:** Aer statevector braucht für Random-Brickwork mit 30 Qubits und Tiefe 10
   (445 Gatter, Fusion an) 59,3 s (single) bzw. 82,9 s (double), alle 32 Threads.

## D-013 · Stim hat keine Linux-aarch64-Wheels: Korrekturkandidat für den Masterplan (2026-12-08)
**Befund:** Stim 1.16.0 auf PyPI liefert Wheels für Linux x86-64, macOS arm64 und Windows, aber **keine für
Linux aarch64** (geprüft über die PyPI-Dateiliste und `uv pip install --only-binary :all:` für Python 3.11–3.13).
Auf dem Raspberry Pi (und auf ARM-Servern) baut `pip install stim` aus dem Quellcode. Das braucht einen
C++-Compiler und dauert lange. pauli-prop hat dagegen ein manylinux-aarch64-Wheel.
**Widerspruch zum Plan:** Masterplan 4 führt Stim als Pflichtabhängigkeit "leicht, Wheels für alle
Plattformen". Für `pip install quantumgurke` auf dem Pi stimmt das nicht.
**Vorschlag (Entscheidung in Phase 1):** Stim zum Extra machen (`quantumgurke[clifford]`), solange es kein
aarch64-Wheel gibt. Der Router weicht ohne Stim für Clifford-Schaltkreise auf E-SV/E-LM aus bzw. lehnt mit
Hinweis ab. Alternativ selbst aarch64-Wheels von Stim bauen und hosten, was mehr Aufwand ist.
**Phase 0:** Die Kreuzvalidierung überspringt fehlende optionale Werkzeuge (quimb, Stim, PyZX, pauli-prop)
sichtbar (`skipped_tools`), statt abzubrechen. Der Pi-Lauf versucht den Stim-Build aus dem Quellcode.

## D-014 · Korrekturen zu D-012 und D-013 (2026-12-08)
* **D-012 Nr. 3:** "Registerdruck" als Ursache für den Einbruch des naiven dichten GPU-Kernels bei k ≥ 4 ist
  eine **Hypothese**, nicht gemessen. Auch passt k = 5 (140 GB/s) nicht dazu, dass es schneller ist als k = 4
  (100–111 GB/s). In Phase 3 mit Profiler (Register-/Scratch-Nutzung) klären.
* **D-012 Nr. 5:** "Staging-Puffer sind nicht nötig" war zu stark. Gemessen ist: `hipHostRegister` und
  `hipHostMalloc` gelingen bis 96 GiB, und DMA aus der letzten GiB läuft mit voller PCIe-Rate. **Nicht belegt**
  ist, dass die Seiten festgehalten werden. Während der Registrierung bleiben `VmPin` = 0 und `Unevictable`
  unverändert (`gpu_pin` → `while_pinned_kb`), bei beiden Modi. Vermutlich nutzt ROCm für userptr
  MMU-Notifier (HMM) statt klassischem Pinning, und `hipHostMalloc` liegt als Treiber-Speicher (TTM) außerhalb
  dieser Zähler. Folge für Phase 6: Verhalten unter Speicherdruck messen. Der Monster hat 125 GiB Swap, und
  Masterplan 2.4/3.8 verbietet Swap für den Zustand. Bis dahin bleibt der Staging-Fallback des Plans im Plan.
* **D-013:** Die Windows-Wheels sind belegt (`win_amd64` für cp310–cp314, dazu macOS x86-64). Es fehlt nur
  Linux aarch64.
* **Kreuzvalidierung, bekannte Antworten:** Der Test prüft jetzt neben argmax auch P(erwarteter Bitstring)
  ≥ 1 − 1e-10 (Spiegel: Rückkehrwahrscheinlichkeit 1), und ein roter Gesamtstatus beendet das Skript mit
  Fehlercode (Masterplan 9.3).

## D-015 · Maßgeblicher Datensatz: Ende-zu-Ende-Lauf @ 3df0335 (2026-12-08)
**Was:** `scripts/phase0/run_phase0.sh --with-pin` lief aus einem frischen `git clone` vollständig durch:
venv-Aufbau, Build von Grund auf, alle Suiten, Report, Exit 0. Alle 12 Roh-JSONs stammen von Commit `3df0335`
ohne lokale Änderungen. `HARDWARE_BASELINE.md` ist byte-gleich mit dem Report, den dieser Lauf erzeugt hat.
Die früheren Einzelläufe liegen in `benchmarks/raw/superseded/`.
**Reproduzierbarkeit:** Die in D-011/D-012 zitierten Zahlen stammen aus den Einzelläufen. Der Ende-zu-Ende-Lauf
bestätigt sie auf 0–4 %. CPU-Bandbreite ~3 % höher: RMW mit 32 Threads 35,6 statt 34,5 GB/s, mit 2 Threads
43,7 statt 42,5 GB/s. numpy-Kopie 42,2 statt 42,0 GB/s. GPU-Werte, gemm, rocSOLVER und Aer-Laufzeiten
liegen innerhalb ±2 %. scipy-`gesvd` bei n = 2048 c64 braucht 36,9 statt 43,6 s. Der v3-Build ist beim
generischen f32-Kernel für k = 1–2 erneut langsamer als SSE4.2 (30,8/26,3 gegen 33,7 GB/s). Alle qualitativen
Schlüsse bleiben unverändert.

## D-016 · Übernahme und Prüfung der Baseline (2026-12-14)
**Entscheidung:** D-015 bleibt der maßgebliche Datensatz. Der Pi 5 ist derzeit nicht verfügbar.
Die Abnahme von Phase 0 und damit der Start von Phase 1 warten auf die Messung am Gerät.

**Prüfung:** Auf dem Monster wurde `refs_crosscheck` mit der vorhandenen Python-Umgebung separat
wiederholt (`all_pass = true`, `skipped_tools = []`). Die Ausgabe lag in einem temporären Verzeichnis,
weil `make_report.py` pro Suite jeweils die neueste Datei auswählt und sonst diesen Einzeltest mit dem
vollständigen Lauf von D-015 vermischen würde. Die eingecheckten Rohdaten blieben unverändert.

## D-017 · x86-64 hat Vorrang (2026-12-14)
Auf Wunsch des Projektinhabers folgt ARM64 später. Das ersetzt die Sperre aus D-016. D-015 erfüllt
die Phase-0-Abnahme für x86-64. Phase 1 beginnt mit Linux und Windows auf x86-64, einschließlich
Tests mit wenig RAM. Pi-Messung, ARM-CI, macOS auf Apple Silicon und ARM-Wheels bleiben ausstehend.
Die fehlenden BIOS-Details bleiben als unbekannt ausgewiesen. Stim bleibt für x86-64 wie geplant
Pflichtabhängigkeit. D-013 wird vor der ARM-Portierung erneut geprüft.

## D-018 · Speicherbudgets und Kalibrierung (2026-12-14)
Für die Reserve zählt die kleinere Kapazität aus physischem RAM und cgroup-Limits. Für den
verfügbaren Speicher zählt zusätzlich die kleinste Restkapazität aller sichtbaren Elterngruppen.
Andernfalls könnte die Reserve des Hosts größer als der komplette Container sein. Die Schätzung
für dichte Zustände zählt den Vektor. Zusätzliche Arbeitspuffer sind beim Bau der Engine einzurechnen.
Die Zeit pro Durchlauf basiert auf dem gemessenen CPU-Durchsatz eines einzelnen Threads für ein
Hadamard-Gatter auf Qubit 0. Die Threadwahl für Phase 2 bleibt offen (D-012).
Die Angaben für spätere Engines dienen der Planung. MPS nimmt 16 N χ² Byte plus 256 χ² Byte
Arbeitsbereich an, Pauli-Propagation 80 Byte pro Term einschließlich Tabellenreserve bis
127 Qubits und die Frame-Tabelle 96 Byte pro Eintrag. Diese Annahmen vor Nutzung für eine
Laufentscheidung an den jeweiligen Implementierungen messen. Das GPU-Budget hält vorläufig
1 GiB VRAM frei. Die GPU-Probe läuft isoliert und zählt die Operationen ihres eigenen Rechenkernels.

## D-019 · Schnittstellen und Portabilität (2026-12-14)
Die HQ-IR speichert gebundene unitäre Gatter, Indizes und globale Phase. Die vorhandenen Generatoren
bleiben die Referenz für Phase 0. Die Phase-1-Tests ergänzen für jede Basisschaltung eine Spiegelung
und vergleichen beide QASM-Versionen über Aer complex128. Die QASM-3-Ausgabe von Qiskit definiert
CCZ und RZZ als Makros. Nur die bekannten Zerlegungen sind zugelassen.
Der C++20-Build verwendet nanobind mit Stable ABI ab CPython 3.12. Sind hwloc oder Highway beim
Build nicht verfügbar, liefern psutil und NumPy die Grunddaten. Die GPU-Prüfprogramme sind optionale
Quellbuilds. Die Speicherprüfung reserviert keinen Zustand. Allokation und Berühren aller Seiten
gehören unmittelbar vor die spätere Simulation in Phase 2.

## D-020 · Phase 1 accepted on x86-64 (2026-12-14)
The [first GitHub Actions run](https://github.com/re133/quantumgurke/actions/runs/49386024304)
passed on Linux and Windows with Python 3.11, 3.12 and 3.14. The 2, 4 and 8 GiB container checks
and both wheel jobs passed. Together with the local ROCm and Linux checks, this meets the
Phase 1 criteria under D-017. The next phase is the CPU statevector engine and Stim integration.

The repository is public at [re133/quantumgurke](https://github.com/re133/quantumgurke).
Use English for repository content, CLI messages and contributions. Preserve measurement
records in their original form.
