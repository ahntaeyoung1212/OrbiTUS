// What only the page knows (settings of the left panel not used in a calculation yet, the tab) is
// carried over the one reload that changes the language.  The structure and the results are in the server.
const KEY = 'orbitus.languageReload';
const MAX_AGE_MS = 60000;

const revisionOf = (st) => (st.structure ? st.structure.revision : null);

export function keepForReload(st) {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({
      time: Date.now(), revision: revisionOf(st), settings: st.settings, symmetrize: st.symmetrize, tolerance: st.tolerance, tab: st.tab,
    }));
  } catch (e) { /* storage unavailable: the page starts as after any reload */ }
}

/** Once, right after the reload; false when nothing was kept or another structure is loaded now. */
export function restoreAfterReload(st) {
  let kept = null;
  try {
    const text = sessionStorage.getItem(KEY);
    sessionStorage.removeItem(KEY); // before parsing: whatever it holds, it is used at most once
    kept = JSON.parse(text);
  } catch (e) { return false; }
  if (!kept) return false;
  const age = Date.now() - kept.time;
  if (!(age >= 0 && age < MAX_AGE_MS) || kept.revision !== revisionOf(st)) return false;
  // a running calculation has brought back its own settings (resumeJob)
  if (!(st.job && st.job.status === 'running')) st.settings = Object.assign({}, st.settings, kept.settings);
  st.symmetrize = kept.symmetrize;
  st.tolerance = kept.tolerance;
  st.tab = kept.tab;
  return true;
}
