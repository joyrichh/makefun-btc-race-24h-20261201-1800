"""Run the entry with file I/O, networking and clock calls blocked after import."""

from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import main


def forbidden_clock(*arguments, **keywords):
    raise RuntimeError("The strategy attempted to read a clock")


def audit(event, arguments):
    if event == "open" or event.startswith(("socket.", "subprocess.", "os.system", "os.exec", "os.spawn")):
        raise RuntimeError(f"Forbidden strategy runtime side effect: {event}")


for function_name in ("time", "time_ns", "monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns", "process_time", "process_time_ns", "sleep"):
    setattr(time, function_name, forbidden_clock)

sys.addaudithook(audit)
main.main()
