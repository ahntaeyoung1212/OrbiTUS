"""English texts of the CASSCF and ligand-field features: no Japanese character in what the
text-producing functions return (messages, sentences about a result, labels, the page's checks)."""

import itertools
import json
import os
import shutil
import subprocess

import numpy as np
import pytest

import orbitus
from orbitus import features
from orbitus.engine import casscf, fragments
from orbitus.engine import ligandfield as lf
from orbitus.errors import ApiError
from orbitus.features import casscf as cas_feature
from orbitus.features import ligandfield as lf_feature

from _i18n_scan import JAPANESE
from conftest import prepare, settings  # noqa: F401

features.load_all()
NODE = shutil.which("node")
JSDIR = os.path.join(os.path.dirname(orbitus.__file__), "web", "js")


def texts(obj):
    """Every string of nested dicts, lists and tuples."""
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in texts(v)]
    if isinstance(obj, (list, tuple)):
        return [s for v in obj for s in texts(v)]
    return [obj] if isinstance(obj, str) else []


def assert_english(obj):
    found = texts(obj)
    assert found and not [s for s in found if JAPANESE.search(s)]
    return " ".join(found)


def test_active_space_refusals(english):
    occ = [2, 2, 2, 1, 1, 0, 0] + [0] * 10
    labels = {3: "1e1g", 2: "1e1g"}
    cases = [(["x"], 0), ([], 0), ([99], 0), (range(1, 14), 0), ([3, 4], 0), ([3, 4, 5], 0), ([4, 5, 6], 1), ([4, 5, 6], -1),
             ([4, 5, 6], "x"), ([1, 2, 3, 4, 5], 6)]
    codes = set()
    for active, spin in cases:
        with pytest.raises(casscf.CasError) as e:
            casscf.active_space(occ, active, spin, labels=labels if list(active) == [3, 4, 5] else None)
        codes.add(e.value.code)
        assert_english(e.value.message)
    for o, active in (([2, 2, 0], [3]), ([2, 2, 0], [1, 2]), ([1.7, 0.7], [1, 2])):
        with pytest.raises(casscf.CasError) as e:
            casscf.active_space(o, active, 0)
        codes.add(e.value.code)
        assert_english(e.value.message)
    assert codes == {"bad_options", "cas_empty", "cas_too_large", "cas_open_shell", "cas_split_set", "bad_spin",
                     "cas_no_electrons", "cas_no_holes", "bad_occupation"}


def test_casscf_sentences(english):
    def nat(*pairs):
        return [{"label": l, "occupation": o, "index": i + 1} for i, (l, o) in enumerate(pairs)]
    for n, na, nb, avg in [(nat(("1a", 1.98), ("2a", 0.02)), 1, 1, 0), (nat(("1πg", 1.0), ("1πg", 1.0)), 1, 1, 0),
                           (nat(("1a", 1.1), ("2a", 0.9)), 1, 1, 0), (nat(("1a", 1.8), ("2a", 0.2)), 1, 1, 0),
                           (nat(("1e", 1.4), ("1e", 1.4), ("2e", 0.6), ("2e", 0.6)), 2, 2, 0), (nat(("1a", 1.5), ("2a", 0.5)), 1, 1, 3)]:
        assert_english(casscf.interpretation(n, len(n), na, nb, averaged=avg))
    for casci, roots, spin, diff in [(False, 1, 0, -.1), (True, 1, 0, -.1), (False, 3, 0, -.1), (False, 1, 2, -.1), (False, 1, 0, .1)]:
        text = assert_english(casscf.diff_explanation(casci, roots, spin, "rhf", 0, diff, dispersion=True))
        assert text.startswith("About this difference: ") and text.endswith(" Neither energy includes the dispersion correction.")
    problems = casscf.symmetry_problems(nat(("", 1.0), ("1e", 1.0), ("2e", 1.0), ("2e", 0.5)))
    assert len(problems) == 3
    assert_english(problems)


def test_casscf_result(english):
    """The smallest run: H2 CAS(2,2), all texts of the result and of the progress events."""
    from orbitus.engine import calc
    st = settings(theory="hf", basis="sto-3g")
    symbols, W, _, sym = prepare("H2", tolerance=0.05)
    scf, arr = calc.single_point(symbols, W, st, sym)[:2]
    occ = arr["mo_occ"]["restricted"]
    events = []
    payload = {"symbols": symbols, "coords": W, "settings": st, "sym": sym, "casci": False, "nroots": 1,
               "space": casscf.active_space(occ, [1, 2], 0), "mo_coeff": arr["mo_coeff"]["restricted"],
               "mo_energy": arr["mo_energy"]["restricted"], "mo_occ": occ, "labels": {}, "e_hf_ha": scf["e_tot_ha"]}
    res, _ = casscf.run(payload, lambda kind, **kw: events.append(kw))
    assert_english(res)
    assert_english(events)


def test_messages_chosen_when_used(english):
    for t in (cas_feature.NEEDS_SCF, cas_feature.NO_RESULT, lf_feature.RESTRICTED_ONLY):
        assert_english(str(t))

    class App:
        pass
    app = App()
    app.session = type("S", (), {"symbols": ["H"], "results": {}, "arrays": None, "revision": 1})()
    for f, args in ((cas_feature._check_reference, (settings(theory="hf"),)), (lf_feature.validate, (None, settings(theory="hf"), {}))):
        with pytest.raises(ApiError) as e:
            f(app, *args)
        assert_english(e.value.message)


SHAPES = [("Oh", 6, False, True), ("S6", 6, False, True), ("Td", 4, False, False), ("D4h", 4, True, False), ("D4h", 6, False, False),
          ("C2v", 4, True, False), ("D3h", 5, False, False), ("C4v", 5, False, False), ("D5h", 10, False, False),
          ("D3d", 6, False, False), ("C1", 7, False, False)]


def test_ligand_field_shapes_and_delta(english):
    assert len({assert_english(lf.geometry_class(*s)) for s in SHAPES}) == len(SHAPES)

    def lv(e, deg, irr, first):
        return {"energy_ev": e, "degeneracy": deg, "label_irrep": irr, "irrep": irr, "orbitals": list(range(first, first + deg))}
    oct_ = [lv(-1.0, 3, "t2g", 1), lv(2.0, 2, "eg", 4)]
    cls = [["t"] * 3, ["e"] * 2]
    low = [lv(-1.0, 2, "eg", 1), lv(-0.9, 1, "ag", 3), lv(2.0, 2, "eg", 4)]
    for args in ((oct_, "Oh", 6, False, cls, "irreps"), (oct_, "Oh", 6, False, cls, "shape"),
                 (low, "S6", 6, False, [["t"] * 2, ["t"], ["e"] * 2], "shape", True),
                 ([lv(0, 1, "b2g", 1), lv(3, 1, "b1g", 2)], "D4h", 4, True), (oct_, "C1", 5, False)):
        assert_english(lf._delta(*args))
    for symbols in (["O", "H", "H"], ["Fe", "Fe"]):
        with pytest.raises(lf.LigandFieldError) as e:
            lf.find_metal(symbols)
        assert_english(e.value.message)


def _level(e, deg, name, occ, first, sigma, pi):
    c = {"metal_d": 0.7, "metal_s": 0.05, "metal_p": 0.0, "metal_sp": 0.05, "ligand_sigma": sigma, "ligand_pi": pi, "ligand": sigma + pi}
    return {"energy_ev": e, "degeneracy": deg, "label_irrep": name, "irrep": name, "orbitals": list(range(first, first + deg)),
            "electrons": occ, "d_weight": 0.7, "composition": c}


@pytest.mark.parametrize("unrestricted", [False, True])
def test_ligand_field_warnings_and_cautions(english, unrestricted):
    seen = set()
    for q, n, spin, dft, solvent, below in itertools.product((-3, 0, 2), (3, 5, 6, 7, 10, None), (0, 4, 5), (False, True),
                                                             ("none", "water"), (True, False)):
        a, b = _level(1.0, 2, "eg", 2, 4, 0.2, 0.0), _level(-2.0 if below else 2.0, 2, "eg", 4, 9, 0.1, 0.1)
        levels = [_level(-9.0, 3, "t2g", 6, 1, 0.0, 0.25), a]
        delta = {"ev": -1.0, "cm1": -8065.5, "label": "Δo", "upper_name": "eg", "lower_name": "t2g", "lower_electrons": 1,
                 "upper_electrons": 0, "inverted": True}
        chans = [{"channel": c, "delta": delta, "levels": levels, "electrons": 8, "homo_ev": 0.5, "count_matched": m,
                  "target_electrons": 3, "delta_withheld": not m, "selection": "weights",
                  "symmetry_broken": {"set": "t2g", "count": 3, "spread_ev": 0.4},
                  "covalent": [{"irrep": "eg", "chosen": a, "partner": b, "partner_below": below}]}
                 for c, m in ((("alpha", True), ("beta", False)) if unrestricted else (("restricted", below),))]
        res = {"channels": chans, "unrestricted": unrestricted, "open_shell": spin > 0, "point_group": "Oh", "coordination": 6,
               "octahedral_shell": True, "formal": {"d_count": n, "ion": "Cr³⁺"}, "metal": {"period": 4},
               "symbols": ["Cr", "C" if dft else "F"], "donors": [1], "source": "fragment" if dft else "lowdin", "theory_label": "B3LYP",
               "settings": {"charge": q, "spin": spin, "solvent": solvent, "xc": "wb97x" if below else "b3lyp",
                            "dispersion": "d3bj", "theory": "dft" if dft else "hf"}}
        scf = {"homo": {"energy_ev": 0.5 if below else -0.5}}
        for s in texts([lf.warnings(res, scf), lf.cautions(res, scf, dft), lf.notes(res)]):
            seen.add(s)
    assert len(seen) > 30
    assert_english(sorted(seen))


JS = """
globalThis.ORBITUS_LANG = 'en';
const dir = process.argv[2];
const C = await import(dir + '/casscf-select.js');
const M = await import(dir + '/ligandfield-math.js');
const D = await import(dir + '/ligandfield-diagram.js');
const occ = [2, 2, 2, 1, 1, 0, 0].concat(new Array(9).fill(0));
const scf = { orbitals: { restricted: occ.map((o, i) => ({ index: i + 1, occ: o, label: i === 1 || i === 2 ? '1e' : '' })) } };
const out = [C.casText(1, 1), C.casText(6, 6)];
for (const [sel, spin] of [[[], 0], [[...Array(13).keys()].map((i) => i + 1), 0], [[3], 0], [[3, 4, 5], 0], [[4, 5, 6], 1], [[4, 5, 6], -1],
  [[1, 2, 3, 4, 5], 6]]) out.push(C.countSpace(scf, sel, { spin }).message);
const closed = { orbitals: { restricted: [2, 2, 0].map((o, i) => ({ index: i + 1, occ: o, label: '' })) } };
out.push(C.countSpace(closed, [3], {}).message, C.countSpace(closed, [1], {}).message);
const s = ['Ti', 'F', 'F'];
for (const f of [[{ atoms: [], charge: 0, spin: 0 }, { atoms: [1, 1], charge: 0, spin: 1 }],
  [{ atoms: [0], charge: 0.5, spin: 0 }, { atoms: [1, 2], charge: 40, spin: 0 }]]) out.push(...M.checkFragments(s, f, -1).problems);
const lv = (e, l, p) => ({ irrep: l, label: l, label_irrep: `${l}-type (MO 5)`, energy_ev: e, orbitals: [1], degeneracy: 1, electrons: 1, d_weight: 0.5, partner: p });
for (const channel of ['restricted', 'alpha', 'beta']) {
  out.push(D.splittingSvg({ geometry: 'x', octahedral_shell: true, point_group: 'S6', channels: [{ channel, barycenter_ev: 0,
    levels: [lv(0, '', null), lv(3, 'b1g', { irrep: 'b1g', label: '1b1g', energy_ev: channel === 'beta' ? 5 : -1, orbitals: [2], degeneracy: 1, electrons: 2, d_weight: 0.6 })],
    delta: { ev: 3, label: 'Δo', e_lower_ev: 0, e_upper_ev: 3 } }] }, { W: 420, H: 420 }).svg);
}
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_page_texts_in_english(tmp_path):
    script = tmp_path / "texts.mjs"          # a file: the command line of Windows is limited
    script.write_text(JS, encoding="utf-8")
    r = subprocess.run([NODE, str(script), "file://" + JSDIR], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out[:2] == ["CAS(1 electron, 1 orbital)", "CAS(6 electrons, 6 orbitals)"]
    assert all(out) and len(out) >= 16
    assert_english(out)


def test_page_and_server_give_the_same_refusals(english):
    """casscf-select.js repeats the server's messages word for word in English too."""
    src = open(os.path.join(JSDIR, "casscf-select.js"), encoding="utf-8").read()
    for occ, active in (([2, 2, 0], []), ([2, 2, 0], [3]), ([2, 2, 0], [1, 2])):
        with pytest.raises(casscf.CasError) as e:
            casscf.active_space(occ, active, 0)
        assert e.value.message in src


def test_casscf_run_warnings(english):
    """Exchanged orbitals, a cut degenerate level and a changed spin (the runs of test_casscf.py)."""
    from test_casscf import payload, scf_of
    N2 = scf_of("N2", theory="hf", basis="sto-3g")
    for active, kw in (([5, 6, 7, 8, 9], {}), ([5, 6, 8, 9], {"casci": True, "nroots": 2}), ([5, 6, 8, 9], {"nroots": 2}),
                       ([5, 6, 8, 9], {"spin": 2})):
        assert_english(casscf.run(payload(N2, active, **kw))[0])
