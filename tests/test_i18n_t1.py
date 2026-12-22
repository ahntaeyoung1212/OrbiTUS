"""English texts of the spectra, thermochemistry, excited states, solvent and dispersion features
(docs/API.md section 10.14): no Japanese character is left, and the language is chosen when a text is used."""

import types

import numpy as np
import pytest

from _i18n_scan import JAPANESE
from conftest import prepare, settings

from orbitus import i18n
from orbitus.engine import environment, excited, options, thermo, vibspec
from orbitus.engine.d3 import d3bj, pyscf_backend
from orbitus.errors import ApiError
from orbitus.features import dispersion as f_disp
from orbitus.features import environment as f_env
from orbitus.features import excited as f_exc
from orbitus.features import vibspec as f_vib

pytestmark = pytest.mark.usefixtures("english")

H2O = {"masses": [15.999, 1.008, 1.008], "coords_bohr": [[0, 0, 0.22], [0, 1.43, -0.88], [0, -1.43, -0.88]],
       "freqs_cm": [1700.0, 3800.0, 3900.0], "e_tot_ha": -75.0, "spin": 0, "schoenflies": "C2v", "linear": False}


def japanese(obj, where="", seen=None):
    """[(where, text)] of the strings with Japanese characters in a nested dict / list."""
    if isinstance(obj, dict):
        return [x for k, v in obj.items() for x in japanese(k, f"{where}.key") + japanese(v, f"{where}.{k}")]
    if isinstance(obj, (list, tuple, set)):
        return [x for i, v in enumerate(obj) for x in japanese(v, f"{where}[{i}]")]
    if isinstance(obj, (str, i18n.Text)) and JAPANESE.search(str(obj)):
        return [(where, str(obj))]
    return []


def message(fn, *a, **k):
    """The message of the error that the call must raise (not empty, English)."""
    with pytest.raises(Exception) as e:
        fn(*a, **k)
    exc = e.value
    assert getattr(exc, "code", None), repr(exc)          # an error of the app, not a mistake of this test
    text = exc.message
    assert text and not japanese(text), text
    return text


class App:
    """What the validators and routes ask of server.App."""

    def __init__(self, symbols=("O", "H", "H"), results=None, store=None, kind="molecule"):
        import threading
        self.session = types.SimpleNamespace(symbols=list(symbols), results=results or {}, store=store or {}, revision=1,
                                             structure_kind=kind, structure={"name": "x"}, lock=threading.Lock(),
                                             workspace_dir=lambda: ".")

    def require_structure(self):
        return self.session


def test_vibspec_messages():
    st = settings(basis="sto-3g")
    vib = {"revision": 1, "settings": st, "modes": [], "levels": []}
    app = App()
    assert "Run ③ Vibrational analysis first." in message(f_vib.validate_raman, app, None, st, {})
    message(f_vib.validate_raman, App(["H"]), None, st, {})
    message(f_vib.validate_raman, app, None, settings(theory="mp2"), {})
    done = App(results={"vibration": vib}, store={"vibration": {}})
    message(f_vib.validate_raman, done, None, settings(basis="6-31g"), {})
    wet = settings(basis="sto-3g", solvent="water")
    done.session.results["vibration"] = dict(vib, settings=wet)
    assert '"None (gas phase)"' in message(f_vib.validate_raman, done, None, wet, {})
    message(f_vib.current_vibration, App(kind="crystal"))
    message(f_vib.current_vibration, app)
    message(f_vib.thermo_input, App(["H"]))
    message(f_vib.thermo_input, done)
    message(f_vib.route_thermo, app, {})
    message(f_vib.export_ir_csv, app, {})
    message(f_vib.export_ir_csv, done, {})
    message(f_vib.export_raman_csv, app, {})
    message(f_vib.export_raman_csv, done, {})
    message(f_vib._number, {"T": "x"}, "T", 1.0)
    message(f_vib._spectrum_options, {"fwhm_cm": 0})
    message(f_vib._spectrum_options, {"scale": 9})


def test_vibspec_notes():
    note = vibspec.low_freq_note([20.0, 30.0, 40.0, 50.0, 60.0], {"theory": "dft"})
    assert note.startswith("There are frequencies below 100 cm⁻¹ (20, 30, 40, 50, … cm⁻¹).") and not japanese(note)
    sel = vibspec.selection_block({}, {"kind": "no_table"}, "C5")
    assert sel["note"] and not japanese(sel)

    class BadMf:                      # neither the analytic nor the finite-field route works
        mol = None
    events = []
    apt, info = vibspec.ir_block(BadMf(), types.SimpleNamespace(charge=0), {}, None, {}, [], [],
                                 emit=lambda *a, **k: events.append((a, k)))
    assert apt is None and info["note"] and not japanese(info) and not japanese(events)


def test_thermo_texts():
    r = thermo.compute(H2O)
    assert not r["warnings"] and not japanese(r)
    one = thermo.compute(dict(H2O, freqs_cm=[-300.0, 40.0, 3900.0], schoenflies="?"))
    assert len(one["warnings"]) == 3 and not japanese(one)
    assert any(w.startswith("There is 1 imaginary frequency.") for w in one["warnings"])
    two = thermo.compute(dict(H2O, freqs_cm=[-300.0, -200.0, 3900.0]))
    assert two["warnings"][0].startswith("There are 2 imaginary frequencies.")
    assert not japanese(thermo.csv_text(r, thermo.curve(H2O, n=3)))
    message(thermo.compute, H2O, 0.0)
    message(thermo.compute, H2O, 300.0, 0.0)
    message(thermo.compute, dict(H2O, coords_bohr=[[0, 0, 0], [0, 0, 1], [0, 0, 2]]))
    message(thermo.compute, dict(H2O, coords_bohr=[[0, 0, 0]] * 3, linear=True))
    message(thermo.curve, H2O, 1.0, "x")
    message(thermo.curve, H2O, 1.0, 500.0, 100.0)
    message(thermo.curve, H2O, 1.0, 50.0, 100.0, 1)


def test_excited_messages():
    st = settings(basis="sto-3g")
    for bad in ({"nstates": "x"}, {"nstates": 0}, {"triplet": 1}, {"tda": 1}):
        message(f_exc.parse_options, bad, st)
    message(f_exc.parse_options, {"triplet": True}, settings(basis="sto-3g", spin=2))
    message(f_exc.validate, None, None, settings(basis="sto-3g", spin=2, method="restricted"), {})
    message(f_exc.cube, App(), {})
    res = {"revision": 1, "states": [{}]}
    app = App(results={"excited": res}, store={"excited": {}})
    app._int = lambda v, name: int(v)
    message(f_exc.cube, app, {"state": 5})
    message(f_exc.cube, app, {"state": 1, "which": "x"})
    for bad in ({"sigma_ev": "x"}, {"sigma_ev": 9}, {"points": 1}):
        message(f_exc.export_uvvis_csv, app, bad)


def _excited(name, st, **kw):
    symbols, W, _, sym = prepare(name)
    events = []
    res, *_ = excited.run(symbols, W, st, sym, emit=lambda *a, **k: events.append((a, k)), **kw)
    assert not japanese(res) and not japanese(events), japanese(res) + japanese(events)
    assert not japanese(excited.states_csv(res)) and not japanese(excited.uvvis_csv(res, points=50))
    return res


def test_excited_results():
    res = _excited("H2O", settings(basis="sto-3g"), nstates=6, tda=True)
    assert res["method_label"] == "CIS (HF/STO-3G)"
    texts = {s["rule"]: s["rule_text"] for s in res["sets"]}
    assert texts["symmetry"] == "forbidden (symmetry)" and texts["allowed"].startswith("allowed (")
    res = _excited("H2O", settings(basis="sto-3g", theory="mp2", solvent="water"), nstates=2, triplet=True)
    assert res["sets"][0]["rule_text"] == "forbidden (spin)" and res["note"].startswith("MP2 is not available")
    assert res["solvent"]["short"] == "in water"
    res = _excited("H2O", settings(basis="sto-3g", charge=1, spin=1), nstates=3, tda=True)
    assert "no multiplicity is shown" in res["note"]


def test_solvents():
    lst = environment.solvent_list()
    assert len(lst) == len(environment.SOLVENTS) + 1 and not japanese(lst)
    assert lst[0]["label"] == "None (gas phase)" and lst[1]["short"] == "in water"
    assert not japanese(f_env.route_solvents(None, {})[1]) and not japanese(f_env.CORR_NOTE)
    for s in lst[1:]:                 # the label of either language is accepted as a value
        assert environment.normalize_key(s["label"]) == s["key"]
    assert environment.normalize_key("水") == "water"
    message(environment.normalize_key, "lava")
    message(environment.solvent_info, "lava")
    # the cache of the table holds both languages
    i18n.set_language("ja")
    assert environment.solvent_info("water")["short"] == "水中"
    i18n.set_language("en")
    assert environment.solvent_info("water")["short"] == "in water"


def test_dispersion_messages():
    assert not japanese(f_disp.WB97X_NOTE) and not japanese(f_disp.info_route(None, {})[1])
    message(f_disp.normalize, "x", {})
    assert '"Advanced settings"' in message(settings, theory="ccsd", dispersion="d3bj")
    assert "B3LYP, " in message(settings, theory="dft", xc="m06", dispersion="d3bj")
    message(d3bj.params_for, "m06")
    message(d3bj.check_numbers, np.array([1, 200]))
    message(pyscf_backend.DFTD3Dispersion, None, "hf", "d3zero")
    message(pyscf_backend.DFTD3Dispersion, None, "hf", "d3bj", True)
    message(pyscf_backend._NoD4)


def test_errors_are_api_errors():
    with pytest.raises(ApiError) as e:
        f_exc.parse_options({"nstates": 99}, dict(options.DEFAULT_SETTINGS))
    assert e.value.code == "bad_options"
