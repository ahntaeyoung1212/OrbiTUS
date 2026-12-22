"""Stage SA: thermochemistry (engine/thermo.py, GET /api/thermo).

Checked against pyscf.hessian.thermo.thermo (same RRHO model, PySCF's own code) where
PySCF's symmetry number agrees, against thermodynamic identities (Cv = dU/dT,
S = -dG/dT, H = U + RT) by finite differences, and for the symmetry number on a
noisy geometry where PySCF itself goes wrong.
"""

import math
import types

import numpy as np
import pytest

from orbitus.engine import symmetry, thermo


def ring6():
    s, X = [], []
    for k in range(6):
        a = np.pi / 3 * k
        s.append("C"); X.append([1.39 * np.cos(a), 1.39 * np.sin(a), 0])
    for k in range(6):
        a = np.pi / 3 * k
        s.append("H"); X.append([2.47 * np.cos(a), 2.47 * np.sin(a), 0])
    return s, X


MOLS = {
    "H2O": ((["O", "H", "H"], [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]]), 0),
    "CO2": ((["C", "O", "O"], [[0, 0, 0], [0, 0, 1.16], [0, 0, -1.16]]), 0),
    "NH3": ((["N", "H", "H", "H"], [[0, 0, 0.1], [0.94, 0, -0.27], [-0.47, 0.814, -0.27], [-0.47, -0.814, -0.27]]), 0),
    "CH4": ((["C", "H", "H", "H", "H"], [[0, 0, 0], [0.629, 0.629, 0.629], [-0.629, -0.629, 0.629],
                                         [-0.629, 0.629, -0.629], [0.629, -0.629, -0.629]]), 0),
    "C6H6": (ring6(), 0),
    "NO2": ((["N", "O", "O"], [[0, 0, 0.33], [0, 1.10, -0.15], [0, -1.10, -0.15]]), 1),
}


def test_constants_are_pyscf_constants():
    from pyscf.data import nist
    assert thermo.KB == nist.BOLTZMANN and thermo.PLANCK == nist.PLANCK
    assert thermo.AVOGADRO == nist.AVOGADRO and thermo.LIGHT_SPEED == nist.LIGHT_SPEED_SI
    assert abs(thermo.AMU_KG - nist.ATOMIC_MASS) < 1e-40 and thermo.HARTREE_J == nist.HARTREE2J
    assert thermo.BOHR_M == nist.BOHR_SI


@pytest.mark.parametrize("name,sigma", [
    ("C1", 1), ("Cs", 1), ("Ci", 1), ("C2", 2), ("C2v", 2), ("C3v", 3), ("C2h", 2), ("C6h", 6), ("D2", 4),
    ("D2h", 4), ("D3h", 6), ("D2d", 4), ("D3d", 6), ("D6h", 12), ("S4", 2), ("S6", 3), ("S8", 4), ("T", 12),
    ("Td", 12), ("Th", 12), ("O", 24), ("Oh", 24), ("I", 60), ("Ih", 60), ("Cinfv", 1), ("Dinfh", 2),
    ("C∞v", 1), ("D∞h", 2), ("Kh", 1), ("?", None), ("S3", None), ("", None), ("D4d", 8)])
def test_symmetry_number(name, sigma):
    assert thermo.symmetry_number(name) == sigma


def thermo_input(symbols, X, spin, freqs_cm, tol=0.1, symmetrize=True, schoenflies=None):
    from pyscf import gto
    W, pg, sym = symmetry.analyze(symbols, X, tol, symmetrize)
    mol = gto.M(atom=[(s, tuple(x)) for s, x in zip(symbols, W)], basis="sto-3g", spin=spin, unit="Angstrom")
    inp = {"masses": mol.atom_mass_list(isotope_avg=True).tolist(), "coords_bohr": mol.atom_coords().tolist(),
           "freqs_cm": list(freqs_cm), "e_tot_ha": -100.123456, "spin": spin,
           "schoenflies": schoenflies or pg["schoenflies"], "linear": pg["kind"] == "linear"}
    return inp, mol, pg


def pyscf_thermo(mol, freqs_cm, T, P_pa, e=-100.123456):
    from pyscf.data import nist
    from pyscf.hessian import thermo as pth
    au2cm = (nist.HARTREE2J / (nist.ATOMIC_MASS * nist.BOHR_SI ** 2)) ** .5 / (2 * np.pi) / nist.LIGHT_SPEED_SI * 1e-2
    f_au = np.asarray(freqs_cm, float) / au2cm
    return pth.thermo(types.SimpleNamespace(mol=mol, e_tot=e), f_au, T, P_pa)


def n_modes(natm, linear):
    return 3 * natm - (5 if linear else 6)


@pytest.mark.parametrize("name", list(MOLS))
@pytest.mark.parametrize("T,P", [(298.15, 1.0), (650.0, 3.0)])
def test_against_pyscf(name, T, P):
    (symbols, X), spin = MOLS[name]
    _, pg, _ = symmetry.analyze(symbols, X, 0.1, True)
    nm = n_modes(len(symbols), pg["kind"] == "linear")
    freqs = np.linspace(350.0, 3400.0, nm)
    inp, mol, pg = thermo_input(symbols, X, spin, freqs)
    ref = pyscf_thermo(mol, freqs, T, P * 101325.0)
    assert thermo.symmetry_number(pg["schoenflies"]) == ref["sym_number"][0]   # PySCF agrees here
    r = thermo.compute(inp, T, P)
    kj = thermo.HARTREE_TO_KJMOL
    pairs = [(r["zpe_ha"], ref["ZPE"][0]), (r["u_ha"], ref["E_tot"][0]), (r["h_ha"], ref["H_tot"][0]),
             (r["g_ha"], ref["G_tot"][0]), (r["e0_ha"], ref["E_0K"][0])]
    for a, b in pairs:
        assert abs(a - b) <= 1e-6 * abs(b)
    for key, rk in (("S_tot", "s_tot_jmolk"), ("S_trans", "s_trans_jmolk"), ("S_rot", "s_rot_jmolk"),
                    ("S_vib", "s_vib_jmolk"), ("S_elec", "s_elec_jmolk"), ("Cv_tot", "cv_tot_jmolk"),
                    ("Cp_tot", "cp_tot_jmolk")):
        b = ref[key][0] * kj * 1000
        assert abs(r[rk] - b) <= 1e-6 * max(abs(b), 1e-3), key
    # the corrections are differences of totals: check them on their own scale (kJ/mol)
    assert abs(r["g_corr_kjmol"] - (ref["G_tot"][0] - ref["E0"][0]) * kj) < 1e-6 * max(1.0, abs(r["g_corr_kjmol"]))
    assert abs(r["h_corr_kjmol"] - (ref["H_tot"][0] - ref["E0"][0]) * kj) < 1e-6 * abs(r["h_corr_kjmol"])
    ghz = [v for v in r["rotational_constants_ghz"] if v is not None]
    ref_ghz = [v for v in ref["rot_const"][0] if np.isfinite(v)]
    assert np.allclose(sorted(ghz), sorted(ref_ghz), rtol=1e-9)


def test_noisy_geometry_symmetry_number():
    """1e-4 Å noise: PySCF's tight detection sees a lower group (σ = 1); OrbiTUS keeps C2v (σ = 2)."""
    (symbols, X), spin = MOLS["H2O"]
    Xn = np.asarray(X) + 1e-4 * np.random.default_rng(1).standard_normal((3, 3))
    freqs = [1700.0, 3700.0, 3800.0]
    inp, mol, pg = thermo_input(symbols, Xn, 0, freqs, symmetrize=False)
    assert pg["schoenflies"] == "C2v"
    ref = pyscf_thermo(mol, freqs, 298.15, 101325.0)
    sp = ref["sym_number"][0]
    r = thermo.compute(inp, 298.15, 1.0)
    assert r["symmetry_number"] == 2
    R = thermo.R_EH * thermo.HARTREE_TO_KJMOL * 1000
    # S differs from PySCF's by exactly -R ln(σ / σ_pyscf)
    want = ref["S_tot"][0] * thermo.HARTREE_TO_KJMOL * 1000 - R * math.log(2 / sp)
    assert abs(r["s_tot_jmolk"] - want) < 1e-6 * want
    assert sp == 1        # documents the PySCF problem the own σ avoids


def test_thermodynamic_identities():
    (symbols, X), spin = MOLS["NO2"]
    inp, _, _ = thermo_input(symbols, X, spin, [700.0, 1350.0, 1650.0])
    T, dT, P = 400.0, 0.01, 1.0
    up, dn, mid = (thermo.compute(inp, t, P) for t in (T + dT, T - dT, T))
    kj = thermo.HARTREE_TO_KJMOL
    cv = (up["u_ha"] - dn["u_ha"]) / (2 * dT) * kj * 1000
    assert abs(cv - mid["cv_tot_jmolk"]) < 1e-5 * mid["cv_tot_jmolk"]
    s = -(up["g_ha"] - dn["g_ha"]) / (2 * dT) * kj * 1000
    assert abs(s - mid["s_tot_jmolk"]) < 1e-6 * mid["s_tot_jmolk"]
    assert abs(mid["h_ha"] - mid["u_ha"] - thermo.R_EH * T) < 1e-12
    # pressure: S(P) = S(1 atm) - R ln P
    p10 = thermo.compute(inp, T, 10.0)
    R = thermo.R_EH * kj * 1000
    assert abs(mid["s_tot_jmolk"] - p10["s_tot_jmolk"] - R * math.log(10)) < 1e-9
    assert mid["multiplicity"] == 2 and abs(mid["s_elec_jmolk"] - R * math.log(2)) < 1e-12
    crv = thermo.curve(inp, P, 50, 1000, 20)
    for h, ts, g in zip(crv["h_minus_h0_kjmol"], crv["minus_ts_kjmol"], crv["g_minus_e0_kjmol"]):
        assert abs(h + ts - g) < 1e-9


def test_imaginary_modes_and_atom():
    (symbols, X), spin = MOLS["NH3"]
    inp, _, _ = thermo_input(symbols, X, 0, [-900.0, 1100.0, 1600.0, 1600.0, 3400.0, 3400.0])
    r = thermo.compute(inp, 298.15)
    assert r["n_imaginary"] == 1 and r["n_modes_used"] == 5 and "虚数" in r["warnings"][0]
    inp2 = dict(inp, freqs_cm=[1100.0, 1600.0, 1600.0, 3400.0, 3400.0])
    assert abs(thermo.compute(inp2, 298.15)["g_ha"] - r["g_ha"]) < 1e-15
    # an atom: translation (+ electronic) only, as PySCF's ATOM rotor
    from pyscf import gto
    mol = gto.M(atom="O 0 0 0", basis="sto-3g", spin=2)
    inp = {"masses": mol.atom_mass_list(isotope_avg=True).tolist(), "coords_bohr": [[0, 0, 0]], "freqs_cm": [],
           "e_tot_ha": -74.0, "spin": 2, "schoenflies": "Kh", "linear": False}
    r = thermo.compute(inp, 298.15)
    ref = pyscf_thermo(mol, [], 298.15, 101325.0, e=-74.0)
    assert r["rotor"] == "atom" and r["u_rot_kjmol"] == 0 and r["s_rot_jmolk"] == 0 and r["zpe_ha"] == 0
    assert abs(r["g_ha"] - ref["G_tot"][0]) < 1e-9
    assert abs(r["s_tot_jmolk"] - ref["S_tot"][0] * thermo.HARTREE_TO_KJMOL * 1000) < 1e-6
    with pytest.raises(thermo.ThermoError):
        thermo.compute(inp, 0.0)
    with pytest.raises(thermo.ThermoError):
        thermo.compute(inp, 300.0, -1.0)


def test_http_thermo(server):
    st, r = server.post("/api/structure", {"example": "H2O"})
    assert st == 200
    st, r = server.get("/api/thermo")
    assert st == 404 and r["error"]["code"] == "no_result"
    hf = {"theory": "hf", "basis": "sto-3g"}
    j = server.run_job("vibration", hf)
    assert j["status"] == "done"
    vib = j["result"]["vibration"]
    st, r = server.get("/api/thermo?T=298.15&P=1")
    assert st == 200 and r["source"] == "vibration" and r["symmetry_number"] == 2
    assert abs(r["g_ha"] - vib["thermo"]["g_ha"]) < 1e-12
    assert abs(r["zpe_kjmol"] - vib["zpe_kjmol"]) < 1e-3          # vib ZPE uses the app's eV constants
    st, r2 = server.get("/api/thermo?T=500&P=2")
    assert st == 200 and r2["temperature_k"] == 500 and r2["pressure_atm"] == 2
    st, c = server.get("/api/thermo/curve?P=2&Tmin=100&Tmax=500&n=5")
    assert st == 200 and c["temperature_k"][-1] == 500
    assert abs(c["g_minus_e0_kjmol"][-1] - r2["g_minus_e0_kjmol"]) < 1e-9
    st, r = server.get("/api/thermo?T=abc")
    assert st == 400 and r["error"]["code"] == "bad_options"
    st, r = server.get("/api/thermo?T=9000")
    assert st == 400 and r["error"]["code"] == "bad_options"
    st, r = server.post("/api/export", {"what": "thermo_csv", "T": 350, "P": 1})
    assert st == 200
    with open(r["path"], encoding="utf-8") as f:
        text = f.read()
    assert text.startswith("quantity,value,unit\ntemperature,350.0") and "G(T)-E0" in text
    # an atom: thermochemistry from the SCF result (translation + electronic)
    server.post("/api/structure", {"example": "Ne"})
    st, r = server.get("/api/thermo")
    assert st == 404
    assert server.run_job("scf", hf)["status"] == "done"
    st, r = server.get("/api/thermo")
    assert st == 200 and r["source"] == "scf" and r["rotor"] == "atom" and r["n_modes_used"] == 0
