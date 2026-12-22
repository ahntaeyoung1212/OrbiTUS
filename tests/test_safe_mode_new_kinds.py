"""The job kinds that 0.3.0 added, through the 0.2.4 worker machinery.

Each kind (and the general-coordinate scan) runs its smallest case twice through the real
server and JobManager: in a normal worker, and in a safe-mode worker (1 thread, the
safe-mode PySCF memory limit) as after a crash. Both must finish with the same numbers.
Two new kinds also run with a first worker that dies: the retry in safe mode answers.
"""
import dataclasses

import numpy as np
import pytest

from orbitus import THREAD_VARS, jobkinds, sysinfo
from orbitus.engine import crystal_calc

from test_reaction_ts import HCN_GUESS, _load_text

HF = {"theory": "hf", "basis": "sto-3g"}
SZV = {"crystal_xc": "lda", "crystal_basis": "gth-szv", "kmesh": 2, "ke_cutoff": "auto", "smearing": "auto"}
ANGLE = {"type": "angle", "atoms": [1, 0, 2]}
FRAGS = [{"atoms": [0], "charge": 0, "spin": 0}, {"atoms": [1, 2], "charge": 0, "spin": 0}]

# kind -> (numbers compared, relative tolerance, absolute tolerance)
KEYS = {
    "raman": (lambda r: [m["raman_activity"] for m in r["modes"]] + [r["polarizability_iso_au"]], 1e-6, 1e-6),
    "excited": (lambda r: [s["energy_ev"] for s in r["excited"]["states"]], 0, 1e-6),
    "orbpath": (lambda r: r["sum_occ_ev"], 0, 1e-6),
    "scan": (lambda r: [p["e_tot_ha"] for p in r["points"]], 0, 1e-8),
    "fragdiagram": (lambda r: [r["fragdiagram"][k]["energy_ev"] for k in ("homo", "lumo")], 0, 1e-6),
    "casscf": (lambda r: [r["e_cas_ha"]], 0, 1e-7),
    "tsearch": (lambda r: [r["ts"]["e_tot_ha"]], 0, 1e-7),
    "irc": (lambda r: [r["barrier_forward_kjmol"], r["barrier_reverse_kjmol"]], 0, 1e-2),
    "crystal_scf": (lambda r: [r["e_tot_ha"], r["fermi_ev"]], 0, 1e-7),
    "crystal_bands": (lambda r: np.ravel(r["energies_ev"]), 0, 1e-6),
    "crystal_dos": (lambda r: [r["sum_rules"][k] for k in ("electrons", "band_energy_ev", "sum_icoop_all_pairs")],
                    0, 1e-6),
    "crystal_bridge": (lambda r: [lv["energy_ev"] for lv in r["rings"][0]["levels"]] + [r["bottom_ev"]], 0, 1e-6),
}
# kinds of 0.2.x (tests/test_jobs.py, test_worker_death.py, the self-test) and the test kinds
OLD = {"scf", "optimize", "vibration", "modiagram", "_sleep", "_crash"}


def _run_all(server, safe):
    jobs = server.httpd.app.jobs
    jobs.safe_mode = safe                      # sticky for the session, as after a successful retry
    out = {}

    def go(kind, settings, options=None):
        r = server.run_job(kind, settings, options)
        assert r["status"] == "done", (kind, safe, r["error"])
        assert r["attempt"] == 1 and r["safe_mode"] is safe, kind
        info = jobs.last.worker_info
        if safe:
            assert all(str(info["threads"][v]) == "1" for v in THREAD_VARS), (kind, info)
            assert info["max_memory_mb"] <= sysinfo.SAFE_MEMORY["max_mb"], (kind, info)
        out[kind] = r["result"]

    def load(name):
        st, r = server.post("/api/structure", {"example": name})
        assert st == 200, r

    load("H2O")
    go("vibration", HF)
    go("raman", HF)
    go("excited", HF, {"nstates": 2, "tda": True})
    go("orbpath", HF, dict(ANGLE, kind="coordinate", start=100, end=180, n_points=3, n_virtual=2))
    go("scan", HF, {"coordinate": ANGLE, "start": 100, "stop": 120, "n_points": 3})
    go("fragdiagram", HF, {"fragments": FRAGS})
    load("N2")
    go("scf", HF)
    go("casscf", HF, {"orbitals": [5, 6, 7, 8, 9, 10]})
    _load_text(server, *HCN_GUESS, "HCN_TS_guess")
    go("tsearch", HF)
    go("irc", HF, {"step": 0.3, "max_steps": 10})
    load("crystal-Hchain")
    go("crystal_scf", SZV)
    go("crystal_bands", SZV)
    go("crystal_dos", SZV, {"mesh": 4})
    go("crystal_bridge", SZV, {"sizes": [6]})
    return out


@pytest.fixture(scope="module")
def both(server):
    try:
        yield _run_all(server, False), _run_all(server, True)
    finally:
        server.httpd.app.jobs.safe_mode = False


@pytest.mark.parametrize("kind", list(KEYS))
def test_safe_mode_gives_the_same_numbers(both, kind):
    get, rtol, atol = KEYS[kind]
    a, b = (np.asarray(get(r[kind]), dtype=float) for r in both)
    assert a.size and np.isfinite(a).all()
    np.testing.assert_allclose(b, a, rtol=rtol, atol=atol)


def test_every_registered_kind_is_covered(server):
    """A kind added later must be put into KEYS (or into OLD with its own test)."""
    assert {jk.kind for jk in jobkinds.all_kinds()} - OLD - set(KEYS) == set()


@pytest.mark.parametrize("kind", ["orbpath", "crystal_scf"])
def test_new_kind_is_retried_in_safe_mode(server, monkeypatch, kind):
    jobs = server.httpd.app.jobs
    monkeypatch.setattr(jobs, "safe_mode", False)
    jk = jobkinds.get(kind)
    monkeypatch.setitem(jobkinds._KINDS, kind,
                        dataclasses.replace(jk, runner=f"_worker_runners:{kind}_dies_once"))
    if kind == "orbpath":
        server.post("/api/structure", {"example": "H2O"})
        r = server.run_job(kind, HF, dict(ANGLE, kind="coordinate", start=100, end=180, n_points=3))
    else:
        server.post("/api/structure", {"example": "crystal-Hchain"})
        r = server.run_job(kind, SZV)
    assert r["status"] == "done", r["error"]
    assert r["attempt"] == 2 and r["safe_mode"] is True and jobs.safe_mode
    types = [e["type"] for e in r["all_events"]]
    assert "diagnostics" in types and "safe_mode" in types
    st, s = server.get("/api/state")
    assert s["results"][jk.result_key]                     # stored like any other result


def test_cell_memory_limit_never_exceeds_rule_or_worker_limit(monkeypatch):
    monkeypatch.delenv("ORBITUS_MAX_MEMORY_MB", raising=False)
    monkeypatch.delenv("PYSCF_MAX_MEMORY", raising=False)
    rule = crystal_calc.max_memory_mb()
    assert crystal_calc.cell_max_memory_mb() == min(rule, sysinfo.max_memory_mb())
    monkeypatch.setenv("ORBITUS_MAX_MEMORY_MB", "300")
    assert crystal_calc.cell_max_memory_mb() == 300
    assert crystal_calc.max_memory_mb() == rule            # the server's estimate stays an upper bound
    monkeypatch.setenv("ORBITUS_MAX_MEMORY_MB", str(rule + 5000))
    assert crystal_calc.cell_max_memory_mb() == rule


def test_crystal_scf_with_the_smallest_worker_limit(monkeypatch):
    """300 MB, the lowest limit of safe mode (this Mac's safe mode has 2000 MB): PySCF works in
    smaller blocks, the energy is the same."""
    from orbitus.engine import crystal_struct as cs
    p = cs.sample_path("crystal-Hchain")
    with open(p, encoding="utf-8") as f:
        lat, sy, fr = cs.parse(f.read(), p)
    prim, info = cs.analyze(lat, fr, sy)
    rc = crystal_calc.recipe(prim, info["periodic"], SZV, source={"lattice": lat, "frac": fr, "symbols": sy})
    e = []
    for limit in (None, str(sysinfo.SAFE_MEMORY["min_mb"])):
        if limit is None:
            monkeypatch.delenv("ORBITUS_MAX_MEMORY_MB", raising=False)
        else:
            monkeypatch.setenv("ORBITUS_MAX_MEMORY_MB", limit)
        e.append(crystal_calc.run_scf({"recipe": rc}, lambda *a, **k: None)["cscf"]["e_tot_ha"])
    assert e[1] == pytest.approx(e[0], abs=1e-9)
