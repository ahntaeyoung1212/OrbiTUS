// Left panel: 計算設定 (+ registered setting controls), estimate hint, running job card,
// the registered actions (「計算」 and the collapsible 「発展」).
import { S, t, L, COMMA } from './strings.js';
import { h, esc, fmtTime, multName, HA_EV } from './format.js';
import { state, on, jobRunning } from './store.js';
import { updateSettings, runJob, cancelJob, reapplySymmetry, shownTolerance, fmtDuration, isCorrelated, estimateKey } from './actions.js';
import { linePlot } from './plot.js';
import { allActions, actionFor, actionDone, circled, jobSpec, allSettingControls, kindMatches, structureKind } from './registry.js';

const ADV_OPEN_KEY = 'orbitus.advancedActionsOpen';

let el = {};

function stepper(onStep, onInput) {
  const input = h('input', { type: 'number', step: '1', inputmode: 'numeric' });
  const minus = h('button', { type: 'button', text: '−', 'aria-label': '−1' });
  const plus = h('button', { type: 'button', text: '+', 'aria-label': '+1' });
  minus.addEventListener('click', () => onStep(-1));
  plus.addEventListener('click', () => onStep(1));
  input.addEventListener('change', () => onInput(input.value));
  return { box: h('div', { class: 'stepper' }, minus, input, plus), input };
}

function intOr(v, d) {
  const n = parseInt(v, 10);
  return Number.isFinite(n) ? n : d;
}

export function initLeft() {
  const root = document.getElementById('left');
  const meta = state.meta;

  // theory: two labelled rows (平均場 | 電子相関) of segmented buttons
  const theories = Array.isArray(meta.theories) && meta.theories.length ? meta.theories
    : [{ id: 'hf', label: 'HF', group: S.theoryGroupMean }, { id: 'dft', label: 'DFT', group: S.theoryGroupMean }];
  const theoryBtns = {};
  const groupRows = [];
  const byGroup = new Map();
  for (const th of theories) {
    const g = th.group || '';
    if (!byGroup.has(g)) byGroup.set(g, []);
    byGroup.get(g).push(th);
  }
  for (const [g, list] of byGroup) {
    const seg = h('div', { class: 'seg' });
    for (const th of list) {
      const b = h('button', { type: 'button', text: th.label, 'data-theory': th.id });
      b.title = (S.theoryTitles && S.theoryTitles[th.id]) || th.label;
      b.addEventListener('click', () => updateSettings({ theory: th.id }));
      theoryBtns[th.id] = b;
      seg.append(b);
    }
    groupRows.push(h('div', { class: 'theory-row' }, h('span', { class: 'theory-group', text: g }), seg));
  }
  const theoryNote = h('div', { class: 'note' });
  const theory = h('div', { class: 'field' }, h('div', { class: 'lbl', text: S.theory }), h('div', { class: 'theory-rows' }, groupRows), theoryNote);

  // functional
  const xcSel = h('select');
  for (const f of meta.functionals || []) {
    const off = f.available === false;
    xcSel.append(h('option', { value: f.id, text: off ? `${f.label} ${S.xcUnavailable}` : f.label, disabled: off }));
  }
  xcSel.addEventListener('change', () => {
    const f = (meta.functionals || []).find((x) => x.id === xcSel.value);
    if (f && f.available === false) { xcSel.value = state.settings.xc; return; }
    updateSettings({ xc: xcSel.value });
  });
  const xcNote = h('div', { class: 'note' });
  const xcField = h('div', { class: 'field' }, h('label', { text: S.functional }), xcSel, xcNote);

  // basis (grouped)
  const bSel = h('select');
  const groups = new Map();
  for (const b of meta.basis_sets || []) {
    const g = b.group || '';
    if (!groups.has(g)) {
      const og = g ? h('optgroup', { label: g }) : bSel;
      groups.set(g, og);
      if (g) bSel.append(og);
    }
    groups.get(g).append(h('option', { value: b.id, text: b.label }));
  }
  bSel.addEventListener('change', () => updateSettings({ basis: bSel.value }));
  const bNote = h('div', { class: 'note' });
  const basis = h('div', { class: 'field' }, h('label', { text: S.basis }), bSel, bNote);

  // charge / spin
  const ch = stepper(
    (d) => updateSettings({ charge: (state.settings.charge | 0) + d }),
    (v) => updateSettings({ charge: intOr(v, 0) }),
  );
  const sp = stepper(
    (d) => updateSettings({ spin: Math.max(0, (state.settings.spin | 0) + d) }),
    (v) => updateSettings({ spin: Math.max(0, intOr(v, 0)) }),
  );
  sp.input.min = '0';
  const spinInfo = h('div', { class: 'spininfo' });
  const chargeSpin = h('div', { class: 'field' },
    h('div', { class: 'row2' },
      h('div', null, h('div', { class: 'lbl', text: S.charge }), ch.box),
      h('div', null, h('div', { class: 'lbl', text: S.spin }), sp.box)),
    spinInfo);

  // advanced
  const mSel = h('select');
  for (const m of meta.methods || []) mSel.append(h('option', { value: m.id, text: m.label }));
  mSel.addEventListener('change', () => updateSettings({ method: mSel.value }));
  const symChk = h('input', { type: 'checkbox' });
  symChk.addEventListener('change', () => {
    state.symmetrize = symChk.checked;
    reapplySymmetry();
  });
  const tolIn = h('input', { type: 'number', step: '0.01', min: '0.001', max: '1' });
  const tolBtn = h('button', { class: 'btn btn-small', type: 'button', text: S.applyStructure });
  const applyTol = async () => {
    const v = parseFloat(tolIn.value);
    if (!(v > 0)) { tolIn.value = shownTolerance(state); return; }
    const before = state.tolerance;
    const typed = tolIn.value;
    state.tolerance = v;
    const done = await reapplySymmetry();
    if (done === false) state.tolerance = before; // refused: back to the last value that worked
    // also after Enter (the field keeps the focus): the value really used can be smaller than the one typed
    if (done === false || (done && tolIn.value === typed)) tolIn.value = shownTolerance(state);
  };
  tolBtn.addEventListener('click', applyTol);
  tolIn.addEventListener('keydown', (e) => { if (e.key === 'Enter') applyTol(); });
  // registered setting controls: after the built-in ones of their section
  const controls = allSettingControls().map((c) => ({ c, box: h('div', { class: 'field setting-ctl', 'data-key': c.key }) }));
  for (const { c, box } of controls) {
    fillSettingDefault(c.key);
    try {
      c.render(box, state, (v) => updateSettings({ [c.key]: v }));
    } catch (e) { console.error(e); }
  }
  const mainCtl = controls.filter((x) => x.c.section !== 'advanced').map((x) => x.box);
  const advCtl = controls.filter((x) => x.c.section === 'advanced').map((x) => x.box);
  const methodField = h('div', { class: 'field' }, h('label', { text: S.method }), mSel);
  const symField = h('div', { class: 'field' },
    h('label', { class: 'check' }, symChk, h('span', { text: S.symmetrize })),
    h('div', { class: 'lbl', style: 'margin-top:8px', text: S.tolerance }),
    h('div', { class: 'tol-row' }, tolIn, tolBtn),
    h('div', { class: 'note', text: S.symHelp }));
  const adv = h('details', { class: 'adv' },
    h('summary', { text: S.advanced }),
    methodField, symField,
    advCtl);

  const est = h('div', { class: 'estimate' });

  // actions (registry.js): 「計算」 = section 'basic', 「発展」 = section 'advanced'
  const acts = allActions().map((a) => {
    const num = h('span', { class: 'a-num' });
    const b = h('button', { class: 'action', type: 'button', 'data-kind': a.kind || a.id, 'data-action': a.id },
      num, h('span', { class: 'a-title', text: a.title }), h('span', { class: 'a-desc', text: a.desc }));
    b.addEventListener('click', () => {
      if (a.onClick) a.onClick(state);
      else runJob(a.kind);
    });
    return { a, b, num };
  });
  const basicBox = h('div', { class: 'actions' }, acts.filter((x) => x.a.section !== 'advanced').map((x) => x.b));
  const advActs = acts.filter((x) => x.a.section === 'advanced');
  let advBox = null;
  if (advActs.length) {
    advBox = h('details', { class: 'adv-actions' },
      h('summary', { class: 'sec-title', text: S.advancedActionsTitle }),
      h('div', { class: 'actions' }, advActs.map((x) => x.b)));
    try { advBox.open = window.localStorage.getItem(ADV_OPEN_KEY) === '1'; } catch (e) { /* storage unavailable */ }
    advBox.addEventListener('toggle', () => {
      try { window.localStorage.setItem(ADV_OPEN_KEY, advBox.open ? '1' : '0'); } catch (e) { /* storage unavailable */ }
    });
  }

  // job card
  const jcKind = h('span', { class: 'jc-kind' });
  const jcTime = h('span', { class: 'jc-time' });
  const jcStage = h('div', { class: 'jc-stage' });
  const jcProg = h('div', { class: 'progress' }, h('div'));
  const jcPlotTitle = h('div', { class: 'jc-plot-title' });
  const jcPlot = h('div', { class: 'jc-plot' });
  const jcStop = h('button', { class: 'btn btn-small btn-danger', type: 'button', text: S.stop });
  jcStop.addEventListener('click', cancelJob);
  const jobcard = h('div', { class: 'jobcard', hidden: true },
    h('div', { class: 'jc-head' }, h('div', null, h('span', { class: 'pulse' }), jcKind), jcStop),
    h('div', { class: 'jc-head' }, jcStage, jcTime),
    jcProg, jcPlotTitle, jcPlot);

  root.append(
    h('div', { class: 'sec-title', text: S.settingsTitle }),
    theory, xcField, basis, chargeSpin, ...mainCtl, adv, est, jobcard,
    h('div', { class: 'sec-title', text: S.actionsTitle }),
    basicBox,
  );
  if (advBox) root.append(advBox);
  el = { theory, basis, chargeSpin, methodField, symField, theoryBtns, theoryNote, theories, xcSel, xcNote, xcField, bSel, bNote, ch, sp, spinInfo, mSel, symChk, tolIn, est,
    acts, advBox, controls, jobcard, jcKind, jcTime, jcStage, jcProg, jcPlotTitle, jcPlot, jcStop };

  on(['settings', 'structure', 'meta', 'estimate'], renderSettings);
  on(['estimate', 'estimatePending', 'structure', 'settings'], renderEstimate);
  on(['estimate', 'structure', 'settings', 'job', 'results'], renderActions);
  on(['job'], renderJob);
  setInterval(tickJob, 500);
  renderSettings(state);
  renderEstimate(state);
  renderActions(state);
  renderJob(state);
}

function renderSettings(st) {
  const s = st.settings;
  if (!s) return;
  const meta = st.meta;
  for (const id of Object.keys(el.theoryBtns)) el.theoryBtns[id].classList.toggle('on', s.theory === id);
  const th = el.theories.find((x) => x.id === s.theory);
  const tnote = [th && th.note ? th.note : '', isCorrelated(s.theory) ? S.corrRefNote : ''].filter(Boolean).join(' ');
  el.theoryNote.textContent = tnote;
  el.theoryNote.hidden = !tnote;
  // a crystal (stage SF) has its own setting controls: the molecular ones are hidden
  const molecule = structureKind(st) === 'molecule';
  for (const x of [el.theory, el.basis, el.chargeSpin, el.methodField, el.symField]) x.hidden = !molecule;
  el.xcField.hidden = !molecule || s.theory !== 'dft';
  el.xcSel.value = s.xc;
  const f = (meta.functionals || []).find((x) => x.id === s.xc);
  el.xcNote.textContent = f && f.note ? f.note : '';
  el.bSel.value = s.basis;
  const b = (meta.basis_sets || []).find((x) => x.id === s.basis);
  el.bNote.textContent = b && b.note ? b.note : '';
  if (document.activeElement !== el.ch.input) el.ch.input.value = s.charge;
  if (document.activeElement !== el.sp.input) el.sp.input.value = s.spin;
  el.mSel.value = s.method;
  el.symChk.checked = st.symmetrize;
  if (document.activeElement !== el.tolIn) el.tolIn.value = shownTolerance(st);
  // spin info
  const m = (s.spin | 0) + 1;
  let html = `${esc(S.spinHelp)}<br><b>${esc(t('multiplicity', { m, name: multName(m) }))}</b>`;
  // always from the current structure and charge (an estimate may still belong to the previous molecule)
  const N = st.structure && typeof st.structure.n_electrons === 'number' ? st.structure.n_electrons - (s.charge | 0)
    : st.estimate && typeof st.estimate.n_electrons === 'number' ? st.estimate.n_electrons : null;
  if (N !== null && (N - s.spin) % 2 === 0 && s.spin <= N) {
    html += `${COMMA}${esc(t('spinCounts', { a: (N + s.spin) / 2, b: (N - s.spin) / 2 }))}`;
  }
  el.spinInfo.innerHTML = html;
  // registered setting controls
  for (const { c, box } of el.controls) {
    fillSettingDefault(c.key);
    box.hidden = !kindMatches(c, st);
    if (c.update) {
      try { c.update(st); } catch (e) { console.error(e); }
    }
  }
}

/** A registered setting missing from state.settings takes the server default (meta.defaults). */
function fillSettingDefault(key) {
  const s = state.settings;
  if (!s || s[key] !== undefined) return;
  const d = state.meta && state.meta.defaults && state.meta.defaults.settings;
  if (d && d[key] !== undefined) { s[key] = d[key]; return; }
  // settings of other structure kinds (crystal): meta.defaults_by_kind
  const byKind = state.meta && state.meta.defaults_by_kind;
  if (byKind) {
    for (const k of Object.keys(byKind)) {
      if (byKind[k] && byKind[k][key] !== undefined) { s[key] = byKind[k][key]; return; }
    }
  }
}

function renderEstimate(st) {
  const e = st.estimate;
  el.est.classList.remove('bad');
  if (!st.structure) {
    el.est.textContent = S.needMolecule;
    return;
  }
  if (!e) {
    el.est.textContent = S.estimating;
    return;
  }
  if (!e.ok) {
    el.est.classList.add('bad');
    el.est.textContent = e.message || S.unknownError;
    return;
  }
  // Line 1: the backend's one-sentence hint (basis size + qualitative), used as given.
  // Line 2: the per-action seconds.  Neither repeats the other.
  let first = e.hint ? String(e.hint).trim() : (typeof e.nao === 'number' ? t('nao', { n: e.nao }) : '');
  if (first && !/[．。.!！?？]$/.test(first)) first += L('．', '.'); // i18n-ok: ends of a sentence in both languages
  let html = first ? `<div class="est-hint">${esc(first)}</div>` : '';
  const sec = e.seconds || {};
  // actions with `estimate: true` (key from meta.estimate_keys) or their own `estimateKey`
  const items = numberedActions(st)
    .map(([n, a]) => [n, a, a.estimateKey || (a.estimate ? estimateKey(a.kind, e) : null)])
    .filter(([, a, k]) => k && typeof sec[k] === 'number' && !blockReason(a.kind, st, true))
    .map(([n, , k]) => `<span class="est-t${e.cost && e.cost[k] === 'heavy' ? ' heavy' : ''}">${circled(n)} ${esc(fmtDuration(sec[k]))}</span>`);
  const pending = st.estimatePending ? ` <span class="sub">(${esc(S.estimating)})</span>` : '';
  if (items.length) html += `<div class="est-times"><span class="est-lab">${esc(S.estTimes)}</span> ${items.join(`<span class="est-sep">${COMMA}</span>`)}${pending}</div>`;
  else html += pending;
  el.est.innerHTML = html;
}

/** Actions shown for the current structure kind, with their numbers 1, 2, … (basic, then advanced). */
function numberedActions(st) {
  let n = 0;
  return allActions().filter((a) => kindMatches(a, st) && actionVisible(a, st)).map((a) => [++n, a]);
}

/** An action may hide itself for some structures (spec.visible(state); stage SF: 「分子から結晶へ」 only for chains). */
function actionVisible(a, st) {
  if (typeof a.visible !== 'function') return true;
  try { return !!a.visible(st); } catch (e) { console.error(e); return false; }
}

/** Why an action cannot run right now ('' = it can). */
export function blockReason(kind, st, ignoreJob) {
  if (!st.structure) return S.needMolecule;
  if (!ignoreJob && jobRunning()) return S.jobRunning;
  if (!ignoreJob && st.estimate && st.estimate.ok === false) return st.estimate.message || S.unknownError;
  const a = actionFor(kind);
  return a && a.blockReason ? a.blockReason(st) || '' : '';
}

function renderActions(st) {
  const nums = new Map(numberedActions(st).map(([n, a]) => [a.id, n]));
  let advShown = 0;
  for (const { a, b, num } of el.acts) {
    const shown = nums.has(a.id);
    b.hidden = !shown;
    if (!shown) continue;
    if (a.section === 'advanced') advShown++;
    num.textContent = String(nums.get(a.id));
    const why = blockReason(a.kind || a.id, st);
    b.disabled = !!why;
    b.title = why;
    b.classList.toggle('done', actionDone(a, st));
  }
  if (el.advBox) el.advBox.hidden = !advShown;
}

function renderJob(st) {
  const j = st.job;
  const running = j && j.status === 'running';
  el.jobcard.hidden = !running;
  el.est.hidden = !!running; // the job card takes the place of the estimate hint
  if (!running) return;
  el.jcKind.textContent = S.kindNames[j.kind] || j.kind;
  el.jcStage.textContent = j.cancelling ? S.stopping : j.stage || '…';
  el.jcStop.disabled = !!j.cancelling;
  const spec = jobSpec(j.kind);
  if (j.progress && typeof j.progress.fraction === 'number') {
    el.jcProg.classList.remove('indet');
    el.jcProg.firstChild.style.width = `${Math.round(j.progress.fraction * 100)}%`;
    if (j.progress.text && !(spec && spec.progressText === false)) el.jcStage.textContent = `${j.stage || ''} ${j.progress.text}`.trim();
  } else {
    el.jcProg.classList.add('indet');
  }
  let pts;
  const plot = spec && spec.jobPlot ? spec.jobPlot(j) : null;
  if (plot) {
    el.jcPlotTitle.textContent = plot.title || '';
    pts = plot.points || [];
  } else if (j.ccIters.length) {
    el.jcPlotTitle.textContent = S.plotCc;
    pts = j.ccIters.map((c) => ({ x: c.cycle, y: c.e * HA_EV }));
  } else {
    el.jcPlotTitle.textContent = S.plotScf;
    pts = j.scfIters.map((c) => ({ x: c.cycle, y: c.e * HA_EV }));
  }
  el.jcPlotTitle.hidden = !pts.length;
  el.jcPlot.innerHTML = pts.length ? linePlot(pts, { width: 270, height: 104, highlight: pts.length - 1 }) : '';
  tickJob();
}

function tickJob() {
  const j = state.job;
  if (!j || j.status !== 'running') return;
  const el2 = el.jcTime;
  const s = (j.elapsed || 0) + (Date.now() - (j.polledAt || Date.now())) / 1000;
  el2.textContent = t('elapsed', { t: fmtTime(s) });
}

