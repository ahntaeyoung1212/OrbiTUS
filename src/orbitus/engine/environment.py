"""Implicit solvent: IEF-PCM through PySCF's PCM module (stage SB, part 2).

The molecule sits in a cavity (scaled van der Waals spheres, PySCF default) inside
a dielectric continuum with the relative permittivity ε of the solvent. Only the
electrostatic interaction is included (no cavitation / dispersion terms: SMD
needs the compiled ``libsolvent`` that the PyPI wheel does not ship).

Dielectric constants and refractive indices are NOT typed here: they are read
from PySCF's solvent database (``pyscf.solvent._solvent_data.solvent_db``, the
Minnesota Solvent Descriptor Database; column 0 = refractive index n at 293 K,
column 5 = ε; water ε = 78.3553). The optical dielectric constant used for the
non-equilibrium solvation of vertical excitations is ε_opt = n² (what PySCF's
``PCM.solvent`` sets).
"""

from __future__ import annotations

from ..i18n import Text, localize, tr

HARTREE_TO_EV = 27.211386245988
HARTREE_TO_KJMOL = 2625.4996394799

MODEL = "IEF-PCM"

# (key, label, name in PySCF's solvent database, short label for the method line)
SOLVENTS = [
    ("water", Text("水", "Water"), "water", Text("水中", "in water")),
    ("methanol", Text("メタノール", "Methanol"), "methanol", Text("メタノール中", "in methanol")),
    ("ethanol", Text("エタノール", "Ethanol"), "ethanol", Text("エタノール中", "in ethanol")),
    ("acetonitrile", Text("アセトニトリル", "Acetonitrile"), "acetonitrile", Text("アセトニトリル中", "in acetonitrile")),
    ("dmso", Text("DMSO（ジメチルスルホキシド）", "DMSO (dimethyl sulfoxide)"), "dimethylsulfoxide", Text("DMSO 中", "in DMSO")),
    ("dmf", Text("DMF（N,N-ジメチルホルムアミド）", "DMF (N,N-dimethylformamide)"), "N,N-dimethylformamide", Text("DMF 中", "in DMF")),
    ("acetone", Text("アセトン", "Acetone"), "acetone", Text("アセトン中", "in acetone")),
    ("dichloromethane", Text("ジクロロメタン", "Dichloromethane"), "dichloromethane", Text("ジクロロメタン中", "in dichloromethane")),
    ("thf", Text("THF（テトラヒドロフラン）", "THF (tetrahydrofuran)"), "tetrahydrofuran", Text("THF 中", "in THF")),
    ("chloroform", Text("クロロホルム", "Chloroform"), "chloroform", Text("クロロホルム中", "in chloroform")),
    ("diethylether", Text("ジエチルエーテル", "Diethyl ether"), "diethylether", Text("ジエチルエーテル中", "in diethyl ether")),
    ("toluene", Text("トルエン", "Toluene"), "toluene", Text("トルエン中", "in toluene")),
    ("benzene", Text("ベンゼン", "Benzene"), "benzene", Text("ベンゼン中", "in benzene")),
    ("ccl4", Text("四塩化炭素", "Carbon tetrachloride"), "carbon tetrachloride", Text("四塩化炭素中", "in carbon tetrachloride")),
    ("cyclohexane", Text("シクロヘキサン", "Cyclohexane"), "cyclohexane", Text("シクロヘキサン中", "in cyclohexane")),
    ("hexane", Text("ヘキサン", "Hexane"), "n-hexane", Text("ヘキサン中", "in hexane")),
]
SOLVENT_KEYS = ["none"] + [s[0] for s in SOLVENTS]
_BY_KEY = {s[0]: s for s in SOLVENTS}

_INFO_CACHE: dict = {}      # holds both languages (Text)


class SolventError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def solvent_info(key: str):
    """``{key, label, short, db_name, eps, n, eps_optical, model}`` from PySCF's table, or None for "none"."""
    if key in (None, "", "none"):
        return None
    if key in _INFO_CACHE:
        return localize(_INFO_CACHE[key])
    entry = _BY_KEY.get(key)
    if entry is None:
        raise SolventError("bad_solvent", tr(f"溶媒「{key}」は選べません．", f"The solvent '{key}' is not available."))
    from pyscf.solvent import _solvent_data
    db = _solvent_data.resolve_solvent_name(entry[2])
    row = _solvent_data.solvent_db[db]
    n, eps = float(row[0]), float(row[5])
    info = {"key": key, "label": entry[1], "short": entry[3], "db_name": db, "eps": eps, "n": n,
            "eps_optical": n * n, "model": MODEL}
    _INFO_CACHE[key] = info
    return localize(info)


def solvent_list():
    """The choices of the 「溶媒」 control (``none`` first) with ε and n from PySCF."""
    out = [{"key": "none", "label": tr("なし（気相）", "None (gas phase)"), "short": "", "eps": 1.0, "n": 1.0, "eps_optical": 1.0,
            "model": None}]
    for key, *_ in SOLVENTS:
        out.append(solvent_info(key))
    return out


def normalize_key(v) -> str:
    """Setting value -> key ('none', 'water', …). Accepts the PySCF names and a few aliases."""
    if v is None or v is False:
        return "none"
    s = str(v).strip().lower()
    if s in ("", "none", "gas", "vacuum", "なし"):   # i18n-ok: accepted input
        return "none"
    if s in _BY_KEY:
        return s
    for key, label, db, _ in SOLVENTS:
        if s in (db.lower(), label.ja.lower(), label.en.lower()):
            return key
    aliases = {"h2o": "water", "meoh": "methanol", "etoh": "ethanol", "mecn": "acetonitrile",
               "dimethylsulfoxide": "dmso", "tetrahydrofuran": "thf", "dcm": "dichloromethane",
               "chcl3": "chloroform", "n-hexane": "hexane", "carbon tetrachloride": "ccl4",
               "ether": "diethylether"}
    if s in aliases:
        return aliases[s]
    raise SolventError("bad_solvent", tr(f"溶媒「{v}」は選べません．一覧から選んでください．",
                                             f"The solvent '{v}' is not available. Choose one from the list."))


def attach(mf, key):
    """``mf.PCM()`` with IEF-PCM and the solvent's ε and ε_opt (PySCF default cavity)."""
    info = solvent_info(key)
    if info is None:
        return mf
    m = mf.PCM()
    m.with_solvent.method = MODEL
    m.with_solvent.solvent = info["db_name"]      # sets eps and eps_optical = n² from the database
    m.with_solvent.verbose = 0
    m.verbose = mf.verbose
    return m


def result_entry(mf, key):
    """``res["solvent"]`` of a ScfResult: the electrostatic solute–solvent energy PySCF reports."""
    info = solvent_info(key)
    if info is None:
        return None
    ws = getattr(mf, "with_solvent", None)
    e = getattr(ws, "e", None) if ws is not None else None
    e = None if e is None else float(e)
    return {"key": info["key"], "label": info["label"], "short": info["short"], "eps": info["eps"],
            "n": info["n"], "eps_optical": info["eps_optical"], "model": info["model"],
            "e_solvent_ha": e, "e_solvent_ev": None if e is None else e * HARTREE_TO_EV,
            "e_solvent_kjmol": None if e is None else e * HARTREE_TO_KJMOL}
