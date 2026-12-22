"""Stage SF, E4: from molecule to crystal -- rings of N cells on top of the chain's band.

For a straight chain (one periodic direction) whose basis functions are all of s type, a ring
of N cells is built with the same bond lengths (the chain bent onto a circle), computed as a
molecule with the same basis, pseudopotential and functional, and its orbital energies are drawn
on the chain's band E(k) at k_j = 2 pi j / (N a).  The index j of each ring orbital comes from
the eigenvalue of the N-fold rotation (one cell further) in the space of the degenerate
orbitals: the rotation permutes the s functions, so its matrix in the orbital space is
U = C_D^T S P C_D with eigenvalues exp(-i 2 pi j / N).  Nothing is assumed from the energy
order.  One common shift aligns the lowest ring level with the bottom of the band (absolute
orbital energies of a molecule and of a crystal are not comparable).

Pure-numpy parts (``chain_info``, ``ring_geometry``, ``rotation_perm``, ``assign_k``) are tested
with a Hückel ring; ``run_bridge`` is the worker of the job kind ``crystal_bridge``.
"""
from __future__ import annotations

import time

import numpy as np

from ..i18n import tr

HARTREE_TO_EV = 27.211386245988
SIZES = (6, 10, 14, 18, 22)
DEFAULT_SIZES = (6, 10, 14)
MAX_RING_ATOMS = 60


class BridgeError(Exception):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


# ------------------------------------------------------------------ geometry

def chain_info(lattice, frac, symbols, periodic, tol=1e-3):
    """The straight chain of a crystal with one periodic direction, or None.
    Returns {axis, a (Å), order (atom indices along the chain), spacings (Å, nat values; the
    last one closes the cell), symbols (in chain order)}."""
    periodic = list(map(bool, periodic))
    if sum(periodic) != 1:
        return None
    p = periodic.index(True)
    L = np.asarray(lattice, float)
    f = np.asarray(frac, float).reshape(-1, 3)
    a_vec = L[p]
    a = float(np.linalg.norm(a_vec))
    u = a_vec / a
    xyz = f @ L
    t = (f[:, p] % 1.0) * a                       # position along the chain inside the cell
    perp = xyz - np.outer(xyz @ u, u)
    if np.abs(perp - perp[0]).max() > tol:
        return None                                # not a straight line of atoms
    for q in range(3):                             # the other cell vectors must be perpendicular
        if q != p and abs(float(L[q] @ u)) > 1e-6 * np.linalg.norm(L[q]):
            return None
    order = [int(i) for i in np.argsort(t, kind="stable")]
    ts = t[order]
    sp = np.diff(np.r_[ts, ts[0] + a])
    if sp.min() < 0.3:
        return None
    return {"axis": p, "a": a, "order": order, "spacings": [float(x) for x in sp],
            "symbols": [symbols[i] for i in order]}


def ring_geometry(spacings, N):
    """Atoms of a ring of N cells (N * nat atoms, xy plane) whose consecutive distances (chords)
    are the chain's spacings.  Returns (coords (N*nat, 3) Å, radius Å)."""
    d = np.asarray(spacings, float)
    total = N * len(d)
    if total < 3:
        raise BridgeError("bad_size", tr("環が小さすぎます．", "The ring is too small."))

    def turn(R):
        return N * float(np.sum(2.0 * np.arcsin(np.minimum(1.0, d / (2.0 * R)))))

    lo = d.max() / 2.0
    hi = d.sum() * N                               # turn(hi) < 2 pi
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if turn(mid) > 2 * np.pi:
            lo = mid
        else:
            hi = mid
    R = 0.5 * (lo + hi)
    ang = np.r_[0.0, np.cumsum(np.tile(2.0 * np.arcsin(d / (2.0 * R)), N))[:-1]]
    xyz = np.c_[R * np.cos(ang), R * np.sin(ang), np.zeros(total)]
    return xyz, float(R)


def rotation_perm(ao_slices, nat, N):
    """AO index permutation of the rotation by one cell: atom c*nat+s -> ((c+1)%N)*nat+s.
    Returns perm with  (rotated coefficients)[perm[mu]] = C[mu]."""
    perm = np.empty(sum(b - a for a, b in ao_slices), int)
    for i, (a0, a1) in enumerate(ao_slices):
        c, s = divmod(i, nat)
        jat = ((c + 1) % N) * nat + s
        b0, b1 = ao_slices[jat]
        if b1 - b0 != a1 - a0:
            raise BridgeError("bad_basis", tr("環の原子の基底関数の数がそろっていません．",
                                             "The atoms of the ring do not all have the same number of basis functions."))
        perm[a0:a1] = np.arange(b0, b1)
    return perm


def assign_k(e, C, S, perm, N, tol=1e-3):
    """Index j (−N/2 < j ≤ N/2) of every orbital from the rotation eigenvalues.
    e (nmo,) Ha; C (nao, nmo) real; S (nao, nao); perm from rotation_perm.
    Returns (j (nmo,), checks dict).  Orbitals closer than tol (Ha) in energy are treated
    together (a degenerate pair of a ring is split by ~1e-5 Ha after the SCF): the rotation
    acts inside their space as U = C_D^T S P C_D, whose eigenvalues are e^{-i 2π j/N}.  Each
    eigenvector has its own energy <v|e|v>; the j's are given to the orbitals of the group in
    the order of these energies (ties: |j|, then −j before +j).  A group that is too small
    (rotation leads out of it) shows up as max_unitarity_err > 0."""
    e = np.asarray(e, float)
    C = np.asarray(C, float)
    S = np.asarray(S, float)
    nmo = len(e)
    order = np.argsort(e, kind="stable")
    Cr = np.empty_like(C)
    Cr[perm] = C
    sym_err = float(np.abs(S[np.ix_(perm, perm)] - S).max())
    j_out = np.zeros(nmo, int)
    max_mod = 0.0
    max_off = 0.0
    max_unit = 0.0
    i = 0
    while i < nmo:
        g = [order[i]]
        while i + len(g) < nmo and e[order[i + len(g)]] - e[g[-1]] < tol:
            g.append(order[i + len(g)])
        D = C[:, g]
        U = D.T @ S @ Cr[:, g]
        max_unit = max(max_unit, float(np.abs(U.T @ U - np.eye(len(g))).max()))
        lam, V = np.linalg.eig(U)
        x = -np.angle(lam) * N / (2 * np.pi)
        js = np.rint(x).astype(int)
        max_off = max(max_off, float(np.abs(x - js).max()))
        max_mod = max(max_mod, float(np.abs(np.abs(lam) - 1.0).max()))
        js = [int(j) % N for j in js]
        js = [j - N if j > N // 2 else j for j in js]
        eg = e[g]
        ev = [float(np.real(np.vdot(V[:, m], eg * V[:, m])) / max(np.vdot(V[:, m], V[:, m]).real, 1e-300))
              for m in range(len(g))]
        pairs = sorted(zip(ev, js), key=lambda t: (round(t[0], 7), abs(t[1]), t[1]))
        for orb, (_, j) in zip(sorted(g, key=lambda o: e[o]), pairs):
            j_out[orb] = j
        i += len(g)
    return j_out, {"perm_symmetry_err": sym_err, "max_modulus_err": max_mod,
                   "max_offset": max_off, "max_unitarity_err": max_unit}


def huckel_ring(N, betas, alpha=0.0):
    """Hückel ring of N cells with nat = len(betas) atoms per cell (bond i: beta_i). (H, S)."""
    nat = len(betas)
    n = N * nat
    H = np.eye(n) * alpha
    for k in range(n):
        b = betas[k % nat]
        H[k, (k + 1) % n] = H[(k + 1) % n, k] = b
    return H, np.eye(n)


# ------------------------------------------------------------------ worker

def _basis_all_s(basis, symbols):
    from pyscf import gto
    for el in set(symbols):
        try:
            shells = gto.basis.load(basis, el)
        except Exception:  # noqa: BLE001
            return False
        if any(int(sh[0]) != 0 for sh in shells):
            return False
    return True


def basis_all_s(basis, symbols):
    return _basis_all_s(basis, symbols)


def _ring_molecule(rc, chain, N):
    from pyscf import dft, gto
    from .crystal_calc import cell_max_memory_mb
    xyz, R = ring_geometry(chain["spacings"], N)
    syms = chain["symbols"] * N
    mol = gto.M(atom=[(s, tuple(map(float, x))) for s, x in zip(syms, xyz)], basis=rc.get("basis_map") or rc["basis"],
                pseudo=rc.get("pseudo_map") or rc["pseudo"], unit="Angstrom", verbose=0, charge=0, spin=None)
    mol.max_memory = cell_max_memory_mb()          # the limit of this worker (safe mode), as in calc.build_mol
    if mol.nelectron % 2:
        raise BridgeError("odd_electrons", tr(f"{N} 個の単位胞の環は電子の数が奇数になります．N を変えてください．",
                                               f"A ring of {N} unit cells has an odd number of electrons. Choose another N."))
    mol.spin = 0
    mol.build()
    mf = dft.RKS(mol)
    mf.xc = "lda,vwn" if rc["xc"] == "lda" else rc["xc"]
    mf.conv_tol = 1e-9
    mf.verbose = 0
    mf.kernel()
    return mol, mf, xyz, R


def run_bridge(payload, emit):
    """Worker of ``crystal_bridge``: chain band + rings of N cells.  Returns {cbridge, arrays}."""
    import warnings
    warnings.filterwarnings("ignore")
    from .crystal_calc import bands_fock, mean_field_from_store
    t0 = time.perf_counter()
    rc = payload["recipe"]
    A = payload["arrays"]
    chain = payload["chain"]
    sizes = [int(n) for n in payload["sizes"]]
    p = int(chain["axis"])
    nat = len(chain["spacings"])
    a = float(chain["a"])
    from .crystal_calc import use_k_batch
    use_k_batch(payload.get("k_batch"), emit)
    emit("stage", text=tr("鎖（結晶）のバンドを細かい k で計算しています…", "Calculating the band of the chain (crystal) at many k points…"))
    cell, mf, dm = mean_field_from_store(rc, A["kpts_abs"], A["dm"])
    fd = np.linspace(-0.5, 0.5, 121)
    fj = sorted({round(((j / N + 0.5) % 1.0) - 0.5, 12) for N in sizes for j in range(N)})
    allf = np.r_[fd, np.asarray(fj, float)]
    kfrac = np.zeros((len(allf), 3))
    kfrac[:, p] = allf
    e, _, _, _ = bands_fock(mf, cell.get_abs_kpts(kfrac), dm, cell)
    e_ref = float(A["e_ref_ev"])
    if A["metal"]:                  # the same Fermi level as the band tab (dense non-SCF mesh)
        from .crystal_calc import dense_fermi
        e_ref, _, _ = dense_fermi(mf, cell, dm, rc, float(A["sigma_ev"]))
    e_ev = e * HARTREE_TO_EV - e_ref
    nb = e_ev.shape[1]
    band_d = e_ev[:len(fd)]
    band_j = {f: e_ev[len(fd) + i] for i, f in enumerate(fj)}
    i0 = int(np.argmin(np.abs(fd)))
    bottom = float(band_d[i0].min())
    emit("progress", fraction=0.2, text="")
    rings = []
    for n_i, N in enumerate(sizes):
        t1 = time.perf_counter()
        emit("stage", text=tr(f"{N} 個の単位胞からなる環（{chain['symbols'][0]}{N * nat}）を分子として計算しています…",
                              f"Calculating the ring of {N} unit cells ({chain['symbols'][0]}{N * nat}) as a molecule…"))
        mol, mfm, xyz, R = _ring_molecule(rc, chain, N)
        perm = rotation_perm([tuple(x[2:4]) for x in mol.aoslice_by_atom()], nat, N)
        S = mol.intor("int1e_ovlp")
        js, chk = assign_k(mfm.mo_energy, mfm.mo_coeff, S, perm, N)
        em = np.asarray(mfm.mo_energy) * HARTREE_TO_EV
        shift = bottom - float(em.min())
        levels = []
        devs = []
        for j in sorted(set(js.tolist())):
            idx = [int(i) for i in np.argsort(em) if js[i] == j]
            f = round(((j / N + 0.5) % 1.0) - 0.5, 12)
            bj = np.sort(band_j[f])
            for n, i in enumerate(idx):
                bv = float(bj[n]) if n < len(bj) else None
                sv = float(em[i] + shift)
                if bv is not None:
                    devs.append(sv - bv)
                levels.append({"j": int(j), "k": 2.0 * j / N, "energy_ev": float(em[i]), "shifted_ev": sv,
                               "band": n, "band_ev": bv, "occ": float(mfm.mo_occ[i])})
        levels.sort(key=lambda lv: (lv["energy_ev"], lv["j"]))
        occ_dev = [lv["shifted_ev"] - lv["band_ev"] for lv in levels if lv["occ"] > 0 and lv["band_ev"] is not None]
        homo = max((lv["energy_ev"] for lv in levels if lv["occ"] > 0), default=None)
        lumo = min((lv["energy_ev"] for lv in levels if lv["occ"] == 0), default=None)
        rings.append({
            "N": N, "natoms": N * nat, "formula": f"{chain['symbols'][0]}{N * nat}" if len(set(chain["symbols"])) == 1 else None,
            "radius_ang": R, "bonds_ang": chain["spacings"], "e_tot_ha": float(mfm.e_tot), "converged": bool(mfm.converged),
            "shift_ev": shift, "levels": levels,
            "max_dev_ev": float(np.abs(devs).max()) if devs else None,
            "max_dev_occ_ev": float(np.abs(occ_dev).max()) if occ_dev else None,
            "homo_lumo_gap_ev": (lumo - homo) if homo is not None and lumo is not None else None,
            "checks": chk, "seconds": round(time.perf_counter() - t1, 2),
        })
        emit("progress", fraction=0.2 + 0.8 * (n_i + 1) / len(sizes), text="")
    edge = [int(np.argmin(np.abs(fd + 0.5))), int(np.argmin(np.abs(fd - 0.5)))]
    gap_edge = None
    if nb >= 2 and nat >= 2:
        gap_edge = float(min(band_d[i][1] - band_d[i][0] for i in edge))
    sp = np.asarray(chain["spacings"])
    dimerised = bool(nat >= 2 and sp.max() - sp.min() > 1e-3)
    res = {
        "a_ang": a, "nat_cell": nat, "spacings_ang": chain["spacings"], "dimerised": dimerised,
        "n_bands": nb, "metal": bool(A["metal"]), "e_ref_kind": "fermi" if A["metal"] else "vbm",
        "band": {"k": (2.0 * fd).tolist(), "energies_ev": band_d.tolist()},
        "bottom_ev": bottom, "gap_zone_edge_ev": gap_edge,
        "rings": rings, "sizes": sizes,
        "basis": rc["basis"], "pseudo": rc["pseudo"], "xc": rc["xc"],
        "shift_rule": tr("環の一番低い準位が，鎖のバンドの一番下（k = 0）に重なるように，環の準位全体を同じ量だけずらしました．",
                         "All levels of a ring were shifted by the same amount, so that its lowest level coincides with the bottom of "
                         "the band of the chain (k = 0)."),
        "timing_s": round(time.perf_counter() - t0, 2),
    }
    return {"cbridge": res, "arrays": {}}
