"""System information for the job manager (0.2.4): memory, exit codes, the app log.

Everything here is stdlib only (ctypes for the platform calls) and never raises:
a helper that cannot find a figure returns None, so that diagnostics can never
break a job.

- ``memory_snapshot()``: physical memory (total / available) and, on Windows,
  the commit limit and the commit still available (GlobalMemoryStatusEx: the
  system's figures; a Job Object's per-process memory limit is NOT reflected,
  measured on the GitHub runner on 2026-12-16).
  macOS "available" is ``kern.memorystatus_level`` (the percentage of memory the
  kernel counts as available, the figure behind memory_pressure) x hw.memsize,
  read with sysctlbyname; ``free_mb`` is vm.page_free_count x hw.pagesize.
  Linux: /proc/meminfo (MemAvailable, CommitLimit - Committed_AS).
- ``pyscf_memory_limit_mb(safe)``: PySCF's ``max_memory`` for a worker.
- ``commit_threads`` / ``worker_thread_plan`` / ``thread_plan_text``: the OpenMP
  thread count of a worker (Windows: from the available commit).
- ``decode_exit_code(code)``: ``multiprocessing.Process.exitcode`` explained.
- ``append_log(text)``: the persistent app log (see ``log_dir``).
"""

from __future__ import annotations

import os
import re
import sys
import time

MB = 1024 * 1024

# ------------------------------------------------------------------ memory


def _windows_memory_status():
    import ctypes

    class _MemoryStatusEx(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    m = _MemoryStatusEx()
    m.dwLength = ctypes.sizeof(_MemoryStatusEx)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    # ullTotalPageFile / ullAvailPageFile: the system's commit limit and the commit still
    # available. A Job Object's per-process memory limit does not show here (measured on
    # the GitHub runner on 2026-12-16: about 15 600 MiB "available" inside a 6000 MiB job).
    return {"total_mb": m.ullTotalPhys // MB, "available_mb": m.ullAvailPhys // MB,
            "commit_limit_mb": m.ullTotalPageFile // MB, "commit_available_mb": m.ullAvailPageFile // MB,
            "memory_load_percent": int(m.dwMemoryLoad), "source": "GlobalMemoryStatusEx"}


def _sysctl_int(name):
    import ctypes
    import ctypes.util
    libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.dylib", use_errno=True)
    for ctype in (ctypes.c_uint64, ctypes.c_uint32):
        val = ctype(0)
        size = ctypes.c_size_t(ctypes.sizeof(val))
        if libc.sysctlbyname(name.encode(), ctypes.byref(val), ctypes.byref(size), None, ctypes.c_size_t(0)) == 0:
            if size.value == ctypes.sizeof(ctype):
                return int(val.value)
            if size.value == 4 and ctype is ctypes.c_uint64:      # a 32-bit value in a 64-bit buffer
                return int(val.value & 0xFFFFFFFF)
    return None


def _macos_memory_status():
    total = _sysctl_int("hw.memsize")
    if not total:
        return None
    out = {"total_mb": total // MB, "available_mb": None, "source": "sysctl"}
    level = _sysctl_int("kern.memorystatus_level")
    if level is not None and 0 <= level <= 100:
        out["available_mb"] = total * level // 100 // MB
        out["memorystatus_level"] = level
    page = _sysctl_int("hw.pagesize")
    free = _sysctl_int("vm.page_free_count")
    if page and free is not None:
        out["free_mb"] = page * free // MB
    return out


def _linux_memory_status():
    vals = {}
    with open("/proc/meminfo", encoding="ascii", errors="replace") as f:
        for line in f:
            k, _, rest = line.partition(":")
            try:
                vals[k.strip()] = int(rest.split()[0]) * 1024
            except (ValueError, IndexError):
                pass
    if "MemTotal" not in vals:
        return None
    out = {"total_mb": vals["MemTotal"] // MB, "available_mb": None, "source": "/proc/meminfo"}
    if "MemAvailable" in vals:
        out["available_mb"] = vals["MemAvailable"] // MB
    if "CommitLimit" in vals and "Committed_AS" in vals:
        out["commit_limit_mb"] = vals["CommitLimit"] // MB
        out["commit_available_mb"] = (vals["CommitLimit"] - vals["Committed_AS"]) // MB
    return out


def memory_snapshot():
    """A dict with total_mb / available_mb (None if unknown) and platform extras; never raises."""
    snap = None
    try:
        if sys.platform == "win32":
            snap = _windows_memory_status()
        elif sys.platform == "darwin":
            snap = _macos_memory_status()
        elif sys.platform.startswith("linux"):
            snap = _linux_memory_status()
    except Exception as exc:  # noqa: BLE001
        snap = {"error": f"{type(exc).__name__}: {exc}"}
    if not snap:
        snap = {}
        try:
            snap["total_mb"] = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // MB
            snap["source"] = "sysconf"
        except (AttributeError, ValueError, OSError):
            pass
    snap.setdefault("total_mb", None)
    snap.setdefault("available_mb", None)
    snap["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return snap


def format_memory(snap):
    """One line for the diagnostics, e.g. 'total 16000 MB, available 7000 MB, commit ...'."""
    if not snap:
        return "unknown"

    def mb(v):
        return "?" if v is None else f"{v} MB"

    parts = [f"total {mb(snap.get('total_mb'))}", f"available {mb(snap.get('available_mb'))}"]
    if "commit_limit_mb" in snap:
        parts.append(f"commit limit {mb(snap.get('commit_limit_mb'))}, "
                     f"commit available {mb(snap.get('commit_available_mb'))}")
    if "free_mb" in snap:
        parts.append(f"free {mb(snap.get('free_mb'))}")
    if "memory_load_percent" in snap:
        parts.append(f"load {snap['memory_load_percent']} %")
    if "error" in snap:
        parts.append(f"error {snap['error']}")
    return ", ".join(parts) + f" ({snap.get('source', '?')}, {snap.get('time', '?')})"


# ------------------------------------------------------- PySCF memory limit

NORMAL_MEMORY = {"fraction": 0.50, "min_mb": 500, "max_mb": 4000}
SAFE_MEMORY = {"fraction": 0.25, "min_mb": 300, "max_mb": 2000}
# set in the worker (jobs._worker_main) to the value chosen when the worker started
WORKER_MEMORY_ENV = "ORBITUS_MAX_MEMORY_MB"


def usable_memory_mb(snap, platform=None):
    """The memory PySCF may plan with: the available physical memory; on Windows the
    smaller of that and the available commit (a malloc fails there once the commit
    limit is reached, even with physical memory free). None if unknown."""
    platform = platform or sys.platform
    snap = snap or {}
    vals = [snap.get("available_mb")]
    if platform == "win32":
        vals.append(snap.get("commit_available_mb"))
    vals = [v for v in vals if isinstance(v, (int, float)) and v > 0]
    return min(vals) if vals else None


def pyscf_memory_limit_mb(safe=False, available_mb="auto"):
    """PySCF's max_memory (MB): normal clamp(50 % of the usable memory, 500, 4000),
    safe clamp(25 %, 300, 2000); 4000 / 2000 when it is unknown. ``available_mb``
    "auto" = usable_memory_mb(memory_snapshot())."""
    p = SAFE_MEMORY if safe else NORMAL_MEMORY
    if available_mb == "auto":
        available_mb = usable_memory_mb(memory_snapshot())
    try:
        avail = float(available_mb)
    except (TypeError, ValueError):
        avail = None
    if avail is None or avail <= 0:
        return p["max_mb"]
    return int(min(p["max_mb"], max(p["min_mb"], p["fraction"] * avail)))


# ---------------------------------------------------------- worker threads
#
# PySCF 2.15.0, pyscf/lib/vhf/nr_direct.c, CVHFnr_direct_drv (and CVHFnr_direct_drv_lim):
#   l.407-408  "// up to 3.2 GB per thread."
#              size_limit = (400000000 - di*di*di*di*ncomp - cache_size) / n_dm;
#   l.414      #pragma omp parallel  -> every OpenMP thread calls CVHFallocate_JKArray
#   l.255-259  malloc(sizeof(double) * (size_limit + 136*136)); on failure
#              fprintf(stderr, "malloc(%zu) failed in CVHFallocate_JKArray\n"); exit(1);
# i.e. about 3.2 GB per thread whatever the molecule size. The RHF gradient (geometry
# optimisation) goes through it (grad/rhf.py -> _vhf.direct_mapdm). macOS / Linux only
# reserve that memory; on Windows the heap commits it at once against the commit limit
# (RAM + page file), so a 16-thread laptop asked for ~51 GB and PySCF called exit(1).
# The worker therefore sizes OMP_NUM_THREADS (when it is the app's default) from the
# commit available when it starts. Measured on the 4-vCPU GitHub runner (2026-12-16,
# methane / STO-3G gradient): peak commit 3650 MiB with 1 thread, 6965 MiB with 2, i.e.
# 3.24 GiB per thread; the gradient ran with 1, 2, 4 and 16 threads there. The
# available commit is the system's: a Job Object's per-process limit is not seen.
JK_GIB_PER_THREAD = 3.3          # 3.2 GB buffer + PySCF's OpenBLAS buffers per thread
COMMIT_RESERVE_GIB = 2.0         # the rest of the worker (Python, numpy, PySCF, integrals)
THREAD_CAP = 4
UNKNOWN_COMMIT_THREADS = 2       # when the available commit cannot be read
LOW_COMMIT_WARN_GIB = 5.3        # below: 1 thread is all that fits; warn in the log
THREAD_DEFAULTS_ENV = "ORBITUS_THREAD_DEFAULTS"   # NAME=value pairs the app set itself
GIB = 1024 ** 3


def commit_threads(avail_commit_bytes, cpus):
    """OpenMP threads for a worker: clamp(floor((avail - 2.0 GiB) / 3.3 GiB), 1,
    min(4, max(1, cpus // 2))); 2 when the available commit is unknown."""
    cap = min(THREAD_CAP, max(1, (cpus or 1) // 2))
    if avail_commit_bytes is None:
        return min(UNKNOWN_COMMIT_THREADS, cap)
    try:
        n = int((float(avail_commit_bytes) - COMMIT_RESERVE_GIB * GIB) // (JK_GIB_PER_THREAD * GIB))
    except (TypeError, ValueError):
        return min(UNKNOWN_COMMIT_THREADS, cap)
    return max(1, min(cap, n))


def thread_count(value):
    """'4' -> 4, '4,2' (libgomp's nested form) -> 4; unset, empty, not a number or < 1 -> None."""
    from . import _thread_count
    return _thread_count(value)


def app_thread_defaults(environ=None):
    """The thread variables whose current value is the app's own default (not the user's):
    recorded in $ORBITUS_THREAD_DEFAULTS as NAME=value and still equal to that value."""
    from . import _recorded_defaults
    environ = os.environ if environ is None else environ
    return set(_recorded_defaults(environ))


def worker_thread_plan(platform, environ, snap, cpus, safe, thread_vars):
    """What a worker sets before numpy / PySCF load -> (updates, info).

    safe mode: every variable of ``thread_vars`` = 1. Windows, OMP_NUM_THREADS the app's
    default, or unset / empty / not a positive count (never left to the library, which
    would start one thread per CPU): commit_threads(available commit). Otherwise nothing
    changes (a user's own value, or macOS / Linux)."""
    snap = snap or {}
    avail_mb = snap.get("commit_available_mb")
    apps = app_thread_defaults(environ)
    user_n = thread_count(environ.get("OMP_NUM_THREADS"))
    updates = {}
    if safe:
        updates = {v: "1" for v in thread_vars}
        source = "safe"
    elif platform == "win32" and ("OMP_NUM_THREADS" in apps or user_n is None):
        n = commit_threads(None if avail_mb is None else avail_mb * MB, cpus)
        updates = {"OMP_NUM_THREADS": str(n)}
        source = "commit" if avail_mb is not None else "commit_unknown"
    elif user_n is not None:
        source = "app" if "OMP_NUM_THREADS" in apps else "user"
    else:
        source = "library"
    omp_n = thread_count(updates["OMP_NUM_THREADS"]) if "OMP_NUM_THREADS" in updates else user_n
    low = platform == "win32" and avail_mb is not None and avail_mb * MB < LOW_COMMIT_WARN_GIB * GIB
    return updates, {"omp_threads": omp_n, "thread_source": source, "commit_available_mb": avail_mb,
                     "available_mb": snap.get("available_mb"), "cpus": cpus, "low_commit": low}


def thread_plan_text(info, platform=None):
    """The Japanese log lines of a worker's thread choice (the first events of a worker).

    macOS outside safe mode: none. PySCF's macOS wheels are built without OpenMP
    (lib.num_threads() is always 1), so "N threads" would be untrue there."""
    platform = platform or sys.platform
    if platform == "darwin" and info.get("thread_source") != "safe":
        return []
    cpus = info.get("cpus") or "?"
    if platform == "win32" and info.get("commit_available_mb") is not None:
        mem = f"仮想メモリの空き {info['commit_available_mb'] / 1024:.1f} GB，CPU {cpus} 個"
    elif info.get("available_mb") is not None:
        mem = f"メモリの空き {info['available_mb'] / 1024:.1f} GB，CPU {cpus} 個"
    else:
        mem = f"CPU {cpus} 個"
    n = info.get("omp_threads")
    src = info.get("thread_source")
    if src == "safe":
        lines = [f"この計算は安全モード（1 スレッド）で実行します（{mem}）．"]
    elif n:
        note = "，OMP_NUM_THREADS の設定による" if src == "user" else ""
        lines = [f"この計算は {n} スレッドで実行します（{mem}{note}）．"]
    else:
        lines = [f"この計算のスレッド数は，計算ライブラリの既定のままです（{mem}）．"]
    if info.get("low_commit"):
        lines.append("警告: 仮想メモリの空きが少なくなっています．計算が途中で止まることがあります．"
                     "ほかのアプリを閉じるか，システムドライブ（C:）の空き容量を増やしてください"
                     "（空きが少ないと Windows はページファイルを大きくできません）．")
    return lines


def worker_memory_limit_mb(safe, snap, platform=None, omp_threads=None):
    """PySCF's max_memory for a worker. Windows: from the usable memory left after the
    direct-J/K buffers of its OpenMP threads (usable - threads x 3.3 GiB, then the
    fraction and clamps of pyscf_memory_limit_mb), so the two budgets together stay
    within the commit available at the start (except when the lower clamp, 500 / 300 MB,
    applies). Other platforms: pyscf_memory_limit_mb(usable) unchanged (they only
    reserve the J/K buffers)."""
    platform = platform or sys.platform
    usable = usable_memory_mb(snap, platform)
    if platform == "win32" and usable is not None:
        threads = 1 if safe else max(1, omp_threads or 1)
        usable = max(1.0, usable - threads * JK_GIB_PER_THREAD * 1024)   # > 0: the lower clamp, not "unknown"
    return pyscf_memory_limit_mb(safe, usable)


def max_memory_mb():
    """max_memory for a Mole: the worker's value (fixed at its start), else the normal limit."""
    v = os.environ.get(WORKER_MEMORY_ENV)
    if v:
        try:
            if int(v) > 0:
                return int(v)
        except ValueError:
            pass
    return pyscf_memory_limit_mb(False)


# --------------------------------------------------------------- exit codes

# Windows NTSTATUS values (unsigned) -> (class, name, Japanese explanation)
_NTSTATUS = {
    0xC0000005: ("crash", "STATUS_ACCESS_VIOLATION",
                 "ネイティブのライブラリが不正なメモリにアクセスしました"),
    0xC000001D: ("crash", "STATUS_ILLEGAL_INSTRUCTION",
                 "この CPU で実行できない命令に出会いました"),
    0xC00000FD: ("crash", "STATUS_STACK_OVERFLOW", "スタックがあふれました"),
    0xC0000409: ("crash", "STATUS_STACK_BUFFER_OVERRUN, fail-fast / abort",
                 "ライブラリがエラーを検出して処理を強制的に打ち切りました"),
    0xC0000017: ("memory", "STATUS_NO_MEMORY", "メモリを確保できませんでした"),
    0xC000012D: ("memory", "STATUS_COMMITMENT_LIMIT",
                 "Windows のメモリの割り当て上限（仮想メモリを含む）に達しました"),
    0xC0000135: ("crash", "STATUS_DLL_NOT_FOUND",
                 "必要な DLL が見つかりませんでした（インストールが壊れている可能性があります）"),
    0xC0000142: ("crash", "STATUS_DLL_INIT_FAILED",
                 "DLL の初期化に失敗しました（メモリやインストールの問題の可能性があります）"),
    0xC000013A: ("killed", "STATUS_CONTROL_C_EXIT", "Ctrl+C などで中断されました"),
    0xC0000374: ("crash", "STATUS_HEAP_CORRUPTION", "ヒープ（メモリの管理領域）が壊れていることが検出されました"),
    0xE06D7363: ("crash", "uncaught C++ exception",
                 "ネイティブのライブラリで C++ の例外が処理されないまま残りました"),
    0x40000015: ("crash", "STATUS_FATAL_APP_EXIT, abort", "ライブラリがエラーを検出して処理を打ち切りました (abort)"),
    0xC000007B: ("crash", "STATUS_INVALID_IMAGE_FORMAT",
                 "DLL が壊れているか形式が違います（インストールが壊れている可能性があります）"),
}

# POSIX signals by name (the numbers differ between macOS and Linux, e.g. SIGBUS 10 / 7)
_SIGNALS = {
    "SIGKILL": ("killed", "OS またはほかのプログラムに強制終了されました"),
    "SIGTERM": ("killed", "終了の指示を受けて止まりました"),
    "SIGINT": ("killed", "Ctrl+C などで中断されました"),
    "SIGSEGV": ("crash", "ネイティブのライブラリが不正なメモリにアクセスしました"),
    "SIGBUS": ("crash", "ネイティブのライブラリが不正なメモリにアクセスしました (bus error)"),
    "SIGABRT": ("crash", "ライブラリがエラーを検出して処理を打ち切りました (abort)"),
    "SIGILL": ("crash", "この CPU で実行できない命令に出会いました"),
    "SIGFPE": ("crash", "数値演算の例外で止まりました"),
}
# signal numbers that are the same on macOS and Linux, used when decoding for another platform
_POSIX_COMMON = {9: "SIGKILL", 15: "SIGTERM", 2: "SIGINT", 11: "SIGSEGV", 6: "SIGABRT", 4: "SIGILL", 8: "SIGFPE"}

_SMALL = {
    1: ("crash", "exit code 1", "ライブラリがエラーで処理を終了しました (exit(1))"),
    3: ("crash", "abort", "ライブラリがエラーを検出して処理を打ち切りました (abort)"),
}
# Windows: exit(1) of a library, Task Manager's "End task" and a failure while
# multiprocessing starts the worker all give 1
_WIN_EXIT1_JA = "ライブラリが処理を終了させたか，プロセスが外部から終了されました"
_MAC_SIGKILL_JA = "OS によってプロセスが終了されました．メモリ不足はその原因の一つとして考えられます"


def _signal_name(n, platform):
    if platform == sys.platform:
        try:
            import signal
            return signal.Signals(n).name
        except Exception:  # noqa: BLE001
            pass
    if platform == "darwin" and n == 10 or platform.startswith("linux") and n == 7:
        return "SIGBUS"
    return _POSIX_COMMON.get(n, f"signal {n}")


# names carry no parentheses: they appear inside （…） in the job's error message
def decode_exit_code(code, platform=None):
    """``Process.exitcode`` -> {"class", "name", "ja", "code", "hex"}.

    Classes: memory, crash, killed, unknown. Windows NTSTATUS values may come as
    unsigned (3221225477) or signed (-1073741819) ints; small negative values are
    POSIX signals (multiprocessing reports a process killed by signal N as -N; on
    Windows its own terminate() also reports -15)."""
    platform = platform or sys.platform
    out = {"code": code, "hex": None, "class": "unknown", "name": "unknown", "ja": "原因は分かりません"}
    if code is None:
        out.update(name="no exit code", ja="終了コードが得られませんでした")
        return out
    try:
        code = int(code)
    except (TypeError, ValueError):
        return out
    out["code"] = code
    u = code & 0xFFFFFFFF
    if not -64 <= code < 0:              # no hex for POSIX signals
        out["hex"] = f"0x{u:08X}"
    if u in _NTSTATUS:
        cls, name, ja = _NTSTATUS[u]
    elif -64 <= code < 0:
        name = _signal_name(-code, platform)
        cls, ja = _SIGNALS.get(name, ("crash", f"シグナル {-code} ({name}) で止まりました"))
        if name == "SIGKILL" and platform == "darwin":
            ja = _MAC_SIGKILL_JA
    elif code in _SMALL:
        cls, name, ja = _SMALL[code]
        if code == 1 and platform == "win32":
            ja = _WIN_EXIT1_JA
    elif code == 0:
        cls, name, ja = "unknown", "exit code 0 without a result", "結果を返さずに終了しました"
    elif u >= 0xC0000000:
        cls, name, ja = "crash", f"NTSTATUS 0x{u:08X}", f"Windows の例外 0x{u:08X} で止まりました"
    else:
        cls, name, ja = "unknown", f"exit code {code}", f"終了コード {code} で止まりました"
    out.update({"class": cls, "name": name, "ja": ja})
    return out


# ------------------------------------------------- allocation failures in text

JK_ALLOC_PATTERN = re.compile(r"failed in CVHFallocate_JKArray")
ALLOC_FAILURE_PATTERN = re.compile(
    r"malloc\(\d*\) failed|Memory allocation still failed|too many memory regions|MemoryError|"
    r"bad_alloc|Cannot allocate memory|not enough memory|paging file",
    re.IGNORECASE)


def allocation_failure(text):
    """'jk' (PySCF's direct-J/K buffer), 'other' (another allocation failure) or None."""
    if not text:
        return None
    if JK_ALLOC_PATTERN.search(text):
        return "jk"
    if ALLOC_FAILURE_PATTERN.search(text):
        return "other"
    return None


# ------------------------------------------------------------------ app log

LOG_DIR_ENV = "ORBITUS_LOG_DIR"       # tests / self-test: write the log elsewhere
LOG_MAX_BYTES = 2 * MB


def log_dir():
    """The folder of the persistent log (the same one packaging/launcher.py uses):
    Windows %LOCALAPPDATA%\\OrbiTUS\\logs, macOS ~/Library/Logs/OrbiTUS,
    others ~/.cache/OrbiTUS; $ORBITUS_LOG_DIR overrides it."""
    d = os.environ.get(LOG_DIR_ENV)
    if d:
        return d
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "OrbiTUS", "logs")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Logs/OrbiTUS")
    return os.path.expanduser("~/.cache/OrbiTUS")


def log_path():
    return os.path.join(log_dir(), "orbitus.log")


def append_log(text):
    """Append a time-stamped block to orbitus.log; returns the path or None (never raises).
    Above LOG_MAX_BYTES the file is renamed to orbitus.log.old first (best effort: on
    Windows the frozen app keeps the file open as its stderr, then the rename fails)."""
    try:
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            if os.path.getsize(path) > LOG_MAX_BYTES:
                os.replace(path, path + ".old")
        except OSError:
            pass
        with open(path, "a", encoding="utf-8", errors="replace") as f:
            f.write(f"===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n{text.rstrip()}\n\n")
        return path
    except Exception:  # noqa: BLE001
        return None


def append_log_line(text):
    """One time-stamped line in orbitus.log (e.g. the app start); never raises."""
    try:
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8", errors="replace") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text.strip()}\n")
        return path
    except Exception:  # noqa: BLE001
        return None


def read_tail(path, limit=4000):
    """The last ``limit`` characters of a text file, or ''. Decoded as UTF-8 (errors=
    "replace") with CRLF and lone CR normalised to LF, counted after that: on Windows
    Python and C stdio write text files (the app log, the worker's capture file) with
    CRLF. Reads backwards in growing chunks until it has enough characters."""
    if not path or limit <= 0:
        return ""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            want = 4 * limit + 8
            while True:
                start = max(0, size - want)
                f.seek(start)
                data = f.read(size - start)
                text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
                # a cut inside a UTF-8 sequence gives up to 3 replacement characters at the
                # start: keep a margin so that they are never part of the answer
                if start == 0 or len(text) >= limit + 4:
                    break
                want *= 2
        return text[-limit:]
    except Exception:  # noqa: BLE001
        return ""
