// Stage SC page helper: POST /api/geometry/use (scan point, IRC end, back to the TS).
import { api } from './api.js';
import { S, L } from './strings.js';
import { state, touch, jobRunning } from './store.js';
import { ctx, applyNewStructure } from './actions.js';
import { restoredResults } from './registry.js';
import { addLog, toast, showError } from './ui.js';
import { viewAfterMove } from './reaction-coords.js';


/**
 * Make a geometry (N×3 Å, same atoms) the working geometry: POST /api/geometry/use.
 * opts: {label, symmetrize = false} or {restore: 'irc_ts'}. Results that depend on the geometry
 * are cleared by the server; the answer's results replace the page's. The server puts the molecule
 * into its standard frame and reports the rigid move; the camera follows it, so the picture stays.
 * Resolves true when done.
 */
export async function useGeometry(coords, opts) {
  const o = opts || {};
  if (jobRunning() || !state.structure) {
    toast(S.jobRunning, { kind: 'error' });
    return false;
  }
  const body = o.restore ? { restore: o.restore, label: o.label || '' }
    : { coords, label: o.label || '', symmetrize: !!o.symmetrize };
  try {
    const r = await api.post('/api/geometry/use', body);
    const v = ctx.viewer && ctx.viewer.v;
    const before = v && typeof v.getView === 'function' ? v.getView() : null;
    applyNewStructure(r.structure, { keepResults: true, keepView: true });
    state.results = restoredResults(r.results);
    touch('results', 'orbital');
    if (before && r.frame) {
      const nv = viewAfterMove(before, r.frame.rotation, r.frame.translation);
      if (nv) {
        v.setView(nv);
        v.render();
      }
    }
    const pg = r.structure.point_group ? r.structure.point_group.schoenflies : '?';
    addLog('info', L(`作業構造を変えました: ${o.label || ''}（点群 ${pg}，revision ${r.structure.revision}）`,
      `The working structure was changed: ${o.label || ''} (point group ${pg}, revision ${r.structure.revision})`));
    toast(L(`作業構造を変えました（点群 ${pg}）．`, `The working structure was changed (point group ${pg}).`), { kind: 'ok' });
    return true;
  } catch (e) {
    showError(e);
    return false;
  }
}
