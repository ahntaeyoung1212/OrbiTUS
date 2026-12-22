"""Wrong values in the options of POST /api/jobs are refused with 400, never answered with 500."""

import pytest

WATER = "3\n\nO 0 0 0\nH 0 0.76 0.59\nH 0 -0.76 0.59\n"
INF = float("inf")          # json.dumps writes Infinity
BOND = {"kind": "coordinate", "type": "bond", "atoms": [0, 1], "start": 0.8, "end": 1.2, "n_points": 5}
CAS = {"orbitals": [4, 5, 6], "casci": True, "nroots": 1, "spin": 0}

# (job kind, valid options, {option: wrong values})
WRONG = [INF, -INF, float("nan"), 10 ** 400, [1], {"a": 1}, "x"]
CASES = [
    ("excited", {"nstates": 3}, {"nstates": WRONG, "triplet": WRONG, "tda": WRONG}),
    ("orbpath", BOND, {"n_points": WRONG, "type": WRONG, "kind": WRONG, "start": WRONG, "end": WRONG, "n_virtual": WRONG,
                       "atoms": [INF, [INF, 0], [[1], 0], {"a": 1}, "x"]}),
    ("tsearch", {}, {"max_steps": WRONG}),
    ("casscf", CAS, {"orbitals": [[INF, 5, 6], [[4], 5], [{"a": 1}], ["x"], {"a": 1}, "x", INF], "nroots": WRONG, "spin": WRONG}),
    ("scan", {"coordinate": {"type": "bond", "atoms": [0, 1]}, "start": 0.8, "stop": 1.2, "n_points": 5},
     {"n_points": WRONG, "start": WRONG, "stop": WRONG, "mode": ["x", [1], {"a": 1}],
      "coordinate": [{"type": t, "atoms": [0, 1]} for t in WRONG] + [{"type": "bond", "atoms": a} for a in (INF, [INF, 0], "x")]}),
    ("fragdiagram", {}, {"fragments": [INF, "x"] + [[{"atoms": [0], "charge": 0, "spin": 2, **bad}, {"atoms": [1, 2]}]
                                                  for bad in ({"atoms": [INF]}, {"charge": INF}, {"spin": [1]})]}),
]


@pytest.fixture(scope="module")
def water(server):
    assert server.post("/api/structure", {"text": WATER, "filename": "w.xyz"})[0] == 200
    assert server.run_job("scf", {"theory": "hf", "basis": "sto-3g"})["status"] == "done"
    return server


@pytest.mark.parametrize("kind, good, wrong", CASES, ids=[c[0] for c in CASES])
def test_wrong_options_give_400(water, kind, good, wrong):
    answers = []
    for key, values in wrong.items():
        for v in values:
            code, _ = water.post("/api/jobs", {"kind": kind, "settings": {"theory": "hf", "basis": "sto-3g"},
                                               "options": {**good, key: v}})[:2]
            answers.append((key, repr(v)[:30], code))
    assert [a for a in answers if a[2] != 400] == []
