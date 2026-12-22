// Chart: a small dependency-free SVG x–y chart in the style of the DOS and scan charts.
//
// Usage
//   import { Chart } from './chart.js';
//   const chart = new Chart(boxEl, {               // boxEl: a sized block (e.g. height: 300px)
//     xLabel: '波数 (cm⁻¹)', yLabel: '強度',
//     xReversed: true,                              // larger x on the left (IR)
//     topAxis: { label: '波長 (µm)', map: (x) => 1e4 / x },   // optional second x scale
//     onPick: (seriesId, i) => {},                  // click on a pickable marker / stick / segment
//     onHover: (seriesId, i, x) => {},              // optional; seriesId null when no point is near
//   });
//   chart.setSeries([
//     { id: 'spec', type: 'line', x: [...], y: [...], color: '#15202B', width: 1.6, label: 'B3LYP' },
//     { id: 'modes', type: 'sticks', x: [...], y: [...], color: '#1F6FD1', pickable: true, labels: ['ν1', …] },
//       // thinLabels: true — names of sticks that would overlap: only the largest |y| keeps its name
//     { id: 'pts', type: 'markers', x: [...], y: [...], color: '#D1342F', dash: '4 3' },
//     { id: 'lv', type: 'segments', segments: [{ x0, x1, y }, …], color: '#15202B', pickable: true },
//   ]);
//   chart.setRange({ x: [400, 4000], y: null });   // null = automatic (also the default)
//   chart.setSelection('modes', 3);                 // highlighted stick (null to clear)
//   chart.setVerticalLines([{ x: 1.21, label: 'Γ' }]);
//   saveSvgFigure(chart.toSvg(), 'ir');             // figure.js: off-screen <svg> for the PNG
//
// Wheel = zoom x about the cursor, drag = pan x, double click = back to the set x range.
// A legend is drawn when more than one series has a label.  Point indices are the indices
// into the series' x / y (or segments) arrays.  Non-finite values are skipped (a line breaks).
// The pure helpers (scale, ticks, extent, paths, layout, buildChartSvg) are exported for tests.

import { COMMA } from './strings.js';

const SVGNS = 'http://www.w3.org/2000/svg';
export const COLORS = { axis: '#7E8A95', grid: '#EEF1F3', tick: '#3D4A55', label: '#66737F', ink: '#15202B', select: '#06A654', marker: '#04813F' };
const fin = (v) => typeof v === 'number' && isFinite(v);

// ---------------- pure helpers ----------------

export function escXml(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/** Linear map [d0, d1] -> [r0, r1]; the returned function has .invert(). */
export function linearScale(d0, d1, r0, r1) {
  const k = d1 !== d0 ? (r1 - r0) / (d1 - d0) : 0;
  const f = (v) => r0 + (v - d0) * k;
  f.invert = (p) => (k ? d0 + (p - r0) / k : d0);
  return f;
}

/** Nice ticks in [lo, hi] (about n of them) and the decimals to print them with. */
export function chartTicks(lo, hi, n) {
  if (!fin(lo) || !fin(hi) || !(hi > lo)) return { step: 1, ticks: fin(lo) ? [lo] : [], decimals: 0 };
  const raw = (hi - lo) / Math.max(1, n);
  const p = Math.pow(10, Math.floor(Math.log10(raw)));
  const f = raw / p;
  const step = (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p;
  const ticks = [];
  for (let k = Math.ceil(lo / step - 1e-9); k * step <= hi + step * 1e-9; k++) {
    const v = k * step;
    ticks.push(Math.abs(v) < step * 1e-9 ? 0 : Number(v.toPrecision(12)));
  }
  return { step, ticks, decimals: Math.max(0, Math.min(6, -Math.floor(Math.log10(step) + 1e-9))) };
}

export function fmtTick(v, d) {
  const s = v.toFixed(d);
  return v < 0 && Number(s) !== 0 ? `−${s.slice(1)}` : s.replace(/^-/, '');
}

/** Points of a series as [{i, x, y}] (segments: their centres), finite ones only. */
function points(s) {
  if (s.type === 'segments') {
    return (s.segments || []).map((g, i) => ({ i, x: (g.x0 + g.x1) / 2, y: g.y, x0: g.x0, x1: g.x1 })).filter((p) => fin(p.x) && fin(p.y));
  }
  const xs = s.x || [];
  const ys = s.y || [];
  const out = [];
  for (let i = 0; i < xs.length; i++) if (fin(xs[i]) && fin(ys[i])) out.push({ i, x: xs[i], y: ys[i] });
  return out;
}

/** Automatic window over all series: x padded 4 % when there are discrete marks, y padded 8 %;
 * sticks always include their base (0). Degenerate ranges are widened. */
export function dataExtent(series) {
  let x0 = Infinity; let x1 = -Infinity; let y0 = Infinity; let y1 = -Infinity;
  let discrete = false;
  for (const s of series || []) {
    for (const p of points(s)) {
      x0 = Math.min(x0, s.type === 'segments' ? p.x0 : p.x);
      x1 = Math.max(x1, s.type === 'segments' ? p.x1 : p.x);
      y0 = Math.min(y0, p.y);
      y1 = Math.max(y1, p.y);
    }
    if (s.type === 'sticks') { const b = fin(s.base) ? s.base : 0; y0 = Math.min(y0, b); y1 = Math.max(y1, b); }
    if (s.type !== 'line') discrete = true;
  }
  if (!fin(x0)) { x0 = 0; x1 = 1; }
  if (!fin(y0)) { y0 = 0; y1 = 1; }
  if (x1 - x0 < 1e-12) { x0 -= 0.5; x1 += 0.5; }
  if (y1 - y0 < 1e-12) { y0 -= 0.5; y1 += 0.5; }
  const xp = discrete ? (x1 - x0) * 0.04 : 0;
  const yp = (y1 - y0) * 0.08;
  return { x: [x0 - xp, x1 + xp], y: [y0 === 0 ? 0 : y0 - yp, y1 + yp] };
}

/** SVG path data of a line series; a non-finite value starts a new sub-path. */
export function linePath(xs, ys, X, Y) {
  let d = '';
  let pen = false;
  for (let i = 0; i < xs.length; i++) {
    if (!fin(xs[i]) || !fin(ys[i])) { pen = false; continue; }
    d += `${pen ? 'L' : 'M'}${X(xs[i]).toFixed(1)},${Y(ys[i]).toFixed(1)}`;
    pen = true;
  }
  return d;
}

/** Rough text width (px) for layout without a DOM: CJK ≈ 1 em, others ≈ 0.56 em. */
export function textWidth(s, px) {
  let w = 0;
  for (const ch of String(s)) w += ch.charCodeAt(0) > 0x2e80 ? px : px * 0.56;
  return w;
}

/**
 * Names of sticks that would overlap: the largest |value| keeps its name; a smaller one is drawn only if
 * its box touches no name already kept and no taller stick runs through it.
 * items: [{i, x (centre), y (baseline, 4 px above the top of the stick), label, value}] -> Set of i.
 */
export function thinStickLabels(items, px) {
  const kept = [];
  const order = items.filter((it) => it.label).sort((a, b) => Math.abs(b.value) - Math.abs(a.value) || a.i - b.i);
  for (const it of order) {
    const w = textWidth(it.label, px) + 4;
    const h = px * 1.25;
    const crossed = items.some((o) => o !== it && Math.abs(o.x - it.x) < w / 2 - 1 && o.y + 4 < it.y);
    if (!crossed && kept.every((k) => Math.abs(k.x - it.x) >= (k.w + w) / 2 || Math.abs(k.y - it.y) >= h)) kept.push({ i: it.i, x: it.x, y: it.y, w });
  }
  return new Set(kept.map((k) => k.i));
}

/** Legend entries (series with a label), laid out in rows inside width W. */
export function legendLayout(series, W, l, r) {
  const items = (series || []).filter((s) => s.label);
  if (items.length < 2) return { rows: 0, items: [] };
  const out = [];
  let x = l;
  let row = 0;
  for (const s of items) {
    const w = 22 + 5 + textWidth(s.label, 12) + 14;
    if (x > l && x + w > W - r) { row++; x = l; }
    out.push({ s, x, row });
    x += w;
  }
  return { rows: row + 1, items: out };
}

/** Plot geometry for a W × H chart. */
export function layout(W, H, o) {
  const leg = legendLayout(o.series, W, 62, 14);
  const top = leg.rows * 18 + (o.topAxis ? 34 : 14);
  const g = { W, H, l: 62, r: 14, t: top, b: o.xLabel ? 44 : 28, legend: leg };
  g.pw = Math.max(10, W - g.l - g.r);
  g.ph = Math.max(10, H - g.t - g.b);
  return g;
}

/** x of the top axis for value u of topAxis.map: inverse if given, else bisection on [a, b]. */
function topInverse(top, u, a, b) {
  if (top.inverse) return top.inverse(u);
  let lo = a; let hi = b;
  const fa = top.map(a) - u;
  for (let k = 0; k < 60; k++) {
    const m = (lo + hi) / 2;
    const fm = top.map(m) - u;
    if ((fm < 0) === (fa < 0)) lo = m; else hi = m;
  }
  return (lo + hi) / 2;
}

/**
 * The chart's SVG markup (inner part).  model: {W, H, series, view: {x, y}, xReversed, topAxis,
 * xLabel, yLabel, selection: {seriesId, index}, vlines, clipId, interactive (hit areas + cursor)}.
 * Returns {svg, g, X, Y}.
 */
export function buildChartSvg(m) {
  const g = layout(m.W, m.H, m);
  const [xa, xb] = m.view.x;
  const [ya, yb] = m.view.y;
  const X = m.xReversed ? linearScale(xa, xb, g.l + g.pw, g.l) : linearScale(xa, xb, g.l, g.l + g.pw);
  const Y = linearScale(ya, yb, g.t + g.ph, g.t);
  const yBottom = g.t + g.ph;
  const clip = m.clipId || 'chart-clip';
  let s = `<defs><clipPath id="${clip}"><rect x="${g.l}" y="${g.t - 6}" width="${g.pw}" height="${g.ph + 12}"/></clipPath></defs>`;
  // axes, grid, ticks
  const xt = chartTicks(xa, xb, Math.max(3, Math.round(g.pw / 70)));
  const yt = chartTicks(ya, yb, Math.max(3, Math.round(g.ph / 50)));
  for (const v of xt.ticks) {
    const x = X(v).toFixed(1);
    s += `<line x1="${x}" x2="${x}" y1="${g.t}" y2="${yBottom}" stroke="${COLORS.grid}"/>`;
    s += `<line x1="${x}" x2="${x}" y1="${yBottom}" y2="${yBottom + 4}" stroke="${COLORS.axis}"/>`;
    s += `<text x="${x}" y="${yBottom + 17}" text-anchor="middle" font-size="12.5" fill="${COLORS.tick}">${escXml(fmtTick(v, xt.decimals))}</text>`;
  }
  for (const v of yt.ticks) {
    const y = Y(v).toFixed(1);
    s += `<line x1="${g.l}" x2="${g.l + g.pw}" y1="${y}" y2="${y}" stroke="${COLORS.grid}"/>`;
    s += `<line x1="${g.l - 4}" x2="${g.l}" y1="${y}" y2="${y}" stroke="${COLORS.axis}"/>`;
    s += `<text x="${g.l - 7}" y="${(Number(y) + 4.3).toFixed(1)}" text-anchor="end" font-size="12" fill="${COLORS.tick}">${escXml(fmtTick(v, yt.decimals))}</text>`;
  }
  s += `<line x1="${g.l}" x2="${g.l}" y1="${g.t}" y2="${yBottom}" stroke="${COLORS.axis}"/>`;
  s += `<line x1="${g.l}" x2="${g.l + g.pw}" y1="${yBottom}" y2="${yBottom}" stroke="${COLORS.axis}"/>`;
  if (m.xLabel) s += `<text x="${g.l + g.pw / 2}" y="${m.H - 8}" text-anchor="middle" font-size="12.5" fill="${COLORS.label}">${escXml(m.xLabel)}</text>`;
  if (m.yLabel) s += `<text transform="translate(14 ${g.t + g.ph / 2}) rotate(-90)" text-anchor="middle" font-size="12.5" fill="${COLORS.label}">${escXml(m.yLabel)}</text>`;
  if (m.topAxis && typeof m.topAxis.map === 'function') {
    const ua = m.topAxis.map(xa);
    const ub = m.topAxis.map(xb);
    s += `<line x1="${g.l}" x2="${g.l + g.pw}" y1="${g.t}" y2="${g.t}" stroke="${COLORS.axis}"/>`;
    if (fin(ua) && fin(ub)) {
      // a non-linear map crowds the ticks on one side: take fine ticks and keep those that
      // are at least one label width apart, from the left
      const tt = chartTicks(Math.min(ua, ub), Math.max(ua, ub), Math.max(4, Math.round(g.pw / 30)));
      const marks = tt.ticks.map((u) => ({ u, x: X(topInverse(m.topAxis, u, xa, xb)) }))
        .filter((k) => fin(k.x) && k.x >= g.l - 0.5 && k.x <= g.l + g.pw + 0.5).sort((p, q) => p.x - q.x);
      let last = -Infinity;
      for (const { u, x } of marks) {
        const w = Math.max(24, textWidth(fmtTick(u, tt.decimals), 12) + 10);
        if (x - last < w) continue;
        last = x;
        s += `<line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${g.t - 4}" y2="${g.t}" stroke="${COLORS.axis}"/>`;
        s += `<text x="${x.toFixed(1)}" y="${g.t - 7}" text-anchor="middle" font-size="12" fill="${COLORS.tick}">${escXml(fmtTick(u, tt.decimals))}</text>`;
      }
    }
    if (m.topAxis.label) s += `<text x="${g.l + g.pw}" y="${g.t - 21}" text-anchor="end" font-size="12" fill="${COLORS.label}">${escXml(m.topAxis.label)}</text>`;
  }
  // legend (above the plot)
  for (const it of g.legend.items) {
    const y = 11 + it.row * 18;
    const c = it.s.color || COLORS.ink;
    s += `<line x1="${it.x}" x2="${it.x + 22}" y1="${y}" y2="${y}" stroke="${c}" stroke-width="${it.s.width || 2}"${it.s.dash ? ` stroke-dasharray="${it.s.dash}"` : ''}/>`;
    if (it.s.type === 'markers') s += `<circle cx="${it.x + 11}" cy="${y}" r="3.4" fill="${c}"/>`;
    s += `<text x="${it.x + 27}" y="${y + 4.2}" font-size="12" fill="${COLORS.ink}">${escXml(it.s.label)}</text>`;
  }
  // data
  s += `<g clip-path="url(#${clip})">`;
  for (const v of m.vlines || []) {
    if (!fin(v.x)) continue;
    const x = X(v.x).toFixed(1);
    const col = v.color || COLORS.marker;
    s += `<line x1="${x}" x2="${x}" y1="${g.t}" y2="${yBottom}" stroke="${col}" stroke-width="1.3" stroke-dasharray="${v.dash || '5 4'}"/>`;
    if (v.label) s += `<text x="${(Number(x) + (v.anchor === 'end' ? -4 : 4)).toFixed(1)}" y="${g.t + 12}"${v.anchor === 'end' ? ' text-anchor="end"' : ''} font-size="11.5" font-weight="700" fill="${col}">${escXml(v.label)}</text>`;
  }
  const sel = m.selection || null;
  let hits = '';
  for (const se of m.series || []) {
    const c = se.color || COLORS.ink;
    const dash = se.dash ? ` stroke-dasharray="${se.dash}"` : '';
    const isSel = (i) => sel && sel.seriesId === se.id && sel.index === i;
    const lab = (p, x, y) => (se.labels && se.labels[p.i] ? `<text x="${x}" y="${y}" text-anchor="middle" font-size="11.5" fill="${COLORS.tick}">${escXml(se.labels[p.i])}</text>` : '');
    const hitAttr = (p) => `class="hit" data-series="${escXml(se.id)}" data-index="${p.i}" fill="transparent"${se.pickable ? ' style="cursor:pointer"' : ''}`;
    if (se.type === 'line') {
      s += `<path d="${linePath(se.x || [], se.y || [], X, Y)}" fill="none" stroke="${c}" stroke-width="${se.width || 1.8}" stroke-linejoin="round"${dash}/>`;
    } else if (se.type === 'sticks') {
      const base = Y(fin(se.base) ? se.base : 0).toFixed(1);
      const labY = (p) => Math.min(Y(p.y), Number(base)) - 4;
      const inPlot = (p) => X(p.x) >= g.l && X(p.x) <= g.l + g.pw;
      const named = se.thinLabels && se.labels
        ? thinStickLabels(points(se).filter(inPlot).map((p) => ({ i: p.i, x: X(p.x), y: labY(p), label: se.labels[p.i], value: p.y })), 11.5) : null;
      for (const p of points(se)) {
        const x = X(p.x).toFixed(1);
        const y = Y(p.y).toFixed(1);
        const on = isSel(p.i);
        s += `<line x1="${x}" x2="${x}" y1="${base}" y2="${y}" stroke="${on ? COLORS.select : c}" stroke-width="${on ? 3 : se.width || 1.6}"${dash}/>`;
        if (!named || named.has(p.i)) s += lab(p, x, labY(p).toFixed(1));
        hits += `<rect ${hitAttr(p)} x="${(Number(x) - 4).toFixed(1)}" y="${Math.min(Number(y), Number(base)).toFixed(1)}" width="8" height="${Math.max(6, Math.abs(Number(base) - Number(y))).toFixed(1)}"/>`;
      }
    } else if (se.type === 'markers') {
      const ps = points(se);
      if (se.connect && ps.length > 1) s += `<path d="${linePath(se.x, se.y, X, Y)}" fill="none" stroke="${c}" stroke-width="${se.width || 1.6}"${dash}/>`;
      for (const p of ps) {
        const x = X(p.x).toFixed(1);
        const y = Y(p.y).toFixed(1);
        s += `<circle cx="${x}" cy="${y}" r="${isSel(p.i) ? 5 : 3.2}" fill="${c}"/>`;
        if (isSel(p.i)) s += `<circle cx="${x}" cy="${y}" r="8" fill="none" stroke="${COLORS.select}" stroke-width="2"/>`;
        s += lab(p, x, (Number(y) - 9).toFixed(1));
        hits += `<circle ${hitAttr(p)} cx="${x}" cy="${y}" r="8"/>`;
      }
    } else if (se.type === 'segments') {
      for (const p of points(se)) {
        const xa1 = X(p.x0);
        const xb1 = X(p.x1);
        const y = Y(p.y).toFixed(1);
        const on = isSel(p.i);
        s += `<line x1="${xa1.toFixed(1)}" x2="${xb1.toFixed(1)}" y1="${y}" y2="${y}" stroke="${on ? COLORS.select : c}" stroke-width="${on ? 4 : se.width || 2.5}"${dash}/>`;
        s += lab(p, ((xa1 + xb1) / 2).toFixed(1), (Number(y) - 5).toFixed(1));
        hits += `<rect ${hitAttr(p)} x="${Math.min(xa1, xb1).toFixed(1)}" y="${(Number(y) - 5).toFixed(1)}" width="${Math.max(4, Math.abs(xb1 - xa1)).toFixed(1)}" height="10"/>`;
      }
    }
  }
  s += '</g>';
  if (m.interactive) {
    s += hits;
    s += `<line class="cursor" x1="0" x2="0" y1="${g.t}" y2="${yBottom}" stroke="${COLORS.label}" stroke-width="1" stroke-dasharray="2 3" visibility="hidden"/>`;
  }
  return { svg: s, g, X, Y };
}

/** Nearest point of any series to pixel (px, py) within maxDist px, as {seriesId, index, dist}.
 * Sticks are measured horizontally only (the whole stick is a target); pickableOnly filters. */
export function nearestPoint(series, X, Y, px, py, maxDist, pickableOnly) {
  let best = null;
  for (const s of series || []) {
    if (pickableOnly && !s.pickable) continue;
    if (s.type === 'line') continue;
    for (const p of points(s)) {
      let d;
      if (s.type === 'sticks') d = Math.abs(X(p.x) - px);
      else if (s.type === 'segments') {
        const a = Math.min(X(p.x0), X(p.x1));
        const b = Math.max(X(p.x0), X(p.x1));
        const dx = px < a ? a - px : px > b ? px - b : 0;
        d = Math.hypot(dx, Y(p.y) - py);
      } else d = Math.hypot(X(p.x) - px, Y(p.y) - py);
      if (d <= maxDist && (!best || d < best.dist)) best = { seriesId: s.id, index: p.i, dist: d };
    }
  }
  return best;
}

/** Value of a series at index i as {x, y} (segments: centre). */
export function pointValue(s, i) {
  if (!s) return null;
  if (s.type === 'segments') { const g = (s.segments || [])[i]; return g ? { x: (g.x0 + g.x1) / 2, y: g.y } : null; }
  return { x: (s.x || [])[i], y: (s.y || [])[i] };
}

// ---------------- the chart (DOM) ----------------

let chartCount = 0;

export class Chart {
  constructor(container, opts) {
    this.box = container;
    this.o = Object.assign({}, opts || {});
    this.series = [];
    this.range = { x: null, y: null };
    this.viewX = null; // x window after zoom / pan, else null
    this.selection = null;
    this.vlines = [];
    this.clipId = `chart-clip-${++chartCount}`;
    this.svg = document.createElementNS(SVGNS, 'svg');
    this.svg.setAttribute('class', 'chart-svg dos-svg');
    this.tip = document.createElement('div');
    this.tip.className = 'tooltip';
    this.tip.hidden = true;
    if (window.getComputedStyle(container).position === 'static') container.style.position = 'relative';
    container.append(this.svg, this.tip);
    if (typeof ResizeObserver !== 'undefined') {
      this.ro = new ResizeObserver(() => this.render());
      this.ro.observe(container);
    } else window.addEventListener('resize', () => this.render());
    this.bind();
  }

  setSeries(list) { this.series = (list || []).slice(); this.render(); }

  setRange(r) {
    r = r || {};
    if ('x' in r) { this.range.x = r.x ? r.x.slice() : null; this.viewX = null; }
    if ('y' in r) this.range.y = r.y ? r.y.slice() : null;
    this.render();
  }

  setSelection(seriesId, index) {
    this.selection = seriesId === null || seriesId === undefined ? null : { seriesId, index };
    this.render();
  }

  setVerticalLines(lines) { this.vlines = (lines || []).slice(); this.render(); }

  setOptions(o) { Object.assign(this.o, o || {}); this.render(); }

  /** The x and y windows used now. */
  view() {
    const auto = dataExtent(this.series);
    const x = this.viewX || this.range.x || auto.x;
    let y = this.range.y;
    if (!y) {
      // automatic y over the points inside the x window (so zooming in rescales)
      const [a, b] = [Math.min(x[0], x[1]), Math.max(x[0], x[1])];
      const inside = this.series.map((s) => {
        if (s.type === 'segments') return Object.assign({}, s, { segments: (s.segments || []).filter((g) => Math.max(g.x0, g.x1) >= a && Math.min(g.x0, g.x1) <= b) });
        const xs = []; const ys = [];
        (s.x || []).forEach((v, i) => { if (v >= a && v <= b) { xs.push(v); ys.push(s.y[i]); } });
        return Object.assign({}, s, { x: xs, y: ys });
      });
      y = dataExtent(inside).y;
    }
    return { x, y };
  }

  model(interactive) {
    const W = Math.max(280, this.box.clientWidth || Number(this.svg.getAttribute('width')) || 480);
    const H = Math.max(160, this.box.clientHeight || Number(this.svg.getAttribute('height')) || 300);
    return {
      W, H, series: this.series, view: this.view(), xReversed: !!this.o.xReversed, topAxis: this.o.topAxis || null,
      xLabel: this.o.xLabel || '', yLabel: this.o.yLabel || '', selection: this.selection, vlines: this.vlines,
      clipId: interactive ? this.clipId : `${this.clipId}-fig`, interactive,
    };
  }

  render() {
    if (!this.box.clientWidth) return; // hidden tab: drawn when it becomes visible (ResizeObserver)
    const m = this.model(true);
    const r = buildChartSvg(m);
    this.g = r.g;
    this.X = r.X;
    this.Y = r.Y;
    this.svg.setAttribute('viewBox', `0 0 ${m.W} ${m.H}`);
    this.svg.setAttribute('width', m.W);
    this.svg.setAttribute('height', m.H);
    this.svg.innerHTML = r.svg;
  }

  /** Markup of the chart without hit areas and cursor (a whole <svg> document). */
  toSvgString() {
    const m = this.model(false);
    return `<svg xmlns="${SVGNS}" width="${m.W}" height="${m.H}" viewBox="0 0 ${m.W} ${m.H}">${buildChartSvg(m).svg}</svg>`;
  }

  /** An off-screen <svg> element for figure.js saveSvgFigure (removed again after 3 s). */
  toSvg() {
    const m = this.model(false);
    const out = document.createElementNS(SVGNS, 'svg');
    out.setAttribute('width', String(m.W));
    out.setAttribute('height', String(m.H));
    out.setAttribute('viewBox', `0 0 ${m.W} ${m.H}`);
    out.innerHTML = buildChartSvg(m).svg;
    out.style.position = 'absolute';
    out.style.left = '-99999px';
    out.style.top = '0';
    document.body.append(out);
    setTimeout(() => { if (out.parentNode) out.parentNode.removeChild(out); }, 3000);
    return out;
  }

  destroy() {
    if (this.ro) this.ro.disconnect();
    this.svg.remove();
    this.tip.remove();
  }

  /** Pointer position in SVG units (the page may be scaled, e.g. by a CSS transform). */
  local(e) {
    const r = this.svg.getBoundingClientRect();
    const k = r.width ? (Number(this.svg.getAttribute('width')) || r.width) / r.width : 1;
    return { px: (e.clientX - r.left) * k, py: (e.clientY - r.top) * k };
  }

  bind() {
    const svg = this.svg;
    svg.addEventListener('wheel', (e) => {
      if (!this.g) return;
      e.preventDefault();
      const { px } = this.local(e);
      const [a, b] = this.view().x;
      const xm = this.X.invert(px);
      const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
      const f = Math.exp(dy * 0.0018);
      const full = this.range.x || dataExtent(this.series).x;
      const span = Math.abs(b - a) * f;
      if (span < Math.abs(full[1] - full[0]) * 1e-4 || span > Math.abs(full[1] - full[0]) * 1.5) return;
      this.viewX = [xm - (xm - a) * f, xm + (b - xm) * f];
      this.tip.hidden = true;
      this.render();
    }, { passive: false });
    svg.addEventListener('dblclick', () => { this.viewX = null; this.render(); });
    svg.addEventListener('pointerdown', (e) => {
      if (!this.g || e.button !== 0) return;
      this.drag = { x: e.clientX, view: this.view().x.slice(), moved: false };
      try { svg.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
    });
    svg.addEventListener('pointermove', (e) => {
      if (!this.g) return;
      if (this.drag) {
        const dx = e.clientX - this.drag.x;
        if (Math.abs(dx) > 4) this.drag.moved = true;
        if (this.drag.moved) {
          const [a, b] = this.drag.view;
          const dX = -(dx / this.g.pw) * (b - a) * (this.o.xReversed ? -1 : 1);
          this.viewX = [a + dX, b + dX];
          svg.classList.add('dragging');
          this.tip.hidden = true;
          this.render();
        }
        return;
      }
      this.hover(e);
    });
    const end = (e) => {
      const dr = this.drag;
      this.drag = null;
      svg.classList.remove('dragging');
      if (dr && !dr.moved && e.type === 'pointerup' && this.o.onPick) {
        const { px, py } = this.local(e);
        const hit = nearestPoint(this.series, this.X, this.Y, px, py, 10, true);
        if (hit) this.o.onPick(hit.seriesId, hit.index);
      }
    };
    svg.addEventListener('pointerup', end);
    svg.addEventListener('pointercancel', end);
    svg.addEventListener('pointerleave', () => { if (!this.drag) this.hoverOff(); });
  }

  hover(e) {
    const g = this.g;
    const { px, py } = this.local(e);
    const cur = cursorOf(this.svg);
    if (px < g.l || px > g.l + g.pw || py < g.t || py > g.t + g.ph) { this.hoverOff(); return; }
    const x = this.X.invert(px);
    if (cur) { cur.setAttribute('x1', px); cur.setAttribute('x2', px); cur.setAttribute('visibility', 'visible'); }
    const hit = nearestPoint(this.series, this.X, this.Y, px, py, 10, false);
    const fmt = (v) => (fin(v) ? Number(v.toPrecision(6)).toString() : '–');
    let html;
    if (hit) {
      const s = this.series.find((q) => q.id === hit.seriesId);
      const p = pointValue(s, hit.index);
      const name = (s.labels && s.labels[hit.index]) || s.label || '';
      html = `${name ? `<div class="tip-title">${escXml(name)}</div>` : ''}<div class="num">x = ${escXml(fmt(p.x))}${COMMA}y = ${escXml(fmt(p.y))}</div>`;
    } else html = `<div class="num">x = ${escXml(fmt(x))}</div>`;
    if (this.o.onHover) this.o.onHover(hit ? hit.seriesId : null, hit ? hit.index : null, x);
    this.tip.innerHTML = html;
    this.tip.hidden = false;
    const W = this.box.clientWidth;
    const tw = this.tip.offsetWidth;
    this.tip.style.left = `${Math.max(2, px + 14 + tw > W - 4 ? px - tw - 14 : px + 14)}px`;
    this.tip.style.top = `${Math.max(2, py + 12)}px`;
  }

  hoverOff() {
    const cur = cursorOf(this.svg);
    if (cur) cur.setAttribute('visibility', 'hidden');
    this.tip.hidden = true;
    if (this.o.onHover) this.o.onHover(null, null, null);
  }
}

function cursorOf(svg) {
  return svg.querySelector('.cursor');
}
