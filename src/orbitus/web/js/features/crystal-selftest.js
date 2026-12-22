// Window self-test steps of the crystal feature (stage SF), orders 700+.  Each step stays under
// 15 s: the calculations use the hydrogen chain (1 atom, k mesh 2).
import { state, set } from '../store.js';
import { ctx, updateSettings } from '../actions.js';
import { registerSelfTest } from '../registry.js';

registerSelfTest({
  name: 'crystal_load_diamond',
  order: 700,
  run: async (T) => {
    const { $, sleep, check, loadExampleViaMenu, waitSettled, waitFor } = T;
    await waitSettled();
    await loadExampleViaMenu('crystal-C');
    await waitSettled();
    const s = state.structure;
    check(s.kind === 'crystal' && s.spacegroup.number === 227, `diamond: kind ${s.kind}, space group ${s.spacegroup && s.spacegroup.number}`);
    check(ctx.viewer.crystal && ctx.viewer.crystal.edges.length === 12, 'no cell edges in the viewer');
    check(ctx.viewer.atoms.length === 2, `primitive cell shows ${ctx.viewer.atoms.length} atoms`);
    const act = $('#left button[data-action="crystal_scf"]');
    check(act && !act.hidden, 'action crystal_scf missing');
    check($('#left button[data-theory="hf"]').closest('.field').hidden, 'molecular theory buttons still shown for a crystal');
    const conv = $('#viewer-toolbar .crystal-bar button[data-cell="conventional"]');
    check(conv, 'cell switch missing in the viewer toolbar');
    conv.click();
    await sleep(150);
    check(ctx.viewer.atoms.length === 8, `conventional cell shows ${ctx.viewer.atoms.length} atoms`);
    $('#viewer-toolbar .crystal-bar button[data-crystal="images"]').click();
    await sleep(150);
    const n = ctx.viewer.atoms.length;
    check(n === 17, `conventional cell with images shows ${n} atoms (expected 17)`);
    $('#viewer-toolbar .crystal-bar button[data-crystal="images"]').click();
    $('#viewer-toolbar .crystal-bar button[data-cell="primitive"]').click();
    await sleep(150);
    set('tab', 'structure');
    await waitFor(() => /Fd/.test($('#page-structure').textContent), 3000, 'space group in the structure tab');
    return `Fd-3m, ${n} atoms with images (conventional)`;
  },
});

registerSelfTest({
  name: 'crystal_scf_hchain',
  order: 710,
  timeout: 60000,
  run: async (T) => {
    const { sleep, check, runAction, loadExampleViaMenu, waitSettled, waitFor } = T;
    await waitSettled();
    await loadExampleViaMenu('crystal-Hchain');
    await waitSettled();
    updateSettings({ kmesh: 2, crystal_basis: 'gth-szv', crystal_xc: 'lda', smearing: 'auto', ke_cutoff: 'auto' });
    await sleep(450);
    await waitSettled();
    const j1 = await runAction('crystal_scf');
    const r = state.results.cscf;
    check(r && r.converged && r.metal, `H chain SCF: ${r ? `converged ${r.converged}, metal ${r.metal}` : 'no result'}`);
    return `SCF ${Math.round(j1.elapsed || 0)} s, E_F ${r.fermi_ev.toFixed(3)} eV (raw scale)`;
  },
});

registerSelfTest({
  name: 'crystal_bands_hchain',
  order: 715,
  timeout: 45000,
  run: async (T) => {
    const { $$, check, runAction, waitFor } = T;
    check(state.results.cscf, 'no crystal SCF result (step crystal_scf_hchain failed?)');
    const j2 = await runAction('crystal_bands');
    const b = state.results.cbands;
    check(b && b.ticks.map((t) => t.label).join('-') === 'GAMMA-Z', `path ${b && b.ticks.map((t) => t.label).join('-')}`);
    set('tab', 'cbands');
    await waitFor(() => $$('#page-cbands .cr-chart svg path').length > 0, 3000, 'band chart');
    return `bands ${Math.round(j2.elapsed || 0)} s, labels ${b.labels_ok ? 'ok' : 'not ok'}`;
  },
});

registerSelfTest({
  name: 'crystal_orbital_hchain',
  order: 720,
  run: async (T) => {
    const { $, check, waitFor } = T;
    check(state.results.cbands, 'no band result (step crystal_bands_hchain failed?)');
    set('tab', 'cbands');
    const row = await waitFor(() => $('#page-cbands tr.cr-level'), 3000, 'level rows');
    row.click();
    await waitFor(() => state.orbital && state.orbital.custom && ctx.viewer.iso.shapes.length > 0, 12000, 'crystal orbital surface');
    return `orbital ${state.orbital.title}`;
  },
});

registerSelfTest({
  name: 'crystal_dos_hchain',
  order: 730,
  timeout: 45000,
  run: async (T) => {
    const { $$, check, runAction, waitFor } = T;
    const j = await runAction('crystal_dos');
    const d = state.results.cdos;
    check(d && Math.abs(d.sum_rules.electrons - 1) < 1e-6, `DOS electrons ${d && d.sum_rules.electrons}`);
    check(Math.abs(d.sum_rules.sum_icohp_all_pairs_raw_ev - d.sum_rules.band_energy_ev) < 1e-4, 'ICOHP sum rule');
    set('tab', 'cdos');
    await waitFor(() => $$('#page-cdos .cr-dos svg path').length > 0, 5000, 'DOS chart');
    return `DOS ${Math.round(j.elapsed || 0)} s, ${d.nk} k points, ${d.bonds.length} bond types`;
  },
});

registerSelfTest({
  name: 'crystal_bridge_hchain',
  order: 735,
  timeout: 45000,
  run: async (T) => {
    const { $, $$, check, runAction, waitFor } = T;
    check(state.results.cscf && state.structure && state.structure.chain, 'no H chain SCF (step crystal_scf_hchain failed?)');
    const act = $('#left button[data-action="crystal_bridge"]');
    check(act && !act.hidden, 'action crystal_bridge missing for the hydrogen chain');
    const j = await runAction('crystal_bridge');
    const r = state.results.cbridge;
    check(r && r.rings.length === 3, `bridge: ${r ? r.rings.length : 0} rings`);
    const g = r.rings[0];
    const js = g.levels.map((lv) => lv.j).sort((a, b) => a - b).join(',');
    check(g.N === 6 && js === '-2,-1,0,1,2,3', `ring N=6: j = ${js}`);
    set('tab', 'cbridge');
    await waitFor(() => $$('#page-cbridge .cr-chart svg circle').length > 0, 3000, 'bridge chart');
    return `bridge ${Math.round(j.elapsed || 0)} s, N=14 max deviation (occupied) ${r.rings[2].max_dev_occ_ev.toFixed(2)} eV`;
  },
});
