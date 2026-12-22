"""Feature module `ligandfield` (OrbiTUS 0.3, stage SL): fragment-orbital interaction
diagram (fragment A | molecule | fragment B, charged fragments allowed) and the
ligand-field splitting of transition-metal complexes.

- Job kind ``fragdiagram`` (result key ``fragdiagram``, cleared by a new geometry):
  options ``{fragments: [{atoms, charge, spin}, {atoms, charge, spin}]}``. The SCF of
  the molecule is reused from ① when settings and geometry match, otherwise it is
  computed (and stored as the ① result, like the vibration job does). Restricted
  only (RHF / RKS, ROHF / ROKS).
- ``GET /api/fragdiagram/guess``: default fragments for the dialog.
- ``GET /api/fragdiagram/cube?column=A|B|M&index=&points=``: a fragment orbital
  (embedded at the molecule's geometry) or a molecular orbital of the result.
- ``GET /api/ligandfield[?channel]``: d-orbital splitting from the stored SCF (no job).
- Exports ``fragdiagram_csv``, ``ligandfield_csv``. Estimate keys ``fragdiagram`` (with a new
  molecular SCF) and ``fragdiagram_reuse`` (① reused: fragment SCFs only).
"""

from __future__ import annotations

import os

from ..errors import ApiError
from ..i18n import Text, get_language, tr
from ..jobkinds import JobKind, register
from ..registry import register_export, register_route
from ..engine import options

KIND = "fragdiagram"
KEY = "fragdiagram"


def _unrestricted(st):
    return options.resolve_method(st) == "unrestricted"


RESTRICTED_ONLY = Text("相互作用図は制限法（RHF / RKS，開殻は ROHF / ROKS）でしか描けません．"
                       "計算方法を「制限」にしてください（d 軌道の分裂は非制限のままでも表示できます）．",
                       "The interaction diagram is available only for restricted methods (RHF / RKS, or ROHF / ROKS for open-shell "
                       'molecules). Set the method to "Restricted (RHF / RKS)" (the d-orbital splitting can also be shown for an unrestricted '
                       "calculation).")


def _stored_mo(app, st):
    """MO arrays of ① when they belong to this geometry and these settings (restricted channel)."""
    import numpy as np
    s = app.session
    with s.lock:
        a = s.arrays
        scf = s.results.get("scf")
        if a is None or scf is None or a.get("revision") != s.revision or scf.get("revision") != s.revision:
            return None
        if a["channels"] != ["restricted"] or dict(a.get("settings") or {}) != dict(st):
            return None
        if not np.allclose(a["coords"], s.coords, atol=1e-10):
            return None
        orbs = scf["orbitals"]["restricted"]
        return {"mo_coeff": a["mo_coeff"]["restricted"].copy(), "mo_energy": a["mo_energy"]["restricted"].copy(),
                "mo_occ": a["mo_occ"]["restricted"].copy(), "fock": (a.get("fock") or {}).get("restricted"),
                "labels": [o["label"] for o in orbs], "irreps": [o["irrep"] for o in orbs],
                "converged": scf.get("converged", True)}


def validate(app, structure, st, opts):
    from ..engine import fragments
    s = app.session
    if len(s.symbols) < 2:
        raise ApiError(400, "needs_molecule", tr("原子 1 個ではフラグメントに分けられません．",
                                                  "A single atom cannot be divided into fragments."))
    if _unrestricted(st):
        raise ApiError(400, "needs_restricted", str(RESTRICTED_ONLY))
    try:
        frags = fragments.check_fragments(s.symbols, st, opts.get("fragments"))
    except fragments.FragmentError as e:
        raise ApiError(400, e.code, e.message, e.detail)
    from ..engine.calc import _basis_has  # noqa: F401  (basis already checked by the settings check)
    return {"fragments": frags, "mol_arrays": _stored_mo(app, st)}


def run(payload, emit):
    from ..engine import fragments
    try:
        res, store, scf_out = fragments.run(payload["symbols"], payload["coords"], payload["settings"],
                                            payload.get("sym") or {}, payload["fragments"],
                                            payload.get("mol_arrays"), emit)
    except fragments.FragmentError as e:
        from ..engine.calc import CalcError
        raise CalcError(e.code, e.message, e.detail)
    res["reused_scf"] = payload.get("mol_arrays") is not None
    out = {"fragdiagram": res, "store": store}
    if scf_out is not None:
        out.update(scf_out)
    return out


def apply(session, out, revision):
    res = out["fragdiagram"]
    res["revision"] = session.revision
    if "scf" in out:
        session.set_scf(out["scf"], out["arrays"], out["scf"]["settings"])
    import time
    store = dict(out["store"], revision=session.revision, id=time.time_ns(), cubes={})
    res["id"] = f"fd{store['id']}"
    session.results[KEY] = res
    session.store[KEY] = store
    return {"fragdiagram": res, "scf": session.results["scf"] if "scf" in out else None}


register(JobKind(KIND, f"{__name__}:run", validate=validate, apply=apply, result_key=KEY, estimate_key=KIND))


# ------------------------------------------------------------------ estimate

def estimate(ctx):
    """New molecular SCF + the fragment SCFs. Calibration (B3LYP/def2-SVP, load ≈ 10):
    the fragment part took 0.32–0.50 of the measured ① time ([Co(NH3)6]3+ 10.7 s / 33.9 s,
    [TiF6]2− 2.2 s / 4.4 s), so 0.5 × the SCF estimate; the molecule's SCF 1.0 ×."""
    if ctx["unrestricted"]:
        return None
    return 1.5 * ctx["raw_times"]["scf"] + 0.3


def estimate_reuse(ctx):
    """The same job when ① matches (the dialog picks this key then): the fragment SCFs only."""
    if ctx["unrestricted"]:
        return None
    return 0.5 * ctx["raw_times"]["scf"] + 0.3


options.register_estimate(KIND, estimate)
options.register_estimate(KIND + "_reuse", estimate_reuse)


# -------------------------------------------------------------------- routes

def route_guess(app, query):
    from ..engine import fragments
    s = app.require_structure()
    st = (s.results.get("scf") or {}).get("settings") or {}
    try:
        charge = int(query.get("charge", st.get("charge", 0)))
        spin = int(query.get("spin", st.get("spin", 0)))
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, "bad_options", tr("電荷とスピンは整数で指定してください．", "The charge and the spin must be integers."))
    with s.lock:
        symbols, coords = list(s.symbols), s.coords.copy()
    g = fragments.guess(symbols, coords, charge, spin)
    for f in g.get("fragments") or []:
        f["electrons"] = fragments.xyzio.n_electrons([symbols[i] for i in f["atoms"]], f["charge"])
    g["atoms"] = [{"index": i, "symbol": x} for i, x in enumerate(symbols)]
    g["d_block"] = fragments.d_block_atoms(symbols)
    g["groups"] = {x: fragments.D_BLOCK[x][0] for x in set(symbols) if x in fragments.D_BLOCK}
    return 200, g


def _result_and_store(app):
    s = app.require_structure()
    res = s.results.get(KEY)
    st = s.store.get(KEY)
    if res is None or st is None or st.get("revision") != s.revision:
        raise ApiError(404, "no_result", tr("相互作用図の結果がありません．先に「配位子場と相互作用図」を実行してください．",
                                             "There is no interaction diagram. Run \"Ligand field and interaction diagram\" first."))
    return s, res, st


def route_cube(app, query):
    from ..engine import calc, orbitals
    column = str(query.get("column") or "M").upper()
    if column not in ("A", "B", "M"):
        raise ApiError(400, "bad_options", tr("column は A，B，M のどれかです．", "column must be A, B or M."))
    index = app._int(query.get("index"), "index")
    points = app._points(query.get("points", 60))
    s, res, st = _result_and_store(app)
    with s.lock:
        key = (st["id"], column, index, points)
        if key in st["cubes"]:
            return 200, (st["cubes"][key].encode("utf-8"), "text/plain; charset=utf-8")
        if column == "M":
            C = st["C_mol"]
            orbs = res["molecule"]["orbitals"]
            what = "molecular orbital"
        else:
            k = "AB".index(column)
            C = st["C_frag"][k]
            orbs = res["fragments"][k]["orbitals"]
            what = f"fragment {column} ({res['fragments'][k]['label']}) orbital"
        if not 1 <= index <= C.shape[1]:
            raise ApiError(400, "bad_options", tr(f"軌道番号 {index} は範囲外です．", f"Orbital number {index} is out of range."))
        coeff = C[:, index - 1].copy()
        o = orbs[index - 1]
        settings = st["settings"]
        symbols, coords = list(s.symbols), s.coords.copy()
    mol = calc.build_mol(symbols, coords, settings)
    lab = o["label"] or o.get("atomic") or f"#{index}"
    comment = f"{s.structure['formula']} {what} {index} ({lab}) E = {o['energy_ev']:.4f} eV"
    text, _ = orbitals.cube_text(mol, coeff, points, comment)
    with s.lock:
        if s.store.get(KEY) is st:
            if len(st["cubes"]) >= 24:
                st["cubes"].pop(next(iter(st["cubes"])))
            st["cubes"][key] = text
    return 200, (text.encode("utf-8"), "text/plain; charset=utf-8")


def ligandfield_data(app):
    from ..engine import ligandfield as lf
    s = app.require_structure()
    with s.lock:
        a = s.arrays
        scf = s.results.get("scf")
        if a is None or scf is None or a.get("revision") != s.revision or "ovlp" not in a:
            raise ApiError(404, "no_result", tr("この構造の SCF の結果がありません．先に ① エネルギー準位を計算してください．",
                                                 "There is no SCF result for this structure. Run ① Calculate energy levels first."))
        frag = s.results.get(KEY)
        fst = s.store.get(KEY)
        if frag is not None and (fst is None or fst.get("revision") != s.revision
                                 or dict(fst.get("settings") or {}) != dict(a.get("settings") or {})):
            frag, fst = None, None
        symbols, coords = list(s.symbols), s.coords.copy()
        sym = s.sym
        pg = s.structure["point_group"]["schoenflies"]
        key = ("lf", a["scf_id"], frag.get("id") if frag else None, get_language())      # the object holds texts
        cache = s.dos_cache
        if key in cache:
            return cache[key]
    try:
        out = lf.analyze(a, scf, sym, symbols, coords, pg, frag, fst)
    except lf.LigandFieldError as e:
        raise ApiError(400, e.code, e.message)
    out["fragdiagram_id"] = frag.get("id") if frag else None
    with s.lock:
        if s.arrays is a:
            cache[key] = out
    return out


def route_ligandfield(app, query):
    return 200, ligandfield_data(app)


register_route("GET", "/api/fragdiagram/guess", route_guess)
register_route("GET", "/api/fragdiagram/cube", route_cube)
register_route("GET", "/api/ligandfield", route_ligandfield)


# ------------------------------------------------------------------- exports

def export_fragdiagram_csv(app, body):
    from ..engine import fragments
    s, res, st = _result_and_store(app)
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-fragdiagram.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(fragments.csv_text(res))
    return path


def export_ligandfield_csv(app, body):
    from ..engine import ligandfield as lf
    s = app.session
    data = ligandfield_data(app)
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-ligandfield.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(lf.csv_text(data, s.results["scf"]["orbitals"]))
    return path


register_export("fragdiagram_csv", export_fragdiagram_csv)
register_export("ligandfield_csv", export_ligandfield_csv)
