// Pure helpers of the coordinate picker (coordpicker.js): no DOM, no state; checked by
// tests/reaction_check.mjs under node.

import { L } from './strings.js';

export const COORD_TYPES = ['bond', 'angle', 'dihedral'];
export const COORD_N = { bond: 2, angle: 3, dihedral: 4 };
export const COORD_NAMES = { bond: L('結合長', 'Bond length'), angle: L('結合角', 'Bond angle'), dihedral: L('二面角', 'Dihedral angle') };
export const COORD_UNITS = { bond: 'Å', angle: '°', dihedral: '°' };

function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
function norm(a) { return Math.sqrt(dot(a, a)); }

/** Value of a coordinate for coords [[x,y,z]] (Å, degrees; dihedral in (-180, 180]). */
export function measureCoord(coords, def) {
  if (!def || !coords) return null;
  const p = def.atoms.map((i) => coords[i]);
  if (p.some((x) => !x)) return null;
  if (def.type === 'bond') return norm(sub(p[0], p[1]));
  if (def.type === 'angle') {
    const a = sub(p[0], p[1]);
    const b = sub(p[2], p[1]);
    const c = dot(a, b) / (norm(a) * norm(b));
    return (Math.acos(Math.max(-1, Math.min(1, c))) * 180) / Math.PI;
  }
  const b0 = sub(p[0], p[1]);
  const b1 = sub(p[2], p[1]);
  const b2 = sub(p[3], p[2]);
  const n1 = norm(b1) || 1;
  const u = b1.map((x) => x / n1);
  const v = sub(b0, u.map((x) => x * dot(b0, u)));
  const w = sub(b2, u.map((x) => x * dot(b2, u)));
  const phi = (Math.atan2(dot(cross(u, v), w), dot(v, w)) * 180) / Math.PI;
  return phi <= -180 + 1e-9 ? 180 : phi;
}

/** Is def a well-formed coordinate for n atoms (right count, distinct, in range)? */
export function validCoord(def, n) {
  if (!def || !COORD_N[def.type] || !Array.isArray(def.atoms) || def.atoms.length !== COORD_N[def.type]) return false;
  if (new Set(def.atoms).size !== def.atoms.length) return false;
  return def.atoms.every((i) => Number.isInteger(i) && i >= 0 && i < n);
}

/** 'C1–C2–H3' (1-based names as the app shows atoms). */
export function coordLabel(elements, def) {
  return def.atoms.map((i) => `${elements[i]}${i + 1}`).join('–');
}

function neighbours(n, bonds) {
  const nb = Array.from({ length: n }, () => []);
  for (const b of bonds || []) {
    nb[b.i].push(b.j);
    nb[b.j].push(b.i);
  }
  return nb;
}

/**
 * A sensible default coordinate of the given type for a structure {atoms, bonds, angles}:
 * the first bond / angle, a dihedral i-j-k-l along bonds preferring heavy central atoms; for a
 * two-atom molecule the bond. null when the type does not exist (e.g. a dihedral in water).
 */
export function defaultCoord(structure, type) {
  if (!structure || !structure.atoms) return null;
  const n = structure.atoms.length;
  const el = structure.atoms.map((a) => a.el);
  const bonds = structure.bonds || [];
  if (type === 'bond') {
    if (n === 2) return { type, atoms: [0, 1] };
    if (!bonds.length) return n >= 2 ? { type, atoms: [0, 1] } : null;
    const heavy = bonds.find((b) => el[b.i] !== 'H' && el[b.j] !== 'H');
    const b = heavy || bonds[0];
    return { type, atoms: [b.i, b.j] };
  }
  const nb = neighbours(n, bonds);
  if (type === 'angle') {
    let best = null;
    for (let j = 0; j < n; j++) {
      if (nb[j].length < 2) continue;
      const [i, k] = nb[j].slice().sort((a, b) => a - b);
      const score = (el[j] !== 'H' ? 2 : 0);
      if (!best || score > best.score) best = { score, atoms: [i, j, k] };
    }
    return best ? { type, atoms: best.atoms } : null;
  }
  if (type === 'dihedral') {
    let best = null;
    for (const b of bonds) {
      for (const [j, k] of [[b.i, b.j], [b.j, b.i]]) {
        const is = nb[j].filter((x) => x !== k);
        const ls = nb[k].filter((x) => x !== j);
        if (!is.length || !ls.length) continue;
        const i = is.slice().sort((a, c) => a - c)[0];
        const l = ls.find((x) => x !== i);
        if (l === undefined) continue;
        const score = (el[j] !== 'H' ? 1 : 0) + (el[k] !== 'H' ? 1 : 0);
        if (!best || score > best.score) best = { score, atoms: [i, j, k, l] };
      }
    }
    return best ? { type, atoms: best.atoms } : null;
  }
  return null;
}

/** Coordinate from viewer picks (2 → bond, 3 → angle, 4 → dihedral) when that type is allowed. */
export function coordFromPicks(picks, types) {
  const t = { 2: 'bond', 3: 'angle', 4: 'dihedral' }[(picks || []).length];
  if (!t || (types && !types.includes(t))) return null;
  return { type: t, atoms: picks.slice() };
}


// ---------------- can a rigid move change this coordinate? (mirror of engine/geomove.py) ----------------

function component(nb, start, cut) {
  const seen = new Set([start]);
  const stack = [start];
  while (stack.length) {
    const u = stack.pop();
    for (const v of nb[u]) {
      if (cut && ((u === cut[0] && v === cut[1]) || (u === cut[1] && v === cut[0]))) continue;
      if (!seen.has(v)) { seen.add(v); stack.push(v); }
    }
  }
  return seen;
}

class MoveProblem extends Error {}

function sideAtoms(nb, a, b) {
  const bonded = nb[a].includes(b);
  const comp = component(nb, b, bonded ? [a, b] : null);
  if (comp.has(a)) {
    if (bonded) throw new MoveProblem('ring');
    throw new MoveProblem(L(`原子 ${a + 1} と原子 ${b + 1} は結合していませんが，同じ分子の中でつながっています．`
      + 'この 2 つの原子の間を，ほかの部分を変えずに動かすことはできません．結合している原子か，別々の分子（二量体など）の原子を選んでください．',
    `Atoms ${a + 1} and ${b + 1} are not bonded to each other, but they belong to the same molecule. `
      + 'The distance between them cannot be changed without changing other parts. Choose two bonded atoms, or atoms of two separate molecules (for example of a dimer).'));
  }
  return comp;
}

function angleDeg(X, i, j, k) {
  const a = [0, 1, 2].map((q) => X[i][q] - X[j][q]);
  const b = [0, 1, 2].map((q) => X[k][q] - X[j][q]);
  const c = (a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) / (Math.hypot(...a) * Math.hypot(...b));
  return (Math.acos(Math.max(-1, Math.min(1, c))) * 180) / Math.PI;
}

const RING_BOND = L('この結合は環の中にあるので，片側だけを動かすことができません．環の外の結合を選んでください．', 'This bond is in a ring, so it is not possible to move only one side. Choose a bond outside the ring.');
const RING_ANGLE = L('この角の 2 本の結合は環でつながっているので，片側だけを回すことができません．環の外の角を選んでください．', 'The two bonds of this angle are connected by a ring, so it is not possible to rotate only one side. Choose an angle outside the ring.');
const RING_DIH = L('この二面角の原子は中央の結合の両側でつながっているので，片側だけを回すことができません．', 'The two sides of the central bond of this dihedral angle are connected to each other, so it is not possible to rotate only one side.');

/**
 * Why a scan of def cannot move the atoms rigidly in structure {atoms, bonds} (text in the page language),
 * or '' when it can. Same rules as geomove.set_bond / set_angle / set_dihedral on the server.
 */
export function moveProblem(structure, def) {
  const n = structure.atoms.length;
  if (!validCoord(def, n)) return L('同じ原子を 2 回選んでいます．別々の原子を選んでください．', 'The same atom is chosen twice. Choose different atoms.');
  const nb = neighbours(n, structure.bonds);
  const X = structure.atoms.map((a) => [a.x, a.y, a.z]);
  const at = def.atoms;
  const sides = (a, b) => {
    const sb = sideAtoms(nb, a, b);
    if (nb[a].includes(b)) {
      const sa = new Set();
      for (let q = 0; q < n; q++) if (!sb.has(q)) sa.add(q);
      return [sb, sa];
    }
    return [sb, sideAtoms(nb, b, a)];
  };
  try {
    if (def.type === 'bond') {
      try { sides(at[0], at[1]); } catch (e) { if (e instanceof MoveProblem && e.message === 'ring') return RING_BOND; throw e; }
      return '';
    }
    if (def.type === 'angle') {
      const [i, j, k] = at;
      let ok = false;
      let firstErr = null;
      try { const [sk] = sides(j, k); if (!sk.has(i)) ok = true; } catch (e) { if (!(e instanceof MoveProblem)) throw e; }
      if (!ok) {
        try { const [si] = sides(j, i); if (!si.has(k)) ok = true; } catch (e) { if (!(e instanceof MoveProblem)) throw e; firstErr = e; }
      }
      if (ok) return '';
      return firstErr && firstErr.message !== 'ring' ? firstErr.message : RING_ANGLE;
    }
    const [i, j, k, l] = at;
    const a1 = angleDeg(X, i, j, k);
    const a2 = angleDeg(X, j, k, l);
    if (a1 > 179 || a2 > 179 || a1 < 1 || a2 < 1) return L('3 つの原子が一直線に並んでいるので，この二面角は決まりません．別の原子を選んでください．', 'Three of the atoms lie on a straight line, so this dihedral angle is not defined. Choose other atoms.');
    let sk;
    let sj;
    try { [sk, sj] = sides(j, k); } catch (e) { if (e instanceof MoveProblem && e.message === 'ring') return RING_DIH; throw e; }
    if ((!sk.has(i) && sk.has(l)) || (!sj.has(l) && sj.has(i))) return '';
    return RING_DIH;
  } catch (e) {
    if (e instanceof MoveProblem) return e.message;
    throw e;
  }
}

// ---------------- camera after a rigid move of the atoms (geometry/use) ----------------

/** Quaternion {x, y, z, w} of a proper rotation matrix R (rows), or null for a reflection. */
export function quatFromMatrix(R) {
  const det = R[0][0] * (R[1][1] * R[2][2] - R[1][2] * R[2][1]) - R[0][1] * (R[1][0] * R[2][2] - R[1][2] * R[2][0])
    + R[0][2] * (R[1][0] * R[2][1] - R[1][1] * R[2][0]);
  if (!(det > 0.5)) return null;
  const tr = R[0][0] + R[1][1] + R[2][2];
  let x;
  let y;
  let z;
  let w;
  if (tr > 0) {
    const s = Math.sqrt(tr + 1) * 2;
    w = 0.25 * s; x = (R[2][1] - R[1][2]) / s; y = (R[0][2] - R[2][0]) / s; z = (R[1][0] - R[0][1]) / s;
  } else if (R[0][0] > R[1][1] && R[0][0] > R[2][2]) {
    const s = Math.sqrt(1 + R[0][0] - R[1][1] - R[2][2]) * 2;
    w = (R[2][1] - R[1][2]) / s; x = 0.25 * s; y = (R[0][1] + R[1][0]) / s; z = (R[0][2] + R[2][0]) / s;
  } else if (R[1][1] > R[2][2]) {
    const s = Math.sqrt(1 + R[1][1] - R[0][0] - R[2][2]) * 2;
    w = (R[0][2] - R[2][0]) / s; x = (R[0][1] + R[1][0]) / s; y = 0.25 * s; z = (R[1][2] + R[2][1]) / s;
  } else {
    const s = Math.sqrt(1 + R[2][2] - R[0][0] - R[1][1]) * 2;
    w = (R[1][0] - R[0][1]) / s; x = (R[0][2] + R[2][0]) / s; y = (R[1][2] + R[2][1]) / s; z = 0.25 * s;
  }
  return { x, y, z, w };
}

function qmul(a, b) {
  return {
    w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
    x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
    y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
    z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
  };
}

/**
 * 3Dmol view after the atoms moved rigidly by x -> R x + t, so that the picture does not jump:
 * screen = q (p + pos)  ->  q' = q R^-1,  pos' = R pos - t.  view = [px, py, pz, zoom, qx, qy, qz, qw].
 * Returns null when R is a reflection (no rotation can hide it).
 */
export function viewAfterMove(view, R, t) {
  const qR = quatFromMatrix(R);
  if (!qR || !Array.isArray(view) || view.length < 8) return null;
  const q = { x: view[4], y: view[5], z: view[6], w: view[7] };
  const qn = qmul(q, { x: -qR.x, y: -qR.y, z: -qR.z, w: qR.w });
  const p = [view[0], view[1], view[2]];
  const pn = [0, 1, 2].map((i) => R[i][0] * p[0] + R[i][1] * p[1] + R[i][2] * p[2] - t[i]);
  return [pn[0], pn[1], pn[2], view[3], qn.x, qn.y, qn.z, qn.w];
}
