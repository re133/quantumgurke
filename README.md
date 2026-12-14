# QuantumGurke

QuantumGurke prüft Hardware und Speicherbedarf für Quantenschaltungen. Der Entwicklungsstand
`0.1.0.dev0` enthält den Hardwarecheck, die Vorabprüfung für dichte CPU-Zustände und den
Schaltungsimport. Die erste eigene Simulationsengine folgt in Phase 2.

## Installation aus dem Repository

Für x86-64 werden Python ab 3.11, CMake ab 3.24 und ein C++20-Compiler benötigt.
Unter Linux verwendet der Build vorhandene Highway- und hwloc-Bibliotheken für SIMD-Erkennung
und Topologie. Ohne diese Bibliotheken übernehmen NumPy und psutil die Grunddaten.
Cache-Domänen und Kerntypen können dann fehlen.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[qiskit,oracle]"
qgurke doctor
qgurke doctor --json
qgurke preflight 26 --max-memory 1GiB --passes 120
python -m pytest -q
```

Unter Windows in PowerShell mit `py -m venv .venv` und `.venv\Scripts\Activate.ps1` beginnen.
Für die vorhandene uv-Umgebung genügt `uv pip install -e ".[qiskit,oracle]"`.
Ohne Extras reicht `python -m pip install .` für die CLI. Der QASM-Import braucht das Extra
`qiskit`. Das Extra `oracle` bringt Aer und pytest für die Referenztests mit.

## Was passt in den Speicher?

`qgurke doctor` liest den freien Speicher bei jedem Aufruf neu. Die CPU-Kalibrierung läuft auf
einem Thread und wird unter `~/.cache/quantumgurke/hardware.json` oder im XDG-Cache gespeichert.
Mit `--refresh` wird neu gemessen. `--scratch PFAD` wählt das Verzeichnis für die Platzabfrage.

`qgurke preflight N` prüft einen dichten CPU-Zustand mit 8 Byte je Amplitude
(`--precision complex128` für 16 Byte). Das Budget berücksichtigt den verfügbaren RAM,
verbleibende cgroup- und Prozesslimits sowie eine Reserve von mindestens 1 GiB bzw. 15 %
des effektiv zugänglichen Gesamtspeichers. Swap zählt nie mit. `--max-memory` setzt ein
explizites Budget innerhalb des freien Speichers. Eine verkleinerte Reserve erzeugt eine Warnung.

Mit `--passes` lässt sich die Zahl der erwarteten Zustandsdurchläufe angeben. Die Zeit basiert
auf einem einfachen Hadamard-Kernel. Bei mehr als zehn Minuten braucht ein Skript `--yes`.
Exitcode 2 signalisiert eine Ablehnung. Die Prüfung reserviert keinen Zustandsvektor.
Die Angaben für MPS, Pauli-Terme und Frames sind vorläufige Schätzungen (D-018).

## Schaltungsimport

```python
import quantumgurke as qg

bell = qg.loads_qasm('''OPENQASM 3.0;
include "stdgates.inc";
qubit[2] q;
h q[0];
cx q[0], q[1];
''')
print(bell.gates)
print(qg.preflight(bell.qubits, passes=len(bell.gates)))
print(bell.to_qiskit())
```

Der Import nutzt Qiskit für eine unitäre Teilmenge von OpenQASM 2 und 3. Qubit 0 ist das
niederwertigste Bit. Unterstützt sind einzeln indizierte Registerqubits, feste numerische Winkel
und die in `python/quantumgurke/ir.py` aufgeführten Standardgatter, soweit der jeweilige Parser
sie kennt. Barrieren entfallen. Messungen, klassische Steuerung, freie Parameter, Registeroperationen
und allgemeine benutzerdefinierte Gatter sind ausgeschlossen. Obergrenzen gelten für 2 MiB
Quelltext, 100 000 Qubits und 100 000 Gatter. Der Import ist für vertrauenswürdige Dateien gedacht.

## Optionale GPU-Prüfung

Bei einem Quellbuild aktivieren `-DQG_ROCM=ON` bzw. `-DQG_CUDA=ON` einen separaten
GPU-Prozess. Auf dem Entwicklungsrechner mit RX 9070 funktioniert folgender Build.

```bash
export ROCM_PATH=/opt/rocm
export PATH="$ROCM_PATH/bin:$PATH"
CMAKE_ARGS="-DQG_ROCM=ON -DCMAKE_HIP_ARCHITECTURES=gfx1201 -DCMAKE_PREFIX_PATH=$ROCM_PATH" uv pip install -e .
qgurke doctor --refresh
```

Die Probe validiert FP32- und FP64-Ergebnisse und fragt freien VRAM ab. Ihre Rechenrate bezieht
sich auf den kurzen Testkernel. Bei fehlendem oder fehlerhaftem Treiber bleibt die CPU verfügbar.
CUDA ist hier ungeprüft.

[Projektstand](STATUS.md) · [Entscheidungen](DECISIONS.md) · [Messdaten](HARDWARE_BASELINE.md) · [Mitwirken](CONTRIBUTING.md)
