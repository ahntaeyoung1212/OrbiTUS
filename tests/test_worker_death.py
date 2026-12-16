"""0.2.4: a worker that dies natively -> diagnostics, the app log, one retry in safe mode.

The runners live in tests/_worker_runners.py and run in a real spawned worker.
"""
import os
import sys
import time

import pytest

from orbitus import THREAD_VARS, sysinfo
from orbitus.jobs import RETRY_TEXT, JobManager

from _worker_runners import MARKER

PAYLOAD = {"symbols": [], "coords": [], "settings": {}}


def _wait(job, timeout=60):
    t0 = time.time()
    while job.status == "running" and time.time() - t0 < timeout:
        time.sleep(0.05)
    return job


def _wait_until(cond, timeout=30):
    t0 = time.time()
    while not cond() and time.time() - t0 < timeout:
        time.sleep(0.05)
    return cond()


def _wait_idle(jm, timeout=30):
    """The watcher has finished (scratch folder removed, manager idle)."""
    return _wait_until(lambda: jm.current is None, timeout)


def _manager():
    return JobManager(lambda job, out: out)


def _retry_events(job):
    return [e for e in job.events if e.get("type") == "stage" and e.get("text") == RETRY_TEXT]


def test_exit3_becomes_worker_died_with_diagnostics():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:exit3")
    tmpdir = job.tmpdir
    _wait(job)
    assert job.status == "error"
    err = job.error
    assert err["code"] == "worker_died"
    assert "異常終了" in err["message"] and "abort" in err["message"]
    assert "、" not in err["message"] and "。" not in err["message"]
    assert "メモリ" not in err["message"]                 # class crash: memory is not blamed
    assert "安全モード" in err["message"]                  # the retry died too
    d = err["detail"]
    assert "exit code: 3 (0x00000003) abort [class crash]" in d
    assert "attempt 1" in d and "attempt 2" in d          # both attempts
    assert MARKER in d                                      # native fd-2 output captured
    assert "memory at start: total" in d and "memory at death: total" in d
    assert "logical CPUs:" in d and "OPENBLAS_NUM_THREADS=" in d
    assert "PySCF max_memory:" in d
    assert len(job.deaths) == 2 and job.attempt == 2
    # the page removes the reports it already showed (diagnostics events) from the detail
    diag = [e["text"] for e in job.events if e["type"] == "diagnostics"]
    assert len(diag) == 1 and diag[0] in d and "retrying in safe mode (attempt 2)" in diag[0]
    assert d.index(diag[0]) == 0 and "no retry: this attempt already ran in safe mode" in d
    assert _wait_idle(jm)
    assert not os.path.exists(tmpdir)                       # scratch folder removed
    # the same report is in the app log (tests: ORBITUS_LOG_DIR, see conftest)
    with open(sysinfo.log_path(), encoding="utf-8") as f:
        log = f.read()
    assert f"worker_died: job {job.id} (x), attempt 2" in log and MARKER in log


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signal")
def test_real_fatal_signal():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:sigkill")
    tmpdir = job.tmpdir
    _wait(job)
    assert job.status == "error" and job.error["code"] == "worker_died"
    assert "SIGKILL" in job.error["message"]
    assert job.deaths[0]["decoded"]["class"] == "killed"
    assert "exit code: -9" in job.error["detail"] and MARKER in job.error["detail"]
    assert job.deaths[0]["memory_end"].get("total_mb")
    assert _wait_idle(jm)
    assert not os.path.exists(tmpdir)


def test_retry_in_safe_mode_succeeds_and_sticks():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:die_unless_safe")
    _wait(job)
    assert job.status == "done", job.error
    assert job.attempt == 2 and len(job.deaths) == 1
    assert len(_retry_events(job)) == 1
    types = [e["type"] for e in job.events]
    assert "diagnostics" in types and "safe_mode" in types
    diag = next(e for e in job.events if e["type"] == "diagnostics")
    assert MARKER in diag["text"] and "attempt 1" in diag["text"]
    assert [e["seq"] for e in job.events] == list(range(len(job.events)))   # one event list
    assert job.result["safe"] is True
    assert all(job.result["env"][v] == "1" for v in THREAD_VARS)
    snap = job.snapshot()
    assert snap["attempt"] == 2 and snap["safe_mode"] is True
    assert jm.safe_mode and "exit code 3" in jm.safe_mode_reason
    assert _wait_idle(jm)
    # a later job starts directly in safe mode: no crash, no retry
    job2 = jm.start("x", PAYLOAD, 1, runner="_worker_runners:die_unless_safe")
    _wait(job2)
    assert job2.status == "done" and job2.attempt == 1 and job2.safe_mode
    assert not _retry_events(job2) and not job2.deaths
    assert "safe_mode" not in [e["type"] for e in job2.events]     # the notice comes once


def test_cancel_during_first_attempt_means_no_retry():
    jm = _manager()
    job = jm.start("x", dict(PAYLOAD, seconds=30), 1, runner="_worker_runners:sleep_then_die")
    time.sleep(1.5)
    jm.cancel(job.id)
    assert job.status == "cancelled"
    time.sleep(1.0)
    assert job.attempt == 1 and not job.deaths and not _retry_events(job)
    assert not job.proc.is_alive()
    assert _wait_idle(jm)


def test_cancel_during_the_retry():
    jm = _manager()
    job = jm.start("x", dict(PAYLOAD, seconds=30), 1, runner="_worker_runners:sleep_unless_normal")
    assert _wait_until(lambda: job.attempt == 2 and _retry_events(job))
    time.sleep(0.5)
    t0 = time.time()
    jm.cancel(job.id)
    assert job.status == "cancelled"
    assert time.time() - t0 < 5
    assert not job.proc.is_alive()
    assert _wait_idle(jm)
    assert job.status == "cancelled" and job.attempt == 2
    assert not jm.safe_mode                    # the retry never answered


def test_safe_mode_threads_and_memory_limit_in_the_worker():
    jm = _manager()
    jm.safe_mode = True                        # as after a successful retry
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:report")
    _wait(job)
    assert job.status == "done"
    r = job.result
    assert r["safe"] and all(r["env"][v] == "1" for v in THREAD_VARS)
    expected = sysinfo.worker_memory_limit_mb(True, job.mem_start, sys.platform, 1)
    assert abs(r["max_memory_mb"] - expected) <= 0.05 * expected + 50    # available memory moves a little
    assert r["max_memory_mb"] <= 2000 and r["pyscf_max_memory"] == str(r["max_memory_mb"])
    assert r["faulthandler"] is True           # enabled on the capture file


def test_normal_mode_worker_keeps_the_parent_threads():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:report")
    _wait(job)
    assert job.status == "done" and not job.result["safe"]
    for v in THREAD_VARS:
        if v == "OMP_NUM_THREADS" and sys.platform == "win32" and v in sysinfo.app_thread_defaults():
            continue                    # Windows: the worker sizes the app's default from the commit
        assert job.result["env"][v] == os.environ.get(v)
    expected = sysinfo.worker_memory_limit_mb(False, job.mem_start, sys.platform, job.worker_info["omp_threads"])
    assert abs(job.result["max_memory_mb"] - expected) <= 0.05 * expected + 50
    assert job.result["max_memory_mb"] <= 4000


# ------------------------------------------------------------- round 2 (0.2.4)

def test_first_event_states_the_threads_in_japanese():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:report")
    _wait(job)
    first = job.events[0]
    assert first["type"] == "log" and isinstance(first["worker"], dict)
    if sys.platform == "darwin":
        # PySCF's macOS build has no OpenMP: no "N スレッド" line; the English line carries the figures
        assert first["text"].startswith("worker: attempt 1, normal mode")
        assert not any("スレッド" in e.get("text", "") for e in job.events if e["type"] == "log")
    else:
        assert first["text"].startswith("この計算") and first["text"].endswith("．")
        assert job.events[1]["text"].startswith("worker: attempt 1")
    assert "available commit" in next(e["text"] for e in job.events if e["text"].startswith("worker: attempt"))
    jm.safe_mode = True                      # safe mode is stated on every platform
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:report")
    _wait(job)
    texts = [e["text"] for e in job.events if e["type"] == "log"]
    assert any(t.startswith("この計算は安全モード（1 スレッド）") for t in texts)


def test_numpy_payload_does_not_load_numpy_before_the_environment():
    np = pytest.importorskip("numpy")
    jm = _manager()
    jm.safe_mode = True
    job = jm.start("x", {"coords": np.zeros((3, 3))}, 1, runner="_worker_runners:numpy_report")
    _wait(job)
    assert job.status == "done", job.error
    assert job.worker_info["numpy_preloaded"] is False          # what the diagnostics report is true
    r = job.result
    assert r["coords_type"] == "ndarray"
    assert all(r["env"][v] == "1" for v in THREAD_VARS)
    if sys.platform == "darwin":
        assert r["blas_threads"] == 1                            # numpy's OpenBLAS really runs 1 thread
    # normal mode: the parent's value reaches OpenBLAS
    jm2 = _manager()
    job2 = jm2.start("x", {"coords": np.zeros((3, 3))}, 1, runner="_worker_runners:numpy_report")
    _wait(job2)
    assert job2.status == "done" and job2.worker_info["numpy_preloaded"] is False
    if sys.platform == "darwin" and os.environ.get("OPENBLAS_NUM_THREADS"):
        assert job2.result["blas_threads"] == int(os.environ["OPENBLAS_NUM_THREADS"])


@pytest.mark.skipif(sys.platform == "win32", reason="writes a raw POSIX pipe header (Windows pipes are message-mode)")
def test_partial_message_is_a_death_not_a_hang():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:partial_message")
    _wait(job, 30)
    assert job.status == "done", job.error             # retried in safe mode, which answers
    assert job.attempt == 2 and len(job.deaths) == 1
    jm2 = _manager()
    job2 = jm2.start("x", dict(PAYLOAD, die_in_safe=True), 1, runner="_worker_runners:partial_message")
    _wait(job2, 30)
    assert job2.status == "error" and job2.error["code"] == "worker_died" and job2.attempt == 2
    assert _wait_idle(jm2)


def test_large_result_and_many_events_arrive_intact():
    jm = _manager()
    job = jm.start("x", {"mb": 40}, 1, runner="_worker_runners:big_result")
    _wait(job, 120)
    assert job.status == "done", job.error
    assert len(job.result["blob"]) == 40 * 1024 * 1024 and job.result["blob"][:256] == bytes(range(256))
    assert _wait_idle(jm)
    job = jm.start("x", {"n": 3000}, 1, runner="_worker_runners:many_events")
    _wait(job, 120)
    assert job.status == "done" and job.result == {"sent": 3000}
    texts = [e["text"] for e in job.events if e["type"] == "progress"]
    assert texts == [f"e{i}" for i in range(3000)]


def test_worker_that_dies_after_its_result_is_done():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:result_then_die")
    _wait(job)
    assert job.status == "done" and job.result == {"ok": 1} and job.attempt == 1 and not job.deaths


def test_cancel_just_before_the_relaunch():
    """A cancel that lands after the death but before the retry: no second worker."""
    spawned = []

    class M(JobManager):
        def _retry_hook(self, job):
            self.cancel(job.id)

        def _spawn(self, job, safe, number):
            spawned.append(number)
            return super()._spawn(job, safe, number)

    jm = M(lambda job, out: out)
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:exit3")
    assert _wait_idle(jm)
    assert job.status == "cancelled" and job.attempt == 1 and spawned == [1]
    assert not _retry_events(job) and "diagnostics" not in [e["type"] for e in job.events]
    assert job.events[-1]["text"] == "計算を中止しました．"


def test_retry_that_cannot_start():
    class M(JobManager):
        def _spawn(self, job, safe, number):
            if number == 2:
                raise OSError("no process for you")
            return super()._spawn(job, safe, number)

    jm = M(lambda job, out: out)
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:exit3")
    _wait(job)
    assert job.status == "error" and job.error["code"] == "worker_died" and job.attempt == 1
    assert "could not start" in job.error["detail"] and "no process for you" in job.error["detail"]
    assert not _retry_events(job)
    assert _wait_idle(jm)
    with open(sysinfo.log_path(), encoding="utf-8") as f:
        assert "no process for you" in f.read()


def test_jk_allocation_failure_message():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:jk_malloc_failure")
    _wait(job)
    err = job.error
    assert err["code"] == "worker_died"
    assert "PySCF が作業用のメモリ（1 スレッドあたり約 3.2 GB の仮想メモリ）を確保できませんでした" in err["message"]
    assert "CVHFallocate_JKArray" in err["detail"] and "allocation failure in the output" in err["detail"]
    assert job.deaths[0]["alloc"] == "jk"


def test_new_job_waits_for_the_previous_worker():
    jm = _manager()
    job = jm.start("x", {"linger": 3}, 1, runner="_worker_runners:result_then_linger")
    _wait(job)
    assert job.status == "done"
    t0 = time.time()
    job2 = jm.start("x", PAYLOAD, 1, runner="_worker_runners:report")
    assert not job.proc.is_alive()          # the lingering worker ended before the new one started
    assert time.time() - t0 < sysinfo_wait_limit()
    _wait(job2)
    assert job2.status == "done"


def sysinfo_wait_limit():
    from orbitus.jobs import PREVIOUS_JOB_WAIT_S
    return PREVIOUS_JOB_WAIT_S + 4


# ------------------------------------------------------------- round 3 (0.2.4)

def _no_child_left(job):
    return all(not a["proc"].is_alive() for a in job.attempts)


@pytest.mark.parametrize("runner", ["bad_shape_event", "bad_shape_error", "bad_kind", "not_a_tuple"])
def test_malformed_message_ends_the_job(runner, tmp_path, monkeypatch):
    """A message that is not (kind, dict) is an unreadable worker: death path, never a stuck job."""
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    jm = _manager()
    t0 = time.time()
    job = jm.start("x", PAYLOAD, 1, runner=f"_worker_runners:{runner}")
    tmpdir = job.tmpdir
    assert job.done.wait(30)
    assert time.time() - t0 < 30
    assert job.status == "error" and job.error["code"] == "worker_died"
    assert not jm.busy() and jm.current is None
    assert not os.path.exists(tmpdir) and os.listdir(tmp_path) == []
    assert _no_child_left(job)
    # an unreadable message is a protocol error, not a native death: no safe-mode retry
    assert job.attempt == 1 and len(job.deaths) == 1 and not _retry_events(job)
    assert not jm.safe_mode
    d = job.deaths[0]
    assert d["decoded"]["class"] == "app_stopped" and "malformed message" in d["text"]
    assert "no retry: the app stopped the worker because its message was unreadable" in d["text"]
    assert "SIGTERM" not in d["summary"] and "killed" not in d["summary"]
    msg = job.error["message"]
    assert msg.startswith("計算プロセスから届いたデータを読めなかったため")
    assert "安全モード" not in msg and "異常終了" not in msg
    assert "（" not in msg.split("．")[0]


def test_exception_in_the_watcher_ends_the_job(tmp_path, monkeypatch):
    """Any unexpected exception in the watcher: error with the traceback, workers stopped,
    scratch folder removed, manager idle."""
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    class M(JobManager):
        def _diagnose(self, job, proc):
            raise RuntimeError("diagnose exploded")

    jm = M(lambda job, out: out)
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:exit3")
    assert job.done.wait(30)
    assert job.status == "error" and job.error["code"] == "watch_failed"
    assert "diagnose exploded" in job.error["detail"] and "Traceback" not in job.error["message"]
    assert jm.current is None and os.listdir(tmp_path) == [] and _no_child_left(job)

    class N(JobManager):
        def _pump(self, job):
            raise ValueError("pump exploded")

    jm = N(lambda job, out: out)
    job = jm.start("x", dict(PAYLOAD, seconds=30), 1, runner="_worker_runners:sleep_then_die")
    assert job.done.wait(30)
    assert job.status == "error" and "pump exploded" in job.error["detail"]
    assert jm.current is None and os.listdir(tmp_path) == [] and _no_child_left(job)
    job2 = jm.start("x", PAYLOAD, 1)          # not busy: a new job can start (and is ended the same way)
    assert job2.done.wait(30) and job2.status == "error"


def test_unreadable_message_is_reported_as_stopped_by_the_app():
    jm = _manager()
    job = jm.start("x", PAYLOAD, 1, runner="_worker_runners:garbage")
    assert job.done.wait(60)
    assert job.status == "error" and job.error["code"] == "worker_died"
    assert job.attempt == 1 and len(job.deaths) == 1 and not _retry_events(job)   # no retry
    d = job.deaths[0]
    assert d["decoded"]["class"] == "app_stopped" and "last message unreadable" in d["text"]
    assert d["summary"].startswith("stopped by OrbiTUS: unreadable message")
    assert _no_child_left(job)


def test_unknown_exit_code_summary_is_not_doubled():
    from orbitus.jobs import Job
    jm = _manager()

    class P:
        exitcode = 9 if sys.platform == "win32" else 42

        def join(self, timeout=None):
            pass

    job = Job("j1", "x", 1)
    job.attempt = 1
    d = jm._diagnose(job, P())
    code = P.exitcode
    assert d["summary"].startswith(f"exit code {code}") and d["summary"].count("exit code") == 1
    assert "((" not in d["summary"] and "(" not in d["summary"]
    job.deaths = [d]
    msg = jm._death_error(job)["message"]
    head = msg.split("）")[0]
    assert head.count("（") == 1 and "(" not in head


@pytest.mark.parametrize("code, platform", [(-9, "darwin"), (3, "win32"), (0xC0000409, "win32"),
                                            (0x40000015, "win32"), (0xE06D7363, "win32"), (-6, "linux")])
def test_error_message_has_no_nested_parentheses(code, platform, monkeypatch):
    from orbitus.jobs import Job
    dec = sysinfo.decode_exit_code(code, platform)
    monkeypatch.setattr(sysinfo, "decode_exit_code", lambda c, p=None: dec)

    class P:
        exitcode = code

        def join(self, timeout=None):
            pass

    job = Job("j1", "x", 1)
    job.attempt = 1
    job.deaths = [_manager()._diagnose(job, P())]
    msg = _manager()._death_error(job)["message"]
    depth = 0
    for ch in msg:
        if ch in "（(":
            depth += 1
            assert depth == 1, msg
        elif ch in "）)":
            depth -= 1
    assert depth == 0 and "、" not in msg and "。" not in msg


def test_many_jobs_back_to_back(tmp_path, monkeypatch):
    """$ORBITUS_TEST_SEQ_JOBS jobs (default 60; 200 and 250 were run by hand for 0.2.4).
    Each job's watcher alone ends its worker; a new job waits for it. No scratch folder
    may remain and never two workers at once (the runner lingers in atexit)."""
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    jm = _manager()
    prev = None
    n = int(os.environ.get("ORBITUS_TEST_SEQ_JOBS", "60"))
    for i in range(n):
        job = jm.start("x", {"linger": 0.15}, 1, runner="_worker_runners:result_then_linger")
        if prev is not None:
            # start() returned only after the previous watcher had ended everything
            assert prev.done.is_set() and _no_child_left(prev)
            assert not os.path.exists(prev.tmpdir)
        assert job.status == "running" or job.done.is_set()
        _wait(job)
        assert job.status == "done", (i, job.error)
        prev = job
    assert prev.done.wait(15)
    assert _no_child_left(prev)
    assert [d for d in os.listdir(tmp_path) if d.startswith("orbitus-j")] == []



def test_concurrent_cancels_all_return_after_the_worker_ended():
    import threading
    jm = _manager()
    job = jm.start("x", dict(PAYLOAD, seconds=30), 1, runner="_worker_runners:sleep_then_die")
    assert _wait_until(lambda: job.worker_info is not None)
    seen = []

    def worker():
        jm.cancel(job.id)
        seen.append((job.done.is_set(), _no_child_left(job)))

    ts = [threading.Thread(target=worker) for _ in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(30)
    assert len(seen) == 6 and all(d and gone for d, gone in seen), seen
    assert job.status == "cancelled" and not os.path.exists(job.tmpdir)
    assert [e["text"] for e in job.events].count("計算を中止しました．") == 1
    # a cancel of a job that has already ended returns at once
    t0 = time.time()
    jm.cancel(job.id)
    assert time.time() - t0 < 1


def test_previous_job_still_ending_gives_its_own_error(monkeypatch):
    from orbitus import jobs as jobs_mod
    monkeypatch.setattr(jobs_mod, "PREVIOUS_JOB_WAIT_S", 0.3)
    jm = _manager()
    job = jm.start("x", {"linger": 3}, 1, runner="_worker_runners:result_then_linger")
    _wait(job)
    assert job.status == "done" and not job.done.is_set()      # its worker lingers in atexit
    assert not jm.busy()                                       # nothing is shown as running
    with pytest.raises(jobs_mod.PreviousJobEnding):
        jm.start("x", PAYLOAD, 1, runner="_worker_runners:report")
    assert jm.last is job and not jm.busy()             # no new job was created
    assert job.done.wait(15)
    job2 = jm.start("x", PAYLOAD, 1, runner="_worker_runners:report")
    _wait(job2)
    assert job2.status == "done"


def test_previous_job_ending_http_answer(server, monkeypatch):
    from orbitus import jobs as jobs_mod

    def refuse(*a, **k):
        raise jobs_mod.PreviousJobEnding()

    server.post("/api/structure", {"example": "H2"})
    monkeypatch.setattr(server.httpd.app.jobs, "start", refuse)
    st, r = server.post("/api/jobs", {"kind": "scf", "settings": {}})
    assert st == 409 and r["error"]["code"] == "previous_job_ending"
    assert r["error"]["message"] == "前の計算プロセスがまだ終了していません．少し待ってから実行してください．"


# ------------------------------------------------------------- round 5 (0.2.4)

def test_crt_instances_filter_and_header():
    from orbitus import jobs
    mods = [(1, r"C:\Windows\System32\UCRTBASE.dll"), (2, r"D:\app\_internal\ucrtbase.dll"),
            (3, r"C:\Windows\System32\msvcrt.dll"), (4, r"D:\app\_internal\python312.dll"),
            (5, r"D:\app\_internal\api-ms-win-crt-stdio-l1-1-0.dll"), (6, r"C:\x\ucrtbased.dll"),
            (7, r"C:\x\notmsvcrt.dll")]
    assert jobs.crt_instances(mods) == [mods[0], mods[1], mods[2], mods[5]]
    assert jobs.crt_instances(mods, {1: "x", 3: "y"}) == [mods[1], mods[5]]
    assert jobs.format_crt_notes("at start", []) == "C runtimes at start: none new"
    line = jobs.format_crt_notes("after loading PySCF", [(r"C:\a\ucrtbase.dll", "stream 1: fd -2 -> reopened (fd 3)"),
                                                         (r"C:\a\msvcrt.dll", "failed (OSError: x)")])
    assert line == (r"C runtimes after loading PySCF: C:\a\ucrtbase.dll: stream 1: fd -2 -> reopened (fd 3); "
                    r"C:\a\msvcrt.dll: failed (OSError: x)")


def test_crt_capture_bookkeeping_with_fakes(monkeypatch, tmp_path):
    """Each runtime instance is re-pointed once, failures are recorded, nothing raises."""
    from orbitus import jobs
    monkeypatch.setattr(jobs.sys, "platform", "win32")
    monkeypatch.setattr(jobs, "_capture_path", str(tmp_path / "out.txt"))
    monkeypatch.setattr(jobs, "_crt_handled", {})
    loaded = [(10, r"C:\Windows\System32\ucrtbase.dll"), (11, r"C:\a\python312.dll")]
    calls = []

    def repoint(handle, path, capture):
        calls.append(handle)
        if handle == 12:
            raise OSError("no __acrt_iob_func")
        return "stream 1: fd -2 -> reopened (fd 3), stream 2: fd -2 -> reopened (fd 4)"

    monkeypatch.setattr(jobs, "_loaded_modules", lambda: list(loaded))
    monkeypatch.setattr(jobs, "_repoint_crt", repoint)
    first = jobs._capture_crt_streams("at start")
    assert first.startswith(r"C runtimes at start: C:\Windows\System32\ucrtbase.dll: stream 1") and calls == [10]
    loaded += [(12, r"C:\Windows\System32\msvcrt.dll"), (13, r"D:\app\_internal\ucrtbase.dll")]
    second = jobs._capture_crt_streams("after loading PySCF")
    assert calls == [10, 12, 13]                                 # 10 not again
    assert r"C:\Windows\System32\msvcrt.dll: failed (OSError: no __acrt_iob_func)" in second
    assert r"D:\app\_internal\ucrtbase.dll: stream 1" in second
    assert jobs._capture_crt_streams("later") == "C runtimes later: none new"

    def boom():
        raise OSError("denied")
    monkeypatch.setattr(jobs, "_loaded_modules", boom)
    assert jobs._capture_crt_streams("x") == "C runtimes x: module list failed (OSError: denied)"
    monkeypatch.setattr(jobs, "_capture_path", None)
    assert jobs._capture_crt_streams("x") is None
    monkeypatch.setattr(jobs.sys, "platform", "darwin")
    monkeypatch.setattr(jobs, "_capture_path", "p")
    assert jobs._capture_crt_streams("x") is None              # Windows only



def test_stream_decision_is_conservative():
    from orbitus import jobs
    assert jobs.stream_decision(-2, None, 900) == "reopen"          # no descriptor: the windowed case
    assert jobs.stream_decision(-1, None, None) == "reopen"
    assert jobs.stream_decision(1, 900, 900) == "capture"
    assert jobs.stream_decision(3, 404, 900) == "other"             # never re-opened: would close handle 404
    assert jobs.stream_decision(1, None, 900) == "unchecked"        # no setter: _get_osfhandle not called
    assert jobs.stream_decision(1, 900, None) == "unchecked"


def test_msvcrt_is_listed_not_repointed():
    from orbitus import jobs
    assert jobs._repoint_crt(7, r"C:\Windows\System32\msvcrt.dll", "x") == "present, not re-pointed"
    assert jobs._repoint_crt(7, r"C:\Windows\System32\MSVCRT.DLL", "x") == "present, not re-pointed"


def test_safe_mode_never_repoints_c_runtimes(monkeypatch, tmp_path):
    """The automatic retry must not run the native re-pointing code again."""
    import types
    from orbitus import jobs
    monkeypatch.setattr(jobs.sys, "platform", "win32")
    monkeypatch.setattr(jobs.os, "dup2", lambda a, b: None)             # keep pytest's own fds
    monkeypatch.setattr(jobs, "faulthandler", types.SimpleNamespace(enable=lambda **k: None))
    monkeypatch.setattr(jobs, "_capture_file", None)
    monkeypatch.setattr(jobs, "_capture_path", None)
    called = []
    monkeypatch.setattr(jobs, "_capture_crt_streams", lambda stage: called.append(stage) or "C runtimes x")
    p = tmp_path / "safe.txt"
    assert jobs._start_capture(str(p), safe=True)
    jobs._capture_file.close()
    head = p.read_text(encoding="utf-8")
    assert "C runtimes: not re-pointed in safe mode" in head and called == []
    q = tmp_path / "normal.txt"
    assert jobs._start_capture(str(q), safe=False)
    jobs._capture_file.close()
    assert called == ["at start"] and "C runtimes x" in q.read_text(encoding="utf-8")


def test_no_c_runtime_is_loaded_by_name():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bad = ('CDLL("ucrtbase', "CDLL('ucrtbase", "cdll.ucrtbase", "find_msvcrt", 'CDLL("msvcrt', "cdll.msvcrt",
           'WinDLL("ucrtbase', "LoadLibrary")
    for base in ("src", "packaging"):
        for dirpath, dirs, files in os.walk(os.path.join(root, base)):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "build", "dist")]
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(dirpath, name), encoding="utf-8") as f:
                        code = "\n".join(l for l in f.read().splitlines() if not l.lstrip().startswith("#"))
                    for b in bad:
                        assert b not in code, (name, b)
