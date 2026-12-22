"""Stage SA: IR intensities, Raman activities, selection rules (engine/vibspec.py, features/vibspec.py).

Every number is checked by an independent route: the analytic APT (CPHF of the Hessian)
against finite electric fields on the gradient and against finite differences of the
SCF dipole; the finite-field Raman tensor against the CPHF polarisability at displaced
geometries; intensities against group theory.
"""

import os

import numpy as np
import pytest

from conftest import settings
from orbitus import features
from orbitus.engine import calc, options, symmetry, vibspec

features.load_all()      # settings of other stages (solvent, dispersion) when they exist

# H2O RHF/STO-3G optimised (geomeTRIC), standard orientation of OrbiTUS (Å)
H2O_OPT = (["O", "H", "H"], [[0.0, 0.0, -0.07115939], [0.0, 0.75806968, 0.56472174],
                              [0.0, -0.75806968, 0.56472174]])
H2O = (["O", "H", "H"], [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]])
CO2 = (["C", "O", "O"], [[0, 0, 0], [0, 0, 1.16], [0, 0, -1.16]])
CH4 = (["C", "H", "H", "H", "H"], [[0, 0, 0], [0.629, 0.629, 0.629], [-0.629, -0.629, 0.629],
                                   [-0.629, 0.629, -0.629], [0.629, -0.629, -0.629]])
CH3 = (["C", "H", "H", "H"], [[0, 0, 0], [1.08, 0, 0], [-0.54, 0.9353, 0], [-0.54, -0.9353, 0]])
HI = (["H", "I"], [[0, 0, 0], [0, 0, 1.61]])


def run_vib(mol, st, tol=0.1):
    s, X = mol
    W, pg, sym = symmetry.analyze(s, X, tol, True)
    scf, arrays, v = calc.vibration(s, W, st, sym)
    return s, W, sym, v


def apt_dipole_fd(symbols, X, st, h=1e-3):
    """Route (a): central differences of the SCF dipole along Cartesian displacements (h in Å)."""
    natm = len(symbols)
    apt = np.zeros((3, natm, 3))
    for A in range(natm):
        for j in range(3):
            mus = []
            for sgn in (1, -1):
                Y = np.array(X, float)
                Y[A, j] += sgn * h
                mol = calc.build_mol(symbols, Y, st)
                mf = calc.make_mf(mol, st)
                mf.conv_tol = 1e-12
                mf.conv_tol_grad = 1e-9
                mf.kernel()
                mus.append(vibspec.dipole_au(mf))
            apt[:, A, j] = (mus[0] - mus[1]) / (2 * h / vibspec.BOHR_A)
    return apt


def cphf_alpha(mf, tol=1e-10):
    """Static polarisability (a.u.) from coupled-perturbed HF/KS (restricted), independent of the field code."""
    from pyscf.scf import cphf
    r = vibspec.r_ints(mf.mol)
    vresp = mf.gen_response(hermi=1)
    C, occ = mf.mo_coeff, mf.mo_occ
    orbo, orbv = C[:, occ > 0], C[:, occ == 0]
    h1 = np.einsum("xpq,pa,qi->xai", r, orbv, orbo)

    def fvind(x):
        x = x.reshape(-1, orbv.shape[1], orbo.shape[1])
        dm = np.einsum("xai,pa,qi->xpq", x, orbv, orbo) * 2
        dm = dm + dm.transpose(0, 2, 1)
        return np.einsum("xpq,pa,qi->xai", vresp(dm), orbv, orbo)
    mo1 = cphf.solve(fvind, mf.mo_energy, occ, h1, None, max_cycle=100, tol=tol, verbose=0)[0]
    a = -4 * np.einsum("xai,yai->xy", h1, mo1)
    return 0.5 * (a + a.T)


def test_ir_factor_from_constants():
    from scipy.constants import N_A, atomic_mass, c, e, epsilon_0
    f = N_A * e ** 2 / (12 * epsilon_0 * c ** 2 * atomic_mass) / 1000.0
    assert abs(vibspec.IR_KM_PER_MOL - f) < 1e-9 * f


def test_h2o_rhf_three_routes_and_pins():
    st = settings(theory="hf", basis="sto-3g")
    s, W, sym, v = run_vib(H2O_OPT, st)
    arr = v.pop("_arrays")
    apt_c = arr["apt"]
    assert v["ir"]["method"] == "analytic"
    assert v["ir"]["sum_rule_error_au"] < 1e-8
    # (b) finite field on the analytic gradient
    apt_b = vibspec.apt_finite_field(s, W, st)
    assert np.abs(apt_b - apt_c).max() < 2e-5
    # (a) finite differences of the SCF dipole
    apt_a = apt_dipole_fd(s, W, st)
    assert np.abs(apt_a - apt_c).max() < 2e-5
    # regression pins (scout, conv_tol 1e-12): 7.231, 44.290, 29.983 km/mol at 2170.0, 4139.2, 4390.2 cm-1
    f = [m["freq_cm"] for m in v["modes"]]
    ir = [m["ir_intensity"] for m in v["modes"]]
    assert np.allclose(f, [2170.0, 4139.2, 4390.2], atol=0.2)
    assert np.allclose(ir, [7.231, 44.290, 29.983], atol=0.005)
    # intensities from route (a) through the same normal modes
    assert np.allclose(vibspec.ir_intensities(apt_a, arr["norm_mode"]), ir, rtol=1e-4)
    # levels carry the sum (no degeneracy here)
    for lv in v["levels"]:
        assert abs(lv["ir_intensity"] - sum(ir[i] for i in lv["modes"])) < 1e-12


def test_dft_and_ecp_routes_agree():
    st = settings(theory="dft", xc="b3lyp", basis="sto-3g")
    s, W, sym, v = run_vib(H2O, st)
    apt_c = v.pop("_arrays")["apt"]
    assert v["ir"]["method"] == "analytic"
    assert np.abs(vibspec.apt_finite_field(s, W, st) - apt_c).max() < 1e-4
    # HI with the def2 ECP on iodine, HF
    st = settings(theory="hf", basis="def2-svp")
    s, W, sym, v = run_vib(HI, st)
    apt_c = v.pop("_arrays")["apt"]
    assert v["ir"]["method"] == "analytic"
    assert np.abs(vibspec.apt_finite_field(s, W, st) - apt_c).max() < 1e-4
    assert v["modes"][0]["ir_intensity"] > 0


def test_uhf_radical():
    # CH3 radical (planar D3h, 2A2''), UHF/STO-3G; a degenerate 2Π radical such as OH works too
    # but its in-field SCF creeps (slow), see the validation scripts
    st = settings(theory="hf", basis="sto-3g", spin=1, method="unrestricted")
    s, W, sym, v = run_vib(CH3, st)
    arr = v.pop("_arrays")
    assert v["ir"]["method"] == "analytic" and v["ir"]["sum_rule_error_au"] < 1e-6
    apt_b = vibspec.apt_finite_field(s, W, st)
    assert np.abs(apt_b - arr["apt"]).max() < 2e-5
    I_b = vibspec.ir_intensities(apt_b, arr["norm_mode"])
    I_c = [m["ir_intensity"] for m in v["modes"]]
    assert np.allclose(I_b, I_c, rtol=1e-3, atol=1e-4)
    # group theory: a1' is IR-forbidden, e' and a2'' allowed
    for m in v["modes"]:
        assert (m["ir_intensity"] > 1e-3) == bool(m["ir_active"])
    assert v["thermo"]["multiplicity"] == 2


def test_fallback_route_b(monkeypatch):
    st = settings(theory="hf", basis="sto-3g")
    s, W, sym, v = run_vib(H2O_OPT, st)
    ref = [m["ir_intensity"] for m in v["modes"]]
    # the CPHF capture fails -> six finite-field runs, same numbers, method reported
    monkeypatch.setattr(vibspec, "capture_mo1", lambda hobj: {})
    s, W, sym, v2 = run_vib(H2O_OPT, st)
    assert v2["ir"]["method"] == "finite_field" and v2["ir"]["note"]
    assert np.allclose([m["ir_intensity"] for m in v2["modes"]], ref, rtol=1e-4)
    # both routes fail -> the vibration result is still there, intensities are None, a note says why
    def boom(*a, **k):
        raise RuntimeError("no field run")
    monkeypatch.setattr(vibspec, "apt_finite_field", boom)
    s, W, sym, v3 = run_vib(H2O_OPT, st)
    assert v3["ir"]["method"] == "none" and v3["ir"]["note"]
    assert all(m["ir_intensity"] is None for m in v3["modes"])
    assert all(lv["ir_intensity"] is None for lv in v3["levels"])
    assert len(v3["modes"]) == 3 and v3["thermo"]["n_modes_used"] == 3


def _by_irrep(v, key="ir_intensity"):
    out = {}
    for lv in v["levels"]:
        out.setdefault(lv["irrep"], []).append(lv[key] if key in lv else None)
    return out


def test_group_theory_co2_ch4():
    st = settings(theory="hf", basis="sto-3g")
    # CO2 (D∞h): σg+ IR-forbidden, σu+ and πu allowed; mutual exclusion
    s, W, sym, v = run_vib(CO2, st)
    sel = v["selection"]
    assert sel["centrosymmetric"] and sel["mutual_exclusion"]
    rows = {r["irrep"]: r for r in sel["irreps"]}
    assert rows["σg+"]["raman_active"] and not rows["σg+"]["ir_active"]
    assert rows["σu+"]["components"] == ["z"] and not rows["σu+"]["raman_active"]
    assert rows["πu"]["components"] == ["x", "y"] and not rows["πu"]["raman_active"]
    by = _by_irrep(v)
    assert by["σg+"][0] < 1e-6 and by["σu+"][0] > 1 and by["πu"][0] > 1
    pi = [lv for lv in v["levels"] if lv["irrep"] == "πu"][0]
    assert pi["degeneracy"] == 2
    assert abs(pi["ir_intensity"] - sum(v["modes"][i]["ir_intensity"] for i in pi["modes"])) < 1e-12
    # CH4 (Td): only t2 IR active
    s, W, sym, v = run_vib(CH4, st)
    rows = {r["irrep"]: r for r in v["selection"]["irreps"]}
    assert not v["selection"]["centrosymmetric"]
    assert rows["t2"]["ir_active"] and rows["t2"]["components"] == ["x", "y", "z"]
    assert not rows["a1"]["ir_active"] and not rows["e"]["ir_active"]
    assert all(rows[k]["raman_active"] for k in ("a1", "e", "t2"))
    for lv in v["levels"]:
        if lv["irrep"] == "t2":
            assert lv["ir_intensity"] > 1 and lv["degeneracy"] == 3
        else:
            assert lv["ir_intensity"] < 1e-6
    # group theory (function_irreps) agrees with the per-mode activity of vib_labels
    for m in v["modes"]:
        assert rows[m["irrep"]]["ir_active"] == m["ir_active"]
        assert rows[m["irrep"]]["raman_active"] == m["raman_active"]


def test_selection_table_lists_only_irreps_of_gamma_vib():
    """Rows of the selection-rule table = irreps of Γ_vib: no row with count 0 (was: Πg in CO2)."""
    st = settings(theory="hf", basis="sto-3g")
    for mol, want in ((H2O, {"a1": 2, "b2": 1}), (CO2, {"σg+": 1, "σu+": 1, "πu": 1}), (HI, {"σ+": 1}),
                      (CH4, {"a1": 1, "e": 1, "t2": 2})):
        _, _, _, v = run_vib(mol, st)
        rows = v["selection"]["irreps"]
        assert {r["irrep"]: r["count"] for r in rows} == want
        assert {m["irrep"] for m in v["modes"]} == set(want)
        assert all(n > 0 for _, n in v["gamma_vib_counts"])


def test_selection_block_other_kinds():
    v = {"gamma_vib_counts": [["A", 3]], "gamma_vib": "3A"}
    sel = vibspec.selection_block(v, {"kind": "c1"}, "C1")
    assert sel["irreps"][0]["ir_active"] and sel["irreps"][0]["raman_active"]
    assert sel["irreps"][0]["components"] == ["x", "y", "z"]
    sel = vibspec.selection_block(v, {"kind": "no_table"}, "D4d")
    assert sel["irreps"] == [] and sel["note"]
    # C2H4 (D2h): mutual exclusion from the inversion centre
    s = ["C", "C", "H", "H", "H", "H"]
    X = [[0, 0, 0.667], [0, 0, -0.667], [0, 0.923, 1.237], [0, -0.923, 1.237], [0, 0.923, -1.237], [0, -0.923, -1.237]]
    W, pg, sym = symmetry.analyze(s, X, 0.1, True)
    lab = symmetry.vib_labels(s, W, [12.0, 12.0, 1.0, 1.0, 1.0, 1.0], np.arange(12.0) + 100,
                              np.random.default_rng(0).standard_normal((12, 6, 3)), sym)
    # Γ_vib from the character reduction only (the labels per mode are irrelevant here)
    v = {"gamma_vib_counts": [[k, n] for k, n in lab["gamma"]]}
    sel = vibspec.selection_block(v, sym, pg["schoenflies"])
    assert sel["centrosymmetric"] and sel["mutual_exclusion"]
    assert sum(r["count"] for r in sel["irreps"]) == 12


def test_raman_h2o_pins_and_cphf_check():
    st = settings(theory="hf", basis="sto-3g")
    s, W, sym, v = run_vib(H2O_OPT, st)
    arr = v.pop("_arrays")
    nm = arr["norm_mode"]
    apt, dal, alpha, mu0 = vibspec.raman_finite_field(s, W, st)
    assert np.abs(apt - arr["apt"]).max() < 1e-4            # second APT agrees with route (c)
    a2, g2 = vibspec.raman_invariants(dal, nm)
    S, rho = zip(*[vibspec.raman_from_invariants(a2[i], g2[i]) for i in range(3)])
    assert np.allclose(S, [9.267, 47.814, 21.557], atol=0.01)
    assert np.allclose(rho, [0.725, 0.179, 0.750], atol=0.002)
    # CPHF polarisability at the reference geometry
    mol = calc.build_mol(s, W, st)
    mf = calc.make_mf(mol, st)
    mf.conv_tol = 1e-12
    mf.kernel()
    assert np.abs(cphf_alpha(mf) - alpha).max() < 1e-4
    # dalpha/dQ of mode 2 (ν2) by central differences of the CPHF polarisability along the mode
    i = 1
    h = 0.01                                               # amu^1/2 Bohr
    al = []
    for sgn in (1, -1):
        Y = np.asarray(W) + sgn * h * nm[i] * vibspec.BOHR_A
        m2 = calc.make_mf(calc.build_mol(s, Y, st), st)
        m2.conv_tol = 1e-12
        m2.kernel()
        al.append(cphf_alpha(m2))
    d = (al[0] - al[1]) / (2 * h) * vibspec.BOHR_A ** 2      # Å^2 amu^-1/2
    a = np.trace(d) / 3
    gg = 0.5 * ((d[0, 0] - d[1, 1]) ** 2 + (d[1, 1] - d[2, 2]) ** 2 + (d[2, 2] - d[0, 0]) ** 2
                + 6 * (d[0, 1] ** 2 + d[1, 2] ** 2 + d[0, 2] ** 2))
    S_cphf = 45 * a ** 2 + 7 * gg
    assert abs(S_cphf - S[i]) < 2e-3 * S[i]


def test_raman_group_theory_co2():
    st = settings(theory="hf", basis="sto-3g")
    s, W, sym, v = run_vib(CO2, st)
    nm = v.pop("_arrays")["norm_mode"]
    _, dal, _, _ = vibspec.raman_finite_field(s, W, st)
    a2, g2 = vibspec.raman_invariants(dal, nm)
    for lv in v["levels"]:
        S, rho = vibspec.raman_from_invariants(sum(a2[i] for i in lv["modes"]), sum(g2[i] for i in lv["modes"]))
        if lv["irrep"] == "σg+":
            assert S > 1 and rho is not None and rho < 0.75
        else:
            assert S < 1e-3 and rho is None


def test_spectrum_curve_and_csv():
    grid = np.linspace(0, 4000, 4001)
    y = vibspec.lorentzian_curve([1000.0], [5.0], 20.0, grid)
    assert abs(y[1000] - 5.0) < 1e-12 and abs(y[1010] - 2.5) < 1e-12     # peak height and half width
    # area of a Lorentzian with peak height H = H pi FWHM / 2
    big = np.linspace(-2e5, 2e5, 4000001)
    area = np.trapezoid(vibspec.lorentzian_curve([0.0], [1.0], 20.0, big), big)
    assert abs(area - np.pi * 10.0) < 1e-2
    txt = vibspec.spectrum_csv([{"mode": 0, "label": "ν1", "irrep": "a1", "freq_cm": 1000.0, "value": 5.0},
                                {"mode": 1, "label": "ν2", "irrep": "b2", "freq_cm": -50.0, "value": 1.0}],
                               20.0, 0.9, "ir")
    head, curve = txt.split("\n\n")
    assert head.splitlines()[1] == "1,ν1,a1,1000.0000,900.0000,5.000000"
    rows = [list(map(float, r.split(","))) for r in curve.strip().splitlines()[1:]]
    peak = max(rows, key=lambda r: r[1])
    assert peak[0] == 900.0 and abs(peak[1] - 5.0) < 1e-6           # the imaginary mode is left out


@pytest.mark.skipif("solvent" not in options.setting_keys(), reason="setting 'solvent' (stage SB) not registered")
def test_ir_with_solvent_matches_dipole_differences():
    """With PCM the CPHF of the Hessian contains the solvent response: route (c) must still equal
    the finite differences of the (solvated) SCF dipole."""
    st = settings(theory="hf", basis="sto-3g")
    st = options.normalize_settings(dict(st, solvent="water"))
    s, W, sym, v = run_vib(H2O_OPT, st)
    apt_c = v.pop("_arrays")["apt"]
    assert v["ir"]["method"] == "analytic"
    gas = run_vib(H2O_OPT, settings(theory="hf", basis="sto-3g"))[3]["_arrays"]["apt"]
    assert np.abs(gas - apt_c).max() > 1e-3                 # the solvent changes the APT
    assert np.abs(apt_dipole_fd(s, W, st) - apt_c).max() < 1e-4


@pytest.mark.skipif("dispersion" not in options.setting_keys(), reason="setting 'dispersion' (stage SBd) not registered")
def test_ir_with_dispersion_unchanged():
    """D3(BJ) depends on the nuclei only: the APT is that of the plain SCF, by both routes."""
    st0 = settings(theory="hf", basis="sto-3g")
    st = options.normalize_settings(dict(st0, dispersion="d3bj"))
    s, W, sym, v = run_vib(H2O_OPT, st)
    apt_c = v.pop("_arrays")["apt"]
    gas = run_vib(H2O_OPT, st0)[3]["_arrays"]["apt"]
    assert np.abs(gas - apt_c).max() < 1e-7
    assert np.abs(vibspec.apt_finite_field(s, W, st) - apt_c).max() < 2e-5


# ------------------------------------------------------------------ HTTP

def test_http_ir_raman(server):
    st, r = server.post("/api/structure", {"example": "H2O"})
    assert st == 200
    hf = {"theory": "hf", "basis": "sto-3g"}
    # Raman needs the vibration first
    st, r = server.post("/api/jobs", {"kind": "raman", "settings": hf, "options": {}})
    assert st == 404 and r["error"]["code"] == "no_result"
    j = server.run_job("vibration", hf)
    assert j["status"] == "done", j
    vib = j["result"]["vibration"]
    assert vib["ir"]["method"] == "analytic" and "_arrays" not in vib and vib["vib_id"]
    assert all(m["ir_intensity"] > 0 for m in vib["modes"])
    assert vib["selection"]["point_group"] == "C2v" and vib["thermo"]["symmetry_number"] == 2
    store = server.httpd.app.session.store["vibration"]
    assert store["norm_mode"].shape == (3, 3, 3) and store["apt"].shape == (3, 3, 3)
    # other settings -> refused
    st, r = server.post("/api/jobs", {"kind": "raman", "settings": dict(hf, basis="6-31g"), "options": {}})
    assert st == 400 and r["error"]["code"] == "settings_changed"
    st, est = server.post("/api/estimate", {"settings": hf})
    assert est["cost"]["raman"] == "light" and est["seconds"]["raman"] > 0
    j = server.run_job("raman", hf)
    assert j["status"] == "done", j
    ram = j["result"]
    assert ram["vib_id"] == vib["vib_id"] and ram["apt_check_ok"] and ram["apt_max_diff_au"] < 1e-3
    assert len(ram["modes"]) == 3 and all(m["raman_activity"] > 0 for m in ram["modes"])
    assert any(ev["type"] == "progress" for ev in j["all_events"])
    st, s = server.get("/api/state")
    assert s["results"]["raman"]["vib_id"] == vib["vib_id"]
    for what in ("ir_csv", "raman_csv"):
        st, r = server.post("/api/export", {"what": what, "fwhm_cm": 10, "scale": 0.95})
        assert st == 200 and os.path.isfile(r["path"]), r
    st, r = server.post("/api/export", {"what": "ir_csv", "fwhm_cm": 0})
    assert st == 400 and r["error"]["code"] == "bad_options"
    # a new vibration result drops the Raman result (its normal modes are replaced)
    assert server.run_job("vibration", hf)["status"] == "done"
    st, s = server.get("/api/state")
    assert s["results"]["raman"] is None
    st, r = server.post("/api/export", {"what": "raman_csv"})
    assert st == 404


def test_low_freq_note():
    # DFT and a real mode below 100 cm^-1 -> note naming the mode; HF, imaginary-only or higher modes -> None
    note = vibspec.low_freq_note([49.0, 1500.0], {"theory": "dft"})
    assert note and "49" in note and "格子" in note
    assert vibspec.low_freq_note([49.0, 1500.0], {"theory": "hf"}) is None
    assert vibspec.low_freq_note([-80.0, 150.0], {"theory": "dft"}) is None
    assert vibspec.low_freq_note([101.0], {"theory": "dft"}) is None


def test_http_crystal_refused(server):
    # a crystal has no ③: thermo, curve and the spectrum exports answer wrong_structure_kind
    st, s = server.post("/api/structure", {"example": "crystal-GaAs"})
    assert st == 200, s
    for path in ("/api/thermo", "/api/thermo/curve"):
        st, r = server.get(path)
        assert st == 400 and r["error"]["code"] == "wrong_structure_kind", (path, r)
    for what in ("ir_csv", "raman_csv", "thermo_csv"):
        st, r = server.post("/api/export", {"what": what})
        assert st == 400 and r["error"]["code"] == "wrong_structure_kind", (what, r)
