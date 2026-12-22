"""Registries of version 0.3 (job kinds, exports, routes, settings, mean-field hooks)
and the public symmetry helpers (table_info, ao_representations, function_irreps,
direct_product)."""

import importlib
import json
import os
import subprocess
import sys

import numpy as np
import pytest

from conftest import prepare, settings
from orbitus import features, jobkinds, registry
from orbitus.engine import calc, options, symmetry


# ------------------------------------------------------------ core registry
# Feature modules (FEATURES) register more kinds, settings, hooks and estimates:
# these tests check what the core guarantees (its entries, first and in order)
# and that test registrations appear and disappear, not that nothing else exists.

CORE_SETTINGS = {"theory": "hf", "xc": "b3lyp", "basis": "sto-3g", "charge": 0, "spin": 0, "method": "auto"}
CORE_ESTIMATE_KEYS = {"scf": "scf", "optimize": "optimize", "vibration": "vibration", "scan": "scan"}

def test_core_registrations():
    features.load_all()
    kinds = [jk.kind for jk in jobkinds.all_kinds()]
    assert kinds[:7] == ["scf", "optimize", "vibration", "modiagram", "scan", "_sleep", "_crash"]
    keys = [k for k, _, _ in jobkinds.result_keys()]
    assert keys[:5] == ["scf", "optimize", "vibration", "modiagram", "scans"]
    assert jobkinds.get("scan").list_max == 8 and not jobkinds.get("scan").cleared_by_new_geometry
    assert set(registry.EXPORTS) >= {"structure_xyz", "orbital_cube", "vibration_xyz", "modiagram_html",
                                     "dos_csv", "scan_csv", "figure_png", "results_json"}
    assert options.setting_keys()[:6] == list(CORE_SETTINGS)
    assert list(options.DEFAULT_SETTINGS.items())[:6] == list(CORE_SETTINGS.items())
    assert options.normalize_settings({}) == options.DEFAULT_SETTINGS
    # the core adds no hook (hooks of features only)
    for hook in calc.MF_HOOKS + calc.SCF_RESULT_HOOKS:
        assert callable(hook) and getattr(hook, "__module__", "") not in ("orbitus.features.core", "orbitus.engine.calc")
    assert jobkinds.get(["scf"]) is None


def test_app_registers_everything_by_itself(tmp_path):
    """In a new process, where conftest.py has not loaded the features: starting the server part is
    enough, and gives the same registrations in the same order as in this process."""
    code = ("import json, sys\nfrom orbitus import jobkinds, registry, server\nfrom orbitus.engine import options\n"
            "server.App(sys.argv[1])\n"
            "print(json.dumps([[k.kind for k in jobkinds.all_kinds()], [k[0] for k in jobkinds.result_keys()],\n"
            "                  options.setting_keys(), options.setting_keys('crystal'), list(registry.EXPORTS)]))\n")
    p = subprocess.run([sys.executable, "-c", code, str(tmp_path / "ws")], capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout.strip().splitlines()[-1]) == [
        [k.kind for k in jobkinds.all_kinds()], [k[0] for k in jobkinds.result_keys()],
        options.setting_keys(), options.setting_keys("crystal"), list(registry.EXPORTS)]


def test_settings_by_structure_kind():
    options.register_setting("_crystal_only", 3, lambda v, s: int(v), structure_kinds=("crystal",))
    try:
        assert "_crystal_only" not in options.normalize_settings({"_crystal_only": 5})
        assert "_crystal_only" not in options.DEFAULT_SETTINGS
        st = options.normalize_settings({"_crystal_only": "5"}, "crystal")
        # stage SF registers the real crystal settings too (crystal_xc, kmesh, ...)
        assert st["_crystal_only"] == 5 and not set(st) & set(options.DEFAULT_SETTINGS)
        assert options.structure_kinds() == ["molecule", "crystal"]
    finally:
        options.unregister_setting("_crystal_only")
    assert "_crystal_only" not in options.setting_keys("crystal")


# ---------------------------------------------- a dummy feature, end to end

@pytest.fixture(scope="module")
def dummy():
    features.load_all()
    before = (list(calc.MF_HOOKS), list(calc.SCF_RESULT_HOOKS), options.setting_keys(),
              [jk.kind for jk in jobkinds.all_kinds()], dict(registry.EXPORTS), dict(registry.ROUTES))
    mod = importlib.import_module("registry_dummy_feature")
    mod.register_all()
    assert mod.mf_hook in calc.MF_HOOKS and mod.result_hook in calc.SCF_RESULT_HOOKS
    assert options.setting_keys()[-1] == mod.SETTING and jobkinds.get(mod.KIND) is not None
    yield mod
    mod.unregister_all()
    assert jobkinds.get(mod.KIND) is None and mod.SETTING not in options.DEFAULT_SETTINGS
    assert registry.get_route("GET", "/api/dummy") is None
    # every list is back to its previous content
    assert (list(calc.MF_HOOKS), list(calc.SCF_RESULT_HOOKS), options.setting_keys(),
            [jk.kind for jk in jobkinds.all_kinds()], dict(registry.EXPORTS), dict(registry.ROUTES)) == before


def test_dummy_feature_end_to_end(dummy, server):
    st, m = server.get("/api/meta")
    assert m["setting_keys"][-1] == dummy.SETTING and m["setting_keys"][:6] == options.setting_keys()[:6]
    assert m["setting_keys_by_kind"]["molecule"] == m["setting_keys"]
    assert m["setting_keys"][:6] == list(CORE_SETTINGS)
    assert m["defaults"]["settings"][dummy.SETTING] == 0.0

    st, r = server.post("/api/structure", {"example": "H2"})
    assert st == 200
    st, s = server.get("/api/state")
    assert s["results"][dummy.KEY] == [] and list(s["results"])[:5] == ["scf", "optimize", "vibration",
                                                                       "modiagram", "scans"]
    # refusal from validate, unchanged error format
    st, r = server.post("/api/jobs", {"kind": dummy.KIND, "settings": {}, "options": {"n": 0}})
    assert st == 400 and r["error"]["code"] == "bad_dummy"
    # the registered setting is normalised and refused like the core ones
    st, r = server.post("/api/jobs", {"kind": dummy.KIND, "settings": {dummy.SETTING: 5}, "options": {}})
    assert st == 400 and r["error"]["code"] == "bad_settings"
    # first without an SCF, then with the stored MO coefficients in the payload
    r = server.run_job(dummy.KIND, {dummy.SETTING: 0.25}, {"n": 4})
    assert r["status"] == "done", r
    res = r["result"]
    assert res["level_shift"] == 0.25          # the MF hook ran in the worker
    assert res["n"] == 4 and res["sum"] == 6.0 and res["mo_shape"] is None
    assert res["id"] == f"{dummy.KEY}1" and "leak" not in res
    assert any(ev["type"] == "dummy_event" and ev["value"] == 6.0 for ev in r["all_events"])
    assert server.run_job("scf")["status"] == "done"
    for n in (2, 3):
        r = server.run_job(dummy.KIND, {}, {"n": n})
        assert r["status"] == "done", r
        assert r["result"]["mo_shape"] == [2, 2] and r["result"]["level_shift"] == 0.0
    st, s = server.get("/api/state")
    assert [d["id"] for d in s["results"][dummy.KEY]] == [f"{dummy.KEY}2", f"{dummy.KEY}3"]   # list_max 2
    assert all("leak" not in d for d in s["results"][dummy.KEY])
    assert server.httpd.app.session.store[dummy.KEY].shape == (3, 3)
    # export, routes (query / body / bytes / ApiError)
    st, r = server.post("/api/export", {"what": "dummy_txt"})
    assert st == 200 and os.path.isfile(r["path"])
    with open(r["path"], encoding="utf-8") as f:
        assert f.read() == "2"
    st, r = server.post("/api/export", {"what": "results_json"})
    assert st == 200
    with open(r["path"], encoding="utf-8") as f:
        assert '"leak"' not in f.read()
    st, r = server.get("/api/dummy?a=1&b=x")
    assert st == 200 and r == {"query": {"a": "1", "b": "x"}, "store_shape": [3, 3]}
    st, r = server.post("/api/dummy/echo", {"x": [1, 2]})
    assert st == 201 and r == {"echo": {"x": [1, 2]}}
    st, r = server.get("/api/dummy/bytes", text=True)
    assert st == 200 and r == "hello"
    st, r = server.get("/api/dummy?fail=1")
    assert st == 400 and r["error"] == {"code": "dummy_fail", "message": "失敗しました．", "detail": "detail text"}
    st, r = server.get("/api/dummy", token=False)
    assert st == 403 and r["error"]["code"] == "bad_token"
    # a new structure drops the result and the stored arrays
    server.post("/api/structure", {"example": "H2"})
    assert server.httpd.app.session.store == {}
    st, s = server.get("/api/state")
    assert s["results"][dummy.KEY] == []


def test_internal_and_unknown_kinds_refused(server):
    server.post("/api/structure", {"example": "H2"})
    for kind in ("_sleep", "_crash", "nonsense", ["scf"], None):
        st, r = server.post("/api/jobs", {"kind": kind, "settings": {}})
        assert st == 400 and r["error"]["code"] == "bad_kind", kind
    st, r = server.post("/api/export", {"what": "nonsense"})
    assert st == 400 and r["error"]["code"] == "bad_export"


def test_wrong_structure_kind(server):
    server.post("/api/structure", {"example": "H2"})
    sess = server.httpd.app.session
    sess.structure["kind"] = "crystal"
    try:
        st, r = server.post("/api/jobs", {"kind": "scf", "settings": {}})
        assert st == 400 and r["error"]["code"] == "wrong_structure_kind"
        assert r["error"]["message"] == "この計算は分子でだけ使えます．"
    finally:
        sess.structure.pop("kind")


def test_session_store_and_replace_geometry(tmp_path):
    from orbitus.session import Session
    s = Session(str(tmp_path))
    s.load(*prepare("H2")[:2], "H2")
    s.results["scans"].append({"id": "s1"})
    s.results["scf"] = {"x": 1}
    s.store["scans"] = np.zeros(2)
    s.store["scf"] = np.zeros(2)
    s.replace_geometry(s.coords, s.structure["point_group"], s.sym)
    assert s.results["scans"] == [{"id": "s1"}] and s.results["scf"] is None
    assert list(s.store) == ["scans"]
    s.clear_scans()
    assert s.store == {} and s.results["scans"] == []


# ------------------------------------------------------- symmetry helpers

def _ico():
    phi = (1 + 5 ** 0.5) / 2
    V = []
    for a in (-1, 1):
        for b in (-phi, phi):
            V += [(0, a, b), (a, b, 0), (b, 0, a)]
    return ["B"] * 12, np.array(V, float) * 0.9


def _fi(name):
    return symmetry.function_irreps(prepare(name)[3])


def _groups(f):
    return {k: f[k] for k in ("vector", "rotation", "quadratic")}


# Expected values written from the standard character tables (Cotton; Atkins).
# The class names of the working frame fix the axes: C2v classes sgvxz / sgvyz
# (H2O lies in the yz plane), D2h C2 (z), C2x, C2y; the other groups have the
# principal axis along z, and XeF4 has its F atoms on the C2' axes x and y.
EXPECTED = {
    "H2O": ("C2v", {"vector": {"a1": ["z"], "b1": ["x"], "b2": ["y"]},
                    "rotation": {"a2": ["rz"], "b1": ["ry"], "b2": ["rx"]},
                    "quadratic": {"a1": ["x2", "y2", "z2"], "a2": ["xy"], "b1": ["xz"], "b2": ["yz"]}}),
    "NH3": ("C3v", {"vector": {"a1": ["z"], "e": ["x", "y"]},
                    "rotation": {"a2": ["rz"], "e": ["rx", "ry"]},
                    "quadratic": {"a1": ["x2+y2", "z2"], "e": ["x2-y2", "xy", "xz", "yz"]}}),
    "C2H4": ("D2h", {"vector": {"b1u": ["z"], "b2u": ["y"], "b3u": ["x"]},
                     "rotation": {"b1g": ["rz"], "b2g": ["ry"], "b3g": ["rx"]},
                     "quadratic": {"ag": ["x2", "y2", "z2"], "b1g": ["xy"], "b2g": ["xz"], "b3g": ["yz"]}}),
    "BF3": ("D3h", {"vector": {"e'": ["x", "y"], "a2''": ["z"]},
                    "rotation": {"a2'": ["rz"], "e''": ["rx", "ry"]},
                    "quadratic": {"a1'": ["x2+y2", "z2"], "e'": ["x2-y2", "xy"], "e''": ["xz", "yz"]}}),
    "C6H6": ("D6h", {"vector": {"a2u": ["z"], "e1u": ["x", "y"]},
                     "rotation": {"a2g": ["rz"], "e1g": ["rx", "ry"]},
                     "quadratic": {"a1g": ["x2+y2", "z2"], "e1g": ["xz", "yz"], "e2g": ["x2-y2", "xy"]}}),
    "XeF4": ("D4h", {"vector": {"a2u": ["z"], "eu": ["x", "y"]},
                     "rotation": {"a2g": ["rz"], "eg": ["rx", "ry"]},
                     "quadratic": {"a1g": ["x2+y2", "z2"], "b1g": ["x2-y2"], "b2g": ["xy"], "eg": ["xz", "yz"]}}),
    "CH4": ("Td", {"vector": {"t2": ["x", "y", "z"]}, "rotation": {"t1": ["rx", "ry", "rz"]},
                   "quadratic": {"a1": ["x2+y2+z2"], "e": ["2z2-x2-y2", "x2-y2"], "t2": ["xy", "xz", "yz"]}}),
    "SF6": ("Oh", {"vector": {"t1u": ["x", "y", "z"]}, "rotation": {"t1g": ["rx", "ry", "rz"]},
                   "quadratic": {"a1g": ["x2+y2+z2"], "eg": ["2z2-x2-y2", "x2-y2"],
                                 "t2g": ["xy", "xz", "yz"]}}),
    "CO2": ("Dinfh", {"vector": {"σu+": ["z"], "πu": ["x", "y"]}, "rotation": {"σg-": ["rz"], "πg": ["rx", "ry"]},
                      "quadratic": {"σg+": ["x2+y2", "z2"], "πg": ["xz", "yz"], "δg": ["x2-y2", "xy"]}}),
    "HCN": ("Cinfv", {"vector": {"σ+": ["z"], "π": ["x", "y"]}, "rotation": {"σ-": ["rz"], "π": ["rx", "ry"]},
                      "quadratic": {"σ+": ["x2+y2", "z2"], "π": ["xz", "yz"], "δ": ["x2-y2", "xy"]}}),
}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_function_irreps_standard_tables(name):
    group, want = EXPECTED[name]
    s, W, pg, sym = prepare(name)
    assert pg["schoenflies"] == group
    f = symmetry.function_irreps(sym)
    assert _groups(f) == want
    # single components agree with the groups
    for label in ("vector", "rotation"):
        for irrep, comps in want[label].items():
            for c in comps:
                assert f[c] == irrep


def test_function_irreps_single_components():
    f = _fi("NH3")
    assert f["z2"] == "a1" and f["x2"] is None and f["xy"] == "e"
    f = _fi("H2O")
    assert (f["x"], f["y"], f["z"], f["rz"], f["xy"]) == ("b1", "b2", "a1", "a2", "a2")
    f = _fi("CO2")
    assert f["x2+y2"] == "σg+" and f["x2-y2"] == "δg" and f["x2"] is None


def test_function_irreps_ih_and_other_kinds():
    W, pg, sym = symmetry.analyze(*_ico(), 0.1, True)
    assert pg["schoenflies"] == "Ih"
    assert _groups(symmetry.function_irreps(sym)) == {
        "vector": {"t1u": ["x", "y", "z"]}, "rotation": {"t1g": ["rx", "ry", "rz"]},
        "quadratic": {"ag": ["x2+y2+z2"], "hg": ["2z2-x2-y2", "x2-y2", "xy", "xz", "yz"]}}
    f = _fi("H3PO4")                      # C1
    assert f["x"] == "a" and f["quadratic"] == {"a": ["x2", "y2", "z2", "xy", "xz", "yz"]}
    assert symmetry.function_irreps(prepare("He")[3]) is None          # atom
    assert symmetry.function_irreps(prepare("S8")[3]) is None          # D4d: no table
    for name in ("He", "S8", "H3PO4", "CO2"):
        assert symmetry.table_info(prepare(name)[3]) is None


def test_table_info_and_direct_product():
    s, W, pg, sym = prepare("C6H6")
    info = symmetry.table_info(sym)
    assert info["irreps"] == [n[0].lower() + n[1:] for n in pg["irreps"]]
    assert info["characters"].shape == (12, 24) and info["dims"][info["irreps"].index("e1u")] == 2
    # characters are those of the operations: χ_vector(R) = tr(R) = χ(a2u) + χ(e1u)
    tr = np.array([np.trace(R) for R in sym["ops"]])
    ch = dict(zip(info["irreps"], info["characters"]))
    assert np.allclose(tr, ch["a2u"] + ch["e1u"])
    assert symmetry.direct_product(sym, "e1u", "E1U") == {"a1g": 1, "a2g": 1, "e2g": 1}
    assert symmetry.direct_product(sym, "b1u", "e2g") == {"e1u": 1}
    assert symmetry.direct_product(sym, "a2u", "a2u") == {"a1g": 1}
    sym_td = prepare("CH4")[3]
    assert symmetry.direct_product(sym_td, "t2", "t2") == {"a1": 1, "e": 1, "t1": 1, "t2": 1}
    with pytest.raises(ValueError):
        symmetry.direct_product(sym, "x", "a1g")
    with pytest.raises(ValueError):
        symmetry.direct_product(prepare("CO2")[3], "σg+", "πu")
    # complex-pair rows of CrystOD (C3: "E" = 1E + 2E): norm 2, still counted once
    w = symmetry.table_info({"kind": "table", "hm": "3", "ops": [np.eye(3)] * 3,
                             "classes": ["E", "C3", "C3"], "tolerance": 0.1})
    assert w["norms"] == [1.0, 2.0]


def test_ao_representations_convention():
    s, W, pg, sym = prepare("NH3")
    mol = calc.build_mol(s, W, settings(basis="6-31g*"))
    S, G = symmetry.ao_representations(mol, sym)
    assert len(G) == len(sym["ops"]) and np.allclose(S, mol.intor_symmetric("int1e_ovlp"))
    rng = np.random.default_rng(1)
    c = rng.normal(size=mol.nao_nr())
    pts = rng.normal(size=(40, 3)) * 1.5
    ao = mol.eval_gto("GTOval_sph", pts)
    for R, Gk in zip(sym["ops"], G):
        # G_R c are the coefficients of (O_R φ)(r) = φ(R^-1 r)
        assert np.allclose(ao @ (Gk @ c), mol.eval_gto("GTOval_sph", pts @ R) @ c, atol=1e-10)
    assert symmetry.ao_representations(calc.build_mol(["He"], [[0, 0, 0]], settings()), prepare("He")[3])[1] == []


# ------------------------------------- follow-up: estimates, per-kind checks

def test_registered_estimate(server):
    server.post("/api/structure", {"example": "C6H6"})
    body = {"settings": {"basis": "6-31g"}, "scan": {"n_points": 11}}
    st, before = server.post("/api/estimate", body)
    assert st == 200 and before["ok"] and "dummy_est" not in before["cost"]
    seen = {}

    def est(ctx):
        seen.update(ctx)
        return None if ctx["request"].get("skip") else 2.0 * ctx["raw_times"]["scf"] + ctx["request"].get("extra", 0)

    options.register_estimate("dummy_est", est)
    try:
        st, r = server.post("/api/estimate", dict(body, extra=10))
        assert st == 200 and r["ok"]
        # core numbers unchanged
        assert {k: r["seconds"][k] for k in before["seconds"]} == before["seconds"]
        assert {k: r["cost"][k] for k in before["cost"]} == before["cost"] and r["hint"] == before["hint"]
        t = options.estimate_times(66, 12, "hf", False, 42, 11)
        assert r["seconds"]["scf"] == round(t["scf"], 1)
        assert seen["nao"] == 66 and seen["natoms"] == 12 and seen["nelec"] == 42 and seen["n_scan"] == 11
        want = (2.0 * t["scf"] / options.SAFETY + 10) * options.SAFETY
        assert r["seconds"]["dummy_est"] == round(want, 1)
        assert r["cost"]["dummy_est"] == options._class(want) == "medium"
        st, r = server.post("/api/estimate", dict(body, skip=True))
        assert "dummy_est" not in r["cost"] and "dummy_est" not in r["seconds"]
    finally:
        options.unregister_estimate("dummy_est")
    st, m = server.get("/api/meta")
    assert {k: m["estimate_keys"].get(k) for k in CORE_ESTIMATE_KEYS} == CORE_ESTIMATE_KEYS
    assert "_sleep" not in m["estimate_keys"] and "_crash" not in m["estimate_keys"]
    # every listed estimate key is a job kind's estimate_key
    assert all(jobkinds.get(k) is not None and jobkinds.get(k).estimate_key == v for k, v in m["estimate_keys"].items())


def test_settings_check_and_estimator_per_structure_kind(server):
    server.post("/api/structure", {"example": "H2"})
    sess = server.httpd.app.session
    calls = []

    def check(app, structure, st):
        calls.append(dict(st))
        if st["_kpts"] > 8:
            raise registry_api_error()

    def registry_api_error():
        from orbitus.errors import ApiError
        return ApiError(400, "bad_kpts", "k 点が多すぎます．")

    old_check, old_est = registry.get_settings_check("crystal"), registry.get_estimator("crystal")
    options.register_setting("_kpts", 4, lambda v, s: int(v), structure_kinds=("crystal",))
    registry.register_settings_check("crystal", check)
    registry.register_estimator("crystal", lambda app, body: {"ok": True, "cost": {"bands": "light"},
                                                            "settings": app.settings_for(body.get("settings"))})
    sess.structure["kind"] = "crystal"
    try:
        st, r = server.post("/api/estimate", {"settings": {"_kpts": 2, "basis": "6-31g"}})
        assert st == 200 and r["ok"] and r["cost"] == {"bands": "light"} and r["settings"]["_kpts"] == 2
        # molecule checks not run, molecule keys dropped (other crystal settings may exist)
        assert len(calls) == 1 and calls[0]["_kpts"] == 2 and not set(calls[0]) & set(CORE_SETTINGS)
        assert not set(r["settings"]) & set(CORE_SETTINGS)
        with pytest.raises(Exception) as e:
            server.httpd.app.settings_for({"_kpts": 9})
        assert e.value.code == "bad_kpts"
    finally:
        sess.structure.pop("kind")
        registry.unregister_settings_check("crystal")
        registry.unregister_estimator("crystal")
        if old_check is not None:
            registry.register_settings_check("crystal", old_check)
        if old_est is not None:
            registry.register_estimator("crystal", old_est)
        options.unregister_setting("_kpts")
    assert registry.get_settings_check("crystal") is old_check and registry.get_estimator("crystal") is old_est
    # molecules as before
    st, r = server.post("/api/estimate", {"settings": {"spin": 1}})
    assert st == 200 and not r["ok"] and r["code"] == "bad_spin"
    sess.structure["kind"] = "liquid"
    try:
        st, r = server.post("/api/estimate", {"settings": {}})
        assert st == 200 and not r["ok"] and r["code"] == "no_estimate"
    finally:
        sess.structure.pop("kind")


def test_scf_result_hook(dummy, server):
    server.post("/api/structure", {"example": "H2"})
    r = server.run_job("dummy_scf", {dummy.SETTING: 0.5})
    assert r["status"] == "done", r
    # the hook saw the mean-field object after MF_HOOKS; a failing hook is only logged
    assert r["result"]["dummy_solvent"] == {"level_shift": 0.5}
    assert any("SCF result hook bad_hook failed" in ev.get("text", "") for ev in r["all_events"])
    # a hook with an `emit` parameter can log into the job (the 4-argument hooks above still work)
    assert any(ev.get("text", "").startswith("dummy log hook: E = ") for ev in r["all_events"])
    st, s = server.get("/api/state")
    assert s["results"]["scf"]["dummy_solvent"] == {"level_shift": 0.5}
    # the core scf kind (worker without the dummy module) is unchanged
    r = server.run_job("scf")
    assert r["status"] == "done" and "dummy_solvent" not in r["result"]
