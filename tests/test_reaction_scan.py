"""Stage SC: scans of one internal coordinate (rigid and relaxed), engine and HTTP."""

import numpy as np
import pytest

from orbitus.engine import calc, geomove, reaction
from conftest import settings

HA_KJ = 2625.499639479


def ethane(phi=60.0):
    X = [[0, 0, -0.765], [0, 0, 0.765]]
    S = ["C", "C"]
    for k in range(3):
        a = np.radians(120 * k)
        X.append([1.02 * np.cos(a), 1.02 * np.sin(a), -1.13]); S.append("H")
    for k in range(3):
        a = np.radians(120 * k + phi)
        X.append([1.02 * np.cos(a), 1.02 * np.sin(a), 1.13]); S.append("H")
    return S, np.array(X, float)


WATER = (["O", "H", "H"], np.array([[0.0, 0.0, 0.1173], [0.0, 0.7572, -0.4692], [0.0, -0.7572, -0.4692]]))
DIH = {"type": "dihedral", "atoms": [2, 0, 1, 5]}


def _pyscf_energy(symbols, X):
    """Independent single point: PySCF directly (no app code)."""
    from pyscf import gto, scf
    mol = gto.M(atom=[(s, tuple(x)) for s, x in zip(symbols, X)], basis="sto-3g", unit="Angstrom", verbose=0)
    mf = scf.RHF(mol)
    mf.verbose = 0
    return mf.kernel()


@pytest.fixture(scope="module")
def ethane_scans():
    S, X = ethane(60.0)
    st = settings()
    vals = [0.0, 30.0, 60.0, 90.0, 120.0]
    rigid = reaction.scan_coordinate(S, X, st, DIH, vals, "rigid")
    relaxed = reaction.scan_coordinate(S, X, st, DIH, [0.0, 30.0, 60.0], "relaxed", 60)
    return S, X, rigid, relaxed


def test_rigid_points_are_single_points(ethane_scans):
    S, X, rigid, _ = ethane_scans
    for p in rigid["points"]:
        Y = np.array(p["coords"])
        assert p["converged"]
        assert geomove.measure(Y, "dihedral", DIH["atoms"]) == pytest.approx(p["q"], abs=1e-6)
        # only the C2 methyl moved; C1 side exactly where it was
        assert np.allclose(Y[[0, 2, 3, 4]], X[[0, 2, 3, 4]], atol=1e-6)
    for k in (0, 2):
        p = rigid["points"][k]
        assert p["e_tot_ha"] == pytest.approx(_pyscf_energy(S, np.array(p["coords"])), abs=1e-8)


def test_rigid_torsion_threefold_and_barrier(ethane_scans):
    _, _, rigid, _ = ethane_scans
    e = {p["q"]: p["e_tot_ha"] for p in rigid["points"]}
    # exact 3-fold symmetry of the rigid rotor: E(0) = E(120), E(30) = E(90)
    assert e[0.0] == pytest.approx(e[120.0], abs=1e-8)
    assert e[30.0] == pytest.approx(e[90.0], abs=1e-8)
    assert rigid["minimum"]["q"] == 60.0 and rigid["maximum"]["q"] in (0.0, 120.0)
    b = rigid["barrier"]
    top = max(e[0.0], e[120.0])
    assert b["kjmol"] == pytest.approx((top - e[60.0]) * HA_KJ, rel=1e-12)
    assert b["ev"] == pytest.approx((top - e[60.0]) * calc.HARTREE_TO_EV, rel=1e-12)
    assert 5.0 < b["kjmol"] < 30.0
    assert rigid["coordinate"]["label"] == "H3–C1–C2–H6" and rigid["mode"] == "rigid"
    assert rigid["q_current"] == pytest.approx(60.0, abs=1e-9)


def test_relaxed_torsion_lower_than_rigid(ethane_scans):
    _, _, rigid, relaxed = ethane_scans
    assert relaxed["mode"] == "relaxed" and all(p["converged"] for p in relaxed["points"])
    r = {p["q"]: p["e_tot_ha"] for p in rigid["points"]}
    for p in relaxed["points"]:
        # the constraint holds and relaxing never raises the energy
        assert p["q_measured"] == pytest.approx(p["q"], abs=0.05)
        assert p["e_tot_ha"] <= r[p["q"]] + 1e-7
        assert p["n_grad"] >= 1
    e = {p["q"]: p["e_tot_ha"] for p in relaxed["points"]}
    barrier_relaxed = (e[0.0] - e[60.0]) * HA_KJ
    barrier_rigid = (r[0.0] - r[60.0]) * HA_KJ
    assert 0 < barrier_relaxed < barrier_rigid
    assert relaxed["barrier"]["kjmol"] == pytest.approx(barrier_relaxed, rel=1e-9)


def test_water_angle_rigid():
    S, X = WATER
    sc = reaction.scan_coordinate(S, X, settings(), {"type": "angle", "atoms": [1, 0, 2]}, [90.0, 120.0, 180.0])
    for p in sc["points"]:
        Y = np.array(p["coords"])
        assert geomove.measure(Y, "angle", [1, 0, 2]) == pytest.approx(p["q"], abs=1e-6)
        assert p["e_tot_ha"] == pytest.approx(_pyscf_energy(S, Y), abs=1e-8)
    # linear water is higher than bent
    assert sc["points"][-1]["e_tot_ha"] > sc["points"][0]["e_tot_ha"]
    assert sc["minimum"]["q"] in (90.0, 120.0) and sc["maximum"]["q"] == 180.0
    assert sc["barrier"]["max_inside"] is False


def test_non_converging_point_does_not_stop_the_scan():
    S, X = WATER
    events = []
    sc = reaction.scan_coordinate(S, X, settings(), {"type": "angle", "atoms": [1, 0, 2]}, [95.0, 130.0], "relaxed",
                                  max_steps=1, emit=lambda t, **k: events.append(t))
    assert len(sc["points"]) == 2
    assert all(p["converged"] is False and p.get("note") for p in sc["points"])
    assert events.count("scan_point") == 2
    assert sc["minimum"] is None and sc["barrier"] is None


def test_diatomic_extras_keep_old_fields():
    S = ["H", "H"]
    X = np.array([[0, 0, -0.37], [0, 0, 0.37]])
    sc = calc.scan(S, X, settings(), 0.6, 0.9, 4)
    before = {k: v for k, v in sc.items()}
    old_points = [dict(p) for p in sc["points"]]
    reaction.diatomic_extras(sc, S, X)
    for k in before:
        if k != "points":
            assert sc[k] == before[k]
    for p, q in zip(sc["points"], old_points):
        assert {k: p[k] for k in q} == q
        assert p["q"] == p["r"] and np.linalg.norm(np.subtract(*p["coords"])) == pytest.approx(p["r"], abs=1e-6)
    assert sc["coordinate"]["type"] == "bond" and sc["mode"] == "rigid"


# ------------------------------------------------------------------ HTTP

def _load_text(server, symbols, X, name):
    lines = [str(len(symbols)), name] + [f"{s} {x:.8f} {y:.8f} {z:.8f}" for s, (x, y, z) in zip(symbols, X)]
    st, r = server.post("/api/structure", {"text": "\n".join(lines) + "\n", "filename": f"{name}.xyz"})
    assert st == 200, r
    return r


@pytest.mark.slow
def test_http_scan_options_and_job(server):
    S, X = ethane(60.0)
    s = _load_text(server, S, X, "ethane")
    good = {"coordinate": {"type": "dihedral", "atoms": [2, 0, 1, 5]}, "start": 0, "stop": 120, "n_points": 3}
    for bad, code in [({"coordinate": {"type": "dihedral", "atoms": [2, 0, 1]}}, "bad_coordinate"),
                      ({"coordinate": {"type": "twist", "atoms": [0, 1]}}, "bad_coordinate"),
                      ({"start": "x"}, "bad_options"), ({"n_points": 2}, "bad_options"),
                      ({"stop": 0}, "bad_options"), ({"start": -400}, "bad_options"),
                      ({"mode": "fast"}, "bad_options"),
                      ({"coordinate": {"type": "bond", "atoms": [2, 3]}, "start": 1.0, "stop": 2.0}, "not_bonded")]:
        st, r = server.post("/api/jobs", {"kind": "scan", "settings": {}, "options": dict(good, **bad)})
        assert st == 400 and r["error"]["code"] == code, (bad, r)
        assert r["error"]["message"].endswith("．")
    st, r = server.post("/api/jobs", {"kind": "scan", "settings": {"theory": "mp2"},
                                      "options": dict(good, mode="relaxed")})
    assert st == 400 and r["error"]["code"] == "posthf_relaxed"
    job = server.run_job("scan", {}, good)
    assert job["status"] == "done", job
    sc = job["result"]
    assert sc["coordinate"]["atoms"] == [2, 0, 1, 5] and [p["q"] for p in sc["points"]] == [0, 60, 120]
    pts = [e for e in job["all_events"] if e["type"] == "scan_point"]
    assert len(pts) == 3 and len(pts[0]["coords"]) == 8
    # the working structure is untouched
    st, state = server.get("/api/state")
    assert state["structure"]["revision"] == s["revision"]
    # extended CSV and multi-frame XYZ
    st, r = server.post("/api/export", {"what": "scan_csv"})
    with open(r["path"], encoding="utf-8") as f:
        lines = f.read().strip().split("\n")
    assert lines[0].startswith("series,label,coordinate,type,mode,q,unit") and len(lines) == 4
    assert ",H3–C1–C2–H6,dihedral,rigid,60.000000," in lines[2] and lines[2].split(",")[-2] == "0.0000"
    st, r = server.post("/api/export", {"what": "scan_xyz", "id": sc["id"]})
    assert st == 200
    with open(r["path"], encoding="utf-8") as f:
        assert f.read().count("\n8\n") + 1 == 3
    # estimate of a relaxed scan only when asked for
    st, e = server.post("/api/estimate", {"settings": {}, "scan": {"n_points": 5, "mode": "relaxed"}})
    assert e["ok"] and e["seconds"]["scan_relaxed"] > e["seconds"]["scan"]
    st, e = server.post("/api/estimate", {"settings": {}})
    assert "scan_relaxed" not in e["cost"] and "tsearch" not in e["cost"]
    st, e = server.post("/api/estimate", {"settings": {}, "reaction": True})
    assert {"tsearch", "irc", "scan_relaxed"} <= set(e["cost"])


@pytest.mark.slow
def test_http_relaxed_scan_and_geometry_use(server):
    S, X = WATER
    _load_text(server, S, X, "water")
    job = server.run_job("scf", {})
    assert job["status"] == "done"
    job = server.run_job("scan", {}, {"coordinate": {"type": "angle", "atoms": [1, 0, 2]}, "start": 100,
                                      "stop": 140, "n_points": 3, "mode": "relaxed"})
    assert job["status"] == "done", job
    sc = job["result"]
    assert sc["mode"] == "relaxed" and all(p["converged"] for p in sc["points"])
    assert all(abs(p["q_measured"] - p["q"]) < 0.05 for p in sc["points"])
    # a diatomic-style request on a triatomic is still refused as before
    st, r = server.post("/api/jobs", {"kind": "scan", "settings": {}, "options": {}})
    assert st == 400 and r["error"]["code"] == "needs_diatomic"
    # use the 140-degree point: no symmetrisation, scf cleared, scans kept
    st, state = server.get("/api/state")
    rev = state["structure"]["revision"]
    assert state["results"]["scf"] is not None
    p = sc["points"][2]
    bad = [[0, 0, 0]]
    st, r = server.post("/api/geometry/use", {"coords": bad})
    assert st == 400 and r["error"]["code"] == "bad_coords"
    st, r = server.post("/api/geometry/use", {"coords": p["coords"], "label": "scan point 3"})
    assert st == 200, r
    s2 = r["structure"]
    assert s2["revision"] > rev and r["results"]["scf"] is None and len(r["results"]["scans"]) == 1
    assert s2["geometry_source"] == "scan point 3" and s2["point_group"]["symmetrized"] is False
    W = np.array([[a["x"], a["y"], a["z"]] for a in s2["atoms"]])
    P = np.array(p["coords"])
    dW = np.linalg.norm(W[:, None] - W[None], axis=2)
    dP = np.linalg.norm(P[:, None] - P[None], axis=2)
    assert np.allclose(dW, dP, atol=2e-6)          # only moved rigidly (frame), not symmetrised
    # the rigid move is reported, and the kept scan frames moved with it (one frame on screen)
    Q, t = np.array(r["frame"]["rotation"]), np.array(r["frame"]["translation"])
    assert np.allclose(Q @ Q.T, np.eye(3), atol=1e-9) and np.allclose(P @ Q.T + t, W, atol=2e-6)
    assert np.allclose(np.array(r["results"]["scans"][0]["points"][2]["coords"]), W, atol=2e-6)
    assert geomove.measure(W, "angle", [1, 0, 2]) == pytest.approx(140.0, abs=0.05)
    # a slightly asymmetric water stays C_s without symmetrisation, becomes C2v with it
    Y = P.copy()
    Y[1] = Y[0] + (Y[1] - Y[0]) * 1.02
    st, r = server.post("/api/geometry/use", {"coords": Y.tolist()})
    assert r["structure"]["point_group"]["schoenflies"] == "Cs"
    st, r = server.post("/api/geometry/use", {"coords": Y.tolist(), "symmetrize": True})
    assert r["structure"]["point_group"]["schoenflies"] == "C2v" and r["structure"]["point_group"]["symmetrized"]
