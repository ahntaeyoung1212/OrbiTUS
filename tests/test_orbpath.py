"""Walsh diagrams and orbital correlation diagrams (stage SE): engine/orbpath.py, engine/sympath.py,
features/orbdiagram.py.

Independent checks: total energies against a fresh single point at the same geometry; labels
against an SCF run directly in the working frame (the route of the app's ① SCF); correlations
against CrystOD's correlation tables; degeneracies of the end groups (exact group property);
geometry moves against measured internal coordinates.
"""

import math
import os

import numpy as np
import pytest

from conftest import settings
from orbitus import features
from orbitus.engine import calc, orbpath, symmetry, sympath

features.load_all()   # solvent (SB) and dispersion (SBd) settings and their MF_HOOKS

STO = settings(theory="hf", basis="sto-3g")
H2O = (["O", "H", "H"], np.array([[0, 0, -0.0656], [0, 0.7590, 0.5206], [0, -0.7590, 0.5206]]))


def _walsh(symbols, X, opts, st=STO, n_virtual=4):
    spec = orbpath.prepare_path(symbols, X, opts)
    return orbpath.run(symbols, X, st, spec, n_virtual=n_virtual)


def _by_start(res):
    return {}.__class__((l["label_start"], l) for l in res["lines"])


def _corr(res):
    """[(start label, path irrep, end label)] of every line."""
    return [(l["label_start"], l["irrep_path"], l["label_end"]) for l in res["lines"]]


def _no_same_irrep_crossing(res, tol_ev=1e-3):
    lines = res["lines"]
    for a in range(len(lines)):
        for b in range(a + 1, len(lines)):
            la, lb = lines[a], lines[b]
            if la["channel"] != lb["channel"] or la["irrep_path"] != lb["irrep_path"] or not la["irrep_path"]:
                continue
            d = np.array(la["energies_ev"]) - np.array(lb["energies_ev"])
            d = d[np.abs(d) > tol_ev]
            if len(d) and (d.max() > 0) and (d.min() < 0):
                return False
    return True


@pytest.fixture(scope="module")
def h2o_walsh():
    return _walsh(*H2O, {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 90, "end": 180,
                         "n_points": 19})


def test_h2o_walsh_correlations(h2o_walsh):
    res, arrays = h2o_walsh
    assert (res["start_group"], res["path_group"], res["end_group"]) == ("C2v", "C2v", "Dinfh")
    occ = [(a, p, b) for a, p, b in _corr(res)]
    assert ("2a1", "a1", "2σg") in occ and ("1b2", "b2", "1σu") in occ
    assert ("3a1", "a1", "1πu") in occ and ("1b1", "b1", "1πu") in occ
    assert ("4a1", "a1", "3σg") in occ and ("2b2", "b2", "2σu") in occ
    assert all(l["path_consistent"] for l in res["lines"])
    # every interior point: the line keeps its C2v irrep
    for l in res["lines"]:
        assert {sympath.strip_number(x) for x in l["labels"][1:-1]} == {l["irrep_path"]}
    assert min(res["min_overlap2"]) > 0.8 and res["inserted"] == 0
    assert _no_same_irrep_crossing(res)
    # exact group property at 180°: the two lines ending in 1πu are degenerate
    pi = [l for l in res["lines"] if l["label_end"] == "1πu"]
    assert len(pi) == 2 and abs(pi[0]["energies_ev"][-1] - pi[1]["energies_ev"][-1]) < 1e-6
    # correlation table from the lines: πu -> a1 + b1, σu -> b2
    rows = {r["irrep"]: r["path"] for r in res["correlation"][0]["rows"]}
    assert rows["πu"] == {"a1": 1, "b1": 1} and rows["σu"] == {"b2": 1} and rows["σg"] == {"a1": 1}
    assert res["homo"][0] == next(l["id"] for l in res["lines"] if l["label_start"] == "1b1")
    # Walsh's rule numbers: total energy minimum at 100°, sum of occupied orbital energies falls to 90°
    assert res["walsh"]["x_min_e_tot"] == pytest.approx(100.0) and res["walsh"]["x_min_sum_occ"] == pytest.approx(90.0)
    assert len(arrays["coords"]) == len(res["points"]) == 19


def test_h2o_energies_equal_independent_single_points(h2o_walsh):
    res, arrays = h2o_walsh
    S = H2O[0]
    for k in (0, 7, 18):
        X = np.asarray(res["points"][k]["coords"], float)
        Xw, pg, sym = symmetry.analyze(S, X, 0.01, False)
        sp, _, mf, _ = calc.single_point(S, Xw, STO, sym)
        assert abs(sp["e_tot_ha"] - res["points"][k]["e_tot_ha"]) < 1e-8
        assert sp["e_tot_ha"] == pytest.approx(res["points"][k]["e_tot_ha"], abs=1e-8)
        # the orbital energies of the lines are those of the independent SCF, with its labels
        e_lines = sorted(l["energies_ha"][k] for l in res["lines"])
        e_sp = np.asarray(mf.mo_energy)[:len(e_lines)]
        assert np.allclose(e_lines, e_sp, atol=1e-7)
        lab_sp = [o["label"] for o in sp["orbitals"]["restricted"]][:len(e_lines)]
        lab_lines = [l["labels"][k] for l in sorted(res["lines"], key=lambda l: (l["energies_ha"][k], l["labels"][k]))]
        assert sorted(lab_sp) == sorted(lab_lines)
        assert pg["schoenflies"] == res["points"][k]["point_group"]
    # geometry: the bisector stays fixed (symmetric opening), O does not move, bonds keep their length
    X0 = np.asarray(res["points"][0]["coords"])
    for p in res["points"]:
        X = np.asarray(p["coords"])
        assert np.allclose(X[0], H2O[1][0])
        assert np.linalg.norm(X[1] - X[0]) == pytest.approx(np.linalg.norm(H2O[1][1] - H2O[1][0]), abs=1e-10)
        bis = (X[1] + X[2]) / 2 - X[0]
        bis0 = (X0[1] + X0[2]) / 2 - X0[0]
        if np.linalg.norm(bis) > 1e-6:
            assert np.allclose(bis / np.linalg.norm(bis), bis0 / np.linalg.norm(bis0), atol=1e-10)
        assert orbpath.measure(X, "angle", [1, 0, 2]) == pytest.approx(p["x"], abs=1e-8)


def test_solvent_and_dispersion_go_through_mf_hooks():
    """Solvent (PCM) and D3(BJ) are applied at every point (MF_HOOKS); checked against single points;
    D3(BJ) changes the total energy only, not the orbitals."""
    opts = {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 120, "end": 180, "n_points": 3}
    plain, _ = _walsh(*H2O, opts, n_virtual=1)
    for extra in ({"dispersion": "d3bj"}, {"solvent": "water"}):
        st = settings(theory="hf", basis="sto-3g", **extra)
        res, _ = _walsh(*H2O, opts, st=st, n_virtual=1)
        X = np.asarray(res["points"][1]["coords"], float)
        Xw, pg, sym = symmetry.analyze(H2O[0], X, 0.01, False)
        sp, _, mf, _ = calc.single_point(H2O[0], Xw, st, sym)
        assert sp["e_tot_ha"] == pytest.approx(res["points"][1]["e_tot_ha"], abs=1e-8)
        assert res["end_group"] == "Dinfh" and len([l for l in res["lines"] if l["label_end"] == "1πu"]) == 2
        e_plain = np.array([l["energies_ev"] for l in plain["lines"]])
        e_res = np.array([l["energies_ev"] for l in res["lines"]])
        if "dispersion" in extra:
            assert sp["dispersion"]["e_disp_ha"] < 0
            assert np.allclose(e_res, e_plain, atol=1e-6)
            assert any("D3(BJ)" in n for n in res["notes"])
        else:
            assert sp["solvent"] is not None
            assert not np.allclose(e_res, e_plain, atol=1e-3)
            assert any("溶媒" in n for n in res["notes"])


def test_beh2_walsh():
    S = ["Be", "H", "H"]
    X = np.array([[0, 0, 0], [0, 1.0, 0.9], [0, -1.0, 0.9]])
    res, _ = _walsh(S, X, {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 90, "end": 180,
                          "n_points": 10})
    c = _corr(res)
    assert ("1b2", "b2", "1σu") in c and ("3a1", "a1", "1πu") in c
    assert res["path_group"] == "C2v" and all(l["path_consistent"] for l in res["lines"])
    assert _no_same_irrep_crossing(res)


def _nh3():
    r, a = 1.01, math.radians(68.0)
    X = [[0, 0, 0]] + [[r * math.sin(a) * math.cos(p), r * math.sin(a) * math.sin(p), -r * math.cos(a)]
                       for p in np.radians([0, 120, 240])]
    S = ["N", "H", "H", "H"]
    Xw, _, _ = symmetry.analyze(S, X, 0.1, True)
    return S, Xw


def test_nh3_umbrella_to_planar():
    S, X = _nh3()
    ax3 = orbpath.find_ax3(S, X)
    assert ax3 is not None and ax3[0] == 0
    assert orbpath.measure(X, "umbrella", ax3) == pytest.approx(68.0, abs=1e-6)
    res, _ = _walsh(S, X, {"kind": "coordinate", "type": "umbrella", "atoms": ax3, "start": 60, "end": 90,
                          "n_points": 7})
    assert (res["start_group"], res["path_group"], res["end_group"]) == ("C3v", "C3v", "D3h")
    assert ("3a1", "a1", "1a2''") in _corr(res)
    e_lines = [l for l in res["lines"] if l["label_start"] == "1e"]
    assert len(e_lines) == 2 and all(l["label_end"] == "1e'" for l in e_lines)
    assert all(l["path_consistent"] for l in res["lines"])
    # the umbrella move keeps the N–H bond lengths and makes the molecule planar at 90°
    for p in res["points"]:
        Y = np.asarray(p["coords"])
        for i in (1, 2, 3):
            assert np.linalg.norm(Y[i] - Y[0]) == pytest.approx(np.linalg.norm(X[i] - X[0]), abs=1e-10)
        assert orbpath.measure(Y, "umbrella", ax3) == pytest.approx(p["x"], abs=1e-8)
    Yp = np.asarray(res["points"][-1]["coords"])
    n = np.cross(Yp[2] - Yp[1], Yp[3] - Yp[1])
    assert abs((Yp[0] - Yp[1]) @ n) / np.linalg.norm(n) < 1e-10


def _ch4(alpha):
    r = 1.09
    a = math.radians(alpha)
    s, c = r * math.sin(a), r * math.cos(a)
    return np.array([[0, 0, 0], [s, 0, c], [-s, 0, c], [0, s, -c], [0, -s, -c]])


@pytest.fixture(scope="module")
def ch4_corr():
    S = ["C", "H", "H", "H", "H"]
    Xw, _, _ = symmetry.analyze(S, _ch4(math.degrees(math.acos(1 / math.sqrt(3)))), 0.1, True)
    rng = np.random.default_rng(3)
    Q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    Y = _ch4(90.0) @ Q.T + [1.0, 2.0, 3.0]            # planar target, other orientation and place
    res, arrays = _walsh(S, Xw, {"kind": "interpolate", "target": Y.tolist(), "target_symbols": S,
                                 "n_points": 9})
    return S, Xw, res, arrays


def test_ch4_td_to_d4h_correlation(ch4_corr):
    S, Xw, res, _ = ch4_corr
    assert res["path"]["method"] == "radial" and res["path"]["center"] == 0
    assert (res["start_group"], res["path_group"], res["end_group"]) == ("Td", "D2d", "D4h")
    t2 = [l for l in res["lines"] if l["label_start"] == "1t2"]
    assert len(t2) == 3
    assert sorted(l["label_end"] for l in t2) == ["1a2u", "1eu", "1eu"]
    assert sorted(l["irrep_path"] for l in t2) == ["b2", "e", "e"]
    a2u = next(l for l in t2 if l["label_end"] == "1a2u")
    assert a2u["energies_ev"][-1] > a2u["energies_ev"][0] + 5     # destabilised: HOMO of planar CH4
    assert res["homo"][-1] == a2u["id"]
    assert all(l["path_consistent"] for l in res["lines"]) and _no_same_irrep_crossing(res)
    assert min(res["min_overlap2"]) > 0.5
    # the start set 1t2 is degenerate (Td) and has been rotated onto its successors
    assert max(l["energies_ev"][0] for l in t2) - min(l["energies_ev"][0] for l in t2) < 1e-6
    # correlations found along the path agree with one column of CrystOD's tables
    corr = {c["end"]: c for c in res["correlation"]}
    rows_td = {r["irrep"]: r["path"] for r in corr["start"]["rows"]}
    assert rows_td["t2"] == {"b2": 1, "e": 1} and rows_td["a1"] == {"a1": 1}
    rows_d4h = {r["irrep"]: r["path"] for r in corr["end"]["rows"]}
    assert rows_d4h["eu"] == {"e": 1} and rows_d4h["a2u"] == {"b2": 1}
    assert corr["start"]["crystod"]["matching"] == [0]
    assert len(corr["end"]["crystod"]["columns"]) == 2 and len(corr["end"]["crystod"]["matching"]) == 1
    # radial interpolation keeps every C–H bond length; interior points are D2d
    for p in res["points"]:
        Y = np.asarray(p["coords"])
        assert np.allclose(np.linalg.norm(Y[1:] - Y[0], axis=1), 1.09, atol=1e-6)


def test_degenerate_start_set_rotated(ch4_corr):
    """Without the rotation of the Td set onto its successors the first step mixes them."""
    S, Xw, res, arrays = ch4_corr
    p0 = orbpath.compute_point(S, np.asarray(res["points"][0]["coords"]), STO)
    p1 = orbpath.compute_point(S, np.asarray(res["points"][1]["coords"]), STO, p0["dm"])
    blocks = orbpath.degenerate_blocks(p0["ch"]["restricted"]["e"], p0["labels"]["restricted"])
    assert [len(b) for b in blocks] == [3, 3]              # 1t2 and 2t2
    C = p0["ch"]["restricted"]["C"]
    La = orbpath.atom_basis(p0, p1, C)
    Lb = p1["Shalf"] @ p1["ch"]["restricted"]["C"]
    C0 = orbpath.unmix_start(La, C, Lb, blocks)
    O = (orbpath.atom_basis(p0, p1, C0)[:, blocks[0]].T @ Lb) ** 2
    assert np.all(O.max(axis=1) > 0.95)                    # each member has one clear successor
    # A degenerate set leaves the eigensolver in an arbitrary rotation. "The raw set is mixed over several
    # successors" is therefore not a fact to assert: on the Windows runner it once came out almost aligned
    # (0.952, 0.956, 0.995). Mix the set on purpose (45 degrees about two axes), then un-mix it.
    b = blocks[0]
    c = np.sqrt(0.5)
    R = np.array([[c, -c, 0], [c, c, 0], [0, 0, 1]]) @ np.array([[1, 0, 0], [0, c, -c], [0, c, c]])
    Cm = C0.copy()
    Cm[:, b] = C0[:, b] @ R
    Lm = orbpath.atom_basis(p0, p1, Cm)
    assert not np.all(((Lm[:, b].T @ Lb) ** 2).max(axis=1) > 0.95)      # mixed: no clear successors
    C1 = orbpath.unmix_start(Lm, Cm, Lb, blocks)
    O1 = (orbpath.atom_basis(p0, p1, C1)[:, b].T @ Lb) ** 2
    assert np.all(O1.max(axis=1) > 0.95)                               # the rotation is undone
    # the rotated set spans the same space (orthonormal in the AO metric)
    S0 = p0["mol"].intor_symmetric("int1e_ovlp")
    assert np.allclose(C0.T @ S0 @ C0, np.eye(C0.shape[1]), atol=1e-10)


def test_near_degeneracy_at_175():
    """3a1 and 1b1 are < 1 meV apart at 175° (STO-3G): kept apart by their labels."""
    res, _ = _walsh(*H2O, {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 165, "end": 175,
                           "n_points": 3})
    l3a1 = next(l for l in res["lines"] if l["label_start"] == "3a1")
    l1b1 = next(l for l in res["lines"] if l["label_start"] == "1b1")
    assert l3a1["labels"] == ["3a1"] * 3 and l1b1["labels"] == ["1b1"] * 3
    assert abs(l3a1["energies_ev"][-1] - l1b1["energies_ev"][-1]) < 2e-3
    assert res["end_group"] == "C2v"                       # tolerance 0.01: not snapped to D∞h


def test_coarse_path_is_refined():
    st = settings(theory="hf", basis="def2-svp")
    res, arrays = _walsh(*H2O, {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 90, "end": 180,
                                "n_points": 3}, st=st, n_virtual=8)
    assert res["inserted"] >= 1 and len(res["points"]) == 3 + res["inserted"]
    assert any(p["inserted"] for p in res["points"]) and res["path"]["n_requested"] == 3
    xs = res["path"]["x"]
    assert xs == sorted(xs) and xs[0] == 90.0 and xs[-1] == 180.0
    assert min(res["min_overlap2"]) >= 0.5
    assert any("追加" in n for n in res["notes"])
    assert len(arrays["C"]) == len(res["points"])
    c = _corr(res)
    assert ("3a1", "a1", "1πu") in c and ("1b1", "b1", "1πu") in c


def test_unrestricted_channels():
    """CH2 triplet (UHF): alpha and beta lines tracked separately."""
    S = ["C", "H", "H"]
    X = np.array([[0, 0, 0], [0, 0.85, 0.65], [0, -0.85, 0.65]])
    st = settings(theory="hf", basis="sto-3g", spin=2)
    res, arrays = _walsh(S, X, {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 110, "end": 180,
                               "n_points": 5}, st=st, n_virtual=2)
    assert res["channels"] == ["alpha", "beta"]
    na = sum(1 for l in res["lines"] if l["channel"] == "alpha" and l["occupation"] > 0)
    nb = sum(1 for l in res["lines"] if l["channel"] == "beta" and l["occupation"] > 0)
    assert (na, nb) == (5, 3)
    assert set(arrays["line_ids"]) == {"alpha", "beta"}
    assert all(l["path_consistent"] for l in res["lines"])
    pi_a = [l for l in res["lines"] if l["channel"] == "alpha" and l["label_end"] == "1πu"]
    assert len(pi_a) == 2 and abs(pi_a[0]["energies_ev"][-1] - pi_a[1]["energies_ev"][-1]) < 1e-5


def test_noncrossing_enforced_on_synthetic_lines():
    """Two lines of one irrep that exchange order between neighbours are put back in energy order."""
    n = 4
    pts = [{} for _ in range(n)]
    C = [np.eye(3)[:, :2].copy() for _ in range(n)]
    track = {"restricted": {"C": C}}
    la = {"channel": "restricted", "irrep_path": "a1", "_m": 0, "mo": [0, 0, 1, 1], "e": [-1.0, -0.9, -0.75, -0.7],
          "occ": [2, 2, 2, 2], "labels": ["2a1"] * 4, "irreps": ["a1"] * 4}
    lb = {"channel": "restricted", "irrep_path": "a1", "_m": 1, "mo": [1, 1, 0, 0], "e": [-0.95, -0.85, -0.8, -0.78],
          "occ": [0, 0, 0, 0], "labels": ["3a1"] * 4, "irreps": ["a1"] * 4}
    C[2][:, 0], C[2][:, 1] = [0, 1, 0], [1, 0, 0]
    changed = orbpath.enforce_noncrossing([la, lb], pts, track)
    assert changed == {2, 3}
    assert la["e"] == [-1.0, -0.9, -0.8, -0.78] and lb["e"] == [-0.95, -0.85, -0.75, -0.7]
    assert la["mo"] == [0, 0, 0, 0] and lb["mo"] == [1, 1, 1, 1] and la["occ"][2] == 0
    assert np.allclose(C[2][:, 0], [1, 0, 0])


def test_frame_map_and_labels_independent_of_frame():
    """label_point (path frame + AO rotation) equals an SCF run directly in the working frame."""
    S, X = H2O
    rng = np.random.default_rng(7)
    Q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    Xr = X @ Q.T + [0.3, -1.0, 2.0]
    mol = calc.build_mol(S, Xr, STO)
    mf = calc.make_mf(mol, STO)
    mf.kernel()
    lab = sympath.label_point(S, Xr, lambda Y: calc.build_mol(S, Y, STO), [("restricted", mf.mo_coeff, mf.mo_energy)])
    Xw, pg, sym = symmetry.analyze(S, Xr, 0.01, False)
    Qm, resid = sympath.frame_map(Xr, Xw)
    assert resid < 1e-9 and np.allclose(Qm @ Qm.T, np.eye(3), atol=1e-12)
    mw = calc.build_mol(S, Xw, STO)
    mfw = calc.make_mf(mw, STO)
    mfw.kernel()
    _, ref, _ = symmetry.mo_labels(mw, sym, mfw.mo_coeff, mfw.mo_energy)
    assert lab["labels"]["restricted"] == ref == ["1a1", "2a1", "1b2", "3a1", "1b1", "4a1", "2b2"]


def test_path_refusals():
    S, X = H2O
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(S, X, {"kind": "interpolate", "target": [[0, 0, 0], [0, 0, 1], [0, 1, 0]],
                                    "target_symbols": ["O", "H", "F"]})
    assert e.value.code == "atoms_differ"
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(S, X, {"kind": "interpolate", "target": X[[1, 0, 2]].tolist(),
                                    "target_symbols": ["H", "O", "H"]})
    assert e.value.code == "atoms_differ" and "順番" in e.value.message
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(S, X, {"kind": "interpolate", "target": (X + 1.0).tolist(), "target_symbols": S})
    assert e.value.code == "same_structure"
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(S, X, {"kind": "coordinate", "type": "angle", "atoms": [1, 0], "start": 90, "end": 180})
    assert e.value.code == "bad_atoms"
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(S, X, {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 20, "end": 180})
    assert e.value.code == "atoms_clash"
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(S, X, {"kind": "coordinate", "type": "umbrella", "atoms": [0, 1, 2, 0], "start": 60,
                                    "end": 90})
    assert e.value.code == "bad_atoms"
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(S, X, {"kind": "coordinate", "type": "bond", "atoms": [0, 1], "start": 1, "end": 1,
                                    "n_points": 5})
    assert e.value.code == "bad_options"
    # a bond in a ring cannot be stretched rigidly
    ring = (["C", "C", "C"], np.array([[0, 0, 0], [1.5, 0, 0], [0.75, 1.3, 0]]))
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(*ring, {"kind": "coordinate", "type": "bond", "atoms": [0, 1], "start": 1.4, "end": 1.7})
    assert e.value.code == "ring_bond" and "環" in e.value.message


# ------------------------------------------------------------------ fixes 1 (verifier SV_SE)

LIF = (["Li", "F"], np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.564]]))
C2H4 = (["C", "C", "H", "H", "H", "H"],
        np.array([[0.6695, 0, 0], [-0.6695, 0, 0], [1.23421727, 0.92879675, 0], [1.23421727, -0.92879675, 0],
                  [-1.23421727, 0.92879675, 0], [-1.23421727, -0.92879675, 0]]))


def _signature(res):
    """Per line: (channel, rounded energies at every point) — what the diagram draws."""
    return sorted((l["channel"], tuple(round(e, 4) for e in l["energies_ev"])) for l in res["lines"])


def test_lif_stretch_does_not_depend_on_which_atom_moves():
    """F1: F moving 0.4 Å per step (its compact 1s has almost no real-space overlap with
    itself after one step) gives exactly the lines of Li moving; no midpoints needed;
    every line keeps its rank within its irrep (adiabatic order at every point)."""
    st = settings(theory="hf", basis="6-31g")
    out = {}
    for name, atoms in (("F", [0, 1]), ("Li", [1, 0])):
        out[name], _ = _walsh(*LIF, {"kind": "coordinate", "type": "bond", "atoms": atoms, "start": 1.2, "end": 4.0,
                                     "n_points": 8}, st=st, n_virtual=4)
    assert _signature(out["F"]) == _signature(out["Li"])
    res = out["F"]
    assert res["inserted"] == 0 and min(res["min_overlap2"]) > 0.9
    def rank(l, k, same):        # number of distinct levels of its irrep below the line (degenerate pairs once)
        return sum(1 for m in same if m["energies_ev"][k] < l["energies_ev"][k] - 1e-4)
    for l in res["lines"]:
        same = [m for m in res["lines"] if m["irrep_path"] == l["irrep_path"]]
        assert len({rank(l, k, same) for k in range(len(res["points"]))}) == 1
    f1s = min(res["lines"], key=lambda l: l["energies_ev"][0])
    assert all(e < -650 for e in f1s["energies_ev"])          # F 1s stays F 1s (about -707 eV)


def test_lines_unchanged_by_translation_and_rotation_of_the_whole_molecule(monkeypatch):
    """F1: the whole molecule translated by 1 Å (and turned by 30°) between two path points:
    the same lines as without the motion."""
    opts = {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 100, "end": 180, "n_points": 7}
    ref, _ = _walsh(*H2O, opts)
    orig = orbpath.geometry_at
    th = math.radians(30.0)
    R = np.array([[1, 0, 0], [0, math.cos(th), -math.sin(th)], [0, math.sin(th), math.cos(th)]])

    def moved(symbols, X0, spec, x):
        G = orig(symbols, X0, spec, x)
        if x > 135:
            G = G + np.array([1.0, 0.0, 0.0])
        if x > 150:
            G = (G - G.mean(0)) @ R.T + G.mean(0)
        return G
    monkeypatch.setattr(orbpath, "geometry_at", moved)
    res, _ = _walsh(*H2O, opts)
    assert _signature(res) == _signature(ref)
    assert [(l["label_start"], l["label_end"]) for l in res["lines"]] == [(l["label_start"], l["label_end"]) for l in ref["lines"]]
    assert min(res["min_overlap2"]) > 0.9 and res["inserted"] == 0


def test_c2h4_twist_axis_names_and_broken_symmetry():
    """F2: D2 path (ethylene twist): one naming of b1/b2/b3 along the path, no false warning.
    F3: at 90° (D2d) RHF puts two electrons into one member of the e pair: the set labelled 2e
    is split (HOMO and LUMO), reported in `broken` and in a note."""
    res, _ = _walsh(*C2H4, {"kind": "coordinate", "type": "dihedral", "atoms": [2, 0, 1, 4], "start": 0, "end": 90,
                            "n_points": 7}, n_virtual=2)
    assert (res["start_group"], res["path_group"], res["end_group"]) == ("D2h", "D2", "D2d")
    assert all(l["path_consistent"] for l in res["lines"])
    for l in res["lines"]:
        assert {sympath.strip_number(x) for x in l["labels"][1:-1]} == {l["irrep_path"]}
    assert not any("一定でありません" in n for n in res["notes"])
    br = [b for b in res["broken"] if b["index"] == len(res["points"]) - 1]
    assert br and max(b["spread_ev"] for b in br) > 1.0
    split = next(b for b in br if b["spread_ev"] > 1.0)
    assert len(set(split["occ"])) == 2                        # one member occupied, one empty
    assert any("対称性の破れ" in n and "CASSCF" in n and "必要" not in n for n in res["notes"])
    # water (closed shell, degenerate 1πu fully occupied) has no such set
    h2o, _ = _walsh(*H2O, {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 120, "end": 180,
                           "n_points": 3}, n_virtual=1)
    assert h2o["broken"] == []


def test_homo_sentence_names_the_degenerate_set(h2o_walsh):
    res, _ = h2o_walsh
    s = [x for x in res["summary"] if x.startswith("右端の HOMO")]
    assert s and "1πu" in s[0] and "1b1" in s[0] and "3a1" in s[0]


def test_target_in_another_atom_order_is_refused():
    """F4: twisted ethylene whose H atoms are listed on the other carbon: refused, naming the atoms;
    the same target in the right order (and CH4 planar with symmetry-equivalent H order) is accepted."""
    S, X = C2H4
    tw = np.array([[0.6695, 0, 0], [-0.6695, 0, 0], [1.23421727, 0.92879675, 0], [1.23421727, -0.92879675, 0],
                   [-1.23421727, 0, 0.92879675], [-1.23421727, 0, -0.92879675]])
    perm = [0, 1, 4, 5, 2, 3]
    with pytest.raises(orbpath.PathError) as e:
        orbpath.prepare_path(S, X, {"kind": "interpolate", "target": tw[perm].tolist(), "target_symbols": S})
    assert e.value.code == "atoms_order" and "H3" in e.value.message and "H5" in e.value.message
    spec = orbpath.prepare_path(S, X, {"kind": "interpolate", "target": tw.tolist(), "target_symbols": S})
    assert spec["method"] == "cartesian"
    a = 0.77003947
    ch4 = (["C", "H", "H", "H", "H"], np.array([[0, 0, 0], [0.62872, 0.62872, 0.62872], [-0.62872, -0.62872, 0.62872],
                                                 [-0.62872, 0.62872, -0.62872], [0.62872, -0.62872, -0.62872]]))
    planar = np.array([[0, 0, 0], [a, a, 0], [-a, -a, 0], [-a, a, 0], [a, -a, 0]])
    for p in ([0, 1, 2, 3, 4], [0, 3, 4, 1, 2]):
        orbpath.prepare_path(ch4[0], ch4[1], {"kind": "interpolate", "target": planar[p].tolist(), "target_symbols": ch4[0]})



@pytest.mark.parametrize("case", ["bh", "h2o_oh_diffuse"])
def test_top_lines_do_not_skip_an_untracked_level(case):
    """R1: the top shown virtual line must not pass a steep level of its irrep diabatically
    (BH 6-31G 1.0 -> 3.0 Å; H2O O-H stretch 6-31+G*, 8 virtuals). Every MO is tracked, so each
    shown line stays on its adiabatic level among ALL orbitals of its irrep, checked against the
    full MO list of an independent SCF at every point."""
    if case == "bh":
        S, X = ["B", "H"], np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.23]])
        st = settings(theory="hf", basis="6-31g")
        opts = {"kind": "coordinate", "type": "bond", "atoms": [1, 0], "start": 1.0, "end": 3.0, "n_points": 6}
        nv = 4
    else:
        S, X = H2O
        st = settings(theory="hf", basis="6-31+g*")
        opts = {"kind": "coordinate", "type": "bond", "atoms": [0, 1], "start": 0.8, "end": 2.6, "n_points": 7}
        nv = 8
    res, _ = _walsh(S, X, opts, st=st, n_virtual=nv)
    # independent: the SCF orbital energies and labels at every point; rank of each line within its irrep
    for k, p in enumerate(res["points"]):
        Xk = np.asarray(p["coords"], float)
        Xw, pg, sym = symmetry.analyze(S, Xk, 0.01, False)
        sp, _, mf, _ = calc.single_point(S, Xw, st, sym)
        orb = sp["orbitals"]["restricted"]
        for l in res["lines"]:
            irr = sympath.strip_number(l["labels"][k])
            levels = []                                    # distinct levels of that irrep (degenerate once)
            for e in sorted(o["energy_ev"] for o in orb if sympath.strip_number(o["label"]) == irr):
                if not levels or e - levels[-1] > 2e-3:
                    levels.append(e)
            hit = [i for i, e in enumerate(levels) if abs(e - l["energies_ev"][k]) < 2e-3]
            l.setdefault("_rank", set()).add(hit[0] if hit else None)
    for l in res["lines"]:
        assert len(l["_rank"]) == 1 and None not in l["_rank"], (l["id"], l["label_start"], l["label_end"], l["_rank"])
    # a level that comes down from above the window is shown (more lines than occ + n_virtual)
    nocc = sum(1 for l in res["lines"] if l["occupied_start"])
    assert len(res["lines"]) >= nocc + nv
    assert res["inserted"] <= 2


def test_geometry_moves():
    # bond stretch moves one side; dihedral of H2O2 keeps everything else
    S = ["O", "O", "H", "H"]
    X = np.array([[0, 0.7, 0], [0, -0.7, 0], [0.9, 0.9, 0.2], [-0.5, -0.9, 0.8]])
    spec = orbpath.prepare_path(S, X, {"kind": "coordinate", "type": "dihedral", "atoms": [2, 0, 1, 3], "start": 90,
                                       "end": 180, "n_points": 5})
    for x in (90.0, 135.0, 180.0):
        Y = orbpath.geometry_at(S, X, spec, x)
        assert abs(((orbpath.measure(Y, "dihedral", [2, 0, 1, 3]) - x + 180) % 360) - 180) < 1e-8
        assert np.linalg.norm(Y[1] - Y[0]) == pytest.approx(1.4)
    spec = orbpath.prepare_path(S, X, {"kind": "coordinate", "type": "bond", "atoms": [0, 1], "start": 1.3, "end": 1.6,
                                       "n_points": 4})
    Y = orbpath.geometry_at(S, X, spec, 1.6)
    assert orbpath.measure(Y, "bond", [0, 1]) == pytest.approx(1.6)
    assert np.allclose(Y[[0, 2]], X[[0, 2]])                    # the O1 side stays
    assert np.linalg.norm(Y[3] - Y[1]) == pytest.approx(np.linalg.norm(X[3] - X[1]))


def test_http_orbpath(server):
    st, _ = server.post("/api/structure", {"example": "H2O"})
    assert st == 200
    st, o = server.get("/api/orbpath/options")
    assert st == 200 and o["ax2"] is not None and o["ax2"][1] == 0 and o["ax3"] is None
    assert 100 < o["angle_current"] < 110
    # refusals over HTTP
    st, r = server.post("/api/jobs", {"kind": "orbpath", "settings": {"basis": "sto-3g"},
                                      "options": {"kind": "interpolate", "target_example": "NH3"}})
    assert st == 400 and r["error"]["code"] == "atoms_differ"
    st, r = server.post("/api/jobs", {"kind": "orbpath", "settings": {"basis": "sto-3g"},
                                      "options": {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2],
                                                  "start": 100, "end": 180, "n_points": 2}})
    assert st == 400 and r["error"]["code"] == "bad_options"
    st, e = server.post("/api/estimate", {"settings": {"theory": "hf", "basis": "sto-3g"}, "orbpath": {"n_points": 7}})
    assert st == 200 and e["cost"]["orbpath"] == "light" and e["seconds"]["orbpath"] > 0
    r = server.run_job("orbpath", {"theory": "hf", "basis": "sto-3g"},
                       {"kind": "coordinate", "type": "angle", "atoms": o["ax2"], "start": 100, "end": 180,
                        "n_points": 7, "n_virtual": 2})
    assert r["status"] == "done", r
    res = r["result"]
    assert res["end_group"] == "Dinfh" and len(res["points"]) == 7 and "revision" in res
    assert any(ev["type"] == "orbpath_point" for ev in r["all_events"])
    st, s = server.get("/api/state")
    assert s["results"]["orbpath"]["id"] == res["id"]
    # cube of the HOMO line at the middle point
    line = res["homo"][3]
    st, cube = server.get(f"/api/orbpath/cube?point=3&line={line}&points=40", text=True)
    assert st == 200
    lines = cube.splitlines()
    assert "orbital path point 3" in lines[0] and int(lines[2].split()[0]) == 3
    vals = np.array([float(v) for row in lines[6 + 3:] for v in row.split()])
    assert vals.size > 1000 and np.abs(vals).max() > 0.05
    st, r2 = server.get(f"/api/orbpath/cube?point=99&line={line}&points=40")
    assert st == 400 and r2["error"]["code"] == "bad_options"
    # exports
    st, r3 = server.post("/api/export", {"what": "orbpath_csv"})
    assert st == 200 and os.path.isfile(r3["path"])
    with open(r3["path"], encoding="utf-8") as f:
        rows = f.read().strip().splitlines()
    assert len(rows) == 8 and "1πu" in rows[0]
    st, r4 = server.post("/api/export", {"what": "orbpath_xyz"})
    assert st == 200
    with open(r4["path"], encoding="utf-8") as f:
        assert f.read().count("orbital path point") == 7
    # a new structure drops it
    server.post("/api/structure", {"example": "H2O"})
    st, s = server.get("/api/state")
    assert s["results"]["orbpath"] is None
    st, r5 = server.get(f"/api/orbpath/cube?point=3&line={line}")
    assert st == 404
