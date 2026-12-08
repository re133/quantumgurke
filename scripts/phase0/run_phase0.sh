#!/usr/bin/env bash
# Phase 0: build the measurement programs and run every suite strictly one after another.
# Portable: Linux x86-64 (monster) and aarch64 (Raspberry Pi 5). GPU suites run only if ROCm is found.
#
#   QG_MACHINE=monster scripts/phase0/run_phase0.sh            # everything except the pin probe
#   QG_MACHINE=monster scripts/phase0/run_phase0.sh --with-pin # + max pinnable memory (run last, monster only)
#   QG_MACHINE=pi5     scripts/phase0/run_phase0.sh            # on the Raspberry Pi 5
#
# Results: benchmarks/raw/baseline_<machine>_<suite>_<timestamp>.json; report: HARDWARE_BASELINE.md
# Do not run anything else heavy on the machine meanwhile: bandwidth numbers are meaningless otherwise.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO"
export QG_MACHINE="${QG_MACHINE:-$(hostname)}"
WITH_PIN=0
for a in "$@"; do [[ "$a" == "--with-pin" ]] && WITH_PIN=1; done

# --- Python environment (references + drivers)
if [[ ! -x .venv/bin/python ]]; then
  if command -v uv >/dev/null; then uv venv -q .venv; else python3 -m venv .venv; fi
fi
PY="$REPO/.venv/bin/python"
if ! "$PY" -c "import numpy, scipy" 2>/dev/null; then
  if command -v uv >/dev/null; then
    VIRTUAL_ENV="$REPO/.venv" uv pip install -q -r scripts/phase0/requirements-lock.txt || true
  else
    "$PY" -m pip install -q -r scripts/phase0/requirements-lock.txt || true
  fi
  # Fall back to one package at a time: a missing wheel on one platform must not block the rest
  # (e.g. Stim has no Linux aarch64 wheel and is built from source there, DECISIONS D-013).
  # A uv-created venv has no pip, so use uv when it exists.
  for pkg in numpy scipy psutil threadpoolctl stim qiskit qiskit-aer quimb cotengra pyzx pauli-prop; do
    "$PY" -c "import importlib.metadata as m; m.version('$pkg')" 2>/dev/null && continue
    if command -v uv >/dev/null; then
      uv pip install -q --python "$PY" "$pkg" || echo "WARN: $pkg not installable on this platform"
    else
      "$PY" -m pip install -q "$pkg" || echo "WARN: $pkg not installable on this platform"
    fi
  done
fi

# --- Build
HIP_ARGS=()
if [[ -x /opt/rocm/bin/rocminfo ]]; then
  ARCH="$(/opt/rocm/bin/rocminfo 2>/dev/null | grep -o 'gfx[0-9a-f]*' | grep -v '^gfx000$' | head -1 || true)"
  [[ -n "$ARCH" ]] && HIP_ARGS=(-DCMAKE_PREFIX_PATH=/opt/rocm -DCMAKE_HIP_ARCHITECTURES="$ARCH")
  export PATH="/opt/rocm/bin:$PATH" ROCM_PATH=/opt/rocm
else
  HIP_ARGS=(-DQG_BENCH_HIP=OFF)
fi
GEN=()
command -v ninja >/dev/null && GEN=(-G Ninja)
cmake -S scripts/phase0 -B build/phase0 "${GEN[@]}" -DCMAKE_BUILD_TYPE=Release "${HIP_ARGS[@]}" >/dev/null
cmake --build build/phase0 -j "$(nproc)"

cd scripts/phase0
# --- Measurements, strictly sequential
"$PY" bench_cpu.py topology membw stream_ref svkernel placement
"$PY" bench_svd_cpu.py
"$PY" bench_gpu.py rocm_check gpu_bench gpu_svd
"$PY" refs/run_refs.py circuits
"$PY" refs/run_refs.py crosscheck
"$PY" refs/run_refs.py baseline
if [[ $WITH_PIN -eq 1 ]]; then
  "$PY" bench_gpu.py pin
fi
"$PY" make_report.py
echo "done: see HARDWARE_BASELINE.md"
