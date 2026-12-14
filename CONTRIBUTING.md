# Mitwirken

Die Entwicklung beginnt auf Linux und Windows mit x86-64. Der aktuelle Stand und die
Abnahmekriterien stehen in [STATUS.md](STATUS.md) und im [Masterplan](masterplan_quantumgurke.md).

* Python ab 3.11 mit Typangaben an öffentlichen Schnittstellen, C++20 im Namespace `qg`.
* Änderungen mit `python -m pytest -q` aus dem Projektverzeichnis prüfen.
  Für numerische Verfahren eine unabhängige Referenz und bekannte Testfälle ergänzen.
* Toleranzen stehen in `tests/thresholds.toml`. Lockerungen, ausgelassene Tests und wichtige
  technische Entscheidungen mit Begründung in `DECISIONS.md` festhalten.
* Unter Linux führt `.venv/bin/python -B scripts/phase1/verify_linux.py` die Hardwareprüfung
  und Speichertests in isolierten Bubblewrap-Containern mit 2, 4 und 8 GiB durch.
  Dafür sind ein lokales Projekt-venv, systemd im Nutzerkontext und Bubblewrap erforderlich.
  Die Ergebnisse landen in `benchmarks/raw/phase1_linux_*.json`.
* Die Phase-0-Messreihe getrennt halten. `HARDWARE_BASELINE.md` ausschließlich mit
  `python scripts/phase0/make_report.py` aus den zugehörigen Rohdaten erzeugen.
* Vor einer Veröffentlichung von Hardwareberichten die enthaltenen Systemdaten prüfen.
  Das Programm überträgt keine Telemetrie.
