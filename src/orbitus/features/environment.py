"""Feature module `environment` (OrbiTUS 0.3, stage SB part 2): the solvent setting.

- Setting ``solvent`` (default ``"none"``; keys of ``engine.environment.SOLVENTS``).
- ``calc.MF_HOOKS``: every mean-field object built by ``make_mf`` (single point,
  optimisation, Hessian, scan, excited states, …) gets IEF-PCM with the solvent's
  ε (and ε_opt = n² for the non-equilibrium excited states). The CrystOD MO
  diagram does not use make_mf and stays in the gas phase.
- ``calc.SCF_RESULT_HOOKS``: ``res["solvent"] = {key, label, short, eps, n,
  eps_optical, model, e_solvent_ha, e_solvent_ev, e_solvent_kjmol}`` (None in the gas phase).
- ``GET /api/environment/solvents``: the choices with ε and n (read from PySCF).

Registrations happen at import (server and every worker). Heavy imports stay
inside the functions.
"""

from __future__ import annotations

from ..engine import calc, options
from ..i18n import Text
from ..registry import register_route


def _normalize_solvent(v, settings):
    from ..engine import environment
    try:
        return environment.normalize_key(v)
    except environment.SolventError as e:
        raise options.SettingsError(e.code, e.message)


def mf_hook(mf, mol, settings):
    key = settings.get("solvent", "none")
    if key in (None, "none"):
        return mf
    from ..engine import environment
    return environment.attach(mf, key)


def scf_result_hook(res, mf, mol, settings, emit=None):
    key = settings.get("solvent", "none")
    if key in (None, "none"):
        res["solvent"] = None
        return
    from ..engine import environment
    res["solvent"] = environment.result_entry(mf, key)
    sv = res["solvent"]
    if emit is not None and sv and sv.get("e_solvent_ha") is not None:
        emit("log", text=f"Solvent {sv['label']} ({sv['model']}, eps = {sv['eps']:.2f}): "
                         f"E_solv = {sv['e_solvent_ha']:.8f} Hartree ({sv['e_solvent_kjmol']:.2f} kJ/mol)")
    if options.is_correlated(settings):
        res["solvent"]["correlation_model"] = "frozen_hf_reaction_field"
        res["solvent"]["note"] = str(CORR_NOTE)


CORR_NOTE = Text("溶媒中の MP2 / CCSD：相関エネルギーは HF のときの溶媒の分極（反応場）をそのまま使って求めています．"
                 "溶媒は電子相関には応答しません（相関まで含めて溶媒を自己無撞着に解く方法とは，"
                 "小さな分子で 10⁻⁵ Hartree 程度違います）．",
                 "MP2 / CCSD in a solvent: the correlation energy is calculated with the polarization of the solvent (reaction "
                 "field) kept as in the HF calculation. The solvent does not respond to the electron correlation (the "
                 "difference from a method that solves the solvent self-consistently with correlation is about "
                 "10⁻⁵ Hartree for small molecules).")


def route_solvents(app, query):
    from ..engine import environment
    return 200, {"solvents": environment.solvent_list(), "model": environment.MODEL,
                 "source": "PySCF solvent database (Minnesota Solvent Descriptor Database): n (293 K) and ε"}


options.register_setting("solvent", "none", _normalize_solvent)
if mf_hook not in calc.MF_HOOKS:
    calc.MF_HOOKS.append(mf_hook)
if scf_result_hook not in calc.SCF_RESULT_HOOKS:
    calc.SCF_RESULT_HOOKS.append(scf_result_hook)
register_route("GET", "/api/environment/solvents", route_solvents)
