"""Crystals (stage SF): loading, the structure kind, settings, refusals, and the
three crystal jobs on diamond (gth-szv, 2x2x2) through the HTTP API."""

import os

import numpy as np
import pytest

from orbitus.engine import crystal_struct as cs

DIAMOND = {"crystal_xc": "lda", "crystal_basis": "gth-szv", "kmesh": 2, "ke_cutoff": "auto", "smearing": "auto"}

DISORDERED_CIF = """data_x
_cell_length_a 4.0
_cell_length_b 4.0
_cell_length_c 4.0
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_space_group_name_H-M 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Cu1 Cu 0 0 0 0.5
Au1 Au 0 0 0 0.5
"""


# ------------------------------------------------------------------ engine

@pytest.mark.parametrize("sid", [s["id"] for s in cs.sample_list()])
def test_samples_analyze(sid):
    with open(cs.sample_path(sid), encoding="utf-8") as f:
        text = f.read()
    lat, syms, frac = cs.parse(text, os.path.basename(cs.sample_path(sid)), None)
    prim, info = cs.analyze(lat, frac, syms)
    assert info["kind"] == "crystal"
    assert 1 <= info["natoms"] <= 4
    assert cs.check_cell(prim["symbols"], info) == [] or sid.startswith("crystal-H")
    sg = info["spacegroup"]["number"]
    expect = {"crystal-C": 227, "crystal-Si": 227, "crystal-Ge": 227, "crystal-GaAs": 216, "crystal-ZnS": 216,
              "crystal-NaCl": 225, "crystal-LiF": 225, "crystal-MgO": 225, "crystal-Al": 225}
    if sid in expect:
        assert sg == expect[sid]
        assert info["dimensionality"] == 3
    if sid == "crystal-graphene":
        assert info["dimensionality"] == 2 and info["periodic"] == [True, True, False]
    if sid.startswith("crystal-Hchain"):
        assert info["dimensionality"] == 1


def test_seekpath_fcc_and_chain():
    with open(cs.sample_path("crystal-Si"), encoding="utf-8") as f:
        lat, syms, frac = cs.parse(f.read(), "Si.cif", None)
    prim, info = cs.analyze(lat, frac, syms)
    p = cs.seekpath_path(prim["lattice"], prim["frac"], prim["symbols"], info["periodic"])
    assert p["same_lattice"]
    assert [t["label"] for t in p["ticks"]] == ["GAMMA", "X", "U|K", "GAMMA", "L", "W", "X"]
    with open(cs.sample_path("crystal-Hchain"), encoding="utf-8") as f:
        lat, syms, frac = cs.parse(f.read(), "H_chain.vasp", None)
    prim, info = cs.analyze(lat, frac, syms)
    p = cs.seekpath_path(prim["lattice"], prim["frac"], prim["symbols"], info["periodic"])
    assert [t["label"] for t in p["ticks"]] == ["GAMMA", "Z"]


def test_formula_is_the_reduced_composition_of_the_cell():
    """One H atom per cell is H, not H2 (pymatgen's rule for diatomic elements); the others are unchanged."""
    want = {"crystal-C": "C", "crystal-Si": "Si", "crystal-Ge": "Ge", "crystal-GaAs": "GaAs", "crystal-ZnS": "ZnS",
            "crystal-NaCl": "NaCl", "crystal-LiF": "LiF", "crystal-MgO": "MgO", "crystal-Al": "Al",
            "crystal-graphene": "C", "crystal-Hchain": "H", "crystal-Hchain2": "H2"}
    got = {}
    for e in cs.SAMPLES:
        p = cs.sample_path(e["id"])
        with open(p, encoding="utf-8") as f:
            lat, syms, frac = cs.parse(f.read(), p, None)
        got[e["id"]] = cs.formula_of(cs.analyze(lat, frac, syms)[0]["symbols"])
    assert got == want
    # the buttons of the sample list write the same formula as the header
    assert {e["id"]: e["formula"] for e in cs.sample_list()} == want
    assert cs.formula_of(["O"]) == "O" and cs.formula_of(["O", "O"]) == "O2" and cs.formula_of(["O", "Li"]) == "LiO"
    assert cs.formula_of(["O", "Ti", "O", "Ti", "O", "O"]) == "TiO2" and cs.formula_of(["Al"] * 4) == "Al"


def test_disordered_refused():
    with pytest.raises(cs.CrystalError) as e:
        cs.parse(DISORDERED_CIF, "x.cif", None)
    assert e.value.code == "disordered"


# ------------------------------------------------------------------ HTTP

def test_crystal_loading_and_refusals(server):
    st, r = server.get("/api/crystal/samples")
    assert st == 200 and r["group"]["label"] == "結晶" and len(r["samples"]) == 12
    st, s = server.post("/api/structure", {"example": "crystal-GaAs"})
    assert st == 200, s
    assert s["kind"] == "crystal" and s["natoms"] == 2 and s["spacegroup"]["number"] == 216
    assert s["formula"] == "AsGa" or s["formula"] == "GaAs"
    # molecular routes and jobs refuse the crystal
    st, r = server.get("/api/orbital?index=0")
    assert st == 400 and r["error"]["code"] == "wrong_structure_kind"
    st, r = server.get("/api/dos")
    assert st == 400 and r["error"]["code"] == "wrong_structure_kind"
    st, r = server.post("/api/jobs", {"kind": "scf", "settings": {}})
    assert st == 400 and r["error"]["code"] == "wrong_structure_kind"
    st, r = server.post("/api/export", {"what": "structure_xyz"})
    assert st == 400 and r["error"]["code"] == "wrong_structure_kind"
    # bands before SCF
    st, r = server.post("/api/jobs", {"kind": "crystal_bands", "settings": DIAMOND})
    assert st == 400 and r["error"]["code"] == "needs_scf"
    # settings refusals
    st, r = server.post("/api/estimate", {"settings": dict(DIAMOND, kmesh=5)})
    assert st == 200 and not r["ok"]
    st, r = server.post("/api/estimate", {"settings": DIAMOND})
    assert st == 200 and r["ok"] and r["nao"] == 13 and set(r["cost"]) >= {"crystal_scf", "crystal_bands", "crystal_dos"}
    # exports of the cell
    st, r = server.post("/api/export", {"what": "crystal_cif"})
    assert st == 200 and r["path"].endswith(".cif")
    st, r = server.post("/api/export", {"what": "crystal_poscar"})
    assert st == 200 and r["path"].endswith(".vasp")
    # a pasted POSCAR and a disordered CIF
    st, s = server.post("/api/structure", {"kind": "crystal", "format": "poscar", "filename": "POSCAR",
                                          "text": open(cs.sample_path("crystal-Hchain"), encoding="utf-8").read()})
    assert st == 200 and s["dimensionality"] == 1
    st, r = server.post("/api/structure", {"filename": "x.cif", "text": DISORDERED_CIF})
    assert st == 400 and r["error"]["code"] == "disordered"
    # odd electron count without smearing
    st, s = server.post("/api/structure", {"example": "crystal-Al"})
    st, r = server.post("/api/jobs", {"kind": "crystal_scf", "settings": dict(DIAMOND, smearing="none")})
    assert st == 400 and r["error"]["code"] == "odd_electrons"
    # molecules still load through the built-in path
    st, s = server.post("/api/structure", {"example": "H2O"})
    assert st == 200 and s.get("kind", "molecule") == "molecule"


def test_diamond_scf_bands_dos(server):
    st, s = server.post("/api/structure", {"example": "crystal-C"})
    assert st == 200
    job = server.run_job("crystal_scf", DIAMOND, timeout=600)
    assert job["status"] == "done", job
    r = job["result"]
    assert r["converged"] and not r["metal"]
    assert r["gap_ev"] == pytest.approx(6.2, abs=0.3)
    job = server.run_job("crystal_bands", DIAMOND, timeout=600)
    assert job["status"] == "done", job
    b = job["result"]
    assert b["labels_ok"]
    g = [p for p in b["special"] if p["label"] == "GAMMA"][0]
    labs = [lv["label"] for lv in g["levels"]]
    assert "GM5+" in labs and "GM1+" in labs
    vb = [lv for lv in g["levels"] if abs(lv["energy_ev"]) < 1e-6][0]
    assert vb["degeneracy"] == 3 and vb["label"] == "GM5+" and vb["label_text"] == "Γ5+"
    st, r = server.get("/api/crystal/orbital_info?k=0&band=4&cells=1&points=30")
    assert st == 200 and r["shown"] == "real"
    job = server.run_job("crystal_dos", DIAMOND, options={"mesh": 4}, timeout=600)
    assert job["status"] == "done", job
    d = job["result"]
    sr = d["sum_rules"]
    assert sr["electrons"] == pytest.approx(8.0, abs=1e-8)
    assert sr["lowdin_total"] == pytest.approx(8.0, abs=1e-3)
    assert sr["sum_icohp_all_pairs_raw_ev"] == pytest.approx(sr["band_energy_ev"], abs=1e-6)
    assert sr["sum_icoop_all_pairs"] == pytest.approx(8.0, abs=0.05)
    nn = d["bonds"][0]
    assert nn["n_per_atom"] == 4 and nn["icoop_bond"] > 0 and nn["icohp_bond_ev"] < 0
    st, c = server.get(f"/api/crystal/dos?bond={nn['key']}")
    assert st == 200
    names = [x["name"] for x in c["columns"]]
    assert names[:3] == ["total", "C:s", "C:p"]
    assert c["info"]["electrons_broadened"] == pytest.approx(8.0, abs=0.02)
    st, r = server.post("/api/export", {"what": "cbands_csv"})
    assert st == 200
    st, r = server.post("/api/export", {"what": "cdos_csv", "bond": nn["key"]})
    assert st == 200


# ------------------------------------------------------------ fixes 1 (verifier SV_SF)

# modules excluded from the frozen app (packaging/orbitus.spec EXCLUDES) + pandas
BLOCKED = ["lxml", "matplotlib", "plotly", "pandas", "PIL", "IPython", "tkinter", "pygments"]

FROZEN_PROBE = r'''
import json, os, sys, tempfile, warnings
warnings.filterwarnings("ignore")
BLOCK = %r
class Blocker:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCK:
            raise ImportError("blocked for the frozen-app test: " + name)
        return None
sys.meta_path.insert(0, Blocker())
from orbitus.engine import crystal_struct as cs, crystal_calc as cc, crystal_dos as cd, crystal_orbital as co
def emit(*a, **k):
    pass
p = cs.sample_path("crystal-C"); lat, sy, fr = cs.parse(open(p).read(), p)
txt = cs.poscar_text(lat, sy, fr)
lat2, sy2, fr2 = cs.parse(txt, "POSCAR")
assert sy2 == sy
prim, info = cs.analyze(lat, fr, sy); cs.check_cell(prim["symbols"], info); cs.formula_of(prim["symbols"])
rc = cc.recipe(prim, info["periodic"], {"crystal_xc": "lda", "crystal_basis": "gth-szv", "kmesh": 2,
               "ke_cutoff": 60, "smearing": "auto"}, source={"lattice": lat, "frac": fr, "symbols": sy})
o = cc.run_scf({"recipe": rc}, emit)
b = cc.run_bands({"recipe": rc, "arrays": o["arrays"]}, emit)
d = cd.run_dos({"recipe": rc, "arrays": o["arrays"], "dos_mesh": 3}, emit)
g, cols, _ = cd.curves(d["cdos"], d["arrays"], bond=d["cdos"]["bonds"][0]["key"]); cd.csv_text(g, cols)
tmp = tempfile.mkdtemp(); cs.write_cif(os.path.join(tmp, "x.cif"), lat, sy, fr)
cs.parse(open(os.path.join(tmp, "x.cif")).read(), "x.cif")
print(json.dumps({"ok": True, "touched": sorted({m.split(".")[0] for m in sys.modules} & set(BLOCK))}))
'''


def test_crystal_engine_without_excluded_modules(tmp_path):
    """Load (CIF + POSCAR) -> SCF -> bands -> DOS -> exports with the modules the frozen app
    excludes made unimportable (pymatgen.io.vasp would pull in lxml)."""
    import json
    import subprocess
    import sys
    script = tmp_path / "probe.py"
    script.write_text(FROZEN_PROBE % (BLOCKED,))
    env = dict(os.environ, OPENBLAS_NUM_THREADS="2", OMP_NUM_THREADS="2")
    r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=600, env=env)
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["ok"] and out["touched"] == []


def test_poscar_reader_matches_pymatgen():
    from pymatgen.io.vasp import Poscar
    lat = np.array([[0, 2.7, 2.7], [2.7, 0, 2.7], [2.7, 2.7, 0]])
    vol = abs(np.linalg.det(lat))
    for scale, mode, sd in [("1.0", "Direct", False), (f"-{vol}", "Cartesian", True), ("2.7", "Cartesian", False)]:
        rows = lat if scale == "1.0" else lat / 2.7
        coords = "0 0 0\n0.25 0.25 0.25" if mode == "Direct" or scale == "2.7" else "0 0 0\n1.35 1.35 1.35"
        if mode == "Cartesian" and scale == "2.7":
            coords = "0 0 0\n0.5 0.5 0.5"
        txt = "Si\n" + scale + "\n" + "\n".join(" ".join(str(x) for x in v) for v in rows) + "\nSi_pv\n2\n"
        txt += ("Selective dynamics\n" if sd else "") + mode + "\n"
        txt += "\n".join(ln + (" T T F" if sd else "") for ln in coords.splitlines()) + "\n"
        la, sy, fr = cs.read_poscar(txt)
        ref = Poscar.from_str(txt).structure
        assert sy == ["Si", "Si"]
        assert np.abs(la - ref.lattice.matrix).max() < 1e-10
        assert np.abs((fr - ref.frac_coords + 0.5) % 1 - 0.5).max() < 1e-10
    with pytest.raises(cs.CrystalError) as e:
        cs.read_poscar("x\n1.0\n1 0 0\n0 1 0\n0 0 1\n2\nDirect\n0 0 0\n0.5 0.5 0.5\n")
    assert "VASP 4" in e.value.message


PUC_CIF = DISORDERED_CIF.replace("Cu1 Cu 0 0 0 0.5\nAu1 Au 0 0 0 0.5\n", "Pu1 Pu 0 0 0 1\nC1 C 0.5 0.5 0.5 1\n")


def test_elements_without_gth_tables_are_refused(server):
    """Pu (and U) are refused with the element named; PySCF's own tables decide."""
    for el in ("Pu", "U"):
        st, r = server.post("/api/structure", {"filename": f"{el}C.cif", "text": PUC_CIF.replace("Pu", el)})
        assert st == 400 and r["error"]["code"] == "bad_element", r
        assert el in r["error"]["message"] and "GTH" in r["error"]["message"]
    assert "Eu" in cs.missing_message(["Eu"]) and "gth-pade" in cs.missing_message(["Eu"])
    st, r = server.post("/api/structure", {"kind": "crystal", "filename": "h2o.xyz", "text": "1\n\nH 0 0 0\n"})
    assert st == 400 and "分子のファイル" in r["error"]["message"]


def test_triclinic_and_orthorhombic_point_names_follow_the_irreps():
    """seekpath names points in its reduced cell; the names must agree with CrystOD's irreps."""
    from orbitus.engine import crystal_sym as sym

    def cellm(abc, ang):
        a, b, c = abc
        al, be, ga = np.radians(ang)
        cx = c * np.cos(be)
        cy = c * (np.cos(al) - np.cos(be) * np.cos(ga)) / np.sin(ga)
        return np.array([[a, 0, 0], [b * np.cos(ga), b * np.sin(ga), 0], [cx, cy, np.sqrt(c * c - cx * cx - cy * cy)]])
    cases = [
        (np.array([[3.1, 0, 0], [0.4, 3.4, 0], [0.3, 0.5, 3.7]]), [[0.1, 0.12, 0.13], [0.27, 0.15, 0.2]], ["H", "H"], True),
        (cellm((3.2, 4.1, 5.3), (90, 104, 90)), [[0.1, 0, 0.2], [0.9, 0, 0.8], [0.3, 0.5, 0.6], [0.7, 0.5, 0.4]],
         ["H", "H", "Li", "Li"], False),
        (cellm((5.0, 3.0, 4.0), (90, 90, 90)), [[0, 0, 0], [0.5, 0.5, 0.5], [0.5, 0, 0]], ["Li", "H", "H"], True),
    ]
    for L, f, s, expect_rename in cases:
        f = np.array(f, float)
        prim, info = cs.analyze(L, f, s)
        src = {"lattice": L, "frac": f, "symbols": s}
        path, ren = sym.path_with_iso_names(prim, src, info["periodic"], 20)
        assert bool(ren) == expect_rename
        B = sym.basis_for(prim, src)
        for lab, k in path["special"].items():
            assert sym.iso_point_name(B, k) == lab.split("_")[0], (lab, sym.iso_point_name(B, k))
        labs = {x for t in path["ticks"] for x in t["label"].split("|")}
        assert labs == set(path["special"])


def test_metal_dos_counts_electrons_up_to_its_own_fermi_level():
    """Al: the 0 eV of the DOS is the Fermi level of the DOS mesh; the broadened DOS integrated to
    0 eV gives N within COUNT_TOL (stated on the 和則 card)."""
    from orbitus.engine import crystal_calc as cc
    from orbitus.engine import crystal_dos as cd
    p = cs.sample_path("crystal-Al")
    lat, sy, fr = cs.parse(open(p).read(), p)
    prim, info = cs.analyze(lat, fr, sy)
    rc = cc.recipe(prim, info["periodic"], dict(DIAMOND, ke_cutoff=60), source={"lattice": lat, "frac": fr, "symbols": sy})
    o = cc.run_scf({"recipe": rc}, lambda *a, **k: None)
    assert o["cscf"]["metal"]
    d = cd.run_dos({"recipe": rc, "arrays": o["arrays"], "dos_mesh": 8}, lambda *a, **k: None)
    r = d["cdos"]
    assert r["metal"] and r["e_ref_kind"] == "fermi"
    n = cd.broadened_count(r, d["arrays"], 0.2, 0.0)
    assert abs(n - r["nelectron"]) < cd.COUNT_TOL, n
    assert abs(cd.broadened_fermi(r, d["arrays"], 0.2)) < 0.1


# ------------------------------------------------------------ fixes 2 (re-verification 1)

def _fcc1(el, a):
    L = a / 2 * np.array([[0, 1, 1], [1, 0, 1], [1, 1, 0]], float)
    return {"lattice": L, "frac": np.zeros((1, 3)), "symbols": [el]}


def _noop(*a, **k):
    pass


def test_every_accepted_element_can_start_an_scf():
    """R2: recipe -> cell -> initial guess (falls back from minao: Sc, Y) for every element the
    load check accepts, both basis families and both functionals.  No SCF."""
    from orbitus.engine import crystal_calc as cc
    from orbitus.engine import xyzio
    bad, fallback = [], set()
    for z in range(1, 87):
        el = xyzio.ELEMENTS[z]
        if cs.basis_plan([el], "gth-szv") is None:
            continue
        for fam in ("gth-szv", "gth-dzvp"):
            for xc in ("lda", "pbe"):
                try:
                    prim = {"lattice": np.eye(3) * 3.0, "frac": np.zeros((1, 3)), "symbols": [el]}
                    rc = cc.recipe(prim, [True] * 3, {"crystal_xc": xc, "crystal_basis": fam, "kmesh": 2,
                                                       "ke_cutoff": 40, "smearing": "auto"})
                    cell = cc.build_cell(rc)
                    mf = cc.make_mf(cell, cell.make_kpts([1, 1, 1]), xc, 0.2)
                    dm, key = cc.initial_guess(mf)
                    ne = float(np.einsum("kij,kji->", dm, mf.get_ovlp()).real)
                    assert abs(ne - cell.nelectron) < 0.5, (el, ne)
                    if key != "minao":
                        fallback.add(el)
                except Exception as e:  # noqa: BLE001
                    bad.append((el, fam, xc, f"{type(e).__name__}: {e}"))
    assert not bad, bad[:5]
    assert {"Sc", "Y"} <= fallback


def test_full_shell_elements_get_the_larger_basis():
    """R1 (b): Be, Ca, ... fill their minimal set; the plan gives them gth-dzvp with a note.
    Fixes 3: Mg uses the large-core GTH-q2 potential with its DZVP-MOLOPT-SR basis (80 Ha)."""
    for els in (["Be"], ["Ca"], ["Ne"]):
        p = cs.basis_plan(els, "gth-szv")
        assert els[0] in p["upgraded"] and p["basis_map"][els[0]].startswith("gth-dzvp"), (els, p)
    for fam in ("gth-szv", "gth-dzvp"):
        for xc, pp in (("lda", "gth-pade-q2"), ("pbe", "gth-pbe-q2")):
            for els in (["Mg"], ["Mg", "O"]):
                p = cs.basis_plan(els, fam, xc)
                assert "Mg" in p["large_core"] and "Mg" not in p["upgraded"], p
                assert p["basis_map"]["Mg"] == "DZVP-MOLOPT-SR-GTH-q2" and p["pseudo_map"]["Mg"] == pp
                assert cs.auto_ke_cutoff(els, p) == (80 if els == ["Mg"] else 120)
    assert not cs.basis_plan(["Al"], "gth-szv")["upgraded"]
    from orbitus.engine import crystal_calc as cc
    rc = cc.recipe(_fcc1("Mg", 4.5), [True] * 3, dict(DIAMOND, ke_cutoff=60))
    assert any("3s 電子 2 個" in n for n in rc["notes"]) and "Q2" in cc.basis_label(rc)
    cell = cc.build_cell(rc)
    assert cell.nelectron == 2 and cell.nao_nr() == cs.element_nao("DZVP-MOLOPT-SR-GTH-q2", "Mg")


def test_no_empty_band_does_not_crash_anything():
    """R1 (a): a cell whose basis is completely filled (Ne with gth-szv forced) runs ①–③ and
    says that there is no empty band."""
    from orbitus.engine import crystal_calc as cc
    from orbitus.engine import crystal_dos as cd
    prim = _fcc1("Ne", 4.4)
    rc = cc.recipe(prim, [True] * 3, dict(DIAMOND, ke_cutoff=60), source=prim)
    rc.update(basis_map=None, upgraded={})            # force the minimal set
    o = cc.run_scf({"recipe": rc}, _noop)
    r = o["cscf"]
    assert r["no_empty_band"] and r["gap_ev"] is None and not r["metal"]
    assert any("空のバンドがありません" in n for n in r["notes"])
    b = cc.run_bands({"recipe": rc, "arrays": o["arrays"]}, _noop)["cbands"]
    assert b["no_empty_band"] and b["gap_ev"] is None
    d = cd.run_dos({"recipe": rc, "arrays": o["arrays"], "dos_mesh": 3}, _noop)
    assert d["cdos"]["no_empty_band"] and d["cdos"]["cbm_mesh_ev"] is None
    cd.curves(d["cdos"], d["arrays"], bond=d["cdos"]["bonds"][0]["key"])


def test_near_singular_basis_is_cleaned_and_flagged():
    """R3: Al with gth-dzvp: PySCF's 1e30 placeholders never reach the DOS; COOP / COHP are not
    trusted (and not shown); the sum-rule card is a real check."""
    from orbitus.engine import crystal_calc as cc
    from orbitus.engine import crystal_dos as cd
    p = cs.sample_path("crystal-Al")
    lat, sy, fr = cs.parse(open(p).read(), p)
    prim, info = cs.analyze(lat, fr, sy)
    rc = cc.recipe(prim, info["periodic"], dict(DIAMOND, crystal_basis="gth-dzvp", ke_cutoff=60),
                   source={"lattice": lat, "frac": fr, "symbols": sy})
    o = cc.run_scf({"recipe": rc}, _noop)
    d = cd.run_dos({"recipe": rc, "arrays": o["arrays"], "dos_mesh": 4}, _noop)
    r = d["cdos"]
    assert r["removed_directions"] > 0 and r["overlap_min_eig"] < 1e-6
    assert -30 < r["energy_range_ev"][0] < r["energy_range_ev"][1] < 200
    assert not r["bonds_trusted"] and r["bonds_note"]
    assert abs(cd.broadened_fermi(r, d["arrays"], 0.2)) < 1.0
    assert r["sum_rule_checks"]["electrons"]["ok"] and r["sum_rule_checks"]["icohp"]["ok"]
    g, cols, _ = cd.curves(r, d["arrays"])
    assert np.all(np.isfinite(dict(cols)["total"])) and g[-1] < 300
    b = cc.run_bands({"recipe": rc, "arrays": o["arrays"]}, _noop)["cbands"]
    assert np.max(np.abs(b["energies_ev"])) < 1e3


def test_minimal_basis_sum_rules_pass_and_bonds_are_trusted():
    from orbitus.engine import crystal_calc as cc
    from orbitus.engine import crystal_dos as cd
    p = cs.sample_path("crystal-C")
    lat, sy, fr = cs.parse(open(p).read(), p)
    prim, info = cs.analyze(lat, fr, sy)
    rc = cc.recipe(prim, info["periodic"], dict(DIAMOND, ke_cutoff=60), source={"lattice": lat, "frac": fr, "symbols": sy})
    o = cc.run_scf({"recipe": rc}, _noop)
    r = cd.run_dos({"recipe": rc, "arrays": o["arrays"], "dos_mesh": 4}, _noop)["cdos"]
    assert r["bonds_trusted"] and r["sum_rule_checks"]["ok"], r["sum_rule_checks"]
    b = cc.run_bands({"recipe": rc, "arrays": o["arrays"]}, _noop)["cbands"]
    online = {e["label"]: e.get("on_line") for e in b["special"] if e.get("on_line")}
    assert online.get("K") == "SM" and any("Σ 線の上の点" in n for n in b["notes"]), online
    assert not b.get("no_empty_band")     # the page shows every note (crystal-math.js bandNotes)


def test_poscar_counts_must_match_the_names():
    t = "x\n1.0\n5 0 0\n0 5 0\n0 0 5\n{}\n{}\nDirect\n" + "\n".join(f"0.{i} 0 0" for i in range(6)) + "\n"
    with pytest.raises(cs.CrystalError) as e:
        cs.read_poscar(t.format("Si O", "2 3 1"))
    assert "数が合いません" in e.value.message
    assert cs.read_poscar(t.format("Si O Al ! names", "2 3 1"))[1] == ["Si"] * 2 + ["O"] * 3 + ["Al"]


def test_dense_fermi_uses_irreducible_points():
    from orbitus.engine import crystal_calc as cc
    p = cs.sample_path("crystal-Al")
    lat, sy, fr = cs.parse(open(p).read(), p)
    prim, info = cs.analyze(lat, fr, sy)
    mesh = cc.fermi_mesh(prim["lattice"], info["periodic"])
    k, w = cc.irreducible_kpts(prim["lattice"], prim["frac"], prim["symbols"], mesh)
    assert mesh == [16, 16, 16] and len(k) < 200 and abs(w.sum() - 1) < 1e-12


def _si_supercell_cif(n):
    """Conventional diamond Si repeated n x n x n (8 n^3 atoms, slightly shaken so that the cell
    does not reduce) as a P1 CIF."""
    rng = np.random.default_rng(7)
    base = [(0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0), (.25, .25, .25), (.25, .75, .75), (.75, .25, .75), (.75, .75, .25)]
    a = 5.43 * n
    lines = ["data_Si", f"_cell_length_a {a}", f"_cell_length_b {a}", f"_cell_length_c {a}", "_cell_angle_alpha 90",
             "_cell_angle_beta 90", "_cell_angle_gamma 90", "_symmetry_space_group_name_H-M 'P 1'", "loop_",
             "_atom_site_label", "_atom_site_type_symbol", "_atom_site_fract_x", "_atom_site_fract_y", "_atom_site_fract_z"]
    k = 0
    for i in range(n):
        for j in range(n):
            for l in range(n):
                for x, y, z in base:
                    k += 1
                    d = rng.uniform(-0.01, 0.01, 3) / n
                    lines.append(f"Si{k} Si {(x + i) / n + d[0]:.6f} {(y + j) / n + d[1]:.6f} {(z + l) / n + d[2]:.6f}")
    return "\n".join(lines) + "\n"


def test_memory_guard_8_and_16_gb(server, monkeypatch):
    """Fixes 3: the estimate shows the memory of ①②③; a job above 60 % of the (injected) RAM is
    refused with too_much_memory; a small job runs; unknown RAM blocks nothing."""
    from orbitus.engine import crystal_calc as cc
    from orbitus.features import crystal as fc
    big = dict(DIAMOND, crystal_basis="gth-dzvp", kmesh=8, ke_cutoff=300)
    st, s = server.post("/api/structure", {"filename": "Si8.cif", "text": _si_supercell_cif(1)})
    assert st == 200 and s["natoms"] == 8, s
    for gb in ("8", "16"):
        monkeypatch.setenv("ORBITUS_TEST_MEMORY_GB", gb)
        assert cc.max_memory_mb() == int(0.2 * float(gb) * 1024)
        st, r = server.post("/api/estimate", {"settings": big})
        assert st == 200 and r["ok"] and "crystal_scf" in r["memory_refused"], r
        assert r["memory_limit_gb"] == round(0.6 * float(gb), 1) and "実行できません" in r["hint"]
        st, r = server.post("/api/jobs", {"kind": "crystal_scf", "settings": big})
        assert st == 400 and r["error"]["code"] == "too_much_memory", r
        msg = r["error"]["message"]
        assert f"{gb} GB" in msg and "gth-szv" in msg and "カットオフ" in msg and "k 点" in msg, msg
    # unknown physical memory: nothing is blocked
    monkeypatch.setenv("ORBITUS_TEST_MEMORY_GB", "0")
    assert fc.physical_memory_gb() is None and cc.max_memory_mb() == cc.MAX_MEMORY_MB
    fc.check_memory("crystal_scf", 1e6)
    # a sample-size cell fits on 8 GB and runs
    monkeypatch.setenv("ORBITUS_TEST_MEMORY_GB", "8")
    st, s = server.post("/api/structure", {"example": "crystal-C"})
    st, r = server.post("/api/estimate", {"settings": DIAMOND})
    assert r["ok"] and r["memory_refused"] == [] and set(r["memory"]) >= {"crystal_scf", "crystal_bands", "crystal_dos"}
    assert "メモリー: ①" in r["hint"]
    job = server.run_job("crystal_scf", DIAMOND, timeout=600)
    assert job["status"] == "done", job.get("error")


# Fixes 4: measured peaks (GB) of both workers; (ng, nao, nk of the job, max_memory MB, batched, GB).
# SF: RSS / ru_maxrss (reports/SF.md, Fixes 3-4); SV: reports/SV_SF.md "Re-verification 3".
MEASURED_PEAKS = {
    "scf": [(9261, 8, 64, 4000, 0, 0.457), (29791, 8, 64, 4000, 0, 1.697), (59319, 13, 64, 4000, 0, 1.942),
            (29889, 10, 64, 4000, 0, 1.537), (117649, 9, 64, 4000, 0, 2.795), (49011, 28, 8, 4000, 0, 0.829),
            (29791, 8, 8, 4000, 0, 0.693), (59319, 13, 8, 4000, 0, 0.856), (59319, 14, 8, 4000, 0, 0.856),
            (24389, 9, 64, 4000, 0, 1.046), (29889, 10, 64, 1600, 0, 1.502), (268149, 2, 16, 1638, 0, 0.879),
            (12167, 4, 64, 4000, 0, 0.504), (103823, 5, 64, 1638, 0, 2.458), (59319, 14, 64, 1638, 0, 2.226),
            (117649, 9, 64, 1638, 0, 2.515), (59319, 13, 64, 1638, 0, 2.088), (37845, 28, 64, 1638, 0, 2.435)],
    "bands": [(9261, 8, 90, 4000, 0, 0.730), (29791, 8, 90, 4000, 0, 2.544), (59319, 13, 90, 4000, 0, 2.368),
              (29889, 10, 120, 4000, 0, 2.801), (117649, 9, 90, 4000, 0, 3.963), (49011, 28, 120, 4000, 0, 3.289),
              (29791, 8, 90, 4000, 0, 1.403), (59319, 13, 90, 4000, 0, 1.962), (59319, 14, 90, 4000, 0, 2.050),
              (24389, 9, 90, 4000, 0, 1.826), (268149, 2, 90, 1638, 0, 2.556)],
    "dos": [(9261, 8, 512, 4000, 0, 1.334), (29791, 8, 512, 4000, 0, 3.850), (59319, 13, 512, 4000, 0, 4.820),
            (29889, 10, 1764, 4000, 0, 6.220), (117649, 9, 512, 4000, 0, 5.284), (49011, 28, 1764, 4000, 0, 4.759),
            (29791, 8, 512, 4000, 0, 3.280), (59319, 13, 512, 4000, 0, 4.967), (59319, 14, 1331, 4000, 0, 4.680),
            (24389, 9, 512, 4000, 0, 3.556), (29889, 10, 1764, 1600, 0, 4.021), (29889, 10, 1764, 1600, 128, 3.054),
            (29791, 2, 3375, 1600, 128, 1.107), (12167, 4, 4096, 4000, 0, 3.876), (29791, 8, 512, 4000, 0, 3.646),
            (103823, 5, 2197, 1638, 128, 3.309), (59319, 14, 1728, 1638, 128, 2.833), (117649, 9, 512, 1638, 128, 3.435),
            (59319, 13, 512, 1638, 128, 3.021), (37845, 28, 2744, 1638, 128, 3.197)],
}
SV_DOS = {(103823, 5, 2197), (59319, 14, 1728), (117649, 9, 512), (59319, 13, 512), (37845, 28, 2744)}


def test_memory_formula_is_an_upper_bound_of_the_measurements():
    """No measured peak of either worker above the formula (before the margin); the verifier's
    five ③ points not over-estimated by more than 1.6x (with the margin)."""
    from orbitus.features import crystal as fc
    for job, pts in MEASURED_PEAKS.items():
        for ng, nao, nk, mm, batch, gb in pts:
            est = fc._mem_job(job, ng, nao, nk, mm / 1024, batch)
            assert est / fc.MEM_MARGIN >= gb, (job, ng, nao, nk, mm, est / fc.MEM_MARGIN, gb)
            if job == "dos" and (ng, nao, nk) in SV_DOS:
                assert est <= 1.6 * gb, (ng, nao, nk, est, gb)


def _sample_recipe(sid, **st):
    from orbitus.engine import crystal_calc as cc
    p = cs.sample_path(sid)
    lat, sy, fr = cs.parse(open(p).read(), p)
    prim, info = cs.analyze(lat, fr, sy)
    return cc.recipe(prim, info["periodic"], dict(DIAMOND, **{"kmesh": 4, **st}), source={"lattice": lat, "frac": fr, "symbols": sy})


def test_k_plan_follows_the_memory(monkeypatch):
    """②③ run unbatched when that fits with room, in batches of 128 otherwise; the estimate is
    the one of the plan that runs."""
    from orbitus.features import crystal as fc
    rc = _sample_recipe("crystal-Al")
    plans = {}
    for gb in ("8", "16", None):
        if gb:
            monkeypatch.setenv("ORBITUS_TEST_MEMORY_GB", gb)
        else:
            monkeypatch.delenv("ORBITUS_TEST_MEMORY_GB", raising=False)
        mem, plan = fc.crystal_memory_plan(rc, True)
        plans[gb] = plan["crystal_dos"]
        assert plan["crystal_scf"] == 0 and mem["crystal_dos"] <= 0.6 * fc.physical_memory_gb()
    assert plans == {"8": 128, "16": 0, None: 0}, plans


def test_batched_dos_logs_its_plan_and_gives_the_same_numbers():
    from orbitus.engine import crystal_calc as cc
    from orbitus.engine import crystal_dos as cd
    rc = _sample_recipe("crystal-C", kmesh=2)
    o = cc.run_scf({"recipe": rc}, _noop)
    out = {}
    for kb in (0, 128):
        logs = []
        d = cd.run_dos({"recipe": rc, "arrays": o["arrays"], "dos_mesh": 6, "k_batch": kb},
                       lambda kind, **k: logs.append(k.get("text", "")) if kind == "log" else None)
        out[kb] = d
        assert any(t == ("k plan: batched 128" if kb else "k plan: unbatched") for t in logs), logs
    cc.use_k_batch(0)
    g0, c0, _ = cd.curves(out[0]["cdos"], out[0]["arrays"])
    g1, c1, _ = cd.curves(out[128]["cdos"], out[128]["arrays"])
    assert np.allclose(dict(c0)["total"], dict(c1)["total"], atol=1e-9)


def test_memory_advice_names_only_what_can_help(monkeypatch):
    from orbitus.errors import ApiError
    from orbitus.features import crystal as fc
    monkeypatch.setenv("ORBITUS_TEST_MEMORY_GB", "8")
    from orbitus.engine import crystal_calc as cc
    ca = cc.recipe(_fcc1("Ca", 5.58), [True] * 3, DIAMOND)
    si_dz = _sample_recipe("crystal-Si", crystal_basis="gth-dzvp")
    cases = [("crystal_dos", ca, DIAMOND, False, True), ("crystal_scf", si_dz, dict(DIAMOND, crystal_basis="gth-dzvp"), True, False),
             ("crystal_scf", ca, DIAMOND, False, True)]
    for kind, rc, st, szv, auto in cases:
        with pytest.raises(ApiError) as e:
            fc.check_memory(kind, 100.0, rc, st)
        m = e.value.message
        assert e.value.code == "too_much_memory" and "カットオフ" in m
        assert ("gth-szv にする" in m) == szv, m
        assert ("Ca には大きな基底を自動で使っている" in m) == auto, m
        # only ① uses the k points of the settings; ③ has no k-point setting on the page
        assert ("k 点の数を減らす" in m) == (kind == "crystal_scf") and "③ の「k 点の数」" not in m, m


def test_each_failed_bond_check_has_its_own_note():
    """H chain with a k mesh of 4 in ③: the ICOOP sum rule fails (1.076 for 1 electron), not the overlap (s_min 0.11)."""
    from orbitus.engine import crystal_dos as cd
    from orbitus.engine import crystal_calc as cc
    rc = _sample_recipe("crystal-Hchain", kmesh=2)
    out = cc.run_scf({"recipe": rc}, lambda *a, **k: None)
    r = cd.run_dos({"recipe": rc, "arrays": out["arrays"], "dos_mesh": 4}, lambda *a, **k: None)["cdos"]
    ic = r["sum_rule_checks"]["icoop"]
    assert not r["bonds_trusted"] and not ic["ok"] and r["amplification_occ"] < 2 and r["overlap_min_eig"] > 0.1
    note = r["bonds_note"]
    assert "一次従属" not in note and f"{ic['value']:.3f}" in note and "1×1×4" in note, note
    r8 = cd.run_dos({"recipe": rc, "arrays": out["arrays"], "dos_mesh": 8}, lambda *a, **k: None)["cdos"]
    assert r8["bonds_trusted"] and r8["bonds_note"] == ""
    good, bad = {"icoop": dict(ic, ok=True)}, {"icoop": ic}
    only_amp = cd.failed_checks_note(good, 80.0, 1.2e-3, [8, 8, 8])
    assert "一次従属" in only_amp and "1.2e-03" in only_amp and "80" in only_amp and "ICOOP の和" not in only_amp
    both = cd.failed_checks_note(bad, 80.0, 1.2e-3, [8, 8, 8])
    assert "一次従属" in both and "ICOOP の和" in both and cd.failed_checks_note(good, 1.5, 0.1, [8, 8, 8]) == ""


def test_edge_names_and_one_note_for_missing_irreps(monkeypatch):
    """The SCF card names Γ, and irreps that cannot be determined are told once (labels_note, not notes)."""
    from orbitus.engine import crystal_calc as cc, crystal_sym
    rc = _sample_recipe("crystal-C", kmesh=2)
    out = cc.run_scf({"recipe": rc}, lambda *a, **k: None)
    r = out["cscf"]
    assert r["vbm_label"] == "GAMMA" and r["cbm_label"] == "GAMMA" and r["cbm_k"] == [0, 0, 0]
    assert r["direct_label"] == "GAMMA"
    monkeypatch.setattr(crystal_sym, "label_point", lambda *a, **k: (_ for _ in ()).throw(ValueError("test")))
    b = cc.run_bands({"recipe": rc, "arrays": out["arrays"]}, lambda *a, **k: None)["cbands"]
    assert not b["labels_ok"] and "「?」" in b["labels_note"]
    assert not any("既約表現の名前を" in n for n in b["notes"]), b["notes"]


def test_infinite_or_huge_settings_are_refused(server):
    """int(inf) and float(10**400) raise OverflowError: answered like every other wrong value, not with 500."""
    st, s = server.post("/api/structure", {"example": "crystal-C"})
    assert st == 200, s
    for key, bad in (("kmesh", float("inf")), ("ke_cutoff", 10 ** 400), ("smearing", 10 ** 400)):
        for path, body in (("/api/estimate", {}), ("/api/jobs", {"kind": "crystal_scf"})):
            st, r = server.post(path, dict(body, settings=dict(DIAMOND, **{key: bad})))
            assert st == 400 or (st == 200 and r["ok"] is False), (path, key, st, r)
