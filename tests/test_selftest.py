import base64
import json
import os
import threading
import time
import urllib.request

import pytest

from conftest import Client
from orbitus import server as srv
from orbitus.selftest import SelfTest

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
PNG_URL = "data:image/png;base64," + base64.b64encode(PNG).decode()


def _client(httpd):
    return Client(srv.url_of(httpd).rstrip("/"), httpd.app.token)


def test_report_endpoint_404_without_selftest(server):
    st, r = server.post("/api/selftest/report", {"ok": True})
    assert st == 404 and r["error"]["code"] == "not_found"


@pytest.fixture
def selftest_server(tmp_path):
    finished = []
    ev = threading.Event()

    def on_finish(code):
        finished.append(code)
        ev.set()
    st = SelfTest(tmp_path / "st", timeout=60, on_finish=on_finish)
    httpd, _ = srv.serve_in_thread(0, st.workspace, st)
    yield httpd, st, finished, ev
    srv.shutdown(httpd)


def test_report_written_and_shutdown_triggered(selftest_server):
    httpd, st, finished, ev = selftest_server
    c = _client(httpd)
    assert st.workspace.startswith(st.dir)
    body = {"ok": True, "user_agent": "pytest", "steps": [{"name": "load_h2o", "ok": True, "detail": "", "seconds": 0.4}],
            "errors": [], "images": {"orbital_homo": PNG_URL, "vib-1": base64.b64encode(PNG).decode()}}
    s, r = c.post("/api/selftest/report", body)
    assert s == 200, r
    assert set(map(os.path.basename, r["written"])) == {"report.json", "orbital_homo.png", "vib-1.png"}
    with open(os.path.join(st.dir, "report.json"), encoding="utf-8") as f:
        rep = json.load(f)
    assert rep["ok"] is True and rep["steps"][0]["name"] == "load_h2o"
    assert "received_at" in rep and rep["versions"]["pyscf"] and rep["frozen"] is False and rep["platform"]
    assert "orbital_homo" not in json.dumps(rep.get("steps"))
    with open(os.path.join(st.dir, "orbital_homo.png"), "rb") as f:
        assert f.read() == PNG
    assert ev.wait(5) and finished == [0] and st.exit_code == 0
    assert os.path.exists(st.log_path)
    # a second report is refused
    s, r = c.post("/api/selftest/report", body)
    assert s == 400


def test_failed_report_exit_code_1(selftest_server):
    httpd, st, finished, ev = selftest_server
    s, r = _client(httpd).post("/api/selftest/report", {"ok": False, "errors": ["orbital view empty"]})
    assert s == 200 and ev.wait(5) and finished == [1]


@pytest.mark.parametrize("images", [
    {"../evil": PNG_URL}, {"a" * 41: PNG_URL}, {"bad name": PNG_URL},
    {"x": "data:image/jpeg;base64," + base64.b64encode(PNG).decode()},
    {"x": "data:image/png;base64,@@@"}, {"x": base64.b64encode(b"GIF89a").decode()}, {"x": 5},
])
def test_bad_images_rejected(selftest_server, images):
    httpd, st, finished, ev = selftest_server
    s, r = _client(httpd).post("/api/selftest/report", {"ok": True, "images": images})
    assert s == 400 and r["error"]["code"] == "bad_report"
    assert not os.path.exists(os.path.join(st.dir, "report.json"))
    assert finished == [] and st.exit_code is None
    assert not any(f.endswith(".png") for f in os.listdir(st.dir))


def test_timeout_writes_report(tmp_path):
    codes = []
    st = SelfTest(tmp_path / "t", timeout=0.5, on_finish=codes.append)
    st.start_timer()
    assert st.done.wait(5)
    with open(os.path.join(st.dir, "report.json"), encoding="utf-8") as f:
        rep = json.load(f)
    assert rep == {**rep, "ok": False, "errors": ["timeout"]}
    time.sleep(0.5)
    assert codes == [2] and st.exit_code == 2


def test_selftest_log_records_stages(selftest_server):
    httpd, st, finished, ev = selftest_server
    c = _client(httpd)
    c.post("/api/structure", {"example": "H2O"})
    r = c.run_job("scf")
    assert r["status"] == "done"
    with open(st.log_path, encoding="utf-8") as f:
        log = f.read()
    assert "stage: SCF 計算中" in log
    # 0.2.4: the worker's own figures (the Windows CI reads commit_available_mb from here)
    import re
    m = re.search(r"\[j\d+ scf\] worker plan: attempt=1 commit_available_mb=(\S+) available_mb=(\S+) "
                  r"omp_threads=\S+ thread_source=\S+ max_memory_mb=(\d+) safe_mode=False", log)
    assert m, log
    import sys
    if sys.platform == "win32":
        assert float(m.group(1)) > 0


def test_main_no_window_selftest_timeout(tmp_path, monkeypatch):
    """The real entry point in --no-window self-test mode: timeout -> exit 2, report written."""
    monkeypatch.setenv("ORBITUS_WORKSPACE", str(tmp_path / "unused"))  # restored after the test
    from orbitus.__main__ import main
    d = tmp_path / "m"
    t0 = time.time()
    code = main(["--no-window", "--self-test", str(d), "--self-test-timeout", "1"])
    assert code == 2 and time.time() - t0 < 15
    with open(d / "report.json", encoding="utf-8") as f:
        assert json.load(f)["errors"] == ["timeout"]
    assert (d / "workspace").is_dir() and (d / "server.log").exists()
    # the self-test never uses the user's settings: DIR/settings.json points at DIR/workspace,
    # and the override is dropped so that the scenario can change the folder
    with open(d / "settings.json", encoding="utf-8") as f:
        assert json.load(f)["workspace"] == str(d / "workspace")
    assert os.environ["ORBITUS_SETTINGS"] == str(d / "settings.json")
    assert "ORBITUS_WORKSPACE" not in os.environ


def test_selftest_steps_read_the_dom_through_the_harness():
    """0.3.0: the steps live in features/*-selftest.js. Every DOM read goes through the harness's
    $ / $$, which run the store's pending flush first (0.2.4: a hidden window delays it)."""
    import glob
    import re
    js = os.path.join(os.path.dirname(srv.__file__), "web", "js")
    files = sorted(glob.glob(os.path.join(js, "features", "*-selftest.js")) + glob.glob(os.path.join(js, "*-selftest.js")))
    assert len(files) >= 8
    raw = re.compile(r"\bquerySelector(All)?\s*\(|\bgetElement(s)?By\w+\s*\(")
    for path in files:
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if not line.lstrip().startswith(("//", "*", "/*")):
                    assert not raw.search(line), f"{os.path.basename(path)}:{n}: use $ / $$ of the harness"
    with open(os.path.join(js, "selftest.js"), encoding="utf-8") as f:
        text = f.read()
    for name in ("$", "$$"):
        body = text.split(f"const {name} = (sel, root) => {{", 1)[1]
        assert body.lstrip().startswith("flushNow();")


def test_drawings_over_a_level_do_not_take_its_clicks():
    """The level diagrams look up the element under the mouse: a leader line, the gap arrow and the
    counters lie over levels and round buttons and must let the mouse through (found on the first Windows run)."""
    import re
    css = os.path.join(os.path.dirname(srv.__file__), "web", "css")
    rules = {}
    for name in ("app.css", "ligandfield.css", "casscf.css"):
        with open(os.path.join(css, name), encoding="utf-8") as f:
            for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)):
                for s in sel.split(","):
                    rules[s.strip()] = rules.get(s.strip(), "") + body
    for sel in (".leader", ".lvl-svg .gap", ".pick-eye-n", ".lf-link", ".lf-off"):
        assert "pointer-events: none" in rules[sel], sel


def test_tests_give_node_a_file_and_not_a_long_command_line():
    """Windows refuses command lines over 32 767 characters (WinError 206): scripts and data go through files."""
    import glob
    import re
    for path in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "*.py")):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for call in re.findall(r"subprocess\.(?:run|Popen)\(\[(?:NODE|node|[\"']node[\"'])[^\]]*\]", text):
            assert not re.search(r"[\"'](-e|--eval|-p)[\"']|json\.dumps", call), f"{os.path.basename(path)}: {call[:80]}"
