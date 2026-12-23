// Self-test steps of the core feature (the 15 steps of 0.2.3, same order, names and checks).
// Registered here, run by js/selftest.js (only with ?selftest=1).  T = the harness helpers
// (see selftest.js `harness`).  Buttons and tabs are found by data-kind / data-tab.
import { api } from '../api.js';
import { S, t, L, LANG } from '../strings.js';
import { state, set } from '../store.js';
import { ctx, selectOrbital, selectMode, stopVibration, orbView } from '../actions.js';
import { svgToPng } from '../figure.js';
import { dosDebug, dosFigure } from '../panel-dos.js';
import { scanFigure } from '../panel-scan.js';
import { makeGrid, gaussSum, fullRange, groupCoef, decompose, integrate } from '../dosmath.js';
import { showWorkspace } from '../settings-dialog.js';
import { registerSelfTest } from '../registry.js';
import { checkVibLayout } from '../viblayout-selftest.js';

registerSelfTest({
  name: 'boot',
  order: 10,
  run: async (T) => {
    const { $, flushNow, check, now, markList, T0perf, waitSettled } = T;
      check(state.meta && state.meta.app, 'meta not loaded');
      check(typeof $3Dmol !== 'undefined', '$3Dmol undefined');
      const c = document.createElement('canvas');
      const gl = c.getContext('webgl2') || c.getContext('webgl') || c.getContext('experimental-webgl');
      check(gl, 'no WebGL context');
      const vc = $('#viewer canvas');
      check(vc && vc.width > 0 && vc.height > 0, 'viewer canvas missing or zero size');
      const tSettle = now();
      await waitSettled().catch(() => {});
      const settled = now() - tSettle;
      flushNow();
      const scrolls = document.documentElement.scrollHeight > window.innerHeight;
      const timing = `ms since navigation: ${markList(['boot_fetch_start', 'meta_state_answered', 'viewer_created', 'start_done', 'first_flush'])}, selftest started ${Math.round(T0perf)}, settle wait ${settled}, visibility ${document.visibilityState}, focus ${document.hasFocus()}`;
      return `UA=${navigator.userAgent}; dpr=${window.devicePixelRatio}; inner=${window.innerWidth}x${window.innerHeight}; ` +
        `pageScrolls=${scrolls}; ${timing}; webgl=${typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext ? 2 : 1}; canvas=${vc.width}x${vc.height}`;
  },
});

registerSelfTest({
  name: 'load_h2o',
  order: 20,
  run: async (T) => {
    const { $, sleep, check, now, markList, loadExampleViaMenu, loadExampleViaSearch, waitSettled } = T;
      const tA = now();
      await waitSettled().catch(() => {});
      // Nα / Nβ under the spin box must follow each new structure at once (not the previous molecule)
      const counts = [];
      for (const [id, want] of [['O2', t('spinCounts', { a: 9, b: 7 })], ['H', t('spinCounts', { a: 1, b: 0 })], ['C6H6', t('spinCounts', { a: 21, b: 21 })]]) {
        if (id === 'C6H6') await loadExampleViaSearch(L('ベンゼン', 'benzene'), id);
        else await loadExampleViaMenu(id);
        await sleep(120);
        const txt = $('.spininfo').textContent;
        check(txt.indexOf(want) >= 0, `${id}: spin info "${txt}" (expected ${want})`);
        counts.push(`${id} ${want.replace(/ /g, '')}`);
      }
      const tClick = now();
      const s = await loadExampleViaMenu('H2O');
      const tDone = now();
      await sleep(200);
      const sp = $('.spininfo').textContent;
      check(sp.indexOf(t('spinCounts', { a: 5, b: 5 })) >= 0, `H2O: spin info "${sp}"`);
      counts.push(`H2O ${t('spinCounts', { a: 5, b: 5 }).replace(/ /g, '')}`);
      const hdr = $('#molinfo').textContent;
      check(hdr.indexOf('C2v') >= 0, `header has no C2v: ${hdr}`);
      const n = ctx.viewer.model.selectedAtoms({}).length;
      check(n === 3, `viewer has ${n} atoms`);
      return `${counts.join('; ')}; ${s.name}, revision ${s.revision}, header "${hdr.trim()}"; ms: settle wait ${tClick - tA}, click→ ${markList(['structure_request', 'structure_answered', 'model_drawn'], tClick)}, store updated ${tDone - tClick}`;
  },
});

registerSelfTest({
  name: 'scf_h2o',
  order: 30,
  run: async (T) => {
    const { $, $$, sleep, check, runAction, waitSettled, setHfSto3g } = T;
      setHfSto3g();
      await waitSettled();
      await runAction('scf');
      const scf = state.results.scf;
      check(scf && scf.converged !== false, 'no converged ScfResult');
      set('tab', 'levels');
      await sleep(100);
      $$('#page-levels .diag-tools button')[1].click(); // S.viewAll
      await sleep(150);
      const bars = $$('#page-levels .lvl-svg rect.hit').length;
      check(bars === 7, `${bars} orbital bars (expected 7)`);
      check(scf.homo && scf.homo.label === '1b1', `HOMO label ${scf.homo && scf.homo.label}`);
      const labs = $$('#page-levels .lvl-svg text.lab').map((x) => x.textContent);
      check(labs.some((x) => x.indexOf('1b1') === 0), `no 1b1 label drawn (${labs.join(',')})`);
      const sum = $('#page-levels .summary').textContent;
      check(/−?\d+\.\d{6} eV/.test(sum), 'total energy text missing');
      $$('#page-levels .diag-tools button')[0].click(); // back to S.viewValence
      return `E = ${scf.e_tot_ev.toFixed(6)} eV, HOMO ${scf.homo.label}, bars ${bars}`;
  },
});

registerSelfTest({
  name: 'orbital_homo',
  order: 40,
  run: async (T) => {
    const { sleep, waitFor, check, report, pct, grab, colourStats } = T;
      const scf = state.results.scf;
      check(scf && scf.homo, 'no SCF result');
      await selectOrbital({ channel: scf.homo.channel, index: scf.homo.index });
      await waitFor(() => !orbView.loading && ctx.viewer.iso.shapes.length === 2, 30000, 'isosurfaces');
      await sleep(300);
      const uri = grab();
      report.images.orbital_homo = uri;
      const st = await colourStats(uri);
      check(st.nonWhite > 0.01, `image looks blank (${pct(st.nonWhite)} non-white)`);
      check(st.yellow > 0.003 && st.blue > 0.003, `lobes not both visible: yellow ${pct(st.yellow)}, blue ${pct(st.blue)}`);
      return `yellow ${pct(st.yellow)}, blue ${pct(st.blue)}, non-white ${pct(st.nonWhite)}`;
  },
});

registerSelfTest({
  name: 'dos_h2o',
  order: 50,
  run: async (T) => {
    const { $, $$, sleep, waitFor, check, report, pct, tabButton, colourStats } = T;
      tabButton('dos').click();
      const dbg = dosDebug();
      const d = await waitFor(() => dbg.data && dbg.data.revision === state.structure.revision && dbg.data, 20000, 'GET /api/dos');
      await sleep(200);
      const svg = $('#page-dos .dos-box svg');
      const curve = svg && $('path[data-total="1"]', svg);
      check(curve && curve.getAttribute('d').length > 200, 'total DOS curve not drawn');
      // integral of the total DOS over the padded full range = sum of n x (number of orbitals)
      const sigma = dbg.view.sigma;
      const range = fullRange(d, sigma, 0);
      const grid = makeGrid(range[0], range[1], 8000);
      const nst = d.states_per_orbital;
      let integral = 0;
      let expect = 0;
      let maxDiff = 0;
      let maxTot = 0;
      for (const ch of d.channels) {
        const eps = d.orbitals[ch].energy_ev;
        const tot = gaussSum(grid, eps, null, sigma, nst, 0);
        integral += integrate(grid, tot);
        expect += nst * eps.length;
        const sum = new Float64Array(grid.n);
        for (const c of decompose(d, 'ell')) {
          const p = gaussSum(grid, eps, groupCoef(d, ch, c.groups), sigma, nst, 0);
          for (let k = 0; k < grid.n; k++) sum[k] += p[k];
        }
        for (let k = 0; k < grid.n; k++) {
          maxDiff = Math.max(maxDiff, Math.abs(sum[k] - tot[k]));
          maxTot = Math.max(maxTot, tot[k]);
        }
      }
      const nOrb = d.orbitals[d.channels[0]].energy_ev.length;
      check(d.channels.length === 1 && Math.abs(expect - 2 * nOrb) < 1e-9, 'expected 2 x ' + nOrb + ' states, contract gives ' + expect);
      check(Math.abs(integral - expect) / expect < 0.01, 'integral of DOS = ' + integral.toFixed(4) + ', expected ' + expect);
      check(maxDiff / maxTot < 1e-3, 'partial DOS do not add up to the total (max diff ' + maxDiff.toExponential(2) + ')');
      // decomposition element x l, and a sigma change must redraw the curve
      const dec = $('#page-dos .dos-decomp');
      dec.value = 'ell';
      dec.dispatchEvent(new Event('change'));
      await sleep(100);
      const before = $('#page-dos .dos-box svg path[data-total="1"]').getAttribute('d');
      const sl = $('#page-dos .dos-sigma');
      sl.value = '0.15';
      sl.dispatchEvent(new Event('input'));
      await sleep(100);
      const after = $('#page-dos .dos-box svg path[data-total="1"]').getAttribute('d');
      check(before !== after, 'sigma change did not change the curve');
      const nLines = $$('#page-dos .dos-box svg path[fill="none"]').length;
      const png = await svgToPng(dosFigure(), { drop: '.hit, .cursor' });
      report.images.dos_h2o = png;
      const st = await colourStats(png);
      check(st.nonWhite > 0.01, 'DOS image looks blank (' + pct(st.nonWhite) + ' non-white)');
      sl.value = '0.3';
      sl.dispatchEvent(new Event('input'));
      return d.projection + ', ' + nOrb + ' orbitals, integral ' + integral.toFixed(4) + ' (expected ' + expect + '), max |sum partial - total| / max ' +
        (maxDiff / maxTot).toExponential(1) + ', ' + nLines + ' curves, image non-white ' + pct(st.nonWhite);
  },
});

registerSelfTest({
  name: 'optimize_h2o',
  order: 60,
  run: async (T) => {
    const { $, sleep, check, runAction } = T;
      const rev0 = state.structure.revision;
      await runAction('optimize');
      const o = state.results.optimize;
      check(o && o.converged, 'optimisation not converged');
      check(state.structure.revision > rev0, `revision ${state.structure.revision} not > ${rev0}`);
      set('tab', 'structure');
      await sleep(150);
      const range = $('#page-structure input[type="range"]');
      check(range && range.offsetWidth > 0, 'trajectory slider not shown');
      return `${o.n_steps} steps, ΔE = ${o.energy_change_ev.toFixed(6)} eV, revision ${rev0} → ${state.structure.revision}`;
  },
});

registerSelfTest({
  name: 'vibration_h2o',
  order: 70,
  run: async (T) => {
    const { $, $$, sleep, check, runAction } = T;
      await runAction('vibration');
      set('tab', 'vib');
      await sleep(200);
      const bars = $$('#page-vib .vib-svg rect.hit').length;
      check(bars === 3, `${bars} vibrational bars (expected 3)`);
      const sum = $('#page-vib .summary').textContent.replace(/\s+/g, ' ');
      check(sum.indexOf('2A1 + B2') >= 0, `Γvib text: ${sum}`);
      const v = state.results.vibration;
      return v.levels.map((l) => `${l.label} ${l.irrep} ${l.freq_cm.toFixed(1)}`).join('; ');
  },
});

registerSelfTest({
  name: 'animate_mode',
  order: 80,
  run: async (T) => {
    const { sleep, waitFor, check, report, pct, grab, imageDiff } = T;
      const v = state.results.vibration;
      check(v && v.modes.length >= 3, 'no vibration result');
      selectMode(2);
      await waitFor(() => ctx.viewer.vib, 5000, 'animation');
      await sleep(500);
      const a = grab();
      await sleep(400);
      const b = grab();
      report.images.vib_a = a;
      report.images.vib_b = b;
      const d = await imageDiff(a, b);
      stopVibration();
      check(!ctx.viewer.vib, 'animation did not stop');
      check(d > 0.001, `frames do not differ (${pct(d)}); is requestAnimationFrame running?`);
      return `${v.modes[2].label}: ${pct(d)} of pixels changed`;
  },
});

registerSelfTest({
  name: 'modiagram_h2o',
  order: 90,
  run: async (T) => {
    const { $, sleep, waitFor, check, actionButton } = T;
      const b = actionButton('modiagram');
      check(b && !b.disabled, `④ disabled: ${b ? b.title : ''}`);
      const prev = state.job ? state.job.id : null;
      b.click();
      const dlg = await waitFor(() => $('.modal-back .modal'), 5000, 'fragment dialog');
      const auto = $('input[type="checkbox"]', dlg);
      if (auto && !auto.checked) { auto.checked = true; auto.dispatchEvent(new Event('change')); }
      $('.modal-foot .btn-primary', dlg).click();
      await waitFor(() => state.job && state.job.id !== prev, 10000, 'modiagram start');
      const j = state.job;
      await waitFor(() => j.status !== 'running', 50000, 'modiagram finish');
      check(j.status === 'done', `modiagram ${j.status}`);
      const frame = await waitFor(() => $('.modal-back iframe'), 5000, 'result iframe');
      const doc = frame.srcdoc || '';
      check(doc.indexOf('<svg') >= 0, 'iframe srcdoc has no <svg');
      const r = state.results.modiagram;
      await sleep(500);
      const close = $('.modal-back .modal-head .btn-ghost');
      if (close) close.click();
      return `${r.left} + ${r.right}, html ${doc.length} chars`;
  },
});

registerSelfTest({
  name: 'mp2_h2o',
  order: 100,
  run: async (T) => {
    const { $, sleep, check, actionButton, runAction, waitSettled, setTheory } = T;
      await setTheory('mp2');
      await waitSettled();
      check(actionButton('vibration').disabled && actionButton('vibration').title === S.vibMeanFieldOnly, '③ not disabled for MP2 (title "' + actionButton('vibration').title + '")');
      await runAction('scf');
      const scf = state.results.scf;
      check(scf.correlation && scf.correlation.method === 'mp2', 'no MP2 correlation in the result');
      check(scf.correlation.e_corr_ev < 0, 'correlation energy ' + scf.correlation.e_corr_ev);
      set('tab', 'levels');
      await sleep(150);
      const sum = $('#page-levels .summary').textContent;
      check(sum.indexOf(S.corrEnergy + '−') >= 0 && / eV/.test(sum), 'summary: ' + sum.slice(0, 240));
      await setTheory('hf');
      await waitSettled();
      check(state.settings.theory === 'hf', 'HF not restored');
      return scf.theory_label + ' (reference ' + scf.method_label + '): E_corr = ' + scf.correlation.e_corr_ev.toFixed(6) + ' eV, E = ' + scf.e_tot_ev.toFixed(6) + ' eV';
  },
});

registerSelfTest({
  name: 'o2_uhf',
  order: 110,
  run: async (T) => {
    const { $, $$, sleep, waitFor, check, report, pct, runAction, loadExampleViaMenu, waitSettled, grab, colourStats } = T;
      await loadExampleViaMenu('O2');
      await waitFor(() => state.settings.spin === 2, 5000, 'spin 2');
      await waitSettled();
      await runAction('scf');
      const scf = state.results.scf;
      check(scf.channels.length === 2, `channels ${scf.channels.join(',')}`);
      set('tab', 'levels');
      await sleep(150);
      const cols = $$('#page-levels .lvl-svg .col-title').length;
      check(cols === 2, `${cols} column titles (expected α and β)`);
      const pig = scf.orbitals.alpha.find((o) => o.label === '1πg');
      check(pig, 'no α 1πg orbital');
      await selectOrbital({ channel: 'alpha', index: pig.index });
      await waitFor(() => !orbView.loading && (ctx.viewer.iso.shapes.length === 2 || !state.orbital), 30000, 'isosurfaces');
      check(state.orbital && ctx.viewer.iso.shapes.length === 2, 'orbital not displayed (see errors / log)');
      await sleep(300);
      const uri = grab();
      report.images.orbital_o2_pig = uri;
      const st = await colourStats(uri);
      check(st.yellow > 0.003 && st.blue > 0.003, `lobes not both visible: yellow ${pct(st.yellow)}, blue ${pct(st.blue)}`);
      const caption = $('#orbital-panel .oc-title').textContent;
      check(caption.indexOf('1πg') === 0, `caption "${caption}"`);
      return `${scf.method_label}, ⟨S²⟩ = ${scf.s2.toFixed(4)}, α MO ${pig.index} ${pig.label}; yellow ${pct(st.yellow)}, blue ${pct(st.blue)}`;
  },
});

registerSelfTest({
  name: 'atom_h',
  order: 120,
  run: async (T) => {
    const { $$, sleep, check, actionButton, runAction, loadExampleViaMenu, waitSettled } = T;
      await loadExampleViaMenu('H');
      await waitSettled();
      check(actionButton('optimize').disabled && actionButton('vibration').disabled, '② or ③ not disabled for a single atom');
      await runAction('scf');
      set('tab', 'levels');
      await sleep(200);
      const bars = $$('#page-levels .lvl-svg rect.hit').length;
      check(bars >= 1, 'no level drawn');
      const s = state.results.scf;
      return `${s.method_label}, ${bars} bars, LUMO ${s.lumo ? `${s.lumo.channel} ${s.lumo.label}` : 'null'}`;
  },
});

registerSelfTest({
  name: 'scan_h2',
  order: 130,
  run: async (T) => {
    const { $, $$, sleep, waitFor, check, report, actionButton, tabButton, loadExampleViaMenu, waitSettled, setHfSto3g, colourStats } = T;
      await loadExampleViaMenu('H2');
      setHfSto3g();
      await waitSettled();
      const b = actionButton('scan');
      check(b && !b.disabled, '⑤ disabled: ' + (b ? b.title : ''));
      const prev = state.job ? state.job.id : null;
      b.click();
      const dlg = await waitFor(() => $('.modal-back .modal'), 5000, 'scan dialog');
      const inp = $$('input[type="number"]', dlg);
      [['0.5', 0], ['1.1', 1], ['7', 2]].forEach((x) => { inp[x[1]].value = x[0]; inp[x[1]].dispatchEvent(new Event('input')); });
      await sleep(100);
      $('.modal-foot .btn-primary', dlg).click();
      await waitFor(() => state.job && state.job.id !== prev, 10000, 'scan start');
      const j = state.job;
      await waitFor(() => j.status !== 'running', 50000, 'scan finish');
      check(j.status === 'done', 'scan ' + j.status);
      await sleep(200);
      tabButton('scan').click();
      await sleep(200);
      const sc = state.results.scans[state.results.scans.length - 1];
      const dots = $$('#page-scan .scan-box svg circle.hit').length;
      check(dots === 7, dots + ' points drawn (expected 7)');
      check(sc.fit && sc.fit.ok, 'fit not ok: ' + (sc.fit && sc.fit.note));
      check(sc.fit.r_e >= 0.70 && sc.fit.r_e <= 0.73, 'R_e = ' + sc.fit.r_e);
      check(state.scanView === null && Math.abs(ctx.viewer.atoms[0][2] - state.structure.atoms[0].z) < 1e-6, 'viewer did not return to the working geometry');
      const png = await svgToPng(scanFigure(), { drop: '.hit' });
      report.images.scan_h2 = png;
      const st = await colourStats(png);
      check(st.nonWhite > 0.01, 'scan image looks blank');
      return sc.label + ': R_e = ' + sc.fit.r_e.toFixed(4) + ' Å, E_min = ' + sc.fit.e_min_ev.toFixed(4) + ' eV, k = ' + sc.fit.k_ev_per_A2.toFixed(1) +
        ' eV/Å², wavenumber ' + Math.round(sc.fit.freq_cm) + ' cm-1, ' + dots + ' points';
  },
});

registerSelfTest({
  name: 'layout',
  order: 140,
  run: async (T) => {
    const { $, $$, flushNow, check } = T;
      flushNow();
      // a window below the minimum size of #app (app.css) scrolls to every part of the page, a larger one not at all
      const root = document.documentElement;
      const app = $('#app').getBoundingClientRect();
      const small = window.innerWidth < 1080 || window.innerHeight < 600;
      const scrolls = root.scrollHeight > window.innerHeight + 1 || root.scrollWidth > window.innerWidth + 1;
      if (small) {
        check(getComputedStyle(root).overflowX === 'auto' && root.scrollWidth >= app.width - 1 && root.scrollHeight >= app.height - 1,
          `page cut off: ${Math.round(app.width)}x${Math.round(app.height)}, reachable ${root.scrollWidth}x${root.scrollHeight}`);
      }
      check(small || !scrolls, `page scrolls (${document.documentElement.scrollWidth}x${document.documentElement.scrollHeight} in ${window.innerWidth}x${window.innerHeight})`);
      const widths = ['#left', '#center', '#right'].map((s) => Math.round($(s).getBoundingClientRect().width));
      check(widths.every((w) => w > 0), `panel widths ${widths.join(',')}`);
      const hdr = $('#header').getBoundingClientRect();
      const bad = $$('#header *').filter((e) => {
        if (!e.textContent.trim() || e.offsetParent === null || e.closest('.menu')) return false;
        const r = e.getBoundingClientRect();
        return r.right > hdr.right + 1 || r.bottom > hdr.bottom + 1 || r.left < hdr.left - 1;
      });
      check(!bad.length, `header overflow: ${bad.map((e) => e.className || e.tagName).join(', ')}`);
      return `inner ${window.innerWidth}x${window.innerHeight}, panels ${widths.join(' / ')} px; ${checkVibLayout(T)}`;
  },
});

// results folder: change it in the 「設定」 dialog to a folder whose name has a space and
// Japanese characters, save a file into it, then change back through the API
// (the self-test runs with DIR/settings.json pointing at DIR/workspace, never the user's)
registerSelfTest({
  name: 'settings_workspace',
  order: 150,
  run: async (T) => {
    const { $, $$, waitFor, check, allowJapanese } = T;
      const s0 = await api.settings();
      check(!s0.locked && s0.source === 'settings', `settings: locked ${s0.locked}, source ${s0.source}`);
      const orig = s0.workspace;
      const sep = /^[A-Za-z]:\\|^\\\\/.test(orig) ? '\\' : '/';
      const folder = '結果 フォルダ（テスト）'; // i18n-ok: a Japanese folder name must work in both languages
      allowJapanese(folder);
      const target = orig.slice(0, orig.lastIndexOf(sep)) + sep + folder;
      $('#btn-settings').click();
      const dlg = await waitFor(() => $('.modal-back .settings-dialog'), 5000, 'settings dialog');
      check(dlg.getAttribute('role') === 'dialog' && dlg.getAttribute('aria-modal') === 'true', 'dialog roles');
      const langs = $$('.lang-field button[data-lang]', dlg);
      check(langs.length === 2 && langs.every((b) => (b.getAttribute('aria-pressed') === 'true') === (b.getAttribute('data-lang') === LANG)) &&
        s0.language === LANG, `language buttons ${langs.length}, page ${LANG}, server ${s0.language}`);
      const input = $('#settings-ws-path', dlg);
      check(input.value === orig, `field "${input.value}" (expected ${orig})`);
      check($('.ws-pick', dlg).hidden === !s0.can_pick, `pick button hidden ${$('.ws-pick', dlg).hidden}, can_pick ${s0.can_pick}`);
      input.value = target;
      input.dispatchEvent(new Event('input'));
      $('.ws-apply', dlg).click();
      await waitFor(() => !$('.modal-back .settings-dialog'), 10000, 'dialog closed after the change');
      const s1 = await api.settings();
      check(s1.workspace === target && s1.source === 'settings', `settings after change: ${s1.workspace} (${s1.source})`);
      const m = await api.meta();
      check(m.workspace === target, `meta.workspace ${m.workspace}`);
      check(state.meta.workspace === target && $('#btn-workspace').title.indexOf(target) >= 0, 'page does not show the new folder');
      const r = await api.exportFile({ what: 'structure_xyz' });
      check(r.path.indexOf(target + sep) === 0, `saved to ${r.path}, not inside ${target}`);
      const s2 = await api.setWorkspace({ path: orig });
      showWorkspace(s2.workspace);
      check(s2.workspace === orig && (await api.meta()).workspace === orig, `not changed back: ${s2.workspace}`);
      return `${orig} → ${target} (saved ${r.path.slice(target.length + 1)}) → ${s2.workspace}; can_pick ${s0.can_pick}`;
  },
});
