// Small app-state store: set(key, value) notifies listeners of that key (batched per frame).

export const state = {
  meta: null,
  conn: 'connecting', // 'connecting' | 'ok' | 'down'
  structure: null,
  source: null, // how the structure was loaded (for re-posting)
  settings: null,
  symmetrize: true,
  tolerance: 0.1,
  estimate: null, // answer of /api/estimate, or null
  estimatePending: false,
  results: {}, // one entry per registerResult(key, initial) (registry.js)
  scanView: null, // bond length (Å) shown in the viewer from a scan point, or null
  job: null, // {id, kind, status, stage, elapsed, progress, scfIters:[], geomSteps:[], cancelling}
  orbital: null, // {channel, index}, or {custom: key, title, subtitle, kind} (showCustomCube)
  preview: null, // {label, playing} while previewGeometry / playGeometries shows another geometry
  mode: null, // selected vibrational mode index (0-based)
  trajStep: null, // index into results.optimize.trajectory being replayed, or null
  log: [],
  tab: 'levels',
};

const listeners = new Map(); // key -> Set(fn)
let pending = new Set();
let scheduled = false;

export function on(keys, fn) {
  for (const k of [].concat(keys)) {
    if (!listeners.has(k)) listeners.set(k, new Set());
    listeners.get(k).add(fn);
  }
}

function flush() {
  if (!scheduled) return; // already flushed by the other trigger
  scheduled = false;
  const keys = pending;
  pending = new Set();
  if (!marks.first_flush) mark('first_flush');
  const called = new Set();
  for (const k of keys) {
    const ls = listeners.get(k);
    if (!ls) continue;
    for (const fn of ls) {
      if (called.has(fn)) continue;
      called.add(fn);
      try {
        fn(state, keys);
      } catch (e) {
        console.error(e);
      }
    }
  }
}

export function touch(...keys) {
  for (const k of keys) pending.add(k);
  if (!scheduled) {
    scheduled = true;
    // rAF batches updates into the next frame, but WKWebView pauses rAF while the window
    // is occluded or still appearing: the timer guarantees progress anyway.
    if (typeof requestAnimationFrame === 'function') requestAnimationFrame(flush);
    setTimeout(flush, 60);
  }
}

/** Run the pending flush now, synchronously (repeated while listeners touch more keys);
 * nothing happens when nothing is pending. Used by the self-test before it reads the DOM:
 * in a hidden or occluded window rAF never fires and WebKit delays the 60 ms timer to
 * about 1 s, so the DOM can lag behind the state for that long. */
export function flushNow() {
  for (let i = 0; i < 20 && scheduled; i++) flush();
}

export function set(key, value) {
  state[key] = value;
  touch(key);
}

export function patch(obj) {
  for (const k of Object.keys(obj)) {
    state[k] = obj[k];
    pending.add(k);
  }
  touch();
}

// Setting keys known before 0.3 (used when /api/meta has no `setting_keys`).
export const LEGACY_SETTING_KEYS = ['theory', 'xc', 'basis', 'charge', 'spin', 'method'];

/** Compare two Settings objects as far as they affect a result: every key of
 * meta.setting_keys (the functional only for DFT; numbers compared as numbers). */
export function sameSettings(a, b) {
  if (!a || !b) return false;
  let keys = state.meta && Array.isArray(state.meta.setting_keys) && state.meta.setting_keys.length
    ? state.meta.setting_keys : LEGACY_SETTING_KEYS;
  // another structure kind (crystal, stage SF): compare its own setting keys
  const kind = state.structure && state.structure.kind;
  const byKind = state.meta && state.meta.setting_keys_by_kind;
  if (kind && kind !== 'molecule' && byKind && Array.isArray(byKind[kind])) keys = byKind[kind];
  for (const k of keys) {
    if (k === 'xc' && a.theory !== 'dft') continue;
    const x = a[k];
    const y = b[k];
    if (typeof x === 'number' || typeof y === 'number') {
      if (Number(x) !== Number(y)) return false;
    } else if (x !== null && y !== null && typeof x === 'object' && typeof y === 'object') {
      if (JSON.stringify(x) !== JSON.stringify(y)) return false;
    } else if (x !== y) return false;
  }
  return true;
}

/** Why a result is outdated: null | 'structure' | 'settings'. */
export function staleReason(result) {
  if (!result || !state.structure) return null;
  if (result.revision !== undefined && result.revision !== state.structure.revision) return 'structure';
  if (result.settings && Object.keys(result.settings).length && !sameSettings(result.settings, state.settings)) return 'settings';
  return null;
}

export function jobRunning() {
  return !!(state.job && state.job.status === 'running');
}

// Timing marks (ms since navigation start) for the self-test report; cheap, always on.
export const marks = {};
export function mark(name) {
  const now = typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now();
  marks[name] = Math.round(now);
}
