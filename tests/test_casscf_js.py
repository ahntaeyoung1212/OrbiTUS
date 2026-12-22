"""web/js/casscf-select.js (CASSCF active-space selection) under node; skipped without node.
The page's live check must agree with engine/casscf.active_space (codes, messages, counts)."""

import json
import os
import shutil
import subprocess

import pytest

import orbitus
from orbitus.engine import casscf

NODE = shutil.which("node")
HERE = os.path.dirname(os.path.abspath(__file__))
JSDIR = os.path.join(os.path.dirname(orbitus.__file__), "web", "js")

pytestmark = pytest.mark.skipif(NODE is None, reason="node not available")


def test_selection_logic_and_agreement_with_engine():
    out = subprocess.run([NODE, os.path.join(HERE, "casscf_select_check.mjs"), JSDIR],
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["failures"] == [], res["failures"]
    assert res["checks"] >= 30
    for c in res["cases"]:
        try:
            labels = {int(k): v for k, v in (c.get("labels") or {}).items()}
            sp = casscf.active_space(c["occ"], c["sel"], c["spin"], c["casci"], labels=labels)
        except casscf.CasError as e:
            assert not c["ok"] and c["code"] == e.code and c["message"] == e.message, c["name"]
            continue
        assert c["ok"], c["name"]
        assert (sp["ncas"], sp["na"], sp["nb"], sp["n_det"]) == (c["ncas"], c["na"], c["nb"], c["ndet"]), c["name"]


def test_feature_module_imports_selftest():
    src = open(os.path.join(JSDIR, "features", "casscf.js"), encoding="utf-8").read()
    idx = open(os.path.join(JSDIR, "features", "index.js"), encoding="utf-8").read()
    # since 0.3 (featureloader.js) the self-test module is listed in features/index.js and
    # loaded after the feature; the feature never imports it itself
    assert "{ module: './casscf.js', selftest: './casscf-selftest.js' }" in idx
    assert os.path.isfile(os.path.join(JSDIR, "features", "casscf-selftest.js"))
    assert "import './casscf-selftest.js';" not in src
