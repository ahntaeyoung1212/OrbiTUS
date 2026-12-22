// Feature `orbdiagram` (OrbiTUS 0.3, stage SE): Walsh diagrams and orbital correlation diagrams.
// Advanced action 「ウォルシュ図・相関図」 (dialog) and result tab 「軌道の相関」: orbital energies
// followed along a structural path (job kind `orbpath`, docs: reports/SE_api.md).
import { S, L } from '../strings.js';
import { h, esc, fmt, HA_EV } from '../format.js';
import { api, ApiError } from '../api.js';
import { state, on, jobRunning, staleReason } from '../store.js';
import {
  runJob, exportFile, fmtDuration, sanitizeSettings, showCustomCube, previewGeometry, playGeometries, clearOrbital,
} from '../actions.js';
import { modal, showError } from '../ui.js';
import { Chart } from '../chart.js';
import { saveSvgFigure } from '../figure.js';
import { coordPicker } from '../coordpicker.js';
import {
  registerStrings, registerCss, registerResult, registerTab, registerAction, registerJob, methodLine,
} from '../registry.js';
import { buildWalshSvg, nearestTarget, visibleLines, isVirtual, isCore } from '../orbdiagram-chart.js';
// self-test steps: ./orbdiagram-selftest.js, loaded by index.js after this module (guarded)

const SVGNS = 'http://www.w3.org/2000/svg';
const COMMA = L('，', ', ');
const KJ_PER_EV = 96.48533212;

registerStrings({
  ja: {
    tabOrbpath: '軌道の相関',
    actOrbpath: 'ウォルシュ図・相関図',
    actOrbpathDesc: '構造を少しずつ変えながら軌道エネルギーを追いかけ，線でつないだ図を描きます．',
    odSingleAtom: '原子 1 個では構造を変えられません．',
    odEmpty: 'ウォルシュ図・相関図はまだありません．左の「発展」の「ウォルシュ図・相関図」から計算してください．',
    odDialogTitle: 'ウォルシュ図・相関図',
    odModeCoord: '座標を変える（ウォルシュ図）',
    odModeInterp: '2 つの構造を結ぶ（相関図）',
    odRun: '計算する',
  },
  en: {
    tabOrbpath: 'Orbital correlation',
    actOrbpath: 'Walsh / correlation diagram',
    actOrbpathDesc: 'Changes the structure in small steps, follows the orbital energies and draws them as connected lines.',
    odSingleAtom: 'The structure of a single atom cannot be changed.',
    odEmpty: 'There is no Walsh / correlation diagram yet. Calculate one with "Walsh / correlation diagram" under "Advanced" on the left.',
    odDialogTitle: 'Walsh / correlation diagram',
    odModeCoord: 'Change a coordinate (Walsh diagram)',
    odModeInterp: 'Connect two structures (correlation diagram)',
    odRun: 'Calculate',
  },
});
registerCss('css/orbdiagram.css');
registerResult('orbpath', null);

// ------------------------------------------------------------------ small API helpers

const TOKEN = (() => {
  const m = typeof document !== 'undefined' ? document.querySelector('meta[name="orbitus-token"]') : null;
  return m ? m.getAttribute('content') : '';
})();

async function getRoute(path, asText) {
  let r;
  try {
    r = await fetch(path, { headers: { 'X-ORBITUS-Token': TOKEN }, cache: 'no-store' });
  } catch (e) {
    throw new ApiError('network', S.networkError, String(e), 0);
  }
  if (!r.ok) {
    let code = `http_${r.status}`;
    let message = S.unknownError;
    let detail = `GET ${path}: HTTP ${r.status}`;
    try {
      const j = await r.json();
      if (j && j.error) ({ code, message } = j.error);
      if (j && j.error && j.error.detail) detail = j.error.detail;
    } catch (e) { /* not JSON */ }
    throw new ApiError(code, message, detail, r.status);
  }
  return asText ? r.text() : r.json();
}

// ------------------------------------------------------------------ number formats

function unitOf(res) { return (res && res.path && res.path.unit) || ''; }
function fmtX(res, x) {
  const u = unitOf(res);
  if (u === 'Å') return `${fmt(x, 3)} Å`;
  if (u === '°') return `${fmt(x, 1)}°`;
  return fmt(x, 3);
}
function groupHtml(name) {
  if (!name) return '';
  const nm = name === 'Dinfh' ? 'D∞h' : name === 'Cinfv' ? 'C∞v' : name;
  return nm.length > 1 ? `${esc(nm[0])}<sub>${esc(nm.slice(1))}</sub>` : esc(nm);
}

// =========================================================================== dialog

const last = { mode: 'coord', coordKind: 'internal', def: null, start: null, end: null, n: 19, nInterp: 15, nVirtual: 8, source: 'paste', text: '', sample: '', method: 'auto' };

function defaultRange(def, opts) {
  if (!def) return [null, null];
  const v = def.value;
  if (def.type === 'umbrella') return v < 89 ? [Math.min(60, Math.round(v)), 90] : [90, 120];
  if (def.type === 'angle') {
    const ax2 = opts && opts.ax2;
    if (ax2 && def.atoms[1] === ax2[1] && new Set(def.atoms).size === 3 && def.atoms.every((a) => ax2.includes(a))) return [90, 180];
    return [Math.max(10, Math.round(v - 30)), Math.min(180, Math.round(v + 30))];
  }
  if (def.type === 'bond') return [Number((0.8 * v).toFixed(2)), Number((1.6 * v).toFixed(2))];
  return [0, 180];
}

export async function openOrbpathDialog() {
  if (!state.structure || jobRunning()) return null;
  let opts;
  try {
    opts = await getRoute('/api/orbpath/options');
  } catch (e) {
    showError(e);
    return null;
  }
  const field = (name, attrs) => h('input', Object.assign({ 'data-field': name }, attrs));
  // ---- mode switch
  const modeSeg = h('div', { class: 'seg seg-small od-mode' });
  const modeBtns = {};
  for (const [m, label] of [['coord', S.odModeCoord], ['interp', S.odModeInterp]]) {
    const b = h('button', { type: 'button', text: label, 'data-mode': m });
    b.addEventListener('click', () => { last.mode = m; render(); updateEst(); });
    modeBtns[m] = b;
    modeSeg.append(b);
  }
  // ---- coordinate part
  const kindSeg = h('div', { class: 'seg seg-small od-kind' });
  const kindBtns = {};
  for (const [k, label] of [['internal', L('結合長・結合角・二面角', 'Bond length, angle, dihedral')], ['umbrella', L('傘の角度（AX₃）', 'Umbrella angle (AX₃)')]]) {
    const b = h('button', { type: 'button', text: label, 'data-coordkind': k });
    b.addEventListener('click', () => { last.coordKind = k; setDefaults(); render(); });
    kindBtns[k] = b;
    kindSeg.append(b);
  }
  if (!opts.ax3) last.coordKind = 'internal';
  kindSeg.hidden = !opts.ax3;
  const pickBox = h('div', { class: 'od-picker' });
  const umbBox = h('div', { class: 'od-umbrella sub' });
  if (opts.ax3) {
    const nm = (i) => `${state.structure.atoms[i].el}${i + 1}`;
    umbBox.innerHTML = L(`中心原子 <b>${esc(nm(opts.ax3[0]))}</b> と ${opts.ax3.slice(1).map((i) => `<b>${esc(nm(i))}</b>`).join('，')} の 3 個を，3 回軸のまわりにそろえて動かします．`
      + `角度は結合と 3 回軸のなす角（90° で平面）．現在の値 <b class="num">${esc(fmt(opts.umbrella_current, 1))}°</b>．`,
    `The three atoms ${opts.ax3.slice(1).map((i) => `<b>${esc(nm(i))}</b>`).join(', ')} around the central atom <b>${esc(nm(opts.ax3[0]))}</b> are moved together, symmetrically about the 3-fold axis. `
      + `The angle is the one between a bond and the 3-fold axis (planar at 90°). Current value: <b class="num">${esc(fmt(opts.umbrella_current, 1))}°</b>.`);
  }
  let pickerDef = null;
  let ready = false; // coordPicker calls onChange while it is being built
  const start = field('start', { type: 'number', step: 'any' });
  const end = field('end', { type: 'number', step: 'any' });
  const nPts = field('n_points', { type: 'number', step: '1', min: '3', max: '61' });
  const nVirt = field('n_virtual', { type: 'number', step: '1', min: '0', max: String(opts.n_virtual_max || 40), value: String(last.nVirtual) });
  const unitStart = h('span', { class: 'od-unit' });
  const unitEnd = h('span', { class: 'od-unit' });
  const coordGrid = h('div', { class: 'od-grid' },
    h('label', null, h('span', { class: 'lbl', text: L('始めの値', 'Start value') }), h('span', { class: 'od-inrow' }, start, unitStart)),
    h('label', null, h('span', { class: 'lbl', text: L('終わりの値', 'End value') }), h('span', { class: 'od-inrow' }, end, unitEnd)));
  const coordPart = h('div', { class: 'od-part' }, kindSeg, pickBox, umbBox, coordGrid);
  const picker = coordPicker(pickBox, {
    types: ['bond', 'angle', 'dihedral'],
    value: last.def || (opts.ax2 ? { type: 'angle', atoms: opts.ax2 } : null),
    onChange: (def) => {
      const changed = !pickerDef || !def || pickerDef.type !== def.type || pickerDef.atoms.join() !== def.atoms.join();
      pickerDef = def;
      if (!ready) return;
      if (changed && last.mode === 'coord' && last.coordKind === 'internal') setDefaults();
      render();
    },
  });
  pickerDef = picker.get();
  // ---- interpolation part
  const srcSeg = h('div', { class: 'seg seg-small od-src' });
  const srcBtns = {};
  for (const [k, label] of [['paste', L('貼り付け（XYZ）', 'Paste (XYZ)')], ['file', L('ファイル', 'File')], ['sample', L('サンプル分子', 'Sample molecules')]]) {
    const b = h('button', { type: 'button', text: label, 'data-source': k });
    b.addEventListener('click', () => { last.source = k; render(); });
    srcBtns[k] = b;
    srcSeg.append(b);
  }
  const area = h('textarea', { class: 'od-xyz', rows: '7', spellcheck: 'false', placeholder: `${state.structure.natoms}\n${L('コメント', 'comment')}\n${state.structure.atoms.map((a) => `${a.el}  x  y  z`).slice(0, 3).join('\n')}\n…` });
  area.value = last.text;
  area.addEventListener('input', () => { last.text = area.value; });
  const fileIn = h('input', { type: 'file', accept: '.xyz,.sdf,.mol,.txt' });
  const fileInfo = h('div', { class: 'sub' });
  let fileText = null;
  let fileName = '';
  fileIn.addEventListener('change', () => {
    const f = fileIn.files && fileIn.files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { fileText = String(rd.result || ''); fileName = f.name; fileInfo.textContent = L(`${f.name} を読み込みました．`, `${f.name} was loaded.`); };
    rd.readAsText(f);
  });
  const sampleSel = h('select', { 'data-field': 'sample' });
  sampleSel.innerHTML = (opts.targets || []).map((x) => `<option value="${esc(x.id)}">${esc(x.label)}${L('（', ' (')}${x.formula_html}${L('）', ')')}</option>`).join('')
    || `<option value="">${L('（同じ原子を同じ順に並べたサンプルはありません）', '(no sample has the same atoms in the same order)')}</option>`;
  if (last.sample) sampleSel.value = last.sample;
  sampleSel.addEventListener('change', () => { last.sample = sampleSel.value; });
  const methodSel = h('select', { 'data-field': 'method' });
  methodSel.innerHTML = `<option value="auto">${L('自動（中心原子があればそのまわりで，結合長を保つ）', 'Automatic (about the central atom if there is one, keeping the bond lengths)')}</option>`
    + `<option value="cartesian">${L('直交座標で直線的に', 'Linear in Cartesian coordinates')}</option>`;
  methodSel.value = last.method;
  methodSel.addEventListener('change', () => { last.method = methodSel.value; });
  const pasteBox = h('div', null, area);
  const fileBox = h('div', null, fileIn, fileInfo);
  const sampleBox = h('div', null, sampleSel);
  const interpPart = h('div', { class: 'od-part' },
    h('p', { class: 'sub', text: L('作業中の構造（左端）から 2 つ目の構造（右端）まで，あいだの構造を補間でつくります．2 つ目の構造は，同じ原子を同じ順番で並べてください．向きと位置は自動でそろえます．', 'The structures between the working structure (left end) and the second structure (right end) are made by interpolation. The second structure must have the same atoms in the same order. Its orientation and position are matched automatically.') }),
    srcSeg, pasteBox, fileBox, sampleBox,
    h('label', { class: 'od-method' }, h('span', { class: 'lbl', text: L('あいだの構造のつくり方', 'How to make the structures in between') }), methodSel));
  // ---- common part
  const common = h('div', { class: 'od-grid' },
    h('label', null, h('span', { class: 'lbl', text: L('点の数', 'Number of points') }), nPts),
    h('label', null, h('span', { class: 'lbl', text: L('追いかける空軌道の数', 'Virtual orbitals to follow') }), nVirt));
  const est = h('div', { class: 'estimate', text: S.estimating });
  const err = h('div', { class: 'banner banner-bad', hidden: true });
  const corrNote = h('div', { class: 'sub od-corrnote', hidden: !['mp2', 'ccsd', 'ccsd_t'].includes(state.settings.theory), text: L('相関法（MP2 / CCSD）を選んでいますが，この図は HF の軌道とエネルギーで描きます．', 'A correlated method (MP2 / CCSD) is selected, but this diagram is drawn with the HF orbitals and energies.') });
  const body = h('div', { class: 'scan-dialog od-dialog' },
    h('p', { class: 'sub', text: L('構造を少しずつ変えて各点で SCF を計算し，となりの点どうしの軌道の重なりで線をつなぎます．線の色は経路全体に共通な点群の既約表現，両端のラベルはそれぞれの構造の点群の既約表現です．', 'Changes the structure in small steps, runs an SCF at each point and connects the lines by the overlap of the orbitals of neighboring points. The line color shows the irreducible representation in the point group common to the whole path; the labels at the two ends are irreducible representations in the point groups of those structures.') }),
    modeSeg, coordPart, interpPart, common, corrNote, err, est);

  function setDefaults() {
    const def = last.coordKind === 'umbrella' && opts.ax3
      ? { type: 'umbrella', atoms: opts.ax3, value: opts.umbrella_current } : pickerDef;
    const [a, b] = defaultRange(def, opts);
    if (a !== null) { start.value = String(a); end.value = String(b); }
    const u = def ? (def.type === 'bond' ? 'Å' : '°') : '';
    unitStart.textContent = u;
    unitEnd.textContent = u;
  }
  function render() {
    for (const [m, b] of Object.entries(modeBtns)) b.classList.toggle('on', last.mode === m);
    for (const [k, b] of Object.entries(kindBtns)) b.classList.toggle('on', last.coordKind === k);
    for (const [k, b] of Object.entries(srcBtns)) b.classList.toggle('on', last.source === k);
    coordPart.hidden = last.mode !== 'coord';
    interpPart.hidden = last.mode !== 'interp';
    pickBox.hidden = last.coordKind !== 'internal';
    umbBox.hidden = last.coordKind !== 'umbrella';
    pasteBox.hidden = last.source !== 'paste';
    fileBox.hidden = last.source !== 'file';
    sampleBox.hidden = last.source !== 'sample';
    nPts.value = String(last.mode === 'coord' ? last.n : last.nInterp);
  }
  nPts.addEventListener('input', () => {
    const v = parseInt(nPts.value, 10);
    if (last.mode === 'coord') last.n = v; else last.nInterp = v;
    updateEst();
  });
  nVirt.addEventListener('input', () => { last.nVirtual = parseInt(nVirt.value, 10); });
  if (last.start !== null && last.def && pickerDef && last.def.type === pickerDef.type) {
    start.value = String(last.start);
    end.value = String(last.end);
    const u = pickerDef.type === 'bond' ? 'Å' : '°';
    unitStart.textContent = u;
    unitEnd.textContent = u;
  } else setDefaults();
  ready = true;
  render();

  function read() {
    const num = (el) => parseFloat(String(el.value).replace('−', '-'));
    const n = parseInt(nPts.value, 10);
    const nv = parseInt(nVirt.value, 10);
    if (!(n >= 3 && n <= 61)) return { error: L('点の数は 3 から 61 の間にしてください．', 'The number of points must be between 3 and 61.') };
    if (!(nv >= 0 && nv <= (opts.n_virtual_max || 40))) return { error: L(`空軌道の数は 0 から ${opts.n_virtual_max || 40} の間にしてください．`, `The number of virtual orbitals must be between 0 and ${opts.n_virtual_max || 40}.`) };
    if (last.mode === 'coord') {
      const a = num(start);
      const b = num(end);
      if (!isFinite(a) || !isFinite(b) || a === b) return { error: L('始めと終わりの値を，違う数値で入れてください．', 'Enter two different numbers for the start and the end value.') };
      if (last.coordKind === 'umbrella') {
        return { o: { kind: 'coordinate', type: 'umbrella', atoms: opts.ax3, start: a, end: b, n_points: n, n_virtual: nv } };
      }
      if (!pickerDef) return { error: L('変える座標を選んでください．', 'Choose the coordinate to change.') };
      return { o: { kind: 'coordinate', type: pickerDef.type, atoms: pickerDef.atoms, start: a, end: b, n_points: n, n_virtual: nv } };
    }
    const o = { kind: 'interpolate', method: methodSel.value, n_points: n, n_virtual: nv };
    if (last.source === 'paste') {
      if (!area.value.trim()) return { error: L('2 つ目の構造の XYZ を貼り付けてください．', 'Paste the XYZ text of the second structure.') };
      o.target_text = area.value;
    } else if (last.source === 'file') {
      if (!fileText) return { error: L('2 つ目の構造のファイルを選んでください．', 'Choose the file of the second structure.') };
      o.target_text = fileText;
      o.target_filename = fileName;
    } else {
      if (!sampleSel.value) return { error: L('使えるサンプル分子がありません．貼り付けかファイルで指定してください．', 'There is no sample molecule that fits. Paste the structure or choose a file.') };
      o.target_example = sampleSel.value;
    }
    return { o };
  }
  let estSeq = 0;
  let lastEst = null;
  async function updateEst() {
    const n = parseInt(nPts.value, 10);
    if (!(n >= 3 && n <= 61)) return;
    const my = ++estSeq;
    try {
      const e = await api.estimate(sanitizeSettings(Object.assign({}, state.settings)), { orbpath: { n_points: n } });
      if (my !== estSeq) return;
      lastEst = e;
      if (!e.ok) { est.className = 'estimate bad'; est.textContent = e.message || S.unknownError; return; }
      const sec = e.seconds && typeof e.seconds.orbpath === 'number' ? fmtDuration(e.seconds.orbpath) : '–';
      est.className = `estimate${e.cost && e.cost.orbpath === 'heavy' ? ' heavy' : ''}`;
      est.innerHTML = `<b>${esc(L(`SCF ${n} 回（点が追加されることがあります）: ${sec}`, `${n} SCF calculations (points may be added): ${sec}`))}</b>`;
    } catch (ex) {
      if (my !== estSeq) return;
      est.className = 'estimate bad';
      est.textContent = ex.message;
    }
  }
  updateEst();
  const m = modal({
    title: S.odDialogTitle,
    body,
    size: 'medium',
    onClose: () => picker.destroy(),
    buttons: [
      { label: S.cancel, value: null },
      {
        label: S.odRun,
        kind: 'primary',
        onClick: (close) => {
          const r = read();
          err.hidden = !r.error;
          if (r.error) { err.textContent = r.error; return; }
          if (lastEst && lastEst.ok === false) return;
          if (last.mode === 'coord') {
            last.def = pickerDef;
            last.start = r.o.start;
            last.end = r.o.end;
          }
          close(true);
          runJob('orbpath', r.o, { confirmed: true });
        },
      },
    ],
  });
  return m;
}

// ============================================================================ tab

const view = { channel: null, valence: true, nVirtual: 4, cursor: null, sel: null, showSum: false };
let el = {};
let chartE = null;
let stopPlay = null;
let lastModel = null;
let lastResId = null;

function initTab(page) {
  const empty = h('div', { class: 'empty-state', text: S.odEmpty });
  const stale = h('div', { class: 'banner banner-info', hidden: true });
  const head = h('div', { class: 'od-head' });
  // controls
  const valSeg = h('div', { class: 'seg seg-small' });
  const valBtns = [[true, L('価電子付近', 'Valence')], [false, L('すべて', 'All')]].map(([v, l]) => {
    const b = h('button', { type: 'button', text: l });
    b.addEventListener('click', () => { view.valence = v; renderAll(); });
    valSeg.append(b);
    return [v, b];
  });
  const virtSel = h('select', { class: 'od-virt', 'aria-label': L('空軌道の数', 'Number of virtual orbitals') });
  virtSel.addEventListener('change', () => { view.nVirtual = parseInt(virtSel.value, 10); renderAll(); });
  const chSeg = h('div', { class: 'seg seg-small' });
  const bFig = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
  const bCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
  const bXyz = h('button', { class: 'btn btn-small', type: 'button', text: L('構造を XYZ で保存', 'Save XYZ') });
  bFig.addEventListener('click', () => saveSvgFigure(figureSvg(), 'orbital_path'));
  bCsv.addEventListener('click', () => exportFile({ what: 'orbpath_csv' }));
  bXyz.addEventListener('click', () => exportFile({ what: 'orbpath_xyz' }));
  const tools = h('div', { class: 'ctl-row' }, valSeg, h('label', { class: 'od-virt-lbl' }, h('span', { text: L('空軌道', 'Virtual') }), virtSel), chSeg,
    h('span', { class: 'spacer' }), bFig, bCsv, bXyz);
  const box = h('div', { class: 'diagram-box od-box' });
  const svg = document.createElementNS(SVGNS, 'svg');
  svg.setAttribute('class', 'od-svg');
  const tip = h('div', { class: 'tooltip', hidden: true });
  box.append(svg, tip);
  // slider along the path
  const slider = h('input', { type: 'range', min: '0', max: '1', step: '1', value: '0', class: 'od-slider', 'aria-label': L('経路上の位置', 'Position on the path') });
  const sliderTxt = h('span', { class: 'od-slider-txt num' });
  const bPlay = h('button', { class: 'btn btn-small', type: 'button', text: L('▶ 動かす', '▶ Play') });
  const bBack = h('button', { class: 'btn btn-small btn-ghost', type: 'button', text: L('作業中の構造に戻す', 'Back to working structure') });
  const sliderRow = h('div', { class: 'ctl-row od-slider-row' }, h('span', { class: 'lbl', text: L('経路上の位置', 'Position on the path') }), slider, sliderTxt, bPlay, bBack);
  const hint = h('div', { class: 'hint dos-hint', text: L('線の上をクリックすると，その点の構造でその軌道を 3D 表示に出します．スライダーで構造を経路に沿って動かせます．', 'Click a line to show that orbital in 3D at the structure of that point. The slider moves the structure along the path.') });
  // energies
  const sumChk = h('input', { type: 'checkbox' });
  sumChk.addEventListener('change', () => { view.showSum = sumChk.checked; renderEnergy(); });
  const bFigE = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
  bFigE.addEventListener('click', () => { if (chartE) saveSvgFigure(chartE.toSvg(), 'orbital_path_energy', { drop: '.hit' }); });
  const eHead = h('div', { class: 'ctl-row od-ehead' }, h('b', { text: L('全エネルギー', 'Total energy') }),
    h('label', { class: 'od-chk' }, sumChk, h('span', { text: L('占有軌道エネルギーの和も表示（ウォルシュ則）', 'Also show the sum of the occupied orbital energies (Walsh rule)') })), h('span', { class: 'spacer' }), bFigE);
  const eBox = h('div', { class: 'diagram-box od-ebox' });
  const walshTxt = h('div', { class: 'sub od-walsh' });
  const text = h('div', { class: 'card od-text' });
  const corr = h('div', { class: 'card od-corr', hidden: true });
  const content = h('div', { class: 'dos-content od-content' }, stale, head, tools, box, sliderRow, hint, text, corr, eHead, eBox, walshTxt);
  page.append(empty, content);
  el = { empty, content, stale, head, valBtns, virtSel, chSeg, box, svg, tip, slider, sliderTxt, bPlay, bBack, text, corr, eBox, walshTxt, sumChk };
  chartE = new Chart(eBox, { xLabel: '', yLabel: L('相対エネルギー (kJ/mol)', 'Relative energy (kJ/mol)'), onPick: (id, i) => setCursor(i, true) });
  // interactions
  svg.addEventListener('click', (e) => {
    if (!lastModel) return;
    const p = local(e);
    const hit = nearestTarget(lastModel.targets, p.px, p.py, 10);
    if (hit) selectOrbital(hit.line, hit.point);
  });
  svg.addEventListener('mousemove', (e) => hover(e));
  svg.addEventListener('mouseleave', () => { tip.hidden = true; });
  slider.addEventListener('input', () => setCursor(parseInt(slider.value, 10), true));
  slider.addEventListener('change', () => {
    const res = state.results.orbpath;
    if (view.sel && res) selectOrbital(view.sel.line, parseInt(slider.value, 10));
  });
  bPlay.addEventListener('click', play);
  bBack.addEventListener('click', () => { stopPlaying(); if (state.orbital && state.orbital.custom) clearOrbital(); previewGeometry(null); view.cursor = null; renderAll(); });
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(() => renderDiagram()).observe(box);
  on(['results', 'structure', 'settings', 'tab'], () => renderAll());
  on(['preview', 'orbital'], () => {
    // another display took the viewer: forget the path position shown
    if (!state.preview && view.cursor !== null && !(state.orbital && String(state.orbital.custom || '').startsWith('orbpath:'))) {
      view.cursor = null;
      renderDiagram();
      renderSliderText();
    }
  });
  renderAll();
}

function local(e) {
  const r = el.svg.getBoundingClientRect();
  const k = r.width ? (Number(el.svg.getAttribute('width')) || r.width) / r.width : 1;
  return { px: (e.clientX - r.left) * k, py: (e.clientY - r.top) * k };
}

function hover(e) {
  const res = state.results.orbpath;
  if (!lastModel || !res) return;
  const p = local(e);
  const hit = nearestTarget(lastModel.targets, p.px, p.py, 10);
  if (!hit) { el.tip.hidden = true; el.svg.style.cursor = ''; return; }
  el.svg.style.cursor = 'pointer';
  const l = res.lines.find((q) => q.id === hit.line);
  const pt = res.points[hit.point];
  const lab = l.labels[hit.point] || `MO ${l.mo_index[hit.point]}`;
  const brk = (res.broken || []).some((b) => b.index === hit.point && b.ids.includes(l.id));
  el.tip.innerHTML = `<div class="tip-title">${esc(lab)}${L(`（線 ${esc(l.label_start || '?')} → ${esc(l.label_end || '?')}，経路の既約表現 ${l.irrep_path_html || '–'}）`,
    ` (line ${esc(l.label_start || '?')} → ${esc(l.label_end || '?')}, irrep of the path ${l.irrep_path_html || '–'})`)}</div>`
    + `<div class="num">${[esc(fmtX(res, pt.x)), groupHtml(pt.point_group), `ε = ${esc(fmt(l.energies_ev[hit.point], 3))} eV`,
      `${L('占有数', 'occupation number')} ${esc(fmt(l.occ[hit.point], 0))}`].join(COMMA)}</div>`
    + (brk ? `<div class="od-tip-warn">${L('▲ この点では SCF の解が対称性を破っています（同じラベルの軌道が縮退していません）．',
      '▲ At this point the SCF solution breaks the symmetry (orbitals with the same label are not degenerate).')}</div>` : '');
  el.tip.hidden = false;
  const W = el.box.clientWidth;
  const tw = el.tip.offsetWidth;
  el.tip.style.left = `${Math.max(2, p.px + 14 + tw > W - 4 ? p.px - tw - 14 : p.px + 14)}px`;
  el.tip.style.top = `${Math.max(2, p.py + 12)}px`;
}

async function selectOrbital(lineId, point) {
  const res = state.results.orbpath;
  if (!res) return;
  const l = res.lines.find((q) => q.id === lineId);
  if (!l) return;
  stopPlaying();
  view.sel = { line: lineId, point };
  view.cursor = point;
  renderDiagram();
  renderSliderText();
  const pt = res.points[point];
  const lab = l.labels[point] || `MO ${l.mo_index[point]}`;
  await showCustomCube({
    key: `orbpath:${res.id}:${lineId}:${point}`,
    title: `${lab}${L('（', ' (')}${fmtX(res, pt.x)}${COMMA}${pt.point_group === 'Dinfh' ? 'D∞h' : pt.point_group === 'Cinfv' ? 'C∞v' : pt.point_group}${L('）', ')')}`,
    subtitle: `ε = ${fmt(l.energies_ev[point], 3)} eV${COMMA}${L('線', 'line')} ${l.label_start || '?'} → ${l.label_end || '?'}`,
    load: () => getRoute(`/api/orbpath/cube?point=${point}&line=${encodeURIComponent(lineId)}&points=60`, true),
    coords: pt.coords,
  });
}

function setCursor(i, preview) {
  const res = state.results.orbpath;
  if (!res || !(i >= 0 && i < res.points.length)) return;
  stopPlaying();
  view.cursor = i;
  el.slider.value = String(i);
  if (preview) {
    const pt = res.points[i];
    previewGeometry(pt.coords, { label: L(`経路の点 ${i + 1}/${res.points.length}: ${fmtX(res, pt.x)}（${pt.point_group}）`,
      `Path point ${i + 1}/${res.points.length}: ${fmtX(res, pt.x)} (${pt.point_group})`) });
  }
  renderDiagram();
  renderSliderText();
  renderEnergyCursor();
}

function stopPlaying() {
  if (stopPlay) { const f = stopPlay; stopPlay = null; f(); }
}

function play() {
  const res = state.results.orbpath;
  if (!res) return;
  stopPlaying();
  const frames = res.points.map((p) => p.coords);
  stopPlay = playGeometries(frames, {
    fps: 6,
    label: L('経路に沿って構造を動かしています', 'Moving the structure along the path'),
    onFrame: (i) => {
      view.cursor = i;
      el.slider.value = String(i);
      renderDiagram();
      renderSliderText();
      renderEnergyCursor();
    },
  });
}

function renderSliderText() {
  const res = state.results.orbpath;
  if (!res || view.cursor === null) { el.sliderTxt.innerHTML = L('（作業中の構造を表示中）', '(showing the working structure)'); return; }
  const pt = res.points[view.cursor];
  el.sliderTxt.innerHTML = [esc(fmtX(res, pt.x)), groupHtml(pt.point_group), `ΔE = ${esc(fmt(pt.e_rel_kjmol, 1))} kJ/mol${pt.inserted ? L('（追加した点）', ' (added point)') : ''}`].join(COMMA);
}

function model(res, W, H, interactive) {
  return buildWalshSvg({
    res, W, H, view: { channel: view.channel, valence: view.valence, nVirtual: view.nVirtual },
    cursor: interactive ? view.cursor : null, selection: interactive ? view.sel : null, clipId: interactive ? 'od-clip' : 'od-clip-fig',
  });
}

function renderDiagram() {
  const res = state.results.orbpath;
  if (!res || !el.box) return;
  const W = el.box.clientWidth;
  if (!W) return; // hidden tab: drawn when shown (ResizeObserver)
  // the height of the style sheet, or more when the names of many orbitals need it
  const css = el.box.style.minHeight;
  el.box.style.minHeight = '';
  const H = el.box.clientHeight;
  const mdl = model(res, W, H, true);
  const need = mdl.g.H > H ? `${mdl.g.H + el.box.offsetHeight - H}px` : '';
  el.box.style.minHeight = need;
  if (need !== css && el.box.clientWidth !== W) { renderDiagram(); return; } // a scroll bar appeared
  lastModel = mdl;
  el.svg.setAttribute('viewBox', `0 0 ${mdl.g.W} ${mdl.g.H}`);
  el.svg.setAttribute('width', mdl.g.W);
  el.svg.setAttribute('height', mdl.g.H);
  el.svg.innerHTML = mdl.svg;
}

/** Off-screen <svg> of the diagram for 「図を保存」 (removed again after 3 s). */
export function figureSvg() {
  const res = state.results.orbpath;
  if (!res) return null;
  const W = Math.max(640, el.box ? el.box.clientWidth : 720);
  const H = Math.max(420, el.box ? el.box.clientHeight : 460);
  const mdl = model(res, W, H, false);
  const out = document.createElementNS(SVGNS, 'svg');
  out.setAttribute('width', String(mdl.g.W));
  out.setAttribute('height', String(mdl.g.H));
  out.setAttribute('viewBox', `0 0 ${mdl.g.W} ${mdl.g.H}`);
  out.innerHTML = mdl.svg;
  out.style.position = 'absolute';
  out.style.left = '-99999px';
  out.style.top = '0';
  document.body.append(out);
  setTimeout(() => { if (out.parentNode) out.parentNode.removeChild(out); }, 3000);
  return out;
}

function renderEnergy() {
  const res = state.results.orbpath;
  if (!res || !chartE) return;
  const xs = res.points.map((p) => p.x);
  const ser = [{ id: 'etot', type: 'markers', connect: true, x: xs, y: res.points.map((p) => p.e_rel_kjmol), color: '#15202B', label: L('全エネルギー（最小を 0）', 'Total energy (minimum = 0)'), pickable: true }];
  if (view.showSum) {
    const s = res.points.map((p) => p.sum_occ_ev);
    const m = Math.min(...s);
    ser.push({ id: 'sum', type: 'markers', connect: true, x: xs, y: s.map((v) => (v - m) * KJ_PER_EV), color: '#D1342F', dash: '5 4', label: L('占有軌道エネルギーの和（最小を 0）', 'Sum of occupied orbital energies (minimum = 0)'), pickable: true });
  }
  chartE.setOptions({ xLabel: res.path.label || '' });
  chartE.setSeries(ser);
  renderEnergyCursor();
  const w = res.walsh;
  const agree = Math.abs(w.x_min_e_tot - w.x_min_sum_occ) < 1e-9;
  const xs0 = res.path.x;
  const edge = (x) => (Math.abs(x - xs0[0]) < 1e-9 || Math.abs(x - xs0[xs0.length - 1]) < 1e-9 ? L('（範囲の端．範囲の外にもっと低い所があるかもしれません）', ' (edge of the range; the energy may be lower outside the range)') : '');
  el.walshTxt.innerHTML = L(`全エネルギーがいちばん低いのは <b>${esc(fmtX(res, w.x_min_e_tot))}</b>${edge(w.x_min_e_tot)}，占有軌道エネルギーの和がいちばん低いのは <b>${esc(fmtX(res, w.x_min_sum_occ))}</b>${edge(w.x_min_sum_occ)} です．`,
    `The total energy is lowest at <b>${esc(fmtX(res, w.x_min_e_tot))}</b>${edge(w.x_min_e_tot)}, the sum of the occupied orbital energies at <b>${esc(fmtX(res, w.x_min_sum_occ))}</b>${edge(w.x_min_sum_occ)}. `)
    + (agree ? L('今回は 2 つの最小の位置が一致しています．', 'Here the two minima are at the same position. ') : L('今回は 2 つの最小の位置がずれています．', 'Here the two minima are at different positions. '))
    + L('ウォルシュ則（占有軌道エネルギーの和の変化で分子の形を予想する）は定性的な目安で，核どうしの反発や電子どうしの反発を正しく数えていないため，形の傾向（曲がるか直線か）は当たっても，角度の値までは当たりません．',
      'The Walsh rule (predicting the shape of a molecule from the change of the sum of the occupied orbital energies) is a qualitative guide. It does not count the repulsion between the nuclei and between the electrons correctly, so it can give the trend of the shape (bent or linear) but not the value of the angle.');
}

function renderEnergyCursor() {
  const res = state.results.orbpath;
  if (!res || !chartE) return;
  chartE.setVerticalLines(view.cursor === null ? [] : [{ x: res.points[view.cursor].x, label: '' }]);
}

function renderText(res) {
  const notes = (res.notes || []).map((n) => `<li>${esc(n)}</li>`).join('');
  const ov = res.min_overlap2 && res.min_overlap2.length ? Math.min(...res.min_overlap2) : null;
  el.text.innerHTML = `<h3>${L('線の動き', 'How the lines move')}</h3><ul class="od-list">${(res.summary || []).map((s) => `<li>${esc(s)}</li>`).join('')}</ul>`
    + L(`<div class="sub">となりの点どうしの軌道の重なり（2 乗）の最小値: <span class="num">${ov === null ? '–' : esc(fmt(ov, 3))}</span>（1 に近いほど線のつなぎ方が確か）．`
    + `点の数 ${res.points.length}${res.inserted ? `（うち追加 ${res.inserted}）` : ''}，計算時間 ${esc(fmtDuration(res.timing_s))}．</div>`,
    `<div class="sub">Smallest squared overlap between orbitals of neighboring points: <span class="num">${ov === null ? '–' : esc(fmt(ov, 3))}</span> (the closer to 1, the more reliable the connection of the lines). `
    + `${res.points.length} points${res.inserted ? ` (${res.inserted} of them added)` : ''}, calculation time ${esc(fmtDuration(res.timing_s))}.</div>`)
    + (notes ? `<ul class="od-notes">${notes}</ul>` : '');
  const cs = res.correlation || [];
  el.corr.hidden = !cs.length;
  if (!cs.length) return;
  let s = `<h3>${L('既約表現の対応（相関）', 'Correlation of the irreducible representations')}</h3>`;
  for (const c of cs) {
    const side = c.end === 'start' ? L('左端', 'Left end') : L('右端', 'Right end');
    s += `<div class="od-corr-head">${side}${L('の', ':')} ${c.group_html} → ${L('経路の点群', 'path group')} ${c.path_group_html}</div><table class="od-corr-table"><tbody>`;
    for (const r of c.rows) {
      s += `<tr><td>${r.irrep_html}</td><td>→</td><td>${r.path_html}</td><td class="sub">${esc(r.sets.join(COMMA))}${r.consistent ? '' : L('（線によって違う）', ' (differs from line to line)')}</td></tr>`;
    }
    s += '</tbody></table>';
    if (c.crystod) {
      s += c.crystod.matching.length
        ? L(`<div class="sub">CrystOD の相関表（${esc(c.crystod.columns[c.crystod.matching[0]])}）と一致します${c.crystod.columns.length > 1 ? `（相関表には向きの違う列が ${c.crystod.columns.length} 個あります）` : ''}．</div>`,
          `<div class="sub">Agrees with the correlation table of CrystOD (${esc(c.crystod.columns[c.crystod.matching[0]])})${c.crystod.columns.length > 1 ? ` (the table has ${c.crystod.columns.length} columns for different orientations)` : ''}.</div>`)
        : `<div class="sub">${L('CrystOD の相関表のどの列とも一致しませんでした（見つからなかった既約表現があるか，線のつなぎ方に問題があります）．',
          'Agrees with no column of the correlation table of CrystOD (some irreducible representations were not found, or the lines are connected incorrectly).')}</div>`;
    }
  }
  el.corr.innerHTML = s;
}

function renderAll() {
  if (!el.content) return;
  const res = state.results.orbpath;
  el.empty.hidden = !!res;
  el.content.hidden = !res;
  if (!res) { lastModel = null; return; }
  if (res.id !== lastResId) {
    lastResId = res.id;
    view.cursor = null;
    view.sel = null;
    view.channel = res.channels[0];
    const nv = res.lines.filter((l) => l.channel === res.channels[0] && isVirtual(l)).length;
    view.nVirtual = Math.min(4, nv);
  }
  // stale: the result carries its own geometries, so a new working geometry is only a note
  const why = staleReason(res);
  el.stale.hidden = !why;
  el.stale.className = why === 'settings' ? 'banner banner-warn' : 'banner banner-info';
  el.stale.textContent = why === 'settings' ? L('計算したあとで設定が変わりました．今の設定の図にするには再計算してください．', 'The settings have changed since this calculation. Run the calculation again to get the diagram for the current settings.')
    : why === 'structure' ? L('この図は，以前の作業構造から始めた経路で計算したものです（図の中の構造はそのまま使えます）．', 'This diagram was calculated along a path that starts from an earlier working structure (the structures in the diagram can still be used).') : '';
  const corr = ['mp2', 'ccsd', 'ccsd_t'].includes(res.settings.theory) ? L('（HF の軌道）', ' (HF orbitals)') : '';
  el.head.innerHTML = `<b>${groupHtml(res.start_group)} → ${groupHtml(res.path_group)} → ${groupHtml(res.end_group)}</b>`
    + `<span class="sub">${L('　', ' ')}${esc(methodLine(res))}${corr}${COMMA}${esc(res.path.label)}${COMMA}${esc(fmtX(res, res.path.x[0]))} → ${esc(fmtX(res, res.path.x[res.path.x.length - 1]))}</span>`;
  for (const [v, b] of el.valBtns) b.classList.toggle('on', view.valence === v);
  const nv = res.lines.filter((l) => l.channel === view.channel && isVirtual(l)).length;
  el.virtSel.innerHTML = Array.from({ length: nv + 1 }, (_, k) => `<option value="${k}"${k === view.nVirtual ? ' selected' : ''}>${k}${L(' 本', '')}</option>`).join('');
  el.chSeg.innerHTML = '';
  el.chSeg.hidden = res.channels.length < 2;
  for (const c of res.channels) {
    const b = h('button', { type: 'button', text: c === 'alpha' ? L('α スピン', 'α spin') : c === 'beta' ? L('β スピン', 'β spin') : c, class: view.channel === c ? 'on' : '' });
    b.addEventListener('click', () => { view.channel = c; renderAll(); });
    el.chSeg.append(b);
  }
  el.slider.max = String(res.points.length - 1);
  if (view.cursor !== null) el.slider.value = String(view.cursor);
  renderDiagram();
  renderSliderText();
  renderText(res);
  renderEnergy();
}

// ======================================================================= registrations

registerTab({
  id: 'orbpath', label: S.tabOrbpath, order: 160, init: initTab, visible: (st) => !!st.results.orbpath,
});

registerAction({
  id: 'orbpath', kind: 'orbpath', section: 'advanced', order: 60, title: S.actOrbpath, desc: S.actOrbpathDesc,
  estimate: true,
  onClick: () => openOrbpathDialog(),
  blockReason: (st) => (st.structure && st.structure.natoms < 2 ? S.odSingleAtom : ''),
});

registerJob({
  kind: 'orbpath', label: L('ウォルシュ図・相関図の計算', 'Walsh / correlation diagram'), resultKey: 'orbpath', tab: 'orbpath',
  onStart: (job) => { job.odPoints = []; stopPlaying(); },
  onRetry: (job) => { job.odPoints = []; },
  onEvent: (ev, job) => {
    if (ev.type !== 'orbpath_point') return;
    (job.odPoints = job.odPoints || []).push(ev);
  },
  jobPlot: (j) => (j.odPoints && j.odPoints.length
    ? { title: L('経路に沿った全エネルギー (eV)', 'Total energy along the path (eV)'), points: j.odPoints.map((p) => ({ x: p.x, y: p.e_tot_ha * HA_EV })) }
    : null),
});

// for the self-test and the node checks
export const _internal = { view, visibleLines, isCore, renderAll: () => renderAll() };
