"""Stage SL: fragment-orbital interaction diagram and ligand-field splitting.

Independent checks: the composition reproduces C_mol (C_F X = C), its column sums
are 1, a fragment's total weight equals the Mulliken gross population of its
atoms computed directly from PySCF's overlap, X from a second algorithm (S-metric
least squares), the d-irreps from the characters are checked against the
dimension sum and hand-written tables, Δ against energies picked by an
independent Löwdin route (scipy sqrtm), the molecular-orbital cube of the
fragment route against /api/orbital.

One transition-metal SCF only ([TiF6]2−, B3LYP/def2-SVP, through HTTP); the other
complexes are in the validation script of the stage (scratch folder).
"""

import os

import numpy as np
import pytest

from orbitus import features
from orbitus.engine import fragments as fr
from orbitus.engine import ligandfield as lf
from orbitus.engine import calc, options, symmetry, xyzio

from conftest import prepare, settings  # noqa: F401

features.load_all()


def _octa(M, L, r):
    S = [M]
    X = [[0.0, 0.0, 0.0]]
    for v in ([1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]):
        S.append(L)
        X.append([r * c for c in v])
    return S, np.array(X, float)


def _xyz(S, X, title="x"):
    return xyzio.xyz_text(S, X, title)


def _run(name_or_atoms, st, frags, given=None):
    symbols, W, pg, sym = prepare(name_or_atoms, tolerance=0.05)
    frags = fr.check_fragments(symbols, st, frags)
    res, store, so = fr.run(symbols, W, st, sym, frags, given)
    return symbols, W, sym, res, store, so


def _mo(res, label):
    return next(o for o in res["molecule"]["orbitals"] if o["label"] == label)


def _links(res, mo):
    return [l for l in res["links"] if l["mo"] == mo]


# ------------------------------------------------------------------ H2O = O + H2

@pytest.fixture(scope="module")
def h2o():
    st = settings(theory="hf", basis="sto-3g")
    return (st,) + _run("H2O", st, [{"atoms": [0], "charge": 0, "spin": 0}, {"atoms": [1, 2], "charge": 0, "spin": 0}])


def test_h2o_composition(h2o):
    st, symbols, W, sym, res, store, so = h2o
    assert res["sum_rule_max_dev"] < 1e-10
    Wm = store["W"]
    assert np.abs(Wm.sum(0) - 1).max() < 1e-10
    # 1b1 is 100 % oxygen, and all of it one O 2p orbital labelled 1b1 in C2v
    b1 = _mo(res, "1b1")
    assert abs(b1["fragment_weights"][0] - 1.0) < 1e-8
    top = max(_links(res, b1["index"]), key=lambda l: l["weight"])
    fo = res["fragments"][0]["orbitals"][top["orbital"] - 1]
    assert top["fragment"] == 0 and top["weight"] > 0.999 and fo["atomic"] == "2p" and fo["label"] == "1b1"
    # 1b2 = O 2p 0.53 + H2 sigma_u 0.47
    b2 = _mo(res, "1b2")
    ls = sorted(_links(res, b2["index"]), key=lambda l: -l["weight"])
    assert ls[0]["fragment"] == 0 and abs(ls[0]["weight"] - 0.53) < 0.02
    assert ls[1]["fragment"] == 1 and abs(ls[1]["weight"] - 0.47) < 0.02
    h2fo = res["fragments"][1]["orbitals"][ls[1]["orbital"] - 1]
    assert h2fo["irrep"] == "b2" and h2fo["occupation"] == 0.0      # σu of H2 is empty
    # three columns of levels, HOMO = 1b1
    assert [f["key"] for f in res["fragments"]] == ["A", "B"] and res["homo"]["index"] == b1["index"]


def test_h2o_independent_routes(h2o):
    st, symbols, W, sym, res, store, so = h2o
    mol = calc.build_mol(symbols, W, st)
    S = mol.intor_symmetric("int1e_ovlp")
    C = store["C_mol"]
    CF = np.hstack(store["C_frag"])
    # exact expansion
    X = np.linalg.solve(CF, C)
    assert np.abs(CF @ X - C).max() < 1e-10
    # second algorithm: S-metric least squares (C_Fᵀ S C_F) X = C_Fᵀ S C
    X2 = np.linalg.lstsq(CF.T @ S @ CF, CF.T @ S @ C, rcond=None)[0]
    assert np.abs(X2 - X).max() < 1e-8
    # fragment total = Mulliken gross population of the fragment's atoms in each MO
    rows_O = fr.ao_rows(mol, [0])
    mull_O = (C * (S @ C))[rows_O].sum(0)
    wO = np.array([o["fragment_weights"][0] for o in res["molecule"]["orbitals"]])
    assert np.abs(mull_O - wO).max() < 1e-6
    # the molecule's labels are the ones of the level diagram (mo_labels on the same orbitals)
    _, lab, _ = symmetry.mo_labels(mol, sym, C, store["mo_energy"])
    assert [o["label"] for o in res["molecule"]["orbitals"]] == lab


def test_spherical_atom_fragment(h2o):
    st, symbols, W, sym, res, store, so = h2o
    O = res["fragments"][0]
    assert O["spherical"] and O["converged"] and O["config"] == [4, 4, 0, 0]
    p = [o for o in O["orbitals"] if o["atomic"] == "2p"]
    assert len(p) == 3
    assert max(o["energy_ev"] for o in p) - min(o["energy_ev"] for o in p) < 1e-6
    assert all(abs(o["occupation"] - 4 / 3) < 1e-6 for o in p)
    assert abs(sum(o["occupation"] for o in O["orbitals"]) - 8) < 1e-5
    # the degenerate p set was rotated into b1, a1, b2 of C2v
    assert sorted(o["irrep"] for o in p) == ["a1", "b1", "b2"]


def test_atom_config_rules():
    assert fr.atom_config("Ti", 4)[0] == [6, 12, 0, 0]
    assert fr.atom_config("Fe", 2) == ([6, 12, 6, 0], "ligand_field")
    assert fr.atom_config("Cr", 0) == ([6, 12, 6, 0], "ligand_field")       # Cr(0) d6, 4s empty
    assert fr.atom_config("O", 0) == ([4, 4, 0, 0], "aufbau")
    assert fr.atom_config("Cl", -1) == ([6, 12, 0, 0], "aufbau")
    assert fr.d_count("Ti", 4) == 0 and fr.d_count("Co", 3) == 6 and fr.d_count("Ni", 0) == 10
    assert fr.d_count("Ti", 5) is None and fr.d_count("C", 0) is None
    for el, q in (("Ti", 4), ("Pt", 2), ("Mo", 0), ("O", -2), ("Xe", 0)):
        cfg, _ = fr.atom_config(el, q)
        assert sum(cfg) == xyzio.Z_OF[el] - q


# ------------------------------------------------------------- C2H4 = CH2 + CH2

@pytest.mark.parametrize("spin", [0, 2])
def test_ethylene_pi(spin):
    """Singlet CH2 (RHF, closed shell: the default of the dialog) or triplet CH2 (ROHF, the
    textbook σ¹π¹ picture). Either way the π orbital is 0.5 + 0.5 by the inversion symmetry
    that swaps the fragments; its leading fragment orbital on each side is ≈ 0.495."""
    st = settings(theory="hf", basis="def2-svp")
    symbols, W, pg, sym = prepare("C2H4")
    a = [0] + [i for i in range(len(symbols)) if symbols[i] == "H"
               and np.linalg.norm(W[i] - W[0]) < 1.3]
    b = [i for i in range(len(symbols)) if i not in a]
    _, _, _, res, store, _ = _run("C2H4", st, [{"atoms": a, "charge": 0, "spin": spin},
                                              {"atoms": b, "charge": 0, "spin": spin}])
    assert res["sum_rule_max_dev"] < 1e-10
    pi = res["molecule"]["orbitals"][res["homo"]["index"] - 1]
    assert abs(pi["fragment_weights"][0] - 0.5) < 1e-6 and abs(pi["fragment_weights"][1] - 0.5) < 1e-6
    ls = sorted(_links(res, pi["index"]), key=lambda l: -l["weight"])
    assert {ls[0]["fragment"], ls[1]["fragment"]} == {0, 1}
    assert abs(ls[0]["weight"] - 0.495) < 0.02 and abs(ls[0]["weight"] - ls[1]["weight"]) < 1e-6
    # each CH2 is moved onto the other by some operations: no D2h labels for its orbitals
    assert not res["fragments"][0]["symmetric"]
    assert all(o["label"] == "" for o in res["fragments"][0]["orbitals"])
    if spin:
        assert all(f["converged"] for f in res["fragments"])
        assert sum(1 for o in res["fragments"][0]["orbitals"] if o["occupation"] == 1.0) == 2


def test_hooks_reach_fragments():
    """Registered mean-field hooks (solvent, …) run for the fragment SCFs too: in water (PCM) the
    ions Li⁺ and F⁻ of LiF are stabilised (a large Born-type energy); the composition stays exact.
    (A neutral spherical atom feels almost nothing: its potential outside the cavity is ~0.)"""
    if "solvent" not in options.setting_keys():
        pytest.skip("solvent setting not registered")
    atoms = (["Li", "F"], np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.56]]))
    frags = [{"atoms": [0], "charge": 1, "spin": 0}, {"atoms": [1], "charge": -1, "spin": 0}]
    r_gas = _run(atoms, settings(theory="hf", basis="sto-3g"), frags)[3]
    r_wat = _run(atoms, settings(theory="hf", basis="sto-3g", solvent="water"), frags)[3]
    assert r_wat["sum_rule_max_dev"] < 1e-10
    for g, w in zip(r_gas["fragments"], r_wat["fragments"]):
        assert w["converged"] and g["converged"]
        assert w["e_tot_ha"] < g["e_tot_ha"] - 0.02      # ions are stabilised by the solvent


# ------------------------------------------------------------- group theory of d

def test_d_irreps_from_characters():
    cases = {
        "SF6": {"eg": 1, "t2g": 1},      # Oh
        "CH4": {"e": 1, "t2": 1},        # Td
        "XeF4": None,                    # D4h, checked below by dimension
        "H2O": {"a1": 2, "a2": 1, "b1": 1, "b2": 1},
        "NH3": {"a1": 1, "e": 2},
    }
    for name, want in cases.items():
        symbols, W, pg, sym = prepare(name)
        got = lf.d_irreps(sym)
        info = symmetry.table_info(sym)
        dims = dict(zip(info["irreps"], info["dims"]))
        assert sum(n * dims[k] for k, n in got.items()) == 5
        if want is not None:
            assert got == want, (name, got)
        else:
            assert sorted(got.values()) == [1, 1, 1, 1] and sum(dims[k] for k in got) == 5
            assert sum(1 for k in got if dims[k] == 2) == 1
        # agrees with the quadratic functions of function_irreps (minus the s-like x2+y2+z2)
        q = symmetry.function_irreps(sym)["quadratic"]
        n_quad = {k: len(v) // dims[k] for k, v in q.items()}
        tot = info["irreps"][0]
        n_quad[tot] -= 1
        assert {k: v for k, v in n_quad.items() if v} == got
    assert lf.d_irreps({"kind": "c1"}) == {"a": 5}


def test_select_window_and_delta_rules():
    """Level selection ignores diffuse-basis levels far above the LUMO (Cr(CO)6 at def2-SVP has a
    5t2g at LUMO + 21 eV with more Löwdin d weight than the occupied 2t2g), and the Δ rules."""
    def lv(irr, e, orbs):
        return {"irrep": irr, "energy_ev": e, "orbitals": orbs}
    levels = [lv("t2g", -7.0, [1, 2, 3]), lv("t1u", -1.5, [4, 5, 6]), lv("eg", 0.4, [7, 8]),
              lv("t2g", 1.0, [9, 10, 11]), lv("t2g", 19.4, [12, 13, 14])]
    dw = [0.63] * 3 + [0.0] * 3 + [0.66] * 2 + [0.05] * 3 + [0.70] * 3
    idx, how, _ = lf._select(levels, dw, {"t2g": 1, "eg": 1}, -7.0, -1.5)
    assert how == "irreps" and idx == [0, 2]
    idx, how, _ = lf._select(levels, dw, {"t2g": 1, "eg": 1}, -7.0, None)   # no upper bound: the wrong one
    assert idx == [2, 4]
    # Δ by the sets, with its sign (Fixes 1, F3)
    def dl(e, deg, irr, first=1):
        return {"energy_ev": e, "degeneracy": deg, "label_irrep": irr, "irrep": irr,
                "orbitals": list(range(first, first + deg))}

    def classes(levels, pg, cn=6):
        return lf._classes(levels, pg, cn, "irreps", None, lf._shape(cn, False))

    lv = [dl(1.0, 3, "t2g"), dl(3.5, 2, "eg", 4)]
    d = lf._delta(lv, "Oh", 6, False, *classes(lv, "Oh"))
    assert d["label"] == "Δo" and d["kind"] == "sets" and abs(d["ev"] - 2.5) < 1e-12 and not d["inverted"]
    assert (d["lower_name"], d["upper_name"]) == ("t2g", "eg") and d["text"] == "Δo = ε（eg）− ε（t2g）"
    lv = [dl(1.0, 2, "e"), dl(1.8, 3, "t2", 3)]
    d = lf._delta(lv, "Td", 4, False, *classes(lv, "Td", 4))
    assert d["label"] == "Δt" and abs(d["ev"] - 0.8) < 1e-12 and not d["inverted"]
    # [ZnCl4]2− at HF: e above t2 -> Δt = ε(t2) − ε(e) < 0, flagged (not "upper − lower" > 0)
    lv = [dl(-12.678, 3, "t2"), dl(-12.654, 2, "e", 4)]
    d = lf._delta(lv, "Td", 4, False, *classes(lv, "Td", 4))
    assert d["inverted"] and abs(d["ev"] + 0.024) < 1e-12 and (d["lower_name"], d["upper_name"]) == ("e", "t2")
    lv = [dl(1.0, 2, "eg"), dl(3.0, 3, "t2g", 3)]       # the same in Oh
    d = lf._delta(lv, "Oh", 6, False, *classes(lv, "Oh"))
    assert d["inverted"] and abs(d["ev"] + 2.0) < 1e-12
    # tetragonal octahedron (D4h, CN 6): (a1g + b1g) − (b2g + eg), degeneracy-weighted
    lv = [dl(0.0, 2, "eg"), dl(0.2, 1, "b2g", 3), dl(2.0, 1, "a1g", 4), dl(3.0, 1, "b1g", 5)]
    d = lf._delta(lv, "D4h", 6, False, *classes(lv, "D4h"))
    assert abs(d["ev"] - ((2.0 + 3.0) / 2 - (0.0 * 2 + 0.2) / 3)) < 1e-12 and d["upper_name"] == "a1g + b1g"
    # square planar D4h: Δ = ε(b1g) − ε(b2g) by name ([PdCl4]2−: a1g lies between, not used)
    lv = [dl(-0.797, 1, "b2g"), dl(0.275, 2, "eg", 2), dl(2.346, 1, "a1g", 4), dl(6.760, 1, "b1g", 5)]
    d = lf._delta(lv, "D4h", 4, True, None, None)
    assert d["kind"] == "d4h" and abs(d["ev"] - (6.760 + 0.797)) < 1e-12 and d["lower_name"] == "b2g"
    # another shape: the top gap, named as an estimate
    d = lf._delta([dl(0.0, 2, "e'"), dl(1.0, 2, "e''", 3), dl(3.0, 1, "a1'", 5)], "D3h", 5, False)
    assert d["kind"] == "top" and abs(d["ev"] - 2.0) < 1e-12 and "目安" in d["text"]


def test_d_shapes_against_pyscf():
    """The tensors of the d functions match PySCF's AO order and signs; d(z²) / d(x²−y²) are 'diagonal'
    in the bond frame of an octahedron and in the S4 frame of a tetrahedron, whatever the orientation."""
    from pyscf import gto
    mol = gto.M(atom="Ti 0 0 0", basis={"Ti": gto.basis.parse("Ti D\n 1.0 1.0")}, charge=4, verbose=0)
    pts = np.random.default_rng(1).normal(size=(300, 3)) * 0.7
    v = mol.eval_gto("GTOval", pts)
    r = pts / np.linalg.norm(pts, axis=1)[:, None]
    ang = np.einsum("kab,pa,pb->pk", lf.D_TENSORS, r, r)          # r̂ᵀ B_k r̂
    rad = v[:, 2] / ang[:, 2]                                       # the common radial part
    assert np.abs(v - ang * rad[:, None]).max() < 1e-10 * np.abs(v).max()
    assert np.allclose(np.einsum("kab,lab->kl", lf.D_TENSORS, lf.D_TENSORS), np.eye(5))
    rng = np.random.default_rng(3)
    from conftest import random_rotation
    for _ in range(3):
        R = random_rotation(rng)
        oc = np.vstack([np.zeros(3), np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]) * 2.0]) @ R.T
        F = lf.ligand_frame(oc, 0, list(range(1, 7)), "oct")
        # the five d functions of the rotated frame, written in the lab AOs: rows of B rotated back
        lab = np.array([[np.einsum("ab,ab", lf.D_TENSORS[m], R @ lf.D_TENSORS[k] @ R.T) for k in range(5)] for m in range(5)])
        fr_ = lf.diagonal_fraction(lab, F)
        assert np.allclose(fr_, [0, 0, 1, 0, 1], atol=1e-10)
        tc = np.vstack([np.zeros(3), np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]]) * 1.3]) @ R.T
        F = lf.ligand_frame(tc, 0, [1, 2, 3, 4], "tet")
        assert F is not None and np.allclose(lf.diagonal_fraction(lab, F), [0, 0, 1, 0, 1], atol=1e-10)
    assert lf.ligand_frame(np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0], [1.4, 1.4, 0], [0, 0, 2], [0, 0, -2], [-2, 0, 0]], float),
                           0, [1, 2, 3, 4, 5, 6], "oct") is None


def test_open_shell_fragment_is_orientation_independent():
    """NH3 = N + H3 (2S = 1): the half-filled e of H3 gets averaged occupation (Fixes 1, F6), so the fragment
    energy, levels, labels and the level-block composition are the same in three orientations."""
    from conftest import random_rotation
    S = ["N", "H", "H", "H"]
    X0 = np.array([[0, 0, 0.0], [0.94, 0, 0.38], [-0.47, 0.814, 0.38], [-0.47, -0.814, 0.38]])
    st = settings(theory="hf", basis="def2-svp")
    frags = [{"atoms": [0], "charge": 0, "spin": 3}, {"atoms": [1, 2, 3], "charge": 0, "spin": 1}]
    rng = np.random.default_rng(7)
    out = []
    for k in range(3):
        X = X0 if k == 0 else X0 @ random_rotation(rng).T + rng.normal(size=3)
        symbols, W, sym, res, store, _ = _run((S, X), st, frags)
        h3 = res["fragments"][1]
        av = h3["averaged"]
        assert (av["orbitals"], av["electrons"], av["ordinary_method"]) == (2, 1.0, "ROHF")
        # Fixes 2: the energy cost is computed (lowest ROHF after following instabilities), the same in
        # every orientation (0.14 Ha), and printed in the note
        assert abs(av["cost_ha"] - (h3["e_tot_ha"] - av["e_ordinary_ha"])) < 1e-12 and 0.135 < av["cost_ha"] < 0.145
        assert any(f"ROHF の解より {av['cost_ha']:.2f} Hartree" in n for n in res["notes"])
        lv = [(l["label"], len(l["orbitals"]), l["energy_ev"], l["electrons"]) for l in h3["levels"]]
        ml = res["molecule"]["levels"]
        off = len(res["fragments"][0]["orbitals"])
        blk = np.array([[store["W"][np.ix_([off + i - 1 for i in fl["orbitals"]], [i - 1 for i in m["orbitals"]])].sum()
                         for m in ml] for fl in h3["levels"]])
        out.append((h3["e_tot_ha"], lv, blk))
        assert any("均等に分けた" in n for n in res["notes"])
    assert out[0][1][1][:2] == ("1e", 2) and out[0][1][1][3] == 1          # the e level: 0.5 + 0.5 electrons
    for e, lv, blk in out[1:]:
        assert abs(e - out[0][0]) < 1e-9
        assert [x[:2] for x in lv] == [x[:2] for x in out[0][1]]
        assert max(abs(a[2] - b[2]) for a, b in zip(lv, out[0][1])) < 1e-6
        assert np.abs(blk - out[0][2]).max() < 1e-8
    # a closed shell without a partly filled set is the ordinary RHF; singlet O2 in CO2 is averaged
    symbols, W, sym, res, store, _ = _run((["C", "O", "O"], np.array([[0, 0, 0.0], [0, 0, 1.16], [0, 0, -1.16]])), st,
                                          [{"atoms": [0], "charge": 0, "spin": 2}, {"atoms": [1, 2], "charge": 0, "spin": 0}])
    o2 = res["fragments"][1]
    assert (o2["averaged"]["orbitals"], o2["averaged"]["electrons"]) == (2, 2.0) and o2["averaged"]["cost_ha"] > 0
    pig = [o for o in o2["orbitals"] if o["irrep"] == "πg" and o["occupation"] > 0]
    assert len(pig) == 2 and all(abs(o["occupation"] - 1.0) < 1e-9 for o in pig)
    from pyscf import scf
    symbols, W, sym, res, store, _ = _run("H2O", st, [{"atoms": [0], "charge": 0, "spin": 0},
                                                      {"atoms": [1, 2], "charge": 0, "spin": 0}])
    h2 = res["fragments"][1]
    ref = scf.RHF(fr.calc.build_mol(["H", "H"], W[[1, 2]], dict(st, charge=0, spin=0)))
    ref.verbose = 0
    assert h2["averaged"] is None and abs(ref.kernel() - h2["e_tot_ha"]) < 1e-8


def test_fragment_checks():
    st = settings(theory="hf", basis="sto-3g")
    symbols = ["O", "H", "H"]
    ok = [{"atoms": [0], "charge": 0, "spin": 0}, {"atoms": [1, 2], "charge": 0, "spin": 0}]
    assert fr.check_fragments(symbols, st, ok)[1]["atoms"] == [1, 2]
    bad = [
        ([{"atoms": [0], "charge": 0, "spin": 0}, {"atoms": [1], "charge": 0, "spin": 1}], "bad_fragment"),
        ([{"atoms": [0, 1], "charge": 0, "spin": 1}, {"atoms": [1, 2], "charge": 0, "spin": 0}], "bad_fragment"),
        ([{"atoms": [0], "charge": 1, "spin": 1}, {"atoms": [1, 2], "charge": 0, "spin": 0}], "bad_fragment_charge"),
        ([{"atoms": [0], "charge": 0, "spin": 1}, {"atoms": [1, 2], "charge": 0, "spin": 0}], "bad_fragment_spin"),
        ([{"atoms": [0], "charge": 0, "spin": 0}], "bad_fragment"),
        ([{"atoms": [0], "charge": 0.5, "spin": 0}, {"atoms": [1, 2], "charge": 0, "spin": 0}], "bad_fragment"),
        ([{"atoms": [], "charge": 0, "spin": 0}, {"atoms": [0, 1, 2], "charge": 0, "spin": 0}], "bad_fragment"),
    ]
    for frags, code in bad:
        with pytest.raises(fr.FragmentError) as e:
            fr.check_fragments(symbols, st, frags)
        assert e.value.code == code and e.value.message.endswith("．")


def test_guess_rules():
    # [TiF6]2-: six fluorides -1 -> Ti4+, d0
    S, X = _octa("Ti", "F", 1.87)
    g = fr.guess(S, X, -2, 0)
    assert g["preset"] == "metal" and g["charges_known"]
    assert [f["charge"] for f in g["fragments"]] == [4, -6] and g["fragments"][0]["d_count"] == 0
    assert g["fragments"][1]["name"] == "F6"
    # Cr(CO)6: neutral CO -> Cr(0), d6; name (CO)6
    S, X = ["Cr"], [[0.0, 0.0, 0.0]]
    for v in ([1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]):
        S += ["C", "O"]
        X += [[1.92 * c for c in v], [3.07 * c for c in v]]
    g = fr.guess(S, np.array(X), 0, 0)
    assert [f["charge"] for f in g["fragments"]] == [0, 0] and g["fragments"][0]["d_count"] == 6
    assert g["fragments"][1]["name"] == "(CO)6" and {l["formula"] for l in g["ligands"]} == {"CO"}
    # an unknown ligand (N alone, "nitride"?) -> ask
    g = fr.guess(["Ti", "N"], np.array([[0, 0, 0], [0, 0, 1.6]], float), 0, 0)
    assert g["ligands"][0]["charge"] is None and not g["charges_known"]
    # no metal: the heaviest atom + the rest
    g = fr.guess(["O", "H", "H"], np.array([[0, 0, 0], [0.76, 0.59, 0], [-0.76, 0.59, 0]]), 0, 0)
    assert g["preset"] == "split" and g["fragments"][0]["atoms"] == [0] and g["fragments"][1]["name"] == "H2"


# --------------------------------------------------------------------- HTTP

def test_http_h2o_routes_and_refusals(server):
    st, r = server.post("/api/structure", {"example": "H2O"})
    assert st == 200
    hf = {"theory": "hf", "basis": "sto-3g"}
    frags = [{"atoms": [0], "charge": 0, "spin": 0}, {"atoms": [1, 2], "charge": 0, "spin": 0}]
    # no SCF yet: the ligand-field route says so; the guess works from the geometry
    st, r = server.get("/api/ligandfield")
    assert st == 404 and r["error"]["code"] == "no_result"
    st, g = server.get("/api/fragdiagram/guess")
    assert st == 200 and g["preset"] == "split" and g["fragments"][0]["atoms"] == [0]
    # refusals
    for body, code in (
        ({"fragments": frags[:1]}, "bad_fragment"),
        ({"fragments": [frags[0], {"atoms": [1], "charge": 0, "spin": 1}]}, "bad_fragment"),
        ({"fragments": [dict(frags[0], charge=1, spin=1), frags[1]]}, "bad_fragment_charge"),
        ({"fragments": [dict(frags[0], charge=1), frags[1]]}, "bad_fragment_spin"),
    ):
        st, r = server.post("/api/jobs", {"kind": "fragdiagram", "settings": hf, "options": body})
        assert st == 400 and r["error"]["code"] == code, r
    st, r = server.post("/api/jobs", {"kind": "fragdiagram", "settings": dict(hf, method="unrestricted"),
                                      "options": {"fragments": frags}})
    assert st == 400 and r["error"]["code"] == "needs_restricted"
    # without ① the job computes the SCF itself and stores it as the ① result
    j = server.run_job("fragdiagram", hf, {"fragments": frags})
    assert j["status"] == "done", j
    res = j["result"]["fragdiagram"]
    assert j["result"]["scf"] is not None and res["reused_scf"] is False
    assert len(res["fragments"]) == 2 and res["revision"] is not None
    st, s = server.get("/api/state")
    assert s["results"]["fragdiagram"]["id"] == res["id"] and s["results"]["scf"]["homo"]["label"] == "1b1"
    assert "W" not in s["results"]["fragdiagram"]
    # a second run reuses the stored SCF
    j = server.run_job("fragdiagram", hf, {"fragments": frags})
    assert j["status"] == "done" and j["result"]["fragdiagram"]["reused_scf"] is True
    assert j["result"]["scf"] is None
    # cubes: the molecular orbital equals the one of /api/orbital; a fragment orbital works
    homo = s["results"]["scf"]["homo"]["index"]
    st, a = server.get(f"/api/fragdiagram/cube?column=M&index={homo}&points=40", text=True)
    st2, b = server.get(f"/api/orbital?channel=restricted&index={homo}&points=40", text=True)
    assert st == 200 and st2 == 200
    va = np.array(" ".join(a.splitlines()[6 + 3:]).split(), float)
    vb = np.array(" ".join(b.splitlines()[6 + 3:]).split(), float)
    assert va.shape == vb.shape and np.abs(np.abs(va) - np.abs(vb)).max() < 1e-4
    st, c = server.get("/api/fragdiagram/cube?column=A&index=3&points=40", text=True)
    assert st == 200 and "fragment A" in c.splitlines()[0]
    st, r = server.get("/api/fragdiagram/cube?column=B&index=99")
    assert st == 400 and r["error"]["code"] == "bad_options"
    st, r = server.get("/api/fragdiagram/cube?column=Q&index=1")
    assert st == 400
    # ligand field: no metal in water
    st, r = server.get("/api/ligandfield")
    assert st == 400 and r["error"]["code"] == "no_metal"
    # export
    st, r = server.post("/api/export", {"what": "fragdiagram_csv"})
    assert st == 200 and os.path.isfile(r["path"])
    with open(r["path"], encoding="utf-8") as f:
        text = f.read()
    assert text.startswith("column,index,label") and "\nA,1," in text and "\nM,5,1b1," in text
    # a new structure drops the result and its arrays
    server.post("/api/structure", {"example": "H2O"})
    st, r = server.get("/api/fragdiagram/cube?column=M&index=1")
    assert st == 404


def test_http_tif6_ligand_field(server):
    """[TiF6]2- (d0, Oh, Ti-F 1.87 A) at B3LYP/def2-SVP: the one transition-metal SCF of the suite."""
    S, X = _octa("Ti", "F", 1.87)
    st, r = server.post("/api/structure", {"text": _xyz(S, X, "TiF6"), "filename": "TiF6.xyz", "tolerance": 0.05})
    assert st == 200 and r["point_group"]["schoenflies"] == "Oh"
    b3 = {"theory": "dft", "xc": "b3lyp", "basis": "def2-svp", "charge": -2, "spin": 0}
    j = server.run_job("scf", b3)
    assert j["status"] == "done"
    scf = j["result"]
    st, lfd = server.get("/api/ligandfield")
    assert st == 200, lfd
    ch = lfd["channels"][0]
    assert lfd["metal"]["symbol"] == "Ti" and lfd["geometry"] == "正八面体" and lfd["coordination"] == 6
    assert [(lv["irrep"], lv["degeneracy"]) for lv in ch["levels"]] == [("t2g", 3), ("eg", 2)]
    assert ch["electrons"] == 0 and lfd["formal"] == {"charge": 4, "d_count": 0, "source": "guess", "ion": "Ti⁴⁺"}
    d = ch["delta"]
    assert d["label"] == "Δo" and d["kind"] == "sets" and 2.3 < d["ev"] < 3.1 and not d["inverted"]
    assert abs(d["cm1"] - d["ev"] * 8065.543937) < 1e-6 and len(lfd["cautions"]) == 4 and lfd["warnings"] == []
    # composition of the d levels: the Löwdin parts add up to 1; eg is σ, t2g is π (F2), by the d shape too
    for lv in ch["levels"]:
        c = lv["composition"]
        assert abs(c["metal_d"] + c["metal_sp"] + c["metal_other"] + c["ligand"] - 1) < 1e-10
        assert abs(c["metal_d"] - lv["d_weight_lowdin"]) < 1e-10
    t2g, eg = ch["levels"]
    assert t2g["composition"]["ligand_pi"] > 0.1 > t2g["composition"]["ligand_sigma"]
    assert eg["composition"]["ligand_sigma"] > 0.15 > eg["composition"]["ligand_pi"]
    assert t2g["eg_type"] < 1e-6 and eg["eg_type"] > 1 - 1e-6
    assert "π 型" in lfd["cautions"][3] and "σ 型" in lfd["cautions"][3]
    assert "気相" in lfd["cautions"][1] and "B3LYP" in lfd["cautions"][2]
    assert lfd["source"] == "lowdin" and all(0.6 < lv["d_weight"] < 1 for lv in ch["levels"])
    # independent route: Löwdin d weights with scipy's sqrtm, the five MOs with the most d in the window
    import scipy.linalg
    app = server.httpd.app
    a = app.session.arrays
    Sh = np.real(scipy.linalg.sqrtm(a["ovlp"]))
    C = a["mo_coeff"]["restricted"]
    e = a["mo_energy"]["restricted"] * calc.HARTREE_TO_EV
    dmask = (np.array(a["ao_atom"]) == 0) & (np.array(a["ao_l"]) == "d")
    dw = ((Sh @ C) ** 2)[dmask].sum(0)
    occ = a["mo_occ"]["restricted"]
    homo, lumo = e[occ > 1e-6].max(), e[occ <= 1e-6].min()
    win = np.where((e >= homo - 30) & (e <= lumo + 10))[0]     # diffuse 3d' levels lie at ~ +29 eV
    top = sorted(win[np.argsort(-dw[win])[:5]], key=lambda i: e[i])
    assert np.abs(dw[top] - np.array(ch["d_weights"])[top]).max() < 1e-6     # rounded to 6 decimals
    assert abs((e[top[3:]].mean() - e[top[:3]].mean()) - d["ev"]) < 1e-6
    # the fragment job (reuses ①) gives the Ti4+ d shell as t2g + eg, and the route then uses it
    frags = [{"atoms": [0], "charge": 4, "spin": 0}, {"atoms": list(range(1, 7)), "charge": -6, "spin": 0}]
    j = server.run_job("fragdiagram", b3, {"fragments": frags})
    assert j["status"] == "done", j
    res = j["result"]["fragdiagram"]
    assert res["reused_scf"] and res["sum_rule_max_dev"] < 1e-10
    ti = res["fragments"][0]
    d3 = [o for o in ti["orbitals"] if o["atomic"] == "3d"]
    assert sorted(o["irrep"] for o in d3) == ["eg", "eg", "t2g", "t2g", "t2g"]
    assert ti["d_count"] == 0 and ti["label"] == "Ti⁴⁺" and res["fragments"][1]["label"] == "F₆⁶⁻"
    assert res["molecule"]["name"] == "[TiF₆]²⁻"
    # display shift (F5): the shifted Ti4+ 3d lies among the d levels of the complex; the composition
    # is not touched (sum rule above); the notes say why and that weights can leave 0..100 %
    e3d = d3[0]["energy_ev"] + ti["display_shift_ev"]
    assert d3[0]["energy_ev"] < -30 and ti["display_shift_ev"] > 30
    assert ch["levels"][0]["energy_ev"] - 2 < e3d < ch["levels"][1]["energy_ev"] + 2
    assert res["fragments"][1]["display_shift_ev"] < -10
    assert any("ずらして" in n for n in res["notes"]) and any("Mulliken 型" in n for n in res["notes"])
    st, lf2 = server.get("/api/ligandfield")
    assert lf2["source"] == "fragment" and lf2["formal"]["source"] == "fragment"
    lv2 = lf2["channels"][0]["levels"]
    assert [lv["orbitals"] for lv in lv2] == [lv["orbitals"] for lv in ch["levels"]]
    # the fragment d weight of t2g = the Ti 3d (t2g) links of that MO
    i = lv2[0]["orbitals"][0]
    w3d = sum(l["weight"] for l in res["links"] if l["mo"] == i and l["fragment"] == 0
              and ti["orbitals"][l["orbital"] - 1]["atomic"] == "3d")
    assert abs(w3d - lv2[0]["d_weight"]) < 0.01     # links omit W < 0.01 (and W can be slightly negative)
    st, r = server.post("/api/export", {"what": "ligandfield_csv"})
    assert st == 200 and os.path.isfile(r["path"])
    with open(r["path"], encoding="utf-8") as f:
        text = f.read()
    assert "restricted,2t2g,t2g,t," in text and "Δo = e(eg) - e(t2g)" in text
    # unrestricted SCF: the splitting view shows α and β; the fragment job is refused
    assert scf["channels"] == ["restricted"]


def test_http_open_shell_and_inverted_cautions(server):
    """Fixes 1, F1 / F3 / F4 at HF/def2-SVP: [CrF6]3− UHF shows α and β side by side and says that
    neither is the Δ of ligand-field theory (Fixes 2, N2), ROHF names the Fock convention, [ZnCl4]2− keeps a negative
    Δt with a warning and the d¹⁰ remark; with a solvent the gas-phase sentence is replaced."""
    S, X = _octa("Cr", "F", 1.93)
    st, r = server.post("/api/structure", {"text": _xyz(S, X, "CrF6"), "filename": "CrF6.xyz", "tolerance": 0.05})
    hf = {"theory": "hf", "basis": "def2-svp", "charge": -3, "spin": 3}
    assert server.run_job("scf", dict(hf, method="unrestricted"))["status"] == "done"
    st, d = server.get("/api/ligandfield")
    assert st == 200 and d["unrestricted"] and "ligand_field_channel" not in d
    a, b = d["channels"]
    assert (a["target_electrons"], b["target_electrons"]) == (3, 0) and a["count_matched"] and b["count_matched"]
    assert a["delta"]["lower_electrons"] == 3 and a["delta"]["upper_electrons"] == 0 and a["delta"]["ev"] > 20
    assert b["delta"]["lower_electrons"] == 0 and b["delta"]["upper_electrons"] == 0 and 0.5 < b["delta"]["ev"] < 2
    c1 = d["cautions"][0]
    assert "α と β の値を並べて" in c1 and "交換" in c1 and "⑥ 励起状態" in c1
    assert "八面体の d³" in c1 and "田辺–菅野" not in c1      # SG: the d³ relation only where it holds
    assert "どちらの値も配位子場理論の Δ ではありません" in c1 and "仮想軌道" in c1 and "近い" not in c1
    assert "この Δo =" not in c1 and c1.count("Δo =") == 2
    assert server.run_job("scf", dict(hf, method="restricted"))["status"] == "done"
    st, d = server.get("/api/ligandfield")
    assert not d["unrestricted"] and "ROHF" in d["cautions"][0] and "Roothaan" in d["cautions"][0]
    # [ZnCl4]2−: e above t2 at HF
    T = np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]]) / np.sqrt(3)
    S = ["Zn"] + ["Cl"] * 4
    X = np.vstack([np.zeros(3), 2.29 * T])
    server.post("/api/structure", {"text": _xyz(S, X, "ZnCl4"), "filename": "ZnCl4.xyz", "tolerance": 0.05})
    assert server.run_job("scf", {"theory": "hf", "basis": "def2-svp", "charge": -2, "spin": 0})["status"] == "done"
    st, d = server.get("/api/ligandfield")
    x = d["channels"][0]["delta"]
    assert x["label"] == "Δt" and x["inverted"] and -0.05 < x["ev"] < 0 and (x["lower_name"], x["upper_name"]) == ("e", "t2")
    assert any("逆" in w for w in d["warnings"]) and any("d¹⁰" in w for w in d["warnings"])
    assert "気相" in d["cautions"][1] and "Hartree–Fock では空軌道" in d["cautions"][2]


def test_select_by_formal_count():
    """Fixes 2, N1: the d levels must hold the formal dⁿ electrons. [AuCl4]− (B3LYP/def2-SVP numbers):
    the filled σ-bonding b1g has more d (0.557) than the empty σ* b1g (0.392); d⁸ takes the σ*,
    the bonding one is reported as the partner; with no choice that fits, nothing is matched."""
    def lv(irr, e, orbs):
        return {"irrep": irr, "energy_ev": e, "orbitals": orbs}
    levels = [lv("b1g", -8.476, [1]), lv("b2g", -8.071, [2]), lv("eg", -7.068, [3, 4]), lv("a1g", -5.331, [5]),
              lv("b1g", 0.659, [6]), lv("eg", 1.5, [7, 8])]
    dw = [0.557, 0.816, 0.861, 0.861, 0.606, 0.392, 0.05, 0.05]
    occ = [2, 2, 2, 2, 2, 0, 0, 0]
    exp = {"a1g": 1, "b1g": 1, "b2g": 1, "eg": 1}
    idx, how, info = lf._select(levels, dw, exp, -5.331, 0.659)            # no formal count: by weight
    assert idx == [0, 1, 2, 3] and info["matched"] is None
    idx, how, info = lf._select(levels, dw, exp, -5.331, 0.659, occ, 8)
    assert how == "irreps" and info["matched"] and idx == [1, 2, 3, 4]
    assert lf._partners(levels, dw, idx, info["by_weight"], occ) == [(4, 0)]
    # d⁶ cannot be held by these levels (only 0, 2, 4, … with the σ* empty or 10 with all filled ones)
    idx, how, info = lf._select(levels, dw, exp, -5.331, 0.659, occ, 7)
    assert info["matched"] is False and idx == info["by_weight"]
    # a level with less d than MIN_D is never taken to make the count fit
    dw2 = list(dw)
    dw2[5] = 0.14
    assert lf._select(levels, dw2, exp, -5.331, 0.659, occ, 8)[2]["matched"] is False
    # electrons per spin from dⁿ and 2S
    f = {"d_count": 3}
    assert lf._targets(f, 3, ["alpha", "beta"]) == {"alpha": 3, "beta": 0}
    assert lf._targets({"d_count": 9}, 1, ["alpha", "beta"]) == {"alpha": 5, "beta": 4}
    assert lf._targets({"d_count": 8}, 0, ["restricted"]) == {"restricted": 8}
    assert lf._targets({"d_count": 2}, 4, ["alpha", "beta"]) == {}
    assert lf._targets({"d_count": None}, 0, ["restricted"]) == {}


def test_http_inverted_ligand_field(server):
    """Fixes 2, N1 at B3LYP/def2-SVP: [AuCl4]− d⁸ takes the empty σ* b1g (Δ = 8.73 eV, not −0.41 eV),
    names the filled σ-bonding b1g with more d as its partner and explains the inverted ligand field;
    [AuCl4]⁰ (UKS, 2S = 1, formally Au⁴⁺ d⁷) has a β channel that no choice of d levels fits: no Δ there."""
    S = ["Au"] + ["Cl"] * 4
    X = np.array([[0, 0, 0], [2.29, 0, 0], [-2.29, 0, 0], [0, 2.29, 0], [0, -2.29, 0]], float)
    server.post("/api/structure", {"text": _xyz(S, X, "AuCl4"), "filename": "AuCl4.xyz", "tolerance": 0.05})
    b3 = {"theory": "dft", "xc": "b3lyp", "basis": "def2-svp"}
    assert server.run_job("scf", dict(b3, charge=-1, spin=0))["status"] == "done"
    st, d = server.get("/api/ligandfield")
    c = d["channels"][0]
    assert d["formal"]["d_count"] == 8 and c["target_electrons"] == 8 and c["count_matched"] and c["electrons"] == 8
    x = c["delta"]
    assert x["kind"] == "d4h" and abs(x["ev"] - 8.7295) < 2e-3 and not x["inverted"] and x["upper_electrons"] == 0
    b1g = next(lv for lv in c["levels"] if lv["irrep"] == "b1g")
    p = b1g["partner"]
    assert b1g["electrons"] == 0 and abs(b1g["d_weight"] - 0.392) < 2e-3
    assert p["electrons"] == 2 and abs(p["d_weight"] - 0.557) < 2e-3 and p["energy_ev"] < b1g["energy_ev"]
    assert len(c["covalent"]) == 1
    w = [t for t in d["warnings"] if "逆転した配位子場" in t]
    assert len(w) == 1 and "d 56 %" in w[0] and "d 39 %" in w[0] and "Au³⁺ の d⁸" in w[0] and "共有結合" in w[0]
    assert not any("逆です" in t for t in d["warnings"])
    st, r = server.post("/api/export", {"what": "ligandfield_csv"})
    with open(r["path"], encoding="utf-8") as f:
        assert "more d in MO" in f.read()
    assert server.run_job("scf", dict(b3, charge=0, spin=1, method="unrestricted"))["status"] == "done"
    st, d = server.get("/api/ligandfield")
    a, b = d["channels"]
    assert (a["target_electrons"], b["target_electrons"]) == (4, 3)
    # SG (SV_SL V2-a): one d shell, so α's Δ is withheld too when β has no consistent choice
    assert a["count_matched"] and a["delta"] is None and a["delta_withheld"]
    assert b["count_matched"] is False and b["delta"] is None
    assert any("β スピン: d の割合が大きい準位をどう選んでも" in t and "Δ は示しません" in t
               and "合うほうのスピンの Δ も示しません" in t for t in d["warnings"])
    assert "Δ は示していません" in d["cautions"][0] and "田辺–菅野" in d["cautions"][0]   # Au⁴⁺ d⁷, square planar


def test_octahedral_shell_in_lower_point_group(server):
    """Fixes 3: the [Co(NH3)6]3+ sample is S6 (staggered NH3), its first shell is a regular octahedron.
    The page says so (not 「正八面体」 with Oh), the d levels carry the S6 labels (t2g -> ag + eg,
    eg -> eg), Δo is the barycentre of the eg-derived pair minus that of the three t2g-derived levels,
    and the small splitting inside the t2g-derived set is stated. Unit checks of the shell test first."""
    S = ["Co"] + ["N"] * 6
    X = np.array([[0, 0, 0], [2, 0, 0], [-2, 0, 0], [0, 2, 0], [0, -2, 0], [0, 0, 2], [0, 0, -2]], float)
    assert lf.octahedral_shell(X, 0, list(range(1, 7)))
    Y = X.copy()
    Y[5:] *= 1.2                                            # tetragonal elongation: no longer a regular shell
    assert not lf.octahedral_shell(Y, 0, list(range(1, 7)))
    assert lf.geometry_class("Oh", 6, False, True) == "正八面体"
    assert lf.geometry_class("S6", 6, False, True) == "八面体配位（配位原子は正八面体の位置）"
    assert lf.geometry_class("D4h", 6, False, False) == "正方形の方向にひずんだ八面体"
    def dl(e, deg, irr, first):
        return {"energy_ev": e, "degeneracy": deg, "label_irrep": irr, "irrep": irr, "orbitals": list(range(first, first + deg))}
    lv = [dl(-24.811, 2, "eg", 1), dl(-24.810, 1, "ag", 3), dl(2.259, 2, "eg", 4)]
    cls = [["t", "t"], ["t"], ["e", "e"]]
    d = lf._delta(lv, "S6", 6, False, cls, "shape", True)
    assert d["kind"] == "sets" and d["label"] == "Δo" and (d["lower_name"], d["upper_name"]) == ("t2g 由来", "eg 由来")
    assert abs(d["ev"] - (2.259 - (2 * -24.811 - 24.810) / 3)) < 1e-12 and abs(d["lower_spread_ev"] - 0.001) < 1e-9
    assert d["text"].startswith("Δo（平均） = ε（eg 由来の 2 個の平均）− ε（t2g 由来の 3 個の平均）")
    assert "点群は S₆" in d["text"] and "t2g は eg + ag（0.001 eV の幅に分裂）" in d["text"] and "eg は eg " in d["text"]
    # the sample, HF/STO-3G (the sample settings)
    st, r = server.post("/api/structure", {"example": "CoNH36_3plus"})
    assert st == 200 and r["point_group"]["schoenflies"] == "S6"
    assert server.run_job("scf", {"theory": "hf", "basis": "sto-3g", "charge": 3, "spin": 0})["status"] == "done"
    st, d = server.get("/api/ligandfield")
    assert st == 200 and d["octahedral_shell"] and d["geometry"] == "八面体配位（配位原子は正八面体の位置）"
    c = d["channels"][0]
    assert c["selection"] == "irreps" and c["count_matched"] and c["electrons"] == 6
    assert sorted((lv["irrep"], lv["degeneracy"], lv["parent"]) for lv in c["levels"]) == \
        [("ag", 1, "t2g"), ("eg", 2, "eg"), ("eg", 2, "t2g")]
    x = c["delta"]
    t = [lv for lv in c["levels"] if lv["parent"] == "t2g"]
    e = [lv for lv in c["levels"] if lv["parent"] == "eg"]
    bt = sum(lv["energy_ev"] * lv["degeneracy"] for lv in t) / 3
    assert abs(x["ev"] - (e[0]["energy_ev"] - bt)) < 1e-9 and "S₆" in x["text"] and x["lower_spread_ev"] < 0.05
    assert not any("Th" in n for n in d["notes"]) and d["warnings"] == []


def test_cautions_follow_the_settings():
    """F4: solvent, dispersion and the functional change the cautions (no SCF needed)."""
    def res(**st):
        return {"settings": dict({"charge": -2, "theory": "dft", "xc": "b3lyp"}, **st), "theory_label": "B3LYP"}
    gas = lf._caution_charge(res(), {"homo": {"energy_ev": 1.91}})
    assert "気相" in gas and "+1.91 eV と正" in gas and "溶媒" in gas
    wat = lf._caution_charge(res(solvent="water"), {"homo": {"energy_ev": -6.33}})
    assert "水" in wat and "PCM" in wat and "−6.33 eV" in wat and "気相（周り" not in wat
    m = lf._caution_method(res(dispersion="d3bj"), True)
    assert "B3LYP" in m and "D3(BJ)" in m and "補正なしと同じ" in m
    m = lf._caution_method(res(xc="wb97x", dispersion="d3bj"), True)
    assert "少し変わります" in m
    assert "Hartree–Fock では空軌道" in lf._caution_method(res(theory="hf"), False)
    assert "陽イオン" in lf._caution_charge(res(charge=3), {"homo": {"energy_ev": -20.0}})


def test_estimate_keys():
    """F7: with ① reused, the dialog's estimate is the fragment SCFs only (TiF6: 2.2 s measured)."""
    st = settings(theory="dft", xc="b3lyp", basis="def2-svp", charge=-2)
    cost, hint, t = options.cost_summary(115, 7, st)
    assert t["fragdiagram_reuse"] < 0.4 * t["fragdiagram"] and t["fragdiagram"] < 1.6 * t["scf"]
    assert t["fragdiagram_reuse"] < 0.6 * t["scf"]
