// Run by tests/test_reaction_js.py under node: node reaction_check.mjs <path of web/js>
// Checks the pure helpers of web/js/reaction-coords.js (coordinate picker of stage SC);
// prints {"failures": [...], "checks": n}.
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const C = await import(pathToFileURL(path.join(process.argv[2], 'reaction-coords.js')).href);

const failures = [];
let checks = 0;
function ok(cond, msg) {
  checks++;
  if (!cond) failures.push(msg);
}
const near = (a, b, tol) => Math.abs(a - b) <= (tol || 1e-9);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// measureCoord
const water = [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]];
const r = Math.hypot(0.7572, 0.5865);
ok(near(C.measureCoord(water, { type: 'bond', atoms: [0, 1] }), r), 'water O–H');
const ang = (2 * Math.atan2(0.7572, 0.5865) * 180) / Math.PI;
ok(near(C.measureCoord(water, { type: 'angle', atoms: [1, 0, 2] }), ang), 'water angle');
ok(near(C.measureCoord([[1, 0, 0], [0, 0, 0], [-1, 0, 0]], { type: 'angle', atoms: [0, 1, 2] }), 180), 'linear angle 180');
const dih = (phi) => {
  const p = (phi * Math.PI) / 180;
  return [[1, 0, 0], [0, 0, 0], [0, 0, 1.5], [Math.cos(p), Math.sin(p), 1.5]];
};
for (const phi of [0, 30, 60, 90, 120, 179, -45, -120]) {
  ok(near(C.measureCoord(dih(phi), { type: 'dihedral', atoms: [0, 1, 2, 3] }), phi, 1e-9), `dihedral ${phi}`);
}
ok(near(C.measureCoord(dih(180), { type: 'dihedral', atoms: [0, 1, 2, 3] }), 180, 1e-9), 'dihedral 180 (not −180)');
ok(near(C.measureCoord(dih(90), { type: 'dihedral', atoms: [3, 2, 1, 0] }), 90, 1e-9), 'dihedral reversed order: same value');
ok(C.measureCoord(water, { type: 'bond', atoms: [0, 5] }) === null, 'missing atom → null');
ok(C.measureCoord(null, { type: 'bond', atoms: [0, 1] }) === null && C.measureCoord(water, null) === null, 'null input');

// validCoord
ok(C.validCoord({ type: 'angle', atoms: [1, 0, 2] }, 3), 'valid angle');
ok(!C.validCoord({ type: 'angle', atoms: [1, 0] }, 3), 'wrong count');
ok(!C.validCoord({ type: 'angle', atoms: [1, 1, 2] }, 3), 'repeated atom');
ok(!C.validCoord({ type: 'bond', atoms: [0, 3] }, 3), 'index out of range');
ok(!C.validCoord({ type: 'bond', atoms: [-1, 0] }, 3), 'negative index');
ok(!C.validCoord({ type: 'bond', atoms: [0.5, 1] }, 3), 'non-integer index');
ok(!C.validCoord({ type: 'twist', atoms: [0, 1] }, 3), 'unknown type');
ok(!C.validCoord(null, 3), 'null');

// coordLabel (1-based as in the app)
ok(C.coordLabel(['C', 'C', 'H', 'H', 'H', 'H', 'H', 'H'], { type: 'dihedral', atoms: [2, 0, 1, 5] }) === 'H3–C1–C2–H6', 'label');

// defaultCoord
const st = (els, bonds) => ({ atoms: els.map((el) => ({ el })), bonds: bonds.map(([i, j]) => ({ i, j })) });
const h2o = st(['O', 'H', 'H'], [[0, 1], [0, 2]]);
ok(same(C.defaultCoord(h2o, 'bond'), { type: 'bond', atoms: [0, 1] }), 'water bond');
ok(same(C.defaultCoord(h2o, 'angle'), { type: 'angle', atoms: [1, 0, 2] }), 'water angle default');
ok(C.defaultCoord(h2o, 'dihedral') === null, 'water has no dihedral');
ok(same(C.defaultCoord(st(['H', 'H'], []), 'bond'), { type: 'bond', atoms: [0, 1] }), 'diatomic bond');
const ethane = st(['C', 'C', 'H', 'H', 'H', 'H', 'H', 'H'], [[0, 1], [0, 2], [0, 3], [0, 4], [1, 5], [1, 6], [1, 7]]);
ok(same(C.defaultCoord(ethane, 'bond'), { type: 'bond', atoms: [0, 1] }), 'ethane: heavy bond first');
const d = C.defaultCoord(ethane, 'dihedral');
ok(d && d.atoms[1] === 0 && d.atoms[2] === 1 && C.validCoord(d, 8), 'ethane dihedral around C–C: ' + JSON.stringify(d));
const a = C.defaultCoord(ethane, 'angle');
ok(a && ethane.atoms[a.atoms[1]].el === 'C', 'ethane angle centred on C');
ok(C.defaultCoord(null, 'bond') === null && C.defaultCoord(h2o, 'twist') === null, 'null / unknown type');

// coordFromPicks
ok(same(C.coordFromPicks([1, 0, 2]), { type: 'angle', atoms: [1, 0, 2] }), '3 picks → angle');
ok(same(C.coordFromPicks([0, 1]), { type: 'bond', atoms: [0, 1] }), '2 picks → bond');
ok(same(C.coordFromPicks([3, 0, 1, 5]), { type: 'dihedral', atoms: [3, 0, 1, 5] }), '4 picks → dihedral');
ok(C.coordFromPicks([0]) === null && C.coordFromPicks([]) === null && C.coordFromPicks(null) === null, '0/1 picks → null');
ok(C.coordFromPicks([0, 1, 2], ['bond']) === null, 'type not allowed');
const picks = [0, 1];
ok(C.coordFromPicks(picks).atoms !== picks, 'copies the picks');

// moveProblem (mirror of geomove: bonded chain, ring, linear dihedral)
const mol = (els, X, bonds) => ({ atoms: els.map((el, i) => ({ el, x: X[i][0], y: X[i][1], z: X[i][2] })), bonds: bonds.map(([i, j]) => ({ i, j })) });
const wat = mol(['O', 'H', 'H'], water, [[0, 1], [0, 2]]);
ok(C.moveProblem(wat, { type: 'bond', atoms: [0, 1] }) === '', 'water O–H movable');
ok(C.moveProblem(wat, { type: 'angle', atoms: [1, 0, 2] }) === '', 'water angle movable');
ok(/結合していません/.test(C.moveProblem(wat, { type: 'bond', atoms: [1, 2] })), 'H–H of water: not bonded, same molecule');
ok(/同じ原子/.test(C.moveProblem(wat, { type: 'bond', atoms: [1, 1] })), 'same atom twice');
const dimer = mol(['H', 'H', 'H', 'H'], [[0, 0, 0], [0, 0, 0.74], [3, 0, 0], [3, 0, 0.74]], [[0, 1], [2, 3]]);
ok(C.moveProblem(dimer, { type: 'bond', atoms: [1, 2] }) === '', 'two molecules: distance movable');
// cyclopropane-like ring C0-C1-C2 with one H on C0
const ring = mol(['C', 'C', 'C', 'H'], [[0, 0, 0], [1.5, 0, 0], [0.75, 1.3, 0], [-0.6, -0.6, 0.6]], [[0, 1], [1, 2], [2, 0], [0, 3]]);
ok(/環/.test(C.moveProblem(ring, { type: 'bond', atoms: [0, 1] })), 'ring bond refused');
ok(C.moveProblem(ring, { type: 'bond', atoms: [0, 3] }) === '', 'C–H off the ring movable');
ok(/環/.test(C.moveProblem(ring, { type: 'angle', atoms: [1, 0, 2] })), 'ring angle refused');
ok(C.moveProblem(ring, { type: 'angle', atoms: [3, 0, 1] }) === '', 'H–C–C angle movable');
const hooh = mol(['O', 'O', 'H', 'H'], [[0, 0, 0], [1.45, 0, 0], [-0.3, 0.9, 0], [1.75, 0.2, 0.9]], [[0, 1], [0, 2], [1, 3]]);
ok(C.moveProblem(hooh, { type: 'dihedral', atoms: [2, 0, 1, 3] }) === '', 'H2O2 dihedral movable');
const lin = mol(['H', 'C', 'C', 'H'], [[-1.06, 0, 0], [0, 0, 0], [1.2, 0, 0], [2.26, 0, 0]], [[0, 1], [1, 2], [2, 3]]);
ok(/一直線/.test(C.moveProblem(lin, { type: 'dihedral', atoms: [0, 1, 2, 3] })), 'linear dihedral refused');
ok(C.moveProblem(hooh, { type: 'angle', atoms: [2, 0, 3] }) === '', 'H–O…H angle: the bonded H side can turn (as geomove)');

// viewAfterMove: a point keeps its screen position after x -> R x + t
const rotq = (q, p) => { // rotate p by unit quaternion q
  const { x, y, z, w } = q;
  const ix = w * p[0] + y * p[2] - z * p[1]; const iy = w * p[1] + z * p[0] - x * p[2];
  const iz = w * p[2] + x * p[1] - y * p[0]; const iw = -x * p[0] - y * p[1] - z * p[2];
  return [ix * w + iw * -x + iy * -z - iz * -y, iy * w + iw * -y + iz * -x - ix * -z, iz * w + iw * -z + ix * -y - iy * -x];
};
const screen = (view, p) => rotq({ x: view[4], y: view[5], z: view[6], w: view[7] }, [p[0] + view[0], p[1] + view[1], p[2] + view[2]]);
const c = Math.cos(0.7); const sn = Math.sin(0.7);
const R = [[c, -sn, 0], [sn, c, 0], [0, 0, 1]].map((row) => row.slice());
const Rx = [[1, 0, 0], [0, Math.cos(1.1), -Math.sin(1.1)], [0, Math.sin(1.1), Math.cos(1.1)]];
const RR = R.map((r_, i) => [0, 1, 2].map((j) => r_[0] * Rx[0][j] + r_[1] * Rx[1][j] + r_[2] * Rx[2][j]));
const t = [0.3, -1.2, 2.0];
const qn = Math.hypot(0.2, -0.4, 0.1, 0.9);
const view0 = [-1, 0.5, 0.2, 100, 0.2 / qn, -0.4 / qn, 0.1 / qn, 0.9 / qn];
const view1 = C.viewAfterMove(view0, RR, t);
for (const p of [[0, 0, 0], [1, 2, 3], [-0.5, 0.7, -2]]) {
  const p2 = [0, 1, 2].map((i) => RR[i][0] * p[0] + RR[i][1] * p[1] + RR[i][2] * p[2] + t[i]);
  const a0 = screen(view0, p); const a1 = screen(view1, p2);
  ok(a0.every((v, i) => near(v, a1[i], 1e-9)), `viewAfterMove keeps ${p}: ${a0} vs ${a1}`);
}
ok(C.viewAfterMove(view0, [[-1, 0, 0], [0, 1, 0], [0, 0, 1]], [0, 0, 0]) === null, 'reflection -> null');

// ---------------- IRC view with one incomplete side (fixture; irc-view.js + chart.js) ----------------
const V = await import(pathToFileURL(path.join(process.argv[2], 'irc-view.js')).href);
const CH = await import(pathToFileURL(path.join(process.argv[2], 'chart.js')).href);
const fxPts = [-1.2, -0.8, -0.4, 0, 0.5, 1.0, 1.5, 2.0].map((s_, k) => ({
  s: s_, e_ha: -1, e_ev: 0, e_rel_kjmol: [40, 60, 75, 80, 60, 30, 8, 0][k], e_rel_ts_kjmol: 0, relax: k === 7, coords: [[0, 0, 0]],
}));
const fxEnd = (label, complete, reason, text) => ({ label, e_ha: -1, e_rel_ts_kjmol: complete ? -80 : -40, coords: [[0, 0, 0]],
  changes: [{ label: 'C1–H3', r_ts: 1.2, r_end: 1.07 }], bonds_only_here: [], complete, reason, reason_text: text,
  n_frames: 3, n_gradients: 9, finished_by_opt: false, finish_reason: '' });
const fx = { points: fxPts, ts_index: 3, step: 0.1, max_steps: 150, complete: false, converged: false,
  ends: [fxEnd('端 A', false, 'stalled', 'その向きで計算が進まなくなりました（同じ点で止まりました）'), fxEnd('端 B', true, '', '')] };
const banner = V.partialBannerHtml(fx);
ok(/端 A の側は<b>途中まで<\/b>です（その向きで計算が進まなくなりました/.test(banner) && !/端 B/.test(banner), 'banner names side A only: ' + banner);
const cardA = V.endCardHtml(fx.ends[0]);
const cardB = V.endCardHtml(fx.ends[1]);
ok(cardA.includes('>途中まで<') && cardA.includes('ここは極小ではありません'), 'end A card: badge and reason');
ok(!cardB.includes('途中まで') && cardB.includes('C1–H3'), 'end B card: no badge');
let rb = V.rerunButtons(fx);
ok(rb.length === 1 && rb[0].label === '刻みを 0.05 Å にしてたどり直す' && rb[0].options.step === 0.05, 'stalled -> half step: ' + JSON.stringify(rb));
fx.ends[0] = fxEnd('端 A', false, 'max_steps', '最大ステップ数（150）に達しました');
rb = V.rerunButtons(fx);
ok(rb.length === 1 && rb[0].label === '最大ステップ数を 300 にしてたどり直す' && rb[0].options.max_steps === 300, 'max_steps -> more steps: ' + JSON.stringify(rb));
ok(V.rerunButtons(Object.assign({}, fx, { max_steps: 1000 })).length === 0, 'no rerun above 1000 steps');
fx.ends[0] = fxEnd('端 A', false, 'cancelled', '計算を取り消したので，こちらの側はたどっていません（片側のみ）');
ok(V.endBadge(fx.ends[0]) === '片側のみ（取り消し）' && V.endCardHtml(fx.ends[0]).includes('片側のみ（取り消し）'), 'cancelled badge');
ok(V.rerunButtons(fx)[0].label === 'もう一度両側をたどる', 'cancelled -> run again');
ok(V.partialBannerHtml(Object.assign({}, fx, { ends: [fxEnd('端 A', true, '', ''), fxEnd('端 B', true, '', '')] })) === '', 'complete path: no banner');
// the chart of the computed part is drawn: one line through all 8 points, 8 markers, an orange relax point
const ser = V.ircSeries(fx);
const view = (() => { const e = CH.dataExtent(ser); return { x: e.x, y: e.y }; })();
const svg = CH.buildChartSvg({ W: 480, H: 300, series: ser, view, xLabel: 's', yLabel: 'E', vlines: [{ x: 0, label: 'TS' }, { x: 2.0, label: '端 B', anchor: 'end' }], clipId: 't', interactive: false }).svg;
ok(ser.length === 3 && ser[0].x.length === 8 && ser[2].y.filter((v) => isFinite(v)).length === 1, 'series: line, markers, one relax point');
ok(/<path[^>]*d="M/.test(svg) && (svg.match(/<circle/g) || []).length >= 9, 'chart drawn (line path and markers)');
ok(/text-anchor="end"[^>]*>端 B</.test(svg), 'end B label anchored at its end (inside the plot)');

console.log(JSON.stringify({ failures, checks }));
