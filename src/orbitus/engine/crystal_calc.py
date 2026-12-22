"""Periodic SCF and band structure of a crystal (OrbiTUS 0.3, stage SF) with PySCF PBC.

Recipe (scout report ``pbc_report.md``, binding): KRKS (LDA or PBE), GTH
pseudopotentials with Gaussian GTH basis sets, FFTDF (never GDF), ``ke_cutoff``
always set, Γ-centred Monkhorst–Pack mesh (one k point along vacuum
directions), Fermi smearing for metals, ``conv_tol`` 1e-8. Non-SCF bands at
arbitrary k come from the stored density matrices (one ``get_veff`` for all
band points). Every function here runs in a worker process (or, for the
cubes, in the server's HTTP thread); PySCF is imported inside.
"""

from __future__ import annotations

import os
import time

import numpy as np

from . import crystal_struct as cs
from ..i18n import Text, localize, plural, tr

HARTREE_TO_EV = 27.211386245988
BOHR = 0.52917721092
DEFAULT_SIGMA_EV = 0.2          # automatic smearing (Fermi–Dirac), as in the scout's metal runs
METAL_GAP_EV = 0.05             # mesh gap below this with smearing = metal
MAX_MEMORY_MB = 4000             # PySCF block-buffer size on a large machine
K_BATCH = 128                    # k points per get_veff call in bands_fock when batching is chosen
_k_batch = 0                     # 0 = all points in one call (set per job by use_k_batch)


def use_k_batch(n, emit=None):
    """Set the k-point plan of this worker (0 = one call; the server chooses it from the memory
    estimate, Fixes 4) and say in the log which plan runs."""
    global _k_batch
    _k_batch = int(n or 0)
    if emit is not None:
        emit("log", text=f"k plan: {'batched ' + str(_k_batch) if _k_batch else 'unbatched'}")
PYSCF_MEMORY_FRACTION = 0.2      # ... and at most this part of the physical memory (Fixes 3)
MEMORY_TEST_ENV = "ORBITUS_TEST_MEMORY_GB"   # tests only: pretend the machine has this much RAM


def physical_memory_gb():
    """Physical memory of this machine in GB (None if unknown).  ORBITUS_TEST_MEMORY_GB
    overrides it (tests only; the job workers inherit the environment)."""
    v = os.environ.get(MEMORY_TEST_ENV)
    if v:
        try:
            return float(v) if float(v) > 0 else None
        except ValueError:
            pass
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except (AttributeError, ValueError, OSError):
        pass
    try:                                     # Windows
        import ctypes

        class _MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = _MS()
        m.dwLength = ctypes.sizeof(_MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.ullTotalPhys / 1024 ** 3
    except Exception:  # noqa: BLE001
        pass
    return None


def max_memory_mb():
    """The rule for PySCF's max_memory in crystal jobs: 4000 MB, or 20 % of the RAM if that is less.
    The server's memory estimate (features/crystal.py) uses it; see cell_max_memory_mb."""
    phys = physical_memory_gb()
    if not phys:
        return MAX_MEMORY_MB
    return int(min(MAX_MEMORY_MB, max(1000, PYSCF_MEMORY_FRACTION * phys * 1024)))


def cell_max_memory_mb():
    """max_memory of the cells and rings that are really built: the rule above, but never more than
    the limit of this worker (safe mode, or little memory free at its start; sysinfo, 0.2.4).  Never
    above the value the server's estimate was made with, so the estimate stays an upper bound."""
    from .. import sysinfo
    return min(max_memory_mb(), sysinfo.max_memory_mb())


class CrystalCalcError(Exception):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


# ---------------------------------------------------------------- recipe

def recipe(prim, periodic, settings, source=None):
    """Everything needed to rebuild the cell and the mean field (picklable, plain lists).
    ``source`` = the cell as loaded (CrystOD's symmetry basis is rebuilt from it)."""
    syms = list(prim["symbols"])
    xc = settings.get("crystal_xc", "lda")
    family = settings.get("crystal_basis", "gth-szv")
    plan = cs.basis_plan(syms, family, xc)
    if plan is None:
        pp_plain = "gth-pbe" if xc == "pbe" else "gth-pade"
        bad = [el for el in sorted(set(syms))
               if not ((cs.basis_has(family, el) and cs.pseudo_valence(pp_plain, el))
                       or (cs.basis_has(f"{family}-molopt-sr", el) and cs.pseudo_valence("gth-pbe", el)))]
        raise CrystalCalcError("bad_basis", cs.missing_message(bad or sorted(set(syms)), family))
    ke = settings.get("ke_cutoff", "auto")
    ke = cs.auto_ke_cutoff(syms, plan) if ke in (None, "auto") else float(ke)
    n = int(settings.get("kmesh", 4))
    notes = []
    if sum(map(bool, periodic)) == 1:
        # a chain is cheap and needs many k (H chain: 4 k -> 56 mHa/atom, 16 k -> 2 mHa; Fixes 1, F1)
        n *= 4
        notes.append(tr(f"鎖では k 点を設定の 4 倍（{n} 個）にしました．",
                        f"For a chain, the number of k points was set to 4 times the chosen value ({n} points)."))
    kmesh = [n if p else 1 for p in periodic]
    ignored = [lab for key, lab in (("solvent", tr("溶媒", "solvent")), ("dispersion", tr("分散力補正", "dispersion-correction")))
               if str(settings.get(key, "none")) not in ("none", "None", "")]
    if ignored:
        notes.append(tr(f"{'と'.join(ignored)}の設定は分子用です．結晶の計算では使いません．",
                        f"The {' and '.join(ignored)} {plural(len(ignored), 'setting is', 'settings are')} for molecules and "
                        f"{plural(len(ignored), 'is', 'are')} not used for crystals."))
    if plan.get("upgraded"):
        up = plan["upgraded"]
        notes.append(tr("，".join(sorted(up)) + " は最小基底では価電子が基底関数をすべて埋めてしまい，空の軌道"
                        "（たとえば Mg の 3p）がありません．これでは金属や結合が正しく表せないので，この元素だけ "
                        + "，".join(f"{el}: {b}" for el, b in sorted(up.items())) + " を使いました．",
                        "For " + ", ".join(sorted(up)) + ", the valence electrons fill all functions of the minimal basis, and no "
                        "empty orbitals (such as 3p of Mg) are left. Metals and bonds cannot be described correctly in this way, "
                        "so a larger basis set was used for " + plural(len(up), "this element", "these elements") + " only ("
                        + ", ".join(f"{el}: {b}" for el, b in sorted(up.items())) + ")."))
    for el, txt in sorted((plan.get("large_core") or {}).items()):
        notes.append(tr(f"{txt}を使いました（基底 {plan['basis_map'][el]}）．内殻まで含む標準の擬ポテンシャルでは"
                        "鋭い関数のために平面波カットオフが 300 Ha 必要になり，ノートパソコンでは計算できないためです．",
                        f"This calculation used {txt} (basis set {plan['basis_map'][el]}). The standard pseudopotential, which also "
                        "treats core electrons as valence electrons, has sharp functions that need a plane-wave cutoff of 300 Ha "
                        "and cannot be calculated on a laptop."))
    if plan.get("full_shell"):
        notes.append(tr("，".join(plan["full_shell"]) + " は基底関数がすべて電子で埋まります（空のバンドがありません）．"
                        "より大きな基底がないため，このまま計算します．",
                        "For " + ", ".join(plan["full_shell"]) + ", the electrons fill all basis functions (there are no empty "
                        "bands). There is no larger basis set, so the calculation uses this one."))
    if plan["molopt"]:
        notes.append(tr(f"元素 {', '.join(sorted(set(syms)))} の一部には {family} がないため，"
                        f"{plan['basis']}（擬ポテンシャル gth-pbe）を使いました．",
                        f"{family} is not available for every element of this crystal ({', '.join(sorted(set(syms)))}), so "
                        f"{plan['basis']} (pseudopotential gth-pbe) was used."))
        if xc == "lda":
            notes.append(tr("この基底の擬ポテンシャルは PBE 用です（汎関数は LDA のまま）．",
                            "The pseudopotential of this basis set was made for PBE (the functional is still LDA)."))
    return {"lattice": np.asarray(prim["lattice"], float).tolist(), "frac": np.asarray(prim["frac"], float).tolist(),
            "symbols": syms, "basis": plan["basis"], "pseudo": plan["pseudo"], "molopt": plan["molopt"],
            "basis_map": plan.get("basis_map"), "upgraded": plan.get("upgraded") or {},
            "pseudo_map": plan.get("pseudo_map"), "large_core": localize(plan.get("large_core") or {}),
            "family": family, "xc": xc, "ke_cutoff": float(ke), "kmesh": kmesh, "periodic": list(map(bool, periodic)),
            "smearing": settings.get("smearing", "auto"), "notes": notes,
            "source": None if source is None else {"lattice": np.asarray(source["lattice"], float).tolist(),
                                                   "frac": np.asarray(source["frac"], float).tolist(),
                                                   "symbols": list(source["symbols"])}}


def build_cell(rc, verbose=0):
    from pyscf.pbc import gto
    L = np.asarray(rc["lattice"], float)
    cell = gto.Cell()
    cell.a = L
    cell.unit = "Angstrom"
    cell.atom = [(s, tuple(map(float, x))) for s, x in zip(rc["symbols"], np.asarray(rc["frac"], float) @ L)]
    cell.basis = rc.get("basis_map") or rc["basis"]
    cell.pseudo = rc.get("pseudo_map") or rc["pseudo"]
    cell.ke_cutoff = float(rc["ke_cutoff"])
    cell.verbose = verbose
    cell.max_memory = cell_max_memory_mb()
    cell.build()
    return cell


def make_mf(cell, kpts, xc, sigma_ev=0.0):
    from pyscf.pbc import dft
    mf = dft.KRKS(cell, kpts)
    mf.xc = "lda,vwn" if xc == "lda" else xc
    if sigma_ev and sigma_ev > 0:
        from pyscf.pbc.scf import addons
        mf = addons.smearing_(mf, sigma=sigma_ev / HARTREE_TO_EV, method="fermi")
    mf.conv_tol = 1e-8
    mf.init_guess = "minao"
    mf.verbose = 0
    return mf


GUESSES = ("minao", "atom", "1e")
GUESS_TEXT = {"minao": Text("minao（最小基底の原子密度）", "minao (atomic densities in a minimal basis)"),
              "atom": Text("atom（原子の SCF 密度）", "atom (SCF densities of the atoms)"),
              "1e": Text("1e（コア ハミルトニアン）", "1e (core Hamiltonian)")}


def initial_guess(mf):
    """(dm0, name): the first initial guess that PySCF can build for this cell (minao fails
    for Sc and Y with the molopt basis: Fixes 2, R2)."""
    last = None
    for key in GUESSES:
        try:
            dm = mf.get_init_guess(key=key)
            dm = np.asarray(dm)
            if np.all(np.isfinite(dm)):
                return dm, key
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise CrystalCalcError("calc_failed", tr(f"SCF の初期値（{', '.join(GUESSES)}）を作れませんでした: {type(last).__name__}",
                                            f"No initial guess for the SCF ({', '.join(GUESSES)}) could be made: {type(last).__name__}"))


def mean_field_from_store(rc, kpts_abs, dm):
    """A KRKS object of the stored SCF (no new SCF): enough for get_veff / get_bands."""
    cell = build_cell(rc)
    mf = make_mf(cell, np.asarray(kpts_abs, float), rc["xc"], 0.0)
    return cell, mf, np.asarray(dm)


def bands_fock(mf, kabs, dm, cell=None):
    """Non-SCF eigenpairs at the k points kabs (1/Bohr) from the stored density
    matrices: (e (nk, nmo) Ha, C [nk](nao, nmo), F (nk, nao, nao), S (nk, nao, nao)).
    Same as ``mf.get_bands`` but also returns F and S.  With a batch plan (use_k_batch) the points
    go through get_veff in batches: PySCF keeps arrays of (points x FFT grid) outside its
    max_memory blocks.  Batching is slower (one density per batch) and is chosen only when the
    unbatched job would not fit (Fixes 4).  The numbers do not depend on the plan."""
    from pyscf.pbc.scf import hf as pbchf
    cell = cell or mf.cell
    kabs = np.asarray(kabs, float).reshape(-1, 3)
    fock, s1e = [], []
    step = _k_batch or max(1, len(kabs))
    for i in range(0, len(kabs), step):
        kb = kabs[i:i + step]
        f = np.asarray(mf.get_hcore(cell, kb)) + np.asarray(mf.get_veff(cell, dm, kpts=mf.kpts, kpts_band=kb))
        fock.append(f.reshape(len(kb), f.shape[-2], f.shape[-1]))
        s1e.append(np.asarray(mf.get_ovlp(cell, kb)).reshape(len(kb), f.shape[-2], f.shape[-1]))
    fock = np.concatenate(fock)
    s1e = np.concatenate(s1e)
    e, c = pbchf.eigh_with_canonical_orth(fock, s1e)
    e = np.array([np.asarray(x).real for x in e])
    return e, [np.asarray(x) for x in c], fock, s1e


def real_at_trim(kfrac, F, S, tol=1e-6):
    """At a time-reversal-invariant k (2k integer) F(k), S(k) are real in the atomic
    gauge: diagonalize the real parts, so the eigenvectors are real (no complex mixing
    inside degenerate sets). Returns (e, C) or None when not applicable."""
    k2 = 2.0 * np.asarray(kfrac, float)
    if not np.allclose(k2, np.round(k2), atol=1e-8):
        return None
    if np.abs(F.imag).max() > tol or np.abs(S.imag).max() > tol:
        return None
    from scipy.linalg import eigh
    e, C = eigh(F.real, S.real)
    return e, C.astype(complex)


# ------------------------------------------------------------- occupations

def fermi_level(e_ha, weights, nelec, sigma_ha):
    """μ (Ha) with Σ_k w_k Σ_n 2 f((ε−μ)/σ) = N (Fermi–Dirac, as PySCF's 'fermi' smearing)."""
    e = np.asarray(e_ha, float)
    w = np.asarray(weights, float)[:, None]

    def count(mu):
        x = np.clip((e - mu) / sigma_ha, -200, 200)
        return float(np.sum(w * 2.0 / (np.exp(x) + 1.0)))
    lo, hi = float(e.min()) - 1.0, float(e.max()) + 1.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if count(mid) < nelec:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


FERMI_K_LENGTH = 46.0     # Å: n_i = round(46 Å / |a_i|) -> Al 16, Li 15, Al3Li 11, H chain 46


def fermi_mesh(lattice_ang, periodic):
    """Γ-centred mesh (per direction) for the Fermi level of a metal and its DOS: shrinks with the
    cell (Fixes 2, R4; 16 for Al as measured in Fixes 1)."""
    L = np.asarray(lattice_ang, float)
    return [int(min(48, max(4, round(FERMI_K_LENGTH / float(np.linalg.norm(L[i])))))) if p else 1
            for i, p in enumerate(periodic)]


def irreducible_kpts(lattice_ang, frac, symbols, mesh):
    """Irreducible points of a Γ-centred mesh with their weights (spglib, time reversal included):
    (kfrac (n, 3), weights summing to 1)."""
    import spglib
    from . import xyzio
    cellt = (np.asarray(lattice_ang, float), np.asarray(frac, float), [xyzio.Z_OF[s] for s in symbols])
    mapping, grid = spglib.get_ir_reciprocal_mesh(np.asarray(mesh, int), cellt, is_shift=[0, 0, 0], symprec=cs.SYMPREC)
    ir, counts = np.unique(np.asarray(mapping), return_counts=True)
    kfrac = np.asarray(grid, float)[ir] / np.asarray(mesh, float)
    return kfrac, counts / counts.sum()


def dense_fermi(mf, cell, dm, rc, sigma_ev, mesh=None):
    """Fermi level (eV, raw scale) of a metal on a dense non-SCF Γ-centred mesh (irreducible
    points with weights), with the same Fermi–Dirac smearing as the SCF.
    Returns (mu_ev, mesh, n_irreducible)."""
    mesh = list(mesh or fermi_mesh(rc["lattice"], rc["periodic"]))
    kfrac, w = irreducible_kpts(rc["lattice"], rc["frac"], rc["symbols"], mesh)
    e, _, _, _ = bands_fock(mf, cell.get_abs_kpts(kfrac), dm, cell)
    e = np.where(valid_mask(e), e, 1e3)
    mu = fermi_level(e, w, int(cell.nelectron), sigma_ev / HARTREE_TO_EV)
    return float(mu * HARTREE_TO_EV), mesh, int(len(kfrac))


def fermi_occ(e_ha, mu, sigma_ha):
    x = np.clip((np.asarray(e_ha, float) - mu) / sigma_ha, -200, 200)
    return 2.0 / (np.exp(x) + 1.0)


def basis_label(rc):
    up = dict(rc.get("upgraded") or {})
    for el in rc.get("large_core") or {}:
        up[el] = f"{rc['basis_map'][el]} / {rc['pseudo_map'][el]}"
    return rc["basis"].upper() + (tr("（" + "，".join(f"{el}: {b.upper()}" for el, b in sorted(up.items())) + "）",
                                     " (" + ", ".join(f"{el}: {b.upper()}" for el, b in sorted(up.items())) + ")") if up else "")


INVALID_EV = 1e3 * HARTREE_TO_EV        # PySCF marks removed (linearly dependent) directions with 1e30 Ha


def valid_mask(e_ha):
    """False for the eigenvalues PySCF puts on directions removed by canonical orthogonalisation."""
    return np.asarray(e_ha, float) < 1e3


def n_valid(e_ha):
    """Number of real bands at every k (the removed directions are padded at the end)."""
    return int(valid_mask(e_ha).sum(axis=1).min())


def band_edges(e_ev, nocc):
    """VBM, CBM and smallest direct gap over a set of k points (rows of e_ev).  With no empty
    band (nocc = number of bands) the CBM and the gaps are None."""
    e = np.asarray(e_ev, float)
    v = e[:, nocc - 1]
    c = e[:, nocc] if nocc < e.shape[1] else np.full(len(e), np.inf)
    c = np.where(c < INVALID_EV, c, np.inf)
    if not np.isfinite(c).any():
        iv = int(np.argmax(v))
        return {"vbm": float(v[iv]), "cbm": None, "iv": iv, "ic": None, "direct": None, "idir": None}
    iv = int(np.argmax(v))
    ic = int(np.argmin(c))
    d = c - v
    idir = int(np.argmin(d))
    return {"vbm": float(v[iv]), "cbm": float(c[ic]), "iv": iv, "ic": ic,
            "direct": float(d[idir]), "idir": idir}


# ------------------------------------------------------------------- SCF

NO_EMPTY_NOTE = Text("この基底には空のバンドがありません（価電子が基底関数をすべて埋めています）．"
                     "バンドギャップも伝導帯も求められず，金属かどうかも判断できません．"
                     "分極関数のある基底（GTH-DZVP）を選んでください．",
                     "There are no empty bands in this basis set (the valence electrons fill all basis functions). "
                     "Neither the band gap nor the conduction band can be found, and it cannot be decided whether the crystal is a "
                     "metal. Choose a basis set with polarization functions (GTH-DZVP).")


def special_points(prim, periodic, source=None):
    from . import crystal_sym
    sp, _ = crystal_sym.path_with_iso_names(prim, source, periodic, n_total=8)
    return sp["special"]


def run_scf(payload, emit):
    """Worker: the periodic SCF of step ①. Returns {"cscf": result, "arrays": {...}}."""
    import warnings
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    rc = payload["recipe"]
    emit("stage", text=tr("結晶の単位胞と基底関数を準備しています…", "Preparing the unit cell and the basis functions…"))
    cell = build_cell(rc)
    nelec = int(cell.nelectron)
    kpts = cell.make_kpts(rc["kmesh"])                    # Γ-centred MP mesh
    nk = len(kpts)
    emit("log", text=f"cell: {len(rc['symbols'])} atoms, nao {cell.nao_nr()}, nelectron {nelec}, mesh {list(map(int, cell.mesh))}, "
                     f"ke_cutoff {rc['ke_cutoff']} Ha, {rc['basis']}/{rc['pseudo']}, k mesh {rc['kmesh']} ({nk} points)")
    sm = rc.get("smearing", "auto")
    notes = list(rc.get("notes", []))
    if sm == "none":
        sigmas = [0.0]
    elif sm == "auto":
        # odd electron count, or only metallic elements (Al3Li, Mg): smear at once (Fixes 2, R4)
        sigmas = ([DEFAULT_SIGMA_EV] if nelec % 2 or all(cs.is_metal_element(e) for e in rc["symbols"])
                  else [0.0, DEFAULT_SIGMA_EV])
    else:
        sigmas = [float(sm)]
    if sm == "none" and nelec % 2:
        raise CrystalCalcError("odd_electrons", tr(f"単位胞の電子数が {nelec} 個（奇数）なので，スメアリングなしでは計算できません"
                                                   "（金属です）．スメアリングを「自動」にしてください．",
                                                   f"The unit cell has {nelec} {plural(nelec, 'electron', 'electrons')} (an odd number), so the "
                                                   "crystal is a metal and cannot be calculated without smearing. "
                                                   "Set the smearing to \"Automatic\"."))
    mf = None
    guess_used = None
    dm_guess = None
    no_empty = 2 * cell.nao_nr() <= nelec
    if no_empty and sm == "auto":
        sigmas = [0.0]                   # every band is filled: smearing changes nothing
    for attempt, sigma in enumerate(sigmas):
        mf = make_mf(cell, kpts, rc["xc"], sigma)
        if dm_guess is None:
            dm_guess, guess_used = initial_guess(mf)
            if guess_used != "minao":
                notes.append(tr(f"SCF の初期値に {GUESS_TEXT[guess_used]} を使いました（minao が作れないため）．",
                                f"The initial guess of the SCF was {GUESS_TEXT[guess_used]}, because minao could not be made."))
            emit("log", text=f"initial guess: {guess_used}")
        trial = sigma == 0.0 and len(sigmas) > 1
        if trial:
            mf.max_cycle = 40            # a metal does not converge without smearing: give up early
        cycles = []

        def cb(env, _c=cycles):
            cyc = int(env.get("cycle", len(_c))) + 1
            e = env.get("e_tot")
            _c.append(cyc)
            if e is not None:
                emit("scf_iter", cycle=cyc, e_tot_ha=float(e))
        mf.callback = cb
        txt = (tr("周期的 SCF 計算（KRKS）を実行中…", "Running the periodic SCF (KRKS)…") if not sigma
               else tr(f"周期的 SCF 計算（スメアリング σ = {sigma:g} eV）を実行中…",
                       f"Running the periodic SCF (smearing σ = {sigma:g} eV)…"))
        emit("stage", text=txt)
        mf.kernel(dm_guess)
        if not mf.converged and not trial:
            emit("log", text="SCF not converged: retry with damping 0.3, level shift 0.2")
            dm0 = mf.make_rdm1()
            mf2 = make_mf(cell, kpts, rc["xc"], sigma)
            mf2.callback = cb
            mf2.damp = 0.3
            mf2.level_shift = 0.2 if not sigma else 0.0
            mf2.max_cycle = 150
            mf2.kernel(dm0)
            mf = mf2
        if trial:
            e_ev = np.array([np.asarray(x).real for x in mf.mo_energy]) * HARTREE_TO_EV
            nocc = nelec // 2
            ed = band_edges(e_ev, nocc)
            gap = ed["cbm"] - ed["vbm"] if ed["cbm"] is not None else 99.0
            if mf.converged and gap > 0.1:
                break
            notes.append(tr("スメアリングなしでは収束しないか，バンドギャップがほとんどない（金属的）ため，"
                            f"フェルミ分布のスメアリング σ = {DEFAULT_SIGMA_EV:g} eV で計算し直しました．",
                            "Without smearing, the SCF did not converge or the band gap was almost zero (metallic), so the "
                            f"calculation was repeated with Fermi-Dirac smearing, σ = {DEFAULT_SIGMA_EV:g} eV."))
            emit("log", text=f"no smearing: converged={mf.converged}, mesh gap {gap:.3f} eV -> smearing {DEFAULT_SIGMA_EV} eV")
    sigma = float(getattr(mf, "sigma", 0.0) or 0.0) * HARTREE_TO_EV if hasattr(mf, "sigma") else 0.0
    t_scf = time.perf_counter() - t0
    emit("stage", text=tr("バンドの端，フェルミ準位，電荷を求めています…", "Finding the band edges, the Fermi level and the charges…"))
    kfrac = cell.get_scaled_kpts(kpts)
    e_ha = np.array([np.asarray(x).real for x in mf.mo_energy])
    C = np.array([np.asarray(x) for x in mf.mo_coeff])
    occ = np.array([np.asarray(x).real for x in mf.mo_occ])
    dm = np.asarray(mf.make_rdm1())
    S = np.asarray(cell.pbc_intor("int1e_ovlp", hermi=1, kpts=kpts))
    F = np.asarray(mf.get_fock())
    w = np.full(nk, 1.0 / nk)
    # special points of the path: VBM / CBM may lie there (non-SCF, cheap)
    prim = {"lattice": rc["lattice"], "frac": rc["frac"], "symbols": rc["symbols"]}
    try:
        spec = special_points(prim, rc["periodic"], rc.get("source"))
        sp_lab = list(spec.keys())
        sp_k = np.array([spec[k] for k in sp_lab])
        e_sp, _, _, _ = bands_fock(mf, cell.get_abs_kpts(sp_k), dm, cell)
    except Exception as exc:  # noqa: BLE001
        emit("log", text=f"special points skipped: {type(exc).__name__}: {exc}")
        sp_lab, sp_k, e_sp = [], np.zeros((0, 3)), np.zeros((0, e_ha.shape[1]))
    e_ev = e_ha * HARTREE_TO_EV
    metal = bool(sigma > 0 and nelec % 2 == 1)
    res_gap = {}
    nocc = nelec // 2
    allk = np.vstack([kfrac, sp_k]) if len(sp_k) else kfrac
    alle = np.vstack([e_ev, e_sp * HARTREE_TO_EV]) if len(sp_k) else e_ev
    names = [None] * len(kfrac) + sp_lab

    def named(i, band):
        """Index of the special point that is k point i (or, by symmetry, has the same edge energy); else i."""
        if i < len(kfrac) and len(sp_k):
            d = sp_k - allk[i]
            same = np.flatnonzero(np.abs(d - np.round(d)).max(axis=1) < 1e-6)
            if not len(same) and band is not None:
                same = np.flatnonzero(np.abs(alle[len(kfrac):, band] - alle[i, band]) < 1e-5)
            if len(same):
                return len(kfrac) + int(same[0])
        return i
    if not metal and nelec % 2 == 0 and band_edges(alle, nocc)["cbm"] is None:
        ed = band_edges(alle, nocc)
        ed["iv"] = named(ed["iv"], nocc - 1)
        res_gap = {"vbm_ev": ed["vbm"], "cbm_ev": None, "gap_ev": None, "direct_gap_ev": None,
                   "vbm_k": np.round(allk[ed["iv"]], 4).tolist(), "vbm_label": names[ed["iv"]],
                   "cbm_k": None, "cbm_label": None}
        notes.insert(0, str(NO_EMPTY_NOTE))
    elif not metal and nelec % 2 == 0:
        ed = band_edges(alle, nocc)
        gap = ed["cbm"] - ed["vbm"]
        ed["iv"], ed["ic"], ed["idir"] = named(ed["iv"], nocc - 1), named(ed["ic"], nocc), named(ed["idir"], None)
        if sigma > 0 and gap < METAL_GAP_EV:
            metal = True
        else:
            res_gap = {"vbm_ev": ed["vbm"], "cbm_ev": ed["cbm"], "gap_ev": max(0.0, gap),
                       "direct_gap_ev": ed["direct"],
                       "vbm_k": np.round(allk[ed["iv"]], 4).tolist(), "vbm_label": names[ed["iv"]],
                       "cbm_k": np.round(allk[ed["ic"]], 4).tolist(), "cbm_label": names[ed["ic"]],
                       "direct_k": np.round(allk[ed["idir"]], 4).tolist(), "direct_label": names[ed["idir"]]}
    if metal:
        sig = sigma if sigma > 0 else DEFAULT_SIGMA_EV
        mu = fermi_level(e_ha, w, nelec, sig / HARTREE_TO_EV) * HARTREE_TO_EV
        e_ref, e_ref_kind = mu, "fermi"
    else:
        mu = None
        e_ref, e_ref_kind = res_gap["vbm_ev"], "vbm"
    # Löwdin charges (populations of the occupied states on the SCF mesh)
    pops = np.zeros(cell.natm)
    ao_atom = np.array([cell.bas_atom(ib) for ib in range(cell.nbas) for _ in range(cell.ao_loc_nr()[ib + 1] - cell.ao_loc_nr()[ib])])
    for k in range(nk):
        sv, U = np.linalg.eigh(S[k])
        Sh = (U * np.sqrt(np.clip(sv, 0, None))) @ U.conj().T
        P = np.abs(Sh @ C[k]) ** 2                       # (nao, nmo)
        per_ao = P @ occ[k] / nk
        np.add.at(pops, ao_atom, per_ao)
    zval = [cs.pseudo_valence(cs.element_pseudo(rc, s), s) for s in rc["symbols"]]
    lowdin = [{"atom": i, "el": s, "valence": int(z), "population": round(float(p), 4), "charge": round(float(z - p), 4)}
              for i, (s, z, p) in enumerate(zip(rc["symbols"], zval, pops))]
    if not mf.converged:
        notes.insert(0, tr("SCF 計算が収束しませんでした．結果は参考程度にしてください．k 点や設定を変えて試してください．",
                           "The SCF did not converge. The results are only a rough guide. Try other k points or settings."))
    res = {
        "e_tot_ha": float(mf.e_tot), "e_tot_ev": float(mf.e_tot) * HARTREE_TO_EV,
        "e_per_atom_ev": float(mf.e_tot) * HARTREE_TO_EV / cell.natm,
        "converged": bool(mf.converged),
        "kmesh": list(map(int, rc["kmesh"])), "nk": nk, "nelectron": nelec, "nao": int(cell.nao_nr()),
        "natoms": int(cell.natm), "fft_mesh": list(map(int, cell.mesh)),
        "basis": rc["basis"], "pseudo": rc["pseudo"], "xc": rc["xc"], "ke_cutoff": rc["ke_cutoff"],
        "smearing_ev": round(sigma, 4) if sigma > 0 else None,
        "metal": metal, "fermi_ev": mu, "e_ref_ev": e_ref, "e_ref_kind": e_ref_kind,
        **res_gap,
        "searched": tr("SCF の k 点と Brillouin ゾーンの対称点", "k points of the SCF and symmetry points of the Brillouin zone"),
        "lowdin": lowdin,
        "method_label": f"KRKS {'LDA' if rc['xc'] == 'lda' else 'PBE'} / {basis_label(rc)} ({rc['pseudo'].upper()})",
        "basis_upgraded": dict(rc.get("upgraded") or {}), "init_guess": guess_used,
        "large_core": dict(rc.get("large_core") or {}),
        "no_empty_band": no_empty,
        "notes": notes,
        "timing_s": round(time.perf_counter() - t0, 2), "scf_s": round(t_scf, 2),
    }
    arrays = {"kpts_abs": np.asarray(kpts), "kfrac": np.asarray(kfrac), "dm": dm, "mo_energy": e_ha, "mo_coeff": C,
              "mo_occ": occ, "ovlp": S, "fock": F, "e_ref_ev": e_ref, "metal": metal,
              "sigma_ev": sigma if sigma > 0 else (DEFAULT_SIGMA_EV if metal else 0.0)}
    emit("log", text=f"E = {mf.e_tot:.8f} Ha, converged {mf.converged}, metal {metal}, E_ref {e_ref:.4f} eV ({e_ref_kind}), "
                     f"{res['timing_s']} s")
    return {"cscf": res, "arrays": arrays, "recipe": rc}


# ----------------------------------------------------------------- bands

def _path_position(kfrac, xs, ticks, i):
    """Human description of path point i: the special-point label or 'A–B の t' ('t of the way from A to B')."""
    for t in ticks:
        if t["i"] == i:
            return t["label"]
    prev = None
    for t in ticks:
        if t["i"] > i:
            if prev is None:
                return None
            span = t["x"] - prev["x"]
            frac = (xs[i] - prev["x"]) / span if span > 0 else 0.0
            a = prev["label"].split("|")[-1]
            b = t["label"].split("|")[0]
            return tr(f"{a}–{b} の {frac:.2f}", f"{frac:.2f} of the way from {a} to {b}")
        prev = t
    return None


def run_bands(payload, emit):
    """Worker: band structure along the seekpath path with irreps at the special points."""
    import warnings
    warnings.filterwarnings("ignore")
    from . import crystal_sym
    t0 = time.perf_counter()
    rc = payload["recipe"]
    A = payload["arrays"]
    use_k_batch(payload.get("k_batch"), emit)
    emit("stage", text=tr("SCF の結果から平均場を組み立てています…", "Rebuilding the mean field from the SCF result…"))
    cell, mf, dm = mean_field_from_store(rc, A["kpts_abs"], A["dm"])
    prim = {"lattice": rc["lattice"], "frac": rc["frac"], "symbols": rc["symbols"]}
    path, renamed = crystal_sym.path_with_iso_names(prim, rc.get("source"), rc["periodic"], n_total=90)
    kfrac = path["kfrac"]
    emit("stage", text=tr(f"バンド構造の経路上の {len(kfrac)} 点で固有値を計算しています…",
                          f"Calculating the eigenvalues at {len(kfrac)} points of the band path…"))
    e, C, F, S = bands_fock(mf, cell.get_abs_kpts(kfrac), dm, cell)
    emit("progress", fraction=0.5, text="")
    nelec = int(cell.nelectron)
    # directions removed as linearly dependent (1e30 Ha) are dropped: keep the bands that exist
    # at every path point (they are the highest ones; R3)
    nb_ok = n_valid(e)
    removed = e.shape[1] - nb_ok
    e = e[:, :nb_ok]
    C = [c[:, :nb_ok] for c in C]
    e_ev = e * HARTREE_TO_EV
    e_ref = float(A["e_ref_ev"])
    metal = bool(A["metal"])
    fermi = None
    if metal:
        # the Fermi level of the coarse SCF mesh can be off by ~1 eV: use a dense non-SCF mesh
        emit("stage", text=tr("金属のフェルミ準位を細かい k 点で求めています…",
                              "Finding the Fermi level of the metal on a fine k mesh…"))
        mu, fmesh, nir = dense_fermi(mf, cell, dm, rc, float(A["sigma_ev"]))
        fermi = {"fermi_ev": mu, "fermi_mesh": fmesh, "fermi_k_irreducible": nir, "fermi_scf_ev": e_ref, "fermi_shift_ev": mu - e_ref,
                 "sigma_ev": float(A["sigma_ev"])}
        e_ref = mu
    notes = []
    if removed:
        notes.append(tr(f"基底関数がほとんど一次従属なので，PySCF が {removed} 個の組み合わせを除きました"
                        "（いちばん上のバンドが減っています）．",
                        f"The basis functions are almost linearly dependent, so PySCF removed {removed} "
                        f"{plural(removed, 'combination', 'combinations')} (the highest bands are missing)."))
    if renamed:
        notes.append(tr("対称点の名前は，既約表現の名前（空間群の標準の設定）にそろえました（seekpath の名前: "
                        + "，".join(f"{a} → {b}" for a, b in sorted(renamed.items())) + "）．",
                        "The names of the symmetry points follow the names of the irreducible representations (standard setting of "
                        "the space group). Changed from the names of seekpath: "
                        + ", ".join(f"{a} → {b}" for a, b in sorted(renamed.items())) + "."))
    gap = {}
    if not metal:
        nocc = nelec // 2
        mesh_e = np.asarray(A["mo_energy"]) * HARTREE_TO_EV
        allk = np.vstack([kfrac, A["kfrac"]])
        alle = np.vstack([e_ev, mesh_e[:, :e_ev.shape[1]]])
        ed = band_edges(alle, nocc)
        npath = len(kfrac)

        def where(i):
            if i < npath:
                return _path_position(kfrac, path["x"], path["ticks"], i)
            # a mesh point that is also on the path (Γ, X, ...) is named by the path
            d = np.asarray(kfrac) - allk[i][None, :]
            hit = np.flatnonzero(np.abs(d - np.round(d)).max(axis=1) < 1e-6)
            if len(hit):
                return _path_position(kfrac, path["x"], path["ticks"], int(hit[0]))
            return tr("SCF の k 点 (", "SCF k point (") + ", ".join(f"{x:.2f}" for x in allk[i]) + ")"
        gap = {"vbm_ev": ed["vbm"] - e_ref, "vbm_k": np.round(allk[ed["iv"]], 4).tolist(), "vbm_where": where(ed["iv"]),
               "vbm_x": float(path["x"][ed["iv"]]) if ed["iv"] < npath else None, "nocc": nocc}
        if ed["cbm"] is None:
            gap.update({"cbm_ev": None, "gap_ev": None, "direct_gap_ev": None, "no_empty_band": True})
            notes.insert(0, str(NO_EMPTY_NOTE))
        else:
            gap.update({"cbm_ev": ed["cbm"] - e_ref, "gap_ev": max(0.0, ed["cbm"] - ed["vbm"]),
                        "direct_gap_ev": ed["direct"],
                        "cbm_k": np.round(allk[ed["ic"]], 4).tolist(), "cbm_where": where(ed["ic"]),
                        "direct_k": np.round(allk[ed["idir"]], 4).tolist(), "direct_where": where(ed["idir"]),
                        "cbm_x": float(path["x"][ed["ic"]]) if ed["ic"] < npath else None})
        if ed["vbm"] > e_ref + 1e-3:
            notes.append(tr(f"価電子帯の頂上は対称点の間にあり，エネルギーの基準（① で求めた頂上）より "
                            f"{ed['vbm'] - e_ref:.3f} eV 高いところにあります．",
                            f"The valence-band maximum lies between symmetry points, {ed['vbm'] - e_ref:.3f} eV above the energy "
                            "reference (the maximum found in ①)."))
    # irreps at the special points
    emit("stage", text=tr("対称点で準位をまとめ，既約表現を求めています（CrystOD）…",
                          "Grouping the levels at the symmetry points and finding their irreducible representations (CrystOD)…"))
    special = []
    labels_ok = True
    C_path = [c.copy() for c in C]
    e_sym = e_ev.copy()
    labels_note = ""          # shown once, in the card of the irreducible representations
    try:
        B = crystal_sym.basis_for(prim, rc.get("source"))
    except Exception as exc:  # noqa: BLE001
        B = None
        labels_ok = False
        labels_note = tr("既約表現の名前を付けられませんでした（CrystOD の対称性解析に失敗）．バンドは名前なしで表示します．",
                         "The irreducible representations could not be labeled (the symmetry analysis of CrystOD failed). "
                         "The bands are shown without labels.")
        emit("log", text=f"irreps: symmetry basis failed: {type(exc).__name__}: {exc}")
    seen = set()
    n_sp = sum(1 for t in path["ticks"] for lab in t["label"].split("|"))
    done = 0
    labelled = set()
    for t in path["ticks"]:
        labs = t["label"].split("|")
        for j, lab in enumerate(labs):
            # "U|K": U is the last point of one piece (tick index), K the first of the next
            idx = min(t["i"] + j, len(kfrac) - 1)
            done += 1
            if lab in seen:
                special.append({"label": lab, "index": int(idx), "x": float(path["x"][idx]), "same_as": lab})
                continue
            seen.add(lab)
            k = np.asarray(path["special"][lab], float)
            entry = {"label": lab, "label_html": crystal_sym.kpoint_html(lab), "index": int(idx),
                     "x": float(path["x"][idx]), "k": np.round(k, 6).tolist()}
            Fi, Si = F[idx], S[idx]
            ee, CC = e_ev[idx], C[idx]
            if B is not None:
                try:
                    out = crystal_sym.label_point(cell, B, k, Fi, Si)
                    if len(out["e_ha"]) < nb_ok:
                        raise ValueError("fewer levels than bands (near-singular overlap)")
                    out["json"]["levels"] = [lv for lv in out["json"]["levels"] if lv["bands"][1] <= nb_ok]
                    entry.update(out["json"])
                    e_sym[idx] = out["e_ha"][:nb_ok] * HARTREE_TO_EV
                    C_path[idx] = out["C"][:, :nb_ok]
                    labelled.add(idx)
                    ee = e_sym[idx]
                    if not out["json"]["checks"]["ok"]:
                        labels_ok = False
                except Exception as exc:  # noqa: BLE001
                    labels_ok = False
                    entry["error"] = f"{type(exc).__name__}: {exc}"
                    emit("log", text=f"irreps at {lab} failed: {type(exc).__name__}: {exc}")
            if "levels" not in entry:
                entry["levels"] = crystal_sym.plain_levels(ee)
            for lv in entry["levels"]:
                lv["energy_ev"] = round(lv["energy_ev"] - e_ref, 4)
            special.append(entry)
            emit("progress", fraction=0.5 + 0.5 * done / max(1, n_sp), text=lab)
    # a special point of the path whose irreps carry the name of a line (fcc K and U on Σ, C2/m C on
    # Λ): its little group is that of the line, so the Bilbao / ISO-IR tables name it so (R5)
    import re as _re
    on_line = []
    for entry in special:
        names = [n for lv in entry.get("levels") or [] for n in lv.get("irreps", {})]
        pre = {_re.match(r"[A-Z]+", n).group(0) for n in names if _re.match(r"[A-Z]+", n)}
        base = entry["label"].split("_")[0]
        if len(pre) == 1:
            p = pre.pop()
            if (p == "GM") != (base == "GAMMA") or (p != "GM" and p != base):
                entry["on_line"] = p
                on_line.append((entry["label"], p))
    for lab, p in on_line:
        line = crystal_sym.kpoint_text(p)
        point = crystal_sym.kpoint_text(lab)
        notes.append(tr(f"{point} 点は {line} 線の上の点です．この点の対称性（k を変えない操作の群）は "
                        f"{line} 線と同じなので，既約表現は {line} の名前（{line}1，{line}2，…）になります．",
                        f"The point {point} lies on the line {line}. Its symmetry (the little group, i.e. the operations that leave k "
                        f"unchanged) is that of the line {line}, so the irreducible representations have the names of {line} "
                        f"({line}1, {line}2, …)."))
    if not labels_ok and B is not None:
        labels_note = tr("一部の対称点では既約表現の名前を決められませんでした（「?」で表示）．",
                         "At some symmetry points the irreducible representations could not be determined (shown as \"?\").")
    # real eigenvectors at TRIM path points (crystal orbitals without complex mixing)
    for i in range(len(kfrac)):
        if i in labelled:
            continue
        try:
            r = real_at_trim(kfrac[i], F[i], S[i])
        except Exception:  # noqa: BLE001  (singular S)
            r = None
        if r is not None and len(r[0]) >= nb_ok and np.allclose(r[0][:nb_ok], e[i], atol=1e-6):
            C_path[i] = r[1][:, :nb_ok]
    nb = e_ev.shape[1]
    res = {
        "x": np.round(path["x"], 6).tolist(),
        "kfrac": np.round(kfrac, 6).tolist(),
        "energies_ev": np.round(e_ev - e_ref, 4).tolist(),
        "n_bands": int(nb), "nelectron": nelec, "metal": metal,
        "e_ref_ev": e_ref, "e_ref_kind": "fermi" if metal else "vbm", "fermi": fermi,
        "ticks": [{"i": int(t["i"]), "x": round(float(t["x"]), 6), "label": t["label"],
                   "label_html": "|".join(crystal_sym.kpoint_html(s) for s in t["label"].split("|"))} for t in path["ticks"]],
        "breaks": [int(b) for b in path["breaks"]],
        "special": special, "labels_ok": labels_ok, "labels_note": labels_note,
        **gap,
        "segments": path["segments"], "seekpath_same_lattice": path["same_lattice"], "renamed_points": renamed,
        "notes": notes, "timing_s": round(time.perf_counter() - t0, 2),
    }
    arrays = {"kfrac": kfrac, "e_ev": e_ev, "e_sym_ev": e_sym, "C": np.array(C_path)}
    emit("log", text=f"bands: {len(kfrac)} k points, {nb} bands, labels ok {labels_ok}, {res['timing_s']} s")
    return {"cbands": res, "arrays": arrays}
