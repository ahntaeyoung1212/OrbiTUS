"""Feature module `excited` (OrbiTUS 0.3, stage SB part 1): excited states and UV-vis.

- Job kind ``excited`` (result key ``excited``; options ``nstates`` 1–30, ``triplet``,
  ``tda``). SCF through ``calc.make_mf`` (solvent and dispersion hooks apply), then
  CIS / TDHF / TDA / TDDFT (engine/excited.py). For HF and DFT the job also
  replaces the ScfResult (same calculation, as the vibration job does).
- ``GET /api/excited/cube?state=&which=hole|particle|density&points=``: cube of the
  leading natural transition orbitals or of the difference density of a state.
- Exports ``excited_csv`` (states), ``uvvis_csv`` (sticks + broadened curve;
  ``sigma_ev``, ``points``, ``e_min``, ``e_max``), ``excited_cube`` (the cube of the route).
- Estimate key ``excited`` (``/api/estimate`` body may carry ``excited: {nstates, tda, triplet}``).
"""

from __future__ import annotations

import collections
import os
import threading

from ..errors import ApiError
from ..i18n import tr
from ..jobkinds import JobKind, register
from ..registry import register_export, register_route
from ..engine import options

KIND = "excited"
_cube_cache: "collections.OrderedDict" = collections.OrderedDict()
_cube_lock = threading.Lock()
CUBE_CACHE = 8


# ------------------------------------------------------------------ options

def parse_options(opts, st):
    opts = opts or {}
    try:
        raw = opts.get("nstates", 10)
        n = int(raw)
        if isinstance(raw, float) and raw != n:
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr("状態の数は整数で指定してください．", "The number of states must be an integer."))
    if not 1 <= n <= 30:
        raise ApiError(400, "bad_options", tr("状態の数は 1 から 30 の間にしてください．",
                                               "The number of states must be between 1 and 30."))
    triplet = opts.get("triplet", False)
    if not isinstance(triplet, bool):
        raise ApiError(400, "bad_options", tr("triplet は true か false で指定してください．", "triplet must be true or false."))
    tda = opts.get("tda", None)
    if tda is not None and not isinstance(tda, bool):
        raise ApiError(400, "bad_options", tr("tda は true か false で指定してください．", "tda must be true or false."))
    kind = options.resolve_method(st)
    if triplet and kind == "unrestricted":
        raise ApiError(400, "bad_options",
                       tr("非制限法（UHF / UKS）では一重項・三重項を選べません（計算される状態には両方が含まれます）．"
                          "「一重項」のまま実行してください．",
                          "With an unrestricted method (UHF / UKS), singlet or triplet cannot be chosen (the calculated "
                          "states include both). Leave the choice at \"Singlet\" and run the calculation."))
    return {"nstates": n, "triplet": triplet, "tda": triplet if tda is None else tda}


def validate(app, structure, st, opts):
    if options.resolve_method(st) == "rohf":
        raise ApiError(400, "rohf_excited",
                       tr("制限開殻 (ROHF / ROKS) では励起状態を計算できません．計算方法を「自動」か「非制限」にするか，"
                          "閉殻の分子にしてください．",
                          "Excited states are not available with restricted open-shell (ROHF / ROKS). Set the method to "
                          "\"Automatic\" or \"Unrestricted\", or use a closed-shell molecule."))
    return parse_options(opts, st)


# ------------------------------------------------------------------ worker

def run(payload, emit):
    from ..engine import calc, excited
    try:
        res, store, scf_res, scf_arrays = excited.run(
            payload["symbols"], payload["coords"], payload["settings"], payload.get("sym") or {},
            payload.get("nstates", 10), payload.get("triplet", False), payload.get("tda"), emit)
    except calc.CalcError:
        raise
    except (RuntimeError, ArithmeticError, ValueError) as exc:
        # PySCF's TDHF/TDDFT eigen-solver fails when A − B is not positive definite (an unstable SCF
        # solution, e.g. UHF O2 / STO-3G); TDA has no such condition.
        if payload.get("tda") or "positive" not in str(exc) and "saddle" not in str(exc) and "potrf" not in str(exc):
            raise
        raise ApiError(400, "unstable_scf",
                       tr("基底状態の SCF 解が不安定なため，TDA を使わない計算（TDHF / TDDFT）では励起状態を求められませんでした．"
                          "「TDA（タム–ダンコフ近似）を使う」にチェックを入れて計算し直してください．",
                          "The SCF solution of the ground state is unstable, so the excited states could not be calculated "
                          "without TDA (TDHF / TDDFT). Check \"Use TDA (Tamm–Dancoff approximation)\" and run the "
                          "calculation again."), detail=str(exc)) from exc
    return {"excited": res, "store": store, "scf": scf_res, "arrays": scf_arrays,
            "set_scf": not options.is_correlated(payload["settings"])}


# ------------------------------------------------------------------ server

def apply(session, out, revision):
    scf = None
    if out.get("set_scf"):
        session.set_scf(out["scf"], out["arrays"], out["scf"]["settings"])
        scf = session.results["scf"]
    res = out["excited"]
    res["revision"] = session.revision
    session.results[KIND] = res
    session.store[KIND] = out["store"]
    with _cube_lock:
        _cube_cache.clear()
    return {"excited": res, "scf": scf}


def _current(app):
    s = app.require_structure()
    with s.lock:
        res = s.results.get(KIND)
        store = s.store.get(KIND)
    if not res or store is None or res.get("revision") != s.revision:
        raise ApiError(404, "no_result", tr("この構造の励起状態の結果がありません．先に ⑥ 励起状態を実行してください．",
                                             "There are no excited states for this structure. Run ⑥ Excited states first."))
    return s, res, store


def cube(app, q):
    """(text, info, file tag) of the cube asked for by ``q`` (state, which, points)."""
    from ..engine import calc, excited, orbitals
    s, res, store = _current(app)
    state = app._int(q.get("state"), "state")
    if not 1 <= state <= len(res["states"]):
        raise ApiError(400, "bad_options", tr(f"状態の番号 {state} は範囲外です（1–{len(res['states'])}）．",
                                               f"State number {state} is out of range (1–{len(res['states'])})."))
    which = str(q.get("which") or "hole")
    if which not in ("hole", "particle", "density"):
        raise ApiError(400, "bad_options", tr("which は hole，particle，density のどれかにしてください．",
                                               "which must be hole, particle or density."))
    points = app._points(q.get("points", 60))
    key = (id(store), res["revision"], state, which, points)
    with _cube_lock:
        if key in _cube_cache:
            _cube_cache.move_to_end(key)
            return _cube_cache[key]
    st = res["states"][state - 1]
    mol = calc.build_mol(store["symbols"], store["coords"], store["settings"])
    head = f"{s.structure['formula']} {res['method']} state {st['name']} {st.get('term') or ''} E = {st['energy_ev']:.4f} eV"
    if which == "density":
        D = excited.difference_density_matrix(store, state)
        text, info = excited.density_cube_text(mol, D, points, head + " difference density (excited - ground)")
    else:
        c, w, ch = excited.nto_coefficients(store, state, which)
        text, info = orbitals.cube_text(mol, c, points, head + f" {which} NTO (weight {w:.3f}, {ch})")
        info["weight"] = w
    tag = f"{st['name']}_{which}"
    out = (text, info, tag)
    with _cube_lock:
        _cube_cache[key] = out
        while len(_cube_cache) > CUBE_CACHE:
            _cube_cache.popitem(last=False)
    return out


def route_cube(app, q):
    text, _, _ = cube(app, q)
    return 200, (text.encode("utf-8"), "text/plain; charset=utf-8")


def export_excited_csv(app, body):
    from ..engine import excited
    s, res, _ = _current(app)
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-excited.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(excited.states_csv(res))
    return path


def export_uvvis_csv(app, body):
    from ..engine import excited
    s, res, _ = _current(app)
    try:
        sigma = float(body.get("sigma_ev", 0.3))
        points = int(body.get("points", 1200))
        e_min = body.get("e_min")
        e_max = body.get("e_max")
        e_min = None if e_min is None else float(e_min)
        e_max = None if e_max is None else float(e_max)
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr("sigma_ev，points，e_min，e_max は数値で指定してください．",
                                               "sigma_ev, points, e_min and e_max must be numbers."))
    if not 0.01 <= sigma <= 2.0:
        raise ApiError(400, "bad_options", tr("幅 σ は 0.01 から 2 eV の間にしてください．",
                                               "The width σ must be between 0.01 and 2 eV."))
    if not 50 <= points <= 20000:
        raise ApiError(400, "bad_options", tr("点の数は 50 から 20000 の間にしてください．",
                                               "The number of points must be between 50 and 20000."))
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-uvvis.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(excited.uvvis_csv(res, sigma, points, e_min, e_max))
    return path


def export_excited_cube(app, body):
    s = app.require_structure()
    text, _, tag = cube(app, {"state": body.get("state"), "which": body.get("which"),
                              "points": body.get("points", 80)})
    path = os.path.join(s.workspace_dir(), f"EXC_{tag}.cube")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


# ------------------------------------------------------------------ estimate

def estimate(ctx):
    from ..engine import excited
    req = ctx.get("request") or {}
    ex = req.get("excited") if isinstance(req.get("excited"), dict) else {}
    st = ctx["settings"]
    if options.resolve_method(st) == "rohf":
        return None
    try:
        n = max(1, min(30, int(ex.get("nstates", 10))))
    except (TypeError, ValueError, OverflowError):
        n = 10
    triplet = bool(ex.get("triplet", False))
    tda = ex.get("tda")
    tda = triplet if tda is None else bool(tda)
    raw = ctx.get("raw_times") or {}
    t_scf = raw.get("scf", 0.0)
    if options.is_correlated(st):   # HF reference only
        t_scf = options.estimate_times(ctx["nao"], ctx["natoms"], "hf", ctx["unrestricted"])["scf"] / options.SAFETY
    return excited.estimate_seconds(ctx["nao"], st, n, tda, ctx["unrestricted"], t_scf, natoms=ctx.get("natoms"))


register(JobKind(KIND, "orbitus.features.excited:run", validate=validate, apply=apply, result_key=KIND,
                 estimate_key=KIND))
register_route("GET", "/api/excited/cube", route_cube)
register_export("excited_csv", export_excited_csv)
register_export("uvvis_csv", export_uvvis_csv)
register_export("excited_cube", export_excited_cube)
options.register_estimate(KIND, estimate)
