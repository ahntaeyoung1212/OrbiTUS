"""Density of states, Löwdin projections and COOP / COHP of atom pairs in a crystal
(OrbiTUS 0.3, stage SF).

* Non-SCF eigenpairs on a dense Γ-centred mesh from the stored density matrices.
* Löwdin weights |S(k)^{1/2} C(k)|² per element × angular momentum and per atom.
* Real-space blocks in the atomic gauge χ_μk(r) = Σ_T e^{ik·T} φ_μ(r − τ_μ − T):
  M(T) = (1/N_k) Σ_k e^{−ik·T} M(k); S(T) from direct two-centre overlaps
  (``intor_cross`` on ``cell.to_mol()`` shifted by T), F(T) from the inverse Fourier
  transform of F(k) on the same dense mesh, Wigner–Seitz minimum image per atom
  pair (weight 1/m for m equidistant images).
* COOP_{A0,BT}(E) = (1/N_k) Σ_k Σ_n Re[c*_A M_{A0,BT} c_B e^{ik·T}] δ(E − ε_nk), M = S;
  COHP with M = H′ = F − E_ref·S (E_ref = VBM or Fermi level: the zero of the
  orbital energies in a crystal is not the vacuum level). Both directions of a bond
  are counted (as the molecular COOP of ``engine/dos.py``): COOP > 0 and COHP < 0
  are bonding; the page draws −COHP.

Sum rules (tested): Σ ICOOP over all pairs including the on-site terms = number of
electrons; Σ ICOHP with the raw F = sum of the occupied band energies.
"""

from __future__ import annotations

import io
import time

import numpy as np

from . import crystal_calc as cc
from . import crystal_struct as cs
from ..i18n import Text, tr

HARTREE_TO_EV = 27.211386245988
BOHR = 0.52917721092
L_ORDER = "spdfg"
MAX_BOND_TYPES = 12
DEFAULTS = {"sigma_ev": 0.2, "points": 1500}


class CrystalDosError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def dos_mesh_size(natoms, nperiodic=3):
    """Default dense mesh per periodic direction: 8, fewer for larger cells."""
    if natoms > 8:
        return 4
    if natoms > 4:
        return 6
    return 8 if nperiodic >= 2 else 24


# ----------------------------------------------------------------- helpers

def ao_atom_l(cell):
    ao_loc = cell.ao_loc_nr()
    atom, ls = [], []
    for ib in range(cell.nbas):
        n = ao_loc[ib + 1] - ao_loc[ib]
        atom += [cell.bas_atom(ib)] * n
        ls += [cell.bas_angular(ib)] * n
    return np.array(atom), np.array(ls)


def lattice_images(kmesh):
    rng = [np.arange(-(n // 2), n - n // 2) for n in kmesh]
    return np.array(np.meshgrid(*rng, indexing="ij")).reshape(3, -1).T


def ws_images(cart, lattice, kmesh, tol=1e-5):
    """{(a, b): [(T (3,), weight)]}: per atom pair the BvK images T that are shortest
    modulo the supercell (weight 1/m for m equidistant ones)."""
    N = np.array(kmesh)
    base = lattice_images(kmesh)
    shifts = np.array(np.meshgrid(*[[-1, 0, 1]] * 3, indexing="ij")).reshape(3, -1).T
    L = np.asarray(lattice, float)
    out = {}
    nat = len(cart)
    for a in range(nat):
        for b in range(nat):
            lst = []
            for T in base:
                TT = T[None, :] + shifts * N[None, :]
                d = np.linalg.norm(cart[b][None, :] + TT @ L - cart[a][None, :], axis=1)
                dmin = d.min()
                best = TT[d < dmin + tol]
                for t in best:
                    lst.append((t.astype(int), 1.0 / len(best)))
            out[(a, b)] = lst
    return out


def direct_overlaps(cell, Ts):
    """{tuple(T): S(T) (nao, nao)} from two-centre overlaps of the molecule copies."""
    from pyscf import gto as mgto
    mol = cell.to_mol()
    L = np.asarray(cell.lattice_vectors(), float)   # Bohr
    R0 = mol.atom_coords()
    out = {}
    for T in Ts:
        key = tuple(int(x) for x in T)
        if key in out:
            continue
        m2 = mol.copy()
        m2.set_geom_(R0 + np.asarray(T, float) @ L, unit="Bohr")
        out[key] = mgto.intor_cross("int1e_ovlp", mol, m2)
    return out


def bond_types(lattice, frac, symbols, equivalent, max_types=MAX_BOND_TYPES):
    """Pair types (both directions): nearest neighbours and the next shell.

    Returns [{key, a_el, b_el, d, pairs: [(a, b, T)], n_per_atom, n_bonds}] sorted by distance."""
    from pymatgen.core import Lattice, Structure
    L = np.asarray(lattice, float)
    st = Structure(Lattice(L), symbols, frac)
    ci, nj, images, dist = st.get_neighbor_list(r=6.0)
    if len(dist) == 0:
        return []
    ds = np.sort(np.unique(np.round(dist, 2)))
    dcut = (ds[1] if len(ds) > 1 else ds[0]) + 0.02
    groups = {}
    for i, j, T, d in zip(ci, nj, images, dist):
        if d > dcut:
            continue
        ei, ej = int(equivalent[i]), int(equivalent[j])
        key = (min(ei, ej), max(ei, ej), round(float(d), 2))
        groups.setdefault(key, []).append((int(i), int(j), tuple(int(x) for x in T), float(d)))
    out = []
    for (ea, eb, dr), lst in sorted(groups.items(), key=lambda kv: kv[0][2]):
        a_el, b_el = symbols[ea], symbols[eb]
        n_a = sum(1 for x in equivalent if x == ea)
        n_from_a = sum(1 for i, j, T, d in lst if int(equivalent[i]) == ea)
        d = float(np.mean([x[3] for x in lst]))
        n_per = n_from_a / max(1, n_a)
        out.append({"key": f"{a_el}-{b_el}@{d:.3f}", "a_el": a_el, "b_el": b_el, "d": round(d, 4),
                    "pairs": [(i, j, T) for i, j, T, _ in lst], "n_per_atom": int(round(n_per)),
                    "n_bonds": len(lst) / 2.0,
                    "label": f"{a_el}–{b_el} {d:.3f} Å ×{int(round(n_per))}"})
        if len(out) >= max_types:
            break
    return out


def pair_weights(C, kfrac, slices, pairs, M_of_T):
    """Per (k, n): Σ_pairs Re[c*_a M_ab(T) c_b e^{2πi k·T}] (directed pairs as given)."""
    nk = len(C)
    nmo = C[0].shape[1]
    out = np.zeros((nk, nmo))
    for a, b, T in pairs:
        M = M_of_T(a, b, T)
        sa = slice(slices[a, 2], slices[a, 3])
        sb = slice(slices[b, 2], slices[b, 3])
        ph = np.exp(2j * np.pi * (np.asarray(kfrac) @ np.asarray(T, float)))
        for k in range(nk):
            ca = C[k][sa]
            cb = C[k][sb]
            out[k] += np.real(np.einsum("mi,mn,ni->i", ca.conj(), M, cb) * ph[k])
    return out


def real_space_fock(Fk, kfrac, T):
    """F(T) = (1/N_k) Σ_k e^{−2πi k·T} F(k) (real for time-reversal symmetry)."""
    ph = np.exp(-2j * np.pi * (np.asarray(kfrac) @ np.asarray(T, float)))
    return np.einsum("k,kmn->mn", ph, Fk).real / len(kfrac)


# --------------------------------------------------------------------- job

def run_dos(payload, emit):
    """Worker: DOS, PDOS and COOP / COHP on a dense mesh (step ③)."""
    import warnings
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    rc = payload["recipe"]
    A = payload["arrays"]
    n = int(payload.get("dos_mesh") or 0)
    cc.use_k_batch(payload.get("k_batch"), emit)
    emit("stage", text=tr("SCF の結果から平均場を組み立てています…", "Rebuilding the mean field from the SCF result…"))
    cell, mf, dm = cc.mean_field_from_store(rc, A["kpts_abs"], A["dm"])
    natm = cell.natm
    nper = sum(1 for p in rc["periodic"] if p)
    if n > 0:
        mesh = [n if p else 1 for p in rc["periodic"]]
    elif A["metal"]:
        mesh = cc.fermi_mesh(rc["lattice"], rc["periodic"])       # same mesh as the E_F of ②
    else:
        n = dos_mesh_size(natm, nper)
        mesh = [n if p else 1 for p in rc["periodic"]]
    kpts = cell.make_kpts(mesh)
    kfrac = cell.get_scaled_kpts(kpts)
    nk = len(kpts)
    emit("stage", text=tr(f"状態密度用の {nk} 個の k 点で固有値を計算しています…",
                          f"Calculating the eigenvalues at the {nk} k points for the density of states…"))
    e_ha, C, F, S = cc.bands_fock(mf, kpts, dm, cell)
    emit("progress", fraction=0.4, text="")
    # PySCF pads the directions it removed as linearly dependent with 1e30 Ha (zero coefficients):
    # they are not states.  NaN energies drop out of every grid, count and sum below (R3).
    valid = cc.valid_mask(e_ha)
    n_removed = int((~valid).sum())
    e_ha = np.where(valid, e_ha, np.nan)
    s_min = float(min(np.linalg.eigvalsh(s_).min() for s_ in S))
    nelec = int(cell.nelectron)
    w = np.full(nk, 1.0 / nk)
    metal = bool(A["metal"])
    e_ref_scf = float(A["e_ref_ev"])
    e_ref = e_ref_scf
    edges = None
    if metal:
        # zero of the DOS tab = the Fermi level of this mesh (with the SCF's Fermi smearing):
        # the occupations, ICOOP / ICOHP and the plotted zero then belong together
        sig = float(A["sigma_ev"]) / HARTREE_TO_EV
        mu = cc.fermi_level(np.where(valid, e_ha, 1e3), w, nelec, sig)
        occ = np.where(valid, cc.fermi_occ(np.where(valid, e_ha, 1e3), mu, sig), 0.0)
        fermi_dos = mu * HARTREE_TO_EV
        e_ref = fermi_dos
    else:
        nocc = nelec // 2
        occ = np.zeros_like(e_ha)
        occ[:, :nocc] = 2.0
        fermi_dos = None
        ev = e_ha * HARTREE_TO_EV
        if nocc < e_ha.shape[1] and np.isfinite(ev[:, nocc]).any():
            edges = {"vbm_mesh_ev": float(ev[:, nocc - 1].max() - e_ref), "cbm_mesh_ev": float(np.nanmin(ev[:, nocc]) - e_ref)}
        else:
            edges = {"vbm_mesh_ev": float(ev[:, nocc - 1].max() - e_ref), "cbm_mesh_ev": None, "no_empty_band": True}
    e_ev = e_ha * HARTREE_TO_EV
    # Löwdin projections
    emit("stage", text=tr("原子と軌道の種類ごとの重み（Löwdin）を計算しています…",
                          "Calculating the weights of each atom and orbital type (Löwdin)…"))
    ao_atom, ao_l = ao_atom_l(cell)
    syms = list(rc["symbols"])
    nmo = e_ha.shape[1]
    P = np.zeros((nk, len(ao_atom), nmo))
    for k in range(nk):
        sv, U = np.linalg.eigh(S[k])
        Sh = (U * np.sqrt(np.clip(sv, 0, None))) @ U.conj().T
        P[k] = np.abs(Sh @ C[k]) ** 2
    els = []
    for s in syms:
        if s not in els:
            els.append(s)
    groups, gw = [], []
    for el in els:
        for l in range(5):
            idx = [i for i in range(len(ao_atom)) if syms[ao_atom[i]] == el and ao_l[i] == l]
            if idx:
                gwk = P[:, idx, :].sum(axis=1)
                groups.append({"key": f"{el}:{L_ORDER[l]}", "element": el, "l": L_ORDER[l],
                               "population": round(float(np.sum(w[:, None] * occ * gwk)), 4)})
                gw.append(gwk)
    aw = []
    atoms = []
    for a in range(natm):
        idx = np.flatnonzero(ao_atom == a)
        awk = P[:, idx, :].sum(axis=1)
        aw.append(awk)
        atoms.append({"atom": a, "el": syms[a], "population": round(float(np.sum(w[:, None] * occ * awk)), 4)})
    emit("progress", fraction=0.6, text="")
    # real-space blocks and bonds
    emit("stage", text=tr("原子の組ごとの COOP / COHP を計算しています…", "Calculating COOP / COHP of each pair of atoms…"))
    L = np.asarray(rc["lattice"], float)
    frac = np.asarray(rc["frac"], float)
    cart = frac @ L
    slices = cell.aoslice_by_atom()
    from . import crystal_struct as _cs  # noqa: F401
    import spglib
    from . import xyzio
    ds = spglib.get_symmetry_dataset((L, frac, [xyzio.Z_OF[s] for s in syms]), symprec=cs.SYMPREC)
    equivalent = [int(x) for x in (ds["equivalent_atoms"] if isinstance(ds, dict) else ds.equivalent_atoms)]
    bonds = bond_types(L, frac, syms, equivalent)
    Fk = np.asarray(F)
    Ts_needed = {tuple(T) for b in bonds for _, _, T in b["pairs"]}
    # all-pair sums over the Wigner–Seitz images (sum rules)
    ws = ws_images(cart, L, mesh)
    for lst in ws.values():
        for T, _ in lst:
            Ts_needed.add(tuple(int(x) for x in T))
    Sdir = direct_overlaps(cell, sorted(Ts_needed))
    FT = {T: real_space_fock(Fk, kfrac, T) for T in Ts_needed}

    def blk(M, a, b):
        return M[slices[a, 2]:slices[a, 3], slices[b, 2]:slices[b, 3]]
    e_ref_ha = e_ref / HARTREE_TO_EV
    coop_w, cohp_w = [], []
    for bt in bonds:
        ws_ = pair_weights(C, kfrac, slices, bt["pairs"], lambda a, b, T: blk(Sdir[tuple(T)], a, b))
        wf_ = pair_weights(C, kfrac, slices, bt["pairs"], lambda a, b, T: blk(FT[tuple(T)], a, b))
        coop_w.append(ws_)
        cohp_raw = wf_ * HARTREE_TO_EV
        cohp_ref = (wf_ - e_ref_ha * ws_) * HARTREE_TO_EV
        cohp_w.append(cohp_ref)
        icoop = float(np.sum(w[:, None] * occ * ws_))
        icohp = float(np.sum(w[:, None] * occ * cohp_ref))
        icohp_raw = float(np.sum(w[:, None] * occ * cohp_raw))
        nb = bt["n_bonds"] or 1.0
        bt.update({"icoop_cell": icoop, "icohp_cell_ev": icohp, "icohp_raw_cell_ev": icohp_raw,
                   "icoop_bond": icoop / nb, "icohp_bond_ev": icohp / nb, "icohp_raw_bond_ev": icohp_raw / nb})
    emit("progress", fraction=0.85, text="")
    # sum rules: all pairs (a, b, T in the WS sets) including the on-site terms
    tot_s = np.zeros((nk, nmo))
    tot_f = np.zeros((nk, nmo))
    for (a, b), lst in ws.items():
        sa = slice(slices[a, 2], slices[a, 3])
        sb = slice(slices[b, 2], slices[b, 3])
        Sab = np.zeros((nk, sa.stop - sa.start, sb.stop - sb.start), complex)
        Fab = np.zeros_like(Sab)
        for T, wt in lst:
            ph = np.exp(2j * np.pi * (kfrac @ T.astype(float)))
            Sab += wt * ph[:, None, None] * blk(Sdir[tuple(int(x) for x in T)], a, b)[None]
            Fab += wt * ph[:, None, None] * blk(FT[tuple(int(x) for x in T)], a, b)[None]
        for k in range(nk):
            ca = C[k][sa]
            cb = C[k][sb]
            tot_s[k] += np.real(np.einsum("mi,mn,ni->i", ca.conj(), Sab[k], cb))
            tot_f[k] += np.real(np.einsum("mi,mn,ni->i", ca.conj(), Fab[k], cb))
    sum_icoop = float(np.sum(w[:, None] * occ * tot_s))
    sum_icohp = float(np.sum(w[:, None] * occ * tot_f)) * HARTREE_TO_EV
    band_energy = float(np.nansum(w[:, None] * occ * e_ha)) * HARTREE_TO_EV
    n_states = float(np.sum(w[:, None] * occ))
    bigger = sorted(set(rc.get("upgraded") or {}) | set(rc.get("large_core") or {}))
    minimal = rc.get("family", "gth-szv") == "gth-szv" and not bigger
    # amplification of the occupied states in the AO basis: ‖C‖² ≫ 1 means nearly cancelling
    # AO coefficients, where any split into atom pairs is meaningless
    amp = max((float(np.max(np.sum(np.abs(c) ** 2, axis=0)[o_ > 1e-8])) for c, o_ in zip(C, occ) if np.any(o_ > 1e-8)),
              default=0.0)
    lowdin_total = float(sum(g["population"] for g in groups))
    checks = sum_rule_checks(nelec, n_states, lowdin_total, sum_icoop, sum_icohp, band_energy)
    bonds_ok = bool(minimal and amp < AMP_MAX and checks["icoop"]["ok"])
    if not minimal:
        bonds_note = str(BONDS_NOTE)
        if bigger:
            bonds_note += tr("この結晶では " + "，".join(bigger) + " に分極関数のある基底を使っている（最小基底では計算できない）ため，"
                             "GTH-SZV を選んでも COOP と COHP は表示できません．",
                             " In this crystal, a basis set with polarization functions is used for " + ", ".join(bigger)
                             + " (the minimal basis cannot be used), so COOP and COHP cannot be shown even if you choose GTH-SZV.")
    elif not bonds_ok:
        bonds_note = failed_checks_note(checks, amp, s_min, mesh)
    else:
        bonds_note = ""
    res = {
        "mesh": mesh, "nk": nk, "nelectron": nelec, "metal": metal,
        "e_ref_ev": e_ref, "e_ref_kind": "fermi" if metal else "vbm",
        "e_ref_scf_ev": e_ref_scf,
        "fermi_dos_ev": None if fermi_dos is None else fermi_dos - e_ref,
        "fermi_shift_ev": None if fermi_dos is None else fermi_dos - e_ref_scf,
        **(edges or {}),
        "smearing_ev": float(A["sigma_ev"]) if metal else None,
        "groups": [dict(g, color=_color(g["element"])) for g in groups],
        "atoms": atoms,
        "bonds": [{k: v for k, v in b.items() if k != "pairs"} for b in bonds],
        "minimal_basis": minimal, "bonds_trusted": bonds_ok, "bonds_note": bonds_note,
        "bonds_basis_fixable": bool(not minimal and not bigger),
        "removed_directions": n_removed, "overlap_min_eig": s_min, "amplification_occ": amp,
        "sum_rule_checks": checks,
        "sum_rules": {"electrons": n_states, "sum_icoop_all_pairs": sum_icoop, "sum_icohp_all_pairs_raw_ev": sum_icohp,
                      "band_energy_ev": band_energy,
                      "lowdin_total": lowdin_total},
        "energy_range_ev": [float(np.nanmin(e_ev) - e_ref), float(np.nanmax(e_ev) - e_ref)],
        "defaults": dict(DEFAULTS),
        "timing_s": round(time.perf_counter() - t0, 2),
    }
    arrays = {"e_ev": e_ev - e_ref, "occ": occ, "w": w, "group_w": np.array(gw), "atom_w": np.array(aw),
              "coop_w": np.array(coop_w) if coop_w else np.zeros((0, nk, nmo)),
              "cohp_w": np.array(cohp_w) if cohp_w else np.zeros((0, nk, nmo))}
    emit("log", text=f"DOS: {nk} k points, N = {n_states:.6f}, sum ICOOP = {sum_icoop:.6f}, sum ICOHP(raw) = {sum_icohp:.6f} eV, "
                     f"band energy = {band_energy:.6f} eV, {len(bonds)} bond types, {res['timing_s']} s")
    return {"cdos": res, "arrays": arrays}


BONDS_NOTE = Text("結合の解析（COOP / COHP）には，原子の軌道に近い最小基底が必要です．"
                  "分極関数のある大きな基底では，電子を原子の組に分ける分け方に意味がなくなり，"
                  "ダイヤモンドの C–C 結合さえ反結合性に見えてしまいます（結合 1 本あたり GTH-SZV: −ICOHP 12.6 eV，ICOOP 0.83；GTH-DZVP: −ICOHP −33.6 eV，ICOOP −4.05）．",
                  "The bond analysis (COOP / COHP) needs a minimal basis that is close to atomic orbitals. In a large basis set with "
                  "polarization functions, the way the electrons are divided among pairs of atoms loses its meaning, and even the C–C "
                  "bond of diamond looks antibonding (per bond, GTH-SZV: −ICOHP 12.6 eV, ICOOP 0.83; GTH-DZVP: −ICOHP −33.6 eV, "
                  "ICOOP −4.05).")
AMP_MAX = 50.0          # max ‖C‖² of an occupied state for which COOP / COHP are shown
ICOOP_TOL = 0.05        # |Σ ICOOP(all pairs) − N| / N


def failed_checks_note(checks, amp, s_min, mesh):
    """Why COOP / COHP of a minimal basis are not shown: one sentence for each failed check ('' when both pass)."""
    out = []
    if not amp < AMP_MAX:
        out.append(tr(f"この結晶ではこの基底がほとんど一次従属で（重なり行列の最小固有値 {s_min:.1e}），占有状態の軌道係数の"
                      f"二乗の和が {amp:.0f} まで大きくなっています（1 に近いのが普通で，{AMP_MAX:g} 未満を条件にしています）．",
                      f"In this crystal the basis functions are almost linearly dependent (smallest eigenvalue of the overlap matrix {s_min:.1e}), "
                      f"and the sum of the squared orbital coefficients of an occupied state reaches {amp:.0f} "
                      f"(it is normally close to 1 and must be below {AMP_MAX:g})."))
    ic = checks["icoop"]
    if not ic["ok"]:
        m = "×".join(str(int(x)) for x in mesh)
        out.append(tr(f"すべての原子の組の ICOOP の和が {ic['value']:.3f} で，価電子の数 {ic['expected']:g} と合いません"
                      f"（許す差は {ic['tol']:.2g}）．③ の k 点（{m}）が粗すぎるときに起こります．",
                      f"The ICOOP values of all pairs of atoms add up to {ic['value']:.3f}, not to the number of valence electrons, {ic['expected']:g} "
                      f"(allowed difference: {ic['tol']:.2g}). This happens when the k mesh of ③ ({m}) is too coarse."))
    if not out:
        return ""
    out.append(tr("原子の組への分け方が信用できないため，COOP と COHP は表示しません．",
                  "The division among pairs of atoms is therefore not reliable, and COOP and COHP are not shown."))
    return tr("", " ").join(out)


def sum_rule_checks(nelec, n_states, lowdin_total, sum_icoop, sum_icohp, band_energy):
    """The 和則 card as real checks (Fixes 2, R3 c): each {value, expected, diff, tol, ok}."""
    def item(v, ref, tol, rel=False):
        d = v - ref
        lim = tol * max(1.0, abs(ref)) if rel else tol
        return {"value": v, "expected": ref, "diff": d, "tol": lim, "ok": bool(abs(d) <= lim)}
    out = {"electrons": item(n_states, float(nelec), 1e-6),
           "lowdin": item(lowdin_total, float(nelec), 1e-3),
           "icoop": item(sum_icoop, float(nelec), ICOOP_TOL * nelec),
           "icohp": item(sum_icohp, band_energy, 1e-6, rel=True)}
    out["ok"] = all(v["ok"] for v in out.values())
    return out


def _color(el):
    try:
        from .dos import element_color
        return element_color(el)
    except Exception:
        return "#808080"


# ------------------------------------------------------------------ curves

def gaussian(x, sigma):
    return np.exp(-0.5 * (x / sigma) ** 2) / (sigma * np.sqrt(2.0 * np.pi))


def curves(res, arrays, sigma_ev=None, points=None, e_min=None, e_max=None, bond=None, atoms=False):
    """Broadened curves on a common grid (energies relative to E_ref):
    total, the element × l groups, (atoms), COOP and COHP of one bond type
    (COHP itself; the page draws −COHP) and their running integrals over the
    occupied states."""
    try:
        sigma = float(DEFAULTS["sigma_ev"] if sigma_ev in (None, "") else sigma_ev)
        npts = int(DEFAULTS["points"] if points in (None, "") else points)
        lo = None if e_min in (None, "") else float(e_min)
        hi = None if e_max in (None, "") else float(e_max)
    except (TypeError, ValueError):
        raise CrystalDosError("bad_options", tr("sigma_ev，points，e_min，e_max は数値で指定してください．",
                                                "sigma_ev, points, e_min and e_max must be numbers."))
    if not (np.isfinite(sigma) and 0.01 <= sigma <= 5.0):
        raise CrystalDosError("bad_options", tr("ガウス関数の幅 σ は 0.01 から 5 eV の間にしてください．",
                                                "The width σ of the Gaussian functions must be between 0.01 and 5 eV."))
    if not 50 <= npts <= 10000:
        raise CrystalDosError("bad_options", tr("点の数（points）は 50 から 10000 の間にしてください．",
                                                "The number of points must be between 50 and 10000."))
    e = np.asarray(arrays["e_ev"], float)
    w = np.asarray(arrays["w"], float)
    occ = np.asarray(arrays["occ"], float)
    pad = max(2.0, 6.0 * sigma)
    lo = float(np.nanmin(e) - pad) if lo is None else lo
    hi = float(np.nanmax(e) + pad) if hi is None else hi
    if not (np.isfinite(lo) and np.isfinite(hi)) or lo >= hi:
        raise CrystalDosError("bad_options", tr("エネルギーの範囲は 最小 < 最大 にしてください．",
                                                "The minimum of the energy range must be smaller than the maximum."))
    grid = np.linspace(lo, hi, npts)
    # only states within reach of the window
    flat_e = e.ravel()
    keep = (flat_e > lo - 8 * sigma) & (flat_e < hi + 8 * sigma)
    ee = flat_e[keep]
    ww = (np.repeat(w[:, None], e.shape[1], axis=1).ravel()[keep]) * 2.0      # 2 states per band (spin)
    G = gaussian(grid[:, None] - ee[None, :], sigma)
    cols = [("total", G @ ww)]
    for g, gw in zip(res["groups"], arrays["group_w"]):
        cols.append((g["key"], G @ (ww * np.asarray(gw).ravel()[keep])))
    if atoms:
        for a, aw in zip(res["atoms"], arrays["atom_w"]):
            cols.append((f"atom{a['atom']}", G @ (ww * np.asarray(aw).ravel()[keep])))
    integ = {}
    if bond not in (None, ""):
        keys = [b["key"] for b in res["bonds"]]
        if bond not in keys:
            raise CrystalDosError("bad_options", tr(f"原子の組「{bond}」はありません（{', '.join(keys) or 'なし'}）．",
                                                    f"There is no pair of atoms '{bond}' (available: {', '.join(keys) or 'none'})."))
        i = keys.index(bond)
        cw = np.asarray(arrays["coop_w"][i]).ravel()[keep]
        hw = np.asarray(arrays["cohp_w"][i]).ravel()[keep]
        coop = G @ (ww * cw)
        cohp = G @ (ww * hw)
        cols.append((f"COOP_{bond}", coop))
        cols.append((f"COHP_{bond}", cohp))
        # running integrals with the actual occupations (exact at the grid's end)
        oo = (np.repeat(w[:, None], e.shape[1], axis=1) * occ).ravel()[keep]
        order = np.argsort(ee)
        es, cs_, hs = ee[order], (oo * cw)[order], (oo * hw)[order]
        idx = np.searchsorted(es, grid, side="right")
        ccum = np.concatenate([[0.0], np.cumsum(cs_)])
        hcum = np.concatenate([[0.0], np.cumsum(hs)])
        cols.append((f"ICOOP_{bond}", ccum[idx]))
        cols.append((f"ICOHP_{bond}", hcum[idx]))
        integ = {"icoop": float(np.sum(oo * cw)), "icohp_ev": float(np.sum(oo * hw))}
    # electron count: exact and from the broadened total DOS up to the zero (insulators: the middle of the gap)
    n_exact = float(np.sum(w[:, None] * occ))
    return grid, cols, {"electrons": n_exact, **integ}


def broadened_count(res, arrays, sigma_ev, upto):
    """∫_{-∞}^{upto} DOS(E) dE of the Gaussian-broadened total DOS (2 states per band)."""
    from scipy.special import erf
    e = np.asarray(arrays["e_ev"], float)
    w = np.asarray(arrays["w"], float)
    x = (upto - e) / (sigma_ev * np.sqrt(2.0))
    cdf = np.nan_to_num(0.5 * (1.0 + erf(x)), nan=0.0)
    return float(np.sum(2.0 * w[:, None] * cdf))


COUNT_TOL = 0.02   # |∫ broadened DOS up to E_F − N| stated on the 和則 card (Gaussian σ vs Fermi smearing)


def broadened_fermi(res, arrays, sigma_ev):
    """Energy (relative to the zero of the DOS tab) up to which the Gaussian-broadened DOS
    holds exactly the electrons of the cell."""
    n = float(res["nelectron"])
    e = np.asarray(arrays["e_ev"], float)
    lo, hi = float(np.nanmin(e)) - 10 * sigma_ev, float(np.nanmax(e)) + 10 * sigma_ev
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if broadened_count(res, arrays, sigma_ev, mid) < n:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def csv_text(grid, cols):
    buf = io.StringIO()
    buf.write(",".join(["energy_eV"] + [name for name, _ in cols]) + "\n")
    data = np.column_stack([grid] + [v for _, v in cols])
    for row in data:
        buf.write(",".join(f"{x:.10g}" for x in row) + "\n")
    return buf.getvalue()
