"""Windows CI probe: commit (virtual memory) of PySCF's gradient per OpenMP thread, and
the app's own handling of a worker that dies for lack of commit.

    .venv\\Scripts\\python.exe packaging\\windows\\probe_memory.py --out ci-out\\memory-probe

1. Matrix (informational). For OMP_NUM_THREADS in {1, 2, 4, 16}, each without and
   with a per-process commit limit of 6000 MiB (run_with_commit_limit.py), a fresh
   child process imports numpy / scipy / PySCF, runs methane / STO-3G RHF and then
   mf.nuc_grad_method().kernel() (PySCF's direct J/K code: about 3.2 GB of malloc
   per OpenMP thread, committed at once on Windows). After each stage the child
   prints JSON with PeakPagefileUsage / PrivateUsage (K32GetProcessMemoryInfo),
   ullAvailPageFile / ullTotalPageFile (GlobalMemoryStatusEx) and the wall time;
   its fd 2 goes to a file, whose tail the parent keeps with the exit code.
2. End to end through the app's own JobManager (orbitus.jobs), a structure
   relaxation of methane / STO-3G:
   (a) under the 6000 MiB limit, OMP_NUM_THREADS=8 set as by the user (the app must not resize it). Four named
       checks: "attempt 1 died with exit code 1", "retry in safe mode succeeded",
       "native text captured (allocation failure)", "the text names
       CVHFallocate_JKArray". 8, not 16: PySCF's OpenMP-built OpenBLAS commits about
       128 MiB per thread when it loads, and 16 threads would bring that load-time
       commit closer to the limit than the first J/K malloc (the matrix keeps 16).
   (b) WITHOUT the limit, app defaults: attempt 1 must succeed, with the thread count
       the plan gives for the available commit the worker reported
       (sysinfo.commit_threads). Not under the limit: GlobalMemoryStatusEx does not see
       a Job Object's per-process limit (measured on the runner on 2026-12-16: about
       15 600 MiB "available" inside a 6000 MiB job), so the plan chose 2 threads there
       and the gradient died; that tests the job limit, not the plan.
   These children run under pythonw.exe when it exists, so that the worker is a
   windowless process as in the frozen app (the UCRT's stdout / stderr streams have
   no valid fd there; this checks that jobs._start_capture still captures PySCF's
   fprintf(stderr)).

The end-to-end cases run first (they set the exit code), then the matrix while the
time budget lasts. Time-outs: matrix children 180 s, end-to-end children 400 s; no new
matrix child starts once the probe has run for PROBE_BUDGET_S. The elapsed time of
every case is printed.

Output: a Markdown table on stdout and appended to $GITHUB_STEP_SUMMARY, JSON files
in --out. Exit code 1 only when (a) or (b) fails (or cannot run); the matrix never
fails the script.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time

BASE_ENV = dict(os.environ)          # before anything of the app is imported here
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(ROOT, "src")
LIMIT_MB = 6000
MATRIX_THREADS = (1, 2, 4, 16)
MIB = 1024 * 1024
MATRIX_TIMEOUT_S = 180
E2E_TIMEOUT_S = 400                  # two of them stay well inside the step's 20 minutes
PROBE_BUDGET_S = 12 * 60             # no new matrix child after this (the step allows 20 min)
E2E_USER_OMP = "8"


# ------------------------------------------------------------ Windows structures

class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("PageFaultCount", ctypes.c_uint32),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


EXPECTED_SIZES_X64 = {"PROCESS_MEMORY_COUNTERS_EX": 80, "MEMORYSTATUSEX": 64}


def memory_figures():
    """Commit figures of this process and of the system (job) in MiB; {} off Windows / on error."""
    out = {}
    if sys.platform != "win32":
        return out
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
        k32.K32GetProcessMemoryInfo.restype = ctypes.c_int
        c = PROCESS_MEMORY_COUNTERS_EX()
        c.cb = ctypes.sizeof(c)
        if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            out.update(peak_commit_mb=round(c.PeakPagefileUsage / MIB, 1), private_mb=round(c.PrivateUsage / MIB, 1),
                       peak_working_set_mb=round(c.PeakWorkingSetSize / MIB, 1))
        k32.GlobalMemoryStatusEx.argtypes = [ctypes.c_void_p]
        k32.GlobalMemoryStatusEx.restype = ctypes.c_int
        m = MEMORYSTATUSEX()
        m.dwLength = ctypes.sizeof(m)
        if k32.GlobalMemoryStatusEx(ctypes.byref(m)):
            out.update(avail_commit_mb=round(m.ullAvailPageFile / MIB), total_commit_mb=round(m.ullTotalPageFile / MIB),
                       avail_phys_mb=round(m.ullAvailPhys / MIB))
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def _methane():
    path = os.path.join(SRC, "orbitus", "data", "examples", "CH4.xyz")
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    n = int(lines[0].split()[0])
    return [(ln.split()[0], tuple(float(v) for v in ln.split()[1:4])) for ln in lines[2:2 + n]]


def _tail(path, limit=1500):
    try:
        with open(path, "rb") as f:
            data = f.read()
        return data.decode("utf-8", errors="replace")[-limit:]
    except OSError:
        return ""


# --------------------------------------------------------------- matrix child

def child_matrix(cfg):
    err = open(cfg["stderr"], "ab", buffering=0)
    os.dup2(err.fileno(), 2)                   # PySCF's fprintf(stderr) (console process: fd 2 is valid)
    import faulthandler
    faulthandler.enable(file=err, all_threads=True)
    t0 = time.perf_counter()

    def emit(stage, **kw):
        rec = dict(stage=stage, wall_s=round(time.perf_counter() - t0, 2), **memory_figures(), **kw)
        print(json.dumps(rec), flush=True)

    emit("start", omp=os.environ.get("OMP_NUM_THREADS"), openblas=os.environ.get("OPENBLAS_NUM_THREADS"))
    import numpy  # noqa: F401
    import scipy.linalg  # noqa: F401
    from pyscf import gto, lib, scf
    emit("import", pyscf_threads=lib.num_threads())
    mol = gto.M(atom=_methane(), basis="sto-3g", unit="Angstrom", verbose=0)
    mf = scf.RHF(mol)
    mf.kernel()
    emit("scf", e_tot=float(mf.e_tot))
    g = mf.nuc_grad_method().kernel()
    emit("grad", grad_max=float(abs(g).max()))
    return 0


def _run(cmd, env, timeout):
    """(exit code or "timeout", stdout, stderr). On a time-out the child is killed and its
    output read for at most 30 s more. The children that have grandchildren run through
    run_with_commit_limit.py, whose job object kills every process in it when the
    wrapper dies (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE), so no grandchild keeps the pipes
    open; the 30 s bound is a second guard in case that does not hold."""
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace")
    try:
        out, err = proc.communicate(timeout=timeout)
        return proc.returncode, out, err
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            out, err = proc.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            out, err = "", "(output not read: the pipes stayed open 30 s after the kill)"
        return "timeout", out or "", (err or "") + f"\n(killed after {timeout} s)"


def run_matrix_case(omp, limit, out):
    tag = f"omp{omp}-{'limit' if limit else 'nolimit'}"
    errfile = os.path.join(out, f"matrix-{tag}.stderr.txt")
    env = dict(BASE_ENV)
    env["OMP_NUM_THREADS"] = str(omp)
    env["OPENBLAS_NUM_THREADS"] = "4"
    env.pop("ORBITUS_THREAD_DEFAULTS", None)
    env.pop("OMP_STACKSIZE", None)
    cfg = {"stderr": errfile}
    cmd = [sys.executable, os.path.abspath(__file__), "--child", json.dumps(cfg)]
    if limit:
        cmd = [sys.executable, os.path.join(HERE, "run_with_commit_limit.py"), "--limit-mb", str(limit), "--"] + cmd
    t0 = time.time()
    code, stdout, stderr = _run(cmd, env, MATRIX_TIMEOUT_S)
    stages = {}
    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                rec = json.loads(line)
                stages[rec["stage"]] = rec
            except (ValueError, KeyError):
                pass
    rec = {"omp": omp, "limit_mb": limit, "exit_code": code, "wall_s": round(time.time() - t0, 1),
           "stages": stages, "stderr_tail": _tail(errfile), "wrapper_output": stderr[-1500:] + stdout[-600:]}
    with open(os.path.join(out, f"matrix-{tag}.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1)
    return rec


# ----------------------------------------------------------------- e2e child

def child_e2e(case, out):
    result = {"case": case, "python": sys.executable}
    path = os.path.join(out, f"e2e-{case}.json")
    try:
        sys.path.insert(0, SRC)
        os.environ["ORBITUS_LOG_DIR"] = os.path.join(out, f"e2e-{case}-logs")
        os.environ.pop("ORBITUS_THREAD_DEFAULTS", None)
        if case == "a":
            os.environ["OMP_NUM_THREADS"] = E2E_USER_OMP  # as if set by the user before the app started
        else:
            os.environ.pop("OMP_NUM_THREADS", None)        # the app's defaults
        import orbitus
        from orbitus import sysinfo
        from orbitus.engine import options, symmetry, xyzio
        from orbitus.jobs import JobManager
        result["orbitus"] = orbitus.__file__
        result["env"] = {k: os.environ.get(k) for k in orbitus.THREAD_VARS + ("ORBITUS_THREAD_DEFAULTS",)}
        symbols, coords = xyzio.read_file(options.example_path("CH4"))[:2]
        working, pg, sym = symmetry.analyze(symbols, coords, 0.1, True)
        st = options.normalize_settings(dict(options.DEFAULT_SETTINGS, theory="hf", basis="sto-3g"))
        payload = {"symbols": list(symbols), "coords": working.copy(), "settings": st, "sym": sym,
                   "tolerance": 0.1, "symmetrize": True, "max_steps": 100}
        jm = JobManager(lambda job, o: {"converged": bool(o["opt"]["converged"]),
                                        "e_tot_ha": float(o["scf"]["e_tot_ha"]) if "e_tot_ha" in o["scf"] else None})
        t0 = time.time()
        job = jm.start("optimize", payload, 1)
        while job.status == "running" and time.time() - t0 < E2E_TIMEOUT_S - 60:
            time.sleep(0.2)
        result.update(status=job.status, attempt=job.attempt, seconds=round(time.time() - t0, 1),
                      result=job.result, error=job.error, worker_info=job.worker_info,
                      deaths=[{"exit_code": d["exit_code"], "alloc": d.get("alloc"), "text": d["text"],
                               "safe_mode": d.get("safe_mode")}
                              for d in job.deaths],
                      first_events=[e.get("text") for e in job.events[:4]],
                      session_safe_mode=jm.safe_mode)
        info = job.worker_info or {}
        if info.get("commit_available_mb") is not None:
            result["expected_threads"] = sysinfo.commit_threads(info["commit_available_mb"] * MIB, os.cpu_count())
        if job.status == "running":
            jm.cancel(job.id)
    except BaseException as exc:  # noqa: BLE001  (pythonw: nobody would see it otherwise)
        import traceback
        result["exception"] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, default=str)
    return 0


def run_e2e(case, out):
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    exe = pyw if os.path.exists(pyw) else sys.executable
    cmd = [exe, os.path.abspath(__file__), "--e2e", case, "--out", out]
    if case == "a":                      # (b) runs without the limit, see the docstring
        cmd = [sys.executable, os.path.join(HERE, "run_with_commit_limit.py"), "--limit-mb", str(LIMIT_MB), "--"] + cmd
    path = os.path.join(out, f"e2e-{case}.json")
    if os.path.exists(path):
        os.remove(path)
    t0 = time.time()
    code, stdout, stderr = _run(cmd, dict(BASE_ENV), E2E_TIMEOUT_S)
    wrapper = (stdout + stderr)[-1500:]
    wall = round(time.time() - t0, 1)
    try:
        with open(path, encoding="utf-8") as f:
            res = json.load(f)
    except (OSError, ValueError) as exc:
        res = {"case": case, "exception": f"no result file ({exc})"}
    res["windowed"] = exe.lower().endswith("pythonw.exe")
    # the worker's capture header lines say which C runtime instances exist and what
    # happened to their streams (jobs._start_capture, jobs._capture_crt_streams)
    notes = []
    for d in (res.get("deaths") or [])[:1]:
        notes = [line for line in d["text"].splitlines() if line.startswith("[OrbiTUS worker")]
    res["capture_header"] = " ".join(notes)
    res["wrapper"] = wrapper
    res["wrapper_exit_code"] = code
    res["wall_s"] = wall
    return res


def check_e2e(res):
    """(ok, [(check name, passed, detail)]) for case a / b."""
    checks = []
    if res.get("exception"):
        return False, [("the case ran", False, res["exception"].splitlines()[0] if res["exception"] else "exception")]
    deaths = res.get("deaths") or []
    err = (res.get("error") or {}).get("message")
    if res["case"] == "a":
        d0 = deaths[0] if deaths else None
        checks.append(("attempt 1 died with exit code 1",
                       d0 is not None and d0["exit_code"] == 1,
                       "attempt 1 did not die" if d0 is None else f"exit code {d0['exit_code']}"))
        info = res.get("worker_info") or {}
        checks.append(("retry in safe mode succeeded",
                       res.get("status") == "done" and res.get("attempt") == 2 and len(deaths) == 1
                       and info.get("thread_source") == "safe",
                       f"status {res.get('status')}, attempt {res.get('attempt')}, {len(deaths)} death(s), "
                       f"thread source {info.get('thread_source')}" + (f", error: {err}" if err else "")))
        checks.append(("native text captured (allocation failure)",
                       d0 is not None and d0.get("alloc") in ("jk", "other"),
                       f"allocation failure: {d0.get('alloc') if d0 else '-'}"))
        checks.append(("the text names CVHFallocate_JKArray",
                       d0 is not None and "CVHFallocate_JKArray" in d0["text"],
                       "found" if d0 is not None and "CVHFallocate_JKArray" in d0["text"] else "not found"))
    else:
        checks.append(("attempt 1 succeeded",
                       res.get("status") == "done" and res.get("attempt") == 1 and not deaths,
                       f"status {res.get('status')}, attempt {res.get('attempt')}, {len(deaths)} death(s)"
                       + (f", error: {err}" if err else "")))
        info = res.get("worker_info") or {}
        checks.append(("threads sized from the available commit",
                       info.get("thread_source") == "commit"
                       and (res.get("expected_threads") is None or info.get("omp_threads") == res["expected_threads"]),
                       f"{info.get('omp_threads')} threads ({info.get('thread_source')}), "
                       f"expected {res.get('expected_threads')}"))
    return all(c[1] for c in checks), checks


# ---------------------------------------------------------------------- main

def _cell(rec, stage, key="peak_commit_mb"):
    s = rec["stages"].get(stage) or {}
    v = s.get(key)
    return "-" if v is None else f"{v:.0f}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "ci-out", "memory-probe"))
    ap.add_argument("--child", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--e2e", default=None, choices=("a", "b"), help=argparse.SUPPRESS)
    ap.add_argument("--skip-matrix", action="store_true")
    args = ap.parse_args(argv)
    if args.child:
        return child_matrix(json.loads(args.child))
    os.makedirs(args.out, exist_ok=True)
    out = os.path.abspath(args.out)
    if args.e2e:
        return child_e2e(args.e2e, out)
    if sys.platform != "win32":
        print("probe_memory.py: Windows only", file=sys.stderr)
        return 2

    t_probe = time.time()
    # end to end first: these set the exit code
    e2e = ["", "### End to end through the app (JobManager, structure relaxation of methane; (a) under "
               f"{LIMIT_MB} MiB per process)", "",
           "| case | check | result | detail |", "|---|---|---|---|"]
    ok_all = True
    for case in ("a", "b"):
        res = run_e2e(case, out)
        ok, checks = check_e2e(res)
        ok_all = ok_all and ok
        with open(os.path.join(out, f"e2e-{case}-checked.json"), "w", encoding="utf-8") as f:
            json.dump(dict(res, ok=ok, checks=checks), f, indent=1, default=str)
        deaths = res.get("deaths") or []
        info = res.get("worker_info") or {}
        label = (f"a: OMP_NUM_THREADS={E2E_USER_OMP} by the user, {LIMIT_MB} MiB limit" if case == "a"
                 else "b: app defaults, no limit")
        for name, passed, detail in checks:
            e2e.append(f"| {label} | {name} | {'ok' if passed else 'FAILED'} | {str(detail).replace('|', '/')[:200]} |")
        e2e.append(f"| {label} | (figures) | {'ok' if ok else 'FAILED'} | windowed worker {res.get('windowed')}, "
                   f"last worker {info.get('omp_threads')} threads ({info.get('thread_source')}), avail. commit "
                   f"{info.get('commit_available_mb')} MiB, {res.get('wall_s')} s |")
        if res.get("capture_header"):
            e2e.append(f"| {label} | capture | | {res['capture_header'][:1200].replace('|', '/')} |")
        print(f"e2e case {case}: {'ok' if ok else 'FAILED'} in {res.get('wall_s')} s", flush=True)
        for name, passed, detail in checks:
            print(f"  [{'ok' if passed else 'FAILED'}] {name}: {detail}", flush=True)
        if deaths:
            print(f"--- case {case}: report of attempt 1\n{deaths[0]['text']}\n---", flush=True)

    md = ["## Memory probe (PySCF gradient vs. Windows commit)", "",
          f"Methane / STO-3G, RHF then `nuc_grad_method().kernel()`; commit limit {LIMIT_MB} MiB per process "
          "where shown. Peak commit = PeakPagefileUsage (MiB) after each stage.", "",
          "| OMP threads | limit | exit code | after import | after SCF | after gradient | avail. commit at start | wall s | stderr |",
          "|---|---|---|---|---|---|---|---|---|"]
    rows = []
    if not args.skip_matrix:
        for limit in (None, LIMIT_MB):
            for omp in MATRIX_THREADS:
                if time.time() - t_probe + MATRIX_TIMEOUT_S > PROBE_BUDGET_S:
                    md.append(f"| {omp} | {limit or 'none'} | skipped: time budget of {PROBE_BUDGET_S} s | | | | | | |")
                    print(md[-1], flush=True)
                    continue
                rec = run_matrix_case(omp, limit, out)
                rows.append(rec)
                last = (rec["stderr_tail"].strip().splitlines() or [""])[-1][:90].replace("|", "/")
                md.append(f"| {omp} | {limit or 'none'} | {rec['exit_code']} | {_cell(rec, 'import')} | "
                          f"{_cell(rec, 'scf')} | {_cell(rec, 'grad')} | {_cell(rec, 'start', 'avail_commit_mb')} | "
                          f"{rec['wall_s']} | {last} |")
                print(md[-1], flush=True)
        by = {(r["omp"], r["limit_mb"]): r for r in rows}
        try:
            g1 = by[(1, None)]["stages"]["grad"]["peak_commit_mb"]
            g2 = by[(2, None)]["stages"]["grad"]["peak_commit_mb"]
            md += ["", f"per-thread commit during the gradient: {(g2 - g1) / 1024:.2f} GiB "
                       f"(peak {g2:.0f} MiB at 2 threads - {g1:.0f} MiB at 1 thread)"]
        except (KeyError, TypeError):
            md += ["", "per-thread commit during the gradient: not available (a 1- or 2-thread run failed or was skipped)"]
    md += e2e
    md += ["", f"whole probe: {time.time() - t_probe:.0f} s"]
    text = "\n".join(md) + "\n"
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
