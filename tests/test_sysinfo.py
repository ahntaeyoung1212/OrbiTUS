"""0.2.4: exit-code decoding, memory snapshot and PySCF memory limit, thread defaults."""
import ast
import os

import pytest

import orbitus
from orbitus import sysinfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------- exit codes

@pytest.mark.parametrize("unsigned, cls, name", [
    (0xC0000005, "crash", "STATUS_ACCESS_VIOLATION"),
    (0xC000001D, "crash", "STATUS_ILLEGAL_INSTRUCTION"),
    (0xC00000FD, "crash", "STATUS_STACK_OVERFLOW"),
    (0xC0000409, "crash", "STATUS_STACK_BUFFER_OVERRUN"),
    (0xC0000017, "memory", "STATUS_NO_MEMORY"),
    (0xC000012D, "memory", "STATUS_COMMITMENT_LIMIT"),
    (0xC0000135, "crash", "STATUS_DLL_NOT_FOUND"),
    (0xC0000142, "crash", "STATUS_DLL_INIT_FAILED"),
    (0xC000013A, "killed", "STATUS_CONTROL_C_EXIT"),
    (0xC0000374, "crash", "STATUS_HEAP_CORRUPTION"),
    (0xE06D7363, "crash", "uncaught C++ exception"),
    (0x40000015, "crash", "STATUS_FATAL_APP_EXIT"),
    (0xC000007B, "crash", "STATUS_INVALID_IMAGE_FORMAT"),
])
def test_windows_ntstatus_unsigned_and_negative(unsigned, cls, name):
    signed = unsigned - (1 << 32)
    for code in (unsigned, signed):
        d = sysinfo.decode_exit_code(code, "win32")
        assert d["class"] == cls and d["name"].startswith(name)
        assert d["hex"] == f"0x{unsigned:08X}"
        assert d["ja"] and "、" not in d["ja"]
    assert sysinfo.decode_exit_code(-1073741819, "win32")["name"] == "STATUS_ACCESS_VIOLATION"


def test_small_exit_codes():
    assert sysinfo.decode_exit_code(1)["class"] == "crash"
    w1 = sysinfo.decode_exit_code(1, "win32")
    assert "外部から終了" in w1["ja"]           # exit(1), Task Manager, start-up failure all give 1 on Windows
    d3 = sysinfo.decode_exit_code(3, "win32")
    assert d3["class"] == "crash" and "abort" in d3["name"]
    assert sysinfo.decode_exit_code(0)["class"] == "unknown"


@pytest.mark.parametrize("code, platform, cls, name", [
    (-9, "darwin", "killed", "SIGKILL"),
    (-11, "darwin", "crash", "SIGSEGV"),
    (-6, "darwin", "crash", "SIGABRT"),
    (-4, "darwin", "crash", "SIGILL"),
    (-10, "darwin", "crash", "SIGBUS"),
    (-7, "linux", "crash", "SIGBUS"),
    (-15, "darwin", "killed", "SIGTERM"),
    (-15, "win32", "killed", "SIGTERM"),        # multiprocessing's terminate() on Windows
    (-9, "linux", "killed", "SIGKILL"),
])
def test_posix_signals(code, platform, cls, name):
    d = sysinfo.decode_exit_code(code, platform)
    assert (d["class"], d["name"]) == (cls, name)
    if platform != "win32":
        assert d["hex"] is None                  # no hex for POSIX signals


def test_macos_sigkill_wording():
    ja = sysinfo.decode_exit_code(-9, "darwin")["ja"]
    assert "OS" in ja and "メモリ不足" in ja
    assert "（" not in ja and "(" not in ja           # it goes after （SIGKILL, ...） in the message


@pytest.mark.parametrize("text, kind", [
    ("malloc(3200000000) failed in CVHFallocate_JKArray\n", "jk"),
    ("noise\nmalloc(123) failed\n", "other"),
    ("OpenBLAS error: Memory allocation still failed after 10 retries, giving up.", "other"),
    ("OpenBLAS : Program is Terminated. Because you tried to allocate too many memory regions.", "other"),
    ("Traceback ...\nMemoryError", "other"),
    ("terminate called after throwing an instance of 'std::bad_alloc'", "other"),
    ("OSError: [Errno 12] Cannot allocate memory", "other"),
    ("ImportError: DLL load failed: The paging file is too small for this operation", "other"),
    ("Not enough memory resources are available", "other"),
    ("calling malloc for the buffer", None),     # the bare word is not a failure
    ("", None), (None, None),
])
def test_allocation_failure_patterns(text, kind):
    assert sysinfo.allocation_failure(text) == kind


def test_unknown_values():
    for code in (42, 255, None, "x"):
        d = sysinfo.decode_exit_code(code)
        assert d["class"] == "unknown" and d["ja"]
    d = sysinfo.decode_exit_code(0xC0001234, "win32")
    assert d["class"] == "crash" and "0xC0001234" in d["name"]
    d = sysinfo.decode_exit_code(-33, "darwin")
    assert d["class"] == "crash"


# ----------------------------------------------------------------- memory

def test_memory_snapshot_never_raises_and_has_totals():
    snap = sysinfo.memory_snapshot()
    assert "total_mb" in snap and "available_mb" in snap and "time" in snap
    if snap["total_mb"] is not None and snap["available_mb"] is not None:
        assert 0 < snap["available_mb"] <= snap["total_mb"]
    assert "total" in sysinfo.format_memory(snap)
    assert sysinfo.format_memory(None) == "unknown"


def test_memory_snapshot_survives_a_failing_platform_call(monkeypatch):
    def boom():
        raise OSError("no")
    for name in ("_windows_memory_status", "_macos_memory_status", "_linux_memory_status"):
        monkeypatch.setattr(sysinfo, name, boom)
    snap = sysinfo.memory_snapshot()
    assert "error" in snap and "available_mb" in snap


@pytest.mark.parametrize("avail, normal, safe", [
    (100_000, 4000, 2000),      # plenty: unchanged 4000 in normal mode
    (7000, 3500, 1750),
    (2000, 1000, 500),
    (800, 500, 300),            # lower clamps
    (100, 500, 300),
    (None, 4000, 2000),         # unknown
    (0, 4000, 2000),
])
def test_pyscf_memory_limit(avail, normal, safe):
    assert sysinfo.pyscf_memory_limit_mb(False, avail) == normal
    assert sysinfo.pyscf_memory_limit_mb(True, avail) == safe


def test_max_memory_follows_the_worker_value(monkeypatch):
    monkeypatch.setenv(sysinfo.WORKER_MEMORY_ENV, "1234")
    assert sysinfo.max_memory_mb() == 1234
    monkeypatch.setenv(sysinfo.WORKER_MEMORY_ENV, "nonsense")
    monkeypatch.setattr(sysinfo, "memory_snapshot", lambda: {"available_mb": 3000})
    assert sysinfo.max_memory_mb() == 1500


def test_build_mol_uses_the_limit(monkeypatch):
    from orbitus.engine import calc
    from conftest import settings
    monkeypatch.setenv(sysinfo.WORKER_MEMORY_ENV, "1777")
    mol = calc.build_mol(["H", "H"], [[0, 0, 0], [0, 0, 0.74]], settings(theory="mp2"))
    assert mol.max_memory == 1777


def test_app_log(tmp_path, monkeypatch):
    monkeypatch.setenv(sysinfo.LOG_DIR_ENV, str(tmp_path / "logs"))
    p = sysinfo.append_log("hello\nworld")
    assert p == str(tmp_path / "logs" / "orbitus.log")
    assert "hello\nworld" in open(p, encoding="utf-8").read()
    assert sysinfo.read_tail(p, 5) == "rld\n\n"
    assert sysinfo.read_tail(None) == "" and sysinfo.read_tail(str(tmp_path / "missing")) == ""


def test_read_tail_normalises_crlf(tmp_path):
    """Windows writes text files with CRLF (Python's log, C stdio's capture file); the tail
    is LF text counted after normalisation, on every platform."""
    p = tmp_path / "crlf.txt"
    body = "".join(f"line {i} äö\r\n" for i in range(3000)) + "malloc(1600136448) failed in CVHFallocate_JKArray\r\nend\rlast"
    p.write_bytes(body.encode("utf-8"))
    want = body.replace("\r\n", "\n").replace("\r", "\n")
    for limit in (1, 5, 37, 4000, 20000, 200000):
        assert sysinfo.read_tail(str(p), limit) == want[-limit:]
    assert "\r" not in sysinfo.read_tail(str(p), 4000)
    assert sysinfo.allocation_failure(sysinfo.read_tail(str(p), 4000)) == "jk"
    # a chunk boundary inside a 4-byte UTF-8 character never leaks a replacement character
    q = tmp_path / "wide.txt"
    q.write_bytes(("😀\r\n" * 5000).encode("utf-8"))
    assert sysinfo.read_tail(str(q), 101) == ("😀\n" * 51)[-101:]
    assert sysinfo.read_tail(str(p), 0) == ""


def test_format_memory_has_no_stray_comma():
    s = sysinfo.format_memory({"total_mb": 1, "available_mb": 2, "memory_load_percent": 3,
                               "source": "GlobalMemoryStatusEx", "time": "t"})
    assert s == "total 1 MB, available 2 MB, load 3 % (GlobalMemoryStatusEx, t)"


def test_app_log_line(tmp_path, monkeypatch):
    monkeypatch.setenv(sysinfo.LOG_DIR_ENV, str(tmp_path))
    p = sysinfo.append_log_line("app start: OrbiTUS 0.2.4, pid 1")
    lines = open(p, encoding="utf-8").read().splitlines()
    assert len(lines) == 1 and lines[0].endswith("app start: OrbiTUS 0.2.4, pid 1")


def test_log_dir_per_platform(monkeypatch):
    monkeypatch.delenv(sysinfo.LOG_DIR_ENV, raising=False)
    monkeypatch.setattr(sysinfo.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", os.path.join("C:", "Users", "s", "AppData", "Local"))
    assert sysinfo.log_dir() == os.path.join("C:", "Users", "s", "AppData", "Local", "OrbiTUS", "logs")
    monkeypatch.setattr(sysinfo.sys, "platform", "darwin")
    assert sysinfo.log_dir() == os.path.expanduser("~/Library/Logs/OrbiTUS")


# --------------------------------------------------------- thread defaults

def test_thread_defaults_per_platform():
    td = orbitus._thread_defaults
    assert td("darwin", 32) == {"OPENBLAS_NUM_THREADS": "4"}
    for cpus in (None, 1, 4, 16, 64):
        assert td("win32", cpus) == {"OPENBLAS_NUM_THREADS": "4", "OMP_NUM_THREADS": "2"}
    assert td("linux", 16) == {}


def test_thread_defaults_record_what_the_app_set():
    env = {}
    orbitus._apply_thread_defaults(env, "win32", 16)        # a private dict: the real environment is untouched
    assert env["OPENBLAS_NUM_THREADS"] == "4" and env["OMP_NUM_THREADS"] == "2"
    assert sysinfo.app_thread_defaults(env) == {"OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"}
    orbitus._apply_thread_defaults(env, "win32", 16)        # launcher first, then the package: kept
    assert sysinfo.app_thread_defaults(env) == {"OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"}
    user = {"OMP_NUM_THREADS": "16"}                        # set by the user before the app started
    orbitus._apply_thread_defaults(user, "win32", 16)
    assert user["OMP_NUM_THREADS"] == "16"
    assert sysinfo.app_thread_defaults(user) == {"OPENBLAS_NUM_THREADS"}
    child = dict(user)                                      # a worker re-runs it with the inherited env
    orbitus._apply_thread_defaults(child, "win32", 16)
    assert child == user
    mac = {}
    orbitus._apply_thread_defaults(mac, "darwin", 32)
    assert mac == {"OPENBLAS_NUM_THREADS": "4", "ORBITUS_THREAD_DEFAULTS": "OPENBLAS_NUM_THREADS=4"}


@pytest.mark.parametrize("value, n", [
    ("4", 4), (" 8 ", 8), ("4,2", 4), ("16,4,1", 16), ("", None), ("abc", None), ("0", None),
    ("-2", None), (",2", None), (None, None), ("2.5", None),
])
def test_thread_count(value, n):
    assert orbitus._thread_count(value) == n
    assert sysinfo.thread_count(value) == n


@pytest.mark.parametrize("omp", ["", "abc", "0", " "])
def test_unusable_omp_value_is_treated_as_unset(omp):
    env = {"OMP_NUM_THREADS": omp}
    orbitus._apply_thread_defaults(env, "win32", 16)
    assert env["OMP_NUM_THREADS"] == "2" and "OMP_NUM_THREADS" in sysinfo.app_thread_defaults(env)


def test_inherited_record_does_not_override_a_user_value():
    # e.g. a terminal opened from a process that inherited OrbiTUS's environment
    env = {"ORBITUS_THREAD_DEFAULTS": "OPENBLAS_NUM_THREADS=4;OMP_NUM_THREADS=2", "OMP_NUM_THREADS": "8"}
    orbitus._apply_thread_defaults(env, "win32", 16)
    assert env["OMP_NUM_THREADS"] == "8"
    assert sysinfo.app_thread_defaults(env) == {"OPENBLAS_NUM_THREADS"}
    assert env["ORBITUS_THREAD_DEFAULTS"] == "OPENBLAS_NUM_THREADS=4"
    old = {"ORBITUS_THREAD_DEFAULTS": "OMP_NUM_THREADS", "OMP_NUM_THREADS": "8"}   # 0.2.4 round-2 format
    orbitus._apply_thread_defaults(old, "win32", 16)
    assert old["OMP_NUM_THREADS"] == "8" and "OMP_NUM_THREADS" not in sysinfo.app_thread_defaults(old)
    stale = {"ORBITUS_THREAD_DEFAULTS": "OMP_NUM_THREADS=2", "OMP_NUM_THREADS": "8"}
    orbitus._apply_thread_defaults(stale, "linux", 16)
    assert "ORBITUS_THREAD_DEFAULTS" not in stale and stale["OMP_NUM_THREADS"] == "8"


@pytest.mark.parametrize("avail_gib, cpus, n", [
    (None, 16, 2), (None, 2, 1),
    (9.8, 16, 2), (12.0, 16, 3), (20.0, 16, 4), (100.0, 16, 4),
    (5.2, 16, 1), (4.0, 16, 1), (1.0, 16, 1), (0, 16, 1),
    (100.0, 4, 2), (100.0, 2, 1), (100.0, 1, 1), (100.0, None, 1), (100.0, 6, 3),
])
def test_commit_threads(avail_gib, cpus, n):
    avail = None if avail_gib is None else avail_gib * sysinfo.GIB
    assert sysinfo.commit_threads(avail, cpus) == n


def _snap(avail_commit_gib, avail_gib=8.0):
    return {"available_mb": int(avail_gib * 1024),
            "commit_available_mb": None if avail_commit_gib is None else int(avail_commit_gib * 1024)}


def test_worker_thread_plan():
    V = orbitus.THREAD_VARS
    app = {"OPENBLAS_NUM_THREADS": "4", "OMP_NUM_THREADS": "2",
           "ORBITUS_THREAD_DEFAULTS": "OPENBLAS_NUM_THREADS=4;OMP_NUM_THREADS=2"}
    up, info = sysinfo.worker_thread_plan("win32", app, _snap(12.0), 16, False, V)
    assert up == {"OMP_NUM_THREADS": "3"} and info["omp_threads"] == 3 and info["thread_source"] == "commit"
    assert not info["low_commit"]
    up, info = sysinfo.worker_thread_plan("win32", app, _snap(5.0), 16, False, V)
    assert up == {"OMP_NUM_THREADS": "1"} and info["low_commit"]
    up, info = sysinfo.worker_thread_plan("win32", app, _snap(None), 16, False, V)
    assert up == {"OMP_NUM_THREADS": "2"} and info["thread_source"] == "commit_unknown"
    user = {"OPENBLAS_NUM_THREADS": "4", "OMP_NUM_THREADS": "16", "ORBITUS_THREAD_DEFAULTS": "OPENBLAS_NUM_THREADS=4"}
    up, info = sysinfo.worker_thread_plan("win32", user, _snap(12.0), 16, False, V)
    assert up == {} and info["omp_threads"] == 16 and info["thread_source"] == "user"
    up, info = sysinfo.worker_thread_plan("win32", user, _snap(12.0), 16, True, V)
    assert up == {v: "1" for v in V} and info["omp_threads"] == 1 and info["thread_source"] == "safe"
    up, info = sysinfo.worker_thread_plan("darwin", {"OPENBLAS_NUM_THREADS": "4"}, _snap(None), 32, False, V)
    assert up == {} and info["omp_threads"] is None and info["thread_source"] == "library"
    # Windows: never left to the library default (one thread per CPU: the 51 GB case)
    for omp in ("", "abc", "0", None):
        env = {"OPENBLAS_NUM_THREADS": "4", "ORBITUS_THREAD_DEFAULTS": "OPENBLAS_NUM_THREADS=4"}
        if omp is not None:
            env["OMP_NUM_THREADS"] = omp
        up, info = sysinfo.worker_thread_plan("win32", env, _snap(12.0), 16, False, V)
        assert up == {"OMP_NUM_THREADS": "3"} and info["thread_source"] == "commit" and info["omp_threads"] == 3
    nested = {"OMP_NUM_THREADS": "4,2"}                     # libgomp's nested form: the user's, 4 threads
    up, info = sysinfo.worker_thread_plan("win32", nested, _snap(12.0), 16, False, V)
    assert up == {} and info["thread_source"] == "user" and info["omp_threads"] == 4


@pytest.mark.parametrize("start, source, omp", [
    ({}, "commit", "3"),
    ({"OMP_NUM_THREADS": ""}, "commit", "3"),
    ({"OMP_NUM_THREADS": "abc"}, "commit", "3"),
    ({"OMP_NUM_THREADS": "4,2"}, "user", "4,2"),
    ({"OMP_NUM_THREADS": "8"}, "user", "8"),
    ({"OMP_NUM_THREADS": "8", "ORBITUS_THREAD_DEFAULTS": "OMP_NUM_THREADS=2"}, "user", "8"),
    ({"OMP_NUM_THREADS": "2", "ORBITUS_THREAD_DEFAULTS": "OMP_NUM_THREADS=2"}, "commit", "3"),
])
def test_thread_plan_through_launcher_package_and_worker(start, source, omp):
    """Windows: launcher -> package (both at start-up) -> worker (inherits the environment)."""
    ns = _launcher_namespace()
    env = dict(start)
    ns["_apply_thread_defaults"](env, "win32", 16)          # the frozen launcher
    orbitus._apply_thread_defaults(env, "win32", 16)        # import orbitus in the parent
    child = dict(env)                                       # the spawned worker inherits it ...
    ns["_apply_thread_defaults"](child, "win32", 16)        # ... and re-runs the launcher
    orbitus._apply_thread_defaults(child, "win32", 16)      # ... and imports orbitus
    assert child == env
    up, info = sysinfo.worker_thread_plan("win32", child, _snap(12.0), 16, False, orbitus.THREAD_VARS)
    child.update(up)
    assert info["thread_source"] == source and child["OMP_NUM_THREADS"] == omp


def test_thread_plan_text():
    app = {"OMP_NUM_THREADS": "2", "ORBITUS_THREAD_DEFAULTS": "OMP_NUM_THREADS=2"}
    _, info = sysinfo.worker_thread_plan("win32", app, _snap(9.8), 16, False, orbitus.THREAD_VARS)
    lines = sysinfo.thread_plan_text(info, "win32")
    assert lines == ["この計算は 2 スレッドで実行します（仮想メモリの空き 9.8 GB，CPU 16 個）．"]
    _, info = sysinfo.worker_thread_plan("win32", app, _snap(4.5), 16, False, orbitus.THREAD_VARS)
    lines = sysinfo.thread_plan_text(info, "win32")
    assert len(lines) == 2 and "仮想メモリの空きが少なく" in lines[1] and "システムドライブ" in lines[1]
    _, info = sysinfo.worker_thread_plan("win32", app, _snap(9.8), 16, True, orbitus.THREAD_VARS)
    assert sysinfo.thread_plan_text(info, "win32")[0].startswith("この計算は安全モード（1 スレッド）")
    _, info = sysinfo.worker_thread_plan("darwin", {}, _snap(None, 400.0), 32, False, orbitus.THREAD_VARS)
    assert sysinfo.thread_plan_text(info, "darwin") == []      # no OpenMP in PySCF's macOS build: no thread line
    _, info = sysinfo.worker_thread_plan("darwin", {}, _snap(None, 400.0), 32, True, orbitus.THREAD_VARS)
    assert sysinfo.thread_plan_text(info, "darwin")[0].startswith("この計算は安全モード（1 スレッド）")
    _, info = sysinfo.worker_thread_plan("linux", {"OMP_NUM_THREADS": "8"}, _snap(None, 64.0), 16, False,
                                         orbitus.THREAD_VARS)
    assert sysinfo.thread_plan_text(info, "linux") == ["この計算は 8 スレッドで実行します（メモリの空き 64.0 GB，CPU 16 個，OMP_NUM_THREADS の設定による）．"]
    for line in lines:
        assert "、" not in line and "。" not in line


def test_usable_memory_on_windows_is_the_smaller_of_ram_and_commit():
    snap = {"available_mb": 7000, "commit_available_mb": 3000}
    assert sysinfo.usable_memory_mb(snap, "win32") == 3000
    assert sysinfo.usable_memory_mb(snap, "darwin") == 7000
    assert sysinfo.usable_memory_mb({"available_mb": None, "commit_available_mb": 3000}, "win32") == 3000
    assert sysinfo.usable_memory_mb({}, "win32") is None
    assert sysinfo.pyscf_memory_limit_mb(False, sysinfo.usable_memory_mb(snap, "win32")) == 1500


@pytest.mark.parametrize("commit_gib, threads, safe, expected", [
    (12.0, 3, False, int(0.5 * (12.0 * 1024 - 3 * 3.3 * 1024))),     # 1075 MB
    (9.8, 2, False, int(0.5 * (9.8 * 1024 - 2 * 3.3 * 1024))),       # 1638 MB
    (100.0, 4, False, 4000),                                         # plenty: the upper clamp
    (5.0, 1, False, 870),
    (3.0, 1, False, 500),                                            # nothing left: the lower clamp, not "unknown"
    (5.0, 4, True, int(0.25 * (5.0 * 1024 - 1 * 3.3 * 1024))),       # safe: 1 thread
])
def test_windows_memory_limit_leaves_room_for_the_jk_buffers(commit_gib, threads, safe, expected):
    snap = {"available_mb": 64 * 1024, "commit_available_mb": int(commit_gib * 1024)}
    got = sysinfo.worker_memory_limit_mb(safe, snap, "win32", threads)
    assert abs(got - expected) <= 1
    if got > (500 if not safe else 300):          # above the lower clamp the two budgets fit the commit
        assert got + (1 if safe else threads) * 3.3 * 1024 <= commit_gib * 1024
    # other platforms: unchanged (4000 MB with plenty of memory)
    assert sysinfo.worker_memory_limit_mb(False, {"available_mb": 400_000}, "darwin", 16) == 4000
    assert sysinfo.worker_memory_limit_mb(False, {"available_mb": 7000}, "linux", 8) == 3500
    assert sysinfo.worker_memory_limit_mb(False, {}, "win32", 2) == 4000      # unknown


def test_launcher_rotates_the_log_before_opening_it(tmp_path):
    ns = _launcher_namespace()
    assert ns["_LOG_MAX_BYTES"] == sysinfo.LOG_MAX_BYTES
    p = tmp_path / "orbitus.log"
    p.write_bytes(b"x" * 100)
    ns["_rotate_log"](str(p))
    assert p.exists() and not (tmp_path / "orbitus.log.old").exists()        # small: kept
    p.write_bytes(b"y" * (sysinfo.LOG_MAX_BYTES + 1))
    (tmp_path / "orbitus.log.old").write_bytes(b"older")
    ns["_rotate_log"](str(p))
    assert not p.exists() and (tmp_path / "orbitus.log.old").stat().st_size == sysinfo.LOG_MAX_BYTES + 1
    ns["_rotate_log"](str(tmp_path / "missing.log"))                        # best effort: never raises
    src = open(os.path.join(ROOT, "packaging", "launcher.py"), encoding="utf-8").read()
    assert src.index("_rotate_log(path)") < src.index('stream = open(path, "a"')


def _launcher_namespace():
    with open(os.path.join(ROOT, "packaging", "launcher.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    keep = [n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name in ("_thread_defaults", "_apply_thread_defaults",
                                                             "_thread_count", "_recorded_defaults", "_rotate_log")
            or isinstance(n, ast.Assign) and any(getattr(t, "id", "").startswith(("_MACOS_", "_WINDOWS_", "_THREAD_",
                                                                                   "_LOG_"))
                                                 for t in n.targets)]
    ns = {"os": os, "sys": __import__("sys")}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "launcher.py", "exec"), ns)
    return ns


def test_launcher_and_package_defaults_are_equal():
    ns = _launcher_namespace()
    for platform in ("darwin", "win32", "linux"):
        for cpus in (None, 1, 2, 3, 4, 8, 12, 16, 20, 32, 64):
            assert ns["_thread_defaults"](platform, cpus) == orbitus._thread_defaults(platform, cpus)
        for start in ({}, {"OMP_NUM_THREADS": "16"}, {"OPENBLAS_NUM_THREADS": "1"},
                      {"ORBITUS_THREAD_DEFAULTS": "OMP_NUM_THREADS", "OMP_NUM_THREADS": "2"},
                      {"ORBITUS_THREAD_DEFAULTS": "OMP_NUM_THREADS=2", "OMP_NUM_THREADS": "2"},
                      {"ORBITUS_THREAD_DEFAULTS": "OMP_NUM_THREADS=2", "OMP_NUM_THREADS": "8"},
                      {"OMP_NUM_THREADS": ""}, {"OMP_NUM_THREADS": "abc"}, {"OMP_NUM_THREADS": "4,2"}):
            a, b = dict(start), dict(start)
            ns["_apply_thread_defaults"](a, platform, 16)
            orbitus._apply_thread_defaults(b, platform, 16)
            assert a == b
            ns["_apply_thread_defaults"](b, platform, 16)          # launcher, then package, then a worker
            assert a == b
    for name in ("_MACOS_OPENBLAS_THREADS", "_WINDOWS_OPENBLAS_THREADS", "_WINDOWS_OMP_THREADS", "_THREAD_DEFAULTS_ENV"):
        assert ns[name] == getattr(orbitus, name)
    for v in ("4", "4,2", "", "abc", None, "0"):
        assert ns["_thread_count"](v) == orbitus._thread_count(v)
    assert orbitus._THREAD_DEFAULTS_ENV == sysinfo.THREAD_DEFAULTS_ENV


def test_no_omp_stacksize_anywhere():
    """Windows commits a whole OpenMP stack per thread: the app must never set it."""
    for rel in ("src/orbitus/__init__.py", "packaging/launcher.py", "src/orbitus/jobs.py", "src/orbitus/sysinfo.py"):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            text = f.read()
        assert 'environ["OMP_STACKSIZE"]' not in text and "OMP_STACKSIZE\"," not in text
