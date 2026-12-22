"""Point groups and orbital irreps along a structural path (Walsh and correlation diagrams).

Every geometry of a path lives in ONE fixed frame (the path frame); the
orbitals that are tracked from point to point are expanded in AOs placed at
those coordinates. The labelling code of the app (``symmetry.analyze`` +
``symmetry.mo_labels``) works in the *working frame* of a geometry (centred,
rotated into CrystOD's standard orientation). This module maps one onto the
other without a second SCF:

1. ``symmetry.analyze(symbols, X, 0.01, symmetrize=False)`` gives the working
   coordinates ``Xw`` and the operations of the point group of the geometry
   *as it is* (tolerance 0.01 Å: the default 0.1 Å would snap water at
   170-178° to D∞h, scout report item 5, caveat 1).
2. ``Xw = (X - c) Qᵀ + c_w`` with an orthogonal ``Q`` (orthogonal Procrustes,
   exact because nothing was symmetrised).
3. The MO coefficients in the working frame are ``G(Q) C`` with ``G`` the AO
   representation of ``Q`` (CrystOD's ``_ao_representation`` through
   ``symmetry._ao_rep``; it depends only on the shell layout, not on the
   positions), and ``symmetry.mo_labels`` labels them.

Where Procrustes is not unique (planar or linear geometries) the freedom is a
symmetry operation of the geometry, which maps every set of degenerate orbitals
onto itself, so the labels do not depend on it.

Private helper of ``symmetry`` used here: ``_ao_rep`` (no public equivalent
takes an arbitrary rotation).
"""

from __future__ import annotations

import re

import numpy as np

from ..i18n import tr
from . import symmetry

PATH_TOLERANCE = 0.01   # Å, point-group detection along a path (never symmetrised)


def frame_map(coords, working):
    """Orthogonal ``Q`` (3×3, det ±1) and the residual (Å) with ``working ≈ (coords - c) Qᵀ + c_w``."""
    A = np.asarray(coords, float)
    B = np.asarray(working, float)
    A = A - A.mean(axis=0)
    B = B - B.mean(axis=0)
    U, _, Vt = np.linalg.svd(A.T @ B)
    R = U @ Vt                       # A @ R ≈ B
    resid = float(np.max(np.linalg.norm(A @ R - B, axis=1))) if len(A) else 0.0
    return R.T, resid


def strip_number(label: str) -> str:
    """'1b1' -> 'b1', '3σg' -> 'σg', '' -> ''."""
    return re.sub(r"^\d+", "", label or "")


def label_html(label: str) -> str:
    """'1b1' -> '1b<sub>1</sub>', "1a2\"" -> '1a<sub>2</sub>″'."""
    if not label:
        return ""
    m = re.match(r"^(\d*)(.*)$", label)
    return m.group(1) + symmetry.irrep_html(m.group(2))


def irrep_dim(irrep: str) -> int:
    """Dimension of an (unnumbered, lower-case) irrep from its name: a, b, σ: 1; e, π, δ, φ: 2;
    t: 3; g: 4; h: 5 (Mulliken / linear-molecule conventions; CrystOD's real tables
    write a complex-conjugate pair as one 'e' of dimension 2, as the app does)."""
    if not irrep:
        return 1
    return {"e": 2, "π": 2, "δ": 2, "φ": 2, "t": 3, "g": 4, "h": 5}.get(irrep[0], 1)


def group_rank(pg: dict) -> float:
    """Order of a point group for comparisons (linear groups and atoms: infinite)."""
    if pg.get("kind") in ("linear", "atom"):
        return float("inf")
    o = pg.get("order")
    return float(o) if o else 1.0


def label_point(symbols, coords, mol_builder, channels, tolerance=PATH_TOLERANCE):
    """Point group and orbital labels of one geometry of a path.

    ``mol_builder(coords)`` returns a PySCF Mole for the given coordinates
    (same basis / charge / spin as the SCF). ``channels`` = ``[(name, C,
    e)]`` with the MO coefficients of the path frame. Returns ``{point_group:
    {schoenflies, label_html, kind, order, hm}, labels: {name: [...]},
    irreps: {name: [...]}, note}``.
    """
    symbols = list(symbols)
    X = np.asarray(coords, float)
    Xw, pg, sym = symmetry.analyze(symbols, X, tolerance, False)
    out_pg = {"schoenflies": pg["schoenflies"], "label_html": pg["label_html"], "kind": pg["kind"],
              "order": pg.get("order"), "hm": sym.get("hm")}
    n = len(symbols)
    Q, resid = frame_map(X, Xw)
    notes = []
    labels, irreps = {}, {}
    if resid > 1e-6:
        notes.append(tr("向きの対応がとれなかったため，この点の軌道にラベルをつけていません．",
                        "The orientations could not be matched, so the orbitals of this point have no labels."))
        for name, C, e in channels:
            labels[name] = [""] * C.shape[1]
            irreps[name] = [""] * C.shape[1]
        return {"point_group": out_pg, "labels": labels, "irreps": irreps, "note": " ".join(notes), "sym": sym}
    mol_w = mol_builder(Xw)
    G = symmetry._ao_rep(mol_w, Q, list(range(n)))
    for name, C, e in channels:
        Cw = G @ np.asarray(C, float)
        irr, lab, note = symmetry.mo_labels(mol_w, sym, Cw, np.asarray(e, float))
        labels[name], irreps[name] = list(lab), list(irr)
        if note and note not in notes:
            notes.append(note)
    return {"point_group": out_pg, "labels": labels, "irreps": irreps, "note": " ".join(notes), "sym": sym}


def path_group(point_groups):
    """The point group common to a path, from the groups of its interior points.

    Returns ``(pg, uniform)``: the lowest group found among the interior
    points (the first one of that rank) and whether all interior points had
    the same group. With no interior point the lower of the two ends is used.
    """
    inner = point_groups[1:-1] or list(point_groups)
    names = {p["schoenflies"] for p in inner}
    low = min(inner, key=group_rank)
    return low, len(names) == 1


# ------------------------------------------------------------ one naming of the axes along a path

_B_IRREP = re.compile(r"^b([123])(.*)$")
_DIGIT_PERMS = [dict(zip("123", p)) for p in ("123", "213", "132", "321", "231", "312")]   # identity first


def rename_b(irrep: str, perm: dict) -> str:
    """'b2g' with {'1':'2','2':'1','3':'3'} -> 'b1g'. Only b1/b2/b3 change: the names that
    depend on which two-fold axis of a D2-type group (C2v, D2, D2h) is called x, y or z."""
    m = _B_IRREP.match(irrep or "")
    return f"b{perm[m.group(1)]}{m.group(2)}" if m else (irrep or "")


def rename_b_label(label: str, perm: dict) -> str:
    m = re.match(r"^(\d*)(.*)$", label or "")
    return m.group(1) + rename_b(m.group(2), perm) if label else ""


def harmonize_axis_names(lines, point_groups, path_group):
    """Use one naming of the axes of the path group along the whole path.

    Every point is labelled in its own standard frame, so where the path group has
    equivalent two-fold axes (D2, D2h; C2v when the frame flips) the names b1/b2/b3 of one
    point can be a permutation of those of the next although nothing changed. The lines are
    connected without labels (orbital overlaps), so the permutation of each point is read
    off the lines: the reference is the first point that has the path group; at every
    other point with the path group, the permutation of the digits of b1/b2/b3 that makes
    the most lines carry the reference names is applied to the labels of that point
    (identity when it is as good). Changes ``lines[*]["labels"/"irreps"]`` in place;
    returns the indices of the points renamed.
    """
    idx = [k for k, g in enumerate(point_groups) if g == path_group]
    if len(idx) < 2:
        return []
    ref = idx[0]
    changed = []
    for k in idx[1:]:
        pairs = [(ln["irreps"][k], ln["irreps"][ref]) for ln in lines if ln["irreps"][k] and ln["irreps"][ref]]
        if not any(_B_IRREP.match(a) for a, _ in pairs):
            continue
        score = [sum(rename_b(a, p) == b for a, b in pairs) for p in _DIGIT_PERMS]
        best = max(range(len(_DIGIT_PERMS)), key=lambda i: (score[i], i == 0))
        if best == 0 or score[best] <= score[0]:
            continue
        p = _DIGIT_PERMS[best]
        for ln in lines:
            ln["irreps"][k] = rename_b(ln["irreps"][k], p)
            ln["labels"][k] = rename_b_label(ln["labels"][k], p)
        changed.append(k)
    return changed


def broken_sets(lines, n_points, tol_ev):
    """Sets of lines with the same degenerate label (e, t, π, …) at one point whose
    energies differ by more than ``tol_ev`` or whose occupations differ: the SCF solution
    is less symmetric than the nuclei there. Returns ``[{index, channel, label, ids,
    spread_ev, occ}]``."""
    out = []
    for k in range(n_points):
        sets = {}
        for ln in lines:
            lab = ln["labels"][k]
            if lab and irrep_dim(strip_number(lab)) > 1:
                sets.setdefault((ln["channel"], lab), []).append(ln)
        for (ch, lab), grp in sets.items():
            if len(grp) < 2:
                continue
            es = [g["energies_ev"][k] for g in grp]
            occ = [g["occ"][k] for g in grp]
            spread = max(es) - min(es)
            if spread > tol_ev or max(occ) - min(occ) > 1e-3:
                out.append({"index": k, "channel": ch, "label": lab, "ids": [g["id"] for g in grp],
                            "spread_ev": spread, "occ": occ})
    return out


# ------------------------------------------------------------ correlation of irreps

def found_correlation(lines, end):
    """Correlation of the irreps of one end group with the path group, from the lines.

    ``lines``: dicts with ``label_start`` / ``label_end`` (numbered, end
    group) and ``irrep_path``. ``end`` = 'start' or 'end'. Returns
    ``[{irrep, sets: [numbered labels], path: {irrep: multiplicity per set},
    consistent}]`` ordered as the irreps first appear (low energy first).
    """
    key = "label_start" if end == "start" else "label_end"
    by_set = {}
    order = []
    for ln in lines:
        lab = ln.get(key) or ""
        if not lab or not ln.get("irrep_path"):
            continue
        if lab not in by_set:
            by_set[lab] = []
            order.append(lab)
        by_set[lab].append(ln["irrep_path"])
    rows = {}
    row_order = []
    for lab in order:
        irr = strip_number(lab)
        counts = {}
        for p in by_set[lab]:
            counts[p] = counts.get(p, 0) + 1
        # lines are orbitals: a degenerate path irrep (e, t, π) counts once per `dim` lines
        counts = {p: max(1, int(round(m / irrep_dim(p)))) for p, m in counts.items()}
        if irr not in rows:
            rows[irr] = {"irrep": irr, "sets": [], "path": None, "consistent": True, "_all": []}
            row_order.append(irr)
        r = rows[irr]
        r["sets"].append(lab)
        r["_all"].append(counts)
    out = []
    for irr in row_order:
        r = rows[irr]
        # a set is complete when its members add up to the dimension of the end irrep;
        # take the most common decomposition among complete sets
        cands = {}
        for c in r["_all"]:
            k = tuple(sorted(c.items()))
            cands[k] = cands.get(k, 0) + 1
        best = max(cands, key=lambda k: (sum(m for _, m in k), cands[k]))
        r["path"] = dict(best)
        r["consistent"] = len(cands) == 1
        r.pop("_all")
        out.append(r)
    return out


def decomposition_text(path_counts, html=False):
    """{'b2': 1, 'e': 1} -> 'b2 + e' (or with HTML irreps)."""
    parts = []
    for irr, m in path_counts.items():
        name = symmetry.irrep_html(irr) if html else irr
        parts.append(f"{m}{name}" if m > 1 else name)
    return " + ".join(parts)


def crystod_columns(hm_high, hm_low, found_rows):
    """Compare correlations found along the path with ``crystod.group.correlation_table``.

    Returns ``{"columns": [header...], "matching": [column indices consistent with every
    row found]}`` or None when CrystOD has no table for the pair.
    """
    if not hm_high or not hm_low or hm_high == hm_low:
        return None
    try:
        from crystod import group
        T = group.correlation_table(hm_high, hm_low)
    except BaseException as exc:  # SystemExit / ValueError for unknown pairs
        if isinstance(exc, KeyboardInterrupt):
            raise
        return None
    headers = [h for h, _ in T.orientations]
    table = {k.lower(): v for k, v in T.rows.items()}
    matching = []
    for col in range(len(headers)):
        ok = True
        for r in found_rows:
            row = table.get(r["irrep"])
            if row is None:
                ok = False
                break
            want = {symmetry.lower_irrep(n): m for n, m in row[col]}
            if want != r["path"]:
                ok = False
                break
        if ok:
            matching.append(col)
    tables = []
    for col in range(len(headers)):
        tables.append({k: {symmetry.lower_irrep(n): m for n, m in v[col]} for k, v in table.items()})
    return {"columns": headers, "matching": matching, "tables": tables}
