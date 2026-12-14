# Contributing

We currently test x86-64 Linux and Windows. From the repository root, run

```bash
python -m pip install -e ".[qiskit,oracle]"
python -m pytest -q
```

Use type hints on public Python interfaces and the `qg` namespace for C++20.
For numerical changes, include a test against an independent implementation and
a case with a known answer. Keep tolerances in [tests/thresholds.toml](tests/thresholds.toml).
Document skipped tests and tolerance changes with supporting evidence in [DECISIONS.md](DECISIONS.md).

## Checking memory limits on Linux

With a project virtual environment, a systemd user session and Bubblewrap installed, run

```bash
.venv/bin/python -B scripts/phase1/verify_linux.py
```

This checks the host and three containers limited to 2, 4 and 8 GiB. Results go to
`benchmarks/raw/phase1_linux_*.json`. Review the system information before sharing a report.

The original hardware baseline has its own data set. Regenerate it with
`python scripts/phase0/make_report.py`. The [roadmap](masterplan_quantumgurke.md) covers the planned engines.
Please use English for new issues, documentation and code.
