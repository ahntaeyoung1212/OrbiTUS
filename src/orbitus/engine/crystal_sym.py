"""Irreducible representations of the little group of k for PySCF Bloch states
(OrbiTUS 0.3, stage SF).

Construction verified by the scout (``scout/pbc_probes/crystal.py``:
``ao_representation``, ``label_levels``), the same as CrystOD 0.5.0's
``PySCFCrystalOrbitalDiagram.little_group_data``, rebuilt from the public
``SymmetryAdaptedOrbitalBasis`` plus two private CrystOD helpers:

* ``crystod.runtime_compat.get_spacegroup_irreps_from_primitive_symmetry`` and
  ``get_character`` (private module; CrystOD is pinned to 0.5.x),
* ``crystod.crystal_orbital_pyscf.wigner_pyscf`` (module-level helper).

D_g = P_k(g)[a′, a] ⊗ W^l(R), block-diagonal ``kron(eye(nctr), W^l)`` for the
contracted shells PySCF packs into one ``bas`` entry, conjugated with the site
phases e^{2πi k·τ_a} (periodic → atomic gauge). The Fock matrix is group-averaged
(F̄ = (1/|G|) Σ D†FD, CrystOD's ``_symmetrize_fock``) before the levels are
grouped and their characters χ(g) = Tr(C† S D_g C) reduced. A failure here must
never fail the band job: the caller catches every exception.
"""

from __future__ import annotations

import re

import numpy as np

HARTREE_TO_EV = 27.211386245988
SEED_TOL_EV = 2e-3
MAX_WINDOW_EV = 0.3

_GREEK = {"GAMMA": "Γ", "GM": "Γ", "DELTA": "Δ", "DT": "Δ", "LAMBDA": "Λ", "LD": "Λ", "SIGMA": "Σ", "SM": "Σ"}


def kpoint_html(label: str) -> str:
    """seekpath label -> HTML: GAMMA -> Γ, X_1 -> X<sub>1</sub>, SIGMA_0 -> Σ<sub>0</sub>."""
    base, _, sub = str(label).partition("_")
    base = _GREEK.get(base, base)
    return base + (f"<sub>{sub}</sub>" if sub else "")


def kpoint_text(label: str) -> str:
    base, _, sub = str(label).partition("_")
    return _GREEK.get(base, base) + sub


def irrep_html(name: str) -> str:
    """CrystOD / ISO-IR irrep name -> HTML: GM5+ -> Γ<sub>5</sub><sup>+</sup>, L2- -> L<sub>2</sub><sup>−</sup>."""
    m = re.fullmatch(r"([A-Z]+?)(\d+)([+-]?)", str(name))
    if not m:
        return str(name)
    base = _GREEK.get(m.group(1), m.group(1))
    sign = {"+": "+", "-": "−"}.get(m.group(3), "")
    return f"{base}<sub>{m.group(2)}</sub>" + (f"<sup>{sign}</sup>" if sign else "")


def irrep_text(name: str) -> str:
    """Plain text: GM5+ -> Γ5+."""
    m = re.fullmatch(r"([A-Z]+?)(\d+)([+-]?)", str(name))
    if not m:
        return str(name)
    return _GREEK.get(m.group(1), m.group(1)) + m.group(2) + m.group(3)


def basis_for(prim, source=None):
    """CrystOD's symmetry basis that produced the stored primitive cell.

    spglib's standardisation is not idempotent (a standardised primitive cell may come
    back with another origin, or inverted for F-43m), so the basis is rebuilt from the
    cell the student loaded (``source``), which gives the stored cell again exactly."""
    from . import crystal_struct as cs
    src = source or prim
    B = cs.symmetry_basis(src["lattice"], src["frac"], src["symbols"])
    pc = B.primitive_cell
    if not np.allclose(np.array(pc.cell, float), np.asarray(prim["lattice"], float), atol=1e-5):
        raise ValueError("CrystOD's primitive cell differs from the calculation cell")
    f1 = np.array(pc.scaled_positions, float) % 1.0
    f0 = np.asarray(prim["frac"], float) % 1.0
    d = f1 - f0
    d -= np.round(d)
    if np.abs(d).max() > 1e-4 or list(pc.symbols) != list(prim["symbols"]):
        raise ValueError("CrystOD's primitive cell has another atom order or origin")
    return B


def iso_point_name(B, kfrac):
    """Name of the k point in the irrep labels CrystOD gives (ISO-IR / Bilbao standard setting):
    'GAMMA' for GM, else the capital letters before the irrep number ('Z' of Z1+)."""
    from crystod.runtime_compat import get_spacegroup_irreps_from_primitive_symmetry
    k = np.asarray(kfrac, float)
    irreps, mapping = get_spacegroup_irreps_from_primitive_symmetry(
        rotations=B.rotations, translations=B.translations, kpoint=k)
    labels = B.get_irrep_labels(k, irreps, mapping)
    pre = {re.match(r"[A-Z]+", str(lb)).group(0) for lb in labels if re.match(r"[A-Z]+", str(lb))}
    if len(pre) != 1:
        return None
    p = pre.pop()
    return "GAMMA" if p == "GM" else p


def path_with_iso_names(prim, source, periodic, n_total=90):
    """seekpath's band path with the point names made to agree with the irrep names.

    seekpath names the points in its own reduced cell (HPKOT), the irreps are named in the
    standard setting of the space group; for triclinic (and some monoclinic / orthorhombic)
    cells these differ by a permutation of the axes, so seekpath's Y can be the irreps' Z.
    When the irreps at a special point carry the name of *another* special point of the path,
    the points are renamed to the irreps' names (a permutation).  Points whose irrep name is a
    line name (e.g. SM for K/U of fcc) keep seekpath's name.  Returns (path, renamed {old: new}).
    """
    from . import crystal_struct as cs
    path = cs.seekpath_path(prim["lattice"], prim["frac"], prim["symbols"], periodic, n_total=n_total)
    try:
        B = basis_for(prim, source)
        iso = {lab: iso_point_name(B, k) for lab, k in path["special"].items()}
    except Exception:  # noqa: BLE001
        return path, {}
    names = set(path["special"])
    ren = {lab: n for lab, n in iso.items() if n and n != lab and n in names}
    if not ren:
        return path, {}
    full = {lab: ren.get(lab, lab) for lab in names}
    if len(set(full.values())) != len(full):       # not a permutation: drop the names in doubt
        return path, {}
    path["special"] = {full[k]: v for k, v in path["special"].items()}
    for t in path["ticks"]:
        t["label"] = "|".join(full.get(x, x) for x in t["label"].split("|"))
    path["segments"] = [[full.get(a, a), full.get(b, b)] for a, b in path["segments"]]
    return path, ren


def _shell_table(cell):
    ao_loc = cell.ao_loc_nr()
    table = [[] for _ in range(cell.natm)]
    for ib in range(cell.nbas):
        table[cell.bas_atom(ib)].append((cell.bas_angular(ib), ao_loc[ib], ao_loc[ib + 1], cell.bas_nctr(ib)))
    return table


def ao_representation(cell, B, kfrac):
    """(irreps, labels, [D_g]) of the little group of k in PySCF's AO basis."""
    from crystod.crystal_orbital_pyscf import wigner_pyscf
    from crystod.runtime_compat import get_spacegroup_irreps_from_primitive_symmetry
    k = np.asarray(kfrac, float)
    irreps, mapping = get_spacegroup_irreps_from_primitive_symmetry(
        rotations=B.rotations, translations=B.translations, kpoint=k)
    labels = B.get_irrep_labels(k, irreps, mapping)
    perms = B.get_permutation_reps_at_k(little_rotations=B.rotations[mapping],
                                        little_translations=B.translations[mapping], kpoint=k)
    pos = np.array(B.primitive_cell.scaled_positions)
    shells = _shell_table(cell)
    nao = cell.nao_nr()
    site_phase = np.ones(nao, complex)
    for a, sh in enumerate(shells):
        for _, p0, p1, _n in sh:
            site_phase[p0:p1] = np.exp(2j * np.pi * k @ pos[a])
    reps = []
    W = {}
    for op_i, op in enumerate(mapping):
        R = np.real(B.rotations_cartesian[op])
        P = perms[op_i]
        D = np.zeros((nao, nao), complex)
        Wop = {}
        for a in range(cell.natm):
            b = int(np.argmax(np.abs(P[:, a])))
            ph = P[b, a]
            for (l, p0, p1, nc), (l2, q0, q1, nc2) in zip(shells[a], shells[b]):
                if l != l2 or nc != nc2:
                    raise ValueError("shells of symmetry-equivalent atoms differ")
                if l not in Wop:
                    Wop[l] = wigner_pyscf(l, R)
                D[q0:q1, p0:p1] = ph * np.kron(np.eye(nc), Wop[l])
        reps.append(site_phase[:, None] * D / site_phase[None, :])
    del W
    return irreps, labels, reps


def symmetrized(F, S, reps):
    """F̄ = (1/|G|) Σ D†FD, its eigenpairs in the canonical orthogonal basis, max |F̄ − F|."""
    Fa = sum(D.conj().T @ F @ D for D in reps) / len(reps)
    Fa = 0.5 * (Fa + Fa.conj().T)
    dev = float(np.max(np.abs(Fa - F)))
    sv, U = np.linalg.eigh(S)
    keep = sv > 1e-9 * float(sv.max())
    X = U[:, keep] / np.sqrt(sv[keep])
    red = X.conj().T @ Fa @ X
    red = 0.5 * (red + red.conj().T)
    e, R = np.linalg.eigh(red)
    return e, X @ R, Fa, dev


def group_levels(e_ev, C, S, irreps, names, reps, seed_tol=SEED_TOL_EV, max_win=MAX_WINDOW_EV):
    """Degenerate sets and their irrep multiplicities (scout's ``label_levels``).
    Returns [(i0, i1, mult array, ok)]."""
    from crystod.runtime_compat import get_character
    chars = [np.array(get_character(ir), complex) for ir in irreps]
    h = len(reps)
    SD = [S @ D for D in reps]

    def mult(i0, i1):
        X = C[:, i0:i1]
        chi = np.array([np.trace(X.conj().T @ M @ X) for M in SD])
        return np.array([np.real(np.sum(chi * np.conj(c))) / h for c in chars])

    out, i, n = [], 0, len(e_ev)
    while i < n:
        j = i + 1
        while j < n and e_ev[j] - e_ev[i] < seed_tol:
            j += 1
        m = mult(i, j)
        while (not np.allclose(m, np.round(m), atol=0.05) or m.max() < 0.5) and j < n and e_ev[j] - e_ev[i] < max_win:
            j += 1
            m = mult(i, j)
        ok = bool(np.allclose(m, np.round(m), atol=0.05) and m.max() >= 0.5)
        out.append((i, j, m, ok))
        i = j
    return out


def label_point(cell, B, kfrac, F, S):
    """Levels at one special point with irreps (energies in eV on the raw scale).

    Returns {"json": {levels, checks, order}, "e_ha": symmetrised energies, "C": coefficients}."""
    irreps, labels, reps = ao_representation(cell, B, kfrac)
    names = [str(lb).split("(")[0] for lb in labels]
    dims = [int(np.asarray(ir).shape[1]) for ir in irreps]
    dsd = max(float(np.abs(D.conj().T @ S @ D - S).max()) for D in reps)
    dfd = max(float(np.abs(D.conj().T @ F @ D - F).max()) for D in reps)
    e_raw = None
    try:
        from scipy.linalg import eigh
        e_raw = eigh(F, S, eigvals_only=True)
    except Exception:
        pass
    e, C, Fa, dev = symmetrized(F, S, reps)
    # time-reversal-invariant k: F̄ and S are real in the atomic gauge -> real eigenvectors
    k2 = 2.0 * np.asarray(kfrac, float)
    if np.allclose(k2, np.round(k2), atol=1e-8) and np.abs(Fa.imag).max() < 1e-7 and np.abs(S.imag).max() < 1e-7:
        from scipy.linalg import eigh
        try:
            e2, C2 = eigh(Fa.real, S.real)
        except Exception:  # noqa: BLE001  (singular overlap)
            e2, C2 = np.zeros(0), None
        if len(e2) == len(e) and np.allclose(e2, e, atol=1e-6):
            e, C = e2, C2.astype(complex)
    dfd_sym = max(float(np.abs(D.conj().T @ Fa @ D - Fa).max()) for D in reps)
    e_ev = e * HARTREE_TO_EV
    groups = group_levels(e_ev, C, S, irreps, names, reps)
    levels = []
    all_int = True
    dims_ok = True
    for i0, i1, m, ok in groups:
        mm = np.round(m).astype(int)
        irr = {names[t]: int(v) for t, v in enumerate(mm) if v > 0} if ok else {}
        if not ok:
            all_int = False
        elif sum(dims[t] * int(v) for t, v in enumerate(mm)) != i1 - i0:
            dims_ok = False
        parts = []
        for nm, v in irr.items():
            parts.append((f"{v}" if v > 1 else "") + nm)
        lab = "+".join(parts) if irr else "?"
        html = "+".join((f"{v}" if v > 1 else "") + irrep_html(nm) for nm, v in irr.items()) if irr else "?"
        levels.append({"energy_ev": float(np.mean(e_ev[i0:i1])), "degeneracy": int(i1 - i0), "bands": [int(i0), int(i1)],
                       "irreps": irr, "label": lab, "label_text": "+".join((f"{v}" if v > 1 else "") + irrep_text(nm)
                                                                           for nm, v in irr.items()) if irr else "?",
                       "label_html": html})
    shift = float(np.max(np.abs(np.sort(e_raw) - e))) * HARTREE_TO_EV if e_raw is not None and len(e_raw) == len(e) else None
    checks = {"order": len(reps), "irreps": [{"name": n, "dim": d, "html": irrep_html(n)} for n, d in zip(names, dims)],
              "dsd_residual": dsd, "dfd_residual_ha": dfd, "dfd_after_average_ha": dfd_sym,
              "max_shift_ev": shift, "characters_integral": all_int, "dimensions_add_up": dims_ok,
              "ok": bool(all_int and dims_ok and dsd < 1e-6)}
    return {"json": {"levels": levels, "checks": checks}, "e_ha": e, "C": C}


def plain_levels(e_ev, tol=SEED_TOL_EV):
    """Degenerate sets by energy only (no irreps)."""
    e = np.asarray(e_ev, float)
    out, i = [], 0
    while i < len(e):
        j = i + 1
        while j < len(e) and e[j] - e[i] < tol:
            j += 1
        out.append({"energy_ev": float(np.mean(e[i:j])), "degeneracy": int(j - i), "bands": [int(i), int(j)],
                    "irreps": {}, "label": "", "label_text": "", "label_html": ""})
        i = j
    return out
