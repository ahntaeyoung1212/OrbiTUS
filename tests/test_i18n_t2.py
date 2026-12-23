"""English texts of the scan, transition-state search, IRC and Walsh / correlation diagram
(docs/API.md section 10.14): no Japanese character is left, and the Japanese texts are unchanged."""

import json
import os
import shutil
import subprocess
import types

import numpy as np
import pytest

from _i18n_scan import JAPANESE
from conftest import settings

import orbitus
from orbitus import i18n
from orbitus.engine import calc, geomove, orbpath, reaction
from orbitus.errors import ApiError
from orbitus.features import orbdiagram as f_od
from orbitus.features import reaction as f_rx

pytestmark = pytest.mark.usefixtures("english")

STO = settings(theory="hf", basis="sto-3g")
H2O = (["O", "H", "H"], np.array([[0, 0, 0.117], [0, 0.757, -0.469], [0, -0.757, -0.469]], float))
NH3 = (["N", "H", "H", "H"], np.array([[0, 0, 0.1], [0.94, 0, -0.27], [-0.47, 0.814, -0.27], [-0.47, -0.814, -0.27]], float))
HCN_GUESS = (["C", "N", "H"], np.array([[0, 0, 0], [0, 0, 1.18], [1.05, 0, 0.45]], float))
JSDIR = os.path.join(os.path.dirname(orbitus.__file__), "web", "js")


def japanese(obj, where=""):
    if isinstance(obj, dict):
        return [x for k, v in obj.items() for x in japanese(k, f"{where}.key") + japanese(v, f"{where}.{k}")]
    if isinstance(obj, (list, tuple, set)):
        return [x for i, v in enumerate(obj) for x in japanese(v, f"{where}[{i}]")]
    return [(where, str(obj))] if isinstance(obj, (str, i18n.Text)) and JAPANESE.search(str(obj)) else []


def texts(obj, where=""):
    """[(where, object)] of the Text objects left in a result (the worker must return plain strings)."""
    if isinstance(obj, dict):
        return [x for k, v in obj.items() for x in texts(v, f"{where}.{k}")]
    if isinstance(obj, (list, tuple)):
        return [x for i, v in enumerate(obj) for x in texts(v, f"{where}[{i}]")]
    return [(where, obj)] if isinstance(obj, i18n.Text) else []


def message(exc, fn, *a, **k):
    with pytest.raises(exc) as e:
        fn(*a, **k)
    text = str(e.value.message)
    assert text and not japanese(text), text
    return text


class Events(list):
    def __call__(self, kind, **fields):
        self.append((kind, fields))


def app(symbols, coords):
    s = types.SimpleNamespace(symbols=list(symbols), coords=np.asarray(coords, float),
                              load_options={"tolerance": 0.1, "symmetrize": True})
    return types.SimpleNamespace(session=s)


# ------------------------------------------------------------------ messages without a calculation

def test_names_and_labels():
    assert [str(geomove.NAMES[k]) for k in ("bond", "angle", "dihedral")] == ["bond length", "bond angle", "dihedral angle"]
    assert geomove.label(H2O[0], "angle", [1, 0, 2]) and not japanese(geomove.label(H2O[0], "angle", [1, 0, 2]))
    for spec, want in (({"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2]}, "Bond angle H2–O1–H3 (°)"),
                       ({"kind": "coordinate", "type": "umbrella", "atoms": [0, 1, 2, 3]},
                        "Umbrella angle at O1 (bond–3-fold axis; 90° = planar) (°)"),
                       ({"kind": "interpolate"}, "Fraction (0 = working, 1 = second structure)")):
        assert orbpath.path_label(["O", "H", "H", "H"], spec) == want
    i18n.set_language("ja")
    assert orbpath.path_label(H2O[0], {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2]}) == "結合角 H2–O1–H3 (°)"


def test_scan_option_errors():
    ok = {"coordinate": {"type": "angle", "atoms": [1, 0, 2]}, "start": 90, "stop": 120, "n_points": 3}
    a = app(*H2O)
    assert f_rx.validate_scan_general(a, None, STO, ok)["n_points"] == 3
    for bad in ({"coordinate": None}, {"coordinate": {"type": "x", "atoms": [0, 1]}}, {"coordinate": {"type": "bond", "atoms": [0, 0]}},
                {"coordinate": {"type": "bond", "atoms": [0]}}, {"start": "a"}, {"stop": float("inf")}, {"n_points": 2},
                {"n_points": 3.5}, {"mode": "x"}, {"stop": 90}, {"stop": 500}, {"mode": "relaxed", "max_steps": 0}):
        message(ApiError, f_rx.validate_scan_general, a, None, STO, {**ok, **bad})
    text = message(ApiError, f_rx.validate_scan_general, a, None, settings(theory="mp2", basis="sto-3g"), {**ok, "mode": "relaxed"})
    assert '"Rigid"' in text
    ring = (["C"] * 3, np.array([[0, 0, 0], [1.5, 0, 0], [0.75, 1.3, 0]], float))
    message(ApiError, f_rx.validate_scan_general, app(*ring), None, STO,
            {"coordinate": {"type": "bond", "atoms": [0, 1]}, "start": 1.4, "stop": 1.6, "n_points": 3})


def test_orbpath_option_errors():
    a = app(*H2O)
    ok = {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 100, "end": 180, "n_points": 3}
    assert f_od.validate(a, None, STO, ok)["orbpath"]
    xyz = "3\n\nO 0 0 0\nH 0 0.95 0\nH 0 -0.95 0\n"
    for bad in ({"n_virtual": "a"}, {"n_virtual": 999}, {"kind": "x"}, {"n_points": "a"}, {"n_points": 2}, {"type": "x"},
                {"atoms": None}, {"atoms": [0, 0, 1]}, {"start": "a"}, {"end": 100}, {"end": 500},
                {"type": "umbrella", "atoms": [0, 1, 2, 2]}, {"kind": "interpolate"},
                {"kind": "interpolate", "target_example": "nothing"}, {"kind": "interpolate", "target_text": "x"},
                {"kind": "interpolate", "target_text": "1\n\nO 0 0 0\n"},
                {"kind": "interpolate", "target_text": xyz.replace("O ", "S ")},
                {"kind": "interpolate", "target_text": "3\n\nH 0 0.95 0\nO 0 0 0\nH 0 -0.95 0\n"},
                {"kind": "interpolate", "target_text": xyz, "method": "x"}):
        message(ApiError, f_od.validate, a, None, STO, {**ok, **bad})
    message(ApiError, f_od.validate, app(["H"], [[0, 0, 0]]), None, STO, ok)
    X = NH3[1]
    text = message(orbpath.PathError, orbpath.prepare_path, *NH3,
                   {"kind": "interpolate", "target": np.vstack([X[:1], X[1:] + [0, 0, 5.0]])[[1, 0, 2, 3]].tolist(),
                    "target_symbols": ["H", "N", "H", "H"], "n_points": 3})
    assert "order" in text


# --------------------------------------------------------- the notes about imaginary frequencies

class FakeMf:
    """A mean-field object that only knows its gradient."""
    def __init__(self, g):
        self.g = g

    def nuc_grad_method(self):
        return types.SimpleNamespace(kernel=lambda: np.full((3, 3), self.g))


@pytest.mark.parametrize("lang", ["ja", "en"])
@pytest.mark.parametrize("n, g, words", [(1, 0.0, "transition state"), (2, 0.0, "higher-order"), (1, 0.1, "not a stationary"),
                                         (3, 0.1, "not a stationary")])
def test_generic_note_is_replaced(lang, n, g, words):
    i18n.set_language(lang)
    generic, tail = calc.imaginary_note(n), "TAIL"
    vib = {"has_imaginary": True, "modes": [{"freq_cm": -100.0 - k} for k in range(n)] + [{"freq_cm": 50.0}],
           "note": f"{generic} {tail}"}
    reaction.annotate_stationarity(vib, FakeMf(g))
    assert generic not in vib["note"] and vib["note"].endswith(" " + tail)
    assert vib["note"].count("虚数振動数が" if lang == "ja" else "imaginary freq") == 1
    if lang == "en":
        assert words in vib["note"] and not japanese(vib["note"])
    if n == 1 and g == 0.0:                 # a verified TS: only the TS sentence and the tail are left
        reaction._ts_vibration_note(vib, -100.0)
        assert vib["note"] == str(reaction.TS_NOTE).format(v="100i cm⁻¹") + " " + tail


def test_verdict_texts():
    for k, v in reaction.VERDICT_TEXT.items():
        assert not japanese(str(v)), k
        i18n.set_language("ja")
        assert japanese(str(v)), k
        i18n.set_language("en")


# ----------------------------------------------------------------------------- small calculations

def test_scan_result_and_log():
    ev = Events()
    for mode in ("rigid", "relaxed"):
        sc = reaction.scan_coordinate(*H2O, STO, {"type": "angle", "atoms": [1, 0, 2]}, [100.0, 110.0], mode, emit=ev)
        assert not japanese(sc) and not texts(sc) and "bond angle" in sc["label"]
    assert not japanese(ev) and not texts(ev)
    assert not japanese(f_rx.scan_csv_text([{**sc, "id": 1}]))


def test_orbpath_result_and_log():
    ev = Events()
    st = settings(theory="hf", basis="sto-3g", dispersion="d3bj")
    spec = orbpath.prepare_path(*H2O, {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 90, "end": 180, "n_points": 5})
    res, _ = orbpath.run(*H2O, st, spec, emit=ev, n_virtual=2)
    assert not japanese(res) and not japanese(ev) and not texts(res) and not texts(ev)
    assert any("non-crossing rule" in x for x in res["summary"]) and any("HOMO" in x for x in res["summary"])
    assert not japanese(f_od.csv_text(res))


def test_ts_and_irc_results():
    ev = Events()
    out = reaction.ts_search(*HCN_GUESS, STO, emit=ev)
    assert out["ts"]["verdict"] == "ts"
    out.pop("arrays")
    assert not japanese(out) and not texts(out)
    X = np.asarray(out["final"]["coords"], float)
    for steps in (2, 150):                                    # stopped early / complete
        r = reaction.irc(HCN_GUESS[0], X, STO, max_steps=steps, step=0.2, emit=ev)
        assert not japanese(r) and not texts(r)
    assert not japanese(ev) and not texts(ev)


# --------------------------------------------------------------------------- pages under node

@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_page_texts_under_node(tmp_path):
    code = """
globalThis.ORBITUS_LANG = 'en';
const V = await import(DIR + '/irc-view.js'), C = await import(DIR + '/orbdiagram-chart.js'), R = await import(DIR + '/reaction-coords.js');
const end = (label, complete, reason, reason_text) => ({ label, complete, reason, reason_text, bonds_only_here: ['C1–H3', 'N2–H3'],
  e_rel_ts_kjmol: -12.3, changes: [{ label: 'C1–H3', r_ts: 1.2, r_end: 1.07 }] });
const out = [R.COORD_NAMES];
for (const r of ['stalled', 'error', 'max_steps', 'cancelled', '']) {
  const irc = { points: [{ s: -1, e_rel_kjmol: 0, relax: true }, { s: 0, e_rel_kjmol: 5 }, { s: 1, e_rel_kjmol: 2 }], step: 0.1,
    max_steps: 150, ends: [end('End A', !r, r, r ? 'the reason' : ''), end('End B', true, '', '')] };
  out.push(V.ircSeries(irc), V.partialBannerHtml(irc), V.rerunButtons(irc), irc.ends.map((e) => V.endCardHtml(e)));
}
const line = (id, labels, irrep_path, energies_ev, occ) => ({ id, channel: 'restricted', labels, irrep_path, energies_ev, occ });
const res = { path: { x: [100, 180], unit: '°', label: 'Bond angle (°)' }, channels: ['restricted'], start_group: 'C2v',
  end_group: 'Dinfh', path_group: 'C2v', homo: ['r1', 'r1'], broken: [{ channel: 'restricted', index: 1, ids: ['r1'], label: '1πu' }],
  lines: [line('r1', ['1b1', '1πu'], 'b1', [-10, -9], [2, 2]), line('r2', ['', ''], '', [3, 4], [0, 0])] };
out.push(C.buildWalshSvg({ res, W: 340, H: 400, view: { nVirtual: 2 }, cursor: 1, selection: { line: 'r1', point: 1 } }).svg);
console.log(JSON.stringify(out));
""".replace("DIR", json.dumps("file://" + JSDIR), 1).replace("DIR", json.dumps("file://" + JSDIR))
    script = tmp_path / "texts.mjs"          # a file: the command line of Windows is limited
    script.write_text(code, encoding="utf-8")
    p = subprocess.run(["node", str(script)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    assert "Occupied" in p.stdout and not JAPANESE.search(p.stdout), JAPANESE.search(p.stdout)
