"""Stage SC, Fixes 1: TS search + frequencies + IRC with a solvent (IEF-PCM water), D3(BJ) (B3LYP) and
both, for HCN <-> HNC / STO-3G; the stationary points are checked against direct PySCF on the same
surface. Also: a stuck IRC direction is finished or kept as a partial path, and errors inside a job
stage carry a specific message."""

import numpy as np
import pytest

import orbitus.features.environment  # noqa: F401  (registers the solvent hook and settings key)
import orbitus.features.dispersion   # noqa: F401  (registers the D3 hook and settings key)
from orbitus.engine import calc, reaction
from conftest import settings

HCN_GUESS = (["C", "N", "H"], np.array([[0, 0, 0], [0, 0, 1.18], [1.05, 0, 0.45]], float))


def _direct(symbols, X, st):
    """Energy, gradient and harmonic frequencies from PySCF directly (no app code but the D3 backend)."""
    from pyscf import gto, scf, dft
    from pyscf.hessian import thermo
    mol = gto.M(atom=[(s, tuple(map(float, x))) for s, x in zip(symbols, X)], basis="sto-3g",
                unit="Angstrom", verbose=0)
    if st["theory"] == "hf":
        mf = scf.RHF(mol)
    else:
        mf = dft.RKS(mol)
        mf.xc = st["xc"]
    if st.get("dispersion") == "d3bj":
        from orbitus.engine.d3 import pyscf_backend
        pyscf_backend.install()
        mf.disp = "d3bj"
    if st.get("solvent") == "water":
        mf = mf.PCM()
        mf.with_solvent.method = "IEF-PCM"
        mf.with_solvent.solvent = "water"
    mf.conv_tol = 1e-11
    mf.verbose = 0
    e = mf.kernel()
    g = mf.nuc_grad_method().kernel()
    f = thermo.harmonic_analysis(mol, mf.Hessian().kernel())["freq_wavenumber"]
    f = np.sort(np.where(np.iscomplex(f), -np.abs(f), np.real(f)).astype(float))
    return float(e), np.asarray(g), f


# D3(BJ) with B3LYP alone ("d3bj_b3lyp") was a third case until 0.3.0; it is covered by the
# combined case (and tests/test_dispersion.py), and was removed to keep the suite short (stage SG).
CASES = {
    "pcm_hf": dict(solvent="water"),
    "pcm_d3bj_b3lyp": dict(theory="dft", xc="b3lyp", dispersion="d3bj", solvent="water"),
}


@pytest.mark.slow
@pytest.mark.parametrize("case", list(CASES))
def test_ts_frequencies_irc_with_environment(case):
    st = settings(**CASES[case])
    S, X0 = HCN_GUESS
    out = reaction.ts_search(S, X0, st)
    ts = out["ts"]
    assert ts["verdict"] == "ts" and ts["n_imag"] == 1, ts["message"]
    # the environment is really in the result
    assert bool(out["scf"].get("solvent")) == ("solvent" in CASES[case])
    assert bool(out["scf"].get("dispersion")) == ("dispersion" in CASES[case])
    assert "遷移状態" in out["vibration"]["note"] and "反応座標" in out["vibration"]["note"]
    X = np.array(out["final"]["coords"])
    e, g, f = _direct(S, X, st)
    assert ts["e_tot_ha"] == pytest.approx(e, abs=1e-8)
    assert np.linalg.norm(g) < 1e-3                            # a stationary point on the same surface
    assert int(np.sum(f < -20)) == 1 and f[0] == pytest.approx(ts["imag_cm"], abs=2.0)
    mode = min(out["vibration"]["modes"], key=lambda m: m["freq_cm"])["displacements"]
    irc = reaction.irc(S, X, st, mode=mode)
    assert irc["complete"] and all(e_["complete"] for e_ in irc["ends"]), irc["note"]
    E = np.array([p["e_ha"] for p in irc["points"]])
    k = irc["ts_index"]
    assert E[k] == pytest.approx(ts["e_tot_ha"], abs=1e-7)
    j = int(np.argmax(E))
    # the TS is the highest point of the path. On the Windows runner one run of three had a point 0.056 Ha above
    # it (case pcm_hf, cause not yet known), so a failure says where that point is and what is around it
    assert E[k] == E.max(), (
        f"point {j} of {len(E)} is {E[j] - E[k]:+.6f} Ha above the TS (index {k}); energies around it: "
        f"{np.round(E[max(0, j - 3):j + 4], 6).tolist()}; relax flags: "
        f"{[p.get('relax') for p in irc['points'][max(0, j - 3):j + 4]]}; coords: {irc['points'][j].get('coords')}; "
        f"ends: {[(e_['e_ha'], e_['complete']) for e_ in irc['ends']]}; note: {irc['note']}")
    for end in irc["ends"]:
        e_end, g_end, _ = _direct(S, np.array(end["coords"]), st)
        # the end frames are rotated into the frame of the TS: DFT grids and the PCM cavity grid are
        # not rotation-invariant, so a single point there differs by ~1e-6 Ha (0.005 kJ/mol)
        assert end["e_ha"] == pytest.approx(e_end, abs=2e-5)
        assert np.abs(g_end).max() < 1e-3                       # a minimum (optimised end)
    b = sorted([irc["barrier_forward_kjmol"], irc["barrier_reverse_kjmol"]])
    assert 150 < b[0] < 230 and 250 < b[1] < 310


def test_partial_irc_is_kept(monkeypatch):
    """A direction that does not finish keeps its frames and is marked 途中まで (no exception)."""
    monkeypatch.setattr(reaction, "FINISH_OPT_STEPS", 1)
    st = settings()
    S, X0 = HCN_GUESS
    out = reaction.ts_search(S, X0, st)
    X = np.array(out["final"]["coords"])
    irc = reaction.irc(S, X, st, max_steps=3)
    assert not irc["complete"] and not irc["converged"]
    bad = [e for e in irc["ends"] if not e["complete"]]
    assert len(bad) == 2 and all(e["reason"] == "max_steps" for e in bad)
    assert all(e["reason_text"] == "最大ステップ数（3）に達しました" for e in bad)
    assert all(e["n_frames"] >= 2 for e in irc["ends"])
    # the advice fits the reason: more steps / continue from the last point, not "smaller step"
    assert "途中まで" in irc["note"] and "最大ステップ数を増やして" in irc["note"]
    assert "止ま" not in irc["note"] and "刻み" not in irc["note"]
    assert irc["points"][irc["ts_index"]]["s"] == 0.0 and len(irc["points"]) >= 5
    E = np.array([p["e_ha"] for p in irc["points"]])
    assert E.argmax() == irc["ts_index"]


def test_stalled_side_kept_with_its_own_advice(monkeypatch):
    """A side that stops moving and cannot be finished: 「途中まで」 with the stall advice (smaller step, HF)."""
    monkeypatch.setattr(reaction, "FINISH_OPT_STEPS", 1)
    monkeypatch.setattr(reaction, "STALL_STEPS", 3)
    monkeypatch.setattr(reaction, "STALL_DISP_ANG", 10.0)
    monkeypatch.setattr(reaction, "STALL_GRAD_MIN", 0.0)
    st = settings()
    S, X0 = HCN_GUESS
    out = reaction.ts_search(S, X0, st)
    irc = reaction.irc(S, np.array(out["final"]["coords"]), st)
    bad = [e for e in irc["ends"] if not e["complete"]]
    assert bad and all(e["reason"] == "stalled" for e in bad)
    assert "止まりました" in bad[0]["reason_text"]
    assert "刻み" in irc["note"] and "HF" in irc["note"] and "最大ステップ数を増やして" not in irc["note"]


def test_cancelled_second_direction_keeps_the_first():
    """The irc_side event of direction 1 rebuilds a one-sided result (as after a cancel in direction 2)."""
    st = settings()
    S, X0 = HCN_GUESS
    out = reaction.ts_search(S, X0, st)
    X = np.array(out["final"]["coords"])
    mode = min(out["vibration"]["modes"], key=lambda m: m["freq_cm"])["displacements"]
    events = []
    full = reaction.irc(S, X, st, mode=mode, emit=lambda t, **k: events.append(dict(k, type=t)))
    ev = [e for e in events if e["type"] == "irc_side"]
    assert len(ev) == 1 and ev[0]["direction"] == "forward"
    import json
    ev = json.loads(json.dumps(ev[0]))          # as stored in the job's events
    one = reaction.irc_from_cancelled(S, st, ev)
    assert not one["complete"]
    kept = [e for e in one["ends"] if e["complete"]]
    gone = [e for e in one["ends"] if not e["complete"]]
    assert len(kept) == 1 and len(gone) == 1 and gone[0]["reason"] == "cancelled" and gone[0]["n_frames"] == 0
    assert "片側のみ" in gone[0]["reason_text"] and "取り消した" in one["note"]
    # the kept side is the same path as in the full run (same end, same energies)
    same = [e for e in full["ends"] if e["label"] == kept[0]["label"]][0]
    assert kept[0]["e_ha"] == pytest.approx(same["e_ha"], abs=1e-10)
    k = one["ts_index"]
    assert one["points"][k]["e_ha"] == pytest.approx(full["e_ts_ha"], abs=1e-10)
    assert (k == 0) != (k == len(one["points"]) - 1)        # the TS is at one end of a one-sided path


def test_vibration_note_needs_a_stationary_point():
    """R1: one imaginary mode at a point that is not stationary is not called a transition state."""
    from orbitus.engine import symmetry
    S = ["N", "H", "H", "H"]
    a = np.radians([0, 120, 240])
    X = np.array([[0, 0, 0.0]] + [[1.05 * np.cos(t), 1.05 * np.sin(t), 0] for t in a])   # planar, not stationary
    W, pg, sym = symmetry.analyze(S, X, 0.1, True)
    _, _, v = calc.vibration(S, W, settings(), sym)
    assert sum(1 for m in v["modes"] if m["freq_cm"] < 0) == 1
    assert v["stationary"] is False and v["grad_max_au"] > 1e-2
    assert "停留点ではありません" in v["note"] and "遷移状態（反応の峠）" not in v["note"]
    # the TS of the same molecule: stationary, called a transition state
    out = reaction.ts_search(S, X, settings(), 0.1, 50)
    vt = out["vibration"]
    assert vt["stationary"] is True and vt["ts_verified"] and vt["note"].startswith("遷移状態：")
    _, _, v2 = calc.vibration(S, np.array(out["final"]["coords"]), settings(), out["final"]["sym"])
    assert v2["stationary"] is True and "停留点なので，遷移状態（反応の峠）です" in v2["note"]
    # a minimum: no gradient needed, no sentence
    Wm, _, symm = symmetry.analyze(["O", "H", "H"], np.array([[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]]), 0.1, True)
    _, _, vm = calc.vibration(["O", "H", "H"], Wm, settings(), symm)
    assert "stationary" not in vm and "虚数" not in (vm["note"] or "")


def test_stall_detector_finishes_with_optimisation(monkeypatch):
    """A direction that stops moving (forced: the detector fires at once) is finished by an optimisation."""
    monkeypatch.setattr(reaction, "STALL_STEPS", 1)
    monkeypatch.setattr(reaction, "STALL_DISP_ANG", 10.0)     # every step counts as "no move"
    monkeypatch.setattr(reaction, "STALL_GRAD_MIN", 0.0)
    st = settings()
    S, X0 = HCN_GUESS
    out = reaction.ts_search(S, X0, st)
    irc = reaction.irc(S, np.array(out["final"]["coords"]), st)
    assert irc["complete"] and all(e["finished_by_opt"] for e in irc["ends"])
    assert all(e["finish_reason"] == "stalled" for e in irc["ends"])
    assert "普通の構造緩和で求めました" in irc["note"] and "進まなくなった" in irc["note"]
    b = sorted([irc["barrier_forward_kjmol"], irc["barrier_reverse_kjmol"]])
    assert b[0] == pytest.approx(209.0, abs=3) and b[1] == pytest.approx(289.7, abs=3)


def test_stage_errors_are_specific(monkeypatch):
    st = settings(solvent="water")
    S, X0 = HCN_GUESS

    def boom(*a, **k):
        raise RuntimeError("synthetic failure")
    monkeypatch.setattr(calc, "vibration", boom)
    with pytest.raises(reaction.ReactionError) as ei:
        reaction.ts_search(S, X0, st)
    assert ei.value.code == "ts_frequency_failed"
    assert "振動数" in ei.value.message and "溶媒" in ei.value.message and "synthetic failure" in ei.value.detail
    monkeypatch.setattr(reaction, "hessian_matrix", boom)
    with pytest.raises(reaction.ReactionError) as ei:
        reaction.ts_search(S, X0, st)
    assert ei.value.code == "ts_hessian_failed" and "溶媒" in ei.value.message


@pytest.mark.slow
def test_http_tsearch_with_solvent(server):
    """The job route: TS search with water (the RecursionError of the verifier's run) and the vibration text."""
    S, X = HCN_GUESS
    lines = [str(len(S)), "HCN guess"] + [f"{s} {x:.8f} {y:.8f} {z:.8f}" for s, (x, y, z) in zip(S, X)]
    st, r = server.post("/api/structure", {"text": "\n".join(lines) + "\n", "filename": "HCN_guess.xyz"})
    assert st == 200, r
    job = server.run_job("tsearch", {"solvent": "water"}, timeout=900)
    assert job["status"] == "done", job
    st, state = server.get("/api/state")
    assert state["results"]["ts"]["verdict"] == "ts"
    assert state["results"]["scf"].get("solvent")
    assert state["results"]["vibration"]["note"].startswith("遷移状態：虚数振動数が 1 本")


def test_finish_after_max_steps_says_so(monkeypatch):
    """R2: a side finished by optimisation after max_steps names the step limit, not a stall."""
    st = settings()
    S, X0 = HCN_GUESS
    out = reaction.ts_search(S, X0, st)
    irc = reaction.irc(S, np.array(out["final"]["coords"]), st, max_steps=10)
    fin = [e for e in irc["ends"] if e["finished_by_opt"]]
    assert irc["complete"] and fin and all(e["finish_reason"] == "max_steps" for e in fin)
    assert "最大ステップ数に達したので" in irc["note"] and "進まなくなった" not in irc["note"]


@pytest.mark.slow
def test_http_cancel_in_second_direction_keeps_first(server):
    """R3 over HTTP: cancel the IRC once direction 1 is reported, then keep it as a one-sided result."""
    import time
    S, X = HCN_GUESS
    lines = [str(len(S)), "HCN guess"] + [f"{s} {x:.8f} {y:.8f} {z:.8f}" for s, (x, y, z) in zip(S, X)]
    st, r = server.post("/api/structure", {"text": "\n".join(lines) + "\n", "filename": "HCN_guess.xyz"})
    assert st == 200, r
    st6 = {"basis": "6-31g*"}
    job = server.run_job("tsearch", st6, timeout=900)
    assert job["status"] == "done", job
    st, r = server.post("/api/jobs", {"kind": "irc", "settings": st6, "options": {}})
    assert st == 202, r
    jid, since, seen = r["job_id"], 0, False
    t0 = time.time()
    while time.time() - t0 < 600 and not seen:
        st, j = server.get(f"/api/jobs/{jid}?since={since}")
        since = j["next"]
        seen = any(e["type"] == "irc_side" for e in j["events"])
        assert j["status"] == "running", "the IRC finished before it could be cancelled"
        time.sleep(0.05)
    assert seen
    st, r = server.post(f"/api/jobs/{jid}/cancel")
    assert st == 200
    st, state = server.get("/api/state")
    assert state["results"]["irc"] is None                   # cancel alone stores nothing
    st, r = server.post("/api/irc/keep_cancelled", {"job_id": jid})
    assert st == 200, r
    irc = r["results"]["irc"]
    gone = [e for e in irc["ends"] if not e["complete"]]
    assert len(gone) == 1 and gone[0]["reason"] == "cancelled" and len(irc["points"]) >= 5
    st, r2 = server.post("/api/irc/keep_cancelled", {"job_id": jid})   # idempotent
    assert st == 200 and r2["results"]["irc"]["n_frames"] == irc["n_frames"]
    st, x = server.post("/api/irc/keep_cancelled", {"job_id": "nope"})
    assert st == 404 and x["error"]["code"] == "no_job"


def test_http_ts_frequencies_are_the_vibration_result(server):
    """Integration (stage SG): the final frequencies of 「遷移状態の探索」 are a full vibration result of
    the session, as after ③ — thermochemistry (imaginary mode left out), IR, Raman startable; they come
    back with 「遷移状態に戻る」 after the IRC, and 「この構造を使う」 on an IRC end clears them."""
    S, X = HCN_GUESS
    lines = [str(len(S)), "HCN guess"] + [f"{s} {x:.8f} {y:.8f} {z:.8f}" for s, (x, y, z) in zip(S, X)]
    st, r = server.post("/api/structure", {"text": "\n".join(lines) + "\n", "filename": "HCN_guess.xyz"})
    assert st == 200, r
    job = server.run_job("tsearch", timeout=600)
    assert job["status"] == "done", job
    st, state = server.get("/api/state")
    vib = state["results"]["vibration"]
    assert vib["revision"] == state["structure"]["revision"] and vib.get("vib_id")
    assert "_arrays" not in vib and vib["ir"] and vib["selection"]
    st, th = server.get("/api/thermo")
    assert st == 200, th
    assert th["n_imaginary"] == 1 and th["source"] == "vibration" and any("虚数振動数" in w for w in th["warnings"])
    job = server.run_job("raman", timeout=600)
    assert job["status"] == "done", job
    st, state = server.get("/api/state")
    assert state["results"]["raman"]["vib_id"] == vib["vib_id"]
    # IRC, then back to the TS: vibration, Raman and thermochemistry come back
    job = server.run_job("irc", timeout=600)
    assert job["status"] == "done", job
    irc = job["result"]
    end = irc["points"][0]["coords"]
    st, r = server.post("/api/geometry/use", {"coords": end, "label": "IRC の端"})
    assert st == 200, r
    assert r["results"]["vibration"] is None and r["results"]["raman"] is None and r["results"]["ts"] is None
    st, th = server.get("/api/thermo")
    assert st == 404 and th["error"]["code"] == "no_result"
    st, r = server.post("/api/geometry/use", {"restore": "irc_ts"})
    assert st == 200, r
    rev = r["structure"]["revision"]
    assert r["results"]["vibration"]["revision"] == rev and r["results"]["raman"]["revision"] == rev
    st, th = server.get("/api/thermo")
    assert st == 200 and th["n_imaginary"] == 1, th


def test_finishing_optimisation_enters_the_path_downhill_only():
    """Energies of the Windows runner (Windows diagnostics, 40 repeats, repeats 10 and 37): the optimisation
    that finished the stalled side stepped 0.136 Ha uphill, to 0.056 Ha above the TS (-91.570111 Ha)."""
    e_last_irc = -91.587995
    e = [-91.614006, -91.650549, -91.514192, -91.619974, -91.664805, -91.665223, -91.652714, -91.680100, -91.680953]
    kept = reaction.downhill_frames(e_last_irc, [(i, x) for i, x in enumerate(e)], True)
    assert [i for i, _ in kept] == [0, 1, 4, 5, 7, 8]
    assert all(b < a for a, b in zip([e_last_irc] + [x for _, x in kept], [x for _, x in kept]))
    # the end of a converged optimisation is always kept, and nothing kept before it lies below it
    kept = reaction.downhill_frames(-1.0, [("a", -1.2), ("b", -1.5), ("c", -1.4)], True)
    assert kept == [("a", -1.2), ("c", -1.4)]
    # not converged: downhill frames only, no frame is forced in
    assert reaction.downhill_frames(-1.0, [("a", -1.2), ("b", -0.9), ("c", -1.1)], False) == [("a", -1.2)]
    assert reaction.downhill_frames(-1.0, [], True) == []

