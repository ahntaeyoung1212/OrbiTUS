// Feature module `environment` (OrbiTUS 0.3, stage SB part 2): the solvent setting (IEF-PCM).
// Control 「溶媒」 in 詳細設定, the short text 「水中」 for method lines, and a log line with the
// electrostatic solvation energy when a result computed in a solvent arrives.
import { S, t } from '../strings.js';
import { h, esc, fmt } from '../format.js';
import { state, on } from '../store.js';
import { addLog } from '../ui.js';
import { registerStrings, registerCss, registerSettingControl } from '../registry.js';
import { solventData, loadSolvents, solventEntry, solventShort } from '../environment-list.js';

registerStrings({
  ja: {
    envSolvent: '溶媒',
    envNone: 'なし（気相）',
    envEps: 'ε = {eps}',
    envPcm: '溶媒を連続誘電体とみなす IEF-PCM で計算します（分子のまわりの空洞の外を，誘電率 ε の誘電体で置き換えます）．',
    envGas: '分子軌道ダイアグラム（CrystOD）は溶媒を入れずに気相で計算します．',
    envLog: '溶媒 {label}（{model}，ε = {eps}）：静電的な溶媒和エネルギー {ev} eV（{kj} kJ/mol）',
    envLoadFailed: '溶媒の一覧を読み込めませんでした．',
    envModGas: '気相で計算（溶媒なし）',
    envModGasLong: '分子軌道ダイアグラムは CrystOD が溶媒を入れずに（気相で）計算します．エネルギー準位のタブの軌道（{solvent}）とは少し違います．',
  },
  en: {
    envSolvent: 'Solvent',
    envNone: 'None (gas phase)',
    envEps: 'ε = {eps}',
    envPcm: 'The solvent is treated as a continuous dielectric with IEF-PCM (outside a cavity around the molecule there is a dielectric medium with the dielectric constant ε).',
    envGas: 'The MO diagram (CrystOD) is calculated in the gas phase, without the solvent.',
    envLog: 'Solvent: {label} ({model}, ε = {eps}). Electrostatic solvation energy: {ev} eV ({kj} kJ/mol)',
    envLoadFailed: 'The list of solvents could not be loaded.',
    envModGas: 'Gas phase (no solvent)',
    envModGasLong: 'CrystOD calculates the MO diagram without the solvent (in the gas phase). Its orbitals differ slightly from those in the "Energy levels" tab ({solvent}).',
  },
});

registerCss('css/excited.css');

const seen = new WeakSet();

registerSettingControl({
  key: 'solvent',
  section: 'advanced',
  order: 20,
  render(box, st, onChange) {
    const sel = h('select', { 'aria-label': S.envSolvent });
    const eps = h('span', { class: 'env-eps num' });
    const note = h('div', { class: 'env-note' });
    box.append(h('label', { text: S.envSolvent }), h('div', { class: 'env-row' }, sel, eps), note);
    const fill = () => {
      sel.replaceChildren(h('option', { value: 'none', text: S.envNone }));
      for (const s of solventData.list) if (s.key !== 'none') sel.append(h('option', { value: s.key, text: s.label }));
      if (!solventData.loaded && solventData.error) note.textContent = S.envLoadFailed;
      sync();
    };
    const sync = () => {
      const k = (state.settings && state.settings.solvent) || 'none';
      if (Array.prototype.some.call(sel.options, (o) => o.value === k)) sel.value = k;
      const e = solventEntry(k);
      eps.textContent = e ? t('envEps', { eps: fmt(e.eps, e.eps >= 10 ? 1 : 2) }) : '';
      note.innerHTML = e ? `${esc(S.envPcm)}<br><span class="env-gas">${esc(S.envGas)}</span>` : '';
    };
    sel.addEventListener('change', () => onChange(sel.value));
    box._envSync = sync;
    fill();
    loadSolvents(fill);
  },
  update(st) {
    const box = document.querySelector('.setting-ctl[data-key="solvent"]');
    if (box && box._envSync) box._envSync();
  },
  summary: (st) => solventShort(st.settings && st.settings.solvent),
});

// log line when a result with a solvent arrives (ScfResult.solvent; the SCF hook gives it)
on(['results'], (st) => {
  const r = st.results && st.results.scf;
  if (!r || !r.solvent || seen.has(r)) return;
  seen.add(r);
  const s = r.solvent;
  addLog('info', t('envLog', {
    label: s.label, model: s.model, eps: fmt(s.eps, 2), ev: fmt(s.e_solvent_ev, 3), kj: fmt(s.e_solvent_kjmol, 1),
  }));
  if (s.note) addLog('info', s.note);
});

// The MO diagram (CrystOD, core feature) is always a gas-phase calculation: say so in its dialog and
// in the window of the diagram whenever a solvent is set.
function markModiagram(node) {
  const key = (state.settings && state.settings.solvent) || 'none';
  if (key === 'none' || !node || !node.querySelector) return;
  const h2 = node.querySelector('.modal-head h2');
  if (!h2 || h2.textContent.indexOf(S.modTitle) !== 0 || node.querySelector('.env-mod-gas')) return;
  const long = t('envModGasLong', { solvent: solventShort(key) });
  const tools = node.querySelector('.modal-head-tools');
  if (node.querySelector('iframe') && tools) {
    tools.prepend(h('span', { class: 'env-mod-gas env-chip', title: long, text: S.envModGas }));
  } else {
    const body = node.querySelector('.modal-body');
    if (body) body.append(h('div', { class: 'env-mod-gas banner banner-info', text: long }));
  }
}
if (typeof MutationObserver !== 'undefined' && typeof document !== 'undefined') {
  const start = () => {
    const root = document.getElementById('modal-root');
    if (!root) return;
    new MutationObserver((list) => {
      for (const m of list) for (const n of m.addedNodes) markModiagram(n);
    }).observe(root, { childList: true });
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
}

loadSolvents();
