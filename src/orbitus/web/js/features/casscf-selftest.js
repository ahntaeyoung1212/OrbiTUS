// Self-test steps of the CASSCF feature (orders 500–): ethylene CAS(2,2) chosen by clicking the
// HOMO and LUMO levels in the selection mode of 「エネルギー準位」, run, and a natural orbital in 3D.
import { state, set } from '../store.js';
import { orbView } from '../actions.js';
import { registerSelfTest } from '../registry.js';

registerSelfTest({
  name: 'casscf_ethylene_pick',
  order: 500,
  run: async (T) => {
    const { $, $$, sleep, waitFor, check, actionButton, runAction, loadExampleViaMenu, waitSettled, setHfSto3g, clickAt, note } = T;
    await waitSettled();
    await loadExampleViaMenu('C2H4');
    setHfSto3g();
    await waitSettled();
    await runAction('scf');
    const scf = state.results.scf;
    const homo = scf.homo.index;
    const b = actionButton('casscf');
    check(b && !b.disabled, `CASSCF action disabled: ${b ? b.title : 'missing'}`);
    b.click();
    await waitFor(() => $('#page-levels .cas-pick') && !$('#page-levels .pick-slot').hidden, 5000, 'selection bar');
    check(state.tab === 'levels', `tab ${state.tab}`);
    const bar = $('#page-levels .cas-pick');
    // the counts of the bar in any language: data-nel, data-ncas, data-ndet of .cas-pick-status
    const count = () => { const d = $('.cas-pick-status', bar).dataset; return `${d.nel},${d.ncas},${d.ndet}`; };
    // the page scrolls the whole diagram into view (in a small window the bar pushes it below the edge)
    const where = () => {
      const a = $('#page-levels .diagram-box').getBoundingClientRect();
      const b2 = $('#page-levels').getBoundingClientRect();
      return { text: `diagram ${Math.round(a.top)} to ${Math.round(a.bottom)}, tab ${Math.round(b2.top)} to ${Math.round(b2.bottom)}`,
        inside: a.top >= b2.top - 1 && a.bottom <= b2.bottom + 1 };
    };
    await waitFor(() => where().inside, 3000, 'whole diagram in view').catch((e) => { throw new Error(`${e.message}: ${where().text}`); });
    note(where().text);
    $('button[data-act="clear"]', bar).click();
    await sleep(80);
    check(count() === '0,0,0', `after clear: ${count()} ${bar.textContent.slice(0, 80)}`);
    const hit = (i) => `#page-levels svg.lvl-svg rect.hit[data-idx="${i}"]`;
    await clickAt(hit(homo));
    await sleep(80);
    note(`bar after the HOMO: ${count()}`);
    await clickAt(hit(homo + 1));
    await sleep(80);
    note(`bar after the LUMO: ${count()} "${$('.cas-pick-status', bar).textContent}"`);
    await waitFor(() => count().startsWith('2,2,'), 3000, 'CAS(2,2) in the bar');
    check($$('#page-levels svg.lvl-svg .pick-band').length === 2, 'two highlighted levels');
    check(count() === '2,2,4' && T.textIs(bar, 'casDet', { n: 4 }), `determinants: ${count()} ${bar.textContent}`);
    // 「形を見る」 shows the HOMO without changing the selection
    await clickAt(`#page-levels svg.lvl-svg circle.hit-eye[data-idx="${homo}"]`);
    await waitFor(() => state.orbital && state.orbital.index === homo && !orbView.loading, 8000, 'HOMO shown');
    check($$('#page-levels svg.lvl-svg .pick-band').length === 2, 'selection kept after showing the shape');
    const run = $('#page-levels .cas-run');
    check(run && !run.disabled, 'run button disabled');
    const prev = state.job ? state.job.id : null;
    run.click();
    await waitFor(() => state.job && state.job.id !== prev, 8000, 'casscf start');
    const j = state.job;
    await waitFor(() => j.status !== 'running', 40000, 'casscf finish');
    check(j.status === 'done', `casscf ended ${j.status}`);
    await sleep(200);
    const res = state.results.casscf;
    check(res && res.ncas === 2 && res.nelecas[0] + res.nelecas[1] === 2, 'no CAS(2,2) result');
    const sum = res.natural.reduce((s, n) => s + n.occupation, 0);
    check(Math.abs(sum - 2) < 1e-6, `occupations sum ${sum}`);
    check($('#page-levels .pick-slot').hidden, 'selection bar still shown after the run');
    check(state.tab === 'casscf', `tab after run: ${state.tab}`);
    const rows = $$('#page-casscf table.cas-nat tbody tr');
    check(rows.length === 2, `${rows.length} natural orbital rows`);
    return `ethylene STO-3G CAS(2,2): E = ${res.e_cas_ev.toFixed(4)} eV, ΔE = ${res.e_diff_ev.toFixed(4)} eV, ` +
      `occupations ${res.natural.map((n) => `${n.label} ${n.occupation.toFixed(4)}`).join(', ')} (sum ${sum.toFixed(6)})`;
  },
});

registerSelfTest({
  name: 'casscf_natural_orbital',
  order: 510,
  run: async (T) => {
    const { $, $$, waitFor, check } = T;
    const res = state.results.casscf;
    check(res, 'no CASSCF result (previous step failed)');
    set('tab', 'casscf');
    await waitFor(() => $$('#page-casscf table.cas-nat tbody tr').length === res.natural.length, 3000, 'table');
    $$('#page-casscf table.cas-nat tbody tr')[0].click();
    await waitFor(() => state.orbital && typeof state.orbital.custom === 'string' && !orbView.loading, 8000, 'natural orbital cube');
    check(state.orbital.custom.startsWith('casscf|'), `custom key ${state.orbital.custom}`);
    await waitFor(() => $('#page-casscf table.cas-nat tr.sel'), 2000, 'row marked');
    const svg = $('#page-casscf .cas-chart svg');
    check(svg && $$('line', svg).length > 0, 'occupation chart not drawn');
    return `shown "${state.orbital.title}" (${state.orbital.subtitle})`;
  },
});
