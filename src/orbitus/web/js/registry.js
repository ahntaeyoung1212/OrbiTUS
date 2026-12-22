// Page registries (OrbiTUS 0.3): append-only lists that feature modules fill at import time.
//
// A feature is one module under js/features/ (imported by js/features/index.js) that calls
// the register* functions below when it is evaluated.  main.js, actions.js, panel-left.js,
// store.js and selftest.js read these lists; they never name a feature themselves.
// See docs/API.md section 10.2 for a walk-through.
import { S, L, LANG } from './strings.js';
import { state } from './store.js';

const tabs = [];
const actions = [];
const jobs = new Map();
const results = new Map(); // key -> {initial, settingsSource}
const selfTests = [];
const settingControls = [];
const cssDone = new Set();

/** Registration problems (also logged); the self-test reports them as errors. */
export const problems = [];

/** Registration mistakes (duplicates, missing fields) are reported, never thrown at import:
 * console.error makes the window self-test fail, while the page itself keeps working. */
function problem(msg) {
  problems.push(`registry: ${msg}`);
  console.error(`registry: ${msg}`);
}

function clone(v) {
  return v === null || v === undefined || typeof v !== 'object' ? v : JSON.parse(JSON.stringify(v));
}

function byOrder(a, b) {
  return (a.order || 0) - (b.order || 0);
}

/** Kind of the current structure: 'molecule' (also when no structure is loaded) or e.g. 'crystal'. */
export function structureKind(st) {
  const s = (st || state).structure;
  return (s && s.kind) || 'molecule';
}

/** Does an entry with `structureKinds` (default ['molecule']) apply to the current structure? */
export function kindMatches(entry, st) {
  const kinds = entry.structureKinds || ['molecule'];
  return kinds.indexOf(structureKind(st)) >= 0;
}

// ---------------- strings and styles ----------------

function isDict(v) {
  return !!v && typeof v === 'object' && !Array.isArray(v);
}

/**
 * Merge UI strings into S (strings.js): registerStrings({ ja: { key: '…' }, en: { key: '…' } }), both
 * with the same keys; the dictionary of the page's language is used.  A key missing in one of them
 * is an error (the other language's text is shown).  A key that already exists is an error and is
 * ignored.  A plain { key: text } is Japanese only: it still works, and tests/test_i18n_guards.py lists it.
 */
export function registerStrings(obj) {
  let dict = obj || {};
  if (isDict(dict.ja) && isDict(dict.en)) {
    const { ja, en } = dict;
    for (const k of new Set([...Object.keys(ja), ...Object.keys(en)])) {
      if (!(k in ja) || !(k in en)) problem(`registerStrings: key "${k}" is missing in ${k in ja ? 'en' : 'ja'}`);
    }
    dict = LANG === 'en' ? { ...ja, ...en } : { ...en, ...ja };
  }
  for (const k of Object.keys(dict)) {
    if (Object.prototype.hasOwnProperty.call(S, k)) {
      problem(`registerStrings: duplicate key "${k}"`);
      continue;
    }
    S[k] = dict[k];
  }
}

/** Add a stylesheet (path relative to index.html, e.g. 'css/ir.css'); once per href. */
export function registerCss(href) {
  if (cssDone.has(href)) return;
  cssDone.add(href);
  if (typeof document === 'undefined') return;
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = href;
  document.head.append(link);
}

// ---------------- results ----------------

/**
 * state.results[key], reset to a copy of `initial` (null, [] …) on every new structure and
 * restored from GET /api/state.  opts.settingsSource: the result carries `.settings` that the
 * page adopts when it restores a session (scf, vibration).
 */
export function registerResult(key, initial, opts) {
  if (results.has(key)) {
    problem(`registerResult: duplicate key "${key}"`);
    return;
  }
  results.set(key, { initial: initial === undefined ? null : initial, settingsSource: !!(opts && opts.settingsSource) });
  if (state.results && !(key in state.results)) state.results[key] = clone(results.get(key).initial);
}

export function resultKeys() {
  return Array.from(results.keys());
}

/** A fresh results object (all registered keys at their initial values). */
export function freshResults() {
  const out = {};
  for (const [k, r] of results) out[k] = clone(r.initial);
  return out;
}

/** Results from GET /api/state `results`; missing or malformed entries get their initial value. */
export function restoredResults(R) {
  R = R || {};
  const out = {};
  for (const [k, r] of results) {
    const v = R[k];
    if (Array.isArray(r.initial)) out[k] = Array.isArray(v) ? v : clone(r.initial);
    else out[k] = v !== undefined && v !== null ? v : clone(r.initial);
  }
  return out;
}

/** Settings stored with a restored result (first settingsSource key that has some), else null. */
export function settingsFromResults(R) {
  R = R || {};
  for (const [k, r] of results) {
    if (!r.settingsSource) continue;
    const s = R[k] && R[k].settings;
    if (s && Object.keys(s).length) return s;
  }
  return null;
}

/** Is a result "there" (non-empty list or non-null value)? */
export function hasResult(st, key) {
  const v = (st || state).results[key];
  return Array.isArray(v) ? v.length > 0 : !!v;
}

// ---------------- tabs ----------------

/**
 * spec: {id, label, order, init(pageEl), visible(state)?, structureKinds?, orbitalKeys?, row?}
 * The tab bar and a div.tab-page#page-<id> are created by main.js; init(pageEl) runs once.
 * row: 'main' (first row, tabs fill the width) | 'extra' (second row, natural width, only
 * shown while one of its tabs is visible); default 'extra' when visible() is given, else 'main'.
 * orbitalKeys: true lets ↑/↓ step through the orbitals while the tab is shown.
 */
export function registerTab(spec) {
  if (!spec || !spec.id || tabs.some((t) => t.id === spec.id)) {
    problem(`registerTab: missing or duplicate id "${spec && spec.id}"`);
    return;
  }
  tabs.push(spec);
  tabs.sort(byOrder);
}

export function allTabs() {
  return tabs.slice();
}

export function tabVisible(tab, st) {
  st = st || state;
  if (!kindMatches(tab, st)) return false;
  if (typeof tab.visible === 'function') {
    try { return !!tab.visible(st); } catch (e) { console.error(e); return false; }
  }
  return true;
}

// ---------------- actions (left panel) ----------------

/**
 * spec: {id, kind, section: 'basic'|'advanced', order, title, desc, blockReason(state) -> ''|text,
 *        done(state) -> bool, onClick(state), estimate: bool (show its time in the estimate box,
 *        key = meta.estimate_keys[kind] or kind), estimateKey: own key in estimate.seconds/cost
 *        (shows the line too), structureKinds}
 * Defaults: onClick runs the job `kind`; done = the job's result is there.
 */
export function registerAction(spec) {
  if (!spec || !(spec.id || spec.kind) || actions.some((a) => a.id === (spec.id || spec.kind))) {
    problem(`registerAction: missing or duplicate id "${spec && (spec.id || spec.kind)}"`);
    return;
  }
  actions.push(Object.assign({ section: 'basic' }, spec, { id: spec.id || spec.kind }));
  actions.sort((a, b) => (a.section === b.section ? byOrder(a, b) : a.section === 'basic' ? -1 : 1));
}

/** All actions: basic ones first, then advanced, each sorted by order. */
export function allActions() {
  return actions.slice();
}

export function actionFor(kind) {
  return actions.find((a) => a.kind === kind) || actions.find((a) => a.id === kind) || null;
}

/** Is the action done (its result is there)? */
export function actionDone(a, st) {
  if (typeof a.done === 'function') return !!a.done(st);
  const j = jobs.get(a.kind);
  return !!(j && j.resultKey && hasResult(st, j.resultKey));
}

/** ①, ②, … for n = 1..20, else "(n)". */
export function circled(n) {
  return n >= 1 && n <= 20 ? String.fromCharCode(0x2460 + n - 1) : `(${n})`;
}

// ---------------- jobs ----------------

/**
 * spec: {kind, label?, resultKey?, listMax?, apply(res, state)?, tab?, tabOnStart?,
 *        onStart(job)?, onEvent(ev, job)?, onRetry(job)?, onFinish(job, response)?, jobPlot(job)?, progressText?}
 * - apply: default stores the result under resultKey (a list result is replaced by id and
 *   appended, keeping the last listMax entries).
 * - tab: the tab to show when the job is done; tabOnStart: the tab to show when it starts.
 * - onEvent: called for every job event after the built-in handling (stage, log, scf_iter,
 *   geom_step, progress, cc_iter).
 * - onRetry: the worker died and the job starts again in safe mode (docs/API.md 9.3): drop the live
 *   data that onEvent collected and put the working geometry back; the lists of the job object
 *   (scfIters, geomSteps, ccIters, scanPoints, progress) are cleared before the call.
 * - jobPlot(job) -> {title, points: [{x, y}]} | null: the live plot of the job card
 *   (null = the default: CC iterations if any, else SCF cycles).
 * - progressText: false hides progress.text in the job card's stage line.
 */
export function registerJob(spec) {
  if (!spec || !spec.kind || jobs.has(spec.kind)) {
    problem(`registerJob: missing or duplicate kind "${spec && spec.kind}"`);
    return;
  }
  jobs.set(spec.kind, spec);
  if (spec.label) {
    if (!S.kindNames) S.kindNames = {};
    if (S.kindNames[spec.kind] === undefined) S.kindNames[spec.kind] = spec.label;
  }
}

export function jobSpec(kind) {
  return jobs.get(kind) || null;
}

// ---------------- setting controls (left panel) ----------------

/**
 * spec: {key, section: 'main'|'advanced', order, render(containerEl, state, onChange(value)),
 *        update(state)?, summary(state)? -> short text, structureKinds?}
 * Placed after the built-in controls of its section (advanced = inside 「詳細設定」).
 * onChange(value) goes through updateSettings, so the estimate and the staleness check react.
 */
export function registerSettingControl(spec) {
  if (!spec || !spec.key || settingControls.some((c) => c.key === spec.key)) {
    problem(`registerSettingControl: missing or duplicate key "${spec && spec.key}"`);
    return;
  }
  settingControls.push(Object.assign({ section: 'main' }, spec));
  settingControls.sort(byOrder);
}

export function allSettingControls() {
  return settingControls.slice();
}

/** Short texts of the setting controls for a Settings object (e.g. a result's), e.g. ['水中']. */
export function settingSummaries(settings, st) {
  st = st || state;
  const out = [];
  if (!settings) return out;
  const pseudo = Object.assign({}, st, { settings });
  for (const c of settingControls) {
    if (typeof c.summary !== 'function' || !kindMatches(c, st)) continue;
    try {
      const s = c.summary(pseudo);
      if (s) out.push(String(s));
    } catch (e) { console.error(e); }
  }
  return out;
}

/** ' / 水中 / D3(BJ)': the summaries of the setting controls, as the level-diagram method line appends them. */
export function settingSuffix(settings, st) {
  return settingSummaries(settings, st).map((x) => ` / ${x}`).join('');
}

/**
 * The method of a result in one line, in the form of the level-diagram method line:
 * 'RKS B3LYP / def2-SVP / 水中 / D3(BJ)'. res: {method_label, theory_label?, settings}.
 * Correlated theories: 'MP2（参照 RHF） / …'. Plain text (escape it before use in HTML).
 */
export function methodLine(res, st) {
  st = st || state;
  if (!res) return '';
  const s = res.settings || {};
  const meta = st.meta || {};
  let theory = res.theory_label;
  if (!theory && s.theory) {
    if (s.theory === 'dft') {
      const f = (meta.functionals || []).find((x) => x.id === s.xc);
      theory = f ? f.label : (s.xc || '');
    } else theory = { hf: 'HF', mp2: 'MP2', ccsd: 'CCSD', ccsd_t: 'CCSD(T)' }[s.theory] || '';
  }
  const ml = res.method_label || '';
  let head = ml;
  if (['mp2', 'ccsd', 'ccsd_t'].includes(s.theory) && theory) head = L(`${theory}（参照 ${ml}）`, `${theory} (reference ${ml})`);
  else if (theory && theory !== 'HF' && ml.indexOf(theory) < 0) head = `${ml} ${theory}`;
  const b = (meta.basis_sets || []).find((x) => x.id === s.basis);
  const basis = s.basis ? ` / ${b ? b.label : s.basis}` : '';
  return `${head}${basis}${settingSuffix(s, st)}`;
}

// ---------------- self-test ----------------

/** spec: {name, order, run(ctx) -> detail text, timeout? (ms)}; ctx: see selftest.js. */
export function registerSelfTest(spec) {
  if (!spec || !spec.name || selfTests.some((s) => s.name === spec.name)) {
    problem(`registerSelfTest: missing or duplicate name "${spec && spec.name}"`);
    return;
  }
  selfTests.push(spec);
  selfTests.sort(byOrder);
}

export function allSelfTests() {
  return selfTests.slice();
}
