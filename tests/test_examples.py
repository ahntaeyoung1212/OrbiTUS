"""The bundled sample molecules: the 137 of 0.2.3 and the 20 of 0.3.0 (complexes, dimers,
transition-state guesses, second structures): files, table, formulas, charges, spins, meta.

Fast checks only: no SCF. The one-time energy comparison with the source
database was done outside the test suite (see docs/API.md, Version 0.2.3).
"""
import os
import re

import numpy as np
import pytest

from orbitus.engine import calc, options, symmetry, xyzio

# the 31 examples of 0.2.2 (ids, files and geometries unchanged)
OLD = ["H2", "N2", "O2", "F2", "HF", "CO", "OH", "CO2", "HCN", "C2H2", "H2O", "H2S", "NH3", "BF3", "CH4",
       "H2CO", "C2H4", "C6H6", "SF6", "H", "He", "Li", "Be", "C", "N", "O", "F", "Ne", "Na", "Cl", "Ti"]
# new in 0.2.3 with an experimental bond length (diatomics) or a hand-built geometry
NOT_FROM_DATABASE = ["Li2", "B2", "Cl2", "Br2", "I2", "HCl", "HBr", "HI", "LiH", "NO", "S2", "LiF", "NaCl",
                     "BeH2", "XeF2", "BH3", "B2H6"]
# PySCF 2.15's STO-3G has no xenon or platinum
NO_STO3G = {"XeF2", "XeF4", "PtCl4_2minus"}
# new in 0.3.0 (proposed by the feature stages; hand-built, provenance "hand-built ... (stage X ...)")
NEW_030 = {"CH3": ("hydrocarbon", 0, 1), "TiF6_2minus": ("complex", -2, 0), "CrCO6": ("complex", 0, 0),
           "NiCO4": ("complex", 0, 0), "PtCl4_2minus": ("complex", -2, 0), "NiCN4_2minus": ("complex", -2, 0),
           "CoNH36_3plus": ("complex", 3, 0), "FeH2O6_2plus": ("complex", 2, 4), "Ar2": ("dimer", 0, 0),
           "CH4_dimer": ("dimer", 0, 0), "H2O_dimer": ("dimer", 0, 0), "C6H6_dimer_T": ("dimer", 0, 0),
           "HCN_HNC_TS": ("reaction", 0, 0), "NH3_planar": ("reaction", 0, 0), "C2H6_eclipsed": ("reaction", 0, 0),
           "SN2_ClCH3Cl_TS": ("reaction", -1, 0), "CH4_planar": ("shape", 0, 0), "H2O_linear": ("shape", 0, 0),
           "SF6_elongated": ("shape", 0, 0), "C2H4_twisted": ("shape", 0, 0)}

IDS = [e["id"] for e in options.EXAMPLES]

# the 137 ids of 0.2.3 in their order (kept unchanged in 0.3.0)
OLD_ORDER = [
    "H2", "N2", "O2", "F2", "HF", "CO", "OH", "Li2", "B2", "Cl2", "Br2", "I2", "HCl", "HBr", "HI", "LiH", "NO",
    "S2", "LiF", "NaCl", "CO2", "HCN", "H2O", "H2S", "O3", "SO2", "NO2", "N2O", "CS2", "OCS", "H2Se", "OF2",
    "BeH2", "XeF2", "NH3", "CH4", "PH3", "AsH3", "SiH4", "GeH4", "H2O2", "N2H4", "BH3", "B2H6", "BF3", "SF6",
    "BCl3", "NF3", "PCl3", "CF4", "CCl4", "SiCl4", "TiCl4", "SF4", "ClF3", "BrF5", "PF5", "PCl5", "XeF4", "MoF6",
    "SO3", "N2O4", "HNO3", "H2SO4", "H3PO4", "P4", "S8", "C2H2", "C2H4", "C2H6", "C3H8", "butane", "neopentane",
    "cyclopropane", "cyclohexane", "propene", "butadiene", "hexatriene", "cyclobutadiene", "cyclopentadiene",
    "cyclooctatetraene", "propyne", "cubane", "adamantane", "C6H6", "toluene", "naphthalene", "anthracene",
    "azulene", "pyridine", "pyrrole", "furan", "thiophene", "imidazole", "phenol", "aniline", "nitrobenzene",
    "benzoquinone", "H2CO", "methanol", "ethanol", "dimethyl_ether", "ethylene_oxide", "acetaldehyde", "acetone",
    "acrolein", "formic_acid", "acetic_acid", "methylamine", "formamide", "urea", "acetonitrile", "nitromethane",
    "CH3F", "CH3Cl", "CHCl3", "DMSO", "glycine", "alanine", "adenine", "thymine", "guanine", "cytosine",
    "glucose", "caffeine", "H", "He", "Li", "Be", "C", "N", "O", "F", "Ne", "Na", "Cl", "Ti",
]


def _read(eid):
    return xyzio.read_file(options.example_path(eid))


def _counts(formula):
    out = {}
    # one level of parentheses: Cr(CO)6, (H2O)2
    formula = re.sub(r"\(([^()]*)\)(\d*)", lambda m: m.group(1) * int(m.group(2) or 1), formula)
    for el, n in re.findall(r"([A-Z][a-z]?)(\d*)", formula):
        out[el] = out.get(el, 0) + (int(n) if n else 1)
    return out


def test_counts_and_groups():
    assert len(options.EXAMPLES) == 137 + 20
    atoms = [e for e in options.EXAMPLES if e["group"] == "atom"]
    assert len(atoms) == 12
    groups = [g[0] for g in options.EXAMPLE_GROUPS]
    assert groups == ["diatomic", "triatomic", "hydride", "halide", "oxide", "hydrocarbon", "aromatic",
                      "functional", "bio", "complex", "dimer", "reaction", "shape", "atom"]
    # the 137 samples of 0.2.3 keep their order; the new ones are the 20 listed
    assert [i for i in IDS if i not in NEW_030] == OLD_ORDER
    assert {e["id"]: e["group"] for e in options.EXAMPLES if e["id"] in NEW_030} == {k: v[0] for k, v in NEW_030.items()}
    for e in options.EXAMPLES:
        assert e["group"] in groups, e["id"]
    for g in groups:
        assert any(e["group"] == g for e in options.EXAMPLES), g
    # the table lists the groups in display order
    order = [groups.index(e["group"]) for e in options.EXAMPLES]
    assert order == sorted(order)
    for eid in OLD:
        assert eid in IDS
    featured = [e["id"] for e in options.EXAMPLES if e["featured"]]
    assert 10 <= len(featured) <= 12 and set(featured) <= set(OLD)


def test_ids_and_files_unique_case_insensitively():
    assert len({i.lower() for i in IDS}) == len(IDS)
    files = [e["file"] for e in options.EXAMPLES]
    assert len({f.lower() for f in files}) == len(files)
    on_disk = [f for f in os.listdir(options.EXAMPLES_DIR) if f.lower().endswith(".xyz")]
    assert sorted(on_disk) == sorted(files)          # no stray files in the package
    for e in options.EXAMPLES:
        assert re.fullmatch(r"[A-Za-z0-9_]+", e["id"]), e["id"]
        assert e["name_en"] and e["name_en"].isascii()
        assert "、" not in e["label"] and "。" not in e["label"]


@pytest.mark.parametrize("eid", IDS)
def test_file_parses_and_geometry_is_sane(eid):
    path = options.example_path(eid)
    assert os.path.exists(path)
    with open(path, "rb") as f:
        raw = f.read()
    assert raw.isascii()   # (CRLF is fine: a Windows checkout may convert the line ends)
    symbols, X, comment = _read(eid)
    lines = raw.decode().splitlines()
    assert int(lines[0]) == len(symbols) == len(lines) - 2
    assert comment
    if len(symbols) > 1:
        d = np.linalg.norm(X[:, None, :] - X[None, :, :], axis=2)
        d[np.diag_indices(len(symbols))] = np.inf
        assert d.min() > 0.5, f"{eid}: atoms {d.min():.3f} A apart"
        w = xyzio.geometry_warnings(symbols, X)
        if options.example_info(eid)["group"] == "dimer":     # two molecules on purpose
            assert len(w) == 1 and str(w[0]).startswith("結合でつながっていない部分が 2 つ"), (eid, w)
        else:
            assert not w, eid   # one connected molecule


def test_formulas_and_atom_counts():
    by_id = {e["id"]: e for e in options.example_list()}
    assert len(by_id) == 157
    for eid in IDS:
        symbols, _, _ = _read(eid)
        e = by_id[eid]
        assert e["natoms"] == len(symbols)
        hill = _counts(xyzio.formula(symbols))
        assert _counts(e["formula"]) == hill, (eid, e["formula"])
        assert e["formula_html"] == xyzio.formula_html(e["formula"])
    # conventional formulas instead of Hill order where that would look odd
    for eid, want in [("H2SO4", "H2SO4"), ("H3PO4", "H3PO4"), ("SO2", "SO2"), ("NaCl", "NaCl"),
                      ("XeF4", "XeF4"), ("N2H4", "N2H4"), ("H2O", "H2O"), ("NH3", "NH3"), ("C6H6", "C6H6"),
                      ("CrCO6", "Cr(CO)6"), ("FeH2O6_2plus", "Fe(H2O)6"), ("H2O_dimer", "(H2O)2")]:
        assert by_id[eid]["formula"] == want


def test_suggested_spin_parity_and_overrides():
    overrides = {e["id"]: e["spin"] for e in options.EXAMPLES if e["spin"] is not None}
    assert overrides == {"O2": 2, "B2": 2, "S2": 2, "FeH2O6_2plus": 4}
    charges = {e["id"]: e["charge"] for e in options.EXAMPLES if e["charge"]}
    assert charges == {k: v[1] for k, v in NEW_030.items() if v[1]}
    for eid in IDS:
        symbols, _, _ = _read(eid)
        spin = options.example_spin(eid, symbols)
        assert (xyzio.n_electrons(symbols, options.example_charge(eid)) - spin) % 2 == 0, eid
        if eid in NEW_030:
            assert (options.example_charge(eid), spin) == NEW_030[eid][1:], eid
        if eid in overrides:
            assert spin == overrides[eid]
    for eid, want in [("NO", 1), ("NO2", 1), ("OH", 1), ("H2O", 0), ("N", 3), ("Ti", 2)]:
        assert options.example_spin(eid, _read(eid)[0]) == want


@pytest.mark.parametrize("eid", IDS)
def test_build_mol_sto3g(eid):
    symbols, X, _ = _read(eid)
    st = options.normalize_settings({"spin": options.example_spin(eid, symbols), "charge": options.example_charge(eid)})
    assert st["basis"] == "sto-3g"   # the app's default basis
    if eid in NO_STO3G:
        with pytest.raises(calc.CalcError) as ei:
            calc.build_mol(symbols, X, st)
        assert ei.value.code == "bad_basis"
        return
    mol = calc.build_mol(symbols, X, st)
    assert mol.natm == len(symbols) and mol.nao_nr() > 0


def test_provenance_lines():
    for eid in IDS:
        if eid in OLD:
            continue
        _, _, comment = _read(eid)
        e = options.example_info(eid)
        assert comment.lower().startswith(e["name_en"].lower()), (eid, comment)
        if eid in NEW_030:
            assert "hand-built" in comment and "(stage" in comment, eid
        elif eid in NOT_FROM_DATABASE:
            assert "experimental" in comment or "hand-built" in comment, eid
        else:
            assert re.search(r"PubChem CID \d+", comment) or re.search(r"idealized\b.*geometry", comment), (eid, comment)


def test_meta_and_example_load(server):
    st, m = server.get("/api/meta")
    assert st == 200
    assert [g["id"] for g in m["example_groups"]] == [g[0] for g in options.EXAMPLE_GROUPS]
    assert len(m["examples"]) == 157
    e = next(x for x in m["examples"] if x["id"] == "benzoquinone")
    assert e["group"] == "aromatic" and e["name_en"] == "1,4-Benzoquinone" and e["featured"] is False
    assert next(x for x in m["examples"] if x["id"] == "H2O")["featured"] is True
    st, s = server.post("/api/structure", {"example": "S2"})
    assert st == 200 and s["suggested_spin"] == 2 and s["example"] == "S2"
    st, s = server.post("/api/structure", {"example": "H2SO4"})
    assert st == 200 and s["formula"] == "H2SO4" and s["formula_html"] == "H<sub>2</sub>SO<sub>4</sub>"
    assert s["suggested_spin"] == 0
    st, s = server.post("/api/structure", {"text": "2\nx\nS 0 0 0\nS 0 0 1.889\n", "filename": "s2.xyz"})
    assert st == 200 and s["example"] is None and s["suggested_spin"] == 0   # a file: parity only
    # an ion: the charge is suggested with the structure (the page sets it), 2S from the charged count
    st, s = server.post("/api/structure", {"example": "TiF6_2minus"})
    assert st == 200 and s["suggested_charge"] == -2 and s["suggested_spin"] == 0 and s["formula"] == "TiF6"
    assert next(x for x in m["examples"] if x["id"] == "TiF6_2minus")["charge"] == -2
    st, s = server.post("/api/structure", {"example": "FeH2O6_2plus"})
    assert st == 200 and (s["suggested_charge"], s["suggested_spin"]) == (2, 4)
    st, s = server.post("/api/structure", {"example": "H2O"})
    assert st == 200 and s["suggested_charge"] == 0
    st, t = server.get("/api/examples/caffeine", text=True)
    assert st == 200 and t.split()[0] == "24"   # a Windows checkout has CRLF line ends


# Point group of every sample at the default tolerance (0.1 A): MOD's point group for the
# structures taken from it, the intended group for the experimental / hand-built ones, and
# for the 31 examples of 0.2.2 what the app found before 0.2.3.
POINT_GROUPS = {
    "H2": "Dinfh", "N2": "Dinfh", "O2": "Dinfh", "F2": "Dinfh", "HF": "Cinfv", "CO": "Cinfv",
    "OH": "Cinfv", "Li2": "Dinfh", "B2": "Dinfh", "Cl2": "Dinfh", "Br2": "Dinfh", "I2": "Dinfh",
    "HCl": "Cinfv", "HBr": "Cinfv", "HI": "Cinfv", "LiH": "Cinfv", "NO": "Cinfv", "S2": "Dinfh",
    "LiF": "Cinfv", "NaCl": "Cinfv", "CO2": "Dinfh", "HCN": "Cinfv", "H2O": "C2v", "H2S": "C2v",
    "O3": "C2v", "SO2": "C2v", "NO2": "C2v", "N2O": "Cinfv", "CS2": "Dinfh", "OCS": "Cinfv",
    "H2Se": "C2v", "OF2": "C2v", "BeH2": "Dinfh", "XeF2": "Dinfh", "NH3": "C3v", "CH4": "Td",
    "PH3": "C3v", "AsH3": "C3v", "SiH4": "Td", "GeH4": "Td", "H2O2": "C2", "N2H4": "C2",
    "BH3": "D3h", "B2H6": "D2h", "BF3": "D3h", "SF6": "Oh", "BCl3": "D3h", "NF3": "C3v",
    "PCl3": "C3v", "CF4": "Td", "CCl4": "Td", "SiCl4": "Td", "TiCl4": "Td", "SF4": "C2v",
    "ClF3": "C2v", "BrF5": "C4v", "PF5": "D3h", "PCl5": "D3h", "XeF4": "D4h", "MoF6": "Oh",
    "SO3": "D3h", "N2O4": "D2h", "HNO3": "Cs", "H2SO4": "C2", "H3PO4": "C1", "P4": "Td",
    "S8": "D4d", "C2H2": "Dinfh", "C2H4": "D2h", "C2H6": "D3d", "C3H8": "C2v", "butane": "C2h",
    "neopentane": "Td", "cyclopropane": "D3h", "cyclohexane": "D3d", "propene": "Cs", "butadiene": "C2h", "hexatriene": "C2h",
    "cyclobutadiene": "D2h", "cyclopentadiene": "C2v", "cyclooctatetraene": "D2d", "propyne": "C3v", "cubane": "Oh", "adamantane": "Td",
    "C6H6": "D6h", "toluene": "Cs", "naphthalene": "D2h", "anthracene": "D2h", "azulene": "C2v", "pyridine": "C2v",
    "pyrrole": "C2v", "furan": "C2v", "thiophene": "C2v", "imidazole": "Cs", "phenol": "Cs", "aniline": "C2v",
    "nitrobenzene": "C2v", "benzoquinone": "D2h", "H2CO": "C2v", "methanol": "Cs", "ethanol": "C1", "dimethyl_ether": "C2v",
    "ethylene_oxide": "C2v", "acetaldehyde": "Cs", "acetone": "C2v", "acrolein": "Cs", "formic_acid": "Cs", "acetic_acid": "Cs",
    "methylamine": "Cs", "formamide": "Cs", "urea": "C2v", "acetonitrile": "C3v", "nitromethane": "Cs", "CH3F": "C3v",
    "CH3Cl": "C3v", "CHCl3": "C3v", "DMSO": "Cs", "glycine": "Cs", "alanine": "C1", "adenine": "Cs",
    "thymine": "Cs", "guanine": "Cs", "cytosine": "Cs", "glucose": "C1", "caffeine": "Cs", "H": "Kh",
    "He": "Kh", "Li": "Kh", "Be": "Kh", "C": "Kh", "N": "Kh", "O": "Kh",
    "F": "Kh", "Ne": "Kh", "Na": "Kh", "Cl": "Kh", "Ti": "Kh",
    # 0.3.0
    "CH3": "D3h", "TiF6_2minus": "Oh", "CrCO6": "Oh", "NiCO4": "Td", "PtCl4_2minus": "D4h", "NiCN4_2minus": "D4h",
    "CoNH36_3plus": "S6", "FeH2O6_2plus": "Th", "Ar2": "Dinfh", "CH4_dimer": "D2h", "H2O_dimer": "Cs",
    "C6H6_dimer_T": "C2v", "HCN_HNC_TS": "Cs", "NH3_planar": "D3h", "C2H6_eclipsed": "D3h", "SN2_ClCH3Cl_TS": "D3h",
    "CH4_planar": "D4h", "H2O_linear": "Dinfh", "SF6_elongated": "D4h", "C2H4_twisted": "D2d",
}


def test_point_groups_of_all_samples():
    assert sorted(POINT_GROUPS) == sorted(IDS)
    found = {}
    for eid in IDS:
        symbols, X, _ = _read(eid)
        _, pg, _ = symmetry.analyze(symbols, X, options.DEFAULT_TOLERANCE, True)
        found[eid] = pg["schoenflies"]
    assert {k: v for k, v in found.items() if v != POINT_GROUPS[k]} == {}


def test_cyclopentadiene_is_c2v():
    # two in-plane moments of inertia that are nearly equal by accident (0.5036, 0.5102):
    # only the smallest eigen_tolerance of symmetry._detect finds the in-plane C2 axis
    symbols, X, _ = _read("cyclopentadiene")
    _, pg, sym = symmetry.analyze(symbols, X, options.DEFAULT_TOLERANCE, True)
    assert pg["schoenflies"] == "C2v" and pg["kind"] == "table" and len(sym["ops"]) == 4
    assert pg["max_shift"] < 1e-6
