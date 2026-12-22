// Crystal display in the 3D viewer (stage SF): the atoms of the shown cell(s), the periodic
// images on the cell faces, bonds and the cell edges.  Pure functions (no 3Dmol), so the node
// test (tests/crystal_viewer_check.mjs) can check them.

// covalent radii (Å), Cordero et al. 2008, for the elements of the samples and their neighbours
const RCOV = {
  H: 0.31, He: 0.28, Li: 1.28, Be: 0.96, B: 0.84, C: 0.76, N: 0.71, O: 0.66, F: 0.57, Ne: 0.58,
  Na: 1.66, Mg: 1.41, Al: 1.21, Si: 1.11, P: 1.07, S: 1.05, Cl: 1.02, Ar: 1.06, K: 2.03, Ca: 1.76,
  Sc: 1.70, Ti: 1.60, V: 1.53, Cr: 1.39, Mn: 1.39, Fe: 1.32, Co: 1.26, Ni: 1.24, Cu: 1.32, Zn: 1.22,
  Ga: 1.22, Ge: 1.20, As: 1.19, Se: 1.20, Br: 1.20, Kr: 1.16, Rb: 2.20, Sr: 1.95, Y: 1.90, Zr: 1.75,
  Nb: 1.64, Mo: 1.54, Ag: 1.45, Cd: 1.44, In: 1.42, Sn: 1.39, Sb: 1.39, Te: 1.38, I: 1.39, Cs: 2.44, Ba: 2.15,
};
const FACE_TOL = 1e-3;

function rcov(el) {
  return RCOV[el] || 1.5;
}

function toCart(f, L) {
  return [0, 1, 2].map((c) => f[0] * L[0][c] + f[1] * L[1][c] + f[2] * L[2][c]);
}

function dist(a, b) {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

/** The cell of a crystal structure: 'primitive' (the calculation cell) or 'conventional'. */
export function cellOf(s, which) {
  if (which === 'conventional' && s.conventional && s.conventional.lattice) return s.conventional;
  return { lattice: s.lattice, frac: s.frac, symbols: s.symbols };
}

/**
 * Atoms, bonds and cell edges to draw.
 * opts: {cell: 'primitive'|'conventional', images: bool (atoms on the far faces / edges /
 * corners of the region), repeat: 1|2 (cells along each periodic direction)}.
 * Returns {atoms: [{el, x, y, z, image}], bonds: [{i, j}], edges: [[p, q]], lattice, n}.
 */
export function crystalDisplay(s, opts) {
  opts = opts || {};
  const c = cellOf(s, opts.cell);
  const L = c.lattice;
  const periodic = s.periodic || [true, true, true];
  const rep = opts.repeat === 2 ? 2 : 1;
  const n = periodic.map((p) => (p ? rep : 1));
  const atoms = [];
  for (let a = 0; a < c.symbols.length; a++) {
    const f0 = c.frac[a].map((x, i) => (periodic[i] ? ((x % 1) + 1) % 1 : x));
    for (let i = 0; i < n[0]; i++) {
      for (let j = 0; j < n[1]; j++) {
        for (let k = 0; k < n[2]; k++) {
          const f = [f0[0] + i, f0[1] + j, f0[2] + k];
          const p = toCart(f, L);
          atoms.push({ el: c.symbols[a], x: p[0], y: p[1], z: p[2], image: false, f });
        }
      }
    }
  }
  if (opts.images) {
    // copies on the far faces: an atom at fractional 0 along a periodic direction also at n
    const base = atoms.slice();
    for (const at of base) {
      const shifts = [[0], [0], [0]];
      for (let d = 0; d < 3; d++) {
        if (periodic[d] && Math.abs(at.f[d]) < FACE_TOL) shifts[d].push(n[d]);
      }
      for (const sx of shifts[0]) {
        for (const sy of shifts[1]) {
          for (const sz of shifts[2]) {
            if (!sx && !sy && !sz) continue;
            const f = [at.f[0] + sx, at.f[1] + sy, at.f[2] + sz];
            const p = toCart(f, L);
            atoms.push({ el: at.el, x: p[0], y: p[1], z: p[2], image: true, f });
          }
        }
      }
    }
  }
  // bonds: covalent radii, or the nearest-neighbour distance of the crystal when it is short
  // enough to be a bond (H chain at 1.0 Å, metals)
  let dnn = Infinity;
  for (const nb of s.neighbors || []) {
    for (const sh of nb.shells || []) {
      if (sh.d < dnn) { dnn = sh.d; break; }
    }
  }
  const bonds = [];
  const P = atoms.map((a) => [a.x, a.y, a.z]);
  for (let i = 0; i < atoms.length; i++) {
    for (let j = i + 1; j < atoms.length; j++) {
      const d = dist(P[i], P[j]);
      if (d < 0.4) continue;
      const rr = rcov(atoms[i].el) + rcov(atoms[j].el);
      if (d <= 1.15 * rr || (d <= dnn * 1.02 + 1e-6 && dnn <= 1.7 * rr)) bonds.push({ i, j });
    }
  }
  // the 12 edges of the region n[0]·a × n[1]·b × n[2]·c
  const corner = (i, j, k) => toCart([i * n[0], j * n[1], k * n[2]], L);
  const edges = [];
  for (const [i, j, k] of [[0, 0, 0], [0, 1, 0], [0, 0, 1], [0, 1, 1]]) edges.push([corner(i, j, k), corner(1, j, k)]);
  for (const [i, j, k] of [[0, 0, 0], [1, 0, 0], [0, 0, 1], [1, 0, 1]]) edges.push([corner(i, j, k), corner(i, 1, k)]);
  for (const [i, j, k] of [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]]) edges.push([corner(i, j, k), corner(i, j, 1)]);
  return { atoms: atoms.map(({ el, x, y, z, image }) => ({ el, x, y, z, image })), bonds, edges, lattice: L, n };
}

/** Lattice vectors a, b, c as arrow ends from the origin (for the a/b/c labels). */
export function axisEnds(L) {
  return ['a', 'b', 'c'].map((name, i) => ({ name, end: L[i] }));
}
