// Run by tests/test_chart_js.py under node: node chart_check.mjs <path of web/js/chart.js>
// Checks the DOM-free parts of chart.js and prints {"failures": [...], "checks": n, "facts": {...}}.
import { pathToFileURL } from 'node:url';

const C = await import(pathToFileURL(process.argv[2]).href);
const failures = [];
let checks = 0;
const facts = {};
function ok(cond, msg) {
  checks++;
  if (!cond) failures.push(msg);
}
const near = (a, b, tol) => Math.abs(a - b) <= (tol || 1e-9);

// ---- scale ----
const sc = C.linearScale(0, 10, 100, 300);
ok(near(sc(0), 100) && near(sc(10), 300) && near(sc(5), 200), 'linearScale maps the ends and the middle');
ok(near(sc.invert(250), 7.5), 'linearScale.invert');
const rev = C.linearScale(400, 4000, 500, 62); // xReversed: larger x on the left
ok(rev(4000) < rev(400) && near(rev.invert(rev(1234)), 1234, 1e-9), 'reversed scale and its inverse');

// ---- ticks ----
const t1 = C.chartTicks(0, 1, 5);
ok(JSON.stringify(t1.ticks) === JSON.stringify([0, 0.2, 0.4, 0.6, 0.8, 1]) && t1.decimals === 1, `ticks 0..1: ${JSON.stringify(t1)}`);
const t2 = C.chartTicks(400, 4000, 6);
ok(t2.ticks[0] === 500 && t2.step === 500 && t2.ticks[t2.ticks.length - 1] === 4000 && t2.decimals === 0, `ticks 400..4000: ${JSON.stringify(t2)}`);
const t3 = C.chartTicks(-0.37, 0.12, 4);
ok(t3.ticks.includes(0) && t3.ticks.every((v) => v >= -0.37 && v <= 0.12) && t3.step === 0.1, `ticks across 0: ${JSON.stringify(t3)}`);
const t4 = C.chartTicks(1.2345, 1.2346, 4);
ok(t4.ticks.length >= 2 && t4.decimals >= 5, `tiny range: ${JSON.stringify(t4)}`);
ok(C.chartTicks(3, 3, 4).ticks.length === 1 && C.chartTicks(NaN, 1, 4).ticks.length === 0, 'degenerate tick ranges');
ok(C.fmtTick(-1.5, 1) === '−1.5' && C.fmtTick(-0.0001, 2) === '0.00' && C.fmtTick(2, 0) === '2', 'tick text (Unicode minus, no -0)');

// ---- extent ----
const e1 = C.dataExtent([{ id: 'a', type: 'sticks', x: [1000, 2000, NaN], y: [5, 10, 7] }]);
ok(e1.y[0] === 0 && e1.y[1] > 10 && e1.x[0] < 1000 && e1.x[1] > 2000, `sticks include the base 0: ${JSON.stringify(e1)}`);
const e2 = C.dataExtent([{ id: 'l', type: 'line', x: [0, 1, 2], y: [-3, -1, -2] }]);
ok(e2.x[0] === 0 && e2.x[1] === 2 && e2.y[0] < -3 && e2.y[1] > -1, `line extent without x padding: ${JSON.stringify(e2)}`);
const e3 = C.dataExtent([{ id: 's', type: 'segments', segments: [{ x0: 0, x1: 1, y: -10 }, { x0: 2, x1: 3, y: -5 }] }]);
ok(e3.x[0] < 0 && e3.x[1] > 3 && e3.y[0] < -10 && e3.y[1] > -5, `segments extent: ${JSON.stringify(e3)}`);
const e4 = C.dataExtent([]);
ok(e4.x[1] > e4.x[0] && e4.y[1] > e4.y[0], 'empty extent is a finite window');

// ---- path ----
const X = C.linearScale(0, 2, 0, 200);
const Y = C.linearScale(0, 1, 100, 0);
const d = C.linePath([0, 1, 2, NaN, 2], [0, 1, 0, 0.5, 1], X, Y);
ok(d === 'M0.0,100.0L100.0,0.0L200.0,100.0M200.0,0.0', `linePath breaks at NaN: ${d}`);

// ---- layout / legend ----
const lay1 = C.layout(500, 300, { series: [{ id: 'a', label: 'A' }], xLabel: 'x' });
ok(lay1.legend.rows === 0 && lay1.t === 14 && lay1.pw === 500 - 62 - 14 && lay1.ph === 300 - 14 - 44, `layout without legend: ${JSON.stringify(lay1)}`);
const many = Array.from({ length: 8 }, (_, i) => ({ id: `s${i}`, label: `系列 ${i} の長い名前` }));
const lay2 = C.layout(400, 300, { series: many, topAxis: { map: (x) => x } });
ok(lay2.legend.rows >= 2 && lay2.t === lay2.legend.rows * 18 + 34, `legend wraps and pushes the plot down: rows ${lay2.legend.rows}, t ${lay2.t}`);

// ---- names of sticks that would overlap ----
const st = (i, x, y, value) => ({ i, x, y, value, label: `ν${i + 1}` });
const keep = (list) => [...C.thinStickLabels(list, 11.5)].sort().join();
ok(keep([st(0, 100, 50, 5), st(1, 105, 52, 9), st(2, 200, 50, 1)]) === '1,2', 'the stronger of two close sticks keeps its name');
ok(keep([st(0, 100, 50, 5), st(1, 110, 90, 2)]) === '0,1', 'different heights do not collide');
ok(keep([st(0, 100, 50, 5), st(1, 104, 90, 2)]) === '0', 'a name crossed by a taller stick is left out');
ok(keep([st(0, 100, 50, 3), st(1, 112, 50, 9), st(2, 124, 50, 2)]) === '1', 'a kept name blocks both neighbours');
ok(keep([st(0, 100, 50, 5), Object.assign(st(1, 102, 50, 9), { label: '' })]) === '0', 'a stick without a name blocks nothing');
const crowd = Array.from({ length: 60 }, (_, i) => st(i, 60 + 5 * i, 100 + ((i * 37) % 60), 100 - ((i * 37) % 60)));
const kept = crowd.filter((c) => C.thinStickLabels(crowd, 11.5).has(c.i));
const wd = (c) => C.textWidth(c.label, 11.5);
ok(kept.length > 5 && kept.every((a) => kept.every((b) => a === b || Math.abs(a.x - b.x) >= (wd(a) + wd(b)) / 2 || Math.abs(a.y - b.y) >= 14)), 'no two names overlap');
ok(kept.some((c) => c.value === 100), 'the strongest is named');

// ---- full markup ----
const series = [
  { id: 'spec', type: 'line', x: [500, 1000, 1500, 2000], y: [0, 3, 1, 0], color: '#15202B', label: '計算' },
  { id: 'modes', type: 'sticks', x: [800, 1600, 3000], y: [2, 5, 1], color: '#1F6FD1', pickable: true, labels: ['ν1', 'ν2', 'ν3'], label: 'モード' },
  { id: 'pts', type: 'markers', x: [1000, 2500], y: [1, 2], color: '#D1342F', pickable: true },
  { id: 'lv', type: 'segments', segments: [{ x0: 3500, x1: 3800, y: 4 }], color: '#555555', pickable: true },
];
const model = {
  W: 520, H: 320, series, view: { x: [400, 4000], y: [0, 6] }, xReversed: true, xLabel: '波数 (cm⁻¹)', yLabel: '強度',
  topAxis: { label: '波長 (µm)', map: (x) => 1e4 / x }, selection: { seriesId: 'modes', index: 1 },
  vlines: [{ x: 2000, label: 'Γ' }], clipId: 'c1', interactive: true,
};
const r = C.buildChartSvg(model);
const svg = r.svg;
ok(r.X(4000) < r.X(400) && near(r.X(4000), r.g.l) && near(r.X(400), r.g.l + r.g.pw), 'xReversed puts 4000 at the left edge');
ok((svg.match(/class="hit"/g) || []).length === 3 + 2 + 1, `hit areas for sticks, markers, segments: ${(svg.match(/class="hit"/g) || []).length}`);
ok(svg.includes('stroke="#06A654" stroke-width="3"'), 'selected stick highlighted');
ok(svg.includes('>ν2<') && svg.includes('>Γ<') && svg.includes('>波長 (µm)<') && svg.includes('>計算<') && svg.includes('>モード<'), 'labels, vertical line, top axis label and legend present');
ok(svg.includes('class="cursor"'), 'hover cursor in interactive markup');
const fig = C.buildChartSvg(Object.assign({}, model, { interactive: false })).svg;
ok(!fig.includes('class="hit"') && !fig.includes('class="cursor"'), 'figure markup without hit areas and cursor');
// top axis: tick text for 5 µm sits at x(2000 cm-1)
const topTicks = (markup, gt) => [...markup.matchAll(/<text x="([\d.]+)" y="([\d.]+)" text-anchor="middle" font-size="12" fill="#3D4A55">([^<]+)<\/text>/g)]
  .filter((k) => Number(k[2]) < gt).map((k) => ({ x: Number(k[1]), v: Number(k[3]) }));
const tops = topTicks(fig, r.g.t);
const m4 = tops.find((k) => k.v === 4);
const m10 = tops.find((k) => k.v === 10);
ok(m4 && m10 && near(m4.x, r.X(2500), 0.11) && near(m10.x, r.X(1000), 0.11), `top-axis ticks 4 µm at x(2500), 10 µm at x(1000): ${JSON.stringify(tops)}`);
ok(tops.length >= 3 && tops.every((k, i) => !i || k.x - tops[i - 1].x >= 24), `top-axis labels do not overlap: ${JSON.stringify(tops)}`);
// same without an inverse (bisection) and with an explicit inverse give the same position
const r2 = C.buildChartSvg(Object.assign({}, model, { topAxis: { map: (x) => 1e4 / x, inverse: (u) => 1e4 / u } })).svg;
ok(JSON.stringify(topTicks(r2, r.g.t)) === JSON.stringify(tops), 'top-axis bisection = explicit inverse');
// the line path stays inside the plot box horizontally
const pd = svg.match(/<path d="([^"]+)" fill="none" stroke="#15202B"/);
const xs = pd ? pd[1].match(/[ML]([\d.]+),/g).map((s) => Number(s.slice(1, -1))) : [];
ok(xs.length === 4 && xs.every((x) => x >= r.g.l - 0.05 && x <= r.g.l + r.g.pw + 0.05), `line path x within the plot: ${xs}`);
facts.svgLength = svg.length;

// ---- picking ----
const hitS = C.nearestPoint(series, r.X, r.Y, r.X(1600) + 3, r.Y(0.5), 10, true);
ok(hitS && hitS.seriesId === 'modes' && hitS.index === 1, `stick picked anywhere along it: ${JSON.stringify(hitS)}`);
const hitM = C.nearestPoint(series, r.X, r.Y, r.X(2500) - 2, r.Y(2) + 2, 10, true);
ok(hitM && hitM.seriesId === 'pts' && hitM.index === 1, `marker picked: ${JSON.stringify(hitM)}`);
const hitG = C.nearestPoint(series, r.X, r.Y, r.X(3650), r.Y(4) + 3, 10, true);
ok(hitG && hitG.seriesId === 'lv' && hitG.index === 0, `segment picked: ${JSON.stringify(hitG)}`);
ok(C.nearestPoint(series, r.X, r.Y, r.X(1200), r.Y(5.5), 10, true) === null, 'nothing near: null');
ok(C.nearestPoint([{ id: 'n', type: 'markers', x: [1], y: [1] }], r.X, r.Y, r.X(1), r.Y(1), 10, true) === null, 'non-pickable series ignored when pickableOnly');
ok(JSON.stringify(C.pointValue(series[3], 0)) === '{"x":3650,"y":4}', 'pointValue of a segment = its centre');

console.log(JSON.stringify({ failures, checks, facts }));
