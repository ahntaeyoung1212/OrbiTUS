"""④ (CrystOD's MO diagram) and CrystOD's own point-group detection (0.3.0, SY follow-up).

CrystOD's PyscfDiagram detects the group itself (pymatgen) and stops with SystemExit when the
name and the number of operations disagree (S6 / Th complexes come out as "Th" with 6
operations). OrbiTUS refuses those structures before any SCF with ``modiagram_symmetry``;
every other structure takes exactly the old path.
"""

import pytest

from orbitus.engine import modiagram, options, symmetry, xyzio

HF = {"theory": "hf", "basis": "sto-3g", "xc": "b3lyp", "charge": 0, "spin": 0}


def _working(eid):
    symbols, X, _ = xyzio.read_file(options.example_path(eid))
    W, _, _ = symmetry.analyze(symbols, X, options.DEFAULT_TOLERANCE, True)
    return symbols, W


@pytest.mark.parametrize("eid,charge,spin", [("CoNH36_3plus", 3, 0), ("FeH2O6_2plus", 2, 4)])
def test_complexes_are_refused_in_japanese(eid, charge, spin):
    symbols, W = _working(eid)
    with pytest.raises(modiagram.DiagramError) as e:
        modiagram.check_symmetry(symbols, W, options.DEFAULT_TOLERANCE)
    assert e.value.code == "modiagram_symmetry"
    assert "点群 Th" in e.value.message and "（6 個，Th なら 24 個）" in e.value.message
    assert "① エネルギー準位を計算" in e.value.message and "SystemExit" not in e.value.message
    assert "Th with 6 operations" in e.value.detail
    # the job itself refuses before PyscfDiagram (no raw SystemExit text in the message)
    with pytest.raises(modiagram.DiagramError) as e2:
        modiagram.run(symbols, W, dict(HF, charge=charge, spin=spin), options.DEFAULT_TOLERANCE)
    assert e2.value.code == "modiagram_symmetry"


def test_no_other_sample_is_refused():
    refused = []
    for e in options.EXAMPLES:
        symbols, W = _working(e["id"])
        if len(symbols) < 2:
            continue
        try:
            modiagram.check_symmetry(symbols, W, options.DEFAULT_TOLERANCE)
        except modiagram.DiagramError:
            refused.append(e["id"])
    assert sorted(refused) == ["CoNH36_3plus", "FeH2O6_2plus"]


@pytest.mark.parametrize("eid", ["H2O", "C6H6"])
def test_ordinary_molecules_unchanged(eid, monkeypatch):
    symbols, W = _working(eid)
    new = modiagram.run(symbols, W, HF, options.DEFAULT_TOLERANCE)
    monkeypatch.setattr(modiagram, "_crystod_mismatch", lambda path, tol: None)   # the path before the check
    old = modiagram.run(symbols, W, HF, options.DEFAULT_TOLERANCE)
    assert new["schoenflies"] == old["schoenflies"] == {"H2O": "C2v", "C6H6": "D6h"}[eid]
    assert new["homo"] == old["homo"] and new["lumo"] == old["lumo"]
    assert (new["left"], new["right"], new["note"]) == (old["left"], old["right"], old["note"])
    assert new["html"] == old["html"]
