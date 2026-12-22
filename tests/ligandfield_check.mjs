// Run by tests/test_ligandfield_js.py under node:
//   node ligandfield_check.mjs <path of web/js> <input.json>
// input.json: {result: a fragdiagram result, symbols, names: [[name, charge, expected]], dcounts: [[el, q, n]],
//              formulas: [[symbols, atoms, hill]], frags: [{symbols, frags, charge, ok}]}
// Prints {"failures": [...], "checks": n, "links": [...]} on the last line.
import { pathToFileURL } from 'node:url';
import path from 'node:path';
import fs from 'node:fs';

const M = await import(pathToFileURL(path.join(process.argv[2], 'ligandfield-math.js')).href);
const inp = JSON.parse(fs.readFileSync(process.argv[3], 'utf-8'));

const failures = [];
let checks = 0;
function ok(cond, msg) {
  checks++;
  if (!cond) failures.push(msg);
}

// names, dⁿ, formulas: same as engine/fragments.py
for (const [name, q, want] of inp.names) ok(M.ionLabel(name, q) === want, `ionLabel(${name}, ${q}) = ${M.ionLabel(name, q)} != ${want}`);
for (const [el, q, n] of inp.dcounts) ok(M.dCount(el, q) === n, `dCount(${el}, ${q}) = ${M.dCount(el, q)} != ${n}`);
for (const [syms, atoms, hill] of inp.formulas) ok(M.hillFormula(syms, atoms) === hill, `hill ${M.hillFormula(syms, atoms)} != ${hill}`);
for (const c of inp.frags) {
  const r = M.checkFragments(c.symbols, c.frags, c.charge);
  ok(r.ok === c.ok, `checkFragments ${JSON.stringify(c.frags)}: page ${r.ok} (${r.problems.join(' ')}), engine ${c.ok}`);
}

// a real result: aggregated level links
const res = inp.result;
const links = M.levelLinks(res, 0.0);
// every molecular level: Σ over fragment levels of the averaged weight ≈ 1 (the weights W_ij of a
// non-orthogonal expansion can be slightly negative; links keep only W ≥ 0.01, rounded)
res.molecule.levels.forEach((lv, k) => {
  const s = links.filter((l) => l.mol === k).reduce((a, l) => a + l.weight, 0);
  ok(s > 0.95 && s < 1.02, `level ${k} (${lv.label}) link sum ${s}`);
});
// threshold filters
const l5 = M.levelLinks(res, 0.05);
ok(l5.every((l) => l.weight >= 0.05), 'threshold 0.05');
ok(l5.length <= links.length, 'threshold reduces');
ok(l5.every((l, i) => i === 0 || l5[i - 1].weight >= l.weight), 'sorted by weight');
// composition of every MO: the parts match the totals per fragment
for (const o of res.molecule.orbitals) {
  const c = M.composition(res, o.index, 0);
  for (let k = 0; k < 2; k++) {
    const s = c.parts.filter((p) => p.fragment === k).reduce((a, p) => a + p.weight, 0);
    ok(Math.abs(s - c.totals[k]) < 0.01 * res.fragments[k].orbitals.length + 1e-9, `MO ${o.index} fragment ${k}: parts ${s} vs total ${c.totals[k]}`);
  }
}
// windows
const vw = M.valenceWindow(res);
const fw = M.fullWindow(res);
ok(vw && vw[0] < res.homo.energy_ev && vw[1] > res.lumo.energy_ev, `valence window ${vw}`);
ok(fw[0] <= Math.min(...res.molecule.levels.map((l) => l.energy_ev)) && fw[1] >= Math.max(...res.molecule.levels.map((l) => l.energy_ev)), 'full window');
// display shift of a charged fragment (Fixes 1, F5): off by default in the helpers, applied with `shifted`
const shifted = JSON.parse(JSON.stringify(res));
shifted.fragments[0].display_shift_ev = 40;
ok(M.fragShift(shifted, 0, true) === 40 && M.fragShift(shifted, 0, false) === 0 && M.fragShift(res, 1, true) === 0, 'fragShift');
const fs0 = M.fullWindow(shifted, false);
const fs1 = M.fullWindow(shifted, true);
const topA = Math.max(...shifted.fragments[0].levels.map((l) => l.energy_ev));
ok(fs0[0] === fw[0] && fs0[1] === fw[1], 'full window without shift unchanged');
ok(fs1[1] >= topA + 40, `full window with shift ${fs1}`);
const vw1 = M.valenceWindow(shifted, true);
ok(vw1[0] <= vw[0] && vw1[1] >= vw[1], 'valence window with shift contains the unshifted one');
// splitting diagram (Fixes 2): a partner level (inverted ligand field) is drawn grey and labelled; no
// "closest to the ligand field" remark exists any more
const D = await import(pathToFileURL(path.join(process.argv[2], 'ligandfield-diagram.js')).href);
const lvl = (irrep, e, orbs, n, d, partner) => ({ irrep, label: `1${irrep}`, label_irrep: irrep, energy_ev: e, degeneracy: orbs.length,
  orbitals: orbs, electrons: n, d_weight: d, relative_ev: 0, partner });
const au = {
  geometry: '平面四角形', point_group: 'D4h', channels: [{
    channel: 'restricted', barycenter_ev: -4.0, levels: [lvl('b2g', -8.071, [30], 2, 0.816), lvl('eg', -7.068, [32, 33], 4, 0.861),
      lvl('a1g', -5.331, [34], 2, 0.606),
      lvl('b1g', 0.659, [45], 0, 0.392, { irrep: 'b1g', label: '1b1g', energy_ev: -8.476, orbitals: [29], degeneracy: 1, electrons: 2, d_weight: 0.557 })],
    delta: { ev: 8.7295, cm1: 70409, label: 'Δ', e_lower_ev: -8.071, e_upper_ev: 0.659 } }],
};
for (const W of [390, 800]) {
  const sv = D.splittingSvg(au, { W, H: 420, selected: null }).svg;
  ok((sv.match(/lf-partner-bar/g) || []).length === 1, `partner bar drawn once (W ${W})`);
  ok(sv.includes('結合性') && sv.includes('d 56 %'), `partner label (W ${W})`);
  ok(!sv.includes('近い'), `no "近い" remark (W ${W})`);
}
const b1 = res.molecule.orbitals.find((o) => o.label === '1b1');
const txt = b1 ? M.compositionText(res, b1.index) : '';

console.log(JSON.stringify({ failures, checks, links: links.map((l) => [l.mol, l.fragment, l.frag, l.weight]), b1: txt }));
