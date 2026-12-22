"""Feature `vibspec` (OrbiTUS 0.3, stage SA): IR and Raman spectra, selection rules, thermochemistry.

- The IR intensities, the selection rules and the thermochemistry at 298.15 K
  are added to the VibrationResult by ``engine.calc.vibration`` (no extra job);
  the arrays it keeps (normal modes, APT, thermo input) are stored by the
  vibration registration of ``features/core.py`` in ``session.store["vibration"]``.
- Job kind ``raman``: 19 finite-field SCF + gradient runs on the stored normal
  modes. Result key ``raman``.
- Routes ``GET /api/thermo`` and ``GET /api/thermo/curve``.
- Exports ``ir_csv``, ``raman_csv``, ``thermo_csv``.
"""

from __future__ import annotations

import math
import os
import time

from ..errors import ApiError
from ..i18n import Text, tr
from ..jobkinds import JobKind, register
from ..registry import register_export, register_route

_M = "orbitus.features.vibspec"

NEEDS_VIB = Text("先に ③ 振動解析を実行してください．", "Run ③ Vibrational analysis first.")


# ================================================================ helpers

def _molecule(app):
    s = app.require_structure()
    if getattr(s, "structure_kind", "molecule") != "molecule":
        raise ApiError(400, "wrong_structure_kind", tr("IR・ラマンスペクトルと熱化学量は分子でだけ求められます．",
                          "IR and Raman spectra and thermochemistry are available only for molecules."))
    return s


def current_vibration(app, what=Text("この計算", "This calculation")):
    """(vibration result, stored arrays) of the current structure, or ApiError.
    ``what``: what needs them; begins a sentence in English."""
    s = _molecule(app)
    vib = s.results.get("vibration")
    store = s.store.get("vibration")
    if not vib or vib.get("revision") != s.revision or not isinstance(store, dict):
        raise ApiError(404, "no_result", tr(f"振動解析の結果がありません．{what}には{NEEDS_VIB}",
                          f"There is no vibrational analysis result. {what} needs it. {NEEDS_VIB}"))
    return vib, store


def _same_settings(a, b):
    from ..engine import options
    try:
        a = options.normalize_settings(dict(a))
        b = options.normalize_settings(dict(b))
    except options.SettingsError:
        return False
    for k in set(a) | set(b):
        if k == "xc" and a.get("theory") != "dft":
            continue
        if a.get(k) != b.get(k):
            return False
    return True


def _solvent_on(settings):
    v = settings.get("solvent", "none")
    return v not in (None, "", "none") and not (isinstance(v, dict) and v.get("name") in (None, "none"))


def _number(q, key, default):
    raw = q.get(key, default)
    try:
        v = float(raw)
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr(f"{key} は数値で指定してください．", f"{key} must be a number."))
    if not math.isfinite(v):
        raise ApiError(400, "bad_options", tr(f"{key} は数値で指定してください．", f"{key} must be a number."))
    return v


# ================================================================ raman job

def validate_raman(app, structure, st, opts):
    from ..engine import options
    s = app.session
    if len(s.symbols) < 2:
        raise ApiError(400, "needs_molecule", tr("原子 1 個には振動がないので，ラマン活性は計算できません．",
                          "A single atom has no vibrations, so no Raman activity can be calculated."))
    if options.is_correlated(st) or options.resolve_method(st) == "rohf":
        raise ApiError(400, "needs_vibration", tr("ラマン活性は HF と DFT（制限・非制限）だけで計算できます．",
                          "Raman activities are available only for HF and DFT (restricted and unrestricted)."))
    vib, store = current_vibration(app, tr("ラマン活性の計算", "The calculation of Raman activities"))
    if not _same_settings(st, vib.get("settings") or {}):
        raise ApiError(400, "settings_changed",
                       tr("計算の設定が振動解析のときと違います．設定を戻すか，③ 振動解析をやり直してから"
                          "ラマン活性を計算してください．",
                          "The settings differ from those of the vibrational analysis. Restore them, or run "
                          "③ Vibrational analysis again, and then calculate the Raman activities."))
    if _solvent_on(st):
        raise ApiError(400, "solvent_unsupported",
                       tr("溶媒を考えた計算ではラマン活性はまだ計算できません．溶媒を「なし」にして ③ 振動解析からやり直してください．",
                          "Raman activities are not available yet for calculations with a solvent. Set the solvent to "
                          "\"None (gas phase)\" and start again from ③ Vibrational analysis."))
    modes = [{"index": m["index"], "label": m["label"], "irrep": m.get("irrep", ""), "freq_cm": m["freq_cm"]}
             for m in vib["modes"]]
    levels = [list(lv["modes"]) for lv in vib["levels"]]
    return {"norm_mode": store["norm_mode"], "apt_ref": store.get("apt"), "vib_modes": modes,
            "vib_levels": levels, "vib_id": vib.get("vib_id"), "vib_method_label": vib.get("method_label", "")}


def run_raman(payload, emit):
    import numpy as np
    from ..engine import options, vibspec
    t0 = time.perf_counter()
    st = payload["settings"]
    emit("stage", text=tr("ラマン活性: 電場をかけた SCF と勾配を 19 回計算します…",
                          "Raman activity: 19 SCF and gradient calculations in an electric field…"))
    apt, dal, alpha, mu0 = vibspec.raman_finite_field(payload["symbols"], payload["coords"], st, emit=emit)
    nm = np.asarray(payload["norm_mode"], float)
    a2, g2 = vibspec.raman_invariants(dal, nm)
    modes = []
    for m in payload["vib_modes"]:
        i = m["index"]
        S, rho = vibspec.raman_from_invariants(a2[i], g2[i])
        modes.append({"index": i, "label": m["label"], "irrep": m["irrep"], "freq_cm": m["freq_cm"],
                      "raman_activity": S, "depolarization": rho})
    levels = []
    for idx in payload["vib_levels"]:
        S, rho = vibspec.raman_from_invariants(float(sum(a2[i] for i in idx)), float(sum(g2[i] for i in idx)))
        levels.append({"modes": list(idx), "raman_activity": S, "depolarization": rho})
    ref = payload.get("apt_ref")
    diff = float(np.abs(apt - np.asarray(ref)).max()) if ref is not None else None
    notes = []
    if diff is not None and diff > vibspec.APT_WARN:
        notes.append(tr(f"自己チェック: 2 つの方法で求めた双極子モーメントの微分が {diff:.1e} a.u. ずれています．"
                        "SCF の収束が悪い可能性があるので，結果は参考値としてください．",
                        f"Self-check: the dipole moment derivatives from two methods differ by {diff:.1e} a.u. "
                        "The SCF may be poorly converged, so take the results only as a rough guide."))
    iso = float(np.trace(alpha) / 3)
    au_to_a3 = vibspec.BOHR_A ** 3
    res = {
        "settings": dict(st), "method_label": options.method_label(st), "vib_id": payload.get("vib_id"),
        "field_au": vibspec.RAMAN_FIELD, "n_runs": 19, "unit": "Å⁴/amu",
        "modes": modes, "levels": levels,
        "max_activity": float(max([m["raman_activity"] for m in modes] or [0.0])),
        "polarizability_au": alpha.tolist(), "polarizability_iso_au": iso, "polarizability_iso_a3": iso * au_to_a3,
        "dipole_au": [float(v) for v in mu0],
        "apt_max_diff_au": diff, "apt_check_ok": (diff is None or diff <= vibspec.APT_WARN),
        "note": " ".join(notes), "timing_s": round(time.perf_counter() - t0, 3),
    }
    emit("log", text=f"Raman: {res['timing_s']:.1f} s, APT check {diff if diff is None else f'{diff:.1e}'} a.u.")
    return {"raman": res, "raman_arrays": {"dalpha": dal, "apt": apt}}


def apply_raman(session, out, revision):
    res = out["raman"]
    res["revision"] = session.revision
    session.results["raman"] = res
    session.store["raman"] = out.get("raman_arrays")
    return res


def estimate_raman(ctx):
    """19 x (SCF from a converged guess + gradient), tight convergence; DFT on grid level 4."""
    from ..engine import options
    st = ctx["settings"]
    if ctx["natoms"] < 2 or options.is_correlated(st) or options.resolve_method(st) == "rohf":
        return None
    t_scf = ctx["raw_times"]["scf"]
    return 19 * 2.5 * t_scf * (1.4 if st.get("theory") == "dft" else 1.0)


register(JobKind("raman", f"{_M}:run_raman", validate=validate_raman, apply=apply_raman, result_key="raman",
                 estimate_key="raman"))


def _register_estimate():
    from ..engine import options
    options.register_estimate("raman", estimate_raman)


_register_estimate()


# ================================================================ thermochemistry

def thermo_input(app):
    """(input dict, source info) for engine.thermo of the current structure."""
    s = _molecule(app)
    if len(s.symbols) == 1:
        scf = s.results.get("scf")
        if not scf or scf.get("revision") != s.revision:
            raise ApiError(404, "no_result", tr(
                "熱化学量にはエネルギーが必要です．先に ① エネルギー準位を計算してください．",
                "Thermochemistry needs the energy. Run ① Calculate energy levels first."))
        e = scf["e_tot_ha"]          # includes the correlation energy for MP2 / CCSD
        from pyscf.data import elements
        z = elements.charge(s.symbols[0])
        inp = {"masses": [float(elements.MASSES[z])], "coords_bohr": [[0.0, 0.0, 0.0]], "freqs_cm": [],
               "e_tot_ha": float(e), "spin": int(scf["settings"].get("spin", 0)), "schoenflies": "Kh",
               "linear": False}
        return inp, {"source": "scf", "settings": scf["settings"], "method_label": scf.get("method_label", ""),
                     "theory_label": scf.get("theory_label")}
    vib, store = current_vibration(app, tr("熱化学量", "Thermochemistry"))
    inp = store.get("thermo_input")
    if not inp:
        raise ApiError(404, "no_result", tr(
            f"この振動解析の結果には熱化学量の情報がありません．{NEEDS_VIB}",
            f"This vibrational analysis result has no data for thermochemistry. {NEEDS_VIB}"))
    return inp, {"source": "vibration", "settings": vib["settings"], "method_label": vib.get("method_label", ""),
                 "theory_label": vib.get("theory_label")}


def _tp(q):
    return _number(q, "T", 298.15), _number(q, "P", 1.0)


def route_thermo(app, q):
    from ..engine import thermo
    inp, info = thermo_input(app)
    T, P = _tp(q)
    try:
        res = thermo.compute(inp, T, P)
    except thermo.ThermoError as e:
        raise ApiError(400, e.code, e.message)
    res.update(info)
    res["revision"] = app.session.revision
    return 200, res


def route_thermo_curve(app, q):
    from ..engine import thermo
    inp, info = thermo_input(app)
    P = _number(q, "P", 1.0)
    try:
        thermo.compute(inp, 298.15, P)    # validates P
        out = thermo.curve(inp, P, _number(q, "Tmin", 50.0), _number(q, "Tmax", 1000.0), _number(q, "n", 96))
    except thermo.ThermoError as e:
        raise ApiError(400, e.code, e.message)
    out["revision"] = app.session.revision
    return 200, out


register_route("GET", "/api/thermo", route_thermo)
register_route("GET", "/api/thermo/curve", route_thermo_curve)


# ================================================================ exports

def _spectrum_options(body):
    fwhm = _number(body, "fwhm_cm", 20.0)
    scale = _number(body, "scale", 1.0)
    if not 1.0 <= fwhm <= 200.0:
        raise ApiError(400, "bad_options", tr("線幅（半値全幅）は 1 から 200 cm⁻¹ の間にしてください．",
                                               "The line width (FWHM) must be between 1 and 200 cm⁻¹."))
    if not 0.5 <= scale <= 1.5:
        raise ApiError(400, "bad_options", tr("振動数の補正係数は 0.5 から 1.5 の間にしてください．",
                                               "The scale factor of the frequencies must be between 0.5 and 1.5."))
    return fwhm, scale


def export_ir_csv(app, body):
    from ..engine import vibspec
    s = app.session
    vib, _ = current_vibration(app, tr("IR スペクトル", "The IR spectrum"))
    if not vib.get("ir") or vib["ir"].get("method") in (None, "none"):
        raise ApiError(404, "no_result", tr("この振動解析には IR 強度がありません．③ 振動解析をやり直してください．",
                                             "This vibrational analysis has no IR intensities. Run ③ Vibrational analysis again."))
    fwhm, scale = _spectrum_options(body)
    sticks = [{"mode": m["index"], "label": m["label"], "irrep": m.get("irrep", ""), "freq_cm": m["freq_cm"],
               "value": m.get("ir_intensity")} for m in vib["modes"]]
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-IR.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(vibspec.spectrum_csv(sticks, fwhm, scale, "ir"))
    return path


def export_raman_csv(app, body):
    from ..engine import vibspec
    s = app.require_structure()
    vib, _ = current_vibration(app, tr("ラマンスペクトル", "The Raman spectrum"))
    ram = s.results.get("raman")
    if not ram or ram.get("revision") != s.revision or ram.get("vib_id") != vib.get("vib_id"):
        raise ApiError(404, "no_result", tr("ラマン活性の結果がありません．先に「ラマン活性を計算」を実行してください．",
                                             "There are no Raman activities. Run \"Calculate Raman activity\" first."))
    fwhm, scale = _spectrum_options(body)
    sticks = [{"mode": m["index"], "label": m["label"], "irrep": m.get("irrep", ""), "freq_cm": m["freq_cm"],
               "value": m["raman_activity"]} for m in ram["modes"]]
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-Raman.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(vibspec.spectrum_csv(sticks, fwhm, scale, "raman"))
    return path


def export_thermo_csv(app, body):
    from ..engine import thermo
    s = app.session
    inp, _ = thermo_input(app)
    T, P = _number(body, "T", 298.15), _number(body, "P", 1.0)
    try:
        res = thermo.compute(inp, T, P)
        crv = thermo.curve(inp, P, 50.0, 1000.0, 96)
    except thermo.ThermoError as e:
        raise ApiError(400, e.code, e.message)
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-thermo.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(thermo.csv_text(res, crv))
    return path


register_export("ir_csv", export_ir_csv)
register_export("raman_csv", export_raman_csv)
register_export("thermo_csv", export_thermo_csv)
