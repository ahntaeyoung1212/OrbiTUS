// Stage SC: transition-state search (advanced action, result "ts") and IRC (advanced action,
// result "irc"), shown in the tab 「反応経路」 (second tab row). The generalised scan lives in
// panel-scan.js (registered by core.js); the shared coordinate picker in coordpicker.js and the
// helper for POST /api/geometry/use in reaction-api.js.
import { S } from '../strings.js';
import { state, on, jobRunning, sameSettings, touch } from '../store.js';
import {
  ctx, runJob, applyNewStructure, stopDisplays, selectMode, previewGeometry, playGeometries, exportFile,
  isCorrelated, fmtDuration, sanitizeSettings,
} from '../actions.js';
import { api } from '../api.js';
import { h, esc, fmt } from '../format.js';
import { confirmDialog, toast } from '../ui.js';
import { Chart } from '../chart.js';
import { saveSvgFigure, composeFigure } from '../figure.js';
import { registerCss, registerResult, registerTab, registerAction, registerJob, registerStrings, methodLine } from '../registry.js';
import { useGeometry } from '../reaction-api.js';
import { ircSeries, incompleteEnds, partialBannerHtml, rerunButtons, endCardHtml } from '../irc-view.js';
// self-test steps: ./reaction-selftest.js, loaded by index.js after this module (guarded)

registerCss('css/reaction.css');
registerStrings({
  tabReaction: '反応経路',
  actTs: '遷移状態の探索',
  actTsDesc: '作業構造から出発して，エネルギーの山の峠（遷移状態）を探し，振動数で確かめます．',
  actIrc: '反応経路（IRC）',
  actIrcDesc: '遷移状態から両側の谷へ，最も急な下り道（固有反応座標）をたどります．',
});

const MOLECULE = ['molecule'];
const HA_KJ = 2625.499639479;

registerResult('ts', null);
registerResult('irc', null);

// ---------------- helpers ----------------

function curRev(st) {
  return st.structure ? st.structure.revision : null;
}

/** The verified TS at the current geometry and settings, or null. */
function currentTs(st) {
  const ts = st.results.ts;
  return ts && ts.revision === curRev(st) && ts.verdict === 'ts' && sameSettings(ts.settings, st.settings) ? ts : null;
}

function meanFieldReason(st, what) {
  if (isCorrelated(st.settings.theory)) return `MP2 / CCSD / CCSD(T) では${what}はできません．理論を HF か DFT にしてください．`;
  if (st.settings.method === 'rohf') return `制限開殻 (ROHF / ROKS) では${what}はできません．計算方法を「自動」か「非制限」にしてください．`;
  return '';
}

/** Ask for the estimate of a reaction job and confirm when it is heavy; then start it. */
async function startWithEstimate(kind, label, options) {
  if (jobRunning()) return;
  let ok = true;
  try {
    const e = await api.estimate(sanitizeSettings(Object.assign({}, state.settings)), { reaction: [kind] });
    if (e && e.ok && e.cost && e.cost[kind] === 'heavy') {
      const sec = e.seconds && e.seconds[kind];
      ok = await confirmDialog(S.heavyTitle, `${label}にはかなり時間がかかります（目安 ${typeof sec === 'number' ? fmtDuration(sec) : '不明'}）．実行しますか？`, S.heavyOk);
    }
  } catch (ex) { /* no estimate: just run */ }
  if (ok) runJob(kind, options || {}, { confirmed: true });
}

function backToWorking() {
  if (state.structure && ctx.viewer) ctx.viewer.setCoords(state.structure.atoms.map((a) => [a.x, a.y, a.z]));
}

// ---------------- actions ----------------

registerAction({
  id: 'tsearch', kind: 'tsearch', section: 'advanced', order: 40, title: S.actTs, desc: S.actTsDesc, structureKinds: MOLECULE,
  estimate: true,
  onClick: () => startWithEstimate('tsearch', S.actTs),
  done: (st) => !!(st.results.ts && st.results.ts.revision === curRev(st)),
  blockReason: (st) => {
    if (st.structure.natoms < 3) return '遷移状態の探索には原子が 3 個以上必要です．';
    return meanFieldReason(st, '遷移状態の探索（解析的ヘシアンが必要）');
  },
});

registerAction({
  id: 'irc', kind: 'irc', section: 'advanced', order: 41, title: S.actIrc, desc: S.actIrcDesc, structureKinds: MOLECULE,
  estimate: true,
  onClick: () => startWithEstimate('irc', S.actIrc),
  done: (st) => !!(st.results.irc && st.results.irc.revision === curRev(st)),
  blockReason: (st) => {
    const r = meanFieldReason(st, '反応経路（IRC）の計算');
    if (r) return r;
    const ts = st.results.ts;
    if (!ts || ts.revision !== curRev(st)) return '先に ⑦ 遷移状態の探索を実行してください（IRC は遷移状態からたどります）．';
    if (ts.verdict !== 'ts') return 'いまの構造は遷移状態ではありません（虚数振動数が 1 つではありません）．遷移状態の探索をやり直してください．';
    if (!sameSettings(ts.settings, st.settings)) return '遷移状態を求めたときと計算条件が違います．同じ条件に戻すか，遷移状態の探索をやり直してください．';
    return '';
  },
});

// ---------------- jobs ----------------

const stepPlot = (title) => (j) => (j.geomSteps.length
  ? { title, points: j.geomSteps.map((g, k) => ({ x: k, y: g.energy_ev })) }
  : null);

registerJob({
  kind: 'tsearch', label: S.actTs, resultKey: 'ts', tab: 'reaction',
  onStart: () => stopDisplays(),
  apply: (res, st) => {
    if (res.structure && res.structure.atoms) applyNewStructure(res.structure, { keepResults: true, keepView: true });
    if (res.scf) st.results.scf = res.scf;
    if (res.vibration) st.results.vibration = res.vibration;
    st.results.ts = res.ts || null;
  },
  onFinish: (job, r) => { if (r.status !== 'done') backToWorking(); },
  onRetry: () => backToWorking(),
  jobPlot: stepPlot('ステップごとの全エネルギー (eV)'),
});

registerJob({
  kind: 'irc', label: S.actIrc, resultKey: 'irc', tab: 'reaction',
  onStart: () => stopDisplays(),
  apply: (res, st) => {
    st.results.irc = res;
    view.frame = res.ts_index;
  },
  onFinish: (job, r) => {
    backToWorking();
    if (r && r.status === 'cancelled') keepCancelledSide(job.id);
  },
  onRetry: () => backToWorking(),
  jobPlot: stepPlot('勾配ごとの全エネルギー (eV)'),
});

// ---------------- tab 「反応経路」 ----------------

const view = { frame: null, stop: null, playing: false };
let el = {};
let chart = null;
let dchart = null;

registerTab({
  id: 'reaction', label: S.tabReaction, order: 45, structureKinds: MOLECULE,
  visible: (st) => !!(st.results.ts || st.results.irc),
  init: initTab,
});

function initTab(page) {
  const tsCard = h('div', { class: 'card rx-card rx-ts' });
  const empty = h('div', { class: 'empty-state', text: '「⑦ 遷移状態の探索」を実行すると，ここに結果が表示されます．' });
  const ircHead = h('div', { class: 'card rx-card rx-irc-head' });
  const tools = h('div', { class: 'ctl-row ctl-nowrap' },
    h('b', { text: 'エネルギーの変化' }), h('span', { class: 'spacer' }));
  const bCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
  const bXyz = h('button', { class: 'btn btn-small', type: 'button', text: 'XYZ を保存' });
  const bFig = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
  bCsv.addEventListener('click', () => exportFile({ what: 'irc_csv' }));
  bXyz.addEventListener('click', () => exportFile({ what: 'irc_xyz' }));
  bFig.addEventListener('click', () => saveSvgFigure(ircFigure(), 'IRC'));
  tools.append(bCsv, bXyz, bFig);
  const box = h('div', { class: 'diagram-box irc-box' });
  const play = h('button', { class: 'btn btn-small', type: 'button', text: '▶ 再生' });
  const slider = h('input', { type: 'range', min: '0', max: '0', step: '1', value: '0', 'aria-label': 'IRC のフレーム' });
  const frameTxt = h('span', { class: 'num sub' });
  const player = h('div', { class: 'irc-player' }, play, slider, frameTxt);
  const useRow = h('div', { class: 'rx-buttons' });
  const ends = h('div', { class: 'irc-ends' });
  const dbox = h('div', { class: 'diagram-box irc-box-small' });
  const dTitle = h('div', { class: 'ctl-row' });
  const note = h('div', { class: 'sub' });
  const ircContent = h('div', { class: 'irc-content' }, ircHead, tools, box, player, useRow, ends, dTitle, dbox, note);
  page.append(empty, tsCard, ircContent);
  el = { empty, tsCard, ircHead, ircContent, box, play, slider, frameTxt, useRow, ends, note, dbox, dTitle };
  chart = new Chart(box, {
    xLabel: '反応座標 s (amu^1/2 Bohr)', yLabel: 'E − E(低い方の端) (kJ/mol)',
    onPick: (id, i) => showFrame(i),
  });
  dchart = new Chart(dbox, { xLabel: '反応座標 s (amu^1/2 Bohr)', yLabel: '距離 (Å)', onPick: (id, i) => showFrame(i) });
  play.addEventListener('click', togglePlay);
  slider.addEventListener('input', () => showFrame(parseInt(slider.value, 10)));
  on(['results', 'structure', 'job', 'settings', 'tab'], render);
  on(['preview'], renderFrame);
  render(state);
}

function renderTs(st) {
  const ts = st.results.ts;
  if (!ts) {
    el.tsCard.hidden = true;
    return;
  }
  el.tsCard.hidden = false;
  const stale = ts.revision !== curRev(st);
  const vtxt = { ts: '遷移状態', minimum: '極小', higher_order: '高次の鞍点' }[ts.verdict] || ts.verdict;
  let html = `<h3><span>遷移状態の探索 <span class="rx-verdict ${esc(ts.verdict)}">${esc(vtxt)}</span></span><span class="sub">${esc(methodLine(ts))}</span></h3>`;
  if (stale) html += '<div class="banner banner-warn">この結果は前の構造のものです（構造が変わりました）．</div>';
  html += `<div>${esc(ts.message)}</div>`;
  const kv = [];
  if (ts.imag_cm !== null && ts.imag_cm !== undefined) kv.push(['虚数振動数', `<b class="num">${esc(fmt(Math.abs(ts.imag_cm), 0))}i cm⁻¹</b>${ts.n_imag > 1 ? `（ほかに ${ts.n_imag - 1} 個）` : ''}`]);
  else kv.push(['虚数振動数', 'なし']);
  kv.push(['全エネルギー', `<span class="num">${esc(fmt(ts.e_tot_ev, 6))} eV</span> <span class="sub num">${esc(fmt(ts.e_tot_ha, 8))} Hartree</span>`]);
  kv.push(['初期構造からの変化', `<span class="num">${esc(fmt((ts.e_tot_ha - ts.e_guess_ha) * HA_KJ, 1))} kJ/mol</span>`]);
  kv.push(['点群（対称化なし）', esc(ts.point_group || '?')]);
  kv.push(['ステップ', `${ts.n_gradients} 回の勾配計算${ts.converged ? '' : '（収束せず）'}`]);
  html += `<div class="kv" style="margin-top:6px">${kv.map(([k, v]) => `<div class="k">${esc(k)}</div><div class="v">${v}</div>`).join('')}</div>`;
  if (ts.guess && ts.guess.warning) html += `<div class="banner banner-warn" style="margin-top:6px">${esc(ts.guess.warning)}</div>`;
  el.tsCard.innerHTML = html;
  const row = h('div', { class: 'rx-buttons' });
  const vib = st.results.vibration;
  const bMode = h('button', { class: 'btn btn-small', type: 'button', text: '反応座標の振動を見る' });
  const modeIdx = vib && vib.modes ? vib.modes.findIndex((m) => m.freq_cm < 0) : -1;
  bMode.disabled = stale || modeIdx < 0 || !vib || vib.revision !== curRev(st);
  bMode.title = '虚数振動数の振動（反応の向き）をアニメーションで表示します．';
  bMode.addEventListener('click', () => selectMode(modeIdx));
  const bIrc = h('button', { class: 'btn btn-small btn-primary', type: 'button', text: '反応経路（IRC）をたどる' });
  bIrc.disabled = !currentTs(st) || jobRunning() || !!meanFieldReason(st, 'IRC');
  bIrc.title = bIrc.disabled ? 'IRC は，いまの構造が遷移状態（虚数振動数 1 つ）で計算条件が同じときに使えます．' : '';
  bIrc.addEventListener('click', () => startWithEstimate('irc', S.actIrc));
  row.append(bMode, bIrc);
  el.tsCard.append(row);
}

function render(st) {
  if (!el.tsCard) return;
  renderTs(st);
  const irc = st.results.irc;
  el.empty.hidden = !!(st.results.ts || irc);
  el.ircContent.hidden = !irc;
  if (!irc) return;
  const k = irc.ts_index;
  const [A, B] = irc.ends;
  const kj = (v) => `${fmt(v, 1)} kJ/mol`;
  const ev = (v) => `${fmt(v, 3)} eV`;
  let html = `<h3><span>反応経路（IRC）</span><span class="sub">${esc(methodLine(irc))}</span></h3>`;
  if (irc.revision !== curRev(st)) html += '<div class="sub">（いまの作業構造とは別の構造（遷移状態）から計算した経路です．「遷移状態に戻る」で計算のもとの構造に戻せます．）</div>';
  const partial = incompleteEnds(irc);
  html += partialBannerHtml(irc);
  html += `<div class="kv">
    <div class="k">障壁 端 A → 端 B</div><div class="v"><b class="num">${esc(kj(irc.barrier_forward_kjmol))}</b> <span class="sub num">${esc(ev(irc.barrier_forward_ev))}</span></div>
    <div class="k">障壁 端 B → 端 A</div><div class="v"><b class="num">${esc(kj(irc.barrier_reverse_kjmol))}</b> <span class="sub num">${esc(ev(irc.barrier_reverse_ev))}</span></div>
    <div class="k">反応エネルギー E(B) − E(A)</div><div class="v"><b class="num">${esc(kj(irc.reaction_kjmol))}</b> <span class="sub num">${esc(ev(irc.reaction_ev))}</span></div>
    <div class="k">計算</div><div class="v">${irc.n_frames} 点，勾配 ${irc.n_gradients} 回，刻み ${esc(fmt(irc.step || 0.1, 2))} Å${irc.converged ? '' : '（一部途中まで）'}</div></div>`;
  html += '<div class="sub" style="margin-top:4px">端 B は，遷移状態の虚数振動（反応座標の振動）を正の向きに動かした側です．縦軸は低い方の端を 0 にしています．</div>';
  el.ircHead.innerHTML = html;
  chart.setSeries(ircSeries(irc));
  chart.setVerticalLines([{ x: 0, label: 'TS' }, { x: irc.points[0].s, label: '端 A' },
    { x: irc.points[irc.points.length - 1].s, label: '端 B', anchor: 'end' }]);
  renderTracked(irc);
  el.slider.max = String(irc.points.length - 1);
  if (view.frame === null || view.frame >= irc.points.length) view.frame = k;
  // buttons
  el.useRow.innerHTML = '';
  const mk = (text, fn, primary) => {
    const b = h('button', { class: `btn btn-small${primary ? ' btn-primary' : ''}`, type: 'button', text });
    b.disabled = jobRunning();
    b.addEventListener('click', fn);
    el.useRow.append(b);
    return b;
  };
  mk('端 A の構造を使う', () => useEnd(0));
  mk('端 B の構造を使う', () => useEnd(1));
  const back = mk('遷移状態に戻る', async () => { stopPlay(); await useGeometry(null, { restore: 'irc_ts', label: '遷移状態（IRC から戻る）' }); });
  back.title = '遷移状態の構造と，そのときの軌道・振動の結果に戻します（IRC をもう一度たどれます）．';
  if (partial.length) {
    for (const rb of rerunButtons(irc)) {
      const re = mk(rb.label, () => { stopPlay(); startWithEstimate('irc', S.actIrc, rb.options); }, true);
      re.classList.add('rx-rerun');
      re.disabled = jobRunning() || !currentTs(st);
      re.title = re.disabled ? '先に「遷移状態に戻る」で遷移状態を作業構造にしてください．' : rb.title;
    }
  }
  // ends
  el.ends.innerHTML = '';
  for (const end of [A, B]) {
    el.ends.append(h('div', { class: 'card', html: endCardHtml(end) }));
  }
  el.note.textContent = irc.note || '';
  renderFrame(st);
}

// the lower chart: the distances or the angles / dihedrals that change most along the path
const trackView = { kind: null };

function renderTracked(irc) {
  const dist = irc.tracked || [];
  const angs = irc.tracked_angles || [];
  const spanD = Math.max(0, ...dist.map((t) => t.span || 0));
  const spanA = Math.max(0, ...angs.map((t) => t.span || 0));
  // a torsion keeps the distances almost flat: show the angles first then
  const auto = angs.length && (!dist.length || (spanD < 0.15 && spanA > 15)) ? 'angle' : 'dist';
  const kind = trackView.kind && (trackView.kind === 'dist' ? dist.length : angs.length) ? trackView.kind : auto;
  const tr = kind === 'angle' ? angs : dist;
  el.dTitle.innerHTML = '';
  el.dTitle.append(h('span', { class: 'sub', text: kind === 'angle' ? '変化の大きい結合角・二面角 (°)' : '変化の大きい原子間距離 (Å)' }), h('span', { class: 'spacer' }));
  if (dist.length && angs.length) {
    const seg = h('div', { class: 'seg seg-small', role: 'group' });
    for (const [k, txt] of [['dist', '距離'], ['angle', '角度・二面角']]) {
      const b = h('button', { type: 'button', text: txt, class: k === kind ? 'on' : '' });
      b.addEventListener('click', () => { trackView.kind = k; renderTracked(irc); });
      seg.append(b);
    }
    el.dTitle.append(seg);
  }
  const DC = ['#D1342F', '#1E9E4A', '#8A4FC7'];
  dchart.setOptions({ yLabel: kind === 'angle' ? '角度 (°)' : '距離 (Å)' });
  dchart.setSeries(tr.map((t, i) => ({
    id: `d${i}`, type: 'line', x: irc.points.map((p) => p.s), y: t.values, color: DC[i % 3], width: 1.8,
    label: kind === 'angle' ? `${t.kind === 'dihedral' ? '二面角' : '角'} ${t.label}` : t.label,
  })));
  dchart.setVerticalLines([{ x: 0, label: 'TS' }]);
  el.dbox.hidden = !tr.length;
  el.dTitle.hidden = !tr.length;
}

// an IRC cancelled during its second direction: keep the finished first direction (server side)
async function keepCancelledSide(jobId) {
  try {
    const r = await api.post('/api/irc/keep_cancelled', { job_id: jobId });
    if (r && r.results && r.results.irc) {
      state.results.irc = r.results.irc;
      view.frame = r.results.irc.ts_index;
      touch('results');
      toast('取り消す前にたどった片側の経路を残しました（片側のみ）．');
    }
  } catch (e) { /* cancelled before the first direction finished: nothing to keep */ }
}

async function useEnd(i) {
  const irc = state.results.irc;
  if (!irc) return;
  stopPlay();
  const p = i === 0 ? irc.points[0] : irc.points[irc.points.length - 1];
  await useGeometry(p.coords, { label: `IRC の端 ${i === 0 ? 'A' : 'B'}` });
}

function frameLabel(irc, k) {
  const p = irc.points[k];
  const part = k === irc.ts_index ? 'TS' : (k < irc.ts_index ? '端 A 側' : '端 B 側');
  return `IRC ${k + 1}/${irc.points.length}（${part}）: s = ${fmt(p.s, 2)}，E = ${fmt(p.e_rel_kjmol, 1)} kJ/mol`;
}

function showFrame(k) {
  const irc = state.results.irc;
  if (!irc || jobRunning()) return;
  stopPlay();
  k = Math.max(0, Math.min(irc.points.length - 1, k | 0));
  view.frame = k;
  previewGeometry(irc.points[k].coords, { label: frameLabel(irc, k) });
  renderFrame(state);
}

function stopPlay() {
  if (view.stop) {
    const f = view.stop;
    view.stop = null;
    f();
  }
  view.playing = false;
  if (el.play) el.play.textContent = '▶ 再生';
}

function togglePlay() {
  const irc = state.results.irc;
  if (!irc || jobRunning()) return;
  if (view.playing) {
    stopPlay();
    return;
  }
  view.playing = true;
  el.play.textContent = '❚❚ 停止';
  view.stop = playGeometries(irc.points.map((p) => p.coords), {
    fps: 12, loop: true, label: '反応経路（IRC）を再生中',
    onFrame: (i) => { view.frame = i; renderFrame(state); },
  });
}

function renderFrame(st) {
  const irc = st.results.irc;
  if (!irc || !el.slider) return;
  if (view.playing && !(st.preview && st.preview.playing)) {
    // stopped from outside (another display, a job, a new structure)
    view.playing = false;
    view.stop = null;
    el.play.textContent = '▶ 再生';
  }
  const k = view.frame === null ? irc.ts_index : view.frame;
  el.slider.value = String(k);
  el.frameTxt.textContent = frameLabel(irc, k);
  chart.setSelection(st.preview ? 'pts' : null, st.preview ? k : null);
}

/** Off-screen SVG of the IRC chart (with the distance chart below) for 「図を保存」. */
export function ircFigure() {
  const svgs = [chart.toSvg()];
  if (!el.dbox.hidden) svgs.push(dchart.toSvg());
  return composeFigure(svgs, [{ label: 'E − E(低い方の端)', color: '#1F6FD1', marker: true }]);
}

export function reactionDebug() {
  return { view, get chart() { return chart; }, showFrame, togglePlay };
}

