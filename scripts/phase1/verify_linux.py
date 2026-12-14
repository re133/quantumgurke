"""Record Linux x86-64 checks in a separate file, preserving Phase 0 data."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/phase0"))
import common


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True)


def limited(gib):
    # Private mount/PID/network namespaces. The process inherits the scope's memory limit.
    return json.loads(run(
        "systemd-run", "--user", "--scope", "--quiet", "-p", f"MemoryMax={gib}G",
        "bwrap", "--unshare-pid", "--unshare-net", "--die-with-parent",
        "--ro-bind", "/usr", "/usr", "--ro-bind", "/lib", "/lib",
        "--ro-bind", "/lib64", "/lib64", "--ro-bind", "/sys", "/sys",
        "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
        "--setenv", "XDG_CACHE_HOME", "/tmp", "--setenv", "HOME", "/tmp",
        "--ro-bind", ROOT, ROOT, "--chdir", ROOT,
        sys.executable, "-B", "tests/check_limit.py", str(gib),
    ))


def main():
    files = [ROOT / "pyproject.toml", ROOT / "CMakeLists.txt", Path(__file__).resolve()]
    for folder in ("python", "src", "tests"):
        files.extend(p for p in (ROOT / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    hashes = {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(files)}
    env = common.collect_env({"source_sha256": hashes})
    with tempfile.TemporaryDirectory() as cache:
        os.environ["XDG_CACHE_HOME"] = cache
        doctor = json.loads(run(Path(sys.executable).with_name("qgurke"), "doctor", "--json", "--refresh"))
    limits = {f"{gib}GiB": limited(gib) for gib in (2, 4, 8)}
    data = {"env": env, "doctor": doctor, "low_memory": limits}
    stamp = env["timestamp_utc"][:19].replace(":", "")
    path = common.RAW_DIR / f"phase1_linux_{stamp}.json"
    path.write_text(json.dumps(data, indent=2) + "\n")
    print(path, doctor["gpu"], limits)


if __name__ == "__main__":
    main()
