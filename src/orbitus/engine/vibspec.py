"""IR intensities, Raman activities, selection rules and spectra (OrbiTUS 0.3, stage SA).

IR intensities come from the atomic polar tensor (APT, dmu/dR):

- route (c), used inside the vibration job: the CPHF solution that the
  analytic Hessian solves anyway is captured by wrapping ``hobj.solve_mo1``
  (a private PySCF name: PySCF stays pinned at 2.15.0); then
  dmu_a/dR_Aj = Z_A delta_aj - tr(dD/dR_Aj r_a) - tr(D d<r_a>/dR_Aj).
  No extra SCF.
- route (b), the fallback: a homogeneous electric field F in the
  Hamiltonian, analytic nuclear gradient in the field, APT = -dg/dF by central
  differences (7 SCF + gradient runs).

I [km/mol] = 974.88011 * |sum APT . L|^2 with L the normal mode of
``harmonic_analysis`` (Cartesian displacement per unit mass-weighted coordinate,
amu^-1/2).

Raman activities (job kind ``raman``): second-order finite field on the
analytic gradient (19 runs): dalpha_ab/dR = -d2g/dF_a dF_b; projected on the
stored normal modes: a' (mean) and gamma'^2 (anisotropy) of dalpha/dQ in
Å^2 amu^-1/2, S = 45 a'^2 + 7 gamma'^2 (Å^4/amu), depolarisation ratio
rho = 3 gamma'^2 / (45 a'^2 + 4 gamma'^2). The same runs give the APT again
(compared with route c as a self-check) and the static polarisability.

Conventions: H(F) = H0 + F . r_el - F . sum_A Z_A R_A (origin 0), so that
E(F) = E0 - mu.F - 1/2 F alpha F.
"""

from __future__ import annotations

import time

import numpy as np

from ..i18n import tr

BOHR_A = 0.529177210903
# N_A e^2 / (12 eps0 c^2 amu) in km/mol per (e^2/amu), CODATA 2018 (scipy.constants; checked by a test)
IR_KM_PER_MOL = 974.8801098122944
RAMAN_FIELD = 2e-3          # a.u.
IR_FIELD = 1e-3             # a.u. (fallback route b)
APT_WARN = 1e-3             # a.u.: route c vs the Raman runs
ASR_MAX = 1e-3              # a.u.: acoustic sum rule sum_A APT = q I, else fall back to route b
TINY_RAMAN = 1e-4           # Å^4/amu: below this the depolarisation ratio is left blank
TINY_IR = 1e-4              # km/mol


def _noop(*_a, **_k):
    pass


# ------------------------------------------------------------------ integrals

def r_ints(mol):
    with mol.with_common_orig((0, 0, 0)):
        return mol.intor_symmetric("int1e_r", comp=3)


def dr_dR_generator(mol):
    """d<mu|r_i|nu>/dR_Aj: f(A) -> array (3 (j), 3 (i), nao, nao)."""
    nao = mol.nao_nr()
    with mol.with_common_orig((0, 0, 0)):
        irp = mol.intor("int1e_irp", comp=9, hermi=0).reshape(3, 3, nao, nao)   # <mu| r_i d_j |nu>
    bra = irp.transpose(1, 0, 3, 2)          # [j, i, mu, nu] = <d_j mu | r_i | nu>
    aoslices = mol.aoslice_by_atom()

    def f(A):
        p0, p1 = aoslices[A][2:]
        out = np.zeros((3, 3, nao, nao))
        out[:, :, p0:p1, :] -= bra[:, :, p0:p1, :]
        out[:, :, :, p0:p1] -= bra[:, :, p0:p1, :].transpose(0, 1, 3, 2)
        return out
    return f


# ------------------------------------------------------------ route (c): CPHF

def capture_mo1(hobj):
    """Wrap ``hobj.solve_mo1`` so that its first result (the CPHF orbitals per atom) is kept.

    Returns the dict that receives ``"mo1"`` when the Hessian kernel runs.
    """
    store = {}
    orig = hobj.solve_mo1

    def solve_mo1(*a, **k):
        out = orig(*a, **k)
        store["mo1"] = out[0]
        return out
    hobj.solve_mo1 = solve_mo1
    return store


def _unrestricted(mf):
    occ = mf.mo_occ
    return isinstance(occ, (list, tuple)) or np.asarray(occ).ndim == 2


def apt_from_mo1(mf, mo1):
    """Atomic polar tensor (3 [mu], natm, 3) in a.u. (e) from the captured CPHF orbitals."""
    mol = mf.mol
    r = r_ints(mol)
    drdR = dr_dR_generator(mol)
    Z = mol.atom_charges()
    natm = mol.natm
    apt = np.zeros((3, natm, 3))
    dm = mf.make_rdm1()
    dmt = dm[0] + dm[1] if np.asarray(dm).ndim == 3 else dm
    unres = _unrestricted(mf)
    for A in range(natm):
        dr = drdR(A)
        if unres:
            mo1a, mo1b = mo1
            Ca = mf.mo_coeff[0][:, mf.mo_occ[0] > 0]
            Cb = mf.mo_coeff[1][:, mf.mo_occ[1] > 0]
            dD = np.einsum("jpi,qi->jpq", mo1a[A], Ca) + np.einsum("jpi,qi->jpq", mo1b[A], Cb)
        else:
            Co = mf.mo_coeff[:, mf.mo_occ > 0]
            dD = 2 * np.einsum("jpi,qi->jpq", mo1[A], Co)
        dD = dD + dD.transpose(0, 2, 1)
        for j in range(3):
            apt[:, A, j] = (Z[A] * np.eye(3)[j] - np.einsum("pq,iqp->i", dD[j], r)
                            - np.einsum("pq,iqp->i", dmt, dr[j]))
    return apt


def sum_rule_error(apt, charge):
    """max |sum_A APT - q I| (translational invariance of the dipole)."""
    return float(np.abs(np.asarray(apt).sum(axis=1) - charge * np.eye(3)).max())


# ----------------------------------------------------- finite electric field

def apply_field(mf, F):
    """Put a homogeneous field F (a.u.) into an SCF object that has not run yet."""
    F = np.asarray(F, float)
    mol = mf.mol
    r = r_ints(mol)
    hF = mf.get_hcore(mol) + np.einsum("x,xij->ij", F, r)
    mf.get_hcore = lambda *a, **k: hF
    enuc = mf.energy_nuc() - float(np.einsum("a,ax,x->", mol.atom_charges(), mol.atom_coords(), F))
    mf.energy_nuc = lambda *a, **k: enuc
    return mf


def field_gradients(g, F):
    """Patch a Gradients object so that it differentiates H(F)."""
    F = np.asarray(F, float)
    mol = g.mol
    orig_gen = g.hcore_generator
    drdR = dr_dR_generator(mol)

    def hcore_generator(mol=None):
        h0 = orig_gen(g.mol if mol is None else mol)

        def h(A):
            return h0(A) + np.einsum("i,jimn->jmn", F, drdR(A))
        return h
    g.hcore_generator = hcore_generator
    orig_nuc = g.grad_nuc
    Z = mol.atom_charges()
    g.grad_nuc = lambda *a, **k: orig_nuc(*a, **k) - Z[:, None] * F[None, :]
    return g


def dipole_au(mf):
    mol = mf.mol
    dm = mf.make_rdm1()
    if np.asarray(dm).ndim == 3:
        dm = dm[0] + dm[1]
    return (-np.einsum("xij,ji->x", r_ints(mol), dm)
            + np.einsum("a,ax->x", mol.atom_charges(), mol.atom_coords()))


def scf_grad_in_field(make_mf, F, dm0=None, conv_tol=1e-12, conv_tol_grad=1e-9, grid_level=None):
    """``make_mf()`` -> fresh SCF object. Returns (e_tot, gradient (natm, 3), dipole (a.u.), mf)."""
    mf = make_mf()
    apply_field(mf, F)
    mf.conv_tol = conv_tol
    mf.conv_tol_grad = conv_tol_grad
    mf.max_cycle = 100
    if grid_level is not None and hasattr(mf, "grids"):
        mf.grids.level = grid_level
    mf.kernel(dm0=dm0)
    if not mf.converged and dm0 is not None:
        mf.kernel()                      # from the default guess (a degenerate open shell may oscillate)
    if not mf.converged:
        # same rescue as calc.run_scf: second-order SCF from the current point
        mf2 = mf.newton()
        mf2.conv_tol = conv_tol
        mf2.verbose = 0
        mf2.kernel(mf.mo_coeff, mf.mo_occ)
        for k in ("mo_coeff", "mo_energy", "mo_occ", "e_tot", "converged"):
            setattr(mf, k, getattr(mf2, k))
    if not mf.converged:
        # a degenerate open shell (e.g. 2Π of OH) can creep along a flat orbital rotation with the
        # energy converged: accept a small orbital gradient (its error on the APT is ~ |g| / F)
        gnorm = float(np.linalg.norm(mf.get_grad(mf.mo_coeff, mf.mo_occ)))
        if gnorm > 1e-6:
            raise RuntimeError(f"SCF not converged in the field {np.round(F, 6).tolist()} (|g| = {gnorm:.1e})")
    g = mf.nuc_grad_method()
    g.verbose = 0
    field_gradients(g, F)
    gr = np.asarray(g.kernel(), float)
    return float(mf.e_tot), gr, dipole_au(mf), mf


def _factory(symbols, coords, settings):
    from . import calc
    mol = calc.build_mol(symbols, coords, settings)

    def mk():
        return calc.make_mf(mol, settings)
    return mol, mk


def apt_finite_field(symbols, coords, settings, F=IR_FIELD, emit=_noop, grid_level=None):
    """Route (b): APT (3, natm, 3) from 7 SCF + gradient runs in fields 0, ±F e_a.

    DFT: the default grid of the app (the grid of the Hessian) unless ``grid_level`` is given.
    """
    mol, mk = _factory(symbols, coords, settings)
    grid = grid_level
    _, _, _, mf0 = scf_grad_in_field(mk, np.zeros(3), grid_level=grid)
    dm0 = mf0.make_rdm1()
    apt = np.zeros((3, mol.natm, 3))
    k = 0
    for a in range(3):
        gs = []
        for s in (1, -1):
            Fv = np.zeros(3)
            Fv[a] = s * F
            gs.append(scf_grad_in_field(mk, Fv, dm0=dm0, grid_level=grid)[1])
            k += 1
            emit("progress", fraction=0.85 + 0.1 * k / 6, text=tr(f"IR 強度（電場 {k}/6）", f"IR intensities (field {k}/6)"))
        apt[a] = -(gs[0] - gs[1]) / (2 * F)
    return apt


def raman_finite_field(symbols, coords, settings, F=RAMAN_FIELD, emit=_noop):
    """19 SCF + gradient runs: APT (3, natm, 3), dalpha (3, 3, natm, 3) (Bohr^2), alpha (3, 3) and mu0 (a.u.)."""
    mol, mk = _factory(symbols, coords, settings)
    grid = 4 if settings.get("theory") == "dft" else None
    natm = mol.natm
    total = 19
    done = [0]

    def run(Fv, dm0=None):
        out = scf_grad_in_field(mk, Fv, dm0=dm0, grid_level=grid)
        done[0] += 1
        emit("progress", fraction=0.02 + 0.96 * done[0] / total,
             text=tr(f"電場をかけた SCF と勾配 {done[0]}/{total}", f"SCF and gradient in an electric field {done[0]}/{total}"))
        emit("log", text=f"field {np.round(Fv, 5).tolist()}: E = {out[0]:.12f} Ha")
        return out

    _, g0, mu0, mf0 = run(np.zeros(3))
    dm0 = mf0.make_rdm1()
    E = np.eye(3) * F
    g, mu = {}, {}
    for a in range(3):
        for s in (1, -1):
            _, g[(a, s)], mu[(a, s)], _ = run(s * E[a], dm0)
    for a in range(3):
        for b in range(a + 1, 3):
            for s in (1, -1):
                for t in (1, -1):
                    g[(a, b, s, t)] = run(s * E[a] + t * E[b], dm0)[1]
    apt = np.zeros((3, natm, 3))
    dal = np.zeros((3, 3, natm, 3))
    alpha = np.zeros((3, 3))
    for a in range(3):
        apt[a] = -(g[(a, 1)] - g[(a, -1)]) / (2 * F)
        dal[a, a] = -(g[(a, 1)] + g[(a, -1)] - 2 * g0) / F ** 2
        alpha[:, a] = (mu[(a, 1)] - mu[(a, -1)]) / (2 * F)
    for a in range(3):
        for b in range(a + 1, 3):
            d = -(g[(a, b, 1, 1)] - g[(a, b, 1, -1)] - g[(a, b, -1, 1)] + g[(a, b, -1, -1)]) / (4 * F ** 2)
            dal[a, b] = dal[b, a] = d
    return apt, dal, 0.5 * (alpha + alpha.T), mu0


# ---------------------------------------------------------- intensities

def ir_intensities(apt, norm_mode):
    """km/mol per mode; norm_mode (nmode, natm, 3) as from harmonic_analysis."""
    dmu_dQ = np.einsum("xaj,iaj->ix", np.asarray(apt, float), np.asarray(norm_mode, float))
    return IR_KM_PER_MOL * np.sum(dmu_dQ ** 2, axis=1)


def raman_invariants(dalpha, norm_mode):
    """Per mode: a'^2 and gamma'^2 of dalpha/dQ in Å^4/amu."""
    d = np.einsum("abkj,ikj->iab", np.asarray(dalpha, float), np.asarray(norm_mode, float)) * BOHR_A ** 2
    a = np.trace(d, axis1=1, axis2=2) / 3
    g2 = 0.5 * ((d[:, 0, 0] - d[:, 1, 1]) ** 2 + (d[:, 1, 1] - d[:, 2, 2]) ** 2 + (d[:, 2, 2] - d[:, 0, 0]) ** 2
                + 6 * (d[:, 0, 1] ** 2 + d[:, 1, 2] ** 2 + d[:, 0, 2] ** 2))
    return a ** 2, g2


def raman_from_invariants(a2, g2):
    """Activity S (Å^4/amu) and depolarisation ratio (None when S is tiny)."""
    S = 45 * a2 + 7 * g2
    rho = 3 * g2 / (45 * a2 + 4 * g2) if S > TINY_RAMAN else None
    return float(S), (None if rho is None else float(rho))


def lorentzian_curve(centres, heights, fwhm, grid):
    """Sum of Lorentzians whose peak heights equal ``heights`` (the curve has the stick units)."""
    x = np.asarray(grid, float)[:, None]
    c = np.asarray(centres, float)[None, :]
    h = np.asarray(heights, float)[None, :]
    g = 0.5 * float(fwhm)
    if c.size == 0:
        return np.zeros(len(grid))
    return (h * g ** 2 / ((x - c) ** 2 + g ** 2)).sum(axis=1)


def spectrum_grid(freqs, fwhm, n=None):
    """Default wavenumber grid: 0 .. max(4000, highest + 5 FWHM), 1 point per cm^-1 (at most 6001)."""
    hi = max([4000.0] + [float(f) + 5 * fwhm for f in freqs])
    hi = float(np.ceil(hi / 100.0) * 100.0)
    n = int(n) if n else int(min(6001, hi + 1))
    return np.linspace(0.0, hi, n)


# ---------------------------------------------------------- selection rules

def _has_inversion(sym):
    if sym.get("kind") == "linear":
        return bool(sym.get("centro"))
    for R in sym.get("ops") or []:
        if np.allclose(np.asarray(R, float), -np.eye(3), atol=1e-6):
            return True
    return False


def selection_block(vib, sym, schoenflies=None):
    """``selection`` of a VibrationResult: per irrep of Γ_vib its IR / Raman activity and functions."""
    from . import symmetry
    kind = (sym or {}).get("kind")
    pg = schoenflies or (sym or {}).get("schoenflies") or ""
    out = {"point_group": pg, "point_group_html": symmetry.label_html(pg) if pg not in ("", "?") else pg,
           "kind": kind, "gamma_vib": vib.get("gamma_vib", ""), "gamma_vib_html": vib.get("gamma_vib_html", ""),
           "centrosymmetric": False, "mutual_exclusion": False, "irreps": [], "note": ""}
    try:
        fi = symmetry.function_irreps(sym or {})
    except Exception as exc:  # noqa: BLE001
        fi = None
        out["note"] = tr(f"選択律を求められませんでした（{type(exc).__name__}）．",
                         f"The selection rules could not be determined ({type(exc).__name__}).")
    if fi is None:
        if not out["note"]:
            out["note"] = tr("この点群では対称操作を指標表と対応づけられないため，選択律は示せません．",
                             "The selection rules cannot be shown, because the symmetry operations of this point group "
                             "could not be matched to a character table.")
        return out
    centro = _has_inversion(sym)
    out["centrosymmetric"] = centro
    vec = fi.get("vector") or {}
    quad = fi.get("quadratic") or {}
    for name, n in vib.get("gamma_vib_counts") or []:
        low = symmetry.lower_irrep(name)
        comps = list(vec.get(low) or [])
        funcs = list(quad.get(low) or [])
        out["irreps"].append({"irrep": low, "irrep_html": symmetry.irrep_html(name), "count": int(n),
                              "ir_active": bool(comps), "components": comps,
                              "raman_active": bool(funcs), "quadratic": funcs})
    if centro:
        out["mutual_exclusion"] = not any(r["ir_active"] and r["raman_active"] for r in out["irreps"])
    return out


# ------------------------------------------------ vibration job: IR + store

def ir_block(mf, mol, mo1_store, norm_modes, settings, symbols, coords, emit=_noop):
    """APT by route (c), or route (b) if that fails; returns (apt, info dict)."""
    t0 = time.perf_counter()
    apt = None
    reason = ""
    try:
        if "mo1" not in mo1_store:
            raise RuntimeError("CPHF solution was not captured")
        apt = apt_from_mo1(mf, mo1_store["mo1"])
        asr = sum_rule_error(apt, mol.charge)
        if not np.isfinite(apt).all() or asr > ASR_MAX:
            raise RuntimeError(f"acoustic sum rule violated ({asr:.2e})")
        method = "analytic"
    except Exception as exc:  # noqa: BLE001
        reason = f"{type(exc).__name__}: {exc}"
        emit("log", text=f"IR: analytic APT failed ({reason}); finite-field fallback")
        apt = None
    if apt is None:
        emit("stage", text=tr("IR 強度を電場をかけた計算で求めています（6 回）…",
                              "Calculating the IR intensities in an electric field (6 runs)…"))
        try:
            apt = apt_finite_field(symbols, coords, settings, emit=emit)
            method = "finite_field"
        except Exception as exc:  # noqa: BLE001
            emit("log", text=f"IR: finite-field APT failed: {type(exc).__name__}: {exc}")
            return None, {"method": "none", "method_label": "",
                          "note": tr("IR 強度を計算できませんでした．振動数と既約表現は使えます．",
                                     "The IR intensities could not be calculated. The frequencies and the irreducible "
                                     "representations can still be used."),
                          "detail": f"{reason}; {type(exc).__name__}: {exc}"}
    asr = sum_rule_error(apt, mol.charge)
    label = {"analytic": tr("解析的（ヘシアンの CPHF 解から）", "analytic (from the CPHF solution of the Hessian)"),
             "finite_field": tr("有限電場（電場をかけた SCF 6 回）", "finite field (6 SCF runs in an electric field)")}[method]
    info = {"method": method, "method_label": label, "unit": "km/mol",
            "sum_rule_error_au": asr, "timing_s": round(time.perf_counter() - t0, 3), "note": ""}
    if method == "finite_field":
        info["note"] = tr("解析的な方法が使えなかったため，有限電場で IR 強度を求めました．",
                          "The analytic method could not be used, so the IR intensities were calculated with a finite "
                          "electric field.")
        info["detail"] = reason
    emit("log", text=f"IR intensities: {method}, sum rule {asr:.1e}, {info['timing_s']:.2f} s")
    return apt, info


LOW_FREQ_CM = 100.0


def low_freq_note(freqs, settings):
    """Note when DFT is used and real modes below LOW_FREQ_CM exist (they are sensitive to
    the integration grid of the exchange-correlation term), else None."""
    if settings.get("theory") != "dft":
        return None
    low = [float(f) for f in freqs if 0 < float(f) < LOW_FREQ_CM]
    if not low:
        return None
    lst = tr("，", ", ").join(f"{f:.0f}" for f in sorted(low)[:4]) + (tr("，…", ", …") if len(low) > 4 else "")
    return tr(f"{LOW_FREQ_CM:.0f} cm⁻¹ より低い振動数（{lst} cm⁻¹）があります．DFT の低い振動数は，交換相関エネルギーの"
              "数値積分に使う格子に敏感です（例: Ar₂ の伸縮振動は粗い格子で 49 cm⁻¹，十分細かい格子で 64 cm⁻¹）．"
              "10 cm⁻¹ 程度の誤差はありうるものとして見てください．",
              f"There are frequencies below {LOW_FREQ_CM:.0f} cm⁻¹ ({lst} cm⁻¹). Low DFT frequencies are sensitive to the grid "
              "used for the numerical integration of the exchange-correlation energy (e.g. the stretching vibration of Ar₂ is "
              "49 cm⁻¹ with a coarse grid and 64 cm⁻¹ with a sufficiently fine grid). Expect errors of about 10 cm⁻¹.")


def augment_vibration(vib, *, mf, mol, mo1_store, norm_modes, freqs, settings, sym, symbols, coords, emit=_noop):
    """Add IR intensities, the selection rules and the thermochemistry at 298.15 K / 1 atm to a
    VibrationResult; the arrays later steps need go to ``vib["_arrays"]`` (popped by the runner)."""
    from . import thermo
    apt, info = ir_block(mf, mol, mo1_store, norm_modes, settings, symbols, coords, emit)
    if apt is not None:
        I = ir_intensities(apt, norm_modes)
        for m in vib["modes"]:
            m["ir_intensity"] = float(I[m["index"]])
        for lv in vib["levels"]:
            lv["ir_intensity"] = float(sum(I[i] for i in lv["modes"]))
        info["max_intensity"] = float(I.max()) if len(I) else 0.0
    else:
        for m in vib["modes"]:
            m["ir_intensity"] = None
        for lv in vib["levels"]:
            lv["ir_intensity"] = None
    vib["ir"] = info
    vib["selection"] = selection_block(vib, sym, sym.get("schoenflies"))
    vib["low_freq_note"] = low_freq_note(freqs, settings)
    masses = np.asarray(mol.atom_mass_list(isotope_avg=True), float)
    tinp = {"masses": masses.tolist(), "coords_bohr": np.asarray(mol.atom_coords(), float).tolist(),
            "freqs_cm": [float(f) for f in freqs], "e_tot_ha": float(vib["e_tot_ha"]),
            "spin": int(settings.get("spin", 0)), "schoenflies": sym.get("schoenflies") or "",
            "linear": bool(vib.get("linear"))}
    try:
        vib["thermo"] = thermo.compute(tinp, 298.15, 1.0)
    except Exception as exc:  # noqa: BLE001
        emit("log", text=f"thermo failed: {type(exc).__name__}: {exc}")
        vib["thermo"] = None
    vib["_arrays"] = {"norm_mode": np.asarray(norm_modes, float), "apt": apt, "thermo_input": tinp}
    return vib


# ------------------------------------------------------------------- CSV

def spectrum_csv(sticks, fwhm, scale, kind):
    """CSV text: the sticks, an empty line, then the broadened curve on a 1 cm^-1 grid.

    sticks: list of dicts {mode, label, irrep, freq_cm, value}; kind 'ir' or 'raman'.
    """
    unit = "km/mol" if kind == "ir" else "A^4/amu"
    col = "IR_intensity" if kind == "ir" else "Raman_activity"
    real = [s for s in sticks if s["freq_cm"] > 0 and s["value"] is not None]
    xs = [s["freq_cm"] * scale for s in real]
    grid = spectrum_grid(xs, fwhm)
    curve = lorentzian_curve(xs, [s["value"] for s in real], fwhm, grid)
    lines = [f"mode,label,irrep,wavenumber_cm-1,scaled_wavenumber_cm-1,{col}_{unit}"]
    for s in sticks:
        v = "" if s["value"] is None else f"{s['value']:.6f}"
        lines.append(f"{s['mode'] + 1},{s['label']},{s['irrep']},{s['freq_cm']:.4f},{s['freq_cm'] * scale:.4f},{v}")
    lines.append("")
    lines.append(f"wavenumber_cm-1,curve_{unit}(Lorentzian_FWHM_{fwhm:g}_cm-1_scale_{scale:g})")
    for x, y in zip(grid, curve):
        lines.append(f"{x:.2f},{y:.8g}")
    return "\n".join(lines) + "\n"
