// Feature module `ligandfield` (OrbiTUS 0.3, stage SL): fragment-orbital interaction diagram and
// ligand-field splitting.
//
// - advanced action 「配位子場と相互作用図」 → dialog (../ligandfield-dialog.js) → job `fragdiagram`;
// - result tab 「配位子場」 (second row) with two views:
//     相互作用図     fragment A | molecule | fragment B (../ligandfield-diagram.js FragDiagram),
//     d 軌道の分裂  from GET /api/ligandfield (works from ① alone when the molecule has one d-block atom);
// - exports: fragdiagram_csv, ligandfield_csv, figures through figure_png.
// Pure helpers: ../ligandfield-math.js (node test tests/ligandfield_check.mjs).
import { S, L } from '../strings.js';
import { h, esc, fmt, labelHtml } from '../format.js';
import { state, on, set, staleReason } from '../store.js';
import { actionFor, methodLine } from '../registry.js';
import { showCustomCube, selectOrbital, exportFile } from '../actions.js';
import { saveSvgFigure } from '../figure.js';
import {
  registerStrings, registerCss, registerResult, registerTab, registerAction, registerJob,
} from '../registry.js';
import { FragDiagram, splittingSvg, FRAG_COLORS, lfLabelText } from '../ligandfield-diagram.js';
import { dBlockAtoms, compositionText, foName } from '../ligandfield-math.js';
import { openFragDialog } from '../ligandfield-dialog.js';
import { lfGet, lfText } from '../ligandfield-api.js';
// self-test steps: ./ligandfield-selftest.js, loaded by index.js after this module (guarded)

registerStrings({
  ja: {
    lfTab: '配位子場',
    lfAct: '配位子場と相互作用図',
    lfActDesc: '分子を 2 つのフラグメント（金属イオンと配位子など）に分け，フラグメントの軌道から分子軌道ができるようすと d 軌道の分裂を調べます．',
    lfKind: '配位子場と相互作用図',
    lfNeedsScf: '先に ① エネルギー準位を計算してください．',
    lfSingle: '原子 1 個ではフラグメントに分けられません．',
    lfRestricted: '相互作用図は制限法でしか描けません．計算方法を「制限」にしてください（d 軌道の分裂は「配位子場」タブで見られます）．',
    lfViewInter: '相互作用図',
    lfViewSplit: 'd 軌道の分裂',
    lfEmptyInter: '「発展」の「配位子場と相互作用図」で分子を 2 つのフラグメントに分けて計算すると，ここにフラグメント A | 分子 | フラグメント B の軌道の相互作用図が出ます．',
    lfEmptySplit: '遷移金属（d ブロック）の原子を 1 個含む錯体で「① エネルギー準位を計算」を実行すると，ここに d 軌道の分裂が出ます．',
    lfStale: '構造か設定が変わったため，この図は古い結果です．もう一度計算してください．',
    lfHint: '線の太さ = その分子軌道に入っているフラグメント軌道の割合．準位にマウスを重ねると組成，クリックすると 3D で形を表示．ホイールで拡大，ドラッグで移動．',
    lfThreshold: '線を引く重み',
    lfSplitHint: '準位をクリックすると，その分子軌道を 3D で表示します．',
  },
  en: {
    lfTab: 'Ligand field',
    lfAct: 'Ligand field and interaction diagram',
    lfActDesc: 'Divide the molecule into two fragments (such as a metal ion and its ligands) to see how the molecular orbitals form from the orbitals of the fragments and how the d orbitals split.',
    lfKind: 'Ligand field and interaction diagram',
    lfNeedsScf: 'Run ① Calculate energy levels first.',
    lfSingle: 'A single atom cannot be divided into fragments.',
    lfRestricted: 'The interaction diagram is available only for restricted methods. Set the method to "Restricted (RHF / RKS)" (the d-orbital splitting is shown in the "Ligand field" tab).',
    lfViewInter: 'Interaction diagram',
    lfViewSplit: 'd-orbital splitting',
    lfEmptyInter: 'Divide the molecule into two fragments with "Ligand field and interaction diagram" under "Advanced" and run the calculation to show the orbital interaction diagram fragment A | molecule | fragment B here.',
    lfEmptySplit: 'Run ① Calculate energy levels for a complex with one transition-metal (d-block) atom to show the splitting of its d orbitals here.',
    lfStale: 'The structure or the settings have changed, so this diagram is an old result. Run the calculation again.',
    lfHint: 'Line width = share of the fragment orbital in that molecular orbital. Point at a level to see its composition, click it to show its shape in 3D. Zoom with the wheel, move by dragging.',
    lfThreshold: 'Smallest weight drawn',
    lfSplitHint: 'Click a level to show that molecular orbital in 3D.',
  },
});
registerCss('css/ligandfield.css');
registerResult('fragdiagram', null);

const D_TEST = (st) => st.structure && st.structure.atoms && dBlockAtoms(st.structure.atoms.map((a) => a.el)).length === 1;

// ---------------- action and job ----------------

function unrestricted(s) {
  return s.method === 'unrestricted' || (s.method === 'auto' && (s.spin | 0) !== 0);
}

registerAction({
  id: 'fragdiagram', kind: 'fragdiagram', section: 'advanced', order: 70, title: S.lfAct,
  estimate: true,
  desc: S.lfActDesc,
  structureKinds: ['molecule'],
  onClick: () => openFragDialog({ onShowLast: () => { view = 'inter'; set('tab', 'ligandfield'); renderAll(state); } }),
  blockReason: (st) => {
    if (st.structure.natoms === 1) return S.lfSingle;
    const scf = st.results.scf;
    if (!scf || scf.revision !== st.structure.revision) return S.lfNeedsScf;
    if (unrestricted(st.settings)) return S.lfRestricted;
    return '';
  },
});

registerJob({
  kind: 'fragdiagram', label: S.lfKind, resultKey: 'fragdiagram', tab: 'ligandfield',
  apply: (res, st) => {
    st.results.fragdiagram = res.fragdiagram || null;
    if (res.scf) {
      st.results.scf = res.scf;
      st.orbital = null;
    }
    view = 'inter';
  },
});

// ---------------- tab ----------------

let view = 'inter';
let el = {};
let diagram = null;
let lfData = null; // answer of GET /api/ligandfield (or {error})
let lfKey = null;
let lfSeq = 0;

registerTab({
  id: 'ligandfield', label: S.lfTab, order: 85, structureKinds: ['molecule'],
  visible: (st) => !!st.results.fragdiagram || (!!st.results.scf && D_TEST(st)),
  init: initTab,
});

function cubeKey(res, col, idx) {
  return `fd|${res.id}|${col}|${idx}`;
}

function initTab(page) {
  page.classList.add('fill', 'lf-page');
  const bInter = h('button', { type: 'button', text: S.lfViewInter });
  const bSplit = h('button', { type: 'button', text: S.lfViewSplit });
  bInter.addEventListener('click', () => { view = 'inter'; renderAll(state); });
  bSplit.addEventListener('click', () => { view = 'split'; renderAll(state); });
  const seg = h('div', { class: 'seg lf-viewseg' }, bInter, bSplit);
  // ---- interaction diagram
  const iEmpty = h('div', { class: 'empty-state', text: S.lfEmptyInter });
  const iSummary = h('div', { class: 'summary lf-summary' });
  const iStale = h('div', { class: 'banner banner-warn', hidden: true, text: L('この結果は今の構造・設定と合いません（古い結果です）．もう一度「配位子場と相互作用図」を実行してください．', 'This result does not match the current structure and settings (it is an old result). Run "Ligand field and interaction diagram" again.') });
  const iNotes = h('details', { class: 'banner banner-info lf-notes-box', hidden: true });
  const bVal = h('button', { class: 'btn btn-small', type: 'button', text: L('価電子付近', 'Valence') });
  const bAll = h('button', { class: 'btn btn-small', type: 'button', text: L('すべて', 'All') });
  bVal.addEventListener('click', () => diagram.setValence());
  bAll.addEventListener('click', () => diagram.setAll());
  const thr = h('input', { type: 'range', min: '1', max: '50', step: '1', value: '5', class: 'lf-thr' });
  const thrVal = h('span', { class: 'lf-thr-val', text: '5 %' });
  thr.addEventListener('input', () => {
    thrVal.textContent = `${thr.value} %`;
    diagram.setThreshold(Number(thr.value) / 100);
  });
  const bAbs = h('button', { class: 'btn btn-small lf-toggle', type: 'button', text: L('絶対エネルギー', 'Absolute energies') });
  bAbs.title = L('電荷をもつフラグメントの列をずらさずに，計算したままのエネルギーで表示します．', 'Shows the columns of charged fragments at their calculated energies, without shifting them.');
  bAbs.addEventListener('click', () => {
    diagram.setShifted(!diagram.shifted);
    bAbs.classList.toggle('on', !diagram.shifted);
  });
  const bFig = h('button', { class: 'btn btn-small btn-fig', type: 'button', text: S.saveFigure });
  bFig.addEventListener('click', () => saveSvgFigure(diagram.svg, 'fragdiagram', { drop: '.hit' }));
  const bCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
  bCsv.title = L('分子軌道とフラグメント軌道のエネルギーと組成を CSV に保存します．', 'Saves the energies and compositions of the molecular orbitals and fragment orbitals as CSV.');
  bCsv.addEventListener('click', () => exportFile({ what: 'fragdiagram_csv' }));
  const iTools = h('div', { class: 'diag-tools lf-tools' }, bVal, bAll, bAbs,
    h('label', { class: 'lf-thr-box', title: L('これより小さい割合の線は描きません．', 'Lines for smaller shares are not drawn.') }, h('span', { text: L('線を引く重み ≥', 'Lines ≥') }), thr, thrVal),
    h('span', { class: 'lf-spacer' }), bCsv, bFig);
  const iBox = h('div', { class: 'diagram-box lf-box' });
  const iHint = h('div', { class: 'lf-hint', text: L('線の太さ = その分子軌道に入っているフラグメント軌道の割合（青: A，橙: B．Mulliken 型の割合なので，100 % を超えたり負になったりすることがあります）．準位にマウスを重ねると組成，クリックすると 3D で形を表示．ホイールで拡大，ドラッグで移動．',
    'Line width = share of the fragment orbital in that molecular orbital (blue: A, orange: B; the shares are of Mulliken type, so they can exceed 100 % or be negative). Point at a level to see its composition, click it to show its shape in 3D. Zoom with the wheel, move by dragging.') });
  const iContent = h('div', { class: 'lf-content' }, iSummary, iStale, iNotes, iTools, iBox, iHint);
  const inter = h('div', { class: 'lf-view' }, iEmpty, iContent);
  // ---- d splitting
  const sEmpty = h('div', { class: 'empty-state' });
  const sSummary = h('div', { class: 'summary lf-summary' });
  const sStale = h('div', { class: 'banner banner-warn', hidden: true, text: L('① の結果が今の構造・設定と合いません（古い結果です）．① を計算し直してください．', 'The result of ① does not match the current structure and settings (it is an old result). Run ① again.') });
  const sWarn = h('div', { class: 'banner banner-warn lf-warn', hidden: true });
  const sFig = h('button', { class: 'btn btn-small btn-fig', type: 'button', text: S.saveFigure });
  sFig.addEventListener('click', () => saveSvgFigure(el.sSvg, 'dsplitting', { drop: '.hit' }));
  const sCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
  sCsv.title = L('d の準位（エネルギー，d の割合，電子数）と Δ を CSV に保存します．', 'Saves the d levels (energy, d share, number of electrons) and Δ as CSV.');
  sCsv.addEventListener('click', () => exportFile({ what: 'ligandfield_csv' }));
  const sTools = h('div', { class: 'diag-tools lf-tools' }, h('span', { class: 'hint', text: S.lfSplitHint }), h('span', { class: 'lf-spacer' }), sCsv, sFig);
  const sBox = h('div', { class: 'diagram-box lf-sbox' });
  const sSvg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  sSvg.setAttribute('class', 'lf-ssvg');
  sBox.append(sSvg);
  sSvg.addEventListener('click', (e) => {
    const t = e.target;
    if (t && t.classList && t.classList.contains('hit')) {
      selectOrbital({ channel: t.getAttribute('data-ch'), index: Number(t.getAttribute('data-idx')) });
    }
  });
  const sTable = h('table', { class: 'data lf-table' });
  const sCaution = h('div', { class: 'lf-caution' });
  const sNotes = h('div', { class: 'lf-notes' });
  const sContent = h('div', { class: 'lf-content lf-scroll' }, sSummary, sStale, sWarn, sTools, sBox, sTable, sCaution, sNotes);
  const split = h('div', { class: 'lf-view' }, sEmpty, sContent);
  page.append(h('div', { class: 'lf-head' }, seg), inter, split);
  diagram = new FragDiagram(iBox, {
    onPick: (col, idx) => pickOrbital(col, idx),
    isSelected: (col, idx) => {
      const o = state.orbital;
      const res = state.results.fragdiagram;
      return !!(o && res && o.custom === cubeKey(res, col, idx));
    },
  });
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(() => { if (view === 'split') renderSplit(state); }).observe(sBox);
  el = { bInter, bSplit, inter, split, iEmpty, iContent, iSummary, iStale, iNotes, bAbs, sEmpty, sContent, sSummary, sStale, sWarn, sBox, sSvg, sTable, sCaution, sNotes };
  on(['results', 'settings', 'structure', 'tab'], renderAll);
  on(['orbital'], () => { if (diagram) diagram.render(); if (view === 'split') renderSplit(state); });
  renderAll(state);
}

function pickOrbital(col, idx) {
  const res = state.results.fragdiagram;
  if (!res) return;
  let title;
  let sub;
  if (col === 'M') {
    const o = res.molecule.orbitals[idx - 1];
    title = `${o.label || `MO ${idx}`}${L('（分子）', ' (molecule)')}`;
    sub = `${fmt(o.energy_ev, 3)} eV${L('．', '. ')}${compositionText(res, idx, 0.05)}`;
  } else {
    const k = 'AB'.indexOf(col);
    const f = res.fragments[k];
    const fo = f.orbitals[idx - 1];
    title = `${f.label} ${foName(fo)}${L(`（フラグメント ${col}）`, ` (fragment ${col})`)}`;
    const occ = fmt(fo.occupation, Math.abs(fo.occupation - Math.round(fo.occupation)) > 1e-3 ? 2 : 0);
    sub = `${fmt(fo.energy_ev, 3)} eV${L(`，占有 ${occ}．分子の位置に置いた形`, `, occupation ${occ}. Shape at its position in the molecule`)}`;
  }
  showCustomCube({
    key: cubeKey(res, col, idx), title, subtitle: sub,
    load: () => lfText(`/api/fragdiagram/cube?column=${col}&index=${idx}&points=60`),
  }).then(() => { if (diagram) diagram.render(); });
}

function renderAll(st) {
  if (!el.inter) return;
  const hasMetal = D_TEST(st);
  el.bSplit.disabled = !hasMetal && !(lfData && lfData.channels);
  if (view === 'split' && el.bSplit.disabled) view = 'inter';
  if (view === 'inter' && !st.results.fragdiagram && hasMetal && st.results.scf) view = 'split';
  el.bInter.classList.toggle('on', view === 'inter');
  el.bSplit.classList.toggle('on', view === 'split');
  el.inter.hidden = view !== 'inter';
  el.split.hidden = view !== 'split';
  renderInter(st);
  if (st.tab === 'ligandfield') ensureLigandField(st);
  renderSplit(st);
}

function signed(q) {
  return q > 0 ? `+${q}` : q < 0 ? `−${-q}` : '0';
}

function renderInter(st) {
  const res = st.results.fragdiagram;
  el.iEmpty.hidden = !!res;
  el.iContent.hidden = !res;
  if (!res) {
    diagram.setData(null);
    return;
  }
  const stale = staleReason(res);
  el.iStale.hidden = !stale;
  const fr = res.fragments;
  const fragTxt = fr.map((f, k) => `<span class="lf-dot" style="background:${FRAG_COLORS[k]}"></span>${esc(f.key)}: <b>${esc(f.label)}</b>` +
    ` <span class="sub">${L('（電荷', '(charge')} ${esc(signed(f.charge))}${L('，', ', ')}2S = ${f.spin}${f.d_count !== undefined && f.d_count !== null ? `${L('，', ', ')}d${f.d_count}` : ''}${f.averaged ? L('，縮退した準位の占有を平均', ', occupation of degenerate levels averaged') : ''}${f.rough ? L('，収束せず', ', not converged') : ''}${L('）', ')')}</span>`).join(L('　', '<br>'));
  const rows = [
    [L('フラグメント', 'Fragments'), fragTxt],
    [L('方法', 'Method'), `<span class="badge-method">${esc(methodLine(res))}</span><span class="sub">${res.reused_scf ? L('（分子は ① の軌道）', ' (molecule: orbitals of ①)') : ''}</span>`],
    [L('組成の検算', 'Check'), `<span class="sub num">${L(`各分子軌道の重みの合計 = 1（誤差 ${esc(res.sum_rule_max_dev.toExponential(1))}）`, `sum of the weights in each molecular orbital = 1 (error ${esc(res.sum_rule_max_dev.toExponential(1))})`)}</span>`],
  ];
  el.iSummary.innerHTML = rows.map(([k, v]) => `<div class="k">${esc(k)}</div><div class="v">${v}</div>`).join('');
  const notes = res.notes || [];
  el.iNotes.hidden = !notes.length;
  // collapsed by default, so that the diagram stays near the top in a narrow panel
  el.iNotes.innerHTML = notes.length ? `<summary>${L(`注意とメモ（${notes.length} 件）`, `Notes (${notes.length})`)}: ${esc(notes[0].slice(0, 40))}…</summary><ul>${notes.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
  el.bAbs.hidden = !res.fragments.some((f) => Math.abs(Number(f.display_shift_ev) || 0) >= 0.05);
  el.bAbs.classList.toggle('on', !diagram.shifted);
  if (!el.inter.hidden) diagram.setData(res, !!stale);
}

function lfWanted(st) {
  const scf = st.results.scf;
  if (!scf || !st.structure) return null;
  const fd = st.results.fragdiagram;
  return `${st.structure.revision}|${scf.timing_s}|${scf.e_tot_ha}|${fd ? fd.id : ''}`;
}

async function ensureLigandField(st) {
  const key = lfWanted(st);
  if (key === lfKey) return;
  lfKey = key;
  lfData = null;
  if (!key || !D_TEST(st)) {
    renderSplit(st);
    return;
  }
  const my = ++lfSeq;
  try {
    const d = await lfGet('/api/ligandfield');
    if (my !== lfSeq) return;
    lfData = d;
  } catch (e) {
    if (my !== lfSeq) return;
    lfData = { error: e };
  }
  renderAll(state);
}

/** A button that opens ⑥ (excited states): the Δ compared with spectra is a d–d excitation energy. */
function excButton() {
  const a = actionFor('excited');
  if (!a) return '';
  const why = a.blockReason ? a.blockReason(state) : '';
  return `<div class="lf-exc-row"><button type="button" class="btn btn-small lf-exc"${why ? ` disabled title="${esc(why)}"` : ''}>${L('⑥ 励起状態で d–d 励起エネルギーを計算する…', 'Calculate d–d excitation energies with ⑥ Excited states…')}</button>` +
    (why ? ` <span class="sub">${esc(why)}</span>` : '') +
    `<div class="sub">${L('⑥ の表では，エネルギーが低く，振動子強度 f が小さく（禁制か，それに近い），遷移軌道（NTO）が金属の d から金属の d へ移る状態を探してください．それが d–d 励起です．',
      'In the table of ⑥, look for states with a low energy, a small oscillator strength f (forbidden or nearly so) and natural transition orbitals (NTOs) that go from metal d to metal d. These are the d–d excitations.')}</div></div>`;
}

function renderSplit(st) {
  if (!el.split || el.split.hidden) return;
  const d = lfData;
  const ok = d && d.channels;
  el.sEmpty.hidden = !!ok;
  el.sContent.hidden = !ok;
  if (!ok) {
    el.sEmpty.textContent = d && d.error ? d.error.message : (st.results.scf && D_TEST(st) ? L('計算中…', 'Calculating…') : S.lfEmptySplit);
    return;
  }
  const scf = st.results.scf;
  el.sStale.hidden = !(scf && staleReason(scf));
  const ionText = (f) => (f.charge ? esc(f.ion) : `${esc(d.metal.symbol)}${L('（酸化数 0）', ' (oxidation state 0)')}`);
  const formal = d.formal ? `${ionText(d.formal)}${L('：', ': ')}d<sup>${d.formal.d_count === null ? '?' : d.formal.d_count}</sup>` : esc(d.metal.symbol);
  const rows = [
    [L('中心金属', 'Central metal'), `<b>${formal}</b> <span class="sub">${L('（', '(')}${d.formal && d.formal.source === 'fragment' ? L('相互作用図のフラグメントの電荷から', 'from the fragment charges of the interaction diagram') : d.formal ? L('配位子の電荷の規則から', 'from the usual charges of the ligands') : L('電荷を決められませんでした', 'the charge could not be determined')}${L('）', ')')}</span>`],
    [L('形', 'Shape'), `${esc(d.geometry)}${L(`（点群 ${esc(d.point_group)}，配位数 ${d.coordination}）`, `; point group ${esc(d.point_group)}, coordination number ${d.coordination}`)}`],
    [L('d の準位の電子', 'Electrons in d levels'), d.channels.map((c) => `${c.channel === 'alpha' ? 'α ' : c.channel === 'beta' ? 'β ' : ''}${c.electrons}${L(' 個', '')}` +
      (c.count_matched === false ? `<span class="lf-bad">${L(`（d 電子の数 ${c.target_electrons} 個と合いません）`, ` (does not match the ${c.target_electrons} d electrons)`)}</span>` : '')).join(L('，', ', '))],
  ];
  const ev = (x, n) => (x < 0 ? `−${fmt(-x, n)}` : fmt(x, n));
  // a space only after Latin text ('t2g は空', 't2g 型は空', 't2g 由来は空')
  const sp = (name) => (/[A-Za-z0-9]$/.test(name) ? `${esc(name)} ` : esc(name));
  const occ = (name, n) => {
    const k = esc(fmt(n, n % 1 ? 2 : 0));
    return n < 1e-6 ? L(`${sp(name)}は空`, `${esc(name)}: empty`) : L(`${sp(name)}に ${k} 電子`, `${esc(name)}: ${k} ${n === 1 ? 'electron' : 'electrons'}`);
  };
  if (d.unrestricted) {
    // no single headline value: α and β side by side with the occupation of each set
    const tr = d.channels.filter((c) => c.delta).map((c) => {
      const x = c.delta;
      return `<div><b>${c.channel === 'alpha' ? 'α' : 'β'}</b>${L('：', ': ')}${esc(lfLabelText(x.label))} = <b class="num">${esc(ev(x.ev, 3))} eV</b>` +
        ` <span class="sub num">${L('（', '(')}${esc(ev(x.cm1, 0))} cm⁻¹${L('）', ')')}</span> <span class="sub">${occ(x.lower_name, x.lower_electrons)}${L('，', ', ')}${occ(x.upper_name, x.upper_electrons)}</span></div>`;
    }).join('');
    const c0 = d.channels.find((c) => c.delta);
    if (c0) rows.push([L('Δ（スピンごと）', 'Δ (per spin)'), `<div class="lf-spin-table">${tr}</div><span class="sub">${c0 ? esc(c0.delta.text) : ''}${L('．どちらも軌道エネルギーの差で，配位子場理論の Δ ではありません（下の注意 1）．', '. Both are differences of orbital energies, not the Δ of ligand-field theory (see caution 1 below).')}</span>${excButton()}`]);
  } else {
    for (const c of d.channels) {
      if (!c.delta) continue;
      const x = c.delta;
      rows.push([lfLabelText(x.label), `<span class="big num">${esc(ev(x.ev, 3))} eV</span> <span class="sub num">${esc(ev(x.cm1, 0))} cm⁻¹${L('，', ', ')}${esc(ev(x.ev / 27.211386245988, 5))} Hartree</span><br>` +
        `<span class="sub">${esc(x.text)}${L('（', '; ')}${occ(x.lower_name, x.lower_electrons)}${L('，', ', ')}${occ(x.upper_name, x.upper_electrons)}${L('）', '')}</span>${excButton()}`]);
    }
  }
  if (d.channels.some((c) => c.count_matched === false)) {
    rows.push(['Δ', `<span class="lf-bad">${L('示しません', 'not given')}</span> <span class="sub">${L('d の準位をどう選んでも電子の数が d 電子の数と合わないためです（上の注意）．', 'because no choice of d levels holds the right number of d electrons (see the warning).')}${d.unrestricted ? L('α と β は同じ d 殻を表すので，どちらのスピンの値も示しません．', ' α and β describe the same d shell, so no value is given for either spin.') : ''}</span>`]);
  }
  el.sSummary.innerHTML = rows.map(([k, v]) => `<div class="k">${esc(k)}</div><div class="v">${v}</div>`).join('');
  el.sSummary.onclick = (e) => {
    const b = e.target.closest('.lf-exc');
    const a = actionFor('excited');
    if (b && a && !b.disabled) a.onClick(state);
  };
  // diagram
  const W = Math.max(320, el.sBox.clientWidth);
  const H = Math.max(260, el.sBox.clientHeight);
  const sel = st.orbital && st.orbital.channel ? st.orbital : null;
  const out = splittingSvg(d, { W, H, selected: sel });
  el.sSvg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  el.sSvg.setAttribute('width', W);
  el.sSvg.setAttribute('height', H);
  el.sSvg.innerHTML = out ? out.svg : '';
  el.sSvg.classList.toggle('lvl-stale', !el.sStale.hidden);
  // table
  const frag = d.source === 'fragment';
  let t = '<thead><tr>' + (d.unrestricted ? `<th class="l">${L('スピン', 'Spin')}</th>` : '') +
    L(`<th class="l">準位</th><th>エネルギー (eV)</th><th>重心から (eV)</th><th>縮退</th><th>d の割合${frag ? '（相互作用図）' : ''}</th>`,
      `<th class="l">Level</th><th>Energy (eV)</th><th>From barycenter (eV)</th><th>Degeneracy</th><th>d share${frag ? ' (interaction diagram)' : ''}</th>`) +
    (frag ? L('<th>d（Löwdin）</th>', '<th>d (Löwdin)</th>') : '') + L('<th>金属 s・p</th><th>配位子 σ 型</th><th>配位子 π 型</th><th>電子</th><th class="l">軌道番号</th></tr></thead><tbody>',
    '<th>Metal s, p</th><th>Ligand σ</th><th>Ligand π</th><th>Electrons</th><th class="l">Orbital no.</th></tr></thead><tbody>');
  const pc = (x) => `${Math.round(x * 100)} %`;
  for (const c of d.channels) {
    for (const lv of c.levels.slice().reverse()) {
      const cp = lv.composition || {};
      t += `<tr class="clickable" data-ch="${c.channel}" data-idx="${lv.orbitals[0]}">` + (d.unrestricted ? `<td class="l">${c.channel === 'alpha' ? 'α' : 'β'}</td>` : '') +
        `<td class="l">${lv.irrep ? labelHtml(lv.label || lv.irrep) : esc(lv.label_irrep)}${lv.parent ? ` <span class="sub">${L(`${esc(lv.parent)} 由来`, `from ${esc(lv.parent)}`)}</span>` : ''}</td><td>${esc(fmt(lv.energy_ev, 3))}</td><td>${esc(fmt(lv.relative_ev, 3))}</td>` +
        `<td>${lv.degeneracy}</td><td>${pc(lv.d_weight)}</td>` + (frag ? `<td>${pc(lv.d_weight_lowdin)}</td>` : '') +
        `<td>${pc(cp.metal_sp || 0)}</td><td>${pc(cp.ligand_sigma || 0)}</td><td>${pc(cp.ligand_pi || 0)}</td>` +
        `<td>${esc(fmt(lv.electrons, lv.electrons % 1 ? 2 : 0))}</td><td class="l">${lv.orbitals.join(', ')}</td></tr>`;
      const p = lv.partner;
      if (p) {
        // the level of the same irrep with more d (filled σ-bonding under strong covalency): shown, not used for Δ
        const pp = p.composition || {};
        t += `<tr class="clickable lf-partner" data-ch="${c.channel}" data-idx="${p.orbitals[0]}" title="${L('d の割合はこちらが大きいが，d 電子の数に合わないので Δ には使っていない準位', 'This level has a larger d share, but it does not match the number of d electrons, so it is not used for Δ')}">` +
          (d.unrestricted ? `<td class="l">${c.channel === 'alpha' ? 'α' : 'β'}</td>` : '') +
          `<td class="l">└ ${p.irrep ? labelHtml(p.label || p.irrep) : esc(p.label || '')} <span class="sub">${p.energy_ev < lv.energy_ev ? L('結合性の相手', 'bonding partner') : L('d の多い準位', 'level with more d')}</span></td><td>${esc(fmt(p.energy_ev, 3))}</td><td></td>` +
          `<td>${p.degeneracy}</td><td>${pc(p.d_weight)}</td>` + (frag ? `<td>${pc(p.d_weight_lowdin)}</td>` : '') +
          `<td>${pc(pp.metal_sp || 0)}</td><td>${pc(pp.ligand_sigma || 0)}</td><td>${pc(pp.ligand_pi || 0)}</td>` +
          `<td>${esc(fmt(p.electrons, p.electrons % 1 ? 2 : 0))}</td><td class="l">${p.orbitals.join(', ')}</td></tr>`;
      }
    }
  }
  el.sTable.innerHTML = `${t}</tbody>`;
  el.sTable.onclick = (e) => {
    const tr = e.target.closest('tr[data-idx]');
    if (tr) selectOrbital({ channel: tr.getAttribute('data-ch'), index: Number(tr.getAttribute('data-idx')) });
  };
  el.sWarn.hidden = !(d.warnings && d.warnings.length);
  el.sWarn.innerHTML = (d.warnings || []).map((x) => `<div>${esc(x)}</div>`).join('');
  el.sCaution.innerHTML = `<div class="lf-caution-title">${L('注意', 'Cautions')}</div><ol>${d.cautions.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>`;
  el.sNotes.textContent = (d.notes || []).join(' ');
}

export function lfDebug() {
  return { view, lfData, diagram };
}
