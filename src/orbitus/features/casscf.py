"""Feature module `casscf` (OrbiTUS 0.3, stage SD): CASSCF / CASCI with the active space
chosen on the energy-level diagram.

- job kind ``casscf`` (result key ``casscf``, cleared by a new geometry, stale on a
  settings change through ``result["settings"]``);
- ``GET /api/casscf/space``: what the selection mode needs (limits, π preset);
- ``GET /api/casscf/cube?index=&points=``: a natural orbital as a cube file;
- export ``casscf_csv``; estimate key ``casscf`` (``/api/estimate`` body ``casscf``).

Engine: ``orbitus.engine.casscf``. Heavy imports stay inside the functions.
"""

from __future__ import annotations

import os

from ..errors import ApiError
from ..jobkinds import JobKind, register
from ..registry import register_export, register_route
from ..engine import options

KIND = "casscf"
KEY = "casscf"

NEEDS_SCF = "先に ① エネルギー準位を計算してください．"


def _off(v):
    """A setting value that means 'not used' (solvent / dispersion of other stages)."""
    return v is None or v is False or (isinstance(v, str) and v.strip().lower() in ("", "none", "off", "no"))


def _same_settings(a, b):
    keys = set(a) | set(b)
    for k in keys:
        if k == "xc" and a.get("theory") != "dft":
            continue
        x, y = a.get(k), b.get(k)
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            if float(x) != float(y):
                return False
        elif x != y:
            return False
    return True


def _check_reference(app, st):
    """The stored SCF that the job will use; refusals with what to do."""
    s = app.session
    scf = s.results.get("scf")
    a = s.arrays
    if scf is None or a is None or a.get("revision") != s.revision or scf.get("revision") != s.revision:
        raise ApiError(400, "needs_scf", NEEDS_SCF)
    theory = st["theory"]
    if theory == "dft":
        raise ApiError(400, "needs_hf",
                       "CASSCF は HF の軌道から始めます．理論を「HF」にして ① を計算し直してください（DFT の軌道は使えません）．")
    if theory in options.CORRELATED:
        raise ApiError(400, "needs_hf",
                       f"{options.theory_label(st)} の設定では CASSCF を使えません．理論を「HF」にして ① を計算し直してください．")
    if options.resolve_method(st) == "unrestricted":
        raise ApiError(400, "needs_restricted",
                       "CASSCF には制限法の軌道（閉殻は RHF，開殻は ROHF）が必要です．計算方法を「制限」"
                       "（開殻なら「制限開殻」）にして ① を計算し直してください．")
    if not _off(st.get("solvent")):
        raise ApiError(400, "solvent_unsupported",
                       "溶媒（PCM）を入れた CASSCF はこのアプリではできません．溶媒を「なし」にして ① を計算し直してください．")
    if not _same_settings(a["settings"], st) or a.get("channels") != ["restricted"]:
        raise ApiError(400, "needs_scf",
                       "設定が ① を計算したときと変わっています．今の設定で ① を計算し直してください（または設定を元に戻してください）．")
    if scf.get("converged") is False:
        raise ApiError(400, "scf_not_converged",
                       "① の SCF が収束していないので，その軌道は CASSCF に使えません．構造や電荷・スピンを確認してください．")
    return scf, a


def _bool(v):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return bool(v)


def validate(app, structure, st, opts):
    from ..engine import casscf as eng
    scf, a = _check_reference(app, st)
    orbitals = opts.get("orbitals")
    if not isinstance(orbitals, list):
        raise ApiError(400, "cas_empty", "活性空間の軌道を 1 つ以上選んでください．")
    casci = _bool(opts.get("casci", False))
    try:
        nroots = int(opts.get("nroots", 1))
        spin = int(opts.get("spin", st["spin"]))
    except (TypeError, ValueError):
        raise ApiError(400, "bad_options", "スピン 2S と状態の数は整数で指定してください．")
    if not 1 <= nroots <= eng.MAX_ROOTS:
        raise ApiError(400, "bad_options", f"状態の数は 1 から {eng.MAX_ROOTS} の間にしてください．")
    occ = a["mo_occ"]["restricted"]
    labels = {int(o["index"]): o.get("label") or "" for o in scf["orbitals"]["restricted"]}
    try:
        space = eng.active_space(occ, orbitals, spin, casci, labels=labels)
    except eng.CasError as e:
        raise ApiError(400, e.code, e.message, e.detail)
    disp = scf.get("dispersion") if isinstance(scf.get("dispersion"), dict) else None
    e_hf = float(scf["e_tot_ha"])
    if disp and isinstance(disp.get("e_scf_ha"), (int, float)):
        e_hf = float(disp["e_scf_ha"])          # the stored total contains the dispersion term
    return {
        "casci": casci, "nroots": nroots, "space": space,
        "mo_coeff": a["mo_coeff"]["restricted"], "mo_energy": a["mo_energy"]["restricted"], "mo_occ": occ,
        "labels": {str(k): v for k, v in labels.items()},
        "e_hf_ha": e_hf,
        "dispersion": not _off(st.get("dispersion")),
        # dispersion set but its SCF energy without the term unknown: skip the 1e-8 Ha check
        "energy_offset_expected": not _off(st.get("dispersion")) and not (disp and "e_scf_ha" in disp),
    }


def run(payload, emit):
    from ..engine import casscf as eng
    try:
        res, arrays = eng.run(payload, emit)
    except eng.CasError as e:
        # the job manager reports exceptions as {code: "calc_failed"}: keep our message
        from ..engine.calc import CalcError
        raise CalcError(e.code, e.message, e.detail)
    if payload.get("dispersion"):
        res["note"] = (res["note"] + " 分散力補正は CASSCF のエネルギーに含めていません（HF のエネルギーも補正なしの値です）．"
                       "補正は構造だけで決まる定数なので，差 ΔE には影響しません．").strip()
    return {KEY: res, "no_coeff": arrays["no_coeff"]}


def apply(session, out, revision):
    import time
    res = out[KEY]
    res["revision"] = session.revision
    session.results[KEY] = res
    session.store[KEY] = {"no_coeff": out["no_coeff"], "settings": dict(res["settings"]),
                          "symbols": list(session.symbols), "coords": session.coords.copy(),
                          "revision": session.revision, "id": time.time_ns(), "cubes": {}}
    return res


def estimate_seconds(ctx):
    """Registered estimate: seconds (calibration machine, no safety factor) of the CAS
    described by ``request["casscf"] = {ncas, nelecas: [na, nb], casci, nroots}``; None without it."""
    from ..engine import casscf as eng
    req = ctx["request"].get("casscf")
    if not isinstance(req, dict):
        return None
    try:
        ncas = int(req["ncas"])
        na, nb = (int(x) for x in req["nelecas"])
        nroots = int(req.get("nroots", 1))
    except (KeyError, TypeError, ValueError):
        return None
    ndet = eng.n_determinants(ncas, na, nb)
    if ndet <= 0:
        return None
    return eng.cas_seconds(ndet, ctx["nao"], ncas, _bool(req.get("casci", False)), nroots)


# ------------------------------------------------------------------ routes

def route_space(app, query):
    """What the selection mode needs: limits and the π preset (computed once per SCF)."""
    import numpy as np
    from ..engine import calc, casscf as eng
    s = app.require_structure()
    with s.lock:
        scf = s.results.get("scf")
        a = s.arrays
        if scf is None or a is None or a.get("revision") != s.revision:
            raise ApiError(404, "no_result", NEEDS_SCF)
        cached = _SPACE_CACHE.get(a.get("scf_id"))
        if cached is not None:
            return 200, cached
        symbols, coords, settings, sym = a["symbols"], a["coords"], a["settings"], s.sym
    out = {"max_casscf": eng.MAX_CASSCF, "max_casci": eng.MAX_CASCI, "max_roots": eng.MAX_ROOTS,
           "pi": None, "pi_note": "", "nao": int(scf.get("nao") or 0)}
    if a.get("channels") == ["restricted"]:
        try:
            mol = calc.build_mol(symbols, coords, settings)
            e_ev = np.asarray(a["mo_energy"]["restricted"]) * eng.HARTREE_TO_EV
            homo = scf.get("homo")
            pi, why = eng.pi_selection(mol, sym, symbols, coords, a["mo_coeff"]["restricted"],
                                       a["mo_occ"]["restricted"], e_ev,
                                       homo["energy_ev"] if homo else float(np.max(e_ev)))
            out["pi"], out["pi_note"] = pi, why
        except Exception as exc:  # noqa: BLE001 - the preset is optional
            out["pi_note"] = f"π 軌道を判定できませんでした（{type(exc).__name__}）．"
    _SPACE_CACHE.clear()          # one SCF at a time
    _SPACE_CACHE[a.get("scf_id")] = out
    return 200, out


_SPACE_CACHE: dict = {}


def route_cube(app, query):
    from ..engine import calc, orbitals
    s = app.require_structure()
    index = app._int(query.get("index"), "index")
    points = app._points(query.get("points", 60))
    with s.lock:
        res = s.results.get(KEY)
        st = s.store.get(KEY)
        if res is None or st is None or st["revision"] != s.revision:
            raise ApiError(404, "no_result", "CASSCF の結果がありません．先に CASSCF を計算してください．")
        nat = [n["index"] for n in res["natural"]]
        if index not in nat:
            raise ApiError(400, "bad_options", f"軌道番号 {index} は活性空間の自然軌道ではありません．")
        key = (st["id"], index, points)
        if key in st["cubes"]:
            return 200, (st["cubes"][key].encode("utf-8"), "text/plain; charset=utf-8")
        k = nat.index(index)
        coeff = st["no_coeff"][:, k].copy()
        n = res["natural"][k]
        symbols, coords, settings = st["symbols"], st["coords"], st["settings"]
    mol = calc.build_mol(symbols, coords, settings)
    comment = (f"{s.structure['formula']} {res['method']}({sum(res['nelecas'])},{res['ncas']}) natural orbital "
               f"{index} ({n['label'] or '-'}) occupation {n['occupation']:.4f}")
    text, _ = orbitals.cube_text(mol, coeff, points, comment)
    with s.lock:
        if s.store.get(KEY) is st:
            if len(st["cubes"]) >= 24:
                st["cubes"].pop(next(iter(st["cubes"])))
            st["cubes"][key] = text
    return 200, (text.encode("utf-8"), "text/plain; charset=utf-8")


def export_csv(app, body):
    from ..engine import casscf as eng
    s = app.session
    res = s.results.get(KEY)
    if not res or res.get("revision") != s.revision:
        raise ApiError(404, "no_result", "CASSCF の結果がありません．先に CASSCF を計算してください．")
    na, nb = res["nelecas"]
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-{res['method']}_{na + nb}_{res['ncas']}.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(eng.csv_text(res))
    return path


register(JobKind(KIND, "orbitus.features.casscf:run", validate=validate, apply=apply, result_key=KEY,
                 estimate_key=KIND))
register_route("GET", "/api/casscf/space", route_space)
register_route("GET", "/api/casscf/cube", route_cube)
register_export("casscf_csv", export_csv)
options.register_estimate(KIND, estimate_seconds)
