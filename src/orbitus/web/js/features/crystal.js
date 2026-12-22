// Feature module `crystal` (OrbiTUS 0.3, stage SF): crystals as a second structure kind.
// Setting controls, the actions ① 結晶の SCF ② バンド構造 ③ 状態密度, the tabs 「バンド構造」 and
// 「状態密度」, crystal orbitals in 3D, the 「結晶」 group of the sample picker, the cell switches of
// the viewer, and the self-test steps (crystal-selftest.js).
import { ApiError, netHooks } from '../api.js';
import { S, L } from '../strings.js';
import { state, on, touch, jobRunning, staleReason } from '../store.js';
import { h, esc, fmt, safeHtml, HA_EV } from '../format.js';
import { ctx, showCustomCube, clearOrbital, exportFile, updateSettings, runJob } from '../actions.js';
import { toast, showError } from '../ui.js';
import { addExampleGroup } from '../sample-picker.js';
import { Chart } from '../chart.js';
import { saveSvgFigure } from '../figure.js';
import {
  registerStrings, registerCss, registerResult, registerTab, registerAction, registerJob, registerSettingControl,
} from '../registry.js';
import { bandNotes, pairKey, pathLines } from '../crystal-math.js';
import { crystalView, setCrystalView, crystalSwitches, updateCrystalSwitches, isCrystal } from '../crystal-structure.js';
// self-test steps: ./crystal-selftest.js, loaded by index.js after this module (guarded)

const CRYSTAL = ['crystal'];

registerStrings({
  ja: {
    crTabBands: 'バンド構造',
    crTabDos: '状態密度',
    crActScf: '結晶の SCF 計算',
    crActScfDesc: 'k 点をとって周期的な結晶の電子状態を求めます．全エネルギーとバンドギャップがわかります．',
    crActBands: 'バンド構造',
    crActBandsDesc: 'Brillouin ゾーンの対称点を結ぶ線に沿ってバンドを描き，対称点の既約表現を求めます．',
    crActDos: '状態密度（DOS）',
    crActDosDesc: '多くの k 点で状態密度，元素と軌道ごとの部分状態密度，原子の組の COOP / COHP を求めます．',
    crNeedScf: '先に ① 結晶の SCF 計算を実行してください．',
    crStaleScf: '設定か構造が ① のときと違います．先に ① 結晶の SCF 計算をやり直してください．',
    crXc: '汎関数（結晶）',
    crBasis: '基底（結晶）',
    crKmesh: 'k 点の数（1 方向あたり）',
    crKe: '平面波のカットオフ',
    crSmearing: 'スメアリング（金属）',
  },
  en: {
    crTabBands: 'Band structure',
    crTabDos: 'DOS',
    crActScf: 'Crystal SCF',
    crActScfDesc: 'Calculates the electronic structure of the periodic crystal on a mesh of k points. Gives the total energy and the band gap.',
    crActBands: 'Band structure',
    crActBandsDesc: 'Draws the bands along lines between symmetry points of the Brillouin zone and finds the irreducible representations at the symmetry points.',
    crActDos: 'Density of states (DOS)',
    crActDosDesc: 'Calculates, with many k points, the density of states, its projection on each element and orbital type, and COOP / COHP of pairs of atoms.',
    crNeedScf: 'Run ① Crystal SCF first.',
    crStaleScf: 'The settings or the structure are not those of ①. Run ① Crystal SCF again first.',
    crXc: 'Functional (crystal)',
    crBasis: 'Basis set (crystal)',
    crKmesh: 'Number of k points (per direction)',
    crKe: 'Plane-wave cutoff',
    crSmearing: 'Smearing (metals)',
  },
});
registerCss('css/crystal.css');

registerResult('cscf', null, { settingsSource: true });
registerResult('cbands', null);
registerResult('cdos', null);

// ---------------- small helpers ----------------

const meta = typeof document !== 'undefined' ? document.querySelector('meta[name="orbitus-token"]') : null;
const TOKEN = meta ? meta.getAttribute('content') : '';

async function getRoute(path, text) {
  let res;
  try {
    res = await fetch(path, { method: 'GET', cache: 'no-store', headers: { 'X-ORBITUS-Token': TOKEN } });
  } catch (e) {
    if (netHooks.down) netHooks.down();
    throw new ApiError('network', S.networkError, String(e), 0);
  }
  if (netHooks.up && res.status !== 403) netHooks.up();
  if (!res.ok) {
    let er = {};
    try { er = ((await res.json()) || {}).error || {}; } catch (e) { /* not JSON */ }
    throw new ApiError(er.code || `http_${res.status}`, er.message || S.unknownError, er.detail || `GET ${path}: HTTP ${res.status}`, res.status);
  }
  return text ? res.text() : res.json();
}

/** "GAMMA" → "Γ", "SIGMA_0" → "Σ₀" (labels of seekpath). */
export function kLabel(lab) {
  const greek = { GAMMA: 'Γ', SIGMA: 'Σ', DELTA: 'Δ', LAMBDA: 'Λ' };
  return String(lab || '').split('|').map((p) => {
    const m = /^([A-Z]+)(?:_(\d+))?$/.exec(p);
    if (!m) return p;
    const base = greek[m[1]] || m[1];
    const sub = m[2] ? String(m[2]).replace(/\d/g, (d) => '₀₁₂₃₄₅₆₇₈₉'[d]) : '';
    return base + sub;
  }).join('|');
}

/** Fresh result of the current structure and the current crystal settings? */
function freshResult(key) {
  const r = state.results[key];
  return r && !staleReason(r) ? r : null;
}

/** "+0.123" / "−0.123" */
function signed(x, d = 3) {
  return `${x >= 0 ? '+' : '−'}${fmt(Math.abs(x), d)}`;
}

function ev(x, d) {
  return `${fmt(x, d === undefined ? 3 : d)} eV`;
}

// ---------------- settings controls ----------------

function segControl(key, choices) {
  return {
    render(box, st, onChange) {
      const seg = h('div', { class: 'seg' });
      for (const [v, label] of choices) {
        const b = h('button', { type: 'button', text: label, 'data-value': String(v) });
        b.addEventListener('click', () => onChange(v));
        seg.append(b);
      }
      box.append(h('div', { class: 'lbl', text: S[`cr${key}`] || key }), seg);
      box._seg = seg;
    },
  };
}

function selectControl(box, label, choices, onChange) {
  const sel = h('select');
  for (const [v, text] of choices) sel.append(h('option', { value: String(v), text }));
  sel.addEventListener('change', () => {
    const c = choices.find(([v]) => String(v) === sel.value);
    onChange(c ? c[0] : sel.value);
  });
  box.append(h('label', { text: label }), sel);
  return sel;
}

const XC = [['lda', 'LDA'], ['pbe', 'PBE']];
registerSettingControl({
  key: 'crystal_xc', section: 'main', order: 600, structureKinds: CRYSTAL,
  render(box, st, onChange) {
    segControl('Xc', XC).render(box, st, onChange);
    box.append(h('div', { class: 'note', text: L('結晶では LDA か PBE（GTH 擬ポテンシャルと組で使います）．',
      'For crystals: LDA or PBE (used together with GTH pseudopotentials).') }));
    this.box = box;
  },
  update(st) {
    const v = st.settings && st.settings.crystal_xc;
    for (const b of this.box._seg.children) b.classList.toggle('on', b.getAttribute('data-value') === v);
  },
  summary: (st) => (st.settings.crystal_xc ? String(st.settings.crystal_xc).toUpperCase() : ''),
});

registerSettingControl({
  key: 'crystal_basis', section: 'main', order: 610, structureKinds: CRYSTAL,
  render(box, st, onChange) {
    this.sel = selectControl(box, S.crBasis, [['gth-szv', L('GTH-SZV（最小基底）', 'GTH-SZV (minimal basis)')],
      ['gth-dzvp', L('GTH-DZVP（分極関数つき）', 'GTH-DZVP (with polarization)')]], onChange);
    this.note = h('div', { class: 'note' });
    box.append(this.note);
  },
  update(st) {
    const v = st.settings && st.settings.crystal_basis;
    if (v) this.sel.value = v;
    this.note.textContent = v === 'gth-dzvp'
      ? L('DZVP は精度が上がりますが時間がかかります．COOP と COHP は最小基底でだけ表示します．',
        'DZVP is more accurate but takes longer. COOP and COHP are shown only for the minimal basis.')
      : L('原子ごとに最小限の軌道（C なら 2s と 2p）．内殻電子は擬ポテンシャルで置き換えます．',
        'The smallest set of orbitals for each atom (2s and 2p for C). The core electrons are replaced by a pseudopotential.');
  },
});

registerSettingControl({
  key: 'kmesh', section: 'main', order: 620, structureKinds: CRYSTAL,
  render(box, st, onChange) {
    this.sel = selectControl(box, S.crKmesh, [[2, L('2（2×2×2，粗い）', '2 (2×2×2, coarse)')], [3, '3'], [4, L('4（標準）', '4 (standard)')],
      [6, L('6（細かい）', '6 (fine)')], [8, L('8（金属の収束の確かめ用）', '8 (convergence check, metals)')]], onChange);
    box.append(h('div', { class: 'note', text: L('真空の方向（層や鎖）では k 点は 1 個になります．金属では k 点を増やして全エネルギーが変わらなくなることを確かめましょう．',
      'Along a vacuum direction (layers and chains) there is only 1 k point. For metals, increase the number of k points and check that the total energy no longer changes.') }));
  },
  update(st) {
    const v = st.settings && st.settings.kmesh;
    if (v !== undefined) this.sel.value = String(v);
  },
  summary: (st) => (st.settings.kmesh ? `k ${st.settings.kmesh}` : ''),
});

registerSettingControl({
  key: 'ke_cutoff', section: 'advanced', order: 630, structureKinds: CRYSTAL,
  render(box, st, onChange) {
    this.sel = selectControl(box, S.crKe, [['auto', L('自動（元素で決めます：80～300 Ha）', 'Automatic (80–300 Ha)')], [60, '60 Ha'], [80, '80 Ha'], [120, '120 Ha'], [150, '150 Ha'], [200, '200 Ha'], [300, '300 Ha']], onChange);
    box.append(h('div', { class: 'note', text: L('自動では，基底のいちばん鋭いガウス関数で決めます．C，Si，Ge，Al など 80 Ha，Li，O，F，H，Zn，Ga など 120 Ha，Na，Be 200 Ha．K，Br，I，遷移金属などを含む結晶では全部の元素の基底が変わり，F は 200 Ha，Na は 300 Ha になります（NaCl 200 Ha，NaBr 300 Ha）．Mg は 3s 電子だけを価電子にする擬ポテンシャルを使うので 80 Ha（サンプルで全エネルギーが 1 原子あたり 1 mHa 以内，ギャップが 20 meV 以内になる値）．',
      '"Automatic" depends on the elements, through the sharpest Gaussian function of the basis set: 80 Ha for C, Si, Ge, Al and others, 120 Ha for Li, O, F, H, Zn, Ga and others, 200 Ha for Na and Be. In crystals that contain K, Br, I, a transition metal or a similar element, the basis set of all elements changes, and F needs 200 Ha and Na 300 Ha (NaCl 200 Ha, NaBr 300 Ha). For Mg it is 80 Ha, because its pseudopotential treats only the 3s electrons as valence electrons. (With these values, the total energy of the samples is within 1 mHa per atom and the gap within 20 meV.)') }));
  },
  update(st) {
    const v = st.settings && st.settings.ke_cutoff;
    if (v !== undefined) this.sel.value = String(v);
  },
});

registerSettingControl({
  key: 'smearing', section: 'advanced', order: 640, structureKinds: CRYSTAL,
  render(box, st, onChange) {
    this.sel = selectControl(box, S.crSmearing, [['auto', L('自動（金属なら 0.2 eV）', 'Automatic (0.2 eV for metals)')], ['none', L('なし', 'None')], [0.1, '0.1 eV'], [0.2, '0.2 eV'], [0.5, '0.5 eV']], onChange);
    box.append(h('div', { class: 'note', text: L('金属ではフェルミ準位の近くの占有数をなめらかにして SCF を収束させます（フェルミ分布）．',
      'For metals, the occupation numbers near the Fermi level are smoothed so that the SCF converges (Fermi-Dirac distribution).') }));
  },
  update(st) {
    const v = st.settings && st.settings.smearing;
    if (v !== undefined) this.sel.value = String(v);
  },
});

// ---------------- actions and jobs ----------------

function needScf(st) {
  const r = st.results.cscf;
  if (!r) return S.crNeedScf;
  return staleReason(r) ? S.crStaleScf : '';
}

registerAction({
  id: 'crystal_scf', kind: 'crystal_scf', section: 'basic', order: 600, title: S.crActScf, desc: S.crActScfDesc,
  estimate: true, structureKinds: CRYSTAL,
  done: (st) => !!freshResult('cscf'),
});
registerAction({
  id: 'crystal_bands', kind: 'crystal_bands', section: 'basic', order: 610, title: S.crActBands, desc: S.crActBandsDesc,
  estimate: true, structureKinds: CRYSTAL, blockReason: needScf,
  done: (st) => !!freshResult('cbands'),
});
registerAction({
  id: 'crystal_dos', kind: 'crystal_dos', section: 'basic', order: 620, title: S.crActDos, desc: S.crActDosDesc,
  estimate: true, structureKinds: CRYSTAL, blockReason: needScf,
  done: (st) => !!freshResult('cdos'),
});

registerJob({
  kind: 'crystal_scf', label: L('結晶の SCF 計算', 'Crystal SCF'), resultKey: 'cscf', tab: 'cbands',
  apply: (res, st) => {
    st.results.cscf = res;
    st.results.cbands = null;
    st.results.cdos = null;
    st.results.cbridge = null;
    if (st.orbital && st.orbital.custom !== undefined) clearOrbital();
  },
});
registerJob({
  kind: 'crystal_bands', label: L('バンド構造', 'Band structure'), resultKey: 'cbands', tab: 'cbands',
  apply: (res, st) => {
    st.results.cbands = res;
    if (st.orbital && st.orbital.custom !== undefined) clearOrbital();
  },
  jobPlot: () => null,
});
registerJob({
  kind: 'crystal_dos', label: L('状態密度', 'Density of states'), resultKey: 'cdos', tab: 'cdos',
  apply: (res, st) => { st.results.cdos = res; dosCache = null; },
});

// ---------------- tab 「バンド構造」 ----------------

let bandEl = null;
let bandChart = null;
let orbCells = 1;
let selected = null; // {k, band}

function initBands(page) {
  const empty = h('div', { class: 'empty-state', text: L('「① 結晶の SCF 計算」を実行すると，全エネルギーとバンドギャップが，続けて「② バンド構造」を実行するとバンド図が表示されます．',
      'Run "① Crystal SCF" to show the total energy and the band gap here, and then "② Band structure" to show the band diagram.') });
  const scf = h('div', { class: 'card cr-scf' });
  const chartCard = h('div', { class: 'card cr-bands' });
  const chartBox = h('div', { class: 'cr-chart' });
  const head = h('h3', null, h('span', { text: S.crActBands }), h('span', { class: 'cr-tools' }));
  const hint = h('div', { class: 'note cr-hint', text: L('対称点の点をクリックすると，その結晶軌道を 3D で表示します．エネルギーの基準（0 eV）は価電子帯の上端（金属ではフェルミ準位）です．',
      'Click a dot at a symmetry point to show that crystal orbital in 3D. The energy reference (0 eV) is the valence-band maximum (for metals, the Fermi level).') });
  const gap = h('div', { class: 'cr-gap' });
  const notes = h('div', { class: 'cr-band-notes' });
  chartCard.append(head, gap, chartBox, hint, notes);
  const irr = h('div', { class: 'card cr-irreps' });
  const orb = h('div', { class: 'card cr-orbital', hidden: true });
  page.append(empty, scf, chartCard, irr, orb);
  bandEl = { empty, scf, chartCard, chartBox, head, gap, notes, irr, orb };
  bandChart = new Chart(chartBox, {
    xLabel: L('バンド経路に沿った長さ (1/Å)', 'Distance along the band path (1/Å)'), yLabel: 'E − E_ref (eV)',
    onPick: (id, i) => {
      const m = /^sp(\d+)$/.exec(id || '');
      if (!m) return;
      const pts = bandChart._sp || [];
      const p = pts[i];
      if (p) showCrystalOrbital(p.k, p.band);
    },
  });
  const tools = head.querySelector('.cr-tools');
  const csv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
  csv.addEventListener('click', () => exportFile({ what: 'cbands_csv' }));
  const png = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
  png.addEventListener('click', () => saveSvgFigure(bandChart.toSvg(), 'bands'));
  tools.append(csv, png);
  on(['structure', 'results', 'settings'], renderBands);
  renderBands(state);
  initPageHooks();
}

/** Notes of a result, one box each. */
function noteBanners(notes) {
  return notes.map((n) => `<div class="banner banner-info" style="margin-top:6px">${esc(n)}</div>`).join('');
}

function renderScfCard(st) {
  const r = st.results.cscf;
  const el = bandEl.scf;
  el.hidden = !r;
  if (!r) return;
  const stale = staleReason(r);
  const rows = [
    [S.totalEnergy, `<b class="num">${fmt(r.e_tot_ev, 5)} eV</b> <span class="sub num">(${fmt(r.e_tot_ha, 8)} Hartree)</span>`],
    [L('1 原子あたり', 'Per atom'), `<span class="num">${fmt(r.e_per_atom_ev, 5)} eV</span>`],
    ['SCF', r.converged ? `<span class="badge-ok">${esc(S.converged)}</span>` : `<span class="badge-bad">${esc(S.notConverged)}</span>`],
    [S.method, esc(r.method_label)],
    [L('k 点', 'k points'), `<span class="num">${r.kmesh.join('×')} = ${r.nk}${L(' 点', '')}</span>`],
    [L('基底関数 / FFT 格子', 'Basis functions / FFT mesh'), `<span class="num">${r.nao}${L(' 個', '')} / ${r.fft_mesh.join('×')}</span>`],
    [L('価電子', 'Valence electrons'), `<span class="num">${r.nelectron}${L(' 個', '')}</span>`],
  ];
  const b = freshResult('cbands');
  if (r.metal) {
    rows.push([L('電子状態', 'Electronic state'), L('<b>金属</b>（バンドがフェルミ準位を横切ります）', '<b>Metal</b> (bands cross the Fermi level)')]);
    rows.push([L(`フェルミ準位（SCF の k 点 ${r.kmesh.join('×')}）`, `Fermi level (SCF k points ${r.kmesh.join('×')})`), `<span class="num">${ev(r.fermi_ev, 3)}</span> <span class="sub">(${L('生の値，スメアリング', 'raw value, smearing')} ${fmt(r.smearing_ev, 2)} eV)</span>`]);
    if (b && b.fermi) {
      rows.push([L(`フェルミ準位（k 点 ${b.fermi.fermi_mesh.join('×')}，②）`, `Fermi level (k points ${b.fermi.fermi_mesh.join('×')}, ②)`), `<b class="num">${ev(b.fermi.fermi_ev, 3)}</b> <span class="sub">(${L(`SCF の値より ${signed(b.fermi.fermi_shift_ev)} eV．こちらを使います`, `${signed(b.fermi.fermi_shift_ev)} eV from the SCF value; this one is used`)})</span>`]);
    }
  } else if (r.no_empty_band) {
    rows.push([L('電子状態', 'Electronic state'), `<b>${L('判断できません', 'Cannot be decided')}</b> <span class="sub">(${NO_EMPTY})</span>`]);
  } else if (typeof r.gap_ev === 'number') {
    const kk = (lab, k) => (lab ? kLabel(lab) : `(${(k || []).map((x) => fmt(x, 2)).join(', ')})`);
    rows.push([L('バンドギャップ（SCF の k 点と対称点の上）', 'Band gap (at the SCF k points and symmetry points)'), `<span class="num">${ev(r.gap_ev, 3)}</span> <span class="sub">(${L(`上端 ${esc(kk(r.vbm_label, r.vbm_k))}，下端 ${esc(kk(r.cbm_label, r.cbm_k))}．調べた k 点が少ないので，本当のギャップより大きめになります`,
      `valence-band maximum: ${esc(kk(r.vbm_label, r.vbm_k))}, conduction-band minimum: ${esc(kk(r.cbm_label, r.cbm_k))}. Few k points were examined, so this is larger than the real gap`)})</span>`]);
    if (b && typeof b.gap_ev === 'number') {
      rows.push([L('バンドギャップ（② のバンド経路の上）', 'Band gap (on the band path of ②)'), `<b class="num">${ev(b.gap_ev, 3)}</b> <span class="sub">(${L(`上端 ${esc(whereText(b.vbm_where))}，下端 ${esc(whereText(b.cbm_where))}．引用するならこちら`,
        `valence-band maximum: ${esc(whereText(b.vbm_where))}, conduction-band minimum: ${esc(whereText(b.cbm_where))}. This is the value to quote`)})</span>`]);
    }
  }
  let html = `<h3>${esc(S.crActScf)}</h3>`;
  if (stale) html += `<div class="banner banner-warn">${esc(S.crStaleScf)}</div>`;
  html += `<div class="kv">${rows.map(([k, v]) => `<div class="k">${esc(k)}</div><div class="v">${v}</div>`).join('')}</div>`;
  if (r.lowdin && r.lowdin.length) {
    html += `<div class="lbl" style="margin-top:8px">${L('Löwdin 電荷（価電子数 − 電子数）', 'Löwdin charges (valence electrons − electrons)')}</div><table class="data"><tbody>`;
    html += r.lowdin.map((a) => `<tr><td class="l"><b>${esc(a.el)}${a.atom + 1}</b></td><td>${fmt(a.population, 3)}${L(' 個', ' electrons')}</td><td>${a.charge >= 0 ? '+' : '−'}${fmt(Math.abs(a.charge), 3)}</td></tr>`).join('');
    html += '</tbody></table>';
  }
  html += noteBanners(r.notes || []);
  if (r.metal) {
    html += `<div class="note" style="margin-top:6px">${L('金属では，k 点が少ないと全エネルギーとフェルミ準位が大きくずれます（アルミニウムでは k 点 4×4×4 と 8×8×8 で全エネルギーが約 0.3 eV 違います）．'
      + 'k 点を増やして全エネルギーが変わらなくなるところを確かめましょう．② と ③ では，フェルミ準位を細かい k 点で求め直して 0 eV にします．',
    'For metals, the total energy and the Fermi level are far off with few k points (for aluminum, the total energies with 4×4×4 and 8×8×8 k points differ by about 0.3 eV). '
      + 'Increase the number of k points and check that the total energy no longer changes. In ② and ③, the Fermi level is calculated again on a finer k mesh and set to 0 eV.')}</div>`;
  }
  el.innerHTML = html;
}

function whereText(x) {
  return String(x || '').replace(/[A-Z]+(_\d+)?/g, (m) => kLabel(m));
}

/** Shift (eV) to add to the band energies so that 0 eV is the Fermi level of a fresh DOS job
 * when that was computed on another mesh than the band job's (metals); else 0. */
function bandShift(b) {
  const d = freshResult('cdos');
  if (!b || !b.metal || !d || !d.metal || typeof d.e_ref_ev !== 'number') return 0;
  const s = b.e_ref_ev - d.e_ref_ev;
  return Math.abs(s) > 1e-4 ? s : 0;
}

/** Band lines with breaks (NaN) at the path discontinuities ("U|K"). */
export function bandSeries(b, shift = 0) {
  const nb = b.n_bands;
  const brk = new Set(b.breaks || []);
  const xs = [];
  const idx = [];
  b.x.forEach((x, i) => {
    if (brk.has(i)) { xs.push(NaN); idx.push(-1); } // a new piece starts at i ("U|K": U = i − 1, K = i)
    xs.push(x);
    idx.push(i);
  });
  const occ = b.metal ? null : Math.floor(b.nelectron / 2);
  const out = [];
  for (let n = 0; n < nb; n++) {
    const ys = idx.map((i) => (i < 0 ? NaN : b.energies_ev[i][n] + shift));
    out.push({ id: `b${n}`, type: 'line', x: xs, y: ys, color: occ !== null && n < occ ? '#1F5FA8' : '#C2410C', width: 1.4 });
  }
  return out;
}

function renderBands(st) {
  if (!bandEl) return;
  const cr = isCrystal(st);
  const r = st.results.cscf;
  const b = st.results.cbands;
  bandEl.empty.hidden = !!(r || b) || !cr;
  renderScfCard(st);
  bandEl.chartCard.hidden = !b;
  bandEl.irr.hidden = !b;
  if (!b) { bandEl.orb.hidden = true; return; }
  const shift = bandShift(b);
  const series = bandSeries(b, shift);
  // special-point markers (pickable): every band at every labelled point
  const sp = [];
  const mx = [];
  const my = [];
  for (const p of b.special || []) {
    if (p.same_as) continue;
    for (const lv of p.levels || []) {
      sp.push({ k: p.index, band: lv.bands[0] + 1, label: p.label, lv });
      mx.push(p.x);
      my.push(lv.energy_ev + shift);
    }
  }
  bandChart._sp = sp;
  series.push({ id: 'sp0', type: 'markers', x: mx, y: my, color: '#04813F', pickable: true });
  const all = b.energies_ev.flat();
  const lo = Math.min(...all) + shift;
  const hi = Math.max(...all) + shift;
  series.push({ id: 'zero', type: 'line', x: [b.x[0], b.x[b.x.length - 1]], y: [0, 0], color: '#7E8A95', width: 1, dash: '4 3' });
  bandChart.setSeries(series);
  bandChart.setRange({ x: [b.x[0], b.x[b.x.length - 1]], y: [Math.floor(lo - 1), Math.ceil(Math.min(hi, 15) + 0.5)] });
  bandChart.setVerticalLines(pathLines(b.ticks, kLabel));
  let g = '';
  if (b.metal) {
    const f = b.fermi;
    const d = freshResult('cdos');
    g = L('金属: バンドがフェルミ準位（0 eV）を横切ります．', 'Metal: bands cross the Fermi level (0 eV).');
    if (shift && d) g += L(`0 eV は ③ 状態密度の k 点 ${d.mesh.join('×')} で求めたフェルミ準位です（② の値から ${signed(shift)} eV ずらしました）．`,
      ` 0 eV is the Fermi level found with the ${d.mesh.join('×')} k points of ③ Density of states (the bands are shifted by ${signed(shift)} eV from ②).`);
    else if (f) g += L(`0 eV は k 点 ${f.fermi_mesh.join('×')} の非 SCF 計算で求めたフェルミ準位です（SCF の k 点での値より ${signed(f.fermi_shift_ev)} eV）．`,
      ` 0 eV is the Fermi level from a non-SCF calculation with ${f.fermi_mesh.join('×')} k points (${signed(f.fermi_shift_ev)} eV from the value at the SCF k points).`);
  }
  else if (b.no_empty_band) g = esc(NO_EMPTY);
  else if (typeof b.gap_ev === 'number') {
    const direct = b.direct_gap_ev !== undefined && Math.abs(b.direct_gap_ev - b.gap_ev) < 1e-3;
    const w = (x) => esc(whereText(x));
    g = L(`バンド経路の上のバンドギャップ <b>${ev(b.gap_ev, 3)}</b>（${direct ? '直接' : '間接'}遷移．価電子帯の上端: ${w(b.vbm_where)}，伝導帯の下端: ${w(b.cbm_where)}）`,
      `Band gap on the band path: <b>${ev(b.gap_ev, 3)}</b> (${direct ? 'direct' : 'indirect'}; valence-band maximum: ${w(b.vbm_where)}, conduction-band minimum: ${w(b.cbm_where)})`);
    if (!direct && typeof b.direct_gap_ev === 'number') g += L(`，直接ギャップ ${ev(b.direct_gap_ev, 3)}（${w(b.direct_where)}）`, `. Smallest direct gap: ${ev(b.direct_gap_ev, 3)} (${w(b.direct_where)})`);
    if (b.gap_ev < 0.01) g += L('．ギャップがほぼ 0 です（グラフェンのような半金属：価電子帯と伝導帯が 1 点で接しています）',
      '. The gap is almost 0 (a semimetal like graphene: the valence and conduction bands touch at one point)');
  }
  bandEl.gap.innerHTML = g ? `<div class="cr-gap-line">${g}</div>` : '';
  bandEl.notes.innerHTML = noteBanners(bandNotes(b));
  renderIrreps(b);
}

const NO_EMPTY = L('この基底には空のバンドがありません．価電子が基底関数をすべて埋めているので，伝導帯もバンドギャップも求められず，金属かどうかも判断できません．分極関数のある基底（GTH-DZVP）を選んでください．',
  'There are no empty bands in this basis set. The valence electrons fill all basis functions, so neither the conduction band nor the band gap can be found, and it cannot be decided whether the crystal is a metal. Choose a basis set with polarization functions (GTH-DZVP).');

function renderIrreps(b) {
  let html = `<h3>${L('対称点の既約表現', 'Irreducible representations at the symmetry points')}</h3>`;
  html += `<div class="note">${L('対称点のバンドは，結晶の空間群の既約表現で分類できます．名前は CrystOD の表記（Γ₅⁺ = GM5+）で，縮退した準位は 1 つの既約表現にまとまります．行をクリックすると，その結晶軌道を 3D で表示します．',
    'At a symmetry point, the bands can be classified by the irreducible representations of the space group of the crystal. The names follow CrystOD (Γ₅⁺ = GM5+), and degenerate levels belong together to one irreducible representation. Click a row to show that crystal orbital in 3D.')}</div>`;
  if (b.labels_note) html += `<div class="banner banner-warn">${esc(b.labels_note)}</div>`;
  for (const p of b.special || []) {
    if (p.same_as) continue;
    const k = p.k ? `(${p.k.map((x) => fmt(x, 3)).join(', ')})` : '';
    html += `<div class="cr-sp"><div class="cr-sp-head"><b>${safeHtml(p.label_html || kLabel(p.label))}</b> <span class="sub num">k = ${esc(k)}</span></div>`;
    html += `<table class="data cr-levels"><thead><tr><th>E (eV)</th><th>${L('縮退', 'Degeneracy')}</th><th class="l">${S.colIrrep}</th><th>${L('バンド', 'Bands')}</th></tr></thead><tbody>`;
    for (const lv of (p.levels || []).slice().reverse()) {
      const sel = selected && selected.k === p.index && selected.band - 1 >= lv.bands[0] && selected.band - 1 < lv.bands[1];
      html += `<tr class="cr-level${sel ? ' sel' : ''}" data-k="${p.index}" data-band="${lv.bands[0] + 1}"><td>${fmt(lv.energy_ev, 3)}</td><td>${lv.degeneracy}</td><td class="l">${safeHtml(lv.label_html || '?')}</td><td class="num">${lv.bands[1] - lv.bands[0] > 1 ? `${lv.bands[0] + 1}–${lv.bands[1]}` : lv.bands[0] + 1}</td></tr>`;
    }
    html += '</tbody></table></div>';
  }
  bandEl.irr.innerHTML = html;
  for (const tr of bandEl.irr.querySelectorAll('tr.cr-level')) {
    tr.addEventListener('click', () => showCrystalOrbital(Number(tr.getAttribute('data-k')), Number(tr.getAttribute('data-band'))));
  }
}

/** Crystal orbital (band, k index on the path) in the viewer through GET /api/crystal/orbital. */
export async function showCrystalOrbital(k, band, cells) {
  const b = state.results.cbands;
  if (!b || !isCrystal()) return false;
  if (cells) orbCells = cells;
  selected = { k, band };
  // the cube covers the primitive cell(s): show the same region
  if (crystalView.cell !== 'primitive' || crystalView.repeat !== orbCells) setCrystalView({ cell: 'primitive', repeat: orbCells });
  const kf = b.kfrac[k] || [0, 0, 0];
  const e = b.energies_ev[k] ? b.energies_ev[k][band - 1] : null;
  const sp = (b.special || []).find((p) => p.index === k && !p.same_as);
  const where = sp ? kLabel(sp.label) : `k = (${kf.map((x) => fmt(x, 3)).join(', ')})`;
  let info = null;
  const q = `k=${k}&band=${band}&cells=${orbCells}&points=48`;
  const ok = await showCustomCube({
    key: `crystal:${b.revision}:${q}`,
    title: L(`結晶軌道 バンド ${band}，${where}`, `Crystal orbital: band ${band}, ${where}`),
    subtitle: e !== null ? `E − E_ref = ${fmt(e, 3)} eV` : '',
    load: async () => {
      info = await getRoute(`/api/crystal/orbital_info?${q}`);
      return getRoute(`/api/crystal/orbital?${q}`, true);
    },
  });
  renderOrbCard(ok, info, where, band);
  if (bandEl && state.results.cbands) renderIrreps(state.results.cbands);
  return ok;
}

/** The k-specific sentence: how the phase changes from cell to cell along a, b, c. */
function phaseSentence(k) {
  if (!k) return '';
  const per = (state.structure && state.structure.periodic) || [true, true, true];
  const parts = [];
  const axes = ['a', 'b', 'c'];
  k.forEach((x, i) => {
    if (!per[i]) return;
    const f = ((x % 1) + 1) % 1;
    if (Math.abs(f) < 1e-6 || Math.abs(f - 1) < 1e-6) parts.push(L(`${axes[i]} の方向には隣の単位胞でも同じ符号`, `along ${axes[i]}, the sign is the same in the next cell`));
    else if (Math.abs(f - 0.5) < 1e-6) parts.push(L(`${axes[i]} の方向には単位胞ごとに符号が反転`, `along ${axes[i]}, the sign changes from cell to cell`));
    else {
      const deg = fmt(360 * Math.min(f, 1 - f), 0);
      parts.push(L(`${axes[i]} の方向には単位胞ごとに位相が ${deg}° ずつ回る`, `along ${axes[i]}, the phase rotates by ${deg}° from cell to cell`));
    }
  });
  const kk = k.map((x) => fmt(x, 3)).join(', ');
  return L(`この k 点（${kk}，逆格子ベクトルの単位）では，${parts.join('，')}になります．`,
    ` At this k point (${kk}, in units of the reciprocal lattice vectors): ${parts.join('; ')}.`);
}

function renderOrbCard(ok, info, where, band) {
  if (!bandEl) return;
  const el = bandEl.orb;
  el.hidden = !ok;
  if (!ok) return;
  const shown = info && info.shown === 'density' ? L('|ψ|²（この k 点の結晶軌道は複素数なので，確率密度を表示しています）', '|ψ|² (the crystal orbital is complex at this k point, so the probability density is shown)')
    : L('Re ψ（位相をそろえると実数になる結晶軌道です．黄は正，青は負）', 'Re ψ (this crystal orbital becomes real with a suitable choice of phase; yellow is positive, blue is negative)');
  const bloch = L('．ブロッホの定理 ψ(r + T) = e<sup>ik·T</sup> ψ(r) で，単位胞の外の値は単位胞の中の値に位相をかけて求めています．',
    '. By the Bloch theorem ψ(r + T) = e<sup>ik·T</sup> ψ(r), the values outside the unit cell are those inside it multiplied by a phase factor.');
  el.innerHTML = `<h3><span>${L(`結晶軌道: バンド ${band}，${esc(where)}`, `Crystal orbital: band ${band}, ${esc(where)}`)}</span><span class="cr-cells"></span></h3><div class="note">${esc(shown)}${bloch}${esc(phaseSentence(selected && state.results.cbands ? state.results.cbands.kfrac[selected.k] : null))}</div>`;
  const seg = h('div', { class: 'seg' });
  for (const n of [1, 2]) {
    const b = h('button', { type: 'button', text: n === 1 ? L('単位胞 1 個', '1 unit cell') : '2×2×2', class: orbCells === n ? 'on' : '' });
    b.addEventListener('click', () => { if (selected) showCrystalOrbital(selected.k, selected.band, n); });
    seg.append(b);
  }
  el.querySelector('.cr-cells').append(seg);
}

// ---------------- tab 「状態密度」 ----------------

let dosEl = null;
let dosChart = null;
let coopChart = null;
let dosCache = null; // {key, data}
const dosView = { sigma: 0.2, bond: '', pdos: true };

function initDos(page) {
  const empty = h('div', { class: 'empty-state', text: L('「① 結晶の SCF 計算」のあと「③ 状態密度」を実行すると，状態密度（DOS），元素と軌道ごとの部分状態密度，原子の組の COOP / COHP が表示されます．',
      'Run "① Crystal SCF" and then "③ Density of states (DOS)" to show the density of states, the projected density of states of each element and orbital type, and COOP / COHP of pairs of atoms here.') });
  const card = h('div', { class: 'card cr-dos' });
  const ctl = h('div', { class: 'cr-dos-ctl' });
  const sig = h('input', { type: 'number', min: '0.02', max: '2', step: '0.05', value: String(dosView.sigma) });
  sig.addEventListener('change', () => { const v = parseFloat(sig.value); if (v >= 0.02 && v <= 2) { dosView.sigma = v; renderDos(state, true); } });
  const pd = h('input', { type: 'checkbox', checked: true });
  pd.addEventListener('change', () => { dosView.pdos = pd.checked; renderDos(state); });
  ctl.append(h('label', null, L('ガウス関数の幅 σ (eV) ', 'Gaussian width σ (eV) '), sig), h('label', { class: 'check' }, pd, h('span', { text: L('元素と軌道ごと（Löwdin）', 'By element and orbital type (Löwdin)') })));
  const box = h('div', { class: 'cr-chart' });
  const csv = h('button', { class: 'btn btn-small', type: 'button', text: S.saveCsv });
  csv.addEventListener('click', () => exportFile({ what: 'cdos_csv', sigma_ev: dosView.sigma, bond: dosView.bond || null }));
  const png = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
  png.addEventListener('click', () => saveSvgFigure(dosChart.toSvg(), 'crystal-dos'));
  card.append(h('h3', null, h('span', { text: L('状態密度', 'Density of states') }), h('span', { class: 'cr-tools' }, csv, png)), ctl, box, h('div', { class: 'cr-dos-info note' }));
  const bonds = h('div', { class: 'card cr-bonds' });
  const coopBox = h('div', { class: 'cr-chart cr-chart-small' });
  const sums = h('div', { class: 'card cr-sums' });
  page.append(empty, card, bonds, sums);
  dosEl = { empty, card, box, bonds, coopBox, sums, info: card.querySelector('.cr-dos-info') };
  dosChart = new Chart(box, { xLabel: 'E − E_ref (eV)', yLabel: L('状態密度 (状態/eV/単位胞)', 'DOS (states/eV/unit cell)') });
  on(['structure', 'results', 'settings'], (st) => renderDos(st));
  renderDos(state);
}

async function fetchDos(bond) {
  const r = state.results.cdos;
  const key = `${r.revision}|${dosView.sigma}|${bond || ''}`;
  if (dosCache && dosCache.key === key) return dosCache.data;
  const q = `sigma_ev=${dosView.sigma}&points=1200${bond ? `&bond=${encodeURIComponent(bond)}` : ''}`;
  const data = await getRoute(`/api/crystal/dos?${q}`);
  dosCache = { key, data };
  return data;
}

const PDOS_COLORS = ['#1F5FA8', '#C2410C', '#04813F', '#7C3AED', '#B45309', '#0E7490', '#BE185D', '#4B5563'];

async function renderDos(st) {
  if (!dosEl) return;
  const r = st.results.cdos;
  dosEl.empty.hidden = !!r || !isCrystal(st);
  dosEl.card.hidden = !r;
  dosEl.bonds.hidden = !r;
  dosEl.sums.hidden = !r;
  if (!r) return;
  dosView.bond = pairKey(r.bonds, dosView.bond); // another crystal has other pairs
  let d;
  try {
    d = await fetchDos(dosView.bond);
  } catch (e) {
    showError(e);
    return;
  }
  if (state.results.cdos !== r) return;
  const col = (name) => (d.columns.find((c) => c.name === name) || {}).values;
  const series = [{ id: 'total', type: 'line', x: d.grid, y: col('total'), color: '#15202B', width: 1.8, label: L('全体', 'total') }];
  if (dosView.pdos) {
    r.groups.forEach((g, i) => series.push({ id: g.key, type: 'line', x: d.grid, y: col(g.key), color: PDOS_COLORS[i % PDOS_COLORS.length], width: 1.3, label: `${g.element} ${g.l}` }));
  }
  dosChart.setSeries(series);
  const ref = r.e_ref_kind === 'fermi' ? 'E_F' : L('価電子帯の上端', 'VBM');
  dosChart.setVerticalLines([{ x: 0, label: ref }]);
  let zero = L(`基準 0 eV = ${ref}`, `0 eV = ${ref === 'VBM' ? 'valence-band maximum (VBM)' : ref}`);
  if (r.metal && typeof r.fermi_shift_ev === 'number') {
    zero = L(`基準 0 eV = この k 点で求めたフェルミ準位（フェルミ分布 σ = ${fmt(r.smearing_ev, 2)} eV．SCF の k 点での値より ${signed(r.fermi_shift_ev)} eV）`,
      `0 eV = the Fermi level found with these k points (Fermi-Dirac distribution, σ = ${fmt(r.smearing_ev, 2)} eV; ${signed(r.fermi_shift_ev)} eV from the value at the SCF k points)`);
  }
  dosEl.info.textContent = L(`${r.nk} 個の k 点（${r.mesh.join('×')}），${zero}．面積は 1 単位胞あたりの状態の数（スピンを含めて 1 バンドあたり 2）．`,
    `${r.nk} k points (${r.mesh.join('×')}). ${zero}. The area is the number of states per unit cell (2 per band, including spin).`);
  renderBondsCard(r, d, col);
  renderSums(r, d);
}

function renderBondsCard(r, d, col) {
  const el = dosEl.bonds;
  let html = `<h3><span>${L('原子の組の COOP / COHP', 'COOP / COHP of pairs of atoms')}</span><span class="cr-bond-sel"></span></h3>`;
  html += `<div class="note">${L('COOP（重なり密度）と COHP（ハミルトニアンで重みをつけた密度）は，その組の原子の間の結合性（COOP &gt; 0，−COHP &gt; 0）と反結合性を状態ごとに示します．結晶のエネルギーの 0 は真空準位ではない（決まった基準がない）ので，COHP ではエネルギーの基準 E_ref を決めて H − E_ref S で計算します．E_ref は価電子帯の上端（金属ではフェルミ準位）です．ICOHP の値はこの E_ref の選び方で変わりますが，COOP は変わりません．',
    'COOP (crystal orbital overlap population) and COHP (crystal orbital Hamilton population, the density weighted with the Hamiltonian) show for each state whether it is bonding (COOP &gt; 0, −COHP &gt; 0) or antibonding between the atoms of the pair. The zero of energy in a crystal is not the vacuum level (there is no fixed reference), so COHP is calculated with H − E_ref S for a chosen energy reference E_ref: the valence-band maximum (for metals, the Fermi level). ICOHP depends on the choice of E_ref, but COOP does not.')}</div>`;
  if (!r.bonds.length) {
    el.innerHTML = html + `<div class="sub">${L('近くの原子の組がありません．', 'There are no pairs of neighboring atoms.')}</div>`;
    return;
  }
  if (r.bonds_trusted === false) {
    let msg = `<div class="banner banner-warn cr-coop-basis">${esc(r.bonds_note || L('この基底では COOP と COHP を表示できません．', 'COOP and COHP cannot be shown with this basis set.'))}`;
    if (r.bonds_basis_fixable !== false && (!r.minimal_basis || r.overlap_min_eig < 1e-6)) msg += ` <button type="button" class="btn btn-small">${L('GTH-SZV で SCF をやり直す', 'Run the SCF again with GTH-SZV')}</button>`;
    el.innerHTML = html + msg + '</div>';
    const sw0 = el.querySelector('.cr-coop-basis button');
    if (sw0) {
      sw0.addEventListener('click', () => {
        updateSettings({ crystal_basis: 'gth-szv' });
        runJob('crystal_scf');
        toast(L('基底（結晶）を GTH-SZV にして ① 結晶の SCF 計算を始めました．終わったら ③ 状態密度を実行すると COOP と COHP が表示されます．',
          'The basis set (crystal) was changed to GTH-SZV and ① Crystal SCF was started. When it has finished, run ③ Density of states to show COOP and COHP.'));
      });
    }
    return;
  }
  html += `<table class="data cr-bond-table"><thead><tr><th class="l">${L('組（距離，原子 1 個あたりの数）', 'Pair, distance, number per atom')}</th><th>${L('ICOOP / 結合', 'ICOOP / bond')}</th><th>${L('−ICOHP / 結合 (eV)', '−ICOHP / bond (eV)')}</th></tr></thead><tbody>`;
  for (const b of r.bonds) {
    html += `<tr data-bond="${esc(b.key)}" class="${b.key === dosView.bond ? 'sel' : ''}"><td class="l">${esc(b.label)}</td><td>${r.minimal_basis ? fmt(b.icoop_bond, 3) : '–'}</td><td>${fmt(-b.icohp_bond_ev, 3)}</td></tr>`;
  }
  html += '</tbody></table>';
  if (!r.minimal_basis) html += `<div class="banner banner-info cr-coop-basis">${L('COOP は最小基底（GTH-SZV）でだけ表示します．分極関数のある基底では重なりの分け方が基底に強く依存するためです．',
    'COOP is shown only for the minimal basis (GTH-SZV), because in a basis set with polarization functions the division of the overlap depends strongly on the basis set.')} <button type="button" class="btn btn-small">${L('基底を GTH-SZV にする', 'Change the basis set to GTH-SZV')}</button></div>`;
  el.innerHTML = html;
  const sw = el.querySelector('.cr-coop-basis button');
  if (sw) {
    sw.addEventListener('click', () => {
      updateSettings({ crystal_basis: 'gth-szv' });
      toast(L('基底（結晶）を GTH-SZV にしました．① 結晶の SCF 計算から ③ 状態密度までをやり直すと COOP が表示されます．',
        'The basis set (crystal) was changed to GTH-SZV. Run everything again from ① Crystal SCF to ③ Density of states to show COOP.'));
    });
  }
  el.append(dosEl.coopBox);
  if (!coopChart) coopChart = new Chart(dosEl.coopBox, { xLabel: 'E − E_ref (eV)', yLabel: L('COOP，−COHP', 'COOP, −COHP') });
  const cohp = col(`COHP_${dosView.bond}`) || [];
  const s = [{ id: 'mcohp', type: 'line', x: d.grid, y: cohp.map((v) => -v), color: '#C2410C', width: 1.5, label: '−COHP' }];
  if (r.minimal_basis) s.unshift({ id: 'coop', type: 'line', x: d.grid, y: col(`COOP_${dosView.bond}`), color: '#1F5FA8', width: 1.5, label: 'COOP' });
  s.push({ id: 'zero', type: 'line', x: [d.grid[0], d.grid[d.grid.length - 1]], y: [0, 0], color: '#7E8A95', width: 1, dash: '4 3' });
  coopChart.setSeries(s);
  coopChart.setVerticalLines([{ x: 0, label: '' }]);
  for (const tr of el.querySelectorAll('tr[data-bond]')) {
    tr.addEventListener('click', () => { dosView.bond = tr.getAttribute('data-bond'); renderDos(state); });
  }
}

function renderSums(r, d) {
  const sr = r.sum_rules || {};
  const ck = r.sum_rule_checks || {};
  const mark = (c) => (!c ? '' : c.ok ? ' ✓' : L(` ✗（期待 ${fmt(c.expected, 4)}，差 ${fmt(c.diff, 4)}，許容 ±${fmt(c.tol, 4)}）`,
    ` ✗ (expected ${fmt(c.expected, 4)}, difference ${fmt(c.diff, 4)}, tolerance ±${fmt(c.tol, 4)})`));
  const rows = [
    [L('電子の数（占有数の和）', 'Number of electrons (sum of the occupation numbers)'), `${fmt(sr.electrons, 6)}${mark(ck.electrons)}`],
    [L(`幅 σ = ${fmt(d.sigma_ev, 2)} eV をつけた DOS の積分（${r.metal ? '0 eV = E_F' : r.no_empty_band ? 'すべてのバンドの上' : 'この k 点でのギャップの中央'} まで）`,
      `Integral of the DOS broadened with σ = ${fmt(d.sigma_ev, 2)} eV (up to ${r.metal ? '0 eV = E_F' : r.no_empty_band ? 'an energy above all bands' : 'the middle of the gap at these k points'})`),
      L(`${fmt(d.info.electrons_broadened, 4)}（差 ${fmt(d.info.electrons_broadened - sr.electrons, 4)}，許容 ±${fmt(d.info.count_tolerance, 2)}）`,
      `${fmt(d.info.electrons_broadened, 4)} (difference ${fmt(d.info.electrons_broadened - sr.electrons, 4)}, tolerance ±${fmt(d.info.count_tolerance, 2)})`)],
    [L('Löwdin 部分状態密度の和', 'Sum of the Löwdin projected densities of states'), `${fmt(sr.lowdin_total, 4)}${mark(ck.lowdin)}`],
    [L('すべての組（自分自身も含む）の ICOOP の和（電子の数になるはず）', 'Sum of ICOOP over all pairs, including each atom with itself (should be the number of electrons)'), `${fmt(sr.sum_icoop_all_pairs, 4)}${mark(ck.icoop)}`],
    [L('すべての組の ICOHP の和（H そのもの；バンドのエネルギーの和になるはず）', 'Sum of ICOHP over all pairs (with H itself; should be the sum of the band energies)'), `${fmt(sr.sum_icohp_all_pairs_raw_ev, 4)} eV${mark(ck.icohp)}`],
    [L('占有バンドのエネルギーの和', 'Sum of the energies of the occupied bands'), `${fmt(sr.band_energy_ev, 4)} eV`],
  ];
  const tolNote = r.metal ? L('金属では，占有数はフェルミ分布（スメアリング）で，図の幅はガウス関数でつけているので，0 eV までの積分は電子の数と少しだけ（許容の範囲で）違います．',
    ' For metals, the occupation numbers follow the Fermi-Dirac distribution (smearing) but the curves are broadened with Gaussian functions, so the integral up to 0 eV differs slightly (within the tolerance) from the number of electrons.') : '';
  const bad = ck.ok === false ? `<div class="banner banner-warn">${L('和則が成り立っていません（✗ の行）．この計算の COOP / COHP や部分状態密度は信用できません．', 'The sum rules are not satisfied (lines with ✗). COOP / COHP and the projected density of states of this calculation are not reliable. ')}${r.removed_directions ? L(`基底がほとんど一次従属で，PySCF が ${r.removed_directions} 個の組み合わせを除いています．`, `The basis functions are almost linearly dependent, and PySCF removed ${r.removed_directions} ${r.removed_directions === 1 ? 'combination' : 'combinations'}. `) : ''}${L('基底を GTH-SZV にするか，k 点を増やして計算し直してください．', 'Change the basis set to GTH-SZV or increase the number of k points, and calculate again.')}</div>` : '';
  dosEl.sums.innerHTML = `<h3>${L('和則（確かめ）', 'Sum rules (check)')}</h3>${bad}<div class="note">${L('状態密度をすべて足すと電子の数になり，ICOHP をすべての原子の組で足すとバンドのエネルギーの和になります．', 'The density of states, summed over the occupied states, gives the number of electrons, and ICOHP summed over all pairs of atoms gives the sum of the band energies.')}${tolNote}</div><div class="kv">${rows.map(([k, v]) => `<div class="k">${esc(k)}</div><div class="v num">${esc(v)}</div>`).join('')}</div>`;
}

// ---------------- page hooks: the 「結晶」 sample group, viewer switches ----------------

let hooksDone = false;
let viewerSwitches = null;

function initPageHooks() {
  if (hooksDone || typeof document === 'undefined') return;
  hooksDone = true;
  addSampleGroup();
  addViewerSwitches();
  on(['structure'], (st) => {
    if (viewerSwitches) viewerSwitches.wrap.hidden = !isCrystal(st);
  });
  on(['crystalView'], () => { updateCrystalSwitches(); if (viewerSwitches) viewerSwitches.sw.update(); });
}

/** The group 「結晶」 of the sample picker (sample-picker.js addExampleGroup). */
async function addSampleGroup() {
  try {
    const r = await getRoute('/api/crystal/samples');
    addExampleGroup(r.group || { id: 'crystal', label: L('結晶', 'Crystals') }, r.samples || []);
  } catch (e) {
    console.error(e);
  }
}

function addViewerSwitches() {
  const bar = document.getElementById('viewer-toolbar');
  if (!bar) return;
  const sw = crystalSwitches('crystal-seg');
  const wrap = h('span', { class: 'crystal-bar' }, ...sw.nodes);
  wrap.hidden = !isCrystal();
  const spacer = bar.querySelector('.spacer');
  if (spacer) bar.insertBefore(wrap, spacer);
  else bar.append(wrap);
  viewerSwitches = { wrap, sw };
}

// ---------------- tabs ----------------

registerTab({ id: 'cbands', label: S.crTabBands, order: 12, init: initBands, structureKinds: CRYSTAL });
registerTab({ id: 'cdos', label: S.crTabDos, order: 22, init: initDos, structureKinds: CRYSTAL });

// a crystal shows its cell in the viewer from the start (primitive, no images, one cell)
on(['structure'], (st) => {
  if (!isCrystal(st)) return;
  selected = null;
  dosCache = null;
});

export { updateSettings, jobRunning, touch, toast, HA_EV };

// E4: 「分子から結晶へ」 (rings of N cells on the band of a chain)
import './crystal-bridge.js';
