// Self-test harness (only loaded with ?selftest=1): runs the steps registered with
// registerSelfTest (registry.js; the core steps are in features/core-selftest.js) in order,
// records one step per check and posts a report to /api/selftest/report.
// Each step gets `harness` (below) as its argument: helpers that act like a student.
import { api } from './api.js';
import { S, t, LANG } from './strings.js';
import { h } from './format.js';
import { state, marks, flushNow } from './store.js';
import { ctx } from './actions.js';
import { allSelfTests, problems } from './registry.js';

const STEP_TIMEOUT = 60000;
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
/** Wait, then run the store's pending flush: elements held from before are up to date afterwards. */
const sleep = (ms) => delay(ms).then(() => { flushNow(); scanLanguage(); });

async function waitFor(cond, timeout, what) {
  const t0 = Date.now();
  for (;;) {
    let v = null;
    flushNow(); // conditions may read elements held from before (see $ / $$ below)
    try { v = cond(); } catch (e) { v = null; }
    if (v) {
      scanLanguage();
      return v;
    }
    if (Date.now() - t0 > (timeout || 30000)) throw new Error(`timeout: ${what || 'condition'}`);
    await delay(100);
  }
}

function check(cond, msg) {
  if (!cond) throw new Error(msg);
}

// Every DOM read of the self-test goes through $ / $$, which first run the store's pending
// flush (flushNow): the panels render from the state synchronously inside that flush, so
// what is read reflects the state at the moment of the read. Without it the read can see
// the previous render when the window is hidden or occluded (no requestAnimationFrame,
// WebKit delays the store's 60 ms timer to about 1 s); measured: o2_uhf read the caption
// of the H2O HOMO ("1b1 MO 5") in 3 of 12 hidden runs. The step files use the harness's
// $ / $$ only, never document.querySelector or element.querySelector (tests/test_selftest.py
// checks it).
const $ = (sel, root) => {
  flushNow();
  return (root || document).querySelector(sel);
};
const $$ = (sel, root) => {
  flushNow();
  return Array.prototype.slice.call((root || document).querySelectorAll(sel));
};

// ---------- language ----------
// Steps find texts by string key, so that they run in every language of the page:
//   T.str(key, vars)               the text itself (strings.js t(); an unknown key throws)
//   T.textIs(el, key, vars)        does the element contain that text?  A placeholder missing in vars
//                                  matches anything; tags in the string (<sub>) are ignored
//   T.byText(sel, key, vars, root) the first element of `sel` that contains it, or undefined
//   T.waitText(sel, key, vars, ms) waits for such an element
function str(key, vars) {
  check(S[key] !== undefined, `no string with the key "${key}"`);
  return vars ? t(key, vars) : S[key];
}

const squeeze = (s) => String(s).replace(/\s+/g, ' ').trim();

export function textPattern(key, vars) {
  const s = squeeze(str(key, vars).replace(/<\/?\w+[^>]*>/g, ''));
  const quote = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return new RegExp(s.split(/\{\w+(?:\|[^{}]*)?\}/).map(quote).join('.*?'));
}

const textIs = (el, key, vars) => !!el && textPattern(key, vars).test(squeeze(el.textContent));

function byText(sel, key, vars, root) {
  const re = textPattern(key, vars);
  return $$(sel, root).find((e) => re.test(squeeze(e.textContent)));
}

const waitText = (sel, key, vars, ms) => waitFor(() => byText(sel, key, vars), ms || 5000, `text "${key}" in ${sel}`);

// English page: Japanese text that a student could see fails the step.  Looked at after every step and
// after every sleep / waitFor inside it (dialogs, toasts): text and SVG text, tooltips, placeholders,
// field values and options of visible elements, the diagram in an iframe, and new lines of the log.
// Japanese on purpose: elements inside [data-ja-ok], and the strings given to T.allowJapanese(text).
const JAPANESE = /[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]/;
const allowed = new Set();
let found = new Map(); // snippet -> where
let logSeen = 0;

function allowJapanese(text) {
  if (JAPANESE.test(text || '')) allowed.add(String(text));
}

/** The first stretch of Japanese in a text (allowed strings removed), with a little context; or ''. */
function japaneseIn(text) {
  let s = String(text || '');
  for (const a of allowed) s = s.split(a).join('');
  const i = s.search(JAPANESE);
  return i < 0 ? '' : squeeze(s.slice(Math.max(0, i - 15), i + 45));
}

function shown(el) {
  if (!el || !el.getClientRects().length || el.closest('[data-ja-ok]')) return false;
  const st = getComputedStyle(el);
  return st.visibility !== 'hidden' && st.display !== 'none';
}

function scanLanguage() {
  if (LANG === 'ja') return;
  const note = (text, where) => {
    const s = japaneseIn(text);
    if (s && !found.has(s)) found.set(s, where);
  };
  const place = (el) => {
    const box = el.closest('#right .tab-page, .modal, #left, #header, #center, #toasts');
    if (!box) return 'page';
    return box.classList.contains('tab-page') ? `tab ${box.id.slice(5)}` : box.classList.contains('modal') ? 'dialog' : box.id;
  };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!JAPANESE.test(n.data)) continue;
    const el = n.parentElement;
    // the options of a closed list have no box of their own
    if (/^(SCRIPT|STYLE)$/.test(el.tagName) || !shown(el.closest('select') || el)) continue;
    note(n.data, place(el));
  }
  for (const el of document.querySelectorAll('[title], [placeholder], [aria-label], [alt], input, textarea, iframe')) {
    const texts = ['title', 'placeholder', 'aria-label', 'alt'].map((a) => el.getAttribute(a));
    if (el.tagName === 'IFRAME' && el.srcdoc) texts.push(new DOMParser().parseFromString(el.srcdoc, 'text/html').body.textContent);
    else if (/^(INPUT|TEXTAREA)$/.test(el.tagName)) texts.push(el.value);
    if (texts.some((x) => x && JAPANESE.test(x)) && shown(el)) texts.forEach((x) => note(x, place(el)));
  }
  for (; logSeen < state.log.length; logSeen++) note(state.log[logSeen].text, 'tab log');
}

/** What was found since the last call: [{text, where}]. */
function takeJapanese() {
  scanLanguage();
  const out = Array.from(found, ([text, where]) => ({ text, where }));
  found = new Map();
  return out;
}

// ---------- banner ----------
let banner = null;
function showBanner(text, done) {
  if (!banner) {
    banner = h('div', { id: 'selftest-banner', role: 'status' });
    document.body.append(banner);
  }
  banner.textContent = text;
  banner.className = done ? 'done' : '';
}

// ---------- UI helpers (the same elements a student clicks) ----------
/** The left-panel button of an action, by its job kind (data-kind) or action id. */
function actionButton(kind) {
  return $(`#left .action[data-kind="${kind}"]`) || $(`#left .action[data-action="${kind}"]`);
}

async function openPicker() {
  const panel = $('#samples-menu');
  check(!$('#btn-samples').disabled, 'sample button is disabled');
  if (panel.hidden) $('#btn-samples').click();
  await waitFor(() => !panel.hidden, 2000, 'sample picker open');
  return panel;
}

/** Like a student: open 「サンプル分子」, click the entry (scrolled into view). */
async function loadExampleViaMenu(id) {
  const before = state.structure ? state.structure.revision : -1;
  const panel = await openPicker();
  const btn = $(`#samples-menu button[data-id="${id}"]`);
  check(btn, `sample picker entry ${id} missing`);
  check(btn.offsetParent !== null, `sample picker entry ${id} not visible`);
  btn.scrollIntoView({ block: 'nearest' });
  await sleep(30);
  btn.click();
  flushNow();
  check(panel.hidden, 'sample picker still open after the click');
  return waitFor(() => state.structure && state.structure.revision !== before && state.structure, 30000, `structure ${id}`);
}

/** Type into the picker's search field and press Enter: the first hit must be ``id``. */
async function loadExampleViaSearch(query, id) {
  const before = state.structure ? state.structure.revision : -1;
  await openPicker();
  const input = $('#sample-search');
  check(input && document.activeElement === input, 'search field has no focus');
  input.value = query;
  input.dispatchEvent(new Event('input'));
  await sleep(30);
  const first = $$('#samples-menu .sp-item').find((b) => !b.hidden);
  check(first && first.getAttribute('data-id') === id, `search "${query}": first hit ${first ? first.getAttribute('data-id') : 'none'} (expected ${id})`);
  input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
  return waitFor(() => state.structure && state.structure.revision !== before && state.structure, 30000, `structure ${id}`);
}

/** Click the action of `kind`, confirm the heavy-cost dialog if it appears, wait until the job has finished. */
async function runAction(kind) {
  const prev = state.job ? state.job.id : null;
  const b = actionButton(kind);
  check(b && !b.disabled, `action ${kind} is disabled: ${b ? b.title : 'missing'}`);
  b.click();
  await waitFor(() => (state.job && state.job.id !== prev) || $('.modal-back .modal-foot .btn-primary'), 10000, `${kind} start`);
  if (!(state.job && state.job.id !== prev)) {
    $('.modal-back .modal-foot .btn-primary').click();
    await waitFor(() => state.job && state.job.id !== prev, 10000, `${kind} start after confirm`);
  }
  const j = state.job;
  await waitFor(() => j.status !== 'running', STEP_TIMEOUT - 5000, `${kind} finish`);
  check(j.status === 'done', `${kind} ended with status ${j.status}`);
  await sleep(150); // let the store flush and panels render
  return j;
}

async function waitSettled() {
  await waitFor(() => !(state.job && state.job.status === 'running'), 60000, 'idle');
  // without a structure there is no estimate to wait for
  if (state.structure) await waitFor(() => state.estimate && !state.estimatePending, 10000, 'estimate');
}

const now = () => Math.round(performance.now());
function markList(names, base) {
  return names.filter((n) => marks[n] !== undefined).map((n) => `${n} ${marks[n] - (base || 0)}`).join(', ');
}

function setTheory(id) {
  const b = $('#left button[data-theory="' + id + '"]');
  check(b, 'theory button ' + id + ' missing');
  b.click();
  return sleep(450); // store flush + debounced estimate
}

function tabButton(id) {
  return $(`#tabs button[data-tab="${id}"]`);
}

function setHfSto3g() {
  setTheory('hf');
  const sel = $$('#left select').find((s) => Array.prototype.some.call(s.options, (o) => o.value === 'sto-3g'));
  if (sel && sel.value !== 'sto-3g') {
    sel.value = 'sto-3g';
    sel.dispatchEvent(new Event('change'));
  }
  // a leftover solvent or D3(BJ) setting would change the reference numbers (and MP2 refuses D3)
  for (const key of ['dispersion', 'solvent']) {
    const s = $(`#left .setting-ctl[data-key="${key}"] select`);
    if (s && s.value !== 'none' && Array.prototype.some.call(s.options, (o) => o.value === 'none')) {
      s.value = 'none';
      s.dispatchEvent(new Event('change'));
    }
  }
}

// ---------- clicks at a position ----------
/** Notes of the running step; they are added to its detail when it fails. */
let notes = [];
const note = (text) => { notes.push(String(text)); };

function nameOf(e) {
  if (!e) return 'nothing (outside the window)';
  const cls = (e.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean).map((c) => `.${c}`).join('');
  return `${e.tagName.toLowerCase()}${e.id ? `#${e.id}` : ''}${cls}`;
}

function spot(sel) {
  const el = $(sel);
  check(el, `not on screen: ${sel}`);
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2;
  const y = r.top + r.height / 2;
  return { el, x, y, top: document.elementFromPoint(x, y) };
}

/** Close the message that covers a spot, like a student; false if none does. */
async function closeMessageAt(p) {
  const msg = p.top && p.top.closest('.toast');
  if (!msg) return false;
  $('.x', msg).click();
  await sleep(50);
  return true;
}

/**
 * Click like a mouse at the centre of the element `sel`, for diagrams that look up the element under the
 * pointer.  First it closes a message lying on it or scrolls it into view, as a student would; an element
 * that still cannot be reached with the mouse fails the step.
 */
async function clickAt(sel) {
  let p = spot(sel);
  for (let k = 0; k < 6 && p.top !== p.el; k++) {
    note(`${sel} at ${Math.round(p.x)},${Math.round(p.y)} was under ${nameOf(p.top)}`);
    if (!(await closeMessageAt(p))) {
      p.el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      await sleep(50);
    }
    p = spot(sel);
  }
  check(p.top === p.el, `${sel} cannot be clicked: ${nameOf(p.top)} is at its place`);
  note(`clicked ${sel} at ${Math.round(p.x)},${Math.round(p.y)}`);
  const o = { clientX: p.x, clientY: p.y, button: 0, bubbles: true, pointerId: 1, isPrimary: true };
  p.el.dispatchEvent(new PointerEvent('pointerdown', o));
  p.el.dispatchEvent(new PointerEvent('pointerup', o));
}

/** Where the page stood when a step failed: window, tab, scroll position, messages, notes of the step. */
function situation() {
  const page = $(`#page-${state.tab}`);
  const scroll = page ? `${Math.round(page.scrollTop)} of ${page.scrollHeight - page.clientHeight}` : 'none';
  const toasts = $$('#toasts .toast').map((e) => squeeze(e.textContent)).join(' / ');
  return [`window ${window.innerWidth}x${window.innerHeight}`, `tab ${state.tab}, scroll ${scroll}`,
    toasts ? `messages: ${toasts}` : '', ...notes].filter(Boolean).join('; ').slice(0, 1500);
}

// ---------- images ----------
function grab() {
  flushNow(); // the viewer may follow the state through a store listener
  const v = ctx.viewer.v;
  v.render();
  return v.pngURI();
}

function loadImage(uri) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('image decode failed'));
    img.src = uri;
  });
}

async function pixels(uri, w) {
  const img = await loadImage(uri);
  const W = w || 240;
  const H = Math.max(1, Math.round((img.height / img.width) * W));
  const c = document.createElement('canvas');
  c.width = W;
  c.height = H;
  const g = c.getContext('2d');
  g.fillStyle = '#fff';
  g.fillRect(0, 0, W, H);
  g.drawImage(img, 0, 0, W, H);
  return { data: g.getImageData(0, 0, W, H).data, W, H };
}

async function colourStats(uri) {
  const { data } = await pixels(uri);
  let yellow = 0;
  let blue = 0;
  let nonWhite = 0;
  const n = data.length / 4;
  for (let i = 0; i < data.length; i += 4) {
    const r = data[i];
    const g = data[i + 1];
    const b = data[i + 2];
    if (r < 235 || g < 235 || b < 235) nonWhite++;
    if (r > 150 && g > 120 && b < 110 && r - b > 80) yellow++;
    if (b > 120 && b - r > 50 && b - g > 20) blue++;
  }
  return { yellow: yellow / n, blue: blue / n, nonWhite: nonWhite / n };
}

async function imageDiff(a, b) {
  const A = (await pixels(a)).data;
  const B = (await pixels(b)).data;
  let diff = 0;
  for (let i = 0; i < A.length; i += 4) {
    if (Math.abs(A[i] - B[i]) + Math.abs(A[i + 1] - B[i + 1]) + Math.abs(A[i + 2] - B[i + 2]) > 40) diff++;
  }
  return diff / (A.length / 4);
}

const pct = (x) => `${(x * 100).toFixed(2)} %`;

// ---------- the run ----------
export async function runSelfTest() {
  const report = {
    ok: false, language: LANG, user_agent: navigator.userAgent, steps: [], errors: window.__orbitusSelfTestErrors || [], images: {},
  };
  // registration problems happen while the modules load, before main.js collects errors
  for (const p of problems) if (report.errors.indexOf(p) < 0) report.errors.push(p);
  const T0 = Date.now();
  const T0perf = performance.now();

  async function step(name, fn, timeout) {
    showBanner(t('selfTestRunning', { step: name }));
    const t0 = Date.now();
    const errBefore = report.errors.length;
    let ok = false;
    let detail = '';
    notes = [];
    try {
      const r = await Promise.race([
        fn(),
        delay(timeout || STEP_TIMEOUT).then(() => { throw new Error(`step timeout (${(timeout || STEP_TIMEOUT) / 1000} s)`); }),
      ]);
      ok = true;
      detail = r ? String(r) : '';
      if (report.errors.length > errBefore) {
        ok = false;
        detail += ` | errors during step: ${report.errors.slice(errBefore).join(' ; ').slice(0, 400)}`;
      }
    } catch (e) {
      detail = e && e.message ? e.message : String(e);
      try { detail += ` | ${situation()}`; } catch (err) { /* the first message is what matters */ }
    }
    const s = { name, ok, detail, seconds: Math.round((Date.now() - t0) / 100) / 10 };
    const japanese = takeJapanese();
    if (japanese.length) {
      s.run_ok = ok; // what the step itself said
      s.ok = ok = false;
      s.japanese = japanese;
      s.detail = detail = `${detail} | Japanese text in the ${LANG} page: ${japanese.map((x) => `[${x.where}] ${x.text}`).join(' ; ')}`.slice(0, 4000);
    }
    report.steps.push(s);
    console.log(`[selftest] ${ok ? 'OK  ' : 'FAIL'} ${name} (${s.seconds} s) ${detail}`);
  }

  const harness = {
    $, $$, flushNow, sleep, waitFor, check, report, now, markList, pct, T0perf, STEP_TIMEOUT,
    actionButton, tabButton, runAction, openPicker, loadExampleViaMenu, loadExampleViaSearch, waitSettled,
    setTheory, setHfSto3g, clickAt, note, grab, loadImage, pixels, colourStats, imageDiff,
    LANG, str, textIs, byText, waitText, allowJapanese, japaneseIn,
  };
  // folder names of this computer may be Japanese (the user's name, the folder of the test)
  try {
    const st = await api.settings();
    for (const p of [st.workspace, st.default, st.settings_file]) String(p || '').split(/[\\/]/).forEach(allowJapanese);
  } catch (e) { report.errors.push(`GET /api/settings: ${e.message}`); }
  for (const spec of allSelfTests()) {
    await step(spec.name, () => spec.run(harness), spec.timeout);
  }

  report.ok = report.steps.every((s) => s.ok) && report.errors.length === 0;
  report.seconds = Math.round((Date.now() - T0) / 100) / 10;
  window.__orbitusSelfTestResult = report;
  const nOk = report.steps.filter((s) => s.ok).length;
  console.log(`[selftest] ${report.ok ? 'PASSED' : 'FAILED'}: ${nOk}/${report.steps.length} steps, ${report.errors.length} errors, ${report.seconds} s`);
  showBanner(t('selfTestDone', { n: report.steps.length, ok: nOk }), true);
  try {
    await api.selfTestReport(report);
    console.log('[selftest] report posted');
  } catch (e) {
    if (e.status === 404) console.log('[selftest] not started in self-test mode (404): report kept in window.__orbitusSelfTestResult');
    else console.log(`[selftest] could not post the report: ${e.message} ${e.detail || ''}`);
  }
  return report;
}

export { S };
