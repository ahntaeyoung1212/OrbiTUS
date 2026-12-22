"""OrbiTUS: a GUI for PySCF and CrystOD, made for the course マテリアル計算科学."""

import os as _os
import sys as _sys

__version__ = "0.3.0"

# ---------------------------------------------------------- thread defaults
# Default thread counts of the BLAS / OpenMP runtimes, applied before numpy / scipy /
# PySCF are imported (OpenBLAS and OpenMP read the variables once, at load); spawned
# workers inherit them. A value set by the user wins (setdefault). packaging/launcher.py
# has a copy of _thread_defaults() for the frozen app (it cannot import the package
# first); tests/test_threads.py keeps the two equal.
#
# macOS: the numpy / scipy wheels (macosx_11_0 / 12_0 arm64) use OpenBLAS; unset, each
# library starts 32 threads on the 32-core build Mac that spin for nothing on the app's
# small matrices. Measured 2026-12-09, M3 Ultra, median of 8 fresh processes,
# calculation wall / sys CPU time:
#   benzene B3LYP/6-31G(d) SCF  unset 3.99 s / 96.8 s   4 threads 2.11 s / 6.6 s
#   H2O CCSD(T)/cc-pVTZ         unset 2.33 s / 61.1 s   4 threads 0.91 s / 1.1 s
#   benzene HF/6-31G(d) SCF     unset 1.65 s / 25.3 s   4 threads 1.43 s / 2.5 s
# 4 is the smallest count within 5 % of the best wall time in every benchmark; energies
# are bit-identical for all settings.
#
# Windows (0.2.4): OPENBLAS_NUM_THREADS=4 (numpy's and scipy's OpenBLAS commit 32 MiB per
# thread at load) and OMP_NUM_THREADS=2 (PySCF's OpenMP code and its OpenMP-built
# OpenBLAS, which ignores OPENBLAS_NUM_THREADS). Each worker then sizes OMP_NUM_THREADS
# from the commit available at its start (sysinfo.worker_thread_plan: PySCF's direct J/K
# code mallocs ~3.2 GB per OpenMP thread, committed at once on Windows) unless the user
# set it. The values set here are recorded as NAME=value pairs in $ORBITUS_THREAD_DEFAULTS
# (inherited by the workers); a variable counts as the app's default only while its value
# still equals the recorded one, so a value the user set before starting the app is never
# changed, even when the record was inherited from another OrbiTUS. A value that is empty
# or not a positive count ("", "abc", "0") is treated as unset; libgomp's nested form
# "4,2" counts as 4. Never set OMP_STACKSIZE: Windows would commit the whole stack per thread.
# No speed figures were measured on Windows.
#
# Safe mode (jobs.py) sets every variable of THREAD_VARS to 1 inside the worker instead.
_MACOS_OPENBLAS_THREADS = "4"
_WINDOWS_OPENBLAS_THREADS = "4"
_WINDOWS_OMP_THREADS = "2"
_THREAD_DEFAULTS_ENV = "ORBITUS_THREAD_DEFAULTS"
THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
               "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")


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
    environ = _os.environ if environ is None else environ
    platform = _sys.platform if platform is None else platform
    cpus = _os.cpu_count() if cpus is None else cpus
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
