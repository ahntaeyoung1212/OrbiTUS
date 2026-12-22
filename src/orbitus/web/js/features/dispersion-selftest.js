// Self-test step of the dispersion feature (stage SBd, order 350): Ar2 HF/STO-3G single point with and
// without D3(BJ); the energy difference must equal the stored e_disp, which must be negative, and the
// method line must say 「D3(BJ)」.
import { L } from '../strings.js';
import { registerSelfTest } from '../registry.js';
import { state } from '../store.js';
import { loadStructure } from '../actions.js';

const AR2 = '2\nAr2 (self-test)\nAr 0.0 0.0 0.0\nAr 0.0 0.0 3.8\n';

registerSelfTest({
  name: 'dispersion_ar2',
  order: 350,
  run: async (T) => {
    const { $, sleep, check, runAction, waitSettled, setHfSto3g, waitFor } = T;
    await waitSettled().catch(() => {});
    const before = state.structure ? state.structure.revision : -1;
    await loadStructure({ text: AR2, filename: 'Ar2.xyz' });
    await waitFor(() => state.structure && state.structure.revision !== before, 30000, 'Ar2 structure');
    setHfSto3g();
    await sleep(450);
    const sel = $('#left .setting-ctl[data-key="dispersion"] select');
    check(sel, 'dispersion control missing');
    const choose = async (v) => {
      sel.value = v;
      sel.dispatchEvent(new Event('change'));
      await sleep(450);
      await waitSettled();
      check(state.settings.dispersion === v, `settings.dispersion = ${state.settings.dispersion} (expected ${v})`);
    };
    await choose('d3bj');
    await runAction('scf');
    const r1 = state.results.scf;
    check(r1 && r1.dispersion, 'no dispersion entry in the SCF result');
    const ed = r1.dispersion.e_disp_ha;
    const line = $('#page-levels') ? $('#page-levels').textContent : '';
    const shown = line.indexOf('D3(BJ)') >= 0;
    const last = $('#left .setting-ctl[data-key="dispersion"] .disp-last');
    check(last && !last.hidden && /E\s*disp/.test(last.textContent.replace(/\s+/g, ' ')), 'correction energy not shown under the control');
    await choose('none');
    await runAction('scf');
    const r0 = state.results.scf;
    check(r0 && !r0.dispersion, 'dispersion entry present without the option');
    const diff = r1.e_tot_ha - r0.e_tot_ha;
    check(ed < 0, `e_disp = ${ed} is not negative`);
    check(Math.abs(diff - ed) < 1e-7, `E(D3) − E(none) = ${diff} differs from e_disp = ${ed}`);
    check(shown, L('method line of エネルギー準位 lacks 「D3(BJ)」', 'method line of "Energy levels" lacks "D3(BJ)"'));
    return `Ar2 HF/STO-3G: e_disp = ${ed.toExponential(6)} Ha, E(D3) − E(none) = ${diff.toExponential(6)} Ha`;
  },
});
