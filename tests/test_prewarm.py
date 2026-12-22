"""Loading a structure waits for the imports of the start (``orbitus.__main__._prewarm``).

Two threads that import pymatgen at the same time can get half-made modules; the point group was "?" then."""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

import pytest

from conftest import Client
from orbitus import __main__ as entry
from orbitus import server as srv

SRC = os.path.dirname(os.path.dirname(os.path.abspath(srv.__file__)))


@pytest.fixture
def start_app(tmp_path, monkeypatch):
    """start_app(prewarm) -> Client of an app started by ``main()`` with that pre-warm."""
    monkeypatch.setenv("ORBITUS_SETTINGS", "x")            # main() sets both: restored after the test
    monkeypatch.setenv("ORBITUS_WORKSPACE", "x")
    closing, made, threads = threading.Event(), [], []
    real = srv.serve_in_thread

    def serve(*a, **k):
        made.append(real(*a, **k)[0])
        return made[-1], None

    def start(prewarm):
        monkeypatch.setattr(entry, "_prewarm", prewarm)
        monkeypatch.setattr(srv, "serve_in_thread", serve)
        monkeypatch.setattr(srv, "wait_forever", closing.wait)
        threads.append(threading.Thread(target=entry.main, daemon=True, args=(
            ["--no-window", "--settings", str(tmp_path / "s.json"), "--workspace", str(tmp_path / "ws")],)))
        threads[-1].start()
        end = time.time() + 30
        while not made and time.time() < end:
            time.sleep(0.01)
        return Client(srv.url_of(made[0]).rstrip("/"), made[0].app.token)

    yield start
    closing.set()
    for t in threads:
        t.join(30)


def _load_in_thread(client, body):
    answers = []
    t = threading.Thread(target=lambda: answers.append(client.post("/api/structure", body)), daemon=True)
    t.start()
    return t, answers


@pytest.mark.parametrize("body, group", [({"example": "H2O"}, "C2v"), ({"example": "crystal-Si"}, None)])
def test_a_load_waits_for_a_slow_prewarm(start_app, body, group):
    release = threading.Event()
    client = start_app(lambda: release.wait(60))
    try:
        t, answers = _load_in_thread(client, body)
        t.join(3)
        assert t.is_alive() and not answers                # it waits …
        t0 = time.time()
        st, state = client.get("/api/state")               # … and the other requests are answered
        assert st == 200 and state["structure"] is None and time.time() - t0 < 2
    finally:
        release.set()
    t.join(60)
    st, r = answers[0]
    assert st == 200
    if group:
        assert r["point_group"]["schoenflies"] == group


def test_a_failing_prewarm_does_not_block(start_app, monkeypatch):
    monkeypatch.setattr(threading, "excepthook", lambda args: None)

    def fails():
        raise ImportError("on purpose")
    st, r = start_app(fails).post("/api/structure", {"example": "H2O"})
    assert st == 200 and r["point_group"]["schoenflies"] == "C2v"


def test_the_wait_has_an_end(start_app, monkeypatch):
    monkeypatch.setattr(srv, "PREWARM_WAIT_S", 0.3)
    release = threading.Event()
    client = start_app(lambda: release.wait(60))
    try:
        st, r = client.post("/api/structure", {"example": "H2O"})
        assert st == 200 and r["point_group"]["schoenflies"] == "C2v" and not release.is_set()
    finally:
        release.set()


def test_real_starts_with_an_immediate_load(tmp_path):
    env = {**os.environ, "PYTHONPATH": SRC, "ORBITUS_LOG_DIR": str(tmp_path / "logs")}
    groups = []
    for _ in range(10):
        p = subprocess.Popen([sys.executable, "-u", "-m", "orbitus", "--no-window", "--settings", str(tmp_path / "s.json"),
                              "--workspace", str(tmp_path / "ws")], env=env, stdout=subprocess.PIPE, text=True)
        try:
            base = re.search(r"http://127\.0\.0\.1:\d+", p.stdout.readline()).group(0)
            with urllib.request.urlopen(base + "/", timeout=30) as r:
                token = re.search(r'name="orbitus-token" content="([^"]+)"', r.read().decode()).group(1)
            st, r = Client(base, token).post("/api/structure", {"example": "H2O"})
            groups.append(r["point_group"]["schoenflies"] if st == 200 else json.dumps(r))
        finally:
            p.terminate()
            p.wait(30)
            p.stdout.close()
    assert groups == ["C2v"] * 10
