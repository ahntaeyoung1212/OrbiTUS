"""web/js/orbdiagram-chart.js (Walsh / correlation diagram, stage SE) under node; skipped without node.
The checks themselves are in orbdiagram_check.mjs."""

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


def test_orbdiagram_chart_pure_parts():
    out = subprocess.run([NODE, os.path.join(HERE, "orbdiagram_check.mjs"), JSDIR], capture_output=True, text=True,
                         timeout=120)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["failures"] == [], res["failures"]
    assert res["checks"] >= 25


@pytest.mark.parametrize("name", ["orbdiagram-chart.js", "features/orbdiagram.js", "features/orbdiagram-selftest.js"])
def test_orbdiagram_modules_parse(name):
    out = subprocess.run([NODE, "--check", os.path.join(JSDIR, name)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
