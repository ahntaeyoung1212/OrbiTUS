"""A dummy feature for tests/test_registry.py (not listed in orbitus.features.FEATURES).

Everything is registered at import, like a real feature module: the worker
process imports this module when it resolves the runner, so the setting and the
mean-field hook exist there too.
"""

import numpy as np

from orbitus import jobkinds, registry
from orbitus.engine import calc, options
from orbitus.errors import ApiError

KIND = "dummy_feature"
KEY = "dummies"
SETTING = "dummy_shift"


def _norm_shift(value, settings):
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise options.SettingsError("bad_settings", "dummy_shift は数値です．")
    if not 0.0 <= v <= 1.0:
        raise options.SettingsError("bad_settings", "dummy_shift は 0 から 1 です．")
    return v


def mf_hook(mf, mol, settings):
    mf.level_shift = settings.get(SETTING, 0.0)
    return mf


def result_hook(res, mf, mol, settings):
    res["dummy_solvent"] = {"level_shift": float(mf.level_shift)}   # mf is after MF_HOOKS


def bad_hook(res, mf, mol, settings):
    raise RuntimeError("broken hook")


def log_hook(res, mf, mol, settings, emit=None):
    """A hook that names ``emit`` gets the job's event function (integration, item 2)."""
    if emit is not None:
        emit("log", text=f"dummy log hook: E = {mf.e_tot:.6f}")


def validate(app, structure, settings, opts):
    n = opts.get("n", 3)
    if not isinstance(n, int) or n < 1:
        raise ApiError(400, "bad_dummy", "n は 1 以上の整数です．")
    extra = {"n": n, "vector": np.arange(n, dtype=float)}       # an array in the payload
    a = app.session.arrays
    if a is not None:                                           # stored arrays of the last SCF
        extra["mo_coeff"] = a["mo_coeff"][a["channels"][0]]
    return extra


def run(payload, emit):
    emit("stage", text="dummy")
    mol = calc.build_mol(payload["symbols"], payload["coords"], payload["settings"])
    mf = calc.make_mf(mol, payload["settings"])
    emit("dummy_event", value=float(payload["vector"].sum()))
    mo = payload.get("mo_coeff")
    return {KEY: {"level_shift": float(mf.level_shift), "n": payload["n"],
                  "sum": float(payload["vector"].sum()),
                  "mo_shape": list(mo.shape) if mo is not None else None},
            "big": np.ones((payload["n"], payload["n"]))}


def apply(session, out, revision):
    jk = jobkinds.get(KIND)
    res = session.apply_default(jk, out)
    session.store[KEY] = out["big"]
    res["leak"] = np.zeros(4)                                   # must not reach the page
    return res


def run_scf(payload, emit):
    """The core SCF, run in a worker that imported this module (so the hooks above exist there)."""
    from orbitus.features import core
    return core.run_scf(payload, emit)


def export_txt(app, body):
    import os
    s = app.session
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-dummy.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(len(s.results[KEY])))
    return path


def route_get(app, query):
    if "fail" in query:
        raise ApiError(400, "dummy_fail", "失敗しました．", "detail text")
    big = app.session.store.get(KEY)
    return 200, {"query": query, "store_shape": list(big.shape) if big is not None else None}


def route_post(app, body):
    return 201, {"echo": body}


def route_bytes(app, query):
    return 200, (b"hello", "text/plain; charset=utf-8")


def register_all():
    options.register_setting(SETTING, 0.0, _norm_shift)
    if mf_hook not in calc.MF_HOOKS:
        calc.MF_HOOKS.append(mf_hook)
    for h in (bad_hook, result_hook, log_hook):
        if h not in calc.SCF_RESULT_HOOKS:
            calc.SCF_RESULT_HOOKS.append(h)
    jobkinds.register(jobkinds.JobKind(KIND, f"{__name__}:run", validate=validate, apply=apply,
                                       result_key=KEY, list_max=2))
    from orbitus.features import core
    jobkinds.register(jobkinds.JobKind("dummy_scf", f"{__name__}:run_scf", apply=core.apply_scf, result_key="scf"))
    registry.register_export("dummy_txt", export_txt)
    registry.register_route("GET", "/api/dummy", route_get)
    registry.register_route("POST", "/api/dummy/echo", route_post)
    registry.register_route("GET", "/api/dummy/bytes", route_bytes)


def unregister_all():
    options.unregister_setting(SETTING)
    if mf_hook in calc.MF_HOOKS:
        calc.MF_HOOKS.remove(mf_hook)
    for h in (bad_hook, result_hook, log_hook):
        if h in calc.SCF_RESULT_HOOKS:
            calc.SCF_RESULT_HOOKS.remove(h)
    jobkinds.unregister(KIND)
    jobkinds.unregister("dummy_scf")
    registry.unregister_export("dummy_txt")
    registry.unregister_route("GET", "/api/dummy")
    registry.unregister_route("POST", "/api/dummy/echo")
    registry.unregister_route("GET", "/api/dummy/bytes")


register_all()
