// Checks of web/js/viblayout.js (geometry of the vibrational-level figure) and format.js sumHtml.
// Usage: node viblayout_check.mjs <web/js folder>
import { pathToFileURL } from 'node:url';
import { join } from 'node:path';

const load = (f) => import(pathToFileURL(join(process.argv[2], f)).href);
const { vibLayout, modeName, freqText, minFigureHeight, NOTE_LINE, STEPS, ROW_GAP } = await load('viblayout.js');
const { labelParts, sumHtml } = await load('format.js');
let checks = 0;
const failures = [];
function ok(cond, what) { checks++; if (!cond) failures.push(what); }

// Text-width model: 0.62 em per character (0.65 em bold), comma, space and prime 0.3 em.
// It is wider than San Francisco and Segoe UI for these labels.
const measure = (text, px, bold) => Array.from(String(text))
  .reduce((a, c) => a + (/[ ,.′″']/.test(c) ? 0.3 : bold ? 0.65 : 0.62) * px, 0);

// [irrep, wavenumber, degeneracy, IR, Raman], RHF/STO-3G
const BENZENE = [['e2u', 489.11, 2, 0, 0], ['e2g', 702.89, 2, 0, 1], ['b1g', 843.04, 1, 0, 0], ['a2u', 858.59, 1, 1, 0],
  ['e1g', 1070.01, 2, 0, 1], ['b1u', 1128.71, 1, 0, 0], ['b2u', 1154.38, 1, 0, 0], ['a1g', 1162.66, 1, 0, 1],
  ['e2u', 1214.6, 2, 0, 0], ['e1u', 1229.66, 2, 1, 0], ['b1g', 1237.9, 1, 0, 0], ['e2g', 1381.64, 2, 0, 1],
  ['b1u', 1398.07, 1, 0, 0], ['a2g', 1609.19, 1, 0, 0], ['e1u', 1775.38, 2, 1, 0], ['e2g', 1923.89, 2, 0, 1],
  ['b2u', 3637.95, 1, 0, 0], ['e2g', 3656.24, 2, 0, 1], ['e1u', 3669.88, 2, 1, 0], ['a1g', 3680.56, 1, 0, 1]];
const CH4 = [['t2', 1674.1, 3, 1, 1], ['e', 1903.6, 2, 0, 1], ['a1', 3521.5, 1, 0, 1], ['t2', 3782.4, 3, 1, 1]];
// 48 modes without degeneracy, many close levels, one imaginary
ok(BENZENE.reduce((a, r) => a + r[2], 0) === 30, 'benzene: 30 modes');
const LOW = Array.from({ length: 48 }, (_, k) => [k % 3 ? "a'" : 'a"', k ? 60 + 28 * k + (k > 38 ? 1900 : 0) : -123.4, 1, 1, 1]);
const TRIPLE100 = Array.from({ length: 34 }, (_, k) => ['t1u', 300 + 110 * k, 3, 1, 0]);

function levels(rows) {
  let i = 0;
  return rows.map(([irrep, f, deg, ir, ra]) => {
    const modes = Array.from({ length: deg }, () => i++);
    return { label: modes.map((m) => `ν${m + 1}`).join(', '), irrep, freq_cm: f, imaginary: f < 0, degeneracy: deg, modes, ir_active: !!ir, raman_active: !!ra };
  });
}

/** Boxes of the texts and badges of one row, as vibdiagram.js draws them: [kind, x0, x1]. */
function rowBoxes(it, c) {
  const irW = labelParts(it.lv.irrep).reduce((a, p) => a + measure(p.t, p.sub ? Math.round(c.font * 0.72) : c.font, true), 0);
  const fW = measure(freqText(it.lv, c.dec), Math.min(c.font, 12.5), false);
  return [['bar', c.barsX, c.barsX + c.barsW], ['name', c.nameX, c.nameX + measure(modeName(it.lv, c.short), c.font, true)],
    ['irrep', c.irrepX, c.irrepX + irW], ['freq', c.freqR - fW, c.freqR],
    ['IR', c.irX, c.irX + c.irW], ['Raman', c.ramanX, c.ramanX + c.ramanW]];
}

const used = {};
const figW = (panel) => panel - 1 - 32 - 2; // panel border, padding of .tab-page, border of .diagram-box
for (const [name, rows] of [['benzene', BENZENE], ['CH4', CH4], ['low48', LOW], ['triple102', TRIPLE100]]) {
  const lv = levels(rows);
  for (const panel of [390, 420, 470]) {
    for (const H of [220, 420, 640]) {
      for (const sel of [null, 0, lv[lv.length - 1].modes[0]]) {
        const W = figW(panel);
        const what = `${name} ${panel} px, H ${H}, sel ${sel}`;
        const g = vibLayout({ levels: lv, W, H, sel, measure });
        used[`${name} ${panel}`] = g.col.id;
        const all = g.rows.concat(g.imagRows);
        for (const it of all) {
          const b = rowBoxes(it, g.col);
          ok(b.every((x, k) => !k || x[1] >= b[k - 1][2]), `${what}: ${it.lv.label} overlap ${JSON.stringify(b)}`);
          ok(b[b.length - 1][2] <= W, `${what}: ${it.lv.label} crosses the right edge`);
          ok(b.find((x) => x[0] === 'irrep')[2] > g.col.irrepX && g.col.irW > 0 && g.col.ramanW > 0, `${what}: irrep, IR and Raman stay`);
        }
        const ys = g.rows.map((r) => r.ly).sort((a, b) => a - b);
        ok(ys.every((y, k) => !k || y - ys[k - 1] >= ROW_GAP - 1e-6), `${what}: rows closer than ${ROW_GAP} px`);
        ok(ys[0] >= g.top && ys[ys.length - 1] <= g.top + g.ph, `${what}: rows inside the axis`);
        ok(g.hidden === lv.length - all.length, `${what}: hidden ${g.hidden}`);
        const axisEnd = g.bandH ? g.bandY + g.bandH : g.top + g.ph;
        ok(!g.hidden || (g.noteY - 11 >= axisEnd && g.noteY + NOTE_LINE + 3 <= H), `${what}: note between the axis and the lower edge`);
        ok(sel === null || all.some((r) => r.sel), `${what}: the selected level keeps its label`);
        ok(g.bars.length + g.imagRows.length === lv.length, `${what}: every level has bars`);
      }
    }
  }
}
// a click must not move the columns; a wide figure gives up nothing
const L = levels(BENZENE);
ok(JSON.stringify(vibLayout({ levels: L, W: 355, H: 500, sel: 3, measure }).col) === JSON.stringify(vibLayout({ levels: L, W: 355, H: 500, sel: null, measure }).col), 'columns move with the selection');
ok(vibLayout({ levels: L, W: 600, H: 500, sel: null, measure }).col.id === 'full', 'wide figure uses the full form');
ok(STEPS.map((s) => s.id).join() === 'full,gaps,names,integer,raman,font', 'order of the steps');
// too few rows (benzene, panel 420 px): active levels are named first, the selected one always, the note counts the rest
const active = (lv) => lv.ir_active || lv.raman_active;
for (const n of [13, 15]) {
  const H = 16 + 14 + 2 * NOTE_LINE + 4 + n * ROW_GAP;
  for (const sel of [null].concat(Array.from({ length: 30 }, (_, i) => i))) {
    const g = vibLayout({ levels: L, W: figW(420), H, sel, measure });
    const named = new Set(g.rows.map((r) => r.lv));
    const what = `benzene, ${n} rows, sel ${sel}`;
    ok(named.size === n && g.hidden === 20 - n, `${what}: ${named.size} rows, hidden ${g.hidden}`);
    ok(L.filter(active).every((lv) => named.has(lv)), `${what}: every active level is named`);
    ok(sel === null || L.some((lv) => lv.modes.includes(sel) && named.has(lv)), `${what}: selected level`);
    ok(g.rows.every((r, k) => !k || r.lv.freq_cm < g.rows[k - 1].lv.freq_cm), `${what}: frequency order`);
  }
}
// fewer rows than active levels: no inactive one except the selected one
const few = vibLayout({ levels: L, W: figW(420), H: 16 + 14 + 2 * NOTE_LINE + 4 + 8 * ROW_GAP, sel: 5, measure });
ok(few.rows.length === 8 && few.rows.every((r) => active(r.lv) || r.sel) && few.rows.filter((r) => r.sel).length === 1, 'eight rows');
// the smallest height: every label for up to 12 levels, 12 labels and the note for more
const minRows = (lv) => { const g = vibLayout({ levels: lv, W: 385, H: minFigureHeight(lv), sel: null, measure }); return [minFigureHeight(lv), g.rows.length, g.hidden].join(); };
ok(minRows(L) === '330,12,8', `min height benzene ${minRows(L)}`);
ok(minRows(levels(CH4)) === '220,4,0', `min height CH4 ${minRows(levels(CH4))}`);
ok(minRows(levels(LOW)) === '396,12,35', `min height low48 ${minRows(levels(LOW))}`);
ok(vibLayout({ levels: [], W: 355, H: 300, sel: null, measure }).rows.length === 0, 'no levels');
// labels
const m = (modes) => ({ modes, label: modes.map((i) => `ν${i + 1}`).join(', ') });
ok(modeName(m([22, 23]), false) === 'ν23, ν24' && modeName(m([22, 23]), true) === 'ν23,24', 'pair');
ok(modeName(m([0, 1, 2]), false) === 'ν1–ν3' && modeName(m([0, 1, 2]), true) === 'ν1–3', 'triple');
ok(modeName(m([4]), true) === 'ν5' && modeName(m([4, 5, 7]), true) === 'ν5,6,8', 'single, not consecutive');
// Γvib: terms keep together, 「+」 stays at the end of a line, the text is unchanged
const G = sumHtml('2A<sub>1</sub> + B<sub>2</sub>');
ok(G === '<span class="nw">2A<sub>1</sub> +</span> <span class="nw">B<sub>2</sub></span>', G);
ok(G.replace(/<[^>]+>/g, '') === '2A1 + B2', 'text of the sum');

console.log(JSON.stringify({ checks, failures, used }));
