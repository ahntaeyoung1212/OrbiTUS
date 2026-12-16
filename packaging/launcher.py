"""Frozen entry point of OrbiTUS (used by packaging/orbitus.spec).

Order matters:

1. Give the process usable sys.stdout / sys.stderr. A windowed PyInstaller app
   on Windows starts with both set to None, and PySCF, geomeTRIC and
   http.server write to them; worker processes (which never return from
   freeze_support) would crash on the first print. This uses only sys/os and
   starts nothing, so it is safe before freeze_support(). On macOS the streams
   exist (connected to /dev/null under Finder/`open`), so nothing changes there.
2. multiprocessing.freeze_support(): in a frozen app a "spawn" worker
   re-executes this binary; freeze_support() runs the worker and exits, so the
   child never reaches the GUI code (no second window).
3. Skip the reverse-DNS lookup in http.server.HTTPServer.server_bind(). The
   stdlib calls socket.getfqdn("127.0.0.1"); when the .app was started by
   LaunchServices (double-click / `open`) that lookup blocked for ~35 s on the
   build Mac (measured with the freezing probe, 2026-12-06), i.e. the window
   appeared only after 35 s. Starting the same binary from a terminal: 0.000 s.
   The proper fix belongs in orbitus/server.py (override server_bind in
   its Server class); this patch is a safety net and is harmless once that
   exists.
4. Run the application.
"""
import os
import sys

# ---------------------------------------------------------- thread defaults
# Set before anything imports numpy / scipy (worker processes re-execute this file
# too). A copy of orbitus._thread_defaults() / _apply_thread_defaults() (the reasons are
# in orbitus/__init__.py; tests/test_sysinfo.py keeps the two equal). A user's own value
# wins; the values set here go to $ORBITUS_THREAD_DEFAULTS (NAME=value pairs) so the
# workers know them.
_MACOS_OPENBLAS_THREADS = "4"
_WINDOWS_OPENBLAS_THREADS = "4"
_WINDOWS_OMP_THREADS = "2"
_THREAD_DEFAULTS_ENV = "ORBITUS_THREAD_DEFAULTS"


def _thread_defaults(platform, cpus):
    """{variable: value} to setdefault for this platform and logical CPU count."""
    if platform == "darwin":
        return {"OPENBLAS_NUM_THREADS": _MACOS_OPENBLAS_THREADS}
    if platform == "win32":
        return {"OPENBLAS_NUM_THREADS": _WINDOWS_OPENBLAS_THREADS, "OMP_NUM_THREADS": _WINDOWS_OMP_THREADS}
    return {}


def _thread_count(value):
    """A thread variable's value as a count: '4' -> 4, '4,2' (libgomp's nested form) -> 4;
    unset, empty, not a number or < 1 -> None (treated as unset)."""
    try:
        n = int(str(value).split(",")[0].strip())
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _recorded_defaults(environ):
    """{name: value} that the app set itself, from $ORBITUS_THREAD_DEFAULTS
    ("NAME=value;NAME=value"), keeping only the names whose current value is still the
    recorded one (a value changed since, e.g. by the user, is the user's)."""
    out = {}
    for item in (environ.get(_THREAD_DEFAULTS_ENV) or "").split(";"):
        k, sep, v = item.partition("=")
        if sep and k and environ.get(k) == v:
            out[k] = v
    return out


def _apply_thread_defaults(environ=None, platform=None, cpus=None):
    """Set the defaults where a variable is unset, empty or not a usable count; record
    the values the app set as NAME=value pairs in $ORBITUS_THREAD_DEFAULTS (kept from an
    earlier call, e.g. the launcher's or the parent's, while still in force)."""
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    cpus = os.cpu_count() if cpus is None else cpus
    mine = _recorded_defaults(environ)
    for k, v in _thread_defaults(platform, cpus).items():
        if _thread_count(environ.get(k)) is None:
            environ[k] = v
            mine[k] = v
    if mine:
        environ[_THREAD_DEFAULTS_ENV] = ";".join(f"{k}={v}" for k, v in mine.items())
    else:
        environ.pop(_THREAD_DEFAULTS_ENV, None)


_apply_thread_defaults()


# the same limit as orbitus.sysinfo.LOG_MAX_BYTES (tests/test_sysinfo.py keeps them equal)
_LOG_MAX_BYTES = 2 * 1024 * 1024


def _rotate_log(path, limit=_LOG_MAX_BYTES):
    """Rename ``path`` to ``path``.old when it is larger than ``limit`` (best effort).
    Done here, before the file is opened as stderr: once the frozen Windows app holds it
    open, sysinfo.append_log() can no longer rename it."""
    try:
        if os.path.getsize(path) > limit:
            os.replace(path, path + ".old")
    except OSError:
        pass


def _fix_streams():
    if sys.stdout is not None and sys.stderr is not None:
        return
    is_worker = "--multiprocessing-fork" in sys.argv or any(a.startswith("parent_pid=") for a in sys.argv)
    stream = None
    if not is_worker:
        if sys.platform == "win32":
            base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
            logdir = os.path.join(base, "OrbiTUS", "logs")
        elif sys.platform == "darwin":
            logdir = os.path.expanduser("~/Library/Logs/OrbiTUS")
        else:
            logdir = os.path.expanduser("~/.cache/OrbiTUS")
        try:
            os.makedirs(logdir, exist_ok=True)
            path = os.path.join(logdir, "orbitus.log")
            _rotate_log(path)
            stream = open(path, "a", encoding="utf-8", buffering=1)
        except OSError:
            stream = None
    if stream is None:
        stream = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


def _skip_reverse_dns_in_http_server():
    import http.server
    import socketserver

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port

    http.server.HTTPServer.server_bind = server_bind


if __name__ == "__main__":
    _fix_streams()
    import multiprocessing
    multiprocessing.freeze_support()
    _skip_reverse_dns_in_http_server()
    from orbitus.__main__ import main
    sys.exit(main())
