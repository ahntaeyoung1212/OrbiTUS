"""Feature `dispersion` (OrbiTUS 0.3, stage SBd): the D3(BJ) dispersion correction.

- Setting ``dispersion``: ``"none"`` (default) | ``"d3bj"``. Refused with MP2 / CCSD / CCSD(T)
  (their correlation energy already contains dispersion) and for functionals without published
  D3(BJ) parameters (SVWN, M06, M06-2X).
- ``calc.MF_HOOKS``: sets ``mf.disp = "d3bj"`` (ωB97X: ``mf.xc = "wb97x-d3bj"``, i.e. the
  ωB97X-V exchange-correlation part without VV10, the functional the D3(BJ) parameters belong to)
  after registering OrbiTUS's own D3 code as PySCF's dispersion backend
  (``engine/d3/pyscf_backend.install``). PySCF then adds the correction to the SCF energy, the
  analytic gradient (optimisation, TS/IRC) and the Hessian itself.
- ``calc.SCF_RESULT_HOOKS``: ``res["dispersion"] = {model, e_disp_ev, e_disp_ha, e_disp_kjmol,
  e_scf_ev, e_scf_ha, parameters, ...}`` (``e_tot`` already contains ``e_disp``).
- ``GET /api/dispersion``: the parameter table (which functionals can use the option).

All registrations happen at import (the worker imports this module too).
"""

from __future__ import annotations

from ..engine import calc, options
from ..engine.d3 import d3bj
from ..i18n import Text, tr
from ..registry import register_route

HARTREE_TO_KJMOL = 2625.4996394799   # CODATA 2018
VALUES = ("none", "d3bj")
MODEL = "D3(BJ)"
WB97X_D3_LABEL = "ωB97X-D3(BJ)"
WB97X_NOTE = Text("ωB97X で分散力補正 D3(BJ) を選んだので，汎関数そのものが ωB97X から ωB97X-D3(BJ)"
                  "（ωB97X-V から VV10 を除いたもの）に変わりました．このため，補正なしの ωB97X との全エネルギーの差"
                  "（水で約 1 eV）は分散力補正エネルギーではありません．分散力補正エネルギーは E_disp の値です．"
                  "全エネルギーは同じ設定の計算どうしで比べてください．",
                  "Because the dispersion correction D3(BJ) was chosen with ωB97X, the functional itself changed from ωB97X to "
                  "ωB97X-D3(BJ) (ωB97X-V without VV10). The difference in total energy from ωB97X without the correction "
                  "(about 1 eV for water) is therefore not the dispersion energy. The dispersion energy is the value of E_disp. "
                  "Compare total energies only between calculations with the same settings.")


def _functional_label(xc):
    for i, label, _ in options.FUNCTIONALS:
        if i == xc:
            return label
    return str(xc).upper()


def parameter_key(settings) -> str | None:
    """Key of d3bj.PARAMS used for these settings (None: no parameters)."""
    if settings.get("theory") == "dft":
        return d3bj.param_key(settings.get("xc"))
    if settings.get("theory") == "hf":
        return "hf"
    return None


def normalize(value, s):
    if value is None or value is False or value == 0:
        return "none"
    v = str(value).strip().lower().replace("(", "").replace(")", "").replace("-", "").replace(" ", "")
    if v in ("", "off", "false", "no"):
        v = "none"
    if v not in VALUES:
        raise options.SettingsError("bad_settings", tr("分散力補正は「なし」か「D3(BJ)」から選んでください．",
                                                         "Choose \"None\" or \"D3(BJ)\" for the dispersion correction."))
    if v == "d3bj":
        if options.is_correlated(s):
            label = options.theory_label(s)
            raise options.SettingsError(
                "dispersion_correlated",
                tr(f"{label} には分散力補正（D3(BJ)）を加えられません．{label} の電子相関にはもともと分散力が含まれています．"
                   "詳細設定の「分散力補正」を「なし」にしてください．",
                   f"The dispersion correction (D3(BJ)) cannot be added to {label}. The electron correlation of {label} already "
                   "contains dispersion. Set \"Dispersion correction\" in \"Advanced settings\" to \"None\"."))
        if s.get("theory") == "dft" and parameter_key(s) is None:
            ok = tr("，", ", ").join(_functional_label(x) for x in d3bj.PARAMS if x != "hf")
            raise options.SettingsError(
                "dispersion_no_params",
                tr(f"汎関数 {_functional_label(s.get('xc'))} には D3(BJ) のパラメータがありません．"
                   f"分散力補正を「なし」にするか，{ok} のどれかを選んでください．",
                   f"There are no D3(BJ) parameters for the functional {_functional_label(s.get('xc'))}. "
                   f"Set the dispersion correction to \"None\", or choose one of {ok}."))
    return v


def mf_hook(mf, mol, settings):
    if settings.get("dispersion", "none") != "d3bj":
        return mf
    from ..engine.d3 import pyscf_backend
    pyscf_backend.install()
    if settings.get("theory") == "dft" and settings.get("xc") == "wb97x":
        mf.xc = "wb97x-d3bj"      # PySCF: wb97x-v without VV10 + D3(BJ) with the "wb97x" parameters
    else:
        mf.disp = "d3bj"
    return mf


def describe(key) -> dict:
    p = d3bj.PARAMS[key]
    out = {"functional": key, "table_name": p["table"], "s6": p["s6"], "s8": p["s8"], "a1": p["a1"],
           "a2": p["a2"], "three_body": False, "doi": p["doi"],
           "source": "dftd3 1.7.0 parameters.toml (d3.bj)"}
    return out


def result_hook(res, mf, mol, settings):
    if settings.get("dispersion", "none") != "d3bj":
        return
    from ..engine.d3 import pyscf_backend
    key = parameter_key(settings)
    if key is None:
        return
    e = float(d3bj.dispersion(pyscf_backend.nuclear_charges(mol), mol.atom_coords(), d3bj.params_for(key)))
    e_tot = float(res["e_tot_ha"])
    d = {
        "model": MODEL,
        "e_disp_ha": e, "e_disp_ev": e * calc.HARTREE_TO_EV, "e_disp_kjmol": e * HARTREE_TO_KJMOL,
        "e_scf_ha": e_tot - e, "e_scf_ev": (e_tot - e) * calc.HARTREE_TO_EV,
        "parameters": describe(key),
        "in_e_tot": True,
    }
    if key == "wb97x" and settings.get("theory") == "dft":
        # PySCF ran xc = "wb97x-d3bj": a different functional than plain ωB97X (libxc HYB_GGA_XC_WB97X_V
        # with VV10 off); the total energy differs from plain ωB97X by far more than e_disp (~1 eV for H2O)
        d["functional_changed"] = True
        d["functional_label"] = WB97X_D3_LABEL
        d["functional_xc"] = "wb97x-d3bj (libxc HYB_GGA_XC_WB97X_V, VV10 off)"
        d["functional_note"] = str(WB97X_NOTE)
        res["theory_label"] = WB97X_D3_LABEL
    res["dispersion"] = d


def info_route(app, query):
    funcs = []
    for i, label, _ in options.FUNCTIONALS:
        k = d3bj.param_key(i)
        funcs.append({"id": i, "label": label, "available": k is not None,
                      "parameters": describe(k) if k else None})
    return 200, {"model": MODEL, "values": list(VALUES), "hf": describe("hf"), "functionals": funcs,
                 "max_z": d3bj.MAX_Z}


options.register_setting("dispersion", "none", normalize)
if mf_hook not in calc.MF_HOOKS:
    calc.MF_HOOKS.append(mf_hook)
if result_hook not in calc.SCF_RESULT_HOOKS:
    calc.SCF_RESULT_HOOKS.append(result_hook)
register_route("GET", "/api/dispersion", info_route)
