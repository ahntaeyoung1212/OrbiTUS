"""Operations that do not close into a group: pymatgen multiplies them for ever (it only warns)."""

import json
import os
import subprocess
import sys
import warnings

import numpy as np
import pytest

from orbitus import i18n
from orbitus.engine import symmetry

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    # in its own process with a time limit: without the guard it never ends
    p = subprocess.run([sys.executable, os.path.join(HERE, "runaway_check.py"), str(tmp_path_factory.mktemp("ws"))],
                       capture_output=True, text=True, encoding="utf-8", timeout=90,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    assert p.returncode == 0, p.stderr[-3000:]
    return json.loads(p.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("symmetrize", [True, False])
@pytest.mark.parametrize("x, tol, group, used", [(0.68, 0.1, "Cs", 0.025), (0.70, 0.1, "C3v", 0.05), (0.65, 0.025, "Cs", 0.0125)])
def test_distorted_methane_is_answered(result, x, tol, group, used, symmetrize):
    r = result["load"][f"{x} {tol} {symmetrize}"]
    assert r["seconds"] < 5
    assert (r["group"], r["kind"], r["used"], r["sym_used"]) == (group, "table", used, used)
    assert r["asked"] == tol                       # the setting of the user stays
    assert r["symmetrized"] is symmetrize and r["holds"]
    assert r["shift"] <= 2 * used                  # only to the group that was found, not to Td
    assert f"{tol:g} Å" in r["ja"] and f"{used:g} Å" in r["ja"]
    assert f"{tol:g} Å" in r["en"] and f"{used:g} Å" in r["en"]


def test_regular_methane_is_unchanged(result):
    r = result["load"]["0.63 0.1 True"]
    assert (r["group"], r["used"], r["ja"], r["en"]) == ("Td", 0.1, "", "")


def test_mo_diagram_check_ends(result):
    assert all(seconds < 5 for _, seconds in result["modiagram"].values()), result["modiagram"]
    assert result["modiagram"]["0.68 0.1 True"][0] == "ok"
    assert result["diagram"] == "Cs"


CH4_MOVED = (list("CHHHH"), [[0, 0, 0], [-.30833, .56242, -.88004], [-.54051, .26402, .88659], [-.17662, -1.06145, -.16731],
                             [1.06019, .16693, .18441]])
CF4_MOVED = (list("FFFFC"), [[-.1019, -1.11282, -.74593], [-.03997, -.32848, 1.30218], [-1.02105, .8254, -.28522],
                             [1.16291, .61591, -.27102], [.12, 0, 0]])


@pytest.mark.parametrize("symmetrize", [True, False])
@pytest.mark.parametrize("molecule", [CH4_MOVED, CF4_MOVED], ids=["runaway, then 86 operations", "144 operations, no runaway"])
def test_name_and_number_of_operations_agree(molecule, symmetrize):
    """Operations that are not a group, but fewer than 1000: the tolerance is lowered as well."""
    symbols, coords = molecule
    X, pg, sym = symmetry.analyze(symbols, coords, 0.1, symmetrize)
    assert pg["order"] == (symmetry.group_order(pg["schoenflies"]) or 1)
    assert 0.001 <= pg["tolerance"] == sym["tolerance"] < 0.1
    assert "0.1 Å" in str(pg["note"]) and f"{pg['tolerance']:g} Å" in str(pg["note"])
    assert pg["symmetrized"] is (symmetrize and pg["schoenflies"] != "C1")
    for op in sym["ops"]:
        assert symmetry.atom_permutation(X, symbols, op, 1e-6 if symmetrize else 2 * pg["tolerance"]) is not None


def test_c1_when_no_tolerance_gives_a_group(monkeypatch):
    seen = []

    def never(symbols, X0, tol):
        seen.append(tol)
        raise symmetry.OpenOperations("open")

    monkeypatch.setattr(symmetry, "_detect", never)
    X = np.array([[0, 0, 0], [0, .76, .59], [0, -.76, .59]])
    W, pg, sym = symmetry.analyze(["O", "H", "H"], X, 0.1, True)
    assert seen == [0.1, 0.05, 0.025, 0.0125, 0.00625, 0.003125, 0.0015625, 0.001]
    assert (pg["schoenflies"], pg["kind"], sym["kind"], pg["symmetrized"]) == ("C1", "c1", "c1", False)
    assert pg["tolerance"] == sym["tolerance"] == 0.001
    for lang, word in (("ja", "C1"), ("en", "no symmetry (C1)")):
        i18n.set_language(lang)
        try:
            assert word in str(pg["note"]) and "0.001 Å" in str(pg["note"])
        finally:
            i18n.set_language("ja")
    # a tolerance already below the limit is not raised
    seen.clear()
    _, pg, _ = symmetry.analyze(["O", "H", "H"], X, 0.0005, True)
    assert seen == [0.0005] and pg["tolerance"] == 0.0005 and pg["schoenflies"] == "C1"


def test_only_that_warning_is_an_error():
    with pytest.warns(UserWarning, match="something else"):
        with symmetry.closed_operations():
            warnings.warn("something else")
    with pytest.raises(symmetry.OpenOperations):
        with symmetry.closed_operations():
            warnings.warn("1001 matrices have been generated. The tol may be too small.")
