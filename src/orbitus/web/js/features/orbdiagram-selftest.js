// Self-test step of the feature `orbdiagram` (stage SE): water, HF/STO-3G, angle 100° → 180° in
// 7 points through the dialog; the two lines that end in 1πu must be degenerate at 180° (D∞h), the
// tab must draw the lines and the saved figure must not be blank.
import { state } from '../store.js';
import { svgToPng } from '../figure.js';
import { registerSelfTest } from '../registry.js';
import { figureSvg } from './orbdiagram.js';

registerSelfTest({
  name: 'orbpath_h2o',
  order: 600,
  run: async (T) => {
    const { $, $$, sleep, waitFor, check, report, actionButton, tabButton, loadExampleViaMenu, waitSettled, setHfSto3g, colourStats } = T;
    await loadExampleViaMenu('H2O');
    setHfSto3g();
    await waitSettled();
    const b = actionButton('orbpath');
    check(b && !b.disabled, `orbpath action disabled: ${b ? b.title : 'missing'}`);
    const prev = state.job ? state.job.id : null;
    b.click();
    const dlg = await waitFor(() => $('.modal-back .od-dialog'), 8000, 'orbpath dialog');
    const sel = $$('.cp-atoms select', dlg).map((s) => parseInt(s.value, 10));
    check(sel.length === 3 && sel[1] === 0, `angle H–O–H not preselected: ${JSON.stringify(sel)}`);
    const set = (name, v) => { const i = $(`input[data-field="${name}"]`, dlg); i.value = v; i.dispatchEvent(new Event('input')); };
    check($('input[data-field="start"]', dlg).value === '90' && $('input[data-field="end"]', dlg).value === '180', 'default range is not 90° → 180°');
    set('start', '100');
    set('end', '180');
    set('n_points', '7');
    set('n_virtual', '2');
    await sleep(100);
    $('.modal-back .modal-foot .btn-primary').click();
    await waitFor(() => state.job && state.job.id !== prev, 10000, 'orbpath start');
    const j = state.job;
    await waitFor(() => j.status !== 'running', 40000, 'orbpath finish');
    check(j.status === 'done', `orbpath ${j.status}`);
    await sleep(250);
    const res = state.results.orbpath;
    check(res && res.points.length >= 7, 'no orbpath result');
    check(res.end_group === 'Dinfh' && res.path_group === 'C2v', `groups ${res.start_group} / ${res.path_group} / ${res.end_group}`);
    const pi = res.lines.filter((l) => l.label_end === '1πu');
    check(pi.length === 2, `${pi.length} lines end in 1πu`);
    const k = res.points.length - 1;
    const d = Math.abs(pi[0].energies_ev[k] - pi[1].energies_ev[k]);
    check(d < 1e-4, `1πu not degenerate: ${d} eV`);
    check(pi.map((l) => l.label_start).sort().join(',') === '1b1,3a1', `1πu comes from ${pi.map((l) => l.label_start)}`);
    const tb = tabButton('orbpath');
    check(tb && !tb.hidden, 'orbpath tab not shown');
    tb.click();
    await sleep(300);
    const paths = $$('#page-orbpath .od-svg path[data-line]').length;
    check(paths >= 5, `${paths} line paths drawn`);
    const labels = $$('#page-orbpath .od-svg text').map((t) => t.textContent).join(' ');
    check(labels.indexOf('1πu') >= 0 && labels.indexOf('3a1') >= 0, 'edge labels 1πu / 3a1 missing');
    const png = await svgToPng(figureSvg());
    report.images.orbpath_h2o = png;
    const st = await colourStats(png);
    check(st.nonWhite > 0.01, 'orbpath figure looks blank');
    return `H2O 100°→180°, ${res.points.length} points, ${res.start_group}→${res.path_group}→${res.end_group}; `
      + `1πu at 180°: ${pi[0].energies_ev[k].toFixed(4)} / ${pi[1].energies_ev[k].toFixed(4)} eV (from 3a1, 1b1); `
      + `min overlap² ${Math.min(...res.min_overlap2).toFixed(3)}, ${paths} paths drawn, ${res.timing_s} s`;
  },
});
