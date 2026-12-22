// Solvent list of the `solvent` setting (GET /api/environment/solvents), cached once per page.
// Used by features/environment.js (the control) and excited-panel.js (the method line).
import { state } from './store.js';

export const solventData = { list: [], model: 'IEF-PCM', source: '', loaded: false, error: null };
let loading = null;
const listeners = [];

function token() {
  const m = typeof document !== 'undefined' ? document.querySelector('meta[name="orbitus-token"]') : null;
  return m ? m.getAttribute('content') : '';
}

/** Load the list (once); calls fn() when it is there. */
export function loadSolvents(fn) {
  if (fn) {
    if (solventData.loaded) fn();
    else listeners.push(fn);
  }
  if (loading || solventData.loaded) return loading;
  loading = fetch('/api/environment/solvents', { headers: { 'X-ORBITUS-Token': token() }, cache: 'no-store' })
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
    .then((j) => {
      solventData.list = j.solvents || [];
      solventData.model = j.model || 'IEF-PCM';
      solventData.source = j.source || '';
      solventData.loaded = true;
      for (const f of listeners.splice(0)) {
        try { f(); } catch (e) { console.error(e); }
      }
    })
    .catch((e) => { solventData.error = String(e); loading = null; });
  return loading;
}

export function solventEntry(key) {
  if (!key || key === 'none') return null;
  return solventData.list.find((x) => x.key === key) || null;
}

/** Short text such as 「水中」 ('' for the gas phase). */
export function solventShort(key) {
  if (!key || key === 'none') return '';
  const e = solventEntry(key);
  return e ? e.short : key;
}

export function currentSolvent() {
  return (state.settings && state.settings.solvent) || 'none';
}
