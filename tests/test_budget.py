import json

import pytest

from quantumgurke import cli, hardware, preflight
from quantumgurke.memory import GIB, budget, cgroup_limits, engine_limits, parse_size


@pytest.mark.parametrize("size,expected", [(2, 26), (4, 28), (8, 29)])
def test_budget_under_limit(size, expected):
    cap = size * GIB
    mem = budget(128 * GIB, 120 * GIB, cap, cap - (128 << 20))
    limits = engine_limits(mem["budget"])
    assert limits["complex64"] == expected
    assert limits["complex128"] == expected - 1
    assert preflight(expected, memory=mem).max_qubits == expected
    with pytest.raises(MemoryError):
        preflight(expected + 1, memory=mem)


def test_cgroup_ancestors(tmp_path):
    member = tmp_path / "cgroup"
    member.write_text("0::/parent/job\n")
    job = tmp_path / "parent/job"
    job.mkdir(parents=True)
    for path, cap, used in [(job, 3, 1), (job.parent, 5, 4)]:
        (path / "memory.max").write_text(str(cap * GIB))
        (path / "memory.current").write_text(str(used * GIB))
    assert cgroup_limits(tmp_path, member) == (3 * GIB, GIB)
    (job / "memory.max").write_text("max")
    assert cgroup_limits(tmp_path, member) == (5 * GIB, GIB)


def test_cgroup_v1(tmp_path):
    member = tmp_path / "cgroup"
    member.write_text("5:memory:/\n")
    folder = tmp_path / "memory"
    folder.mkdir()
    (folder / "memory.limit_in_bytes").write_text(str(2*GIB))
    (folder / "memory.usage_in_bytes").write_text(str(GIB))
    assert cgroup_limits(tmp_path, member) == (2*GIB, GIB)


def test_overrides_and_boundaries():
    assert parse_size("1.5GiB") == GIB * 3 // 2
    assert parse_size("1GB") == 10**9
    assert parse_size("1024") == 1024
    mem = budget(8*GIB, 5*GIB, process={"AS": 2*GIB}, max_memory=9*GIB)
    assert mem["budget"] == 2*GIB and mem["reserve_reduced"]
    mem = budget(8*GIB, 5*GIB, max_memory=GIB)
    assert not mem["reserve_reduced"]
    assert preflight(27, memory=mem).required == GIB
    assert preflight(26, memory=mem, precision="complex128").required == GIB
    assert preflight(27, memory=mem, bytes_per_second=GIB, passes=301).needs_confirmation
    assert not preflight(27, memory=mem, bytes_per_second=GIB, passes=300).needs_confirmation
    with pytest.raises(MemoryError):
        preflight(100_000, memory=mem)
    with pytest.raises(MemoryError):
        preflight(1, memory=budget(GIB, GIB))


def test_doctor_cache(tmp_path, monkeypatch):
    cache = tmp_path / "hardware.json"
    monkeypatch.setattr(hardware, "accelerators", lambda: [])
    monkeypatch.setattr(hardware, "memory_snapshot", lambda max_memory=None:
                        budget(4*GIB, 3*GIB, max_memory=max_memory))
    calls = []
    def speed(size, kernel):
        calls.append(kernel)
        return GIB
    monkeypatch.setattr(hardware._native, "throughput", speed)
    a = hardware.doctor(cache=cache)
    assert a["cpu"]["threads"] > 0
    assert a["limits"]["complex64"] == 28
    assert hardware.doctor(cache=cache, max_memory=GIB)["limits"]["complex64"] == 27
    assert len(calls) == 2
    hardware.doctor(cache=cache, refresh=True)
    assert len(calls) == 4
    cache.write_text("{")
    hardware.doctor(cache=cache)
    assert len(calls) == 6


def test_cli_rejects_before_calibration(monkeypatch, capsys):
    monkeypatch.setattr(cli, "doctor", lambda **kwargs: pytest.fail("unexpected calibration"))
    assert cli.main(["preflight", "32", "--max-memory", "1GiB", "--json"]) == 2
    assert "32 GiB" in json.loads(capsys.readouterr().out)["error"]


def test_time_gate(monkeypatch, capsys):
    monkeypatch.setattr(cli, "doctor", lambda **kwargs: {"calibration": {"hadamard_Bps": 1}})
    args = ["preflight", "20", "--json"]
    assert cli.main(args) == 2
    assert "--yes" in json.loads(capsys.readouterr().out)["error"]
    assert cli.main([*args, "--yes"]) == 0
    assert json.loads(capsys.readouterr().out)["needs_confirmation"]


def test_unreadable_usage_keeps_zero_headroom(tmp_path):
    member = tmp_path / "cgroup"
    member.write_text("0::/\n")
    (tmp_path / "memory.max").write_text(str(4 * GIB))
    assert cgroup_limits(tmp_path, member) == (4 * GIB, 0)


def test_gpu_failure_isolated(monkeypatch, tmp_path):
    import os
    from subprocess import TimeoutExpired

    monkeypatch.setattr(hardware._native, "__file__", str(tmp_path / "_native"))
    (tmp_path / ("probe_hip.exe" if os.name == "nt" else "probe_hip")).touch()

    def timeout(*args, **kwargs):
        raise TimeoutExpired("probe", 10)

    monkeypatch.setattr(hardware.subprocess, "run", timeout)
    result = hardware.accelerators()
    assert not any(d["enabled"] for d in result)
    assert "timed out" in result[0]["reason"]


def test_native_calibration():
    assert hardware._native.throughput(4 << 20, True) > 0
    with pytest.raises(ValueError):
        hardware._native.throughput(0, False)
