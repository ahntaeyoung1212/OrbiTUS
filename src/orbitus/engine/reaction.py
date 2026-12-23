"""Scans of one internal coordinate, transition-state search and IRC (stage SC).

Worker-side code (PySCF + geomeTRIC). Pure functions with the usual
``emit(type, **fields)`` callback, returning JSON-ready dicts (plus numpy arrays
where the session keeps them). Geometries in Å in the frame of the working
structure; nothing here symmetrises atoms.

- ``scan_coordinate``: rigid (single points on rigidly moved geometries,
  ``engine.geomove``) or relaxed (one geomeTRIC constrained optimisation per
  point, ``$set``, started from the previous point's geometry moved rigidly to
  the new value).
- ``ts_search``: SCF + analytic Hessian at the guess, geomeTRIC with
  ``transition=True``, the Hessian from a file and ``coordsys="dlc"``, then
  the point group (no symmetrisation) and ``calc.vibration`` at the result.
  geomeTRIC reports "converged" also when it ends in a minimum: the verdict
  comes from the final frequencies only.
- ``irc``: geomeTRIC ``irc=True`` (both directions) from a verified TS, with the
  workaround for geomeTRIC 1.1.1 (``M.build_topology()`` before
  ``run_optimizer``), then path post-processing (alignment, arc length, order
  end A -> TS -> end B, end-point analysis).
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
import time

import numpy as np

from ..i18n import Text, localize, plural, tr
from . import calc, geomove, options, xyzio

HARTREE_TO_EV = calc.HARTREE_TO_EV
HARTREE_TO_KJMOL = 2625.499639479
BOHR_TO_ANG = calc.BOHR_TO_ANG
IMAG_THRESHOLD_CM = 20.0      # |imaginary| below this = numerical noise (not counted)


def _noop(*_a, **_k):
    pass


class ReactionError(calc.CalcError):
    pass


# ------------------------------------------------------------------ geometry

def _masses(symbols):
    from pyscf.data import elements
    return np.array([elements.MASSES[elements.charge(s)] for s in symbols], float)


def kabsch(P, Q):
    """Proper rotation R minimising |P R^T - Q| for centred P, Q."""
    return calc._kabsch(P, Q)


def align_to(X, ref, masses):
    """X moved rigidly (centre of mass + rotation) onto ``ref``."""
    X = np.asarray(X, float)
    ref = np.asarray(ref, float)
    w = masses[:, None]
    cx = (w * X).sum(0) / masses.sum()
    cr = (w * ref).sum(0) / masses.sum()
    P, Q = X - cx, ref - cr
    # mass-weighted Kabsch
    H = (P * w).T @ Q
    U, _, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ np.diag([1.0, 1.0, d]) @ U.T
    return P @ R.T + cr


def mw_distance(X, Y, masses):
    """sqrt(sum m |x - y|^2) in amu^1/2 Bohr (X, Y in Å)."""
    return float(np.sqrt((masses[:, None] * (np.asarray(X) - np.asarray(Y)) ** 2).sum()) / BOHR_TO_ANG)


def _coords_json(X):
    return [[round(float(v), 8) for v in row] for row in np.asarray(X, float)]


# --------------------------------------------------------------- geomeTRIC

class _RxLogHandler(logging.Handler):
    """geomeTRIC's logging -> ``log`` events; also remembers the phase lines of an IRC."""
    emit_fn = None
    watch = None          # list to which (message) of interest are appended

    def emit(self, record):  # noqa: D401
        try:
            msg = record.getMessage()
        except Exception:
            return
        text = calc._ANSI.sub("", msg)
        w = _RxLogHandler.watch
        if w is not None and ("starts here" in text or "Switching to optimization" in text):
            w.append(text.strip())
        fn = _RxLogHandler.emit_fn
        if fn is None:
            return
        for line in text.rstrip().splitlines():
            line = line.rstrip()
            if sum(ch.isalnum() for ch in line) >= 3:
                fn("log", text="geomeTRIC: " + line[:200])


_LOG_INI = calc._LOG_INI.replace("orbitus.engine.calc._EmitLogHandler", "orbitus.engine.reaction._RxLogHandler")


def run_geometric(mf, emit=_noop, constraints=None, on_call=None, prebuild_topology=False, **kw):
    """geomeTRIC ``run_optimizer`` with PySCF's engine inside a scratch folder of the job.

    Returns ``(progress or None, info)``; ``info`` = {converged, error, calls,
    final (Å, last accepted frame or last evaluated geometry), energy}. ``on_call(env)``
    is called once per gradient (rejected steps included). ``kw`` are geomeTRIC
    parameters (transition, irc, hessian, coordsys, maxiter, ...).
    """
    import geometric.optimize
    from geometric.errors import GeomOptNotConvergedError
    from pyscf import lib
    from pyscf.geomopt.geometric_solver import PySCFEngine   # also sets geomeTRIC's Bohr constant

    g = mf.nuc_grad_method().as_scanner()
    eng = PySCFEngine(g)
    eng.mol = g.mol.copy()
    calls = []
    watch = []

    def cb(env):
        X = np.asarray(env["coords"], float).reshape(-1, 3) * BOHR_TO_ANG
        grad = np.asarray(env["gradients"], float).reshape(-1, 3)
        call = {"energy": float(env["energy"]), "coords": X, "grad_max": float(np.max(np.abs(grad))),
                "grad_rms": float(np.sqrt(np.mean(grad ** 2))), "converged": bool(getattr(g, "converged", True)),
                "phase": list(watch)}
        calls.append(call)
        if on_call is not None:
            on_call(call)

    eng.callback = cb
    if prebuild_topology:
        # geomeTRIC 1.1.1 + custom engine: run_optimizer reads M.molecules for IRC before any topology exists
        eng.M.build_topology()
    tmpdir = tempfile.mkdtemp(prefix="orbitus-geometric-", dir=lib.param.TMPDIR)   # inside the job's scratch
    old_tmp, old_cwd = lib.param.TMPDIR, os.getcwd()
    lib.param.TMPDIR = tmpdir
    ini = os.path.join(tmpdir, "log.ini")
    with open(ini, "w", encoding="utf-8") as f:
        f.write(_LOG_INI)
    cons = None
    if constraints:
        cons = os.path.join(tmpdir, "constraints.txt")
        with open(cons, "w", encoding="utf-8") as f:
            f.write(constraints)
    hess = kw.pop("hessian_matrix", None)
    if hess is not None:
        n = mf.mol.natm
        path = os.path.join(tmpdir, "hessian.txt")
        np.savetxt(path, np.asarray(hess, float).transpose(0, 2, 1, 3).reshape(3 * n, 3 * n))
        kw["hessian"] = "file:" + path
    _RxLogHandler.emit_fn = emit
    _RxLogHandler.watch = watch
    prog, err, conv = None, None, False
    try:
        os.chdir(tmpdir)
        try:
            prog = geometric.optimize.run_optimizer(customengine=eng, input=os.path.join(tmpdir, "job"),
                                                    constraints=cons, logIni=ini, **kw)
            conv = True
        except GeomOptNotConvergedError as exc:
            err = f"not converged: {str(exc)[:200]}"
        except Exception as exc:  # noqa: BLE001  (geomeTRIC errors, e.g. linear angles)
            err = f"{type(exc).__name__}: {str(exc)[:300]}"
    finally:
        os.chdir(old_cwd)
        lib.param.TMPDIR = old_tmp
        _RxLogHandler.emit_fn = None
        _RxLogHandler.watch = None
        logging.getLogger().handlers[:] = []
        shutil.rmtree(tmpdir, ignore_errors=True)
    if prog is not None and len(getattr(prog, "xyzs", [])):
        final = np.asarray(prog.xyzs[-1], float)
        energy = float(prog.qm_energies[-1])
    elif calls:
        final, energy = calls[-1]["coords"], calls[-1]["energy"]
    else:
        final, energy = None, None
    return prog, {"converged": conv, "error": err, "calls": calls, "final": final, "energy": energy}


def hessian_matrix(mf):
    """Analytic Hessian (natm, natm, 3, 3) of a converged mean-field object."""
    h = mf.Hessian()
    h.verbose = 0
    return np.asarray(h.kernel(), float)


def harmonic(mol, hess):
    """Projected harmonic analysis: (frequencies cm^-1 with imaginary as negative, modes (nmode, natm, 3))."""
    from pyscf.hessian import thermo
    res = thermo.harmonic_analysis(mol, hess, exclude_trans=True, exclude_rot=True, imaginary_freq=True)
    fw = np.asarray(res["freq_wavenumber"])
    if np.iscomplexobj(fw):
        f = np.where(np.abs(np.imag(fw)) > 1e-9, -np.abs(np.imag(fw)), np.real(fw)).astype(float)
    else:
        f = fw.astype(float)
    order = np.argsort(f, kind="stable")
    return f[order], np.asarray(res["norm_mode"], float)[order]


def _check_mean_field(settings, what):
    if options.is_correlated(settings):
        raise ReactionError("posthf_hessian",
                            tr(f"MP2 / CCSD / CCSD(T) では{what}はできません（このアプリでは HF と DFT だけ）．理論を HF か DFT にしてください．",
                               f"{what} is not available with MP2, CCSD or CCSD(T) (in this app only with HF and DFT). "
                               f"Set the theory to HF or DFT."))
    if options.resolve_method(settings) == "rohf":
        raise ReactionError("rohf_hessian",
                            tr(f"制限開殻 (ROHF / ROKS) では{what}（解析的ヘシアン）ができません．計算方法を「自動」か「非制限」にしてください．",
                               f'{what} (it needs an analytic Hessian) is not available with a restricted open-shell '
                               f'calculation (ROHF / ROKS). Set the method to "Automatic" or "Unrestricted".'))


# ======================================================================= scan

def scan_values(type_, start, stop, n):
    vals = np.linspace(float(start), float(stop), int(n))
    if type_ == "dihedral":
        return [float(v) for v in vals]          # targets as given (the dialog keeps them in -360..360)
    return [float(v) for v in vals]


def _constraint_text(type_, atoms, value):
    name = {"bond": "distance", "angle": "angle", "dihedral": "dihedral"}[type_]
    v = geomove.wrap_dihedral(value) if type_ == "dihedral" else value
    return f"$set\n{name} {' '.join(str(a + 1) for a in atoms)} {v:.6f}\n"


def scan_coordinate(symbols, coords, settings, coordinate, values, mode="rigid", max_steps=60, emit=_noop):
    """Scan of one internal coordinate. Returns the ScanResult dict (see API fragment)."""
    t0 = time.perf_counter()
    type_, atoms = coordinate["type"], [int(a) for a in coordinate["atoms"]]
    X0 = np.asarray(coords, float)
    masses = _masses(symbols)
    adj = geomove.connectivity(symbols, X0)
    q0 = geomove.measure(X0, type_, atoms)
    relaxed = mode == "relaxed"
    if relaxed and options.is_correlated(settings):
        raise ReactionError("posthf_relaxed", tr("MP2 / CCSD / CCSD(T) では緩和走査はできません．「固定」にするか，理論を HF か DFT にしてください．",
                                                 'A relaxed scan is not available with MP2, CCSD or CCSD(T). Choose '
                                                 '"Rigid", or set the theory to HF or DFT.'))
    quiet = (lambda t, **k: None if t in ("scf_iter", "log") else emit(t, **k))
    unit = geomove.UNITS[type_]
    d = 4 if type_ == "bond" else 2
    points = []
    prev = X0.copy()            # start geometry of the next relaxed point (last converged one)
    n = len(values)
    for i, v in enumerate(values):
        txt = f"{v:.{d}f} {unit}"
        emit("stage", text=tr(f"点 {i + 1}/{n}: {geomove.NAMES[type_]} {txt} の{'構造を緩和' if relaxed else 'SCF を計算'}中…",
                              f"Point {i + 1}/{n}: {'optimizing the structure' if relaxed else 'running the SCF'} at {geomove.NAMES[type_]} {txt}…"))
        n_grad, note = 0, ""
        if not relaxed:
            X = geomove.set_coordinate(symbols, X0, type_, atoms, v, adj=adj)
            mol = calc.build_mol(symbols, X, settings)
            mf = calc.make_mf(mol, settings)
            calc.run_scf(mf, quiet, label=f"scan {type_} = {v:.4f}")
            e = float(mf.e_tot)
            conv = bool(mf.converged)
            if options.is_correlated(settings) and conv:
                corr = calc.correlation(mf, settings, quiet)
                e = corr["e_ref_ha"] + corr["e_corr_ha"]
                conv = bool(corr["converged"])
        else:
            try:
                Xs = geomove.set_coordinate(symbols, prev, type_, atoms, v, adj=adj)
            except geomove.MoveError:
                Xs = prev.copy()            # geomeTRIC pulls the coordinate to the target itself
            mol = calc.build_mol(symbols, Xs, settings)
            mf = calc.make_mf(mol, settings)
            prog, info = run_geometric(mf, emit=quiet, constraints=_constraint_text(type_, atoms, v),
                                       maxiter=int(max_steps))
            n_grad = len(info["calls"])
            if info["final"] is None:
                # nothing evaluated (geomeTRIC failed at once): single point at the start geometry
                calc.run_scf(mf, quiet, label=f"scan {type_} = {v:.4f} (fallback)")
                X, e, conv = Xs, float(mf.e_tot), False
                note = tr("構造緩和を始められませんでした．固定した構造のエネルギーです．",
                          "The geometry optimization could not be started. This is the energy of the rigid structure.")
            else:
                X = align_to(info["final"], Xs, masses)
                e = float(info["energy"])
                conv = bool(info["converged"]) and all(c["converged"] for c in info["calls"][-1:])
                if not info["converged"]:
                    note = (tr("最大ステップ数までに構造緩和が収束しませんでした．",
                               "The geometry optimization did not converge within the maximum number of steps.") if info["error"] and "not converged" in info["error"]
                            else tr("構造緩和の途中でエラーが起きました．", "An error occurred during the geometry optimization."))
                    emit("log", text=f"relaxed point {i + 1}: {info['error']}")
            if conv:
                prev = X.copy()
        q_meas = geomove.measure(X, type_, atoms)
        p = {"index": i, "q": float(v), "q_measured": float(q_meas), "e_tot_ha": e, "e_tot_ev": e * HARTREE_TO_EV,
             "converged": conv, "coords": _coords_json(X)}
        if type_ == "bond":
            p["r"] = float(v)
        if relaxed:
            p["n_grad"] = n_grad
        if note:
            p["note"] = note
        points.append(p)
        emit("scan_point", **p)
        emit("progress", fraction=(i + 1) / n,
             text=tr(f"点 {i + 1}/{n}: {txt}，E = {e * HARTREE_TO_EV:.4f} eV{'' if conv else '（未収束）'}",
                     f"Point {i + 1}/{n}: {txt}, E = {e * HARTREE_TO_EV:.4f} eV{'' if conv else ' (not converged)'}"))
    s = settings
    clabel = geomove.label(symbols, type_, atoms)
    sep = tr("，", ", ")        # the page looks for the first one (panel-scan.js scanLabel)
    label = (f"{options.theory_label(s)} / {options.basis_label(s['basis'])}{sep}{geomove.NAMES[type_]} {clabel}{sep}"
             + (tr("緩和", "relaxed") if relaxed else tr("固定", "rigid")))
    if s["charge"]:
        label += tr(f"，電荷 {s['charge']:+d}", f", charge {s['charge']:+d}")
    if s["spin"]:
        label += f"{sep}2S = {s['spin']}"
    out = {"label": label, "settings": dict(s), "method_label": options.method_label(s),
           "theory_label": options.theory_label(s), "atoms": list(symbols),
           "coordinate": {"type": type_, "atoms": atoms, "label": clabel, "unit": unit,
                          "name": str(geomove.NAMES[type_])},
           "mode": "relaxed" if relaxed else "rigid", "q_current": float(q0),
           "points": points, "timing_s": round(time.perf_counter() - t0, 3)}
    out.update(scan_extrema(points))
    if type_ == "bond":
        out["r_current"] = float(q0)
    return out


def scan_extrema(points):
    """``minimum``, ``maximum`` (index, q, energies) and ``barrier`` (max - min) of the converged points."""
    good = [p for p in points if p["converged"]]
    if not good:
        return {"minimum": None, "maximum": None, "barrier": None}
    lo = min(good, key=lambda p: p["e_tot_ha"])
    hi = max(good, key=lambda p: p["e_tot_ha"])
    pick = lambda p: {k: p[k] for k in ("index", "q", "e_tot_ha", "e_tot_ev") if k in p} | (
        {"r": p["r"]} if "r" in p else {})
    de = hi["e_tot_ha"] - lo["e_tot_ha"]
    interior = 0 < hi["index"] < len(points) - 1
    return {"minimum": pick(lo), "maximum": pick(hi),
            "barrier": {"kjmol": de * HARTREE_TO_KJMOL, "ev": de * HARTREE_TO_EV, "ha": de,
                        "max_inside": bool(interior)}}


def diatomic_extras(sc, symbols, coords):
    """New fields of 0.3 for the 0.2.3 diatomic scan (results only gain fields)."""
    X = np.asarray(coords, float)
    sc["coordinate"] = {"type": "bond", "atoms": [0, 1], "label": geomove.label(symbols, "bond", [0, 1]),
                        "unit": "Å", "name": str(geomove.NAMES["bond"])}
    sc["mode"] = "rigid"
    sc["q_current"] = sc.get("r_current")
    for p in sc["points"]:
        p["q"] = p["r"]
        p["coords"] = _coords_json(calc.scan_geometry(X, p["r"]))
    ext = scan_extrema(sc["points"])
    sc["maximum"] = ext["maximum"]
    sc["barrier"] = ext["barrier"]
    return sc


# ========================================================== transition state

class _Stage:
    """Turn any unexpected error inside one stage of a job into a ReactionError with a specific message."""

    def __init__(self, code, message):
        self.code, self.message = code, message

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        if ev is None or isinstance(ev, (calc.CalcError, KeyboardInterrupt, SystemExit)):
            return False
        detail = f"{type(ev).__name__}: {str(ev)[:300]}"
        raise ReactionError(self.code, self.message, detail) from ev


ENV_HINT = Text("溶媒や分散補正を使っているときは，それを外して同じ計算ができるか試すと原因がわかります．",
                "To find the cause, try whether the same calculation works without the solvent or the dispersion correction.")


def _env_note(settings):
    """'（溶媒 水，分散補正 D3(BJ)）' / ' (solvent water, …)' when an environment setting is active, else ''."""
    parts = []
    sv = settings.get("solvent")
    if sv and sv != "none":
        parts.append(tr(f"溶媒 {sv}", f"solvent {sv}"))
    dp = settings.get("dispersion")
    if dp and dp != "none":
        parts.append(tr(f"分散補正 {dp}", f"dispersion correction {dp}"))
    return tr(f"（{'，'.join(parts)}）", f" ({', '.join(parts)})") if parts else ""


TS_NOTE = Text("遷移状態：虚数振動数が 1 本（{v}）あり，その振動の向きが反応座標です．"
               "「反応経路」タブの「反応経路（IRC）をたどる」で，両側の谷へ下る道をたどれます．",
               "Transition state: there is exactly one imaginary frequency ({v}), and the direction of that vibration is the "
               'reaction coordinate. "Follow the reaction path (IRC)" in the "Reaction path" tab follows the way down into the '
               "valleys on both sides.")


STATIONARY_GMAX = 4.5e-4    # Hartree/Bohr: geomeTRIC's default convergence_gmax (the optimisation threshold)


def annotate_stationarity(vib, mf, emit=_noop):
    """Called by ``calc.vibration`` (stage SC): with imaginary modes, compute the gradient and say what is true.

    Stationary (max|g| < STATIONARY_GMAX, the optimiser threshold): one imaginary mode = a TS, ≥ 2 = a higher-order
    saddle. Not stationary: the frequencies have no strict meaning there (no TS / saddle claim)."""
    if not vib.get("has_imaginary"):
        return
    g = np.asarray(mf.nuc_grad_method().kernel(), float)
    gmax = float(np.abs(g).max())
    n_im = _n_imaginary(vib)
    stationary = gmax < STATIONARY_GMAX
    vib["grad_max_au"] = gmax
    vib["stationary"] = stationary
    emit("log", text=f"vibration: max|gradient| = {gmax:.2e} Ha/Bohr, stationary = {stationary}")
    note = vib.get("note") or ""
    text, generic = _imaginary_text(vib), calc.imaginary_note(n_im)
    vib["note"] = note.replace(generic, text, 1) if generic in note else (text + (" " + note if note else ""))


def _n_imaginary(vib):
    return sum(1 for m in vib.get("modes") or [] if m.get("freq_cm", 0) < 0)


def _imaginary_text(vib):
    """What ``annotate_stationarity`` writes instead of ``calc.imaginary_note`` (current language)."""
    n_im, gmax, stationary = _n_imaginary(vib), vib["grad_max_au"], vib["stationary"]
    if stationary and n_im == 1:
        return tr("虚数振動数が 1 個あります（負の値で表示）．勾配がほぼ 0 の停留点なので，遷移状態（反応の峠）です："
                  "その振動の向きが反応座標です．「⑦ 遷移状態の探索」で確かめると，「⑧ 反応経路（IRC）」で両側の谷へたどれます．"
                  "極小の振動を調べたいときは，構造緩和をしてください．",
                  "There is 1 imaginary frequency (shown as a negative value). This is a stationary point (the gradient is "
                  "almost 0), so it is a transition state (the top of the barrier of the reaction): the direction of that vibration is "
                  'the reaction coordinate. Once "⑦ Transition-state search" has confirmed it, "⑧ Reaction path (IRC)" can follow '
                  "the path into the valleys on both sides. To study the vibrations of a minimum, run a geometry optimization first.")
    elif stationary:
        return tr(f"虚数振動数が {n_im} 個あります（負の値で表示）．勾配がほぼ 0 の停留点ですが，エネルギー極小でも"
                  "遷移状態でもありません（高次の鞍点）．先に構造緩和をしてから振動解析をしてください．",
                  f"There are {n_im} imaginary frequencies (shown as negative values). This is a stationary point (the gradient is "
                  "almost 0), but neither an energy minimum nor a transition state (it is a higher-order saddle point). Before the "
                  "vibrational analysis, run a geometry optimization first.")
    else:
        return tr(f"虚数振動数が {n_im} 個あります（負の値で表示）．ただしこの構造は停留点ではありません"
                  f"（勾配の最大 {gmax:.1e} Hartree/Bohr）．停留点でない構造の振動数には厳密な意味がなく，"
                  "遷移状態かどうかもわかりません．先に構造緩和をするか，「⑦ 遷移状態の探索」をしてください．",
                  f"There {plural(n_im, 'is', 'are')} {n_im} imaginary {plural(n_im, 'frequency', 'frequencies')} (shown as "
                  f"{plural(n_im, 'a negative value', 'negative values')}). However, this structure is not a stationary point "
                  f"(largest gradient {gmax:.1e} Hartree/Bohr). The frequencies of such a structure have no strict meaning, and "
                  'they do not tell whether it is a transition state. Run a geometry optimization or "⑦ Transition-state search" first.')


def _ts_vibration_note(vib, imag):
    """The vibration note of a verified TS: replace the generic imaginary-frequency sentence."""
    if vib.get("stationary") is False:
        return       # geomeTRIC stopped away from a stationary point: keep the true sentence
    rest = (vib.get("note") or "").replace(calc.imaginary_note(_n_imaginary(vib)), "")
    if "stationary" in vib:
        rest = rest.replace(_imaginary_text(vib), "")
    rest = rest.strip()
    vib["note"] = (str(TS_NOTE).format(v=f"{abs(imag):.0f}i cm⁻¹") + (" " + rest if rest else "")).strip()
    vib["ts_verified"] = True


def ts_verdict(freqs):
    """('ts' | 'minimum' | 'higher_order', imaginary frequencies (cm^-1, negative), small imaginary)."""
    f = np.asarray(freqs, float)
    imag = [float(x) for x in f if x < -IMAG_THRESHOLD_CM]
    small = [float(x) for x in f if -IMAG_THRESHOLD_CM <= x < 0]
    if len(imag) == 1:
        return "ts", imag, small
    if not imag:
        return "minimum", imag, small
    return "higher_order", imag, small


VERDICT_TEXT = {
    "ts": Text("遷移状態です．虚数振動数がちょうど 1 つ（{v}）あり，その振動の向きが反応座標です．",
               "This is a transition state. It has exactly one imaginary frequency ({v}), and the direction of that vibration "
               "is the reaction coordinate."),
    "minimum": Text("極小に落ちました（虚数振動数がありません）．初期構造が反応物か生成物に近すぎた可能性があります．"
                    "緩和走査で最高点の構造を作り，そこから探索してください．",
                    "The search ended in a minimum (there is no imaginary frequency). The initial structure may have been too close "
                    "to the reactant or the product. Make the structure of the highest point with a relaxed scan and start the "
                    "search from there."),
    "higher_order": Text("高次の鞍点です（虚数振動数が {n} 個）．遷移状態ではありません．"
                         "構造を少し変えるか，緩和走査の最高点から探索し直してください．",
                         "This is a higher-order saddle point ({n} imaginary frequencies), not a transition state. "
                         "Change the structure a little, or search again from the highest point of a relaxed scan."),
}


def ts_search(symbols, coords, settings, tolerance=0.1, max_steps=100, emit=_noop):
    """Transition-state search. Returns {ts, final: {coords, point_group, sym}, scf, arrays, vibration}."""
    from . import symmetry
    _check_mean_field(settings, tr("遷移状態の探索", "The transition-state search"))
    if len(symbols) < 3:
        raise ReactionError("needs_polyatomic", tr("遷移状態の探索には原子が 3 個以上必要です．",
                                                   "The transition-state search needs at least 3 atoms."))
    t0 = time.perf_counter()
    X0 = np.asarray(coords, float)
    masses = _masses(symbols)
    mol = calc.build_mol(symbols, X0, settings)
    mf = calc.make_mf(mol, settings)
    emit("stage", text=tr(f"初期構造の SCF を計算中…（{options.method_label(settings)}/{settings['basis']}）",
                          f"Running the SCF of the initial structure… ({options.method_label(settings)}/{settings['basis']})"))
    env = _env_note(settings)
    with _Stage("ts_scf_failed", tr(f"初期構造の SCF でエラーが起きました{env}．構造，電荷，スピンを確認してください．{ENV_HINT if env else ''}",
                                    f"An error occurred in the SCF of the initial structure{env}. Check the structure, "
                                    f"the charge and the spin. {ENV_HINT if env else ''}")):
        calc.run_scf(mf, emit, label="TS guess SCF")
    e_guess = float(mf.e_tot)
    emit("stage", text=tr("初期構造のヘッセ行列（エネルギーの 2 階微分）を計算中…",
                          "Calculating the Hessian of the initial structure (second derivatives of the energy)…"))
    emit("progress", fraction=0.05, text=tr("初期構造のヘッセ行列を計算中", "Calculating the Hessian of the initial structure"))
    th = time.perf_counter()
    with _Stage("ts_hessian_failed", tr(f"初期構造のヘッセ行列（2 階微分）を計算できませんでした{env}．{ENV_HINT if env else '構造を確認してください．'}",
                                        f"The Hessian (second derivatives) of the initial structure could not be "
                                        f"calculated{env}. {ENV_HINT if env else 'Check the structure.'}")):
        H0 = hessian_matrix(mf)
        f0, _ = harmonic(mol, H0)
    t_h0 = time.perf_counter() - th
    n_neg = int(np.sum(f0 < -IMAG_THRESHOLD_CM))
    guess = {"n_negative": n_neg, "lowest_cm": float(f0[0]) if len(f0) else None, "e_tot_ha": e_guess,
             "hessian_s": round(t_h0, 3), "warning": ""}
    emit("log", text=f"guess Hessian: {n_neg} negative eigenvalue(s), lowest frequency {guess['lowest_cm']:.1f} cm-1 ({t_h0:.2f} s)")
    if n_neg == 0:
        guess["warning"] = tr("初期構造のヘッセ行列に負の固有値がありません（虚数振動数 0 個）．この構造は遷移状態から遠いかもしれません．"
                              "探索は続けますが，極小に落ちることがあります．緩和走査の最高点の構造から始めるのがおすすめです．",
                              "The Hessian of the initial structure has no negative eigenvalue (no imaginary frequency). This structure "
                              "may be far from the transition state. The search goes on, but it may end in a minimum. It is better to "
                              "start from the structure of the highest point of a relaxed scan.")
        emit("stage", text=guess["warning"])
    steps = []

    def on_call(c):
        Xs = align_to(c["coords"], X0, masses)
        step = {"step": len(steps), "energy_ha": c["energy"], "energy_ev": c["energy"] * HARTREE_TO_EV,
                "grad_max": c["grad_max"], "grad_rms": c["grad_rms"], "coords": _coords_json(Xs)}
        steps.append(step)
        emit("geom_step", **step)
        emit("progress", fraction=min(0.85, 0.1 + 0.75 * len(steps) / max(max_steps, 1)),
             text=tr(f"ステップ {len(steps)}: E = {step['energy_ev']:.4f} eV，勾配の最大値 {step['grad_max']:.2e} Ha/Bohr",
                     f"Step {len(steps)}: E = {step['energy_ev']:.4f} eV, largest gradient {step['grad_max']:.2e} Ha/Bohr"))

    emit("stage", text=tr("遷移状態を探索中（geomeTRIC，transition=True，座標系 DLC）…",
                          "Searching for the transition state (geomeTRIC, transition=True, DLC coordinates)…"))
    prog, info = run_geometric(mf, emit=emit, on_call=on_call, transition=True, coordsys="dlc",
                               hessian_matrix=H0, maxiter=int(max_steps))
    if info["final"] is None:
        raise ReactionError("ts_failed", tr(f"遷移状態の探索（geomeTRIC）が最初のステップで止まりました{env}．"
                                               f"初期構造を確認してください．{ENV_HINT if env else ''}",
                                               f"The transition-state search (geomeTRIC) stopped at the first step{env}. "
                                               f"Check the initial structure. {ENV_HINT if env else ''}"), str(info["error"]))
    Xf = align_to(info["final"], X0, masses)
    tol = min(float(tolerance), 0.01)
    emit("stage", text=tr("見つかった構造の点群を判定しています（原子は動かしません）…",
                          "Determining the point group of the structure found (the atoms are not moved)…"))
    working, pg, sym = symmetry.analyze(symbols, Xf, tol, False)
    emit("log", text=f"TS structure: point group {pg['schoenflies']} (tolerance {pg['tolerance']:g} A, not symmetrised)")
    # final frequencies: the app's own vibration route (③), nothing patched on the mean-field object
    with _Stage("ts_frequency_failed", tr(f"見つかった構造の振動数（ヘッセ行列）を計算できませんでした{env}．"
                                          f"探索は終わっていますが，遷移状態かどうか確かめられません．{ENV_HINT if env else ''}",
                                          f"The frequencies (Hessian) of the structure found could not be calculated{env}. The search "
                                          f"has finished, but it cannot be checked whether this is a transition state. {ENV_HINT if env else ''}")):
        scf_res, arrays, vib = calc.vibration(symbols, working, settings, sym, emit)
    freqs = [m["freq_cm"] for m in vib["modes"]]
    verdict, imag, small = ts_verdict(freqs)
    msg = str(VERDICT_TEXT[verdict]).format(v=f"{abs(imag[0]):.0f}i cm⁻¹" if imag else "", n=len(imag))
    if not info["converged"]:
        msg = (tr("最大ステップ数までに探索が収束しませんでした．最後の構造の振動数で判定しています．",
                  "The search did not converge within the maximum number of steps. The verdict is based on the frequencies of the last structure. ")
               if info["error"] and "not converged" in info["error"]
               else tr("探索の途中でエラーが起きました．最後の構造の振動数で判定しています．",
                       "An error occurred during the search. The verdict is based on the frequencies of the last structure. ")) + msg
    if small:
        msg += tr(f"（ほかに {len(small)} 個のごく小さい虚数振動数（{IMAG_THRESHOLD_CM:.0f} cm⁻¹ 未満）があります．数値誤差とみなしました．）",
                  f" (There {plural(len(small), 'is', 'are')} also {len(small)} very small imaginary "
                  f"{plural(len(small), 'frequency', 'frequencies')}, below {IMAG_THRESHOLD_CM:.0f} cm⁻¹, taken as "
                  f"numerical error.)")
    if verdict == "ts" and guess["n_negative"] == 0:
        msg += tr("（初期構造には負の固有値がありませんでしたが，遷移状態に到達しました．）",
                  " (The initial structure had no negative eigenvalue, but the search reached the transition state.)")
    ts = {"converged": bool(info["converged"]), "verdict": verdict, "message": msg,
          "n_imag": len(imag), "imag_cm": imag[0] if imag else None, "imag_all_cm": imag,
          "small_imag_cm": small,
          "e_tot_ha": scf_res["e_tot_ha"], "e_tot_ev": scf_res["e_tot_ev"],
          "e_guess_ha": e_guess, "e_guess_ev": e_guess * HARTREE_TO_EV,
          "steps": [{k: v for k, v in s.items() if k != "coords"} for s in steps],
          "n_steps": len(prog.xyzs) if prog is not None else len(steps), "n_gradients": len(steps),
          "guess": guess, "settings": dict(settings), "method_label": scf_res["method_label"],
          "point_group": pg["schoenflies"], "max_steps": int(max_steps),
          "geometric_error": info["error"] or "", "timing_s": round(time.perf_counter() - t0, 3)}
    if not scf_res.get("converged", True):
        ts["message"] += tr("（最後の SCF が収束していません．振動数は信頼できません．）",
                            " (The last SCF did not converge. The frequencies are not reliable.)")
    if verdict == "ts":
        _ts_vibration_note(vib, imag[0])
    emit("log", text=f"TS search: verdict {verdict}, imaginary {imag}, E = {scf_res['e_tot_ha']:.10f} Ha, "
                     f"{len(steps)} gradients, converged = {info['converged']}")
    return {"ts": ts, "final": {"coords": working, "point_group": localize(pg), "sym": sym}, "scf": scf_res,
            "arrays": arrays, "vibration": vib}


# ====================================================================== IRC

def _bond_set(symbols, X):
    bonds, _ = xyzio.bonds_and_angles(list(symbols), X)
    return {(b["i"], b["j"]) for b in bonds}


def _pair_dist(X, i, j):
    return float(np.linalg.norm(X[i] - X[j]))


IRC_SCF_CONV_TOL = 1e-11     # tighter than PySCF's 1e-9: gradient noise made DFT IRCs stall (Fixes 1, F2)
STALL_STEPS = 4              # consecutive gradients without a real move = a stuck direction
STALL_DISP_ANG = 5e-5        # "no real move": every atom moves less than this (Å) ...
STALL_GRAD_MIN = 3e-4        # ... while the gradient is still clearly non-zero (Hartree/Bohr; not a minimum)
FINISH_OPT_STEPS = 100       # a stuck direction is finished by an ordinary optimisation from its last frame


class _Stalled(Exception):
    pass


def _angle_deg(X, i, j, k):
    return float(geomove.measure(X, "angle", [i, j, k]))


def _dihedral_deg(X, i, j, k, l):
    try:
        return float(geomove.measure(X, "dihedral", [i, j, k, l]))
    except Exception:  # noqa: BLE001  (collinear atoms)
        return float("nan")


def _internal_candidates(symbols, Xts, bonds):
    """Angles i-j-k and dihedrals i-j-k-l along the bonds of the TS (0-based)."""
    n = len(symbols)
    nb = [[] for _ in range(n)]
    for i, j in bonds:
        nb[i].append(j)
        nb[j].append(i)
    angles, dihedrals = set(), set()
    for j in range(n):
        for a in nb[j]:
            for c in nb[j]:
                if a < c:
                    angles.add((a, j, c))
    for j, k in bonds:
        for i in nb[j]:
            for l in nb[k]:
                if len({i, j, k, l}) == 4:
                    t = (i, j, k, l) if i < l else (l, k, j, i)
                    dihedrals.add(t)
    return sorted(angles), sorted(dihedrals)


def downhill_frames(e_start, frames, converged):
    """Frames of the optimisation that finishes a stalled IRC side, as they enter the path.

    An ordinary optimisation is free to step uphill on its way to the minimum. On Windows such a frame was
    once 0.056 Ha above the transition state (HCN <-> HNC in water) and appeared as a point of the path.
    The path therefore keeps only the frames (X, E) that lie below the frame kept before them, starting
    from ``e_start`` (the last IRC frame). If the optimisation converged, its last frame is the end of the
    side and is always kept; frames kept before it that are not above it are dropped.
    """
    seq = [(X, float(e)) for X, e in frames]
    body = seq[:-1] if (converged and seq) else seq
    kept, ref = [], float(e_start)
    for X, e in body:
        if e < ref - 1e-9:
            kept.append((X, e))
            ref = e
    if converged and seq:
        while kept and kept[-1][1] <= seq[-1][1]:
            kept.pop()
        kept.append(seq[-1])
    return kept


def irc(symbols, coords, settings, hessian=None, mode=None, max_steps=150, step=0.1, emit=_noop):
    """IRC from a TS (``coords`` = the working geometry), one geomeTRIC run per direction.

    ``hessian``: analytic Hessian at the TS (computed here through the app's Hessian route if None);
    ``mode``: Cartesian displacements of the imaginary mode (positive phase = end B).
    A direction that stalls (``STALL_STEPS`` gradients without moving) or does not finish keeps
    the frames computed so far and is marked incomplete; the other direction is kept as it is.
    """
    _check_mean_field(settings, tr("反応経路（IRC）の計算", "The reaction path (IRC)"))
    t0 = time.perf_counter()
    env = _env_note(settings)
    X_ts = np.asarray(coords, float)
    masses = _masses(symbols)
    mol = calc.build_mol(symbols, X_ts, settings)
    mf = calc.make_mf(mol, settings)
    mf.conv_tol = min(float(getattr(mf, "conv_tol", 1e-9)), IRC_SCF_CONV_TOL)
    emit("stage", text=tr("遷移状態の SCF を計算中…", "Running the SCF of the transition state…"))
    with _Stage("irc_scf_failed", tr(f"遷移状態の SCF でエラーが起きました{env}．{ENV_HINT if env else '構造と計算条件を確認してください．'}",
                                     f"An error occurred in the SCF of the transition state{env}. "
                                     f"{ENV_HINT if env else 'Check the structure and the calculation settings.'}")):
        calc.run_scf(mf, emit, label="IRC: TS SCF")
    e_ts = float(mf.e_tot)
    if hessian is None or np.asarray(hessian).shape != (len(symbols), len(symbols), 3, 3):
        emit("stage", text=tr("遷移状態のヘッセ行列を計算中…", "Calculating the Hessian of the transition state…"))
        with _Stage("irc_hessian_failed", tr(f"遷移状態のヘッセ行列（2 階微分）を計算できませんでした{env}．{ENV_HINT if env else ''}",
                                             f"The Hessian (second derivatives) of the transition state could not be "
                                             f"calculated{env}. {ENV_HINT if env else ''}")):
            hessian = hessian_matrix(mf)
    if mode is None:
        f, modes = harmonic(mol, hessian)
        mode = modes[0]
    mode = np.asarray(mode, float).reshape(-1, 3)
    n_all = []
    sides = {}
    for d_i, direction in enumerate(("forward", "backward")):
        calls = []
        last = {"X": None, "still": 0}

        def on_call(c, calls=calls, last=last, d_i=d_i):
            calls.append(c)
            n_all.append(c)
            Xs = align_to(c["coords"], X_ts, masses)
            k = len(n_all)
            de = (c["energy"] - e_ts) * HARTREE_TO_KJMOL
            emit("geom_step", step=k - 1, energy_ha=c["energy"], energy_ev=c["energy"] * HARTREE_TO_EV,
                 grad_max=c["grad_max"], grad_rms=c["grad_rms"], coords=_coords_json(Xs))
            emit("progress", fraction=min(0.95, (d_i + min(1.0, len(calls) / max(max_steps, 1))) / 2.0),
                 text=tr(f"勾配 {k} 回目（{'1 つ目' if d_i == 0 else '2 つ目'}の向き）: E − E(TS) = {de:.1f} kJ/mol",
                         f"Gradient {k} ({'first' if d_i == 0 else 'second'} direction): E − E(TS) = {de:.1f} kJ/mol"))
            if last["X"] is not None and np.max(np.abs(c["coords"] - last["X"])) < STALL_DISP_ANG \
                    and c["grad_max"] > STALL_GRAD_MIN:
                last["still"] += 1
            else:
                last["still"] = 0
            last["X"] = c["coords"]
            if last["still"] >= STALL_STEPS:
                raise _Stalled(f"no move for {STALL_STEPS} gradients")

        emit("stage", text=tr(f"反応経路（IRC）を{'1 つ目' if d_i == 0 else '2 つ目'}の向きにたどっています（geomeTRIC）…",
                              f"Following the reaction path (IRC) in the {'first' if d_i == 0 else 'second'} direction (geomeTRIC)…"))
        prog, info = run_geometric(mf, emit=emit, on_call=on_call, irc=True, irc_direction=direction,
                                   hessian_matrix=hessian, maxiter=int(max_steps), trust=float(step),
                                   tmax=float(step), prebuild_topology=True)
        err = info["error"] or ""
        stalled = "_Stalled" in err or "no move for" in err
        if prog is not None and len(getattr(prog, "xyzs", [])) >= 2:
            fr = [np.asarray(x, float) for x in prog.xyzs]
            en = [float(e) for e in prog.qm_energies]
            complete = bool(info["converged"])
        else:
            # frames from the gradients: keep the moves downhill from the TS, drop repeats
            fr, en = [X_ts.copy()], [e_ts]
            for c in calls:
                X = np.asarray(c["coords"], float)
                if mw_distance(align_to(X, fr[-1], masses), fr[-1], masses) < 1e-3:
                    continue
                if c["energy"] > en[-1] + 1e-6:
                    break               # an uphill jump (the stuck part): stop the path here
                fr.append(X)
                en.append(float(c["energy"]))
            complete = False
        if stalled:
            reason = "stalled"
        elif complete:
            reason = ""
        elif "not converged" in err:
            reason = "max_steps"
        else:
            reason = "error"
        flags = []
        for e in en:
            c = next((c for c in calls if c["energy"] == e), None)
            flags.append(None if c is None else any("Switching to optimization" in p for p in c["phase"]))
        if len(fr) > 1 and mw_distance(align_to(fr[-1], X_ts, masses), X_ts, masses) < \
                mw_distance(align_to(fr[0], X_ts, masses), X_ts, masses):
            fr, en, flags = fr[::-1], en[::-1], flags[::-1]
        n_grad = len(calls)
        finished = False
        first_reason = reason
        if not complete and reason in ("stalled", "max_steps") and len(fr) >= 2:
            # geomeTRIC's IRC creeps with tiny steps near some ends (seen for B3LYP-D3(BJ) HCN, Fixes 1):
            # finish this side with an ordinary optimisation from the last frame (orange points)
            emit("stage", text=tr(f"{'1 つ目' if d_i == 0 else '2 つ目'}の向きの IRC が"
                                  f"{'進まなくなった' if reason == 'stalled' else '最大ステップ数に達した'}ので，"
                                  "その先を普通の構造緩和で求めています…",
                                  f"The IRC in the {'first' if d_i == 0 else 'second'} direction "
                                  f"{'stopped advancing' if reason == 'stalled' else 'reached the maximum number of steps'}; "
                                  "the rest is found with an ordinary geometry optimization…"))
            emit("log", text=f"IRC {direction}: {reason} after {len(calls)} gradients; finishing with an optimisation")
            mol_e = calc.build_mol(symbols, fr[-1], settings)
            mf_e = calc.make_mf(mol_e, settings)
            mf_e.conv_tol = mf.conv_tol
            ocalls = []
            try:
                with _Stage("irc_finish_failed", tr("IRC の端の構造緩和でエラーが起きました．",
                                                    "An error occurred in the geometry optimization at the end of the IRC.")):
                    calc.run_scf(mf_e, emit, label="IRC end SCF")
                    p2, inf2 = run_geometric(mf_e, emit=emit, on_call=lambda c: (ocalls.append(c), n_all.append(c)),
                                             maxiter=FINISH_OPT_STEPS)
            except ReactionError as exc:
                p2, inf2 = None, {"converged": False, "error": f"{exc.message} {exc.detail or ''}"}
            n_grad += len(ocalls)
            if p2 is not None and len(getattr(p2, "xyzs", [])) >= 2:
                for X2, e2 in downhill_frames(en[-1], list(zip(p2.xyzs[1:], p2.qm_energies[1:])),
                                              bool(inf2.get("converged"))):
                    fr.append(np.asarray(X2, float))
                    en.append(float(e2))
                    flags.append(True)
            if inf2.get("converged"):
                finished, complete, reason = True, True, ""
            else:
                err += f"; finishing optimisation: {inf2.get('error')}"
        sides[direction] = {"frames": fr, "energies": en, "flags": flags, "complete": complete, "reason": reason,
                            "error": err, "n_gradients": n_grad, "finished_by_opt": finished,
                            "finish_reason": first_reason if finished else ""}
        if d_i == 0:
            # kept by the server if the job is cancelled during the second direction (Fixes 2, R3)
            emit("irc_side", direction=direction, side=_side_json(sides[direction]), e_ts=e_ts,
                 coords_ts=_coords_json(X_ts), mode=np.asarray(mode, float).round(10).tolist(),
                 n_gradients=len(n_all), conv_tol=float(mf.conv_tol), max_steps=int(max_steps), step=float(step))
        emit("log", text=f"IRC {direction}: {len(fr)} frames, {len(calls)} gradients, complete = {complete}"
                         f"{', ' + reason if reason else ''}")
    return _assemble_irc(symbols, X_ts, e_ts, mode, sides, settings, max_steps, step, float(mf.conv_tol),
                         len(n_all), t0, env, emit)


def _side_json(sd):
    return {"frames": [_coords_json(X) for X in sd["frames"]], "energies": [float(e) for e in sd["energies"]],
            "flags": list(sd["flags"]), "complete": bool(sd["complete"]), "reason": sd["reason"],
            "error": sd["error"], "n_gradients": int(sd["n_gradients"]),
            "finished_by_opt": bool(sd.get("finished_by_opt")), "finish_reason": sd.get("finish_reason", "")}


def irc_from_cancelled(symbols, settings, ev):
    """IRC result from the ``irc_side`` event of a job cancelled during its second direction: the finished
    side as computed, the other side marked 「片側のみ（取り消し）」 (only the TS frame)."""
    X_ts = np.asarray(ev["coords_ts"], float)
    e_ts = float(ev["e_ts"])
    sd = dict(ev["side"])
    sd["frames"] = [np.asarray(X, float) for X in sd["frames"]]
    other = {"frames": [X_ts.copy()], "energies": [e_ts], "flags": [False], "complete": False,
             "reason": "cancelled", "error": "", "n_gradients": 0, "finished_by_opt": False, "finish_reason": ""}
    sides = {ev["direction"]: sd, ("backward" if ev["direction"] == "forward" else "forward"): other}
    return _assemble_irc(symbols, X_ts, e_ts, np.asarray(ev["mode"], float), sides, settings,
                         ev.get("max_steps", 150), ev.get("step", 0.1), ev.get("conv_tol", IRC_SCF_CONV_TOL),
                         int(ev.get("n_gradients", sd["n_gradients"])), time.perf_counter(), _env_note(settings), _noop)


def _assemble_irc(symbols, X_ts, e_ts, mode, sides, settings, max_steps, step, conv_tol, n_grad_total, t0, env, emit):
    """Join the two sides into the IRC result (frames aligned outward from the TS, s, ends, tracked values)."""
    masses = _masses(symbols)
    mode = np.asarray(mode, float).reshape(-1, 3)
    # orient: the TS frame first in both lists
    for sd in sides.values():
        fr = sd["frames"]
        if len(fr) > 1 and mw_distance(align_to(fr[-1], X_ts, masses), X_ts, masses) < \
                mw_distance(align_to(fr[0], X_ts, masses), X_ts, masses):
            for key in ("frames", "energies", "flags"):
                sd[key] = sd[key][::-1]
    if all(len(sd["frames"]) < 2 for sd in sides.values()):
        raise ReactionError("irc_failed",
                            tr(f"反応経路（IRC）が遷移状態から 1 歩も進めませんでした{env}．"
                               "刻み（ステップの大きさ）を小さくするか，HF で同じ反応を試してください．"
                               "遷移状態の結果はそのまま使えます．",
                               f"The reaction path (IRC) could not take a single step from the transition state{env}. "
                               "Use a smaller step size, or try the same reaction with HF. "
                               "The result of the transition state can still be used. ") + (str(ENV_HINT) if env else ""),
                            "; ".join(sd["error"] for sd in sides.values() if sd["error"]))
    # which direction is end B (positive phase of the imaginary mode)
    def first_proj(sd):
        if len(sd["frames"]) < 2:
            return 0.0
        return float(np.sum((align_to(sd["frames"][1], X_ts, masses) - X_ts) * mode))
    fwd, bwd = sides["forward"], sides["backward"]
    if first_proj(fwd) - first_proj(bwd) >= 0:
        sideB, sideA = fwd, bwd
    else:
        sideB, sideA = bwd, fwd
    Xs = list(sideA["frames"][:0:-1]) + [X_ts] + list(sideB["frames"][1:])
    E = np.array(list(sideA["energies"][:0:-1]) + [e_ts] + list(sideB["energies"][1:]), float)
    flags = list(sideA["flags"][:0:-1]) + [False] + list(sideB["flags"][1:])
    k_ts = len(sideA["frames"]) - 1
    # align outward from the TS, consecutive frames, the TS frame = the working geometry
    Y = [None] * len(Xs)
    Y[k_ts] = X_ts.copy()
    for k in range(k_ts + 1, len(Xs)):
        Y[k] = align_to(Xs[k], Y[k - 1], masses)
    for k in range(k_ts - 1, -1, -1):
        Y[k] = align_to(Xs[k], Y[k + 1], masses)
    s = np.zeros(len(Y))
    for k in range(1, len(Y)):
        s[k] = s[k - 1] + mw_distance(Y[k], Y[k - 1], masses)
    s -= s[k_ts]
    eA, eB = float(E[0]), float(E[-1])
    e_ref = min(eA, eB)
    ref = "A" if eA <= eB else "B"
    pts = []
    for k in range(len(Y)):
        pts.append({"s": float(s[k]), "e_ha": float(E[k]), "e_ev": float(E[k] * HARTREE_TO_EV),
                    "e_rel_kjmol": float((E[k] - e_ref) * HARTREE_TO_KJMOL),
                    "e_rel_ts_kjmol": float((E[k] - E[k_ts]) * HARTREE_TO_KJMOL),
                    "relax": flags[k], "coords": _coords_json(Y[k])})
    b_ts = _bond_set(symbols, Y[k_ts])
    bA, bB = _bond_set(symbols, Y[0]), _bond_set(symbols, Y[-1])
    name = lambda i: f"{symbols[i]}{i + 1}"
    REASON = {"stalled": tr("その向きで計算が進まなくなりました（同じ点で止まりました）",
                            "The calculation in this direction stopped advancing (it stayed at the same point)"),
              "max_steps": tr(f"最大ステップ数（{int(max_steps)}）に達しました",
                              f"The maximum number of steps ({int(max_steps)}) was reached"),
              "error": tr("その向きの計算でエラーが起きました", "An error occurred in the calculation in this direction"),
              "cancelled": tr("計算を取り消したので，こちらの側はたどっていません（片側のみ）",
                              "The calculation was canceled, so this side was not followed (one side only)")}

    def end_info(tag, sd, Xe, ee, own, other):
        pairs = sorted({(i, j) for i in range(len(symbols)) for j in range(i + 1, len(symbols))}
                       & (b_ts | bA | bB))
        ch = sorted(({"i": i, "j": j, "label": f"{name(i)}–{name(j)}", "r_ts": _pair_dist(Y[k_ts], i, j),
                      "r_end": _pair_dist(Xe, i, j), "delta": _pair_dist(Xe, i, j) - _pair_dist(Y[k_ts], i, j)}
                     for i, j in pairs), key=lambda d: -abs(d["delta"]))[:3]
        only = [f"{name(i)}–{name(j)}" for i, j in sorted(own - other)]
        nfr = len(sd["frames"]) - 1
        return {"label": tr(f"端 {tag}", f"End {tag}"), "e_ha": ee, "e_ev": ee * HARTREE_TO_EV,
                "e_rel_ts_kjmol": (ee - float(E[k_ts])) * HARTREE_TO_KJMOL,
                "coords": _coords_json(Xe), "changes": ch, "bonds_only_here": only,
                "complete": bool(sd["complete"]), "reason": sd["reason"],
                "reason_text": "" if sd["complete"] else REASON.get(sd["reason"], ""),
                "n_frames": nfr, "n_gradients": sd["n_gradients"], "finished_by_opt": bool(sd.get("finished_by_opt")),
                "finish_reason": sd.get("finish_reason", ""),
                "relax_frames": int(sum(1 for f in sd["flags"] if f))}
    endA = end_info("A", sideA, Y[0], eA, bA, bB)
    endB = end_info("B", sideB, Y[-1], eB, bB, bA)
    # quantities that change most along the path: all atom pairs; angles and dihedrals along the TS bonds
    track = []
    for i in range(len(symbols)):
        for j in range(i + 1, len(symbols)):
            vals = [_pair_dist(Yk, i, j) for Yk in Y]
            track.append({"i": i, "j": j, "kind": "distance", "unit": "Å", "atoms": [i, j],
                          "label": f"{name(i)}–{name(j)}", "values": [round(v, 5) for v in vals],
                          "span": max(vals) - min(vals)})
    track = sorted(track, key=lambda d: -d["span"])[:3]
    angs, dihs = _internal_candidates(symbols, Y[k_ts], sorted(b_ts | bA | bB))
    track_ang = []
    for a in angs:
        vals = [_angle_deg(Yk, *a) for Yk in Y]
        track_ang.append({"kind": "angle", "unit": "°", "atoms": list(a), "label": "–".join(name(i) for i in a),
                          "values": [round(v, 3) for v in vals], "span": max(vals) - min(vals)})
    for d in dihs:
        raw = np.array([_dihedral_deg(Yk, *d) for Yk in Y])
        if not np.all(np.isfinite(raw)):
            continue
        vals = np.degrees(np.unwrap(np.radians(raw)))
        track_ang.append({"kind": "dihedral", "unit": "°", "atoms": list(d), "label": "–".join(name(i) for i in d),
                          "values": [round(float(v), 3) for v in vals], "span": float(vals.max() - vals.min())})
    track_ang = sorted(track_ang, key=lambda d: -d["span"])[:3]
    eTS = float(E[k_ts])
    fwd_b, rev_b, rxn = eTS - eA, eTS - eB, eB - eA
    known = any(f is not None for f in flags)
    complete = endA["complete"] and endB["complete"]
    if known and any(flags):
        note = tr("端の近くの橙色の点は IRC のあとの普通の構造緩和の点です．",
                  "The orange points near the ends belong to the ordinary geometry optimization after the IRC. ")
    else:
        note = ""
    if complete:
        note += tr("両端は IRC のあとに構造緩和で求めた極小です．", "Both ends are minima found by a geometry optimization after the IRC. ")
        fin = [e["label"] for e in (endA, endB) if e["finished_by_opt"]]
        for e in (endA, endB):
            if e["finished_by_opt"]:
                why = (tr("最大ステップ数に達した", "reached the maximum number of steps") if e["finish_reason"] == "max_steps"
                       else tr("途中で進まなくなった（同じ点で止まった）", "stopped advancing on the way (it stayed at the same point)"))
                note += tr(f"{e['label']} の側は IRC が{why}ので，その先を普通の構造緩和で求めました"
                           "（その部分は最急降下の道すじそのものではありません）．",
                           f"{e['label']}: the IRC {why}, so the rest was found with an ordinary geometry optimization "
                           "(that part is not the steepest-descent path itself). ")
    else:
        bad = [e for e in (endA, endB) if not e["complete"]]
        for e in bad:
            if e["reason"] == "cancelled":
                note += tr(f"{e['label']} の側は，計算を取り消したのでたどっていません（片側のみ）．",
                           f"{e['label']}: this side was not followed because the calculation was canceled (one side only). ")
            else:
                note += tr(f"{e['label']} の側は途中までです（{e['reason_text']}）．",
                           f"{e['label']}: this side is incomplete. {e['reason_text']}. ")
        note += tr("途中までの側の端は極小ではないので，その側の障壁と反応エネルギーは参考値です．",
                   "The end of an incomplete side is not a minimum, so the barrier on that side and the reaction energy "
                   "are only a rough guide. ")
        reasons = {e["reason"] for e in bad}
        if "stalled" in reasons or "error" in reasons:
            note += tr("計算が止まったときは，刻み（ステップの大きさ）を小さくしてもう一度たどってください．"
                       "DFT で起きるときは，同じ反応を HF で試すのも手です．",
                       "If the calculation got stuck, follow the path again with a smaller step size. "
                       "If this happens with DFT, you can also try the same reaction with HF. ")
        if "max_steps" in reasons:
            note += tr("最大ステップ数に達したときは，最大ステップ数を増やしてもう一度たどるか，途中の端の構造を「使う」で"
                       "作業構造にして構造緩和をし，その先を求めてください．",
                       "If the maximum number of steps was reached, follow the path again with more steps, or make the structure of "
                       'the incomplete end the working structure ("Use the structure of end …") and find the rest with a '
                       "geometry optimization. ")
        if "cancelled" in reasons:
            note += tr("両側をたどるには，もう一度「反応経路（IRC）をたどる」を実行してください．",
                       'To follow both sides, run "Follow the reaction path (IRC)" again. ')
        note += tr("遷移状態の結果はそのまま使えます．", "The result of the transition state can still be used.")
    out = {"points": pts, "ts_index": int(k_ts), "s_unit": "amu^1/2 Bohr",
           "e_ts_ha": eTS, "e_ts_ev": eTS * HARTREE_TO_EV,
           "barrier_forward_kjmol": fwd_b * HARTREE_TO_KJMOL, "barrier_forward_ev": fwd_b * HARTREE_TO_EV,
           "barrier_reverse_kjmol": rev_b * HARTREE_TO_KJMOL, "barrier_reverse_ev": rev_b * HARTREE_TO_EV,
           "reaction_kjmol": rxn * HARTREE_TO_KJMOL, "reaction_ev": rxn * HARTREE_TO_EV,
           "reference_end": ref, "ends": [endA, endB], "tracked": track, "tracked_angles": track_ang,
           "n_gradients": int(n_grad_total), "n_frames": len(pts), "converged": bool(complete), "complete": bool(complete),
           "relax_known": known, "max_steps": int(max_steps), "step": float(step),
           "scf_conv_tol": float(conv_tol),
           "settings": dict(settings), "method_label": options.method_label(settings),
           "note": note.strip(), "geometric_error": "; ".join(sd["error"] for sd in (sideA, sideB) if sd["error"]),
           "timing_s": round(time.perf_counter() - t0, 3)}
    emit("log", text=f"IRC: {len(pts)} frames, {int(n_grad_total)} gradients, complete = {complete}, barriers "
                     f"{out['barrier_forward_kjmol']:.1f} / {out['barrier_reverse_kjmol']:.1f} kJ/mol, s {s[0]:.2f} .. {s[-1]:.2f}")
    return out
