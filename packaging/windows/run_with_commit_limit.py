"""Run a command with a per-process commit limit (Windows Job Object), for CI.

    python packaging\\windows\\run_with_commit_limit.py --limit-mb 6000 -- <command ...>

This process creates a Job Object whose extended limit information sets
JOB_OBJECT_LIMIT_PROCESS_MEMORY (each process of the job may commit at most N MiB
of private memory), puts itself into the job, runs the command as a child (child
processes, and theirs, inherit the job; nested jobs work on Windows 8 and later)
and exits with the command's exit code. It simulates a PC with little free
virtual memory: a malloc above the limit fails as it would at the commit limit.
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE is set too: this script holds the only handle of the
job (not inheritable), so when it ends or is killed (a time-out of the caller, the end
of the CI step), every process still in the job (the app, its workers, WebView2) is
killed with it and nothing keeps the caller's pipes open.
GlobalMemoryStatusEx inside the job does NOT report the per-process limit (measured
on the GitHub runner on 2026-12-16: about 15 600 MiB available inside a 6000 MiB job),
so the app's thread plan does not see it: the limit only makes a malloc fail.

ctypes only. The structures below are defined without importing anything
Windows-specific, so tests/test_winjob_structs.py checks their x64 layout on any
64-bit platform. Exit codes of this script itself: the command's code, or 90 when
an API call fails / the arguments are wrong (with a message on stderr).
"""
from __future__ import annotations

import argparse
import ctypes
import subprocess
import sys

MIB = 1024 * 1024
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS = 9      # JobObjectExtendedLimitInformation
SCRIPT_ERROR = 90


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),    # LARGE_INTEGER
        ("PerJobUserTimeLimit", ctypes.c_int64),        # LARGE_INTEGER
        ("LimitFlags", ctypes.c_uint32),                # DWORD
        ("MinimumWorkingSetSize", ctypes.c_size_t),     # SIZE_T
        ("MaximumWorkingSetSize", ctypes.c_size_t),     # SIZE_T
        ("ActiveProcessLimit", ctypes.c_uint32),        # DWORD
        ("Affinity", ctypes.c_size_t),                  # ULONG_PTR
        ("PriorityClass", ctypes.c_uint32),             # DWORD
        ("SchedulingClass", ctypes.c_uint32),           # DWORD
    ]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


# x64 sizes (Windows SDK, winnt.h); checked here when running and by the tests
EXPECTED_SIZES_X64 = {"JOBOBJECT_BASIC_LIMIT_INFORMATION": 64, "IO_COUNTERS": 48,
                      "JOBOBJECT_EXTENDED_LIMIT_INFORMATION": 144}


class JobError(RuntimeError):
    pass


def _kernel32():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    k32.CreateJobObjectW.restype = ctypes.c_void_p
    k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k32.SetInformationJobObject.restype = ctypes.c_int
    k32.QueryInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32,
                                              ctypes.c_void_p]
    k32.QueryInformationJobObject.restype = ctypes.c_int
    k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k32.AssignProcessToJobObject.restype = ctypes.c_int
    k32.GetCurrentProcess.argtypes = []
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    return k32


def _fail(what):
    err = ctypes.get_last_error()
    raise JobError(f"{what} failed: Windows error {err} ({ctypes.FormatError(err).strip()})")


def enter_commit_limit(limit_mb):
    """Put this process into a new job whose processes may each commit at most limit_mb MiB.
    Returns the job handle (keep it open). Raises JobError."""
    if sys.platform != "win32":
        raise JobError("Job Objects exist only on Windows")
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        for cls in (JOBOBJECT_BASIC_LIMIT_INFORMATION, IO_COUNTERS, JOBOBJECT_EXTENDED_LIMIT_INFORMATION):
            if ctypes.sizeof(cls) != EXPECTED_SIZES_X64[cls.__name__]:
                raise JobError(f"sizeof({cls.__name__}) = {ctypes.sizeof(cls)}, "
                               f"expected {EXPECTED_SIZES_X64[cls.__name__]}")
    k32 = _kernel32()
    job = k32.CreateJobObjectW(None, None)
    if not job:
        _fail("CreateJobObjectW")
    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    info.ProcessMemoryLimit = int(limit_mb) * MIB
    if not k32.SetInformationJobObject(job, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
                                       ctypes.byref(info), ctypes.sizeof(info)):
        _fail("SetInformationJobObject(JobObjectExtendedLimitInformation)")
    if not k32.AssignProcessToJobObject(job, k32.GetCurrentProcess()):
        _fail("AssignProcessToJobObject")
    return job


def query_peaks(job):
    """(peak commit of any one process, peak commit of the job) in MiB, or None."""
    try:
        k32 = _kernel32()
        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        if not k32.QueryInformationJobObject(job, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
                                             ctypes.byref(info), ctypes.sizeof(info), None):
            return None
        return info.PeakProcessMemoryUsed / MIB, info.PeakJobMemoryUsed / MIB
    except Exception:  # noqa: BLE001
        return None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--" not in argv:
        print("usage: run_with_commit_limit.py --limit-mb N -- <command ...>", file=sys.stderr)
        return SCRIPT_ERROR
    split = argv.index("--")
    p = argparse.ArgumentParser(prog="run_with_commit_limit.py")
    p.add_argument("--limit-mb", type=int, required=True, help="per-process commit limit in MiB")
    args = p.parse_args(argv[:split])
    command = argv[split + 1:]
    if not command:
        print("run_with_commit_limit.py: no command after --", file=sys.stderr)
        return SCRIPT_ERROR
    if args.limit_mb <= 0:
        print("run_with_commit_limit.py: --limit-mb must be positive", file=sys.stderr)
        return SCRIPT_ERROR
    try:
        job = enter_commit_limit(args.limit_mb)
    except JobError as exc:
        print(f"run_with_commit_limit.py: {exc}", file=sys.stderr)
        return SCRIPT_ERROR
    print(f"run_with_commit_limit.py: per-process commit limit {args.limit_mb} MiB; running {command}", flush=True)
    try:
        code = subprocess.call(command)
    except OSError as exc:
        print(f"run_with_commit_limit.py: cannot run {command[0]}: {exc}", file=sys.stderr)
        return SCRIPT_ERROR
    peaks = query_peaks(job)
    if peaks:
        print(f"run_with_commit_limit.py: exit code {code}; peak commit of one process {peaks[0]:.0f} MiB, "
              f"of the job {peaks[1]:.0f} MiB", flush=True)
    if code > 0x7FFFFFFF:        # an NTSTATUS such as 0xC0000005: pass it on as the same DWORD
        code -= 1 << 32
    return code


if __name__ == "__main__":
    sys.exit(main())
