"""Point-group name against the number of operations (0.3.0).

pymatgen (inside CrystOD's ``mol.get_symmetry``) names a spherical top with a
threefold axis and an inversion centre "Th" without looking for the twofold
axes: an S6 complex was reported as Th with 6 operations, a Th complex as Th
with only 6 of its 24 operations. ``symmetry.analyze`` now checks the order.
"""

import itertools

import numpy as np
import pytest

from orbitus.engine import options, symmetry, xyzio


def _read(eid):
    symbols, X, _ = xyzio.read_file(options.example_path(eid))
    return symbols, X


def _cube_operations_count(symbols, X, tol=0.05):
    """Independent count: the 48 signed permutation matrices in the frame of the
    metal–donor axes (metal = atom 0, donors on the coordinate axes)."""
    X = np.asarray(X, float) - np.asarray(X[0], float)
    B = []
    for i in range(1, len(X)):
        v = X[i] / np.linalg.norm(X[i])
        if symbols[i] in ("N", "O") and all(abs(v @ w) < 0.5 for w in B):
            B.append(v)
    Y = X @ np.array(B[:3]).T
    el = np.array(symbols)
    n = 0
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            M = np.zeros((3, 3))
            for r, c in enumerate(perm):
                M[r, c] = signs[r]
            Z = Y @ M.T
            ok = True
            for j, z in enumerate(Z):
                d = np.linalg.norm(Y - z, axis=1)
                d[el != el[j]] = np.inf
                if d.min() > tol:
                    ok = False
                    break
            n += ok
    return n


@pytest.mark.parametrize("name,order", [
    ("C1", 1), ("Ci", 2), ("Cs", 2), ("C2", 2), ("C3v", 6), ("C2h", 4), ("D2", 4), ("D3d", 12),
    ("D6h", 24), ("D4d", 16), ("S4", 4), ("S6", 6), ("C3i", 6), ("T", 12), ("Th", 24), ("Td", 24),
    ("O", 24), ("Oh", 48), ("I", 60), ("Ih", 120), ("S3", None), ("Dinfh", None), ("?", None)])
def test_group_order(name, order):
    assert symmetry.group_order(name) == order


def test_co_nh3_6_sample_is_s6():
    symbols, X = _read("CoNH36_3plus")
    assert _cube_operations_count(symbols, X) == 6
    W, pg, sym = symmetry.analyze(symbols, X, options.DEFAULT_TOLERANCE, True)
    assert (pg["schoenflies"], pg["order"], pg["kind"]) == ("S6", 6, "table")
    assert sorted(pg["irreps"]) == ["Ag", "Au", "Eg", "Eu"]
    assert len(sym["ops"]) == 6 and "S6" in pg["note"]
    assert pg["max_shift"] < 1e-6


def test_fe_h2o_6_sample_is_th_order_24():
    symbols, X = _read("FeH2O6_2plus")
    assert _cube_operations_count(symbols, X) == 24
    W, pg, sym = symmetry.analyze(symbols, X, options.DEFAULT_TOLERANCE, True)
    assert (pg["schoenflies"], pg["order"], pg["kind"]) == ("Th", 24, "table")
    assert sorted(pg["irreps"]) == ["Ag", "Au", "Eg", "Eu", "Tg", "Tu"]
    for R in sym["ops"]:
        assert symmetry.atom_permutation(W, symbols, R, 1e-6) is not None
    info = symmetry.table_info(sym)
    # great orthogonality with the real 2-dim E rows (norm 2) of CrystOD's table
    G = info["characters"] @ info["characters"].T / 24
    assert np.allclose(np.diag(G), [1, 1, 2, 2, 1, 1]) and np.allclose(G - np.diag(np.diag(G)), 0)


def test_group_name_of_operations():
    symbols, X = _read("FeH2O6_2plus")
    _, _, sym = symmetry.analyze(symbols, X, options.DEFAULT_TOLERANCE, True)
    ops = sym["ops"]
    assert symmetry.group_name(ops) == "Th"
    proper = [R for R in ops if np.linalg.det(R) > 0]
    assert symmetry.group_name(proper) == "T"
    s6 = [R for R in ops if abs(np.trace(R) - 0.0) < 1e-6 or np.allclose(R, np.eye(3))
          or np.allclose(R, -np.eye(3))]
    # the operations about one threefold axis: E, 2 C3, i, 2 S6
    axis = np.ones(3) / np.sqrt(3)
    s6 = [R for R in s6 if np.allclose(R @ axis, axis) or np.allclose(R @ axis, -axis)]
    assert len(s6) == 6 and symmetry.group_name(s6) == "S6"


def test_name_and_order_agree_for_every_sample():
    bad = {}
    for e in options.EXAMPLES:
        symbols, X = _read(e["id"])
        _, pg, sym = symmetry.analyze(symbols, X, options.DEFAULT_TOLERANCE, True)
        if pg["kind"] in ("linear", "atom"):
            continue
        expected = symmetry.group_order(pg["schoenflies"])
        n_ops = len(sym["ops"]) if pg["kind"] == "table" else pg["order"]
        if not (expected == pg["order"] == n_ops) and not (pg["kind"] == "c1" and pg["order"] == 1):
            bad[e["id"]] = (pg["schoenflies"], pg["order"], n_ops)
    assert bad == {}


def test_th_orbital_labels_fit_degeneracies():
    # closed-shell variant of the Fe(H2O)6 2+ sample (low-spin d6, only to test the Th labels:
    # the high-spin UHF solution of the sample breaks the symmetry)
    from pyscf import gto, scf
    symbols, X = _read("FeH2O6_2plus")
    W, pg, sym = symmetry.analyze(symbols, X, options.DEFAULT_TOLERANCE, True)
    mol = gto.M(atom=[(s, tuple(x)) for s, x in zip(symbols, W)], basis="sto-3g", charge=2, spin=0,
                unit="Angstrom", verbose=0)
    mf = scf.RHF(mol)
    mf.conv_tol = 1e-10
    mf.level_shift = 0.2
    mf.kernel()
    assert mf.converged
    irr, lab, note = symmetry.mo_labels(mol, sym, mf.mo_coeff, mf.mo_energy)
    assert note == "" and all(irr)
    dims = dict(zip(*[symmetry.table_info(sym)[k] for k in ("irreps", "dims")]))
    sets = symmetry._groups_by_value(list(mf.mo_energy), 1e-5)
    for s in sets:
        assert len({irr[i] for i in s}) == 1 and dims[irr[s[0]]] == len(s), (s, [irr[i] for i in s])
    nocc = mol.nelectron // 2
    assert irr[nocc - 1] == "tg"           # t2g^6 of the octahedron is tg in Th
