"""Thermochemistry of an ideal gas: rigid rotor, harmonic oscillator (RRHO).

Pure functions (numpy only, no PySCF): the input is what the vibration job
stored (``thermo_input``): masses (amu), coordinates (Bohr), harmonic
wavenumbers (cm^-1; imaginary ones stored as negative numbers), electronic
energy (Hartree), spin 2S, the Schoenflies symbol OrbiTUS shows and whether the
molecule is linear.

Formulas (per molecule, k = Boltzmann constant, q = partition function):

- translation: q = (2 pi m k T / h^2)^(3/2) k T / P; U = 3/2 kT, H = U + kT,
  S = k (5/2 + ln q)
- rotation, nonlinear: q = sqrt(pi) / sigma * (kT/h)^(3/2) / sqrt(A B C); U = 3/2 kT,
  S = k (3/2 + ln q); linear: q = kT / (sigma h B); U = kT, S = k (1 + ln q)
  (A, B, C rotational constants in Hz, sigma the rotational symmetry number)
- vibration, per real mode with theta = h c nu / k:
  U = k theta (1/2 + 1/(e^(theta/T) - 1)), S = k (x/(e^x - 1) - ln(1 - e^-x)), x = theta/T
- electronic: S = k ln(2S + 1); U = E_el
- E0 = E_el + ZPE, H = U + kT (ideal gas, pV = kT), G = H - T S.

The physical constants are those of PySCF 2.15 (``pyscf.data.nist``, CODATA
2014), so that the numbers agree with ``pyscf.hessian.thermo.thermo`` to
rounding; a test checks the constants against PySCF.
"""

from __future__ import annotations

import math

import numpy as np

from ..i18n import plural, tr

# CODATA 2014 (= pyscf.data.nist in PySCF 2.15)
KB = 1.38064852e-23                 # J/K
PLANCK = 6.62607004e-34             # J s
AVOGADRO = 6.022140857e23           # 1/mol
LIGHT_SPEED = 299792458.0           # m/s
AMU_KG = 1e-3 / AVOGADRO            # kg (= nist.ATOMIC_MASS)
HARTREE_J = 4.359744644911914e-18   # J
BOHR_M = 5.2917721092e-11           # m
HBAR = PLANCK / (2 * math.pi)

HARTREE_TO_EV = 27.211386245988     # same as engine.calc
HARTREE_TO_KJMOL = HARTREE_J * AVOGADRO / 1000.0
R_EH = KB / HARTREE_J               # Boltzmann constant in Hartree/K
ATM_PA = 101325.0

T_MIN, T_MAX = 1.0, 5000.0
P_MIN, P_MAX = 1e-6, 1e4            # atm


class ThermoError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def symmetry_number(schoenflies):
    """Rotational symmetry number from the Schoenflies symbol OrbiTUS shows.

    C1, Cs, Ci -> 1; Cn, Cnv, Cnh -> n; Dn, Dnd, Dnh -> 2n; S2n -> n;
    T, Td, Th -> 12; O, Oh -> 24; I, Ih -> 60; C∞v -> 1; D∞h -> 2; atom (Kh) -> 1.
    Returns None for an unknown symbol ("?" or a group not in this list).
    """
    s = str(schoenflies or "").strip()
    s = s.replace("∞", "inf").replace("oo", "inf")
    if s in ("C1", "Cs", "Ci", "Kh", "Cinfv", "Coov", "SO3"):
        return 1
    if s in ("Dinfh",):
        return 2
    if s in ("T", "Td", "Th"):
        return 12
    if s in ("O", "Oh"):
        return 24
    if s in ("I", "Ih"):
        return 60
    digits = "".join(ch for ch in s[1:] if ch.isdigit())
    rest = s[1 + len(digits):] if digits else ""
    if not digits or s[1:1 + len(digits)] != digits or rest not in ("", "v", "h", "d"):
        return None
    n = int(digits)
    if n < 1:
        return None
    if s[0] == "C" and rest in ("", "v", "h"):
        return n
    if s[0] == "D" and rest in ("", "d", "h"):
        return 2 * n
    if s[0] == "S" and rest == "" and n % 2 == 0:
        return n // 2
    return None


def rotational_constants(masses, coords_bohr):
    """Principal moments (amu Bohr^2, ascending) and rotational constants (GHz, cm^-1, K).

    A zero moment (linear molecule, atom) gives an infinite constant, reported as None.
    """
    m = np.asarray(masses, float)
    X = np.asarray(coords_bohr, float)
    X = X - (m[:, None] * X).sum(0) / m.sum()
    im = np.einsum("z,zr,zs->rs", m, X, X)
    im = np.eye(3) * np.trace(im) - im
    w = np.sort(np.linalg.eigvalsh(im))
    w[np.abs(w) < 1e-9] = 0.0
    unit_im = AMU_KG * BOHR_M ** 2
    hz = [HBAR / (4 * math.pi * unit_im * x) if x > 0 else None for x in w]
    ghz = [None if v is None else v * 1e-9 for v in hz]
    cm = [None if v is None else v / LIGHT_SPEED * 1e-2 for v in hz]
    kel = [None if v is None else PLANCK * v / KB for v in hz]
    return w, ghz, cm, kel, hz


def _rotor(inp):
    n = len(inp["masses"])
    if n == 1:
        return "atom"
    return "linear" if inp.get("linear") else "nonlinear"


def compute(inp, temperature=298.15, pressure_atm=1.0):
    """ThermoResult (JSON-ready) at one temperature (K) and pressure (atm)."""
    T = float(temperature)
    P_atm = float(pressure_atm)
    if not (math.isfinite(T) and T_MIN <= T <= T_MAX):
        raise ThermoError("bad_options", tr(f"温度は {T_MIN:g} K から {T_MAX:g} K の間で指定してください．",
                                            f"The temperature must be between {T_MIN:g} K and {T_MAX:g} K."))
    if not (math.isfinite(P_atm) and P_MIN <= P_atm <= P_MAX):
        raise ThermoError("bad_options", tr("圧力は 0.000001 atm から 10000 atm の間で指定してください．",
                                            "The pressure must be between 0.000001 atm and 10000 atm."))
    P = P_atm * ATM_PA
    m = np.asarray(inp["masses"], float)
    e_el = float(inp["e_tot_ha"])
    spin = int(inp.get("spin", 0))
    mult = spin + 1
    rotor = _rotor(inp)
    pg = inp.get("schoenflies") or ""
    sigma = symmetry_number(pg)
    warnings = []
    if sigma is None:
        warnings.append(tr(
            f"点群（{pg or '?'}）から回転対称数 σ を決められないので，σ = 1 として計算しました．",
            f"The rotational symmetry number σ cannot be determined from the point group ({pg or '?'}), so σ = 1 was used."))
        sigma_used = 1
    else:
        sigma_used = sigma

    # translation
    mass_kg = m.sum() * AMU_KG
    q_trans = (2 * math.pi * mass_kg * KB * T / PLANCK ** 2) ** 1.5 * KB * T / P
    u_trans = 1.5 * R_EH * T
    s_trans = R_EH * (2.5 + math.log(q_trans))
    cv_trans = 1.5 * R_EH

    # rotation
    _, ghz, cm, kel, hz = rotational_constants(m, inp["coords_bohr"])
    if rotor == "atom":
        u_rot = s_rot = cv_rot = 0.0
    elif rotor == "linear":
        B = [v for v in hz if v is not None]
        B = min(B) if B else None
        if B is None:
            raise ThermoError("bad_geometry", tr("回転定数を求められませんでした．",
                                                 "The rotational constants could not be determined."))
        q_rot = KB * T / (sigma_used * PLANCK * B)
        u_rot = R_EH * T
        s_rot = R_EH * (1 + math.log(q_rot))
        cv_rot = R_EH
    else:
        if any(v is None for v in hz):
            raise ThermoError("bad_geometry", tr(
                "回転定数を求められませんでした（直線分子として扱われていません）．",
                "The rotational constants could not be determined (the molecule was not treated as linear)."))
        q_rot = (KB * T / PLANCK) ** 1.5 * math.sqrt(math.pi) / (sigma_used * math.sqrt(hz[0] * hz[1] * hz[2]))
        u_rot = 1.5 * R_EH * T
        s_rot = R_EH * (1.5 + math.log(q_rot))
        cv_rot = 1.5 * R_EH

    # vibration (real modes only)
    freqs = np.asarray(inp.get("freqs_cm") or [], float)
    real = freqs[freqs > 0]
    n_imag = int(np.sum(freqs < 0))
    theta = PLANCK * LIGHT_SPEED * 100.0 * real / KB
    zpe = R_EH * 0.5 * float(theta.sum())
    if len(theta):
        x = theta / max(T, 1e-14)
        e = np.exp(-x)
        u_vib = float(R_EH * (theta * (0.5 + e / (1 - e))).sum())
        s_vib = float(R_EH * (x * e / (1 - e) - np.log(1 - e)).sum())
        cv_vib = float(R_EH * (e * x ** 2 / (1 - e) ** 2).sum())
    else:
        u_vib = s_vib = cv_vib = 0.0
    if n_imag:
        warnings.append(tr(
            f"虚数振動数が {n_imag} 個あります．この構造はエネルギー極小ではないので，"
            "虚数振動数を除いて計算しました（参考値）．",
            f"There {plural(n_imag, 'is', 'are')} {n_imag} imaginary {plural(n_imag, 'frequency', 'frequencies')}. "
            "This structure is not an energy minimum, so the imaginary frequencies were left out of the calculation "
            "(the values are only a rough guide)."))
    n_low = int(np.sum((real > 0) & (real < 50.0)))
    if n_low:
        warnings.append(tr(
            f"50 cm⁻¹ より低い振動数が {n_low} 個あります．調和振動子近似ではその振動のエントロピーが大きく出すぎることがあります．",
            f"There {plural(n_low, 'is', 'are')} {n_low} {plural(n_low, 'frequency', 'frequencies')} below 50 cm⁻¹. The harmonic "
            f"oscillator approximation can overestimate the entropy of {plural(n_low, 'this vibration', 'these vibrations')}."))

    # electronic
    s_el = R_EH * math.log(mult)

    u_tot = e_el + u_trans + u_rot + u_vib
    h_tot = u_tot + R_EH * T
    s_tot = s_trans + s_rot + s_vib + s_el
    g_tot = h_tot - T * s_tot
    e0 = e_el + zpe
    kj = HARTREE_TO_KJMOL
    jmk = HARTREE_TO_KJMOL * 1000.0

    return {
        "temperature_k": T, "pressure_atm": P_atm, "pressure_pa": P,
        "rotor": rotor, "point_group": pg, "symmetry_number": sigma_used, "symmetry_number_known": sigma is not None,
        "multiplicity": mult,
        "rotational_constants_ghz": ghz, "rotational_constants_cm": cm, "rotational_temperatures_k": kel,
        "n_modes_used": int(len(real)), "n_imaginary": n_imag,
        "e_el_ha": e_el, "e_el_ev": e_el * HARTREE_TO_EV,
        "zpe_ha": zpe, "zpe_kjmol": zpe * kj, "zpe_ev": zpe * HARTREE_TO_EV,
        "e0_ha": e0, "e0_ev": e0 * HARTREE_TO_EV,
        # thermal corrections to U (vibration without the ZPE), kJ/mol
        "u_trans_kjmol": u_trans * kj, "u_rot_kjmol": u_rot * kj, "u_vib_kjmol": (u_vib - zpe) * kj,
        "pv_kjmol": R_EH * T * kj,
        "u_ha": u_tot, "u_ev": u_tot * HARTREE_TO_EV,
        "h_ha": h_tot, "h_ev": h_tot * HARTREE_TO_EV,
        "g_ha": g_tot, "g_ev": g_tot * HARTREE_TO_EV,
        "u_minus_e0_kjmol": (u_tot - e0) * kj, "h_minus_e0_kjmol": (h_tot - e0) * kj,
        "g_minus_e0_kjmol": (g_tot - e0) * kj, "ts_kjmol": T * s_tot * kj,
        "h_corr_kjmol": (h_tot - e_el) * kj, "g_corr_kjmol": (g_tot - e_el) * kj,
        "s_trans_jmolk": s_trans * jmk, "s_rot_jmolk": s_rot * jmk, "s_vib_jmolk": s_vib * jmk,
        "s_elec_jmolk": s_el * jmk, "s_tot_jmolk": s_tot * jmk,
        "cv_trans_jmolk": cv_trans * jmk, "cv_rot_jmolk": cv_rot * jmk, "cv_vib_jmolk": cv_vib * jmk,
        "cv_tot_jmolk": (cv_trans + cv_rot + cv_vib) * jmk,
        "cp_tot_jmolk": (cv_trans + cv_rot + cv_vib + R_EH) * jmk,
        "warnings": warnings,
    }


def curve(inp, pressure_atm=1.0, t_min=50.0, t_max=1000.0, n=96):
    """H(T) - H(0), -T S(T) and G(T) - E0 (kJ/mol) on a temperature grid (H(0) = E0)."""
    try:
        t_min, t_max, n = float(t_min), float(t_max), int(n)
    except (TypeError, ValueError):
        raise ThermoError("bad_options", tr("温度範囲と点の数は数値で指定してください．",
                                            "The temperature range and the number of points must be numbers."))
    if not (T_MIN <= t_min < t_max <= T_MAX):
        raise ThermoError("bad_options", tr(
            f"温度範囲は {T_MIN:g} K ≦ 最小 < 最大 ≦ {T_MAX:g} K にしてください．",
            f"The temperature range must satisfy {T_MIN:g} K ≤ minimum < maximum ≤ {T_MAX:g} K."))
    if not 2 <= n <= 1000:
        raise ThermoError("bad_options", tr("点の数は 2 から 1000 の間にしてください．",
                                            "The number of points must be between 2 and 1000."))
    Ts = np.linspace(t_min, t_max, n)
    out = {"pressure_atm": float(pressure_atm), "temperature_k": [], "h_minus_h0_kjmol": [],
           "minus_ts_kjmol": [], "g_minus_e0_kjmol": []}
    for T in Ts:
        r = compute(inp, float(T), pressure_atm)
        out["temperature_k"].append(float(T))
        out["h_minus_h0_kjmol"].append(r["h_minus_e0_kjmol"])
        out["minus_ts_kjmol"].append(-r["ts_kjmol"])
        out["g_minus_e0_kjmol"].append(r["g_minus_e0_kjmol"])
    return out


def csv_text(res, crv):
    """thermo_csv: the table at the chosen T, P, then the curve."""
    rows = [
        ("temperature", res["temperature_k"], "K"), ("pressure", res["pressure_atm"], "atm"),
        ("point_group", res["point_group"], ""), ("symmetry_number", res["symmetry_number"], ""),
        ("multiplicity", res["multiplicity"], ""), ("imaginary_modes_left_out", res["n_imaginary"], ""),
        ("E_el", res["e_el_ha"], "Hartree"), ("ZPE", res["zpe_kjmol"], "kJ/mol"),
        ("E0=E_el+ZPE", res["e0_ha"], "Hartree"),
        ("U_trans", res["u_trans_kjmol"], "kJ/mol"), ("U_rot", res["u_rot_kjmol"], "kJ/mol"),
        ("U_vib_thermal(without ZPE)", res["u_vib_kjmol"], "kJ/mol"), ("pV=RT", res["pv_kjmol"], "kJ/mol"),
        ("S_trans", res["s_trans_jmolk"], "J/(mol K)"), ("S_rot", res["s_rot_jmolk"], "J/(mol K)"),
        ("S_vib", res["s_vib_jmolk"], "J/(mol K)"), ("S_elec", res["s_elec_jmolk"], "J/(mol K)"),
        ("S_total", res["s_tot_jmolk"], "J/(mol K)"), ("Cv_total", res["cv_tot_jmolk"], "J/(mol K)"),
        ("U", res["u_ha"], "Hartree"), ("H", res["h_ha"], "Hartree"), ("G", res["g_ha"], "Hartree"),
        ("H-E_el", res["h_corr_kjmol"], "kJ/mol"), ("G-E_el", res["g_corr_kjmol"], "kJ/mol"),
    ]
    lines = ["quantity,value,unit"]
    for name, v, unit in rows:
        val = f"{v:.10f}" if isinstance(v, float) else str(v)
        lines.append(f"{name},{val},{unit}")
    lines.append("")
    lines.append("T_K,H(T)-H(0)_kJ/mol,-TS_kJ/mol,G(T)-E0_kJ/mol")
    for T, a, b, c in zip(crv["temperature_k"], crv["h_minus_h0_kjmol"], crv["minus_ts_kjmol"],
                          crv["g_minus_e0_kjmol"]):
        lines.append(f"{T:.4f},{a:.6f},{b:.6f},{c:.6f}")
    return "\n".join(lines) + "\n"
