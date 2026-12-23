"""Stage SD: CASSCF / CASCI with the active space chosen on the level diagram.

Independent checks: PySCF's mcscf used directly with the same orbitals, the
determinant count by enumeration, the 1-RDM of the returned CI vector in the
natural-orbital basis, ⟨S²⟩, invariance under rotation, the AO content of the
π orbitals, and the HTTP path with the stored orbitals in the payload.
"""

import itertools
import os

import numpy as np
import pytest
from pyscf.mcscf import mc1step

from conftest import prepare, random_rotation, settings
from orbitus.engine import calc, casscf, symmetry

N2 = (["N", "N"], [[0, 0, 0], [0, 0, 1.098]])
# How closely two CASSCF runs of the same problem can agree.  The engine keeps PySCF's default
# conv_tol = 1e-7 Ha (change of the energy in the last macro iteration), so two runs that both
# converged may differ by about that much: another number of threads or another BLAS changes the
# rounding and with it the iteration at which they stop.  Measured for N2 CAS(6,6) / STO-3G: with
# rounding noise and other orbital signs, the energies end between 3e-10 and 1.6e-8 Ha above a run
# converged to 1e-12; on Windows the test process ended 1.6e-8 Ha and the HTTP job 0.5e-8 Ha above it.
CASSCF_TOL = mc1step.CASSCF.conv_tol
ETHYLENE = (["C", "C", "H", "H", "H", "H"],
            [[0.6695, 0, 0], [-0.6695, 0, 0], [1.23421727, 0.92879675, 0], [1.23421727, -0.92879675, 0],
             [-1.23421727, 0.92879675, 0], [-1.23421727, -0.92879675, 0]])


def twisted(deg):
    S, X = ETHYLENE
    Y = np.array(X, float)
    th = np.radians(deg)
    for i in (4, 5):                     # rotate one CH2 group about the C=C axis (x)
        y, z = Y[i, 1], Y[i, 2]
        Y[i, 1], Y[i, 2] = y * np.cos(th) - z * np.sin(th), y * np.sin(th) + z * np.cos(th)
    return S, Y


def scf_of(atoms, **kw):
    symbols, W, pg, sym = prepare(atoms)
    st = settings(**kw)
    res, arrays, mf, mol = calc.single_point(symbols, W, st, sym)
    return {"symbols": symbols, "coords": W, "settings": st, "sym": sym, "res": res, "arrays": arrays,
            "mf": mf, "mol": mol}


def payload(P, active, spin=None, casci=False, nroots=1):
    a, st = P["arrays"], P["settings"]
    occ = a["mo_occ"]["restricted"]
    space = casscf.active_space(occ, active, st["spin"] if spin is None else spin, casci)
    return {"symbols": P["symbols"], "coords": P["coords"], "settings": st, "sym": P["sym"], "casci": casci,
            "nroots": nroots, "space": space, "mo_coeff": a["mo_coeff"]["restricted"],
            "mo_energy": a["mo_energy"]["restricted"], "mo_occ": occ, "e_hf_ha": P["res"]["e_tot_ha"],
            "labels": {str(o["index"]): o["label"] for o in P["res"]["orbitals"]["restricted"]}}


def direct(P, active, nelecas, casci=False, ss=0.0, nroots=1):
    """PySCF used directly on the same mean-field object."""
    from pyscf import mcscf
    mc = (mcscf.CASCI if casci else mcscf.CASSCF)(P["mf"], len(active), nelecas)
    mc.verbose = 0
    if ss is not None:
        mc.fix_spin_(ss=ss)
    if nroots > 1:
        mc = mc.state_average_([1.0 / nroots] * nroots)
    mo = mc.sort_mo(active, base=1)
    mc.kernel(mo)
    return mc


@pytest.fixture(scope="module")
def n2():
    return scf_of(N2, basis="sto-3g")


# --------------------------------------------------------------- pure helpers

def test_determinant_count_by_enumeration():
    for ncas, na, nb in [(2, 1, 1), (4, 2, 2), (6, 3, 3), (6, 5, 3), (5, 3, 1), (7, 4, 3)]:
        dets = sum(1 for a in itertools.combinations(range(ncas), na) for b in itertools.combinations(range(ncas), nb))
        assert casscf.n_determinants(ncas, na, nb) == dets
    assert casscf.n_determinants(14, 5, 5) == 2002 ** 2 and casscf.n_determinants(2, 3, 0) == 0


def test_active_space_counts_and_refusals():
    occ = [2] * 7 + [0] * 3                       # N2 / STO-3G
    sp = casscf.active_space(occ, [10, 5, 6, 7, 8, 9], 0)
    assert (sp["ncas"], sp["nelecas"], sp["ncore"], sp["n_det"]) == (6, [3, 3], 4, 400)
    assert sp["active"] == [5, 6, 7, 8, 9, 10]
    assert casscf.active_space(occ, [7, 8], 2)["nelecas"] == [2, 0]
    rohf = [2] * 7 + [1, 1, 0]                    # O2 triplet ROHF
    sp = casscf.active_space(rohf, [5, 6, 7, 8, 9, 10], 2)
    assert sp["nelecas"] == [5, 3] and sp["ncore"] == 4
    cases = [
        ([], 0, "cas_empty"), ([8, 9], 0, "cas_no_electrons"), ([6, 7], 0, "cas_no_holes"),
        ([7, 8], 1, "bad_spin"), ([7, 8], 4, "bad_spin"), ([0, 1], 0, "bad_options"), ([1, 11], 0, "bad_options"),
    ]
    for act, spin, code in cases:
        with pytest.raises(casscf.CasError) as e:
            casscf.active_space(occ, act, spin)
        assert e.value.code == code, (act, spin)
    with pytest.raises(casscf.CasError) as e:
        casscf.active_space(rohf, [5, 6, 7, 8, 10], 2)          # one singly occupied orbital left out
    assert e.value.code == "cas_open_shell" and "MO 9" in e.value.message
    big = [2] * 10 + [0] * 10
    act13 = list(range(4, 17))
    with pytest.raises(casscf.CasError) as e:
        casscf.active_space(big, act13, 0)
    assert e.value.code == "cas_too_large" and "12" in e.value.message
    assert casscf.active_space(big, act13, 0, casci=True)["ncas"] == 13
    with pytest.raises(casscf.CasError):
        casscf.active_space(big, list(range(3, 18)), 0, casci=True)


def test_patterns_interpretation_csv():
    assert casscf.occupation_pattern(0b0111, 0b1011, 6) == "2 2 ↑ ↓ 0 0"
    nat = [{"label": "1b2u", "occupation": 1.01}, {"label": "1b3g", "occupation": 0.99}]
    assert "ビラジカル" in casscf.interpretation(nat, 2, 1, 1)
    nat = [{"label": "a", "occupation": 1.97}, {"label": "b", "occupation": 0.03}]
    assert "静的相関は小さい" in casscf.interpretation(nat, 2, 1, 1)
    nat = [{"label": "a", "occupation": 1.98}, {"label": "b", "occupation": 1.0}, {"label": "c", "occupation": 1.0},
           {"label": "d", "occupation": 0.02}]
    assert "静的相関は小さい" in casscf.interpretation(nat, 4, 3, 1)      # triplet: 1 and 1 are the reference
    assert casscf._label_html("1b2g") == "1b<sub>2g</sub>" and casscf._label_html("3σg") == "3σ<sub>g</sub>"


# ------------------------------------------------------------------- engine

def test_n2_cas66_against_pyscf(n2):
    act = [5, 6, 7, 8, 9, 10]
    res, arr = casscf.run(payload(n2, act))
    mc = direct(n2, act, 6)
    assert abs(res["e_cas_ha"] - mc.e_tot) < CASSCF_TOL
    assert abs(res["e_hf_ha"] - n2["res"]["e_tot_ha"]) < 1e-8
    assert res["e_cas_ha"] < res["e_hf_ha"] and res["converged"]
    occ = [n["occupation"] for n in res["natural"]]
    assert abs(sum(occ) - 6.0) < 1e-8 and occ == sorted(occ, reverse=True)
    labels = [n["label"] for n in res["natural"]]
    pu = [k for k, lab in enumerate(labels) if lab.endswith("πu")]
    pg = [k for k, lab in enumerate(labels) if lab.endswith("πg")]
    assert len(pu) == 2 and len(pg) == 2
    assert abs(occ[pu[0]] - occ[pu[1]]) < 1e-5 and abs(occ[pg[0]] - occ[pg[1]]) < 1e-5
    assert occ[pu[0]] > 1.8 and occ[pg[0]] < 0.2
    # independent: the 1-RDM of the CI vector in the returned NO basis is diagonal = occupations
    from pyscf import fci
    C = arr["no_coeff"]
    S = n2["mol"].intor_symmetric("int1e_ovlp")
    assert np.allclose(C.T @ S @ C, np.eye(6), atol=1e-8)
    # rebuild the CAS energy from the NOs alone with CASCI (same orbital space)
    from pyscf import mcscf
    mc2 = mcscf.CASCI(n2["mf"], 6, 6)
    mc2.verbose = 0
    mo = np.array(arr["mo_coeff"])
    assert np.allclose(mo[:, 4:10], C)
    mc2.kernel(mo)
    assert abs(mc2.e_tot - res["e_cas_ha"]) < 1e-8
    dm1 = fci.direct_spin1.make_rdm1(mc2.ci, 6, 6)
    assert np.allclose(np.diag(dm1), occ, atol=1e-5) and np.max(np.abs(dm1 - np.diag(np.diag(dm1)))) < 1e-5
    # configurations: weights >= 1 %, sorted, leading one = closed shell 2 2 2 0 0 0
    w = [c["weight"] for c in res["configurations"]]
    assert all(x >= 0.01 for x in w) and w == sorted(w, reverse=True) and res["configurations"][0]["pattern"] == "2 2 2 0 0 0"
    assert 0.9 < w[0] < 0.97 and sum(w) <= 1.0 + 1e-9
    assert res["n_det"] == 400 and res["s2"] == pytest.approx(0.0, abs=1e-6)
    assert [a["mo_index"] for a in res["active"]] == act


def test_casci_flag_and_variational_order(n2):
    act = [5, 6, 7, 8, 9, 10]
    res, _ = casscf.run(payload(n2, act, casci=True))
    mc = direct(n2, act, 6, casci=True)
    assert res["casci"] and res["method"] == "CASCI" and res["macro_iterations"] == 0
    assert abs(res["e_cas_ha"] - mc.e_tot) < 1e-8
    full, _ = casscf.run(payload(n2, act))
    assert full["e_cas_ha"] < res["e_cas_ha"] < res["e_hf_ha"]
    # CASCI on the HF orbitals: the CI does not move the orbitals, the NO space = the chosen space
    C_hf = n2["arrays"]["mo_coeff"]["restricted"][:, 4:10]
    S = n2["mol"].intor_symmetric("int1e_ovlp")
    _, arr = casscf.run(payload(n2, act, casci=True))
    P = C_hf.T @ S @ arr["no_coeff"]
    assert np.allclose(P.T @ P, np.eye(6), atol=1e-8)


def test_ethylene_twisted_and_planar():
    tw = scf_of(twisted(90), basis="sto-3g")
    h = tw["res"]["homo"]["index"]
    res, _ = casscf.run(payload(tw, [h, h + 1]))
    occ = [n["occupation"] for n in res["natural"]]
    assert abs(occ[0] - 1.0) < 0.02 and abs(occ[1] - 1.0) < 0.02
    assert "ビラジカル" in res["interpretation"]
    assert abs(res["e_cas_ha"] - direct(tw, [h, h + 1], 2).e_tot) < CASSCF_TOL
    pl = scf_of(ETHYLENE, basis="def2-svp")
    h = pl["res"]["homo"]["index"]
    res, _ = casscf.run(payload(pl, [h, h + 1]))
    occ = [n["occupation"] for n in res["natural"]]
    assert abs(occ[0] - 1.9) < 0.03 and abs(occ[1] - 0.1) < 0.03
    # state-averaged (2 singlets) against PySCF directly
    sa, _ = casscf.run(payload(pl, [h, h + 1], nroots=2))
    mc = direct(pl, [h, h + 1], 2, ss=0.0, nroots=2)
    assert np.allclose([s["e_ha"] for s in sa["states"]], mc.e_states, atol=1e-7)
    assert sa["states"][1]["excitation_ev"] > 0 and all(abs(s["s2"]) < 1e-3 for s in sa["states"])


def test_o2_triplet_rohf_s2():
    P = scf_of(N2 if False else (["O", "O"], [[0, 0, 0], [0, 0, 1.207]]), basis="sto-3g", spin=2, method="rohf")
    assert P["res"]["channels"] == ["restricted"]
    act = [5, 6, 7, 8, 9, 10]
    res, _ = casscf.run(payload(P, act))
    assert res["nelecas"] == [5, 3] and res["spin"] == 2
    assert res["s2"] == pytest.approx(2.0, abs=1e-3)
    mc = direct(P, act, (5, 3), ss=2.0)
    assert abs(res["e_cas_ha"] - mc.e_tot) < CASSCF_TOL
    assert res["configurations"][0]["pattern"].count("↑") == 2


def test_rotated_molecule_same_energy():
    rng = np.random.default_rng(7)
    S, X = ETHYLENE
    st = settings(basis="sto-3g")
    out = []
    for Y in (np.array(X, float), np.array(X, float) @ random_rotation(rng).T + [0.3, -1.1, 2.0]):
        res, arrays, mf, mol = calc.single_point(S, Y, st, {"kind": "c1"})
        P = {"symbols": S, "coords": Y, "settings": st, "sym": {"kind": "c1"}, "res": res, "arrays": arrays,
             "mf": mf, "mol": mol}
        h = res["homo"]["index"]
        out.append(casscf.run(payload(P, [h - 1, h, h + 1, h + 2]))[0])
    assert abs(out[0]["e_cas_ha"] - out[1]["e_cas_ha"]) < CASSCF_TOL
    assert np.allclose([n["occupation"] for n in out[0]["natural"]], [n["occupation"] for n in out[1]["natural"]],
                       atol=1e-5)


def test_pi_selection():
    from orbitus.engine import options
    P = scf_of("C6H6", basis="sto-3g")
    a, res = P["arrays"], P["res"]
    e_ev = np.asarray(a["mo_energy"]["restricted"]) * casscf.HARTREE_TO_EV
    pi, why = casscf.pi_selection(P["mol"], P["sym"], P["symbols"], P["coords"], a["mo_coeff"]["restricted"],
                                  a["mo_occ"]["restricted"], e_ev, res["homo"]["energy_ev"])
    assert len(pi) == 6 and why == ""
    sp = casscf.active_space(a["mo_occ"]["restricted"], pi, 0)
    assert sp["nelecas"] == [3, 3]
    # independent: the π MOs have weight only on the p functions along the plane normal
    n = casscf.molecular_plane(P["coords"])
    axis = int(np.argmax(np.abs(n)))
    assert abs(abs(n[axis]) - 1) < 1e-6
    comp = "xyz"[axis]
    labels = P["mol"].ao_labels()
    perp = np.array([lab.strip().endswith("p" + comp) for lab in labels])
    C = a["mo_coeff"]["restricted"]
    for i in pi:
        assert np.max(np.abs(C[~perp, i - 1])) < 1e-6 and np.max(np.abs(C[perp, i - 1])) > 0.1
    labs = [res["orbitals"]["restricted"][i - 1]["irrep"] for i in pi]
    # b1g or b2g depending on the frame convention of the app (CrystOD setting, not "fixed" here)
    assert sorted(set(labs)) in (["a2u", "b2g", "e1g", "e2u"], ["a2u", "b1g", "e1g", "e2u"])
    # not offered: non-planar (NH3), linear (N2), planar without π* in the valence count (H2O)
    for name in ("NH3", "H2O"):
        Q = scf_of(name, basis="sto-3g")
        e = np.asarray(Q["arrays"]["mo_energy"]["restricted"]) * casscf.HARTREE_TO_EV
        got, why = casscf.pi_selection(Q["mol"], Q["sym"], Q["symbols"], Q["coords"],
                                       Q["arrays"]["mo_coeff"]["restricted"], Q["arrays"]["mo_occ"]["restricted"],
                                       e, Q["res"]["homo"]["energy_ev"])
        assert got is None and why
    assert casscf.molecular_plane(N2[1]) is None
    assert options is not None


# --------------------------------------------------------------------- HTTP

def test_http_casscf(server):
    sto = {"basis": "sto-3g"}
    st, r = server.post("/api/structure", {"example": "N2"})
    assert st == 200
    opts = {"orbitals": [5, 6, 7, 8, 9, 10]}
    st, r = server.post("/api/jobs", {"kind": "casscf", "settings": sto, "options": opts})
    assert st == 400 and r["error"]["code"] == "needs_scf" and r["error"]["message"] == "先に ① エネルギー準位を計算してください．"
    assert server.run_job("scf", sto)["status"] == "done"
    # estimate entry from the request
    st, e = server.post("/api/estimate", {"settings": sto, "casscf": {"ncas": 6, "nelecas": [3, 3]}})
    assert st == 200 and e["cost"]["casscf"] == "light" and e["seconds"]["casscf"] > 0
    st, e = server.post("/api/estimate", {"settings": sto})
    assert "casscf" not in e["cost"]
    st, sp = server.get("/api/casscf/space")
    assert st == 200 and sp["pi"] is None and sp["max_casscf"] == 12 and sp["max_casci"] == 14
    # refusals
    for settings_, code in (({"basis": "6-31g"}, "needs_scf"), ({"basis": "sto-3g", "theory": "dft"}, "needs_hf"),
                            ({"basis": "sto-3g", "theory": "mp2"}, "needs_hf")):
        st, r = server.post("/api/jobs", {"kind": "casscf", "settings": settings_, "options": opts})
        assert st == 400 and r["error"]["code"] == code, settings_
    st, r = server.post("/api/jobs", {"kind": "casscf", "settings": sto, "options": {"orbitals": [8, 9]}})
    assert st == 400 and r["error"]["code"] == "cas_no_electrons"
    st, r = server.post("/api/jobs", {"kind": "casscf", "settings": sto, "options": {"orbitals": opts["orbitals"], "nroots": 5}})
    assert st == 400 and r["error"]["code"] == "bad_options"
    # the job uses the stored orbitals: same energy (to CASSCF_TOL) as the engine on the session arrays
    r = server.run_job("casscf", sto, opts)
    assert r["status"] == "done", r
    res = r["result"]
    s = server.httpd.app.session
    assert abs(res["e_hf_ha"] - s.results["scf"]["e_tot_ha"]) < 1e-8
    assert any(ev["type"] == "cas_iter" for ev in r["all_events"])
    a = s.arrays
    P = {"symbols": s.symbols, "coords": a["coords"], "settings": a["settings"], "sym": s.sym,
         "res": s.results["scf"], "arrays": a}
    ref, _ = casscf.run(payload(P, opts["orbitals"]))
    assert abs(ref["e_cas_ha"] - res["e_cas_ha"]) < CASSCF_TOL   # another process, another number of threads
    assert res["revision"] == s.revision and "no_coeff" not in res
    st, state = server.get("/api/state")
    assert state["results"]["casscf"]["e_cas_ha"] == res["e_cas_ha"]
    # cube of a natural orbital, csv export
    idx = res["natural"][1]["index"]
    st, cube = server.get(f"/api/casscf/cube?index={idx}&points=40", text=True)
    assert st == 200 and "natural orbital" in cube.splitlines()[0] and len(cube.splitlines()) > 100
    st, r2 = server.get("/api/casscf/cube?index=1&points=40")
    assert st == 400 and r2["error"]["code"] == "bad_options"
    st, out = server.post("/api/export", {"what": "casscf_csv"})
    assert st == 200 and os.path.isfile(out["path"])
    with open(out["path"], encoding="utf-8") as f:
        text = f.read()
    assert "natural," in text and "configuration,0,1,2 2 2 0 0 0" in text
    # CASCI and too large
    r = server.run_job("casscf", sto, dict(opts, casci=True))
    assert r["status"] == "done" and r["result"]["casci"] and r["result"]["e_cas_ha"] > res["e_cas_ha"]
    # a new structure drops the result and the stored natural orbitals
    server.post("/api/structure", {"example": "N2"})
    assert "casscf" not in s.store and s.results["casscf"] is None
    st, r = server.get(f"/api/casscf/cube?index={idx}&points=40")
    assert st == 404


def test_http_open_shell_refusals(server):
    server.post("/api/structure", {"example": "O2"})
    sto = {"basis": "sto-3g", "spin": 2}
    assert server.run_job("scf", sto)["status"] == "done"            # auto -> UHF
    st, r = server.post("/api/jobs", {"kind": "casscf", "settings": sto, "options": {"orbitals": [8, 9]}})
    assert st == 400 and r["error"]["code"] == "needs_restricted"
    ro = dict(sto, method="rohf")
    assert server.run_job("scf", ro)["status"] == "done"
    st, r = server.post("/api/jobs", {"kind": "casscf", "settings": ro, "options": {"orbitals": [7, 8]}})
    assert st == 400 and r["error"]["code"] == "cas_open_shell"
    r = server.run_job("casscf", ro, {"orbitals": [6, 7, 8, 9], "spin": 2})
    assert r["status"] == "done" and r["result"]["s2"] == pytest.approx(2.0, abs=1e-3)
    assert r["result"]["reference"] == "ROHF" and r["result"]["reference_spin"] == 2
    # a cut degenerate set (one 1πu component) is refused by the server too
    labs = {o["index"]: o["label"] for o in server.httpd.app.session.results["scf"]["orbitals"]["restricted"]}
    one = [i for i in (6, 7) if labs[i] == "1πu"][:1]
    st, r2 = server.post("/api/jobs", {"kind": "casscf", "settings": ro, "options": {"orbitals": one + [8, 9, 10], "spin": 2}})
    assert st == 400 and r2["error"]["code"] == "cas_split_set"
    # singlet from the triplet's orbitals (CASCI, 2 roots)
    r = server.run_job("casscf", ro, {"orbitals": [6, 7, 8, 9], "spin": 0, "casci": True, "nroots": 2})
    assert r["status"] == "done", r
    assert all(abs(x["s2"]) < 1e-3 for x in r["result"]["states"]) and len(r["result"]["states"]) == 2


# ------------------------------------------- fixes after the verification (SV_SD)

def test_degenerate_sets_and_helpers():
    assert [casscf.degenerate_dim(x) for x in ("1e1g", "2t2", "1πu", "3σg", "1b2u", "")] == [2, 3, 2, 1, 1, 1]
    # ROHF of a Π radical: the π components carry the same label at different energies
    labels = {5: "1π", 6: "5σ", 7: "1π", 8: "2π", 9: "6σ", 10: "2π"}
    occ = [2, 2, 2, 2, 2, 2, 2, 1, 0, 0]
    assert casscf.split_sets(labels, [5, 8]) == [("1π", [7]), ("2π", [10])]
    with pytest.raises(casscf.CasError) as e:
        casscf.active_space(occ, [5, 8], 1, labels=labels)
    assert e.value.code == "cas_split_set" and "MO 7" in e.value.message
    assert casscf.active_space(occ, [5, 7, 8, 10], 1, labels=labels)["nelecas"] == [3, 2]
    # ΔE sentence: what is compared, true for each kind of run
    d = casscf.diff_explanation(False, 1, 0, "rohf", 2, -0.02)
    assert "三重項" in d and "一重項" in d and "だけを表す値ではありません" in d
    assert "① の RHF の軌道のまま" in casscf.diff_explanation(True, 1, 0, "rhf", 0, -0.02)
    assert "2 状態の平均" in casscf.diff_explanation(False, 2, 0, "rhf", 0, -0.02)
    assert "HF より高く" in casscf.diff_explanation(False, 1, 0, "rhf", 0, 0.01)
    assert "静的相関）による安定化" in casscf.diff_explanation(False, 1, 2, "rohf", 2, -0.02)
    assert "分散力補正" in casscf.diff_explanation(False, 1, 0, "rhf", 0, -0.02, dispersion=True)
    # a cut degenerate level among the roots
    assert casscf.degenerate_cut([0.0, 0.5, 0.5, 0.5, 0.9], 2) == (3, 4)
    assert casscf.degenerate_cut([0.0, 0.5, 0.5, 0.5, 0.9], 4) is None
    assert casscf.degenerate_cut([0.0, 0.5, 0.6], 2) is None
    # symmetry problems of a natural-orbital set
    ok = [{"index": 5, "label": "1πu", "occupation": 1.93}, {"index": 6, "label": "1πu", "occupation": 1.93}]
    assert casscf.symmetry_problems(ok) == []
    bad = ok[:1] + [{"index": 6, "label": "", "occupation": 1.5}, {"index": 7, "label": "1πg", "occupation": 0.07},
                    {"index": 8, "label": "1πg", "occupation": 0.01}]
    probs = casscf.symmetry_problems(bad)
    assert len(probs) == 3 and "MO 6" in probs[0]
    # interpretation: a degenerate set named once; a degenerate pair with one electron each
    nat = [{"label": "1e1g", "occupation": 1.86}, {"label": "1e1g", "occupation": 1.86},
           {"label": "1e2u", "occupation": 0.14}, {"label": "1e2u", "occupation": 0.14}]
    txt = casscf.interpretation(nat, 4, 2, 2)
    assert txt.count("1e2u") == 1 or txt.count("1e1g") == 1
    nat = [{"label": "1πg", "occupation": 1.09}, {"label": "1πg", "occupation": 0.91}]
    assert "縮退した 1πg" in casscf.interpretation(nat, 2, 1, 1)


def test_swap_detected_and_relaxation_reported():
    P = scf_of(N2, basis="6-31g")
    labs = {o["index"]: o["label"] for o in P["res"]["orbitals"]["restricted"]}
    assert (labs[5], labs[8], labs[10]) == ("3σg", "1πg", "3σu")
    # 3σg + one... an unbalanced choice: CASSCF rotates 1πu / 2πu in, 3σg / 3σu out
    res, _ = casscf.run(payload(P, [5, 8, 9, 10]))
    assert res["swap"] and not res["swap"]["same_symmetry"] and 5 in res["swap"]["left"]
    assert "入れ替わりました" in res["warning"] and "CASCI" in res["warning"]
    assert "選んだ軌道についての読み方ではありません" in res["interpretation"]
    assert res["symmetry_problems"]
    # the CASCI of the same selection keeps the orbitals: no warning
    ci, _ = casscf.run(payload(P, [5, 8, 9, 10], casci=True))
    assert ci["warning"] == "" and ci["swap"] is None
    # whole shells: the empty canonical 3σu relaxes into a compact σu orbital (same symmetry) = a note only
    ok, _ = casscf.run(payload(P, [5, 6, 7, 8, 9, 10]))
    assert ok["warning"] == "" and ok["swap"]["same_symmetry"] and "形が変わりました" in ok["note"]
    assert ok["symmetry_problems"] == []


def test_rohf_reference_named_and_spin_change_explained():
    P = scf_of((["O", "O"], [[0, 0, 0], [0, 0, 1.207]]), basis="sto-3g", spin=2, method="rohf")
    pis = [o["index"] for o in P["res"]["orbitals"]["restricted"] if o["label"] in ("1πu", "1πg")]
    res, _ = casscf.run(payload(P, pis, spin=0))
    assert res["reference"] == "ROHF" and res["reference_spin"] == 2 and res["spin"] == 0
    assert "三重項" in res["diff_note"] and "一重項" in res["diff_note"] and "静的相関）による安定化です" not in res["diff_note"]
    trip, _ = casscf.run(payload(P, pis))
    assert trip["reference"] == "ROHF" and "静的相関）による安定化です" in trip["diff_note"]
    n2 = scf_of(N2, basis="sto-3g")
    t, _ = casscf.run(payload(n2, [7, 8, 9], spin=2, casci=True))
    assert t["reference"] == "RHF" and t["spin"] == 2 and "三重項" in t["diff_note"]


def test_state_average_cutting_a_degenerate_level():
    ch4 = (["C", "H", "H", "H", "H"], [[0, 0, 0], [0.629, 0.629, 0.629], [-0.629, -0.629, 0.629],
                                       [-0.629, 0.629, -0.629], [0.629, -0.629, -0.629]])
    P = scf_of(ch4, basis="6-31g")
    act = [o["index"] for o in P["res"]["orbitals"]["restricted"] if o["label"] in ("1t2", "2t2")]
    assert len(act) == 6
    ci, _ = casscf.run(payload(P, act, casci=True, nroots=2))
    assert ci["degenerate_cut"] == {"multiplicity": 3, "suggested_nroots": 4}
    assert "状態の数を 4 に" in ci["warning"]
    ok, _ = casscf.run(payload(P, act, casci=True, nroots=4))
    assert ok["degenerate_cut"] is None and ok["warning"] == ""
    ex = [s["excitation_ev"] for s in ok["states"][1:]]
    assert max(ex) - min(ex) < 1e-4
