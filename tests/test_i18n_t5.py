"""English texts of the core (option tables, structures, symmetry, SCF, DOS, MO diagram, fragments):
no Japanese character in what these functions return, raise or report."""

import pickle
from types import SimpleNamespace

import numpy as np
import pytest
from _i18n_scan import JAPANESE

from orbitus import i18n
from orbitus.engine import calc, dos, fragments, modiagram, options, symmetry, xyzio
from orbitus.errors import ApiError
from orbitus.features import core

pytestmark = pytest.mark.usefixtures("english")

H2 = (["H", "H"], np.array([[0, 0, -0.37], [0, 0, 0.37]]))
H2O = (["O", "H", "H"], np.array([[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]]))


def texts(o):
    """Every string of a nested object (keys too, ``Text`` resolved)."""
    if isinstance(o, (str, i18n.Text)):
        yield str(o)
    elif isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from texts(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from texts(v)


def assert_english(o):
    bad = [t for t in texts(o) if JAPANESE.search(t)]
    assert not bad, bad


def message(exc, fn, *args, **kw):
    with pytest.raises(exc) as e:
        fn(*args, **kw)
    m = str(getattr(e.value, "message", e.value))
    assert m and not JAPANESE.search(m), m
    return m


def settings(**kw):
    return options.normalize_settings(kw)


class Events(list):
    def __call__(self, kind, **fields):
        self.append((kind, fields))


# ------------------------------------------------------------------ options

def test_option_lists():
    meta = options.meta_lists()
    ex = options.example_list()
    assert_english([meta, ex, options.example_groups()])
    assert len(ex) == len(options.EXAMPLES) and all(type(e["label"]) is str for e in ex)
    by = {e["id"]: e["label"] for e in ex}
    assert by["H2O"] == "Water" and by["O2"] == "Oxygen (triplet: 2S = 2)" and "charge −2" in by["TiF6_2minus"]
    assert {t["group"] for t in meta["theories"]} == {"Mean field", "Electron correlation"}
    # the hints of the Japanese label (spin, charge, def2 basis) are in the English one too
    for e in options.EXAMPLES:
        for ja, en in (("2S = ", "2S = "), ("電荷", "charge"), ("def2", "def2"), ("三重項", "triplet")):
            assert (ja in e["label"].ja) == (en in e["label"].en), e["id"]
        if e["spin"] is not None:
            assert f"2S = {e['spin']}" in e["label"].en
        if e["charge"]:
            assert f"charge {e['charge']:+d}".replace("-", "−") in e["label"].en
    i18n.set_language("ja")
    assert {e["id"]: e["label"] for e in options.example_list()}["H2O"] == "水"


def test_settings_errors_and_estimate():
    for bad in ({"theory": "x"}, {"charge": "a"}, {"spin": -1}, {"method": "x"}):
        message(options.SettingsError, settings, **bad)
    for kw in ({"charge": 11}, {"spin": 1}, {"charge": 1}, {"spin": 12}):
        message(options.SettingsError, options.check_electrons, H2O[0], settings(**kw))
    for n, nat, kw in ((1, 1, {}), (7, 3, {}), (300, 12, {}), (120, 12, {"theory": "mp2"})):
        _, hint, _ = options.cost_summary(n, nat, settings(**kw), 10)
        assert_english(hint)
    assert options.cost_summary(7, 3, settings(), 10)[1] == "7 basis functions. The vibrational analysis should be quick."
    assert_english([options._human(s) for s in (1, 20, 100, 1000, 9999)])


# --------------------------------------------------------------- structures

def test_structure_files_and_notes():
    for t in ("", "x\n", "0\n\n", "2\n\nH 0 0 0\n", "1\n\nH 0 0\n", "1\n\nH a 0 0\n", "1\n\n200 0 0 0\n", "1\n\nQq 0 0 0\n",
              "1\n\n?? 0 0 0\n", "1\n\nH nan 0 0\n"):
        message(xyzio.StructureError, xyzio.parse_structure, t)
    head = "a\n\n\n"
    for t in ("a\n", head + "V3000\n\n", head + "  x\n\n", head + "  0\n\n", head + "  2  0 V2000\n0 0 0 H\n",
              head + "  1  0 V2000\n0 0\n", head + "  1  0 V2000\na 0 0 H\n"):
        message(xyzio.StructureError, xyzio.parse_structure, t, "a.sdf")
    w = xyzio.geometry_warnings(["H"] * 61, np.arange(183.0).reshape(61, 3) * 5) + \
        xyzio.geometry_warnings(["H", "H"], [[0, 0, 0], [0, 0, 0.1]])
    assert len(w) == 3
    assert_english(w)
    i18n.set_language("ja")                       # the notes of a loaded structure follow the language
    assert all(JAPANESE.search(str(x)) for x in w)


def test_connected_parts():
    assert xyzio.n_connected_parts(*H2O) == 1 and xyzio.n_connected_parts(["Ar"], [[0, 0, 0]]) == 1
    assert xyzio.n_connected_parts(["Ar", "Ar"], [[0, 0, 0], [0, 0, 3.9]]) == 2


def test_point_group_notes(monkeypatch):
    k = np.arange(8)
    crown = np.stack([2 * np.cos(k * np.pi / 4), 2 * np.sin(k * np.pi / 4), 0.5 * (-1.0) ** k], axis=1)
    _, pg, sym = symmetry.analyze(["S"] * 8, crown, 0.1, True)
    assert pg["kind"] == "no_table" and "D4d" in pg["note"]
    assert_english(pg)
    assert_english(pickle.loads(pickle.dumps(pg)))
    two = symmetry._join_notes(pg["note"], pg["note"])
    assert str(two) == f"{pg['note']} {pg['note']}" and symmetry._join_notes("", pg["note"]) is pg["note"]
    monkeypatch.setattr(symmetry, "_all_operations", lambda *a: None)
    for ops, name in (([np.eye(3)], "Th"), ([np.diag([1.0, 1.0, -1.0])] * 3, "Td")):
        assert_english(symmetry._repair_group(*H2O, name, ops, 0.1)[2])
    monkeypatch.setattr(symmetry, "_detect", lambda *a: 1 / 0)
    assert_english(symmetry.analyze(*H2O, 0.1, True)[1])


# ------------------------------------------------------------- calculations

def _sym(mol):
    W, _, sym = symmetry.analyze(*mol, 0.1, True)
    return W, sym


def test_scf_correlation_vibration_events():
    W, sym = _sym(H2O)
    ev = Events()
    res, _, _, _ = calc.single_point(H2O[0], W, settings(theory="ccsd_t"), sym, ev)
    assert_english([res, ev])
    assert any(f.get("text", "").startswith("SCF calculation… (RHF/sto-3g, 7 basis functions)") for _, f in ev)
    i18n.set_language("ja")
    ja = calc.single_point(H2O[0], W, settings(theory="ccsd_t"), sym)[0]
    assert abs(ja["e_tot_ha"] - res["e_tot_ha"]) < 1e-9
    i18n.set_language("en")
    lab = {"sets": [[0], [1]], "irreps": ["", ""], "ir": [None] * 2, "raman": [None] * 2, "gamma": [], "gamma_text": "",
           "gamma_html": "", "note": ""}
    scf = dict(res, converged=False)
    for freqs in ([-100.0, 50.0], [-100.0, -50.0]):
        v = calc.vibration_result(np.array(freqs), np.ones((2, 3, 3)), np.ones(2), np.ones(2), lab, scf, settings(), {"kind": "no_table"})
        assert v["note"].startswith(calc.imaginary_note(sum(f < 0 for f in freqs)))
        assert_english(v)


def test_scan_and_fit():
    ev = Events()
    sc = calc.scan(*H2, settings(charge=1, spin=1, method="unrestricted"), 0.6, 1.8, 3, ev)
    assert sc["label"] == "HF / STO-3G, 2S = 1, charge +1, UHF"
    assert_english([sc, ev])
    for es in ((1, 2, 3), (3, 2, 1), (1, 1)):
        assert_english(calc.fit_minimum([{"r": 0.5 + 0.1 * i, "e_tot_ha": float(e), "converged": True} for i, e in enumerate(es)], 1.0))
    f = calc.fit_minimum([{"r": 0.5 + 0.1 * i, "e_tot_ha": float(e), "converged": True} for i, e in enumerate((2, 1, 2))], 1.0)
    assert f["ok"]
    assert_english(f)


def test_calculation_errors():
    one = (["H"], np.zeros((1, 3)))
    st = settings(spin=1)
    message(calc.CalcError, calc.optimize, *one, st, {}, 0.1, True)
    message(calc.CalcError, calc.vibration, *one, st, {})
    message(calc.CalcError, calc.vibration, *H2, settings(theory="mp2"), {})
    message(calc.CalcError, calc.vibration, *H2, settings(spin=2, method="rohf"), {})
    message(calc.CalcError, calc.scan, *one, st, 0.5, 1, 3)
    message(calc.CalcError, calc.build_mol, *H2, settings(spin=1))
    assert "Xe" in message(calc.CalcError, calc.build_mol, ["Xe"], np.zeros((1, 3)), settings(basis="6-31g"))


def test_dos_errors():
    for kw in ({"sigma_ev": "a"}, {"sigma_ev": 0}, {"points": 3}, {"align": "x"}, {"e_min": float("inf")}, {"e_min": 1, "e_max": 0}):
        message(dos.DosError, dos.check_curve_options, **kw)
    data = {"pairs": [], "homo_ev": None}
    message(dos.DosError, dos.curves, data, pair="C-H")
    message(dos.DosError, dos.curves, data, align="homo")
    message(dos.DosError, dos.dos_data, {}, {}, "x")


# ------------------------------------------------------ diagram, fragments

def test_modiagram_messages():
    message(modiagram.DiagramError, modiagram.parse_formula, "h2")
    message(modiagram.DiagramError, modiagram.check_fragments, H2O[0], "H", "O")
    message(modiagram.DiagramError, modiagram.run, ["H"], np.zeros((1, 3)), settings())
    message(modiagram.DiagramError, modiagram.run, *H2O, settings(), left="H2")
    message(modiagram.DiagramError, modiagram.run, ["C", "C", "H", "H", "O", "O"], np.zeros((6, 3)), settings())
    m = str(modiagram.SYMMETRY_MESSAGE).format(name="Th", n=6, order=24)
    assert "(6; Th has 24)" in m
    assert_english(m)


def test_fragment_errors_and_guess():
    st = settings()
    ok = {"atoms": [0], "charge": 0, "spin": 0}
    for fr in (None, [1, ok], [dict(ok, charge="a"), ok], [dict(ok, atoms=[]), ok], [dict(ok, atoms=[9]), ok], [ok, ok],
               [dict(ok, charge=8), ok], [dict(ok, spin=1), ok], [ok, {"atoms": [1], "charge": 0, "spin": 1}],
               [ok, {"atoms": [1, 2], "charge": 1, "spin": 1}]):
        message(fragments.FragmentError, fragments.check_fragments, H2O[0], st, fr)
    message(fragments.FragmentError, fragments.atom_config, "H", 2)
    message(fragments.FragmentError, fragments.atom_config, "Xe", 40, 28)
    for eid, name in (("TiF6_2minus", "fluoride"), ("CrCO6", "carbon monoxide"), ("NiCN4_2minus", "cyanide")):
        s, X, _ = xyzio.read_file(options.example_path(eid))
        g = fragments.guess(s, X, options.example_charge(eid), 0)
        assert {lig["name"] for lig in g["ligands"]} == {name} and all(type(lig["name"]) is str for lig in g["ligands"])
        assert_english(g)


def test_fragment_analysis_notes():
    ev = Events()
    W, sym = _sym(H2O)
    frags = [{"atoms": [0], "charge": -2, "spin": 0}, {"atoms": [1, 2], "charge": 2, "spin": 0}]
    st = settings(basis="6-31g")
    # H2 2+ has no electrons: the radical pair O + H2 and the ion pair O- + H2+ cover the notes
    message(fragments.FragmentError, fragments.check_fragments, H2O[0], st, frags)
    for fr in ([{"atoms": [0], "charge": 0, "spin": 2}, {"atoms": [1, 2], "charge": 0, "spin": 0}],
               [{"atoms": [0], "charge": -1, "spin": 1}, {"atoms": [1, 2], "charge": 1, "spin": 1}],
               [{"atoms": [1], "charge": 0, "spin": 1}, {"atoms": [0, 2], "charge": 0, "spin": 1}]):
        res, _, _ = fragments.run(H2O[0], W, st, sym, fragments.check_fragments(H2O[0], st, fr), emit=ev)
        assert res["notes"]
        assert_english(res)
    assert_english(ev)


# ------------------------------------------------------------- features/core

def test_core_messages():
    def app(n):
        return SimpleNamespace(session=SimpleNamespace(symbols=["H"] * n, coords=np.zeros((n, 3)), load_options={}))

    st = settings()
    for fn in (core.validate_optimize, core.validate_vibration, core.validate_modiagram):
        message(ApiError, fn, app(1), None, st, {})
    message(ApiError, core.validate_optimize, app(2), None, st, {"max_steps": "a"})
    message(ApiError, core.validate_vibration, app(2), None, settings(theory="mp2"), {})
    message(ApiError, core.validate_vibration, app(2), None, settings(spin=2, method="rohf"), {})
    message(ApiError, core.validate_modiagram, app(2), None, settings(method="unrestricted"), {})
    message(ApiError, core.validate_modiagram, app(2), None, st, {"left": "H"})
    message(ApiError, core.validate_scan, app(3), None, st, {})
    for o in ({"r_min": "a"}, {"r_min": 3, "r_max": 2}, {"n_points": 2}):
        message(ApiError, core.scan_options, o)
    message(ApiError, core.check_molecule_settings, app(1), None, st)
    message(ApiError, core.check_molecule_settings, app(2), None, settings(theory="dft", xc="wb97x-d"))
