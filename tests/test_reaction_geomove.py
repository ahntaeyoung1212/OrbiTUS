"""engine/geomove.py: rigid internal-coordinate moves (stage SC, used by SE)."""

import numpy as np
import pytest

from orbitus.engine import geomove


def ethane(phi=60.0):
    X = [[0, 0, -0.765], [0, 0, 0.765]]
    S = ["C", "C"]
    for k in range(3):
        a = np.radians(120 * k)
        X.append([1.02 * np.cos(a), 1.02 * np.sin(a), -1.13]); S.append("H")
    for k in range(3):
        a = np.radians(120 * k + phi)
        X.append([1.02 * np.cos(a), 1.02 * np.sin(a), 1.13]); S.append("H")
    return S, np.array(X, float)


WATER = (["O", "H", "H"], np.array([[0.0, 0.0, 0.1173], [0.0, 0.7572, -0.4692], [0.0, -0.7572, -0.4692]]))


def benzene():
    S, X = [], []
    for k in range(6):
        a = np.radians(60 * k)
        S.append("C"); X.append([1.39 * np.cos(a), 1.39 * np.sin(a), 0.0])
    for k in range(6):
        a = np.radians(60 * k)
        S.append("H"); X.append([2.47 * np.cos(a), 2.47 * np.sin(a), 0.0])
    return S, np.array(X)


def water_dimer():
    S, X = WATER
    Y = X.copy() + np.array([0.0, 0.0, 3.0])
    return S + S, np.vstack([X, Y])


H2O2 = (["O", "O", "H", "H"], np.array([[0.0, 0.734, -0.053], [0.0, -0.734, -0.053],
                                        [0.839, 0.880, 0.422], [-0.839, -0.880, 0.422]]))


def test_measure_matches_hand_values():
    S, X = WATER
    assert geomove.measure(X, "bond", [0, 1]) == pytest.approx(np.hypot(0.7572, 0.5865), abs=1e-12)
    assert geomove.measure(X, "angle", [1, 0, 2]) == pytest.approx(
        np.degrees(2 * np.arctan2(0.7572, 0.5865)), abs=1e-10)
    S, X = ethane(60.0)
    assert geomove.measure(X, "dihedral", [2, 0, 1, 5]) == pytest.approx(60.0, abs=1e-10)
    S, X = ethane(0.0)
    assert geomove.measure(X, "dihedral", [2, 0, 1, 5]) == pytest.approx(0.0, abs=1e-10)
    assert geomove.wrap_dihedral(-180.0) == 180.0 and geomove.wrap_dihedral(190.0) == pytest.approx(-170.0)


@pytest.mark.parametrize("value", [0.8, 1.0, 1.6, 3.0])
def test_set_bond_moves_one_side_only(value):
    S, X = WATER
    Y = geomove.set_bond(S, X, 0, 1, value)
    assert geomove.measure(Y, "bond", [0, 1]) == pytest.approx(value, abs=1e-12)
    # the H atom is the smaller side: O and the other H keep their coordinates exactly
    assert np.array_equal(Y[[0, 2]], X[[0, 2]])
    # direction unchanged
    u0 = (X[1] - X[0]) / np.linalg.norm(X[1] - X[0])
    u1 = (Y[1] - Y[0]) / np.linalg.norm(Y[1] - Y[0])
    assert u0 @ u1 == pytest.approx(1.0, abs=1e-12)


@pytest.mark.parametrize("theta", [60.0, 104.5, 150.0, 180.0])
def test_set_angle_water(theta):
    S, X = WATER
    Y = geomove.set_angle(S, X, 1, 0, 2, theta)
    assert geomove.measure(Y, "angle", [1, 0, 2]) == pytest.approx(theta, abs=1e-9)
    # bond lengths unchanged (rigid), O and H1 fixed
    assert geomove.measure(Y, "bond", [0, 2]) == pytest.approx(geomove.measure(X, "bond", [0, 2]), abs=1e-12)
    assert np.array_equal(Y[[0, 1]], X[[0, 1]])
    # stays in the molecular plane (x = 0)
    assert abs(Y[2, 0]) < 1e-12


def test_set_angle_from_linear():
    S = ["O", "C", "O"]
    X = np.array([[0, 0, -1.16], [0, 0, 0], [0, 0, 1.16]], float)
    Y = geomove.set_angle(S, X, 0, 1, 2, 120.0)
    assert geomove.measure(Y, "angle", [0, 1, 2]) == pytest.approx(120.0, abs=1e-9)
    assert np.array_equal(Y[:2], X[:2])


@pytest.mark.parametrize("phi", [-120.0, 0.0, 33.3, 90.0, 180.0])
def test_set_dihedral_ethane(phi):
    S, X = ethane(60.0)
    Y = geomove.set_dihedral(S, X, 2, 0, 1, 5, phi)
    assert geomove.measure(Y, "dihedral", [2, 0, 1, 5]) == pytest.approx(phi if phi != -180 else 180, abs=1e-9)
    # the methyl groups have 4 atoms each (tie): the side of the last atom (C1 + H5-7) moves
    assert np.array_equal(Y[[0, 2, 3, 4]], X[[0, 2, 3, 4]])
    assert np.allclose(Y[1], X[1], atol=1e-12)           # on the axis
    # the moving methyl is rigid: all its distances kept
    d0 = np.linalg.norm(X[[1, 5, 6, 7]][:, None] - X[[1, 5, 6, 7]][None], axis=2)
    d1 = np.linalg.norm(Y[[1, 5, 6, 7]][:, None] - Y[[1, 5, 6, 7]][None], axis=2)
    assert np.allclose(d0, d1, atol=1e-12)
    # the other dihedrals rotate together
    assert geomove.measure(Y, "dihedral", [3, 0, 1, 6]) == pytest.approx(
        geomove.wrap_dihedral(geomove.measure(X, "dihedral", [3, 0, 1, 6]) + phi - 60.0), abs=1e-9)


def test_set_dihedral_smaller_side_and_reverse_order():
    S, X = H2O2
    # both sides are 2 atoms: the side of the last atom (O1, H3) moves
    Y = geomove.set_dihedral(S, X, 2, 0, 1, 3, 120.0)
    assert geomove.measure(Y, "dihedral", [2, 0, 1, 3]) == pytest.approx(120.0, abs=1e-9)
    assert np.array_equal(Y[[0, 2]], X[[0, 2]])
    # ethane with a larger side: give the dihedral in the order that puts the big side last
    S, X = ethane(60.0)
    S2 = S + ["H"]
    X2 = np.vstack([X, X[5] + np.array([0.0, 0.0, 5.0])])   # far atom, not bonded: own fragment
    Y = geomove.set_dihedral(S2, X2, 2, 0, 1, 5, 0.0)
    assert geomove.measure(Y, "dihedral", [2, 0, 1, 5]) == pytest.approx(0.0, abs=1e-9)


def test_set_coordinate_dispatch_and_value_errors():
    S, X = WATER
    Y = geomove.set_coordinate(S, X, "angle", [1, 0, 2], 120.0)
    assert geomove.measure(Y, "angle", [1, 0, 2]) == pytest.approx(120.0)
    for t, atoms, v in [("bond", [0, 1], -1.0), ("angle", [1, 0, 2], 0.0), ("angle", [1, 0, 2], 181.0),
                        ("bond", [0, 0], 1.0), ("bond", [0, 7], 1.0), ("bond", [0], 1.0), ("ring", [0, 1], 1.0)]:
        with pytest.raises(geomove.MoveError) as e:
            geomove.set_coordinate(S, X, t, atoms, v)
        assert e.value.message.endswith("．")


def test_ring_refused_ch_allowed():
    S, X = benzene()
    with pytest.raises(geomove.RingError):
        geomove.set_bond(S, X, 0, 1, 1.5)
    with pytest.raises(geomove.RingError):
        geomove.set_angle(S, X, 5, 0, 1, 130.0)
    with pytest.raises(geomove.RingError):
        geomove.set_dihedral(S, X, 5, 0, 1, 2, 30.0)
    Y = geomove.set_bond(S, X, 0, 6, 1.2)
    assert geomove.measure(Y, "bond", [0, 6]) == pytest.approx(1.2)
    assert np.array_equal(np.delete(Y, 6, axis=0), np.delete(X, 6, axis=0))
    # H-C-C angle: the H moves (the ring side is refused, the H side is free)
    Y = geomove.set_angle(S, X, 6, 0, 1, 100.0)
    assert geomove.measure(Y, "angle", [6, 0, 1]) == pytest.approx(100.0, abs=1e-9)
    assert np.array_equal(np.delete(Y, 6, axis=0), np.delete(X, 6, axis=0))


def test_dimer_distance_moves_one_fragment_rigidly():
    S, X = water_dimer()
    adj = geomove.connectivity(S, X)
    assert adj[0] == {1, 2} and adj[3] == {4, 5}
    Y = geomove.set_bond(S, X, 0, 3, 4.0)
    assert geomove.measure(Y, "bond", [0, 3]) == pytest.approx(4.0, abs=1e-12)
    assert np.array_equal(Y[:3], X[:3]) or np.array_equal(Y[3:], X[3:])
    for frag in ([0, 1, 2], [3, 4, 5]):
        d0 = np.linalg.norm(X[frag][:, None] - X[frag][None], axis=2)
        d1 = np.linalg.norm(Y[frag][:, None] - Y[frag][None], axis=2)
        assert np.allclose(d0, d1, atol=1e-12)
    # two atoms of one fragment that are not bonded: refused
    with pytest.raises(geomove.MoveError) as e:
        geomove.set_bond(S, X, 1, 2, 1.0)
    assert e.value.code == "not_bonded"


def test_moving_atoms_and_label():
    S, X = ethane()
    assert geomove.moving_atoms(S, X, "dihedral", [2, 0, 1, 5]) == [5, 6, 7]   # C1 is on the axis
    assert geomove.moving_atoms(S, X, "bond", [0, 2]) == [2]
    assert geomove.label(S, "dihedral", [2, 0, 1, 5]) == "H3–C1–C2–H6"


def test_linear_dihedral_refused():
    S = ["H", "C", "C", "H"]
    X = np.array([[0, 0, -1.66], [0, 0, -0.6], [0, 0, 0.6], [0, 0, 1.66]], float)
    with pytest.raises(geomove.MoveError) as e:
        geomove.set_dihedral(S, X, 0, 1, 2, 3, 30.0)
    assert e.value.code == "linear_dihedral"


def test_set_dihedral_moves_the_first_side_when_smaller():
    S, X = ethane(60.0)
    # an extra atom bonded to H6 makes the C2 side larger: the H3 side (C1 + H3-5) must move
    S2 = S + ["H"]
    X2 = np.vstack([X, X[5] + np.array([0.0, 0.0, 0.74])])
    for phi in (-150.0, 0.0, 45.0, 170.0):
        Y = geomove.set_dihedral(S2, X2, 2, 0, 1, 5, phi)
        assert geomove.measure(Y, "dihedral", [2, 0, 1, 5]) == pytest.approx(phi, abs=1e-9)
        assert np.array_equal(Y[[1, 5, 6, 7, 8]], X2[[1, 5, 6, 7, 8]])
        assert not np.allclose(Y[2], X2[2]) or phi == 60.0
