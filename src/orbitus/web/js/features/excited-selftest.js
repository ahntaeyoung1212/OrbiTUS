// Self-test step of the `excited` feature (order 300): H2O HF/STO-3G, 4 singlets with CIS,
// as a student would do it (dialog → job → tab → chart, table, NTO cube).
import { L } from '../strings.js';
import { state, set } from '../store.js';
import { registerSelfTest } from '../registry.js';
import { excDebug } from '../excited-panel.js';

registerSelfTest({
  name: 'excited_h2o',
  order: 300,
  timeout: 30000,
  run: async (T) => {
    const { $, $$, sleep, check, waitFor, actionButton, loadExampleViaMenu, setHfSto3g, waitSettled } = T;
    await loadExampleViaMenu('H2O');
    setHfSto3g();
    await waitSettled();
    const t0 = Date.now();
    const b = actionButton('excited');
    check(b && !b.disabled, `action excited is disabled: ${b ? b.title : 'missing'}`);
    b.click();
    const dlg = await waitFor(() => $('.modal .exc-dialog'), 5000, 'excited dialog');
    const n = $('input[type="number"]', dlg);
    n.value = '4';
    n.dispatchEvent(new Event('input'));
    const tda = $('input[type="checkbox"]', dlg);
    if (!tda.checked) { tda.checked = true; tda.dispatchEvent(new Event('change')); }
    const line = $('.exc-method', dlg).textContent;
    check(line.indexOf('CIS') >= 0, `method line "${line}" does not name CIS`);
    const prev = state.job ? state.job.id : null;
    $('.modal-back .modal-foot .btn-primary').click();
    await waitFor(() => state.job && state.job.id !== prev, 10000, 'excited start');
    const j = state.job;
    await waitFor(() => j.status !== 'running', 25000, 'excited finish');
    check(j.status === 'done', `excited ended with status ${j.status}`);
    await sleep(200);
    const r = state.results.excited;
    check(r && r.states && r.states.length === 4, 'no result with 4 states');
    // H2O (bundled example geometry) HF/STO-3G CIS: S1 = 1 ¹B1 at 13.188 eV (plain PySCF 2.15
    // RHF().TDA() on the same file: 13.18773 eV; stage SG, 0.3.0 — the earlier 11.6 eV was not a
    // PySCF value), allowed (x polarised in CrystOD's frame)
    const s1 = r.states[0];
    check(Math.abs(s1.energy_ev - 13.188) < 0.01, `S1 at ${s1.energy_ev} eV`);
    check(s1.irrep === 'B1' || s1.irrep === 'B2', `S1 irrep ${s1.irrep}`);
    check(r.states.every((s) => (s.f > 1e-5) === (s.allowed === true)), 'allowed does not follow f');
    set('tab', 'excited');
    await sleep(250);
    const tab = T.tabButton("excited");
    check(tab && !tab.hidden, L('tab 励起状態 not shown', 'tab "Excited states" not shown'));
    const rows = $$('#page-excited table.exc-table tbody tr');
    check(rows.length >= 3, `${rows.length} table rows`);
    const d = excDebug();
    const sticks = $$('#page-excited svg line').length;
    check(sticks > 4, 'spectrum has no sticks');
    // pick the last row, then show its hole NTO
    rows[rows.length - 1].click();
    await sleep(100);
    check(excDebug().view.sel === rows.length - 1, 'row click did not select the state');
    const hole = $('#page-excited .exc-nto button[data-which="hole"]');
    hole.click();
    await waitFor(() => state.orbital && state.orbital.custom && !$('.spinner-wrap:not([hidden])'), 15000, 'NTO cube');
    check(String(state.orbital.custom).indexOf('excited|') === 0, `custom cube key ${state.orbital.custom}`);
    return `S1 ${s1.energy_ev.toFixed(3)} eV ${s1.term} f=${s1.f.toFixed(4)}; ${r.sets.length} sets; unit ${d.view.unit}; ${Date.now() - t0} ms`;
  },
});
