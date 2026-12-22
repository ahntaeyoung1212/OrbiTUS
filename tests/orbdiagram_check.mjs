// Run by tests/test_orbpath_js.py under node: node orbdiagram_check.mjs <path of web/js>
// Checks the DOM-free parts of orbdiagram-chart.js (Walsh / correlation diagram of stage SE)
// on a hand-made result and prints {"failures": [...], "checks": n}.
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const C = await import(pathToFileURL(path.join(process.argv[2], 'orbdiagram-chart.js')).href);
const failures = [];
let checks = 0;
function ok(cond, msg) {
  checks++;
  if (!cond) failures.push(msg);
}

// a water-like result: 90° -> 180°, 4 points
const xs = [90, 120, 150, 180];
const line = (id, lab0, ir, lab1, es, occ) => ({
  id, channel: 'restricted', energies_ev: es, occ: es.map(() => occ), labels: [lab0, `${lab0}`, `${lab0}`, lab1],
  irrep_path: ir, label_start: lab0, label_end: lab1, occupied_start: occ > 0, occupied_end: occ > 0,
});
const res = {
  path: { x: xs, unit: '°', label: '結合角 H2–O1–H3 (°)' },
  channels: ['restricted'], start_group: 'C2v', end_group: 'Dinfh', path_group: 'C2v',
  homo: ['r4', 'r4', 'r3', 'r3'],
  lines: [
    line('r0', '1a1', 'a1', '1σg', [-551, -549, -547, -546], 2),
    line('r1', '2a1', 'a1', '2σg', [-35, -33, -32, -31.5], 2),
    line('r2', '1b2', 'b2', '1σu', [-16, -16.5, -17, -17.4], 2),
    line('r3', '3a1', 'a1', '1πu', [-13.2, -11, -9, -8.19], 2),
    line('r4', '1b1', 'b1', '1πu', [-10.9, -10, -9.2, -8.19], 2),
    line('r5', '4a1', 'a1', '3σg', [16.9, 15, 13, 12.3], 0),
    line('r6', '2b2', 'b2', '2σu', [19.2, 21, 24, 25.9], 0),
  ],
};

// ---- filters
const all = C.visibleLines(res, { valence: false });
ok(all.length === 7, `all lines: ${all.length}`);
const val = C.visibleLines(res, { valence: true });
ok(val.length === 6 && !val.some((l) => l.id === 'r0'), 'valence view hides the 1a1 core line');
const v1 = C.visibleLines(res, { valence: true, nVirtual: 1 });
ok(v1.length === 5 && v1.some((l) => l.id === 'r5') && !v1.some((l) => l.id === 'r6'), 'one virtual: the lowest (4a1) only');
ok(C.visibleLines(res, { nVirtual: 0 }).every((l) => !C.isVirtual(l)), 'no virtual lines with nVirtual 0');
ok(C.isCore(res.lines[0]) && !C.isCore(res.lines[1]), 'isCore');

// ---- colours: by path irrep, fixed for the whole result
const cm = C.colorMap(res);
ok(cm.a1 && cm.b1 && cm.b2 && cm.a1 !== cm.b1 && cm.b1 !== cm.b2, `colour map ${JSON.stringify(cm)}`);
ok(JSON.stringify(C.irrepOrder(res.lines)) === JSON.stringify(['a1', 'b2', 'b1']), `irrep order ${JSON.stringify(C.irrepOrder(res.lines))}`);

// ---- edge labels: the degenerate 1πu pair is one label at the right edge, marked HOMO
const right = C.edgeLabels(val, 3, 'r3');
const pi = right.filter((it) => it.label === '1πu');
ok(pi.length === 1 && pi[0].ids.length === 2 && pi[0].homo, `1πu merged: ${JSON.stringify(pi)}`);
const left = C.edgeLabels(val, 0, 'r4');
ok(left.length === 6 && left.find((it) => it.label === '1b1').homo, 'left labels: 6, HOMO 1b1');

// ---- declutter keeps order, gap and bounds
const items = [{ y: 100 }, { y: 101 }, { y: 102 }, { y: 300 }, { y: 5 }];
C.declutter(items, 12, 10, 305);
const ly = items.map((i) => i.ly).sort((a, b) => a - b);
ok(ly.every((v, i) => i === 0 || v - ly[i - 1] >= 12 - 1e-9), `declutter gaps ${JSON.stringify(ly)}`);
ok(ly[0] >= 10 && ly[ly.length - 1] <= 305, 'declutter bounds');
ok(Math.abs(items[1].ly - 101) <= 12, 'declutter: the middle of a cluster stays near its place');

// ---- labels as tspans
ok(C.labelTspans('1b1', 12).includes('>1b<') && C.labelTspans('1b1', 12).includes('font-size="9"'), 'labelTspans subscript');
ok(C.labelTspans("1a2''", 12).includes('″'), 'labelTspans double prime');
ok(C.groupTspans('Dinfh', 14).includes('∞h'), 'groupTspans D∞h');

// ---- the SVG
const m = C.buildWalshSvg({ res, W: 700, H: 440, view: { valence: true, nVirtual: 2 }, cursor: 2, selection: { line: 'r3', point: 3 } });
const paths = (m.svg.match(/<path [^>]*data-line=/g) || []).length;
ok(paths >= 6, `paths drawn: ${paths}`);
ok((m.svg.match(/stroke-dasharray="6 4"/g) || []).length >= 2, 'virtual lines dashed');
ok(/stroke-width="3.2"[^>]*data-line="r4"/.test(m.svg) && /stroke-width="3.2"[^>]*data-line="r3"/.test(m.svg), 'HOMO segments drawn thicker (r4 then r3)');
ok(m.svg.includes('od-cursor'), 'cursor line');
ok(m.svg.includes('∞h') && m.svg.includes('経路の点群'), 'group names above the edges');
ok(m.svg.includes('>1σ<') || m.svg.includes('1σ'), 'right-edge σ labels');
ok(m.X(90) < m.X(180) && Math.abs(m.X(90) - m.g.l) < 1e-9 && Math.abs(m.X(180) - (m.g.l + m.g.pw)) < 1e-9, 'x scale spans the plot');
ok(m.targets.length === 6 * 4, `targets ${m.targets.length}`);
const t = m.targets.find((q) => q.line === 'r5' && q.point === 1);
const hit = C.nearestTarget(m.targets, t.px + 3, t.py - 2, 10);
ok(hit && hit.line === 'r5' && hit.point === 1, 'nearestTarget');
ok(C.nearestTarget(m.targets, -100, -100, 10) === null, 'nearestTarget far away: null');
// reversed path (end value smaller than start): the start is still on the left
const res2 = Object.assign({}, res, { path: Object.assign({}, res.path, { x: xs.slice().reverse() }) });
const m2 = C.buildWalshSvg({ res: res2, W: 700, H: 440, view: {} });
ok(m2.X(180) < m2.X(90), 'start value on the left for a decreasing coordinate');
// unrestricted: channel filter
const resU = Object.assign({}, res, { channels: ['alpha', 'beta'], lines: res.lines.map((l, i) => Object.assign({}, l, { channel: i % 2 ? 'beta' : 'alpha' })) });
ok(C.visibleLines(resU, { channel: 'beta', valence: false }).every((l) => l.channel === 'beta'), 'channel filter');

// ---- legend never passes the right edge (narrow panel; four irreps), wraps onto rows
for (const W of [330, 390, 700]) {
  const res4 = Object.assign({}, res, { lines: res.lines.concat([line('r7', '1a2', 'a2', '1δg', [5, 6, 7, 8], 0)]) });
  const mm = C.buildWalshSvg({ res: res4, W, H: 440, view: { valence: true } });
  const ends = mm.legend.items.map((it, i) => mm.legend.pos[i].x + it.w);
  ok(Math.max(...ends) <= W - 4, `legend inside at W=${W}: ${Math.max(...ends).toFixed(0)}`);
  if (W === 330) ok(mm.legend.rows >= 2, `legend wraps at W=330 (${mm.legend.rows} rows)`);
}
ok(C.textWidth('HOMO', 12) > 20 && C.textWidth('占有', 12) === 24, 'textWidth');
// ---- symmetry-broken points: ▲ markers and a legend entry
const resB = Object.assign({}, res, { broken: [{ index: 3, channel: 'restricted', label: '1πu', spread_ev: 2.0 }] });
const mb = C.buildWalshSvg({ res: resB, W: 700, H: 440, view: {} });
ok((mb.svg.match(/class="od-broken"/g) || []).length === 1, 'one broken-symmetry marker');
ok(mb.legend.items.some((it) => it.kind === 'broken'), 'legend entry for the marker');
ok(JSON.stringify(C.brokenPoints(resB, 'restricted')) === '[3]' && C.brokenPoints(res, null).length === 0, 'brokenPoints');

// ---- many orbitals ([TiF6]2-, 「すべて」): the figure becomes higher, no name above or below the plot
const many = [];
for (let i = 0; i < 40; i++) many.push(line(`m${i}`, `${i + 1}a1`, 'a1', `${i + 1}a1`, [0, 1, 2, 3].map((k) => (i < 3 ? -5400 + 10 * i : -40 + i + 0.1 * k)), i < 30 ? 2 : 0));
const resM = Object.assign({}, res, { lines: many, homo: ['m29', 'm29', 'm29', 'm29'] });
const mm2 = C.buildWalshSvg({ res: resM, W: 355, H: 378, view: { valence: false, nVirtual: 20 } });
const nameY = [...mm2.svg.matchAll(/<text x="[^"]*" y="([^"]*)" text-anchor="(?:end|start)" font-size="12" fill="[^"]*"[^>]*><tspan/g)].map((q) => Number(q[1]));
ok(nameY.length === 80, `80 names at the edges: ${nameY.length}`);
ok(Math.min(...nameY) >= mm2.g.t && Math.max(...nameY) <= mm2.g.t + mm2.g.ph + 4, `names inside the plot: ${Math.min(...nameY)}–${Math.max(...nameY)}`);
ok(mm2.g.H > 378 && m.g.H === 440, `higher only when needed: ${mm2.g.H}, ${m.g.H}`);
// "−5400" ends 7 px before the axis and must not reach the rotated axis title (x < 18)
const ticksX = Number(/<text x="([\d.]+)" y="[^"]*" text-anchor="end" font-size="12" fill="#3D4A55">/.exec(mm2.svg)[1]);
ok(ticksX - C.numberWidth('−5,000', 12) >= 14 && ticksX > 43, `wide numbers beside the axis title: ${ticksX}`);

console.log(JSON.stringify({ failures, checks }));
