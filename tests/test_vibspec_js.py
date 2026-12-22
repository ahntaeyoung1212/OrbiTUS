"""web/js/vibspec-math.js (IR / Raman view helpers) under node; skipped without node."""

import json
import os
import shutil
import subprocess

import pytest

import orbitus

NODE = shutil.which("node")
HERE = os.path.dirname(os.path.abspath(__file__))
JSDIR = os.path.join(os.path.dirname(orbitus.__file__), "web", "js")

pytestmark = pytest.mark.skipif(NODE is None, reason="node not available")


def test_vibspec_math():
    out = subprocess.run([NODE, os.path.join(HERE, "vibspec_check.mjs"), os.path.join(JSDIR, "vibspec-math.js")],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["failures"] == [], res["failures"]
    assert res["checks"] >= 14


def test_page_modules_parse():
    for name in ("vibspec-views.js", "vibspec-math.js", os.path.join("features", "vibspec.js"),
                 os.path.join("features", "vibspec-selftest.js"), "panel-vib.js"):
        out = subprocess.run([NODE, "--check", os.path.join(JSDIR, name)], capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, (name, out.stderr)
