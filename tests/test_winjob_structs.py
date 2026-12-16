"""Layout of the Windows structures used by the CI scripts (packaging/windows/), checked
on any 64-bit platform: a ctypes layout mistake would make the Windows calls fail or
read garbage, and CI is the first place they run."""
import ctypes
import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.skipif(ctypes.sizeof(ctypes.c_void_p) != 8, reason="x64 layout")


def _load(name):
    path = os.path.join(ROOT, "packaging", "windows", f"{name}.py")
    spec = importlib.util.spec_from_file_location(f"_ci_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # must not need Windows at import time
    return mod


def _offsets(cls):
    return {name: getattr(cls, name).offset for name, _ in cls._fields_}


def test_job_object_structures():
    m = _load("run_with_commit_limit")
    basic, io, ext = m.JOBOBJECT_BASIC_LIMIT_INFORMATION, m.IO_COUNTERS, m.JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    assert ctypes.sizeof(basic) == 64 and ctypes.sizeof(io) == 48 and ctypes.sizeof(ext) == 144
    assert {k: ctypes.sizeof(v) for k, v in (("JOBOBJECT_BASIC_LIMIT_INFORMATION", basic), ("IO_COUNTERS", io),
                                              ("JOBOBJECT_EXTENDED_LIMIT_INFORMATION", ext))} == m.EXPECTED_SIZES_X64
    # winnt.h, x64
    assert _offsets(basic) == {"PerProcessUserTimeLimit": 0, "PerJobUserTimeLimit": 8, "LimitFlags": 16,
                               "MinimumWorkingSetSize": 24, "MaximumWorkingSetSize": 32, "ActiveProcessLimit": 40,
                               "Affinity": 48, "PriorityClass": 56, "SchedulingClass": 60}
    assert _offsets(ext) == {"BasicLimitInformation": 0, "IoInfo": 64, "ProcessMemoryLimit": 112,
                             "JobMemoryLimit": 120, "PeakProcessMemoryUsed": 128, "PeakJobMemoryUsed": 136}
    assert m.JOB_OBJECT_LIMIT_PROCESS_MEMORY == 0x100 and m.JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS == 9
    # everything in the job dies with the wrapper (time-outs of the probe, end of the CI step)
    assert m.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE == 0x2000
    with open(os.path.join(ROOT, "packaging", "windows", "run_with_commit_limit.py"), encoding="utf-8") as f:
        src = f.read()
    assert "LimitFlags = JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE" in src


def test_memory_info_structures():
    m = _load("probe_memory")
    pmc, ms = m.PROCESS_MEMORY_COUNTERS_EX, m.MEMORYSTATUSEX
    assert ctypes.sizeof(pmc) == 80 and ctypes.sizeof(ms) == 64
    assert {"PROCESS_MEMORY_COUNTERS_EX": 80, "MEMORYSTATUSEX": 64} == m.EXPECTED_SIZES_X64
    o = _offsets(pmc)
    assert o["PeakPagefileUsage"] == 64 and o["PrivateUsage"] == 72 and o["PagefileUsage"] == 56
    o = _offsets(ms)
    assert o["ullTotalPageFile"] == 24 and o["ullAvailPageFile"] == 32


def test_app_memory_status_structure_matches():
    """sysinfo._windows_memory_status defines MEMORYSTATUSEX inline: same fields as the probe."""
    import inspect
    from orbitus import sysinfo
    src = inspect.getsource(sysinfo._windows_memory_status)
    for name, _ in _load("probe_memory").MEMORYSTATUSEX._fields_:
        assert f'"{name}"' in src


def test_scripts_refuse_cleanly_off_windows():
    import sys
    if sys.platform == "win32":
        pytest.skip("Windows: the real calls are exercised by the CI probe")
    m = _load("run_with_commit_limit")
    assert m.main(["--limit-mb", "100", "--", "true"]) == m.SCRIPT_ERROR
    assert m.main(["--limit-mb", "100"]) == m.SCRIPT_ERROR


def test_probe_child_runner_times_out_and_returns():
    import sys
    m = _load("probe_memory")
    assert m.E2E_TIMEOUT_S == 400 and m.MATRIX_TIMEOUT_S == 180
    code, out, err = m._run([sys.executable, "-c", "print('hi')"], dict(os.environ), 30)
    assert code == 0 and out.strip() == "hi"
    code, out, err = m._run([sys.executable, "-c", "import time; print('start', flush=True); time.sleep(60)"],
                            dict(os.environ), 2)
    assert code == "timeout" and "start" in out and "killed after 2 s" in err
