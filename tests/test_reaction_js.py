"""Pure helpers of the stage-SC coordinate picker (web/js/reaction-coords.js) under node;
skipped without node.  The checks are in reaction_check.mjs."""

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


def test_reaction_coords_pure_parts():
    out = subprocess.run([NODE, os.path.join(HERE, "reaction_check.mjs"), JSDIR], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["failures"] == [], res["failures"]
    assert res["checks"] >= 35
