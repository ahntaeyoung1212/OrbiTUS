"""Stage SC: scans of polyatomic molecules, transition-state search, IRC.

Job kinds ``tsearch`` (result ``ts``) and ``irc`` (result ``irc``, kept when the
geometry changes); the generalised ``scan`` (registered in ``features/core.py``,
which calls ``validate_scan_general`` / ``run_scan_general`` here when the
options carry a ``coordinate``); route ``POST /api/geometry/use``; exports
``irc_csv``, ``irc_xyz``, ``scan_xyz`` (and the extended ``scan_csv`` text);
estimates ``scan_relaxed``, ``tsearch``, ``irc`` (only when the estimate request
asks for them, see ``_estimate_wanted``).

Engine code lives in ``engine/reaction.py`` and ``engine/geomove.py`` (imported
inside the functions: this module is imported by the server and every worker).
"""

from __future__ import annotations

import os

from ..errors import ApiError
from ..i18n import tr
from ..jobkinds import JobKind, register
from ..registry import register_export, register_route

_M = "orbitus.features.reaction"

SCAN_LIMITS = {"bond": (0.3, 10.0), "angle": (1.0, 180.0), "dihedral": (-360.0, 360.0)}


def _f(v, what):
    import math
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr(f"{what}は数値で指定してください．", f"{what} must be a number."))
    if not math.isfinite(x):
        raise ApiError(400, "bad_options", tr(f"{what}は数値で指定してください．", f"{what} must be a number."))
    return x


def _int_opt(opts, key, default, lo, hi, what):
    v = opts.get(key, default)
    try:
        n = int(v)
        if isinstance(v, float) and v != n:
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr(f"{what}は整数で指定してください．", f"{what} must be an integer."))
    if not lo <= n <= hi:
        raise ApiError(400, "bad_options", tr(f"{what}は {lo} から {hi} の間にしてください．", f"{what} must be between {lo} and {hi}."))
    return n


def _mean_field_only(st, what):
    from ..engine import options
    if options.is_correlated(st):
        raise ApiError(400, "posthf_hessian",
                       tr(f"MP2 / CCSD / CCSD(T) では{what}はできません（このアプリでは HF と DFT だけ）．理論を HF か DFT にしてください．",
                          f"{what} is not available with MP2, CCSD or CCSD(T) (in this app only with HF and DFT). Set the "
                          f"theory to HF or DFT."))
    if options.resolve_method(st) == "rohf":
        raise ApiError(400, "rohf_hessian",
                       tr(f"制限開殻 (ROHF / ROKS) では{what}（解析的ヘシアン）ができません．計算方法を「自動」か「非制限」にしてください．",
                          f'{what} (it needs an analytic Hessian) is not available with a restricted open-shell '
                          f'calculation (ROHF / ROKS). Set the method to "Automatic" or "Unrestricted".'))


# ====================================================================== scan

def validate_scan_general(app, structure, st, opts):
    """Options {coordinate: {type, atoms}, start, stop, n_points, mode, max_steps} -> payload extras.

    A bond of a two-atom molecule goes through the 0.2.3 path (r_min / r_max), so
    the diatomic scan stays identical whatever the page sends."""
    from ..engine import geomove, options
    s = app.session
    c = opts.get("coordinate")
    if not isinstance(c, dict):
        raise ApiError(400, "bad_coordinate", tr("走査する座標（coordinate: {type, atoms}）を指定してください．",
                                                 "Give the coordinate to scan (coordinate: {type, atoms})."))
    type_ = c.get("type")
    try:
        atoms = geomove.check_atoms(len(s.symbols), type_, c.get("atoms") or [])
    except geomove.MoveError as e:
        raise ApiError(400, e.code, e.message)
    start = _f(opts.get("start"), tr("走査の始めの値", "The start value of the scan"))
    stop = _f(opts.get("stop"), tr("走査の終わりの値", "The end value of the scan"))
    n = _int_opt(opts, "n_points", 13, 3, 101, tr("点の数", "The number of points"))
    mode = str(opts.get("mode") or "rigid")
    if mode not in ("rigid", "relaxed"):
        raise ApiError(400, "bad_options", tr("走査の方法は「固定」（rigid）か「緩和」（relaxed）にしてください．",
                                              'The kind of scan must be "Rigid" (rigid) or "Relaxed" (relaxed).'))
    lo, hi = SCAN_LIMITS[type_]
    unit = geomove.UNITS[type_]
    if not (lo <= start <= hi and lo <= stop <= hi) or start == stop:
        raise ApiError(400, "bad_options",
                       tr(f"{geomove.NAMES[type_]}の範囲は {lo:g} {unit} から {hi:g} {unit} の間で，始めと終わりを別の値にしてください．",
                          f"The range of the {geomove.NAMES[type_]} must lie between {lo:g} {unit} and {hi:g} {unit}, "
                          f"with different values for the start and the end."))
    if type_ == "dihedral" and abs(stop - start) > 360.0:
        raise ApiError(400, "bad_options", tr("二面角の範囲は 360° 以内にしてください．",
                                              "The range of the dihedral angle must not be larger than 360°."))
    if len(s.symbols) == 2:
        # 0.2.3 path (both atoms move about the midpoint; identical numbers)
        return {"r_min": min(start, stop), "r_max": max(start, stop), "n_points": n}
    if mode == "relaxed" and options.is_correlated(st):
        raise ApiError(400, "posthf_relaxed",
                       tr("MP2 / CCSD / CCSD(T) では緩和走査はできません（構造緩和の勾配は HF と DFT だけ）．"
                          "「固定」にするか，理論を HF か DFT にしてください．",
                          "A relaxed scan is not available with MP2, CCSD or CCSD(T) (gradients for the geometry optimization "
                          'exist only for HF and DFT). Choose "Rigid", or set the theory to HF or DFT.'))
    # refuse what a rigid move cannot do (ring, not bonded inside one molecule, linear dihedral)
    try:
        geomove.set_coordinate(s.symbols, s.coords, type_, atoms, start)
    except geomove.MoveError as e:
        raise ApiError(400, e.code, e.message)
    max_steps = _int_opt(opts, "max_steps", 60, 1, 300, tr("1 点あたりの最大ステップ数", "The maximum number of steps per point"))
    from ..engine import reaction as rx
    return {"coordinate": {"type": type_, "atoms": atoms}, "values": rx.scan_values(type_, start, stop, n),
            "mode": mode, "max_steps": max_steps, "n_points": n}


def run_scan_general(payload, emit):
    from ..engine import reaction as rx
    sc = rx.scan_coordinate(payload["symbols"], payload["coords"], payload["settings"], payload["coordinate"],
                            payload["values"], payload["mode"], payload.get("max_steps", 60), emit)
    return {"scan": sc}


def scan_csv_text(scans):
    """CSV of the scans: the 0.2.3 columns when every scan is a diatomic bond scan, else extended."""
    old = all((sc.get("coordinate") or {}).get("type", "bond") == "bond" and len(sc.get("atoms") or [0, 0]) == 2
              for sc in scans)
    if old:
        lines = ["series,label,r_A,E_Ha,E_eV,converged"]
        for sc in scans:
            label = '"' + sc["label"].replace('"', '""') + '"'
            for p in sc["points"]:
                lines.append(f"{sc['id']},{label},{p['r']:.6f},{p['e_tot_ha']:.10f},{p['e_tot_ev']:.6f},"
                             f"{'true' if p['converged'] else 'false'}")
        return "\n".join(lines) + "\n"
    HA_KJ = 2625.499639479
    lines = ["series,label,coordinate,type,mode,q,unit,q_measured,E_Ha,E_eV,E_rel_kJmol,converged"]
    for sc in scans:
        label = '"' + sc["label"].replace('"', '""') + '"'
        c = sc.get("coordinate") or {"type": "bond", "label": "", "unit": "Å"}
        good = [p["e_tot_ha"] for p in sc["points"] if p["converged"]]
        e0 = min(good) if good else None
        for p in sc["points"]:
            q = p.get("q", p.get("r"))
            qm = p.get("q_measured", q)
            rel = f"{(p['e_tot_ha'] - e0) * HA_KJ:.4f}" if e0 is not None else ""
            lines.append(f"{sc['id']},{label},{c.get('label', '')},{c['type']},{sc.get('mode', 'rigid')},{q:.6f},"
                         f"{c.get('unit', '')},{qm:.6f},{p['e_tot_ha']:.10f},{p['e_tot_ev']:.6f},{rel},"
                         f"{'true' if p['converged'] else 'false'}")
    return "\n".join(lines) + "\n"


def export_scan_xyz(app, body):
    """Multi-frame XYZ of one scan (body {id}; default: the newest)."""
    from ..engine import xyzio
    from ..session import safe_name
    s = app.session
    scans = s.results["scans"]
    if not scans:
        raise ApiError(404, "no_result", tr("走査の結果がありません．先に走査を実行してください．", "There is no scan result. Run ⑤ Scan first."))
    sid = body.get("id")
    sc = next((x for x in scans if x["id"] == sid), None) if sid else scans[-1]
    if sc is None:
        raise ApiError(404, "no_result", tr(f"走査「{sid}」はありません．", f"There is no scan '{sid}'."))
    if not all("coords" in p for p in sc["points"]):
        raise ApiError(404, "no_result", tr("この走査には構造が保存されていません（古いバージョンの結果です）．",
                                            "No structures were saved with this scan (it is a result of an older version)."))
    c = sc.get("coordinate") or {"label": "", "unit": "Å"}
    parts = []
    for p in sc["points"]:
        q = p.get("q", p.get("r"))
        parts.append(xyzio.xyz_text(sc.get("atoms") or s.symbols, p["coords"],
                                    f"{c.get('label', '')} = {q:.4f} {xyzio.ascii_text(c.get('unit', ''))} "
                                    f"E = {p['e_tot_ha']:.10f} Ha{'' if p['converged'] else ' (not converged)'}"))
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-scan-{safe_name(str(sc['id']))}.xyz")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(parts))
    return path


# ======================================================== transition state

def validate_tsearch(app, structure, st, opts):
    s = app.session
    if len(s.symbols) < 3:
        raise ApiError(400, "needs_polyatomic", tr("遷移状態の探索には原子が 3 個以上必要です．",
                                                   "The transition-state search needs at least 3 atoms."))
    _mean_field_only(st, tr("遷移状態の探索", "The transition-state search"))
    return {"max_steps": _int_opt(opts, "max_steps", 100, 5, 500, tr("最大ステップ数", "The maximum number of steps"))}


def run_tsearch(payload, emit):
    from ..engine import reaction as rx
    out = rx.ts_search(payload["symbols"], payload["coords"], payload["settings"], payload.get("tolerance", 0.1),
                       payload.get("max_steps", 100), emit)
    # the final frequencies are a full vibration result (as after ③): its arrays (normal modes, APT,
    # thermochemistry input) go to session.store["vibration"] for the IR / Raman / thermo features
    out["vib_arrays"] = out["vibration"].pop("_arrays", None)
    return out


def apply_tsearch(session, out, revision):
    fin = out["final"]
    structure = session.replace_geometry(fin["coords"], fin["point_group"], fin["sym"])
    structure["geometry_source"] = tr("遷移状態の探索", "transition-state search")
    # the TS frequencies become the vibration result of the session exactly as after ③
    from .core import apply_vibration
    vib = apply_vibration(session, {"scf": out["scf"], "arrays": out["arrays"], "vibration": out["vibration"],
                                    "vib_arrays": out.get("vib_arrays")}, revision)["vibration"]
    ts = out["ts"]
    ts["revision"] = session.revision
    ts["structure"] = structure
    session.results["ts"] = ts
    session.store.pop("ts", None)
    return {"ts": ts, "structure": structure, "scf": session.results["scf"], "vibration": vib}


# ==================================================================== IRC

def _same_settings(a, b):
    keys = set(a or {}) | set(b or {})
    return all((a or {}).get(k) == (b or {}).get(k) for k in keys)


def validate_irc(app, structure, st, opts):
    s = app.session
    _mean_field_only(st, tr("反応経路（IRC）の計算", "The reaction path (IRC)"))
    ts = s.results.get("ts")
    if not ts or ts.get("revision") != s.revision:
        raise ApiError(400, "needs_ts",
                       tr("先に ⑦ 遷移状態の探索を実行してください．反応経路（IRC）は，虚数振動数が 1 つだけの構造（遷移状態）からたどります．",
                          "Run ⑦ Transition-state search first. The reaction path (IRC) starts from a structure with "
                          "exactly one imaginary frequency (a transition state)."))
    if ts.get("verdict") != "ts":
        raise ApiError(400, "needs_ts",
                       tr("いまの構造は遷移状態ではありません（虚数振動数が 1 つではありません）．遷移状態の探索をやり直してください．",
                          "The current structure is not a transition state (it does not have exactly one imaginary "
                          "frequency). Run the transition-state search again."))
    if not _same_settings(ts.get("settings"), st):
        raise ApiError(400, "settings_changed",
                       tr("遷移状態を求めたときと計算条件（理論・基底など）が違います．同じ条件に戻すか，この条件で遷移状態の探索をやり直してください．",
                          "The calculation settings (theory, basis set, …) differ from those used for the transition "
                          "state. Go back to the same settings, or run the transition-state search again with the current "
                          "ones."))
    extra = {"max_steps": _int_opt(opts, "max_steps", 150, 10, 1000, tr("1 方向あたりの最大ステップ数",
                                                                        "The maximum number of steps per direction"))}
    step = opts.get("step", 0.1)
    try:
        step = float(step)
    except (TypeError, ValueError, OverflowError):
        step = float("nan")
    if not 0.01 <= step <= 0.3:
        raise ApiError(400, "bad_options", tr("IRC の刻み（step）は 0.01 から 0.3 Å の間の数値にしてください．",
                                              "The step of the IRC (step) must be a number between 0.01 and 0.3 Å."))
    extra["step"] = step
    vib = s.results.get("vibration")
    if vib and vib.get("revision") == s.revision and vib.get("modes"):
        m = min(vib["modes"], key=lambda m: m["freq_cm"])
        extra["mode"] = m["displacements"]
    return extra


def run_irc(payload, emit):
    from ..engine import reaction as rx
    out = rx.irc(payload["symbols"], payload["coords"], payload["settings"], None,
                 payload.get("mode"), payload.get("max_steps", 150), payload.get("step", 0.1), emit)
    return {"irc": out}


def apply_irc(session, out, revision):
    res = out["irc"]
    res["revision"] = session.revision
    session.results["irc"] = res
    # snapshot of the TS (geometry, SCF, vibrations) for 「遷移状態に戻る」
    st = session.structure
    session.store["irc"] = {
        "revision": session.revision, "coords": session.coords.copy(), "sym": session.sym,
        "point_group": dict(st["point_group"]), "scf": session.results.get("scf"),
        "arrays": dict(session.arrays) if session.arrays is not None else None,
        "vibration": session.results.get("vibration"), "ts": session.results.get("ts"),
        "vib_arrays": session.store.get("vibration"), "raman": session.results.get("raman"),
        "raman_arrays": session.store.get("raman"),
    }
    return res


def keep_cancelled_irc(app, body):
    """POST /api/irc/keep_cancelled {job_id}: an IRC job cancelled during its second direction keeps the
    finished first direction as a result (the other side 「片側のみ（取り消し）」). Answer {results}."""
    from ..engine import reaction as rx
    from ..session import json_part
    job = app.jobs.get(str(body.get("job_id") or ""))
    if job is None or job.kind != "irc":
        raise ApiError(404, "no_job", tr("その反応経路（IRC）の計算が見つかりません．", "This reaction path (IRC) calculation was not found."))
    if job.status != "cancelled":
        raise ApiError(400, "not_cancelled", tr("取り消した IRC の計算だけを，片側の結果として残せます．",
                                                "Only a canceled IRC calculation can be kept as a one-sided result."))
    s = app.require_structure()
    with job.lock:
        ev = next((e for e in job.events if e.get("type") == "irc_side"), None)
    if ev is None:
        raise ApiError(404, "no_result", tr("1 つ目の向きが終わる前に取り消したので，残せる経路がありません．",
                                            "The calculation was canceled before the first direction had finished, so "
                                            "there is no path to keep."))
    ts = s.results.get("ts")
    if job.revision != s.revision or not ts or ts.get("revision") != s.revision:
        raise ApiError(409, "stale", tr("構造が変わったので，取り消した IRC の片側の結果は残せません．",
                                        "The structure has changed, so the one-sided result of the canceled IRC cannot "
                                        "be kept."))
    if s.store.get("irc_cancel_kept") == job.id:
        return 200, json_part({"results": dict(s.results)})
    with s.lock:
        res = rx.irc_from_cancelled(s.symbols, ts.get("settings") or {}, ev)
        apply_irc(s, {"irc": res}, s.revision)
        s.store["irc_cancel_kept"] = job.id
        app.log(f"irc: kept the first direction of cancelled job {job.id}")
        return 200, json_part({"results": dict(s.results)})


def _irc_or_404(app):
    s = app.session
    res = s.results.get("irc")
    if not res:
        raise ApiError(404, "no_result", tr("反応経路（IRC）の結果がありません．先に計算してください．",
                                            "There is no result of a reaction path (IRC). Run the calculation first."))
    return s, res


def irc_csv_text(res, symbols=None):
    tr = res.get("tracked") or []
    ta = res.get("tracked_angles") or []
    col = lambda t: ("dih_" if t.get("kind") == "dihedral" else "ang_") + t["label"].replace("–", "-") + "_deg"
    head = ("index,s_amu05_bohr,E_Ha,E_eV,E_rel_kJmol,E_minus_TS_kJmol,part"
            + "".join(f",r_{t['label'].replace('–', '-')}_A" for t in tr) + "".join("," + col(t) for t in ta))
    lines = [head]
    k_ts = res["ts_index"]
    for k, p in enumerate(res["points"]):
        part = "TS" if k == k_ts else ("A" if k < k_ts else "B")
        if p.get("relax"):
            part += "_opt"
        lines.append(f"{k},{p['s']:.6f},{p['e_ha']:.10f},{p['e_ev']:.6f},{p['e_rel_kjmol']:.4f},"
                     f"{p['e_rel_ts_kjmol']:.4f},{part}" + "".join(f",{t['values'][k]:.5f}" for t in tr)
                     + "".join(f",{t['values'][k]:.3f}" for t in ta))
    return "\n".join(lines) + "\n"


def export_irc_csv(app, body):
    s, res = _irc_or_404(app)
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-IRC.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(irc_csv_text(res))
    return path


def export_irc_xyz(app, body):
    from ..engine import xyzio
    s, res = _irc_or_404(app)
    k_ts = res["ts_index"]
    parts = []
    for k, p in enumerate(res["points"]):
        tag = "TS" if k == k_ts else ("end A side" if k < k_ts else "end B side")
        parts.append(xyzio.xyz_text(s.symbols, p["coords"],
                                    f"IRC frame {k + 1}/{len(res['points'])} s = {p['s']:.4f} amu^1/2 Bohr "
                                    f"E = {p['e_ha']:.10f} Ha ({tag}{', optimisation' if p.get('relax') else ''})"))
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-IRC.xyz")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(parts))
    return path


# ======================================================= POST /api/geometry/use

def _frame_transform(X_from, X_to):
    """Orthogonal Q and t with X_to ≈ X_from @ Q.T + t (the rigid move of ``symmetry.analyze``)."""
    import numpy as np
    A = np.asarray(X_from, float)
    B = np.asarray(X_to, float)
    ca, cb = A.mean(axis=0), B.mean(axis=0)
    U, _, Vt = np.linalg.svd((A - ca).T @ (B - cb))
    M = U @ Vt
    sgn = 1.0 if np.linalg.det(M) > 0 else -1.0

    def fit(Q):
        t = cb - ca @ Q.T
        return Q, t, float(np.max(np.linalg.norm(A @ Q.T + t - B, axis=1)))
    # a proper rotation when it fits (always for planar and linear molecules, where the SVD may
    # return a reflection); else the best orthogonal move (the same move is applied to every kept frame)
    proper = fit((U @ np.diag([1.0, 1.0, sgn]) @ Vt).T)
    if proper[2] < 1e-6:
        return proper
    anyq = fit(M.T)
    return proper if proper[2] <= anyq[2] else anyq


def _reframe_kept(s, Q, t):
    """Apply the frame change of the working geometry to the geometries kept in results (IRC, scans),
    so that every kept frame stays in the frame of the working structure."""
    import numpy as np

    def mv(c):
        return np.round(np.asarray(c, float) @ Q.T + t, 8).tolist()
    irc = s.results.get("irc")
    if irc:
        for p in irc.get("points") or []:
            p["coords"] = mv(p["coords"])
        for e in irc.get("ends") or []:
            if e.get("coords") is not None:
                e["coords"] = mv(e["coords"])
    for sc in s.results.get("scans") or []:
        for p in sc.get("points") or []:
            if p.get("coords") is not None:
                p["coords"] = mv(p["coords"])


def use_geometry(app, body):
    """Make the given geometry (same atoms) the working geometry; or restore the TS of the IRC.

    body {coords: N×3 Å, label?: str, symmetrize?: bool (default false)} or {restore: "irc_ts"}.
    The atoms are not moved relative to each other (``symmetrize: false``); the molecule is put into the
    standard frame of its point group (centre of mass at the origin, symmetry axes along x, y, z), because
    the irreducible-representation labels of orbitals and vibrations are computed from the symmetry
    operations in that frame (``symmetry.analyze``). The same rigid move is applied to the kept IRC and
    scan frames, and the answer carries it as ``frame: {rotation, translation}`` so the page can keep
    the picture still. Answer {structure, results, frame}."""
    import numpy as np
    from ..engine import symmetry
    from ..session import json_part
    if app.jobs.busy():
        raise ApiError(409, "busy", tr("計算中は構造を変えられません．計算が終わるのを待つか，計算を中止してください．",
                                       "The structure cannot be changed while a calculation is running. Wait until it "
                                       "finishes, or cancel it."))
    s = app.require_structure()
    if s.structure_kind != "molecule":
        raise ApiError(400, "wrong_structure_kind", tr("この操作は分子でだけ使えます．", "This is available only for molecules."))
    label = str(body.get("label") or "")[:120]
    if body.get("restore") == "irc_ts":
        snap = s.store.get("irc")
        if not snap or not s.results.get("irc"):
            raise ApiError(404, "no_result", tr("反応経路（IRC）の結果がないので，遷移状態に戻れません．",
                                                "There is no result of a reaction path (IRC), so it is not possible to go "
                                                "back to the transition state."))
        with s.lock:
            irc = s.results["irc"]
            ts_frame = irc["points"][irc["ts_index"]]["coords"]
            Q, t, _ = _frame_transform(ts_frame, snap["coords"])
            structure = s.replace_geometry(snap["coords"], snap["point_group"], snap["sym"])
            structure["geometry_source"] = label or tr("遷移状態（IRC から戻る）", "transition state (back from the IRC)")
            if snap.get("scf") is not None and snap.get("arrays") is not None:
                keep = {k: v for k, v in snap["arrays"].items()
                        if k not in ("revision", "settings", "symbols", "coords", "scf_id")}
                s.set_scf(dict(snap["scf"]), keep, snap["scf"]["settings"])
            for key in ("vibration", "ts", "raman"):
                if snap.get(key) is not None:
                    r = dict(snap[key])
                    r["revision"] = s.revision
                    if key == "ts":
                        r["structure"] = structure
                    s.results[key] = r
            # the arrays of the vibration (and Raman) result come back with it (IR, Raman, thermo)
            if snap.get("vibration") is not None and snap.get("vib_arrays") is not None:
                s.store["vibration"] = snap["vib_arrays"]
            if snap.get("raman") is not None and snap.get("raman_arrays") is not None:
                s.store["raman"] = snap["raman_arrays"]
            _reframe_kept(s, Q, t)
            irc["revision"] = s.revision          # the IRC starts at the working geometry again
            snap["revision"] = s.revision
            app.log(f"geometry/use: TS restored from the IRC (revision {s.revision})")
            return 200, json_part({"structure": structure, "results": dict(s.results),
                                   "frame": {"rotation": Q.tolist(), "translation": t.tolist()}})
    coords = body.get("coords")
    try:
        X = np.asarray(coords, float)
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_coords", tr("座標（coords）は 原子の数 × 3 の数値の配列で指定してください．",
                                             "The coordinates (coords) must be an array of numbers with the shape number "
                                             "of atoms × 3."))
    if X.shape != (len(s.symbols), 3) or not np.all(np.isfinite(X)):
        raise ApiError(400, "bad_coords",
                       tr(f"座標（coords）は 原子の数 × 3（{len(s.symbols)} × 3）の数値の配列で指定してください．",
                          f"The coordinates (coords) must be an array of numbers with the shape number of atoms × 3 "
                          f"({len(s.symbols)} × 3)."))
    if len(X) > 1:
        d = np.linalg.norm(X[:, None] - X[None], axis=2)
        d[np.diag_indices(len(X))] = np.inf
        if d.min() < 0.3:
            raise ApiError(400, "bad_coords", tr("原子どうしが近すぎます（0.3 Å 未満）．この構造は使えません．",
                                                 "Two atoms are too close to each other (less than 0.3 Å). This structure "
                                                 "cannot be used."))
    symmetrize = bool(body.get("symmetrize", False))
    tol = float(s.load_options["tolerance"])
    if not symmetrize:
        tol = min(tol, 0.01)        # a nearly symmetric path point keeps its own (lower) symmetry
    working, pg, sym = symmetry.analyze(s.symbols, X, tol, symmetrize)
    Q, t, resid = _frame_transform(X, working)
    with s.lock:
        structure = s.replace_geometry(working, pg, sym)
        if label:
            structure["geometry_source"] = label
        if not symmetrize:
            _reframe_kept(s, Q, t)
        app.log(f"geometry/use: {label or 'geometry'} -> revision {s.revision}, {pg['schoenflies']} "
                f"(frame change residual {resid:.1e} A)")
        return 200, json_part({"structure": structure, "results": dict(s.results),
                               "frame": {"rotation": Q.tolist(), "translation": t.tolist(), "residual": resid}})


# ================================================================ estimates

def _estimate_wanted(ctx, key):
    req = ctx.get("request") or {}
    want = req.get("reaction")
    return want is True or (isinstance(want, (list, tuple)) and key in want)


def _est_scan_relaxed(ctx):
    sc = (ctx.get("request") or {}).get("scan") or {}
    if not (isinstance(sc, dict) and sc.get("mode") == "relaxed") and not _estimate_wanted(ctx, "scan_relaxed"):
        return None
    t_scf = ctx["raw_times"]["scf"]
    return ctx["n_scan"] * 5 * 3.0 * t_scf


def _est_tsearch(ctx):
    if not _estimate_wanted(ctx, "tsearch"):
        return None
    r = ctx["raw_times"]
    return 2 * r["vibration"] + (10 + ctx["natoms"]) * 3.0 * r["scf"]


def _est_irc(ctx):
    if not _estimate_wanted(ctx, "irc"):
        return None
    r = ctx["raw_times"]
    return (40 + 10 * ctx["natoms"]) * 3.0 * r["scf"]


def _register():
    from ..engine import options
    register(JobKind("tsearch", f"{_M}:run_tsearch", validate=validate_tsearch, apply=apply_tsearch,
                     result_key="ts", estimate_key="tsearch"))
    register(JobKind("irc", f"{_M}:run_irc", validate=validate_irc, apply=apply_irc, result_key="irc",
                     cleared_by_new_geometry=False, estimate_key="irc"))
    register_route("POST", "/api/geometry/use", use_geometry)
    register_route("POST", "/api/irc/keep_cancelled", keep_cancelled_irc)
    register_export("irc_csv", export_irc_csv)
    register_export("irc_xyz", export_irc_xyz)
    register_export("scan_xyz", export_scan_xyz)
    options.register_estimate("scan_relaxed", _est_scan_relaxed)
    options.register_estimate("tsearch", _est_tsearch)
    options.register_estimate("irc", _est_irc)


_register()
