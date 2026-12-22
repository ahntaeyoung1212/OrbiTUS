"""web/js/viblayout.js (geometry of the vibrational-level figure) under node; skipped without node."""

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


def test_labels_do_not_overlap_in_narrow_panels():
    """Panels of 390, 420 and 470 px; benzene, CH4 and 48 modes without degeneracy."""
    out = subprocess.run([NODE, os.path.join(HERE, "viblayout_check.mjs"), JSDIR],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["failures"] == [], res["failures"][:10]
    assert res["checks"] >= 1000


def test_page_modules_parse():
    for name in ("viblayout.js", "viblayout-selftest.js", "vibdiagram.js", "panel-vib.js", "format.js"):
        out = subprocess.run([NODE, "--check", os.path.join(JSDIR, name)], capture_output=True, text=True,
                             encoding="utf-8", timeout=60)
        assert out.returncode == 0, (name, out.stderr)
