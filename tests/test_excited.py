"""Stage SB part 1: excited states (CIS / TDHF / TDA / TDDFT), state irreps, selection rules,
UV-vis broadening and the HTTP path (job `excited`, cube route, exports, estimate).

Small bases keep the module fast; the B3LYP/def2-SVP numbers are in reports/SB.md."""

import os

import numpy as np
import pytest

from conftest import prepare, settings
from orbitus import features
from orbitus.engine import calc, excited, options

features.load_all()

H2O = (["O", "H", "H"], [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]])
H2CO = (["C", "O", "H", "H"], [[0, 0, -0.53], [0, 0, 0.67], [0, 0.94, -1.12], [0, -0.94, -1.12]])
N2 = (["N", "N"], [[0, 0, 0.55], [0, 0, -0.55]])
CO = (["C", "O"], [[0, 0, -0.645], [0, 0, 0.483]])
NO2 = (["N", "O", "O"], [[0, 0, 0.33], [0, 1.10, -0.15], [0, -1.10, -0.15]])
OH = (["O", "H"], [[0, 0, 0], [0, 0, 0.97]])


def benzene():
    a = np.pi / 3 * np.arange(6)
    X = [[1.39 * np.cos(t), 1.39 * np.sin(t), 0] for t in a] + [[2.47 * np.cos(t), 2.47 * np.sin(t), 0] for t in a]
    return ["C"] * 6 + ["H"] * 6, X


def run(mol, st, n=5, triplet=False, tda=None):
    s, W, pg, sym = prepare(mol)
    res, store, scf, arr = excited.run(s, W, options.normalize_settings(st), sym, n, triplet, tda)
    return res, store, scf, (s, W, sym)


def direct_td(symbols, W, st, n, tda, triplet=False, symmetry=False):
    """PySCF used directly (same mol and mf as the app's SCF)."""
    st = options.normalize_settings(st)
    mol = calc.build_mol(symbols, W, st)
    if symmetry:
        mol.symmetry = True
        mol.build()
    mf = calc.make_mf(mol, st)
    mf.conv_tol = 1e-10
    mf.kernel()
    if tda:
        td = mf.TDA()
    else:
        td = mf.TDHF() if st["theory"] == "hf" else mf.TDDFT()
    td.nstates = n
    td.singlet = not triplet
    td.conv_tol = 1e-8
    td.kernel()
    return mol, mf, td


# ---------------------------------------------------------------- spectrum formula

def test_broadening_integral_gives_f():
    """f = F ∫ ε dν̃ for every state; the stick height K f/σ is the maximum of its own band."""
    E = np.array([4.0, 6.5])
    f = np.array([0.02, 0.7])
    sig = 0.3
    x = np.linspace(0.5, 10.0, 40001)
    eps = excited.epsilon_curve(E, f, sig, x)
    integral = np.trapezoid(eps, x * excited.EV_TO_CM1)
    assert abs(integral * excited.F_INTEGRAL - f.sum()) < 1e-6 * f.sum()
    one = excited.epsilon_curve(E[1:], f[1:], sig, x)
    assert abs(one.max() - excited.peak_epsilon(f[1], sig)) < 1e-3 * one.max()
    # textbook value: f = 4.319e-9 ∫ε dν̃ (L mol⁻¹ cm⁻²)
    assert abs(excited.F_INTEGRAL - 4.319e-9) < 1e-12


def test_js_curve_matches_python():
    """web/js/excited-math.js gives the same ε as engine/excited.py (node; skipped without it)."""
    import json
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    here = os.path.dirname(os.path.abspath(__file__))
    out = subprocess.run([node, os.path.join(here, "excited_check.mjs"),
                          os.path.join(os.path.dirname(options.__file__), "..", "web", "js")],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failures"] == [], r["failures"]
    x = np.array(r["x"])
    py = excited.epsilon_curve(np.array(r["E"]), np.array(r["f"]), r["sigma"], x)
    assert np.allclose(py, np.array(r["eps"]), rtol=1e-10, atol=1e-8)


# ---------------------------------------------------------------- against PySCF

def test_h2o_tda_b3lyp_equals_pyscf():
    st = settings(theory="dft", xc="b3lyp", basis="sto-3g")
    res, store, scf, (s, W, sym) = run(H2O, st, 5, tda=True)
    assert res["method"] == "TDA" and res["multiplicity"] == "singlet" and res["point_group"] == "C2v"
    _, _, td = direct_td(s, W, st, 5, True)
    f = td.oscillator_strength(gauge="length")
    E = [x["energy_ha"] for x in res["states"]]
    assert np.allclose(E, td.e[:len(E)], atol=2e-6)
    assert np.allclose([x["f"] for x in res["states"]], f[:len(E)], atol=2e-5)
    for x in res["states"]:
        assert (x["f"] > excited.ALLOWED_F_MIN) == bool(x["allowed"])
        assert abs(sum(c["weight"] for c in x["configs"])) <= 1.0 + 1e-9
        assert 0.0 < x["nto"]["weight"] <= 1.0 + 1e-9


def _pyscf_labels(mol, td):
    from pyscf import symm
    from pyscf.scf import hf_symm
    from pyscf.tdscf import rhf as tdrhf
    orbsym = hf_symm.get_orbsym(mol, td._scf.mo_coeff)
    occ = td._scf.mo_occ
    x_sym = symm.direct_prod(orbsym[occ == 2], orbsym[occ == 0], mol.groupname)
    return [tdrhf._analyze_wfnsym(td, x_sym, td.xy[i][0]) for i in range(len(td.e))]


def test_h2co_tdhf_irreps_and_n_pi_star():
    """Energies and f equal PySCF; irreps equal PySCF's symmetry labels up to the B1/B2
    naming of the frame (one consistent swap at most); S1 (n→π*) is ¹A2 with f = 0."""
    st = settings(theory="hf", basis="sto-3g")
    res, store, scf, (s, W, sym) = run(H2CO, st, 4, tda=False)
    assert res["method"] == "TDHF"
    mol, mf, td = direct_td(s, W, st, 4, False, symmetry=True)
    E = np.array([x["energy_ha"] for x in res["states"]])
    assert np.allclose(E, td.e[:len(E)], atol=2e-6)
    assert np.allclose([x["f"] for x in res["states"]], td.oscillator_strength()[:len(E)], atol=2e-5)
    ours = [x["irrep"] for x in res["states"]]
    theirs = _pyscf_labels(mol, td)[:len(ours)]
    mapping = {}
    for a, b in zip(ours, theirs):
        assert mapping.setdefault(a, b) == b, (ours, theirs)
    assert mapping.get("A1", "A1") == "A1" and mapping.get("A2", "A2") == "A2"
    s1 = res["states"][0]
    assert s1["irrep"] == "A2" and s1["term"] == "1 ¹A2"
    assert s1["f"] < 1e-8 and s1["allowed"] is False and s1["rule"] == "symmetry"
    assert s1["configs"][0]["from"]["rel"] == "HOMO" and s1["configs"][0]["to"]["rel"] == "LUMO"
    assert res["function_irreps"]["z"] == "A1"
    assert sorted(res["allowed_irreps"]) == ["A1", "B1", "B2"]


def test_benzene_degeneracies_and_e1u():
    """D6h: the three lowest ππ* singlets (TDHF) are B1u, B2u, E1u (1, 1, 2); only E1u has f > 0."""
    res, *_ = run(benzene(), settings(theory="hf", basis="sto-3g"), 4, tda=False)
    sets = res["sets"][:3]
    assert [x["degeneracy"] for x in sets] == [1, 1, 2]
    assert [x["irrep"] for x in sets] == ["B1u", "B2u", "E1u"]
    assert [x["allowed"] for x in sets] == [False, False, True]
    assert sets[0]["f"] < 1e-8 and sets[1]["f"] < 1e-8 and sets[2]["f"] > 0.5
    assert res["function_irreps"] == {"x": "E1u", "y": "E1u", "z": "A2u"}
    assert res["ground"]["irrep"] == "A1g"


@pytest.mark.parametrize("mol,expect_allowed", [(N2, {"Πu", "Σu+"}), (CO, {"Π", "Σ+"})])
def test_linear_labels(mol, expect_allowed):
    res, *_ = run(mol, settings(theory="hf", basis="6-31g"), 8, tda=True)
    labels = {x["irrep"] for x in res["sets"]}
    assert all(labels), labels
    assert set(res["allowed_irreps"]) == expect_allowed
    for x in res["sets"]:
        assert x["degeneracy"] == (2 if x["irrep"].startswith(("Π", "Δ")) else 1), x
        if x["allowed"]:
            assert x["f"] > excited.ALLOWED_F_MIN
        else:
            assert x["f"] < 1e-8
    if mol is N2:
        assert {"Πg", "Σu-", "Δu"} <= labels


def test_triplets_spin_forbidden():
    res, *_ = run(H2CO, settings(theory="hf", basis="sto-3g"), 3, triplet=True)
    assert res["multiplicity"] == "triplet" and res["tda"] is True and res["method"] == "CIS"
    assert all(x["f"] == 0.0 and x["rule"] == "spin" and x["name"].startswith("T") for x in res["states"])
    assert res["states"][0]["term"].endswith("³A2")


def test_uks_radical_note_and_no_crash():
    res, *_ = run(NO2, settings(theory="dft", xc="b3lyp", basis="sto-3g", spin=1), 4, tda=True)
    assert res["multiplicity"] == "unrestricted" and res["note"]
    assert res["ground"]["irrep"]                       # NO2: the ground irrep is known
    for x in res["states"]:
        if x["allowed"] is not None:
            assert (x["f"] > excited.ALLOWED_F_MIN) == x["allowed"]
    res, *_ = run(OH, settings(theory="dft", xc="b3lyp", basis="sto-3g", spin=1), 3, tda=True)
    assert res["note"] and all(x["irrep"] == "" and x["allowed"] is None for x in res["states"])


def test_single_atom_and_correlated_reference():
    res, *_ = run((["Ne"], [[0, 0, 0]]), settings(theory="hf", basis="6-31g"), 3, tda=True)
    assert res["sym_kind"] == "atom" and all(x["irrep"] == "" for x in res["states"]) and res["note"]
    res, *_ = run(H2O, settings(theory="mp2", basis="sto-3g"), 2, tda=True)
    assert res["reference_theory"] == "HF" and res["method"] == "CIS" and "HF" in res["note"]


def test_rohf_refused():
    s, W, pg, sym = prepare(OH)
    with pytest.raises(calc.CalcError) as e:
        excited.run(s, W, options.normalize_settings(settings(spin=1, method="rohf")), sym, 3)
    assert e.value.code == "rohf_excited"


def test_unstable_reference_tdhf_refused_with_advice():
    """Walk-through SW: UHF O2/STO-3G has A − B not positive definite; full TDHF must refuse with a message
    that points to TDA (it used to end as the generic calc_failed), and TDA must still work."""
    from orbitus.errors import ApiError
    from orbitus.features import excited as fexc
    O2 = (["O", "O"], [[0, 0, 0.6], [0, 0, -0.6]])
    s, W, pg, sym = prepare(O2)
    payload = {"symbols": s, "coords": W, "settings": settings(theory="hf", basis="sto-3g", spin=2),
               "sym": sym, "nstates": 10, "triplet": False, "tda": False}
    with pytest.raises(ApiError) as e:
        fexc.run(payload, lambda *a, **k: None)
    assert e.value.code == "unstable_scf" and "TDA" in e.value.message
    out = fexc.run(dict(payload, tda=True), lambda *a, **k: None)
    assert out["excited"]["states"]


def test_csv_and_nto_density():
    res, store, scf, (s, W, sym) = run(H2O, settings(theory="hf", basis="sto-3g"), 3, tda=True)
    text = excited.states_csv(res)
    assert text.splitlines()[0].startswith("state,set,term,irrep,energy_eV")
    assert len([ln for ln in text.splitlines() if ln and not ln.startswith("#")]) >= 4
    uv = excited.uvvis_csv(res, 0.3, 200)
    assert "curve" in uv and "stick" in uv
    c, w, ch = excited.nto_coefficients(store, 1, "hole")
    assert 0.5 < w <= 1.0 + 1e-9 and ch == "restricted"
    D = excited.difference_density_matrix(store, 1)
    mol = calc.build_mol(s, W, store["settings"])
    S = mol.intor("int1e_ovlp")
    assert abs(np.einsum("ij,ji->", D, S)) < 1e-8          # an excitation keeps the electron count


# ---------------------------------------------------------------- HTTP

def test_http_excited(server):
    st, r = server.post("/api/structure", {"example": "H2O"})
    assert st == 200
    hf = {"theory": "hf", "basis": "sto-3g"}
    # validation
    for bad in ({"nstates": 0}, {"nstates": 31}, {"nstates": "x"}, {"triplet": "yes"}):
        st, r = server.post("/api/jobs", {"kind": "excited", "settings": hf, "options": bad})
        assert st == 400 and r["error"]["code"] == "bad_options", (bad, r)
    st, r = server.post("/api/jobs", {"kind": "excited", "settings": dict(hf, spin=2, method="rohf"), "options": {}})
    assert st == 400 and r["error"]["code"] in ("rohf_excited", "bad_settings"), r
    st, r = server.get("/api/excited/cube?state=1&which=hole")
    assert st == 404 and r["error"]["code"] == "no_result"
    # estimate with the dialog options
    st, est = server.post("/api/estimate", {"settings": hf, "excited": {"nstates": 4, "tda": True}})
    assert st == 200 and est["seconds"]["excited"] > 0 and est["cost"]["excited"] == "light"
    j = server.run_job("excited", hf, {"nstates": 4, "tda": True})
    assert j["status"] == "done", j
    res = j["result"]["excited"]
    assert res["n_states"] == 4 and res["method"] == "CIS" and res["tda"] is True
    assert j["result"]["scf"]["converged"] and "x" not in res
    st, state = server.get("/api/state")
    assert state["results"]["excited"]["n_states"] == 4
    st, cube = server.get("/api/excited/cube?state=1&which=particle&points=30", text=True)
    assert st == 200 and len(cube.splitlines()) > 10 and "particle NTO" in cube.splitlines()[0]
    st, cube = server.get("/api/excited/cube?state=2&which=density&points=30", text=True)
    assert st == 200 and "difference density" in cube.splitlines()[0]
    st, r = server.get("/api/excited/cube?state=9&which=hole")
    assert st == 400
    for what in ("excited_csv", "uvvis_csv"):
        st, r = server.post("/api/export", {"what": what})
        assert st == 200 and os.path.isfile(r["path"]), r
    st, r = server.post("/api/export", {"what": "uvvis_csv", "sigma_ev": 5})
    assert st == 400
    # TDHF singlets are the default without tda; triplets default to TDA
    j = server.run_job("excited", hf, {"nstates": 2, "triplet": True})
    assert j["status"] == "done" and j["result"]["excited"]["multiplicity"] == "triplet"
    assert j["result"]["excited"]["tda"] is True
    # a new geometry clears the result
    st, r = server.post("/api/structure", {"example": "H2O"})
    st, state = server.get("/api/state")
    assert not state["results"].get("excited")
