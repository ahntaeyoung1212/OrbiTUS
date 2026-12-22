// Geometry of the vibrational-level figure (pure, no DOM; tests/viblayout_check.mjs runs it under node).
// The panel is 390, 420 or 470 px wide (css/app.css #main), the figure about 34 px less. The columns
// right of the bars are  name | irrep | wavenumber | IR | Raman;  their widths come from measured text.
import { fmt, labelParts } from './format.js';
import { spreadLabels, thinLabels } from './leveldiagram.js';

export const ROW_GAP = 22; // vertical distance of two labels (px)
export const IMAG_ROW = 22;
export const NOTE_LINE = 16; // the note on levels without a label: two lines below the axis
const NOTE_H = 2 * NOTE_LINE + 4;
const MIN_ROWS = 12; // rows that the figure always offers: the 11 IR- or Raman-active levels of benzene + the selected one
const TOP = 16;
const RIGHT = 6; // free space at the right edge

// What is given up when the figure is too narrow, in this order (each step keeps the earlier ones).
// The irrep and both activity marks (IR, Raman) are never dropped: they are the point of the figure.
export const STEPS = [
  { id: 'full', axisW: 74, barsMax: 92, gap: 8, minIrrep: 54, minFreq: 146, font: 15, short: false, dec: 1, raman: 'Raman' },
  { id: 'gaps', axisW: 64, barsMax: 54, gap: 6, minIrrep: 0, minFreq: 0 },
  { id: 'names', short: true }, //   ν23, ν24 -> ν23,24
  { id: 'integer', dec: 0 }, //      1923.9 -> 1924 (one decimal stays in the table and the harmonic box)
  { id: 'raman', raman: 'Ra' },
  { id: 'font', font: 12.5, gap: 4 },
];

/** 'ν23, ν24'; more than two consecutive modes 'ν7–ν9'. short: 'ν23,24', 'ν7–9'. */
export function modeName(lv, short) {
  const m = lv.modes || [];
  const range = m.length > 2 && m[m.length - 1] - m[0] === m.length - 1;
  if (!short) return range ? `ν${m[0] + 1}–ν${m[m.length - 1] + 1}` : lv.label;
  if (m.length < 2) return lv.label;
  return range ? `ν${m[0] + 1}–${m[m.length - 1] + 1}` : `ν${m.map((i) => i + 1).join(',')}`;
}

export function freqText(lv, dec) {
  return lv.imaginary ? `${fmt(Math.abs(lv.freq_cm), dec)}i` : fmt(lv.freq_cm, dec);
}

const known = (v) => v !== null && v !== undefined;
const imagBand = (n) => (n ? 30 + IMAG_ROW * n : 0);
const below = (n) => 14 + (n ? imagBand(n) + 14 : 0); // height under the axis (without the note)

/** Smallest height (px) of the figure: all labels if there are at most MIN_ROWS levels, else MIN_ROWS labels and the note. */
export function minFigureHeight(levels) {
  const nImag = levels.filter((l) => l.imaginary).length;
  const n = levels.length - nImag;
  const rows = Math.min(n, MIN_ROWS) * ROW_GAP + (n > MIN_ROWS ? NOTE_H : 0);
  return Math.max(220, TOP + rows + below(nImag));
}

/** The levels that get a label when there is room for cap of them: the selected level, then the IR- or
 * Raman-active ones, then the inactive ones; a class that does not fit is thinned out evenly. */
export function chooseLabels(items, cap) {
  const cls = (it) => (it.sel ? 0 : it.lv.ir_active || it.lv.raman_active ? 1 : 2);
  let out = [];
  for (const c of [0, 1, 2]) {
    const room = cap - out.length;
    if (room > 0) out = out.concat(thinLabels(items.filter((it) => cls(it) === c), room));
  }
  return out.sort((a, b) => a.y - b.y || b.lv.freq_cm - a.lv.freq_cm);
}

/** Columns for all levels at width W. measure(text, px, bold) -> width (px). */
export function vibColumns(levels, W, measure) {
  let c = {};
  for (const step of STEPS) {
    c = Object.assign({}, c, step);
    const f = c.font;
    const max = (fn) => levels.reduce((a, lv) => Math.max(a, fn(lv)), 0);
    // bold = the selected level; measured for all of them, so that a click does not move the columns
    const nameW = max((lv) => measure(modeName(lv, c.short), f, true));
    const irrepW = max((lv) => labelParts(lv.irrep || '')
      .reduce((a, p) => a + measure(p.t, p.sub || p.sup ? Math.round(f * 0.72) : f, true), 0));
    // tabular figures: every digit is as wide as 0
    const freqW = max((lv) => measure(freqText(lv, c.dec).replace(/\d/g, '0'), Math.min(f, 12.5), false));
    const badgeW = (text) => Math.max(text.length * 6.4 + 12, measure(text, 11, true) + 8);
    c.irW = levels.some((lv) => known(lv.ir_active)) ? badgeW('IR') : 0;
    c.ramanW = levels.some((lv) => known(lv.raman_active)) ? badgeW(c.raman) : 0;
    c.barsX = c.axisW + 18;
    c.barsW = Math.min(c.barsMax, W * 0.22);
    c.nameX = c.barsX + c.barsW + 12;
    c.irrepX = c.nameX + Math.max(c.minIrrep, nameW + c.gap);
    c.freqR = Math.max(c.nameX + c.minFreq, c.irrepX + (irrepW ? irrepW + c.gap : 0) + freqW); // right edge
    c.irX = c.freqR + 6;
    c.ramanX = c.irX + (c.irW ? c.irW + 4 : 0);
    c.right = c.ramanW ? c.ramanX + c.ramanW : c.irW ? c.irX + c.irW : c.freqR;
    if (c.right <= W - RIGHT) break;
  }
  return c;
}

/**
 * The whole figure: {col, top, ph, fmax, bandH, rows, imagRows, hidden, noteY}. A row is {lv, y (level),
 * ly (label), sel}. More levels than rows: chooseLabels; hidden = number of levels without a label
 * (their bars stay), and noteY = baseline of the first line of the note that says so.
 */
export function vibLayout({ levels, W, H, sel, measure }) {
  const real = levels.filter((l) => !l.imaginary);
  const imag = levels.filter((l) => l.imaginary);
  const bandH = imagBand(imag.length);
  let ph = H - TOP - below(imag.length);
  const crowded = real.length > Math.max(1, Math.floor(ph / ROW_GAP));
  if (crowded) ph -= NOTE_H;
  const fmax = Math.max(100, ...real.map((l) => l.freq_cm)) * 1.08;
  const lo = TOP + 6;
  const hi = TOP + ph - 4;
  const isSel = (lv) => sel !== null && sel !== undefined && lv.modes.indexOf(sel) >= 0;
  const items = real.map((lv) => {
    const at = TOP + (1 - lv.freq_cm / fmax) * ph;
    // y inside [lo, hi] from the start: spreadLabels clamps last, which could push a label onto its neighbour
    return { lv, at, y: Math.min(hi, Math.max(lo, at)), sel: isSel(lv) };
  });
  const shown = chooseLabels(items, Math.max(1, Math.floor(ph / ROW_GAP)));
  spreadLabels(shown, ROW_GAP, lo, hi);
  const y0 = TOP + ph + 16;
  return {
    col: vibColumns(levels, W, measure), top: TOP, ph, fmax, bandH, bandY: y0,
    hidden: real.length - shown.length, noteY: H - 8 - NOTE_LINE,
    bars: items.map((it) => ({ lv: it.lv, y: it.at })),
    rows: shown.map((it) => ({ lv: it.lv, y: it.at, ly: it.ly, sel: it.sel })),
    imagRows: imag.map((lv, k) => ({ lv, y: y0 + 34 + k * IMAG_ROW, ly: y0 + 34 + k * IMAG_ROW, sel: isSel(lv) })),
  };
}
