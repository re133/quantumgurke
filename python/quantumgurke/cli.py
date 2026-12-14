"""qgurke doctor and dense preflight."""
import argparse
import json
import sys
from dataclasses import asdict

from . import __version__, preflight
from .hardware import doctor
from .memory import GIB, parse_size


def summary(data):
    cpu, mem, limits = data["cpu"], data["memory"], data["limits"]
    l3 = [c["bytes"] >> 20 for c in cpu["caches"] if c["level"] == 3]
    lines = [
        f"QuantumGurke {__version__} · {data['os']} · {data['performance_class']}",
        f"CPU  {cpu['model']} · {cpu['cores']}C/{cpu['threads']}T · {cpu['simd']} · {cpu['source']}",
        f"L3   {l3} MiB" if l3 else "L3   unbekannt",
        f"RAM  {mem['total']/GIB:.1f} GiB gesamt · {mem['available']/GIB:.1f} GiB verfügbar · "
        f"{mem['budget']/GIB:.2f} GiB Budget",
        f"Swap {mem['swap_total']/GIB:.1f} GiB ausgeschlossen · Scratch {data['scratch_free']/GIB:.1f} GiB frei",
    ]
    if mem["cgroup_limit"] is not None:
        lines.append(f"cgroup {mem['cgroup_limit']/GIB:.2f} GiB Limit · {mem['cgroup_remaining']/GIB:.2f} GiB frei")
    if mem["process_remaining"]:
        lines.append(f"Prozessgrenzen (verbleibende Bytes) {mem['process_remaining']}")
    for gpu in data["gpu"]:
        status = (f"{gpu['name']} · {gpu['free']/GIB:.1f}/{gpu['total']/GIB:.1f} GiB frei · "
                  f"Smoke-Test OK · FP64 {gpu['fp64_flops']/1e9:.1f} GFLOP/s · "
                  f"complex64 bis {gpu['complex64']} Qubits" if gpu["enabled"]
                  else f"deaktiviert ({gpu['reason']})")
        lines.append(f"GPU  {gpu['backend']} · {status}")
    lines += ["", "Speichergrenzen für Zustandsvektoren auf der CPU"]
    for name in ("complex64", "complex128"):
        limit = limits[name]
        lines.append(f"  {name:<11} " + (f"{limit} Qubits" if limit > 0 else "kein Platz"))
    lines += ["Planungswerte für spätere Engines (Schätzungen)",
              f"  MPS χ ≤ {limits['mps_bond_estimate']} bei {limits['mps_qubits']} Qubits",
              f"  Pauli-Terme ≤ {limits['pauli_terms_estimate']:,} · Frames ≤ {limits['frame_entries_estimate']:,}",
              "  Clifford (Stim) abhängig von Schaltung und Laufzeit"]
    if rates := data["calibration"]:
        lines.append(f"Ein Thread · RAM {rates['bandwidth_Bps']/1e9:.2f} GB/s · "
                     f"Hadamard {rates['hadamard_Bps']/1e9:.2f} GB/s")
    if data["max_state_pass_seconds"] is not None:
        lines.append(f"Durchlauf bei {limits['complex64']} Qubits ≈ {data['max_state_pass_seconds']:.3g} s (complex64)")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="qgurke")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("doctor", help="Hardware und Speicherbudgets prüfen")
    check.add_argument("--refresh", action="store_true")
    check.add_argument("--scratch")
    plan = commands.add_parser("preflight", help="Dichten CPU-Zustand vorab prüfen")
    plan.add_argument("qubits", type=int)
    plan.add_argument("--precision", choices=["complex64", "complex128"], default="complex64")
    plan.add_argument("--passes", type=int, default=1)
    plan.add_argument("--yes", action="store_true")
    for sub in (check, plan):
        sub.add_argument("--json", action="store_true")
        sub.add_argument("--max-memory", type=parse_size)
    args = parser.parse_args(argv)
    try:
        if args.command == "doctor":
            data = doctor(refresh=args.refresh, max_memory=args.max_memory, scratch=args.scratch)
            reduced = data["memory"]["reserve_reduced"]
            text = summary(data)
        else:
            options = dict(precision=args.precision, passes=args.passes, max_memory=args.max_memory)
            preflight(args.qubits, **options)  # reject before doing any calibration work
            rates = doctor(max_memory=args.max_memory)["calibration"]
            result = preflight(args.qubits, bytes_per_second=rates and rates["hadamard_Bps"], **options)
            data = asdict(result)
            reduced = result.reserve_reduced
            text = f"Zustand passt · {result.required/GIB:.4g} von {result.budget/GIB:.4g} GiB"
            if result.seconds is not None:
                text += f" · geschätzt {result.seconds:.3g} s"
            if result.needs_confirmation and not args.yes:
                if args.json or not sys.stdin.isatty() or input(f"{text}. Freigeben [j/N]? ").lower() != "j":
                    raise ValueError("Zeitgrenze von 10 Minuten überschritten. Mit --yes bestätigen.")
        if reduced:
            print("Warnung: --max-memory reduziert die RAM-Reserve.", file=sys.stderr)
        print(json.dumps(data, ensure_ascii=True) if args.json else text)
        return 0
    except (ValueError, MemoryError, OSError, OverflowError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}))
        else:
            print(f"Fehler: {exc}", file=sys.stderr)
        return 2
