// UV-vis spectrum math (no DOM): the same formula as engine/excited.py.
//   f = F ∫ ε dν̃   with F = 4 ln10 ε0 mₑc² / (N_A e²)  (ε in L mol⁻¹ cm⁻¹, ν̃ in cm⁻¹)
//   ε(ν̃) = K Σ (fₙ/σ) exp(−((ν̃ − ν̃ₙ)/σ)²),  K = 1 / (F √π),  σ = 1/e half-width in cm⁻¹.
// Checked by tests/excited_check.mjs (run from tests/test_excited.py).

export const EV_TO_NM = 1239.841984;
export const EV_TO_CM1 = 8065.543937;

const EPS0 = 8.8541878128e-12;
const ME_C2 = 9.1093837015e-31 * 299792458 * 299792458;
const NA = 6.02214076e23;
const QE = 1.602176634e-19;
/** f per ∫ε dν̃ (mol L⁻¹ cm²). */
export const F_INTEGRAL = 4 * Math.log(10) * EPS0 * ME_C2 / (NA * QE * QE) * 10;
/** Prefactor K of the Gaussian band (L mol⁻¹ cm⁻¹ · cm⁻¹). */
export const EPS_PREFACTOR = 1 / (F_INTEGRAL * Math.sqrt(Math.PI));

/** ε (L mol⁻¹ cm⁻¹) at the photon energies xs (eV) for states (eV) with strengths f; σ in eV. */
export function epsilonCurve(energies, f, sigmaEv, xs) {
  const s = sigmaEv * EV_TO_CM1;
  const out = new Array(xs.length).fill(0);
  if (!(s > 0)) return out;
  for (let n = 0; n < energies.length; n++) {
    const e = energies[n] * EV_TO_CM1;
    const a = f[n] / s;
    if (!(a > 0)) continue;
    for (let i = 0; i < xs.length; i++) {
      const d = (xs[i] * EV_TO_CM1 - e) / s;
      if (d > 7 || d < -7) continue;
      out[i] += a * Math.exp(-d * d);
    }
  }
  for (let i = 0; i < out.length; i++) out[i] *= EPS_PREFACTOR;
  return out;
}

/** Height of one state's band alone (its maximum): K f / σ. */
export function peakEpsilon(f, sigmaEv) {
  return EPS_PREFACTOR * f / (sigmaEv * EV_TO_CM1);
}

/** Energy grid (eV) covering the states ± 4σ, n points. */
export function energyGrid(energies, sigmaEv, n) {
  const lo = energies.length ? Math.max(0.05, Math.min.apply(null, energies) - 4 * sigmaEv) : 1;
  const hi = energies.length ? Math.max.apply(null, energies) + 4 * sigmaEv : 10;
  const m = Math.max(2, n | 0);
  const out = new Array(m);
  for (let i = 0; i < m; i++) out[i] = lo + (hi - lo) * i / (m - 1);
  return out;
}

/** eV <-> nm (the same map both ways). */
export function evNm(x) {
  return x > 0 ? EV_TO_NM / x : NaN;
}

/** Trapezoid ∫ y dx. */
export function trapz(xs, ys) {
  let s = 0;
  for (let i = 1; i < xs.length; i++) s += 0.5 * (ys[i] + ys[i - 1]) * (xs[i] - xs[i - 1]);
  return s;
}
