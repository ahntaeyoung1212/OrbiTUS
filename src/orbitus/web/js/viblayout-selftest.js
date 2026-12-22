// Layout check of the tab 「振動準位」, called by the step `layout` of core-selftest.js (no step of its own,
// no job): benzene (RHF/STO-3G, D6h: 30 modes, 20 levels, long Γvib) as a fixed result.
import { state, set } from './store.js';
import { t } from './strings.js';
import { currentVibView, showVibView } from './panel-vib.js';

// [irrep, wavenumber, degeneracy, IR, Raman]
const BENZENE_LEVELS = [['e2u', 489.11, 2, 0, 0], ['e2g', 702.89, 2, 0, 1], ['b1g', 843.04, 1, 0, 0], ['a2u', 858.59, 1, 1, 0],
  ['e1g', 1070.01, 2, 0, 1], ['b1u', 1128.71, 1, 0, 0], ['b2u', 1154.38, 1, 0, 0], ['a1g', 1162.66, 1, 0, 1],
  ['e2u', 1214.6, 2, 0, 0], ['e1u', 1229.66, 2, 1, 0], ['b1g', 1237.9, 1, 0, 0], ['e2g', 1381.64, 2, 0, 1],
  ['b1u', 1398.07, 1, 0, 0], ['a2g', 1609.19, 1, 0, 0], ['e1u', 1775.38, 2, 1, 0], ['e2g', 1923.89, 2, 0, 1],
  ['b2u', 3637.95, 1, 0, 0], ['e2g', 3656.24, 2, 0, 1], ['e1u', 3669.88, 2, 1, 0], ['a1g', 3680.56, 1, 0, 1]];
const GAMMA = [[2, 'A', '1g'], [1, 'A', '2g'], [2, 'B', '1g'], [1, 'E', '1g'], [4, 'E', '2g'],
  [1, 'A', '2u'], [2, 'B', '1u'], [2, 'B', '2u'], [3, 'E', '1u'], [2, 'E', '2u']];

function benzeneVibration() {
  const levels = [];
  const modes = [];
  for (const [irrep, freq, deg, ir, ra] of BENZENE_LEVELS) {
    const common = { irrep, freq_cm: freq, imaginary: false, ir_active: !!ir, raman_active: !!ra };
    const idx = [];
    for (let k = 0; k < deg; k++) {
      const index = modes.length;
      idx.push(index);
      modes.push(Object.assign({ index, label: `ν${index + 1}`, energy_ev: freq / 8065.544, reduced_mass_amu: 1, force_const_mdyne_A: 1 }, common));
    }
    levels.push(Object.assign({ label: idx.map((i) => `ν${i + 1}`).join(', '), degeneracy: deg, modes: idx }, common));
  }
  const n = (x) => (x > 1 ? x : '');
  return {
    n_modes: 30, linear: false, levels, modes, zpe_ev: 3.1577, zpe_kjmol: 304.7, has_imaginary: false, method_label: 'RHF', settings: {},
    gamma_vib: GAMMA.map(([k, a, b]) => `${n(k)}${a}${b}`).join(' + '),
    gamma_vib_html: GAMMA.map(([k, a, b]) => `${n(k)}${a}<sub>${b}</sub>`).join(' + '),
  };
}

function defects({ $, $$ }) {
  const out = [];
  const right = $('#right').getBoundingClientRect().right;
  for (const k of $$('#page-vib .summary .k')) {
    const range = document.createRange();
    range.selectNodeContents(k);
    const h = range.getBoundingClientRect().height;
    if (!(h > 0 && h < 30)) out.push(`summary label "${k.textContent}" is ${Math.round(h)} px high`);
  }
  for (const e of $$('#page-vib *')) {
    if (!e.getClientRects().length || e.closest('details.tbl')) continue; // the table has its own scroll box
    const over = e.getBoundingClientRect().right - right;
    if (over > 0.5) out.push(`<${e.tagName}> "${e.textContent.slice(0, 20)}" is cut by ${Math.round(over)} px`);
  }
  // levels without a label: counted in the note; no inactive level is named while an active one is not
  const named = $$('#page-vib .vib-svg .vlab').map((e) => Number(e.getAttribute('data-mode')));
  const levels = state.results.vibration.levels;
  const isNamed = (lv) => named.includes(lv.modes[0]);
  const isActive = (lv) => lv.ir_active || lv.raman_active;
  const hidden = levels.length - named.length;
  const note = $$('#page-vib .vib-svg .vib-note').map((e) => e.textContent).join('');
  if (!named.length) out.push('no level labels');
  if (note !== (hidden ? t('vibHidden', { n: hidden }) : '')) out.push(`${hidden} levels without a label, note "${note}"`);
  if (levels.some((lv) => isActive(lv) && !isNamed(lv)) &&
      levels.some((lv) => !isActive(lv) && isNamed(lv) && !lv.modes.includes(state.mode))) out.push('an inactive level is named, an active one is not');
  const box = $('#page-vib .vib-svg').getBoundingClientRect();
  const texts = $$('#page-vib .vib-svg text').map((e) => ({ s: e.textContent, r: e.getBoundingClientRect() }));
  texts.forEach((a, i) => {
    if (a.r.right > box.right + 0.5) out.push(`label "${a.s}" crosses the right edge`);
    for (const b of texts.slice(i + 1)) {
      const dx = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
      const dy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
      if (dx > 0.5 && dy > 3) out.push(`labels "${a.s}" and "${b.s}" overlap`); // 3 px: empty part of a line box
    }
  });
  return out;
}

/** A window 650 px high with a selected mode and the table opened: everything can be scrolled into view. */
function lowWindow(T) {
  const { $, flushNow } = T;
  const app = $('#app');
  const page = $('#page-vib');
  const table = $('#page-vib details.tbl');
  const saved = { height: app.style.height, open: table.open, top: page.scrollTop };
  const out = [];
  try {
    app.style.height = '650px';
    table.open = true;
    set('results', Object.assign({}, state.results)); // draws the figure at the new height
    flushNow();
    out.push(...defects(T));
    const h = Math.round(app.getBoundingClientRect().height);
    if (h !== 650) out.push(`the app is ${h} px high`);
    // code can scroll an "overflow: hidden" page as well, a user cannot
    if (!/auto|scroll/.test(getComputedStyle(page).overflowY)) out.push('the page cannot be scrolled');
    page.scrollTop = 100000;
    const over = table.getBoundingClientRect().bottom - page.getBoundingClientRect().bottom;
    if (over > 1) out.push(`the table ends ${Math.round(over)} px below the scrolled page`);
    if ($('#page-vib .vib-svg').getBoundingClientRect().height < 320) out.push('the figure is squeezed');
  } finally {
    app.style.height = saved.height;
    table.open = saved.open;
    page.scrollTop = saved.top;
  }
  return out;
}

/** The three panel widths of css/app.css, without and with a selected mode; then the former state is
 * restored. Synchronous: flushNow draws the panel, which is measured before anything else can run. */
export function checkVibLayout(T) {
  const { $, $$, flushNow, check } = T;
  const main = $('#main');
  const saved = { results: state.results, mode: state.mode, tab: state.tab, view: currentVibView(), cols: main.style.gridTemplateColumns };
  const bad = [];
  const rows = [];
  try {
    for (const width of [390, 420, 470]) {
      main.style.gridTemplateColumns = `268px minmax(0, 1fr) ${width}px`;
      set('tab', 'vib');
      showVibView('levels');
      flushNow(); // the tab must be visible before the figure is drawn into it
      for (const mode of [null, 22]) {
        set('results', Object.assign({}, saved.results, { vibration: benzeneVibration() }));
        set('mode', mode);
        flushNow();
        bad.push(...defects(T).map((x) => `${width} px${mode === null ? '' : ', mode selected'}: ${x}`));
        rows.push($$('#page-vib .vib-svg .vlab').length);
      }
      if (width === 390) bad.push(...lowWindow(T).map((x) => `390 px, window 650 px high: ${x}`));
    }
  } finally {
    main.style.gridTemplateColumns = saved.cols;
    showVibView(saved.view);
    set('results', saved.results);
    set('mode', saved.mode);
    set('tab', saved.tab);
    flushNow();
  }
  check(!bad.length, `vibration tab: ${bad.length} defects: ${bad.slice(0, 6).join('; ')}`);
  return `vibration tab with benzene at 390 / 420 / 470 px: labels whole, nothing cut, no overlap (rows ${rows.join(', ')}), all within reach at 650 px height`;
}
