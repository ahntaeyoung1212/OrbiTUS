"""Stage SB part 2: the solvent setting (IEF-PCM through PySCF's mf.PCM()).

Single points (RHF, RKS, UHF), optimisation, vibrations, TDA / TDDFT and MP2 / CCSD with a
solvent; the setting, the HTTP route and the ScfResult field.  HF/STO-3G keeps it fast."""

import numpy as np
import pytest

from conftest import prepare, settings
from orbitus import features
from orbitus.engine import calc, environment, excited, options

features.load_all()

H2O = (["O", "H", "H"], [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]])
OH = (["O", "H"], [[0, 0, 0], [0, 0, 0.97]])
H2CO = (["C", "O", "H", "H"], [[0, 0, -0.53], [0, 0, 0.67], [0, 0.94, -1.12], [0, -0.94, -1.12]])


def sol(**kw):
    return options.normalize_settings(dict(settings(**kw), solvent=kw.pop("solvent", "water")))


def direct_pcm_energy(symbols, W, st, solvent="water"):
    """mf.PCM() of PySCF used directly (IEF-PCM, the solvent named as in PySCF's table)."""
    mol = calc.build_mol(symbols, W, st)
    gas = dict(st, solvent="none")
    mf = calc.make_mf(mol, gas).PCM()
    mf.with_solvent.method = "IEF-PCM"
    mf.with_solvent.solvent = environment.solvent_info(solvent)["db_name"]
    mf.conv_tol = 1e-10
    mf.kernel()
    return mf


def test_setting_and_table():
    assert options.normalize_settings(settings())["solvent"] == "none"
    assert options.normalize_settings(dict(settings(), solvent="Water"))["solvent"] == "water"
    with pytest.raises(options.SettingsError):
        options.normalize_settings(dict(settings(), solvent="ocean"))
    w = environment.solvent_info("water")
    assert abs(w["eps"] - 78.3553) < 1e-4 and abs(w["eps_optical"] - 1.3328 ** 2) < 1e-4
    assert w["short"] == "水中" and w["model"] == "IEF-PCM"
    keys = [s["key"] for s in environment.solvent_list()]
    assert len(keys) >= 16 and len(set(keys)) == len(keys)
    for s in environment.solvent_list():
        if s["key"] == "none":
            assert s["eps"] == 1.0
            continue
        assert s["eps"] > 1.5 and 1.2 < s["n"] < 1.6


@pytest.mark.parametrize("kw", [dict(theory="hf"), dict(theory="dft", xc="b3lyp"), dict(theory="hf", spin=1)])
def test_single_point_rhf_rks_uhf(kw):
    mol = OH if kw.get("spin") else H2O
    s, W, pg, sym = prepare(mol)
    st = sol(basis="sto-3g", **kw)
    res, arrays, mf, _ = calc.single_point(s, W, st, sym)
    gas = calc.single_point(s, W, dict(st, solvent="none"), sym)[0]
    sv = res["solvent"]
    assert sv["key"] == "water" and sv["model"] == "IEF-PCM" and abs(sv["eps"] - 78.3553) < 1e-4
    assert sv["e_solvent_ha"] < 0 and abs(sv["e_solvent_ev"] - sv["e_solvent_ha"] * 27.211386245988) < 1e-9
    assert res["e_tot_ha"] < gas["e_tot_ha"] and gas.get("solvent") is None
    ref = direct_pcm_energy(s, W, st)
    assert abs(res["e_tot_ha"] - ref.e_tot) < 1e-7


def test_optimisation_in_water():
    s, W, pg, sym = prepare(H2O)
    st = sol(theory="hf", basis="sto-3g")
    r = calc.optimize(s, W, st, sym, 0.1, True, 50)
    assert r["converged"]
    X = np.asarray(r["final_coords"])
    oh = np.linalg.norm(X[1] - X[0])
    assert 0.95 < oh < 1.02          # HF/STO-3G gas phase: 0.989 Å; water changes it by < 0.01 Å
    e_end = calc.single_point(s, X, st, sym)[0]["e_tot_ha"]
    e_start = calc.single_point(s, W, st, sym)[0]["e_tot_ha"]
    assert e_end < e_start


def test_vibration_in_water():
    s, W, pg, sym = prepare(H2O)
    st = sol(theory="hf", basis="sto-3g")
    scf, arrays, vib = calc.vibration(s, W, st, sym)
    f = [m["freq_cm"] if "freq_cm" in m else m["frequency_cm"] for m in vib["modes"]]
    assert len(f) == 3 and min(f) > 1000 and scf["solvent"]["key"] == "water"


@pytest.mark.parametrize("tda", [True, False])
def test_td_in_water_nonequilibrium(tda):
    s, W, pg, sym = prepare(H2CO)
    st = sol(theory="hf", basis="sto-3g")
    res, store, scf, arr = excited.run(s, W, st, sym, 3, False, tda)
    assert res["solvent"]["key"] == "water" and res["equilibrium_solvation"] is False
    mf = direct_pcm_energy(s, W, st)
    td = mf.TDA() if tda else mf.TDHF()
    assert td.with_solvent.equilibrium_solvation is False
    td.nstates = 3
    td.conv_tol = 1e-8
    td.kernel()
    assert np.allclose([x["energy_ha"] for x in res["states"]], td.e[:3], atol=2e-6)
    gas, *_ = excited.run(s, W, dict(st, solvent="none"), sym, 3, False, tda)
    assert abs(gas["states"][0]["energy_ev"] - res["states"][0]["energy_ev"]) > 1e-3   # n→π* shifts


@pytest.mark.parametrize("kw", [dict(theory="mp2"), dict(theory="ccsd"), dict(theory="mp2", spin=1)])
def test_correlated_in_water(kw):
    mol = OH if kw.get("spin") else H2O
    s, W, pg, sym = prepare(mol)
    st = sol(basis="sto-3g", **kw)
    res, *_ = calc.single_point(s, W, st, sym)
    gas, *_ = calc.single_point(s, W, dict(st, solvent="none"), sym)
    assert res["solvent"]["key"] == "water"
    key = "e_corr_ha" if "e_corr_ha" in res else None
    assert res["e_tot_ha"] < gas["e_tot_ha"]
    if key:
        assert res[key] < 0


def test_http_solvent(server):
    st, r = server.get("/api/environment/solvents")
    assert st == 200 and r["model"] == "IEF-PCM" and any(x["key"] == "water" for x in r["solvents"])
    st, r = server.post("/api/structure", {"example": "H2O"})
    assert st == 200
    st, r = server.post("/api/jobs", {"kind": "scf", "settings": {"theory": "hf", "basis": "sto-3g", "solvent": "lava"}})
    assert st == 400
    j = server.run_job("scf", {"theory": "hf", "basis": "sto-3g", "solvent": "water"})
    assert j["status"] == "done", j
    sv = j["result"]["solvent"]
    assert sv["key"] == "water" and sv["e_solvent_ev"] < 0
    j = server.run_job("scf", {"theory": "hf", "basis": "sto-3g"})
    assert j["result"].get("solvent") is None
