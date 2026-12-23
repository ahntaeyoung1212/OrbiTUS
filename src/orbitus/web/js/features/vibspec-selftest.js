// Self-test steps of the feature `vibspec` (orders 200–): IR view after ③, Raman job, thermochemistry.
import { L } from '../strings.js';
import { state, set } from '../store.js';
import { registerSelfTest } from '../registry.js';
import { showVibView } from '../panel-vib.js';

const viewSel = (id) => `#page-vib .vib-view[data-view="${id}"]`;

registerSelfTest({
  name: 'vibspec_ir_h2o',
  order: 200,
  run: async (T) => {
    const { $, $$, sleep, check, runAction, loadExampleViaMenu, waitSettled, setHfSto3g, waitFor } = T;
    await waitSettled();
    await loadExampleViaMenu('H2O');
    await waitSettled();
    setHfSto3g();
    await sleep(500);
    await waitSettled();
    await runAction('vibration');
    set('tab', 'vib');
    showVibView('ir');
    await sleep(300);
    const v = state.results.vibration;
    check(v && v.ir && v.ir.method === 'analytic', `IR method ${v && v.ir ? v.ir.method : 'missing'}`);
    const box = $(viewSel('ir'));
    check(box && !box.hidden, 'IR view not shown');
    const sticks = await waitFor(() => { const s = $$('rect.hit[data-series="sticks"]', box); return s.length === 3 && s; }, 5000, 'three IR sticks');
    const rows = $$('tbody tr[data-mode]', box);
    check(rows.length === 3, `${rows.length} table rows (expected 3)`);
    const sel = $('.vs-sel', box).textContent;
    check(sel.indexOf('C2v') >= 0 || $('.vs-sel', box).innerHTML.indexOf('C<sub>2v</sub>') >= 0, `selection box: ${sel.slice(0, 80)}`);
    const I = v.modes.map((m) => m.ir_intensity);
    check(I.every((x) => x > 0.1), `IR intensities ${I}`);
    // like a mouse: the chart picks on pointerdown + pointerup (chart.js), not on 'click'
    const r = sticks[1].getBoundingClientRect();
    const o = { clientX: r.left + r.width / 2, clientY: r.top + 2, button: 0, bubbles: true, pointerId: 1, isPrimary: true };
    sticks[1].ownerSVGElement.dispatchEvent(new PointerEvent('pointerdown', o));
    sticks[1].ownerSVGElement.dispatchEvent(new PointerEvent('pointerup', o));
    await sleep(200);
    check(state.mode !== null, 'clicking a stick did not select a mode');
    showVibView('levels');
    return `${sticks.length} sticks; I = ${I.map((x) => x.toFixed(3)).join(', ')} km/mol; mode ${state.mode}`;
  },
});

registerSelfTest({
  name: 'vibspec_raman_thermo_h2o',
  order: 210,
  run: async (T) => {
    const { $, $$, sleep, check, waitFor } = T;
    check(state.results.vibration, 'no vibration result (step vibspec_ir_h2o failed?)');
    set('tab', 'vib');
    showVibView('raman');
    await sleep(200);
    const box = $(viewSel('raman'));
    const btn = $('button[data-vs="raman-run"]', box);
    check(btn && !btn.disabled, `Raman button ${btn ? 'disabled' : 'missing'}`);
    const prev = state.job ? state.job.id : null;
    btn.click();
    await waitFor(() => state.job && state.job.id !== prev, 10000, 'raman start');
    const j = state.job;
    await waitFor(() => j.status !== 'running', 40000, 'raman finish'); // the step took 12.4 s on the Windows runner
    check(j.status === 'done', `raman ended ${j.status}`);
    await sleep(300);
    const r = state.results.raman;
    check(r && r.apt_check_ok && r.modes.length === 3, 'raman result');
    const S = r.modes.map((m) => m.raman_activity);
    check(S.every((x) => x > 0.1), `Raman activities ${S}`);
    const sticks = $$('rect.hit[data-series="sticks"]', box);
    check(sticks.length === 3, `${sticks.length} Raman sticks`);
    // the non-totally symmetric b2 mode has ρ = 3/4
    const b2 = r.levels.find((lv) => state.results.vibration.levels.find((x) => x.modes[0] === lv.modes[0]).irrep === 'b2');
    check(b2 && Math.abs(b2.depolarization - 0.75) < 1e-3, `ρ(b2) = ${b2 && b2.depolarization}`);
    // the scale factor is shared: set it in the IR view, the Raman view must show and use it
    showVibView('ir');
    const sc = $('input.vs-num', $(viewSel('ir')));
    sc.value = '0.9';
    sc.dispatchEvent(new Event('change'));
    showVibView('raman');
    await sleep(200);
    const rsc = $('input.vs-num', box);
    check(rsc && rsc.value === '0.900', `Raman scale input ${rsc && rsc.value}`);
    check($$('table.vs-table thead th', box).length === 7, `Raman table columns ${$$('table.vs-table thead th', box).length} ${L('(expected 7 with 補正後)', '(expected 7 with the scaled column)')}`);
    rsc.value = '1';
    rsc.dispatchEvent(new Event('change'));
    await sleep(100);
    // thermochemistry
    showVibView('thermo');
    const tb = $(viewSel('thermo'));
    await waitFor(() => $$('table.vs-thermo tbody tr', tb).length > 10, 8000, 'thermo table');
    const head = $('.vs-thermo-head', tb).textContent;
    check(head.indexOf('σ = 2') >= 0, `σ: ${head}`);
    const tIn = $('input[data-vs="T"]', tb);
    tIn.value = '0';
    tIn.dispatchEvent(new Event('input'));
    await waitFor(() => !$('.vs-input-err', tb).hidden && $('.vs-cond-old', tb), 3000, 'T = 0 refused with a message');
    tIn.value = '500';
    tIn.dispatchEvent(new Event('input'));
    await waitFor(() => $('.vs-chart-t svg', tb) && tb.textContent.indexOf('500.0 K') >= 0 && !$('.vs-cond-old', tb), 5000, 'T = 500 K marker');
    showVibView('levels');
    return `S = ${S.map((x) => x.toFixed(3)).join(', ')} Å⁴/amu; ρ(b2) = ${b2.depolarization.toFixed(3)}; APT check ${r.apt_max_diff_au.toExponential(1)}; ${head.replace(/\s+/g, ' ').slice(0, 60)}`;
  },
});
