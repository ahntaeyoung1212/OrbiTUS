// Feature `dispersion` (stage SBd): the D3(BJ) dispersion correction.
// A setting control in 「詳細設定」 (「分散力補正」: なし / D3(BJ)), its summary 「D3(BJ)」 on the method line,
// a remark for ωB97X (the functional itself changes), and the correction energy of the last SCF.
// The backend (features/dispersion.py) adds res.dispersion = {model, e_disp_ev, e_disp_ha, ...} to the
// SCF result; e_tot already contains it.
import { registerStrings, registerCss, registerSettingControl } from '../registry.js';
import { S } from '../strings.js';
import { h, fmt } from '../format.js';
import { state, on } from '../store.js';
// self-test steps: ./dispersion-selftest.js, loaded by index.js after this module (guarded)

registerStrings({
  ja: {
    dispTitle: '分散力補正',
    dispNone: 'なし',
    dispD3: 'D3(BJ)',
    dispHelp: '分散力（ロンドン力）は，電子の揺らぎから生じる弱い引力で，分子どうしの重なりや大きな分子の形を決めるのに効きます．'
      + 'HF 法やふつうの汎関数（B3LYP など）はこの力をほとんど含まないので，D3(BJ) は原子間の距離から求めた補正エネルギーを全エネルギーに足して補います．',
    dispWb97x: '注意: ωB97X で D3(BJ) を選ぶと，汎関数そのものが ωB97X-D3(BJ)（ωB97X-V から VV10 を除いたもの）に変わります．'
      + 'このため，補正なしの ωB97X との全エネルギーの差（水で約 1 eV）は分散力補正エネルギーではありません．'
      + '分散力補正エネルギーは下に表示される E<sub>disp</sub> です．全エネルギーは同じ設定の計算どうしで比べてください．',
    dispLast: '直前の SCF の分散力補正: E<sub>disp</sub> = {ev} eV（{ha} Ha，{kj} kJ/mol）．全エネルギーにはこの値が含まれています．',
    dispLastFunctional: '汎関数は {f} で計算しました．',
  },
  en: {
    dispTitle: 'Dispersion correction',
    dispNone: 'None',
    dispD3: 'D3(BJ)',
    dispHelp: 'The dispersion force (London force) is a weak attraction that comes from fluctuations of the electrons. It matters for the stacking of molecules and for the shape of large molecules. '
      + 'HF and ordinary functionals (such as B3LYP) contain almost none of it, so D3(BJ) adds a correction energy, calculated from the distances between the atoms, to the total energy.',
    dispWb97x: 'Note: if you choose D3(BJ) with ωB97X, the functional itself changes to ωB97X-D3(BJ) (ωB97X-V without VV10). '
      + 'The difference in total energy from ωB97X without the correction (about 1 eV for water) is therefore not the dispersion energy. '
      + 'The dispersion energy is E<sub>disp</sub>, shown below. Compare total energies only between calculations with the same settings.',
    dispLast: 'Dispersion correction of the last SCF: E<sub>disp</sub> = {ev} eV ({ha} Ha, {kj} kJ/mol). The total energy includes this value.',
    dispLastFunctional: 'The functional used was {f}.',
  },
});
registerCss('css/dispersion.css');

const VALUES = [['none', S.dispNone], ['d3bj', S.dispD3]];
const ctl = { sel: null, warn: null, last: null };

/** Remark for the chosen combination ('' = none). Refused combinations (MP2/CCSD, functionals without
 * parameters) are not repeated here: the server's refusal appears in the estimate box. */
export function dispersionWarning(settings) {
  if (!settings || settings.dispersion !== 'd3bj') return '';
  if (settings.theory === 'dft' && settings.xc === 'wb97x') return S.dispWb97x;
  return '';
}

function updateControl(st) {
  if (!ctl.sel) return;
  const v = (st.settings && st.settings.dispersion) || 'none';
  if (ctl.sel.value !== v) ctl.sel.value = v;
  const w = dispersionWarning(st.settings);
  ctl.warn.innerHTML = w;
  ctl.warn.hidden = !w;
}

function renderLast(st) {
  if (!ctl.last) return;
  const scf = st.results && st.results.scf;
  const d = scf && scf.dispersion;
  if (!d || typeof d.e_disp_ha !== 'number') {
    ctl.last.hidden = true;
    ctl.last.innerHTML = '';
    return;
  }
  ctl.last.hidden = false;
  ctl.last.innerHTML = S.dispLast.replace('{ev}', fmt(d.e_disp_ev, 4)).replace('{ha}', fmt(d.e_disp_ha, 6))
    .replace('{kj}', fmt(d.e_disp_kjmol, 2))
    + (d.functional_changed && d.functional_label ? ` ${S.dispLastFunctional.replace('{f}', d.functional_label)}` : '');
}

registerSettingControl({
  key: 'dispersion',
  section: 'advanced',
  order: 20,
  render(box, st, onChange) {
    const sel = h('select', { 'aria-label': S.dispTitle, 'data-setting': 'dispersion' });
    for (const [v, label] of VALUES) sel.append(h('option', { value: v, text: label }));
    sel.addEventListener('change', () => onChange(sel.value));
    ctl.sel = sel;
    ctl.warn = h('div', { class: 'note disp-remark disp-warn', hidden: true });
    ctl.last = h('div', { class: 'note disp-last', hidden: true });
    box.append(h('label', { text: S.dispTitle }), sel, ctl.warn, h('div', { class: 'note', text: S.dispHelp }), ctl.last);
    on(['results'], renderLast);
    updateControl(st);
    renderLast(st);
  },
  update(st) {
    updateControl(st);
    renderLast(st);
  },
  summary: (st) => (st.settings && st.settings.dispersion === 'd3bj' ? S.dispD3 : ''),
});
