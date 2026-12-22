// Action ⑤ 「結合長の走査」 (dialog) and tab 「走査」 (energy against bond length).
import { S, t, L, LANG } from './strings.js';
import { h, esc, fmt, safeHtml } from './format.js';
import { api } from './api.js';
import { state, on, touch, jobRunning } from './store.js';
import { runJob, bondLength, showBondLength, fmtDuration, exportFile, sanitizeSettings, previewGeometry, isCorrelated } from './actions.js';
import { modal, showError } from './ui.js';
import { niceTicks, safeRange } from './plot.js';
import { saveSvgFigure, composeFigure } from './figure.js';
import { coordPicker, COORD_UNITS } from './coordpicker.js';
import { useGeometry } from './reaction-api.js';
import { settingSuffix } from './registry.js';

const SVGNS = 'http://www.w3.org/2000/svg';
const COLORS = ['#1F6FD1', '#D1342F', '#1E9E4A', '#8A4FC7', '#B7791F', '#0F8B8D', '#C2185B', '#5D4037'];
const LIVE = '__live__';
const EN = LANG === 'en';

/** 'E = −2039.493575 eV'; in English it stays on one line (a line break may come before it). */
const energyText = (ev) => (EN ? `<span style="white-space:nowrap">E = ${esc(fmt(ev, 6))} eV</span>` : `E = ${esc(fmt(ev, 6))} eV`);

const round05 = (x) => Math.round(x / 0.05) * 0.05;

// ---------------- dialog ----------------

// Range last used in this session, per pair of elements (e.g. 'O-O'), so overlaid curves share a grid.
const lastRange = {};
function pairKey(st) {
  return st.atoms.map((a) => String(a.el)).sort().join('-');
}
function rememberedRange(st) {
  const k = pairKey(st);
  if (lastRange[k]) return lastRange[k];
  try {
    const v = JSON.parse(sessionStorage.getItem('qc-scan-range') || '{}')[k];
    if (v && isFinite(v.a) && isFinite(v.b) && isFinite(v.n)) return v;
  } catch (e) { /* storage unavailable */ }
  return null;
}
function rememberRange(st, v) {
  const k = pairKey(st);
  lastRange[k] = { a: v.a, b: v.b, n: v.n };
  try {
    const all = JSON.parse(sessionStorage.getItem('qc-scan-range') || '{}');
    all[k] = lastRange[k];
    sessionStorage.setItem('qc-scan-range', JSON.stringify(all));
  } catch (e) { /* storage unavailable */ }
}

// ---- 0.3 (stage SC): scan of any internal coordinate of a polyatomic molecule ----

/** Coordinate of the scan job being started (read by core.js onStart for the live curve). */
export const scanStart = { coordinate: null };

const round5 = (x) => Math.round(x / 5) * 5;

/** Default range of a coordinate with current value q. */
export function defaultScanRange(type, q) {
  if (type === 'bond') return { a: Math.max(0.3, round05(0.8 * q)), b: Math.min(10, round05(2.0 * q)), n: 13 };
  if (type === 'angle') return { a: Math.max(5, round5(q - 40)), b: Math.min(180, round5(q + 40)), n: 9 };
  return { a: 0, b: 360, n: 13 };
}

/** The x value of a scan point: q (0.3) or r (0.2.3 results). */
export function pointQ(p) {
  return typeof p.q === 'number' ? p.q : p.r;
}

function scanType(sc) {
  return sc && sc.coordinate ? sc.coordinate.type : 'bond';
}

function openGeneralScanDialog() {
  const s = state.structure;
  const corr = isCorrelated(state.settings.theory);
  const box = h('div');
  const rStart = h('input', { type: 'number', step: 'any' });
  const rStop = h('input', { type: 'number', step: 'any' });
  const nPts = h('input', { type: 'number', step: '1', min: '3', max: '101', value: '13' });
  const lStart = h('span', { class: 'lbl' });
  const lStop = h('span', { class: 'lbl' });
  const mRigid = h('input', { type: 'radio', name: 'rx-mode', value: 'rigid', checked: true });
  const mRelax = h('input', { type: 'radio', name: 'rx-mode', value: 'relaxed', disabled: corr });
  const est = h('div', { class: 'estimate', text: S.estimating });
  const err = h('div', { class: 'banner banner-bad', hidden: true });
  const body = h('div', { class: 'scan-dialog' },
    h('p', { class: 'sub', text: L('選んだ座標（結合長・結合角・二面角）を等間隔に変えて，各点の全エネルギーを計算します．作業中の構造は変わりません．', 'Changes the chosen coordinate (bond length, bond angle or dihedral angle) in equal steps and calculates the total energy at each point. The working structure does not change.') }),
    h('div', { class: 'rx-section', text: L('走査する座標', 'Coordinate to scan') }), box,
    h('div', { class: 'rx-section', text: L('範囲', 'Range') }),
    h('div', { class: 'scan-grid' },
      h('label', null, lStart, rStart),
      h('label', null, lStop, rStop),
      h('label', null, h('span', { class: 'lbl', text: S.scanN }), nPts)),
    h('div', { class: 'rx-section', text: L('方法', 'Method') }),
    h('div', { class: 'rx-mode' },
      h('label', null, mRigid, h('span', null, h('b', { text: L('固定', 'Rigid') }), h('span', { class: 'sub', text: L('ほかの結合長や角度はそのままで，選んだ座標だけを変えます（速い．山の高さは大きめに出ます）．', 'Changes only the chosen coordinate and keeps the other bond lengths and angles (fast; the barrier comes out too high).') }))),
      h('label', null, mRelax, h('span', null, h('b', { text: L('緩和', 'Relaxed') }), h('span', { class: 'sub', text: corr
        ? L('MP2 / CCSD では使えません（HF か DFT にしてください）．', 'Not available with MP2 / CCSD (choose HF or DFT).')
        : L('各点で選んだ座標だけを固定し，ほかの座標を構造緩和します（遅い．実際の反応の道すじに近い）．', 'Keeps only the chosen coordinate fixed at each point and optimizes all the others (slow; closer to the real course of the reaction).') })))),
    err, est);
  let cur = null;
  let lastEst = null;
  let ready = false;
  const setRange = (def) => {
    const u = COORD_UNITS[def.type];
    lStart.textContent = L(`始め (${u})`, `Start (${u})`);
    lStop.textContent = L(`終わり (${u})`, `End (${u})`);
    const r = defaultScanRange(def.type, def.value);
    const d = def.type === 'bond' ? 2 : 0;
    rStart.value = fmt(r.a, d);
    rStop.value = fmt(r.b, d);
    nPts.value = String(r.n);
  };
  const picker = coordPicker(box, {
    rigid: true,
    onChange: (def) => {
      const changed = !cur || !def || cur.type !== def.type || cur.atoms.join() !== def.atoms.join();
      cur = def;
      if (def && changed) setRange(def);
      if (ready) updateEst(); // the picker calls this once while it is being built
    },
  });
  const mode = () => (mRelax.checked && !corr ? 'relaxed' : 'rigid');
  const read = () => {
    const a = parseFloat(String(rStart.value).replace('−', '-'));
    const b = parseFloat(String(rStop.value).replace('−', '-'));
    const n = parseInt(nPts.value, 10);
    let msg = '';
    if (!cur) msg = L('走査する座標を選んでください．', 'Choose the coordinate to scan.');
    else if (cur.problem) msg = cur.problem;
    else if (!isFinite(a) || !isFinite(b) || a === b) msg = L('始めと終わりに別々の数値を入れてください．', 'Enter two different numbers for the start and the end.');
    else if (!(n >= 3 && n <= 101)) msg = L('点の数は 3 ～ 101 にしてください．', 'The number of points must be from 3 to 101.');
    else if (cur.type === 'bond' && !(a >= 0.3 && b >= 0.3 && a <= 10 && b <= 10)) msg = L('結合長は 0.3 ～ 10 Å にしてください．', 'The bond length must be from 0.3 to 10 Å.');
    else if (cur.type === 'angle' && !(a >= 1 && b >= 1 && a <= 180 && b <= 180)) msg = L('結合角は 1 ～ 180° にしてください．', 'The bond angle must be from 1 to 180°.');
    else if (cur.type === 'dihedral' && !(Math.abs(a) <= 360 && Math.abs(b) <= 360 && Math.abs(b - a) <= 360)) msg = L('二面角は −360 ～ 360° の間で，範囲は 360° 以内にしてください．', 'The dihedral angle must be from −360 to 360°, and the range must not be larger than 360°.');
    return { a, b, n, ok: !msg, msg };
  };
  let estSeq = 0;
  const updateEst = async () => {
    const v = read();
    const shownByPicker = !v.ok && cur && cur.problem && v.msg === cur.problem;
    err.hidden = v.ok || shownByPicker;
    err.textContent = v.msg;
    if (!v.ok) {
      ++estSeq;
      est.className = 'estimate';
      est.textContent = shownByPicker ? '' : est.textContent;
      return;
    }
    const my = ++estSeq;
    const md = mode();
    try {
      const e = await api.estimate(sanitizeSettings(Object.assign({}, state.settings)), { scan: { n_points: v.n, mode: md } });
      if (my !== estSeq) return;
      lastEst = e;
      if (!e.ok) {
        est.className = 'estimate bad';
        est.textContent = e.message || S.unknownError;
        return;
      }
      const key = md === 'relaxed' && e.seconds && typeof e.seconds.scan_relaxed === 'number' ? 'scan_relaxed' : 'scan';
      const sec = e.seconds && typeof e.seconds[key] === 'number' ? fmtDuration(e.seconds[key]) : '–';
      est.className = e.cost && e.cost[key] === 'heavy' ? 'estimate heavy' : 'estimate';
      est.innerHTML = `${e.hint ? `${esc(e.hint)}<br>` : ''}<b>${esc(t('scanEstimate', { n: v.n, time: sec }))}</b>${md === 'relaxed' ? L('（緩和: 1 点あたり構造緩和を 1 回）', ' (relaxed: one geometry optimization per point)') : ''}`;
    } catch (ex) {
      if (my !== estSeq) return;
      est.className = 'estimate bad';
      est.textContent = ex.message;
    }
  };
  for (const inp of [rStart, rStop, nPts, mRigid, mRelax]) inp.addEventListener('input', updateEst);
  for (const inp of [mRigid, mRelax]) inp.addEventListener('change', updateEst);
  ready = true;
  updateEst();
  const m = modal({
    title: L('座標の走査', 'Scan of a coordinate'),
    body,
    size: 'medium',
    onClose: () => picker.destroy(),
    buttons: [
      { label: S.cancel, value: null },
      {
        label: S.scanRun,
        kind: 'primary',
        onClick: (close) => {
          const v = read();
          if (!v.ok) { err.hidden = !!(cur && cur.problem && v.msg === cur.problem); err.textContent = v.msg; return; }
          if (lastEst && lastEst.ok === false) return;
          const c = picker.get();
          close(true);
          scanStart.coordinate = { type: c.type, atoms: c.atoms, label: c.label };
          runJob('scan', { coordinate: { type: c.type, atoms: c.atoms }, start: v.a, stop: v.b, n_points: v.n, mode: mode() }, { confirmed: true });
        },
      },
    ],
  });
  return m;
}

export function openScanDialog() {
  const s = state.structure;
  if (!s || jobRunning()) return;
  if (s.atoms.length >= 3) return openGeneralScanDialog();
  const r0 = bondLength(s);
  if (r0 === null) return;
  scanStart.coordinate = { type: 'bond', atoms: [0, 1] };
  const last = rememberedRange(s);
  const rMin = h('input', { type: 'number', step: '0.05', min: '0.2', max: '10', value: last ? String(last.a) : fmt(Math.max(0.2, round05(0.6 * r0)), 2) });
  const rMax = h('input', { type: 'number', step: '0.05', min: '0.2', max: '10', value: last ? String(last.b) : fmt(Math.min(10, round05(2.5 * r0)), 2) });
  const nPts = h('input', { type: 'number', step: '1', min: '3', max: '101', value: String(last ? last.n : 21) });
  const est = h('div', { class: 'estimate', text: S.estimating });
  const err = h('div', { class: 'banner banner-bad', hidden: true, text: S.scanBadRange });
  const body = h('div', { class: 'scan-dialog' },
    h('p', { class: 'sub', text: S.scanHelp }),
    h('p', null, h('b', { text: t('scanCurrent', { r: fmt(r0, 4) }) })),
    h('div', { class: 'scan-grid' },
      h('label', null, h('span', { class: 'lbl', text: S.scanMin }), rMin),
      h('label', null, h('span', { class: 'lbl', text: S.scanMax }), rMax),
      h('label', null, h('span', { class: 'lbl', text: S.scanN }), nPts)),
    err, est);
  const read = () => {
    const a = parseFloat(String(rMin.value).replace('−', '-'));
    const b = parseFloat(String(rMax.value).replace('−', '-'));
    const n = parseInt(nPts.value, 10);
    const ok = a >= 0.2 && b <= 10 && a < b && n >= 3 && n <= 101;
    return { a, b, n, ok };
  };
  let estSeq = 0;
  let lastEst = null;
  const updateEst = async () => {
    const v = read();
    err.hidden = v.ok;
    if (!v.ok) return;
    const my = ++estSeq;
    try {
      const e = await api.estimate(sanitizeSettings(Object.assign({}, state.settings)), { scan: { n_points: v.n } });
      if (my !== estSeq) return;
      lastEst = e;
      if (!e.ok) {
        est.className = 'estimate bad';
        est.textContent = e.message || S.unknownError;
        return;
      }
      est.className = 'estimate';
      const sec = e.seconds && typeof e.seconds.scan === 'number' ? fmtDuration(e.seconds.scan) : '–';
      est.innerHTML = `${e.hint ? `${esc(e.hint)}<br>` : ''}<b>${esc(t('scanEstimate', { n: v.n, time: sec }))}</b>`;
      if (e.cost && e.cost.scan === 'heavy') est.className = 'estimate heavy';
    } catch (ex) {
      if (my !== estSeq) return;
      est.className = 'estimate bad';
      est.textContent = ex.message;
    }
  };
  for (const inp of [rMin, rMax, nPts]) inp.addEventListener('input', updateEst);
  updateEst();
  const m = modal({
    title: S.scanTitle,
    body,
    buttons: [
      { label: S.cancel, value: null },
      {
        label: S.scanRun,
        kind: 'primary',
        onClick: (close) => {
          const v = read();
          if (!v.ok) { err.hidden = false; return; }
          if (lastEst && lastEst.ok === false) return;
          close(true);
          rememberRange(s, v);
          runJob('scan', { r_min: v.a, r_max: v.b, n_points: v.n }, { confirmed: true });
        },
      },
    ],
  });
  return m;
}

// ---------------- tab ----------------

// active: id of the scan whose numbers are shown (also decides which kind of coordinate is drawn);
// picked: {id, index} of the point shown in the viewer (0.3, previewGeometry)
const view = { axis: 'abs', active: null, picked: null };
let el = {};
let chart = null;

const AXIS = {
  bond: { name: L('結合長', 'Bond length'), sym: 'R', unit: 'Å', d: 3 },
  angle: { name: L('結合角', 'Bond angle'), sym: 'θ', unit: '°', d: 1 },
  dihedral: { name: L('二面角', 'Dihedral angle'), sym: 'φ', unit: '°', d: 1 },
};

function isDiatomic(st) {
  return !!(st.structure && st.structure.atoms && st.structure.atoms.length === 2);
}

export function initScan() {
  const page = document.getElementById('page-scan');
  const empty = h('div', { class: 'empty-state', text: S.scanEmpty });
  const axisSeg = h('div', { class: 'seg seg-small' });
  const axBtns = [['abs', S.scanAxisAbs], ['min0', S.scanAxisMin0]].map(([v, l]) => {
    const b = h('button', { type: 'button', text: l });
    b.addEventListener('click', () => { view.axis = v; render(state); });
    axisSeg.append(b);
    return [v, b];
  });
  const bCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
  const bFig = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
  const bClr = h('button', { class: 'btn btn-small btn-ghost leg-clear', type: 'button', text: S.scanClearAll });
  bCsv.addEventListener('click', () => exportFile({ what: 'scan_csv' }));
  bFig.addEventListener('click', () => saveSvgFigure(scanFigure(), 'scan', { drop: '.hit' }));
  bClr.addEventListener('click', () => clearScans(null));
  const tools = h('div', { class: 'ctl-row ctl-nowrap' }, axisSeg, h('span', { class: 'spacer' }), bCsv, bFig);
  const legend = h('div', { class: 'scan-legend' });
  const box = h('div', { class: 'diagram-box scan-box' });
  const showing = h('div', { class: 'scan-showing', hidden: true });
  const hint = h('div', { class: 'hint dos-hint', text: S.scanHint });
  const fit = h('div', { class: 'card scan-fit', hidden: true });
  const content = h('div', { class: 'dos-content' }, tools, legend, box, showing, hint, fit);
  page.append(empty, content);
  el = { empty, content, axBtns, legend, box, showing, fit, bClr, bCsv, bFig, hint };
  chart = new ScanChart(box, (id, i) => pickPoint(id, i));
  on(['results', 'structure', 'job', 'scanLive', 'tab'], render);
  on(['scanView', 'preview'], renderShowing);
  render(state);
}

async function clearScans(id) {
  try {
    const r = await api.clearScans(id);
    state.results.scans = r.scans || [];
    if (view.active && !state.results.scans.some((x) => x.id === view.active)) view.active = null;
    touch('results');
  } catch (e) {
    showError(e);
  }
}

function findPoint(id, i) {
  const sc = (state.results.scans || []).find((x) => x.id === id);
  return sc && sc.points[i] ? { sc, p: sc.points[i] } : null;
}

function pointText(sc, p) {
  const a = AXIS[scanType(sc)];
  return `${a.sym} = ${fmt(pointQ(p), a.d)} ${a.unit}`;
}

/** Click on a point: show that geometry (diatomic: the 0.2.3 bond-length view). */
function pickPoint(id, i) {
  const f = findPoint(id, i);
  if (!f || jobRunning()) return;
  view.picked = { id, index: i };
  if (isDiatomic(state) && scanType(f.sc) === 'bond') {
    showBondLength(pointQ(f.p));
  } else if (f.p.coords) {
    previewGeometry(f.p.coords, { label: L(`走査の点 ${i + 1}: ${pointText(f.sc, f.p)}`, `Scan point ${i + 1}: ${pointText(f.sc, f.p)}`) });
  }
  renderShowing(state);
}

/** The engine's label 'B3LYP / def2-SVP，結合長 …' with the setting summaries after the basis
 *  (' / 水中 / D3(BJ)'), as the level-diagram method line writes them. */
function scanLabel(sc) {
  const lab = sc.label || sc.id;
  const extra = settingSuffix(sc.settings);
  if (!extra) return lab;
  const k = lab.search(/，|, /); // i18n-ok: separators of the engine's labels in both languages
  return k < 0 ? lab + extra : lab.slice(0, k) + extra + lab.slice(k);
}

function series(st) {
  const out = (st.results.scans || []).map((sc, k) => ({
    id: sc.id, label: scanLabel(sc), points: sc.points || [], minimum: sc.minimum, fit: sc.fit, scan: sc,
    type: scanType(sc), color: COLORS[k % COLORS.length],
  }));
  const j = st.job;
  if (j && j.kind === 'scan' && j.status === 'running') {
    const c = scanStart.coordinate || { type: 'bond' };
    out.push({ id: LIVE, label: S.scanRunning, points: j.scanPoints.slice(), live: true, type: c.type, coordLabel: c.label, color: COLORS[out.length % COLORS.length] });
  }
  return out;
}

function render(st) {
  if (!el.content) return;
  const ser = series(st);
  el.empty.hidden = ser.length > 0;
  el.content.hidden = !ser.length;
  for (const [v, b] of el.axBtns) b.classList.toggle('on', view.axis === v);
  if (!ser.length) return;
  const busy = jobRunning();
  el.bClr.disabled = busy || !(st.results.scans || []).length;
  el.bCsv.disabled = !(st.results.scans || []).length;
  // active series for the numbers: chosen one, else the newest finished
  const done = ser.filter((x) => !x.live);
  const act = done.find((x) => x.id === view.active) || done[done.length - 1] || null;
  const live = ser.find((x) => x.live);
  // curves of one kind of coordinate are overlaid; the others wait in the legend (greyed)
  const type = live ? live.type : (act ? act.type : 'bond');
  const shown = ser.filter((x) => x.type === type);
  // legend
  el.legend.innerHTML = '';
  for (const x of ser) {
    const off = x.type !== type;
    const name = h('button', { type: 'button', class: `leg${act && act.id === x.id ? ' active' : ''}`, title: off ? L('別の種類の座標の曲線です．クリックするとこちらを表示します．', 'This curve belongs to another kind of coordinate. Click to show it instead.') : '',
      html: `<i style="background:${off ? '#C5CCD3' : x.color}"></i><span${off ? ' style="color:#9AA5B1"' : ''}>${esc(x.label)}</span>` });
    name.addEventListener('click', () => { if (!x.live) { view.active = x.id; render(state); } });
    const item = h('span', { class: 'leg-item' }, name);
    if (!x.live) {
      const del = h('button', { type: 'button', class: 'leg-del', title: S.scanRemove, 'aria-label': S.scanRemove, text: '×' });
      del.disabled = busy;
      del.addEventListener('click', () => clearScans(x.id));
      item.append(del);
    }
    el.legend.append(item);
  }
  el.legend.append(el.bClr);
  // axis label: the coordinate (and its atoms when all shown curves share them)
  const a = AXIS[type];
  const labels = new Set(shown.map((x) => (x.scan && x.scan.coordinate ? x.scan.coordinate.label : x.coordLabel)).filter(Boolean));
  const xLabel = isDiatomic(st) && type === 'bond' ? S.scanAxisX
    : `${a.name}${labels.size === 1 ? ` ${[...labels][0]}` : ''} ${a.sym} (${a.unit})`;
  let cur = null;
  if (isDiatomic(st)) cur = bondLength(st.structure);
  else if (act && act.type === type && act.scan.coordinate && act.scan.q_current !== undefined && labels.size === 1) cur = act.scan.q_current;
  el.hint.textContent = isDiatomic(st) ? S.scanHint
    : L('点をクリックすると，その点の構造を 3D で表示します（「この構造を使う」で作業構造にできます）．凡例の名前をクリックすると，その曲線の結果を表示します．', 'Click a point to show its structure in 3D ("Use this structure" makes it the working structure). Click a name in the legend to show the results of that curve.');
  chart.setData(shown, { axis: view.axis, active: act ? act.id : null, rCurrent: cur, shown: shownQ(st), xLabel, currentLabel: isDiatomic(st) ? S.scanCurrentMarker : L('現在の値', 'Current value') });
  renderFit(act && act.type === type ? act : null);
  renderShowing(st);
}

/** x of the point shown in the viewer, or null. */
function shownQ(st) {
  if (typeof st.scanView === 'number') return st.scanView;
  if (view.picked && st.preview) {
    const f = findPoint(view.picked.id, view.picked.index);
    if (f) return pointQ(f.p);
  }
  return null;
}

function useButton(f, label) {
  const b = h('button', { class: 'btn btn-small btn-primary', type: 'button', 'data-use': 'scan-point', text: label || L('この構造を使う', 'Use this structure'),
    title: L('この点の構造を作業構造にします（原子は対称化しません）．エネルギー準位や振動の結果は消えます．走査の結果は残ります．', 'Makes the structure of this point the working structure (the atoms are not symmetrized). The energy level and vibration results are cleared. The scan results stay.') });
  b.disabled = jobRunning() || !f.p.coords;
  b.addEventListener('click', () => useGeometry(f.p.coords, { label: L(`走査 ${f.sc.id} の点 ${f.sc.points.indexOf(f.p) + 1}（${pointText(f.sc, f.p)}）`,
    `point ${f.sc.points.indexOf(f.p) + 1} of scan ${f.sc.id} (${pointText(f.sc, f.p)})`) }));
  return b;
}

function renderFit(act) {
  if (!act) {
    el.fit.hidden = true;
    return;
  }
  const f = act.fit || {};
  const sc = act.scan;
  const a = AXIS[act.type];
  let html = `<h3><span><i class="sw" style="background:${act.color}"></i>${esc(act.fit ? S.scanFitTitle : L('走査の結果', 'Scan result'))}: ${esc(act.label)}</span></h3>`;
  if (f.ok) {
    const kv = [
      [S.scanRe, `<b class="num">${esc(fmt(f.r_e, 4))} Å</b>`],
      [S.scanEmin, `<span class="num">${esc(fmt(f.e_min_ev, 6))} eV</span> <span class="sub num">${esc(fmt(f.e_min_ha, 8))} Hartree</span>`],
      [S.scanK, `<span class="num">${esc(fmt(f.k_ev_per_A2, 2))} eV/Å²</span>`],
      [S.scanFreq, `<span class="num">${esc(fmt(f.freq_cm, 0))} cm⁻¹</span>`],
    ];
    html += `<div class="kv">${kv.map(([k, v]) => `<div class="k">${safeHtml(k)}</div><div class="v">${v}</div>`).join('')}</div>`;
  }
  if (act.minimum && act.fit) {
    html += `<div class="sub" style="margin-top:4px">${esc(S.scanLowest)}: R = <span class="num">${esc(fmt(act.minimum.r, 3))} Å</span>${L('，', ', ')}E = <span class="num">${esc(fmt(act.minimum.e_tot_ev, 6))} eV</span></div>`;
  }
  if (!act.fit && sc) {
    const kv = [];
    if (sc.minimum) kv.push([L('最低点', 'Lowest point'), `<span class="num">${esc(a.sym)} = ${esc(fmt(sc.minimum.q, a.d))} ${esc(a.unit)}${L('，', ', ')}${energyText(sc.minimum.e_tot_ev)}</span>`]);
    if (sc.maximum) kv.push([L('最高点', 'Highest point'), `<span class="num">${esc(a.sym)} = ${esc(fmt(sc.maximum.q, a.d))} ${esc(a.unit)}${L('，', ', ')}${energyText(sc.maximum.e_tot_ev)}</span>`]);
    if (sc.barrier) kv.push([L('最高点 − 最低点', 'Highest − lowest point'), `<b class="num">${esc(fmt(sc.barrier.kjmol, 2))} kJ/mol</b> <span class="sub num">${esc(fmt(sc.barrier.ev, 4))} eV</span>`]);
    kv.push([L('方法', 'Method'), sc.mode === 'relaxed' ? L('緩和（ほかの座標は各点で構造緩和）', 'relaxed (the other coordinates are optimized at each point)') : L('固定（ほかの座標はそのまま）', 'rigid (the other coordinates do not change)')]);
    html += `<div class="kv">${kv.map(([k, v]) => `<div class="k">${safeHtml(k)}</div><div class="v">${v}</div>`).join('')}</div>`;
    if (sc.barrier && !sc.barrier.max_inside) html += `<div class="banner banner-info" style="margin-top:6px">${L('最高点が走査範囲の端にあります．山の頂上は範囲の外にあるかもしれません．',
      'The highest point is at the edge of the scanned range. The top of the barrier may lie outside the range.')}</div>`;
    if (sc.mode === 'rigid' && sc.barrier) html += `<div class="sub" style="margin-top:4px">${L('固定の走査ではほかの座標がゆるまないので，山は実際より高めに出ます．',
      'In a rigid scan the other coordinates do not relax, so the barrier comes out higher than it really is.')}</div>`;
  }
  if (f.note) html += `<div class="banner ${f.ok ? 'banner-info' : 'banner-warn'}" style="margin-top:6px">${esc(f.note)}</div>`;
  if (act.points.some((p) => p.converged === false)) html += `<div class="sub" style="margin-top:4px">${esc(act.fit ? S.scanNotConverged : L('白抜きの点は SCF または構造緩和が収束していません（最低点・最高点には使いません）．', 'At the open points the SCF or the geometry optimization did not converge (they are not used for the lowest and highest points).'))}</div>`;
  el.fit.innerHTML = html;
  if (!act.fit && sc && sc.maximum && sc.points[sc.maximum.index] && sc.points[sc.maximum.index].coords) {
    const row = h('div', { class: 'rx-buttons' },
      useButton({ sc, p: sc.points[sc.maximum.index] }, L('最高点の構造を使う', 'Use the highest point')),
      h('span', { class: 'sub', text: sc.mode === 'relaxed' ? L('緩和走査の最高点は，遷移状態の探索のよい出発点です．', 'The highest point of a relaxed scan is a good starting point for the transition-state search.') : '' }));
    el.fit.append(row);
  }
  el.fit.hidden = false;
}

function renderShowing(st) {
  if (!el.showing) return;
  el.showing.innerHTML = '';
  let f = view.picked ? findPoint(view.picked.id, view.picked.index) : null;
  const r = st.scanView;
  if (jobRunning()) {
    el.showing.hidden = true;
  } else if (r !== null && r !== undefined) {
    // 0.2.3 bond-length view (diatomic)
    el.showing.hidden = false;
    const back = h('button', { class: 'btn btn-small', type: 'button', text: S.scanBackToStructure });
    back.addEventListener('click', () => showBondLength(null));
    el.showing.append(h('span', { text: t('scanShowing', { r: fmt(r, 3) }) }), back);
    if (f && Math.abs(pointQ(f.p) - r) < 1e-9) el.showing.append(useButton(f));
  } else if (f && st.preview) {
    el.showing.hidden = false;
    const back = h('button', { class: 'btn btn-small', type: 'button', text: S.scanBackToStructure });
    back.addEventListener('click', () => { previewGeometry(null); view.picked = null; renderShowing(state); });
    el.showing.append(h('span', { text: L(`表示中: ${pointText(f.sc, f.p)}，E = ${fmt(f.p.e_tot_ev, 6)} eV`, `Showing: ${pointText(f.sc, f.p)}, E = ${fmt(f.p.e_tot_ev, 6)} eV`) }), back, useButton(f));
  } else {
    el.showing.hidden = true;
    f = null;
  }
  if (chart) chart.setShown(shownQ(st));
}

// ---------------- chart ----------------

class ScanChart {
  constructor(box, onPick) {
    this.box = box;
    this.onPick = onPick;
    this.svg = document.createElementNS(SVGNS, 'svg');
    this.svg.setAttribute('class', 'dos-svg');
    box.append(this.svg);
    this.ser = [];
    this.o = {};
    if (typeof ResizeObserver !== 'undefined') new ResizeObserver(() => this.render()).observe(box);
    else window.addEventListener('resize', () => this.render());
    this.svg.addEventListener('click', (e) => {
      const tg = e.target;
      if (tg && tg.classList && tg.classList.contains('hit') && this.onPick) this.onPick(tg.getAttribute('data-id'), Number(tg.getAttribute('data-i')));
    });
  }

  setData(ser, o) {
    this.ser = ser;
    this.o = o;
    this.render();
  }

  setShown(r) {
    this.o.shown = r;
    this.render();
  }

  render() {
    const W = Math.max(280, this.box.clientWidth);
    const H = Math.max(200, this.box.clientHeight);
    if (!this.box.clientWidth) return;
    const g = { l: 70, r: 14, t: 14, b: 44 };
    const pw = W - g.l - g.r;
    const ph = H - g.t - g.b;
    const rel = this.o.axis === 'min0';
    const ys = (x) => {
      const good = x.points.filter((p) => p.converged !== false);
      const base = rel ? (good.length ? Math.min(...good.map((p) => p.e_tot_ev)) : 0) : 0;
      return x.points.map((p, i) => ({ r: pointQ(p), e: p.e_tot_ev - base, conv: p.converged !== false, p, i }));
    };
    const data = this.ser.map((x) => ({ x, pts: ys(x) }));
    let r0 = Infinity;
    let r1 = -Infinity;
    let e0 = Infinity;
    let e1 = -Infinity;
    for (const { pts } of data) {
      for (const p of pts) {
        if (!isFinite(p.r) || !isFinite(p.e)) continue;
        r0 = Math.min(r0, p.r);
        r1 = Math.max(r1, p.r);
        e0 = Math.min(e0, p.e);
        e1 = Math.max(e1, p.e);
      }
    }
    const rc = this.o.rCurrent;
    if (typeof rc === 'number') { r0 = Math.min(r0, rc); r1 = Math.max(r1, rc); }
    // no point yet / one point / all equal (e.g. 「各曲線の最小を 0」 with one point): finite window
    const ty = this.ser.length ? this.ser[0].type : 'bond';
    [r0, r1] = safeRange(r0, r1, ty === 'bond' ? 0.1 : 5, ty === 'bond' ? [0.5, 2.5] : (ty === 'angle' ? [90, 180] : [0, 360]));
    [e0, e1] = safeRange(e0, e1, 1, [0, 1]);
    const rp = (r1 - r0) * 0.04;
    const ep = (e1 - e0) * 0.08;
    r0 -= rp; r1 += rp; e0 -= EN ? ep * 1.9 : ep; e1 += ep;   // English: room for the longer label under the lowest point
    const X = (r) => g.l + ((r - r0) / (r1 - r0)) * pw;
    const Y = (e) => g.t + (1 - (e - e0) / (e1 - e0)) * ph;
    const xt = niceTicks(r0, r1, Math.max(3, Math.round(pw / 70)));
    const yt = niceTicks(e0, e1, Math.max(3, Math.round(ph / 50)));
    const xd = Math.max(0, Math.min(3, -Math.floor(Math.log10(xt.step) + 1e-9)));
    const yd = Math.max(0, Math.min(4, -Math.floor(Math.log10(yt.step) + 1e-9)));
    // The English point labels are longer than the Japanese ones: keep them inside the plot.
    const labelX = (r) => (EN ? Math.max(g.l + 42, Math.min(g.l + pw - 42, X(r))) : X(r));
    let s = `<defs><clipPath id="scan-clip"><rect x="${g.l}" y="${g.t - 6}" width="${pw}" height="${ph + 12}"/></clipPath></defs>`;
    for (const v of xt.ticks) {
      const x = X(v);
      s += `<line x1="${x}" x2="${x}" y1="${g.t}" y2="${g.t + ph}" stroke="#EEF1F3"/>`;
      s += `<line x1="${x}" x2="${x}" y1="${g.t + ph}" y2="${g.t + ph + 4}" stroke="#7E8A95"/>`;
      s += `<text x="${x}" y="${g.t + ph + 17}" text-anchor="middle" font-size="12.5" fill="#3D4A55">${esc(fmt(v, xd))}</text>`;
    }
    for (const v of yt.ticks) {
      const y = Y(v);
      s += `<line x1="${g.l}" x2="${g.l + pw}" y1="${y}" y2="${y}" stroke="#EEF1F3"/>`;
      s += `<line x1="${g.l - 4}" x2="${g.l}" y1="${y}" y2="${y}" stroke="#7E8A95"/>`;
      s += `<text x="${g.l - 7}" y="${y + 4.3}" text-anchor="end" font-size="12" fill="#3D4A55">${esc(fmt(v, yd))}</text>`;
    }
    s += `<line x1="${g.l}" x2="${g.l}" y1="${g.t}" y2="${g.t + ph}" stroke="#7E8A95"/>`;
    s += `<line x1="${g.l}" x2="${g.l + pw}" y1="${g.t + ph}" y2="${g.t + ph}" stroke="#7E8A95"/>`;
    s += `<text x="${g.l + pw / 2}" y="${H - 8}" text-anchor="middle" font-size="12.5" fill="#66737F">${esc(this.o.xLabel || S.scanAxisX)}</text>`;
    s += `<text transform="translate(14 ${g.t + ph / 2}) rotate(-90)" text-anchor="middle" font-size="12.5" fill="#66737F">${esc(rel ? S.scanAxisYRel : S.scanAxisYAbs)}</text>`;
    s += `<g clip-path="url(#scan-clip)">`;
    if (typeof rc === 'number') {
      const x = X(rc);
      s += `<line x1="${x}" x2="${x}" y1="${g.t}" y2="${g.t + ph}" stroke="#04813F" stroke-width="1.3" stroke-dasharray="5 4"/>`;
      const flip = EN && x + 100 > g.l + pw;
      s += `<text x="${flip ? x - 4 : x + 4}" y="${g.t + 12}"${flip ? ' text-anchor="end"' : ''} font-size="11.5" font-weight="700" fill="#04813F">${esc(this.o.currentLabel || S.scanCurrentMarker)}</text>`;
    }
    const shown = this.o.shown;
    if (typeof shown === 'number') {
      const x = X(shown);
      s += `<line x1="${x}" x2="${x}" y1="${g.t}" y2="${g.t + ph}" stroke="#06A654" stroke-width="2" stroke-opacity="0.5"/>`;
    }
    for (const { x, pts } of data) {
      const good = pts.filter((p) => p.conv);
      const act = this.o.active === x.id;
      if (good.length > 1) {
        s += `<path d="${good.map((p, k) => `${k ? 'L' : 'M'}${X(p.r).toFixed(1)},${Y(p.e).toFixed(1)}`).join('')}" fill="none" stroke="${x.color}" stroke-width="${act ? 2.4 : 1.6}"${x.live ? ' stroke-dasharray="4 3"' : ''}/>`;
      }
      for (const p of pts) {
        const cx = X(p.r).toFixed(1);
        const cy = Y(p.e).toFixed(1);
        s += p.conv
          ? `<circle cx="${cx}" cy="${cy}" r="${act ? 4 : 3.2}" fill="${x.color}"/>`
          : `<circle cx="${cx}" cy="${cy}" r="${act ? 4 : 3.4}" fill="#ffffff" stroke="${x.color}" stroke-width="1.6"/>`;
        const a = AXIS[x.type || 'bond'];
        s += `<circle class="hit" cx="${cx}" cy="${cy}" r="8" fill="transparent" data-r="${p.r}" data-id="${esc(x.id)}" data-i="${p.i}" style="cursor:pointer"><title>${esc(a.sym)} = ${esc(fmt(p.r, a.d))} ${esc(a.unit)}${L('，', ', ')}E = ${esc(fmt(p.p.e_tot_ev, 6))} eV</title></circle>`;
      }
      const mins = x.minimum && !x.live ? pts.find((p) => Math.abs(p.r - pointQ(x.minimum)) < 1e-9 && p.conv) : null;
      if (mins) {
        s += `<circle cx="${X(mins.r).toFixed(1)}" cy="${Y(mins.e).toFixed(1)}" r="8" fill="none" stroke="${x.color}" stroke-width="2"/>`;
        if (act) s += `<text x="${labelX(mins.r).toFixed(1)}" y="${(Y(mins.e) + 22).toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="700" fill="${x.color}">${esc(S.scanLowest)}</text>`;
      }
      const mx = x.scan && x.scan.maximum && !x.live && !x.fit ? pts.find((p) => p.i === x.scan.maximum.index) : null;
      if (mx && act) {
        s += `<rect x="${(X(mx.r) - 7).toFixed(1)}" y="${(Y(mx.e) - 7).toFixed(1)}" width="14" height="14" fill="none" stroke="${x.color}" stroke-width="2"/>`;
        s += `<text x="${labelX(mx.r).toFixed(1)}" y="${(Y(mx.e) - 12).toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="700" fill="${x.color}">${L('最高点', 'Highest point')}</text>`;
      }
      if (act && x.fit && x.fit.ok && typeof x.fit.r_e === 'number') {
        const base = rel ? (good.length ? Math.min(...x.points.filter((p) => p.converged !== false).map((p) => p.e_tot_ev)) : 0) : 0;
        const fx = X(x.fit.r_e);
        const fy = Y(x.fit.e_min_ev - base);
        s += `<path d="M${fx - 6},${fy} L${fx},${fy - 6} L${fx + 6},${fy} L${fx},${fy + 6} Z" fill="#ffffff" stroke="${x.color}" stroke-width="1.8"/>`;
      }
    }
    s += '</g>';
    this.svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    this.svg.setAttribute('width', W);
    this.svg.setAttribute('height', H);
    this.svg.innerHTML = s;
  }
}

/** For the self-test. */
/** Off-screen SVG of the scan chart with one legend entry per curve (tells overlaid curves apart). */
export function scanFigure() {
  const items = (chart.ser || []).map((x) => ({ label: x.label, color: x.color, marker: true, dash: x.live ? '4 3' : '' }));
  return composeFigure([chart.svg], items);
}

export function scanDebug() {
  return { get chart() { return chart; }, view, pickPoint };
}
