"""web/js/ligandfield-math.js (stage SL) under node; skipped without node.
The page's names, dⁿ, formulas and fragment checks must agree with engine/fragments.py, and the
aggregated level links of a real result (H2O = O + H2, HF/STO-3G) must keep the sum rule."""

import json
import os
import shutil
import subprocess

import pytest

import orbitus
from orbitus.engine import fragments as fr
from orbitus.engine import xyzio

from conftest import prepare, settings  # noqa: F401

NODE = shutil.which("node")
HERE = os.path.dirname(os.path.abspath(__file__))
JSDIR = os.path.join(os.path.dirname(orbitus.__file__), "web", "js")

pytestmark = pytest.mark.skipif(NODE is None, reason="node not available")


def _engine_ok(symbols, frags, charge):
    try:
        fr.check_fragments(symbols, settings(theory="hf", basis="sto-3g", charge=charge), frags)
        return True
    except fr.FragmentError:
        return False


def test_math_agrees_with_engine(tmp_path):
    st = settings(theory="hf", basis="sto-3g")
    symbols, W, pg, sym = prepare("H2O", tolerance=0.05)
    frags = fr.check_fragments(symbols, st, [{"atoms": [0], "charge": 0, "spin": 0}, {"atoms": [1, 2], "charge": 0, "spin": 0}])
    res = fr.run(symbols, W, st, sym, frags)[0]
    names = [[n, q, fr.ion_name(n, q)] for n, q in [("Ti", 4), ("F6", -6), ("(CO)6", 0), ("Fe", 2), ("O", -2), ("Cl", -1), ("H2", 0)]]
    dcounts = [[el, q, fr.d_count(el, q)] for el, q in [("Ti", 4), ("Fe", 2), ("Fe", 3), ("Co", 3), ("Ni", 0), ("Pt", 2), ("Cr", 0), ("Zn", 2), ("Cu", 1)]]
    syms = ["Fe", "C", "N", "H", "O", "C", "H", "Cl"]
    formulas = [[syms, a, xyzio.formula([syms[i] for i in a])] for a in ([0], [1, 2], [3, 4, 3], [5, 6, 6, 6, 7], [7, 0], [4, 3, 3])]
    cases = []
    tif = ["Ti", "F", "F", "F", "F", "F", "F"]
    for fl, q in [
        ([{"atoms": [0], "charge": 4, "spin": 0}, {"atoms": [1, 2, 3, 4, 5, 6], "charge": -6, "spin": 0}], -2),
        ([{"atoms": [0], "charge": 4, "spin": 0}, {"atoms": [1, 2, 3, 4, 5, 6], "charge": -6, "spin": 0}], 0),
        ([{"atoms": [0], "charge": 3, "spin": 0}, {"atoms": [1, 2, 3, 4, 5, 6], "charge": -5, "spin": 0}], -2),
        ([{"atoms": [0], "charge": 3, "spin": 1}, {"atoms": [1, 2, 3, 4, 5, 6], "charge": -5, "spin": 1}], -2),
        ([{"atoms": [0, 1], "charge": 0, "spin": 0}, {"atoms": [1, 2, 3, 4, 5, 6], "charge": -2, "spin": 0}], -2),
        ([{"atoms": [0], "charge": 0, "spin": 0}, {"atoms": [1, 2, 3, 4, 5], "charge": -2, "spin": 1}], -2),
        ([{"atoms": [0], "charge": 30, "spin": 0}, {"atoms": [1, 2, 3, 4, 5, 6], "charge": -32, "spin": 0}], -2),
    ]:
        cases.append({"symbols": tif, "frags": fl, "charge": q, "ok": _engine_ok(tif, fl, q)})
    assert [c["ok"] for c in cases] == [True, False, False, True, False, False, False]
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"result": res, "names": names, "dcounts": dcounts, "formulas": formulas, "frags": cases}),
                   encoding="utf-8")
    out = subprocess.run([NODE, os.path.join(HERE, "ligandfield_check.mjs"), JSDIR, str(inp)],
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failures"] == [], r["failures"]
    assert r["checks"] >= 40
    assert r["b1"].startswith("O 2p(1b1) 100 %")


def test_feature_module_imports_selftest():
    src = open(os.path.join(JSDIR, "features", "ligandfield.js"), encoding="utf-8").read()
    idx = open(os.path.join(JSDIR, "features", "index.js"), encoding="utf-8").read()
    # the self-test module is loaded by features/index.js, never imported by the feature itself
    assert "selftest: './ligandfield-selftest.js'" in idx
    assert "import './ligandfield-selftest.js';" not in src
    assert "registerCss('css/ligandfield.css')" in src
