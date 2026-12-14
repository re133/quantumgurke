# QuantumGurke

A 30-qubit statevector takes 8 GiB in single precision. Add one qubit and it takes 16 GiB.
`qgurke` checks how far your machine can go before you allocate the state.

```text
$ qgurke preflight 30 --max-memory 6GiB
Error: 30 qubits (complex64) need 8 GiB. Budget is 6 GiB. Try at most 29 qubits.
```

You can also import OpenQASM 2 and 3 circuits and pass them to Qiskit.
QuantumGurke's own simulator is still in development.

## Install from source

You'll need Python 3.11 or later and a C++20 compiler on x86-64 Linux or Windows.
The build uses CMake 3.24 or later. If available, Highway and hwloc provide SIMD
and CPU topology details. Without them, the hardware check uses NumPy and psutil.

```bash
git clone https://github.com/re133/quantumgurke.git
cd quantumgurke
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
qgurke doctor
```

On Windows, create the environment with `py -m venv .venv` and activate it in
PowerShell with `.venv\Scripts\Activate.ps1`.

## Check a memory budget

```bash
qgurke doctor --json
qgurke preflight 26 --precision complex128 --passes 120
```

The check uses 8 bytes per amplitude for `complex64` and 16 for `complex128`.
It accounts for available RAM, cgroup limits and process limits. By default, it
reserves 15% of effective RAM or 1 GiB, whichever is larger. Swap is excluded.
`--max-memory` overrides the budget up to the available memory. Reducing the
reserve prints a warning.

`--passes` estimates the time for a given number of full passes over the state
using a single-threaded Hadamard benchmark. For estimates over ten minutes,
scripts must pass `--yes`. A rejected request exits with code 2.

Free memory is checked every time. CPU calibration is cached in
`~/.cache/quantumgurke/hardware.json` or the XDG cache directory.
Run `qgurke doctor --refresh` to repeat it.

## Import a circuit

Install the Qiskit extra with `python -m pip install ".[qiskit]"`.

```python
import quantumgurke as qg

bell = qg.loads_qasm('''OPENQASM 3.0;
include "stdgates.inc";
qubit[2] q;
h q[0];
cx q[0], q[1];
''')
print(bell.gates)
print(bell.to_qiskit())
```

The importer accepts a unitary subset of OpenQASM 2 and 3 with indexed qubits
and numeric angles. Qubit 0 is the least significant bit. See the
[gate list](python/quantumgurke/ir.py) for supported operations. The importer
drops barriers and rejects measurements, classical control, unbound parameters
and arbitrary gate definitions. Use trusted input up to 2 MiB, 100,000 qubits
and 100,000 gates.

## Optional GPU check

Build with `-DQG_ROCM=ON` or `-DQG_CUDA=ON` to include a separate GPU probe.
This example targets a Radeon RX 9070 with ROCm in `/opt/rocm`.

```bash
export ROCM_PATH=/opt/rocm
export PATH="$ROCM_PATH/bin:$PATH"
CMAKE_ARGS="-DQG_ROCM=ON -DCMAKE_HIP_ARCHITECTURES=gfx1201 -DCMAKE_PREFIX_PATH=$ROCM_PATH" python -m pip install .
qgurke doctor --refresh
```

The probe checks FP32 and FP64 results and reports available VRAM. Its throughput
applies to the test kernel only. CPU checks still work if the driver fails.
The CUDA probe has yet to be tested on NVIDIA hardware.

[Project status](STATUS.md) · [Roadmap](masterplan_quantumgurke.md) · [Contributing](CONTRIBUTING.md) · [Raw benchmarks](benchmarks/raw)
