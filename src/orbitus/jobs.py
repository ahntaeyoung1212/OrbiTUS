"""Background jobs: one at a time, each in a fresh process.

The worker is started with the multiprocessing "spawn" context (the same on
macOS and Windows, and compatible with a PyInstaller-frozen app as long as
``multiprocessing.freeze_support()`` is called first in ``__main__``). Messages
come back through a one-way ``multiprocessing.Pipe``; cancelling terminates the
process. A worker that dies without an answer (crash, out of memory, killed)
becomes status "error" with a readable message.

Each job gets its own scratch folder (PYSCF_TMPDIR: PySCF's chkfile and HDF5
scratch files), removed by the parent when the worker has ended. A terminated
worker cannot clean up after itself, and on Windows PySCF deletes its temporary
files only at interpreter exit (lib.NamedTemporaryFile forces delete=False there).

0.2.4:

- The payload travels as pickled bytes and is unpickled only after the worker
  has set its environment, so nothing (a numpy array in the payload) loads numpy /
  OpenBLAS before the thread variables are in place.
- The worker sends fd 1 / fd 2 (and faulthandler; on Windows also the C runtime's
  stdout / stderr streams) to ``worker-output-N.txt`` in the scratch folder before
  numpy / PySCF are imported. Its first event states the thread count (on Windows
  sized from the available commit, see sysinfo.worker_thread_plan).
- One-way pipe instead of a queue: the parent closes its copy of the writing end,
  so a worker that dies (even in the middle of a message) gives EOF to the reader
  instead of a parent blocked forever.
- A worker that dies without an answer: the parent decodes the exit code, reads the
  tail of the capture file, takes memory snapshots and appends the report to the app
  log. On the first such death the job runs once more in *safe mode* (1 thread for
  every BLAS / OpenMP runtime, a lower PySCF max_memory). If the retry answers, safe
  mode stays on for the rest of the app session; if it dies too, the job ends with
  ``worker_died`` and the reports of both attempts.
- A new job waits until the previous worker process has really ended.

0.3.0: what a job kind runs comes from the registry (``jobkinds.py``, filled by
``features.load_all()``). The parent passes the kind's ``"package.module:function"`` to the
worker, so every registered kind, old or new, goes through the machinery above. The interface
language of the server travels the same way (``options["language"]``, orbitus/i18n.py).
"""

from __future__ import annotations

import faulthandler
import itertools
import multiprocessing as mp
import multiprocessing.connection as mp_connection
import os
import pickle
import platform as platform_mod
import shutil
import sys
import tempfile
import threading
import time
import traceback

from . import THREAD_VARS, __version__, i18n, jobkinds, sysinfo
from .i18n import Text, tr

_CTX = mp.get_context("spawn")

SAFE_MODE_ENV = "ORBITUS_SAFE_MODE"          # "1" inside a safe-mode worker
CAPTURE_TAIL_CHARS = 4000
PREVIOUS_JOB_WAIT_S = 10.0                   # a new job waits this long for the last job's watcher to finish
CANCEL_WAIT_S = 10.0                         # cancel() waits this long for the watcher to stop the worker
MESSAGE_KINDS = ("event", "result", "error")

# ------------------------------------------------------------------ worker

_capture_file = None                          # kept open for faulthandler
_worker_conn = None                           # the worker's end of the pipe (tests write to it)
_send_lock = threading.Lock()


# C runtime instances whose stdout / stderr the capture re-points (Windows). A DLL that
# writes with fprintf(stderr, ...) uses the streams of the C runtime it is linked to.
# PySCF's DLLs (libcvhf, libgomp, its libopenblas) and python312.dll all import the
# api-ms-win-crt-* API set, i.e. one UCRT instance; a PyInstaller bundle also ships an
# app-local _internal\ucrtbase.dll, and loading a runtime BY NAME (the old
# ctypes.CDLL("ucrtbase")) can create a second instance with its own FILE and fd tables
# and re-point the wrong one. So the instances are taken only from the module list,
# by handle; nothing here loads a C runtime by name.
#
# Conservative rules (this runs in every Windows worker):
# - only UCRT instances are re-pointed; msvcrt.dll (no library of ours writes through
#   it) is listed as present, not touched;
# - a stream is re-opened only when it has no descriptor (_fileno < 0, the windowed
#   app): _wfreopen closes the stream's fd and its OS handle, and after os.dup2 another
#   instance may still hold a handle value that now belongs to something else;
# - every call into an instance runs under a per-thread no-op invalid-parameter
#   handler of that instance (restored afterwards); without that setter
#   _get_osfhandle is not called at all;
# - never in safe mode (a retry must not run the same native code again).
CRT_MODULE_NAMES = ("ucrtbase.dll", "ucrtbased.dll", "msvcrt.dll")
UCRT_MODULE_NAMES = ("ucrtbase.dll", "ucrtbased.dll")
_IONBF = 0x0004                 # stdio.h (UCRT)
_capture_path = None
_crt_handled = {}               # module handle (int) -> note, so no instance is handled twice
_iph_keepalive = []


def crt_instances(modules, handled=()):
    """[(handle, path)] of the C runtime modules in ``modules`` ([(handle, path)]) that
    are not in ``handled`` (pure; the base name is compared case-insensitively)."""
    import ntpath
    out = []
    for handle, path in modules:
        if handle in handled:
            continue
        if ntpath.basename(str(path)).lower() in CRT_MODULE_NAMES:
            out.append((handle, path))
    return out


def stream_decision(fd, osf, capture_handle):
    """What to do with one stream (pure): 'reopen' (no descriptor), 'capture' (its OS
    handle is already the capture file), 'other' (open on another handle) or
    'unchecked' (open, handle not checked)."""
    if fd is None or fd < 0:
        return "reopen"
    if osf is None or capture_handle is None:
        return "unchecked"
    return "capture" if osf == capture_handle else "other"


def format_crt_notes(stage, entries):
    """One header line: '<stage>: <path>: <note>; <path>: <note>' or '<stage>: none new'."""
    if not entries:
        return f"C runtimes {stage}: none new"
    return f"C runtimes {stage}: " + "; ".join(f"{path}: {note}" for path, note in entries)


def _loaded_modules():
    """[(handle, full path)] of the modules loaded in this process (Windows)."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.GetCurrentProcess.argtypes = []
    k32.K32EnumProcessModules.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                                          wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    k32.K32EnumProcessModules.restype = wintypes.BOOL
    k32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR, wintypes.DWORD]
    k32.GetModuleFileNameW.restype = wintypes.DWORD
    proc = k32.GetCurrentProcess()
    n = 512
    for _ in range(4):
        arr = (ctypes.c_void_p * n)()
        needed = wintypes.DWORD(0)
        if not k32.K32EnumProcessModules(proc, arr, ctypes.sizeof(arr), ctypes.byref(needed)):
            raise OSError(f"K32EnumProcessModules failed ({ctypes.get_last_error()})")
        count = needed.value // ctypes.sizeof(ctypes.c_void_p)
        if count <= n:
            break
        n = count + 64
    out = []
    buf = ctypes.create_unicode_buffer(32768)
    for h in arr[:min(count, n)]:
        if not h:
            continue
        length = k32.GetModuleFileNameW(h, buf, len(buf))
        out.append((int(h), buf.value[:length] if length else f"<module 0x{int(h):x}>"))
    return out


_STREAM_NOTES = {"capture": "already the capture file", "other": "kept (open on another handle)",
                 "unchecked": "kept (open; handle not checked: no invalid-parameter handler setter)"}


def _repoint_crt(handle, path, capture):
    """Apply the rules above to the C runtime instance ``handle`` (already loaded; bound
    by its handle, never loaded by name). Returns a note."""
    import ntpath
    if ntpath.basename(str(path)).lower() not in UCRT_MODULE_NAMES:
        return "present, not re-pointed"
    import ctypes
    import msvcrt as py_msvcrt
    lib = ctypes.CDLL(path, handle=handle)       # binds the loaded instance; loads nothing
    IPH = ctypes.CFUNCTYPE(None, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                           ctypes.c_uint, ctypes.c_size_t)
    quiet = IPH(lambda *a: None)
    _iph_keepalive.append(quiet)     # never freed while an instance might still call it
    try:
        setter = lib._set_thread_local_invalid_parameter_handler
        setter.argtypes = [IPH]
        setter.restype = ctypes.c_void_p
    except AttributeError:
        setter = None
    acrt = lib.__acrt_iob_func
    acrt.argtypes = [ctypes.c_uint]
    acrt.restype = ctypes.c_void_p
    fileno = lib._fileno
    fileno.argtypes = [ctypes.c_void_p]
    fileno.restype = ctypes.c_int
    get_osf = lib._get_osfhandle
    get_osf.argtypes = [ctypes.c_int]
    get_osf.restype = ctypes.c_ssize_t
    wfreopen = lib._wfreopen
    wfreopen.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p]
    wfreopen.restype = ctypes.c_void_p
    setvbuf = lib.setvbuf
    setvbuf.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_size_t]
    setvbuf.restype = ctypes.c_int
    notes = []
    old = setter(quiet) if setter is not None else None
    try:
        for idx in (1, 2):
            try:
                stream = acrt(idx)
                if not stream:
                    notes.append(f"stream {idx}: none")
                    continue
                fd = fileno(stream)
                osf = None
                if fd >= 0 and setter is not None:
                    osf = get_osf(fd)
                try:
                    mine = py_msvcrt.get_osfhandle(idx)
                except OSError:
                    mine = None
                what = stream_decision(fd, osf, mine)
                if what != "reopen":
                    notes.append(f"stream {idx}: fd {fd}, {_STREAM_NOTES[what]}")
                    continue
                new = wfreopen(capture, "a", stream)
                if not new:
                    notes.append(f"stream {idx}: fd {fd}, _wfreopen failed")
                    continue
                setvbuf(new, None, _IONBF, 0)
                notes.append(f"stream {idx}: fd {fd} -> reopened (fd {fileno(new)})")
            except Exception as exc:  # noqa: BLE001
                notes.append(f"stream {idx}: {type(exc).__name__}: {exc}")
    finally:
        if setter is not None:
            try:
                setter(ctypes.cast(old, IPH) if old else IPH())
            except Exception:  # noqa: BLE001
                pass
    if setter is None:
        notes.append("no _set_thread_local_invalid_parameter_handler")
    return ", ".join(notes)


def _capture_crt_streams(stage):
    """Windows: re-point stdout / stderr of every C runtime instance loaded now and not
    handled before; returns the header line. Never raises."""
    if sys.platform != "win32" or not _capture_path:
        return None
    try:
        new = crt_instances(_loaded_modules(), _crt_handled)
    except Exception as exc:  # noqa: BLE001
        return f"C runtimes {stage}: module list failed ({type(exc).__name__}: {exc})"
    entries = []
    for handle, path in new:
        try:
            note = _repoint_crt(handle, path, _capture_path)
        except Exception as exc:  # noqa: BLE001
            note = f"failed ({type(exc).__name__}: {exc})"
        _crt_handled[handle] = note
        entries.append((path, note))
    return format_crt_notes(stage, entries)


def _note_to_capture(line):
    """Append a bracketed line to the capture file (after the start, e.g. later C runtimes)."""
    if _capture_file is None or not line:
        return
    try:
        _capture_file.write(f"[OrbiTUS worker: {line}]\n".encode("utf-8", "replace"))
    except Exception:  # noqa: BLE001
        pass


def _start_capture(path, safe=False):
    """Send fd 1 / fd 2 of this process to ``path`` and enable faulthandler on it.

    Best effort, never raises. In the frozen windowed Windows app fd 1 / 2 may not
    exist; os.dup2 creates them, SetStdHandle points the Win32 standard handles at
    the file, and the stdout / stderr streams of every C runtime instance loaded so
    far are reopened onto it (_capture_crt_streams; again after PySCF is loaded). Python-level sys.stdout / sys.stderr are replaced
    only when they are missing or os.devnull (the frozen launcher's placeholder in
    a worker); a real stream already writes to fd 1 / 2 and so ends up in the file."""
    global _capture_file, _capture_path
    if not path:
        return False
    try:
        f = open(path, "ab", buffering=0)
    except Exception:  # noqa: BLE001
        return False
    _capture_file = f
    _capture_path = path
    notes = []
    for target in (1, 2):
        try:
            os.dup2(f.fileno(), target)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"dup2 {target}: {type(exc).__name__}: {exc}")
    if sys.platform == "win32":
        try:
            import ctypes
            import msvcrt
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.SetStdHandle.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
            k32.SetStdHandle.restype = ctypes.c_int
            for std, fd in ((0xFFFFFFF5, 1), (0xFFFFFFF4, 2)):   # STD_OUTPUT_HANDLE (-11), STD_ERROR_HANDLE (-12)
                try:
                    k32.SetStdHandle(std, msvcrt.get_osfhandle(fd))
                except Exception as exc:  # noqa: BLE001
                    notes.append(f"SetStdHandle {fd}: {exc}")
        except Exception as exc:  # noqa: BLE001
            notes.append(f"SetStdHandle: {exc}")
        if safe:
            notes.append("C runtimes: not re-pointed in safe mode")
        else:
            line = _capture_crt_streams("at start")
            if line:
                notes.append(line)
    for name, fd in (("stdout", 1), ("stderr", 2)):
        try:
            cur = getattr(sys, name)
            if cur is None or getattr(cur, "name", None) == os.devnull:
                setattr(sys, name, open(fd, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False))
        except Exception:  # noqa: BLE001
            pass
    try:
        faulthandler.enable(file=f, all_threads=True)
    except Exception:  # noqa: BLE001
        pass
    try:
        f.write(f"[OrbiTUS worker pid {os.getpid()}, {time.strftime('%Y-%m-%d %H:%M:%S')}"
                f"{'; ' + '; '.join(notes) if notes else ''}]\n".encode())
    except Exception:  # noqa: BLE001
        pass
    return True


def _apply_worker_env(safe):
    """Thread counts and the PySCF memory limit of this worker, before numpy / PySCF
    load (nothing in the process arguments imports them: the payload is still bytes).
    Returns the figures for the log."""
    numpy_preloaded = "numpy" in sys.modules
    snap = sysinfo.memory_snapshot()
    updates, plan = sysinfo.worker_thread_plan(sys.platform, os.environ, snap, os.cpu_count(), safe, THREAD_VARS)
    os.environ.update(updates)
    if safe:
        os.environ[SAFE_MODE_ENV] = "1"
    else:
        os.environ.pop(SAFE_MODE_ENV, None)
    limit = sysinfo.worker_memory_limit_mb(safe, snap, sys.platform, plan.get("omp_threads"))
    os.environ[sysinfo.WORKER_MEMORY_ENV] = str(limit)
    os.environ["PYSCF_MAX_MEMORY"] = str(limit)       # read by pyscf.__config__ at import (CrystOD's Moles too)
    return dict(plan, safe_mode=bool(safe), max_memory_mb=limit,
                threads={v: os.environ.get(v) for v in THREAD_VARS},
                numpy_preloaded=numpy_preloaded, pyscf_preloaded="pyscf" in sys.modules)


def _resolve_runner(spec):
    """"package.module:function" -> the function (a registered kind's runner, or the tests' own)."""
    return jobkinds.resolve_runner(str(spec))


def _send(conn, msg):
    with _send_lock:
        conn.send(msg)


def _worker_main(kind, payload_bytes, conn, tmpdir=None, options=None):
    """Entry point of the worker process (must stay importable at module level).

    ``payload_bytes``: the pickled payload (unpickled here after the environment is
    set). ``conn``: the writing end of a one-way pipe. ``options`` (0.2.4):
    ``safe_mode`` (1 thread per BLAS / OpenMP runtime, lower max_memory), ``capture``
    (file for fd 1 / 2 and faulthandler), ``attempt``, ``kind_runner`` (0.3.0: the
    "module:function" of the job kind, looked up in the registry by the parent; without it
    the kind is looked up here after ``features.load_all()``), ``runner`` (the same form;
    used by the tests to inject a job instead of the kind's code, the server never sets it),
    ``language`` (set first, before anything can produce a text).

    The feature modules and the runner's module are imported here, after the environment is
    set, so registrations made at import (settings, mean-field hooks) apply in the worker."""
    global _worker_conn
    _worker_conn = conn
    options = options or {}
    i18n.set_language(i18n.normalize(options.get("language")) or i18n.DEFAULT_LANGUAGE)
    _start_capture(options.get("capture"), bool(options.get("safe_mode")))
    t0 = time.perf_counter()
    try:
        info = _apply_worker_env(bool(options.get("safe_mode")))
    except Exception as exc:  # noqa: BLE001
        info = {"error": f"{type(exc).__name__}: {exc}"}
    if tmpdir:
        # read by pyscf.__config__ at import time (nothing has imported PySCF yet)
        os.environ["PYSCF_TMPDIR"] = tmpdir

    def emit(type_, **fields):
        fields["type"] = type_
        fields["t"] = round(time.perf_counter() - t0, 3)
        _send(conn, ("event", fields))

    try:
        try:
            lines = sysinfo.thread_plan_text(info)
        except Exception:  # noqa: BLE001
            lines = [tr("この計算のスレッド数を決められませんでした．",
                        "The number of threads for this calculation could not be determined.")]
        th = info.get("threads") or {}
        commit = info.get("commit_available_mb")
        english = (f"worker: attempt {options.get('attempt', 1)}, "
                   f"{'safe mode' if info.get('safe_mode') else 'normal mode'}, "
                   f"threads {', '.join(f'{k}={v}' for k, v in th.items() if v is not None) or 'library defaults'}"
                   f" ({info.get('thread_source', '?')}), PySCF max_memory {info.get('max_memory_mb')} MB, "
                   f"available commit {f'{commit} MiB' if commit is not None else 'unknown'}, "
                   f"logical CPUs {os.cpu_count()}, numpy loaded before: {info.get('numpy_preloaded')}")
        # the first log event carries the worker's figures (worker=info); on macOS outside
        # safe mode there is no Japanese thread line, so the English line carries them
        if lines:
            emit("log", text=lines[0], worker=info)
            for line in lines[1:]:
                emit("log", text=line, warning=True)
            emit("log", text=english)
        else:
            emit("log", text=english, worker=info)
        emit("stage", text=tr("計算の準備中…", "Preparing the calculation…"))
        payload = pickle.loads(payload_bytes) if isinstance(payload_bytes, (bytes, bytearray)) else payload_bytes
        if options.get("runner"):
            out = _resolve_runner(options["runner"])(payload, emit)
            _send(conn, ("result", out))
            return
        if sys.platform == "win32" and _capture_path and not options.get("safe_mode"):
            # PySCF's DLLs load with pyscf.scf (libcvhf through scf._vhf); handle any C
            # runtime instance that appeared since the start of the capture. An import
            # error here is only noted: the job imports PySCF again and reports it normally.
            try:
                import pyscf.scf  # noqa: F401
            except BaseException as exc:  # noqa: BLE001
                _note_to_capture(f"PySCF preload failed: {type(exc).__name__}: {exc}")
            _note_to_capture(_capture_crt_streams("after loading PySCF"))
        from . import features
        features.load_all()
        runner = options.get("kind_runner")
        if runner is None:
            jk = jobkinds.get(kind)
            runner = jk.runner if jk is not None else None
        if runner is None:
            raise ValueError(f"unknown job kind {kind}")
        out = _resolve_runner(runner)(payload, emit)
        _send(conn, ("result", out))
    except BaseException as exc:  # noqa: BLE001
        code = getattr(exc, "code", None)
        message = getattr(exc, "message", None)
        if not isinstance(code, str) or not str(message or ""):
            code, message = "calc_failed", tr(
                "計算中にエラーが起きました．設定（基底，電荷，スピン）や構造を確認してください．",
                "An error occurred during the calculation. Check the settings (basis set, charge, spin) and the structure.")
        detail = getattr(exc, "detail", "") or ""
        tb = traceback_text(exc, 8)
        try:
            _send(conn, ("error", {"code": code, "message": str(message),
                                   "detail": (detail + "\n" if detail else "") + tb}))
        except Exception:  # noqa: BLE001  (the parent is gone, or the pipe broke)
            pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


# ---------------------------------------------------------------- manager

def _prepare_worker_env():
    """Windows, not frozen: run the workers in Python's UTF-8 mode (the frozen
    app gets it from the spec). Libraries such as CrystOD write files with the
    default encoding, which is cp932 on Japanese Windows; the app reads them as
    UTF-8. multiprocessing passes the parent's environment to the child."""
    if sys.platform == "win32" and not getattr(sys, "frozen", False) and not sys.flags.utf8_mode:
        os.environ.setdefault("PYTHONUTF8", "1")


def _remove_tmpdir(path):
    if not path:
        return
    for _ in range(10):      # Windows: files of a just-terminated process can stay locked briefly
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path):
            return
        time.sleep(0.2)


def _stop_process(proc, wait=0.0):
    """Wait up to ``wait`` s for ``proc`` to end, then terminate, then kill."""
    if proc is None:
        return
    try:
        if wait > 0:
            proc.join(timeout=wait)
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=3)
        if proc.is_alive() and hasattr(proc, "kill"):
            proc.kill()
            proc.join(timeout=3)
    except Exception:
        pass


class Busy(Exception):
    pass


class PreviousJobEnding(Busy):
    """The previous job's worker had not ended PREVIOUS_JOB_WAIT_S after that job finished
    (nothing is shown as running; the server answers with its own code)."""


def traceback_text(exc, limit=None):
    """``traceback.format_exc`` with file, line number and function, but without the quoted source
    lines: they hold the texts of both languages. The packaged app has no source files and never
    shows them, so both kinds of run give the same text. ``limit`` as in ``traceback``."""
    out = traceback.TracebackException.from_exception(exc, limit=limit, lookup_lines=False)
    todo, seen = [out], set()
    while todo:
        te = todo.pop()
        if te is None or id(te) in seen:
            continue
        seen.add(id(te))
        te.stack = traceback.StackSummary.from_list(
            [traceback.FrameSummary(f.filename, f.lineno, f.name, lookup_line=False, line="") for f in te.stack])
        todo += [te.__cause__, te.__context__, *(getattr(te, "exceptions", None) or ())]
    return "".join(out.format())


class Job:
    def __init__(self, job_id, kind, revision):
        self.id = job_id
        self.kind = kind
        self.revision = revision
        self.language = i18n.get_language()   # of every worker of the job, also of a safe-mode retry
        self.status = "running"
        self.events = []
        self.result = None
        self.error = None
        self.t0 = time.time()
        self.t_end = None
        self.proc = None
        self.tmpdir = None
        self.lock = threading.Lock()
        # 0.2.4: attempts (a native death on attempt 1 retries once in safe mode)
        self.payload_bytes = None
        self.runner = None
        self.reader = None             # the parent's end of the current attempt's pipe
        self.attempt = 0
        self.safe_mode = False
        self.capture = None            # worker-output-N.txt of the current attempt
        self.attempt_t0 = None
        self.mem_start = None
        self.worker_info = None        # what the current worker reported about itself
        self.read_error = None         # why the last message could not be read
        self.deaths = []               # diagnostics (dicts) of the attempts that died
        self.app_stopped = False       # the app stopped the current worker (unreadable message)
        self.attempts = []             # every committed attempt (proc, reader): the watcher ends them all
        # set by the watcher as its very last action (every worker of the job ended, scratch
        # folder removed); a new job waits for it, cancel() too. Only the watcher touches
        # the job's processes (two threads waiting on one pid can each miss its end).
        self.done = threading.Event()
        self.watcher = None

    def _append(self, ev):
        """Append an event; the caller holds self.lock."""
        ev = dict(ev)
        ev["seq"] = len(self.events)
        if "t" not in ev:
            ev["t"] = round(time.time() - self.t0, 3)
        self.events.append(ev)

    def add_event(self, ev):
        with self.lock:
            self._append(ev)

    def summary(self):
        return {"id": self.id, "kind": self.kind, "status": self.status}

    def snapshot(self, since=0):
        with self.lock:
            since = max(0, int(since))
            ev = self.events[since:]
            end = self.t_end or time.time()
            return {"id": self.id, "kind": self.kind, "status": self.status, "events": ev,
                    "next": len(self.events), "elapsed_s": round(end - self.t0, 2),
                    "attempt": self.attempt, "safe_mode": self.safe_mode,
                    "result": self.result if self.status == "done" else None,
                    "error": self.error if self.status == "error" else None}


# str(...) of these at the moment of use
RETRY_TEXT = Text("計算プロセスが異常終了したため，安全モード（1 スレッド）でやり直します．",
                  "The calculation process ended abnormally. Trying again in safe mode (1 thread).")
SAFE_MODE_ON_TEXT = Text("安全モード（1 スレッド）では計算プロセスが異常終了しませんでした．このアプリを閉じるまで，"
                         "計算は安全モードで行います（速度は遅くなることがあります）．",
                         "In safe mode (1 thread) the calculation process did not end abnormally. Until you close this app, "
                         "calculations run in safe mode (they can be slower).")
SAFE_MODE_START_TEXT = Text("安全モード（1 スレッド）で計算します（この起動中に計算プロセスの異常終了があったため）．",
                            "Calculating in safe mode (1 thread), because a calculation process ended abnormally "
                            "since the app was started.")
JK_MEMORY_TEXT = Text("PySCF が作業用のメモリ（1 スレッドあたり約 3.2 GB の仮想メモリ）を確保できませんでした．",
                      "PySCF could not allocate its working memory (about 3.2 GB of virtual memory per thread).")
OTHER_MEMORY_TEXT = Text("メモリを確保できませんでした．", "Memory could not be allocated.")
REMEDY_WINDOWS = Text("ほかのアプリを閉じるか，システムドライブ（C:）の空き容量を増やしてください（ページファイルを大きくできるように）．",
                      "Close other apps, or free some space on the system drive (C:) so that the page file can grow.")
REMEDY_OTHER = Text("ほかのアプリを閉じるか，小さい基底や小さい分子で試してください．",
                    "Close other apps, or try a smaller basis set or a smaller molecule.")


def _explanation(dec):
    """Why the worker ended, in the current language (``sysinfo.decode_exit_code``; no full stop)."""
    return tr(dec["ja"], dec.get("en") or dec["name"])


def _sentence(text):
    """``text`` as a sentence: a full stop, in English also a capital first letter."""
    return tr(f"{text}．", f"{text[:1].upper()}{text[1:]}.")


class JobManager:
    """Runs one job at a time. ``on_result(job, out)`` turns the worker output
    into the API result (raises to make the job an error).

    ``safe_mode`` (0.2.4) becomes True for the rest of the app session once a
    safe-mode retry has answered (a result or a normal job error) after a native
    worker death; later jobs then start directly in safe mode (not persisted)."""

    def __init__(self, on_result, on_event=None):
        self.on_result = on_result
        self.on_event = on_event      # optional: f(job, event), e.g. the self-test log
        self.jobs = {}
        self.current = None
        self.last = None
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self.safe_mode = False
        self.safe_mode_reason = ""

    def busy(self):
        return self.current is not None and self.current.status == "running"

    def start(self, kind, payload, revision, runner=None):
        """``runner`` ("module:function", tests only) replaces the job kind's code in the worker."""
        with self._lock:
            if self.busy():
                raise Busy()
            prev = self.last
        # the previous job's watcher ends its workers and removes its scratch folder; wait
        # for it (never touch its process here): never two workers at once
        if prev is not None and not prev.done.wait(PREVIOUS_JOB_WAIT_S):
            sysinfo.append_log(f"job {prev.id} ({prev.kind}): its worker had not ended "
                               f"{PREVIOUS_JOB_WAIT_S:g} s after the job finished; a new job was refused")
            raise PreviousJobEnding()
        with self._lock:
            if self.busy() or self.last is not prev:     # another start() came first
                raise Busy()
            job = Job(f"j{next(self._ids)}", kind, revision)
            self.jobs[job.id] = job
            # keep a bounded history
            if len(self.jobs) > 50:
                for k in list(self.jobs)[:-50]:
                    self.jobs.pop(k, None)
            self.current = job
            self.last = job
        try:
            _prepare_worker_env()
            try:
                job.tmpdir = tempfile.mkdtemp(prefix=f"orbitus-{job.id}-")
            except OSError:
                job.tmpdir = None             # PySCF falls back to the system temp folder (and no capture)
            job.payload_bytes = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
            job.runner = runner
            safe = self.safe_mode
            att = self._spawn(job, safe, 1)
        except Exception as exc:  # noqa: BLE001
            self._finish(job, "error", error={
                "code": "start_failed",
                "message": tr("計算プロセスを開始できませんでした．アプリを再起動してください．",
                              "The calculation process could not be started. Restart the app."),
                "detail": f"{type(exc).__name__}: {exc}\n{traceback_text(exc, 5)}"})
            _remove_tmpdir(job.tmpdir)
            with self._lock:
                if self.current is job:
                    self.current = None
            job.done.set()
            return job
        events = [{"type": "log", "text": str(SAFE_MODE_START_TEXT)}] if safe else []
        pending = [att]
        if self._commit(job, att, events):
            pending.clear()
        # a cancel that came first leaves the attempt uncommitted: the watcher ends it
        job.watcher = threading.Thread(target=self._watch, args=(job, pending), daemon=True, name=f"watch-{job.id}")
        try:
            job.watcher.start()
        except Exception as exc:  # noqa: BLE001  (no thread could be started)
            self._finish(job, "error", error={
                "code": "start_failed",
                "message": tr("計算プロセスを開始できませんでした．アプリを再起動してください．",
                              "The calculation process could not be started. Restart the app."),
                "detail": f"{type(exc).__name__}: {exc}"})
            self._end_job(job, pending)
        return job

    def _spawn(self, job, safe, number):
        """Start attempt ``number`` of ``job`` and return its state; the job itself is
        not changed (see _commit). Raises if the process cannot start."""
        capture = os.path.join(job.tmpdir, f"worker-output-{number}.txt") if job.tmpdir else None
        mem = sysinfo.memory_snapshot()
        reader, writer = _CTX.Pipe(duplex=False)
        jk = jobkinds.get(job.kind)
        opts = {"safe_mode": bool(safe), "capture": capture, "attempt": number, "runner": job.runner,
                "kind_runner": jk.runner if jk is not None else None, "language": job.language}
        proc = _CTX.Process(target=_worker_main, args=(job.kind, job.payload_bytes, writer, job.tmpdir, opts),
                            daemon=True, name=f"orbitus-{job.id}-{job.kind}-{number}")
        try:
            proc.start()
        finally:
            writer.close()        # the parent's copy: the reader gets EOF when the worker ends
        return {"attempt": number, "safe": bool(safe), "capture": capture, "mem_start": mem,
                "t0": time.time(), "proc": proc, "reader": reader}

    def _commit(self, job, att, events=()):
        """Make ``att`` the job's current attempt and append ``events``, atomically, if the
        job is still running (a cancel that finished it first wins). Returns True if done."""
        with job.lock:
            if job.status != "running":
                return False
            job.attempt = att["attempt"]
            job.safe_mode = att["safe"]
            job.capture = att["capture"]
            job.mem_start = att["mem_start"]
            job.attempt_t0 = att["t0"]
            job.worker_info = None
            job.read_error = None
            job.app_stopped = False
            job.proc = att["proc"]
            job.reader = att["reader"]
            job.attempts.append(att)
            for ev in events:
                job._append(ev)
        for ev in events:
            self._notify(job, ev)
        return True

    def _retry_hook(self, job):
        """Called just before a retry is decided (tests override it)."""

    def _finish(self, job, status, result=None, error=None):
        """End the job with ``status`` unless it has ended already; True if this call did."""
        with job.lock:
            if job.status != "running":
                return False
            job.result = result
            job.error = error
            job.status = status
            job.t_end = time.time()
            return True

    def _notify(self, job, ev):
        if self.on_event is not None:
            try:
                self.on_event(job, ev)
            except Exception:
                pass

    def _add(self, job, ev):
        job.add_event(ev)
        self._notify(job, ev)

    @staticmethod
    def _stop_unreadable(job, proc, wait):
        """Stop a worker whose message could not be read (after ``wait`` s for it to end by
        itself); if it was still running, the diagnostics say that the app stopped it."""
        try:
            if wait > 0:
                proc.join(timeout=wait)
            if proc.is_alive():
                job.app_stopped = True
        except Exception:  # noqa: BLE001
            pass
        _stop_process(proc)

    def _read(self, job, reader, proc):
        """One message, or None when the worker is gone / its message cannot be read."""
        try:
            msg = reader.recv()
        except Exception as exc:  # noqa: BLE001  EOFError, OSError, unpickling errors
            if not isinstance(exc, EOFError):
                job.read_error = f"{type(exc).__name__}: {exc}"
                self._stop_unreadable(job, proc, 2.0)
            else:
                _stop_process(proc, 2.0)
            return None
        if not (isinstance(msg, tuple) and len(msg) == 2 and msg[0] in MESSAGE_KINDS
                and isinstance(msg[1], dict)):
            shape = repr(msg)
            job.read_error = ("malformed message: " + (shape if len(shape) <= 200 else shape[:200] + "...")
                              + " (expected (\"event\" | \"result\" | \"error\", dict))")
            self._stop_unreadable(job, proc, 0.0)
            return None
        return msg

    def _pump(self, job):
        """Read the current attempt's pipe until it answers ("answered"), the job is
        no longer running ("stopped"), or the worker ended without an answer ("died")."""
        proc, reader = job.proc, job.reader
        while True:
            if job.status != "running":
                return "stopped"
            try:
                ready = mp_connection.wait([reader, proc.sentinel], timeout=0.2)
            except OSError:
                ready = [proc.sentinel]
            if not ready:
                continue
            if reader not in ready:
                # the process ended: anything it wrote is still in the pipe (or EOF)
                try:
                    has = reader.poll(0.5)
                except Exception:  # noqa: BLE001
                    has = False
                if not has:
                    return "died" if job.status == "running" else "stopped"
            msg = self._read(job, reader, proc)
            if msg is None:
                return "died" if job.status == "running" else "stopped"
            if job.status != "running":
                return "stopped"
            kind, data = msg                  # checked by _read: (str, dict)
            if kind == "event":
                if isinstance(data.get("worker"), dict):
                    job.worker_info = data["worker"]
                job.add_event(data)
                self._notify(job, data)
                continue
            if kind in ("result", "error") and job.attempt > 1 and job.safe_mode and not self.safe_mode:
                # the safe-mode retry answered: keep safe mode for this app session
                self.safe_mode = True
                self.safe_mode_reason = job.deaths[-1]["summary"] if job.deaths else ""
                self._add(job, {"type": "safe_mode", "text": str(SAFE_MODE_ON_TEXT), "reason": self.safe_mode_reason})
                sysinfo.append_log(f"job {job.id} ({job.kind}): the safe-mode retry answered; "
                                   f"safe mode stays on for this app session")
            if kind == "result":
                try:
                    result = self.on_result(job, data)
                    self._finish(job, "done", result=result)
                except Exception as exc:  # noqa: BLE001
                    self._finish(job, "error", error={
                        "code": "apply_failed",
                        "message": tr("計算結果を取り込めませんでした（計算中に構造が変わった可能性があります）．",
                                      "The result could not be stored (the structure may have changed during the calculation)."),
                        "detail": f"{type(exc).__name__}: {exc}\n{traceback_text(exc, 5)}"})
                return "answered"
            if kind == "error":
                job.add_event({"type": "log", "text": "ERROR: " + str(data.get("detail", ""))[-2000:]})
                self._notify(job, {"type": "error", "text": f"{data.get('code')}: {data.get('detail', '')}"})
                self._finish(job, "error", error=data)
                return "answered"

    def _diagnose(self, job, proc):
        """Diagnostics of an attempt whose worker died without an answer."""
        try:
            proc.join(timeout=2)
        except Exception:
            pass
        code = proc.exitcode
        dec = sysinfo.decode_exit_code(code)
        if job.app_stopped:
            # not a death of its own: the app ended it because its message was unreadable
            dec = dict(dec, **{"class": "app_stopped", "name": "stopped by OrbiTUS: unreadable message",
                               "ja": "計算プロセスから届いたデータを読めなかったため，アプリが計算プロセスを停止しました",  # i18n-ok: "en" below
                               "en": "the app stopped the calculation process because the data it sent could not be read"})
        mem_end = sysinfo.memory_snapshot()
        tail = sysinfo.read_tail(job.capture, CAPTURE_TAIL_CHARS)
        alloc = sysinfo.allocation_failure(tail)
        info = job.worker_info or {}
        if info.get("threads"):
            threads = ", ".join(f"{k}={v if v is not None else 'unset'}" for k, v in info["threads"].items())
            threads += f" (reported by the worker; source {info.get('thread_source', '?')})"
        else:
            threads = "not reported (the worker died before its first message)"
        mm = info.get("max_memory_mb")
        hexcode = f" ({dec['hex']})" if dec["hex"] else ""
        # no parentheses: the summary goes inside （…） in the error message
        code_text = f"exit code {code}{', ' + dec['hex'] if dec['hex'] else ''}" if code is not None else "no exit code"
        generic = dec["name"] in (f"exit code {code}", "no exit code")       # the name says no more than the code
        summary = code_text if generic else f"{dec['name']}, {code_text}"
        lines = [
            f"worker_died: job {job.id} ({job.kind}), attempt {job.attempt}, "
            f"{'safe mode' if job.safe_mode else 'normal mode'}",
            f"exit code: {code}{hexcode}{'' if generic else ' ' + dec['name']} [class {dec['class']}]",
            f"explanation: {_explanation(dec)}",
        ]
        if alloc:
            lines.append("allocation failure in the output: "
                         + ("PySCF CVHFallocate_JKArray (about 3.2 GB per OpenMP thread)" if alloc == "jk" else "yes"))
        if job.read_error:
            lines.append(f"last message unreadable: {job.read_error}")
        lines += [
            f"time: {round(time.time() - (job.attempt_t0 or job.t0), 1)} s after the start of this attempt",
            f"threads: {threads}",
            f"logical CPUs: {os.cpu_count()}",
            f"PySCF max_memory: {f'{mm} MB' if mm else 'not reported'}",
            f"memory at start: {sysinfo.format_memory(job.mem_start)}",
            f"memory at death: {sysinfo.format_memory(mem_end)}",
            f"system: OrbiTUS {__version__}, {sys.platform}, {platform_mod.platform()}, "
            f"Python {platform_mod.python_version()}, frozen={bool(getattr(sys, 'frozen', False))}",
        ]
        if job.capture:
            lines.append(f"worker output (last {CAPTURE_TAIL_CHARS} characters):")
            lines.append(tail.rstrip() if tail.strip() else "(empty)")
        else:
            lines.append("worker output: not captured (no scratch folder)")
        return {"attempt": job.attempt, "safe_mode": job.safe_mode, "exit_code": code, "decoded": dec,
                "alloc": alloc, "memory_suspected": dec["class"] == "memory" or bool(alloc), "memory_end": mem_end,
                "summary": summary, "text": "\n".join(lines)}

    def _death_error(self, job):
        last = job.deaths[-1]
        dec = last["decoded"]
        why = _explanation(dec)
        gap = tr("", " ")             # between two sentences
        if dec["class"] == "app_stopped":
            msg = _sentence(why)
        else:
            msg = tr(f"計算プロセスが異常終了しました（{last['summary']}）．",
                     f"The calculation process ended abnormally ({last['summary']}). ") + _sentence(why)
        if len(job.deaths) > 1:
            msg += gap + (tr("安全モード（1 スレッド）でのやり直しでも，計算プロセスから届いたデータを読めませんでした．",
                             "In the second attempt, in safe mode (1 thread), the data could not be read either.")
                          if dec["class"] == "app_stopped" else
                          tr("安全モード（1 スレッド）でのやり直しも異常終了しました．",
                             "The second attempt, in safe mode (1 thread), also ended abnormally."))
        elif job.safe_mode:
            msg += gap + tr("（安全モードで計算していました．）", "(The calculation was running in safe mode.)")
        allocs = [d.get("alloc") for d in job.deaths]
        if "jk" in allocs:
            msg += f"{gap}{JK_MEMORY_TEXT}{gap}{REMEDY_WINDOWS if sys.platform == 'win32' else REMEDY_OTHER}"
        elif any(d["memory_suspected"] for d in job.deaths):
            msg += f"{gap}{OTHER_MEMORY_TEXT}{gap}{REMEDY_WINDOWS if sys.platform == 'win32' else REMEDY_OTHER}"
        msg += gap + tr("詳しい情報は「ログ」タブにあります．", "The \"Log\" tab has the details.")
        detail = "\n\n".join(d["text"] for d in job.deaths)
        detail += f"\n\nThis report is also in the app log: {sysinfo.log_path()}"
        return {"code": "worker_died", "message": msg, "detail": detail}

    def _watch(self, job, pending=None):
        """The job's watcher thread: reads the worker, handles deaths and retries, and at
        the end (whatever happens, an unexpected exception included) ends every worker
        of the job, removes the scratch folder, clears ``current`` and sets ``job.done``."""
        pending = pending if pending is not None else []    # attempts spawned but not committed
        try:
            self._watch_loop(job, pending)
        except BaseException as exc:  # noqa: BLE001
            tb = traceback_text(exc, 10)
            self._finish(job, "error", error={
                "code": "watch_failed",
                "message": tr("計算の管理中にアプリの内部エラーが起きました．計算プロセスを止めました．もう一度計算してください．",
                              "An internal error of the app occurred while it was managing the calculation. "
                              "The calculation process was stopped. Run the calculation again."),
                "detail": f"{type(exc).__name__}: {exc}\n{tb}"})
            try:
                sysinfo.append_log(f"job {job.id} ({job.kind}): internal error in the job watcher\n{tb}")
            except Exception:  # noqa: BLE001
                pass
        finally:
            self._end_job(job, pending)

    def _watch_loop(self, job, pending):
        if pending:                          # cancelled before the first attempt was committed
            return
        while True:
            outcome = self._pump(job)
            if outcome != "died":
                break
            old_reader = job.reader
            diag = self._diagnose(job, job.proc)
            job.deaths.append(diag)
            retried = False
            if job.safe_mode:
                note = "no retry: this attempt already ran in safe mode"
            elif diag["decoded"]["class"] == "app_stopped":
                # an unreadable message is a protocol error of the app, not a native
                # death: safe mode would not change it
                note = "no retry: the app stopped the worker because its message was unreadable"
            else:
                self._retry_hook(job)
                if job.status != "running":
                    note = "no retry: the job was cancelled"
                else:
                    try:
                        att = self._spawn(job, True, job.attempt + 1)
                    except Exception as exc:  # noqa: BLE001
                        note = f"no retry: the safe-mode worker could not start ({type(exc).__name__}: {exc})"
                    else:
                        pending.append(att)
                        note = f"retrying in safe mode (attempt {att['attempt']})"
                        events = [{"type": "stage", "text": str(RETRY_TEXT), "attempt": att["attempt"]},
                                  {"type": "diagnostics", "text": diag["text"] + "\n" + note,
                                   "attempt": diag["attempt"]}]
                        if self._commit(job, att, events):
                            pending.remove(att)
                            retried = True
                        else:
                            note = "no retry: the job was cancelled while the retry started"
            diag["text"] += "\n" + note
            sysinfo.append_log(diag["text"])
            try:
                old_reader.close()
            except Exception:  # noqa: BLE001
                pass
            if retried:
                continue
            self._finish(job, "error", error=self._death_error(job))
            break

    def _end_job(self, job, pending):
        """End every worker of ``job`` (committed attempts and ``pending`` ones), close the
        pipes, remove the scratch folder, clear ``current``; ``job.done`` is set last."""
        try:
            if job.status == "running":          # only after an exception in the watcher itself
                self._finish(job, "error", error={"code": "watch_failed",
                                                  "message": tr("計算の管理中にアプリの内部エラーが起きました．",
                                                                "An internal error of the app occurred while it "
                                                                "was managing the calculation."),
                                                  "detail": ""})
            answered = job.status == "done" or (job.status == "error" and not job.deaths)
            atts = list(job.attempts) + list(pending)
            for att in atts:
                proc = att["proc"]
                # the attempt that answered may still be exiting normally (atexit, PySCF's
                # cleanup): give it time; everything else is stopped at once
                _stop_process(proc, 5.0 if (answered and proc is job.proc) else 0.5)
            for att in atts:
                try:
                    att["reader"].close()
                except Exception:  # noqa: BLE001
                    pass
            alive = []
            for att in atts:
                try:
                    if att["proc"].is_alive():
                        alive.append(att["proc"].pid)
                except Exception:  # noqa: BLE001
                    pass
            if alive:
                sysinfo.append_log(f"job {job.id} ({job.kind}): worker(s) {alive} could not be stopped; "
                                   f"scratch folder kept: {job.tmpdir}")
            else:
                _remove_tmpdir(job.tmpdir)
        except BaseException as exc:  # noqa: BLE001
            try:
                sysinfo.append_log(f"job {job.id} ({job.kind}): error while ending the job\n"
                                   + traceback_text(exc, 8))
            except Exception:  # noqa: BLE001
                pass
        finally:
            with self._lock:
                if self.current is job:
                    self.current = None
            job.done.set()

    def cancel(self, job_id):
        """Mark the job cancelled; its watcher (the only thread that touches its workers)
        stops the worker and removes the scratch folder. Waits up to CANCEL_WAIT_S for that."""
        job = self.jobs.get(job_id)
        if job is None:
            return None
        if self._finish(job, "cancelled"):      # only the caller that changed the status
            job.add_event({"type": "stage", "text": tr("計算を中止しました．", "The calculation was canceled.")})
        # every caller (not only the one that changed the status) returns after the worker
        # has ended; never on the watcher thread itself (it sets done)
        if threading.current_thread() is not getattr(job, "watcher", None):
            job.done.wait(CANCEL_WAIT_S)
        return job

    def cancel_all(self):
        """On shutdown: stop the running job and remove every scratch folder left."""
        cur = self.current
        if cur is not None:
            self.cancel(cur.id)
        for job in list(self.jobs.values()):
            if job.tmpdir and os.path.exists(job.tmpdir) and job.done.is_set():
                _remove_tmpdir(job.tmpdir)

    def get(self, job_id):
        return self.jobs.get(job_id)
