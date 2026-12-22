"""The tolerance of the point group that the user set stays when a result is analysed with a tighter one."""

import json
import os
import shutil
import subprocess

import pytest

import orbitus

HERE = os.path.dirname(os.path.abspath(__file__))
JSDIR = os.path.join(os.path.dirname(orbitus.__file__), "web", "js")
WATER = "3\n\nO 0 0 0\nH 0 0.76 0.59\nH 0 -0.76 0.59\n"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_page_keeps_the_tolerance_of_the_user():
    p = subprocess.run(["node", os.path.join(HERE, "tolerance_check.mjs"), JSDIR], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    # [value for the next structure, value shown for the structure on screen]
    assert json.loads(p.stdout.strip().splitlines()[-1]) == [[0.05, 0.05], [0.05, 0.01], [0.05, 0.05]]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_reload_restores_the_symmetrize_box():
    p = subprocess.run(["node", os.path.join(HERE, "tolerance_check.mjs"), JSDIR], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    # [box, tolerance]: switched off, on, a crystal, an answer without load_options
    assert json.loads(p.stdout.strip().splitlines()[-2]) == [[False, 0.05], [True, 0.05], [True, 0.1], [True, 0.1]]
    with open(os.path.join(JSDIR, "main.js"), encoding="utf-8") as f:
        assert "restoreLoadOptions(state, st)" in f.read()


def test_state_reports_the_tolerance_of_the_load(server):
    """After a reload the page takes the value from here, not from the structure (0.01 after geometry/use)."""
    code, s = server.post("/api/structure", {"text": WATER, "filename": "w.xyz", "tolerance": 0.05, "symmetrize": True})[:2]
    assert code == 200 and s["point_group"]["tolerance"] == 0.05
    coords = [[a["x"], a["y"], a["z"]] for a in s["atoms"]]
    code, r = server.post("/api/geometry/use", {"coords": coords})[:2]
    assert code == 200 and r["structure"]["point_group"]["tolerance"] == 0.01
    st = server.get("/api/state")[1]
    assert st["structure"]["point_group"]["tolerance"] == 0.01
    assert st["load_options"] == {"symmetrize": True, "tolerance": 0.05}
