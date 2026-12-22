// Views 「IR」「ラマン」「熱化学」 of the tab 「振動準位」 (stage SA; registered by features/vibspec.js).
import { S, L } from './strings.js';
import { h, esc, fmt, debounce, sumHtml } from './format.js';
import { state, on, staleReason, jobRunning } from './store.js';
import { selectMode, runJob, exportFile, fmtDuration } from './actions.js';
import { Chart } from './chart.js';
import { saveSvgFigure } from './figure.js';
import { lorentzian, levelSticks, specGrid, quadText, forbiddenCheck, ABS_ZERO, parseThermoInputs, pgHtml } from './vibspec-math.js';
import { showError } from './ui.js';
import { api } from './api.js';
import { methodLine } from './registry.js';

export const IR_COLOR = '#1F6FD1';
export const RAMAN_COLOR = '#C25E00';
const CURVE_COLOR = '#15202B';
const COMMA = L('，', ', ');
const T_COLORS = { h: '#D1342F', ts: '#1F6FD1', g: '#15202B' };

// shared controls of the two spectra (kept while the page lives)
export const specView = { fwhm: 20, scale: 1.0 };

export { lorentzian, levelSticks, specGrid, quadText, forbiddenCheck, parseThermoInputs, pgHtml };

function irrepUpperHtml(r) {
  return r.irrep_html || esc(r.irrep);
}

// ---------------------------------------------------------------- GET helper

async function apiGet(path) {
  const [p, q] = path.split('?');
  const params = {};
  for (const kv of (q || '').split('&').filter(Boolean)) {
    const [k, v] = kv.split('=');
    params[decodeURIComponent(k)] = decodeURIComponent(v || '');
  }
  return api.get(p, params);
}

// ---------------------------------------------------------------- selection-rule box

/**
 * checks: null when no table of computed values is shown (then nothing is said about them), else
 * {ir?, raman?} from forbiddenCheck.
 */
export function selectionHtml(vib, withRaman, checks) {
  const sel = vib && vib.selection;
  if (!sel) return '';
  let s = `<div class="vs-sel-head"><span>${esc(S.vsPointGroup)} <b>${sel.point_group_html || esc(sel.point_group || '?')}</b></span>`;
  if (sel.gamma_vib_html) s += `<span>Γ<sub>vib</sub> = ${sumHtml(sel.gamma_vib_html)}</span>`;
  s += '</div>';
  if (!sel.irreps || !sel.irreps.length) return s + `<p class="vs-note">${esc(sel.note || S.vsNoTable)}</p>`;
  s += `<table class="data vs-sel-table"><thead><tr><th class="l">${esc(S.vsColIrrep)}</th><th class="l">${esc(S.vsColIrAct)}</th><th class="l">${esc(S.vsColRamanAct)}</th></tr></thead><tbody>`;
  for (const r of sel.irreps) {
    const ir = r.ir_active ? `<span class="mark-on">${esc(S.active)}</span> <span class="vs-fn">${L(`（${r.components.join('，')}）`, `(${r.components.join(', ')})`)}</span>` : `<span class="mark-off">${esc(S.inactive)}</span>`;
    const ra = r.raman_active ? `<span class="mark-on">${esc(S.active)}</span> <span class="vs-fn">${L(`（${r.quadratic.map(quadText).join('，')}）`, `(${r.quadratic.map(quadText).join(', ')})`)}</span>` : `<span class="mark-off">${esc(S.inactive)}</span>`;
    s += `<tr><td class="l">${r.count > 1 ? `${r.count} × ` : ''}${irrepUpperHtml(r)}</td><td class="l">${ir}</td><td class="l">${ra}</td></tr>`;
  }
  s += '</tbody></table>';
  s += `<p class="vs-note">${esc(S.vsRuleIr)}${withRaman ? L('', ' ') + esc(S.vsRuleRaman) : ''}</p>`;
  if (sel.centrosymmetric) s += `<p class="vs-note"><b>${esc(S.vsExclusionTitle)}</b> ${esc(sel.mutual_exclusion ? S.vsExclusion : S.vsCentro)}</p>`;
  s += forbiddenHtml(checks, sel);
  return s;
}

function pct(a, b) {
  if (!(b > 0)) return '';
  const p = (100 * a) / b;
  return p >= 10 ? fmt(p, 0) : p >= 1 ? fmt(p, 1) : fmt(p, 2);
}

/** The sentence about forbidden levels follows the numbers (exactly zero, or not because the structure
 *  is only close to the point group). */
export function forbiddenHtml(checks, sel) {
  if (!checks) return '';
  const list = [['ir', 'IR', 'km/mol'], ['raman', S.vsRamanTab, 'Å⁴/amu']].filter(([k]) => checks[k]);
  if (!list.length) return '';
  const nForb = list.reduce((a, [k]) => a + checks[k].nForbidden, 0);
  const unassigned = list.some(([k]) => checks[k].unassigned.length);
  const nonzero = list.filter(([k]) => checks[k].nonzero.length);
  const pg = (sel && (sel.point_group_html || esc(sel.point_group || ''))) || '?';
  let s = '';
  if (nonzero.length) {
    const parts = nonzero.map(([k, name, unit]) => {
      const c = checks[k];
      return L(`${esc(name)} ${esc(fmtVal(c.maxForbidden))} ${esc(unit)}，${esc(S.vsOfLargest)} ${esc(pct(c.maxForbidden, c.maxAll))} %`,
        `${esc(name)} ${esc(fmtVal(c.maxForbidden))} ${esc(unit)}, ${esc(pct(c.maxForbidden, c.maxAll))} % ${esc(S.vsOfLargest)}`);
    }).join(L('；', '; '));
    s += `<p class="vs-note vs-approx-note">${S.vsForbiddenNonzero.replace('{max}', parts).replace(/\{pg\}/g, pg)}</p>`;
  } else if (nForb > 0 && !unassigned) {
    s += `<p class="vs-note">${esc(S.vsForbiddenZero)}</p>`;
  }
  if (unassigned) s += `<p class="vs-note vs-approx-note">${S.vsUnassigned.replace(/\{pg\}/g, pg)}</p>`;
  return s;
}

// ---------------------------------------------------------------- spectrum view (IR and Raman)

function sliderRow(onChange) {
  const fw = h('input', { type: 'range', min: '4', max: '60', step: '1', value: String(specView.fwhm), class: 'vs-range', 'aria-label': S.vsFwhm });
  const fwVal = h('span', { class: 'vs-val num' });
  const sc = h('input', { type: 'number', min: '0.5', max: '1.5', step: '0.001', value: specView.scale.toFixed(3), class: 'vs-num', 'aria-label': S.vsScale });
  const sync = () => {
    fw.value = String(specView.fwhm);
    fwVal.textContent = `${specView.fwhm} cm⁻¹`;
    if (document.activeElement !== sc) sc.value = specView.scale.toFixed(3);
  };
  fw.addEventListener('input', () => { specView.fwhm = Number(fw.value); sync(); onChange(); });
  sc.addEventListener('change', () => {
    const v = Number(sc.value);
    specView.scale = isFinite(v) && v >= 0.5 && v <= 1.5 ? v : 1.0;
    sync();
    onChange();
  });
  sync();
  const row = h('div', { class: 'ctl-row vs-ctl' },
    h('label', { class: 'vs-lbl', text: S.vsFwhm }), fw, fwVal,
    h('span', { class: 'spacer' }),
    h('label', { class: 'vs-lbl', text: S.vsScale }), sc);
  return { row, sync };
}

/**
 * kind 'ir' | 'raman'.  The Raman view shows an explanation and the compute button until a
 * Raman result for the current vibration result exists.
 */
export function makeSpectrumView(kind) {
  const isIr = kind === 'ir';
  const color = isIr ? IR_COLOR : RAMAN_COLOR;
  let box = null;
  let chart = null;
  let el = {};
  let sticks = [];
  let drawnFor = null;
  const drawnParams = { fwhm: null, scale: null };
  let checks = null;

  function ramanFor(st) {
    const vib = st.results.vibration;
    const ram = st.results.raman;
    if (!vib || !ram || !vib.vib_id || ram.vib_id !== vib.vib_id) return null;
    return ram;
  }

  function values(st) {
    const vib = st.results.vibration;
    if (!vib) return null;
    if (isIr) {
      if (!vib.ir || vib.ir.method === 'none' || !vib.modes.length || vib.modes[0].ir_intensity === undefined) return null;
      return (i) => vib.modes[i].ir_intensity;
    }
    const ram = ramanFor(st);
    if (!ram) return null;
    const by = new Map(ram.modes.map((m) => [m.index, m]));
    return (i) => (by.has(i) ? by.get(i).raman_activity : null);
  }

  function init(b) {
    box = b;
    const empty = h('div', { class: 'empty-state', text: isIr ? S.vsIrEmpty : S.vsRamanEmpty });
    const stale = h('div', { class: 'banner banner-warn', hidden: true });
    const intro = h('p', { class: 'vs-intro', text: isIr ? S.vsIrIntro : S.vsRamanIntro });
    // Raman: before the calculation
    const runBtn = h('button', { class: 'btn btn-primary', type: 'button', text: S.vsRamanRun, 'data-vs': 'raman-run' });
    runBtn.addEventListener('click', () => runJob('raman'));
    const runInfo = h('div', { class: 'vs-run-info' });
    const pre = h('div', { class: 'vs-pre', hidden: true }, h('p', { class: 'vs-intro', text: S.vsRamanHow }), h('div', { class: 'vs-run-row' }, runBtn, runInfo));
    const sl = sliderRow(() => draw(state, true));
    const scaleNote = h('p', { class: 'vs-note', text: S.vsScaleNote });
    const chartBox = h('div', { class: 'vs-chart' });
    const bFig = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
    bFig.addEventListener('click', () => chart && saveSvgFigure(chart.toSvg(), isIr ? 'ir_spectrum' : 'raman_spectrum'));
    const bCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
    // the CSV holds exactly what is drawn (the shared controls may have changed in the other view)
    bCsv.addEventListener('click', () => {
      if (drawnParams.fwhm !== specView.fwhm || drawnParams.scale !== specView.scale) draw(state, true);
      exportFile({ what: isIr ? 'ir_csv' : 'raman_csv', fwhm_cm: drawnParams.fwhm, scale: drawnParams.scale });
    });
    const tools = h('div', { class: 'diag-tools' }, h('span', { class: 'hint', style: 'margin-left:0', text: S.vsPickHint }), h('span', { class: 'spacer', style: 'flex:1 1 auto' }), bFig, bCsv);
    const info = h('div', { class: 'vs-info' });
    const sel = h('div', { class: 'vs-sel' });
    const tbody = h('tbody');
    const thead = h('thead');
    const table = h('table', { class: 'data vs-table' }, thead, tbody);
    table.addEventListener('click', (e) => {
      const tr = e.target.closest('tr[data-mode]');
      if (tr) selectMode(Number(tr.getAttribute('data-mode')));
    });
    const tableBox = h('div', { class: 'tbl-scroll vs-tbl' }, table);
    const units = h('p', { class: 'vs-note vs-units', text: S.vsTableUnits });
    const main = h('div', { class: 'vs-main', hidden: true }, sl.row, scaleNote, chartBox, tools, info,
      h('h4', { class: 'vs-h', text: S.vsTableTitle }), units, tableBox);
    const content = h('div', { class: 'vs-content', hidden: true }, stale, intro, pre, main, h('h4', { class: 'vs-h', text: S.vsSelTitle }), sel);
    box.append(empty, content);
    chart = new Chart(chartBox, {
      xLabel: S.vsXLabel, yLabel: isIr ? S.vsIrY : S.vsRamanY, xReversed: true,
      onPick: (id, i) => { if (id === 'sticks' && sticks[i]) selectMode(sticks[i].mode); },
    });
    el = { empty, content, stale, intro, pre, runBtn, runInfo, main, sel, thead, tbody, info, sl };
    on(['results', 'settings', 'structure', 'job', 'estimate'], (st) => render(st));
    on(['mode'], (st) => renderSel(st));
    render(state);
  }

  function render(st) {
    if (!box) return;
    const vib = st.results.vibration;
    el.empty.hidden = !!vib;
    el.content.hidden = !vib;
    if (!vib) { drawnFor = null; return; }
    const stale = staleReason(vib);
    el.stale.hidden = !stale;
    el.stale.textContent = stale === 'structure' ? S.staleStructure : S.staleSettings;
    const val = values(st);
    checks = val ? makeChecks(st) : null;
    el.sel.innerHTML = selectionHtml(vib, !isIr, checks);
    if (!isIr) {
      el.pre.hidden = !!val;
      el.intro.hidden = !val;
      if (!val) {
        const reason = ramanBlock(st);
        el.runBtn.disabled = !!reason;
        const est = st.estimate && st.estimate.seconds && st.estimate.seconds.raman;
        el.runInfo.textContent = reason || (typeof est === 'number' ? `${S.vsEstimate} ${fmtDuration(est)}` : '');
      }
    }
    el.main.hidden = !val;
    if (!val) { drawnFor = null; return; }
    if (drawnFor !== (isIr ? vib : ramanFor(st))) draw(st, false);
    else if (drawnParams.fwhm !== specView.fwhm || drawnParams.scale !== specView.scale) draw(st, true);
    else { renderTable(st, val); renderInfo(st); }
    renderSel(st);
  }

  function makeChecks(st) {
    const vib = st.results.vibration;
    const ram = ramanFor(st);
    const out = {};
    if (vib.ir && vib.ir.method !== 'none') out.ir = forbiddenCheck(vib.levels, 'ir_active', (k) => vib.levels[k].ir_intensity, ABS_ZERO.ir);
    if (ram) {
      const byFirst = new Map(ram.levels.map((x) => [x.modes[0], x.raman_activity]));
      out.raman = forbiddenCheck(vib.levels, 'raman_active', (k) => (byFirst.has(vib.levels[k].modes[0]) ? byFirst.get(vib.levels[k].modes[0]) : null), ABS_ZERO.raman);
    }
    return out;
  }

  function ramanBlock(st) {
    const vib = st.results.vibration;
    if (jobRunning()) return S.vsBusy;
    if (!vib) return S.vsNeedVib;
    const r = staleReason(vib);
    if (r) return r === 'structure' ? S.vsVibStaleStructure : S.vsVibStaleSettings;
    if (st.settings && st.settings.solvent && st.settings.solvent !== 'none') return S.vsRamanSolvent;
    return '';
  }

  function draw(st, keepView) {
    const vib = st.results.vibration;
    const val = values(st);
    if (!vib || !val) return;
    drawnFor = isIr ? vib : ramanFor(st);
    drawnParams.fwhm = specView.fwhm;
    drawnParams.scale = specView.scale;
    el.sl.sync();
    sticks = levelSticks(vib, val).filter((s) => !s.imaginary && s.value !== null);
    const xs = sticks.map((s) => s.freq * specView.scale);
    const ys = sticks.map((s) => s.value);
    const maxY = Math.max(1e-12, ...ys);
    const grid = specGrid(xs, specView.fwhm);
    const curve = lorentzian(xs, ys, specView.fwhm, grid);
    chart.setSeries([
      { id: 'curve', type: 'line', x: grid, y: curve, color: CURVE_COLOR, width: 1.4, label: S.vsCurve },
      { id: 'sticks', type: 'sticks', x: xs, y: ys, color, width: 2, pickable: true, thinLabels: true, label: isIr ? S.vsSticksIr : S.vsSticksRaman,
        labels: sticks.map((s) => (s.value >= 0.04 * maxY ? s.label.replace(/, /g, ',') : '')) },
    ]);
    if (!keepView) chart.setRange({ x: [0, grid[grid.length - 1]], y: null });
    renderTable(st, val);
    renderInfo(st);
  }

  function renderInfo(st) {
    const vib = st.results.vibration;
    const ram = ramanFor(st);
    let info = '';
    if (isIr && vib.ir) {
      info = `${esc(S.vsMethod)}: ${esc(vib.ir.method_label || '')}${vib.ir.note ? ` — ${esc(vib.ir.note)}` : ''}`;
    } else if (ram) {
      info = `${esc(S.vsAlphaIso)} <span class="num">${esc(fmt(ram.polarizability_iso_a3, 3))} Å³</span> <span class="sub">(${esc(fmt(ram.polarizability_iso_au, 3))} a.u.)</span>`;
      info += L(` ・ ${esc(S.vsRhoNote)}`, ` · ${esc(S.vsRhoNote)}`);
      if (ram.note) info += `<br><span class="vs-warn">${esc(ram.note)}</span>`;
      const rs = staleReason(ram);
      if (rs) info += `<br><span class="vs-warn">${esc(rs === 'structure' ? S.staleStructure : S.staleSettings)}</span>`;
    }
    if (vib.low_freq_note) info += `<br><span class="vs-warn">${esc(vib.low_freq_note)}</span>`;
    el.info.innerHTML = info;
  }

  function renderTable(st, val) {
    const vib = st.results.vibration;
    const ram = ramanFor(st);
    const irOn = !!(vib.ir && vib.ir.method !== 'none');
    const scaled = drawnParams.scale !== null && drawnParams.scale !== 1;
    const c = checks || {};
    const bad = (key, k) => !!(c[key] && c[key].nonzero.includes(k));
    let head = `<tr><th class="l">${esc(S.colMode)}</th><th>ν̃</th>`;
    if (scaled) head += `<th>${esc(S.vsColScaled)}</th>`;
    if (irOn) head += '<th>IR</th>';
    if (ram) head += `<th>${esc(S.vsRamanTab)}</th><th>ρ</th>`;
    head += `<th>${esc(S.vsColGroup)}</th></tr>`;
    el.thead.innerHTML = head;
    const rmap = ram ? ram.levels : null;
    el.tbody.innerHTML = vib.levels.map((lv, k) => {
      const m0 = vib.modes[lv.modes[0]];
      const f = lv.imaginary ? `${fmt(Math.abs(lv.freq_cm), 1)}i` : fmt(lv.freq_cm, 1);
      let r = `<tr class="clickable${lv.imaginary ? ' imag' : ''}" data-mode="${lv.modes[0]}" data-level="${k}"><td class="l vs-mode">${esc(lv.label)} <span class="vs-irrep">${irrepCell(m0.irrep)}</span>${lv.degeneracy > 1 ? ` <span class="sub">×${lv.degeneracy}</span>` : ''}</td><td>${esc(f)}</td>`;
      if (scaled) r += `<td>${lv.imaginary ? '' : esc(fmt(lv.freq_cm * drawnParams.scale, 1))}</td>`;
      if (irOn) r += `<td${bad('ir', k) ? ' class="vs-approx-val"' : ''}>${esc(fmtVal(lv.ir_intensity))}</td>`;
      if (ram) {
        const rl = rmap.find((x) => x.modes[0] === lv.modes[0]);
        r += `<td${bad('raman', k) ? ' class="vs-approx-val"' : ''}>${esc(rl ? fmtVal(rl.raman_activity) : '–')}</td><td>${esc(rl && rl.depolarization !== null ? fmt(rl.depolarization, 2) : '')}</td>`;
      }
      r += `<td class="vs-marks">${mark('IR', lv.ir_active, bad('ir', k))} ${mark('R', lv.raman_active, bad('raman', k))}</td></tr>`;
      return r;
    }).join('');
  }

  function renderSel(st) {
    if (!chart) return;
    const k = sticks.findIndex((s) => st.mode !== null && st.results.vibration && st.results.vibration.levels[s.level] && st.results.vibration.levels[s.level].modes.includes(st.mode));
    chart.setSelection(k >= 0 ? 'sticks' : null, k >= 0 ? k : null);
    for (const tr of el.tbody.querySelectorAll('tr.sel')) tr.classList.remove('sel');
    const vib = st.results.vibration;
    if (!vib || st.mode === null || !vib.modes[st.mode]) return;
    const lvk = vib.modes[st.mode].level;
    const tr = el.tbody.querySelector(`tr[data-level="${lvk}"]`);
    if (tr) tr.classList.add('sel');
  }

  return {
    id: kind, label: isIr ? 'IR' : S.vsRamanTab, order: isIr ? 10 : 20, init,
    onShow: () => {
      // the FWHM and the scale factor are shared with the other spectrum view: redraw with them
      el.sl && el.sl.sync();
      if (box && !el.main.hidden && (drawnParams.fwhm !== specView.fwhm || drawnParams.scale !== specView.scale)) draw(state, true);
      else if (chart) chart.render();
    },
    _drawn: drawnParams,
  };
}

function irrepCell(irrep) {
  if (!irrep) return '';
  const m = /^([A-Za-zσπδΣΠΔ])([0-9gu]*)(['"′″]*)([+\-]?)$/.exec(irrep);
  if (!m) return esc(irrep);
  return `${esc(m[1])}${m[2] ? `<sub>${esc(m[2])}</sub>` : ''}${esc(m[3].replace(/''|"/g, '″').replace(/'/g, '′'))}${m[4] ? `<sup>${m[4] === '-' ? '−' : '+'}</sup>` : ''}`;
}

function fmtVal(v) {
  if (v === null || v === undefined || !isFinite(v)) return '–';
  if (Math.abs(v) < 5e-5) return '0.0000';
  return v >= 100 ? fmt(v, 1) : v >= 1 ? fmt(v, 3) : fmt(v, 4);
}

function mark(what, v, approx) {
  if (v === null || v === undefined) return '<span class="mark-off">–</span>';
  if (v) return `<span class="mark-on">${what}</span>`;
  return `<span class="mark-off vs-strike">${what}</span>${approx ? `<span class="vs-approx" title="${esc(S.vsApproxTitle)}">*</span>` : ''}`;
}

// ---------------------------------------------------------------- thermochemistry view

export function makeThermoView() {
  let box = null;
  let chart = null;
  let el = {};
  const tv = { T: 298.15, P: 1.0, invalid: false };
  const cache = { key: null, res: null, curve: null, curveKey: null, error: null, seq: 0 };

  function sourceKey(st) {
    if (!st.structure) return null;
    if (st.structure.natoms === 1) {
      const scf = st.results.scf;
      return scf ? `scf:${scf.revision}:${scf.e_tot_ha}` : null;
    }
    const vib = st.results.vibration;
    return vib ? `vib:${vib.vib_id || vib.revision}:${vib.e_tot_ha}` : null;
  }

  function init(b) {
    box = b;
    const empty = h('div', { class: 'empty-state' });
    const stale = h('div', { class: 'banner banner-warn', hidden: true });
    const warn = h('div', { class: 'banner banner-bad', hidden: true });
    const intro = h('p', { class: 'vs-intro', text: S.vsThermoIntro });
    const tIn = h('input', { type: 'number', min: '1', max: '5000', step: '1', value: String(tv.T), class: 'vs-num', 'data-vs': 'T' });
    const pIn = h('input', { type: 'number', min: '0.000001', max: '10000', step: '0.1', value: String(tv.P), class: 'vs-num', 'data-vs': 'P' });
    const changed = debounce(() => {
      const q = parseThermoInputs(tIn.value, pIn.value);
      tErr.hidden = !q.errT;
      pErr.hidden = !q.errP;
      tIn.classList.toggle('vs-bad', q.errT);
      pIn.classList.toggle('vs-bad', q.errP);
      tv.invalid = q.errT || q.errP;
      if (q.T !== null) tv.T = q.T;
      if (q.P !== null) tv.P = q.P;
      if (tv.invalid) { render(state); return; }   // keep the last valid result, labelled
      fetchData(state);
    }, 150);
    const tErr = h('div', { class: 'vs-input-err', hidden: true, text: S.vsTRange });
    const pErr = h('div', { class: 'vs-input-err', hidden: true, text: S.vsPRange });
    tIn.addEventListener('input', changed);
    pIn.addEventListener('input', changed);
    const inputs = h('div', { class: 'ctl-row vs-ctl' },
      h('label', { class: 'vs-lbl', text: S.vsT }), tIn, h('span', { class: 'vs-unit', text: 'K' }),
      h('label', { class: 'vs-lbl', style: 'margin-left:12px', text: S.vsP }), pIn, h('span', { class: 'vs-unit', text: 'atm' }));
    const msg = h('div', { class: 'vs-msg', hidden: true });
    const head = h('div', { class: 'vs-thermo-head' });
    const cond = h('div', { class: 'vs-cond' });
    const table = h('table', { class: 'data vs-thermo' });
    const ttable = h('table', { class: 'data vs-thermo' });
    const stable = h('table', { class: 'data vs-thermo' });
    const rot = h('div', { class: 'vs-rot' });
    const chartBox = h('div', { class: 'vs-chart vs-chart-t' });
    const bFig = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
    bFig.addEventListener('click', () => chart && saveSvgFigure(chart.toSvg(), 'thermo_curve'));
    const bCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
    // the CSV holds the shown result (T, P of the table)
    bCsv.addEventListener('click', () => exportFile({ what: 'thermo_csv', T: cache.res ? cache.res.temperature_k : tv.T, P: cache.res ? cache.res.pressure_atm : tv.P }));
    const tools = h('div', { class: 'diag-tools' }, h('span', { class: 'hint', style: 'margin-left:0', text: S.vsThermoChartHint }), h('span', { style: 'flex:1 1 auto' }), bFig, bCsv);
    const body = h('div', { class: 'vs-thermo-body', hidden: true }, head, cond, ttable, table, h('h4', { class: 'vs-h', text: S.vsEntropyTitle }), stable, rot,
      h('h4', { class: 'vs-h', text: S.vsThermoChartTitle }), chartBox, tools, h('p', { class: 'vs-note', text: S.vsThermoNote }));
    const content = h('div', { class: 'vs-content', hidden: true }, stale, warn, intro, inputs, tErr, pErr, msg, body);
    box.append(empty, content);
    chart = new Chart(chartBox, { xLabel: S.vsTAxis, yLabel: 'kJ/mol' });
    el = { empty, content, stale, warn, msg, body, head, cond, table, ttable, stable, rot, tIn, pIn };
    on(['results', 'structure', 'settings'], (st) => render(st));
    render(state);
  }

  function visible() { return box && !box.hidden; }

  async function fetchData(st) {
    const key = sourceKey(st);
    if (!key) return;
    const my = ++cache.seq;
    const T = tv.T;
    const P = tv.P;
    try {
      const res = await apiGet(`/api/thermo?T=${encodeURIComponent(T)}&P=${encodeURIComponent(P)}`);
      let curve = cache.curve;
      const ck = `${key}|${P}`;
      if (cache.curveKey !== ck) curve = await apiGet(`/api/thermo/curve?P=${encodeURIComponent(P)}&Tmin=50&Tmax=1000&n=96`);
      if (my !== cache.seq) return;
      Object.assign(cache, { key, res, curve, curveKey: ck, error: null });
    } catch (e) {
      if (my !== cache.seq) return;
      Object.assign(cache, { key, res: null, error: e });
      if (e.status !== 404 && e.status !== 400) showError(e);
    }
    render(state);
  }

  function render(st) {
    if (!box) return;
    const atom = st.structure && st.structure.natoms === 1;
    const key = sourceKey(st);
    el.empty.hidden = !!key;
    el.content.hidden = !key;
    el.empty.textContent = atom ? S.vsThermoEmptyAtom : S.vsThermoEmpty;
    if (!key) return;
    const src = atom ? st.results.scf : st.results.vibration;
    const stale = staleReason(src);
    el.stale.hidden = !stale;
    el.stale.textContent = stale === 'structure' ? S.staleStructure : S.staleSettings;
    if (cache.key !== key) {
      if (visible()) fetchData(st);
      el.body.hidden = true;
      el.msg.hidden = false;
      el.msg.textContent = S.vsLoading;
      el.warn.hidden = true;
      return;
    }
    if (!cache.res) {
      el.body.hidden = true;
      el.msg.hidden = false;
      el.msg.textContent = cache.error ? cache.error.message : S.vsLoading;
      return;
    }
    el.msg.hidden = true;
    el.body.hidden = false;
    fill(cache.res, cache.curve);
    const r = cache.res;
    const old = tv.invalid || r.temperature_k !== tv.T || r.pressure_atm !== tv.P;
    el.cond.className = `vs-cond${old ? ' vs-cond-old' : ''}`;
    el.cond.innerHTML = `${esc(S.vsCondFor)} <b class="num">T = ${esc(fmt(r.temperature_k, 2))} K</b>${COMMA}<b class="num">P = ${esc(String(r.pressure_atm))} atm</b>` +
      (old ? `${L('　', ' ')}<span class="vs-warn">${esc(S.vsCondOld)}</span>` : '');
  }

  function fill(r, crv) {
    el.warn.hidden = !(r.warnings && r.warnings.length);
    el.warn.textContent = (r.warnings || []).join(' ');
    const sig = `σ = ${r.symmetry_number}${r.symmetry_number_known ? '' : ' (?)'}`;
    const pg = r.point_group === 'Kh' ? esc(S.vsAtom) : pgHtml(r.point_group);
    el.head.innerHTML = `<span>${esc(S.vsPointGroup)} <b>${pg}</b> → ${esc(S.vsSigma)} <b class="num">${esc(sig)}</b></span>` +
      `<span>${esc(S.vsMult)} <b class="num">${r.multiplicity}</b></span>` +
      `<span class="sub">${esc(r.settings ? methodLine(r) : (r.method_label || ''))}</span>`;
    // totals (eV, Hartree) and corrections (kJ/mol) in two narrow tables
    const row = (label, cells, cls) => `<tr${cls ? ` class="${cls}"` : ''}><td class="l">${label}</td>${cells}</tr>`;
    const tot = (ha, ev) => `<td>${esc(fmt(ev, 4))}</td><td>${esc(fmt(ha, 6))}</td>`;
    let t = `<thead><tr><th class="l">${esc(S.vsTotals)}</th><th>eV</th><th>Hartree</th></tr></thead><tbody>`;
    t += row(esc(S.vsEelShort), tot(r.e_el_ha, r.e_el_ev));
    t += row(esc(S.vsE0Short), tot(r.e0_ha, r.e0_ev));
    t += row(esc(S.vsUShort), tot(r.u_ha, r.u_ev));
    t += row(esc(S.vsHShort), tot(r.h_ha, r.h_ev));
    t += row(`<b>${esc(S.vsGShort)}</b>`, tot(r.g_ha, r.g_ev), 'vs-total');
    el.ttable.innerHTML = t + '</tbody>';
    const kj = (v) => `<td>${esc(fmt(v, 2))}</td>`;
    let s = `<thead><tr><th class="l">${esc(S.vsCorrections)}</th><th>kJ/mol</th></tr></thead><tbody>`;
    s += row(esc(S.vsZpe), kj(r.zpe_kjmol));
    s += row(esc(S.vsUtrans), kj(r.u_trans_kjmol));
    s += row(esc(S.vsUrot), kj(r.u_rot_kjmol));
    s += row(esc(S.vsUvib), kj(r.u_vib_kjmol));
    s += row(esc(S.vsPV), kj(r.pv_kjmol));
    s += row(esc(S.vsMinusTS), kj(-r.ts_kjmol));
    s += row(`<b>${esc(S.vsHcorr)}</b>`, kj(r.h_corr_kjmol), 'vs-total');
    s += row(`<b>${esc(S.vsGcorr)}</b>`, kj(r.g_corr_kjmol));
    s += '</tbody>';
    el.table.innerHTML = s;
    const sr = (label, v, cls) => `<tr${cls ? ` class="${cls}"` : ''}><td class="l">${label}</td><td>${esc(fmt(v, 2))}</td></tr>`;
    el.stable.innerHTML = `<thead><tr><th class="l">${esc(S.vsQuantity)}</th><th>J/(mol·K)</th></tr></thead><tbody>` +
      sr(esc(S.vsStrans), r.s_trans_jmolk) + sr(esc(S.vsSrot), r.s_rot_jmolk) + sr(esc(S.vsSvib), r.s_vib_jmolk) +
      sr(esc(S.vsSel), r.s_elec_jmolk) + sr(`<b>${esc(S.vsStot)}</b>`, r.s_tot_jmolk, 'vs-total') +
      sr(esc(S.vsCv), r.cv_tot_jmolk) + '</tbody>';
    const rc = (r.rotational_constants_cm || []).map((v, i) => (v === null ? null : { cm: v, ghz: r.rotational_constants_ghz[i], k: r.rotational_temperatures_k[i] })).filter(Boolean);
    el.rot.innerHTML = r.rotor === 'atom' ? `<p class="vs-note">${esc(S.vsAtomNote)}</p>`
      : `<p class="vs-note"><b>${esc(S.vsRotConst)}</b> ${rc.map((c) => `${esc(fmt(c.cm, 4))} cm⁻¹ (${esc(fmt(c.ghz, 3))} GHz, Θ<sub>rot</sub> = ${esc(fmt(c.k, 3))} K)`).join(COMMA)}` +
        `${r.rotor === 'linear' ? `${L('　', ' ')}${esc(S.vsLinear)}` : ''}</p>`;
    if (crv) {
      chart.setSeries([
        { id: 'h', type: 'line', x: crv.temperature_k, y: crv.h_minus_h0_kjmol, color: T_COLORS.h, width: 2, label: 'H(T) − H(0)' },
        { id: 'ts', type: 'line', x: crv.temperature_k, y: crv.minus_ts_kjmol, color: T_COLORS.ts, width: 2, dash: '6 3', label: '−T·S(T)' },
        { id: 'g', type: 'line', x: crv.temperature_k, y: crv.g_minus_e0_kjmol, color: T_COLORS.g, width: 2, label: 'G(T) − E₀' },
      ]);
      chart.setRange({ x: [crv.temperature_k[0], crv.temperature_k[crv.temperature_k.length - 1]], y: null });
      chart.setVerticalLines(r.temperature_k >= 50 && r.temperature_k <= 1000 ? [{ x: r.temperature_k, label: `${fmt(r.temperature_k, 1)} K` }] : []);
    }
  }

  return {
    id: 'thermo', label: S.vsThermoTab, order: 30, init,
    onShow: () => {
      if (cache.key !== sourceKey(state)) fetchData(state);
      if (chart) chart.render();
    },
    _cache: cache, _tv: tv, _render: () => render(state),
  };
}

export { apiGet };
