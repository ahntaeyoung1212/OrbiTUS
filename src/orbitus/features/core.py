"""The calculations of version 0.2.3 as registered features.

Job kinds ``scf``, ``optimize``, ``vibration``, ``modiagram``, ``scan`` (plus the
test kinds ``_sleep`` and ``_crash``) and the eight ``POST /api/export`` kinds.
The code was moved here unchanged from the if-chains of ``server.App.start_job``,
``jobs._worker_main``, ``Session.apply`` and ``server.App.export``: same
payloads, events, results, error codes and texts.

Engine modules are imported inside the functions: this module is imported by
the server at start and by every worker, and must stay cheap to import.
"""

from __future__ import annotations

import os
import time

from ..errors import ApiError
from ..i18n import Text, localize, plural, tr
from ..jobkinds import JobKind, register
from ..registry import register_estimator, register_export, register_settings_check

# ================================================================ validation
# fn(app, structure, settings, options) -> payload extras (server process)

_ONE_ATOM = {"optimize": Text("構造緩和", "A geometry optimization"), "vibration": Text("振動解析", "A vibrational analysis"),
             "modiagram": Text("分子軌道ダイアグラム", "An MO diagram")}


def _needs_molecule(app, kind):
    if len(app.session.symbols) == 1:
        raise ApiError(400, "needs_molecule", tr(f"原子 1 個では{_ONE_ATOM[kind]}はできません．SCF 計算を使ってください．",
                                                 f"{_ONE_ATOM[kind]} is not possible for a single atom. "
                                                 "Use the SCF calculation (① Calculate energy levels)."))


def validate_optimize(app, structure, st, opts):
    _needs_molecule(app, "optimize")
    try:
        return {"max_steps": max(1, min(1000, int(opts.get("max_steps", 100))))}
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr("最大ステップ数は整数で指定してください．",
                                              "The maximum number of steps must be an integer."))


def validate_vibration(app, structure, st, opts):
    from ..engine import options
    _needs_molecule(app, "vibration")
    if options.is_correlated(st):
        from ..engine.calc import POSTHF_HESSIAN_MESSAGE
        raise ApiError(400, "posthf_hessian", str(POSTHF_HESSIAN_MESSAGE))
    if options.resolve_method(st) == "rohf":
        from ..engine.calc import ROHF_HESSIAN_MESSAGE
        raise ApiError(400, "rohf_hessian", str(ROHF_HESSIAN_MESSAGE))
    return {}


def validate_modiagram(app, structure, st, opts):
    _needs_molecule(app, "modiagram")
    if st["method"] == "unrestricted":
        # "Automatic" is unrestricted for open shells (options.resolve_method)
        fix = (tr("方法を「自動」か「制限」にしてください．", "Set the method to \"Automatic\" or \"Restricted\".") if st["spin"] == 0
               else tr("方法を「制限」にしてください．", "Set the method to \"Restricted\"."))
        raise ApiError(400, "needs_restricted",
                       tr("分子軌道ダイアグラムは制限法 (閉殻は RHF / RKS，開殻は ROHF / ROKS) の計算でのみ使えます．",
                          "The MO diagram is available only for restricted calculations (RHF / RKS; ROHF / ROKS for open shells). ")
                       + fix)
    extra = {"left": str(opts.get("left") or ""), "right": str(opts.get("right") or "")}
    from ..engine import modiagram
    if bool(extra["left"]) != bool(extra["right"]):
        raise ApiError(400, "bad_fragment", str(modiagram.BOTH_FRAGMENTS_MESSAGE))
    symbols = app.session.symbols
    try:
        if extra["left"]:
            modiagram.check_fragments(symbols, extra["left"], extra["right"])
        elif modiagram.default_fragments(symbols) is None:
            raise modiagram.DiagramError(
                "bad_fragment",
                str(modiagram.NO_GUESS_MESSAGE))
        # 0.3 (SY): CrystOD's own point-group detection can disagree with itself (S6 / Th complexes)
        modiagram.check_symmetry(symbols, app.session.coords, app.session.load_options.get("tolerance", 0.1))
    except modiagram.DiagramError as e:
        raise ApiError(400, e.code, e.message, e.detail)
    return extra


def validate_scan(app, structure, st, opts):
    # 0.3 (stage SC): with "coordinate" the scan of any internal coordinate (features/reaction.py)
    if isinstance(opts, dict) and "coordinate" in opts:
        from .reaction import validate_scan_general
        return validate_scan_general(app, structure, st, opts)
    n = len(app.session.symbols)
    if n != 2:
        raise ApiError(400, "needs_diatomic",
                       tr(f"結合長の走査は原子 2 個の分子（H2，O2，CO など）だけでできます．この分子の原子は {n} 個です．",
                          f"The bond length scan is available only for molecules of two atoms (H2, O2, CO, …). "
                          f"This molecule has {n} {plural(n, 'atom', 'atoms')}."))
    return scan_options(opts)


def scan_options(opts):
    import numpy as np
    try:
        r_min = float(opts.get("r_min", 0.5))
        r_max = float(opts.get("r_max", 2.5))
        n_raw = opts.get("n_points", 21)
        n_points = int(n_raw)
        if isinstance(n_raw, float) and n_raw != n_points:
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr("r_min，r_max は数値，n_points は整数で指定してください．",
                                              "r_min and r_max must be numbers, and n_points must be an integer."))
    if not (np.isfinite(r_min) and np.isfinite(r_max) and 0.2 <= r_min < r_max <= 10.0):
        raise ApiError(400, "bad_options", tr("結合長の範囲は 0.2 Å ≦ 最小 < 最大 ≦ 10 Å にしてください．",
                                              "The range of the bond length must satisfy 0.2 Å ≤ minimum < maximum ≤ 10 Å."))
    if not 3 <= n_points <= 101:
        raise ApiError(400, "bad_options", tr("点の数は 3 から 101 の間にしてください．",
                                              "The number of points must be between 3 and 101."))
    return {"r_min": r_min, "r_max": r_max, "n_points": n_points}


# ============================================== molecule: settings check, estimate

def check_molecule_settings(app, structure, st):
    """Parity of electrons and spin, basis data for every element, functional available."""
    from ..engine import options
    from ..engine.calc import _basis_has, missing_basis_message
    s = app.session
    try:
        options.check_electrons(s.symbols, st)
    except options.SettingsError as e:
        raise ApiError(400, e.code, e.message, e.detail)
    missing = [el for el in sorted(set(s.symbols)) if not _basis_has(st["basis"], el)]
    if missing:
        raise ApiError(400, "bad_basis", missing_basis_message(st["basis"], missing))
    if st["theory"] == "dft" and not options.xc_available(st["xc"]):
        raise ApiError(400, "bad_xc", tr(f"汎関数「{st['xc']}」はこのバージョンの PySCF では使えません．別の汎関数を選んでください．",
                                         f"The functional '{st['xc']}' is not available in this version of PySCF. "
                                         "Choose another functional."))


def estimate_molecule(app, body):
    """POST /api/estimate for a molecule (0.2.3 code; registered estimates added by options.cost_summary)."""
    from ..engine import calc, options, xyzio
    s = app.require_structure()
    try:
        st = options.normalize_settings(body.get("settings"))
    except options.SettingsError as e:
        return {"nao": None, "n_electrons": None, "ok": False, "message": e.message,
                "cost": None, "hint": ""}
    nel = xyzio.n_electrons(s.symbols, st["charge"])
    try:
        app.settings_for(body.get("settings"))
    except ApiError as e:
        return {"nao": None, "n_electrons": nel, "ok": False, "message": e.message, "code": e.code,
                "cost": None, "hint": ""}
    try:
        mol = calc.build_mol(s.symbols, s.coords, st)
    except calc.CalcError as e:
        return {"nao": None, "n_electrons": nel, "ok": False, "message": e.message, "code": e.code,
                "cost": None, "hint": ""}
    nao = int(mol.nao_nr())
    sc = body.get("scan") or {}
    try:
        n_scan = max(3, min(101, int(sc.get("n_points", 21)))) if isinstance(sc, dict) else 21
    except (TypeError, ValueError, OverflowError):
        n_scan = 21
    cost, hint, secs = options.cost_summary(nao, len(s.symbols), st, int(mol.nelectron), n_scan, request=body)
    return {"nao": nao, "n_electrons": int(mol.nelectron), "ok": True, "message": "", "cost": cost,
            "hint": hint, "seconds": {k: round(v, 1) for k, v in secs.items()},
            "method_label": options.method_label(st), "theory_label": options.theory_label(st)}


register_settings_check("molecule", check_molecule_settings)
register_estimator("molecule", estimate_molecule)


# =================================================================== runners
# fn(payload, emit) -> out (worker process)

def run_scf(payload, emit):
    from ..engine import calc
    res, arrays, _, _ = calc.single_point(payload["symbols"], payload["coords"], payload["settings"],
                                          payload.get("sym") or {}, emit)
    return {"scf": res, "arrays": arrays}


def run_vibration(payload, emit):
    from ..engine import calc
    res, arrays, vib = calc.vibration(payload["symbols"], payload["coords"], payload["settings"],
                                      payload.get("sym") or {}, emit)
    # arrays for later steps (normal modes, APT, thermo input; features/vibspec.py)
    vib_arrays = vib.pop("_arrays", None)
    return {"scf": res, "arrays": arrays, "vibration": vib, "vib_arrays": vib_arrays}


def run_optimize(payload, emit):
    from ..engine import calc, symmetry
    symbols, settings = payload["symbols"], payload["settings"]
    opt = calc.optimize(symbols, payload["coords"], settings, payload.get("sym") or {}, payload["tolerance"],
                        payload["symmetrize"], payload.get("max_steps", 100), emit)
    emit("stage", text=tr("緩和した構造の点群を判定し，標準の向きにそろえています…",
                          "Determining the point group of the optimized structure and turning it to the standard orientation…"))
    working, pg, sym2 = symmetry.analyze(symbols, opt["final_coords"], payload["tolerance"],
                                         payload["symmetrize"])
    emit("log", text=f"final structure: point group {pg['schoenflies']}, symmetrisation shift {pg['max_shift']:.2e} A")
    res, arrays, _, _ = calc.single_point(symbols, working, settings, sym2, emit)
    # plain strings in what a worker returns (the note of the point group is a Text)
    out = {"opt": opt, "final": {"coords": working, "point_group": localize(pg), "sym": sym2},
           "scf": res, "arrays": arrays}
    opt.pop("final_coords", None)
    return out


def run_modiagram(payload, emit):
    from ..engine import modiagram
    emit("stage", text=tr("CrystOD で分子軌道ダイアグラムを作成中（SCF を 3 回計算します）…",
                          "Making the MO diagram with CrystOD (three SCF calculations)…"))
    md = modiagram.run(payload["symbols"], payload["coords"], payload["settings"], payload.get("tolerance", 0.1),
                       payload.get("left", ""), payload.get("right", ""))
    return {"modiagram": md}


def run_scan(payload, emit):
    if "coordinate" in payload:     # 0.3: any internal coordinate, rigid or relaxed (features/reaction.py)
        from .reaction import run_scan_general
        return run_scan_general(payload, emit)
    from ..engine import calc, reaction
    sc = calc.scan(payload["symbols"], payload["coords"], payload["settings"], payload["r_min"],
                   payload["r_max"], payload["n_points"], emit)
    reaction.diatomic_extras(sc, payload["symbols"], payload["coords"])   # 0.3 fields (coordinate, q, coords)
    return {"scan": sc}


def run_sleep(payload, emit):
    """Test kind: a slow, cancellable job."""
    if payload.get("scratch") and os.environ.get("PYSCF_TMPDIR"):
        with open(os.path.join(os.environ["PYSCF_TMPDIR"], "scratch.bin"), "wb") as f:
            f.write(b"\0" * 1024)
    for i in range(int(payload.get("seconds", 30) * 10)):
        time.sleep(0.1)
        if i % 10 == 0:
            emit("progress", fraction=i / (payload.get("seconds", 30) * 10), text="sleeping")
    return {}


def run_crash(payload, emit):
    """Test kind: a worker that dies."""
    os._exit(3)


# ===================================================================== apply
# fn(session, out, revision) -> API result (server process, session lock held)

def apply_scf(session, out, revision):
    session.set_scf(out["scf"], out["arrays"], out["scf"]["settings"])
    return session.results["scf"]


def apply_vibration(session, out, revision):
    session.set_scf(out["scf"], out["arrays"], out["scf"]["settings"])
    vib = out["vibration"]
    vib["revision"] = session.revision
    vib["vib_id"] = f"v{time.time_ns()}"       # a Raman result belongs to one vibration result
    session.results["vibration"] = vib
    if out.get("vib_arrays") is not None:
        session.store["vibration"] = out["vib_arrays"]
    else:
        session.store.pop("vibration", None)
    if "raman" in session.results:
        session.drop_result("raman")            # its normal modes were replaced
    return {"scf": session.results["scf"], "vibration": vib}


def apply_modiagram(session, out, revision):
    md = out["modiagram"]
    md["revision"] = session.revision
    session.results["modiagram"] = md
    return md


def apply_scan(session, out, revision):
    sc = out["scan"]
    session._scan_ids += 1
    sc["id"] = f"s{session._scan_ids}"
    sc["revision"] = session.revision
    scans = session.results["scans"]
    scans.append(sc)
    del scans[:-session.MAX_SCANS]
    return sc


def apply_optimize(session, out, revision):
    from ..engine import xyzio
    e_start = out["opt"]["trajectory"][0]["energy_ev"] if out["opt"]["trajectory"] else None
    corr = out["scf"].get("correlation")
    # the trajectory holds reference (HF) energies: compare like with like
    e_end = corr["e_ref_ev"] if corr else out["scf"]["e_tot_ev"]
    fin = out["final"]
    structure = session.replace_geometry(fin["coords"], fin["point_group"], fin["sym"])
    session.set_scf(out["scf"], out["arrays"], out["scf"]["settings"])
    path = os.path.join(session.workspace_dir(), f"{structure['name']}-finish.xyz")
    saved = None
    try:
        xyzio.write_xyz(path, session.symbols, session.coords,
                        f"{structure['formula']} optimised with {out['scf']['method_label']}/"
                        f"{out['scf']['settings']['basis']} by OrbiTUS, "
                        f"E = {out['scf']['e_tot_ha']:.10f} Ha (Angstrom)")
        saved = path
    except OSError as exc:
        out["opt"].setdefault("notes", []).append(tr(f"{path} を保存できませんでした: {exc}",
                                                      f"{path} could not be saved: {exc}"))
    notes = list(out["opt"].get("notes", []))
    if corr:
        notes.append(tr(f"構造は HF（{out['scf']['method_label']}）のエネルギー面で緩和しました"
                        f"（授業の calc_pyscf_relax.py と同じ）．各ステップのエネルギーは HF の値です．"
                        f"最後の構造で {corr['label']} のエネルギーを計算しました．",
                        f"The structure was optimized on the HF ({out['scf']['method_label']}) energy surface "
                        f"(as in calc_pyscf_relax.py of the course). The energy of each step is the HF value. "
                        f"The {corr['label']} energy was calculated at the final structure."))
    if not out["opt"]["converged"]:
        notes.insert(0, tr("最大ステップ数までに構造緩和が収束しませんでした．最後の構造を表示しています．"
                           "もう一度構造緩和を実行すると続きから計算できます．",
                           "The geometry optimization did not converge within the maximum number of steps. "
                           "The last structure is shown. Run the geometry optimization again to continue from it."))
    shift = out["opt"].get("max_shift_a")
    if (out["opt"]["converged"] and shift is not None and shift < 0.02
            and xyzio.n_connected_parts(session.symbols, session.coords) > 1):
        # weakly bound complexes: the surface is so flat that the default criteria are met far from
        # the minimum (B3LYP Ar2 stops at its 3.9 Å start, the curve's minimum is near 3.55 Å)
        notes.append(tr(f"原子がほとんど動かずに（いちばん大きく動いた原子で {shift:.3f} Å）収束しました．"
                        "分子どうしの弱い結合では，エネルギーの面が平らなため，ほんとうの極小から離れたままでも"
                        "収束の条件を満たすことがあります．⑤ 走査で分子どうしの距離を変えて，エネルギーの曲線で極小を確かめてください．",
                        f"The optimization converged with almost no movement of the atoms (largest shift of an atom: {shift:.3f} Å). "
                        "For weak bonds between molecules the energy surface is so flat that the convergence criteria can be met "
                        "even far from the true minimum. Vary the distance between the molecules with ⑤ Scan and check the "
                        "minimum on the energy curve."))
    res = {
        "converged": out["opt"]["converged"],
        "n_steps": len(out["opt"]["trajectory"]),
        "trajectory": out["opt"]["trajectory"],
        "energy_change_ev": (e_end - e_start) if e_start is not None else None,
        "structure": structure, "scf": session.results["scf"],
        "saved_xyz": saved, "note": " ".join(notes),
        "timing_s": round(out["opt"]["timing_s"], 3),
        "revision": structure["revision"],
    }
    session.results["optimize"] = res
    return res


def _no_apply(session, out, revision):
    raise ValueError("test job kinds have no result")


def _modiagram_json(md):
    return {k: v for k, v in md.items() if k != "html"} if md else md


_M = "orbitus.features.core"

# order = order of the result keys in Session.results and /api/state
register(JobKind("scf", f"{_M}:run_scf", apply=apply_scf, result_key="scf", estimate_key="scf"))
register(JobKind("optimize", f"{_M}:run_optimize", validate=validate_optimize, apply=apply_optimize,
                 result_key="optimize", estimate_key="optimize"))
register(JobKind("vibration", f"{_M}:run_vibration", validate=validate_vibration, apply=apply_vibration,
                 result_key="vibration", estimate_key="vibration"))
register(JobKind("modiagram", f"{_M}:run_modiagram", validate=validate_modiagram, apply=apply_modiagram,
                 result_key="modiagram", json_view=_modiagram_json))
register(JobKind("scan", f"{_M}:run_scan", validate=validate_scan, apply=apply_scan, result_key="scans",
                 list_max=8, cleared_by_new_geometry=False, estimate_key="scan"))
# test kinds (names starting with "_" cannot be started through the API)
register(JobKind("_sleep", f"{_M}:run_sleep", apply=_no_apply))
register(JobKind("_crash", f"{_M}:run_crash", apply=_no_apply))


# =================================================================== exports
# fn(app, body) -> path (server process)

def export_structure_xyz(app, body):
    from ..engine import xyzio
    s = app.session
    if s.structure_kind != "molecule":
        raise ApiError(400, "wrong_structure_kind", tr("この書き出しは分子でだけ使えます（結晶は CIF か POSCAR で保存してください）．",
                                                       "This export is available only for molecules (save a crystal as CIF or POSCAR)."))
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-structure.xyz")
    pg = s.structure["point_group"]["schoenflies"]
    xyzio.write_xyz(path, s.symbols, s.coords,
                    f"{s.structure['formula']} working geometry ({pg}, standard orientation) "
                    f"from OrbiTUS, revision {s.revision} (Angstrom)")
    return path


def export_orbital_cube(app, body):
    from ..engine import xyzio
    from ..session import safe_name
    s = app.session
    channel = str(body.get("channel") or "restricted")
    index = app._int(body.get("index"), "index")
    points = app._points(body.get("points", 80))
    out = app._cube(channel, index, points)
    text = out[0]
    scf = s.results["scf"]
    tag = ""
    if scf.get("homo") and scf["homo"]["channel"] == channel and scf["homo"]["index"] == index:
        tag = "_HOMO"
    elif scf.get("lumo") and scf["lumo"]["channel"] == channel and scf["lumo"]["index"] == index:
        tag = "_LUMO"
    else:
        lab = scf["orbitals"][channel][index - 1]["label"]
        if lab:
            tag = "_" + safe_name(xyzio.ascii_text(lab))
    prefix = "" if channel == "restricted" else f"{channel}_"
    path = os.path.join(s.workspace_dir(), f"MO_{prefix}{index:03d}{tag}.cube")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def export_vibration_xyz(app, body):
    import numpy as np
    from ..engine import xyzio
    s = app.session
    vib = s.results["vibration"]
    if not vib or vib.get("revision") != s.revision:
        raise ApiError(404, "no_result", tr("振動解析の結果がありません．先に振動解析を実行してください．",
                                            "There is no result of a vibrational analysis. Run ③ Vibrational analysis first."))
    mode = app._int(body.get("mode"), "mode")
    if not 0 <= mode < len(vib["modes"]):
        raise ApiError(400, "bad_options", tr("振動モードの番号が範囲外です．", "The number of the normal mode is out of range."))
    frames = max(4, min(200, app._int(body.get("frames", 32), "frames")))
    try:
        amp = float(body.get("amplitude", 0.25))
    except (TypeError, ValueError):
        raise ApiError(400, "bad_options", tr("振幅は数値で指定してください．", "The amplitude must be a number."))
    m = vib["modes"][mode]
    d = np.asarray(m["displacements"], float)
    freq = m["freq_cm"]
    lines = []
    for k in range(frames):
        X = s.coords + amp * np.sin(2 * np.pi * k / frames) * d
        lines.append(xyzio.xyz_text(s.symbols, X, f"{m['label']} {freq:.1f} cm-1 {m['irrep']} frame {k + 1}/{frames}"))
    ftag = f"{abs(freq):.0f}{'i' if freq < 0 else ''}cm-1"
    path = os.path.join(s.workspace_dir(), f"VIB_{mode + 1:02d}_{ftag}.xyz")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(lines))
    return path


def export_modiagram_html(app, body):
    s = app.session
    md = s.results["modiagram"]
    if not md or md.get("revision") != s.revision:
        raise ApiError(404, "no_result", tr("分子軌道ダイアグラムがありません．先に作成してください．",
                                            "There is no MO diagram. Create it first."))
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-MO_diagram.html")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(md["html"])
    return path


def export_dos_csv(app, body):
    from ..engine import dos as dos_mod
    s = app.session
    data = app.dos(body.get("projection") or "lowdin")
    try:
        grid, cols = dos_mod.curves(data, body.get("sigma_ev"), body.get("points"), body.get("align"),
                                    body.get("e_min"), body.get("e_max"), body.get("pair"))
    except dos_mod.DosError as e:
        raise ApiError(400, e.code, e.message)
    path = os.path.join(s.workspace_dir(), f"DOS_{s.structure['name']}.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(dos_mod.csv_text(grid, cols))
    return path


def export_scan_csv(app, body):
    s = app.session
    if not s.results["scans"]:
        raise ApiError(404, "no_result", tr("走査の結果がありません．先に ⑤ 走査を実行してください．",
                                            "There is no scan result. Run ⑤ Scan first."))
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-scan.csv")
    from .reaction import scan_csv_text     # 0.2.3 columns for diatomic scans, extended otherwise
    with s.lock:
        scans = list(s.results["scans"])
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(scan_csv_text(scans))
    return path


def export_figure_png(app, body):
    import re
    from ..server import _decode_png
    s = app.session
    fig = body.get("name")
    if not isinstance(fig, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", fig):
        raise ApiError(400, "bad_options", tr("図の名前は英数字，-，_ の 40 文字以内にしてください．",
                                              "The name of a figure may contain only letters, digits, - and _ (at most 40 characters)."))
    png = _decode_png(body.get("data"))
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-{fig}.png")
    with open(path, "wb") as f:
        f.write(png)
    return path


def export_results_json(app, body):
    s = app.session
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-results.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(s.results_json())
    return path


register_export("structure_xyz", export_structure_xyz)
register_export("orbital_cube", export_orbital_cube)
register_export("vibration_xyz", export_vibration_xyz)
register_export("modiagram_html", export_modiagram_html)
register_export("dos_csv", export_dos_csv)
register_export("scan_csv", export_scan_csv)
register_export("figure_png", export_figure_png)
register_export("results_json", export_results_json)
