// Self-test steps of stage SC (orders 400–): a rigid angle scan of water with 「この構造を使う」,
// and a transition-state search, then the IRC, of HCN ⇌ HNC (HF/STO-3G).
import { state } from '../store.js';
import { loadStructure, shownTolerance } from '../actions.js';
import { registerSelfTest } from '../registry.js';

const HCN_GUESS = '3\nHCN TS guess\nC 0 0 0\nN 0 0 1.18\nH 1.05 0 0.45\n';

registerSelfTest({
  name: 'scan_water_angle',
  order: 400,
  run: async (T) => {
    const { $, $$, sleep, waitFor, check, actionButton, tabButton, loadExampleViaMenu, waitSettled, setHfSto3g } = T;
    await loadExampleViaMenu('H2O');
    setHfSto3g();
    await waitSettled();
    const b = actionButton('scan');
    check(b && !b.disabled, '⑤ disabled: ' + (b ? b.title : ''));
    const prev = state.job ? state.job.id : null;
    b.click();
    const dlg = await waitFor(() => $('.modal-back .modal'), 5000, 'scan dialog');
    const angleBtn = $('.coordpicker button[data-type="angle"]', dlg);
    check(angleBtn && !angleBtn.disabled, 'no angle button in the coordinate picker');
    angleBtn.click();
    await sleep(100);
    const val = $('.coordpicker .cp-value', dlg).textContent;
    check(angleBtn.classList.contains('on') && /°/.test(val), 'picker value: ' + val);
    const inp = $$('input[type="number"]', dlg);
    [['90', 0], ['150', 1], ['3', 2]].forEach((x) => { inp[x[1]].value = x[0]; inp[x[1]].dispatchEvent(new Event('input')); });
    await sleep(150);
    $('.modal-foot .btn-primary', dlg).click();
    await waitFor(() => state.job && state.job.id !== prev, 10000, 'scan start');
    const j = state.job;
    await waitFor(() => j.status !== 'running', 50000, 'scan finish');
    check(j.status === 'done', 'scan ' + j.status);
    await sleep(200);
    tabButton('scan').click();
    await sleep(250);
    const sc = state.results.scans[state.results.scans.length - 1];
    check(sc.coordinate && sc.coordinate.type === 'angle', 'scan coordinate ' + JSON.stringify(sc.coordinate));
    const dots = $$('#page-scan .scan-box svg circle.hit');
    check(dots.length === 3, dots.length + ' points drawn (expected 3)');
    check(sc.maximum && sc.barrier && sc.barrier.kjmol > 0, 'no barrier');
    const rev = state.structure.revision;
    dots[2].dispatchEvent(new MouseEvent('click', { bubbles: true }));
    await waitFor(() => state.preview, 3000, 'preview of the scan point');
    const use = await waitFor(() => $('#page-scan .scan-showing button[data-use="scan-point"]'), 3000, 'use button');
    use.click();
    await waitFor(() => state.structure.revision !== rev, 8000, 'geometry use');
    const W = state.structure.atoms;
    const v = (i) => [W[i].x - W[0].x, W[i].y - W[0].y, W[i].z - W[0].z];
    const a = v(1);
    const c = v(2);
    const ang = (Math.acos((a[0] * c[0] + a[1] * c[1] + a[2] * c[2]) / Math.hypot(...a) / Math.hypot(...c)) * 180) / Math.PI;
    check(Math.abs(ang - 150) < 0.05, 'working angle ' + ang);
    check(state.results.scf === null || state.results.scf.revision !== state.structure.revision, 'scf not cleared');
    check(state.results.scans.length >= 1, 'scans were not kept');
    return `angle scan 90–150°: barrier ${sc.barrier.kjmol.toFixed(1)} kJ/mol, used point 3 → angle ${ang.toFixed(2)}°, ` +
      `point group ${state.structure.point_group.schoenflies}`;
  },
});

registerSelfTest({
  name: 'tsearch_hcn',
  order: 410,
  run: async (T) => {
    const { $, $$, sleep, waitFor, check, tabButton, runAction, waitSettled, setHfSto3g } = T;
    await loadStructure({ text: HCN_GUESS, filename: 'HCN_TS_guess.xyz' });
    setHfSto3g();
    await waitSettled();
    await runAction('tsearch');
    const ts = state.results.ts;
    check(ts && ts.verdict === 'ts', 'verdict ' + (ts && ts.verdict));
    check(Math.abs(ts.imag_cm + 1249) < 40, 'imaginary frequency ' + ts.imag_cm);
    tabButton('reaction').click();
    await sleep(250);
    // the TS is analysed with a tighter tolerance: the field shows it, the user's value is kept for the next structure
    check(shownTolerance(state) === 0.01 && state.tolerance === 0.1, `tolerance ${shownTolerance(state)} / ${state.tolerance}`);
    check($('#page-reaction .rx-ts .rx-verdict.ts') && T.textIs($('#page-reaction .rx-ts'), 'actTs'), 'TS card text');
    return `TS ${Math.abs(ts.imag_cm).toFixed(0)}i cm-1 (${ts.n_gradients} gradients), point group ${ts.point_group}`;
  },
});

registerSelfTest({
  name: 'irc_hcn',
  order: 420,
  run: async (T) => {
    const { $$, sleep, check, tabButton, runAction } = T;
    check(state.results.ts && state.results.ts.verdict === 'ts', 'needs the TS of the previous step');
    const t0 = Date.now();
    await runAction('irc');
    const irc = state.results.irc;
    check(irc && irc.points.length > 20, 'IRC points');
    const b = [irc.barrier_forward_kjmol, irc.barrier_reverse_kjmol].sort((x, y) => x - y);
    check(Math.abs(b[0] - 209.0) < 3 && Math.abs(b[1] - 289.7) < 3, 'barriers ' + b.join(' / '));
    tabButton('reaction').click();
    await sleep(300);
    const marks = $$('#page-reaction .irc-box svg circle').length;
    check(marks >= irc.points.length, `${marks} markers for ${irc.points.length} frames`);
    await loadStructure({ example: 'H2O' });
    check(state.structure.point_group.tolerance === 0.1, 'tolerance of the next molecule ' + state.structure.point_group.tolerance);
    return `IRC ${irc.points.length} frames, ` +
      `barriers ${b[0].toFixed(1)} / ${b[1].toFixed(1)} kJ/mol (${((Date.now() - t0) / 1000).toFixed(1)} s)`;
  },
});
