// Pure helpers of the 「配位子場」 tab (stage SL): no DOM (checked under node by
// tests/ligandfield_check.mjs).
import { L } from './strings.js';

/** d-block elements (groups 3–12 of periods 4–6). */
export const D_BLOCK = {
  Sc: 3, Ti: 4, V: 5, Cr: 6, Mn: 7, Fe: 8, Co: 9, Ni: 10, Cu: 11, Zn: 12,
  Y: 3, Zr: 4, Nb: 5, Mo: 6, Tc: 7, Ru: 8, Rh: 9, Pd: 10, Ag: 11, Cd: 12,
  La: 3, Hf: 4, Ta: 5, W: 6, Re: 7, Os: 8, Ir: 9, Pt: 10, Au: 11, Hg: 12,
};

const Z = {
  H: 1, He: 2, Li: 3, Be: 4, B: 5, C: 6, N: 7, O: 8, F: 9, Ne: 10, Na: 11, Mg: 12, Al: 13, Si: 14, P: 15, S: 16,
  Cl: 17, Ar: 18, K: 19, Ca: 20, Sc: 21, Ti: 22, V: 23, Cr: 24, Mn: 25, Fe: 26, Co: 27, Ni: 28, Cu: 29, Zn: 30,
  Ga: 31, Ge: 32, As: 33, Se: 34, Br: 35, Kr: 36, Rb: 37, Sr: 38, Y: 39, Zr: 40, Nb: 41, Mo: 42, Tc: 43, Ru: 44,
  Rh: 45, Pd: 46, Ag: 47, Cd: 48, In: 49, Sn: 50, Sb: 51, Te: 52, I: 53, Xe: 54, Cs: 55, Ba: 56, La: 57,
  Hf: 72, Ta: 73, W: 74, Re: 75, Os: 76, Ir: 77, Pt: 78, Au: 79, Hg: 80, Tl: 81, Pb: 82, Bi: 83,
};

export function atomicNumber(el) { return Z[el] || 0; }

/** Indices of the d-block atoms of a list of element symbols. */
export function dBlockAtoms(symbols) {
  const out = [];
  symbols.forEach((s, i) => { if (D_BLOCK[s] !== undefined) out.push(i); });
  return out;
}

/** Number of electrons of a set of atoms with a charge. */
export function electronCount(symbols, atoms, charge) {
  let n = 0;
  for (const i of atoms) n += atomicNumber(symbols[i]);
  return n - (charge | 0);
}

/** Formal dⁿ of a metal with this charge (0…10), else null. */
export function dCount(symbol, charge) {
  const g = D_BLOCK[symbol];
  if (g === undefined) return null;
  const n = g - (charge | 0);
  return n >= 0 && n <= 10 ? n : null;
}

/** Hill formula of a set of atoms ('H2O' kept conventional is not needed here). */
export function hillFormula(symbols, atoms) {
  const c = {};
  for (const i of atoms) c[symbols[i]] = (c[symbols[i]] || 0) + 1;
  let keys = Object.keys(c);
  if (c.C) keys = ['C'].concat(c.H ? ['H'] : [], keys.filter((k) => k !== 'C' && k !== 'H').sort());
  else keys.sort();
  return keys.map((k) => `${k}${c[k] > 1 ? c[k] : ''}`).join('');
}

const SUP = { 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹', '+': '⁺', '-': '⁻', '−': '⁻' };
const SUB = { 0: '₀', 1: '₁', 2: '₂', 3: '₃', 4: '₄', 5: '₅', 6: '₆', 7: '₇', 8: '₈', 9: '₉' };

/** 'Ti', 4 -> 'Ti⁴⁺'; 'F6', -6 -> 'F₆⁶⁻'; '(CO)6', 0 -> '(CO)₆'. */
export function ionLabel(name, charge) {
  const q = charge | 0;
  const base = String(name).replace(/\d/g, (d) => SUB[d]);
  if (!q) return base;
  const t = `${Math.abs(q) > 1 ? Math.abs(q) : ''}${q > 0 ? '+' : '-'}`;
  return base + t.replace(/./g, (ch) => SUP[ch] || ch);
}

/** 'd⁰', 'd⁶' … */
export function dText(n) {
  return n === null || n === undefined ? '' : `d${String(n).replace(/\d/g, (d) => SUP[d])}`;
}

/**
 * Aggregated links between levels: for every molecular level L and fragment level F,
 * w = Σ_{i∈L, j∈F} W_ij / deg(L) (the share of F in one orbital of L, averaged over L).
 * res: a fragdiagram result. Returns [{mol: levelIndex, fragment: k, frag: levelIndex, weight}]
 * with weight ≥ threshold, strongest first.
 */
export function levelLinks(res, threshold) {
  const thr = threshold === undefined ? 0.05 : threshold;
  const molLevelOf = new Map();
  res.molecule.levels.forEach((lv, k) => lv.orbitals.forEach((i) => molLevelOf.set(i, k)));
  const fragLevelOf = res.fragments.map((f) => {
    const m = new Map();
    f.levels.forEach((lv, k) => lv.orbitals.forEach((j) => m.set(j, k)));
    return m;
  });
  const acc = new Map();
  for (const l of res.links) {
    const L = molLevelOf.get(l.mo);
    const F = fragLevelOf[l.fragment] ? fragLevelOf[l.fragment].get(l.orbital) : undefined;
    if (L === undefined || F === undefined) continue;
    const key = `${L}|${l.fragment}|${F}`;
    acc.set(key, (acc.get(key) || 0) + l.weight);
  }
  const out = [];
  for (const [key, w] of acc) {
    const [L, k, F] = key.split('|').map(Number);
    const ww = w / res.molecule.levels[L].orbitals.length;
    if (ww >= thr) out.push({ mol: L, fragment: k, frag: F, weight: ww });
  }
  out.sort((a, b) => b.weight - a.weight);
  return out;
}

/** Display name of a fragment orbital: '3d(1t2g)' for an atom, '1t2g', or '#5'. */
export function foName(fo) {
  if (fo.atomic && fo.label) return `${fo.atomic}(${fo.label})`;
  return fo.atomic || fo.label || `#${fo.index}`;
}

/**
 * Composition of molecular orbital `mo` (1-based): [{fragment, orbital, name, weight}] with
 * weight ≥ minW, strongest first, plus the totals per fragment.
 */
export function composition(res, mo, minW) {
  const min = minW === undefined ? 0.02 : minW;
  const parts = res.links.filter((l) => l.mo === mo && l.weight >= min)
    .map((l) => ({ fragment: l.fragment, orbital: l.orbital, weight: l.weight,
      name: foName(res.fragments[l.fragment].orbitals[l.orbital - 1]) }))
    .sort((a, b) => b.weight - a.weight);
  const o = res.molecule.orbitals[mo - 1];
  return { parts, totals: o ? o.fragment_weights.slice() : [] };
}

/** One line such as 'Ti⁴⁺ 3d(1t2g) 88 % + F₆⁶⁻ 1t2g 13 %'. */
export function compositionText(res, mo, minW) {
  const c = composition(res, mo, minW === undefined ? 0.05 : minW);
  return c.parts.map((p) => `${res.fragments[p.fragment].label} ${p.name} ${Math.round(p.weight * 100)} %`).join(' + ');
}

/** Molecular orbitals in which fragment orbital (k, j) is found, strongest first. */
export function whereGoes(res, k, j, minW) {
  const min = minW === undefined ? 0.05 : minW;
  return res.links.filter((l) => l.fragment === k && l.orbital === j && l.weight >= min)
    .sort((a, b) => b.weight - a.weight)
    .map((l) => ({ mo: l.mo, weight: l.weight, label: res.molecule.orbitals[l.mo - 1].label }));
}

/** Display shift of fragment k (eV): the engine's display_shift_ev when `shifted`, else 0. */
export function fragShift(res, k, shifted) {
  return shifted ? (Number(res.fragments[k].display_shift_ev) || 0) : 0;
}

/**
 * Energy window of 「価電子付近」: [HOMO − 8 eV, LUMO + 4 eV] of the molecule, widened to a fragment's
 * HOMO / LUMO when they lie within 6 eV of it. With `shifted`, the fragment columns are drawn shifted
 * by display_shift_ev (charged fragments: the bare ion's d levels lie tens of eV below the molecule's);
 * without it those levels stay outside and the diagram marks them as off scale.
 */
export function valenceWindow(res, shifted) {
  const h = res.homo ? res.homo.energy_ev : null;
  const l = res.lumo ? res.lumo.energy_ev : null;
  if (h === null && l === null) return null;
  let lo = (h !== null ? h : l) - 8;
  let hi = (l !== null ? l : h) + 4;
  res.fragments.forEach((f, k) => {
    const sh = fragShift(res, k, shifted);
    for (const e0 of [f.homo_ev, f.lumo_ev]) {
      if (e0 === null || e0 === undefined) continue;
      const e = e0 + sh;
      if (e < lo && e > lo - 6) lo = e - 1;
      if (e > hi && e < hi + 6) hi = e + 1;
    }
  });
  return [lo, hi];
}

/** Full energy range of all levels of the three columns (with 4 % padding). */
export function fullWindow(res, shifted) {
  let lo = Infinity;
  let hi = -Infinity;
  for (const lv of res.molecule.levels) { lo = Math.min(lo, lv.energy_ev); hi = Math.max(hi, lv.energy_ev); }
  res.fragments.forEach((f, k) => {
    const sh = fragShift(res, k, shifted);
    for (const lv of f.levels) { lo = Math.min(lo, lv.energy_ev + sh); hi = Math.max(hi, lv.energy_ev + sh); }
  });
  if (!isFinite(lo)) return [-10, 10];
  const pad = Math.max(1, (hi - lo) * 0.04);
  return [lo - pad, hi + pad];
}

/** Check the dialog's numbers: {ok, problems: [text]}. */
export function checkFragments(symbols, frags, molCharge) {
  const problems = [];
  const n = symbols.length;
  const seen = new Set();
  frags.forEach((f, k) => {
    const tag = 'AB'[k];
    if (!f.atoms.length) problems.push(L(`フラグメント ${tag} に原子がありません．`, `Fragment ${tag} has no atoms.`));
    for (const a of f.atoms) {
      if (seen.has(a)) problems.push(L(`原子 ${symbols[a]}${a + 1} が A と B の両方に入っています．`, `Atom ${symbols[a]}${a + 1} is in both A and B.`));
      seen.add(a);
    }
    if (!Number.isInteger(f.charge) || !Number.isInteger(f.spin)) {
      problems.push(L(`フラグメント ${tag} の電荷とスピンは整数にしてください．`, `The charge and the spin of fragment ${tag} must be integers.`));
      return;
    }
    const ne = electronCount(symbols, f.atoms, f.charge);
    if (f.atoms.length && ne <= 0) problems.push(L(`フラグメント ${tag} は電子が ${ne} 個になります．電荷を見直してください．`, `Fragment ${tag} would have ${ne} electrons. Check its charge.`));
    else if (f.atoms.length && (f.spin < 0 || (ne - f.spin) % 2 !== 0 || f.spin > ne)) {
      problems.push(L(`フラグメント ${tag} の電子は ${ne} 個です．スピン 2S は${ne % 2 ? '奇数（1, 3, …）' : '偶数（0, 2, …）'}にしてください．`,
        `Fragment ${tag} has ${ne} ${ne === 1 ? 'electron' : 'electrons'}. Its spin 2S must be ${ne % 2 ? 'odd (1, 3, …)' : 'even (0, 2, …)'}.`));
    }
  });
  if (seen.size !== n) problems.push(L('どちらのフラグメントにも入っていない原子があります．', 'Some atoms are in neither fragment.'));
  const sum = frags.reduce((s, f) => s + (f.charge | 0), 0);
  if (sum !== (molCharge | 0)) {
    const sg = (q) => (q > 0 ? `+${q}` : q < 0 ? `−${-q}` : '0');
    problems.push(L(`電荷の合計（${sg(sum)}）が分子の電荷（${sg(molCharge | 0)}）と合いません．`,
      `The sum of the charges (${sg(sum)}) does not match the charge of the molecule (${sg(molCharge | 0)}).`));
  }
  return { ok: problems.length === 0, problems, sum };
}
