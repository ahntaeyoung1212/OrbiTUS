"""Job runners for tests/test_worker_death.py, run inside the worker process.

They are passed to ``JobManager.start(..., runner="_worker_runners:<name>")``; the
spawned worker imports this module (tests/ is on sys.path, which the "spawn"
start method hands to the child). The server never sets a runner.
"""
import faulthandler
import os
import signal
import time

from orbitus import THREAD_VARS, sysinfo

MARKER = "native-library-says: cannot continue"


def _report():
    return {"env": {v: os.environ.get(v) for v in THREAD_VARS},
            "safe": os.environ.get("ORBITUS_SAFE_MODE") == "1",
            "max_memory_mb": sysinfo.max_memory_mb(),
            "pyscf_max_memory": os.environ.get("PYSCF_MAX_MEMORY"),
            "faulthandler": faulthandler.is_enabled(),
            "pid": os.getpid()}


def exit3(payload, emit):
    """Like a native library that calls abort() / exit() on Windows (exit code 3)."""
    os.write(2, (MARKER + "\n").encode())
    os._exit(3)


def sigkill(payload, emit):
    """A real fatal signal (POSIX)."""
    os.write(2, (MARKER + "\n").encode())
    os.kill(os.getpid(), signal.SIGKILL)
    time.sleep(10)


def die_unless_safe(payload, emit):
    if os.environ.get("ORBITUS_SAFE_MODE") == "1":
        return _report()
    os.write(2, (MARKER + "\n").encode())
    os._exit(3)


def report(payload, emit):
    return _report()


def sleep_then_die(payload, emit):
    """Sleeps, then dies; in safe mode it only dies if payload['die_in_safe']."""
    safe = os.environ.get("ORBITUS_SAFE_MODE") == "1"
    for _ in range(int(payload.get("seconds", 30) * 10)):
        time.sleep(0.1)
    if safe and not payload.get("die_in_safe"):
        return _report()
    os._exit(3)


def sleep_unless_normal(payload, emit):
    """Dies at once in normal mode; sleeps (cancellable) in safe mode."""
    if os.environ.get("ORBITUS_SAFE_MODE") != "1":
        os._exit(3)
    for _ in range(int(payload.get("seconds", 30) * 10)):
        time.sleep(0.1)
    return _report()


def _numpy_blas_threads():
    """Threads numpy's OpenBLAS really uses (macOS wheels), or None if it cannot be asked."""
    import ctypes
    import glob
    import numpy
    for p in glob.glob(os.path.join(os.path.dirname(numpy.__file__), ".dylibs", "libscipy_openblas64_*.dylib")):
        try:
            f = ctypes.CDLL(p).scipy_openblas_get_num_threads64_
            f.restype = ctypes.c_int
            return int(f())
        except (OSError, AttributeError):
            pass
    return None


def numpy_report(payload, emit):
    """The payload holds a numpy array; report the real BLAS thread count."""
    out = _report()
    out["coords_type"] = type(payload["coords"]).__name__
    out["blas_threads"] = _numpy_blas_threads()
    return out


def partial_message(payload, emit):
    """Writes the start of a message that never ends, then dies (in safe mode only if asked)."""
    import struct
    from orbitus import jobs
    if os.environ.get("ORBITUS_SAFE_MODE") == "1" and not payload.get("die_in_safe"):
        return _report()
    os.write(jobs._worker_conn.fileno(), struct.pack("!i", 1000000) + b"x" * 16)
    os._exit(9)


def big_result(payload, emit):
    return {"blob": bytes(range(256)) * (payload["mb"] * 4096), "n": payload["mb"]}


def many_events(payload, emit):
    for i in range(payload["n"]):
        emit("progress", fraction=i / payload["n"], text=f"e{i}")
    return {"sent": payload["n"]}


def result_then_die(payload, emit):
    import atexit
    atexit.register(lambda: os._exit(7))
    return {"ok": 1}


def result_then_linger(payload, emit):
    import atexit
    atexit.register(lambda: time.sleep(payload.get("linger", 3)))
    return {"pid": os.getpid()}


def jk_malloc_failure(payload, emit):
    """What PySCF's CVHFallocate_JKArray does when malloc fails (always, also in safe mode)."""
    os.write(2, b"malloc(3200000000) failed in CVHFallocate_JKArray\n")
    os._exit(1)


def bad_shape_event(payload, emit):
    """An event whose data is not a dict (always, also in safe mode)."""
    from orbitus import jobs
    jobs._worker_conn.send(("event", "not a dict"))
    time.sleep(20)
    return {"after": 1}


def bad_shape_error(payload, emit):
    from orbitus import jobs
    jobs._worker_conn.send(("error", "not a dict"))
    time.sleep(20)
    return {"after": 1}


def bad_kind(payload, emit):
    from orbitus import jobs
    jobs._worker_conn.send(("surprise", {}))
    time.sleep(20)
    return {"after": 1}


def not_a_tuple(payload, emit):
    from orbitus import jobs
    jobs._worker_conn.send(["event", {"type": "log", "text": "a list"}])
    time.sleep(20)
    return {"after": 1}


def garbage(payload, emit):
    """Bytes that do not unpickle, then a long sleep (answers in safe mode)."""
    from orbitus import jobs
    if os.environ.get("ORBITUS_SAFE_MODE") == "1":
        return _report()
    jobs._worker_conn.send_bytes(b"this is not a pickle")
    time.sleep(20)
    return {"never": 1}


# ---- 0.3.0: a registered job kind whose first worker dies (tests/test_safe_mode_new_kinds.py)

def _die_unless_safe_then(kind, payload, emit):
    """Dies in normal mode; in safe mode calls the runner that the kind really has."""
    if os.environ.get("ORBITUS_SAFE_MODE") != "1":
        os.write(2, (MARKER + "\n").encode())
        os._exit(3)
    from orbitus import jobkinds
    return jobkinds.resolve_runner(jobkinds.get(kind).runner)(payload, emit)


def orbpath_dies_once(payload, emit):
    return _die_unless_safe_then("orbpath", payload, emit)


def crystal_scf_dies_once(payload, emit):
    return _die_unless_safe_then("crystal_scf", payload, emit)
