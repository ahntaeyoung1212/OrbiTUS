"""Walsh diagrams and orbital correlation diagrams: orbital energies along a structural path.

A path is a list of geometries of the same atoms in ONE fixed frame (the frame
of the working geometry; nothing is re-centred, re-oriented or symmetrised
along the path):

- ``coordinate``: one internal coordinate from a start to an end value, every
  geometry made from the working geometry (bond length, angle, dihedral through
  ``engine/geomove.py``; an angle whose two arms are separate groups is opened
  symmetrically about the fixed bisector; the umbrella angle of an AX3 molecule
  moves the three X together about the three-fold axis);
- ``interpolate``: from the working geometry to a second structure of the same
  atoms (aligned onto the working geometry first), either radially about a
  central atom (directions by spherical interpolation, bond lengths linearly:
  Td CH4 -> D2d -> D4h, octahedron -> elongated octahedron) or linearly in
  Cartesian coordinates.

At every point: SCF with the current settings (``calc.make_mf``, MF_HOOKS
included), started from the previous point's density; point group and orbital
labels of that geometry (``sympath.label_point``, tolerance 0.01 Å).

Tracking: the orbitals of neighbouring points are compared in the orthonormal
Löwdin AOs that travel with their atoms, O = (S_k^{1/2} C_k)ᵀ (S_k+1^{1/2} C_k+1)
with AOs matched by index (the AO orientation stays in the fixed frame; a
rotation of the whole molecule between two points is removed with the best
rigid rotation). Unlike the real-space overlap of the two geometries, this does
not depend on which atom moves, on a translation or rotation of the whole
molecule, or (within reason) on the step: a compact core function on an atom
that moves 0.2 Å has almost no real-space overlap with itself (LiF, F 1s:
0.095). Truly degenerate sets of point k+1 (same label, within 2 meV) are
rotated onto their predecessors first (and the degenerate sets of the first
point onto their successors); then the Hungarian method on O². A step whose
smallest matched O² is below 0.5, or whose smallest margin (matched O² minus the
best competitor in its row or column) is below 0.2, is refined by inserting the
midpoint (bounded).
Every MO is tracked (a complete assignment: the partner of an avoided crossing
is never outside the set); the lines shown are those among the lowest occ +
n_virtual orbitals at some point. Afterwards lines of the same path-group irrep
that exchange their order between neighbours are put back in energy order (an
avoided crossing the overlap followed diabatically), except across a step that
stayed unclear.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ..i18n import Text, plural, tr
from . import calc, geomove, options, sympath, xyzio

HARTREE_TO_EV = calc.HARTREE_TO_EV
HA_KJMOL = 2625.499639
DEGENERATE_EV = 2e-3          # orbitals closer than this with the same label form a degenerate set
MIN_OVERLAP2 = 0.5            # below: the step is too coarse, insert a midpoint
MIN_MARGIN = 0.2              # matched overlap² minus the best competitor below this: unclear step, refine
EXTRA_TRACK = 2               # refinement judges the shown window and this many orbitals above it
BROKEN_EV = 5e-3              # members of a set with one degenerate label further apart: symmetry broken
MAX_INSERTED = 10             # at most this many midpoints in all
MAX_DEPTH = 3                 # at most this many halvings of one original step
CROSSING_EV = 1e-3            # two lines of one irrep "cross" only if their order changes by more
MIN_DISTANCE = 0.5            # Å, closest approach of two atoms allowed along a path
DEFAULT_N_VIRTUAL = 8

COORD_UNITS = {"bond": "Å", "angle": "°", "dihedral": "°", "umbrella": "°", "interpolate": ""}


class PathError(Exception):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


def _noop(*_a, **_k):
    pass


# ================================================================ geometry moves

def connectivity(symbols, coords):
    """Neighbour sets: the app's bond detection, as used by engine/geomove.py."""
    return geomove.connectivity(list(symbols), np.asarray(coords, float))


def _side_or_none(adj, a, b):
    """geomove.side_atoms, or None when the bond a-b is in a ring."""
    try:
        return geomove.side_atoms(adj, a, b)
    except geomove.MoveError:
        return None


def _rot(axis, ang):
    axis = np.asarray(axis, float)
    axis = axis / np.linalg.norm(axis)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def _normal(a, b):
    n = np.cross(a, b)
    if np.linalg.norm(n) < 1e-6 * max(1e-12, np.linalg.norm(a) * np.linalg.norm(b)):
        # linear: any axis perpendicular to a (fixed choice)
        ref = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 * np.linalg.norm(a) else np.array([0.0, 1.0, 0.0])
        n = np.cross(a, ref)
    return n / np.linalg.norm(n)


def measure(coords, type_, atoms):
    """Bond length (Å), angle or dihedral (degrees, -180..180), umbrella angle (degrees)."""
    X = np.asarray(coords, float)
    if type_ == "bond":
        i, j = atoms
        return float(np.linalg.norm(X[j] - X[i]))
    if type_ == "angle":
        i, j, k = atoms
        a, b = X[i] - X[j], X[k] - X[j]
        c = a @ b / (np.linalg.norm(a) * np.linalg.norm(b))
        return float(math.degrees(math.acos(max(-1.0, min(1.0, c)))))
    if type_ == "dihedral":
        i, j, k, l = atoms
        b0, b1, b2 = X[i] - X[j], X[k] - X[j], X[l] - X[k]
        b1n = b1 / np.linalg.norm(b1)
        v = b0 - (b0 @ b1n) * b1n
        w = b2 - (b2 @ b1n) * b1n
        return float(math.degrees(math.atan2(np.cross(b1n, v) @ w, v @ w)))
    if type_ == "umbrella":
        a, xs = atoms[0], list(atoms[1:])
        u = umbrella_axis(X, a, xs)
        return float(np.mean([math.degrees(math.acos(max(-1.0, min(1.0, (X[x] - X[a]) @ u / np.linalg.norm(X[x] - X[a])))))
                              for x in xs]))
    raise ValueError(type_)


def umbrella_axis(X, a, xs):
    """Unit three-fold axis of an AX3 unit pointing from A towards the X atoms (planar: the
    normal of the X plane, sign fixed so that its largest component is positive)."""
    X = np.asarray(X, float)
    c = X[xs].mean(axis=0) - X[a]
    if np.linalg.norm(c) > 1e-3:
        return c / np.linalg.norm(c)
    n = np.cross(X[xs[1]] - X[xs[0]], X[xs[2]] - X[xs[0]])
    n = n / np.linalg.norm(n)
    k = int(np.argmax(np.abs(n)))
    return n if n[k] > 0 else -n


def set_umbrella(X0, atoms, alpha_deg, axis=None):
    """AX3 with every A–X bond at ``alpha_deg`` from the three-fold axis (90° = planar),
    bond lengths and azimuths kept, A fixed."""
    X = np.array(X0, float)
    a, xs = atoms[0], list(atoms[1:])
    u = umbrella_axis(X0, a, xs) if axis is None else np.asarray(axis, float)
    al = math.radians(float(alpha_deg))
    for x in xs:
        v = X0[x] - X0[a]
        r = np.linalg.norm(v)
        p = v - (v @ u) * u
        if np.linalg.norm(p) < 1e-8:
            raise PathError("bad_path", tr("X 原子が 3 回軸の上にあるため，傘の角度を変えられません．",
                                           "An X atom lies on the 3-fold axis, so the umbrella angle cannot be changed."))
        p /= np.linalg.norm(p)
        X[x] = X0[a] + r * (math.sin(al) * p + math.cos(al) * u)
    return X


def find_ax3(symbols, coords, tol=0.05):
    """[A, X1, X2, X3] when the molecule is AX3 (4 atoms, three equal X equidistant from A
    and from each other), else None."""
    if len(symbols) != 4:
        return None
    X = np.asarray(coords, float)
    for a in range(4):
        xs = [i for i in range(4) if i != a]
        if len({symbols[i] for i in xs}) != 1 or symbols[a] == symbols[xs[0]]:
            continue
        r = [np.linalg.norm(X[i] - X[a]) for i in xs]
        d = [np.linalg.norm(X[xs[p]] - X[xs[q]]) for p, q in ((0, 1), (0, 2), (1, 2))]
        if max(r) - min(r) <= tol and max(d) - min(d) <= tol:
            adj = connectivity(symbols, X)
            if all(i in adj[a] for i in xs):
                return [a] + xs
    return None


def find_ax2(symbols, coords):
    """[X, A, X'] for a triatomic molecule with A bonded to both others (the X–A–X angle)."""
    if len(symbols) != 3:
        return None
    adj = connectivity(symbols, coords)
    for a in range(3):
        o = [i for i in range(3) if i != a]
        if all(i in adj[a] for i in o):
            return [o[0], a, o[1]]
    return None


def symmetric_angle_sides(symbols, coords, atoms):
    """(side_i, side_k) when the two arms of angle i–j–k are separate groups (then the angle
    is opened symmetrically about the fixed bisector), else None."""
    i, j, k = atoms
    adj = connectivity(symbols, coords)
    if i not in adj[j] or k not in adj[j]:
        return None
    si = _side_or_none(adj, j, i)
    sk = _side_or_none(adj, j, k)
    if si is None or sk is None or set(si) & set(sk) or j in si or j in sk:
        return None
    return si, sk


def set_angle_symmetric(X0, atoms, theta_deg, sides):
    X = np.array(X0, float)
    i, j, k = atoms
    si, sk = sides
    n = _normal(X0[i] - X0[j], X0[k] - X0[j])
    d = math.radians(float(theta_deg)) - math.radians(measure(X0, "angle", atoms))
    Rk, Ri = _rot(n, d / 2), _rot(n, -d / 2)
    X[sk] = (X0[sk] - X0[j]) @ Rk.T + X0[j]
    X[si] = (X0[si] - X0[j]) @ Ri.T + X0[j]
    return X


# ------------------------------------------------------------------ interpolation

def _kabsch(P, Q, w, allow_improper=False):
    """Rotation R (3×3) minimising Σ w |P R^T - Q|² for centred P, Q."""
    H = (P * w[:, None]).T @ Q
    U, _, Vt = np.linalg.svd(H)
    d = 1.0 if allow_improper else float(np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0)
    D = np.diag([1.0, 1.0, d])
    if allow_improper:
        return Vt.T @ U.T
    return Vt.T @ D @ U.T


def central_atom(symbols, A, B):
    """Index of an atom bonded to every other atom in both geometries (heaviest first), or None."""
    n = len(symbols)
    if n < 3:
        return None
    adjA, adjB = connectivity(symbols, A), connectivity(symbols, B)
    cands = [i for i in range(n) if len(adjA[i]) == n - 1 and len(adjB[i]) == n - 1]
    if not cands:
        return None
    return max(cands, key=lambda i: (xyzio.Z_OF.get(symbols[i], 0), -i))


def align_target(symbols, X0, Y, center=None):
    """Target geometry ``Y`` moved rigidly onto ``X0`` (same atoms, same order): centre of
    mass (or the central atom) and the best rotation; a mirror image is used when it fits
    clearly better. Returns ``(Y_aligned, rmsd, mirrored)``."""
    from pyscf.data import elements
    X0 = np.asarray(X0, float)
    Y = np.asarray(Y, float)
    w = np.array([elements.MASSES[xyzio.Z_OF[s]] for s in symbols], float)
    if center is None:
        cx = (w[:, None] * X0).sum(0) / w.sum()
        cy = (w[:, None] * Y).sum(0) / w.sum()
    else:
        cx, cy = X0[center], Y[center]
    P, Q = Y - cy, X0 - cx
    best = None
    for improper in (False, True):
        R = _kabsch(P, Q, w, improper)
        Ya = P @ R.T + cx
        rmsd = float(np.sqrt((w * ((Ya - X0) ** 2).sum(1)).sum() / w.sum()))
        if best is None or rmsd < best[1] - 1e-3:
            best = (Ya, rmsd, improper and np.linalg.det(R) < 0)
    return best[0], best[1], bool(best[2])


def interpolate(X0, Y, t, method="cartesian", center=None):
    X0 = np.asarray(X0, float)
    Y = np.asarray(Y, float)
    t = float(t)
    if method != "radial" or center is None:
        return (1 - t) * X0 + t * Y
    out = np.array(X0, float)
    c = X0[center]
    for i in range(len(X0)):
        if i == center:
            continue
        v0, v1 = X0[i] - c, Y[i] - c
        r0, r1 = np.linalg.norm(v0), np.linalg.norm(v1)
        u0, u1 = v0 / r0, v1 / r1
        om = math.acos(max(-1.0, min(1.0, float(u0 @ u1))))
        if om < 1e-9:
            u = u0
        elif om > math.radians(179.0):
            out[i] = (1 - t) * X0[i] + t * Y[i]       # opposite directions: no unique arc
            continue
        else:
            u = (math.sin((1 - t) * om) * u0 + math.sin(t * om) * u1) / math.sin(om)
        out[i] = c + ((1 - t) * r0 + t * r1) * u
    return out


# ------------------------------------------------------------------ path specification

def prepare_path(symbols, coords, opts, tolerance=0.1, symmetrize=True):
    """Check the path options and return the path specification for the worker:
    ``{kind, type, atoms, start, end, n_points, ..., label, unit}``; raises PathError.

    ``opts``: ``{"kind": "coordinate", "type": "bond"|"angle"|"dihedral"|"umbrella",
    "atoms": [...], "start": v0, "end": v1, "n_points": n}`` or ``{"kind": "interpolate",
    "target": N×3 (Å, same atoms and order), "target_symbols": [...], "method":
    "auto"|"radial"|"cartesian", "n_points": n}``.
    """
    symbols = list(symbols)
    X0 = np.asarray(coords, float)
    nat = len(symbols)
    if nat < 2:
        raise PathError("needs_molecule", tr("原子 1 個では構造を変えられません．分子を読み込んでください．",
                                             "The structure of a single atom cannot be changed. Load a molecule."))
    kind = opts.get("kind", "coordinate")
    try:
        n = int(opts.get("n_points", 19))
    except (TypeError, ValueError, OverflowError):
        raise PathError("bad_options", tr("点の数は整数で指定してください．", "The number of points must be an integer."))
    if not 3 <= n <= 61:
        raise PathError("bad_options", tr("点の数は 3 から 61 の間にしてください．", "The number of points must be between 3 and 61."))
    if kind == "coordinate":
        typ = opts.get("type")
        need = {"bond": 2, "angle": 3, "dihedral": 4, "umbrella": 4}
        if not isinstance(typ, str) or typ not in need:
            raise PathError("bad_options", tr("変える座標の種類は 結合長，結合角，二面角，傘の角度 のどれかです．",
                                              "The kind of coordinate must be bond length, bond angle, dihedral angle or "
                                              "umbrella angle."))
        atoms = opts.get("atoms")
        try:
            atoms = [int(a) for a in atoms]
        except (TypeError, ValueError, OverflowError):
            raise PathError("bad_options", tr("原子の番号を指定してください．", "Give the atom numbers."))
        if len(atoms) != need[typ] or len(set(atoms)) != len(atoms) or not all(0 <= a < nat for a in atoms):
            raise PathError("bad_atoms", tr(f"{_TYPE_NAMES[typ]}には異なる原子を {need[typ]} 個選んでください．",
                                            f"Choose {need[typ]} different atoms for the {_TYPE_NAMES[typ]}."))
        try:
            v0, v1 = float(opts.get("start")), float(opts.get("end"))
        except (TypeError, ValueError, OverflowError):
            raise PathError("bad_options", tr("始めと終わりの値を数値で指定してください．", "The start and the end value must be numbers."))
        if not (np.isfinite(v0) and np.isfinite(v1)) or abs(v1 - v0) < 1e-6:
            raise PathError("bad_options", tr("始めと終わりの値を変えてください（同じ値では図になりません）．",
                                              "Use different values for the start and the end (equal values give no diagram)."))
        lo, hi = _RANGES[typ]
        if not (lo <= v0 <= hi and lo <= v1 <= hi):
            raise PathError("bad_options", tr(f"{_TYPE_NAMES[typ]}は {lo:g} から {hi:g} {COORD_UNITS[typ]} の間で指定してください．",
                                              f"The {_TYPE_NAMES[typ]} must be between {lo:g} and {hi:g} {COORD_UNITS[typ]}."))
        spec = {"kind": "coordinate", "type": typ, "atoms": atoms, "start": v0, "end": v1, "n_points": n,
                "unit": COORD_UNITS[typ], "current": None}
        if typ == "umbrella":
            ax3 = find_ax3(symbols, X0)
            if ax3 is None or ax3[0] != atoms[0] or set(ax3[1:]) != set(atoms[1:]):
                raise PathError("bad_atoms", tr("傘の角度は AX3 型の分子（NH3 など，原子 4 個）の中心原子 A と 3 個の X で選んでください．",
                                                "For the umbrella angle, choose the central atom A and the three X atoms "
                                                "of an AX3 molecule (such as NH3, 4 atoms)."))
            spec["axis"] = umbrella_axis(X0, atoms[0], atoms[1:]).tolist()
        if typ == "angle":
            sides = symmetric_angle_sides(symbols, X0, atoms)
            spec["symmetric"] = sides is not None
            if sides is not None:
                spec["sides"] = [list(sides[0]), list(sides[1])]
        spec["current"] = measure(X0, typ, atoms)
        if typ in ("bond", "angle", "dihedral") and not spec.get("symmetric"):
            try:
                for v in (v0, v1):
                    geomove.set_coordinate(symbols, X0, typ, atoms, v)
            except geomove.MoveError as exc:       # RingError, atoms not bonded, ...
                raise PathError(exc.code, exc.message)
    elif kind == "interpolate":
        Y = opts.get("target")
        tsym = opts.get("target_symbols")
        try:
            Y = np.asarray(Y, float)
        except (TypeError, ValueError, OverflowError):
            raise PathError("bad_target", tr("2 つ目の構造の座標を読めません．", "The coordinates of the second structure cannot be read."))
        if tsym is not None and [xyzio.normalize_element(s) for s in tsym] != symbols:
            if sorted(xyzio.normalize_element(s) for s in tsym) == sorted(symbols):
                raise PathError("atoms_differ",
                                tr("2 つ目の構造は原子の並び順が作業中の構造と違います．同じ原子を同じ順番で並べた構造を使ってください．",
                                   "The atoms of the second structure are in a different order from the working "
                                   "structure. Use a structure with the same atoms in the same order."))
            raise PathError("atoms_differ", tr("2 つ目の構造は原子の種類か数が作業中の構造と違います．同じ分子の別の形を使ってください．",
                                               "The second structure has other elements or another number of atoms than "
                                               "the working structure. Use another shape of the same molecule."))
        if Y.shape != X0.shape or not np.all(np.isfinite(Y)):
            raise PathError("atoms_differ", tr("2 つ目の構造は原子の数が作業中の構造と違います．同じ分子の別の形を使ってください．",
                                               "The second structure has another number of atoms than the working "
                                               "structure. Use another shape of the same molecule."))
        method = opts.get("method", "auto")
        if method not in ("auto", "radial", "cartesian"):
            raise PathError("bad_options", tr("補間の方法は auto，radial，cartesian のどれかです．",
                                              "The interpolation method must be auto, radial or cartesian."))
        center = central_atom(symbols, X0, Y) if method in ("auto", "radial") else None
        if method == "radial" and center is None:
            raise PathError("bad_options", tr("すべての原子と結合した中心原子がないため，中心原子のまわりの補間は使えません．",
                                              "There is no central atom bonded to all the other atoms, so the "
                                              "interpolation about a central atom is not available."))
        used = "radial" if center is not None else "cartesian"
        Ya, rmsd, mirrored = align_target(symbols, X0, Y, center)
        if rmsd < 1e-3:
            raise PathError("same_structure", tr("2 つ目の構造は作業中の構造と同じです．形の違う構造を選んでください．",
                                                 "The second structure is the same as the working structure. Choose a "
                                                 "structure with a different shape."))
        swaps = better_order(symbols, X0, Y, center, rmsd)
        if swaps:
            names = tr("，",
                       ", ").join(tr(f"{symbols[i]}{i + 1} と {symbols[j]}{j + 1}", f"{symbols[i]}{i + 1} and {symbols[j]}{j + 1}")
                                       for i, j in swaps[:6])
            raise PathError("atoms_order",
                            tr("2 つ目の構造の原子の並び順が，作業中の構造と対応していないようです"
                               f"（{names}{' など' if len(swaps) > 6 else ''} を入れかえると，2 つの構造がずっとよく重なります）．"
                               "このまま結ぶと，原子が別の原子のところへ移る不自然な経路になります．"
                               "2 つ目の構造の原子を，作業中の構造と同じ順番に並べ直してください．",
                               "The order of the atoms in the second structure does not seem to correspond to the working structure "
                               f"(the two structures fit much better after exchanging {names}{', …' if len(swaps) > 6 else ''}). "
                               "Connecting them as they are gives an unnatural path in which atoms move to the places of other atoms. "
                               "Put the atoms of the second structure into the same order as in the working structure."))
        spec = {"kind": "interpolate", "target": Ya.tolist(), "method": used, "center": center,
                "n_points": n, "start": 0.0, "end": 1.0, "unit": "", "rmsd": rmsd, "mirrored": mirrored,
                "type": "interpolate", "atoms": []}
    else:
        raise PathError("bad_options", tr("経路の種類は coordinate（座標を変える）か interpolate（2 つの構造を結ぶ）です．",
                                          "The kind of path must be coordinate (change a coordinate) or interpolate "
                                          "(connect two structures)."))
    spec["label"] = path_label(symbols, spec)
    xs = np.linspace(spec["start"], spec["end"], n)
    geoms = [geometry_at(symbols, X0, spec, x) for x in (np.linspace(spec["start"], spec["end"], 4 * n - 3)
                                                          if kind == "interpolate" else xs)]
    dmin = min(_min_distance(G) for G in geoms)
    if dmin < MIN_DISTANCE:
        raise PathError("atoms_clash", tr(f"経路の途中で原子どうしが {dmin:.2f} Å まで近づきます．範囲を変えてください．",
                                          f"Along the path two atoms come as close as {dmin:.2f} Å. Change the range."))
    if kind == "interpolate":
        close = _closest_relative(symbols, geoms)
        if close is not None:
            i, j, d, x = close
            raise PathError("atoms_clash",
                            tr(f"補間した経路の途中（割合 {x:.2f}）で {symbols[i]}{i + 1} と {symbols[j]}{j + 1} が {d:.2f} Å まで近づき，"
                               "共有結合半径の和の半分より近くなります．2 つ目の構造の原子の並び順と形を確かめてください．",
                               f"On the interpolated path (at the fraction {x:.2f}), {symbols[i]}{i + 1} and {symbols[j]}{j + 1} come as "
                               f"close as {d:.2f} Å, less than half the sum of their covalent radii. Check the order of the atoms "
                               "and the shape of the second structure."))
    return spec


CLASH_FRACTION = 0.5          # interpolated paths: no pair closer than this × sum of covalent radii


def _covalent_radii(symbols):
    from pyscf.data import radii
    return np.array([radii.COVALENT[xyzio.Z_OF[s]] * radii.BOHR for s in symbols], float)


def _closest_relative(symbols, geoms):
    """(i, j, d, fraction) of the worst pair closer than CLASH_FRACTION × (r_i + r_j) anywhere
    on the sampled geometries, or None."""
    rc = _covalent_radii(symbols)
    lim = CLASH_FRACTION * (rc[:, None] + rc[None, :])
    worst = None
    n = len(geoms)
    for g, G in enumerate(geoms):
        G = np.asarray(G, float)
        d = np.linalg.norm(G[:, None, :] - G[None, :, :], axis=2)
        r = d / lim
        np.fill_diagonal(r, np.inf)
        i, j = np.unravel_index(int(np.argmin(r)), r.shape)
        if r[i, j] < 1.0 and (worst is None or r[i, j] < worst[0]):
            worst = (r[i, j], int(min(i, j)), int(max(i, j)), float(d[i, j]), g / max(1, n - 1))
    return None if worst is None else worst[1:]


def better_order(symbols, X0, Y, center, rmsd0):
    """Pairs (i, j) of same-element atoms that should be exchanged in the target: after the
    alignment, the Hungarian assignment of same-element atoms on distances (repeated with
    re-alignment) finds an order that fits clearly better (RMSD lower by 0.1 Å and by a
    quarter). Symmetry-equivalent orders (the same fit) are not reported. [] if the given
    order is right."""
    from scipy.optimize import linear_sum_assignment
    Y = np.asarray(Y, float)
    n = len(symbols)
    perm = np.arange(n)
    best = rmsd0
    for _ in range(4):
        Ya, _, _ = align_target(symbols, X0, Y[perm], center)
        new = perm.copy()
        for el in set(symbols):
            idx = [i for i in range(n) if symbols[i] == el]
            if len(idx) < 2:
                continue
            D = np.linalg.norm(X0[idx][:, None, :] - Ya[idx][None, :, :], axis=2)
            r, c = linear_sum_assignment(D)
            new[np.array(idx)[r]] = perm[np.array(idx)[c]]
        if np.array_equal(new, perm):
            break
        _, rm, _ = align_target(symbols, X0, Y[new], center)
        if rm >= best - 1e-9:
            break
        perm, best = new, rm
    if np.array_equal(perm, np.arange(n)) or not (best < rmsd0 - 0.1 and best < 0.75 * rmsd0):
        return []
    swaps, seen = [], set()
    for i in range(n):
        j = int(perm[i])
        if j != i and (j, i) not in seen:
            seen.add((i, j))
            swaps.append((i, j))
    return swaps


_TYPE_NAMES = dict(geomove.NAMES, umbrella=Text("傘の角度", "umbrella angle"))
_RANGES = {"bond": (0.3, 6.0), "angle": (10.0, 180.0), "dihedral": (-360.0, 360.0), "umbrella": (20.0, 160.0)}


def _min_distance(X):
    X = np.asarray(X, float)
    d = np.linalg.norm(X[:, None, :] - X[None, :, :], axis=2)
    d[np.diag_indices(len(X))] = np.inf
    return float(d.min()) if len(X) > 1 else np.inf


def path_label(symbols, spec):
    """Axis label (current language), e.g. '結合角 H2–O1–H3 (°)', with 1-based atom names as on the page."""
    if spec["kind"] == "interpolate":
        return tr("補間の割合（0 = 作業中の構造，1 = 2 つ目の構造）", "Fraction (0 = working, 1 = second structure)")
    names = [f"{symbols[a]}{a + 1}" for a in spec["atoms"]]
    if spec["type"] == "umbrella":
        return tr(f"傘の角度 {names[0]}–{'，'.join(names[1:])}（結合と 3 回軸のなす角，90° で平面）(°)",
                  f"Umbrella angle at {names[0]} (bond–3-fold axis; 90° = planar) (°)")
    name = str(_TYPE_NAMES[spec["type"]])
    return f"{name[:1].upper()}{name[1:]} {'–'.join(names)} ({COORD_UNITS[spec['type']]})"


def geometry_at(symbols, X0, spec, x):
    """Geometry of the path at coordinate value (or fraction) ``x``, in the frame of ``X0``."""
    X0 = np.asarray(X0, float)
    if spec["kind"] == "interpolate":
        return interpolate(X0, np.asarray(spec["target"], float), x, spec["method"], spec.get("center"))
    typ, atoms = spec["type"], spec["atoms"]
    if typ == "umbrella":
        return set_umbrella(X0, atoms, x, spec.get("axis"))
    if typ == "angle" and spec.get("symmetric"):
        return set_angle_symmetric(X0, atoms, x, spec["sides"])
    return np.asarray(geomove.set_coordinate(list(symbols), X0, typ, atoms, float(x)), float)


# ===================================================================== SCF points

def _channels(mf):
    e = np.asarray(mf.mo_energy)
    if e.ndim == 2:
        return [("alpha", e[0], np.asarray(mf.mo_occ[0]), np.asarray(mf.mo_coeff[0])),
                ("beta", e[1], np.asarray(mf.mo_occ[1]), np.asarray(mf.mo_coeff[1]))]
    return [("restricted", e, np.asarray(mf.mo_occ), np.asarray(mf.mo_coeff))]


def compute_point(symbols, X, settings, dm0=None, emit=_noop, label="point"):
    """SCF + labels at one geometry. Returns a dict with the Mole, energies, MOs, labels."""
    mol = calc.build_mol(symbols, X, settings)
    mf = calc.make_mf(mol, settings)
    if dm0 is not None and np.shape(dm0)[-1] == mol.nao_nr():
        guess = np.asarray(dm0)
        mf.get_init_guess = lambda *a, **k: guess       # start from the previous point's density
    quiet = (lambda t, **k: None if t == "scf_iter" else emit(t, **k))
    calc.run_scf(mf, quiet, label=label)
    chans = _channels(mf)
    lab = sympath.label_point(symbols, X, lambda Y: calc.build_mol(symbols, Y, settings),
                              [(c[0], c[3], c[1]) for c in chans])
    return {"X": np.asarray(X, float), "mol": mol, "Shalf": lowdin_half(mol),
            "e_tot": float(mf.e_tot), "converged": bool(mf.converged),
            "dm": mf.make_rdm1(), "ch": {c[0]: {"e": c[1], "occ": c[2], "C": c[3]} for c in chans},
            "labels": lab["labels"], "irreps": lab["irreps"], "pg": lab["point_group"], "note": lab["note"]}


# ======================================================================= tracking

def lowdin_half(mol):
    """S^{1/2} of the AO overlap of one geometry (symmetric square root)."""
    S = mol.intor_symmetric("int1e_ovlp")
    w, V = np.linalg.eigh(S)
    return (V * np.sqrt(np.clip(w, 0.0, None))) @ V.T


def rigid_rotation(Xa, Xb):
    """Proper rotation R with ``Xb - cb ≈ (Xa - ca) Rᵀ`` (centroids removed), or None when a
    rotation does not explain the step clearly better than no rotation (by 1e-3 Å RMS):
    a whole-molecule rotation between two points is removed, while a bend or a stretch in the
    fixed frame (and the free rotation about the axis of a linear molecule) is left alone."""
    A = np.asarray(Xa, float) - np.mean(Xa, axis=0)
    B = np.asarray(Xb, float) - np.mean(Xb, axis=0)
    if len(A) < 2:
        return None
    R = _kabsch(A, B, np.ones(len(A)))
    r0 = math.sqrt(float(((A - B) ** 2).sum(1).mean()))
    r1 = math.sqrt(float(((A @ R.T - B) ** 2).sum(1).mean()))
    if r0 - r1 < 1e-3:
        return None
    return R


def atom_basis(pa, pb, C):
    """Orbitals of point a (columns of C) as vectors in the orthonormal Löwdin AOs of a,
    which travel with their atoms (AOs matched by index between the two geometries), turned
    by the best rigid rotation from a to b when the whole molecule rotated."""
    L = pa["Shalf"] @ np.asarray(C, float)
    R = rigid_rotation(pa["X"], pb["X"])
    if R is not None:
        from . import symmetry
        L = symmetry._ao_rep(pa["mol"], R, list(range(len(pa["X"])))) @ L
    return L


def degenerate_blocks(e_ha, labels):
    """Consecutive index blocks (≥ 2 members) of truly degenerate orbitals: same non-empty
    label within DEGENERATE_EV (unlabelled orbitals: within 1e-5 eV)."""
    e = np.asarray(e_ha) * HARTREE_TO_EV
    out = []
    i = 0
    while i < len(e):
        j = i
        while j + 1 < len(e) and (
                (labels[j + 1] and labels[j + 1] == labels[i] and abs(e[j + 1] - e[i]) < DEGENERATE_EV)
                or (not labels[j + 1] and not labels[i] and abs(e[j + 1] - e[i]) < 1e-5)):
            j += 1
        if j > i:
            out.append(list(range(i, j + 1)))
        i = j + 1
    return out


def _align_block(M_block):
    """Orthogonal g×g rotation R maximising tr(Rᵀ M) for the g×g overlap block M."""
    U, _, Vt = np.linalg.svd(M_block)
    return U @ Vt


def unmix_onto(La, Lb, Cb, blocks):
    """Rotate each degenerate block of point b (columns of Lb / Cb) onto the lines of point a
    (La, same Löwdin metric). Returns new (Lb, Cb)."""
    Lb = np.array(Lb, float)
    Cb = np.array(Cb, float)
    for blk in blocks:
        M = La.T @ Lb[:, blk]                               # (n_lines, g)
        top = np.argsort(-(M ** 2).sum(1))[:len(blk)]
        R = _align_block(M[top].T)
        Lb[:, blk] = Lb[:, blk] @ R
        Cb[:, blk] = Cb[:, blk] @ R
    return Lb, Cb


def unmix_start(La, Ca, Lb, blocks):
    """Rotate the degenerate blocks of the first point (La / Ca) onto their successors (Lb)."""
    Ca = np.array(Ca, float)
    for blk in blocks:
        M = La[:, blk].T @ Lb                               # (g, n_b)
        top = np.argsort(-(M ** 2).sum(0))[:len(blk)]
        R = _align_block(M[:, top])
        Ca[:, blk] = Ca[:, blk] @ R
    return Ca


def track_step(C_lines, pa, pb, channel):
    """Assign the lines (columns of C_lines at point a) to the orbitals of point b.

    Overlap matrix O = (S_a^{1/2} C_a)ᵀ (S_b^{1/2} C_b): the orbitals compared in the
    orthonormal Löwdin AOs that travel with their atoms (independent of which atom moves,
    of a translation and, through ``rigid_rotation``, of a rotation of the whole molecule).
    Returns ``(cols, C_b_lines, overlap2, margin)``: MO index at b of every line, the
    (possibly rotated) coefficients of those orbitals, the squared overlaps of the
    assignment and, per line, its margin over the best competing orbital or line.
    """
    from scipy.optimize import linear_sum_assignment
    La = atom_basis(pa, pb, C_lines)
    ch = pb["ch"][channel]
    Lb = pb["Shalf"] @ ch["C"]
    Cb = ch["C"]
    blocks = degenerate_blocks(ch["e"], pb["labels"][channel])
    if blocks:
        Lb, Cb = unmix_onto(La, Lb, Cb, blocks)
    O = (La.T @ Lb) ** 2
    row, col = linear_sum_assignment(-O)
    order = np.argsort(row)
    row, cols = row[order], col[order]
    matched = O[row, cols]
    margin = np.empty(len(row))
    for i, j in zip(row, cols):
        r = np.delete(O[i], j)
        c = np.delete(O[:, j], i)
        alt = max(r.max() if r.size else 0.0, c.max() if c.size else 0.0)
        margin[i] = O[i, j] - alt
    return [int(c) for c in cols], Cb[:, cols], matched, margin


# ========================================================================== run

def run(symbols, coords, settings, spec, emit=_noop, n_virtual=DEFAULT_N_VIRTUAL):
    """The whole diagram: SCF along the path, tracking, labels, result dict + arrays."""
    t0 = time.perf_counter()
    symbols = list(symbols)
    X0 = np.asarray(coords, float)
    xs = [float(x) for x in np.linspace(spec["start"], spec["end"], int(spec["n_points"]))]
    n0 = len(xs)
    pts = []
    dm = None
    unit = spec.get("unit", "")
    fmt_x = (lambda x: f"{x:.3f}") if spec["kind"] == "interpolate" else (
        lambda x: f"{x:.3f} {unit}" if unit == "Å" else f"{x:.1f}{unit}")
    emit("stage", text=tr(f"経路に沿って SCF を計算中…（{n0} 点，{options.method_label(settings)}/{settings['basis']}）",
                          f"Running the SCF along the path… ({n0} points, "
                          f"{options.method_label(settings)}/{settings['basis']})"))
    for k, x in enumerate(xs):
        emit("stage", text=tr(f"点 {k + 1}/{n0}（{fmt_x(x)}）の SCF と軌道のラベルを計算中…",
                              f"Point {k + 1}/{n0} ({fmt_x(x)}): SCF and labels of the orbitals…"))
        p = compute_point(symbols, geometry_at(symbols, X0, spec, x), settings, dm, emit, label=f"orbpath x = {x:.4f}")
        p["x"], p["inserted"] = x, False
        dm = p["dm"]
        pts.append(p)
        emit("orbpath_point", index=k, x=x, e_tot_ha=p["e_tot"], point_group=p["pg"]["schoenflies"],
             converged=p["converged"])
        emit("progress", fraction=0.9 * (k + 1) / n0, text=tr(
            f"点 {k + 1}/{n0}: {fmt_x(x)}，点群 {p['pg']['schoenflies']}，E = {p['e_tot'] * HARTREE_TO_EV:.4f} eV",
            f"Point {k + 1}/{n0}: {fmt_x(x)}, point group {p['pg']['schoenflies']}, E = {p['e_tot'] * HARTREE_TO_EV:.4f} eV"))
    channels = list(pts[0]["ch"].keys())
    notes = []
    # ---- every MO is tracked (the assignment is complete, so no partner of an avoided crossing
    # can be missing); shown are the lines that are among the lowest occ + n_virtual orbitals
    # at some point of the path (a level coming down from above is shown)
    ntr, nsel = {}, {}
    for c in channels:
        nmo = pts[0]["ch"][c]["C"].shape[1]
        nocc = int(np.sum(pts[0]["ch"][c]["occ"] > 1e-6))
        nsel[c] = min(nmo, nocc + max(0, int(n_virtual)))
        ntr[c] = nmo
    # ---- tracking, with midpoint refinement
    depth = [0] * len(pts)                    # halvings that produced the step k -> k+1
    track = {c: {"cols": None, "C": None} for c in channels}
    inserted = 0
    for c in channels:
        ch0 = pts[0]["ch"][c]
        blocks = degenerate_blocks(ch0["e"], pts[0]["labels"][c])
        C0 = ch0["C"]
        if blocks and len(pts) > 1:
            La = atom_basis(pts[0], pts[1], C0)
            C0 = unmix_start(La, C0, pts[1]["Shalf"] @ pts[1]["ch"][c]["C"], blocks)
        track[c]["cols"] = [list(range(ntr[c]))]
        track[c]["C"] = [np.array(C0[:, :ntr[c]], float)]
    min_ov, min_margin, unsure = [], [], []
    k = 0
    warned = False
    while k < len(pts) - 1:
        res = {c: track_step(track[c]["C"][k], pts[k], pts[k + 1], c) for c in channels}
        # quality of the assignment over the lines in the shown window and the next ones above it
        # (diffuse virtuals far above must not cause refinement)
        near = {c: np.asarray(track[c]["cols"][k]) < nsel[c] + EXTRA_TRACK for c in channels}
        worst = min(float(r[2][near[c]].min()) for c, r in res.items() if near[c].any())
        tight = min(float(r[3][near[c]].min()) for c, r in res.items() if near[c].any())
        bad = worst < MIN_OVERLAP2 or tight < MIN_MARGIN
        if bad and inserted < MAX_INSERTED and depth[k] < MAX_DEPTH:
            xm = 0.5 * (pts[k]["x"] + pts[k + 1]["x"])
            emit("stage", text=tr(f"となりの点で軌道の対応がはっきりしない（重なり {worst:.2f}，差 {tight:.2f}）ので，"
                                  f"間に点（{fmt_x(xm)}）を追加しています…",
                                  f"The correspondence of the orbitals of neighboring points is not clear (overlap {worst:.2f}, "
                                  f"margin {tight:.2f}); adding a point in between ({fmt_x(xm)})…"))
            emit("log", text=f"orbpath: min overlap^2 {worst:.3f}, min margin {tight:.3f} between x = {pts[k]['x']:.4f} "
                             f"and {pts[k + 1]['x']:.4f}: inserting x = {xm:.4f}")
            p = compute_point(symbols, geometry_at(symbols, X0, spec, xm), settings, pts[k]["dm"], emit,
                              label=f"orbpath x = {xm:.4f} (inserted)")
            p["x"], p["inserted"] = xm, True
            pts.insert(k + 1, p)
            d = depth[k] + 1
            depth[k] = d
            depth.insert(k + 1, d)
            inserted += 1
            continue
        if worst < MIN_OVERLAP2:
            unsure.append(k)
            if not warned:
                warned = True
                notes.append(tr(f"{fmt_x(pts[k]['x'])} と {fmt_x(pts[k + 1]['x'])} の間で軌道の重なりが小さく（{worst:.2f}），"
                                "線のつなぎ方が正しくないかもしれません．点の数を増やしてください．",
                                f"Between {fmt_x(pts[k]['x'])} and {fmt_x(pts[k + 1]['x'])} the overlap of the orbitals is small "
                                f"({worst:.2f}), so the lines may be connected incorrectly. Increase the number of points."))
        for c in channels:
            cols, Cb, _, _ = res[c]
            track[c]["cols"].append(cols)
            track[c]["C"].append(Cb)
        min_ov.append(worst)
        min_margin.append(tight)
        k += 1
    if inserted:
        notes.append(tr(f"軌道のつながりをはっきりさせるため，点を {inserted} 個追加しました（全部で {len(pts)} 点）．",
                        f"{inserted} {plural(inserted, 'point was', 'points were')} added to make the connection of the "
                        f"orbitals clear ({len(pts)} points in all)."))
    # ---- path group
    pgs = [p["pg"] for p in pts]
    pgroup, uniform = sympath.path_group(pgs)
    if not uniform:
        names = sorted({p["schoenflies"] for p in pgs[1:-1]})
        notes.append(tr(f"経路の途中で点群が変わります（{'，'.join(names)}）．いちばん低い {pgroup['schoenflies']} を経路の点群とします．",
                        f"The point group changes along the path ({', '.join(names)}). The lowest one, {pgroup['schoenflies']}, "
                        "is taken as the point group of the path."))
    inner_idx = [i for i in range(1, len(pts) - 1) if pts[i]["pg"]["schoenflies"] == pgroup["schoenflies"]] \
        or [i for i in range(len(pts)) if pts[i]["pg"]["schoenflies"] == pgroup["schoenflies"]]
    # ---- lines
    lines = []
    for c in channels:
        cols_k = track[c]["cols"]
        for m in range(ntr[c]):
            idx = [cols_k[k][m] for k in range(len(pts))]
            ln = {"id": f"{c[0]}{m}", "channel": c, "mo": idx,
                  "e": [float(pts[k]["ch"][c]["e"][idx[k]]) for k in range(len(pts))],
                  "occ": [float(pts[k]["ch"][c]["occ"][idx[k]]) for k in range(len(pts))],
                  "labels": [pts[k]["labels"][c][idx[k]] for k in range(len(pts))],
                  "irreps": [pts[k]["irreps"][c][idx[k]] for k in range(len(pts))],
                  "_m": m}
            lines.append(ln)
    # ---- one naming of the path group's axes along the whole path (D2, D2h, C2v: b1/b2/b3)
    sympath.harmonize_axis_names(lines, [p["pg"]["schoenflies"] for p in pts], pgroup["schoenflies"])
    for ln in lines:
        _line_path_irrep(ln, inner_idx)
    # ---- non-crossing rule within one path irrep (not across a step that stayed unclear)
    swaps = enforce_noncrossing(lines, pts, track, skip={k + 1 for k in unsure})
    for ln in lines:
        _line_path_irrep(ln, inner_idx)
    if swaps:
        xs_sw = sorted({fmt_x(pts[k]["x"]) for k in swaps})
        notes.append(tr(f"同じ既約表現の線が入れかわっていた点（{'，'.join(xs_sw[:6])}{' など' if len(xs_sw) > 6 else ''}）で，"
                        "非交差則に従ってエネルギーの順に並べ直しました（回避交差）．",
                        "Lines of the same irreducible representation had exchanged places at some points "
                        f"({', '.join(xs_sw[:6])}{', …' if len(xs_sw) > 6 else ''}); they were put back into the order of the energies "
                        "according to the non-crossing rule (avoided crossing)."))
    # ---- the lines shown: in the window (occ + n_virtual lowest) at some point
    lines = [ln for ln in lines if min(ln["mo"]) < nsel[ln["channel"]]]
    bad = [ln for ln in lines if not ln["path_consistent"]]
    if bad:
        notes.append(tr(f"{len(bad)} 本の線で経路の途中の既約表現が一定でありません．線のつなぎ方が正しくない可能性があります．点の数を増やしてください．",
                        f"The irreducible representation of {len(bad)} {plural(len(bad), 'line', 'lines')} is not "
                        f"constant along the path. The lines may be connected incorrectly. Increase the number of points."))
    # ---- output
    out = build_result(symbols, settings, spec, pts, lines, channels, pgroup, min_ov, notes, inserted)
    out["min_margin"] = [round(v, 6) for v in min_margin]
    out["timing_s"] = round(time.perf_counter() - t0, 3)
    arrays = {"coords": [p["X"] for p in pts],
              "C": [{c: track[c]["C"][k][:, [ln["_m"] for ln in lines if ln["channel"] == c]] for c in channels}
                    for k in range(len(pts))],
              "line_ids": {c: [ln["id"] for ln in lines if ln["channel"] == c] for c in channels},
              "symbols": symbols, "settings": dict(settings)}
    return out, arrays


def _line_path_irrep(ln, inner_idx):
    irs = [ln["irreps"][k] for k in inner_idx]
    known = [i for i in irs if i]
    vals = sorted(set(known))
    ln["irrep_path"] = vals[0] if len(vals) == 1 else (max(vals, key=known.count) if vals else "")
    ln["path_consistent"] = len(vals) <= 1 and len(known) == len(irs)


def enforce_noncrossing(lines, pts, track, skip=()):
    """Put lines of the same channel and path irrep back into energy order wherever two of
    them exchanged order (by more than CROSSING_EV). Swaps the MO index, energy, occupation,
    labels and tracked coefficients together. Returns the set of point indices changed."""
    changed = set()
    groups = {}
    for ln in lines:
        if ln["irrep_path"]:
            groups.setdefault((ln["channel"], ln["irrep_path"]), []).append(ln)
    for (c, _), grp in groups.items():
        if len(grp) < 2:
            continue
        # reference order: energies at the first point (ties: at the second point)
        grp.sort(key=lambda l: (round(l["e"][0] * HARTREE_TO_EV, 4), l["e"][min(1, len(l["e"]) - 1)]))
        for k in range(len(pts)):
            if k in skip:
                continue
            es = [l["e"][k] for l in grp]
            # wrong order: a line that belongs below another lies above it by more than CROSSING_EV
            if all((es[r] - min(es[r + 1:])) * HARTREE_TO_EV <= CROSSING_EV for r in range(len(grp) - 1)):
                continue
            want = sorted(range(len(grp)), key=lambda i: es[i])
            snap = [(l["mo"][k], l["e"][k], l["occ"][k], l["labels"][k], l["irreps"][k],
                     track[c]["C"][k][:, l["_m"]].copy()) for l in grp]
            for r, l in enumerate(grp):
                mo, e, occ, lab, irr, col = snap[want[r]]
                l["mo"][k], l["e"][k], l["occ"][k], l["labels"][k], l["irreps"][k] = mo, e, occ, lab, irr
                track[c]["C"][k][:, l["_m"]] = col
            changed.add(k)
    return changed


def build_result(symbols, settings, spec, pts, lines, channels, pgroup, min_ov, notes, inserted):
    from . import symmetry
    H = HARTREE_TO_EV
    e_tot = np.array([p["e_tot"] for p in pts])
    e_min = float(e_tot.min())
    sum_occ = []
    for k in range(len(pts)):
        s = 0.0
        for c in channels:
            ch = pts[k]["ch"][c]
            s += float(np.sum(ch["occ"] * ch["e"]))
        sum_occ.append(s * H)
    points = []
    for k, p in enumerate(pts):
        points.append({"index": k, "x": p["x"], "inserted": p["inserted"],
                       "e_tot_ha": p["e_tot"], "e_tot_ev": p["e_tot"] * H, "e_rel_kjmol": (p["e_tot"] - e_min) * HA_KJMOL,
                       "converged": p["converged"], "point_group": p["pg"]["schoenflies"],
                       "point_group_html": p["pg"]["label_html"], "sum_occ_ev": sum_occ[k],
                       "coords": [[float(v) for v in row] for row in p["X"]]})
    # HOMO per point: the highest occupied line (over the channels)
    homo = []
    for k in range(len(pts)):
        best = None
        for ln in lines:
            if ln["occ"][k] > 1e-6 and (best is None or ln["e"][k] > best[1]):
                best = (ln["id"], ln["e"][k])
        homo.append(best[0] if best else None)
    out_lines = []
    for ln in lines:
        out_lines.append({
            "id": ln["id"], "channel": ln["channel"],
            "occupation": ln["occ"][0], "occ": ln["occ"],
            "occupied_start": ln["occ"][0] > 1e-6, "occupied_end": ln["occ"][-1] > 1e-6,
            "energies_ev": [e * H for e in ln["e"]], "energies_ha": list(ln["e"]),
            "mo_index": [i + 1 for i in ln["mo"]],
            "labels": ln["labels"],
            "irrep_path": ln["irrep_path"], "irrep_path_html": symmetry.irrep_html(ln["irrep_path"]) if ln["irrep_path"] else "",
            "path_consistent": ln["path_consistent"],
            "label_start": ln["labels"][0], "label_end": ln["labels"][-1],
            "label_start_html": sympath.label_html(ln["labels"][0]), "label_end_html": sympath.label_html(ln["labels"][-1]),
            "delta_ev": (ln["e"][-1] - ln["e"][0]) * H,
        })
    pg0, pg1 = pts[0]["pg"], pts[-1]["pg"]
    correlation = []
    for end, pg in (("start", pg0), ("end", pg1)):
        if pg["schoenflies"] == pgroup["schoenflies"]:
            continue
        rows = sympath.found_correlation(out_lines, end)
        for r in rows:
            r["path_text"] = sympath.decomposition_text(r["path"])
            r["path_html"] = sympath.decomposition_text(r["path"], html=True)
            r["irrep_html"] = symmetry.irrep_html(r["irrep"])
        cd = sympath.crystod_columns(pg.get("hm"), pgroup.get("hm"), rows) if pg.get("kind") == "table" else None
        correlation.append({"end": end, "group": pg["schoenflies"], "group_html": pg["label_html"],
                            "path_group": pgroup["schoenflies"], "path_group_html": pgroup["label_html"],
                            "rows": rows,
                            "crystod": None if cd is None else {"columns": cd["columns"], "matching": cd["matching"]}})
    if spec.get("mirrored"):
        notes.append(tr("2 つ目の構造は鏡像にすると作業中の構造によく重なるため，鏡像を使いました（軌道エネルギーは変わりません）．",
                        "The mirror image of the second structure fits the working structure better, so the mirror image "
                        "was used (the orbital energies do not change)."))
    if options.is_correlated(settings):
        notes.append(tr(f"{options.theory_label(settings)} を選んでいますが，この図は HF の軌道と HF の全エネルギーで描いています．",
                        f"{options.theory_label(settings)} is selected, but this diagram is drawn with the HF orbitals "
                        f"and the HF total energy."))
    solvent = settings.get("solvent")
    if solvent not in (None, "none"):
        notes.append(tr(f"溶媒（{solvent}，連続誘電体モデル）の中で計算しました．全エネルギーにも軌道エネルギーにも溶媒の効果が入っています．",
                        f"Calculated in a solvent ({solvent}, continuum dielectric model). Both the total energy and the "
                        f"orbital energies include the effect of the solvent."))
    if settings.get("dispersion") not in (None, "none"):
        notes.append(tr("分散力補正 D3(BJ) は全エネルギーにだけ加わります．軌道と軌道エネルギー（占有軌道エネルギーの和も）は補正なしと同じです．",
                        "The dispersion correction D3(BJ) is added only to the total energy. The orbitals and the orbital "
                        "energies (also the sum of the occupied orbital energies) are the same as without it."))
    unconv = [k for k, p in enumerate(pts) if not p["converged"]]
    if unconv:
        notes.append(tr(f"{len(unconv)} 個の点で SCF が収束しませんでした．その点の値は参考値です．",
                        f"The SCF did not converge at {len(unconv)} {plural(len(unconv), 'point', 'points')}. The values "
                        f"there are only a rough guide."))
    for p in pts:
        if p["note"] and p["note"] not in notes:
            notes.append(p["note"])
    xs = [p["x"] for p in pts]
    # ---- sets with one degenerate label whose members are not degenerate (symmetry-broken SCF)
    broken = sympath.broken_sets(out_lines, len(pts), BROKEN_EV * 1.0)
    for b in broken:
        b["x"] = xs[b["index"]]
        b["label_html"] = sympath.label_html(b["label"])
    if broken:
        where = sorted({b["index"] for b in broken})
        worst = max(broken, key=lambda b: b["spread_ev"])
        ends = [(tr("左端",
                    "the left end") if k == 0 else tr("右端", "the right end") if k == len(pts) - 1 else None) for k in where]
        place = tr("，", " and ").join(e for e in ends if e) if all(ends) else tr(
            f"{len(where)} 個の点", f"{len(where)} {plural(len(where), 'point', 'points')}")
        notes.append(
            tr(f"{place}で，同じラベル（{worst['label']} など）の軌道のエネルギーがそろっていません（最大 {worst['spread_ev']:.2f} eV の差）．"
               "縮退した軌道の組に電子が一部だけ入っているため，1 つの電子配置で表す SCF の解（HF・DFT）が，原子核の配置より低い対称性になっています（対称性の破れ）．"
               "このような点では，同じラベルの線を縮退した組として読まないでください．ラベルは原子核の配置の対称性を表しています．"
               "縮退した組をそろえて扱うには，いくつかの電子配置を混ぜる CASSCF（⑨）が向いています．図では ▲ の点です．",
               f"At {place}, orbitals with the same label (such as {worst['label']}) have different energies (by up to "
               f"{worst['spread_ev']:.2f} eV). A degenerate set of orbitals is only partly filled with electrons, so the SCF solution "
               "(HF or DFT), which is a single electron configuration, has a lower symmetry than the arrangement of the nuclei (broken "
               "symmetry). At such points, do not read lines with the same label as a degenerate set. The labels describe the symmetry "
               "of the arrangement of the nuclei. To treat the degenerate set evenly, CASSCF (⑨), which mixes several electron "
               "configurations, is suitable. These points are marked ▲ in the diagram."))
    walsh = {"x_min_e_tot": xs[int(np.argmin(e_tot))], "x_min_sum_occ": xs[int(np.argmin(sum_occ))],
             "x_max_e_tot": xs[int(np.argmax(e_tot))], "x_max_sum_occ": xs[int(np.argmax(sum_occ))]}
    path = {k: spec[k] for k in ("kind", "type", "atoms", "start", "end", "unit", "label") if k in spec}
    path["n_points"] = len(pts)
    path["n_requested"] = int(spec["n_points"])
    path["x"] = xs
    if spec["kind"] == "interpolate":
        path.update(method=spec["method"], center=spec.get("center"), rmsd=spec.get("rmsd"), mirrored=spec.get("mirrored"))
    else:
        path["current"] = spec.get("current")
        path["symmetric"] = bool(spec.get("symmetric"))
    res = {
        "settings": dict(settings), "method_label": options.method_label(settings),
        "theory_label": options.theory_label(settings),
        "symbols": list(symbols), "path": path, "points": points,
        "path_group": pgroup["schoenflies"], "path_group_html": pgroup["label_html"],
        "start_group": pg0["schoenflies"], "start_group_html": pg0["label_html"],
        "end_group": pg1["schoenflies"], "end_group_html": pg1["label_html"],
        "channels": channels, "lines": out_lines, "homo": homo, "sum_occ_ev": sum_occ,
        "min_overlap2": [round(v, 6) for v in min_ov], "inserted": inserted,
        "correlation": correlation, "walsh": walsh, "notes": notes, "broken": broken,
        "n_virtual": max(0, max(sum(1 for l in out_lines if l["channel"] == c and l["occupation"] <= 1e-6)
                                for c in channels)),
    }
    res["summary"] = summary_sentences(res)
    return res


def summary_sentences(res):
    """Short sentences (current language): which occupied/frontier lines go up or down towards the end."""
    out = []
    lines = [l for l in res["lines"]]
    occ = [l for l in lines if l["occupied_start"] or l["occupied_end"]]
    # valence: the occupied lines above the core (core: below -50 eV at both ends)
    val = [l for l in occ if max(l["energies_ev"][0], l["energies_ev"][-1]) > -50.0]
    up = [l for l in val if l["delta_ev"] > 0.3]
    down = [l for l in val if l["delta_ev"] < -0.3]

    def name(l):
        a = l["label_start"] or "?"
        b = l["label_end"] or "?"
        return f"{a}→{b}"
    end_txt = tr("右端（終わり）", "the right end (end of the path)")
    comma = tr("，", ", ")
    if down:
        out.append(tr(f"{end_txt}に向かってエネルギーが下がる占有軌道: {comma.join(name(l) for l in down)}．",
                      f"Occupied orbitals that go down in energy toward {end_txt}: {comma.join(name(l) for l in down)}."))
    if up:
        out.append(tr(f"{end_txt}に向かってエネルギーが上がる占有軌道: {comma.join(name(l) for l in up)}．",
                      f"Occupied orbitals that go up in energy toward {end_txt}: {comma.join(name(l) for l in up)}."))
    if not up and not down and val:
        out.append(tr("占有軌道のエネルギーは経路に沿ってほとんど変わりません（0.3 eV 未満）．",
                      "The energies of the occupied orbitals hardly change along the path (by less than 0.3 eV)."))
    for end, k, txt in (("start", 0, tr("左端", "the left end")), ("end", -1, tr("右端", "the right end"))):
        hid = res["homo"][k]
        hl = next((l for l in lines if l["id"] == hid), None)
        if not hl:
            continue
        key = "label_start" if end == "start" else "label_end"
        other = "label_end" if end == "start" else "label_start"
        lab = hl[key]
        # the whole set with that label (a degenerate level), not one arbitrary member
        kk = 0 if end == "start" else -1      # occupied members only (a broken set also holds the LUMO)
        members = [l for l in lines if l["channel"] == hl["channel"] and lab and l[key] == lab
                   and l["occ"][kk] > 1e-6] or [hl]
        e = hl["energies_ev"][k]
        src = comma.join(sorted({(l[other] or "?") for l in members}))
        side = tr("右端", "the right end") if end == "start" else tr("左端", "the left end")
        e_txt = f"{e:.2f}".replace("-", "−")
        out.append(tr(f"{txt}の HOMO は {lab or '（ラベルなし）'}（{e_txt} eV）で，{side}の {src} につながります．",
                      f"The HOMO at {txt} is {lab or '(no label)'} ({e_txt} eV); it is connected to {src} at {side}."))
    out.append(tr("同じ既約表現の線は交差しません（非交差則）．違う既約表現の線は交差してもかまいません．",
                  "Lines of the same irreducible representation do not cross (non-crossing rule). Lines of different "
                  "irreducible representations may cross."))
    return out
