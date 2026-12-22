"""Stage SC: transition-state search (verdict from frequencies) and IRC, engine and HTTP (HF/STO-3G)."""

import os

import numpy as np
import pytest

from orbitus.engine import reaction
from conftest import settings

HA_KJ = 2625.499639479

HCN_GUESS = (["C", "N", "H"], np.array([[0, 0, 0], [0, 0, 1.18], [1.05, 0, 0.45]], float))
HCN_MIN = (["C", "N", "H"], np.array([[0, 0, 0], [0, 0, 1.153], [0, 0, -1.07]], float))
HNC_MIN = (["C", "N", "H"], np.array([[0, 0, 0], [0, 0, 1.17], [0, 0, 2.17]], float))


def _optimised_energy(symbols, X):
    """Independent reference: PySCF + geomeTRIC directly (no app code)."""
    from pyscf import gto, scf
    from pyscf.geomopt import geometric_solver
    mol = gto.M(atom=[(s, tuple(x)) for s, x in zip(symbols, X)], basis="sto-3g", unit="Angstrom", verbose=0)
    mf = scf.RHF(mol)
    mf.verbose = 0
    cwd = os.getcwd()
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            m2 = geometric_solver.optimize(mf, maxsteps=100, convergence_energy=1e-8, convergence_grms=1e-5,
                                           convergence_gmax=2e-5, convergence_drms=1e-4, convergence_dmax=2e-4)
        finally:
            os.chdir(cwd)
            import logging
            logging.getLogger().handlers[:] = []
    mf2 = scf.RHF(m2)
    mf2.verbose = 0
    return mf2.kernel()


def _gradient_max(symbols, X):
    from pyscf import gto, scf
    mol = gto.M(atom=[(s, tuple(x)) for s, x in zip(symbols, X)], basis="sto-3g", unit="Angstrom", verbose=0)
    mf = scf.RHF(mol)
    mf.verbose = 0
    mf.kernel()
    return float(np.abs(mf.nuc_grad_method().kernel()).max())


def test_verdict_rules():
    assert reaction.ts_verdict([-1200, 500, 800])[0] == "ts"
    assert reaction.ts_verdict([-5, 500, 800])[0] == "minimum"          # noise below 20 cm-1
    assert reaction.ts_verdict([-300, -200, 800])[0] == "higher_order"
    assert reaction.ts_verdict([100, 500])[0] == "minimum"


def test_ts_from_minimum_is_not_ts():
    S, X = HCN_MIN
    out = reaction.ts_search(S, X, settings(), 0.1, 50)
    ts = out["ts"]
    assert ts["guess"]["n_negative"] == 0 and ts["guess"]["warning"].startswith("初期構造のヘッセ行列に負の固有値がありません")
    assert ts["verdict"] == "minimum" and ts["n_imag"] == 0
    assert "極小に落ちました" in ts["message"]


def test_nh3_planar_guess():
    a = np.radians([0, 120, 240])
    S = ["N", "H", "H", "H"]
    X = np.array([[0, 0, 0.05]] + [[1.0 * np.cos(t), 1.0 * np.sin(t), 0] for t in a])
    out = reaction.ts_search(S, X, settings(), 0.1, 50)
    ts = out["ts"]
    assert ts["verdict"] == "ts" and ts["n_imag"] == 1, ts["message"]
    W = out["final"]["coords"]
    # planar: N in the plane of the three H atoms
    n = np.cross(W[2] - W[1], W[3] - W[1])
    assert abs(np.dot(W[0] - W[1], n / np.linalg.norm(n))) < 0.01
    assert out["final"]["point_group"]["schoenflies"] == "D3h"
    assert out["vibration"]["modes"][0]["freq_cm"] < -IMAG_MIN


IMAG_MIN = 20.0


# ------------------------------------------------------------------ HTTP: TS -> IRC

def _load_text(server, symbols, X, name):
    lines = [str(len(symbols)), name] + [f"{s} {x:.8f} {y:.8f} {z:.8f}" for s, (x, y, z) in zip(symbols, X)]
    st, r = server.post("/api/structure", {"text": "\n".join(lines) + "\n", "filename": f"{name}.xyz"})
    assert st == 200, r
    return r


@pytest.fixture(scope="module")
def hcn_path(server):
    S, X = HCN_GUESS
    _load_text(server, S, X, "HCN_TS_guess")
    st, r = server.post("/api/jobs", {"kind": "irc", "settings": {}, "options": {}})
    assert st == 400 and r["error"]["code"] == "needs_ts"
    st, r = server.post("/api/jobs", {"kind": "tsearch", "settings": {"theory": "ccsd"}, "options": {}})
    assert st == 400 and r["error"]["code"] == "posthf_hessian"
    st, r = server.post("/api/jobs", {"kind": "tsearch", "settings": {"method": "rohf"}, "options": {}})
    assert st == 400 and r["error"]["code"] in ("rohf_hessian", "bad_spin")
    job = server.run_job("tsearch", {}, timeout=900)
    assert job["status"] == "done", job
    st, state1 = server.get("/api/state")
    st, r = server.post("/api/jobs", {"kind": "irc", "settings": {"basis": "6-31g"}, "options": {}})
    assert st == 400 and r["error"]["code"] == "settings_changed"
    job2 = server.run_job("irc", {}, timeout=900)
    assert job2["status"] == "done", job2
    st, state2 = server.get("/api/state")
    return job, state1, job2, state2


@pytest.mark.slow
def test_http_ts_result_and_session(hcn_path):
    job, state, _, _ = hcn_path
    res = job["result"]
    ts = res["ts"]
    assert ts["verdict"] == "ts" and ts["n_imag"] == 1 and ts["converged"]
    assert ts["imag_cm"] == pytest.approx(-1249, abs=40)
    assert ts["message"].startswith("遷移状態です")
    assert len([e for e in job["all_events"] if e["type"] == "geom_step"]) == ts["n_gradients"] >= 3
    # the TS is the working geometry, not symmetrised; scf and vibration describe it
    s = state["structure"]
    assert s["point_group"]["symmetrized"] is False and s["point_group"]["schoenflies"] == "Cs"
    assert state["results"]["ts"]["revision"] == s["revision"]
    assert state["results"]["scf"]["revision"] == s["revision"]
    vib = state["results"]["vibration"]
    assert vib["revision"] == s["revision"] and vib["modes"][0]["freq_cm"] == pytest.approx(ts["imag_cm"])
    assert vib["modes"][0]["imaginary"] and vib["has_imaginary"]
    # independent: the gradient vanishes at the TS
    S = [a["el"] for a in s["atoms"]]
    W = np.array([[a["x"], a["y"], a["z"]] for a in s["atoms"]])
    assert _gradient_max(S, W) < 1e-3
    assert state["results"]["scf"]["e_tot_ha"] == pytest.approx(ts["e_tot_ha"], abs=1e-12)


@pytest.mark.slow
def test_http_irc_path(hcn_path, server):
    _, state1, job2, state2 = hcn_path
    irc = job2["result"]
    pts = irc["points"]
    k = irc["ts_index"]
    E = np.array([p["e_ha"] for p in pts])
    s = np.array([p["s"] for p in pts])
    assert 0 < k < len(pts) - 1 and s[k] == 0.0
    assert np.all(np.diff(s) >= -1e-9) and s[0] < -1.0 and s[-1] > 1.0
    assert E[k] == pytest.approx(state1["results"]["ts"]["e_tot_ha"], abs=1e-7)
    # energies fall away from the TS (0.5 kJ/mol tolerance for the small wiggles at the ends)
    tol = 0.5 / HA_KJ
    assert np.all(np.diff(E[k:]) <= tol) and np.all(np.diff(E[:k + 1]) >= -tol)
    # the TS frame is the working geometry
    W = np.array([[a["x"], a["y"], a["z"]] for a in state1["structure"]["atoms"]])
    assert np.allclose(np.array(pts[k]["coords"]), W, atol=1e-6)
    # barriers and the two ends: HCN and HNC (which is A depends on the phase of the mode)
    b = sorted([irc["barrier_forward_kjmol"], irc["barrier_reverse_kjmol"]])
    assert b[0] == pytest.approx(209.0, abs=3) and b[1] == pytest.approx(289.7, abs=3)
    eA, eB = irc["ends"][0]["e_ha"], irc["ends"][1]["e_ha"]
    assert irc["reaction_kjmol"] == pytest.approx((eB - eA) * HA_KJ, rel=1e-9)
    assert irc["barrier_forward_kjmol"] == pytest.approx((E[k] - eA) * HA_KJ, rel=1e-9)
    e_hcn = _optimised_energy(*HCN_MIN)
    e_hnc = _optimised_energy(*HNC_MIN)
    lo, hi = sorted([eA, eB])
    assert lo == pytest.approx(e_hcn, abs=1e-5) and hi == pytest.approx(e_hnc, abs=1e-5)
    hcn_end = irc["ends"][0] if eA < eB else irc["ends"][1]
    assert hcn_end["bonds_only_here"] == ["C1–H3"]
    assert {t["label"] for t in irc["tracked"]} == {"C1–H3", "N2–H3", "C1–N2"}
    # the forward end (B) lies on the positive side of the imaginary mode
    d = np.array(state1["results"]["vibration"]["modes"][0]["displacements"])
    assert np.sum((np.array(pts[k + 1]["coords"]) - W) * d) > 0
    # the IRC is kept, the geometry is unchanged
    assert state2["results"]["irc"]["revision"] == state1["structure"]["revision"] == state2["structure"]["revision"]
    # exports
    st, r = server.post("/api/export", {"what": "irc_csv"})
    with open(r["path"], encoding="utf-8") as f:
        lines = f.read().strip().split("\n")
    assert lines[0].startswith("index,s_amu05_bohr,E_Ha") and len(lines) == len(pts) + 1
    assert ",TS" in lines[k + 1]
    st, r = server.post("/api/export", {"what": "irc_xyz"})
    with open(r["path"], encoding="utf-8") as f:
        assert f.read().count("IRC frame") == len(pts)
    # use end A: new geometry, scf / vibration / ts cleared, IRC and scans kept
    st, x = server.post("/api/jobs", {"kind": "irc", "settings": {}, "options": {"step": 0.5}})
    assert st == 400 and x["error"]["code"] == "bad_options"
    st, r = server.post("/api/geometry/use", {"coords": pts[0]["coords"], "label": "IRC end A"})
    assert st == 200
    res = r["results"]
    # one frame on screen: the kept IRC frames moved with the working geometry (no jump)
    WA = np.array([[a["x"], a["y"], a["z"]] for a in r["structure"]["atoms"]])
    assert np.allclose(np.array(res["irc"]["points"][0]["coords"]), WA, atol=1e-6)
    Q, t = np.array(r["frame"]["rotation"]), np.array(r["frame"]["translation"])
    assert np.allclose(np.array(pts[0]["coords"]) @ Q.T + t, WA, atol=1e-6) and r["frame"]["residual"] < 1e-6
    assert res["scf"] is None and res["vibration"] is None and res["ts"] is None and res["irc"] is not None
    st, x = server.post("/api/jobs", {"kind": "irc", "settings": {}, "options": {}})
    assert st == 400 and x["error"]["code"] == "needs_ts"
    # back to the TS: geometry, scf, vibration and ts restored (IRC possible again)
    st, r = server.post("/api/geometry/use", {"restore": "irc_ts"})
    assert st == 200, r
    res = r["results"]
    rev = r["structure"]["revision"]
    assert res["ts"]["revision"] == rev and res["vibration"]["revision"] == rev and res["scf"]["revision"] == rev
    W2 = np.array([[a["x"], a["y"], a["z"]] for a in r["structure"]["atoms"]])
    assert np.allclose(W2, W, atol=1e-9)
    st, o = server.get("/api/orbital?channel=restricted&index=7&points=30", text=True)
    assert st == 200      # the stored SCF arrays came back too
