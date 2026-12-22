"""Excited states: CIS / TDHF / TDA / TDDFT with state irreps, selection rules,
natural transition orbitals and the UV-vis spectrum (OrbiTUS 0.3, stage SB).

Method (closed shells: singlets or triplets; UHF / UKS: no spin choice):
  HF  + TDA -> CIS,   HF  without TDA -> TDHF (RPA),
  DFT + TDA -> TDA,   DFT without TDA -> TDDFT.
MP2 / CCSD / CCSD(T) selected: the HF reference is used (CIS / TDHF).

State irreps (closed shells, totally symmetric ground state): the excitation
operator Σ_ia V_ia a†_a a_i with V = X + Y transforms with the MO representation
O(R) = Cᵀ S G(R) C (G = AO representation, symmetry.ao_representations):
V → O_oo V O_vvᵀ, so the character of a set of (orthonormalised) V_n is
χ(R) = Σ_n <V_n, O_oo V_n O_vvᵀ>. A degenerate set (energies within
STATE_DEGEN_EV) is matched as a whole; a set that is not one irrep is labelled
state by state by projection (weight ≥ 0.75, else blank). Linear molecules: the
same characters under rotations about z, the mirror plane xz and the inversion
(symmetry.linear_irrep). UHF / UKS: the transition irrep is labelled only when the
ground-state irrep is safe (abelian group, every occupied orbital labelled:
Γ0 = ⊗ Γ(occupied spin orbitals)); Γ(state) = Γ0 ⊗ Γ(transition).

UV-vis: ε(ν̃) = K Σ_n (f_n / σ) exp(−((ν̃ − ν̃_n) / σ)²), ν̃ and σ in cm⁻¹, from
f = F ∫ε dν̃ with F = 4 ln10 ε0 m_e c² / (N_A e²) (= 4.319×10⁻⁹ mol L⁻¹ cm²) and
K = 1 / (F √π) (= 1.3063×10⁸).
"""

from __future__ import annotations

import math
import time

import numpy as np

from ..i18n import plural, tr
from . import calc, excited_solver, options, symmetry

HARTREE_TO_EV = calc.HARTREE_TO_EV
EV_TO_NM = 1239.841984              # h c / (1 eV) in nm
EV_TO_CM1 = 8065.543937             # 1 eV / (h c) in cm^-1
STATE_DEGEN_EV = 2e-3               # states closer than this form one (degenerate) set
CONFIG_MIN_WEIGHT = 0.05            # leading configurations shown: X_ia^2 / Σ X^2 >= 5 %
ALLOWED_F_MIN = 1e-5                # used in tests / notes only: f above this is "visible"
N_LINEAR_ANGLES = 16
MAX_STATES = 30

# f = F ∫ ε dν̃ (ε in L mol^-1 cm^-1, ν̃ in cm^-1); CODATA 2018 constants
_EPS0 = 8.8541878128e-12            # F m^-1
_ME_C2 = 9.1093837015e-31 * 299792458.0 ** 2   # J
_NA = 6.02214076e23
_E = 1.602176634e-19
F_INTEGRAL = 4 * math.log(10) * _EPS0 * _ME_C2 / (_NA * _E ** 2) * 10.0   # mol L^-1 cm^2 (SI m mol^-1 -> L mol^-1 cm^-2: ×10)
EPS_PREFACTOR = 1.0 / (F_INTEGRAL * math.sqrt(math.pi))                     # L mol^-1 cm^-1 · cm^-1


def _noop(*_a, **_k):
    pass


# ------------------------------------------------------------ UV-vis curve

def epsilon_curve(energies_ev, f, sigma_ev, x_ev):
    """Molar absorption coefficient ε (L mol⁻¹ cm⁻¹) at the photon energies ``x_ev``:
    a Gaussian of 1/e half-width σ per state, ε(ν̃) = K Σ (f/σ) exp(−((ν̃−ν̃_n)/σ)²)."""
    x = np.asarray(x_ev, float) * EV_TO_CM1
    e = np.asarray(energies_ev, float) * EV_TO_CM1
    f = np.asarray(f, float)
    s = float(sigma_ev) * EV_TO_CM1
    if s <= 0:
        raise ValueError("sigma must be positive")
    out = np.zeros_like(x)
    for en, fn in zip(e, f):
        out += (fn / s) * np.exp(-((x - en) / s) ** 2)
    return EPS_PREFACTOR * out


def peak_epsilon(f, sigma_ev):
    """Height of the band of one state alone (its Gaussian at the centre): K f / σ."""
    return EPS_PREFACTOR * np.asarray(f, float) / (float(sigma_ev) * EV_TO_CM1)


def default_grid(energies_ev, sigma_ev, points=1200):
    e = np.asarray(energies_ev, float)
    lo = max(0.05, float(e.min()) - 4 * sigma_ev) if len(e) else 1.0
    hi = float(e.max()) + 4 * sigma_ev if len(e) else 10.0
    return np.linspace(lo, hi, int(points))


# ------------------------------------------------------------ the calculation

def method_name(settings, tda):
    t = settings["theory"]
    if t == "dft":
        return "TDA" if tda else "TDDFT"
    return "CIS" if tda else "TDHF"


def _vectors(td, unrestricted):
    """Per state: (X normalised over all spin blocks, V = X + Y normalised); lists of arrays
    (restricted: (nocc, nvir); unrestricted: tuple of the two spin blocks)."""
    xs, vs = [], []
    for x, y in td.xy:
        if unrestricted:
            xa, xb = (np.asarray(x[0], float), np.asarray(x[1], float))
            if np.isscalar(y) or np.isscalar(y[0]):        # TDA: y = 0
                ya, yb = np.zeros_like(xa), np.zeros_like(xb)
            else:
                ya, yb = np.asarray(y[0], float), np.asarray(y[1], float)
            nx = math.sqrt(float(np.sum(xa ** 2) + np.sum(xb ** 2)))
            va, vb = xa + ya, xb + yb
            nv = math.sqrt(float(np.sum(va ** 2) + np.sum(vb ** 2)))
            xs.append((xa / nx, xb / nx))
            vs.append((va / nv, vb / nv))
        else:
            xa = np.asarray(x, float)
            ya = np.zeros_like(xa) if np.isscalar(y) else np.asarray(y, float)
            v = xa + ya
            xs.append(xa / np.linalg.norm(xa))
            vs.append(v / np.linalg.norm(v))
    return xs, vs


def _flat(v):
    return np.concatenate([b.ravel() for b in v]) if isinstance(v, tuple) else v.ravel()


def _unflat(q, like):
    if isinstance(like, tuple):
        out, k = [], 0
        for b in like:
            out.append(q[k:k + b.size].reshape(b.shape))
            k += b.size
        return tuple(out)
    return q.reshape(like.shape)


def _apply(v, O):
    """O_oo V O_vvᵀ per spin block. O: list of (O_oo, O_vv) per block."""
    if isinstance(v, tuple):
        return tuple(Oo @ b @ Ov.T for b, (Oo, Ov) in zip(v, O))
    Oo, Ov = O[0]
    return Oo @ v @ Ov.T


def _set_character(vectors, O):
    """χ(R) of a set of transition vectors: Σ_k <q_k, R q_k> over an orthonormal basis of the set."""
    M = np.array([_flat(v) for v in vectors]).T
    q, _ = np.linalg.qr(M)
    tot = 0.0
    for k in range(q.shape[1]):
        vk = _unflat(q[:, k], vectors[0])
        rk = _apply(vk, O)
        tot += float(np.dot(_flat(vk), _flat(rk)))
    return tot


def _diag_character(v, O):
    return float(np.dot(_flat(v), _flat(_apply(v, O))))


def _mo_blocks(S, G, chans):
    """For one AO operation G: [(O_oo, O_vv) per spin channel]; chans = [(C, occ_mask)]."""
    out = []
    for C, occ in chans:
        O = C.T @ S @ G @ C
        out.append((O[np.ix_(occ, occ)], O[np.ix_(~occ, ~occ)]))
    return out


def _rot_z(phi):
    c, s = math.cos(phi), math.sin(phi)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def degenerate_groups(energies_ev, tol=STATE_DEGEN_EV):
    """Consecutive sets of states (energy order) closer than ``tol`` eV."""
    groups = []
    for i, v in enumerate(energies_ev):
        if groups and abs(energies_ev[groups[-1][-1]] - v) < tol:
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def upper_irrep(name):
    return name[0].upper() + name[1:] if name else name


def _totally_symmetric(sym):
    kind = sym.get("kind")
    if kind == "c1":
        return "a"
    if kind == "linear":
        return "σg+" if sym.get("centro") else "σ+"
    info = symmetry.table_info(sym)
    if info is None:
        return None
    for name, c in zip(info["irreps"], info["characters"]):
        if np.allclose(c, 1.0):
            return name
    return None


def transition_irreps(mol, sym, mf, vs, energies_ev, unrestricted):
    """Lower-case irreps of the transitions ('' = unknown) and the list of sets (state indices)."""
    n = len(vs)
    groups = degenerate_groups(energies_ev)
    labels = [""] * n
    kind = sym.get("kind")
    note = ""
    if kind == "c1":
        return ["a"] * n, groups, note
    if kind not in ("table", "linear") or mol.cart:
        return labels, groups, note
    C = mf.mo_coeff
    occ = mf.mo_occ
    if unrestricted:
        chans = [(np.asarray(C[0]), np.asarray(occ[0]) > 0), (np.asarray(C[1]), np.asarray(occ[1]) > 0)]
    else:
        chans = [(np.asarray(C), np.asarray(occ) > 0)]
    try:
        if kind == "table":
            S, Gs = symmetry.ao_representations(mol, sym)
            Os = [_mo_blocks(S, G, chans) for G in Gs]
            unclear = 0
            for g in groups:
                Vg = [vs[i] for i in g]
                chi = np.array([_set_character(Vg, O) for O in Os])
                name = symmetry.match_characters(sym, chi, len(g))
                if name is not None:
                    for i in g:
                        labels[i] = name
                    continue
                for i in g:   # accidental degeneracy or an incomplete set: state by state
                    w = symmetry.irrep_weights(sym, [_diag_character(vs[i], O) for O in Os])
                    best = max(w, key=w.get)
                    if w[best] >= symmetry.ORBITAL_WEIGHT_MIN:
                        labels[i] = best
                    else:
                        unclear += 1
            if unclear:
                note = tr(f"{unclear} 個の状態は既約表現をはっきり決められなかったため，空欄にしています．",
                          f"The irreducible representation of {unclear} {plural(unclear, 'state', 'states')} could not be "
                          "determined clearly, so it is left blank.")
            return labels, groups, note
        # linear
        S = mol.intor_symmetric("int1e_ovlp")
        phis = [2 * math.pi * k / N_LINEAR_ANGLES for k in range(N_LINEAR_ANGLES)]
        Orot = [_mo_blocks(S, symmetry.ao_operation(mol, sym, _rot_z(p)), chans) for p in phis]
        Osv = _mo_blocks(S, symmetry.ao_operation(mol, sym, np.diag([1.0, -1.0, 1.0])), chans)
        Oi = _mo_blocks(S, symmetry.ao_operation(mol, sym, -np.eye(3)), chans) if sym.get("centro") else None
        unclear = 0

        def one(Vs):
            f = [_set_character(Vs, O) for O in Orot]
            sv = _set_character(Vs, Osv)
            inv = _set_character(Vs, Oi) if Oi is not None else None
            return symmetry.linear_irrep(f, phis, sv, inv, len(Vs))

        for g in groups:
            name = one([vs[i] for i in g])
            if name is not None:
                for i in g:
                    labels[i] = name[0].lower() + name[1:]
                continue
            for i in g:
                nm = one([vs[i]])
                if nm is None:
                    unclear += 1
                else:
                    labels[i] = nm[0].lower() + nm[1:]
        if unclear:
            note = tr(f"{unclear} 個の状態は Σ，Π，Δ を決められなかったため，空欄にしています．",
                      f"For {unclear} {plural(unclear, 'state', 'states')}, Σ, Π or Δ could not be determined, so the label is "
                      "left blank.")
        return labels, groups, note
    except ValueError as exc:
        return [""] * n, groups, tr(
            f"構造が点群の対称性をもたないため，状態の既約表現を決められませんでした（{exc}）．",
            "The irreducible representations of the states could not be determined, because the structure does not have the "
            f"symmetry of the point group ({exc}).")


def _ground_irrep_open_shell(sym, scf_res):
    """Γ0 of a UHF / UKS determinant when it is safe: abelian table, every occupied
    spin orbital labelled (Γ0 = product of their irreps); c1: 'a'; else None."""
    kind = sym.get("kind")
    if kind == "c1":
        return "a"
    info = symmetry.table_info(sym)
    if info is None or any(d != 1 for d in info["dims"]):
        return None
    total = _totally_symmetric(sym)
    g = total
    for ch in ("alpha", "beta"):
        for o in scf_res["orbitals"].get(ch, []):
            if o["occ"] > 0.5:
                if not o["irrep"]:
                    return None
                prod = symmetry.direct_product(sym, g, o["irrep"])
                g = next(iter(prod))
    return g


def _nto(x):
    """Leading natural transition orbital pair of a normalised X (restricted array or
    tuple of spin blocks): (block, U column, V row, weights sorted desc)."""
    blocks = x if isinstance(x, tuple) else (x,)
    cands = []
    for b, xb in enumerate(blocks):
        if xb.size == 0:
            continue
        U, s, Vt = np.linalg.svd(xb, full_matrices=False)
        for k in range(len(s)):
            cands.append((float(s[k] ** 2), b, U[:, k], Vt[k]))
    cands.sort(key=lambda t: -t[0])
    return cands


def _rel_name(kind_occ, k, n):
    if kind_occ:
        d = n - 1 - k
        return "HOMO" if d == 0 else f"HOMO−{d}"
    return "LUMO" if k == 0 else f"LUMO+{k}"


def run(symbols, coords, settings, sym, nstates=10, triplet=False, tda=None, emit=_noop):
    """SCF + excited states. Returns (result JSON, store dict of arrays, scf_res, scf_arrays)."""
    t0 = time.perf_counter()
    kind = options.resolve_method(settings)
    if kind == "rohf":
        raise calc.CalcError("rohf_excited",
                             tr("制限開殻 (ROHF / ROKS) では励起状態を計算できません．計算方法を「自動」か「非制限」にするか，閉殻の分子にしてください．",
                                "Excited states are not available with restricted open-shell (ROHF / ROKS). Set the method "
                                "to \"Automatic\" or \"Unrestricted\", or use a closed-shell molecule."))
    unrestricted = kind == "unrestricted"
    triplet = bool(triplet) and not unrestricted
    if tda is None:
        tda = triplet
    tda = bool(tda)
    nstates = max(1, min(MAX_STATES, int(nstates)))
    correlated = options.is_correlated(settings)
    scf_settings = dict(settings, theory="hf") if correlated else dict(settings)
    notes = []
    if correlated:
        notes.append(tr(f"{options.theory_label(settings)} は励起状態には使えないため，HF を参照にした "
                        f"{'CIS' if tda else 'TDHF'} で計算しました．",
                        f"{options.theory_label(settings)} is not available for excited states, so they were calculated with "
                        f"{'CIS' if tda else 'TDHF'} based on the HF reference."))
    mol = calc.build_mol(symbols, coords, scf_settings)
    mf = calc.make_mf(mol, scf_settings)
    emit("stage", text=tr(f"基底状態の SCF 計算中…（{options.method_label(scf_settings)}/{settings['basis']}，"
                          f"基底関数 {mol.nao_nr()} 個）",
                          f"SCF calculation of the ground state… ({options.method_label(scf_settings)}/{settings['basis']}, "
                          f"{mol.nao_nr()} basis {plural(mol.nao_nr(), 'function', 'functions')})"))
    t_scf = calc.run_scf(mf, emit)
    if not mf.converged:
        notes.append(tr("基底状態の SCF が収束しませんでした．励起エネルギーは参考値です．",
                        "The SCF of the ground state did not converge. The excitation energies are only a rough guide."))
    scf_res, scf_arrays = calc.scf_result(mf, mol, scf_settings, sym, t_scf, emit)
    occ = np.asarray(mf.mo_occ)
    if unrestricted:
        nocc = (int(np.count_nonzero(occ[0] > 0)), int(np.count_nonzero(occ[1] > 0)))
        nvir = (occ.shape[1] - nocc[0], occ.shape[1] - nocc[1])
        nov = nocc[0] * nvir[0] + nocc[1] * nvir[1]
    else:
        nocc = int(np.count_nonzero(occ > 0))
        nvir = len(occ) - nocc
        nov = nocc * nvir
    if nov < 1:
        raise calc.CalcError("no_excitation", tr("空の軌道がないため，励起状態はありません．基底を大きくしてください．",
                                                "There are no virtual orbitals, so there are no excited states. "
                                                "Use a larger basis set."))
    if nstates > nov:
        notes.append(tr(
            f"励起の組み合わせは {nov} 通りしかないため，{nov} 個の状態を計算しました．",
            f"Only {nov} single {plural(nov, 'excitation is', 'excitations are')} possible, so {nov} "
            f"{plural(nov, 'state was', 'states were')} calculated."))
        nstates = nov
    info = symmetry.table_info(sym) if sym.get("kind") == "table" else None
    has_degenerate = sym.get("kind") == "linear" or (info is not None and any(d > 1 for d in info["dims"]))
    extra = 3 if has_degenerate else 0

    name = method_name(scf_settings, tda)
    if tda:
        td = mf.TDA()
    elif scf_settings["theory"] == "dft":
        td = mf.TDDFT()
    else:
        td = mf.TDHF()
    td.verbose = 0
    td.nstates = min(nov, nstates + extra)
    if not unrestricted:
        td.singlet = not triplet
    td.max_memory = mol.max_memory
    what = (tr("三重項", "triplet") if triplet
            else (tr("一重項", "singlet") if not unrestricted else tr("励起", "excited")))
    full = nov <= excited_solver.full_max(tda, scf_settings["theory"])
    emit("stage", text=tr(f"{name} で{what}状態を {nstates} 個計算中…（"
                          f"{'行列の対角化' if full else 'デビッドソン法'}，励起の組み合わせ {nov} 通り）",
                          f"Calculating {nstates} {what} {plural(nstates, 'state', 'states')} with {name}… ("
                          f"{'matrix diagonalization' if full else 'Davidson method'}, "
                          f"{nov} single {plural(nov, 'excitation', 'excitations')})"))
    emit("progress", fraction=0.3, text="")
    t1 = time.perf_counter()
    chans = ["alpha", "beta"] if unrestricted else ["restricted"]
    orb_irreps = [[o.get("irrep") or "" for o in scf_res["orbitals"].get(ch, [])] for ch in chans]
    solver = excited_solver.solve(td, nstates, tda, unrestricted, orb_irreps, extra, emit, scf_settings["theory"])
    t_td = time.perf_counter() - t1
    conv = np.atleast_1d(np.asarray(td.converged, bool)) if td.converged is not None else np.array([True])
    emit("log", text=f"{name}: solver {solver['solver']}, {len(td.e)} roots of {nov} in {t_td:.2f} s, "
                     f"converged = {bool(np.all(conv))}, checked = {solver.get('checked')}, "
                     f"complete = {solver.get('complete')}, "
                     f"E (eV) = {np.round(np.asarray(td.e) * HARTREE_TO_EV, 4).tolist()}")
    if not np.all(conv[:nstates]):
        notes.append(tr("一部の励起状態の反復計算が収束しませんでした．その状態の値は参考値です．",
                        "The iterations did not converge for some excited states. The values of these states are only a "
                        "rough guide."))
    if solver.get("changed_on_check"):
        notes.append(tr("検算（状態を増やした計算）で，最初の計算では見つからなかった低い状態が見つかったため，その結果を表示しています．"
                        "まだ低い状態が抜けている可能性があります．状態の数を増やして確かめてください．",
                        "A check with more states found low states that the first calculation had missed. The results of the "
                        "check are shown. Some low states may still be missing. Increase the number of states to make sure."))
    e_ha = np.asarray(td.e, float)
    e_ev = e_ha * HARTREE_TO_EV
    # keep the first nstates, completed to the end of a degenerate set
    keep = min(nstates, len(e_ev))
    while keep < len(e_ev) and abs(e_ev[keep] - e_ev[keep - 1]) < STATE_DEGEN_EV:
        keep += 1
    emit("stage", text=tr("振動子強度・状態の既約表現・自然遷移軌道を求めています…",
                          "Calculating the oscillator strengths, the irreducible representations of the states and the "
                          "natural transition orbitals…"))
    emit("progress", fraction=0.85, text="")
    if triplet:
        f = np.zeros(len(e_ev))
        tdm = np.zeros((len(e_ev), 3))
    else:
        f = np.asarray(td.oscillator_strength(gauge="length"), float)
        tdm = np.asarray(td.transition_dipole(), float)
    xs, vs = _vectors(td, unrestricted)
    e_ev, e_ha, f, tdm, xs, vs = e_ev[:keep], e_ha[:keep], f[:keep], tdm[:keep], xs[:keep], vs[:keep]
    trans, groups, sym_note = transition_irreps(mol, sym, mf, vs, e_ev, unrestricted)

    # ground-state irrep and state irreps
    kind_sym = sym.get("kind")
    if unrestricted:
        ground = _ground_irrep_open_shell(sym, scf_res)
        if ground is None:
            trans = [""] * len(trans)
            if kind_sym not in ("atom", "no_table"):
                notes.append(tr("開殻分子で基底状態の既約表現を確実に決められないため，励起状態の既約表現と選択則は表示しません．",
                                "The irreducible representation of the ground state of this open-shell molecule cannot be "
                                "determined with certainty, so the irreducible representations of the excited states and the "
                                "selection rules are not shown."))
            sym_note = ""
    else:
        ground = _totally_symmetric(sym) if kind_sym in ("table", "linear", "c1") else None
    if sym_note:
        notes.append(sym_note)
    if unrestricted:
        notes.append(tr("非制限法（UHF / UKS）の励起状態は一重項・三重項に分けられず，スピンが混ざることもあるため，多重度は表示しません．",
                        "Excited states of an unrestricted method (UHF / UKS) cannot be separated into singlets and triplets "
                        "and may be spin contaminated, so no multiplicity is shown."))
    fi = symmetry.function_irreps(sym) if kind_sym in ("table", "linear", "c1") else None
    vec = {}
    if fi:
        for irr, comps in (fi.get("vector") or {}).items():
            vec[irr] = list(comps)

    def state_irrep(t):
        if not t or ground is None:
            return ""
        if kind_sym == "table" and unrestricted:
            prod = symmetry.direct_product(sym, ground, t)
            return next(iter(prod)) if len(prod) == 1 else ""
        return t      # closed shell (or c1): ground totally symmetric

    mult_sup = "" if unrestricted else ("³" if triplet else "¹")
    mult_html = "" if unrestricted else ("<sup>3</sup>" if triplet else "<sup>1</sup>")
    total = _totally_symmetric(sym) if kind_sym in ("table", "linear", "c1") else None

    # orbital info for the configurations
    chan_names = ["alpha", "beta"] if unrestricted else ["restricted"]
    orbs = scf_res["orbitals"]
    if unrestricted:
        nocc_l, nvir_l = list(nocc), list(nvir)
    else:
        nocc_l, nvir_l = [nocc], [nvir]

    def orb_ref(block, occ_side, k):
        ch = chan_names[block]
        idx = k + 1 if occ_side else nocc_l[block] + k + 1
        o = orbs[ch][idx - 1]
        rel = _rel_name(occ_side, k, nocc_l[block])
        return {"channel": ch, "index": idx, "label": o["label"], "irrep": o["irrep"], "rel": rel,
                "energy_ev": o["energy_ev"], "energy_ha": o["energy_ha"]}

    states = []
    store_x = []
    for n in range(len(e_ev)):
        x = xs[n]
        blocks = x if isinstance(x, tuple) else (x,)
        cfg = []
        for b, xb in enumerate(blocks):
            w = xb ** 2
            for flat in np.flatnonzero(w.ravel() >= CONFIG_MIN_WEIGHT):
                i, a = np.unravel_index(flat, xb.shape)
                cfg.append({"from": orb_ref(b, True, int(i)), "to": orb_ref(b, False, int(a)),
                            "weight": float(w[i, a]), "amplitude": float(xb[i, a])})
        cfg.sort(key=lambda c: -c["weight"])
        nto = _nto(x)
        nto_w = [t[0] for t in nto[:3]]
        t_irr = trans[n]
        s_irr = state_irrep(t_irr)
        st = {"index": n + 1, "energy_ev": float(e_ev[n]), "energy_ha": float(e_ha[n]),
              "wavelength_nm": float(EV_TO_NM / e_ev[n]) if e_ev[n] > 0 else None,
              "wavenumber_cm": float(e_ev[n] * EV_TO_CM1),
              "f": float(max(f[n], 0.0)), "transition_dipole_au": [float(v) for v in tdm[n]],
              "transition_irrep": upper_irrep(t_irr), "irrep": upper_irrep(s_irr),
              "configs": cfg,
              "nto": {"weight": float(nto[0][0]) if nto else None, "weights": nto_w,
                      "channel": chan_names[nto[0][1]] if nto else None},
              "converged": bool(conv[n]) if n < len(conv) else bool(np.all(conv))}
        states.append(st)
        store_x.append(x)

    # sets (degenerate states labelled once), numbering of terms, selection rules
    sets = []
    counters = {}
    for g in groups:
        s0 = states[g[0]]
        irr = s0["irrep"]
        lab = irr.lower() if irr else ""
        if irr:
            key = (mult_sup, irr)
            start = 2 if (not unrestricted and not triplet and lab == total) else 1
            counters[key] = counters.get(key, start - 1) + 1
            num = counters[key]
            term = f"{num} {mult_sup}{irr}"
            term_html = f"{num} {mult_html}{symmetry.irrep_html(irr)}"
        else:
            term = term_html = ""
        t_lab = s0["transition_irrep"].lower() if s0["transition_irrep"] else ""
        if triplet:
            allowed, rule, pol = False, "spin", []
        elif fi is None or not t_lab or (unrestricted and ground is None):
            allowed, rule, pol = None, None, []
        else:
            pol = vec.get(t_lab, [])
            allowed = bool(pol)
            rule = "allowed" if allowed else "symmetry"
        if rule == "allowed":
            rule_text = tr(f"許容（{', '.join(pol)} 偏光）", f"allowed ({', '.join(pol)} polarized)")
        elif rule == "symmetry":
            rule_text = tr("禁制（対称性）", "forbidden (symmetry)")
        elif rule == "spin":
            rule_text = tr("禁制（スピン）", "forbidden (spin)")
        else:
            rule_text = "—"
        sid = len(sets)
        f_tot = float(sum(states[i]["f"] for i in g))
        for i in g:
            states[i].update(set=sid, term=term, term_html=term_html, allowed=allowed, rule=rule,
                             rule_text=rule_text, polarization=pol)
        prefix = "T" if triplet else ("S" if not unrestricted else "")
        names = [f"{prefix}{i + 1}" if prefix else f"{i + 1}" for i in g]
        sets.append({"set": sid, "states": [i + 1 for i in g], "names": names, "degeneracy": len(g),
                     "energy_ev": float(np.mean([states[i]["energy_ev"] for i in g])),
                     "wavelength_nm": float(EV_TO_NM / np.mean([states[i]["energy_ev"] for i in g])),
                     "f": f_tot, "irrep": irr, "term": term, "term_html": term_html,
                     "allowed": allowed, "rule": rule, "rule_text": rule_text, "polarization": pol})
    for st in states:
        prefix = "T" if triplet else ("S" if not unrestricted else "")
        st["name"] = f"{prefix}{st['index']}" if prefix else f"{st['index']}"

    if kind_sym == "atom":
        notes.append(tr("原子では状態の既約表現（点群のラベル）はつけません．",
                        "For an atom, the states get no irreducible representation (point group label)."))
    elif kind_sym == "no_table":
        notes.append(tr("点群の対称操作を指標表と対応づけられなかったため，状態の既約表現と選択則はわかりません．",
                        "The symmetry operations of the point group could not be matched to a character table, so the "
                        "irreducible representations of the states and the selection rules are unknown."))
    fi_out = None
    if fi:
        fi_out = {c: (upper_irrep(fi[c]) if fi.get(c) else None) for c in ("x", "y", "z")}
    allowed_irreps = sorted(upper_irrep(k) for k in vec)
    # irreps of the final states reachable from the ground state: Γ0 ⊗ Γ(x, y, z)
    allowed_state_irreps = []
    if ground is not None and fi and not triplet:
        if ground == total:
            allowed_state_irreps = list(allowed_irreps)
        elif kind_sym == "table":
            out = set()
            for k in vec:
                out |= {upper_irrep(p) for p in symmetry.direct_product(sym, ground, k)}
            allowed_state_irreps = sorted(out)
    res = {
        "settings": dict(settings), "method": name, "tda": tda,
        "multiplicity": "unrestricted" if unrestricted else ("triplet" if triplet else "singlet"),
        "reference": options.method_label(scf_settings), "reference_theory": options.theory_label(scf_settings),
        "method_label": tr(
            f"{name}（{options.theory_label(scf_settings)}/{options.basis_label(settings['basis'])}）",
            f"{name} ({options.theory_label(scf_settings)}/{options.basis_label(settings['basis'])})"),
        "nstates_requested": int(nstates), "n_states": len(states), "n_roots_computed": int(len(td.e)), "solver": solver,
        "point_group": sym.get("schoenflies") or "", "sym_kind": kind_sym,
        "ground": {"irrep": upper_irrep(ground) if ground else "",
                   "term_html": ("" if not ground else
                                 ("" if unrestricted else "<sup>1</sup>") + symmetry.irrep_html(upper_irrep(ground))),
                   "e_tot_ha": float(mf.e_tot), "e_tot_ev": float(mf.e_tot * HARTREE_TO_EV),
                   "converged": bool(mf.converged)},
        "function_irreps": fi_out, "allowed_irreps": allowed_irreps,
        "allowed_state_irreps": allowed_state_irreps,
        "ground_totally_symmetric": (ground == total) if ground is not None else None,
        "states": states, "sets": sets,
        "solvent": scf_res.get("solvent"),
        "equilibrium_solvation": False if scf_res.get("solvent") else None,
        "notes": notes, "note": " ".join(notes),
        "timing_s": round(time.perf_counter() - t0, 3), "td_timing_s": round(t_td, 3),
        "scf_timing_s": round(float(t_scf), 3),
    }
    store = {"x": store_x, "mo_coeff": [np.asarray(c) for c in (mf.mo_coeff if unrestricted else [mf.mo_coeff])],
             "nocc": nocc_l, "channels": chan_names, "symbols": list(symbols),
             "coords": np.asarray(coords, float).copy(), "settings": dict(scf_settings)}
    return res, store, scf_res, scf_arrays


# ------------------------------------------------------------ cubes (server side)

def nto_coefficients(store, state, which):
    """AO coefficients of the leading hole / particle NTO of state (1-based) and its weight."""
    x = store["x"][state - 1]
    cands = _nto(x)
    w, b, u, v = cands[0]
    C = store["mo_coeff"][b]
    no = store["nocc"][b]
    if which == "hole":
        return C[:, :no] @ u, w, store["channels"][b]
    return C[:, no:] @ v, w, store["channels"][b]


def difference_density_matrix(store, state):
    """AO matrix of Δρ = ρ(excited) − ρ(ground) in the CIS picture (X normalised: one
    electron moves; summed over spin blocks)."""
    x = store["x"][state - 1]
    blocks = x if isinstance(x, tuple) else (x,)
    D = None
    for b, xb in enumerate(blocks):
        C = store["mo_coeff"][b]
        no = store["nocc"][b]
        Co, Cv = C[:, :no], C[:, no:]
        d = Cv @ (xb.T @ xb) @ Cv.T - Co @ (xb @ xb.T) @ Co.T
        D = d if D is None else D + d
    return D


def density_cube_text(mol, D, points=60, comment="", margin=4.0):
    """Gaussian cube of a density given by its AO matrix D (Bohr grid, cubic voxels)."""
    from . import orbitals
    from .xyzio import ascii_text
    R = mol.atom_coords()
    lo, hi = R.min(axis=0) - margin, R.max(axis=0) + margin
    origin, h, shape = orbitals._box(lo, hi, points)
    xs, ys, zs = orbitals._grid_points(origin, h, shape)
    gx, gy, gz = np.meshgrid(xs, ys, zs, indexing="ij")
    grid = np.column_stack([gx.ravel(), gy.ravel(), gz.ravel()])
    vals = np.empty(len(grid))
    key = "GTOval_cart" if mol.cart else "GTOval_sph"
    for i0 in range(0, len(grid), orbitals.BLOCK):
        ao = mol.eval_gto(key, grid[i0:i0 + orbitals.BLOCK])
        vals[i0:i0 + orbitals.BLOCK] = np.einsum("pi,ij,pj->p", ao, D, ao)
    nx, ny, nz = shape
    lines = [ascii_text(comment.replace("\n", " "))[:200] or "OrbiTUS density",
             "Generated by OrbiTUS (PySCF); units Bohr; x outer, z inner"]
    lines.append(f"{mol.natm:5d} {origin[0]:12.6f} {origin[1]:12.6f} {origin[2]:12.6f}")
    lines.append(f"{nx:5d} {h:12.6f} {0.0:12.6f} {0.0:12.6f}")
    lines.append(f"{ny:5d} {0.0:12.6f} {h:12.6f} {0.0:12.6f}")
    lines.append(f"{nz:5d} {0.0:12.6f} {0.0:12.6f} {h:12.6f}")
    from pyscf.data.elements import charge as _charge
    for i in range(mol.natm):
        z = int(_charge(mol.atom_pure_symbol(i)))
        lines.append(f"{z:5d} {float(z):12.6f} {R[i, 0]:12.6f} {R[i, 1]:12.6f} {R[i, 2]:12.6f}")
    head = "\n".join(lines) + "\n"
    v = vals.reshape(nx * ny, nz)
    full, rest = divmod(nz, 6)
    parts = [" ".join(["%13.5E"] * 6)] * full + ([" ".join(["%13.5E"] * rest)] if rest else [])
    row_fmt = "\n".join(parts) + "\n"
    body = "".join(row_fmt % tuple(row) for row in v)
    return head + body, {"origin": origin.tolist(), "spacing": h, "shape": list(shape),
                         "integral": float(vals.sum() * h ** 3), "max_abs": float(np.abs(vals).max())}


# ------------------------------------------------------------ CSV

def states_csv(res):
    lines = ["state,set,term,irrep,energy_eV,energy_Ha,wavelength_nm,f,mu_x_au,mu_y_au,mu_z_au,selection,"
             "leading_configurations"]
    for st in res["states"]:
        cfg = "; ".join(f"{c['from']['rel']}({c['from']['label'] or c['from']['index']})->"
                        f"{c['to']['rel']}({c['to']['label'] or c['to']['index']})"
                        f"{'' if c['from']['channel'] == 'restricted' else ' ' + c['from']['channel']}"
                        f" {100 * c['weight']:.0f}%" for c in st["configs"])
        sel = {"allowed": "allowed", "symmetry": "symmetry-forbidden", "spin": "spin-forbidden"}.get(st.get("rule"), "")
        if st.get("rule") == "allowed" and st.get("polarization"):
            sel += " (" + "/".join(st["polarization"]) + ")"
        mu = st["transition_dipole_au"]
        term = st.get("term", "").replace("¹", "(1)").replace("³", "(3)") if st.get("term") else ""
        wl = f"{st['wavelength_nm']:.3f}" if st.get("wavelength_nm") else ""
        lines.append(f"{st['name']},{st['set'] + 1},{_csv(term)},{_csv(st.get('irrep', ''))},{st['energy_ev']:.6f},"
                     f"{st['energy_ha']:.8f},{wl},{st['f']:.6f},{mu[0]:.6f},{mu[1]:.6f},{mu[2]:.6f},"
                     f"{_csv(sel)},{_csv(cfg)}")
    return "\n".join(lines) + "\n"


def uvvis_csv(res, sigma_ev=0.3, points=1200, e_min=None, e_max=None):
    states = res["states"]
    e = np.array([s["energy_ev"] for s in states])
    f = np.array([s["f"] for s in states])
    grid = default_grid(e, sigma_ev, points)
    if e_min is not None and e_max is not None and 0 < float(e_min) < float(e_max):
        grid = np.linspace(float(e_min), float(e_max), int(points))
    eps = epsilon_curve(e, f, sigma_ev, grid)
    lines = [f"# UV-vis spectrum by OrbiTUS: {res.get('method_label', '')}; Gaussian broadening, "
             f"sigma (1/e half-width) = {sigma_ev:g} eV; epsilon in L mol^-1 cm^-1",
             "kind,state,energy_eV,wavelength_nm,wavenumber_cm-1,epsilon_L_mol-1_cm-1,f"]
    for st, pk in zip(states, peak_epsilon(f, sigma_ev)):
        lines.append(f"stick,{st['name']},{st['energy_ev']:.6f},{EV_TO_NM / st['energy_ev']:.4f},"
                     f"{st['energy_ev'] * EV_TO_CM1:.3f},{pk:.6g},{st['f']:.6f}")
    for x, y in zip(grid, eps):
        lines.append(f"curve,,{x:.6f},{EV_TO_NM / x:.4f},{x * EV_TO_CM1:.3f},{y:.6g},")
    return "\n".join(lines) + "\n"


def _csv(s):
    s = str(s)
    return '"' + s.replace('"', '""') + '"' if any(c in s for c in ',"\n;') else s


# ------------------------------------------------------------ cost

# Calibration (Mac Studio M3 Ultra, PySCF 2.15.0 wheel, one thread; scout 2026-12-12 and
# this stage): benzene B3LYP/def2-SVP (nao 114), 10 singlets: TDA 18.3 s, TDDFT 36.8 s.
_C_TD = 1.6e-6      # x2 for the extra roots + confirmation solve (Fixes 1); benzene B3LYP/def2-SVP 10 singlets


# DFT kernels: the XC part of every product works on the integration grid (~ atoms), so it
# weighs most in small bases. Factor 1 + _C_XC · natoms / nao: 2.4 for B3LYP/STO-3G
# (naphthalene, pyridine, benzene: measured 2.3–2.6x the HF-type estimate, SV_SB R1),
# 1.5 for benzene def2-SVP (was estimated safely without it; now ~2x on the safe side).
_C_XC = 4.5


def estimate_seconds(nao, settings, nstates=10, tda=False, unrestricted=False, t_scf=0.0, natoms=None):
    f = (1.0 if tda else 2.5) * (2.0 if unrestricted else 1.0)
    if settings.get("theory") == "dft" and natoms:
        f *= 1.0 + _C_XC * natoms / max(1, nao)
    return t_scf + 0.3 + _C_TD * max(1, nstates) * nao ** 3 * f
