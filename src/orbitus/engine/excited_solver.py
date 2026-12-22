"""Eigen-solver for the excited states of engine/excited.py that returns the N *lowest* states.

PySCF's Davidson solver started from the N lowest orbital-energy differences misses states of a
symmetry species that has no start vector (A and B commute with the point group, so the trial space
never acquires that species).  Two routes:

- ``full``: the single-excitation space is small (``nov <= FULL_MAX_TDA`` for TDA / CIS,
  ``FULL_MAX_RPA`` for TDHF / TDDFT): the A (and B) matrices are built column by column with the
  response operator of PySCF (``td.gen_vind``; solvent response included) and diagonalised exactly.
  Complete by construction.
- ``davidson``: larger spaces.  Start vectors are the Ritz vectors of a *coverage subspace*: the
  lowest single excitation of every (occupied irrep, virtual irrep, spin) class below a window, plus
  the lowest orbital-energy differences.  Every symmetry species of low excitations is therefore
  represented.  N + pad roots are converged and the lowest N kept; a second solve with more roots
  (started from the converged vectors) checks that the lowest N do not change.

``solve`` fills ``td.e``, ``td.xy`` and ``td.converged`` with PySCF's own conventions, so that
``td.oscillator_strength()`` and ``td.transition_dipole()`` work unchanged.
"""

from __future__ import annotations

import numpy as np

FULL_MAX_TDA = 1500        # nov up to which A is diagonalised exactly (HF kernels)
FULL_MAX_RPA = 1000        # nov up to which TDHF is solved exactly ((A−B)^½ (A+B) (A−B)^½)
DFT_FULL_FACTOR = 0.25     # an XC-kernel product costs more: DFT limits are 375 / 250


def full_max(tda, theory):
    m = FULL_MAX_TDA if tda else FULL_MAX_RPA
    return int(m * DFT_FULL_FACTOR) if theory == "dft" else m
CHECK_TOL_EV = 1e-4        # the confirmation solve must reproduce the kept energies to this
WINDOW_HA = 0.15           # coverage window above the highest orbital-energy difference needed
BATCH = 128
HARTREE_TO_EV = 27.211386245988


def n_extra(nstates):
    return max(4, nstates // 2)


def _apply(vind, X):
    out = []
    for k in range(0, len(X), BATCH):
        out.append(np.asarray(vind(X[k:k + BATCH])))
    return np.vstack(out)


def _layout(td, unrestricted):
    """nocc / nvir per spin block and the occupation of the blocks in the flattened x."""
    occ = np.asarray(td._scf.mo_occ)
    if unrestricted:
        no = [int(np.count_nonzero(occ[0] > 0)), int(np.count_nonzero(occ[1] > 0))]
        nv = [occ.shape[1] - no[0], occ.shape[1] - no[1]]
    else:
        no = [int(np.count_nonzero(occ > 0))]
        nv = [len(occ) - no[0]]
    return no, nv


def _orbital_diffs(td, unrestricted):
    e = td._scf.mo_energy
    no, nv = _layout(td, unrestricted)
    es = e if unrestricted else [e]
    out = []
    for b in range(len(no)):
        eb = np.asarray(es[b])
        out.append((eb[no[b]:][None, :] - eb[:no[b]][:, None]).ravel())
    return np.concatenate(out)


def _classes(orb_irreps, td, unrestricted):
    """Class label of every flattened single excitation: (spin block, occupied irrep, virtual irrep)."""
    no, nv = _layout(td, unrestricted)
    labels = []
    for b in range(len(no)):
        irr = list(orb_irreps[b]) if orb_irreps and b < len(orb_irreps) else []
        occ_l = [irr[i] if i < len(irr) else "" for i in range(no[b])]
        vir_l = [irr[no[b] + a] if no[b] + a < len(irr) else "" for a in range(nv[b])]
        for i in range(no[b]):
            for a in range(nv[b]):
                labels.append((b, occ_l[i], vir_l[a]))
    return labels


def _set_result(td, unrestricted, tda, e, z_list, converged):
    """td.e / td.xy / td.converged in PySCF's conventions from eigenvalues e and vectors z."""
    no, nv = _layout(td, unrestricted)
    xy = []
    for z in z_list:
        z = np.asarray(z, float)
        if tda:
            x = z / np.linalg.norm(z)
            if unrestricted:
                n0 = no[0] * nv[0]
                xy.append(((x[:n0].reshape(no[0], nv[0]), x[n0:].reshape(no[1], nv[1])), (0, 0)))
            else:
                xy.append((x.reshape(no[0], nv[0]) * np.sqrt(.5), 0))
        else:
            x, y = z.reshape(2, -1)
            norm = abs(np.dot(x, x) - np.dot(y, y))
            if unrestricted:
                s = norm ** -.5
                n0 = no[0] * nv[0]
                xy.append(((x[:n0].reshape(no[0], nv[0]) * s, x[n0:].reshape(no[1], nv[1]) * s),
                           (y[:n0].reshape(no[0], nv[0]) * s, y[n0:].reshape(no[1], nv[1]) * s)))
            else:
                s = abs(.5 / norm) ** .5
                xy.append((x.reshape(no[0], nv[0]) * s, y.reshape(no[0], nv[0]) * s))
    td.e = np.asarray(e, float)
    td.xy = xy
    td.converged = np.asarray(converged, bool)


def _full(td, tda, nroots):
    vind, hdiag = td.gen_vind(td._scf)
    nov = len(hdiag) if tda else len(hdiag) // 2
    thr = getattr(td, "positive_eig_threshold", 1e-3)
    if tda:
        A = _apply(vind, np.eye(nov))
        A = 0.5 * (A + A.T)
        w, v = np.linalg.eigh(A)
        idx = np.where(w > thr)[0][:nroots]
        return w[idx], [v[:, k] for k in idx], None
    I = np.zeros((nov, 2 * nov))
    I[:, :nov] = np.eye(nov)
    M = _apply(vind, I)                 # rows: [A x, −B x] for x = unit vectors
    A = M[:, :nov].T
    B = -M[:, nov:].T
    A = 0.5 * (A + A.T)
    B = 0.5 * (B + B.T)
    d, U = np.linalg.eigh(A - B)
    if d.min() <= 1e-8:
        return None, None, "A − B is not positive definite"
    S = (U * np.sqrt(d)) @ U.T
    Sinv = (U / np.sqrt(d)) @ U.T
    w2, T = np.linalg.eigh(S @ (A + B) @ S)
    ok = np.where(w2 > thr ** 2)[0][:nroots]
    w = np.sqrt(w2[ok])
    zs = []
    for k, om in zip(ok, w):
        xpy = S @ T[:, k] / np.sqrt(om)
        xmy = Sinv @ T[:, k] * np.sqrt(om)
        zs.append(np.concatenate([(xpy + xmy) / 2, (xpy - xmy) / 2]))
    return w, zs, None


def _coverage_start(td, tda, unrestricted, orb_irreps, nroots):
    """nroots start vectors: Ritz vectors of A in the coverage subspace (see module doc)."""
    vind, hdiag = td.gen_vind(td._scf)
    nov = len(hdiag) if tda else len(hdiag) // 2
    d = _orbital_diffs(td, unrestricted)
    order = np.argsort(d, kind="stable")
    cut = d[order[min(len(order) - 1, 2 * nroots)]] + WINDOW_HA
    pick = list(order[:min(nov, 2 * nroots)])
    seen = set()
    for k in order:
        if d[k] > cut:
            break
        c = _classes_cache[k]
        if c not in seen:
            seen.add(c)
            if k not in pick:
                pick.append(k)
    pick = np.array(sorted(set(int(k) for k in pick)))
    E = np.zeros((len(pick), nov))
    E[np.arange(len(pick)), pick] = 1.0
    if tda:
        AE = _apply(vind, E)
    else:
        AE = _apply(vind, np.hstack([E, np.zeros_like(E)]))[:, :nov]
    H = AE[:, pick]
    H = 0.5 * (H + H.T)
    w, v = np.linalg.eigh(H)
    vecs = np.zeros((len(pick), nov))
    vecs[:, pick] = v.T
    if not tda:
        vecs = np.hstack([vecs, np.zeros_like(vecs)])
    return vecs, len(seen), len(pick)


_classes_cache: list = []


def _flat(td, tda, unrestricted):
    """Flattened (unnormalised) vectors of td.xy for a restart."""
    out = []
    for x, y in td.xy:
        if unrestricted:
            xs = np.concatenate([np.ravel(x[0]), np.ravel(x[1])])
            ys = None if tda else np.concatenate([np.ravel(y[0]), np.ravel(y[1])])
        else:
            xs = np.ravel(x)
            ys = None if tda else np.ravel(y)
        out.append(xs if tda else np.concatenate([xs, ys]))
    return np.array(out)


def solve(td, nstates, tda, unrestricted, orb_irreps=None, extra=0, emit=None, theory="hf"):
    """Lowest ``nstates`` (+ ``extra`` roots for completing degenerate sets).  Returns info dict:
    {solver, nov, n_roots, complete, checked, changed_on_check, converged, n_classes, start_space}."""
    global _classes_cache
    vind, hdiag = td.gen_vind(td._scf)
    nov = len(hdiag) if tda else len(hdiag) // 2
    want = min(nov, nstates + extra)
    info = {"nov": int(nov), "complete": None, "checked": False, "changed_on_check": False}
    if nov <= full_max(tda, theory):
        nroots = min(nov, want + n_extra(nstates))
        w, zs, why = _full(td, tda, nroots)
        if w is not None:
            _set_result(td, unrestricted, tda, w, zs, [True] * len(w))
            info.update(solver="full", n_roots=int(len(w)), complete=True, converged=True)
            return info
        info["full_failed"] = why
    _classes_cache = _classes(orb_irreps, td, unrestricted)
    nroots = min(nov, want + n_extra(nstates))
    x0, ncls, nstart = _coverage_start(td, tda, unrestricted, orb_irreps, nroots)
    info.update(solver="davidson", n_classes=int(ncls), start_space=int(nstart))
    td.kernel(x0=x0[:nroots], nstates=nroots)
    e1 = np.asarray(td.e, float).copy()
    conv1 = np.atleast_1d(np.asarray(td.converged, bool)).copy()
    keep = min(want, len(e1))
    if nroots >= nov:
        info.update(n_roots=int(len(e1)), complete=bool(np.all(conv1)), converged=bool(np.all(conv1)))
        return info
    # confirmation: more roots, started from the converged vectors and the next Ritz vectors
    nroots2 = min(nov, nroots + n_extra(nstates))
    prev = _flat(td, tda, unrestricted)
    x0b = np.vstack([prev, x0[nroots:nroots2]]) if len(x0) > nroots else prev
    if len(x0b) < nroots2:
        x0b = np.vstack([x0b, x0[:nroots2 - len(x0b)]])
    xy1, e_1, c_1 = td.xy, td.e, td.converged
    td.kernel(x0=x0b[:nroots2], nstates=nroots2)
    e2 = np.asarray(td.e, float)
    conv2 = np.atleast_1d(np.asarray(td.converged, bool))
    info["checked"] = True
    same = len(e2) >= keep and np.all(np.abs(e2[:keep] - e1[:keep]) * HARTREE_TO_EV < CHECK_TOL_EV)
    if same:
        td.xy, td.e, td.converged = xy1, e_1, c_1       # the first solve (same states, fewer roots)
        info.update(n_roots=int(len(e1)), complete=bool(np.all(conv1[:keep])), converged=bool(np.all(conv1)))
    else:
        info.update(n_roots=int(len(e2)), complete=False, changed_on_check=True,
                    converged=bool(np.all(conv2)))
    return info
