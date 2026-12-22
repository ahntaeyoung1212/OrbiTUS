"""Feature `orbdiagram` (OrbiTUS 0.3, stage SE): Walsh diagrams and orbital correlation diagrams.

Job kind ``orbpath``: orbital energies followed along a structural path (one internal
coordinate, or an interpolation from the working geometry to a second structure), lines
connected by orbital overlap, labelled by irreps (engine/orbpath.py, engine/sympath.py).

- result key ``orbpath`` (kept when the working geometry changes: it carries its own
  geometries); MO coefficients of every point in ``session.store["orbpath"]``;
- routes ``GET /api/orbpath/options`` (what the dialog offers for the current molecule) and
  ``GET /api/orbpath/cube?point=&line=&points=`` (an orbital of one line at one point);
- exports ``orbpath_csv`` and ``orbpath_xyz`` (the figure goes through ``figure_png``);
- estimate key ``orbpath`` (``/api/estimate`` body ``{"orbpath": {"n_points": n}}``).
"""

from __future__ import annotations

import os

from ..errors import ApiError
from ..i18n import tr
from ..jobkinds import JobKind, register
from ..registry import register_export, register_route

KIND = "orbpath"
N_VIRTUAL_MAX = 40


# ================================================================== validation (server)

def _target(app, opts):
    """Second structure for an interpolation: (symbols, coords) from pasted / file text or a sample."""
    from ..engine import options, symmetry, xyzio
    s = app.session
    if opts.get("target_example"):
        path = options.example_path(str(opts["target_example"]))
        if path is None or not os.path.exists(path):
            raise ApiError(404, "no_example", tr(f"例題「{opts['target_example']}」はありません．",
                                                 f"There is no sample molecule '{opts['target_example']}'."))
        with open(path, encoding="utf-8") as f:
            text, name = f.read(), os.path.basename(path)
    else:
        text = opts.get("target_text")
        name = str(opts.get("target_filename") or "target.xyz")
        if not isinstance(text, str) or not text.strip():
            raise ApiError(400, "no_target", tr("2 つ目の構造（XYZ）を貼り付けるか，ファイルか例題を選んでください．",
                                                "Paste the second structure (XYZ), or choose a file or a sample molecule."))
    try:
        symbols, coords, _ = xyzio.parse_structure(text, name)
    except xyzio.StructureError as e:
        raise ApiError(400, "bad_target", tr(f"2 つ目の構造を読めません: {e}", f"The second structure cannot be read: {e}"))
    # the end point gets the same treatment as the working geometry (same tolerance,
    # symmetrised if the working geometry was): its point group is then detected cleanly
    # with the tight tolerance used along the path. Orientation does not matter (aligned later).
    if len(symbols) > 1 and len(symbols) == len(s.symbols):
        try:
            coords, _, _ = symmetry.analyze(symbols, coords, s.load_options["tolerance"], s.load_options["symmetrize"])
        except Exception:  # noqa: BLE001 - keep the input as it is
            pass
    return symbols, coords


def validate(app, structure, st, opts):
    from ..engine import orbpath
    s = app.session
    if len(s.symbols) < 2:
        raise ApiError(400, "needs_molecule", tr("原子 1 個ではウォルシュ図・相関図は描けません．分子を読み込んでください．",
                                                 "A Walsh / correlation diagram cannot be drawn for a single atom. Load a "
                                                 "molecule."))
    o = dict(opts or {})
    try:
        nv = int(o.get("n_virtual", orbpath.DEFAULT_N_VIRTUAL))
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr("空軌道の数は整数で指定してください．", "The number of virtual orbitals must be an integer."))
    if not 0 <= nv <= N_VIRTUAL_MAX:
        raise ApiError(400, "bad_options", tr(f"空軌道の数は 0 から {N_VIRTUAL_MAX} の間にしてください．",
                                              f"The number of virtual orbitals must be between 0 and {N_VIRTUAL_MAX}."))
    if o.get("kind") == "interpolate":
        tsym, tx = _target(app, o)
        o["target"], o["target_symbols"] = tx, tsym
    try:
        spec = orbpath.prepare_path(s.symbols, s.coords, o, s.load_options["tolerance"], s.load_options["symmetrize"])
    except orbpath.PathError as e:
        raise ApiError(400, e.code, e.message, e.detail)
    return {"orbpath": spec, "n_virtual": nv}


# ===================================================================== runner (worker)

def run(payload, emit):
    from ..engine import orbpath
    res, arrays = orbpath.run(payload["symbols"], payload["coords"], payload["settings"], payload["orbpath"],
                              emit, payload.get("n_virtual", orbpath.DEFAULT_N_VIRTUAL))
    return {"orbpath": res, "orbpath_arrays": arrays}


# ====================================================================== apply (server)

_ids = {"n": 0}


def apply(session, out, revision):
    res = out["orbpath"]
    _ids["n"] += 1
    res["id"] = f"op{_ids['n']}"
    res["revision"] = revision
    session.results["orbpath"] = res
    arrays = dict(out["orbpath_arrays"])
    arrays["id"] = res["id"]
    arrays["cubes"] = {}
    session.store["orbpath"] = arrays
    return res


register(JobKind(KIND, "orbitus.features.orbdiagram:run", validate=validate, apply=apply, result_key="orbpath",
                 cleared_by_new_geometry=False, estimate_key="orbpath"))


# ============================================================================ routes

def route_options(app, q):
    """What the dialog offers for the current molecule."""
    import numpy as np
    from ..engine import options, orbpath, xyzio
    s = app.require_structure()
    with s.lock:
        symbols, X = list(s.symbols), np.array(s.coords, float)
        pg = (s.structure or {}).get("point_group", {}).get("schoenflies", "")
    ax2 = orbpath.find_ax2(symbols, X) if len(symbols) == 3 else None
    ax3 = orbpath.find_ax3(symbols, X)
    adj = orbpath.connectivity(symbols, X)
    bonds = [[i, j, round(float(np.linalg.norm(X[i] - X[j])), 4)] for i in range(len(symbols)) for j in sorted(adj[i]) if j > i]
    targets = []
    for e in options.example_list():
        if e["natoms"] != len(symbols):
            continue
        try:
            tsym, TY, _ = xyzio.read_file(options.example_path(e["id"]))
        except Exception:  # noqa: BLE001
            continue
        if tsym == symbols:
            # only structures that differ from the working one (the same one would be refused)
            if orbpath.align_target(symbols, X, np.asarray(TY, float))[1] < 1e-3:
                continue
            targets.append({"id": e["id"], "label": e["label"], "formula_html": e["formula_html"]})
    out = {"natoms": len(symbols), "point_group": pg, "bonds": bonds,
           "ax2": ax2, "angle_current": orbpath.measure(X, "angle", ax2) if ax2 else None,
           "ax3": ax3 if ax3 and pg in ("C3v", "D3h", "C3", "D3", "C3h") else None,
           "umbrella_current": orbpath.measure(X, "umbrella", ax3) if ax3 else None,
           "targets": targets, "n_virtual_default": orbpath.DEFAULT_N_VIRTUAL, "n_virtual_max": N_VIRTUAL_MAX}
    return 200, out


def _result_and_arrays(app):
    s = app.require_structure()
    with s.lock:
        res = s.results.get("orbpath")
        arr = s.store.get("orbpath")
    if not res or arr is None or arr.get("id") != res.get("id"):
        raise ApiError(404, "no_result", tr("ウォルシュ図・相関図の結果がありません．先に計算してください．",
                                            "There is no result of a Walsh / correlation diagram. Calculate one first."))
    return s, res, arr


def route_cube(app, q):
    from ..engine import calc, orbitals
    from ..server import App
    s, res, arr = _result_and_arrays(app)
    point = App._int(q.get("point"), "point")
    if not 0 <= point < len(arr["coords"]):
        raise ApiError(400, "bad_options", tr(f"点の番号 {point} は範囲外です（0 から {len(arr['coords']) - 1}）．",
                                              f"The point number {point} is out of range (0 to {len(arr['coords']) - 1})."))
    line = str(q.get("line") or "")
    points = App._points(q.get("points", "60"))
    for ch, ids in arr["line_ids"].items():
        if line in ids:
            m = ids.index(line)
            break
    else:
        raise ApiError(400, "bad_options", tr(f"線「{line}」はありません．", f"There is no line '{line}'."))
    key = (point, line, points)
    with s.lock:
        hit = arr["cubes"].get(key)
    if hit is None:
        ln = next(l for l in res["lines"] if l["id"] == line)
        mol = calc.build_mol(arr["symbols"], arr["coords"][point], arr["settings"])
        lab = ln["labels"][point] or f"MO {ln['mo_index'][point]}"
        x = res["path"]["x"][point]
        comment = (f"{''.join(arr['symbols'])} orbital path point {point} (x = {x:.4f}) line {line} ({lab}) "
                   f"E = {ln['energies_ev'][point]:.4f} eV")
        text, _ = orbitals.cube_text(mol, arr["C"][point][ch][:, m], points, comment)
        hit = text.encode("utf-8")
        with s.lock:
            arr["cubes"][key] = hit
            while len(arr["cubes"]) > 24:
                arr["cubes"].pop(next(iter(arr["cubes"])))
    return 200, (hit, "text/plain; charset=utf-8")


register_route("GET", "/api/orbpath/options", route_options)
register_route("GET", "/api/orbpath/cube", route_cube)


# =========================================================================== exports

def csv_text(res):
    """x, point group, energies, then one column per line (eV)."""
    def q(s):
        return '"' + str(s).replace('"', '""') + '"'
    unit = res["path"].get("unit") or ""
    head = [f"x ({unit})" if unit else "x (fraction)", "point_group", "E_tot (Ha)", "E_rel (kJ/mol)",
            "sum_occ (eV)", "min_overlap2_to_next"]
    for ln in res["lines"]:
        ch = "" if ln["channel"] == "restricted" else f"{ln['channel']} "
        head.append(f"{ch}{ln['label_start'] or '?'} -> {ln['label_end'] or '?'} [{ln['irrep_path'] or '?'}] "
                    f"occ {ln['occupation']:g} (eV)")
    rows = [",".join(q(h) for h in head)]
    mo = res["min_overlap2"]
    for k, p in enumerate(res["points"]):
        vals = [f"{p['x']:.6f}", q(p["point_group"]), f"{p['e_tot_ha']:.10f}", f"{p['e_rel_kjmol']:.4f}",
                f"{p['sum_occ_ev']:.6f}", f"{mo[k]:.4f}" if k < len(mo) else ""]
        vals += [f"{ln['energies_ev'][k]:.6f}" for ln in res["lines"]]
        rows.append(",".join(vals))
    return "\n".join(rows) + "\n"


def _name(app):
    s = app.session
    return s.structure["name"] if s.structure else "molecule"


def export_csv(app, body):
    s, res, _ = _result_and_arrays(app)
    path = os.path.join(s.workspace_dir(), f"{_name(app)}-orbital_path.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(csv_text(res))
    return path


def export_xyz(app, body):
    from ..engine import xyzio
    s, res, arr = _result_and_arrays(app)
    # comment lines in ASCII (some programs read XYZ as ASCII): deg / Angstrom / fraction
    unit = {"°": "deg", "Å": "Angstrom"}.get(res["path"].get("unit") or "", "(fraction)")
    parts = []
    for k, p in enumerate(res["points"]):
        parts.append(xyzio.xyz_text(arr["symbols"], arr["coords"][k],
                                    f"orbital path point {k + 1}/{len(res['points'])} x = {p['x']:.4f} {unit} "
                                    f"{p['point_group']} E = {p['e_tot_ha']:.10f} Ha"))
    path = os.path.join(s.workspace_dir(), f"{_name(app)}-orbital_path.xyz")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(parts))
    return path


register_export("orbpath_csv", export_csv)
register_export("orbpath_xyz", export_xyz)


# ========================================================================== estimate

def _estimate(ctx):
    """n points × (one HF/DFT SCF + labelling); correlated theories use HF only."""
    from ..engine import options
    req = ctx.get("request") or {}
    o = req.get("orbpath") if isinstance(req.get("orbpath"), dict) else {}
    try:
        n = max(3, min(61, int(o.get("n_points", 19))))
    except (TypeError, ValueError, OverflowError):
        n = 19
    st = ctx["settings"]
    t_scf = ctx["raw_times"]["scf"] - options.correlation_seconds(ctx["nao"], ctx["nelec"] or ctx["nao"], st["theory"],
                                                                   ctx["unrestricted"])
    return 0.5 + n * (max(0.05, t_scf) + 0.05)


def _register_estimate():
    from ..engine import options
    options.register_estimate("orbpath", _estimate)


_register_estimate()
