"""web/js/crystal-viewer.js (crystal display of the viewer, stage SF) under node; skipped without node."""

import os
import shutil
import subprocess

import pytest

NODE = shutil.which("node")
HERE = os.path.dirname(os.path.abspath(__file__))

pytestmark = pytest.mark.skipif(NODE is None, reason="node not available")


def test_crystal_viewer_display():
    out = subprocess.run([NODE, os.path.join(HERE, "crystal_viewer_check.mjs")], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert "crystal_viewer_check: ok" in out.stdout


def test_crystal_math():
    """Pair of the COOP / COHP after a change of the crystal; notes below the band diagram."""
    out = subprocess.run([NODE, os.path.join(HERE, "crystal_math_check.mjs")], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert "crystal_math_check: ok" in out.stdout
