"""Run in a memory-limited scope or container. No state is allocated."""
import json
import sys

from quantumgurke import preflight
from quantumgurke.hardware import doctor
from quantumgurke.memory import GIB

expected = int(sys.argv[1]) * GIB
report = doctor(refresh=True)
mem = report["memory"]
assert mem["cgroup_limit"] == expected
assert 0 < mem["budget"] <= expected - GIB
assert report["limits"]["complex64"] == (mem["budget"] // 8).bit_length() - 1
assert preflight(20).required == 8 << 20
try:
    preflight(32)
except MemoryError as exc:
    print(json.dumps({"memory": mem, "limits": report["limits"], "rejected": str(exc)}))
else:
    raise AssertionError("Oversized state accepted")
