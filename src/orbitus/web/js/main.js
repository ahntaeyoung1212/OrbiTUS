// Entry point: boot, restore state, header, tabs, drag & drop, keyboard.
import { api, netHooks } from './api.js';
import { S, t, L, LANG } from './strings.js';
import { h, esc, safeHtml } from './format.js';
import { state, on, set, touch, jobRunning, mark } from './store.js';
import { Viewer } from './viewer.js';
import { ctx, applyNewStructure, restoreLoadOptions, loadFile, loadExample, openWorkspace, resumeJob, stepOrbital, sanitizeSettings, onConn, setConn, scheduleEstimate, stopVibration } from './actions.js';
import { addLog, toast } from './ui.js';
import { initLeft } from './panel-left.js';
import { initViewerPanel } from './panel-viewer.js';
import { initSettings, openSettingsDialog, showWorkspace } from './settings-dialog.js';
import { initSamplePicker, closeSamplePicker } from './sample-picker.js';
import { restoreAfterReload } from './handover.js';
import { allTabs, tabVisible, freshResults, restoredResults, settingsFromResults } from './registry.js';
import './features/index.js'; // registers the tabs, actions, job kinds, … of every feature

// ---- self-test mode (?selftest=1): collect every error from the very start ----
const SELFTEST = new URLSearchParams(location.search).get('selftest') === '1';
if (SELFTEST) {
  const errs = [];
  window.__orbitusSelfTestErrors = errs;
  window.addEventListener('error', (e) => {
    errs.push(`error: ${e.message || (e.target && e.target.src) || 'resource'}${e.filename ? ` (${e.filename}:${e.lineno})` : ''}`);
  }, true);
  window.addEventListener('unhandledrejection', (e) => {
    const r = e.reason;
    errs.push(`unhandledrejection: ${r && r.stack ? r.stack : String(r)}`);
  });
  const orig = console.error.bind(console);
  console.error = (...args) => {
    try { errs.push(`console.error: ${args.map((a) => (a && a.stack) || String(a)).join(' ')}`); } catch (err) { /* ignore */ }
    orig(...args);
  };
}

function showConnOverlay(mode) {
  const ov = document.getElementById('conn-overlay');
  if (!mode) {
    ov.hidden = true;
    return;
  }
  ov.hidden = false;
  ov.innerHTML = '';
  const btn = h('button', { class: 'btn btn-primary', type: 'button', text: S.retry });
  btn.addEventListener('click', () => (mode === 'boot' ? boot() : ping()));
  ov.append(h('div', { class: 'conn-box' },
    h('h2', { text: S.networkError }),
    h('p', { text: mode === 'boot' ? S.networkRetry : S.connLost }),
    btn));
}

let pingTimer = null;
async function ping() {
  clearTimeout(pingTimer);
  try {
    await api.meta();
    setConn('ok');
  } catch (e) {
    // a restarted server has a new token and a new session: reload the page
    if (e.status === 403) location.reload();
    else pingTimer = setTimeout(ping, 3000);
  }
}

let bootTimer = null;
async function boot() {
  clearTimeout(bootTimer);
  let meta;
  let st;
  mark('boot_fetch_start');
  try {
    [meta, st] = await Promise.all([api.meta(), api.state()]);
    mark('meta_state_answered');
  } catch (e) {
    showConnOverlay('boot');
    bootTimer = setTimeout(boot, 3000);
    return;
  }
  showConnOverlay(null);
  state.conn = 'ok';
  start(meta, st);
}

let started = false;
function start(meta, st) {
  if (started) return;
  started = true;
  state.meta = meta;
  state.results = freshResults();
  const d = meta.defaults || {};
  state.settings = Object.assign({ theory: 'hf', xc: 'b3lyp', basis: 'sto-3g', charge: 0, spin: 0, method: 'auto' }, d.settings || {});
  state.symmetrize = d.symmetrize !== undefined ? !!d.symmetrize : true;
  state.tolerance = typeof d.tolerance === 'number' ? d.tolerance : 0.1;

  ctx.viewer = new Viewer(document.getElementById('viewer'));
  mark('viewer_created');
  window.orbitus = { state, ctx }; // for debugging from the browser console
  initHeader();
  initTabs();
  initLeft();
  initViewerPanel();
  initTabPages();
  initDrop();
  initKeys();
  netHooks.down = () => setConn('down');
  netHooks.up = () => setConn('ok');
  setInterval(() => { if (state.conn === 'ok' && !jobRunning()) api.meta().catch((e) => { if (e.status === 403) location.reload(); }); }, 5000);
  onConn((c) => {
    if (c === 'down') {
      showConnOverlay('lost');
      ping();
    } else showConnOverlay(null);
  });
  addLog('info', `${meta.app ? meta.app.name : 'OrbiTUS'} ${meta.app ? meta.app.version : ''}`);

  // restore
  if (st && st.structure) {
    const R = st.results || {};
    const resSettings = settingsFromResults(R);
    if (resSettings) state.settings = Object.assign({}, state.settings, resSettings);
    else {
      state.settings.spin = st.structure.suggested_spin || 0;
      state.settings.charge = st.structure.suggested_charge || 0;
    }
    restoreLoadOptions(state, st);
    applyNewStructure(st.structure, { keepResults: true });
    state.results = restoredResults(R);
    touch('results', 'settings');
    scheduleEstimate();
    addLog('info', L(`状態を復元しました: ${st.structure.name}`, `State restored: ${st.structure.name}`));
  }
  if (st && st.job && st.job.status === 'running') {
    resumeJob(st.job);
  }
  if (restoreAfterReload(state)) scheduleEstimate(); // after a change of the language
  state.settings = sanitizeSettings(state.settings);
  touch('meta', 'structure', 'settings', 'results', 'tab');
  mark('start_done');
  if (SELFTEST) {
    import('./selftest.js')
      .then((m) => m.runSelfTest())
      .catch((e) => console.error('selftest', e));
  }
}

function initHeader() {
  document.getElementById('brand-name').alt = S.appName;
  document.getElementById('brand-sub').textContent = S.appSub;
  const openBtn = document.getElementById('btn-open');
  const sampBtn = document.getElementById('btn-samples');
  const wsBtn = document.getElementById('btn-workspace');
  const setBtn = document.getElementById('btn-settings');
  const fileIn = document.getElementById('file-input');
  openBtn.textContent = S.openFile;
  sampBtn.textContent = `${S.samples} ▾`;
  wsBtn.textContent = S.openWorkspace;
  setBtn.textContent = S.settingsButton;
  openBtn.addEventListener('click', () => fileIn.click());
  fileIn.addEventListener('change', () => {
    if (fileIn.files && fileIn.files[0]) loadFile(fileIn.files[0]);
    fileIn.value = '';
  });
  initSamplePicker(loadExample);
  wsBtn.addEventListener('click', openWorkspace);
  setBtn.addEventListener('click', () => { openSettingsDialog(); });
  showWorkspace(state.meta.workspace);
  initSettings();
  on(['structure', 'estimate', 'settings'], renderMolInfo);
  on(['job'], (st) => {
    const busy = jobRunning();
    openBtn.disabled = busy;
    sampBtn.disabled = busy;
    if (busy) closeSamplePicker();
    openBtn.title = busy ? S.jobRunning : '';
    sampBtn.title = busy ? S.jobRunning : '';
  });
  renderMolInfo(state);
}

function renderMolInfo(st) {
  const box = document.getElementById('molinfo');
  const s = st.structure;
  if (!s) {
    box.innerHTML = `<span class="empty">${esc(S.noMolecule)}</span>`;
    return;
  }
  if (s.kind === 'crystal') { // stage SF: space group and valence electrons of the primitive cell
    const nVal = typeof s.n_electrons === 'number' ? s.n_electrons : '–';
    box.innerHTML =
      `<span class="formula">${safeHtml(s.formula_html || s.formula)}</span>` +
      `<span class="chip">${esc(L('空間群', 'Space group'))} <b>${safeHtml((s.spacegroup && s.spacegroup.symbol_html) || '–')}</b></span>` +
      `<span class="chip num">${esc(t('atomsCount', { n: s.natoms }))}</span>` +
      `<span class="chip num">${L(`価電子 <b>${nVal}</b> 個`, `<b>${nVal}</b> valence ${nVal === 1 ? 'electron' : 'electrons'}`)}</span>` +
      nameSpan(s, s.label ? s.label.replace(/\s*\([^()]*\)\s*$/, '') || s.label : s.name);
    return;
  }
  const pg = s.point_group || {};
  const nel = typeof s.n_electrons === 'number' ? s.n_electrons - (st.settings ? st.settings.charge | 0 : 0)
    : st.estimate && typeof st.estimate.n_electrons === 'number' ? st.estimate.n_electrons : '–';
  box.innerHTML =
    `<span class="formula">${safeHtml(s.formula_html || s.formula)}</span>` +
    `<span class="chip">${esc(S.pointGroup)} <b>${safeHtml(pg.label_html || pg.schoenflies || '–')}</b></span>` +
    `<span class="chip num">${esc(t('atomsCount', { n: s.natoms }))}</span>` +
    `<span class="chip num">${esc(t('electronsCount', { n: nel }))}</span>` +
    nameSpan(s, molName(s));
}

/** The name may end in an ellipsis: in English, where names are longer, the tooltip has it whole. */
function nameSpan(s, shown) {
  const title = LANG === 'en' && shown !== s.name ? `${shown} / ${s.name}` : s.name;
  return `<span class="molname" title="${esc(title)}">${esc(shown)}</span>`;
}

/** Name in the header: a bundled sample shows its Japanese label without the note in
 * parentheses (「酸素分子」), a file its name. structure.name itself stays (folders use it). */
function molName(s) {
  if (s.example && state.meta && state.meta.examples) {
    const ex = state.meta.examples.find((e) => e.id === s.example);
    if (ex && ex.label) return ex.label.replace(/\s*\([^()]*\)\s*$/, '') || ex.label;
  }
  return s.name;
}

// Tabs come from the registry (registry.js registerTab): one button (data-tab) and one
// div.tab-page#page-<id> each, sorted by order.  A tab whose visible(state) is false, or whose
// structureKinds do not include the current structure, is hidden; if it was the current tab,
// the first visible tab is selected.  Two rows: 'main' (tabs always present, filling the width,
// as in 0.2.3) and 'extra' (result tabs with a visible() callback: natural width, left-aligned;
// the row takes no space while none of its tabs is shown).  registerTab({row}) overrides.
let tabBtns = {};
let extraRow = null;
function tabRow(tab) {
  if (tab.row === 'main' || tab.row === 'extra') return tab.row;
  return typeof tab.visible === 'function' ? 'extra' : 'main';
}

function initTabs() {
  const nav = document.getElementById('tabs');
  const pages = document.getElementById('tab-pages');
  const mainRow = h('div', { class: 'tab-row tab-row-main' });
  extraRow = h('div', { class: 'tab-row tab-row-extra', hidden: true });
  nav.append(mainRow, extraRow);
  tabBtns = {};
  if (!allTabs().some((tab) => tab.id === state.tab) && allTabs().length) state.tab = allTabs()[0].id;
  for (const tab of allTabs()) {
    const b = h('button', { type: 'button', role: 'tab', text: tab.label, 'data-tab': tab.id });
    b.addEventListener('click', () => set('tab', tab.id));
    tabBtns[tab.id] = b;
    (tabRow(tab) === 'extra' ? extraRow : mainRow).append(b);
    pages.append(h('div', { class: 'tab-page', id: `page-${tab.id}`, role: 'tabpanel', hidden: tab.id !== state.tab }));
  }
  on(['tab', 'structure', 'results', 'settings', 'meta', 'job'], renderTabs);
}

function renderTabs(st) {
  const tabs = allTabs();
  const shown = tabs.filter((tab) => tabVisible(tab, st));
  if (shown.length && !shown.some((tab) => tab.id === st.tab)) {
    set('tab', shown[0].id); // renderTabs runs again with the new tab
    return;
  }
  for (const tab of tabs) {
    const b = tabBtns[tab.id];
    const on_ = st.tab === tab.id;
    b.hidden = shown.indexOf(tab) < 0;
    b.classList.toggle('on', on_);
    b.setAttribute('aria-selected', on_ ? 'true' : 'false');
    document.getElementById(`page-${tab.id}`).hidden = !on_;
  }
  extraRow.hidden = !shown.some((tab) => tabRow(tab) === 'extra');
}

/** Run each tab's init(pageEl) once, in tab order (after the pages exist). */
function initTabPages() {
  for (const tab of allTabs()) {
    if (typeof tab.init !== 'function') continue;
    try {
      tab.init(document.getElementById(`page-${tab.id}`));
    } catch (e) {
      console.error(e);
    }
  }
}

function initDrop() {
  const ov = document.getElementById('drop-overlay');
  document.getElementById('drop-text').textContent = S.dropOverlay;
  let depth = 0;
  const hasFiles = (e) => e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types || [], 'Files') >= 0;
  window.addEventListener('dragenter', (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    depth++;
    ov.hidden = false;
  });
  window.addEventListener('dragover', (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
  });
  window.addEventListener('dragleave', () => {
    depth = Math.max(0, depth - 1);
    if (!depth) ov.hidden = true;
  });
  window.addEventListener('drop', (e) => {
    e.preventDefault();
    depth = 0;
    ov.hidden = true;
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) loadFile(f);
  });
}

function initKeys() {
  document.addEventListener('keydown', (e) => {
    const tg = e.target;
    if (tg && (tg.tagName === 'INPUT' || tg.tagName === 'SELECT' || tg.tagName === 'TEXTAREA' || tg.isContentEditable)) return;
    if (document.querySelector('.modal-back')) return;
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      const cur = allTabs().find((tab) => tab.id === state.tab);
      if (!state.results.scf || !(cur && cur.orbitalKeys)) return;
      e.preventDefault();
      stepOrbital(e.key === 'ArrowUp' ? 1 : -1);
    } else if (e.key === 'Escape') {
      if (state.mode !== null) stopVibration();
    }
  });
}

window.addEventListener('error', (e) => {
  try { addLog('error', `JS: ${e.message}`); } catch (err) { /* ignore */ }
});

if (typeof $3Dmol === 'undefined') {
  document.body.innerHTML = `<p style="padding:40px;font:16px sans-serif">${L('3Dmol.js を読み込めませんでした．', '3Dmol.js could not be loaded.')}</p>`;
} else {
  boot();
}
export { toast };
