// Core feature: what OrbiTUS 0.2.3 shows, as registrations (registry.js).
// Six tabs, the five actions ①–⑤, their job kinds and result keys, and the 15 self-test steps
// (features/core-selftest.js).  The code of each part was moved here unchanged from main.js,
// actions.js, panel-left.js and store.js.
import { S, L } from '../strings.js';
import { state, touch } from '../store.js';
import {
  ctx, applyNewStructure, stopDisplays, setTrajStep, isCorrelated, bondLength, showBondLength,
} from '../actions.js';
import { addLog } from '../ui.js';
import { HA_EV } from '../format.js';
import { initLevels } from '../panel-levels.js';
import { initDos } from '../panel-dos.js';
import { initVib } from '../panel-vib.js';
import { initScan, openScanDialog, scanStart } from '../panel-scan.js';
import { initStructure } from '../panel-structure.js';
import { initLog } from '../panel-log.js';
import { openModDialog } from '../modiagram.js';
import { registerTab, registerAction, registerJob, registerResult } from '../registry.js';
// self-test steps: ./core-selftest.js, loaded by index.js after this module (guarded)

const MOLECULE = ['molecule'];

// ---------------- result keys (state.results / GET /api/state results) ----------------

registerResult('scf', null, { settingsSource: true });
registerResult('optimize', null);
registerResult('vibration', null, { settingsSource: true });
registerResult('modiagram', null);
registerResult('scans', []);

// ---------------- tabs ----------------

registerTab({ id: 'levels', label: S.tabLevels, order: 10, init: initLevels, orbitalKeys: true, structureKinds: MOLECULE });
registerTab({ id: 'dos', label: S.tabDos, order: 20, init: initDos, orbitalKeys: true, structureKinds: MOLECULE });
registerTab({ id: 'vib', label: S.tabVib, order: 30, init: initVib, structureKinds: MOLECULE });
registerTab({ id: 'scan', label: S.tabScan, order: 40, init: initScan, structureKinds: MOLECULE });
registerTab({ id: 'structure', label: S.tabStructure, order: 50, init: initStructure, structureKinds: ['molecule', 'crystal'] });
registerTab({ id: 'log', label: S.tabLog, order: 60, init: initLog, structureKinds: ['molecule', 'crystal'] });

// ---------------- actions ①–⑤ (section 「計算」) ----------------

const single = (st) => st.structure.natoms === 1;

registerAction({
  id: 'scf', kind: 'scf', section: 'basic', order: 10, title: S.actScf, desc: S.actScfDesc, estimate: true, structureKinds: MOLECULE,
});
registerAction({
  id: 'optimize', kind: 'optimize', section: 'basic', order: 20, title: S.actOpt, desc: S.actOptDesc, estimate: true, structureKinds: MOLECULE,
  blockReason: (st) => (single(st) ? S.singleAtomOpt : ''),
});
registerAction({
  id: 'vibration', kind: 'vibration', section: 'basic', order: 30, title: S.actVib, desc: S.actVibDesc, estimate: true, structureKinds: MOLECULE,
  blockReason: (st) => {
    if (single(st)) return S.singleAtomVib;
    if (isCorrelated(st.settings.theory)) return S.vibMeanFieldOnly;
    if (st.settings.method === 'rohf') return S.rohfVib;
    return '';
  },
});
registerAction({
  id: 'modiagram', kind: 'modiagram', section: 'basic', order: 40, title: S.actMod, desc: S.actModDesc, structureKinds: MOLECULE,
  onClick: () => openModDialog(),
  blockReason: (st) => {
    if (single(st)) return S.singleAtomMod;
    const s = st.settings;
    const unrestricted = s.method === 'unrestricted' || (s.method === 'auto' && (s.spin | 0) !== 0);
    return unrestricted ? S.modRestrictedOnly : '';
  },
});
registerAction({
  // 0.3 (stage SC): any bond length / angle / dihedral; a two-atom molecule keeps the 0.2.3 dialog
  id: 'scan', kind: 'scan', section: 'basic', order: 50, title: L('走査', 'Scan'),
  desc: L('結合長・結合角・二面角を変えて，全エネルギーの曲線を描きます．', 'Changes a bond length, bond angle or dihedral angle and plots the total energy curve.'), structureKinds: MOLECULE,
  estimate: true,
  onClick: () => openScanDialog(),
  blockReason: (st) => (st.structure.natoms < 2 ? L('原子 1 個では走査できません．', 'A single atom cannot be scanned.') : ''),
});

// ---------------- job kinds ----------------

/** optimize and scan move the atoms in the viewer: stop the orbital / vibration / replay first. */
function stopForGeometry() {
  stopDisplays();
  if (state.trajStep !== null) setTrajStep(null);
}

function backToWorkingGeometry(st) {
  if (st.structure && ctx.viewer) ctx.viewer.setCoords(st.structure.atoms.map((a) => [a.x, a.y, a.z]));
}

registerJob({
  kind: 'scf', resultKey: 'scf', tab: 'levels',
  apply: (res, st) => {
    st.results.scf = res;
    st.orbital = null;
  },
});

registerJob({
  kind: 'vibration', resultKey: 'vibration', tab: 'vib',
  apply: (res, st) => {
    if (res.scf) st.results.scf = res.scf;
    st.results.vibration = res.vibration || null;
    if (st.results.raman) st.results.raman = null; // the server dropped it too (new normal modes)
  },
});

registerJob({
  kind: 'optimize', resultKey: 'optimize', tab: 'structure',
  onStart: () => stopForGeometry(),
  apply: (res, st) => {
    st.results.optimize = res;
    if (res.structure && res.structure.atoms) {
      applyNewStructure(res.structure, { keepResults: true, keepView: true });
    }
    if (res.scf) st.results.scf = res.scf;
  },
  // a cancelled or failed optimisation leaves the last trial geometry in the viewer
  onFinish: (job, r) => { if (r.status !== 'done') backToWorkingGeometry(state); },
  onRetry: () => backToWorkingGeometry(state),
  jobPlot: (j) => (j.geomSteps.length
    ? { title: S.plotOpt, points: j.geomSteps.map((g) => ({ x: g.step, y: g.energy_ev !== undefined ? g.energy_ev : g.energy_ha * HA_EV })) }
    : null),
});

registerJob({
  kind: 'modiagram', resultKey: 'modiagram',
  apply: (res, st) => {
    st.results.modiagram = res;
    if (ctx.onModResult) ctx.onModResult(res);
  },
});

S.kindNames.scan = L('走査', 'Scan'); // 0.3: not only bond lengths
function endScanGeometry() { // back to the working geometry
  if (!state.structure) return;
  if (bondLength(state.structure) !== null) showBondLength(null);
  else backToWorkingGeometry(state);
}
const SCAN_SYM = { bond: ['R', 'Å', 4], angle: ['θ', '°', 2], dihedral: ['φ', '°', 2] };
registerJob({
  kind: 'scan', resultKey: 'scans', listMax: 8, tab: 'scan', tabOnStart: 'scan', progressText: false,
  onStart: () => stopForGeometry(),
  onEvent: (ev, j) => {
    if (ev.type !== 'scan_point') return;
    j.scanPoints.push(ev);
    const st = state;
    const diatomic = st.structure && bondLength(st.structure) !== null;
    const type = diatomic ? 'bond' : (scanStart.coordinate ? scanStart.coordinate.type : 'bond');
    const [sym, unit, d] = SCAN_SYM[type] || SCAN_SYM.bond;
    const q = ev.q !== undefined ? ev.q : ev.r;
    addLog('log', `${sym} = ${Number(q).toFixed(d)} ${unit}: E = ${Number(ev.e_tot_ev).toFixed(6)} eV${ev.converged === false ? L(' (未収束)', ' (not converged)') : ''}`, ev);
    if (diatomic) showBondLength(ev.r, { live: true });
    else if (ev.coords && ctx.viewer) ctx.viewer.setCoords(ev.coords, { fast: true });
    touch('scanLive');
  },
  onFinish: () => endScanGeometry(),
  onRetry: () => endScanGeometry(),
  jobPlot: (j) => ({ title: bondLength(state.structure) !== null ? S.plotScan : L('走査の点ごとの全エネルギー (eV)', 'Total energy at each scan point (eV)'), points: j.scanPoints.map((p) => ({ x: p.q !== undefined ? p.q : p.r, y: p.e_tot_ev })) }),
});
