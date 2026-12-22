// Pure helpers of the IR / Raman views (no DOM; checked by tests/vibspec_check.mjs).

/** Sum of Lorentzians whose peak heights are the stick heights (same as engine/vibspec.py). */
export function lorentzian(centres, heights, fwhm, xs) {
  const g = fwhm / 2;
  const g2 = g * g;
  return xs.map((x) => {
    let s = 0;
    for (let k = 0; k < centres.length; k++) {
      const d = x - centres[k];
      s += heights[k] * g2 / (d * d + g2);
    }
    return s;
  });
}

/** Sticks per vibrational level (degenerate modes summed): [{level, mode, label, irrep, freq, value, deg}]. */
export function levelSticks(vib, valueOfMode) {
  const out = [];
  (vib.levels || []).forEach((lv, k) => {
    const vals = lv.modes.map((i) => valueOfMode(i));
    const known = vals.every((v) => typeof v === 'number' && isFinite(v));
    out.push({
      level: k, mode: lv.modes[0], label: lv.label, irrep: lv.irrep || '', freq: lv.freq_cm, deg: lv.degeneracy,
      value: known ? vals.reduce((a, b) => a + b, 0) : null, imaginary: !!lv.imaginary,
    });
  });
  return out;
}

/** Wavenumber grid 0 … max(4000, highest + 5 FWHM) rounded up to 100, about 1 point per 2 cm⁻¹. */
export function specGrid(xs, fwhm) {
  let hi = 4000;
  for (const x of xs) hi = Math.max(hi, x + 5 * fwhm);
  hi = Math.ceil(hi / 100) * 100;
  const n = Math.min(4001, Math.round(hi / 2) + 1);
  const out = new Array(n);
  for (let i = 0; i < n; i++) out[i] = (hi * i) / (n - 1);
  return out;
}

/** 'x2-y2' -> 'x²−y²' */
export function quadText(f) {
  return String(f).replace(/([xyz])2/g, '$1²').replace(/-/g, '−');
}


// ---------------------------------------------------------------- group theory against the numbers

/** A forbidden level counts as "zero" when its value is at most max(absTol, REL_ZERO × largest value). */
export const REL_ZERO = 1e-5;
export const ABS_ZERO = { ir: 1e-4, raman: 1e-4 };   // km/mol, Å⁴/amu

/**
 * Compare the computed values of the levels that group theory forbids with zero.
 * levels: vib.levels (flag 'ir_active' | 'raman_active': true, false, or null when no irrep was found);
 * valueOfLevel(k) → number | null.
 * Returns {nForbidden, nonzero: [level index], unassigned: [level index], maxForbidden, maxAll, tol, exact}.
 * exact: every forbidden level is zero and every level has an irrep.
 */
export function forbiddenCheck(levels, flag, valueOfLevel, absTol) {
  const vals = (levels || []).map((lv, k) => valueOfLevel(k));
  let maxAll = 0;
  for (const v of vals) if (typeof v === 'number' && isFinite(v)) maxAll = Math.max(maxAll, Math.abs(v));
  const tol = Math.max(absTol, REL_ZERO * maxAll);
  const out = { nForbidden: 0, nonzero: [], unassigned: [], maxForbidden: 0, maxAll, tol, exact: true };
  (levels || []).forEach((lv, k) => {
    const v = vals[k];
    if (lv[flag] === null || lv[flag] === undefined) { out.unassigned.push(k); return; }
    if (lv[flag]) return;
    out.nForbidden++;
    if (typeof v !== 'number' || !isFinite(v)) return;
    out.maxForbidden = Math.max(out.maxForbidden, Math.abs(v));
    if (Math.abs(v) > tol) out.nonzero.push(k);
  });
  out.exact = out.nonzero.length === 0 && out.unassigned.length === 0;
  return out;
}

// ---------------------------------------------------------------- thermochemistry inputs

export const T_RANGE = [1, 5000];
export const P_RANGE = [1e-6, 1e4];

/** Parse the T (K) and P (atm) fields: {T, P, errT, errP} (T / P null when invalid). */
export function parseThermoInputs(tText, pText) {
  const num = (s) => {
    const t = String(s === undefined || s === null ? '' : s).trim().replace(/，/g, '.'); // i18n-ok: a full-width comma typed by the user
    if (t === '') return NaN;
    return Number(t);
  };
  const T = num(tText);
  const P = num(pText);
  const okT = isFinite(T) && T >= T_RANGE[0] && T <= T_RANGE[1];
  const okP = isFinite(P) && P >= P_RANGE[0] && P <= P_RANGE[1];
  return { T: okT ? T : null, P: okP ? P : null, errT: !okT, errP: !okP };
}

// ---------------------------------------------------------------- point-group names

/** 'C2v' → 'C<sub>2v</sub>', 'Dinfh' → 'D<sub>∞h</sub>', 'Td' → 'T<sub>d</sub>', 'Kh' → 'K<sub>h</sub>'. */
export function pgHtml(pg) {
  const m = /^([A-Z])(.*)$/.exec(String(pg || '').replace(/inf/g, '∞'));
  if (!m) return String(pg || '?').replace(/[<>&]/g, '');
  const rest = m[2].replace(/[<>&]/g, '');
  return rest ? `${m[1]}<sub>${rest}</sub>` : m[1];
}
