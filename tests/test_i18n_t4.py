"""English texts of the crystal feature: no Japanese character in what its text-producing
functions return, and Japanese again after switching back.  Only one small calculation (H chain)."""

import json

import numpy as np
import pytest
from _i18n_scan import JAPANESE

from orbitus import i18n
from orbitus.engine import crystal_bridge as cb
from orbitus.engine import crystal_calc as cc
from orbitus.engine import crystal_dos as cd
from orbitus.engine import crystal_struct as cs
from orbitus.engine import options
from orbitus.errors import ApiError
from orbitus.features import crystal as fc

SETTINGS = {"crystal_xc": "lda", "crystal_basis": "gth-szv", "kmesh": 2, "ke_cutoff": "auto", "smearing": "auto"}


def no_japanese(obj, where=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            no_japanese(v, f"{where}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            no_japanese(v, f"{where}[{i}]")
    elif isinstance(obj, (str, i18n.Text)):
        assert str(obj).strip() or obj == "", where
        assert not JAPANESE.search(str(obj)), f"{where}: {obj}"


def message(exc_type, func, *args, **kw):
    with pytest.raises(exc_type) as e:
        func(*args, **kw)
    m = getattr(e.value, "message", None) or str(e.value)
    assert m
    no_japanese(m, func.__name__)
    return str(m)


def sample(sid):
    p = cs.sample_path(sid)
    with open(p, encoding="utf-8") as f:
        lat, sy, fr = cs.parse(f.read(), p)
    prim, info = cs.analyze(lat, fr, sy)
    return prim, info, {"lattice": lat, "frac": fr, "symbols": sy}


def test_samples_and_structure(english):
    r = i18n.localize(fc.route_samples(None, {})[1])
    no_japanese(r)
    assert r["group"]["label"] == "Crystals" and len(r["samples"]) == 12
    assert {s["id"]: s["label"] for s in r["samples"]}["crystal-ZnS"] == "Zinc sulfide (zinc blende)"
    for number in (1, 10, 50, 100, 150, 180, 220, 999):
        no_japanese(cs.crystal_system(number))
    _, info, _ = sample("crystal-C")
    no_japanese(info)
    assert info["spacegroup"]["crystal_system_ja"] == "cubic"
    i18n.set_language("ja")
    assert str(info["spacegroup"]["crystal_system_ja"]) == "立方晶系"


def test_reading_errors(english):
    poscar = "x\n1.0\n{}\n{}\n{}\nDirect\n" + "0 0 0\n" * 6
    cell = "5 0 0\n0 5 0\n0 0 5"
    for text, name in [("", "a.cif"), ("x", "a.xyz"), ("x", "a.cif"), ("x", "POSCAR"),
                       (poscar.format(cell, "2", "Direct"), "POSCAR"), (poscar.format(cell, "Si", "x"), "POSCAR"),
                       (poscar.format(cell, "Xx", "2"), "POSCAR"), (poscar.format(cell, "Qqq", "2"), "POSCAR"),
                       (poscar.format("5 0 0\n5 0 0\n0 0 5", "Si", "2"), "POSCAR")]:
        message(cs.CrystalError, cs.parse, text, name)
    m = message(cs.CrystalError, cs.parse, poscar.format(cell, "Si O", "1 2 3"), "POSCAR")
    assert "2 element names (Si O)" in m and "3 atom counts (1 2 3)" in m and "lines 6 and 7" in m


def test_cell_checks(english):
    info = {"vacuum": [8.0, 0.0, 0.0], "periodic": [False, True, True], "dimensionality": 2}
    notes = cs.check_cell(["H"] * 9, info)
    assert len(notes) == 2
    no_japanese(notes)
    assert "8.0 Å" in str(notes[1]) and "10 Å" in str(notes[1])
    i18n.set_language("ja")                       # the notes of a structure follow the language
    assert all(JAPANESE.search(str(n)) for n in notes)
    i18n.set_language("en")
    m = message(cs.CrystalError, cs.check_cell, ["H"] * 17, info)
    assert "17 atoms" in m and "16 atoms" in m
    message(cs.CrystalError, cs.check_cell, ["Eu"], info)
    message(cs.CrystalError, cs.check_cell, ["H"], {"vacuum": [20.0] * 3, "periodic": [False] * 3, "dimensionality": 0})
    for els, fam in ((["Eu", "Pu"], None), (["Si"], "gth-dzvp")):
        no_japanese(cs.missing_message(els, fam))


def test_settings_errors(english):
    for f, bad in [(fc._norm_xc, "x"), (fc._norm_basis, "x"), (fc._norm_kmesh, "x"), (fc._norm_kmesh, 5), (fc._norm_ke, "x"),
                   (fc._norm_ke, 1), (fc._norm_smearing, "x"), (fc._norm_smearing, 5)]:
        message(options.SettingsError, f, bad, {})


def test_recipe_notes(english):
    def rc(symbols, periodic=(True,) * 3, **kw):
        n = len(symbols)
        prim = {"lattice": np.eye(3) * 6.0, "frac": [[i / n] * 3 for i in range(n)], "symbols": symbols}
        return cc.recipe(prim, periodic, dict(SETTINGS, **kw))
    mg = rc(["Mg", "O"], solvent="water", dispersion="d3bj")
    be = rc(["Be", "Ne"])
    sc = rc(["Sc", "O"])
    h = rc(["H"], (False, False, True))
    for r in (mg, be, sc, h):
        assert r["notes"]
        json.dumps(r["large_core"])               # plain strings travel to the worker
        no_japanese(r["notes"])
        no_japanese(r["large_core"])
        no_japanese(cc.basis_label(r))
    text = " ".join(mg["notes"])
    assert "solvent and dispersion-correction settings are" in text and "300 Ha" in text and "GTH-q2" in text
    assert "8 points" in h["notes"][0]


def test_memory_texts(english, monkeypatch):
    monkeypatch.setenv("ORBITUS_TEST_MEMORY_GB", "8")
    rc = {"basis": "gth-dzvp", "family": "gth-dzvp", "upgraded": {"Ca": "gth-dzvp"}}
    for kind in list(fc.JOB_NAMES) + ["other"]:
        m = message(ApiError, fc.check_memory, kind, 100.0, rc, {"crystal_basis": "gth-dzvp"})
        assert "100 GB" in m and "8 GB" in m and "60 %" in m and "gth-szv" in m and "Ca" in m
    no_japanese(fc.JOB_NAMES)


def test_messages_over_http(server, english, monkeypatch):
    def error(code, *a):
        st, r = server.post(*a) if len(a) == 2 else server.get(*a)
        assert st >= 400 and r["error"]["code"] == code, r
        no_japanese(r)
    error("no_example", "/api/structure", {"kind": "crystal", "example": "crystal-none"})
    error("bad_file", "/api/structure", {"kind": "crystal"})
    error("bad_file", "/api/structure", {"kind": "crystal", "text": "x", "format": "pdb"})
    st, s = server.post("/api/structure", {"example": "crystal-Hchain"})
    assert st == 200 and s["label"] == "Equally spaced hydrogen chain (1.0 Å, model)"
    no_japanese(s)
    st, r = server.post("/api/estimate", {"settings": SETTINGS})
    assert st == 200 and "Memory: ①" in r["hint"], r
    no_japanese(r)
    monkeypatch.setenv("ORBITUS_TEST_MEMORY_GB", "1")
    st, r = server.post("/api/estimate", {"settings": SETTINGS})
    assert r["memory_refused"] and "not enough memory" in r["hint"]
    no_japanese(r)
    monkeypatch.delenv("ORBITUS_TEST_MEMORY_GB")
    for kind in ("crystal_bands", "crystal_dos", "crystal_bridge"):
        error("needs_scf", "/api/jobs", {"kind": kind, "settings": SETTINGS})
    error("not_s_basis", "/api/jobs", {"kind": "crystal_bridge", "settings": dict(SETTINGS, crystal_basis="gth-dzvp")})
    error("odd_electrons", "/api/jobs", {"kind": "crystal_scf", "settings": dict(SETTINGS, smearing="none")})
    error("no_result", "/api/crystal/dos")
    error("no_result", "/api/crystal/orbital?k=0&band=1")
    error("no_result", "/api/export", {"what": "cbands_csv"})


def test_bridge_and_dos_messages(english):
    message(cb.BridgeError, cb.ring_geometry, [1.0], 2)
    message(cb.BridgeError, cb.rotation_perm, [(0, 1), (1, 3)], 1, 2)
    res = {"groups": [], "atoms": [], "bonds": [{"key": "H-H@1.000"}]}
    arr = {"e_ev": np.zeros((1, 1)), "w": np.ones(1), "occ": np.ones((1, 1)), "group_w": []}
    for kw in ({"sigma_ev": "x"}, {"sigma_ev": 9}, {"points": 3}, {"e_min": 1, "e_max": 0}, {"bond": "C-C"}):
        message(cd.CrystalDosError, cd.curves, res, arr, **kw)
    no_japanese(cd.BONDS_NOTE)
    no_japanese(cc.NO_EMPTY_NOTE)
    no_japanese(cc.GUESS_TEXT)


def test_results_of_the_small_chain(english):
    """All four calculations of the dimerized H chain on a coarse grid: results, stages and logs."""
    prim, info, source = sample("crystal-Hchain2")
    rc = cc.recipe(prim, info["periodic"], dict(SETTINGS, ke_cutoff=40), source=source)
    rc["kmesh"] = [n if n == 1 else 4 for n in rc["kmesh"]]
    said = []

    def emit(kind, **kw):
        said.append(kw)
    o = cc.run_scf({"recipe": rc}, emit)
    no_japanese(o["cscf"])
    A = {"recipe": rc, "arrays": o["arrays"]}
    b = cc.run_bands(A, emit)["cbands"]
    no_japanese(b)
    d = cd.run_dos(dict(A, dos_mesh=8), emit)["cdos"]
    no_japanese(d)
    chain = cb.chain_info(prim["lattice"], prim["frac"], prim["symbols"], info["periodic"])
    no_japanese(cb.run_bridge(dict(A, chain=chain, sizes=[6]), emit)["cbridge"])
    no_japanese(said)
    ticks = [{"i": 0, "x": 0.0, "label": "GAMMA"}, {"i": 4, "x": 1.0, "label": "U|K"}]
    assert cc._path_position(None, [0.0, 0.25], ticks, 1) == "0.25 of the way from GAMMA to U"
