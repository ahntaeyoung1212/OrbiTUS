// Pure logic of the CASSCF active-space selection (stage SD); no DOM, tested under node
// (tests/casscf_select_check.mjs).  The server repeats every check (engine/casscf.active_space);
// the messages here are the same, so the bar can say what is wrong before 実行.
import { L } from './strings.js';

export const LIMITS = { casscf: 12, casci: 14, roots: 4 };

/** Binomial coefficient (exact for the sizes used here). */
export function binom(n, k) {
  if (k < 0 || k > n) return 0;
  k = Math.min(k, n - k);
  let r = 1;
  for (let i = 1; i <= k; i++) r = (r * (n - k + i)) / i;
  return Math.round(r);
}

/** Number of determinants C(ncas, na) * C(ncas, nb). */
export function nDeterminants(ncas, na, nb) {
  if (na < 0 || nb < 0 || na > ncas || nb > ncas) return 0;
  return binom(ncas, na) * binom(ncas, nb);
}

/** Levels of the restricted channel, low → high energy: [{orbitals, electrons, energy_ev, label, irrep,
 * is_homo, is_lumo}].  Uses scf.levels.restricted (backend grouping of degenerate orbitals). */
export function restrictedLevels(scf) {
  if (!scf || !scf.channels || scf.channels.length !== 1 || scf.channels[0] !== 'restricted') return [];
  const orbs = (scf.orbitals && scf.orbitals.restricted) || [];
  let levels = scf.levels && scf.levels.restricted && scf.levels.restricted.length ? scf.levels.restricted : null;
  if (!levels) levels = orbs.map((o) => ({ orbitals: [o.index], electrons: o.occ, energy_ev: o.energy_ev, label: o.label, irrep: o.irrep }));
  const homo = scf.homo && scf.homo.channel === 'restricted' ? scf.homo.index : null;
  const lumo = scf.lumo && scf.lumo.channel === 'restricted' ? scf.lumo.index : null;
  return levels.slice().sort((a, b) => a.energy_ev - b.energy_ev).map((l) => ({
    orbitals: l.orbitals.slice(), electrons: Number(l.electrons) || 0, energy_ev: l.energy_ev, label: l.label || '',
    irrep: l.irrep || '', is_homo: homo !== null && l.orbitals.indexOf(homo) >= 0, is_lumo: lumo !== null && l.orbitals.indexOf(lumo) >= 0,
  }));
}

/** Dimension of the irrep named in an orbital label ('1e1g' → 2, '2t2' → 3, '1πu' → 2, '3σg' → 1); as engine/casscf.degenerate_dim. */
export function degenerateDim(label) {
  const m = /^\d+([a-zσπδφ])/.exec(String(label || ''));
  if (!m) return 1;
  return { e: 2, t: 3, g: 4, h: 5, π: 2, δ: 2, φ: 2 }[m[1]] || 1;
}

/**
 * Selection units: the levels, with levels that carry the same label of a degenerate irrep merged
 * (an ROHF of a Π radical gives the two π components different energies but the same label '1π').
 * Same fields as restrictedLevels; energy_ev = lowest member, sorted by it.
 */
export function mergeSets(levels) {
  const out = [];
  const byLabel = new Map();
  for (const l of levels) {
    const key = l.label && degenerateDim(l.label) > 1 ? l.label : null;
    const u = key ? byLabel.get(key) : null;
    if (u) {
      u.orbitals = sortNum([...u.orbitals, ...l.orbitals]);
      u.electrons += l.electrons;
      u.is_homo = u.is_homo || l.is_homo;
      u.is_lumo = u.is_lumo || l.is_lumo;
      u.merged = true;
      continue;
    }
    const n = Object.assign({}, l, { orbitals: l.orbitals.slice() });
    out.push(n);
    if (key) byLabel.set(key, n);
  }
  return out.sort((a, b) => a.energy_ev - b.energy_ev);
}

/** Degenerate sets cut by a selection: [{label, missing: [MO index]}], ordered by the first missing index
 * (labels of all orbitals from scf.orbitals.restricted); as engine/casscf.split_sets. */
export function splitSets(orbs, selected) {
  const set = new Set(selected);
  const groups = new Map();
  for (const o of orbs) {
    if (o.label && degenerateDim(o.label) > 1) {
      if (!groups.has(o.label)) groups.set(o.label, []);
      groups.get(o.label).push(o.index);
    }
  }
  const out = [];
  for (const [label, idx] of groups) {
    const inside = idx.filter((i) => set.has(i));
    if (inside.length && inside.length < idx.length) out.push({ label, missing: sortNum(idx.filter((i) => !set.has(i))) });
  }
  return out.sort((a, b) => a.missing[0] - b.missing[0]);
}

/** The level that holds MO `index` (1-based), or null. */
export function levelOf(levels, index) {
  return levels.find((l) => l.orbitals.indexOf(index) >= 0) || null;
}

const sortNum = (a) => a.slice().sort((x, y) => x - y);

/** Toggle a whole (degenerate) level: all of its orbitals in, or (when all are in) all out. */
export function toggleLevel(selected, level) {
  const set = new Set(selected);
  const all = level.orbitals.every((i) => set.has(i));
  for (const i of level.orbitals) {
    if (all) set.delete(i);
    else set.add(i);
  }
  return sortNum([...set]);
}

/** Expand a list of MO indices to whole levels (a degenerate set is always taken as a whole). */
export function wholeLevels(levels, selected) {
  const set = new Set();
  for (const i of selected) {
    const l = levelOf(levels, i);
    if (l) for (const j of l.orbitals) set.add(j);
  }
  return sortNum([...set]);
}

/** Preset 「HOMO−k 〜 LUMO+k」: k+1 occupied levels up to the HOMO level and k+1 empty levels from the LUMO level. */
export function presetRange(levels, below, above) {
  const h = levels.findIndex((l) => l.is_homo);
  const u = levels.findIndex((l) => l.is_lumo);
  if (h < 0 || u < 0) return [];
  const out = [];
  for (let k = Math.max(0, h - below); k <= h; k++) out.push(...levels[k].orbitals);
  for (let k = u; k <= Math.min(levels.length - 1, u + above); k++) out.push(...levels[k].orbitals);
  return sortNum([...new Set(out)]);
}

/** Occupation of MO index (1-based) from the SCF result. */
function occOf(scf, i) {
  const o = scf.orbitals.restricted[i - 1];
  return o ? Number(o.occ) || 0 : 0;
}

/**
 * Electron count and determinants of a selection, with the same refusals as the server.
 * opts: {spin (2S), casci}.  Returns {ncas, nel, na, nb, ndet, ok, code, message}.
 */
export function countSpace(scf, selected, opts) {
  const o = opts || {};
  const casci = !!o.casci;
  const sel = sortNum([...new Set(selected || [])]);
  const ncas = sel.length;
  const orbs = (scf && scf.orbitals && scf.orbitals.restricted) || [];
  const out = { ncas, nel: 0, na: 0, nb: 0, ndet: 0, ok: false, code: '', message: '' };
  const fail = (code, message) => Object.assign(out, { ok: false, code, message });
  if (!ncas) return fail('cas_empty', L('活性空間の軌道を 1 つ以上選んでください．', 'Choose at least one orbital for the active space.'));
  let nel = 0;
  for (const i of sel) nel += occOf(scf, i);
  out.nel = Math.round(nel);
  const limit = casci ? LIMITS.casci : LIMITS.casscf;
  if (ncas > limit) {
    const what = casci ? 'CASCI' : 'CASSCF';
    return fail('cas_too_large', L(`活性空間の軌道が ${ncas} 個あります．${what} で扱えるのは ${limit} 個までです（行列式の数が急に増えて計算が終わらなくなるため）．軌道を減らしてください．`,
      `The active space has ${ncas} orbitals. ${what} can handle at most ${limit} (the number of determinants grows so fast that the calculation would not finish). Remove some orbitals.`));
  }
  const set = new Set(sel);
  const single = orbs.filter((x) => !set.has(x.index) && Math.abs(Number(x.occ) - 1) < 0.5).map((x) => x.index);
  if (single.length) {
    return fail('cas_open_shell', L(`不対電子の入った軌道（MO ${single.join(', ')}）は活性空間に入れてください．活性空間の外の軌道は電子 2 個か 0 個でなければなりません．`,
      `Orbitals with an unpaired electron (MO ${single.join(', ')}) must be in the active space. Orbitals outside the active space must hold 2 or 0 electrons.`));
  }
  const cut = splitSets(orbs, sel);
  if (cut.length) {
    return fail('cas_split_set', L(`${cut[0].label} は縮退した組の軌道です．組の残り（MO ${cut[0].missing.join(', ')}）も選んでください（縮退した組は必ずまとめて活性空間に入れます）．`,
      `${cut[0].label} belongs to a degenerate set. Choose the rest of the set (MO ${cut[0].missing.join(', ')}) too (a degenerate set always goes into the active space as a whole).`));
  }
  if (out.nel < 1) {
    return fail('cas_no_electrons', L('活性空間に電子がありません．電子の入った軌道（HOMO 側）も選んでください．',
      'There are no electrons in the active space. Choose occupied orbitals (on the HOMO side) too.'));
  }
  if (out.nel >= 2 * ncas) {
    return fail('cas_no_holes', L('活性空間に空きがありません．空の軌道（LUMO 側）も選んでください．',
      'The active space is completely filled. Choose virtual (empty) orbitals (on the LUMO side) too.'));
  }
  const spin = Number.isInteger(o.spin) ? o.spin : 0;
  if (spin < 0) return fail('bad_spin', L('スピン 2S は 0 以上にしてください．', 'Spin 2S must be 0 or larger.'));
  if ((out.nel - spin) % 2) {
    return fail('bad_spin', L(`活性空間の電子 ${out.nel} 個とスピン 2S = ${spin} とは偶奇が合いません．2S を${out.nel % 2 ? '奇数' : '偶数'}にしてください．`,
      `The number of active electrons (${out.nel}) and spin 2S = ${spin} must both be even or both be odd. Choose an ${out.nel % 2 ? 'odd' : 'even'} 2S.`));
  }
  out.na = (out.nel + spin) / 2;
  out.nb = (out.nel - spin) / 2;
  if (out.na > ncas) {
    return fail('bad_spin', L(`スピン 2S = ${spin} では α 電子 ${out.na} 個が活性空間の軌道 ${ncas} 個に入りきりません．2S を小さくするか，軌道を増やしてください．`,
      `With spin 2S = ${spin}, ${out.na} α electrons do not fit into ${ncas} active ${ncas === 1 ? 'orbital' : 'orbitals'}. Choose a smaller 2S or add orbitals.`));
  }
  out.ndet = nDeterminants(ncas, out.na, out.nb);
  out.ok = true;
  return out;
}

/** 「CAS(6 電子，6 軌道)」 / 'CAS(6 electrons, 6 orbitals)' */
export function casText(nel, ncas) {
  return L(`CAS(${nel} 電子，${ncas} 軌道)`,
    `CAS(${nel} ${nel === 1 ? 'electron' : 'electrons'}, ${ncas} ${ncas === 1 ? 'orbital' : 'orbitals'})`);
}

/** Leading configurations sorted by weight with the sum of the listed weights (in %). */
export function listedWeight(configs) {
  return 100 * (configs || []).reduce((s, c) => s + (Number(c.weight) || 0), 0);
}

/** Pattern tokens for display: '2 2 ↑ ↓ 0 0' -> ['2', '2', '↑', '↓', '0', '0']. */
export function patternTokens(pattern) {
  return String(pattern || '').split(/\s+/).filter(Boolean);
}
