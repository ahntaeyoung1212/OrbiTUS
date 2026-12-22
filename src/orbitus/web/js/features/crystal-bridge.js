// Stage SF, E4: 「分子から結晶へ」 -- rings of N cells (molecules) on top of the band of a chain.
// Job kind crystal_bridge, result cbridge (engine/crystal_bridge.py).  Imported by crystal.js.
import { S, L } from '../strings.js';
import { state, on, staleReason } from '../store.js';
import { h, esc, fmt } from '../format.js';
import { runJob } from '../actions.js';
import { Chart } from '../chart.js';
import { saveSvgFigure } from '../figure.js';
import { registerStrings, registerResult, registerTab, registerAction, registerJob } from '../registry.js';

const CRYSTAL = ['crystal'];
const SIZES = [6, 10, 14, 18, 22];
const COLORS = { 6: '#D1342F', 10: '#04813F', 14: '#7C3AED', 18: '#B45309', 22: '#0E7490' };
let sizes = [6, 10, 14];

registerStrings({
  ja: {
    crTabBridge: '分子から結晶へ',
    crActBridge: '分子から結晶へ',
    crActBridgeDesc: '単位胞を N 個つないだ環を分子として計算し，その軌道を鎖のバンドの上に並べます．',
  },
  en: {
    crTabBridge: 'Molecules to crystals',
    crActBridge: 'From molecules to crystals',
    crActBridgeDesc: 'Calculates rings of N unit cells as molecules and places their orbitals on the band of the chain.',
  },
});
registerResult('cbridge', null);

const isChain = (st) => !!(st.structure && st.structure.kind === 'crystal' && st.structure.chain);

function bridgeBlock(st) {
  const r = st.results.cscf;
  if (!r) return S.crNeedScf;
  if (staleReason(r)) return S.crStaleScf;
  if ((r.settings || {}).crystal_basis && r.settings.crystal_basis !== 'gth-szv') {
    return L('s 型の基底関数だけの計算で使えます．基底（結晶）を gth-szv にして，① からやり直してください．',
      'Available only for calculations with s-type basis functions alone. Set the basis set (crystal) to gth-szv and start again from ①.');
  }
  return '';
}

registerAction({
  id: 'crystal_bridge', kind: 'crystal_bridge', section: 'advanced', order: 630, title: S.crActBridge,
  desc: S.crActBridgeDesc, estimate: true, structureKinds: CRYSTAL, visible: isChain, blockReason: bridgeBlock,
  onClick: () => runJob('crystal_bridge', { sizes: sizes.slice() }),
  done: (st) => !!(st.results.cbridge && !staleReason(st.results.cbridge)),
});
registerJob({
  kind: 'crystal_bridge', label: S.crActBridge, resultKey: 'cbridge', tab: 'cbridge',
  apply: (res, st) => { st.results.cbridge = res; },
});
let el = null;
let chart = null;

function initBridge(page) {
  const intro = h('div', { class: 'card cr-bridge-intro' });
  intro.innerHTML = `<h3>${S.crActBridge}</h3>` + L('<p>水素原子の鎖を N 個の単位胞で切って両端をつなぐと，環状の分子になります．' +
    '環を 1 単位胞ぶん回しても同じ分子なので，環の分子軌道は回転で e<sup>−i2πj/N</sup> 倍になる「波」です．' +
    'この j から波数 k = 2πj/(Na) が決まり，環の軌道のエネルギーは鎖のバンド E(k) の上の点になります．' +
    'N を大きくすると点がバンドを埋めていき，N → ∞ が結晶です．' +
    '二量化した鎖（0.9 / 1.1 Å）では，ゾーンの端 k = ±π/a にバンドギャップが開きます（Peierls 転移）．</p>' +
    '<p class="note">j は軌道の並び順から決めたのではなく，各軌道（縮退した組）に回転を作用させた行列の固有値から計算しています．' +
    '分子と結晶の軌道エネルギーは基準が違うので，環の準位全体を同じ量だけずらして，一番低い準位をバンドの底にそろえています（ずらした量は下の表）．' +
    '環は鎖と同じ基底・擬ポテンシャル・汎関数で計算します．</p>',
  '<p>Cut N unit cells from the chain of hydrogen atoms and join the two ends: the result is a ring-shaped molecule. ' +
    'Turning the ring by one unit cell gives the same molecule, so each molecular orbital of the ring is a "wave" that is multiplied by e<sup>−i2πj/N</sup> by this rotation. ' +
    'This j gives the wavenumber k = 2πj/(Na), and the orbital energies of the ring become points on the band E(k) of the chain. ' +
    'As N increases, the points fill the band, and N → ∞ is the crystal. ' +
    'In the dimerized chain (0.9 / 1.1 Å), a band gap opens at the zone boundary k = ±π/a (Peierls transition).</p>' +
    '<p class="note">j is not taken from the order of the orbitals: it is calculated from the eigenvalues of the matrix of the rotation acting on each orbital (or degenerate set). ' +
    'The orbital energies of a molecule and of a crystal have different references, so all levels of a ring are shifted by the same amount to put the lowest level at the bottom of the band (the shifts are in the table below). ' +
    'The rings are calculated with the same basis set, pseudopotential and functional as the chain.</p>');
  const pick = h('div', { class: 'cr-bridge-sizes' }, h('span', { class: 'lbl', text: L('環の大きさ N: ', 'Ring size N: ') }));
  for (const n of SIZES) {
    const cb = h('input', { type: 'checkbox', value: String(n) });
    cb.checked = sizes.includes(n);
    cb.addEventListener('change', () => {
      const next = SIZES.filter((m) => (m === n ? cb.checked : sizes.includes(m)));
      if (!next.length || next.length > 4) { cb.checked = !cb.checked; return; }
      sizes = next;
    });
    pick.append(h('label', { class: 'cr-bridge-n' }, cb, h('span', { text: ` ${n}` })));
  }
  pick.append(h('span', { class: 'note', text: L('（4 個まで．選んだら左の「分子から結晶へ」を押します）',
    ' (up to 4; then click "From molecules to crystals" on the left)') }));
  intro.append(pick);
  const empty = h('div', { class: 'empty-state', text: L('「① 結晶の SCF 計算」（基底 gth-szv）のあと，左の「分子から結晶へ」を実行すると，ここに図が表示されます．',
    'Run "① Crystal SCF" (basis set gth-szv) and then "From molecules to crystals" on the left to show the diagram here.') });
  const card = h('div', { class: 'card cr-bridge' });
  const head = h('h3', null, h('span', { text: L('鎖のバンドと環の軌道', 'Band of the chain and orbitals of the rings') }), h('span', { class: 'cr-tools' }));
  const box = h('div', { class: 'cr-chart' });
  const shift = h('div', { class: 'note cr-bridge-shift' });
  const table = h('div', { class: 'cr-bridge-table' });
  card.append(head, shift, box, table);
  page.append(intro, empty, card);
  el = { empty, card, box, shift, table };
  chart = new Chart(box, { xLabel: 'k (π/a)', yLabel: 'E − E_ref (eV)' });
  const png = h('button', { class: 'btn btn-small', type: 'button', text: S.saveFigure });
  png.addEventListener('click', () => saveSvgFigure(chart.toSvg(), 'molecule_to_crystal'));
  head.querySelector('.cr-tools').append(png);
  on(['structure', 'results'], render);
  render(state);
}

function render(st) {
  if (!el) return;
  const r = st.results.cbridge;
  el.empty.hidden = !!r;
  el.card.hidden = !r;
  if (!r) return;
  const series = [];
  for (let n = 0; n < r.n_bands; n++) {
    series.push({ id: `band${n}`, type: 'line', x: r.band.k, y: r.band.energies_ev.map((e) => e[n]), color: '#15202B', width: 1.5,
      label: n === 0 ? L('鎖のバンド', 'band of the chain') : undefined });
  }
  for (const g of r.rings) {
    const xs = [];
    const ys = [];
    for (const lv of g.levels) {
      xs.push(lv.k);
      ys.push(lv.shifted_ev);
      if (Math.abs(Math.abs(lv.k) - 1) < 1e-9) { xs.push(-lv.k); ys.push(lv.shifted_ev); } // k = π/a and −π/a are the same point
    }
    series.push({ id: `ring${g.N}`, type: 'markers', x: xs, y: ys, color: COLORS[g.N] || '#D1342F', label: L(`環 N = ${g.N}（${g.formula || g.natoms + ' 原子'}）`, `ring N = ${g.N} (${g.formula || g.natoms + ' atoms'})`) });
  }
  const all = r.band.energies_ev.flat();
  const lo = Math.min(...all, ...r.rings.flatMap((g) => g.levels.map((l) => l.shifted_ev)));
  const hi = Math.max(...all, ...r.rings.flatMap((g) => g.levels.map((l) => l.shifted_ev)));
  series.push({ id: 'zero', type: 'line', x: [-1, 1], y: [0, 0], color: '#7E8A95', width: 1, dash: '4 3' });
  chart.setSeries(series);
  chart.setRange({ x: [-1, 1], y: [Math.floor(lo - 1), Math.ceil(hi + 1)] });
  chart.setVerticalLines([{ x: -1, label: '−π/a' }, { x: 0, label: 'Γ' }, { x: 1, label: 'π/a', anchor: 'end' }]);
  const ref = r.metal ? L('フェルミ準位', 'Fermi level') : L('価電子帯の上端', 'valence-band maximum');
  let s = L(`エネルギーの基準（0 eV）は鎖の${ref}です．`, `The energy reference (0 eV) is the ${ref} of the chain. `) + esc(r.shift_rule);
  if (r.dimerised && typeof r.gap_zone_edge_ev === 'number') s += L(` ゾーンの端のバンドギャップ: <b class="num">${fmt(r.gap_zone_edge_ev, 3)} eV</b>．`, ` Band gap at the zone boundary: <b class="num">${fmt(r.gap_zone_edge_ev, 3)} eV</b>.`);
  el.shift.innerHTML = s;
  const heads = ['N', L('環', 'Ring'), L('半径 (Å)', 'Radius (Å)'), L('ずらした量 (eV)', 'Shift (eV)'), L('バンドとの差* (eV)', 'Deviation* (eV)'), 'HOMO–LUMO (eV)', L('時間 (s)', 'Time (s)')];
  let t = `<div class="cr-table-wrap"><table class="data cr-bridge-tab"><thead><tr>${heads.map((x) => `<th>${x}</th>`).join('')}</tr></thead><tbody>`;
  for (const g of r.rings) {
    const d = (x) => (typeof x === 'number' ? fmt(x, 2) : '–');
    t += `<tr><td>${g.N}</td><td>${esc(g.formula || '')}</td><td class="num">${fmt(g.radius_ang, 2)}</td>` +
      `<td class="num">${g.shift_ev >= 0 ? '+' : '−'}${fmt(Math.abs(g.shift_ev), 2)}</td>` +
      `<td class="num">${d(g.max_dev_occ_ev)} / ${d(g.max_dev_ev)}</td><td class="num">${d(g.homo_lumo_gap_ev)}</td>` +
      `<td class="num">${fmt(g.seconds, 1)}</td></tr>`;
  }
  t += '</tbody></table></div>';
  t += L(`<div class="note">* 「バンドとの差」（占有された準位 / すべての準位）は，ずらしたあとの環の準位と，同じ k の鎖のバンドの差の最大値です．基底 ${esc(r.basis)}，擬ポテンシャル ${esc(r.pseudo)}，汎関数 ${esc(String(r.xc).toUpperCase())}．</div>`,
    `<div class="note">* Largest difference (occupied levels / all levels) between the shifted levels of the ring and the band of the chain at the same k. Basis set ${esc(r.basis)}, pseudopotential ${esc(r.pseudo)}, functional ${esc(String(r.xc).toUpperCase())}.</div>`);
  el.table.innerHTML = t;
}

registerTab({ id: 'cbridge', label: S.crTabBridge, order: 13, init: initBridge, structureKinds: CRYSTAL, visible: isChain });
