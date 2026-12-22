// Run by tests/test_casscf_js.py under node: node casscf_select_check.mjs <path of web/js>
// Checks the pure selection logic of web/js/casscf-select.js (degenerate levels, electron count,
// presets, determinant count); prints {"failures": [...], "checks": n, "cases": [...]} — the cases are
// compared with engine/casscf.active_space by the Python wrapper (same codes and messages).
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const C = await import(pathToFileURL(path.join(process.argv[2], 'casscf-select.js')).href);

const failures = [];
let checks = 0;
function ok(cond, msg) {
  checks++;
  if (!cond) failures.push(msg);
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

function combos(n, k) {
  let c = 0;
  const rec = (start, left) => {
    if (!left) { c++; return; }
    for (let i = start; i < n; i++) rec(i + 1, left - 1);
  };
  rec(0, k);
  return c;
}

// determinant count against enumeration
for (const [n, a, b] of [[2, 1, 1], [4, 2, 2], [6, 3, 3], [6, 5, 3], [7, 4, 3], [8, 4, 4]]) {
  ok(C.nDeterminants(n, a, b) === combos(n, a) * combos(n, b), `ndet ${n},${a},${b}`);
}
ok(C.nDeterminants(14, 5, 5) === 2002 * 2002, 'ndet (10,14)');
ok(C.nDeterminants(2, 3, 0) === 0 && C.binom(5, -1) === 0, 'impossible counts are 0');

// a restricted SCF like N2 / STO-3G: πu (5, 6) and πg (8, 9) degenerate
function scfFrom(occ, groups, homo, lumo) {
  const orbitals = occ.map((o, i) => ({ index: i + 1, occ: o, energy_ev: -30 + 3 * i, label: `L${i + 1}`, irrep: 'a' }));
  const levels = groups.map((g) => ({
    orbitals: g, electrons: g.reduce((s, i) => s + occ[i - 1], 0), energy_ev: orbitals[g[0] - 1].energy_ev, label: `L${g[0]}`, irrep: 'a',
  }));
  return {
    channels: ['restricted'], orbitals: { restricted: orbitals }, levels: { restricted: levels.slice().reverse() },
    homo: homo ? { channel: 'restricted', index: homo } : null, lumo: lumo ? { channel: 'restricted', index: lumo } : null,
  };
}
const n2 = scfFrom([2, 2, 2, 2, 2, 2, 2, 0, 0, 0], [[1], [2], [3], [4], [5, 6], [7], [8, 9], [10]], 7, 8);
const L = C.restrictedLevels(n2);
ok(L.length === 8 && L[0].orbitals[0] === 1 && L[7].orbitals[0] === 10, 'levels sorted by energy');
ok(L[5].is_homo && L[6].is_lumo && !L[4].is_homo, 'HOMO / LUMO levels flagged');
ok(same(C.levelOf(L, 9).orbitals, [8, 9]) && C.levelOf(L, 11) === null, 'levelOf');
let sel = C.toggleLevel([], L[4]);
ok(same(sel, [5, 6]), 'toggle adds the whole degenerate level');
sel = C.toggleLevel(sel, L[6]);
ok(same(sel, [5, 6, 8, 9]), 'second level added, sorted');
sel = C.toggleLevel(sel, L[4]);
ok(same(sel, [8, 9]), 'toggle again removes the whole level');
ok(same(C.toggleLevel([5], L[4]), [5, 6]), 'a half-selected level is completed, not removed');
ok(same(C.wholeLevels(L, [6, 10, 9]), [5, 6, 8, 9, 10]), 'wholeLevels expands degenerate sets');
ok(same(C.presetRange(L, 1, 1), [5, 6, 7, 8, 9, 10]), 'HOMO−1 … LUMO+1 = CAS(6,6) of N2');
ok(same(C.presetRange(L, 0, 0), [7, 8, 9]), 'HOMO … LUMO');
ok(same(C.presetRange(L, 2, 2), [4, 5, 6, 7, 8, 9, 10]), 'HOMO−2 … LUMO+2 clipped at the top');
ok(same(C.presetRange([], 1, 1), []), 'no levels: empty preset');

const sp = C.countSpace(n2, [5, 6, 7, 8, 9, 10], { spin: 0 });
ok(sp.ok && sp.ncas === 6 && sp.nel === 6 && sp.na === 3 && sp.nb === 3 && sp.ndet === 400, 'CAS(6,6) count');
ok(C.casText(sp.nel, sp.ncas) === 'CAS(6 電子，6 軌道)', 'casText');
ok(C.countSpace(n2, [7, 8], { spin: 2 }).na === 2 && C.countSpace(n2, [7, 8], { spin: 2 }).ndet === 1, 'triplet CAS(2,2): 1 determinant with Ms = 1');

// unrestricted result: no selection possible
const uhf = { channels: ['alpha', 'beta'], orbitals: { alpha: [], beta: [] } };
ok(C.restrictedLevels(uhf).length === 0, 'unrestricted: no levels');

const o2 = scfFrom([2, 2, 2, 2, 2, 2, 2, 1, 1, 0], [[1], [2], [3], [4], [5, 6], [7], [8, 9], [10]], 9, 10);
const big = scfFrom([...Array(10).fill(2), ...Array(10).fill(0)], Array.from({ length: 20 }, (_, i) => [i + 1]), 10, 11);
// ROHF of a Π radical (NO): the π components have different energies but the same label
const no = scfFrom([2, 2, 2, 2, 2, 2, 2, 1, 0, 0], [[1], [2], [3], [4], [5], [6], [7], [8], [9], [10]], 8, 9);
const noLab = { 5: '1π', 6: '5σ', 7: '1π', 8: '2π', 9: '6σ', 10: '2π' };
for (const o of no.orbitals.restricted) if (noLab[o.index]) o.label = noLab[o.index];
for (const l of no.levels.restricted) if (noLab[l.orbitals[0]]) l.label = noLab[l.orbitals[0]];
ok(C.degenerateDim('1e1g') === 2 && C.degenerateDim('2t2') === 3 && C.degenerateDim('1πu') === 2
  && C.degenerateDim('3σg') === 1 && C.degenerateDim('1b2u') === 1 && C.degenerateDim('') === 1, 'degenerateDim');
const NU = C.mergeSets(C.restrictedLevels(no));
ok(same(C.levelOf(NU, 7).orbitals, [5, 7]) && same(C.levelOf(NU, 10).orbitals, [8, 10]) && C.levelOf(NU, 6).orbitals.length === 1,
  'mergeSets joins split π components by label');
ok(C.levelOf(NU, 8).is_homo && C.levelOf(NU, 10).is_homo, 'merged unit keeps the HOMO flag');
ok(same(C.toggleLevel([], C.levelOf(NU, 5)), [5, 7]), 'a click on one π component takes the whole set');
ok(same(C.wholeLevels(NU, [5, 8]), [5, 7, 8, 10]), 'wholeLevels over merged sets');
ok(same(C.splitSets(no.orbitals.restricted, [5, 8]).map((x) => x.label), ['1π', '2π']), 'splitSets');
ok(same(C.mergeSets(L).map((l) => l.orbitals), L.map((l) => l.orbitals)), 'mergeSets leaves plain levels alone');

const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);

// cases compared with the Python engine (same codes and messages)
const cases = [
  { name: 'n2_66', scf: n2, sel: [5, 6, 7, 8, 9, 10], spin: 0, casci: false },
  { name: 'empty', scf: n2, sel: [], spin: 0, casci: false },
  { name: 'no_electrons', scf: n2, sel: [8, 9], spin: 0, casci: false },
  { name: 'no_holes', scf: n2, sel: [5, 6, 7], spin: 0, casci: false },
  { name: 'parity', scf: n2, sel: [7, 8], spin: 1, casci: false },
  { name: 'spin_too_high', scf: n2, sel: [7, 8], spin: 4, casci: false },
  { name: 'o2_86', scf: o2, sel: [5, 6, 7, 8, 9, 10], spin: 2, casci: false },
  { name: 'o2_open_outside', scf: o2, sel: [5, 6, 7, 8, 10], spin: 2, casci: false },
  { name: 'o2_singlet', scf: o2, sel: [7, 8, 9, 10], spin: 0, casci: true },
  { name: 'too_large_casscf', scf: big, sel: range(4, 16), spin: 0, casci: false },
  { name: 'ok_13_casci', scf: big, sel: range(4, 16), spin: 0, casci: true },
  { name: 'too_large_casci', scf: big, sel: range(3, 17), spin: 0, casci: true },
  { name: 'no_split_set', scf: no, sel: [5, 8], spin: 1, casci: false },
  { name: 'no_whole_sets', scf: no, sel: [5, 7, 8, 10], spin: 1, casci: false },
];
const out = [];
for (const c of cases) {
  const r = C.countSpace(c.scf, c.sel, { spin: c.spin, casci: c.casci });
  out.push({
    name: c.name, occ: c.scf.orbitals.restricted.map((o) => o.occ), sel: c.sel, spin: c.spin, casci: c.casci,
    labels: Object.fromEntries(c.scf.orbitals.restricted.map((o) => [o.index, o.label])),
    ok: r.ok, code: r.code, message: r.message, ncas: r.ncas, na: r.na, nb: r.nb, ndet: r.ndet,
  });
}
const byName = Object.fromEntries(out.map((r) => [r.name, r]));
ok(byName.o2_86.ok && byName.o2_86.na === 5 && byName.o2_86.nb === 3 && byName.o2_86.ndet === 120, 'O2 (8,6) triplet');
ok(byName.o2_open_outside.code === 'cas_open_shell' && byName.o2_open_outside.message.indexOf('MO 9') >= 0, 'open shell left out');
ok(byName.o2_singlet.ok && byName.o2_singlet.na === 2, 'singlet from ROHF orbitals');
ok(byName.too_large_casscf.code === 'cas_too_large' && byName.ok_13_casci.ok && byName.too_large_casci.code === 'cas_too_large', 'limits 12 / 14');
ok(byName.empty.code === 'cas_empty' && byName.no_electrons.code === 'cas_no_electrons' && byName.no_holes.code === 'cas_no_holes', 'refusals');
ok(byName.no_split_set.code === 'cas_split_set' && byName.no_split_set.message.indexOf('MO 7') >= 0 && byName.no_whole_sets.ok
  && byName.no_whole_sets.ncas === 4 && byName.no_whole_sets.na === 3 && byName.no_whole_sets.nb === 2, 'split π set refused, whole sets accepted');
ok(byName.parity.code === 'bad_spin' && byName.spin_too_high.code === 'bad_spin', 'spin refusals');

ok(same(C.patternTokens('2 2 ↑ ↓ 0 0'), ['2', '2', '↑', '↓', '0', '0']), 'pattern tokens');
ok(Math.abs(C.listedWeight([{ weight: 0.925 }, { weight: 0.018 }, { weight: 0.018 }]) - 96.1) < 1e-9, 'listed weight in %');

console.log(JSON.stringify({ failures, checks, cases: out }));
