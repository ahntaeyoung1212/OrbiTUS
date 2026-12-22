"""Crystal structures (OrbiTUS 0.3, stage SF): reading CIF / POSCAR, the primitive
cell of CrystOD / spglib, space group, conventional cell, neighbours, vacuum
directions, GTH basis plans and the bundled crystal samples.

The calculation cell is the spglib standardised primitive cell that CrystOD's
``SymmetryAdaptedOrbitalBasis`` builds (symprec 1e-3), so that seekpath's band
path, CrystOD's irreps and the PySCF cell share one frame.

Heavy imports (pymatgen, spglib, CrystOD, PySCF) stay inside the functions.
"""

from __future__ import annotations

import math
import os
import re

import numpy as np

from . import xyzio
from ..i18n import Text, plural, tr

SYMPREC = 1e-3
VACUUM_MIN = 7.0        # Å: an empty slab at least this thick along a lattice direction = vacuum
VACUUM_RECOMMENDED = 10.0
MAX_ATOMS_WARN = 8      # primitive cell: more atoms -> warning about time / memory
MAX_ATOMS = 16          # primitive cell: more atoms -> refused

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "crystals")

# metals (for the cutoff rule "150 Ha when Na, Mg or a molopt metal is present")
_NONMETALS = {"H", "He", "B", "C", "N", "O", "F", "Ne", "Si", "P", "S", "Cl", "Ar", "Ge", "As", "Se", "Br",
              "Kr", "Sb", "Te", "I", "Xe", "At", "Rn"}

CRYSTAL_SYSTEMS = [(2, "triclinic", Text("三斜晶系", "triclinic")), (15, "monoclinic", Text("単斜晶系", "monoclinic")),
                   (74, "orthorhombic", Text("直方晶系", "orthorhombic")), (142, "tetragonal", Text("正方晶系", "tetragonal")),
                   (167, "trigonal", Text("三方晶系", "trigonal")), (194, "hexagonal", Text("六方晶系", "hexagonal")),
                   (230, "cubic", Text("立方晶系", "cubic"))]


class CrystalError(Exception):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


# ------------------------------------------------------------------ samples
# id, label (both languages), English name, file, recommended note. Lattice constants: the
# scout's list of values it is sure about (pbc_report.md section 1); sources in the report.
SAMPLES = [
    {"id": "crystal-C", "label": Text("ダイヤモンド", "Diamond"),
     "name_en": "Diamond", "file": "C_diamond.cif"},
    {"id": "crystal-Si", "label": Text("ケイ素 (ダイヤモンド構造)", "Silicon (diamond structure)"),
     "name_en": "Silicon", "file": "Si.cif"},
    {"id": "crystal-Ge", "label": Text("ゲルマニウム", "Germanium"),
     "name_en": "Germanium", "file": "Ge.cif"},
    {"id": "crystal-GaAs", "label": Text("ヒ化ガリウム (閃亜鉛鉱型)", "Gallium arsenide (zinc blende)"),
     "name_en": "Gallium arsenide", "file": "GaAs.cif"},
    {"id": "crystal-ZnS", "label": Text("硫化亜鉛 (閃亜鉛鉱型)", "Zinc sulfide (zinc blende)"),
     "name_en": "Zinc sulfide (zincblende)", "file": "ZnS.cif"},
    {"id": "crystal-NaCl", "label": Text("塩化ナトリウム (岩塩型)", "Sodium chloride (rock salt)"),
     "name_en": "Sodium chloride (rock salt)", "file": "NaCl.cif"},
    {"id": "crystal-LiF", "label": Text("フッ化リチウム (岩塩型)", "Lithium fluoride (rock salt)"),
     "name_en": "Lithium fluoride", "file": "LiF.cif"},
    {"id": "crystal-MgO", "label": Text("酸化マグネシウム (岩塩型)", "Magnesium oxide (rock salt)"),
     "name_en": "Magnesium oxide", "file": "MgO.cif"},
    {"id": "crystal-Al", "label": Text("アルミニウム (金属，fcc)", "Aluminum (metal, fcc)"),
     "name_en": "Aluminium", "file": "Al.cif"},
    {"id": "crystal-graphene", "label": Text("グラフェン (2 次元)", "Graphene (2D)"),
     "name_en": "Graphene", "file": "graphene.vasp"},
    {"id": "crystal-Hchain", "label": Text("水素原子の鎖 (等間隔 1.0 Å，モデル)", "Equally spaced hydrogen chain (1.0 Å, model)"),
     "name_en": "Hydrogen chain (equidistant)",
     "file": "H_chain.vasp"},
    {"id": "crystal-Hchain2", "label": Text("水素原子の鎖 (二量化 0.9/1.1 Å，モデル)", "Dimerized hydrogen chain (0.9/1.1 Å, model)"),
     "name_en": "Hydrogen chain (dimerised)",
     "file": "H_chain_dimerised.vasp"},
]


# formulas that the file name does not give; each is the reduced formula of the header (formula_of)
SAMPLE_FORMULAS = {"crystal-graphene": "C", "crystal-Hchain": "H", "crystal-Hchain2": "H2"}


def sample_list():
    out = []
    for e in SAMPLES:
        path = os.path.join(DATA_DIR, e["file"])
        if not os.path.exists(path):
            continue
        from .xyzio import formula_html
        f = SAMPLE_FORMULAS.get(e["id"], e["id"].replace("crystal-", ""))
        out.append({"id": e["id"], "label": e["label"], "name_en": e["name_en"], "group": "crystal",
                    "kind": "crystal", "featured": False, "formula": f, "formula_html": formula_html(f)})
    return out


def sample_path(sample_id):
    for e in SAMPLES:
        if e["id"] == sample_id:
            return os.path.join(DATA_DIR, e["file"])
    return None


def sample_label(sample_id):
    for e in SAMPLES:
        if e["id"] == sample_id:
            return e
    return None


# ------------------------------------------------------------------ reading

def looks_like_crystal_file(filename: str) -> bool:
    base = os.path.basename(filename or "")
    low = base.lower()
    return (low.endswith((".cif", ".vasp", ".poscar", ".contcar"))
            or low.startswith(("poscar", "contcar")))


def parse(text: str, filename: str = "", fmt: str | None = None):
    """(lattice 3x3 Å rows, symbols, frac) of the cell in a CIF or POSCAR text.

    Disordered / partially occupied structures are refused (CrystalError)."""
    import warnings
    if not isinstance(text, str) or not text.strip():
        raise CrystalError("bad_file", tr("ファイルが空です．", "The file is empty."))
    low = os.path.basename(filename or "").lower()
    if low.endswith((".xyz", ".sdf", ".mol")):
        raise CrystalError("bad_file", tr("これは分子のファイル（.xyz / .sdf / .mol）です．結晶には単位胞が必要です．"
                                          "結晶は CIF か POSCAR / CONTCAR で読み込んでください．",
                                          "This is a file of a molecule (.xyz / .sdf / .mol). A crystal needs a unit cell. "
                                          "Load crystals from a CIF or POSCAR / CONTCAR file."))
    if fmt is None:
        fmt = "cif" if (low.endswith(".cif") or "_cell_length_a" in text) else "poscar"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if fmt == "cif":
                from pymatgen.io.cif import CifParser
                parser = CifParser.from_str(text, occupancy_tolerance=1.0)
                structs = parser.parse_structures(primitive=False)
                if not structs:
                    raise ValueError("no structure in the CIF")
                st = structs[0]
            else:
                # own reader: pymatgen.io.vasp imports .outputs -> lxml (excluded from the frozen app)
                lat, symbols, frac = read_poscar(text)
                return _checked(lat, symbols, frac)
    except CrystalError:
        raise
    except Exception as exc:  # noqa: BLE001
        kind = "CIF" if fmt == "cif" else "POSCAR"
        raise CrystalError("bad_file", tr(f"{kind} ファイルとして読めませんでした．ファイルの中身を確かめてください．",
                              f"The file could not be read as a {kind} file. Check the contents of the file."),
                           f"{type(exc).__name__}: {exc}")
    if not st.is_ordered:
        raise CrystalError("disordered", tr("この構造は原子の席が部分的に占有されている（不規則な）構造です．"
                                            "このアプリでは，すべての席が 1 種類の原子で占められた構造だけを扱えます．",
                                            "Some atomic sites of this structure are only partially occupied (a disordered "
                                            "structure). This app can treat only structures in which every site is fully "
                                            "occupied by one kind of atom."))
    symbols = []
    for site in st:
        sp = site.specie
        el = getattr(sp, "symbol", None) or str(sp)      # pymatgen's element symbol (Pu stays Pu)
        if el in ("D", "T"):
            el = "H"
        if el not in xyzio.Z_OF:
            raise CrystalError("bad_element", missing_message([el]))
        symbols.append(el)
    if not symbols:
        raise CrystalError("bad_file", tr("原子がありません．", "There are no atoms."))
    return _checked(np.array(st.lattice.matrix, float), symbols, np.array(st.frac_coords, float))


def _checked(lat, symbols, frac):
    if not symbols:
        raise CrystalError("bad_file", tr("原子がありません．", "There are no atoms."))
    lat = np.asarray(lat, float)
    if abs(np.linalg.det(lat)) < 1e-6:
        raise CrystalError("bad_file", tr("格子ベクトルが平行か，3 本が同じ平面の上にあるため，単位胞の体積が 0 です．",
                                          "The lattice vectors are parallel or lie in one plane, so the volume of the unit cell is 0."))
    return lat, list(symbols), np.asarray(frac, float) % 1.0


def _poscar_element(tok):
    el = re.split(r"[_/.]", tok.strip())[0]
    el = el[:1].upper() + el[1:].lower()
    if el in ("D", "T"):
        el = "H"
    if el not in xyzio.Z_OF:
        raise CrystalError("bad_element", missing_message([el]) if el.isalpha() and len(el) <= 2
                           else tr(f"POSCAR の元素名「{tok}」を読めません．", f"The element name '{tok}' in the POSCAR file cannot be read."))
    return el


def read_poscar(text):
    """(lattice Å rows, symbols, frac) of a VASP 5/6 POSCAR / CONTCAR (element names on line 6;
    scale factor, negative = volume, or three factors; Selective dynamics; Direct / Cartesian)."""
    lines = [ln for ln in text.splitlines()]
    while lines and not lines[-1].strip():
        lines.pop()
    if len(lines) < 8:
        raise ValueError("too few lines")
    sc = [float(x) for x in lines[1].split()[:3] if _isnum(x)]
    lat = np.array([[float(x) for x in lines[i].split()[:3]] for i in (2, 3, 4)], float)
    if len(sc) == 3:
        fac = np.array(sc)
    elif sc and sc[0] < 0:
        fac = np.full(3, (abs(sc[0]) / abs(np.linalg.det(lat))) ** (1.0 / 3.0))
    elif sc:
        fac = np.full(3, sc[0])
    else:
        raise ValueError("no scale factor")
    lat = lat * fac[None, :] if len(sc) == 3 else lat * fac[0]
    toks = _strip_comment(lines[5]).split()
    if not toks or _isnum(toks[0]):
        raise CrystalError("bad_file", tr("POSCAR の 6 行目に元素名がありません（VASP 4 形式）．"
                                          "6 行目に元素名（例: Si）を入れた VASP 5 形式にしてください．",
                                          "Line 6 of the POSCAR file has no element names (VASP 4 format). "
                                          "Use the VASP 5 format, with the element names (e.g. Si) on line 6."))
    species = [_poscar_element(t) for t in toks]
    ctoks = _strip_comment(lines[6]).split()
    if not ctoks or not all(x.isdigit() for x in ctoks):
        raise CrystalError("bad_file", tr("POSCAR の 7 行目（原子の数）が読めません．",
                                          "Line 7 of the POSCAR file (the numbers of atoms) cannot be read."))
    if len(ctoks) != len(species):
        raise CrystalError("bad_file", tr(f"POSCAR の元素名が {len(species)} 個（{' '.join(species)}），原子の数が "
                                          f"{len(ctoks)} 個（{' '.join(ctoks)}）で，数が合いません．6 行目と 7 行目を確かめてください．",
                                          f"The POSCAR file has {len(species)} element {plural(len(species), 'name', 'names')} "
                                          f"({' '.join(species)}) but {len(ctoks)} {plural(len(ctoks), 'atom count', 'atom counts')} "
                                          f"({' '.join(ctoks)}). Check lines 6 and 7."))
    counts = [int(x) for x in ctoks]
    i = 7
    if lines[i].strip()[:1] in ("s", "S"):
        i += 1
    cart = lines[i].strip()[:1] in ("c", "C", "k", "K")
    i += 1
    n = sum(counts)
    xyz = np.array([[float(x) for x in lines[i + j].split()[:3]] for j in range(n)], float)
    if cart:
        frac = np.linalg.solve(lat.T, (xyz * fac[None, :]).T).T
    else:
        frac = xyz
    symbols = [el for el, c in zip(species, counts) for _ in range(c)]
    return lat, symbols, frac


def _strip_comment(line):
    """A POSCAR line without a trailing comment (! or #)."""
    for c in ("!", "#"):
        if c in line:
            line = line.split(c, 1)[0]
    return line


def _isnum(x):
    try:
        float(x)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------- symmetry and cells

def symmetry_basis(lattice, frac, symbols, symprec=SYMPREC):
    """CrystOD's SymmetryAdaptedOrbitalBasis of the cell (public API); its
    ``primitive_cell`` is the spglib standardised primitive cell."""
    from crystod import salc
    from phonopy.structure.atoms import PhonopyAtoms
    pa = PhonopyAtoms(symbols=list(symbols), cell=np.asarray(lattice, float),
                      scaled_positions=np.asarray(frac, float))
    return salc.SymmetryAdaptedOrbitalBasis(cell=pa, symprec=symprec, quiet=True)


def primitive_of(lattice, frac, symbols, symprec=SYMPREC):
    """(lattice, frac, symbols, basis) of the primitive cell used for every calculation."""
    B = symmetry_basis(lattice, frac, symbols, symprec)
    pc = B.primitive_cell
    return np.array(pc.cell, float), np.array(pc.scaled_positions, float) % 1.0, list(pc.symbols), B


def _dataset_get(ds, key):
    if isinstance(ds, dict):
        return ds.get(key)
    return getattr(ds, key, None)


def crystal_system(number):
    """(English name = code, ``Text`` for the page)."""
    for top, en, text in CRYSTAL_SYSTEMS:
        if number <= top:
            return en, text
    return "unknown", Text("不明", "unknown")


def cell_parameters(lattice):
    L = np.asarray(lattice, float)
    a, b, c = (float(np.linalg.norm(v)) for v in L)

    def ang(u, v):
        return float(np.degrees(np.arccos(np.clip(np.dot(u, v) / np.linalg.norm(u) / np.linalg.norm(v), -1, 1))))
    return {"a": a, "b": b, "c": c, "alpha": ang(L[1], L[2]), "beta": ang(L[0], L[2]), "gamma": ang(L[0], L[1]),
            "volume": float(abs(np.linalg.det(L)))}


def vacuum_directions(lattice, frac, threshold=VACUUM_MIN):
    """Per lattice direction i: the thickest empty slab (Å) between atom planes
    perpendicular to the reciprocal vector b_i; vacuum when >= threshold."""
    L = np.asarray(lattice, float)
    Binv = np.linalg.inv(L).T           # rows = reciprocal vectors / 2π
    out = []
    f = np.asarray(frac, float) % 1.0
    for i in range(3):
        spacing = 1.0 / np.linalg.norm(Binv[i])     # distance between lattice planes (Å)
        x = np.sort(f[:, i])
        gaps = np.diff(np.concatenate([x, [x[0] + 1.0]]))
        g = float(gaps.max() * spacing)
        out.append({"gap": g, "vacuum": g >= threshold})
    return out


def neighbor_shells(lattice, frac, symbols, equivalent, r_max=None, n_shells=2):
    """Nearest-neighbour shells of each symmetry-distinct atom: [{atom, el, shells: [{el, d, n}]}]."""
    from pymatgen.core import Lattice, Structure
    L = np.asarray(lattice, float)
    st = Structure(Lattice(L), symbols, frac)
    if r_max is None:
        r_max = 4.5
    out = []
    for i in sorted(set(int(e) for e in equivalent)):
        nb = st.get_neighbors(st[i], r_max)
        rows = sorted((round(float(n.nn_distance), 3), str(n.specie.symbol if hasattr(n.specie, "symbol") else n.specie))
                      for n in nb)
        shells = []
        for d, el in rows:
            if shells and abs(shells[-1]["d"] - d) < 0.02 and shells[-1]["el"] == el:
                shells[-1]["n"] += 1
                continue
            # a new distance: stop after n_shells distinct distances
            dists = sorted({s["d"] for s in shells})
            if len(dists) >= n_shells and all(abs(d - x) >= 0.02 for x in dists):
                break
            shells.append({"el": el, "d": d, "n": 1})
        out.append({"atom": i, "el": symbols[i], "shells": shells})
    return out


# ------------------------------------------------------------ GTH basis plans

_BASIS_OK: dict = {}
_PP_OK: dict = {}


def basis_has(basis, el):
    key = (basis, el)
    if key not in _BASIS_OK:
        try:
            from pyscf.pbc.gto import basis as pbasis
            _BASIS_OK[key] = bool(pbasis.load(basis, el))
        except Exception:
            _BASIS_OK[key] = False
    return _BASIS_OK[key]


def pseudo_valence(pseudo, el):
    """Number of valence electrons of the GTH pseudopotential, or None."""
    key = (pseudo, el)
    if key not in _PP_OK:
        try:
            from pyscf.pbc.gto import pseudo as ppseudo
            pp = ppseudo.load(pseudo, el)
            _PP_OK[key] = int(sum(pp[0])) if pp else None
        except Exception:
            _PP_OK[key] = None
    return _PP_OK[key]


BASIS_FAMILIES = ("gth-szv", "gth-dzvp", "gth-szv-molopt-sr", "gth-dzvp-molopt-sr")
PSEUDOS = ("gth-pade", "gth-pbe")


def element_support(el):
    """What PySCF's own tables have for an element: {"basis": [...], "pseudo": [...]}."""
    return {"basis": [b for b in BASIS_FAMILIES if basis_has(b, el)],
            "pseudo": [p for p in PSEUDOS if pseudo_valence(p, el)]}


def missing_message(elements, family=None):
    """Refusal naming each element and what PySCF has for it."""
    parts = []
    for el in elements:
        sup = element_support(el)
        if not sup["basis"] and not sup["pseudo"]:
            parts.append(tr(f"{el}（GTH 基底も GTH 擬ポテンシャルもありません）",
                            f"{el} (neither a GTH basis set nor a GTH pseudopotential)"))
        elif not sup["basis"]:
            parts.append(tr(f"{el}（擬ポテンシャル {', '.join(sup['pseudo'])} はありますが，GTH 基底がありません）",
                            f"{el} (has the pseudopotential {', '.join(sup['pseudo'])}, but no GTH basis set)"))
        elif not sup["pseudo"]:
            parts.append(tr(f"{el}（基底 {', '.join(sup['basis'])} はありますが，GTH 擬ポテンシャルがありません）",
                            f"{el} (has the basis set {', '.join(sup['basis'])}, but no GTH pseudopotential)"))
        else:
            parts.append(tr(f"{el}（使える基底: {', '.join(sup['basis'])}；擬ポテンシャル: {', '.join(sup['pseudo'])}）",
                            f"{el} (available basis sets: {', '.join(sup['basis'])}; pseudopotentials: {', '.join(sup['pseudo'])})"))
    head = (tr(f"基底「{family}」と GTH 擬ポテンシャルがそろわない元素があります: ",
               f"The basis set {family} and a GTH pseudopotential are not both available for: ") if family
            else tr("結晶の計算に使う GTH 基底と擬ポテンシャル（PySCF の表）がない元素があります: ",
                    "PySCF has no GTH basis set and pseudopotential, which crystal calculations need, for: "))
    tail = (tr("．基底（結晶）をほかのものに変えてください．", ". Choose another basis set (crystal).") if family
            else tr("．この元素を含む結晶は計算できません．", ". Crystals that contain such an element cannot be calculated."))
    return head + tr("，", ", ").join(parts) + tail


def basis_plan(symbols, family="gth-szv", xc="lda"):
    """Basis and pseudopotential actually used: the plain GTH set when every element
    has it, else the ``-molopt-sr`` set with ``gth-pbe``. None when impossible."""
    els = sorted(set(symbols))
    pp_plain = "gth-pbe" if xc == "pbe" else "gth-pade"
    if all(basis_has(family, el) and pseudo_valence(pp_plain, el) for el in els):
        return _with_upgrades({"basis": family, "pseudo": pp_plain, "molopt": False}, els, xc)
    mol = f"{family}-molopt-sr"
    if all(basis_has(mol, el) and pseudo_valence("gth-pbe", el) for el in els):
        return _with_upgrades({"basis": mol, "pseudo": "gth-pbe", "molopt": True}, els, xc)
    return None


def element_nao(basis, el):
    """Number of (spherical) basis functions of one atom."""
    from pyscf.pbc.gto import basis as pbasis
    n = 0
    for shell in pbasis.load(basis, el):
        l = shell[0]
        nctr = len(shell[1]) - 1 if not isinstance(shell[1], (int, float)) else len(shell[2]) - 1
        n += (2 * l + 1) * nctr
    return n


def is_full_shell(basis, pseudo, el):
    """True when the atom's valence electrons fill every function of its basis (no empty
    valence function: Mg, Be, Ca, Sr, Ba, Pd and the noble gases with the minimal set)."""
    q = pseudo_valence(pseudo, el)
    return bool(q) and q >= 2 * element_nao(basis, el)


def larger_basis(basis):
    return basis.replace("szv", "dzvp") if "szv" in basis else None


# Fixes 3: large-core pseudopotentials with a matching basis in PySCF's own tables.  Mg's
# default GTH potential keeps the 2s2p semicore (q10): its tight functions need 300 Ha and
# ~1 h on a laptop.  The q2 potential (3s² only) with DZVP-MOLOPT-SR-GTH-q2 (BASIS_MOLOPT_UCL:
# 2s + 1p, α ≤ 1.5) runs at 80 Ha.  Other alkaline-earth / alkali metals have no matching
# large-core basis in PySCF 2.15 (Ca, Sr, Ba: q10 only; Na, Be: only UZH sets made for other
# potentials), so they keep the default.
LARGE_CORE = {"Mg": {"basis": "DZVP-MOLOPT-SR-GTH-q2", "pseudo": {"lda": "gth-pade-q2", "pbe": "gth-pbe-q2"},
                     "q": 2, "text": Text("Mg は 3s 電子 2 個だけを価電子にする擬ポテンシャル（GTH-q2，2s2p は内殻）",
                                       "a pseudopotential that treats only the two 3s electrons of Mg as valence electrons "
                                       "(GTH-q2, with 2s2p in the core)")}}


def _with_upgrades(plan, els, xc="lda"):
    """Fixes 2 (R1): an element whose minimal set is completely filled gets the larger set
    (gth-dzvp, same pseudopotential): without its empty valence functions (Mg 3p) the solid is
    described wrongly.  ``basis_map`` (element -> basis) is then what the cell uses."""
    up = {}
    pmap = {}
    large = {}
    for el in els:
        lc = LARGE_CORE.get(el)
        if lc and basis_has(lc["basis"], el) and pseudo_valence(lc["pseudo"][xc], el):
            up[el] = lc["basis"]
            pmap[el] = lc["pseudo"][xc]
            large[el] = lc["text"]
            continue
        if is_full_shell(plan["basis"], plan["pseudo"], el):
            big = larger_basis(plan["basis"])
            if big and basis_has(big, el):
                up[el] = big
    plan["upgraded"] = {el: b for el, b in up.items() if el not in large}
    plan["large_core"] = large
    plan["basis_map"] = {el: up.get(el, plan["basis"]) for el in els} if up else None
    plan["pseudo_map"] = {el: pmap.get(el, plan["pseudo"]) for el in els} if pmap else None
    plan["full_shell"] = [el for el in els if el not in up and is_full_shell(plan["basis"], plan["pseudo"], el)]
    return plan


def element_pseudo(rc_or_plan, el):
    return ((rc_or_plan.get("pseudo_map") or {}).get(el)) or rc_or_plan["pseudo"]


def is_metal_element(el):
    return el not in _NONMETALS


# Fixes 1 (F5): the automatic plane-wave cutoff follows the tightest Gaussian exponent α (bohr⁻²)
# of the element's basis.  Measured on the 12 samples (LDA, gth-szv, k 2, against 250-300 Ha):
# α < 5 (C, Si, Ge, Al, As, S, Cl) is converged at 60-80 Ha; Ga, Zn, Li, F, O, H (α 6-11) need
# 100-120 Ha; Na (17.7) 200 Ha; Mg (28.5) 300 Ha.  PySCF's estimate_ke_cutoff is far too
# conservative here (C: 259-423 Ha for precision 1e-4…1e-8, while 60 Ha is converged).
KE_STEPS = ((5.0, 80.0), (12.0, 120.0), (20.0, 200.0))
KE_MAX = 300.0


def max_exponent(basis, el):
    from pyscf.pbc import gto as pgto
    try:
        bs = pgto.basis.load(basis, el)
    except Exception:  # noqa: BLE001
        return None
    return max(float(p[0]) for sh in bs for p in sh[1:] if isinstance(p, (list, tuple)))


def element_ke_cutoff(el, basis="gth-szv"):
    a = max_exponent(basis, el)
    if a is None:
        return KE_MAX
    for lim, ke in KE_STEPS:
        if a < lim:
            return ke
    return KE_MAX


def auto_ke_cutoff(symbols, plan):
    basis = (plan or {}).get("basis") or "gth-szv"
    bmap = (plan or {}).get("basis_map") or {}
    return max(element_ke_cutoff(el, bmap.get(el, basis)) for el in set(symbols))


def n_valence(symbols, pseudo="gth-pade", pseudo_map=None):
    n = 0
    for el in symbols:
        v = pseudo_valence((pseudo_map or {}).get(el) or pseudo, el)
        if v is None:
            v = pseudo_valence("gth-pbe", el)
        if v is None:
            return None
        n += v
    return n


# ------------------------------------------------------------ the Structure

def _atoms_json(symbols, cart):
    return [{"el": s, "x": round(float(x), 6), "y": round(float(y), 6), "z": round(float(z), 6)}
            for s, (x, y, z) in zip(symbols, np.asarray(cart, float))]


def _fmt_spacegroup_html(symbol):
    """'Fd-3m' -> 'Fd3̄m' style HTML (bar over the digit), '_' -> subscript."""
    import re
    s = symbol.replace("_", "<sub>").split("/")
    html = "/".join(s)
    html = re.sub(r"<sub>(\d)", r"<sub>\1</sub>", html)
    # bar as a combining overline (U+0305): the page's safeHtml keeps only <sub> / <sup>
    html = re.sub(r"-(\d)", "\\1\u0305", html)
    return html


def analyze(lattice, frac, symbols, symprec=SYMPREC):
    """Primitive cell + everything the Structure needs (no revision, no name).

    Returns (prim, info): ``prim`` = {lattice, frac, symbols} (the calculation cell),
    ``info`` = the JSON parts of the Structure."""
    import spglib
    lat, f, syms, B = primitive_of(lattice, frac, symbols, symprec)
    ds = B.spglib_dataset
    number = int(_dataset_get(ds, "number"))
    symbol = str(_dataset_get(ds, "international"))
    pg = str(_dataset_get(ds, "pointgroup"))
    equivalent = [int(x) for x in _dataset_get(ds, "equivalent_atoms")]
    if len(equivalent) != len(syms):
        # the dataset belongs to the input cell: recompute for the primitive cell
        nums = [xyzio.Z_OF[s] for s in syms]
        d2 = spglib.get_symmetry_dataset((lat, f, nums), symprec=symprec)
        equivalent = [int(x) for x in _dataset_get(d2, "equivalent_atoms")]
    nums = [xyzio.Z_OF[s] for s in syms]
    conv = spglib.standardize_cell((lat, f, nums), to_primitive=False, no_idealize=False, symprec=symprec)
    if conv is not None:
        clat, cfrac, cnum = conv
        conventional = {"lattice": np.round(np.asarray(clat, float), 6).tolist(),
                        "symbols": [xyzio.ELEMENTS[int(z)] for z in cnum],
                        "frac": np.round(np.asarray(cfrac, float) % 1.0, 6).tolist()}
    else:
        conventional = None
    vac = vacuum_directions(lat, f)
    periodic = [not v["vacuum"] for v in vac]
    dim = int(sum(periodic))
    cs_en, cs_ja = crystal_system(number)
    cart = f @ lat
    info = {
        "kind": "crystal",
        "lattice": np.round(lat, 6).tolist(),
        "symbols": list(syms),
        "frac": np.round(f, 6).tolist(),
        "coords": np.round(cart, 6).tolist(),
        "atoms": _atoms_json(syms, cart),
        "natoms": len(syms),
        "cell": {k: round(v, 4) for k, v in cell_parameters(lat).items()},
        "spacegroup": {"number": number, "symbol": symbol, "symbol_html": _fmt_spacegroup_html(symbol),
                       "crystal_system": cs_en, "crystal_system_ja": cs_ja, "point_group": pg},
        "equivalent_atoms": equivalent,
        "dimensionality": dim,
        "periodic": periodic,
        "vacuum": [round(v["gap"], 3) for v in vac],
        "conventional": conventional,
        "neighbors": neighbor_shells(lat, f, syms, equivalent),
    }
    return {"lattice": lat, "frac": f, "symbols": syms}, info


def check_cell(symbols, info):
    """Refusals and warnings of a primitive cell (size, elements, vacuum)."""
    n = len(symbols)
    warnings = []
    if n > MAX_ATOMS:
        raise CrystalError("too_large", tr(f"基本単位胞に原子が {n} 個あります．結晶の計算で扱えるのは {MAX_ATOMS} 個までです．"
                                           "もっと小さな単位胞の結晶を選んでください．",
                                           f"The primitive cell has {n} atoms. Crystal calculations can treat at most "
                                           f"{MAX_ATOMS} atoms. Choose a crystal with a smaller unit cell."))
    if n > MAX_ATOMS_WARN:
        # Text, not tr: the structure outlives a change of the language
        warnings.append(Text(f"基本単位胞に原子が {n} 個あります．{MAX_ATOMS_WARN} 個を超えると計算に時間がかかり，"
                             "メモリーも多く使います（数 GB）．k 点を少なくして試してください．",
                             f"The primitive cell has {n} atoms. With more than {MAX_ATOMS_WARN} atoms, calculations take a "
                             "long time and use much memory (several GB). Try with fewer k points."))
    missing = [el for el in sorted(set(symbols)) if basis_plan([el], "gth-szv") is None]
    if missing:
        raise CrystalError("bad_element", missing_message(missing))
    for i, (gap, per) in enumerate(zip(info["vacuum"], info["periodic"])):
        if not per and gap < VACUUM_RECOMMENDED:
            warnings.append(Text(f"格子ベクトル {'abc'[i]} の方向の真空層が {gap:.1f} Å です．"
                                 f"隣の層（鎖）との相互作用を避けるには {VACUUM_RECOMMENDED:.0f} Å 以上が必要です．",
                                 f"The vacuum along the lattice vector {'abc'[i]} is {gap:.1f} Å thick. At least "
                                 f"{VACUUM_RECOMMENDED:.0f} Å is needed to avoid interactions with the neighboring layers (chains)."))
    if info["dimensionality"] == 0:
        raise CrystalError("no_periodic", tr("どの方向にも周期がありません（すべての方向が真空です）．分子として読み込んでください．",
                                             "The structure is not periodic in any direction (there is vacuum in all directions). "
                                             "Load it as a molecule."))
    return warnings


def formula_of(symbols):
    """Reduced formula in Hill-like order with a conventional cation-first order for binaries."""
    from pymatgen.core import Composition
    comp = Composition("".join(symbols))
    formula, factor = comp.get_reduced_formula_and_factor()
    if factor < 1:   # pymatgen writes H as H2 (O2, Li2O2, ...): not for a cell with fewer atoms than that
        return "".join(f"{el}{n if n > 1 else ''}" for el, n in
                       ((el.symbol, round(comp[el])) for el in sorted(comp, key=lambda el: el.X)))
    return formula


def write_cif(path, lattice, symbols, frac, title="OrbiTUS"):
    from pymatgen.core import Lattice, Structure
    from pymatgen.io.cif import CifWriter
    st = Structure(Lattice(np.asarray(lattice, float)), symbols, frac)
    CifWriter(st).write_file(path)


def poscar_text(lattice, symbols, frac, title="OrbiTUS"):
    """VASP 5 POSCAR (Direct) written here (no pymatgen.io.vasp: it needs lxml)."""
    order = []
    for el in symbols:
        if el not in order:
            order.append(el)
    frac = np.asarray(frac, float)
    out = [title.replace("\n", " "), "1.0"]
    out += ["  " + " ".join(f"{x:21.16f}" for x in v) for v in np.asarray(lattice, float)]
    out.append("  " + " ".join(order))
    out.append("  " + " ".join(str(sum(1 for s_ in symbols if s_ == el)) for el in order))
    out.append("Direct")
    for el in order:
        for s_, f in zip(symbols, frac):
            if s_ == el:
                out.append(" ".join(f"{x:20.16f}" for x in f) + f" {el}")
    return "\n".join(out) + "\n"


def seekpath_path(lattice, frac, symbols, periodic=(True, True, True), symprec=SYMPREC, n_total=90):
    """Band path of the primitive cell from seekpath, in the fractional
    reciprocal coordinates of ``lattice`` (the PySCF cell).

    Returns dict {kfrac (n,3), x (n,) path length in 1/Å, ticks [{i, x, label}],
    breaks [index where a new continuous piece starts], special {label: kfrac},
    segments [[a, b]], same_lattice}. Segments with a component along a vacuum
    direction are dropped."""
    import seekpath
    L = np.asarray(lattice, float)
    nums = [xyzio.Z_OF[s] for s in symbols]
    r = seekpath.get_path((L, np.asarray(frac, float), nums), symprec=symprec)
    Lsp = np.asarray(r["primitive_lattice"], float)
    same = bool(np.allclose(Lsp, L, atol=1e-4))
    # fractional k of seekpath's primitive cell -> fractional k of our cell (same Cartesian frame)
    T = np.linalg.inv(Lsp).T @ L.T
    coords = {lab: np.asarray(v, float) @ T for lab, v in r["point_coords"].items()}
    per = np.asarray(periodic, bool)

    def keep(lab):
        k = coords[lab]
        return bool(np.all(np.abs(k[~per]) < 1e-8))
    segs = [(a, b) for a, b in r["path"] if keep(a) and keep(b) and a != b]
    rec = 2 * np.pi * np.linalg.inv(L).T            # rows = b_i (1/Å)
    lengths = [float(np.linalg.norm((coords[b] - coords[a]) @ rec)) for a, b in segs]
    total = sum(lengths) or 1.0
    kpts, xs, ticks, breaks = [], [], [], []
    x0 = 0.0
    for i, ((a, b), ln) in enumerate(zip(segs, lengths)):
        n = max(4, int(round(n_total * ln / total)))
        cont = i > 0 and segs[i - 1][1] == a
        start = 1 if cont else 0
        if i > 0 and not cont:
            breaks.append(len(kpts))
            ticks[-1]["label"] = ticks[-1]["label"] + "|" + a
        t = np.linspace(0.0, 1.0, n + 1)[start:]
        for tt in t:
            kpts.append(coords[a] + tt * (coords[b] - coords[a]))
            xs.append(x0 + tt * ln)
        if not cont:
            if i == 0:
                ticks.append({"i": 0, "x": x0, "label": a})
        ticks.append({"i": len(kpts) - 1, "x": x0 + ln, "label": b})
        x0 += ln
    special = {}
    for a, b in segs:
        special.setdefault(a, coords[a])
        special.setdefault(b, coords[b])
    return {"kfrac": np.array(kpts), "x": np.array(xs), "ticks": ticks, "breaks": breaks,
            "special": special, "segments": [list(s) for s in segs], "same_lattice": same}
