// Stage SB: dialog 「励起状態」 and tab 「励起状態」 (UV-vis spectrum, state table, transition
// diagram, natural transition orbitals, selection rules).  Registered by features/excited.js.
import { S, t, L } from './strings.js';
import { h, esc, fmt, labelHtml, labelSvg, safeHtml } from './format.js';
import { api, ApiError } from './api.js';
import { state, on, staleReason, jobRunning } from './store.js';
import { runJob, fmtDuration, exportFile, sanitizeSettings, showCustomCube, orbView } from './actions.js';
import { modal } from './ui.js';
import { Chart, buildChartSvg, escXml } from './chart.js';
import { saveSvgFigure } from './figure.js';
import { solventShort, solventEntry } from './environment-list.js';
import { settingSuffix } from './registry.js';
import { epsilonCurve, peakEpsilon, energyGrid, evNm, EV_TO_NM } from './excited-math.js';

const SVGNS = 'http://www.w3.org/2000/svg';
const CURVE = '#15202B';
const STICK = '#1F6FD1';
const STICK_OFF = '#B5BEC6';
const COMMA = L('，', ', ');

// ---------------- chart with nm ticks on the top axis in eV mode ----------------

// Chart's own top axis takes linear ticks of the mapped quantity; for nm = 1239.84 / E over a wide eV
// range they all crowd at the low-energy end.  In eV mode the top axis map returns NaN (line and label
// only) and the ticks below are added at "nice" wavelengths.
const NM_TICKS = [50, 60, 70, 80, 100, 120, 150, 200, 250, 300, 400, 500, 600, 800, 1000, 1500, 2000, 3000, 5000, 10000];

export function nmTickMarks(xa, xb, X, minGap) {
  const lo = Math.min(xa, xb);
  const hi = Math.max(xa, xb);
  const out = [];
  let last = -Infinity;
  const marks = NM_TICKS.map((nm) => ({ nm, x: X(EV_TO_NM / nm) }))
    .filter((k) => EV_TO_NM / k.nm >= lo && EV_TO_NM / k.nm <= hi).sort((p, q) => p.x - q.x);
  for (const k of marks) {
    if (k.x - last < minGap) continue;
    last = k.x;
    out.push(k);
  }
  return out;
}

function nmTickSvg(g, X, view) {
  if (!g || !X) return '';
  let s = '';
  for (const { nm, x } of nmTickMarks(view.x[0], view.x[1], X, 36)) {
    s += `<line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${g.t - 4}" y2="${g.t}" stroke="#7E8A95"/>`;
    s += `<text x="${x.toFixed(1)}" y="${g.t - 7}" text-anchor="middle" font-size="12" fill="#3D4A55">${escXml(String(nm))}</text>`;
  }
  return s;
}

class ExcChart extends Chart {
  render() {
    super.render();
    if (this.o.nmTop && this.g && this.box.clientWidth) this.svg.insertAdjacentHTML('beforeend', nmTickSvg(this.g, this.X, this.view()));
  }

  toSvg() {
    const out = super.toSvg();
    if (this.o.nmTop) {
      const m = this.model(false);
      const r = buildChartSvg(m);
      out.insertAdjacentHTML('beforeend', nmTickSvg(r.g, r.X, m.view));
    }
    return out;
  }
}

// ---------------- small helpers ----------------

const tokenMeta = typeof document !== 'undefined' ? document.querySelector('meta[name="orbitus-token"]') : null;
const TOKEN = tokenMeta ? tokenMeta.getAttribute('content') : '';

/** GET a text route of this feature (the api.js client has no generic GET). */
export async function getText(path) {
  let res;
  try {
    res = await fetch(path, { headers: { 'X-ORBITUS-Token': TOKEN }, cache: 'no-store' });
  } catch (e) {
    throw new ApiError('network', S.networkError, String(e), 0);
  }
  if (!res.ok) {
    let code = `http_${res.status}`;
    let message = S.unknownError;
    let detail = `GET ${path}: HTTP ${res.status}`;
    try {
      const j = await res.json();
      if (j && j.error) { code = j.error.code || code; message = j.error.message || message; detail = j.error.detail || detail; }
    } catch (e) { /* not JSON */ }
    throw new ApiError(code, message, detail, res.status);
  }
  return res.text();
}

function isUnrestricted(s) {
  return s.method === 'unrestricted' || (s.method === 'auto' && (s.spin | 0) !== 0);
}

export function isRohf(s) {
  return s.method === 'rohf' || (s.method === 'restricted' && (s.spin | 0) !== 0);
}

function isCorr(theory) {
  return theory === 'mp2' || theory === 'ccsd' || theory === 'ccsd_t';
}

/** Name of the method that will run, e.g. 'TDDFT' / 'CIS'. */
export function methodName(s, tda) {
  if (s.theory === 'dft') return tda ? 'TDA' : 'TDDFT';
  return tda ? 'CIS' : 'TDHF';
}

function theoryName(s) {
  if (s.theory === 'dft') {
    const f = ((state.meta && state.meta.functionals) || []).find((x) => x.id === s.xc);
    return f ? f.label : String(s.xc || '').toUpperCase();
  }
  return 'HF';
}

/** A label as a word inside a sentence (English: 'Singlet' -> 'singlet'). */
function inSentence(label) {
  return L(label, label.toLowerCase());
}

function fmtPct(w) {
  return `${Math.round(w * 100)} %`;
}

// ---------------- dialog ----------------

const lastOpts = { nstates: 10, triplet: false, tda: null };

export function openExcitedDialog() {
  if (!state.structure || jobRunning()) return null;
  const s = state.settings;
  const unr = isUnrestricted(s);
  const nIn = h('input', { type: 'number', min: '1', max: '30', step: '1', value: String(lastOpts.nstates) });
  let triplet = unr ? false : lastOpts.triplet;
  let tdaTouched = lastOpts.tda !== null;
  const tdaChk = h('input', { type: 'checkbox' });
  tdaChk.checked = lastOpts.tda !== null ? lastOpts.tda : triplet;
  const seg = h('div', { class: 'seg seg-small exc-mult' });
  const segBtns = [[false, S.excSinglet], [true, S.excTriplet]].map(([v, l]) => {
    const b = h('button', { type: 'button', text: l });
    b.addEventListener('click', () => {
      triplet = v;
      if (!tdaTouched) tdaChk.checked = v;
      sync();
    });
    seg.append(b);
    return [v, b];
  });
  tdaChk.addEventListener('change', () => { tdaTouched = true; sync(); });
  const method = h('div', { class: 'exc-method' });
  const est = h('div', { class: 'estimate', text: S.estimating });
  const err = h('div', { class: 'banner banner-bad', hidden: true, text: S.excBadN });
  const multRow = unr
    ? h('div', { class: 'exc-row' }, h('span', { class: 'lbl', text: S.excSpin }), h('span', { class: 'sub', text: S.excOpenShell }))
    : h('div', { class: 'exc-row' }, h('span', { class: 'lbl', text: S.excSpin }), seg);
  const body = h('div', { class: 'exc-dialog' },
    h('p', { class: 'sub', text: S.excHelp }),
    h('div', { class: 'exc-row' }, h('label', { class: 'lbl', text: S.excN }), nIn),
    multRow,
    h('label', { class: 'check exc-row' }, tdaChk, h('span', { text: S.excTda })),
    method, err, est);
  const read = () => {
    const n = Number(nIn.value);
    const ok = Number.isInteger(n) && n >= 1 && n <= 30;
    return { nstates: n, triplet, tda: tdaChk.checked, ok };
  };
  let estSeq = 0;
  let lastEst = null;
  const updateEst = async () => {
    const v = read();
    err.hidden = v.ok;
    if (!v.ok) return;
    const my = ++estSeq;
    try {
      const e = await api.estimate(sanitizeSettings(Object.assign({}, state.settings)),
        { excited: { nstates: v.nstates, triplet: v.triplet, tda: v.tda } });
      if (my !== estSeq) return;
      lastEst = e;
      if (!e.ok) { est.className = 'estimate bad'; est.textContent = e.message || S.unknownError; return; }
      const sec = e.seconds && typeof e.seconds.excited === 'number' ? fmtDuration(e.seconds.excited) : '–';
      est.className = e.cost && e.cost.excited === 'heavy' ? 'estimate heavy' : 'estimate';
      est.innerHTML = `<b>${esc(t('excEstimate', { time: sec }))}</b>`;
    } catch (ex) {
      if (my !== estSeq) return;
      est.className = 'estimate bad';
      est.textContent = ex.message;
    }
  };
  function sync() {
    for (const [v, b] of segBtns) b.classList.toggle('on', v === triplet);
    const v = read();
    const name = methodName(s, v.tda);
    const parts = [t('excWillRun', { method: name, theory: theoryName(s), what: inSentence(unr ? S.excStatesUnr : (triplet ? S.excTriplet : S.excSinglet)) })];
    if (isCorr(s.theory)) parts.push(t('excCorrNote', { theory: (s.theory === 'ccsd_t' ? 'CCSD(T)' : s.theory.toUpperCase()), method: name }));
    const sol = solventShort(s.solvent);
    if (sol) parts.push(t('excSolventNote', { solvent: sol }));
    method.innerHTML = parts.map((p) => `<div>${esc(p)}</div>`).join('');
    updateEst();
  }
  nIn.addEventListener('input', () => updateEst());
  sync();
  return modal({
    title: S.excTitle,
    body,
    buttons: [
      { label: S.cancel, value: null },
      {
        label: S.excRun,
        kind: 'primary',
        onClick: (close) => {
          const v = read();
          if (!v.ok) { err.hidden = false; return; }
          if (lastEst && lastEst.ok === false) return;
          close(true);
          lastOpts.nstates = v.nstates;
          lastOpts.triplet = v.triplet;
          lastOpts.tda = tdaTouched ? v.tda : null;
          runJob('excited', { nstates: v.nstates, triplet: v.triplet, tda: v.tda }, { confirmed: true });
        },
      },
    ],
  });
}

// ---------------- tab ----------------

export const excView = { unit: 'nm', sigma: 0.3, sel: null, resKey: null };
let el = {};
let chart = null;
let tableFor = null;

function resKey(r) {
  return r ? `${r.revision}|${r.method}|${r.timing_s}|${r.n_states}` : null;
}

export function initExcited(page) {
  page = page || document.getElementById('page-excited');
  const empty = h('div', { class: 'empty-state', text: S.excEmpty });
  const summary = h('div', { class: 'summary exc-summary' });
  const stale = h('div', { class: 'banner banner-warn', hidden: true });
  const notes = h('div', { class: 'banner banner-info exc-notes', hidden: true });
  // spectrum controls
  const unitSeg = h('div', { class: 'seg seg-small' });
  const unitBtns = [['nm', S.excUnitNm], ['ev', S.excUnitEv]].map(([v, l]) => {
    const b = h('button', { type: 'button', text: l, 'data-v': v });
    b.addEventListener('click', () => { excView.unit = v; drawChart(); syncUnit(); });
    unitSeg.append(b);
    return [v, b];
  });
  const syncUnit = () => unitBtns.forEach(([v, b]) => b.classList.toggle('on', v === excView.unit));
  syncUnit();
  const sig = h('input', { type: 'range', min: '0.05', max: '1', step: '0.01', value: String(excView.sigma) });
  const sigVal = h('span', { class: 'val num' });
  const setSigVal = () => { sigVal.textContent = `${fmt(excView.sigma, 2)} eV`; };
  setSigVal();
  sig.addEventListener('input', () => { excView.sigma = Number(sig.value); setSigVal(); drawChart(); });
  const bCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv, title: S.excCsvSpecTitle });
  const bFig = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
  bCsv.addEventListener('click', () => exportFile({ what: 'uvvis_csv', sigma_ev: excView.sigma }));
  bFig.addEventListener('click', () => { if (chart) saveSvgFigure(chart.toSvg(), 'uvvis'); });
  const controls = h('div', { class: 'dos-controls' },
    h('div', { class: 'ctl-row' },
      h('div', { class: 'ctl' }, h('span', { class: 'ctl-l', text: S.excAxis }), unitSeg),
      h('label', { class: 'ctl ctl-grow' }, h('span', { class: 'ctl-l', text: S.excSigma }), sig, sigVal)),
    h('div', { class: 'ctl-row' }, h('span', { class: 'hint exc-hint', text: S.excSpecHint }), h('span', { class: 'spacer' }), bCsv, bFig));
  const box = h('div', { class: 'diagram-box exc-box' });
  // selected state
  const selCard = h('div', { class: 'card exc-sel', hidden: true });
  // selection rules
  const rules = h('div', { class: 'card exc-rules' });
  // table
  const tbody = h('tbody');
  const table = h('table', { class: 'data exc-table' },
    h('thead', { html: `<tr><th class="l">${esc(S.excColState)}</th><th class="l">${esc(S.excColTerm)}</th><th>${esc(S.excColE)}</th><th>${esc(S.excColNm)}</th><th>f</th><th class="l">${esc(S.excColRule)}</th><th class="l">${esc(S.excColConfig)}</th></tr>` }),
    tbody);
  table.addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-set]');
    if (tr) selectSet(Number(tr.getAttribute('data-set')));
  });
  const bCsv2 = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv, title: S.excCsvTableTitle });
  bCsv2.addEventListener('click', () => exportFile({ what: 'excited_csv' }));
  const tblHead = h('div', { class: 'ctl-row exc-tbl-head' }, h('b', { text: S.excTable }), h('span', { class: 'spacer' }), bCsv2);
  const content = h('div', { class: 'exc-content' }, summary, stale, notes, controls, box, selCard, tblHead,
    h('div', { class: 'tbl-scroll exc-tbl' }, table), rules);
  page.append(empty, content);
  chart = new ExcChart(box, {
    xLabel: S.excXnm, yLabel: S.excY,
    topAxis: { label: S.excTopEv, map: evNm, inverse: evNm },
    onPick: (id, i) => onPick(id, i),
  });
  el = { page, empty, content, summary, stale, notes, box, selCard, rules, tbody, table };
  on(['results', 'settings', 'structure'], render);
  on(['tab'], (st) => { if (st.tab === 'excited' && chart) setTimeout(() => chart.render(), 0); });
  render(state);
}

function result() {
  return state.results.excited || null;
}

function render(st) {
  const r = st.results.excited;
  el.empty.hidden = !!r;
  el.content.hidden = !r;
  if (!r) {
    tableFor = null;
    return;
  }
  const k = resKey(r);
  if (k !== excView.resKey) {
    excView.resKey = k;
    // first allowed set with the largest f, else the first set
    let best = 0;
    r.sets.forEach((s, i) => { if (s.f > r.sets[best].f) best = i; });
    excView.sel = r.sets.length ? best : null;
  }
  const why = staleReason(r);
  el.stale.hidden = !why;
  el.stale.textContent = why === 'structure' ? S.staleStructure : S.staleSettings;
  el.notes.hidden = !r.note;
  el.notes.textContent = r.note || '';
  const rows = [];
  const mult = r.multiplicity === 'triplet' ? S.excTriplet : r.multiplicity === 'singlet' ? S.excSinglet : S.excStatesUnr;
  let sol = '';
  if (r.solvent) {
    const short = esc((solventEntry(r.solvent.key) || r.solvent).short);    // in the language of the page
    const eps = `ε = ${fmt(r.solvent.eps, 2)}${COMMA}ε<sub>opt</sub> = n² = ${fmt(r.solvent.eps_optical, 3)}`;
    sol = L(`，${short}（${r.solvent.model}，${eps}）`, `, ${short} (${r.solvent.model}, ${eps})`);
  }
  // the other setting summaries (D3(BJ)); the solvent is written out in full by `sol`
  const extra = settingSuffix(Object.assign({}, r.settings, { solvent: 'none' }));
  rows.push([S.excMethod, `<span class="badge-method">${esc(r.method)}</span> ${esc(r.reference_theory)}/${esc(basisLabel(r.settings.basis))}${esc(extra)}${sol}`]);
  const gTerm = r.ground && r.ground.term_html ? `${safeHtml(r.ground.term_html)}${COMMA}` : '';
  rows.push([S.excGround, `${gTerm}<span class="num">E = ${esc(fmt(r.ground.e_tot_ev, 4))} eV</span>`]);
  const sets = r.sets.length !== r.n_states ? esc(t('excSets', { n: r.sets.length })) : '';
  const count = L(`${esc(mult)} ${r.n_states} ${esc(S.excCount)}${sets && `（${sets}）`}`,
    `${esc(mult)}: ${r.n_states} ${r.n_states === 1 ? 'state' : esc(S.excCount)}${sets && ` (${sets})`}`);
  rows.push([S.excStates, `${count}${COMMA}${esc(S.excTime)} ${esc(fmtDuration(r.timing_s))}`]);
  el.summary.innerHTML = rows.map(([kk, v]) => `<div class="k">${esc(kk)}</div><div class="v">${v}</div>`).join('');
  if (tableFor !== r) {
    tableFor = r;
    el.tbody.innerHTML = r.sets.map((s, i) => {
      const st0 = r.states[s.states[0] - 1];
      const names = s.names.join(', ');
      const cfg = st0.configs.slice(0, 2).map((c) => configHtml(c, r)).join('<br>');
      const rule = ruleHtml(s);
      return `<tr class="clickable" data-set="${i}"><td class="l">${esc(names)}</td><td class="l">${s.term_html ? safeHtml(s.term_html) : '–'}${s.degeneracy > 1 ? ` <span class="sub">×${s.degeneracy}</span>` : ''}</td>` +
        `<td>${esc(fmt(s.energy_ev, 3))}</td><td>${esc(fmt(s.wavelength_nm, 1))}</td><td>${esc(fmt(s.f, 4))}</td>` +
        `<td class="l">${rule}</td><td class="l exc-cfg">${cfg}</td></tr>`;
    }).join('');
  }
  renderRules(r);
  drawChart();
  renderSel();
}

function basisLabel(id) {
  const b = ((state.meta && state.meta.basis_sets) || []).find((x) => x.id === id);
  return b ? b.label : id;
}

function ruleHtml(s) {
  const cls = s.rule === 'allowed' ? 'exc-ok' : s.rule ? 'exc-no' : 'exc-unk';
  return `<span class="${cls}">${esc(ruleText(s))}</span>`;
}

/** The selection rule in the language of the page (from the code; rule_text is that of the calculation). */
function ruleText(s) {
  if (s.rule === 'allowed' && s.polarization) {
    const pol = s.polarization.join(', ');
    return L(`許容（${pol} 偏光）`, `allowed (${pol} polarized)`);
  }
  if (s.rule === 'symmetry') return L('禁制（対称性）', 'forbidden (symmetry)');
  if (s.rule === 'spin') return L('禁制（スピン）', 'forbidden (spin)');
  return s.rule_text || '—';
}

function orbName(o) {
  const ch = o.channel === 'alpha' ? ' α' : o.channel === 'beta' ? ' β' : '';
  return `${esc(o.rel)}${o.label ? ` (${labelHtml(o.label)})` : ''}${ch}`;
}

function configHtml(c) {
  return `${orbName(c.from)} → ${orbName(c.to)} <span class="sub">${esc(fmtPct(c.weight))}</span>`;
}

function renderRules(r) {
  const fi = r.function_irreps;
  const pg = r.point_group ? safeHtml(pgHtml(r.point_group)) : '–';
  let html = `<h3>${esc(S.excRulesTitle)}</h3><div class="kv">`;
  html += `<div class="k">${esc(S.excPg)}</div><div class="v">${pg}</div>`;
  if (fi) {
    const g = {};
    for (const c of ['x', 'y', 'z']) if (fi[c]) (g[fi[c]] = g[fi[c]] || []).push(c);
    const txt = Object.keys(g).map((k) => `${g[k].join(COMMA)}: ${labelHtml(k)}`).join(L('，', '; '));
    html += `<div class="k">${esc(S.excXyz)}</div><div class="v">${txt}</div>`;
  }
  if (r.ground && r.ground.term_html) html += `<div class="k">${esc(S.excGroundSym)}</div><div class="v">${safeHtml(r.ground.term_html)}</div>`;
  html += '</div>';
  let rule;
  if (r.multiplicity === 'triplet') rule = esc(S.excRuleTriplet);
  else if (!fi || r.sym_kind === 'atom' || r.sym_kind === 'no_table') rule = esc(S.excRuleNone);
  else if (r.multiplicity === 'unrestricted' && !(r.ground && r.ground.irrep)) rule = esc(S.excRuleNone);
  else {
    const g0 = r.ground && r.ground.irrep ? labelHtml(r.ground.irrep) : '';
    const totSym = r.ground_totally_symmetric !== undefined ? r.ground_totally_symmetric !== false
      : r.multiplicity !== 'unrestricted';           // results before 0.3 fixes: closed shells only
    const list = (r.allowed_state_irreps || (totSym ? r.allowed_irreps : null) || []).map((x) => labelHtml(x)).join(COMMA);
    if (totSym) {
      rule = `${esc(S.excRuleA.replace('{g}', '§'))}<b>${list}</b>${esc(S.excRuleB)}`.replace('§', g0);
    } else {
      rule = esc(S.excRuleOpen).replace('{g}', g0) + (list ? `${esc(S.excRuleOpenList)}<b>${list}</b>${esc(S.excRuleOpenEnd)}` : '');
    }
  }
  html += `<p class="exc-rule">${rule}</p>`;
  if (r.multiplicity !== 'triplet' && fi) {
    html += `<p class="sub">${esc(r.multiplicity === 'unrestricted' ? S.excRuleZeroOpen : S.excRuleZero)}</p>`;
  }
  el.rules.innerHTML = html;
}

function pgHtml(sch) {
  if (sch === 'Cinfv') return 'C<sub>∞v</sub>';
  if (sch === 'Dinfh') return 'D<sub>∞h</sub>';
  return sch ? sch[0] + (sch.length > 1 ? `<sub>${sch.slice(1)}</sub>` : '') : '';
}

// ---------------- spectrum ----------------

/** Series of the chart for result r in the current unit and width. */
export function spectrumSeries(r, unit, sigma) {
  const E = r.sets.map((s) => s.energy_ev);
  const F = r.sets.map((s) => s.f);
  const grid = energyGrid(r.states.map((s) => s.energy_ev), sigma, 700);
  const eps = epsilonCurve(r.states.map((s) => s.energy_ev), r.states.map((s) => s.f), sigma, grid);
  const conv = unit === 'nm' ? evNm : (x) => x;
  const sticksY = F.map((f) => peakEpsilon(f, sigma));
  const names = r.sets.map((s) => (s.names.length > 2 ? `${s.names[0]}–${s.names[s.names.length - 1]}` : s.names.join(',')));
  const labels = names.map((n, i) => (F[i] < 1e-6 ? '' : n));
  return [
    { id: 'curve', type: 'line', x: grid.map(conv), y: eps, color: CURVE, width: 1.8, label: t('excCurveLabel', { s: fmt(sigma, 2) }) },
    { id: 'sticks', type: 'sticks', x: E.map(conv), y: sticksY, color: STICK, width: 2.2, pickable: true, labels, names, label: S.excStickLabel },
  ];
}

let zeroIdx = [];

function drawChart() {
  const r = result();
  if (!r || !chart) return;
  const series = spectrumSeries(r, excView.unit, excView.sigma);
  // states with f ≈ 0 get a short grey stick of their own so that they can be seen and picked
  const ymax = Math.max(1, ...series[0].y, ...series[1].y);
  zeroIdx = r.sets.map((s, i) => i).filter((i) => r.sets[i].f < 1e-6);
  if (zeroIdx.length) {
    series.push({ id: 'zero', type: 'sticks', x: zeroIdx.map((i) => series[1].x[i]), y: zeroIdx.map(() => ymax * 0.04),
      color: STICK_OFF, width: 2.2, pickable: true, labels: zeroIdx.map((i) => series[1].names[i]) });
  }
  if (excView.unit === 'nm') {
    chart.setOptions({ xLabel: S.excXnm, nmTop: false, topAxis: { label: S.excTopEv, map: evNm, inverse: evNm } });
  } else {
    chart.setOptions({ xLabel: S.excXev, nmTop: true, topAxis: { label: S.excTopNm, map: () => NaN } });
  }
  const xs = series[0].x.filter((v) => isFinite(v));
  chart.setSeries(series);
  chart.setRange({ x: [Math.min(...xs), Math.max(...xs)], y: null });
  syncChartSel();
}

function syncChartSel() {
  if (!chart) return;
  const i = excView.sel;
  if (i === null || i === undefined) { chart.setSelection(null); return; }
  const j = zeroIdx.indexOf(i);
  if (j >= 0) chart.setSelection('zero', j);
  else chart.setSelection('sticks', i);
}

function onPick(id, i) {
  if (id === 'sticks') selectSet(i);
  else if (id === 'zero') selectSet(zeroIdx[i]);
}

export function selectSet(i) {
  const r = result();
  if (!r || i === null || i === undefined || !r.sets[i]) return;
  excView.sel = i;
  syncChartSel();
  renderSel();
}

// ---------------- selected state ----------------

function renderSel() {
  const r = result();
  for (const tr of el.tbody.querySelectorAll('tr.sel')) tr.classList.remove('sel');
  if (!r || excView.sel === null || !r.sets[excView.sel]) { el.selCard.hidden = true; return; }
  const s = r.sets[excView.sel];
  const tr = el.tbody.querySelector(`tr[data-set="${excView.sel}"]`);
  if (tr) tr.classList.add('sel');
  const st0 = r.states[s.states[0] - 1];
  el.selCard.hidden = false;
  const head = h('h3', { html: `<span>${esc(s.names.join(', '))} ${s.term_html ? safeHtml(s.term_html) : ''}</span>` +
    `<span class="sub num" style="font-weight:400">${esc(fmt(s.energy_ev, 3))} eV${COMMA}${esc(fmt(s.wavelength_nm, 1))} nm${COMMA}f = ${esc(fmt(s.f, 4))}</span>` });
  const rule = h('div', { class: 'exc-sel-rule', html: `${ruleHtml(s)}${s.degeneracy > 1 ? ` <span class="sub">${esc(t('excDegNote', { n: s.degeneracy, name: st0.name }))}</span>` : ''}` });
  const diag = h('div', { class: 'exc-diagram', html: transitionSvg(st0, 360) });
  const w = st0.nto && st0.nto.weight;
  const mk = (which, label) => {
    const b = h('button', { class: 'btn btn-small', type: 'button', text: label, 'data-which': which });
    b.addEventListener('click', () => showNto(r, st0, which));
    return b;
  };
  const ntoRow = h('div', { class: 'ctl-row exc-nto' },
    h('span', { class: 'ctl-l', text: S.excNto }), mk('hole', S.excHole), mk('particle', S.excParticle), mk('density', S.excDensity),
    h('span', { class: 'sub num', text: w !== null && w !== undefined ? t('excNtoWeight', { w: fmtPct(w) }) : '' }));
  const help = h('div', { class: 'sub exc-nto-help', text: S.excNtoHelp });
  el.selCard.replaceChildren(head, rule, diag, ntoRow, help);
}

async function showNto(r, st0, which) {
  const pts = orbView.points || 60;
  const title = `${st0.name} ${inSentence(which === 'hole' ? S.excHole : which === 'particle' ? S.excParticle : S.excDensity)}`;
  const sub = which === 'density' ? S.excDensitySub
    : t('excNtoSub', { term: st0.term || '', w: st0.nto && st0.nto.weight !== null ? fmtPct(st0.nto.weight) : '–' });
  await showCustomCube({
    key: `excited|${r.revision}|${r.timing_s}|${st0.index}|${which}|${pts}`,
    title, subtitle: sub, kind: which === 'density' ? 'density' : 'orbital',
    load: () => getText(`/api/excited/cube?state=${st0.index}&which=${which}&points=${pts}`),
  });
}

/** Small level diagram of the orbitals taking part in a state, arrows ∝ weight (SVG markup). */
export function transitionSvg(st, W) {
  const cfg = (st.configs || []).slice(0, 6);
  if (!cfg.length) return '';
  const orbs = new Map();
  for (const c of cfg) {
    for (const o of [c.from, c.to]) {
      const key = `${o.channel}:${o.index}`;
      if (!orbs.has(key)) orbs.set(key, Object.assign({ key, occ: o === c.from }, o));
    }
  }
  const list = Array.from(orbs.values()).sort((a, b) => a.energy_ev - b.energy_ev || a.index - b.index);
  const es = list.map((o) => o.energy_ev);
  let lo = Math.min(...es);
  let hi = Math.max(...es);
  if (hi - lo < 1e-6) { lo -= 1; hi += 1; }
  const n = list.length;
  // left margin: the widest energy label ("−16.80": 39 px; about 7.2 px a character), 16 px for tick and axis
  const numW = 7.2 * Math.max(...es.map((e) => fmt(e, 2).length));
  const L = Math.max(54, Math.ceil(20 + numW)); const R = 16;
  // Many orbitals (open shells: α and β columns): narrow columns; a label that would touch its left neighbour's
  // goes one row further out, and HOMO/LUMO names are only a tooltip (the state table names them).
  const colW = Math.min(90, (W - L - R) / n);
  const stagger = colW < 50;
  const H = stagger ? 240 : 210;
  const top = stagger ? 56 : 40; const bot = stagger ? 50 : 36;
  const half = Math.min(18, colW / 2 - 3);
  const Y = (e) => top + (H - top - bot) * (1 - (e - lo) / (hi - lo));
  const X0 = L + ((W - L - R) - colW * n) / 2;
  list.forEach((o, i) => { o.x = X0 + colW * (i + 0.5); o.y = Y(o.energy_ev); });
  let s = `<svg xmlns="${SVGNS}" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" class="exc-tsvg">`;
  s += '<defs><marker id="exc-arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#04813F"/></marker></defs>';
  s += `<line x1="${L - 10}" x2="${L - 10}" y1="${top - 6}" y2="${H - bot + 4}" class="axis-line"/>`;
  s += `<text x="${L - 14}" y="${top - 10}" class="axis-title" text-anchor="end">E (eV)</text>`;
  const tickYs = [];
  for (const o of list) {
    s += `<line x1="${L - 14}" x2="${L - 10}" y1="${o.y.toFixed(1)}" y2="${o.y.toFixed(1)}" class="axis-line"/>`;
    if (tickYs.some((y) => Math.abs(y - o.y) < 13)) continue; // same or nearly the same energy: one number
    tickYs.push(o.y);
    s += `<text x="${L - 16}" y="${(o.y + 4).toFixed(1)}" class="tick" text-anchor="end" font-size="11">${esc(fmt(o.energy_ev, 2))}</text>`;
  }
  const pctAt = [];
  for (const c of cfg) {
    const a = orbs.get(`${c.from.channel}:${c.from.index}`);
    const b = orbs.get(`${c.to.channel}:${c.to.index}`);
    const w = 1 + 5 * c.weight;
    const x1 = a.x; const y1 = a.y - 4; const x2 = b.x; const y2 = b.y + 6;
    s += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="#04813F" stroke-opacity="0.85" stroke-width="${w.toFixed(1)}" marker-end="url(#exc-arr)"/>`;
    const px = (x1 + x2) / 2 + 5;
    let py = (y1 + y2) / 2;
    while (pctAt.some((p) => Math.abs(p[0] - px) < 34 && Math.abs(p[1] - py) < 12)) py += 13; // crossing arrows
    pctAt.push([px, py]);
    s += `<text x="${px.toFixed(1)}" y="${py.toFixed(1)}" font-size="11.5" fill="#04813F" font-weight="700">${esc(fmtPct(c.weight))}</text>`;
  }
  const lastLy = {};
  for (const o of list) {
    const occ = o.occ;
    s += `<line x1="${(o.x - half).toFixed(1)}" x2="${(o.x + half).toFixed(1)}" y1="${o.y.toFixed(1)}" y2="${o.y.toFixed(1)}" class="bar ${occ ? 'bar-occ' : 'bar-virt'}"/>`;
    const ch = o.channel === 'alpha' ? ' α' : o.channel === 'beta' ? ' β' : '';
    const lab = o.label ? labelSvg(o.label, 13) : esc(`MO ${o.index}`);
    const below = occ;
    let ly = o.y + (below ? 16 : -8);
    const prev = lastLy[below];
    if (stagger && prev && !prev.moved && Math.abs(prev.y - ly) < 18) ly = prev.y + (below ? 20 : -20);
    lastLy[below] = { y: ly, moved: ly !== o.y + (below ? 16 : -8) };
    const dy = ly - o.y - (below ? 16 : -8);
    const tip = stagger ? `<title>${esc(o.rel)}</title>` : '';
    s += `<text x="${o.x.toFixed(1)}" y="${(o.y + dy + (below ? 16 : -8)).toFixed(1)}" text-anchor="middle" font-size="13" class="lab">${tip}${lab}${esc(ch)}</text>`;
    if (!stagger) s += `<text x="${o.x.toFixed(1)}" y="${(o.y + dy + (below ? 30 : -20)).toFixed(1)}" text-anchor="middle" font-size="10.5" class="lab-e">${esc(o.rel)}</text>`;
  }
  s += '</svg>';
  return s;
}

/** For the self-test: the chart and the state currently selected. */
export function excDebug() {
  return { chart, view: Object.assign({}, excView), el };
}

export { EV_TO_NM };
