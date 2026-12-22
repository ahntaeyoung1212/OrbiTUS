"""Fragment-orbital analysis: the molecular orbitals of AB written in the
orbitals of fragments A and B (OrbiTUS's own core, stage SL).

Each fragment is a list of atom indices of the molecule with its own charge
and spin. Its SCF runs at the atoms' places in the molecule, in the basis of
its own atoms only (no ghost atoms), with the theory / functional / basis of
the molecule (``calc.make_mf``, so registered mean-field hooks such as a
solvent apply to the fragments too).

* A fragment of several atoms: RHF / RKS, or ROHF / ROKS when its spin 2S > 0.
* A fragment of one atom or ion: spin-averaged, spherically averaged SCF
  (fractional occupation of the open shell, as PySCF's ``scf.atom_hf``), so
  that p and d shells stay exactly degenerate. A d-block metal gets the
  ligand-field configuration [core] dⁿ with n = group − charge (4s empty);
  every other atom the aufbau (Madelung) configuration of its electrons.

Composition (exact, not a projection): the fragment MOs, embedded at the AO
rows of their atoms, form a square invertible matrix C_F (the fragments
together use every AO of the molecule once), so C_mol = C_F X with
X = C_F⁻¹ C_mol, and the gross (Mulliken-type) weight of fragment orbital f
in molecular orbital i is W_fi = X_fi (C_Fᵀ S C_F X)_fi; Σ_f W_fi = 1.

Degenerate sets of fragment orbitals (the five d of a free ion, an atomic p
set) are first rotated to diagonalise the molecule's Fock matrix inside the
set, so that they become symmetry-adapted in the molecule's point group and
can be labelled (Ti⁴⁺ 3d → t2g + eg in O_h).
"""

from __future__ import annotations

import time

import numpy as np

from ..i18n import Text, plural, tr
from . import calc, options, symmetry, xyzio

HARTREE_TO_EV = 27.211386245988
LINK_MIN = 0.01            # weights below this are not sent as links
DEGENERATE_EV = 2e-3       # same as symmetry.MO_DEGENERACY_EV

# ---------------------------------------------------------------- elements

D_BLOCK = {
    # symbol: (group, period)
    "Sc": (3, 4), "Ti": (4, 4), "V": (5, 4), "Cr": (6, 4), "Mn": (7, 4), "Fe": (8, 4), "Co": (9, 4),
    "Ni": (10, 4), "Cu": (11, 4), "Zn": (12, 4),
    "Y": (3, 5), "Zr": (4, 5), "Nb": (5, 5), "Mo": (6, 5), "Tc": (7, 5), "Ru": (8, 5), "Rh": (9, 5),
    "Pd": (10, 5), "Ag": (11, 5), "Cd": (12, 5),
    "La": (3, 6), "Hf": (4, 6), "Ta": (5, 6), "W": (6, 6), "Re": (7, 6), "Os": (8, 6), "Ir": (9, 6),
    "Pt": (10, 6), "Au": (11, 6), "Hg": (12, 6),
}

# electrons per l (s, p, d, f) of the core below the d shell of each period
_D_CORE = {4: [6, 12, 0, 0], 5: [8, 18, 10, 0], 6: [10, 24, 20, 14]}

# Madelung order (n, l)
_MADELUNG = [(1, 0), (2, 0), (2, 1), (3, 0), (3, 1), (4, 0), (3, 2), (4, 1), (5, 0), (4, 2), (5, 1),
             (6, 0), (4, 3), (5, 2), (6, 1), (7, 0), (5, 3), (6, 2), (7, 1)]

SUPERSCRIPT = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")
SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def _signed(q):
    return f"{int(q):+d}".replace("-", "−")


class FragmentError(Exception):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


def d_count(symbol, charge):
    """Formal dⁿ of a d-block metal with this (oxidation-state) charge, or None."""
    if symbol not in D_BLOCK:
        return None
    n = D_BLOCK[symbol][0] - int(charge)
    return n if 0 <= n <= 10 else None


def charge_text(q):
    q = int(q)
    if q == 0:
        return ""
    return (f"{abs(q)}" if abs(q) > 1 else "") + ("+" if q > 0 else "−")


def ion_name(name, charge):
    """'Ti', 4 -> 'Ti⁴⁺' (plain text with Unicode superscripts)."""
    t = charge_text(charge).replace("−", "-")
    return name.translate(SUBSCRIPT) + t.translate(SUPERSCRIPT)


def name_html(name, charge):
    """'(CO)6', 0 -> '(CO)<sub>6</sub>'; 'F6', -6 -> 'F<sub>6</sub><sup>6−</sup>'."""
    import re
    out = re.sub(r"(\d+)", r"<sub>\1</sub>", name)
    t = charge_text(charge)
    return out + (f"<sup>{t}</sup>" if t else "")


def atom_config(symbol, charge, ecp_core=0):
    """Electrons per l (s, p, d, f) of a free atom / ion for the spherical SCF,
    after removing the ECP core. Returns (list of 4 ints, kind)."""
    Z = xyzio.Z_OF[symbol]
    n = Z - int(charge)
    if n < 0:
        raise FragmentError("bad_fragment_charge", tr(f"{symbol} の電荷 {_signed(charge)} では電子の数が負になります．",
                                                      f"With charge {_signed(charge)} the number of electrons of {symbol} is negative."))
    cfg = None
    kind = "aufbau"
    if symbol in D_BLOCK:
        nd = d_count(symbol, charge)
        if nd is not None:
            core = list(_D_CORE[D_BLOCK[symbol][1]])
            if sum(core) + nd == n:
                core[2] += nd
                cfg, kind = core, "ligand_field"
    if cfg is None:
        cfg = [0, 0, 0, 0]
        left = n
        for (_, l) in _MADELUNG:
            if left <= 0:
                break
            cap = 2 * (2 * l + 1)
            k = min(cap, left)
            if l < 4:
                cfg[l] += k
            left -= k
    if ecp_core:
        from pyscf.gto.ecp import core_configuration
        shells = core_configuration(int(ecp_core), atom_symbol=symbol)
        for l in range(4):
            cfg[l] -= 2 * (2 * l + 1) * int(shells[l])
        if min(cfg) < 0:
            raise FragmentError("bad_fragment_charge", tr(
                f"{symbol} の電荷 {_signed(charge)} は扱えません（ECP の内殻より電子が少なくなります）．",
                f"The charge {_signed(charge)} of {symbol} is not supported (fewer electrons than the core of the ECP)."))
    return cfg, kind


# ------------------------------------------------------ spherical atom SCF

def _ao_l(mol):
    from pyscf.scf.atom_hf import _angular_momentum_for_each_ao
    return np.asarray(_angular_momentum_for_each_ao(mol))


def make_spherical(mf, cfg):
    """Patch ``eig`` and ``get_occ`` of a one-atom RHF / RKS object (any hooks
    already applied): Fock averaged over m inside every l block, occupations
    fixed per l by ``cfg`` (lowest shells of each l first, the open shell
    fractional and equal over its 2l+1 orbitals)."""
    import scipy.linalg
    mol = mf.mol
    ao_l = _ao_l(mol)
    nao = mol.nao_nr()
    blocks = []      # (l, idx, nsh)
    for l in range(int(ao_l.max()) + 1 if nao else 0):
        idx = np.where(ao_l == l)[0]
        if len(idx):
            blocks.append((l, idx, len(idx) // (2 * l + 1)))
    for l in range(4):
        cap = sum(2 * (2 * l + 1) * nsh for ll, _, nsh in blocks if ll == l)
        if cfg[l] > cap + 1e-9:
            raise FragmentError("bad_basis", tr(f"{mol.atom_symbol(0)} の基底関数では電子配置を表せません．",
                                                f"The basis set of {mol.atom_symbol(0)} cannot describe its electron configuration."))

    def eig(f, s, overwrite=False, x=None):
        es, cs = [], []
        for l, idx, nsh in blocks:
            deg = 2 * l + 1
            f_l = np.einsum("piqi->pq", f[np.ix_(idx, idx)].reshape(nsh, deg, nsh, deg)) / deg
            s_l = np.einsum("piqi->pq", s[np.ix_(idx, idx)].reshape(nsh, deg, nsh, deg)) / deg
            e, c = scipy.linalg.eigh(f_l, s_l)
            es.append(np.repeat(e, deg))
            mo = np.zeros((nao, nsh, deg))
            for m in range(deg):
                mo[idx[m::deg], :, m] = c
            cs.append(mo.reshape(nao, nsh * deg))
        return np.hstack(es), np.hstack(cs)

    occ = []
    for l, idx, nsh in blocks:
        deg = 2 * l + 1
        left = float(cfg[l]) if l < 4 else 0.0
        o = np.zeros(nsh * deg)
        for k in range(nsh):
            take = min(2.0 * deg, left)
            o[k * deg:(k + 1) * deg] = take / deg
            left -= take
        occ.append(o)
    occ = np.hstack(occ) if occ else np.zeros(0)

    def get_occ(mo_energy=None, mo_coeff=None):
        return occ.copy()

    mf.eig = eig
    mf.get_occ = get_occ
    return mf


def _sort_by_energy(mf):
    order = np.argsort(np.asarray(mf.mo_energy), kind="stable")
    mf.mo_energy = np.asarray(mf.mo_energy)[order]
    mf.mo_coeff = np.asarray(mf.mo_coeff)[:, order]
    mf.mo_occ = np.asarray(mf.mo_occ)[order]


AVERAGE_TOL_HA = 1e-4      # orbitals closer than this share the electrons of a partly filled set


def _averaged_occ(nelec, tol=AVERAGE_TOL_HA):
    """``get_occ`` for a restricted closed-form SCF: aufbau, but the electrons of a partly
    filled degenerate set are spread equally over it (spin-averaged, as for atoms)."""
    def get_occ(mo_energy=None, mo_coeff=None):
        e = np.asarray(mo_energy, float)
        order = np.argsort(e, kind="stable")
        occ = np.zeros(len(e))
        left = float(nelec)
        k = 0
        while k < len(order) and left > 1e-12:
            j = k
            while j + 1 < len(order) and e[order[j + 1]] - e[order[k]] < tol:
                j += 1
            grp = order[k:j + 1]
            cap = 2.0 * len(grp)
            take = min(cap, left)
            occ[grp] = take / len(grp)
            left -= take
            k = j + 1
        return occ
    return get_occ


def _partial_set(mo_energy, mo_occ, tol=AVERAGE_TOL_HA):
    """(size, electrons) of the partly filled set at the Fermi level, or None."""
    e = np.asarray(mo_energy, float)
    o = np.asarray(mo_occ, float)
    part = np.where((o > 1e-8) & (o < 2 - 1e-8))[0]
    if not len(part):
        return None
    e0 = e[part].mean()
    grp = np.where(np.abs(e - e0) < tol)[0]
    return len(grp), float(o[grp].sum())


def _molecular_fragment(fsym, fx, frag, st, settings, emit):
    """SCF of a fragment of several atoms.

    First a restricted closed-form SCF with averaged occupation of a partly filled
    degenerate set (``_averaged_occ``): for a closed shell without such a set it is the
    ordinary RHF / RKS. If the set at the Fermi level is degenerate and partly filled
    (H₃ in NH₃ = N + H₃: a1'² e'¹; singlet O₂: πg²), that solution is kept: it keeps the
    symmetry of the fragment, so its levels, labels and the composition do not depend on
    the orientation (ROHF / a closed-shell RHF would fill one component and land on an
    orientation-dependent solution). Otherwise, with 2S > 0 (one singly occupied level that
    is not degenerate, or every orbital of the set singly occupied with 2S = their number),
    the ordinary ROHF / ROKS runs."""
    nel = xyzio.n_electrons(fsym, frag["charge"])
    st_avg = dict(st, spin=nel % 2)
    try:
        fmol = calc.build_mol(fsym, fx, st_avg)
    except calc.CalcError as e:
        raise FragmentError(e.code, e.message, e.detail)
    if settings["theory"] == "dft":
        from pyscf.dft import rks
        mf = rks.RKS(fmol)
        mf.xc = settings["xc"]
    else:
        from pyscf.scf import hf
        mf = hf.RHF(fmol)
    mf.verbose = 0
    for hook in list(calc.MF_HOOKS):
        mf = hook(mf, fmol, st)
    mf.get_occ = _averaged_occ(fmol.nelectron)   # valence electrons (ECP cores removed)
    mf.chkfile = None
    mf.max_cycle = 100
    mf.kernel()
    if not mf.converged:
        emit("log", text=f"fragment {xyzio.formula(fsym)}: SCF not converged, retry with level shift 0.3 / damping 0.3")
        dm = mf.make_rdm1()
        mf.level_shift = 0.3
        mf.damp = 0.3
        mf.max_cycle = 200
        mf.kernel(dm0=dm)
        mf.level_shift = 0
        mf.damp = 0
    _sort_by_energy(mf)
    ps = _partial_set(mf.mo_energy, mf.mo_occ)
    spin = int(frag["spin"])
    averaged = ps is not None and ps[0] > 1 and not (abs(ps[1] - ps[0]) < 1e-6 and spin == ps[0])
    if averaged or (spin == 0 and ps is None):
        info = {"averaged": {"orbitals": ps[0], "electrons": round(ps[1], 6)} if averaged else None}
        if averaged:
            info["averaged"].update(_ordinary_energy(fsym, fx, st, mf.e_tot, emit))
        return mf, fmol, info
    # ordinary ROHF / ROKS (or RHF when the averaged run did not converge to a closed shell)
    try:
        fmol = calc.build_mol(fsym, fx, st)
    except calc.CalcError as e:
        raise FragmentError(e.code, e.message, e.detail)
    mf = calc.make_mf(fmol, st)
    mf.chkfile = None
    quiet = (lambda t, **k: None if t in ("scf_iter", "stage") else emit(t, **k))
    calc.run_scf(mf, quiet, label=f"fragment {xyzio.formula(fsym)}")
    return mf, fmol, {"averaged": None}


def _method_name(mf):
    n = type(mf).__name__
    for k in ("ROKS", "UKS", "RKS", "ROHF", "UHF", "RHF"):
        if k in n:
            return k
    return n


def _ordinary_energy(fsym, fx, st, e_avg, emit):
    """Energy of the ordinary SCF (ROHF / ROKS, or RHF / RKS for 2S = 0) of the fragment with
    the entered spin, to state what the averaged occupation costs: {"e_ordinary_ha",
    "ordinary_method", "cost_ha"} (computed, never typed), or {} if it fails."""
    try:
        fmol = calc.build_mol(fsym, fx, st)
        mf = calc.make_mf(fmol, st)
        mf.chkfile = None
        quiet = (lambda t, **k: None if t in ("scf_iter", "stage", "log") else emit(t, **k))
        calc.run_scf(mf, quiet, label=f"fragment {xyzio.formula(fsym)} (ordinary SCF for comparison)")
        if not mf.converged:
            return {}
        # the ordinary SCF lands on an orientation-dependent local solution (H₃: −1.4379 or −1.4498 Ha);
        # follow the internal instabilities down to the lowest one (−1.4498 Ha in every orientation)
        for _ in range(5):
            try:
                mo, _, stable, _ = mf.stability(return_status=True)
            except Exception:   # noqa: BLE001 - no stability analysis for this object
                break
            if stable:
                break
            mf.kernel(dm0=mf.make_rdm1(mo, mf.mo_occ))
            if not mf.converged:
                return {}
        return {"e_ordinary_ha": float(mf.e_tot), "ordinary_method": _method_name(mf),
                "cost_ha": float(e_avg - mf.e_tot)}
    except Exception:   # noqa: BLE001 - the comparison is optional
        return {}


def fragment_settings(settings, charge, spin):
    st = dict(settings)
    st["charge"] = int(charge)
    st["spin"] = int(spin)
    st["method"] = "restricted"
    return st


def run_fragment(symbols, coords, frag, settings, emit=calc._noop):
    """SCF of one fragment. Returns a dict with mol, mf-like arrays, flags."""
    from pyscf import dft, scf as pscf
    atoms = frag["atoms"]
    fsym = [symbols[i] for i in atoms]
    fx = np.asarray(coords, float)[atoms]
    st = fragment_settings(settings, frag["charge"], frag["spin"])
    single = len(atoms) == 1
    t0 = time.perf_counter()
    if single:
        # spin-averaged spherical atom: the mole needs a spin of the right parity only
        nel = xyzio.n_electrons(fsym, frag["charge"])
        st_mol = dict(st, spin=nel % 2)
        try:
            fmol = calc.build_mol(fsym, fx, st_mol)
        except calc.CalcError as e:
            raise FragmentError(e.code, e.message, e.detail)
        cfg, cfg_kind = atom_config(fsym[0], frag["charge"], fmol.atom_nelec_core(0))
        if settings["theory"] == "dft":
            from pyscf.dft import rks
            mf = rks.RKS(fmol)
            mf.xc = settings["xc"]
        else:
            from pyscf.scf import hf
            mf = hf.RHF(fmol)
        mf.verbose = 0
        for hook in list(calc.MF_HOOKS):
            mf = hook(mf, fmol, st)
        make_spherical(mf, cfg)
        mf.chkfile = None   # no HDF5 checkpoint per cycle (fragments are not restarted)
        mf.max_cycle = 100
        mf.kernel()
        if not mf.converged:
            emit("log", text=f"fragment {''.join(fsym)}: spherical SCF not converged, retry with level shift 0.3 / damping 0.3")
            dm = mf.make_rdm1()
            mf.level_shift = 0.3
            mf.damp = 0.3
            mf.max_cycle = 200
            mf.kernel(dm0=dm)
            mf.level_shift = 0
            mf.damp = 0
        _sort_by_energy(mf)
        info = {"config": cfg, "config_kind": cfg_kind}
    else:
        mf, fmol, info = _molecular_fragment(fsym, fx, frag, st, settings, emit)
    dt = time.perf_counter() - t0
    emit("log", text=f"fragment {xyzio.formula(fsym)} (charge {frag['charge']}, 2S {frag['spin']}): "
                     f"E = {float(mf.e_tot):.10f} Ha, converged = {bool(mf.converged)}, {dt:.2f} s")
    return {"mol": fmol, "mo_coeff": np.asarray(mf.mo_coeff, float), "mo_energy": np.asarray(mf.mo_energy, float),
            "mo_occ": np.asarray(mf.mo_occ, float), "converged": bool(mf.converged), "e_tot": float(mf.e_tot),
            "single": single, "timing": dt, **info}


# ---------------------------------------------------------------- analysis

def ao_rows(mol, atoms):
    sl = mol.aoslice_by_atom()
    return np.concatenate([np.arange(sl[a, 2], sl[a, 3]) for a in atoms]) if atoms else np.zeros(0, int)


def embed(mol, atoms, C_frag):
    """Rows of C_frag (fragment AO order) placed at the AO rows of those atoms in mol."""
    rows = ao_rows(mol, atoms)
    C = np.zeros((mol.nao_nr(), C_frag.shape[1]))
    C[rows] = C_frag
    return C


def adapt_degenerate(e_ha, occ, C, F_mol, tol_ev=DEGENERATE_EV):
    """Rotate every degenerate set of fragment orbitals (equal energy and equal
    occupation) so that it diagonalises the molecule's Fock matrix inside the set."""
    e = np.asarray(e_ha) * HARTREE_TO_EV
    C = C.copy()
    i = 0
    n = len(e)
    while i < n:
        j = i
        while j + 1 < n and abs(e[j + 1] - e[i]) < tol_ev and abs(occ[j + 1] - occ[i]) < 1e-8:
            j += 1
        if j > i:
            blk = slice(i, j + 1)
            h = C[:, blk].T @ F_mol @ C[:, blk]
            _, U = np.linalg.eigh(0.5 * (h + h.T))
            C[:, blk] = C[:, blk] @ U
        i = j + 1
    return C


def composition(S, C_mol, blocks):
    """X, W for the embedded fragment blocks [C_A, C_B, ...] (AO space of the molecule)."""
    CF = np.hstack(blocks)
    if CF.shape[0] != CF.shape[1]:
        raise FragmentError("bad_fragment", tr("フラグメントの基底関数の数が分子と合いません．",
                                               "The number of basis functions of the fragments does not match the molecule."))
    X = np.linalg.solve(CF, C_mol)
    SF = CF.T @ S @ CF
    W = X * (SF @ X)
    return X, W, CF


def atomic_labels(fmol, C, ecp_core=0):
    """'1s', '2p', '3d', … for the orbitals of a one-atom fragment (by l weight)."""
    S = fmol.intor_symmetric("int1e_ovlp")
    ao_l = _ao_l(fmol)
    SC = S @ C
    names = "spdfghi"
    shells = [0, 0, 0, 0, 0, 0, 0]
    if ecp_core:
        from pyscf.gto.ecp import core_configuration
        cc = core_configuration(int(ecp_core), atom_symbol=fmol.atom_pure_symbol(0))
        shells[:4] = [int(x) for x in cc]
    out = []
    count = {}
    for i in range(C.shape[1]):
        pop = C[:, i] * SC[:, i]
        w = {l: float(pop[ao_l == l].sum()) for l in set(ao_l.tolist())}
        l = max(w, key=w.get)
        if w[l] < symmetry.ORBITAL_WEIGHT_MIN:
            out.append("")
            continue
        k = count.get(l, 0)
        count[l] = k + 1
        out.append(f"{l + 1 + shells[l] + k // (2 * l + 1)}{names[l]}")
    return out


def label_html(label):
    """'1t2g' -> '1t<sub>2g</sub>'."""
    import re
    if not label:
        return ""
    m = re.match(r"^(\d*)(.*)$", label)
    return m.group(1) + symmetry.irrep_html(m.group(2))


def level_groups(orbs):
    """Levels of a list of orbitals in energy order: equal energy (2e-3 eV) and equal label irrep."""
    out = []
    for o in orbs:
        last = out[-1] if out else None
        if last and abs(o["energy_ev"] - last["_e"]) < DEGENERATE_EV and o["irrep"] == last["irrep"]:
            last["orbitals"].append(o["index"])
            last["electrons"] += o["occupation"]
            continue
        out.append({"label": o["label"], "label_html": o["label_html"], "irrep": o["irrep"],
                    "energy_ev": o["energy_ev"], "energy_ha": o["energy_ha"], "electrons": o["occupation"],
                    "orbitals": [o["index"]], "_e": o["energy_ev"]})
    for lv in out:
        lv.pop("_e")
        lv["degeneracy"] = len(lv["orbitals"])
        el = lv["electrons"]
        lv["electrons"] = int(round(el)) if abs(el - round(el)) < 1e-6 else round(float(el), 6)
    return out


def fragment_name(symbols, atoms, coords=None):
    """Display name of a fragment: one atom -> 'Ti'; ligands -> '(CO)6', 'F6', 'Cl4(NH3)2'."""
    fs = [symbols[i] for i in atoms]
    if len(fs) == 1:
        return fs[0]
    if coords is None:
        return xyzio.display_formula(fs)
    comps = components(symbols, coords, atoms)
    counts = {}
    order = []
    for c in comps:
        f = xyzio.display_formula([symbols[i] for i in c])
        if f not in counts:
            order.append(f)
            counts[f] = 0
        counts[f] += 1
    if len(order) > 4:
        return xyzio.display_formula(fs)
    parts = []
    for f in order:
        n = counts[f]
        single_el = sum(ch.isupper() for ch in f) == 1 and not any(ch.isdigit() for ch in f)
        if n == 1:
            parts.append(f)
        elif single_el:
            parts.append(f"{f}{n}")
        else:
            parts.append(f"({f}){n}")
    return "".join(parts)


def components(symbols, coords, atoms):
    """Connected groups (covalent bonds, d ≤ xyzio.BOND_FACTOR (1.25) × the sum of covalent radii) among ``atoms`` only.
    (Not xyzio.bonds_and_angles: its nearest-neighbour fallback for an atom without bonds would join
    the four Cl⁻ of [PtCl4]2−, 3.28 Å apart, into one ligand.)"""
    atoms = list(atoms)
    sub = [symbols[i] for i in atoms]
    X = np.asarray(coords, float)[atoms]
    r = np.array([xyzio.COVALENT_RADII.get(e, 1.5) for e in sub])
    d = np.linalg.norm(X[:, None, :] - X[None, :, :], axis=2)
    bonds = [{"i": i, "j": j} for i in range(len(sub)) for j in range(i + 1, len(sub))
             if d[i, j] <= xyzio.BOND_FACTOR * (r[i] + r[j])]
    parent = list(range(len(atoms)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for b in bonds:
        ra, rb = find(b["i"]), find(b["j"])
        if ra != rb:
            parent[ra] = rb
    groups = {}
    for k in range(len(atoms)):
        groups.setdefault(find(k), []).append(atoms[k])
    return sorted(groups.values(), key=lambda g: g[0])


# ----------------------------------------------------------------- guesses

# Hill formula of a ligand -> (charge, name)
LIGAND_CHARGES = {
    "F": (-1, Text("フッ化物イオン", "fluoride")), "Cl": (-1, Text("塩化物イオン", "chloride")),
    "Br": (-1, Text("臭化物イオン", "bromide")), "I": (-1, Text("ヨウ化物イオン", "iodide")),
    "CN": (-1, Text("シアン化物イオン", "cyanide")), "HO": (-1, Text("水酸化物イオン", "hydroxide")),
    "O": (-2, Text("オキソ", "oxo")), "H": (-1, Text("ヒドリド", "hydride")),
    "CNS": (-1, Text("チオシアン酸イオン", "thiocyanate")), "NO2": (-1, Text("亜硝酸イオン", "nitrite")),
    "C5H5": (-1, Text("シクロペンタジエニド", "cyclopentadienide")),
    "C2O4": (-2, Text("シュウ酸イオン", "oxalate")),
    "H2O": (0, Text("水", "water")), "H3N": (0, Text("アンモニア", "ammonia")),
    "CO": (0, Text("一酸化炭素", "carbon monoxide")), "H3P": (0, Text("ホスフィン", "phosphine")),
    "N2": (0, Text("窒素", "dinitrogen")), "C2H8N2": (0, Text("エチレンジアミン", "ethylenediamine")),
    "C5H5N": (0, Text("ピリジン", "pyridine")),
}


def d_block_atoms(symbols):
    return [i for i, s in enumerate(symbols) if s in D_BLOCK]


def guess(symbols, coords, charge, spin):
    """Default fragments for the dialog. One d-block atom: metal + ligands, with
    ligand charges from simple rules (None = unknown: the student must enter it).
    Otherwise: the heaviest atom (first of them) + the rest."""
    n = len(symbols)
    metals = d_block_atoms(symbols)
    out = {"natoms": n, "charge": int(charge), "spin": int(spin), "metal": None, "ligands": [],
           "preset": "split", "fragments": None}
    if n < 2:
        return out
    if len(metals) == 1:
        m = metals[0]
        rest = [i for i in range(n) if i != m]
        ligs = []
        for comp in components(symbols, coords, rest):
            f = xyzio.formula([symbols[i] for i in comp])
            q, name = LIGAND_CHARGES.get(f, (None, ""))
            ligs.append({"atoms": comp, "formula": xyzio.display_formula([symbols[i] for i in comp]),
                         "hill": f, "charge": q, "name": str(name)})
        out["ligands"] = ligs
        known = all(l["charge"] is not None for l in ligs)
        qB = sum(l["charge"] for l in ligs) if known else 0
        qA = int(charge) - qB
        nA = xyzio.n_electrons([symbols[m]], qA)
        nB = xyzio.n_electrons([symbols[i] for i in rest], qB)
        sA = int(spin) if (nA - int(spin)) % 2 == 0 and int(spin) <= max(nA, 0) else max(nA, 0) % 2
        out["metal"] = {"index": m, "symbol": symbols[m], "group": D_BLOCK[symbols[m]][0],
                        "period": D_BLOCK[symbols[m]][1]}
        out["preset"] = "metal"
        out["charges_known"] = known
        out["fragments"] = [
            {"atoms": [m], "charge": qA, "spin": sA, "name": symbols[m], "d_count": d_count(symbols[m], qA) if known else None},
            {"atoms": rest, "charge": qB, "spin": max(nB, 0) % 2, "name": fragment_name(symbols, rest, coords)},
        ]
        return out
    z = [xyzio.Z_OF[s] for s in symbols]
    a = int(np.argmax(z))
    rest = [i for i in range(n) if i != a]
    nA = xyzio.n_electrons([symbols[a]], 0)
    nB = xyzio.n_electrons([symbols[i] for i in rest], int(charge))
    out["fragments"] = [
        {"atoms": [a], "charge": 0, "spin": nA % 2, "name": symbols[a]},
        {"atoms": rest, "charge": int(charge), "spin": max(nB, 0) % 2, "name": fragment_name(symbols, rest, coords)},
    ]
    return out


def check_fragments(symbols, settings, frags):
    """Normalise and check the fragment list (FragmentError with a message in the current language)."""
    n = len(symbols)
    if not isinstance(frags, list) or len(frags) != 2:
        raise FragmentError("bad_fragment", tr("フラグメントは 2 つ（A と B）指定してください．", "Give two fragments (A and B)."))
    out = []
    seen = set()
    for k, f in enumerate(frags):
        tag = "AB"[k]
        if not isinstance(f, dict):
            raise FragmentError("bad_fragment", tr(f"フラグメント {tag} の指定が正しくありません．", f"Fragment {tag} is not given correctly."))
        try:
            atoms = sorted(int(a) for a in f.get("atoms") or [])
            charge = int(f.get("charge", 0))
            spin = int(f.get("spin", 0))
            if float(f.get("charge", 0)) != charge or float(f.get("spin", 0)) != spin:
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise FragmentError("bad_fragment", tr(f"フラグメント {tag} の原子の番号，電荷，スピンは整数で指定してください．",
                                                   f"The atom indices, the charge and the spin of fragment {tag} must be integers."))
        if not atoms:
            raise FragmentError("bad_fragment", tr(f"フラグメント {tag} に原子がありません．原子を 1 個以上選んでください．",
                                                   f"Fragment {tag} has no atoms. Select at least 1 atom."))
        if any(a < 0 or a >= n for a in atoms):
            raise FragmentError("bad_fragment", tr(f"フラグメント {tag} の原子の番号が範囲外です．",
                                                   f"An atom index of fragment {tag} is out of range."))
        if len(set(atoms)) != len(atoms) or seen & set(atoms):
            raise FragmentError("bad_fragment", tr("同じ原子が 2 回（または A と B の両方に）選ばれています．",
                                                   "The same atom is selected twice (or in both A and B)."))
        seen |= set(atoms)
        fs = [symbols[i] for i in atoms]
        nel = xyzio.n_electrons(fs, charge)
        if nel <= 0:
            raise FragmentError("bad_fragment_charge",
                                tr(f"フラグメント {tag}（{xyzio.display_formula(fs)}）は電荷 {_signed(charge)} で電子が {nel} 個になります．電荷を見直してください．",
                                   f"With charge {_signed(charge)} the number of electrons of fragment {tag} "
                                   f"({xyzio.display_formula(fs)}) is {nel}. Check the charge."))
        if spin < 0 or (nel - spin) % 2 or spin > nel:
            par = tr("奇数なので 1, 3, …", "odd number (1, 3, …)") if nel % 2 else \
                tr("偶数なので 0, 2, …", "even number (0, 2, …)")
            raise FragmentError("bad_fragment_spin",
                                tr(f"フラグメント {tag}（{xyzio.display_formula(fs)}）の電子は {nel} 個です．スピン 2S は{par}にしてください．",
                                   f"Fragment {tag} ({xyzio.display_formula(fs)}) has {nel} {plural(nel, 'electron', 'electrons')}. "
                                   f"Spin 2S must be an {par}."))
        out.append({"atoms": atoms, "charge": charge, "spin": spin})
    if len(seen) != n:
        missing = sorted(set(range(n)) - seen)
        names = tr("，", ", ").join(f"{symbols[i]}{i + 1}" for i in missing[:6]) + (tr("，…", ", …") if len(missing) > 6 else "")
        raise FragmentError("bad_fragment", tr(f"どちらのフラグメントにも入っていない原子があります（{names}）．すべての原子を A か B に入れてください．",
                                               f"Some atoms are in neither fragment ({names}). Put every atom into A or B."))
    total = sum(f["charge"] for f in out)
    if total != int(settings["charge"]):
        raise FragmentError("bad_fragment_charge",
                            tr(f"フラグメントの電荷の合計（{_signed(total)}）が分子の電荷（{_signed(settings['charge'])}）と合いません．",
                               f"The sum of the fragment charges ({_signed(total)}) does not agree with the charge of the molecule "
                               f"({_signed(settings['charge'])})."))
    return out


# --------------------------------------------------------------------- run

def _mol_arrays(symbols, coords, settings, sym, given, emit):
    """Molecule MOs: the stored ones (``given``) or a new SCF. Returns (dict, scf_out or None)."""
    if given is not None:
        return given, None
    emit("stage", text=tr(f"分子全体の SCF 計算中…（{options.method_label(settings)}/{settings['basis']}）",
                          f"SCF calculation of the whole molecule… ({options.method_label(settings)}/{settings['basis']})"))
    if options.is_correlated(settings):
        # the orbitals are the Hartree-Fock ones: no correlation energy needed here
        mol = calc.build_mol(symbols, coords, settings)
        mf = calc.make_mf(mol, settings)
        t = calc.run_scf(mf, emit)
        res, arrays = calc.scf_result(mf, mol, settings, sym, t, emit)
        scf_out = None
    else:
        res, arrays, _, _ = calc.single_point(symbols, coords, settings, sym, emit)
        scf_out = {"scf": res, "arrays": arrays}
    ch = arrays["channels"][0]
    orbs = res["orbitals"][ch]
    given = {"mo_coeff": arrays["mo_coeff"][ch], "mo_energy": arrays["mo_energy"][ch],
             "mo_occ": arrays["mo_occ"][ch], "fock": arrays["fock"].get(ch),
             "labels": [o["label"] for o in orbs], "irreps": [o["irrep"] for o in orbs],
             "converged": res["converged"], "homo": res.get("homo"), "lumo": res.get("lumo")}
    return given, scf_out


def run(symbols, coords, settings, sym, frags, given=None, emit=calc._noop):
    """The whole analysis. Returns (result JSON, store arrays, scf_out or None)."""
    t0 = time.perf_counter()
    coords = np.asarray(coords, float)
    M, scf_out = _mol_arrays(symbols, coords, settings, sym, given, emit)
    mol = calc.build_mol(symbols, coords, settings)
    S = mol.intor_symmetric("int1e_ovlp")
    C = np.asarray(M["mo_coeff"], float)
    F = M.get("fock")
    if F is None:
        mf = calc.make_mf(mol, settings)
        dm = mf.make_rdm1(C, np.asarray(M["mo_occ"]))
        F = np.asarray(mf.get_fock(dm=dm), float)
    F = np.asarray(F, float)
    names = []
    fres = []
    for k, f in enumerate(frags):
        nm = fragment_name(symbols, f["atoms"], coords)
        names.append(nm)
        emit("stage", text=tr(f"フラグメント {'AB'[k]}（{ion_name(nm, f['charge'])}）の SCF 計算中…",
                              f"SCF calculation of fragment {'AB'[k]} ({ion_name(nm, f['charge'])})…"))
        emit("progress", fraction=0.2 + 0.6 * k / len(frags), text=tr(f"フラグメント {'AB'[k]}", f"Fragment {'AB'[k]}"))
        fres.append(run_fragment(symbols, coords, f, settings, emit))
    emit("stage", text=tr("分子軌道をフラグメント軌道で表しています…",
                          "Expressing the molecular orbitals in the fragment orbitals…"))
    blocks = []
    for f, r in zip(frags, fres):
        Ce = embed(mol, f["atoms"], r["mo_coeff"])
        Ce = adapt_degenerate(r["mo_energy"], r["mo_occ"], Ce, F)
        r["mo_coeff"] = Ce[ao_rows(mol, f["atoms"])]
        blocks.append(Ce)
    X, W, CF = composition(S, C, blocks)
    dev = float(np.abs(W.sum(0) - 1).max())
    emit("log", text=f"fragment composition: max |sum_f W_fi - 1| = {dev:.2e}")
    notes = []
    frag_json = []
    offset = 0
    W_frag = []
    for k, (f, r, Ce) in enumerate(zip(frags, fres, blocks)):
        irr, lab, note = symmetry.mo_labels(mol, sym, Ce, r["mo_energy"])
        invariant = _invariant(coords, symbols, sym, f["atoms"])
        if not invariant:
            irr, lab = [""] * len(irr), [""] * len(lab)
        atomic = atomic_labels(r["mol"], r["mo_coeff"], r["mol"].atom_nelec_core(0)) if r["single"] else None
        e = r["mo_energy"]
        orbs = []
        for j in range(len(e)):
            orbs.append({"index": j + 1, "energy_ev": float(e[j] * HARTREE_TO_EV), "energy_ha": float(e[j]),
                         "occupation": round(float(r["mo_occ"][j]), 6), "irrep": irr[j], "label": lab[j],
                         "label_html": label_html(lab[j]), "atomic": atomic[j] if atomic else ""})
        nfo = len(e)
        W_frag.append(W[offset:offset + nfo].sum(0))
        offset += nfo
        nm = names[k]
        occd = np.where(r["mo_occ"] > 1e-6)[0]
        virt = np.where(r["mo_occ"] <= 1e-6)[0]
        entry = {
            "key": "AB"[k], "name": nm, "label": ion_name(nm, f["charge"]), "name_html": name_html(nm, f["charge"]),
            "formula": xyzio.formula([symbols[i] for i in f["atoms"]]), "atoms": list(f["atoms"]),
            "charge": f["charge"], "spin": f["spin"], "nelec": int(round(float(r["mo_occ"].sum()))),
            "single_atom": r["single"], "spherical": r["single"], "converged": r["converged"],
            "rough": not r["converged"], "e_tot_ha": r["e_tot"], "e_tot_ev": r["e_tot"] * HARTREE_TO_EV,
            "symmetric": invariant, "timing_s": round(r["timing"], 3),
            "homo_ev": float(e[occd].max() * HARTREE_TO_EV) if len(occd) else None,
            "lumo_ev": float(e[virt].min() * HARTREE_TO_EV) if len(virt) else None,
            "orbitals": orbs, "levels": level_groups(orbs),
        }
        entry["averaged"] = r.get("averaged")
        if r["single"]:
            entry["config"] = r["config"]
            entry["config_kind"] = r["config_kind"]
            sym0 = symbols[f["atoms"][0]]
            if sym0 in D_BLOCK:
                entry["d_count"] = d_count(sym0, f["charge"])
                if entry["d_count"] is None:
                    notes.append(tr(f"{entry['label']} は d 電子の数が 0〜10 の範囲に入りません（ありえない酸化数です）．"
                                    "分子全体の電荷（左の「電荷」）とフラグメントの電荷を確かめてください．"
                                    "この結果の d 軌道は配位子場の意味をもちません．",
                                    f"The number of d electrons of {entry['label']} is not between 0 and 10 (an impossible "
                                    "oxidation state). Check the charge of the whole molecule (\"Charge\" on the left) and the "
                                    "charges of the fragments. The d orbitals of this result have no meaning for the ligand field."))
        if r.get("averaged"):
            av = r["averaged"]
            lab = next((o["label"] for o in orbs if 1e-8 < o["occupation"] < 2 - 1e-8 and o["label"]), "")
            bare = lab[1:] if lab[:1].isdigit() else lab
            cost = av.get("cost_ha")
            if cost is not None and cost > 0:
                energy = tr(f"この平均した占有は 1 つの状態ではなく配置の平均なので，フラグメントの全エネルギーは，"
                            f"同じスピン（2S = {f['spin']}）のふつうの {av['ordinary_method']} の解より "
                            f"{cost:.2f} Hartree（{cost * HARTREE_TO_EV:.1f} eV）高くなっています．",
                            f" These averaged occupations are not one state but an average over configurations, so the total "
                            f"energy of the fragment is {cost:.2f} Hartree ({cost * HARTREE_TO_EV:.1f} eV) higher than that of the "
                            f"ordinary {av['ordinary_method']} solution with the same spin (2S = {f['spin']}).")
            elif cost is not None:
                energy = tr(f"この平均した占有は 1 つの状態ではなく配置の平均です（同じスピンのふつうの "
                            f"{av['ordinary_method']} の解との全エネルギーの差は {cost:+.2f} Hartree）．",
                            f" These averaged occupations are not one state but an average over configurations (difference in "
                            f"total energy from the ordinary {av['ordinary_method']} solution with the same spin: "
                            f"{cost:+.2f} Hartree).")
            else:
                energy = tr("この平均した占有は 1 つの状態ではなく配置の平均なので，フラグメントの全エネルギーは"
                            "いちばん低い状態より高めになります（比べるためのふつうの SCF は収束しませんでした）．",
                            " These averaged occupations are not one state but an average over configurations, so the total "
                            "energy of the fragment is higher than that of its lowest state (the ordinary SCF for the "
                            "comparison did not converge).")
            notes.append(tr(f"フラグメント {'AB'[k]}（{entry['label']}）は，縮退した準位{f'（{bare}）' if bare else ''}"
                            f"が一部だけ埋まる（{av['orbitals']} 個の軌道に {av['electrons']:g} 個の電子）ので，"
                            "その電子を均等に分けた（スピンも平均した）占有で計算しました．"
                            "1 つの成分だけを埋めると対称性が壊れ，分子の向きによって結果が変わるためです"
                            f"（入力したスピン 2S = {f['spin']} は電子の数の偶奇の確認にだけ使います）．",
                            f"Fragment {'AB'[k]} ({entry['label']}) has a partly filled degenerate level{f' ({bare})' if bare else ''} "
                            f"({av['electrons']:g} {plural(av['electrons'], 'electron', 'electrons')} in {av['orbitals']} orbitals), so it "
                            "was calculated with these electrons spread evenly over the orbitals (and averaged over the spin). "
                            "If only one component were filled, the symmetry would be broken and the result would depend on the "
                            f"orientation of the molecule (the spin you entered, 2S = {f['spin']}, is used only to check whether the "
                            "number of electrons is even or odd).") + energy)
        frag_json.append(entry)
        if note:
            notes.append(tr(f"フラグメント {'AB'[k]}: {note}", f"Fragment {'AB'[k]}: {note}"))
        if not r["converged"]:
            notes.append(tr(f"フラグメント {'AB'[k]}（{entry['label']}）の SCF は収束しませんでした．軌道エネルギーは目安です"
                            f"（分子軌道の組成は収束に関係なく正確です）．",
                            f"The SCF of fragment {'AB'[k]} ({entry['label']}) did not converge. Its orbital energies are only "
                            "a rough guide (the composition of the molecular orbitals is exact whether or not it converged)."))
        if not invariant:
            notes.append(tr(f"フラグメント {'AB'[k]}（{entry['label']}）は分子の対称操作で自分自身に移らないため，"
                            f"分子の点群のラベルをつけられません（番号で表示します）．",
                            f"The symmetry operations of the molecule do not map fragment {'AB'[k]} ({entry['label']}) onto itself, "
                            "so its orbitals cannot have labels of the point group of the molecule (they are shown by number)."))
        if r["single"]:
            notes.append(tr(f"フラグメント {'AB'[k]}（{entry['label']}）は 1 原子なので，球対称に平均した電子配置"
                            f"（スピンを平均した分数占有）で計算しました．",
                            f"Fragment {'AB'[k]} ({entry['label']}) is a single atom, so it was calculated with a spherically "
                            "averaged electron configuration (fractional occupations, averaged over the spin)."))
    # molecule
    e = np.asarray(M["mo_energy"], float)
    occ = np.asarray(M["mo_occ"], float)
    labels = M.get("labels") or [""] * len(e)
    irreps = M.get("irreps") or [""] * len(e)
    mol_orbs = []
    for i in range(len(e)):
        mol_orbs.append({"index": i + 1, "energy_ev": float(e[i] * HARTREE_TO_EV), "energy_ha": float(e[i]),
                         "occupation": round(float(occ[i]), 6), "irrep": irreps[i], "label": labels[i],
                         "label_html": label_html(labels[i]), "atomic": "",
                         "fragment_weights": [round(float(w[i]), 6) for w in W_frag]})
    links = []
    off = 0
    for k, r in enumerate(fres):
        nfo = len(r["mo_energy"])
        Wk = W[off:off + nfo]
        jj, ii = np.where(Wk >= LINK_MIN)
        for j, i in zip(jj.tolist(), ii.tolist()):
            links.append({"mo": i + 1, "fragment": k, "orbital": j + 1, "weight": round(float(Wk[j, i]), 5)})
        off += nfo
    links.sort(key=lambda l: (l["mo"], -l["weight"]))
    occd = np.where(occ > 1e-6)[0]
    virt = np.where(occ <= 1e-6)[0]
    homo = {"index": int(occd[np.argmax(e[occd])]) + 1, "energy_ev": float(e[occd].max() * HARTREE_TO_EV)} if len(occd) else None
    lumo = {"index": int(virt[np.argmin(e[virt])]) + 1, "energy_ev": float(e[virt].min() * HARTREE_TO_EV)} if len(virt) else None
    # display shift of a charged fragment's column (the bare ion / the ligand cage alone lie
    # tens of eV away from the molecule's levels): weighted mean of ε(MO) − ε(FO) over the
    # links of the molecule's valence levels
    lo_w = (homo["energy_ev"] - 30.0) if homo else -np.inf
    hi_w = (lumo["energy_ev"] + 10.0) if lumo else np.inf
    for k, entry in enumerate(frag_json):
        sh = 0.0
        if entry["charge"] != 0:
            # which fragment orbitals set the shift: the valence d (five lowest d) of a metal ion,
            # otherwise the occupied orbitals (the ligands' donor levels)
            fos = entry["orbitals"]
            if entry["single_atom"] and entry.get("d_count") is not None:
                dl = sorted((o for o in fos if o["atomic"].endswith("d")), key=lambda o: o["energy_ev"])[:5]
                use = {o["index"] for o in dl}
            else:
                use = {o["index"] for o in fos if o["occupation"] > 1e-6}
            num = den = 0.0
            for l in links:
                if l["fragment"] != k or l["weight"] < 0.1 or l["orbital"] not in use:
                    continue
                em = mol_orbs[l["mo"] - 1]["energy_ev"]
                if not lo_w <= em <= hi_w:
                    continue
                num += l["weight"] * (em - entry["orbitals"][l["orbital"] - 1]["energy_ev"])
                den += l["weight"]
            if den > 0:
                sh = round(num / den, 1)
        entry["display_shift_ev"] = sh
    if any(abs(f["display_shift_ev"]) >= 0.5 for f in frag_json):
        big = [f for f in frag_json if abs(f["display_shift_ev"]) >= 0.5]
        names = tr("，", ", ").join(tr(f"{f['label']} は {f['display_shift_ev']:+.1f} eV",
                                      f"{f['label']} by {f['display_shift_ev']:+.1f} eV").replace("-", "−") for f in big)
        notes.append(tr("電荷をもつフラグメントだけの軌道エネルギーは，分子の中の値から大きくずれています．"
                        "裸の金属イオン（陽イオン）は，周りの配位子の負の電荷がつくる電場がないので，分子の中より数十 eV も深くなり，"
                        "配位子だけの陰イオンは逆に上に上がります．比べられるのは組成（線）で，絶対的な位置ではありません．"
                        f"図では，フラグメントの列をずらして，金属イオンは d 軌道，配位子は占有軌道が，それらが入る分子軌道の近くに来るように並べています（{names}）．"
                        "「絶対エネルギー」にすると，ずらさない値で表示します．",
                        "The orbital energies of a charged fragment alone are far from the values in the molecule. A bare metal ion "
                        "(cation) lacks the electric field of the negative charges of the surrounding ligands, so its levels lie "
                        "tens of eV deeper than in the molecule; the levels of the ligand anions alone are shifted up instead. What "
                        "can be compared is the composition (the lines), not the absolute position. In the diagram the columns of "
                        "the fragments are shifted so that the d orbitals of the metal ion and the occupied orbitals of the ligands "
                        f"lie near the molecular orbitals they contribute to ({names}). Choose \"Absolute energies\" to show the "
                        "unshifted values."))
    # gross weights outside 0..1
    over = float(W.max()) > 1.0 + 1e-3
    under = float(W.min()) < -1e-3
    if over or under:
        what = tr("100 % を超える重みや負の重み", "weights above 100 % and negative weights") if (over and under) else \
            tr("100 % を超える重み", "weights above 100 %") if over else tr("負の重み", "negative weights")
        notes.append(tr(f"組成の重みは Mulliken 型の割合（重なりの部分を 2 つの軌道で半分ずつ分ける）です．"
                        f"フラグメントの軌道どうしは直交していないので，この結果には，{what}があります"
                        "（とくに広がった空軌道）．どの分子軌道でも，全部を足すと 100 % になります．",
                        "The weights of the composition are Mulliken-type shares (the overlap part is divided equally between the two "
                        f"orbitals). The orbitals of the two fragments are not orthogonal to each other, so this result contains {what} "
                        "(especially for diffuse virtual orbitals). For every molecular orbital all weights add up to 100 %."))
    if sym and sym.get("kind") not in ("c1", "atom", "linear", "no_table", None) and symmetry.table_info(sym) is None:
        pgn = sym.get("schoenflies") or "?"
        notes.append(tr(f"点群 {pgn} には軌道のラベルの表がありません（このアプリの制限です）．"
                        "フラグメント軌道は番号（#21 など），分子軌道は MO 番号で示します．",
                        f"There is no table of orbital labels for the point group {pgn} (a limitation of this app). Fragment "
                        "orbitals are shown by number (such as #21) and molecular orbitals by MO number."))
    if settings["charge"] < 0 and homo and homo["energy_ev"] > 0:
        notes.append(tr(f"この分子は電荷 {_signed(settings['charge'])} の陰イオンなので，気相では軌道エネルギーが全体に上にずれ，"
                        f"HOMO が {homo['energy_ev']:+.2f} eV と正になっています．",
                        f"This molecule is an anion with charge {_signed(settings['charge'])}, so in the gas phase all orbital energies "
                        f"are shifted up, and the energy of the HOMO is positive ({homo['energy_ev']:+.2f} eV)."))
    if options.is_correlated(settings):
        notes.append(tr("MP2 / CCSD では軌道は Hartree–Fock のものです．フラグメントも HF で計算しました．",
                        "With MP2 / CCSD the orbitals are the Hartree-Fock ones. The fragments were also calculated with HF."))
    res = {
        "settings": dict(settings), "method_label": options.method_label(settings),
        "fragments": frag_json,
        "molecule": {"name": molecule_name(symbols, coords, settings["charge"]), "orbitals": mol_orbs, "levels": level_groups(mol_orbs),
                     "converged": bool(M.get("converged", True)), "e_tot_ev": None},
        "links": links, "link_min": LINK_MIN,
        "homo": homo, "lumo": lumo,
        "sum_rule_max_dev": dev,
        "notes": notes,
        "timing_s": round(time.perf_counter() - t0, 3),
    }
    store = {"W": W, "C_mol": C, "C_frag": [b for b in blocks], "nfo": [len(r["mo_energy"]) for r in fres],
             "settings": dict(settings), "mo_energy": e.copy(), "atoms": [list(f["atoms"]) for f in frags]}
    emit("progress", fraction=1.0, text=tr("完了", "Done"))
    return res, store, scf_out


def molecule_name(symbols, coords, charge):
    """'[TiF₆]²⁻', 'Cr(CO)₆', 'H₂O': the metal first for a complex with one d-block atom."""
    metals = d_block_atoms(symbols)
    if len(metals) == 1 and len(symbols) > 1:
        m = metals[0]
        name = symbols[m] + fragment_name(symbols, [i for i in range(len(symbols)) if i != m], coords)
        return f"[{name.translate(SUBSCRIPT)}]" + charge_text(charge).replace("−", "-").translate(SUPERSCRIPT) \
            if int(charge) else name.translate(SUBSCRIPT)
    return ion_name(xyzio.display_formula(symbols), charge)


def _invariant(coords, symbols, sym, atoms):
    """True when every operation of the point group maps the fragment's atoms onto themselves."""
    kind = sym.get("kind") if sym else None
    if kind in ("c1", "atom", None):
        return True
    ops = sym.get("ops") or []
    if kind == "linear":
        # rotations about z keep every atom; the inversion (D∞h) may swap atoms
        ops = [np.diag([-1.0, -1.0, -1.0])] if sym.get("centro") else []
    ptol = 1e-3 if sym.get("symmetrized") else max(2 * sym.get("tolerance", 0.1), 1e-3)
    A = set(atoms)
    for R in ops:
        perm = symmetry.atom_permutation(np.asarray(coords, float), list(symbols), np.asarray(R, float), ptol)
        if perm is None:
            return False
        if any((perm[j] in A) != (j in A) for j in range(len(symbols))):
            return False
    return True


# ------------------------------------------------------------------- CSV

def csv_text(res):
    def q(s):
        s = str(s)
        return '"' + s.replace('"', '""') + '"' if any(c in s for c in ',"\n') else s

    fr = res["fragments"]
    head = ["column", "index", "label", "energy_eV", "energy_Ha", "occupation"] + \
           [f"weight_{f['key']}({f['label']})" for f in fr] + ["composition (>= 1 %)"]
    lines = [",".join(q(h) for h in head)]
    by_mo = {}
    for l in res["links"]:
        by_mo.setdefault(l["mo"], []).append(l)
    for o in res["molecule"]["orbitals"]:
        comp = []
        for l in sorted(by_mo.get(o["index"], []), key=lambda x: -x["weight"]):
            f = fr[l["fragment"]]
            fo = f["orbitals"][l["orbital"] - 1]
            name = fo["label"] or fo["atomic"] or f"#{fo['index']}"
            if fo["atomic"] and fo["label"]:
                name = f"{fo['atomic']}({fo['label']})"
            comp.append(f"{f['label']} {name} {100 * l['weight']:.1f}%")
        lines.append(",".join(q(x) for x in (["M", o["index"], o["label"], f"{o['energy_ev']:.6f}", f"{o['energy_ha']:.8f}",
                                               f"{o['occupation']:g}"] + [f"{w:.5f}" for w in o["fragment_weights"]] +
                                              [" + ".join(comp)])))
    for f in fr:
        for o in f["orbitals"]:
            lab = o["label"] if not o["atomic"] else (f"{o['atomic']}({o['label']})" if o["label"] else o["atomic"])
            lines.append(",".join(q(x) for x in ([f["key"], o["index"], lab, f"{o['energy_ev']:.6f}", f"{o['energy_ha']:.8f}",
                                                  f"{o['occupation']:g}"] + [""] * len(fr) + [""])))
    return "\n".join(lines) + "\n"
