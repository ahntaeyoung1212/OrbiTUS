"""Basis sets, functionals, methods, examples and the cost estimate.

The lists follow the professor's pyscf-cli (``core.BASIS_SETS`` and
``core.XC_FUNCTIONALS``: 24 basis sets, 10 functionals); the notes are short
texts for the students in Japanese (「，」「．」) and English (``i18n.Text``).
"""

from __future__ import annotations

import os

from ..i18n import Text, plural, tr
from . import xyzio

# Molecule defaults of the registered settings (filled by register_setting below,
# in registration order: theory, xc, basis, charge, spin, method, then features).
DEFAULT_SETTINGS: dict = {}
DEFAULT_TOLERANCE = 0.1

# (id, label, group, note)
BASIS_SETS = [
    ("sto-3g", "STO-3G", Text("最小基底", "Minimal basis set"),
     Text("最も小さい基底．計算は速いが精度は低い．最初の練習に．", "The smallest basis set. Fast, but not accurate. Good for first exercises.")),
    ("3-21g", "3-21G", Text("分割原子価 (double-ζ)", "Split-valence (double-ζ)"),
     Text("小さな分割原子価基底．速いが粗い．", "A small split-valence basis set. Fast but rough.")),
    ("6-31g", "6-31G", Text("分割原子価 (double-ζ)", "Split-valence (double-ζ)"),
     Text("標準的な分割原子価基底．授業でよく使う．", "The standard split-valence basis set. Often used in the course.")),
    ("6-31g*", "6-31G*", Text("分割原子価 (double-ζ)", "Split-valence (double-ζ)"),
     Text("6-31G に水素以外の原子の d 分極関数を加えたもの．", "6-31G plus d polarization functions on all atoms except hydrogen.")),
    ("6-31g**", "6-31G**", Text("分割原子価 (double-ζ)", "Split-valence (double-ζ)"),
     Text("6-31G にすべての原子の分極関数を加えたもの．有機分子に向く．", "6-31G plus polarization functions on all atoms. Suitable for organic molecules.")),
    ("6-31+g", "6-31+G", Text("分散関数つき", "With diffuse functions"),
     Text("6-31G に分散関数を加えたもの．陰イオンや弱い相互作用に．", "6-31G plus diffuse functions. For anions and weak interactions.")),
    ("6-31+g*", "6-31+G*", Text("分散関数つき", "With diffuse functions"),
     Text("分散関数と分極関数（水素以外）を加えたもの．", "Adds diffuse functions and polarization functions (not on hydrogen).")),
    ("6-31+g**", "6-31+G**", Text("分散関数つき", "With diffuse functions"),
     Text("分散関数と分極関数（全原子）を加えたもの．", "Adds diffuse functions and polarization functions (on all atoms).")),
    ("6-311g", "6-311G", Text("triple-ζ", "Triple-ζ"),
     Text("原子価を 3 つに分けた基底．", "The valence shell is split into three parts.")),
    ("6-311g*", "6-311G*", Text("triple-ζ", "Triple-ζ"),
     Text("triple-ζ に分極関数（水素以外）を加えたもの．", "Triple-ζ plus polarization functions (not on hydrogen).")),
    ("6-311g**", "6-311G**", Text("triple-ζ", "Triple-ζ"),
     Text("triple-ζ に分極関数（全原子）を加えたもの．", "Triple-ζ plus polarization functions (on all atoms).")),
    ("6-311+g", "6-311+G", Text("triple-ζ", "Triple-ζ"),
     Text("triple-ζ に分散関数を加えたもの．", "Triple-ζ plus diffuse functions.")),
    ("6-311+g*", "6-311+G*", Text("triple-ζ", "Triple-ζ"),
     Text("triple-ζ に分散関数と分極関数（水素以外）を加えたもの．", "Triple-ζ plus diffuse functions and polarization functions (not on hydrogen).")),
    ("6-311+g**", "6-311+G**", Text("triple-ζ", "Triple-ζ"),
     Text("triple-ζ に分散関数と分極関数（全原子）を加えたもの．", "Triple-ζ plus diffuse functions and polarization functions (on all atoms).")),
    ("cc-pvdz", "cc-pVDZ", Text("相関無撞着 (Dunning)", "Correlation-consistent (Dunning)"),
     Text("相関無撞着 double-ζ．MP2 や CCSD と組み合わせる標準．", "Correlation-consistent double-ζ. The standard choice with MP2 and CCSD.")),
    ("cc-pvtz", "cc-pVTZ", Text("相関無撞着 (Dunning)", "Correlation-consistent (Dunning)"),
     Text("相関無撞着 triple-ζ．精度は高いが遅い．", "Correlation-consistent triple-ζ. Accurate but slow.")),
    ("cc-pvqz", "cc-pVQZ", Text("相関無撞着 (Dunning)", "Correlation-consistent (Dunning)"),
     Text("相関無撞着 quadruple-ζ．非常に重い．", "Correlation-consistent quadruple-ζ. Very expensive.")),
    ("aug-cc-pvdz", "aug-cc-pVDZ", Text("相関無撞着 (Dunning)", "Correlation-consistent (Dunning)"),
     Text("cc-pVDZ に分散関数を加えたもの．", "cc-pVDZ plus diffuse functions.")),
    ("aug-cc-pvtz", "aug-cc-pVTZ", Text("相関無撞着 (Dunning)", "Correlation-consistent (Dunning)"),
     Text("cc-pVTZ に分散関数を加えたもの．重い．", "cc-pVTZ plus diffuse functions. Expensive.")),
    ("aug-cc-pvqz", "aug-cc-pVQZ", Text("相関無撞着 (Dunning)", "Correlation-consistent (Dunning)"),
     Text("cc-pVQZ に分散関数を加えたもの．非常に重い．", "cc-pVQZ plus diffuse functions. Very expensive.")),
    ("def2-svp", "def2-SVP", "Karlsruhe (def2)",
     Text("double-ζ と分極関数．重い元素まで使える万能型．", "Double-ζ with polarization functions. An all-round basis set that also covers heavy elements.")),
    ("def2-tzvp", "def2-TZVP", "Karlsruhe (def2)",
     Text("triple-ζ と分極関数．", "Triple-ζ with polarization functions.")),
    ("def2-tzvpp", "def2-TZVPP", "Karlsruhe (def2)",
     Text("triple-ζ と二重の分極関数．", "Triple-ζ with two sets of polarization functions.")),
    ("def2-qzvp", "def2-QZVP", "Karlsruhe (def2)",
     Text("quadruple-ζ．基底関数の極限に近いが非常に重い．", "Quadruple-ζ. Close to the basis-set limit, but very expensive.")),
]
BASIS_IDS = [b[0] for b in BASIS_SETS]

# (id, label, note)
FUNCTIONALS = [
    ("lda,vwn", "LDA (SVWN)", Text("局所密度近似．歴史的な基準．", "Local density approximation. The historical starting point.")),
    ("pbe", "PBE", Text("GGA．汎用で安定．", "GGA. General-purpose and robust.")),
    ("pbe0", "PBE0", Text("混成 GGA（厳密交換 25%）．", "Hybrid GGA (25 % exact exchange).")),
    ("b3lyp", "B3LYP", Text("最も有名な混成汎関数．授業の標準．", "The best-known hybrid functional. The standard in the course.")),
    ("blyp", "BLYP", Text("GGA（Becke 88 交換 + LYP 相関）．", "GGA (Becke 88 exchange + LYP correlation).")),
    ("bp86", "BP86", Text("GGA（Becke 88 交換 + Perdew 86 相関）．", "GGA (Becke 88 exchange + Perdew 86 correlation).")),
    ("m06", "M06", Text("ミネソタ系の混成メタ GGA．", "Hybrid meta-GGA of the Minnesota family.")),
    ("m06-2x", "M06-2X", Text("混成メタ GGA．典型元素の熱化学に強い．", "Hybrid meta-GGA. Good for the thermochemistry of main-group elements.")),
    ("wb97x", "ωB97X", Text("長距離補正混成汎関数．", "Long-range corrected (range-separated) hybrid functional.")),
    ("wb97x-d", "ωB97X-D", Text("長距離補正混成汎関数と分散力補正．", "Long-range corrected (range-separated) hybrid functional with a dispersion correction.")),
]
XC_IDS = [f[0] for f in FUNCTIONALS]

# (id, label, group, note)
THEORIES = [
    ("hf", "HF", Text("平均場", "Mean field"),
     Text("ハートリー・フォック法．電子相関を含まない基本の方法．",
          "The Hartree-Fock method. The basic method, without electron correlation.")),
    ("dft", "DFT", Text("平均場", "Mean field"),
     Text("密度汎関数法．汎関数を選ぶ．電子相関を近似的に含み，速い．",
          "Density functional theory. You choose a functional. Includes electron correlation approximately, and is fast.")),
    ("mp2", "MP2", Text("電子相関", "Electron correlation"),
     Text("HF に 2 次の摂動で電子相関を加える．計算量は基底関数の数の約 5 乗．",
          "Adds electron correlation to HF by second-order perturbation theory. The cost grows as about the 5th power of the number of basis functions.")),
    ("ccsd", "CCSD", Text("電子相関", "Electron correlation"),
     Text("結合クラスター法（1 電子・2 電子励起）．反復計算で，計算量は約 6 乗．",
          "Coupled cluster with single and double excitations. Solved iteratively; the cost grows as about the 6th power.")),
    ("ccsd_t", "CCSD(T)", Text("電子相関", "Electron correlation"),
     Text("CCSD に 3 電子励起を摂動で加える．「化学の金標準」だが計算量は約 7 乗で重い．",
          "Adds triple excitations to CCSD by perturbation theory. The 'gold standard' of quantum chemistry, but expensive: the cost grows as about the 7th power.")),
]
THEORY_IDS = [t[0] for t in THEORIES]
CORRELATED = ("mp2", "ccsd", "ccsd_t")
THEORY_ALIASES = {"scf": "hf", "rhf": "hf", "uhf": "hf", "ks": "dft", "ccsd(t)": "ccsd_t", "ccsdt": "ccsd_t"}

# the English labels must fit the select of the left panel (about 205 px)
METHODS = [
    ("auto", Text("自動 (閉殻は制限，開殻は非制限)", "Automatic (closed: R, open: U)")),
    ("restricted", Text("制限 (RHF / RKS)", "Restricted (RHF / RKS)")),
    ("unrestricted", Text("非制限 (UHF / UKS)", "Unrestricted (UHF / UKS)")),
    ("rohf", Text("制限開殻 (ROHF / ROKS)", "Restr. open-shell (ROHF/ROKS)")),
]
METHOD_IDS = [m[0] for m in METHODS]

# Bundled examples, shown in the sample picker group by group.
EXAMPLE_GROUPS = [
    ("diatomic", Text("二原子分子", "Diatomic molecules")),
    ("triatomic", Text("三原子分子", "Triatomic molecules")),
    ("hydride", Text("水素化物", "Hydrides")),
    ("halide", Text("ハロゲン化物と超原子価分子", "Halides and hypervalent molecules")),
    ("oxide", Text("酸化物・オキソ酸・単体", "Oxides, oxoacids and elemental molecules")),
    ("hydrocarbon", Text("炭化水素", "Hydrocarbons")),
    ("aromatic", Text("芳香族と複素環", "Aromatics and heterocycles")),
    ("functional", Text("官能基をもつ有機分子", "Organic molecules with functional groups")),
    ("bio", Text("生体に関わる分子", "Biomolecules")),
    ("complex", Text("遷移金属錯体", "Transition-metal complexes")),
    ("dimer", Text("分子間相互作用 (二量体)", "Intermolecular interactions (dimers)")),
    ("reaction", Text("反応と遷移状態", "Reactions and transition states")),
    ("shape", Text("形を変えた構造 (相関図の相手)", "Distorted structures (for correlation diagrams)")),
    ("atom", Text("原子", "Atoms")),
]
EXAMPLE_GROUP_IDS = [g[0] for g in EXAMPLE_GROUPS]


def _ex(eid, label, group, name_en, formula=None, spin=None, featured=False, charge=0):
    """One bundled example. The file is data/examples/<id>.xyz. ``label`` is a ``Text``; ``name_en``
    (without the hints of the label) is the same in both languages. ``formula``
    overrides the displayed formula (Hill order is unusual for many inorganic
    molecules, e.g. H2O4S); ``spin`` overrides the suggested 2S (triplet O2,
    B2, S2); ``charge`` is the charge of an ion, set on the page when the sample is
    loaded (``suggested_charge`` of the structure); ``featured`` examples are also
    shown on the start screen."""
    return {"id": eid, "label": label, "group": group, "name_en": name_en, "file": eid + ".xyz",
            "formula": formula, "spin": spin, "featured": bool(featured), "charge": int(charge)}


# Sources: the 31 examples of 0.2.2 (hand-made, unchanged); the new
# diatomics use experimental equilibrium bond lengths; BeH2, XeF2, BH3 and
# B2H6 are hand-built; all others are PubChem 3D conformers (symmetrised) or
# idealised structures, with the provenance in line 2 of each file.
EXAMPLES = [
    # diatomic
    _ex("H2", Text("水素分子", "Hydrogen"), "diatomic", "Hydrogen", featured=True),
    _ex("N2", Text("窒素分子", "Nitrogen"), "diatomic", "Nitrogen", featured=True),
    _ex("O2", Text("酸素分子 (三重項: 2S = 2)", "Oxygen (triplet: 2S = 2)"), "diatomic", "Oxygen", spin=2, featured=True),
    _ex("F2", Text("フッ素分子", "Fluorine"), "diatomic", "Fluorine"),
    _ex("HF", Text("フッ化水素", "Hydrogen fluoride"), "diatomic", "Hydrogen fluoride", featured=True),
    _ex("CO", Text("一酸化炭素", "Carbon monoxide"), "diatomic", "Carbon monoxide", featured=True),
    _ex("OH", Text("ヒドロキシラジカル (2S = 1)", "Hydroxyl radical (2S = 1)"), "diatomic", "Hydroxyl radical"),
    _ex("Li2", Text("二リチウム", "Dilithium"), "diatomic", "Dilithium"),
    _ex("B2", Text("二ホウ素 (三重項: 2S = 2)", "Diboron (triplet: 2S = 2)"), "diatomic", "Diboron", spin=2),
    _ex("Cl2", Text("塩素分子", "Chlorine"), "diatomic", "Chlorine"),
    _ex("Br2", Text("臭素分子", "Bromine"), "diatomic", "Bromine"),
    _ex("I2", Text("ヨウ素分子", "Iodine"), "diatomic", "Iodine"),
    _ex("HCl", Text("塩化水素", "Hydrogen chloride"), "diatomic", "Hydrogen chloride"),
    _ex("HBr", Text("臭化水素", "Hydrogen bromide"), "diatomic", "Hydrogen bromide"),
    _ex("HI", Text("ヨウ化水素", "Hydrogen iodide"), "diatomic", "Hydrogen iodide"),
    _ex("LiH", Text("水素化リチウム", "Lithium hydride"), "diatomic", "Lithium hydride"),
    _ex("NO", Text("一酸化窒素 (2S = 1)", "Nitric oxide (2S = 1)"), "diatomic", "Nitric oxide"),
    _ex("S2", Text("二硫黄 (三重項: 2S = 2)", "Disulfur (triplet: 2S = 2)"), "diatomic", "Disulfur", spin=2),
    _ex("LiF", Text("フッ化リチウム", "Lithium fluoride"), "diatomic", "Lithium fluoride", formula="LiF"),
    _ex("NaCl", Text("塩化ナトリウム (気体の分子)", "Sodium chloride (gas-phase molecule)"), "diatomic", "Sodium chloride", formula="NaCl"),
    # triatomic
    _ex("CO2", Text("二酸化炭素", "Carbon dioxide"), "triatomic", "Carbon dioxide", featured=True),
    _ex("HCN", Text("シアン化水素", "Hydrogen cyanide"), "triatomic", "Hydrogen cyanide"),
    _ex("H2O", Text("水", "Water"), "triatomic", "Water", featured=True),
    _ex("H2S", Text("硫化水素", "Hydrogen sulfide"), "triatomic", "Hydrogen sulfide"),
    _ex("O3", Text("オゾン", "Ozone"), "triatomic", "Ozone"),
    _ex("SO2", Text("二酸化硫黄", "Sulfur dioxide"), "triatomic", "Sulfur dioxide", formula="SO2"),
    _ex("NO2", Text("二酸化窒素 (2S = 1)", "Nitrogen dioxide (2S = 1)"), "triatomic", "Nitrogen dioxide"),
    _ex("N2O", Text("一酸化二窒素 (亜酸化窒素)", "Nitrous oxide (dinitrogen monoxide)"), "triatomic", "Nitrous oxide"),
    _ex("CS2", Text("二硫化炭素", "Carbon disulfide"), "triatomic", "Carbon disulfide"),
    _ex("OCS", Text("硫化カルボニル", "Carbonyl sulfide"), "triatomic", "Carbonyl sulfide", formula="OCS"),
    _ex("H2Se", Text("セレン化水素", "Hydrogen selenide"), "triatomic", "Hydrogen selenide"),
    _ex("OF2", Text("二フッ化酸素", "Oxygen difluoride"), "triatomic", "Oxygen difluoride", formula="OF2"),
    _ex("BeH2", Text("水素化ベリリウム", "Beryllium hydride"), "triatomic", "Beryllium hydride"),
    _ex("XeF2", Text("二フッ化キセノン (基底は def2 系を選ぶ)", "Xenon difluoride (choose a def2 basis set)"), "triatomic", "Xenon difluoride", formula="XeF2"),
    # hydride
    _ex("NH3", Text("アンモニア", "Ammonia"), "hydride", "Ammonia", featured=True),
    _ex("CH4", Text("メタン", "Methane"), "hydride", "Methane", featured=True),
    _ex("PH3", Text("ホスフィン", "Phosphine"), "hydride", "Phosphine"),
    _ex("AsH3", Text("アルシン", "Arsine"), "hydride", "Arsine"),
    _ex("SiH4", Text("シラン", "Silane"), "hydride", "Silane"),
    _ex("GeH4", Text("ゲルマン", "Germane"), "hydride", "Germane"),
    _ex("H2O2", Text("過酸化水素", "Hydrogen peroxide"), "hydride", "Hydrogen peroxide"),
    _ex("N2H4", Text("ヒドラジン", "Hydrazine"), "hydride", "Hydrazine", formula="N2H4"),
    _ex("BH3", Text("ボラン", "Borane"), "hydride", "Borane"),
    _ex("B2H6", Text("ジボラン", "Diborane"), "hydride", "Diborane"),
    # halide
    _ex("BF3", Text("三フッ化ホウ素", "Boron trifluoride"), "halide", "Boron trifluoride"),
    _ex("SF6", Text("六フッ化硫黄", "Sulfur hexafluoride"), "halide", "Sulfur hexafluoride"),
    _ex("BCl3", Text("三塩化ホウ素", "Boron trichloride"), "halide", "Boron trichloride"),
    _ex("NF3", Text("三フッ化窒素", "Nitrogen trifluoride"), "halide", "Nitrogen trifluoride", formula="NF3"),
    _ex("PCl3", Text("三塩化リン", "Phosphorus trichloride"), "halide", "Phosphorus trichloride", formula="PCl3"),
    _ex("CF4", Text("四フッ化炭素", "Carbon tetrafluoride"), "halide", "Carbon tetrafluoride"),
    _ex("CCl4", Text("四塩化炭素", "Carbon tetrachloride"), "halide", "Carbon tetrachloride"),
    _ex("SiCl4", Text("四塩化ケイ素", "Silicon tetrachloride"), "halide", "Silicon tetrachloride", formula="SiCl4"),
    _ex("TiCl4", Text("四塩化チタン", "Titanium tetrachloride"), "halide", "Titanium tetrachloride", formula="TiCl4"),
    _ex("SF4", Text("四フッ化硫黄", "Sulfur tetrafluoride"), "halide", "Sulfur tetrafluoride", formula="SF4"),
    _ex("ClF3", Text("三フッ化塩素", "Chlorine trifluoride"), "halide", "Chlorine trifluoride"),
    _ex("BrF5", Text("五フッ化臭素", "Bromine pentafluoride"), "halide", "Bromine pentafluoride"),
    _ex("PF5", Text("五フッ化リン", "Phosphorus pentafluoride"), "halide", "Phosphorus pentafluoride", formula="PF5"),
    _ex("PCl5", Text("五塩化リン", "Phosphorus pentachloride"), "halide", "Phosphorus pentachloride", formula="PCl5"),
    _ex("XeF4", Text("四フッ化キセノン (基底は def2 系を選ぶ)", "Xenon tetrafluoride (choose a def2 basis set)"), "halide", "Xenon tetrafluoride", formula="XeF4"),
    _ex("MoF6", Text("六フッ化モリブデン", "Molybdenum hexafluoride"), "halide", "Molybdenum hexafluoride", formula="MoF6"),
    # oxide
    _ex("SO3", Text("三酸化硫黄", "Sulfur trioxide"), "oxide", "Sulfur trioxide", formula="SO3"),
    _ex("N2O4", Text("四酸化二窒素", "Dinitrogen tetroxide"), "oxide", "Dinitrogen tetroxide"),
    _ex("HNO3", Text("硝酸", "Nitric acid"), "oxide", "Nitric acid"),
    _ex("H2SO4", Text("硫酸", "Sulfuric acid"), "oxide", "Sulfuric acid", formula="H2SO4"),
    _ex("H3PO4", Text("リン酸", "Phosphoric acid"), "oxide", "Phosphoric acid", formula="H3PO4"),
    _ex("P4", Text("白リン", "White phosphorus"), "oxide", "White phosphorus"),
    _ex("S8", Text("八硫黄 (王冠形の環)", "Octasulfur (crown-shaped ring)"), "oxide", "Octasulfur"),
    # hydrocarbon
    _ex("C2H2", Text("アセチレン", "Acetylene"), "hydrocarbon", "Acetylene"),
    _ex("C2H4", Text("エチレン", "Ethylene"), "hydrocarbon", "Ethylene", featured=True),
    _ex("C2H6", Text("エタン", "Ethane"), "hydrocarbon", "Ethane"),
    _ex("C3H8", Text("プロパン", "Propane"), "hydrocarbon", "Propane"),
    _ex("butane", Text("ブタン", "Butane"), "hydrocarbon", "Butane"),
    _ex("neopentane", Text("ネオペンタン", "Neopentane"), "hydrocarbon", "Neopentane"),
    _ex("cyclopropane", Text("シクロプロパン", "Cyclopropane"), "hydrocarbon", "Cyclopropane"),
    _ex("cyclohexane", Text("シクロヘキサン (いす形)", "Cyclohexane (chair form)"), "hydrocarbon", "Cyclohexane"),
    _ex("propene", Text("プロペン (プロピレン)", "Propene (propylene)"), "hydrocarbon", "Propene"),
    _ex("butadiene", Text("1,3-ブタジエン", "1,3-Butadiene"), "hydrocarbon", "1,3-Butadiene"),
    _ex("hexatriene", Text("1,3,5-ヘキサトリエン", "1,3,5-Hexatriene"), "hydrocarbon", "1,3,5-Hexatriene"),
    _ex("cyclobutadiene", Text("シクロブタジエン", "Cyclobutadiene"), "hydrocarbon", "Cyclobutadiene"),
    _ex("cyclopentadiene", Text("シクロペンタジエン", "Cyclopentadiene"), "hydrocarbon", "Cyclopentadiene"),
    _ex("cyclooctatetraene", Text("シクロオクタテトラエン", "Cyclooctatetraene"), "hydrocarbon", "Cyclooctatetraene"),
    _ex("propyne", Text("プロピン", "Propyne"), "hydrocarbon", "Propyne"),
    _ex("cubane", Text("キュバン", "Cubane"), "hydrocarbon", "Cubane"),
    _ex("adamantane", Text("アダマンタン", "Adamantane"), "hydrocarbon", "Adamantane"),
    _ex("CH3", Text("メチルラジカル (2S = 1)", "Methyl radical (2S = 1)"), "hydrocarbon", "Methyl radical"),
    # aromatic
    _ex("C6H6", Text("ベンゼン", "Benzene"), "aromatic", "Benzene", featured=True),
    _ex("toluene", Text("トルエン", "Toluene"), "aromatic", "Toluene"),
    _ex("naphthalene", Text("ナフタレン", "Naphthalene"), "aromatic", "Naphthalene"),
    _ex("anthracene", Text("アントラセン", "Anthracene"), "aromatic", "Anthracene"),
    _ex("azulene", Text("アズレン", "Azulene"), "aromatic", "Azulene"),
    _ex("pyridine", Text("ピリジン", "Pyridine"), "aromatic", "Pyridine"),
    _ex("pyrrole", Text("ピロール", "Pyrrole"), "aromatic", "Pyrrole"),
    _ex("furan", Text("フラン", "Furan"), "aromatic", "Furan"),
    _ex("thiophene", Text("チオフェン", "Thiophene"), "aromatic", "Thiophene"),
    _ex("imidazole", Text("イミダゾール", "Imidazole"), "aromatic", "Imidazole"),
    _ex("phenol", Text("フェノール", "Phenol"), "aromatic", "Phenol"),
    _ex("aniline", Text("アニリン", "Aniline"), "aromatic", "Aniline"),
    _ex("nitrobenzene", Text("ニトロベンゼン", "Nitrobenzene"), "aromatic", "Nitrobenzene"),
    _ex("benzoquinone", Text("p-ベンゾキノン", "1,4-Benzoquinone"), "aromatic", "1,4-Benzoquinone"),
    # functional
    _ex("H2CO", Text("ホルムアルデヒド", "Formaldehyde"), "functional", "Formaldehyde", featured=True),
    _ex("methanol", Text("メタノール", "Methanol"), "functional", "Methanol"),
    _ex("ethanol", Text("エタノール", "Ethanol"), "functional", "Ethanol"),
    _ex("dimethyl_ether", Text("ジメチルエーテル", "Dimethyl ether"), "functional", "Dimethyl ether"),
    _ex("ethylene_oxide", Text("エチレンオキシド", "Ethylene oxide"), "functional", "Ethylene oxide"),
    _ex("acetaldehyde", Text("アセトアルデヒド", "Acetaldehyde"), "functional", "Acetaldehyde"),
    _ex("acetone", Text("アセトン", "Acetone"), "functional", "Acetone"),
    _ex("acrolein", Text("アクロレイン", "Acrolein"), "functional", "Acrolein"),
    _ex("formic_acid", Text("ギ酸", "Formic acid"), "functional", "Formic acid"),
    _ex("acetic_acid", Text("酢酸", "Acetic acid"), "functional", "Acetic acid"),
    _ex("methylamine", Text("メチルアミン", "Methylamine"), "functional", "Methylamine"),
    _ex("formamide", Text("ホルムアミド", "Formamide"), "functional", "Formamide"),
    _ex("urea", Text("尿素", "Urea"), "functional", "Urea"),
    _ex("acetonitrile", Text("アセトニトリル", "Acetonitrile"), "functional", "Acetonitrile"),
    _ex("nitromethane", Text("ニトロメタン", "Nitromethane"), "functional", "Nitromethane"),
    _ex("CH3F", Text("フルオロメタン", "Fluoromethane"), "functional", "Fluoromethane"),
    _ex("CH3Cl", Text("クロロメタン", "Chloromethane"), "functional", "Chloromethane"),
    _ex("CHCl3", Text("クロロホルム", "Chloroform"), "functional", "Chloroform"),
    _ex("DMSO", Text("ジメチルスルホキシド (DMSO)", "Dimethyl sulfoxide (DMSO)"), "functional", "Dimethyl sulfoxide"),
    # bio
    _ex("glycine", Text("グリシン", "Glycine"), "bio", "Glycine"),
    _ex("alanine", Text("L-アラニン", "L-Alanine"), "bio", "L-Alanine"),
    _ex("adenine", Text("アデニン", "Adenine"), "bio", "Adenine"),
    _ex("thymine", Text("チミン", "Thymine"), "bio", "Thymine"),
    _ex("guanine", Text("グアニン", "Guanine"), "bio", "Guanine"),
    _ex("cytosine", Text("シトシン", "Cytosine"), "bio", "Cytosine"),
    _ex("glucose", Text("β-D-グルコース", "β-D-Glucose"), "bio", "beta-D-Glucopyranose"),
    _ex("caffeine", Text("カフェイン", "Caffeine"), "bio", "Caffeine"),
    # 0.3.0: transition-metal complexes (stage SL; idealised, not optimised; B3LYP/def2-SVP recommended)
    _ex("TiF6_2minus", Text("ヘキサフルオロチタン酸イオン (電荷 −2)", "Hexafluorotitanate(IV) ion (charge −2)"), "complex", "Hexafluorotitanate(IV) ion",
        formula="TiF6", charge=-2),
    _ex("CrCO6", Text("クロムヘキサカルボニル", "Chromium hexacarbonyl"), "complex", "Chromium hexacarbonyl", formula="Cr(CO)6"),
    _ex("NiCO4", Text("テトラカルボニルニッケル", "Tetracarbonylnickel"), "complex", "Tetracarbonylnickel", formula="Ni(CO)4"),
    _ex("PtCl4_2minus", Text("テトラクロリド白金酸イオン (電荷 −2，def2 基底で)", "Tetrachloroplatinate(II) ion (charge −2, use a def2 basis set)"), "complex", "Tetrachloroplatinate(II) ion",
        formula="PtCl4", charge=-2),
    _ex("NiCN4_2minus", Text("テトラシアニドニッケル酸イオン (電荷 −2)", "Tetracyanonickelate(II) ion (charge −2)"), "complex", "Tetracyanonickelate(II) ion",
        formula="Ni(CN)4", charge=-2),
    _ex("CoNH36_3plus", Text("ヘキサアンミンコバルトイオン (電荷 +3)", "Hexaamminecobalt(III) ion (charge +3)"), "complex", "Hexaamminecobalt(III) ion",
        formula="Co(NH3)6", charge=3),
    _ex("FeH2O6_2plus", Text("ヘキサアクア鉄イオン (電荷 +2，2S = 4)", "Hexaaquairon(II) ion (charge +2, 2S = 4)"), "complex", "Hexaaquairon(II) ion",
        formula="Fe(H2O)6", charge=2, spin=4),
    # 0.3.0: weakly bound dimers (stage SBd; hand-built, not optimised: the minimum is found with ⑤ 走査)
    _ex("Ar2", Text("アルゴン二量体 (極小は ⑤ 走査で)", "Argon dimer (find the minimum with ⑤ Scan)"), "dimer", "Argon dimer"),
    _ex("CH4_dimer", Text("メタン二量体", "Methane dimer"), "dimer", "Methane dimer", formula="(CH4)2"),
    _ex("H2O_dimer", Text("水二量体 (水素結合)", "Water dimer (hydrogen bond)"), "dimer", "Water dimer", formula="(H2O)2"),
    _ex("C6H6_dimer_T", Text("ベンゼン二量体 (T 字形)", "Benzene dimer (T-shaped)"), "dimer", "Benzene dimer, T-shaped", formula="(C6H6)2"),
    # 0.3.0: transition-state guesses and scan examples (stage SC)
    _ex("HCN_HNC_TS", Text("HCN ⇄ HNC の遷移状態の初期構造", "HCN ⇄ HNC (initial structure for the transition state)"), "reaction", "HCN-HNC transition state guess"),
    _ex("NH3_planar", Text("平面アンモニア (反転の遷移状態)", "Planar ammonia (transition state of the inversion)"), "reaction", "Ammonia, planar"),
    _ex("C2H6_eclipsed", Text("重なり形エタン (回転の遷移状態)", "Eclipsed ethane (transition state of the rotation)"), "reaction", "Ethane, eclipsed"),
    _ex("SN2_ClCH3Cl_TS", Text("SN2 反応 Cl⁻ + CH3Cl の遷移状態の初期構造 (電荷 −1)", "SN2 reaction (Cl⁻ + CH3Cl, initial structure for the transition state, charge −1)"), "reaction",
        "SN2 transition state guess Cl-CH3-Cl", formula="ClCH3Cl", charge=-1),
    # 0.3.0: second structures for correlation diagrams (stages SE, SD)
    _ex("CH4_planar", Text("平面正方形のメタン", "Square planar methane"), "shape", "Methane, square planar"),
    _ex("H2O_linear", Text("直線形の水", "Linear water"), "shape", "Water, linear"),
    _ex("SF6_elongated", Text("軸方向に伸ばした六フッ化硫黄", "Elongated sulfur hexafluoride (along one axis)"), "shape", "Sulfur hexafluoride, elongated"),
    _ex("C2H4_twisted", Text("90° ねじれたエチレン", "Ethylene twisted by 90°"), "shape", "Ethylene, twisted by 90 degrees"),
    # atom
    _ex("H", Text("水素原子 (2S = 1)", "Hydrogen atom (2S = 1)"), "atom", "Hydrogen atom"),
    _ex("He", Text("ヘリウム原子", "Helium atom"), "atom", "Helium atom"),
    _ex("Li", Text("リチウム原子 (2S = 1)", "Lithium atom (2S = 1)"), "atom", "Lithium atom"),
    _ex("Be", Text("ベリリウム原子", "Beryllium atom"), "atom", "Beryllium atom"),
    _ex("C", Text("炭素原子 (2S = 2)", "Carbon atom (2S = 2)"), "atom", "Carbon atom"),
    _ex("N", Text("窒素原子 (2S = 3)", "Nitrogen atom (2S = 3)"), "atom", "Nitrogen atom"),
    _ex("O", Text("酸素原子 (2S = 2)", "Oxygen atom (2S = 2)"), "atom", "Oxygen atom"),
    _ex("F", Text("フッ素原子 (2S = 1)", "Fluorine atom (2S = 1)"), "atom", "Fluorine atom"),
    _ex("Ne", Text("ネオン原子", "Neon atom"), "atom", "Neon atom"),
    _ex("Na", Text("ナトリウム原子 (2S = 1)", "Sodium atom (2S = 1)"), "atom", "Sodium atom"),
    _ex("Cl", Text("塩素原子 (2S = 1)", "Chlorine atom (2S = 1)"), "atom", "Chlorine atom"),
    _ex("Ti", Text("チタン原子 (2S = 2)", "Titanium atom (2S = 2)"), "atom", "Titanium atom"),
]
_EXAMPLE_BY_ID = {e["id"]: e for e in EXAMPLES}

EXAMPLES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "examples")


def example_info(example_id: str):
    """The table entry of an example (dict) or None."""
    return _EXAMPLE_BY_ID.get(example_id)


def example_path(example_id: str):
    e = _EXAMPLE_BY_ID.get(example_id)
    return os.path.join(EXAMPLES_DIR, e["file"]) if e else None


def example_formula(example_id: str, symbols) -> str:
    """Displayed formula of an example: the explicit one, else display_formula."""
    e = _EXAMPLE_BY_ID.get(example_id)
    return (e and e["formula"]) or xyzio.display_formula(symbols)


def example_charge(example_id: str) -> int:
    """Charge of an example (0 except for the ions)."""
    e = _EXAMPLE_BY_ID.get(example_id)
    return int(e["charge"]) if e else 0


def example_spin(example_id: str, symbols) -> int:
    """Suggested 2S of an example: the explicit one, else suggested_spin (with its charge)."""
    e = _EXAMPLE_BY_ID.get(example_id)
    if e and e["spin"] is not None:
        return int(e["spin"])
    return xyzio.suggested_spin(symbols, example_charge(example_id))


def example_list():
    out = []
    for e in EXAMPLES:
        path = os.path.join(EXAMPLES_DIR, e["file"])
        if not os.path.exists(path):
            continue
        symbols, _, _ = xyzio.read_file(path)
        f = example_formula(e["id"], symbols)
        out.append({"id": e["id"], "label": str(e["label"]), "group": e["group"], "name_en": e["name_en"],
                    "featured": e["featured"], "formula": f, "formula_html": xyzio.formula_html(f),
                    "natoms": len(symbols), "charge": e["charge"]})
    return out


def example_groups():
    return [{"id": i, "label": str(l)} for i, l in EXAMPLE_GROUPS]


_XC_OK: dict = {}


def xc_available(xc: str) -> bool:
    """True when this PySCF can run the functional (ωB97X-D needs a dispersion
    library that the PySCF 2.15 wheel does not have)."""
    xc = xc.lower()
    if xc not in _XC_OK:
        try:
            from pyscf.dft import libxc
            from pyscf.scf import dispersion
            dispersion.parse_dft(xc)
            libxc.parse_xc(xc)
            _XC_OK[xc] = True
        except Exception:
            _XC_OK[xc] = False
    return _XC_OK[xc]


def meta_lists():
    funcs = []
    for i, l, n in FUNCTIONALS:
        ok = xc_available(i)
        funcs.append({"id": i, "label": l, "available": ok,
                      "note": str(n) if ok else str(n) + tr("（このバージョンの PySCF では使えません．）",
                                                               " (Not available in this version of PySCF.)")})
    return {
        "basis_sets": [{"id": i, "label": l, "group": str(g), "note": str(n)} for i, l, g, n in BASIS_SETS],
        "functionals": funcs,
        "methods": [{"id": i, "label": str(l)} for i, l in METHODS],
        "theories": [{"id": i, "label": l, "group": str(g), "note": str(n)} for i, l, g, n in THEORIES],
    }


class SettingsError(ValueError):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


# ------------------------------------------------------------ setting registry
#
# A calculation setting = key, default, normalize(value, settings) -> value
# (raise SettingsError to refuse), and the structure kinds it belongs to.
# normalize_settings fills the defaults, drops unknown keys and calls the
# normalizers in registration order (``settings`` is the dict being built:
# earlier keys are already normalised).

class Setting:
    __slots__ = ("key", "default", "normalize", "structure_kinds")

    def __init__(self, key, default, normalize=None, structure_kinds=("molecule",)):
        self.key = key
        self.default = default
        self.normalize = normalize
        self.structure_kinds = tuple(structure_kinds)


SETTINGS: list = []


def register_setting(key: str, default, normalize=None, structure_kinds=("molecule",)) -> Setting:
    """Add a calculation setting (a key registered again replaces the old entry in place)."""
    f = Setting(key, default, normalize, structure_kinds)
    for i, old in enumerate(SETTINGS):
        if old.key == key:
            SETTINGS[i] = f
            break
    else:
        SETTINGS.append(f)
    if "molecule" in f.structure_kinds:
        DEFAULT_SETTINGS[key] = default
    else:
        DEFAULT_SETTINGS.pop(key, None)
    return f


def unregister_setting(key: str) -> None:
    """Remove a setting (used by tests)."""
    SETTINGS[:] = [f for f in SETTINGS if f.key != key]
    DEFAULT_SETTINGS.pop(key, None)


def setting_keys(structure_kind: str = "molecule") -> list:
    return [f.key for f in SETTINGS if structure_kind in f.structure_kinds]


def structure_kinds() -> list:
    out = []
    for f in SETTINGS:
        for k in f.structure_kinds:
            if k not in out:
                out.append(k)
    return out


def default_settings(structure_kind: str = "molecule") -> dict:
    return {f.key: f.default for f in SETTINGS if structure_kind in f.structure_kinds}


def _norm_theory(v, s):
    v = str(v).lower()
    v = THEORY_ALIASES.get(v, v)
    if v not in THEORY_IDS:
        raise SettingsError("bad_settings", tr(f"理論「{v}」は使えません．{', '.join(THEORY_IDS)} から選んでください．",
                                               f"The theory '{v}' is not available. Choose one of {', '.join(THEORY_IDS)}."))
    return v


def _norm_id(v, s):
    return str(v).strip().lower()


def _norm_int(v, s):
    try:
        return int(v)
    except (TypeError, ValueError, OverflowError):       # JSON 1e400 is infinity
        raise SettingsError("bad_settings", tr("電荷とスピンは整数で指定してください．", "The charge and the spin must be integers."))


def _norm_spin(v, s):
    v = _norm_int(v, s)
    if v < 0:
        raise SettingsError("bad_spin", tr("スピン 2S は 0 以上の整数です．", "Spin 2S must be an integer of 0 or more."))
    return v


def _norm_method(v, s):
    v = str(v).strip().lower()
    if v not in METHOD_IDS:
        raise SettingsError("bad_settings", tr(f"計算方法「{v}」は使えません．", f"The method '{v}' is not available."))
    return v


register_setting("theory", "hf", _norm_theory)
register_setting("xc", "b3lyp", _norm_id)
register_setting("basis", "sto-3g", _norm_id)
register_setting("charge", 0, _norm_int)
register_setting("spin", 0, _norm_spin)
register_setting("method", "auto", _norm_method)


def normalize_settings(settings: dict | None, structure_kind: str = "molecule") -> dict:
    """Fill defaults, lower-case the ids and check the types. Raises SettingsError.

    Only the keys registered for ``structure_kind`` are kept.
    """
    if settings is not None and not isinstance(settings, dict):
        raise SettingsError("bad_settings", tr("計算設定（settings）は JSON のオブジェクトで指定してください．",
                                               "The calculation settings (settings) must be a JSON object."))
    fields = [f for f in SETTINGS if structure_kind in f.structure_kinds]
    s = {f.key: f.default for f in fields}
    for k, v in (settings or {}).items():
        if k in s and v is not None:
            s[k] = v
    for f in fields:
        if f.normalize is not None:
            s[f.key] = f.normalize(s[f.key], s)
    return s


def method_label(settings: dict) -> str:
    """'RHF', 'UKS', 'ROHF', … from the settings (method 'auto' resolved)."""
    kind = resolve_method(settings)
    if settings["theory"] != "dft":   # hf and the correlation methods (HF reference)
        return {"restricted": "RHF", "unrestricted": "UHF", "rohf": "ROHF"}[kind]
    return {"restricted": "RKS", "unrestricted": "UKS", "rohf": "ROKS"}[kind]


def is_correlated(settings: dict) -> bool:
    return settings["theory"] in CORRELATED


def theory_label(settings: dict) -> str:
    """'HF', the functional label ('B3LYP'), 'MP2', 'CCSD' or 'CCSD(T)'."""
    t = settings["theory"]
    if t == "dft":
        for i, l, _ in FUNCTIONALS:
            if i == settings["xc"]:
                return l
        return settings["xc"].upper()
    for i, l, _, _ in THEORIES:
        if i == t:
            return l
    return t.upper()


def basis_label(basis: str) -> str:
    for i, l, _, _ in BASIS_SETS:
        if i == basis:
            return l
    return basis


def resolve_method(settings: dict) -> str:
    m = settings["method"]
    if m == "auto":
        return "restricted" if settings["spin"] == 0 else "unrestricted"
    if m == "restricted" and settings["spin"] != 0:
        return "rohf"
    return m


def check_electrons(symbols, settings: dict):
    """Parity of electrons and spin. Raises SettingsError(bad_spin/bad_charge)."""
    nel = xyzio.n_electrons(symbols, settings["charge"])
    spin = settings["spin"]
    if nel <= 0:
        raise SettingsError("bad_charge", tr(f"電荷 {settings['charge']} では電子が {nel} 個になります．電荷を小さくしてください．",
                                             f"With charge {settings['charge']} the number of electrons is {nel}. Use a smaller charge."))
    if (nel - spin) % 2:
        if nel % 2:
            fix = tr("電子数が奇数なので，スピン 2S を 1（または 3, 5, …）にしてください．",
                     "The number of electrons is odd, so set spin 2S to 1 (or 3, 5, …).")
        else:
            fix = tr("電子数が偶数なので，スピン 2S を 0（または 2, 4, …）にしてください．",
                     "The number of electrons is even, so set spin 2S to 0 (or 2, 4, …).")
        raise SettingsError("bad_spin", tr(f"電子が {nel} 個あり，スピン 2S = {spin} とは偶奇が合いません．{fix}",
                                           f"Spin 2S = {spin} is not possible with {nel} {plural(nel, 'electron', 'electrons')}: "
                                           f"both must be even or both odd. {fix}"))
    if spin > nel:
        raise SettingsError("bad_spin", tr(f"スピン 2S = {spin} は電子数 {nel} より大きくできません．",
                                           f"Spin 2S = {spin} cannot be larger than the number of electrons ({nel})."))
    return nel


# ---------------------------------------------------------------- cost model
#
# Calibration (Mac Studio M3 Ultra, PySCF 2.15.0 wheel, one thread; measured
# with this code, 2026-12-06, plus the two benzene numbers given by the
# course):
#   benzene  RHF/6-31G     nao  66, 12 atoms: SCF 0.5-0.9 s, Hessian 28-29 s
#   benzene  B3LYP/6-31G*  nao  96, 12 atoms: SCF 1.9 s,     Hessian 81 s
#   glucose  RHF/STO-3G    nao  72, 24 atoms: SCF 1.7 s,     Hessian 93 s
#   glucose  RHF/6-31G*    nao 192, 24 atoms: SCF 11 s
#   methane  B3LYP/6-31G*  nao  22,  5 atoms: SCF 0.2 s,     Hessian 1.1 s
# With integral screening the SCF grows roughly like nao^3 here; the
# Hessian needs 3N coupled-perturbed solutions, i.e. natoms * nao^3. The
# constants below are at the upper end of these points. Students' laptops are
# slower than the calibration machine (single-thread speed 1.5-3x lower), so
# the estimate is multiplied by SAFETY before it is classified.
SAFETY = 3.0
_C_SCF = 3.0e-6       # s per nao^3 (HF)
_C_HESS = 1.0e-5      # s per nao^3 per atom
_DFT_FACTOR = 1.5     # SCF with a hybrid functional vs HF at the same nao (grid work)


def _class(seconds: float) -> str:
    if seconds < 15:
        return "light"
    if seconds < 180:
        return "medium"
    return "heavy"


def _human(seconds: float) -> str:
    if seconds < 10:
        return tr("数秒", "a few seconds")
    if seconds < 60:
        return tr("数十秒", "tens of seconds")
    if seconds < 300:
        return tr("数分", "a few minutes")
    if seconds < 1800:
        return tr("十数分から数十分", "about 10 to 30 min")
    return tr("1 時間以上", "1 h or more")


# Correlation step (same machine, all electrons correlated, o = occupied and
# v = virtual orbitals per spin; measured with this code, 2026-12-07):
#   H2O / CH4 in 6-31G*, cc-pVDZ (nao 18-34): MP2 < 0.01 s, CCSD(T) < 0.1 s
#   H2O    cc-pVTZ  nao  58, o  5: MP2 0.01 s, CCSD 0.28 s, CCSD(T) 0.44 s
#   C6H6   6-31G    nao  66, o 21: MP2 0.07 s, CCSD 1.2 s,  CCSD(T) 3.8 s
#   C6H6   6-31G*   nao  96, o 21: MP2 0.21 s, CCSD 3.6 s
#   glucose 6-31G*  nao 192, o 48: MP2 2.4 s
#   glucose STO-3G  nao  72, o 48: CCSD 3.1 s
# MP2 is dominated by the integral transformation (o·nao^4); one CCSD
# iteration costs o^2 v^4 + o^3 v^3 (about 15 iterations are in the
# constants); (T) costs o^3 v^4. UHF references are not calibrated: a factor
# 2 (MP2) and 3 (CCSD, (T)) for the three spin blocks.
_C_MP2 = 6.0e-11      # s per o·nao^4
_C_CC4 = 2.5e-10      # s per o^2 v^4 (whole CCSD)
_C_CC3 = 1.3e-9       # s per o^3 v^3 (whole CCSD)
_C_T = 8.0e-11        # s per o^3 v^4


def correlation_seconds(nao: int, nelec: int, theory: str, unrestricted: bool) -> float:
    """Estimated seconds of the correlation step alone (calibration machine, no safety factor)."""
    if theory not in CORRELATED:
        return 0.0
    o = max(1.0, nelec / 2.0)
    v = max(1.0, nao - o)
    if theory == "mp2":
        return (0.05 + _C_MP2 * o * nao ** 4) * (2.0 if unrestricted else 1.0)
    t = 0.1 + _C_CC4 * o ** 2 * v ** 4 + _C_CC3 * o ** 3 * v ** 3
    if theory == "ccsd_t":
        t += 0.05 + _C_T * o ** 3 * v ** 4
    return t * (3.0 if unrestricted else 1.0)


def estimate_times(nao: int, natoms: int, theory: str, unrestricted: bool, nelec: int | None = None,
                   n_scan: int = 21):
    f = (_DFT_FACTOR if theory == "dft" else 1.0) * (1.6 if unrestricted else 1.0)
    t_scf = 0.1 + _C_SCF * nao ** 3 * f
    t_corr = correlation_seconds(nao, nelec if nelec is not None else nao, theory, unrestricted)
    t_hess = 0.5 + _C_HESS * nao ** 3 * max(natoms, 1) * (1.6 if unrestricted else 1.0) + t_scf
    n_steps = 6 + 1.5 * natoms
    t_opt = n_steps * 3.0 * t_scf + t_corr  # SCF + gradient per step (reference surface), final correlation
    t_scan = n_scan * (t_scf + t_corr)
    return {"scf": (t_scf + t_corr) * SAFETY, "optimize": t_opt * SAFETY, "vibration": t_hess * SAFETY,
            "scan": t_scan * SAFETY}


# Registered estimates (features): key -> fn(ctx) -> seconds or None.
ESTIMATES: dict = {}


def register_estimate(key: str, fn) -> None:
    """Add an entry to the cost summary of ``/api/estimate`` (``cost[key]``, ``seconds[key]``).

    ``fn(ctx)`` returns the seconds on the calibration machine *without* the
    safety factor (cost_summary multiplies by SAFETY and classifies with the
    same thresholds as the core keys), or None for "no estimate" (key left out).
    ``ctx`` = ``{"nao", "natoms", "nelec", "settings", "n_scan", "unrestricted",
    "request" (the JSON body of /api/estimate, read your own numbers there),
    "times" (core keys scf/optimize/vibration/scan, safety included, as reported),
    "raw_times" (the same without the safety factor)}``.
    """
    ESTIMATES[str(key)] = fn


def unregister_estimate(key: str) -> None:
    ESTIMATES.pop(key, None)


def cost_summary(nao: int, natoms: int, settings: dict, nelec: int | None = None, n_scan: int = 21,
                 request: dict | None = None):
    unrestricted = resolve_method(settings) == "unrestricted"
    t = estimate_times(nao, natoms, settings["theory"], unrestricted, nelec, n_scan)
    core = dict(t)
    for key, fn in list(ESTIMATES.items()):
        ctx = {"nao": nao, "natoms": natoms, "nelec": nelec, "settings": settings, "n_scan": n_scan,
               "unrestricted": unrestricted, "request": dict(request or {}), "times": dict(core),
               "raw_times": {k: v / SAFETY for k, v in core.items()}}
        sec = fn(ctx)
        if sec is not None:
            t[key] = float(sec) * SAFETY
    cost = {k: _class(v) for k, v in t.items()}
    # one short sentence: size + the heaviest relevant step, qualitatively
    # (the UI shows the seconds itself)
    if natoms == 1:
        step, sec = tr("エネルギー準位の計算", "The energy level calculation"), t["scf"]
    elif settings["theory"] in CORRELATED:
        step, sec = tr("構造緩和", "The geometry optimization"), t["optimize"]
    else:
        step, sec = tr("振動解析", "The vibrational analysis"), t["vibration"]
    word = {"light": tr("すぐに終わります", "should be quick"), "medium": tr("少し時間がかかります", "will take a little time"),
            "heavy": tr("かなり時間がかかります", "will take a long time")}[_class(sec)]
    hint = tr(f"基底関数 {nao} 個．{step}は{word}．", f"{nao} basis {plural(nao, 'function', 'functions')}. {step} {word}.")
    return cost, hint, t
