// Application actions: everything that talks to the backend or changes shared state.
import { api } from './api.js';
import { S, t, L, COMMA } from './strings.js';
import { state, set, touch, jobRunning, mark } from './store.js';
import { addLog, toast, showError, confirmDialog } from './ui.js';
import { debounce } from './format.js';
import { alignTrajectory } from './geom.js';
import { freshResults, jobSpec } from './registry.js';
import { cleanFrame, cleanFrames, frameAt, playFps, customCubeKey } from './frames.js';

export const ctx = { viewer: null, onModResult: null };

// ---------------- structure ----------------

function xyzFromAtoms(atoms, title) {
  const lines = [String(atoms.length), title || ''];
  for (const a of atoms) lines.push(`${a.el} ${Number(a.x).toFixed(8)} ${Number(a.y).toFixed(8)} ${Number(a.z).toFixed(8)}`);
  return lines.join('\n') + '\n';
}

let structureBusy = false;

export async function loadStructure(body, opts) {
  opts = opts || {};
  if (jobRunning()) {
    toast(S.jobRunning, { kind: 'error' });
    return false;
  }
  if (structureBusy) return false;
  structureBusy = true;
  setSpinner(S.loading);
  try {
    const req = Object.assign({ symmetrize: state.symmetrize, tolerance: state.tolerance }, body);
    mark('structure_request');
    const s = await api.postStructure(req);
    mark('structure_answered');
    applyNewStructure(s, { resetSettings: !opts.keepSettings, keepResults: false });
    const pg = s.point_group ? s.point_group.schoenflies : '?';
    addLog('info', L(`構造を読み込みました: ${s.name} (${s.formula}，点群 ${pg}，revision ${s.revision})`,
      `Structure loaded: ${s.name} (${s.formula}, point group ${pg}, revision ${s.revision})`));
    // a smaller tolerance than the one asked for was needed: the note says why (it stays in the Structure tab)
    if (s.point_group && s.point_group.tolerance < req.tolerance && s.point_group.note) {
      addLog('warn', s.point_group.note);
      toast(s.point_group.note, { ms: 9000 });
    }
    if (s.warnings && s.warnings.length) for (const w of s.warnings) { addLog('warn', w); toast(w); }
    return true;
  } catch (e) {
    showError(e, S.fileReadError);
    return false;
  } finally {
    structureBusy = false;
    setSpinner(null);
  }
}

export function loadFile(file) {
  if (!file) return;
  // crystals (stage SF): CIF, POSCAR / CONTCAR (any suffix) and *.vasp go to the crystal loader
  const crystalFile = /\.(cif|vasp|poscar)$/i.test(file.name) || /^(POSCAR|CONTCAR)/i.test(file.name);
  if (!crystalFile && !/\.(xyz|sdf|mol)$/i.test(file.name)) {
    toast(S.unsupportedFile, { kind: 'error' });
    return;
  }
  const r = new FileReader();
  r.onload = () => loadStructure({ text: String(r.result), filename: file.name });
  r.onerror = () => toast(S.fileReadError, { kind: 'error' });
  r.readAsText(file);
}

export function loadExample(id) {
  return loadStructure({ example: id });
}

/**
 * Tolerance (Å) used for the point group of the structure on screen. ⑦ and "use this structure" analyse their
 * result with a tighter one; `state.tolerance` stays what the user set and is what the next structure is loaded with.
 */
export function shownTolerance(st) {
  const pg = st.structure && st.structure.point_group;
  return pg && typeof pg.tolerance === 'number' ? pg.tolerance : st.tolerance;
}

/** After a reload: the symmetry options of the last load. Those of a crystal are not the choice of the user. */
export function restoreLoadOptions(st, saved) {
  const o = saved.load_options;
  if (!o) return;
  st.tolerance = o.tolerance;
  const kind = saved.structure && saved.structure.kind;
  if (!kind || kind === 'molecule') st.symmetrize = !!o.symmetrize;
}

/** Re-post the current structure with new symmetry options (keeps the settings). Resolves false when refused. */
export function reapplySymmetry() {
  const s = state.structure;
  if (!s) return undefined;
  if (s.kind && s.kind !== 'molecule' && !s.example) return undefined; // a crystal has no molecular symmetry options
  // a bundled example is loaded again by its id (keeps its formula and suggested spin)
  if (s.example) {
    return loadStructure({ example: s.example }, { keepSettings: true });
  }
  const atoms = s.input_atoms && s.input_atoms.length ? s.input_atoms : s.atoms;
  return loadStructure({ text: xyzFromAtoms(atoms, s.name), filename: `${s.name}.xyz` }, { keepSettings: true });
}

export function applyNewStructure(s, opts) {
  opts = opts || {};
  stopDisplays();
  state.structure = s;
  // the previous estimate (and any request still in flight) belongs to the old structure
  estSeq++;
  state.estimate = null;
  state.trajStep = null;
  state.scanView = null;
  state.preview = null;
  if (!opts.keepResults) {
    state.results = freshResults();
    cubeCache.clear();
  }
  if (opts.resetSettings && state.settings) {
    // bundled ions carry their charge (suggested_charge); files and other samples start neutral
    state.settings = Object.assign({}, state.settings, { charge: s.suggested_charge || 0, spin: s.suggested_spin || 0 });
  }
  if (ctx.viewer) ctx.viewer.setStructure(s, { keepView: !!opts.keepView });
  mark('model_drawn');
  touch('structure', 'results', 'settings', 'orbital', 'mode', 'trajStep', 'scanView', 'preview', 'estimate');
  scheduleEstimate();
}

/** Human-readable duration for estimates ("約 20 秒", "約 3 分"). */
export function fmtDuration(sec) {
  if (typeof sec !== 'number' || !isFinite(sec)) return '';
  if (sec < 1) return S.lessThanSecond;
  if (sec < 90) return t('seconds', { n: sec < 10 ? Math.max(1, Math.round(sec)) : Math.round(sec / 5) * 5 });
  if (sec < 5400) return t('minutes', { n: Math.round(sec / 60) });
  return t('hours', { n: Math.round(sec / 360) / 10 });
}

/** Is the theory a correlation method (MP2, CCSD, CCSD(T))? */
export function isCorrelated(theory) {
  return theory === 'mp2' || theory === 'ccsd' || theory === 'ccsd_t';
}

// ---------------- bond length (scan) ----------------

/** Bond length (Å) of a two-atom structure, else null. */
export function bondLength(s) {
  if (!s || !s.atoms || s.atoms.length !== 2) return null;
  const [a, b] = s.atoms;
  return Math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2);
}

/** Coordinates of the working structure stretched to bond length r (about the midpoint). */
function stretched(r) {
  const s = state.structure;
  const [a, b] = s.atoms;
  const m = [(a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2];
  let u = [b.x - a.x, b.y - a.y, b.z - a.z];
  const n = Math.sqrt(u[0] * u[0] + u[1] * u[1] + u[2] * u[2]) || 1;
  u = u.map((x) => x / n);
  return [m.map((c, k) => c - (u[k] * r) / 2), m.map((c, k) => c + (u[k] * r) / 2)];
}

function leaveScanView() {
  if (state.scanView !== null && !jobRunning()) showBondLength(null);
}

/** Show the molecule at bond length r in the viewer (null: back to the working structure). */
export function showBondLength(r, opts) {
  const s = state.structure;
  if (!s || bondLength(s) === null || !ctx.viewer) return;
  if (r === null || r === undefined) {
    state.scanView = null;
    ctx.viewer.setCoords(s.atoms.map((a) => [a.x, a.y, a.z]));
    touch('scanView');
    return;
  }
  if (!(opts && opts.live)) {
    if (state.mode !== null) stopVibration();
    if (state.orbital) clearOrbital();
    if (state.trajStep !== null) setTrajStep(null);
    endPreview();
  }
  state.scanView = r;
  ctx.viewer.setCoords(stretched(r), { fast: !!(opts && opts.live) });
  touch('scanView');
}

// ---------------- estimate ----------------

let estSeq = 0;
const doEstimate = debounce(async () => {
  if (!state.structure || !state.settings) {
    set('estimate', null);
    return;
  }
  const my = ++estSeq;
  set('estimatePending', true);
  try {
    // the reaction estimates (stage SC) are given only when asked for: the left panel shows them too
    const r = await api.estimate(state.settings, { reaction: ['tsearch', 'irc'] });
    if (my !== estSeq) return;
    state.estimate = r;
  } catch (e) {
    if (my !== estSeq) return;
    state.estimate = { ok: false, message: e.message, nao: null, cost: {} };
    if (e.code !== 'network') addLog('error', `estimate: ${e.message}`);
  }
  state.estimatePending = false;
  touch('estimate', 'estimatePending');
}, 300);

export function scheduleEstimate() {
  doEstimate();
}

/** Never keep a functional that this build cannot run (meta.functionals[].available === false). */
export function sanitizeSettings(s) {
  const fs = (state.meta && state.meta.functionals) || [];
  const f = fs.find((x) => x.id === s.xc);
  if (f && f.available === false) {
    const ok = fs.find((x) => x.available !== false);
    if (ok) s.xc = ok.id;
  }
  return s;
}

export function updateSettings(patch) {
  state.settings = sanitizeSettings(Object.assign({}, state.settings, patch));
  touch('settings');
  scheduleEstimate();
}

// ---------------- displays (orbital / vibration / trajectory) ----------------

const cubeCache = new Map(); // key -> cube text
let orbitalSeq = 0;
export const orbView = { iso: 0.03, opacity: 0.85, points: 60, loading: false };
export const vibView = { amplitude: 0.3, speed: 0.8, arrows: true, playing: true };

function scfKey(scf) {
  return `${scf.revision}|${scf.e_tot_ha}|${scf.method_label}|${scf.settings ? scf.settings.basis : ''}`;
}

export function setSpinner(text) {
  const sp = document.getElementById('viewer-spinner');
  if (!sp) return;
  sp.hidden = !text;
  document.getElementById('spinner-text').textContent = text || '';
}

export function stopDisplays() {
  if (ctx.viewer) {
    ctx.viewer.stopVibration();
    ctx.viewer.clearOrbital();
  }
  leaveCustomGeometry();
  endPreview();
  orbitalSeq++;
  orbView.loading = false;
  setSpinner(null);
  state.orbital = null;
  state.mode = null;
  touch('orbital', 'mode');
}

export async function selectOrbital(sel) {
  const scf = state.results.scf;
  if (!scf || !sel) return;
  if (state.structure && scf.revision !== state.structure.revision) {
    toast(S.staleStructure, { kind: 'error' });
    return;
  }
  // leave vibration / trajectory
  if (state.mode !== null) {
    ctx.viewer.stopVibration();
    state.mode = null;
    touch('mode');
  }
  if (state.trajStep !== null) setTrajStep(null);
  leaveScanView();
  endPreview();
  leaveCustomGeometry();
  state.orbital = { channel: sel.channel, index: sel.index };
  touch('orbital');
  await fetchOrbital();
}

export async function fetchOrbital() {
  const scf = state.results.scf;
  const sel = state.orbital;
  if (!scf || !sel || sel.custom !== undefined) return;
  const key = `${scfKey(scf)}|${sel.channel}|${sel.index}|${orbView.points}`;
  const my = ++orbitalSeq;
  let cube = cubeCache.get(key);
  if (!cube) {
    orbView.loading = true;
    touch('orbital');
    setSpinner(S.orbitalLoading);
    try {
      cube = await api.orbital(sel.channel, sel.index, orbView.points);
      rememberCube(key, cube);
    } catch (e) {
      if (my === orbitalSeq) {
        setSpinner(null);
        orbView.loading = false;
        state.orbital = null;
        touch('orbital');
        showError(e);
      }
      return;
    }
  }
  if (my !== orbitalSeq) return; // superseded
  orbView.loading = false;
  setSpinner(null);
  try {
    ctx.viewer.showOrbital(cube, { value: orbView.iso, opacity: orbView.opacity });
  } catch (e) {
    showError({ message: S.unknownError, detail: String(e && e.stack ? e.stack : e) });
  }
  touch('orbital');
}

function rememberCube(key, cube) {
  cubeCache.set(key, cube);
  if (cubeCache.size > 48) cubeCache.delete(cubeCache.keys().next().value);
}

// ---------------- custom cubes and other geometries (features) ----------------

let customGeometry = false; // the viewer shows the coords given to showCustomCube
let playback = null; // {timer, raf} of playGeometries

function workingCoords() {
  return state.structure ? state.structure.atoms.map((a) => [a.x, a.y, a.z]) : null;
}

function atomCount() {
  return state.structure && state.structure.atoms ? state.structure.atoms.length : 0;
}

/** Back to the working geometry if showCustomCube moved the atoms. */
function leaveCustomGeometry() {
  if (!customGeometry) return;
  customGeometry = false;
  if (ctx.viewer && state.structure) ctx.viewer.setCoords(workingCoords());
}

function stopPlayback() {
  if (!playback) return false;
  const p = playback;
  playback = null;
  clearTimeout(p.timer);
  if (p.raf) cancelAnimationFrame(p.raf);
  return true;
}

/** End previewGeometry / playGeometries: working geometry back in the viewer. */
function endPreview() {
  stopPlayback();
  if (state.preview === null) return;
  state.preview = null;
  if (ctx.viewer && state.structure) ctx.viewer.setCoords(workingCoords());
  touch('preview');
}

/** Leave every other display before a preview geometry is shown. */
function enterPreview() {
  stopPlayback();
  if (state.mode !== null) stopVibration();
  if (state.orbital) clearOrbital();
  if (state.trajStep !== null) setTrajStep(null);
  leaveScanView();
}

/**
 * Show an isosurface from a cube text that a feature fetched from its own route, in the
 * orbital card (title, isovalue / opacity sliders, close). opts: {key, title, subtitle,
 * load: async () => cubeText, coords?: N×3 Å geometry to show with it, kind?: 'orbital' |
 * 'density'}. The cube is cached on the page by key (per structure revision). Resolves to
 * true when the surface is on screen, false when superseded, refused or failed.
 */
export async function showCustomCube(opts) {
  const o = opts || {};
  if (!ctx.viewer || !state.structure || o.key === undefined || o.key === null || typeof o.load !== 'function') return false;
  let coords = null;
  if (o.coords !== undefined && o.coords !== null) {
    coords = cleanFrame(o.coords, atomCount());
    if (!coords) {
      console.warn('showCustomCube: coords must be N×3 for the atoms of the working structure');
      return false;
    }
  }
  if (state.mode !== null) stopVibration();
  if (state.trajStep !== null) setTrajStep(null);
  leaveScanView();
  endPreview();
  if (state.orbital) clearOrbital(); // also back to the working geometry
  const key = String(o.key);
  state.orbital = {
    custom: key,
    title: o.title ? String(o.title) : key,
    subtitle: o.subtitle ? String(o.subtitle) : '',
    kind: o.kind === 'density' ? 'density' : 'orbital',
  };
  const ck = customCubeKey(key, state.structure.revision);
  const my = ++orbitalSeq;
  let cube = cubeCache.get(ck);
  if (!cube) {
    orbView.loading = true;
    touch('orbital');
    setSpinner(S.orbitalLoading);
    try {
      cube = await o.load();
      if (typeof cube !== 'string' || !cube) throw new Error('showCustomCube: load() gave no cube text');
      rememberCube(ck, cube);
    } catch (e) {
      if (my === orbitalSeq) {
        setSpinner(null);
        orbView.loading = false;
        state.orbital = null;
        touch('orbital');
        showError(e);
      }
      return false;
    }
  }
  if (my !== orbitalSeq) return false; // superseded or closed meanwhile
  orbView.loading = false;
  setSpinner(null);
  if (coords) {
    ctx.viewer.setCoords(coords);
    customGeometry = true;
  }
  try {
    ctx.viewer.showOrbital(cube, { value: orbView.iso, opacity: orbView.opacity });
  } catch (e) {
    showError({ message: S.unknownError, detail: String(e && e.stack ? e.stack : e) });
  }
  touch('orbital');
  return true;
}

/**
 * Show another geometry of the same atoms in the viewer (scan point, IRC frame, ...);
 * null restores the working geometry. opts: {label}. Returns true when done.
 */
export function previewGeometry(coords, opts) {
  if (!ctx.viewer || !state.structure) return false;
  if (coords === null || coords === undefined) {
    endPreview();
    return true;
  }
  const c = cleanFrame(coords, atomCount());
  if (!c) {
    console.warn('previewGeometry: coords must be N×3 for the atoms of the working structure');
    return false;
  }
  enterPreview();
  state.preview = { label: opts && opts.label ? String(opts.label) : '', playing: false };
  ctx.viewer.setCoords(c);
  touch('preview');
  return true;
}

/**
 * Animate geometries of the same atoms (a reaction path): frames = [N×3, ...];
 * opts {fps = 10, loop = false, onFrame(i), label}. Returns stop(): it halts on the frame
 * shown; previewGeometry(null) (or a job / new structure / other display) restores the
 * working geometry. Without loop the last frame stays shown when the pass ends.
 */
export function playGeometries(frames, opts) {
  const o = opts || {};
  const none = () => {};
  if (!ctx.viewer || !state.structure) return none;
  const fr = cleanFrames(frames, atomCount());
  if (!fr) {
    console.warn('playGeometries: frames must be N×3 arrays for the atoms of the working structure');
    return none;
  }
  enterPreview();
  state.preview = { label: o.label ? String(o.label) : '', playing: true };
  touch('preview');
  const me = { timer: null, raf: null };
  playback = me;
  const t0 = performance.now();
  let shown = -1;
  const finish = () => {
    if (playback === me) playback = null;
    clearTimeout(me.timer);
    if (me.raf) cancelAnimationFrame(me.raf);
    // full redraw once at the end (labels follow the atoms again)
    if (shown >= 0 && state.preview) {
      ctx.viewer.setCoords(fr[shown]);
      state.preview = Object.assign({}, state.preview, { playing: false });
      touch('preview');
    }
  };
  const tick = () => {
    if (playback !== me) return;
    clearTimeout(me.timer);
    if (me.raf) cancelAnimationFrame(me.raf);
    me.raf = null;
    const f = frameAt(performance.now() - t0, fr.length, o.fps, !!o.loop);
    if (f.index !== shown) {
      shown = f.index;
      ctx.viewer.setCoords(fr[shown], { fast: true });
      if (typeof o.onFrame === 'function') {
        try { o.onFrame(shown); } catch (e) { console.error(e); }
      }
    }
    if (f.done) {
      finish();
      return;
    }
    // rAF for smooth frames, a timer where WebKit pauses rAF (occluded window)
    me.raf = requestAnimationFrame(tick);
    me.timer = setTimeout(tick, Math.max(16, 1000 / playFps(o.fps)));
  };
  tick();
  return () => {
    if (playback === me) finish();
  };
}

export function clearOrbital() {
  orbitalSeq++;
  ctx.viewer.clearOrbital();
  leaveCustomGeometry();
  setSpinner(null);
  orbView.loading = false;
  state.orbital = null;
  touch('orbital');
}

/** Move the selected orbital by ±1 within its channel. */
export function stepOrbital(delta) {
  const scf = state.results.scf;
  if (!scf) return;
  let sel = state.orbital;
  if (!sel) {
    const ref = scf.homo || { channel: scf.channels[0], index: 1 };
    selectOrbital({ channel: ref.channel, index: ref.index });
    return;
  }
  if (sel.custom !== undefined) return; // a feature's own cube: no neighbours to step to
  const orbs = scf.orbitals[sel.channel] || [];
  const n = orbs.length;
  const idx = Math.max(1, Math.min(n, sel.index + delta));
  if (idx !== sel.index) selectOrbital({ channel: sel.channel, index: idx });
}

export function selectMode(i) {
  const vib = state.results.vibration;
  if (!vib || i === null || i === undefined) return;
  const m = vib.modes[i];
  if (!m) return;
  if (state.trajStep !== null) setTrajStep(null);
  if (state.orbital) clearOrbital();
  leaveScanView();
  endPreview();
  // vibration displacements refer to the working geometry of their revision
  if (state.structure && vib.revision !== state.structure.revision) toast(S.staleStructure);
  state.mode = i;
  vibView.playing = true;
  ctx.viewer.startVibration(m.displacements, vibView);
  touch('mode');
}

export function stopVibration() {
  ctx.viewer.stopVibration();
  state.mode = null;
  touch('mode');
}

let alignedFor = null;
let alignedFrames = null;
export function trajectoryFrames() {
  const opt = state.results.optimize;
  if (!opt || !opt.trajectory || !opt.trajectory.length) return null;
  if (alignedFor !== opt) {
    alignedFor = opt;
    const target = opt.structure && opt.structure.atoms ? opt.structure.atoms.map((a) => [a.x, a.y, a.z]) : null;
    alignedFrames = alignTrajectory(opt.trajectory.map((s) => s.coords), target);
  }
  return alignedFrames;
}

/** Show step k of the optimisation trajectory (null = back to the working structure). */
export function setTrajStep(k) {
  const frames = trajectoryFrames();
  if (k === null || !frames) {
    state.trajStep = null;
    if (state.structure) ctx.viewer.setCoords(state.structure.atoms.map((a) => [a.x, a.y, a.z]));
    touch('trajStep');
    return;
  }
  if (state.mode !== null) stopVibration();
  if (state.orbital) clearOrbital();
  leaveScanView();
  endPreview();
  k = Math.max(0, Math.min(frames.length - 1, k));
  state.trajStep = k;
  const last = k === frames.length - 1 && state.structure && state.results.optimize.structure &&
    state.results.optimize.structure.revision === state.structure.revision;
  ctx.viewer.setCoords(last ? state.structure.atoms.map((a) => [a.x, a.y, a.z]) : frames[k]);
  touch('trajStep');
}

// ---------------- jobs ----------------

const POLL_MS = 400;
let pollTimer = null;

function newJob(id, kind) {
  return {
    id, kind, status: 'running', next: 0, stage: '', elapsed: 0, polledAt: Date.now(),
    progress: null, scfIters: [], geomSteps: [], ccIters: [], scanPoints: [], cancelling: false, failures: 0,
  };
}

/** Key of a job kind in the estimate (`cost`, `seconds`): meta.estimate_keys[kind] when the
 * estimate has that entry, else the kind itself (0.2.3 behaviour; identical for the core kinds). */
export function estimateKey(kind, est) {
  est = est || state.estimate;
  const keys = state.meta && state.meta.estimate_keys;
  const k = keys && keys[kind];
  return k && est && est.cost && est.cost[k] !== undefined ? k : kind;
}

export async function runJob(kind, options, opts) {
  if (jobRunning() || !state.structure) return;
  const est = state.estimate;
  const ek = estimateKey(kind, est);
  if (!(opts && opts.confirmed) && est && est.cost && est.cost[ek] === 'heavy') {
    const sec = est.seconds && est.seconds[ek];
    const time = typeof sec === 'number' ? fmtDuration(sec) : S.heavyTimeUnknown;
    const ok = await confirmDialog(S.heavyTitle, t('heavyBody', { what: S.kindNames[kind], time, hint: est.hint ? est.hint : '' }), S.heavyOk);
    if (!ok) return;
  }
  const settings = sanitizeSettings(Object.assign({}, state.settings));
  try {
    const r = await api.startJob(kind, settings, options || {});
    state.job = newJob(r.job_id, kind);
    rememberJobSettings(r.job_id, settings);
    // a feature's cube or another geometry never stays on screen into a job
    if (state.orbital && state.orbital.custom !== undefined) clearOrbital();
    endPreview();
    const spec = jobSpec(kind);
    if (spec && spec.onStart) spec.onStart(state.job);
    if (spec && spec.tabOnStart) set('tab', spec.tabOnStart);
    addLog('stage', L(`${S.kindNames[kind]} を開始しました (${r.job_id})`, `${S.kindNames[kind]}: started (${r.job_id})`));
    touch('job');
    schedulePoll(50);
  } catch (e) {
    showError(e);
  }
}

function rememberJobSettings(id, settings) {
  try { window.localStorage.setItem(`orbitus.job.${id}`, JSON.stringify(settings)); } catch (e) { /* storage unavailable */ }
}

function recalledJobSettings(id) {
  try {
    const v = window.localStorage.getItem(`orbitus.job.${id}`);
    return v ? JSON.parse(v) : null;
  } catch (e) {
    return null;
  }
}

export function resumeJob(job) {
  state.job = newJob(job.id, job.kind);
  state.job.resumed = true; // started before this page was loaded
  // show the settings that are being computed: remembered at job start, else the job's own field if any
  const rs = recalledJobSettings(job.id) || job.settings || null;
  if (rs && Object.keys(rs).length) {
    state.settings = Object.assign({}, state.settings, rs);
    touch('settings');
    scheduleEstimate();
  }
  touch('job');
  schedulePoll(10);
}

function schedulePoll(ms) {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(poll, ms);
}

async function poll() {
  const j = state.job;
  if (!j || j.status !== 'running') return;
  let r;
  try {
    r = await api.job(j.id, j.next);
  } catch (e) {
    if (e.code === 'network') {
      j.failures++;
      setConn('down');
      schedulePoll(Math.min(4000, 600 * j.failures));
      return;
    }
    if (e.status === 404) {
      j.status = 'error';
      showError(e);
      touch('job');
      return;
    }
    j.failures++;
    addLog('error', `poll: ${e.message}`);
    schedulePoll(1500);
    return;
  }
  setConn('ok');
  j.failures = 0;
  if (state.job !== j) return;
  if (j.resumed && !j.settingsSeen && r.settings && Object.keys(r.settings).length) {
    j.settingsSeen = true;
    state.settings = Object.assign({}, state.settings, r.settings);
    touch('settings');
  }
  for (const ev of r.events || []) handleEvent(j, ev);
  if (typeof r.next === 'number') j.next = r.next;
  j.elapsed = r.elapsed_s || j.elapsed;
  j.polledAt = Date.now();
  if (r.status !== 'running') {
    finishJob(j, r);
  } else {
    schedulePoll(POLL_MS);
  }
  touch('job');
}

function handleEvent(j, ev) {
  switch (ev.type) {
    case 'stage':
      if (ev.attempt > 1) { // 0.2.4: the worker died and the job runs again in safe mode
        j.progress = null; j.scfIters = []; j.geomSteps = []; j.ccIters = []; j.scanPoints = [];
        touch('scanLive');
        const again = jobSpec(j.kind);
        if (again && again.onRetry) again.onRetry(j); // 0.3.0: the feature drops its live data / trial geometry
      }
      j.stage = ev.text;
      addLog('stage', ev.text, ev);
      break;
    case 'diagnostics': // 0.2.4: report of a worker that died (kept in the log, copyable there)
      addLog('detail', ev.text, ev);
      (j.diagShown = j.diagShown || []).push(ev.text);
      break;
    case 'safe_mode': // 0.2.4: calculations stay in safe mode for this app session
      addLog('stage', ev.text, ev);
      toast(ev.text, { ms: 9000 });
      break;
    case 'log':
      addLog('log', ev.text, ev);
      break;
    case 'scf_iter': {
      const last = j.scfIters[j.scfIters.length - 1];
      if (last && ev.cycle <= last.cycle) j.scfIters = [];
      j.scfIters.push({ cycle: ev.cycle, e: ev.e_tot_ha });
      break;
    }
    case 'geom_step':
      j.geomSteps.push(ev);
      addLog('log', `step ${ev.step}: E = ${(ev.energy_ev !== undefined ? ev.energy_ev : ev.energy_ha * 27.211386245988).toFixed(6)} eV${COMMA}grad_max = ${ev.grad_max}`, ev);
      if (ctx.viewer && ev.coords) ctx.viewer.setCoords(ev.coords, { fast: true });
      break;
    case 'progress':
      j.progress = { fraction: ev.fraction, text: ev.text };
      break;
    case 'cc_iter':
      j.ccIters.push({ cycle: ev.cycle, e: ev.e_corr_ha });
      break;
    default:
      break;
  }
  const spec = jobSpec(j.kind);
  if (spec && spec.onEvent) spec.onEvent(ev, j);
}

function finishJob(j, r) {
  j.status = r.status;
  const spec = jobSpec(j.kind);
  if (spec && spec.onFinish) spec.onFinish(j, r);
  if (r.status === 'done') {
    if (j.resumed && r.result) {
      const rs = r.result.settings || (r.result.scf && r.result.scf.settings) || null;
      if (rs && Object.keys(rs).length) {
        state.settings = Object.assign({}, state.settings, rs);
        touch('settings');
        scheduleEstimate();
      }
    }
    applyResult(j.kind, r.result);
    addLog('stage', `${S.kindNames[j.kind]}: ${S.jobDone}`);
    toast(`${S.kindNames[j.kind]}: ${S.jobDone}`, { kind: 'ok' });
  } else if (r.status === 'cancelled') {
    addLog('stage', S.jobCancelled);
    toast(S.jobCancelled);
  } else {
    let err = r.error || { message: S.jobFailed };
    if (err.detail && j.diagShown && j.diagShown.length) {
      // 0.2.4: the reports already in the log (diagnostics events) are not repeated
      let detail = err.detail;
      for (const t of j.diagShown) {
        if (t && detail.includes(t)) detail = detail.replace(t, '(report of this attempt: see above)');
      }
      err = Object.assign({}, err, { detail: detail.trim() });
    }
    showError(err);
  }
  touch('job');
}

/** Store a finished job's result through its registered job spec (registry.js). */
export function applyResult(kind, res) {
  if (!res) return;
  const spec = jobSpec(kind);
  if (spec && spec.apply) spec.apply(res, state);
  else if (spec && spec.resultKey) {
    const R = state.results;
    const cur = R[spec.resultKey];
    if (Array.isArray(cur)) {
      const list = cur.filter((x) => x.id !== res.id).concat([res]);
      R[spec.resultKey] = spec.listMax ? list.slice(-spec.listMax) : list;
    } else R[spec.resultKey] = res;
  }
  if (spec && spec.tab) set('tab', spec.tab);
  touch('results', 'orbital');
}

export async function cancelJob() {
  const j = state.job;
  if (!j || j.status !== 'running' || j.cancelling) return;
  j.cancelling = true;
  touch('job');
  try {
    await api.cancelJob(j.id);
  } catch (e) {
    showError(e);
    j.cancelling = false;
  }
  schedulePoll(100);
}

// ---------------- misc ----------------

export async function exportFile(what) {
  try {
    const r = await api.exportFile(what);
    toast(S.savedShort, { kind: 'ok', path: r.path });
    addLog('info', t('saved', { path: r.path }));
  } catch (e) {
    showError(e);
  }
}

export async function openWorkspace() {
  try {
    const r = await api.openWorkspace();
    addLog('info', `${S.openWorkspace}: ${r.path}`);
  } catch (e) {
    showError(e);
  }
}

// connection state
let connListeners = [];
export function setConn(c) {
  if (state.conn !== c) {
    state.conn = c;
    touch('conn');
    for (const f of connListeners) f(c);
  }
}
export function onConn(f) { connListeners.push(f); }
