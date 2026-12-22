"""web/js/chart.js (reusable SVG chart), web/js/registry.js (page registries) and web/js/frames.js
(geometry preview helpers) run under node; skipped without node.  The checks themselves are in
chart_check.mjs, registry_check.mjs and frames_check.mjs."""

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


def _run(script, arg):
    out = subprocess.run([NODE, os.path.join(HERE, script), arg], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_chart_pure_parts():
    res = _run("chart_check.mjs", os.path.join(JSDIR, "chart.js"))
    assert res["failures"] == [], res["failures"]
    assert res["checks"] >= 30


def test_registry_and_same_settings():
    res = _run("registry_check.mjs", JSDIR)
    assert res["failures"] == [], res["failures"]
    assert res["checks"] >= 30
    # the deliberate duplicates in the script are reported, nothing else
    assert len(res["problems"]) == 4, res["problems"]


def test_frames_pure_parts():
    """web/js/frames.js: geometry checks, playback timing and custom cube keys (actions.js helpers)."""
    res = _run("frames_check.mjs", JSDIR)
    assert res["failures"] == [], res["failures"]
    assert res["checks"] >= 30


def test_feature_modules_listed():
    """features/index.js lists core.js (with its self-test module) for the guarded loader."""
    fdir = os.path.join(JSDIR, "features")
    index = open(os.path.join(fdir, "index.js"), encoding="utf-8").read()
    assert "{ module: './core.js', selftest: './core-selftest.js' }," in index
    core = open(os.path.join(fdir, "core.js"), encoding="utf-8").read()
    assert "import './core-selftest.js';" not in core


def test_feature_loader():
    """web/js/featureloader.js: order kept, a throwing / missing / broken module caught; every
    listed feature file exists and no feature imports its self-test module statically."""
    res = _run("featureloader_check.mjs", JSDIR)
    assert res["failures"] == [], res["failures"]
    assert res["checks"] >= 15


def test_index_html_has_no_fixed_tab_pages():
    html = open(os.path.join(os.path.dirname(JSDIR), "index.html"), encoding="utf-8").read()
    assert 'id="tab-pages"' in html
    assert 'id="page-levels"' not in html
