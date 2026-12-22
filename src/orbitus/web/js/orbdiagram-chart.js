// Walsh / correlation diagram (stage SE): pure SVG builder for the main chart of the tab
// 「軌道の相関」.  Orbital energy (eV) against the path coordinate, one line per tracked orbital,
// coloured by its irrep in the point group of the whole path, solid while occupied and dashed while
// empty, the HOMO drawn thicker; at the left and right edges the labels of the end geometries in
// their own point groups (gutters outside the plot, labels pushed apart when they would overlap),
// the two end groups above the edges and the path group in the middle; a legend at the bottom.
//
// Built on the pure helpers of chart.js (scales, ticks) rather than on Chart itself: Chart has no
// label gutters beside the plot.  DOM-free (node checks in tests/orbdiagram_check.mjs).
import { L } from './strings.js';
import { linearScale, chartTicks, fmtTick, escXml, linePath } from './chart.js';

export const CORE_EV = -60; // lines below this at every point count as core levels
export const IRREP_COLORS = ['#1F6FD1', '#D1342F', '#1E9E4A', '#8A4FC7', '#B7791F', '#0F8B8D', '#C2185B', '#5D4037', '#546E7A', '#E65100'];
const INK = '#15202B';
const MUTED = '#66737F';
const AXIS = '#7E8A95';
const GRID = '#EEF1F3';
const SELECT = '#06A654';
// legend
const NO_LABEL = L('（ラベルなし）', '(no label)');
const OCCUPIED = L('占有', 'Occupied');
const VIRTUAL = L('空', 'Virtual');
const BROKEN = L('対称性の破れ（説明は下）', 'Broken symmetry (see below)');
const fin = (v) => typeof v === 'number' && isFinite(v);

/** SVG <tspan> markup of an orbital / irrep label: '1b1' -> 1b + subscript 1, "1a2''" -> 1a₂″, '2σg' -> 2σ + g. */
export function labelTspans(label, fs) {
  if (!label) return '';
  const m = /^(\d*)([A-Za-zσπδφΣΠΔΦ])([0-9gu]*)(['"′″]*)([+\-−]?)(.*)$/.exec(String(label));
  if (!m) return escXml(label);
  const [, n, letter, sub, primes, sign, rest] = m;
  const small = Math.round(fs * 0.72);
  const d = Math.round(fs * 0.3);
  let s = `<tspan>${escXml(n + letter)}</tspan>`;
  if (sub) s += `<tspan dy="${d}" font-size="${small}">${escXml(sub)}</tspan><tspan dy="${-d}"></tspan>`;
  if (primes) s += `<tspan>${escXml(primes.replace(/''|"/g, '″').replace(/'/g, '′'))}</tspan>`;
  if (sign) s += `<tspan dy="${-d}" font-size="${small}">${escXml(sign === '-' ? '−' : sign)}</tspan><tspan dy="${d}"></tspan>`;
  if (rest) s += `<tspan>${escXml(rest)}</tspan>`;
  return s;
}

/** Point group name as SVG tspans: 'C2v' -> C + sub 2v, 'Dinfh' -> D + sub ∞h. */
export function groupTspans(name, fs) {
  if (!name) return '';
  const nm = name === 'Dinfh' ? 'D∞h' : name === 'Cinfv' ? 'C∞v' : name;
  const small = Math.round(fs * 0.72);
  const d = Math.round(fs * 0.3);
  if (nm.length < 2) return `<tspan>${escXml(nm)}</tspan>`;
  return `<tspan>${escXml(nm[0])}</tspan><tspan dy="${d}" font-size="${small}">${escXml(nm.slice(1))}</tspan><tspan dy="${-d}"></tspan>`;
}

export function isCore(line) {
  return line.energies_ev.every((e) => e < CORE_EV);
}

export function isVirtual(line) {
  return !line.occ.some((o) => o > 1e-6);
}

/**
 * Lines to draw: one channel; without core levels when `valence`; the occupied lines and the
 * `nVirtual` lowest empty lines (lowest = smallest minimum energy along the path).
 */
export function visibleLines(res, view) {
  const v = view || {};
  const ch = v.channel && res.channels.includes(v.channel) ? v.channel : res.channels[0];
  let lines = res.lines.filter((l) => l.channel === ch);
  if (v.valence !== false) {
    const val = lines.filter((l) => !isCore(l));
    if (val.length) lines = val;
  }
  const occ = lines.filter((l) => !isVirtual(l));
  const virt = lines.filter(isVirtual).sort((a, b) => Math.min(...a.energies_ev) - Math.min(...b.energies_ev));
  const nv = fin(v.nVirtual) ? Math.max(0, v.nVirtual | 0) : virt.length;
  const keep = new Set(occ.concat(virt.slice(0, nv)).map((l) => l.id));
  return lines.filter((l) => keep.has(l.id));
}

/** Path irreps in the order they first appear going up in energy at the left edge. */
export function irrepOrder(lines) {
  const out = [];
  for (const l of lines.slice().sort((a, b) => a.energies_ev[0] - b.energies_ev[0])) {
    const ir = l.irrep_path || '';
    if (!out.includes(ir)) out.push(ir);
  }
  return out;
}

/** {irrep: colour}; the irreps of the whole result get fixed colours (so a filter keeps them). */
export function colorMap(res) {
  const map = {};
  irrepOrder(res.lines).forEach((ir, k) => { map[ir] = ir ? IRREP_COLORS[k % IRREP_COLORS.length] : MUTED; });
  return map;
}

/** Labels of one edge (k = 0 or last): degenerate lines with the same label are merged. */
export function edgeLabels(lines, k, homoId) {
  const items = [];
  for (const l of lines.slice().sort((a, b) => a.energies_ev[k] - b.energies_ev[k])) {
    const lab = l.labels[k] || '';
    const e = l.energies_ev[k];
    const prev = items[items.length - 1];
    if (prev && lab && prev.label === lab && Math.abs(prev.e - e) < 2e-3) {
      prev.ids.push(l.id);
      prev.homo = prev.homo || l.id === homoId;
      continue;
    }
    items.push({ label: lab, e, ids: [l.id], irrep: l.irrep_path || '', homo: l.id === homoId });
  }
  return items;
}

/**
 * Push label positions apart: items [{y}] (pixels, any order) get `ly` with at least `gap`
 * between neighbours, as close to y as possible, inside [lo, hi].
 */
export function declutter(items, gap, lo, hi) {
  const s = items.slice().sort((a, b) => a.y - b.y);
  for (const it of s) it.ly = Math.min(hi, Math.max(lo, it.y));
  // forward pass then backward pass, repeated a few times (clusters settle around their mean)
  for (let rep = 0; rep < 6; rep++) {
    for (let i = 1; i < s.length; i++) if (s[i].ly - s[i - 1].ly < gap) s[i].ly = s[i - 1].ly + gap;
    if (s.length && s[s.length - 1].ly > hi) s[s.length - 1].ly = hi;
    for (let i = s.length - 2; i >= 0; i--) if (s[i + 1].ly - s[i].ly < gap) s[i].ly = s[i + 1].ly - gap;
    if (s.length && s[0].ly < lo) s[0].ly = lo;
  }
  return items;
}

/** Rough text width (px) at font size fs: CJK characters ~1 em, others ~0.6 em. */
export function textWidth(t, fs) {
  let w = 0;
  for (const ch of String(t)) w += /[\u3000-\u9fff\uff00-\uffef]/.test(ch) ? fs : 0.6 * fs;
  return w;
}

/** Width (px) of a number at font size fs: digits and signs 0.6 em, point and comma 0.3 em. */
export function numberWidth(t, fs) {
  let w = 0;
  for (const ch of String(t)) w += (/[.,]/.test(ch) ? 0.3 : 0.6) * fs;
  return w;
}

/**
 * Legend entries [{w}] (pixel widths) placed left to right from x0, wrapped onto new rows so that
 * no entry passes x0 + maxW.  Returns [{x, row}] and the number of rows.
 */
export function legendLayout(items, x0, maxW) {
  const out = [];
  let x = x0;
  let row = 0;
  for (const it of items) {
    if (x > x0 && x + it.w > x0 + maxW) { row += 1; x = x0; }
    out.push({ x, row });
    x += it.w + 14;
  }
  return { pos: out, rows: out.length ? row + 1 : 0 };
}

/** Symmetry-broken points (res.broken) of one channel: sorted point indices. */
export function brokenPoints(res, channel) {
  const ch = channel && res.channels.includes(channel) ? channel : res.channels[0];
  return [...new Set((res.broken || []).filter((b) => b.channel === ch).map((b) => b.index))].sort((a, b) => a - b);
}

/** y window (eV) over the visible lines, padded 6 %. */
export function energyRange(lines) {
  let a = Infinity; let b = -Infinity;
  for (const l of lines) for (const e of l.energies_ev) if (fin(e)) { a = Math.min(a, e); b = Math.max(b, e); }
  if (!fin(a)) return [0, 1];
  if (b - a < 1e-6) { a -= 0.5; b += 0.5; }
  const p = (b - a) * 0.06;
  return [a - p, b + p];
}

const LABEL_GAP = 13; // px between the orbital names at an edge

/**
 * The diagram.  model: {res, view: {channel, valence, nVirtual}, W, H, cursor (point index or
 * null), selection ({line, point} or null), interactive}.  Returns {svg, X, Y, g, targets:
 * [{line, point, px, py}]}.  H is a wish: with so many orbital names at an edge that they do not fit
 * below each other, the figure becomes higher (the height used is g.H).
 */
export function buildWalshSvg(m) {
  const res = m.res;
  const W = Math.max(320, m.W || 640);
  const lines = visibleLines(res, m.view);
  const colors = colorMap(res);
  const xs = res.path.x;
  const n = xs.length;
  const homo = res.homo || [];
  const [ya, yb] = energyRange(lines);
  // room for the axis title (18 px) and the widest number of the energy axis
  const yChars = chartTicks(ya, yb, 6);
  const ticksW = Math.max(50, Math.ceil(25 + Math.max(...yChars.ticks.map((v) => numberWidth(fmtTick(v, yChars.decimals), 12)))));
  const gut = Math.max(46, Math.min(78, W * 0.1));
  const broken = brokenPoints(res, m.view && m.view.channel);
  // legend entries: irrep colours, line styles, the broken-symmetry marker when there is one
  const used = irrepOrder(lines);
  const leg = used.map((ir) => ({ kind: 'irrep', ir, w: 24 + (ir ? textWidth(ir, 12) + 2 : textWidth(NO_LABEL, 12)) }))
    .concat([{ kind: 'occ', w: 26 + textWidth(OCCUPIED, 12) }, { kind: 'virt', w: 26 + textWidth(VIRTUAL, 12) },
      { kind: 'homo', w: 26 + textWidth('HOMO', 12) }])
    .concat(broken.length ? [{ kind: 'broken', w: 16 + textWidth(BROKEN, 12) }] : []);
  const legL = legendLayout(leg, ticksW, W - ticksW - 8);
  const g = { l: ticksW + gut, r: gut + 6, t: 40, b: 52 + 18 * legL.rows };
  g.pw = Math.max(60, W - g.l - g.r);
  const names = [[0, homo[0]], [n - 1, homo[n - 1]]].map(([k, hm]) => edgeLabels(lines, k, hm));
  const H = Math.max(260, m.H || 420, g.t + g.b + 6 + LABEL_GAP * (Math.max(...names.map((q) => q.length)) - 1));
  g.ph = Math.max(60, H - g.t - g.b);
  const X = linearScale(xs[0], xs[n - 1], g.l, g.l + g.pw);
  const Y = linearScale(ya, yb, g.t + g.ph, g.t);
  const yBottom = g.t + g.ph;
  let s = '';
  // grid, axes, ticks
  const yt = chartTicks(ya, yb, Math.max(3, Math.round(g.ph / 45)));
  for (const v of yt.ticks) {
    const y = Y(v).toFixed(1);
    s += `<line x1="${g.l}" x2="${g.l + g.pw}" y1="${y}" y2="${y}" stroke="${GRID}"/>`;
    s += `<line x1="${ticksW - 4}" x2="${ticksW}" y1="${y}" y2="${y}" stroke="${AXIS}"/>`;
    s += `<text x="${ticksW - 7}" y="${(Number(y) + 4.2).toFixed(1)}" text-anchor="end" font-size="12" fill="#3D4A55">${escXml(fmtTick(v, yt.decimals))}</text>`;
  }
  const lo = Math.min(xs[0], xs[n - 1]);
  const hi = Math.max(xs[0], xs[n - 1]);
  const xt = chartTicks(lo, hi, Math.max(3, Math.round(g.pw / 75)));
  for (const v of xt.ticks) {
    const x = X(v).toFixed(1);
    s += `<line x1="${x}" x2="${x}" y1="${g.t}" y2="${yBottom}" stroke="${GRID}"/>`;
    s += `<line x1="${x}" x2="${x}" y1="${yBottom}" y2="${yBottom + 4}" stroke="${AXIS}"/>`;
    s += `<text x="${x}" y="${yBottom + 17}" text-anchor="middle" font-size="12.5" fill="#3D4A55">${escXml(fmtTick(v, xt.decimals))}</text>`;
  }
  s += `<line x1="${ticksW}" x2="${ticksW}" y1="${g.t}" y2="${yBottom}" stroke="${AXIS}"/>`;
  s += `<line x1="${g.l}" x2="${g.l}" y1="${g.t}" y2="${yBottom}" stroke="${AXIS}" stroke-dasharray="2 3"/>`;
  s += `<line x1="${g.l + g.pw}" x2="${g.l + g.pw}" y1="${g.t}" y2="${yBottom}" stroke="${AXIS}" stroke-dasharray="2 3"/>`;
  s += `<line x1="${ticksW}" x2="${W - 6}" y1="${yBottom}" y2="${yBottom}" stroke="${AXIS}"/>`;
  s += `<text transform="translate(13 ${g.t + g.ph / 2}) rotate(-90)" text-anchor="middle" font-size="12.5" fill="${MUTED}">${L('軌道エネルギー (eV)', 'Orbital energy (eV)')}</text>`;
  s += `<text x="${g.l + g.pw / 2}" y="${yBottom + 36}" text-anchor="middle" font-size="12.5" fill="${MUTED}">${escXml(res.path.label || '')}</text>`;
  // point groups: ends above the edges, the path group in the middle
  s += `<text x="${g.l}" y="16" text-anchor="middle" font-size="14" font-weight="700" fill="${INK}">${groupTspans(res.start_group, 14)}</text>`;
  s += `<text x="${g.l + g.pw}" y="16" text-anchor="middle" font-size="14" font-weight="700" fill="${INK}">${groupTspans(res.end_group, 14)}</text>`;
  s += `<text x="${g.l + g.pw / 2}" y="16" text-anchor="middle" font-size="12.5" fill="${MUTED}">${L('経路の点群', 'Path group')} ${groupTspans(res.path_group, 12.5)}${L('（線の色）', ' (line colors)')}</text>`;
  // cursor (slider position)
  if (fin(m.cursor) && m.cursor >= 0 && m.cursor < n) {
    const x = X(xs[m.cursor]).toFixed(1);
    s += `<line class="od-cursor" x1="${x}" x2="${x}" y1="${g.t - 4}" y2="${yBottom}" stroke="${SELECT}" stroke-width="1.4" stroke-dasharray="5 4"/>`;
  }
  // points where the SCF solution breaks the symmetry (res.broken): ▲ above the plot
  for (const k of broken) {
    const x = X(xs[k]);
    s += `<path class="od-broken" d="M${(x - 5).toFixed(1)} ${g.t - 3} L${(x + 5).toFixed(1)} ${g.t - 3} L${x.toFixed(1)} ${g.t - 12} Z" fill="#E65100"><title>${L('対称性の破れ（同じラベルの軌道のエネルギーがそろっていない点）', 'Broken symmetry (orbitals with the same label have different energies at this point)')}</title></path>`;
  }
  // lines: one path per run of equal style (occupied solid, empty dashed, HOMO thicker)
  s += `<g clip-path="url(#${m.clipId || 'od-clip'})">`;
  const targets = [];
  for (const l of lines) {
    const c = colors[l.irrep_path || ''] || MUTED;
    const style = (k) => `${l.occ[k] > 1e-6 && l.occ[k + 1] > 1e-6 ? 'o' : 'v'}${homo[k] === l.id && homo[k + 1] === l.id ? 'h' : ''}`;
    let k = 0;
    while (k < n - 1) {
      const st = style(k);
      let j = k;
      while (j + 1 < n - 1 && style(j + 1) === st) j++;
      const px = xs.slice(k, j + 2);
      const py = l.energies_ev.slice(k, j + 2);
      const dash = st[0] === 'v' ? ' stroke-dasharray="6 4"' : '';
      const w = st.includes('h') ? 3.2 : 1.7;
      s += `<path d="${linePath(px, py, X, Y)}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linejoin="round"${dash} data-line="${escXml(l.id)}"/>`;
      k = j + 1;
    }
    for (let i = 0; i < n; i++) targets.push({ line: l.id, point: i, px: X(xs[i]), py: Y(l.energies_ev[i]) });
  }
  s += '</g>';
  // selection
  if (m.selection) {
    const l = lines.find((q) => q.id === m.selection.line);
    const i = m.selection.point;
    if (l && i >= 0 && i < n) {
      const x = X(xs[i]).toFixed(1);
      const y = Y(l.energies_ev[i]).toFixed(1);
      s += `<circle cx="${x}" cy="${y}" r="4.5" fill="${colors[l.irrep_path || ''] || MUTED}"/>`;
      s += `<circle cx="${x}" cy="${y}" r="8" fill="none" stroke="${SELECT}" stroke-width="2"/>`;
    }
  }
  // edge labels
  for (const [items, side] of [[names[0], 'L'], [names[1], 'R']]) {
    for (const it of items) it.y = Y(it.e);
    declutter(items, LABEL_GAP, g.t + 4, yBottom - 2);
    const xe = side === 'L' ? g.l : g.l + g.pw;
    for (const it of items) {
      const c = colors[it.irrep] || MUTED;
      const xl = side === 'L' ? xe - 14 : xe + 14;
      if (Math.abs(it.ly - it.y) > 1.5) s += `<line x1="${xe}" x2="${xl}" y1="${it.y.toFixed(1)}" y2="${it.ly.toFixed(1)}" stroke="${c}" stroke-width="0.8"/>`;
      const anchor = side === 'L' ? 'end' : 'start';
      const xtxt = side === 'L' ? xl - 1 : xl + 1;
      const body = it.label ? labelTspans(it.label, 12) : '–';
      s += `<text x="${xtxt.toFixed(1)}" y="${(it.ly + 4).toFixed(1)}" text-anchor="${anchor}" font-size="12" fill="${c}"${it.homo ? ' font-weight="700"' : ''}>${body}</text>`;
    }
  }
  // legend (wrapped onto as many rows as needed)
  leg.forEach((it, i) => {
    const lx = legL.pos[i].x;
    const ly = H - 10 - 18 * (legL.rows - 1 - legL.pos[i].row);
    const sw = (stroke, w, dash) => `<line x1="${lx}" x2="${lx + 22}" y1="${ly - 4}" y2="${ly - 4}" stroke="${stroke}" stroke-width="${w}"${dash ? ' stroke-dasharray="6 4"' : ''}/>`;
    const tx = (t, dx) => `<text x="${(lx + dx).toFixed(1)}" y="${ly}" font-size="12" fill="${INK}">${t}</text>`;
    if (it.kind === 'irrep') s += `<line x1="${lx}" x2="${lx + 20}" y1="${ly - 4}" y2="${ly - 4}" stroke="${colors[it.ir] || MUTED}" stroke-width="3"/>` + tx(it.ir ? labelTspans(it.ir, 12) : NO_LABEL, 24);
    else if (it.kind === 'occ') s += sw(INK, 1.7) + tx(OCCUPIED, 26);
    else if (it.kind === 'virt') s += sw(INK, 1.7, true) + tx(VIRTUAL, 26);
    else if (it.kind === 'homo') s += sw(INK, 3.2) + tx('HOMO', 26);
    else s += `<path d="M${lx + 1} ${ly} L${lx + 11} ${ly} L${lx + 6} ${ly - 9} Z" fill="#E65100"/>` + tx(BROKEN, 16);
  });
  const defs = `<defs><clipPath id="${m.clipId || 'od-clip'}"><rect x="${g.l - 2}" y="${g.t - 6}" width="${g.pw + 4}" height="${g.ph + 12}"/></clipPath></defs>`;
  return { svg: defs + s, X, Y, g: Object.assign(g, { W, H }), targets, lines, colors, legend: { items: leg, ...legL } };
}

/** Nearest line point to pixel (px, py) within maxDist (pixels), or null. */
export function nearestTarget(targets, px, py, maxDist) {
  let best = null;
  for (const t of targets || []) {
    const d = Math.hypot(t.px - px, t.py - py);
    if (d <= maxDist && (!best || d < best.d)) best = { line: t.line, point: t.point, d };
  }
  return best;
}
