"""Rigid moves of one internal coordinate (bond length, bond angle, dihedral).

Used by the scans of stage SC (rigid scan points, start geometries of relaxed
points) and by the Walsh diagrams (stage SE). Pure numpy, no PySCF.

How a move works: the bond j-k of the coordinate is cut (for a bond i-j: the
pair i-j itself) and the atoms on ONE side of the cut move rigidly:

- bond i-j:            translation of one side along the i-j axis;
- angle i-j-k:         rotation of the k side (or the i side) about the axis
                       through j normal to the plane i-j-k;
- dihedral i-j-k-l:    rotation of the l side (about the j-k axis through k)
                       or of the i side (about the same axis through j).

Every atom that is not on the moving side keeps its coordinates exactly (the
frame is kept: no re-centring, no re-orientation). The moving side is the
smaller of the two sides (fewer atoms; on a tie the side of the last atom), so
scanning a C-H bond of a large molecule moves the H atom only.

Connectivity comes from the app's bond detection (``xyzio.bonds_and_angles``:
covalent radii × 1.25, plus the nearest-neighbour rule for isolated atoms), the
same bonds the 3D viewer draws. If cutting the bond does not separate the two
sides, the bond is in a ring and the move is refused (``RingError``). Two
atoms in different fragments (a dimer) need not be bonded: the fragment of
one of them moves rigidly as a whole.

Indices are 0-based. Angles in degrees; dihedrals in (-180, 180].
"""

from __future__ import annotations

import numpy as np

from ..i18n import Text, tr
from . import xyzio

TYPES = ("bond", "angle", "dihedral")
N_ATOMS = {"bond": 2, "angle": 3, "dihedral": 4}
UNITS = {"bond": "Å", "angle": "°", "dihedral": "°"}
NAMES = {"bond": Text("結合長", "bond length"), "angle": Text("結合角", "bond angle"),
         "dihedral": Text("二面角", "dihedral angle")}


class MoveError(ValueError):
    """A coordinate that cannot be set rigidly. ``code`` + ``message`` (current language)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class RingError(MoveError):
    """The bond to cut lies in a ring: a rigid move would distort the ring."""

    def __init__(self, message=None):
        super().__init__("ring_bond", message or
                         tr("この結合は環の中にあるので，片側だけを動かすことができません（環がゆがみます）．"
                            "環の外の結合・角・二面角を選んでください．",
                            "This bond is in a ring, so it is not possible to move only one side (the ring would be distorted). "
                            "Choose a bond, angle or dihedral angle outside the ring."))


# ------------------------------------------------------------------ topology

def connectivity(symbols, coords):
    """Adjacency list ``[set(neighbours)]`` from the app's bond detection."""
    n = len(symbols)
    adj = [set() for _ in range(n)]
    bonds, _ = xyzio.bonds_and_angles(list(symbols), np.asarray(coords, float))
    for b in bonds:
        adj[b["i"]].add(b["j"])
        adj[b["j"]].add(b["i"])
    return adj


def _component(adj, start, cut=None):
    """Atoms reachable from ``start`` without crossing the edge ``cut`` = (a, b)."""
    seen, stack = {start}, [start]
    while stack:
        u = stack.pop()
        for v in adj[u]:
            if cut is not None and {u, v} == set(cut):
                continue
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return seen


def side_atoms(adj, a, b):
    """Sorted atoms on the ``b`` side of the cut a-b (``b`` included, ``a`` not).

    a-b bonded: the atoms reachable from b without crossing that bond
    (``RingError`` if a is reachable: the bond is in a ring). a, b not bonded:
    the fragment of b, which must not contain a (else ``MoveError``).
    """
    if a == b:
        raise MoveError("bad_atoms", tr("同じ原子を 2 回選んでいます．別々の原子を選んでください．",
                                        "The same atom is chosen twice. Choose different atoms."))
    bonded = b in adj[a]
    comp = _component(adj, b, (a, b) if bonded else None)
    if a in comp:
        if bonded:
            raise RingError()
        raise MoveError("not_bonded",
                        tr(f"原子 {a + 1} と原子 {b + 1} は結合していませんが，同じ分子の中でつながっています．"
                           "この 2 つの原子の間を，ほかの部分を変えずに動かすことはできません．"
                           "結合している原子か，別々の分子（二量体など）の原子を選んでください．",
                           f"Atoms {a + 1} and {b + 1} are not bonded to each other, but they belong to the same molecule. "
                           "The distance between them cannot be changed without changing other parts. "
                           "Choose two bonded atoms, or atoms of two separate molecules (for example of a dimer)."))
    return sorted(comp)


# ------------------------------------------------------------------ measuring

def _dist(X, i, j):
    return float(np.linalg.norm(X[i] - X[j]))


def _angle(X, i, j, k):
    a, b = X[i] - X[j], X[k] - X[j]
    c = a @ b / (np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.degrees(np.arccos(np.clip(c, -1.0, 1.0))))


def _dihedral(X, i, j, k, l):
    b0, b1, b2 = X[i] - X[j], X[k] - X[j], X[l] - X[k]
    b1n = b1 / np.linalg.norm(b1)
    v = b0 - (b0 @ b1n) * b1n
    w = b2 - (b2 @ b1n) * b1n
    phi = float(np.degrees(np.arctan2(np.cross(b1n, v) @ w, v @ w)))
    return 180.0 if phi <= -180.0 + 1e-12 else phi


def measure(coords, type_, atoms):
    """Value of the coordinate: Å for a bond, degrees for an angle or a dihedral."""
    X = np.asarray(coords, float)
    atoms = check_atoms(len(X), type_, atoms)
    if type_ == "bond":
        return _dist(X, *atoms)
    if type_ == "angle":
        return _angle(X, *atoms)
    return _dihedral(X, *atoms)


def wrap_dihedral(phi):
    """Angle in (-180, 180]."""
    p = (float(phi) + 180.0) % 360.0 - 180.0
    return 180.0 if p <= -180.0 else p


def check_atoms(natoms, type_, atoms):
    """Validated list of ints; MoveError otherwise."""
    if type_ not in TYPES:
        raise MoveError("bad_coordinate", tr("座標の種類は 結合長（bond），結合角（angle），二面角（dihedral）のどれかにしてください．",
                                             "The kind of coordinate must be bond length (bond), bond angle (angle) or "
                                             "dihedral angle (dihedral)."))
    try:
        atoms = [int(a) for a in atoms]
    except (TypeError, ValueError, OverflowError):
        raise MoveError("bad_coordinate", tr("原子の番号は整数で指定してください．", "The atom numbers must be integers."))
    need = N_ATOMS[type_]
    if len(atoms) != need:
        raise MoveError("bad_coordinate", tr(f"{NAMES[type_]}には原子を {need} 個選んでください．",
                                             f"Choose {need} atoms for a {NAMES[type_]}."))
    if any(not 0 <= a < natoms for a in atoms):
        raise MoveError("bad_coordinate", tr(f"原子の番号が範囲外です（1 から {natoms} まで）．",
                                             f"An atom number is out of range (1 to {natoms})."))
    if len(set(atoms)) != len(atoms):
        raise MoveError("bad_coordinate", tr("同じ原子を 2 回選んでいます．別々の原子を選んでください．",
                                             "The same atom is chosen twice. Choose different atoms."))
    return atoms


# ------------------------------------------------------------------- moving

def _rot(axis, ang):
    """Rotation matrix by ``ang`` (radians) about ``axis`` (right-hand rule)."""
    axis = np.asarray(axis, float)
    axis = axis / np.linalg.norm(axis)
    K = np.array([[0.0, -axis[2], axis[1]], [axis[2], 0.0, -axis[0]], [-axis[1], axis[0], 0.0]])
    return np.eye(3) + np.sin(ang) * K + (1.0 - np.cos(ang)) * (K @ K)


def _sides(adj, a, b):
    """(atoms of the b side, atoms of the a side) of the cut a-b."""
    sb = side_atoms(adj, a, b)
    if b in adj[a]:
        sa = sorted(set(range(len(adj))) - set(sb))
    else:
        sa = side_atoms(adj, b, a)
    return sb, sa


def _pick(options):
    """Smaller side first; on a tie the first option (the side of the last atom)."""
    options = [o for o in options if o is not None]
    return min(options, key=lambda o: len(o[0])) if options else None


def set_bond(symbols, coords, i, j, r, adj=None):
    """Distance i-j set to ``r`` (Å) by translating one side along the i-j axis."""
    X = np.array(coords, float)
    r = float(r)
    if not np.isfinite(r) or r <= 0.05:
        raise MoveError("bad_value", tr("結合長は 0.05 Å より大きい値にしてください．", "The bond length must be larger than 0.05 Å."))
    adj = adj if adj is not None else connectivity(symbols, X)
    sj, si = _sides(adj, i, j)
    u = X[j] - X[i]
    d = np.linalg.norm(u)
    if d < 1e-8:
        raise MoveError("bad_geometry", tr("2 つの原子が同じ位置にあります．", "Two atoms are at the same position."))
    u = u / d
    mv, sgn = _pick([(sj, +1), (si, -1)])
    X[mv] += sgn * (r - d) * u
    return X


def set_angle(symbols, coords, i, j, k, theta, adj=None):
    """Angle i-j-k set to ``theta`` (degrees, 0 < theta <= 180) by rotating the
    k side (or the i side) about the axis through j normal to the plane i-j-k."""
    X = np.array(coords, float)
    theta = float(theta)
    if not np.isfinite(theta) or not 0.0 < theta <= 180.0:
        raise MoveError("bad_value", tr("結合角は 0° より大きく 180° 以下にしてください．",
                                        "The bond angle must be larger than 0° and not larger than 180°."))
    adj = adj if adj is not None else connectivity(symbols, X)
    opts = []
    try:
        sk, _ = _sides(adj, j, k)
        if i not in sk:
            opts.append((sk, +1))
    except MoveError:
        pass
    try:
        si, _ = _sides(adj, j, i)
        if k not in si:
            opts.append((si, -1))
    except MoveError as e:
        if not opts:
            raise e
    if not opts:
        raise RingError(tr("この角の 2 本の結合は環でつながっているので，片側だけを回すことができません．"
                           "環の外の角を選んでください．",
                           "The two bonds of this angle are connected by a ring, so it is not possible to rotate only one side. "
                           "Choose an angle outside the ring."))
    mv, sgn = _pick(opts)
    a, b = X[i] - X[j], X[k] - X[j]
    if np.linalg.norm(a) < 1e-8 or np.linalg.norm(b) < 1e-8:
        raise MoveError("bad_geometry", tr("原子が同じ位置にあります．", "Atoms are at the same position."))
    cur = np.radians(_angle(X, i, j, k))
    n = np.cross(a, b)
    if np.linalg.norm(n) < 1e-6 * np.linalg.norm(a) * np.linalg.norm(b):
        # linear: any axis normal to the line (the same choice every time)
        ref = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 * np.linalg.norm(a) else np.array([0.0, 1.0, 0.0])
        n = np.cross(a, ref)
    # rotating b about a x b by +delta opens the angle; rotating a uses -delta
    R = _rot(n, sgn * (np.radians(theta) - cur))
    X[mv] = (X[mv] - X[j]) @ R.T + X[j]
    return X


def set_dihedral(symbols, coords, i, j, k, l, phi, adj=None):
    """Dihedral i-j-k-l set to ``phi`` (degrees) by rotating the l side (or the i
    side) about the j-k axis."""
    X = np.array(coords, float)
    phi = float(phi)
    if not np.isfinite(phi):
        raise MoveError("bad_value", tr("二面角は数値で指定してください．", "The dihedral angle must be a number."))
    if _angle(X, i, j, k) > 179.0 or _angle(X, j, k, l) > 179.0 or _angle(X, i, j, k) < 1.0 or _angle(X, j, k, l) < 1.0:
        raise MoveError("linear_dihedral", tr("3 つの原子が一直線に並んでいるので，この二面角は決まりません．別の原子を選んでください．",
                                              "Three of the atoms lie on a straight line, so this dihedral angle is not "
                                              "defined. Choose other atoms."))
    adj = adj if adj is not None else connectivity(symbols, X)
    sk, sj = _sides(adj, j, k)          # RingError if the j-k bond is in a ring
    opts = []
    if i not in sk and l in sk:
        opts.append((sk, +1, k))
    if l not in sj and i in sj:
        opts.append((sj, -1, j))
    if not opts:
        raise RingError(tr("この二面角の原子は中央の結合の両側でつながっているので，片側だけを回すことができません．",
                           "The two sides of the central bond of this dihedral angle are connected to each other, so it "
                           "is not possible to rotate only one side."))
    mv, sgn, pivot = min(opts, key=lambda o: len(o[0]))
    axis = X[k] - X[j]
    cur = np.radians(_dihedral(X, i, j, k, l))
    delta = np.radians(wrap_dihedral(phi - np.degrees(cur)))
    R = _rot(axis, sgn * delta)
    X[mv] = (X[mv] - X[pivot]) @ R.T + X[pivot]
    return X


def set_coordinate(symbols, coords, type_, atoms, value, adj=None):
    """Dispatch on ``type_`` ('bond' | 'angle' | 'dihedral')."""
    atoms = check_atoms(len(symbols), type_, atoms)
    if type_ == "bond":
        return set_bond(symbols, coords, *atoms, value, adj=adj)
    if type_ == "angle":
        return set_angle(symbols, coords, *atoms, value, adj=adj)
    return set_dihedral(symbols, coords, *atoms, value, adj=adj)


def moving_atoms(symbols, coords, type_, atoms, adj=None):
    """The atoms a rigid move of this coordinate would move (MoveError if none can move)."""
    X = np.asarray(coords, float)
    probe = X.copy()
    cur = measure(X, type_, atoms)
    step = {"bond": 0.1, "angle": 5.0 if cur < 170 else -5.0, "dihedral": 10.0}[type_]
    Y = set_coordinate(symbols, probe, type_, atoms, cur + step, adj=adj)
    return [a for a in range(len(X)) if np.linalg.norm(Y[a] - X[a]) > 1e-10]


def label(symbols, type_, atoms):
    """'C1–C2–H3' (1-based, as the app names atoms)."""
    return "–".join(f"{symbols[a]}{a + 1}" for a in atoms)
