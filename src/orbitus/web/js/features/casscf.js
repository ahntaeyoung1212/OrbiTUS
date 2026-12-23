// Feature module `casscf` (OrbiTUS 0.3, stage SD): CASSCF / CASCI with the active space chosen on
// the energy-level diagram.
//
// - advanced action 「CASSCF」: switches the tab エネルギー準位 into the mode 「活性空間を選ぶ」
//   (panel-levels.setLevelPicker; the normal single-orbital selection is untouched otherwise);
// - job kind `casscf` (live plot of the macro iterations), result key `casscf`;
// - result tab 「CASSCF」: energies, natural orbitals with occupation numbers (Chart + table, 3D through
//   showCustomCube), leading configurations, states of a state-averaged run, figure and CSV.
// Pure selection logic: ../casscf-select.js (node test tests/casscf_select_check.mjs).
import { S, t, L } from '../strings.js';
import { h, esc, fmt, labelHtml, HA_EV } from '../format.js';
import { api } from '../api.js';
import { state, on, set, staleReason, jobRunning, flushNow } from '../store.js';
import {
  runJob, selectOrbital, showCustomCube, fmtDuration, sanitizeSettings, orbView, exportFile, clearOrbital,
} from '../actions.js';
import { confirmDialog } from '../ui.js';
import { Chart } from '../chart.js';
import { saveSvgFigure } from '../figure.js';
import { setLevelPicker, revealDiagram } from '../panel-levels.js';
import {
  registerStrings, registerCss, registerResult, registerTab, registerAction, registerJob, settingSuffix,
} from '../registry.js';
import {
  LIMITS, restrictedLevels, mergeSets, levelOf, toggleLevel, wholeLevels, presetRange, countSpace, casText, listedWeight,
  patternTokens,
} from '../casscf-select.js';
// self-test steps: ./casscf-selftest.js, loaded by index.js after this module (guarded)

registerStrings({
  ja: {
    casTab: 'CASSCF',
    casAct: 'CASSCF（活性空間を選ぶ）',
    casActDesc: 'エネルギー準位図で活性空間の軌道を選び，いくつかの電子配置を混ぜた波動関数（多配置）を計算します．',
    casKind: 'CASSCF',
    casNeedsScf: '先に ① エネルギー準位を計算してください．',
    casScfStale: '① の結果が今の構造・設定と合いません．① を計算し直してください．',
    casNeedsHf: '理論を「HF」にして ① を計算してください（CASSCF は HF の軌道から始めます）．',
    casNeedsRestricted: '計算方法を「制限」（開殻なら「制限開殻」）にして ① を計算してください．',
    casPickTitle: '活性空間を選ぶ',
    casPickHelp: '準位の線をクリックすると，その準位の軌道（縮退していれば全部）を活性空間に出し入れします．右の ○ で軌道の形を 3D で見られます．',
    casShowShape: '形を見る',
    casPresetNarrow: 'HOMO−1 〜 LUMO+1',
    casPresetWide: 'HOMO−2 〜 LUMO+2',
    casPresetPi: 'π 軌道',
    casPresetPiTitle: '分子面に対して反対称な軌道（π 軌道）を全部選びます．',
    casClearSel: '選択を消す',
    casOptCasci: '軌道は最適化しない（CASCI）',
    casOptSpin: 'スピン 2S',
    casOptRoots: '状態の数',
    casRootsNote: '1 = 基底状態だけ．2〜4 にすると，基底状態と励起状態を平均した軌道で一緒に計算します（状態平均）．',
    casRootsNoteCasci: '1 = 基底状態だけ．2〜4 にすると，① の軌道のまま基底状態と励起状態をいくつか計算します（平均はしません）．',
    casCrowdTitle: '重なって見える準位',
    casCrowdHelp: 'エネルギーがほとんど同じ準位です．チェックで活性空間に出し入れし，「形を見る」で軌道を 3D 表示します．',
    casCrowdClose: '閉じる',
    casRun: '実行',
    casCancel: 'キャンセル',
    casDet: '行列式 {n} 個',
    casTime: '{cls}（{time}）',
    casTimeClass: { light: 'すぐに終わります', medium: '少し時間がかかります', heavy: 'かなり時間がかかります' },
    casEstimating: '時間を見積もり中…',
    casHeavyTitle: '時間のかかる計算です',
    casHeavyBody: '{what} は {time} ほどかかりそうです．活性空間を小さくすると速くなります．実行しますか？',
    casHeavyOk: '実行する',
    casPlot: 'CASSCF のエネルギー（マクロ反復）',
    casEmpty: '「発展」の「⑨ CASSCF」で活性空間を選んで計算すると，ここに結果が出ます．',
    casStaleStructure: 'この結果は前の構造のものです．',
    casStaleSettings: 'この結果は今と違う設定（基底・電荷・スピンなど）のものです．',
    casMethod: '方法',
    casEnergy: '全エネルギー',
    casEnergyHf: 'HF のエネルギー',
    casDiff: '差 E(CAS) − E(HF)',
    casDiffNote: 'この差は，選んだ活性空間の中でいくつかの電子配置が混ざること（静的相関）による安定化です．活性空間の中だけでは表せない電子相関（動的相関）は含まないので，電子相関エネルギー全体ではありません．',
    casDiffNoteCasci: 'CASCI では軌道は ① の HF のままで，活性空間の中の電子配置だけを混ぜています．',
    casSpin: '⟨S²⟩，2S',
    casDetRow: '行列式の数',
    casIters: 'マクロ反復',
    casNatTitle: '活性空間の自然軌道と占有数',
    casNatNote: '自然軌道は，CAS の波動関数の 1 電子密度行列を対角化した軌道です．占有数は 0〜2 の値です．1 つの電子配置なら，閉殻の軌道は 2 か 0，不対電子の軌道は 1 になります．そこから離れた軌道があるほど，1 つの電子配置では表せない（多配置性の強い）状態です．軌道をクリックすると 3D で形を表示します．',
    casColNo: 'MO',
    casColLabel: 'ラベル',
    casColOcc: '占有数',
    casConfTitle: '主な電子配置',
    casConfNote: '活性空間の自然軌道（左から占有数の大きい順）への電子の入れ方．2 = 電子 2 個，↑↓ = 1 個（α / β），0 = 空．重み 1 % 以上を表示しています．',
    casConfWeight: '重み',
    casConfSum: '表の配置の重みの合計 {w} %',
    casStatesTitle: '状態',
    casColState: '状態',
    casColExc: '励起エネルギー (eV)',
    casColMain: '主な配置',
    casSaveCsv: 'CSV を保存',
    casRedo: '活性空間を選び直す',
    casNoTitle: '自然軌道 {label}（占有数 {occ}）',
    casConverged: '収束',
    casNotConverged: '未収束',
    casSecondsShort: '{s} 秒',
  },
  en: {
    casTab: 'CASSCF',
    casAct: 'CASSCF (choose the active space)',
    casActDesc: 'Choose the orbitals of the active space on the energy level diagram and calculate a wavefunction that mixes several configurations (multiconfigurational).',
    casKind: 'CASSCF',
    casNeedsScf: 'Run ① Calculate energy levels first.',
    casScfStale: 'The result of ① does not match the current structure and settings. Run ① again.',
    casNeedsHf: 'Set the theory to "HF" and run ① (CASSCF starts from HF orbitals).',
    casNeedsRestricted: 'Set the method to "Restricted (RHF / RKS)" ("Restr. open-shell (ROHF/ROKS)" for an open-shell molecule) and run ①.',
    casPickTitle: 'Choose the active space',
    casPickHelp: 'Click a level line to add its orbital (all orbitals of a degenerate level) to the active space or to remove it. The ○ on the right shows the shape of the orbital in 3D.',
    casShowShape: 'Show shape',
    casPresetNarrow: 'HOMO−1 to LUMO+1',
    casPresetWide: 'HOMO−2 to LUMO+2',
    casPresetPi: 'π orbitals',
    casPresetPiTitle: 'Chooses all orbitals that are antisymmetric with respect to the molecular plane (π orbitals).',
    casClearSel: 'Clear',
    casOptCasci: 'Do not optimize the orbitals (CASCI)',
    casOptSpin: 'Spin 2S',
    casOptRoots: 'Number of states',
    casRootsNote: '1 = ground state only. With 2 to 4, the ground state and excited states are calculated together with orbitals optimized for their average (state averaging).',
    casRootsNoteCasci: '1 = ground state only. With 2 to 4, the ground state and some excited states are calculated with the orbitals of ① as they are (no averaging).',
    casCrowdTitle: 'Overlapping levels',
    casCrowdHelp: 'These levels have almost the same energy. Use the check boxes to add them to the active space or remove them, and "Show shape" to see an orbital in 3D.',
    casCrowdClose: 'Close',
    casRun: 'Run',
    casCancel: 'Cancel',
    casDet: '{n} {n|determinant|determinants}',
    casTime: '{cls} ({time})',
    casTimeClass: { light: 'finishes quickly', medium: 'takes a little time', heavy: 'takes a long time' },
    casEstimating: 'estimating the time…',
    casHeavyTitle: 'This calculation takes time',
    casHeavyBody: '{what} will probably take {time}. A smaller active space is faster. Run it?',
    casHeavyOk: 'Run',
    casPlot: 'CASSCF energy (macro iterations)',
    casEmpty: 'Choose an active space with "⑨ CASSCF" under "Advanced" and run the calculation to show the result here.',
    casStaleStructure: 'This result belongs to the previous structure.',
    casStaleSettings: 'This result was calculated with settings (basis set, charge, spin, …) different from the present ones.',
    casMethod: 'Method',
    casEnergy: 'Total energy',
    casEnergyHf: 'HF energy',
    casDiff: 'Difference E(CAS) − E(HF)',
    casDiffNote: 'This difference is the stabilization from mixing several configurations inside the chosen active space (static correlation). Correlation beyond the active space (dynamic correlation) is not included, so it is not the whole electron correlation energy.',
    casDiffNoteCasci: 'CASCI keeps the HF orbitals of ① and mixes only the configurations inside the active space.',
    casSpin: '⟨S²⟩, 2S',
    casDetRow: 'Number of determinants',
    casIters: 'macro iterations',
    casNatTitle: 'Natural orbitals of the active space and their occupation numbers',
    casNatNote: 'Natural orbitals are the orbitals that diagonalize the one-electron density matrix of the CAS wavefunction. Occupation numbers lie between 0 and 2. In a single configuration a closed-shell orbital has 2 or 0 and the orbital of an unpaired electron has 1. The more the orbitals deviate from these values, the less a single configuration can describe the state (stronger multiconfigurational character). Click an orbital to show its shape in 3D.',
    casColNo: 'MO',
    casColLabel: 'Label',
    casColOcc: 'Occupation',
    casConfTitle: 'Main configurations',
    casConfNote: 'How the electrons fill the natural orbitals of the active space (from the left in order of decreasing occupation number). 2 = two electrons, ↑↓ = one electron (α / β), 0 = empty. Configurations with a weight of 1 % or more are shown.',
    casConfWeight: 'Weight',
    casConfSum: 'Sum of the weights in the table: {w} %',
    casStatesTitle: 'States',
    casColState: 'State',
    casColExc: 'Excitation energy (eV)',
    casColMain: 'Main configuration',
    casSaveCsv: 'Save CSV',
    casRedo: 'Choose again',
    casNoTitle: 'Natural orbital {label} (occupation number {occ})',
    casConverged: 'Converged',
    casNotConverged: 'Not converged',
    casSecondsShort: '{s} s',
  },
});
registerCss('css/casscf.css');
registerResult('casscf', null);


// ======================================================= selection mode

const pick = {
  active: false, scf: null, levels: [], selected: [], spin: 0, casci: false, nroots: 1,
  space: null, est: null, estSeq: 0, bar: null, el: null,
};

function refBlock(st) {
  const scf = st.results.scf;
  if (!scf) return S.casNeedsScf;
  if (staleReason(scf)) return S.casScfStale;
  const s = scf.settings || {};
  if (s.theory !== 'hf') return S.casNeedsHf;
  if (scf.channels.length !== 1 || scf.channels[0] !== 'restricted') return S.casNeedsRestricted;
  return '';
}

async function enterPick(st) {
  if (refBlock(st) || jobRunning()) return;
  const scf = st.results.scf;
  pick.scf = scf;
  // selection units: degenerate levels, and sets with the same degenerate label (ROHF π components)
  pick.levels = mergeSets(restrictedLevels(scf));
  pick.spin = (scf.settings && scf.settings.spin) | 0;
  pick.space = null;
  const fresh = !pick.active || !pick.selected.length;
  if (fresh) {
    pick.selected = defaultSelection(scf, null);
    pick.userChanged = false;
  }
  pick.selected = wholeLevels(pick.levels, pick.selected);
  pick.active = true;
  if (!pick.bar) buildBar();
  set('tab', 'levels');
  updatePick();
  try {
    pick.space = await api.get('/api/casscf/space');
  } catch (e) {
    pick.space = null;
  }
  if (!pick.active) return;
  // planar molecules: the π space is the balanced default (HOMO−1〜LUMO+1 may mix σ and π and break symmetry)
  if (fresh && !pick.userChanged && pick.space) pick.selected = defaultSelection(scf, pick.space.pi);
  updatePick();
  flushNow(); // the tab may still be hidden
  revealDiagram();
}

/** π space when offered and valid, else HOMO−1〜LUMO+1, else HOMO〜LUMO (whole degenerate sets). */
function defaultSelection(scf, pi) {
  const ok = (sel) => sel.length && countSpace(scf, sel, { spin: pick.spin }).ok;
  if (pi && pi.length && ok(wholeLevels(pick.levels, pi))) return wholeLevels(pick.levels, pi);
  const narrow = presetRange(pick.levels, 1, 1);
  return ok(narrow) ? narrow : presetRange(pick.levels, 0, 0);
}

function exitPick() {
  closeCrowd();
  if (!pick.active) return;
  pick.active = false;
  setLevelPicker(null);
}

function buildBar() {
  const title = h('div', { class: 'cas-pick-title' }, h('b', { text: S.casPickTitle }), h('span', { class: 'cas-pick-help', text: S.casPickHelp }));
  const status = h('div', { class: 'cas-pick-status' });
  const err = h('div', { class: 'cas-pick-err', hidden: true });
  const bNarrow = h('button', { class: 'btn btn-small', type: 'button', text: S.casPresetNarrow });
  const bWide = h('button', { class: 'btn btn-small', type: 'button', text: S.casPresetWide });
  const bPi = h('button', { class: 'btn btn-small', type: 'button', text: S.casPresetPi, title: S.casPresetPiTitle, hidden: true });
  const bClear = h('button', { class: 'btn btn-small btn-ghost', type: 'button', text: S.casClearSel, 'data-act': 'clear' });
  bNarrow.addEventListener('click', () => setSelection(presetRange(pick.levels, 1, 1)));
  const rootsLabel = h('label', { class: 'cas-inline', title: S.casRootsNote }, h('span', { text: S.casOptRoots }));
  bWide.addEventListener('click', () => setSelection(presetRange(pick.levels, 2, 2)));
  bPi.addEventListener('click', () => { if (pick.space && pick.space.pi) setSelection(pick.space.pi); });
  bClear.addEventListener('click', () => setSelection([]));
  const presets = h('div', { class: 'cas-pick-row' }, bNarrow, bWide, bPi, bClear);
  const cbCasci = h('input', { type: 'checkbox' });
  cbCasci.addEventListener('change', () => { pick.casci = cbCasci.checked; pick.userChanged = true; updatePick(); });
  const selSpin = h('select', { class: 'cas-spin' });
  selSpin.addEventListener('change', () => { pick.spin = parseInt(selSpin.value, 10) || 0; updatePick(); });
  const selRoots = h('select', { class: 'cas-roots' });
  for (let n = 1; n <= LIMITS.roots; n++) selRoots.append(h('option', { value: String(n), text: String(n) }));
  selRoots.addEventListener('change', () => { pick.nroots = parseInt(selRoots.value, 10) || 1; pick.userChanged = true; updatePick(); });
  const bRun = h('button', { class: 'btn btn-primary btn-small cas-run', type: 'button', text: S.casRun });
  const bCancel = h('button', { class: 'btn btn-small', type: 'button', text: S.casCancel });
  bRun.addEventListener('click', () => startRun());
  bCancel.addEventListener('click', () => exitPick());
  const opts = h('div', { class: 'cas-pick-row cas-pick-opts' },
    h('label', { class: 'check' }, cbCasci, h('span', { text: S.casOptCasci })),
    h('label', { class: 'cas-inline' }, h('span', { text: S.casOptSpin }), selSpin),
    rootsLabel,
    h('span', { class: 'cas-pick-btns' }, bRun, bCancel));
  rootsLabel.append(selRoots);
  pick.bar = h('div', { class: 'cas-pick' }, title, status, err, presets, opts);
  pick.el = { status, err, bPi, cbCasci, selSpin, selRoots, rootsLabel, bRun };
}

function setSelection(sel) {
  pick.selected = wholeLevels(pick.levels, sel);
  pick.userChanged = true;
  updatePick();
}

function onToggle(orbitals) {
  // the whole selection unit (degenerate level or same-label set) of the clicked level
  const lv = levelOf(pick.levels, orbitals[0]) || { orbitals };
  pick.selected = toggleLevel(pick.selected, lv);
  pick.userChanged = true;
  updatePick();
  if (crowd.box) renderCrowd();
}

// ---- nearly coincident levels (diagram onCrowd): a small list next to the click
const crowd = { box: null, levels: [], returnTo: null };

function closeCrowd(restoreFocus) {
  const wasOpen = !!crowd.box;
  if (crowd.box) crowd.box.remove();
  crowd.box = null;
  document.removeEventListener('pointerdown', crowdOutside, true);
  document.removeEventListener('keydown', crowdKey, true);
  const back = crowd.returnTo;
  crowd.returnTo = null;
  if (wasOpen && restoreFocus === true && back && back.isConnected && typeof back.focus === 'function') back.focus();
}
function crowdOutside(e) { if (crowd.box && !crowd.box.contains(e.target)) closeCrowd(); }
// Keyboard: Escape closes (focus goes back), Up/Down move between the entries, Enter or Space toggles the
// entry's check box, Tab stays inside the list.
function crowdKey(e) {
  if (!crowd.box) return;
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeCrowd(true); return; }
  if (!crowd.box.contains(document.activeElement)) return;
  const cbs = Array.from(crowd.box.querySelectorAll('.cas-crowd-row input[type=checkbox]'));
  const row = document.activeElement.closest('.cas-crowd-row');
  const i = row ? cbs.indexOf(row.querySelector('input[type=checkbox]')) : -1;
  if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && cbs.length) {
    e.preventDefault(); e.stopPropagation();
    const j = i < 0 ? 0 : (i + (e.key === 'ArrowDown' ? 1 : cbs.length - 1)) % cbs.length;
    cbs[j].focus();
  } else if (e.key === 'Enter' && document.activeElement.type === 'checkbox') {
    e.preventDefault(); e.stopPropagation();
    document.activeElement.click();
  } else if (e.key === 'Tab') {
    const f = Array.from(crowd.box.querySelectorAll('button, input'));
    if (!f.length) return;
    const k = f.indexOf(document.activeElement);
    const next = e.shiftKey ? (k <= 0 ? f.length - 1 : k - 1) : (k === f.length - 1 ? 0 : k + 1);
    e.preventDefault(); e.stopPropagation();
    f[next].focus();
  }
}

function onCrowd({ levels, x, y }) {
  const from = crowd.box ? crowd.returnTo : document.activeElement;
  closeCrowd();
  crowd.returnTo = from;
  crowd.levels = levels;
  crowd.box = h('div', { class: 'cas-crowd', role: 'dialog', 'aria-label': S.casCrowdTitle });
  document.body.append(crowd.box);
  renderCrowd();
  const r = crowd.box.getBoundingClientRect();
  const left = Math.max(8, Math.min(window.innerWidth - r.width - 8, x + 12));
  const top = Math.max(8, Math.min(window.innerHeight - r.height - 8, y - 20));
  Object.assign(crowd.box.style, { left: `${left}px`, top: `${top}px` });
  const first = crowd.box.querySelector('.cas-crowd-row input[type=checkbox]');
  if (first) first.focus();
  setTimeout(() => {
    document.addEventListener('pointerdown', crowdOutside, true);
    document.addEventListener('keydown', crowdKey, true);
  }, 0);
}

function renderCrowd() {
  if (!crowd.box) return;
  const orbs = (pick.scf && pick.scf.orbitals && pick.scf.orbitals.restricted) || [];
  const sel = new Set(pick.selected);
  const head = h('div', { class: 'cas-crowd-head' }, h('b', { text: S.casCrowdTitle }));
  const bX = h('button', { class: 'btn btn-small btn-ghost', type: 'button', text: S.casCrowdClose });
  bX.addEventListener('click', () => closeCrowd(true));
  head.append(bX);
  const rows = crowd.levels.map((orbitals) => {
    const o = orbs[orbitals[0] - 1] || {};
    const unit = levelOf(pick.levels, orbitals[0]) || { orbitals };
    const cb = h('input', { type: 'checkbox' });
    cb.checked = unit.orbitals.every((i) => sel.has(i));
    cb.indeterminate = !cb.checked && unit.orbitals.some((i) => sel.has(i));
    cb.addEventListener('change', () => onToggle(orbitals));
    const name = h('span', { class: 'cas-crowd-name' });
    name.innerHTML = `${labelHtml(o.label || `MO ${orbitals[0]}`)}${orbitals.length > 1 ? ` <span class="sub">×${orbitals.length}</span>` : ''}`;
    const en = h('span', { class: 'cas-crowd-e num', text: `${fmt(o.energy_ev, 3)} eV` });
    const bShow = h('button', { class: 'btn btn-small', type: 'button', text: S.casShowShape });
    bShow.addEventListener('click', () => {
      const cur = state.orbital && state.orbital.channel === 'restricted' ? orbitals.indexOf(state.orbital.index) : -1;
      selectOrbital({ channel: 'restricted', index: orbitals[(cur + 1) % orbitals.length] });
    });
    return h('div', { class: 'cas-crowd-row' }, h('label', { class: 'check' }, cb, name), en, bShow);
  });
  // keep the keyboard focus on the same entry when the list is drawn again (after a toggle)
  const act = document.activeElement;
  const oldRows = Array.from(crowd.box.querySelectorAll('.cas-crowd-row'));
  const ri = act && act.closest ? oldRows.indexOf(act.closest('.cas-crowd-row')) : -1;
  const onCb = !!(act && act.type === 'checkbox');
  crowd.box.replaceChildren(head, h('p', { class: 'cas-crowd-help', text: S.casCrowdHelp }), ...rows);
  if (ri >= 0 && rows[ri]) (rows[ri].querySelector(onCb ? 'input' : 'button') || rows[ri]).focus();
}

function currentSpace() {
  return countSpace(pick.scf, pick.selected, { spin: pick.spin, casci: pick.casci });
}

function updatePick() {
  if (!pick.active || !pick.bar) return;
  const e = pick.el;
  const sp = currentSpace();
  // spin choices: same parity as the active electrons, up to what fits
  const nel = sp.nel;
  const maxS = Math.max(0, Math.min(nel, 2 * sp.ncas - nel));
  const choices = [];
  for (let s2 = nel % 2; s2 <= maxS; s2 += 2) choices.push(s2);
  if (choices.indexOf(pick.spin) < 0) choices.push(pick.spin);
  choices.sort((a, b) => a - b);
  const want = choices.map(String).join(',');
  if (e.selSpin.dataset.choices !== want) {
    e.selSpin.replaceChildren(...choices.map((v) => h('option', { value: String(v), text: String(v) })));
    e.selSpin.dataset.choices = want;
  }
  e.selSpin.value = String(pick.spin);
  e.cbCasci.checked = pick.casci;
  e.selRoots.value = String(pick.nroots);
  e.rootsLabel.title = pick.casci ? S.casRootsNoteCasci : S.casRootsNote;
  e.bPi.hidden = !(pick.space && pick.space.pi && pick.space.pi.length);
  Object.assign(e.status.dataset, { nel: sp.nel, ncas: sp.ncas, ndet: sp.ndet }); // for the self-test
  const head = `<span class="cas-big">${L('活性空間 ', 'Active space ')}${esc(casText(sp.nel, sp.ncas))}</span>`;
  if (sp.ok) {
    let timeTxt = S.casEstimating;
    const est = pick.est;
    if (est && est.key === estKey(sp)) {
      timeTxt = est.cls ? t('casTime', { cls: S.casTimeClass[est.cls], time: fmtDuration(est.sec) }) : '';
    }
    e.status.innerHTML = `${head}<span class="cas-sep">·</span>${esc(t('casDet', { n: sp.ndet.toLocaleString('ja-JP') }))}` +
      (timeTxt ? `<span class="cas-sep">·</span><span class="cas-time${est && est.cls === 'heavy' ? ' cas-heavy' : ''}">${esc(timeTxt)}</span>` : '');
    e.err.hidden = true;
    scheduleEstimate(sp);
  } else {
    e.status.innerHTML = head;
    e.err.textContent = sp.message;
    e.err.hidden = false;
  }
  e.bRun.disabled = !sp.ok || jobRunning();
  setLevelPicker({
    bar: pick.bar, selected: pick.selected, onToggle, onCrowd, showTitle: S.casShowShape,
    onShow: (sel) => selectOrbital(sel),
  });
}

function estKey(sp) {
  return `${sp.ncas}|${sp.na}|${sp.nb}|${pick.casci}|${pick.nroots}`;
}

let estTimer = null;
function scheduleEstimate(sp) {
  const key = estKey(sp);
  if (pick.est && pick.est.key === key) return;
  clearTimeout(estTimer);
  estTimer = setTimeout(async () => {
    const my = ++pick.estSeq;
    try {
      const r = await api.estimate(sanitizeSettings(Object.assign({}, state.settings)),
        { casscf: { ncas: sp.ncas, nelecas: [sp.na, sp.nb], casci: pick.casci, nroots: pick.nroots } });
      if (my !== pick.estSeq) return;
      const cls = r && r.cost ? r.cost.casscf : null;
      const sec = r && r.seconds ? r.seconds.casscf : null;
      pick.est = { key, cls: cls || null, sec };
    } catch (e) {
      if (my !== pick.estSeq) return;
      pick.est = { key, cls: null, sec: null };
    }
    updatePick();
  }, 150);
}

async function startRun() {
  const sp = currentSpace();
  if (!sp.ok || jobRunning()) return;
  const what = `${pick.casci ? 'CASCI' : 'CASSCF'}(${sp.nel},${sp.ncas})`;
  const est = pick.est && pick.est.key === estKey(sp) ? pick.est : null;
  if (est && est.cls === 'heavy') {
    const ok = await confirmDialog(S.casHeavyTitle, t('casHeavyBody', { what, time: fmtDuration(est.sec) }), S.casHeavyOk);
    if (!ok) return;
  }
  await runJob('casscf', { orbitals: pick.selected.slice(), spin: pick.spin, casci: pick.casci, nroots: pick.nroots }, { confirmed: true });
  if (jobRunning()) exitPick();
}

// leave the mode when its SCF result goes away or changes
on(['results', 'structure', 'settings'], (st) => {
  if (!pick.active) return;
  if (st.results.scf !== pick.scf || refBlock(st)) exitPick();
});
on(['job'], () => {
  if (pick.active && pick.el) pick.el.bRun.disabled = !currentSpace().ok || jobRunning();
});

// ======================================================= action + job

registerAction({
  id: 'casscf', kind: 'casscf', section: 'advanced', order: 50, title: S.casAct, desc: S.casActDesc,
  blockReason: (st) => refBlock(st),
  onClick: (st) => enterPick(st),
});

registerJob({
  kind: 'casscf', label: S.casKind, resultKey: 'casscf', tab: 'casscf',
  onStart: (job) => { job.casIters = []; exitPick(); },
  onRetry: (job) => { job.casIters = []; },
  onEvent: (ev, job) => {
    if (ev.type !== 'cas_iter') return;
    if (!job.casIters) job.casIters = [];
    if (typeof ev.e_tot_ha === 'number') job.casIters.push({ x: ev.cycle, y: ev.e_tot_ha * HA_EV });
  },
  jobPlot: (job) => (job.casIters && job.casIters.length ? { title: S.casPlot, points: job.casIters } : null),
});

// ======================================================= result tab

let R = {};
let chart = null;
let shownFor = null;

function initTab(page) {
  const empty = h('div', { class: 'empty-state', text: S.casEmpty });
  const stale = h('div', { class: 'banner banner-warn', hidden: true });
  const note = h('div', { class: 'banner banner-info', hidden: true });
  const warn = h('div', { class: 'banner banner-warn cas-warn', hidden: true });
  const summary = h('div', { class: 'summary cas-summary' });
  const diffNote = h('p', { class: 'cas-note' });
  const bFig = h('button', { class: 'btn btn-small btn-fig', type: 'button', text: S.saveFigure });
  const bCsv = h('button', { class: 'btn btn-small', type: 'button', text: S.casSaveCsv });
  const bRedo = h('button', { class: 'btn btn-small', type: 'button', text: S.casRedo });
  bFig.addEventListener('click', () => { if (chart) saveSvgFigure(chart.toSvg(), 'casscf_occupations'); });
  bCsv.addEventListener('click', () => exportFile({ what: 'casscf_csv' }));
  bRedo.addEventListener('click', () => enterPick(state));
  const tools = h('div', { class: 'diag-tools cas-tools' }, bRedo, bCsv, bFig);
  const natTitle = h('h3', { class: 'cas-h', text: S.casNatTitle });
  const interp = h('p', { class: 'cas-interp' });
  const natNote = h('p', { class: 'cas-note', text: S.casNatNote });
  const chartBox = h('div', { class: 'cas-chart' });
  const natTable = h('table', { class: 'data cas-nat' });
  natTable.addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-k]');
    if (tr) showNatural(Number(tr.getAttribute('data-k')));
  });
  const confTitle = h('h3', { class: 'cas-h', text: S.casConfTitle });
  const confNote = h('p', { class: 'cas-note', text: S.casConfNote });
  const confTable = h('table', { class: 'data cas-conf' });
  const confSum = h('p', { class: 'cas-sum' });
  const statesTitle = h('h3', { class: 'cas-h', text: S.casStatesTitle });
  const statesTable = h('table', { class: 'data cas-states' });
  const statesBox = h('div', { hidden: true }, statesTitle, statesTable);
  const content = h('div', { class: 'cas-content' }, stale, warn, note, summary, diffNote, tools, natTitle, interp, chartBox,
    natNote, h('div', { class: 'tbl-scroll' }, natTable), confTitle, confNote, h('div', { class: 'tbl-scroll' }, confTable), confSum, statesBox);
  page.append(empty, content);
  chart = new Chart(chartBox, {
    xLabel: L('自然軌道', 'Natural orbital'), yLabel: L('占有数', 'Occupation number'),
    onPick: (id, i) => { if (id === 'occ') showNatural(i); },
  });
  R = { empty, content, stale, warn, note, summary, diffNote, interp, natTable, confTable, confSum, statesBox, statesTable };
  on(['results', 'structure', 'settings'], render);
  on(['orbital'], markShown);
  on(['tab'], (st) => { if (st.tab === 'casscf' && chart) chart.render(); });
  render(state);
}

function methodText(res) {
  return `${res.method}(${res.nelecas[0] + res.nelecas[1]},${res.ncas})`;
}

function render(st) {
  const res = st.results.casscf;
  R.empty.hidden = !!res;
  R.content.hidden = !res;
  if (!res) {
    shownFor = null;
    return;
  }
  const why = staleReason(res);
  R.stale.hidden = !why;
  R.stale.textContent = why === 'structure' ? S.casStaleStructure : S.casStaleSettings;
  R.note.hidden = !res.note;
  R.note.textContent = res.note || '';
  // results that differ from the selection (orbital swaps, broken symmetry, a cut degenerate level)
  const warns = String(res.warning || '').split('\n').filter(Boolean);
  R.warn.hidden = !warns.length;
  R.warn.replaceChildren(...warns.map((w) => h('p', { text: w })));
  if (shownFor === res) return;
  shownFor = res;
  const conv = res.converged === false ? `<span class="badge-bad">${esc(S.casNotConverged)}</span>` : `<span class="badge-ok">${esc(S.casConverged)}</span>`;
  const bid = res.settings ? res.settings.basis : '';
  const bdef = ((st.meta && st.meta.basis_sets) || []).find((x) => x.id === bid);
  const basis = bdef ? bdef.label : bid;
  const ref = res.reference || (res.spin ? 'ROHF' : 'RHF');   // older results had no field
  const ev = (x, d) => `${esc(fmt(x, d))} eV`;
  const rows = [
    [`${S.casEnergy} (${methodText(res)})`, `<span class="big num">${ev(res.e_cas_ev, 6)}</span><br><span class="sub num">${esc(fmt(res.e_cas_ha, 8))} Hartree</span>`],
    [S.casEnergyHf, `<span class="num">${ev(res.e_hf_ev, 6)}</span> <span class="sub num">${esc(fmt(res.e_hf_ha, 8))} Hartree</span>`],
    [S.casDiff, `<span class="num"><b>${ev(res.e_diff_ev, 4)}</b></span> <span class="sub num">${esc(fmt(res.e_diff_ha, 8))} Hartree</span>`],
    [S.casMethod, `<span class="badge-method">${esc(methodText(res))}</span>${conv}<span class="sub"> ${L('参照', 'reference')} ${esc(ref)} / ${esc(basis)}${esc(settingSuffix(res.settings))}</span>`],
    [S.casSpin, `<span class="num">${esc(fmt(res.s2, 4))}</span>${L('，', ', ')}<span class="num">${res.spin}</span>`],
    [S.casDetRow, `<span class="num">${Number(res.n_det).toLocaleString('ja-JP')}</span>` +
      (res.casci ? '' : `<span class="sub">${L(`　${esc(S.casIters)} ${res.macro_iterations} 回`, ` · ${esc(S.casIters)}: ${res.macro_iterations}`)}</span>`) +
      (typeof res.timing_s === 'number' ? `<span class="sub">${L('　', ' · ')}${esc(t('casSecondsShort', { s: fmt(res.timing_s, 1) }))}</span>` : '')],
  ];
  const keyHtml = (k) => String(k).split(' (').map((x, i) => `<span class="nw">${esc(i ? `(${x}` : x)}</span>`).join(' ');
  R.summary.innerHTML = rows.map(([k, v]) => `<div class="k">${keyHtml(k)}</div><div class="v">${v}</div>`).join('');
  R.diffNote.textContent = res.diff_note || (S.casDiffNote + (res.casci ? ` ${S.casDiffNoteCasci}` : ''));
  R.interp.textContent = res.interpretation || '';
  // natural orbitals
  const nat = res.natural || [];
  chart.setSeries([{
    id: 'occ', type: 'sticks', x: nat.map((_, k) => k + 1), y: nat.map((n) => n.occupation), color: '#1F6FD1', width: 14,
    // with more than 4 sticks the names would overlap in a 390 px panel: numbers only (names are in the table)
    pickable: true, labels: nat.map((n) => (nat.length > 4 ? fmt(n.occupation, 2) : `${n.label || ''} ${fmt(n.occupation, 2)}`)),
  }]);
  chart.setRange({ x: [0, nat.length + 1], y: [0, 2.3] });
  R.natTable.innerHTML = `<thead><tr><th>${esc(S.casColNo)}</th><th class="l">${esc(S.casColLabel)}</th><th>${esc(S.casColOcc)}</th><th class="l"></th></tr></thead><tbody>` +
    nat.map((n, k) => `<tr class="clickable" data-k="${k}"><td>${n.index}</td><td class="l">${labelHtml(n.label || '')}</td>` +
      `<td><b>${esc(fmt(n.occupation, 4))}</b></td><td class="l"><span class="cas-bar"><i style="width:${Math.max(0, Math.min(100, n.occupation * 50)).toFixed(1)}%"></i></span></td></tr>`).join('') + '</tbody>';
  // configurations (over the natural orbitals, left = largest occupation)
  const head = `<thead><tr><th>${esc(S.casConfWeight)}</th>${nat.map((n) => `<th class="cas-occ-col">${labelHtml(n.label || String(n.index))}</th>`).join('')}</tr></thead>`;
  const confRows = (res.configurations || []).map((c) => `<tr><td><b>${esc(fmt(100 * c.weight, 1))} %</b></td>` +
    patternTokens(c.pattern).map((x) => `<td class="cas-occ-col cas-tok-${x === '2' ? 'd' : x === '0' ? 'e' : 's'}">${esc(x)}</td>`).join('') + '</tr>').join('');
  R.confTable.innerHTML = `${head}<tbody>${confRows}</tbody>`;
  R.confSum.textContent = t('casConfSum', { w: fmt(listedWeight(res.configurations), 1) });
  // states (state-averaged CASSCF or several CASCI roots)
  const states = res.states || [];
  R.statesBox.hidden = states.length < 2;
  if (states.length >= 2) {
    R.statesTable.innerHTML = `<thead><tr><th>${esc(S.casColState)}</th><th>E (eV)</th><th>${esc(S.casColExc)}</th><th>⟨S²⟩</th><th class="l">${esc(S.casColMain)}</th></tr></thead><tbody>` +
      states.map((s) => {
        const c = (s.configurations || [])[0];
        return `<tr><td>${s.state === 0 ? L('基底状態', 'Ground') : L(`励起 ${s.state}`, `Excited ${s.state}`)}</td><td>${esc(fmt(s.e_ev, 4))}</td><td><b>${esc(fmt(s.excitation_ev, 3))}</b></td>` +
          `<td>${esc(fmt(s.s2, 3))}</td><td class="l">${c ? `${esc(c.pattern)} <span class="sub">(${esc(fmt(100 * c.weight, 0))} %)</span>` : ''}</td></tr>`;
      }).join('') + '</tbody>';
  }
  markShown(st);
}

function cubeKey(res, idx) {
  return `casscf|${res.method}|${res.ncas}|${res.e_cas_ha}|${idx}|${orbView.points}`;
}

function showNatural(k) {
  const res = state.results.casscf;
  if (!res || !res.natural || !res.natural[k]) return;
  if (staleReason(res) === 'structure') return;
  const n = res.natural[k];
  const points = orbView.points;
  showCustomCube({
    key: cubeKey(res, n.index),
    title: t('casNoTitle', { label: n.label || `MO ${n.index}`, occ: fmt(n.occupation, 3) }),
    subtitle: methodText(res),
    load: () => api.get('/api/casscf/cube', { index: n.index, points }, { text: true }),
  });
}

function markShown(st) {
  const res = st.results.casscf;
  if (!res || !R.natTable) return;
  const o = st.orbital;
  let k = -1;
  if (o && typeof o.custom === 'string' && o.custom.startsWith('casscf|')) {
    const idx = Number(o.custom.split('|')[4]);
    k = (res.natural || []).findIndex((n) => n.index === idx && o.custom === cubeKey(res, idx));
  }
  for (const tr of R.natTable.querySelectorAll('tr[data-k]')) tr.classList.toggle('sel', Number(tr.getAttribute('data-k')) === k);
  if (chart) chart.setSelection(k >= 0 ? 'occ' : null, k >= 0 ? k : null);
}

registerTab({
  id: 'casscf', label: S.casTab, order: 75, init: initTab,
  visible: (st) => !!st.results.casscf,
});

// for the self-test
export const casscfDebug = { pick, crowd, onCrowd, closeCrowd, enterPick, exitPick, currentSpace, showNatural, chart: () => chart, clearOrbital };
