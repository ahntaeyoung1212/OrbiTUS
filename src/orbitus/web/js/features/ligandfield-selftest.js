// Self-test step of the 配位子場 feature (order 650): water split into O + H2 (the dialog's
// default for a molecule without a d-block atom), HF/STO-3G. The interaction diagram must have
// three columns, and the 1b1 lone pair must come 100 % from the O atom.
import { state } from '../store.js';
import { registerSelfTest } from '../registry.js';

registerSelfTest({
  name: 'ligandfield_water_fragments',
  order: 650,
  run: async (T) => {
    const { $, $$, sleep, waitFor, check, runAction, loadExampleViaMenu, waitSettled, setHfSto3g } = T;
    const t0 = performance.now();
    await waitSettled();
    await loadExampleViaMenu('H2O');
    setHfSto3g();
    await waitSettled();
    await runAction('scf');
    await runAction('fragdiagram'); // dialog → 実行 (O + H2, charges 0 / 0)
    const res = state.results.fragdiagram;
    check(res && res.fragments.length === 2, 'no fragdiagram result');
    check(state.tab === 'ligandfield', `tab after the job: ${state.tab}`);
    await waitFor(() => $$('#page-ligandfield svg.lf-svg line.bar').length > 0, 5000, 'interaction diagram drawn');
    const titles = $$('#page-ligandfield svg.lf-svg text.lf-col-title').map((t) => t.textContent);
    check(titles.length === 3, `${titles.length} column titles: ${titles.join(' | ')}`);
    const cols = new Set($$('#page-ligandfield svg.lf-svg rect.hit').map((r) => r.getAttribute('data-col')));
    check(cols.size === 3 && cols.has('A') && cols.has('M') && cols.has('B'), `columns ${Array.from(cols).join(',')}`);
    const [A, B] = res.fragments;
    check(A.label === 'O' && B.atoms.length === 2, `fragments ${A.label} + ${B.label}`);
    const b1 = res.molecule.orbitals.find((o) => o.label === '1b1');
    check(b1, 'no 1b1 orbital');
    const toO = res.links.filter((l) => l.mo === b1.index && l.fragment === 0).reduce((s, l) => s + l.weight, 0);
    check(Math.abs(toO - 1) < 1e-3, `1b1 weight to O = ${toO}`);
    check(res.sum_rule_max_dev < 1e-8, `sum rule ${res.sum_rule_max_dev}`);
    // a link line of the 1b1 level is drawn and the hover tooltip shows the composition
    const hit = $(`#page-ligandfield svg.lf-svg rect.hit[data-col="M"][data-idx="${b1.index}"]`);
    check(hit, '1b1 bar not on screen');
    const r = hit.getBoundingClientRect();
    hit.dispatchEvent(new PointerEvent('pointermove', { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, bubbles: true }));
    await sleep(80);
    const tip = $('#page-ligandfield .tooltip');
    check(tip && !tip.hidden && tip.textContent.indexOf('100 %') >= 0, `tooltip: ${tip ? tip.textContent.slice(0, 80) : 'none'}`);
    const sec = (performance.now() - t0) / 1000;
    // no limit on the time: a slow PC or a hidden window (delayed timers) is not a fault of the app; the step limit applies
    return `H2O HF/STO-3G O + H2: 1b1 → O ${(toO * 100).toFixed(1)} %, 1b2 = ${res.links.filter((l) => l.mo === (res.molecule.orbitals.find((o) => o.label === '1b2') || {}).index)
      .map((l) => `${res.fragments[l.fragment].label} ${(l.weight * 100).toFixed(1)} %`).join(' + ')}, sum rule ${res.sum_rule_max_dev.toExponential(1)}, ${sec.toFixed(1)} s`;
  },
});
