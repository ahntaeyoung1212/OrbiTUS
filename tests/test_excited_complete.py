"""Stage SB, Fixes 1 / F1: the N states shown are the N lowest ones.

Reference: exact diagonalisation of the whole single-excitation matrix built here from PySCF's
response operator (A for TDA / CIS; A and B for TDHF / TDDFT).  Both solver routes of
engine/excited_solver.py are checked: ``full`` (default for small spaces) and ``davidson``
(forced by setting the size limits to 0).  Naphthalene (D2h) is the case in which PySCF's
default Davidson start missed 9.46, 10.54 and 10.73 eV (verifier SV_SB, F1)."""

import numpy as np
import pytest

from conftest import prepare, settings
from orbitus import features
from orbitus.engine import calc, excited, excited_solver, options

features.load_all()
HA = 27.211386245988

H2CO = (["C", "O", "H", "H"], [[0, 0, -0.53], [0, 0, 0.67], [0, 0.94, -1.12], [0, -0.94, -1.12]])
NH2 = (["N", "H", "H"], [[0, 0, 0.15], [0, 0.80, -0.45], [0, -0.80, -0.45]])


def exact_lowest(symbols, W, st, tda, triplet, n):
    mol = calc.build_mol(symbols, W, st)
    mf = calc.make_mf(mol, st)
    mf.conv_tol = 1e-11
    mf.kernel()
    td = mf.TDA() if tda else (mf.TDDFT() if st["theory"] == "dft" else mf.TDHF())
    if options.resolve_method(st) != "unrestricted":
        td.singlet = not triplet
    vind, hdiag = td.gen_vind(mf)
    if tda:
        nov = len(hdiag)
        A = np.vstack([vind(np.eye(nov)[k:k + 256]) for k in range(0, nov, 256)])
        w = np.linalg.eigvalsh(0.5 * (A + A.T))
    else:
        nov = len(hdiag) // 2
        I = np.zeros((nov, 2 * nov))
        I[:, :nov] = np.eye(nov)
        M = np.vstack([vind(I[k:k + 256]) for k in range(0, nov, 256)])
        A, B = M[:, :nov].T, -M[:, nov:].T
        w = np.sort(np.sqrt(np.linalg.eigvals((A - B) @ (A + B)).real))
    return w[w > 1e-3][:n] * HA


def app(mol, st, n, tda, triplet=False, route="full", monkeypatch=None):
    s, W, pg, sym = prepare(mol)
    if route == "davidson":
        monkeypatch.setattr(excited_solver, "FULL_MAX_TDA", 0)
        monkeypatch.setattr(excited_solver, "FULL_MAX_RPA", 0)
    res, *_ = excited.run(s, W, st, sym, n, triplet, tda)
    if route == "davidson":
        monkeypatch.undo()
    return res, (s, W)


def check(mol, st, n, tda, monkeypatch, triplet=False, routes=("full", "davidson"), tol=5e-5):
    st = options.normalize_settings(st)
    ref = None
    out = {}
    for route in routes:
        res, (s, W) = app(mol, st, n, tda, triplet, route, monkeypatch)
        if ref is None:
            ref = exact_lowest(s, W, st, tda, triplet, n + 6)
        e = np.array([x["energy_ev"] for x in res["states"]])
        assert len(e) >= n
        assert np.abs(e - ref[:len(e)]).max() < tol, (route, e, ref[:len(e)])
        # numbering follows the complete list
        assert [x["index"] for x in res["states"]] == list(range(1, len(e) + 1))
        sv = res["solver"]
        assert sv["solver"] == route and sv["complete"] is True, sv
        out[route] = res
    return out


def test_naphthalene_cis(monkeypatch):
    st = settings(theory="hf", basis="sto-3g")
    out = check("naphthalene", st, 10, True, monkeypatch)
    e = np.array([x["energy_ev"] for x in out["full"]["states"]])
    # PySCF's own Davidson with its default start and nstates = 10 misses some of them here
    s, W, pg, sym = prepare("naphthalene")
    st = options.normalize_settings(st)
    mf = calc.make_mf(calc.build_mol(s, W, st), st)
    mf.kernel()
    td = mf.TDA()
    td.nstates = 10
    td.kernel()
    plain = np.sort(np.asarray(td.e) * HA)
    assert np.abs(plain - e[:10]).max() > 0.05, (plain, e)


def test_naphthalene_tdhf(monkeypatch):
    check("naphthalene", settings(theory="hf", basis="sto-3g"), 10, False, monkeypatch)


@pytest.mark.slow
def test_benzene_tda_b3lyp(monkeypatch):
    """B3LYP: Davidson route against the exact diagonalisation (315 single excitations, D6h with
    degenerate pairs).  Until 0.3.0 (stage SG) this was naphthalene (816 excitations, 76 s alone);
    the naphthalene miss of PySCF's Davidson start is still checked with CIS above."""
    st = settings(theory="dft", xc="b3lyp", basis="sto-3g")
    out = check("C6H6", st, 10, True, monkeypatch, routes=("davidson",))
    e = [x["energy_ev"] for x in out["davidson"]["states"]]
    # degenerate E states come in pairs (the lowest ten include at least one pair)
    assert any(abs(a - b) < 1e-4 for a, b in zip(e, e[1:])), e


def test_h2co_triplets_in_water(monkeypatch):
    st = dict(settings(theory="dft", xc="b3lyp", basis="6-31g"), solvent="water")
    out = check(H2CO, st, 3, True, monkeypatch, triplet=True)
    assert abs(out["full"]["states"][2]["energy_ev"] - 8.046) < 0.01


@pytest.mark.parametrize("mol", ["C6H6", "pyridine", "butadiene"])
def test_aromatics_cis(mol, monkeypatch):
    check(mol, settings(theory="hf", basis="sto-3g"), 10, True, monkeypatch)


def test_open_shell(monkeypatch):
    check(NH2, settings(theory="hf", basis="6-31g", spin=1), 10, True, monkeypatch)
    check(NH2, settings(theory="dft", xc="b3lyp", basis="sto-3g", spin=1), 8, False, monkeypatch)


def test_nh2_selection_sentence_data():
    """F2: ground ²B1 is not totally symmetric; allowed final irreps = Γ0 ⊗ Γ(x, y, z)."""
    s, W, pg, sym = prepare(NH2)
    res, *_ = excited.run(s, W, options.normalize_settings(settings(theory="hf", basis="sto-3g", spin=1)), sym, 10, False, True)
    g = res["ground"]["irrep"]
    assert g and res["ground_totally_symmetric"] is False
    assert set(res["allowed_state_irreps"]) == {"A1", "A2", "B1", "B2"} - {g.replace("1", "2") if g.startswith("B") else ""} \
        or len(res["allowed_state_irreps"]) == 3
    for x in res["states"]:
        if x["irrep"] and x["allowed"] is not None:
            assert x["allowed"] == (x["irrep"] in res["allowed_state_irreps"]), x
