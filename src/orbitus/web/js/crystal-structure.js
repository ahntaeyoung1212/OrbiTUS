// Crystal display state and the 「構造」 tab of a crystal (stage SF).
import { h, esc, fmt, safeHtml } from './format.js';
import { state, touch } from './store.js';
import { ctx, exportFile } from './actions.js';

/** What the viewer shows: the cell, the periodic images, 1 or 2 cells per periodic direction. */
export const crystalView = { cell: 'primitive', images: false, repeat: 1 };

export function setCrystalView(patch) {
  Object.assign(crystalView, patch || {});
  if (ctx.viewer && ctx.viewer.setCrystalOptions) ctx.viewer.setCrystalOptions(Object.assign({ keepView: true }, crystalView));
  touch('crystalView');
}

const DIM_TEXT = {
  3: '3 次元の結晶',
  2: '2 次元の層（c 方向は真空）',
  1: '1 次元の鎖（2 方向は真空）',
};

function kv(rows) {
  return `<div class="kv">${rows.map(([k, v]) => `<div class="k">${esc(k)}</div><div class="v">${v}</div>`).join('')}</div>`;
}

/** Switches 「基本単位胞 / 慣用単位胞」「周期像を表示」「2×2×2」 (also in the viewer toolbar). */
export function crystalSwitches(cls) {
  const seg = h('div', { class: `seg ${cls || ''}` });
  const cellBtns = [['primitive', '基本単位胞'], ['conventional', '慣用単位胞']].map(([id, label]) => {
    const b = h('button', { type: 'button', text: label, 'data-cell': id });
    b.title = id === 'primitive' ? '計算に使う単位胞（原子の数が最小）' : '対称性がわかりやすい単位胞（立方晶なら立方体）';
    b.addEventListener('click', () => setCrystalView({ cell: id }));
    seg.append(b);
    return b;
  });
  const img = h('button', { class: 'btn', type: 'button', text: '周期像を表示', 'data-crystal': 'images' });
  img.title = '単位胞の面・辺・頂点にある原子を，となりの単位胞の分も描きます．';
  img.addEventListener('click', () => setCrystalView({ images: !crystalView.images }));
  const rep = h('button', { class: 'btn', type: 'button', text: '2×2×2', 'data-crystal': 'repeat' });
  rep.title = '単位胞を周期のある方向に 2 個ずつ並べます．';
  rep.addEventListener('click', () => setCrystalView({ repeat: crystalView.repeat === 2 ? 1 : 2 }));
  const update = () => {
    cellBtns.forEach((b) => b.classList.toggle('on', b.getAttribute('data-cell') === crystalView.cell));
    img.classList.toggle('on', crystalView.images);
    rep.classList.toggle('on', crystalView.repeat === 2);
  };
  update();
  return { nodes: [seg, img, rep], update };
}

let switches = null;

/** Fill the cards of the 「構造」 tab for a crystal (el: the cards of panel-structure.js). */
export function renderCrystalStructure(st, el) {
  const s = st.structure;
  el.opt.hidden = true;
  if (el.coordsBody && el.coordsBody.parentNode) el.coordsBody.parentNode.hidden = true;
  const sg = s.spacegroup || {};
  let html = '<h3>結晶の対称性</h3>';
  html += kv([
    ['空間群', `<span class="pg-big">${safeHtml(sg.symbol_html || sg.symbol || '–')}</span> <span class="sub">(No. ${esc(sg.number)})</span>`],
    ['結晶系', esc(sg.crystal_system_ja || sg.crystal_system || '–')],
    ['点群', esc(sg.point_group || '–')],
    ['次元', esc(DIM_TEXT[s.dimensionality] || String(s.dimensionality))],
    ['単位胞の原子', `<span class="num">${s.natoms}</span>${s.n_input_atoms && s.n_input_atoms !== s.natoms ? ` <span class="sub">(読み込んだ単位胞では ${s.n_input_atoms} 個)</span>` : ''}`],
  ]);
  html += '<div class="note" style="margin-top:6px">計算には基本単位胞（原子の数が最小の単位胞）を使います．空間群は spglib（許容誤差 0.001 Å）で求めました．</div>';
  if (s.warnings && s.warnings.length) html += s.warnings.map((w) => `<div class="banner banner-warn" style="margin-top:6px">${esc(w)}</div>`).join('');
  el.sym.innerHTML = html;

  const c = s.cell || {};
  let b = '<h3><span>単位胞</span><span class="crystal-switch-slot"></span></h3>';
  b += kv([
    ['a, b, c', `<span class="num">${fmt(c.a, 4)}, ${fmt(c.b, 4)}, ${fmt(c.c, 4)} Å</span>`],
    ['α, β, γ', `<span class="num">${fmt(c.alpha, 2)}°, ${fmt(c.beta, 2)}°, ${fmt(c.gamma, 2)}°</span>`],
    ['体積', `<span class="num">${fmt(c.volume, 3)} Å³</span>`],
  ]);
  b += '<h3 style="margin-top:10px">となりの原子</h3><table class="data"><thead><tr><th class="l">原子</th><th class="l">相手</th><th>距離 (Å)</th><th>数</th></tr></thead><tbody>';
  for (const nb of s.neighbors || []) {
    (nb.shells || []).forEach((sh, k) => {
      b += `<tr><td class="l">${k === 0 ? `<b>${esc(nb.el)}${nb.atom + 1}</b>` : ''}</td><td class="l">${esc(sh.el)}</td><td>${esc(fmt(sh.d, 4))}</td><td>${sh.n}</td></tr>`;
    });
  }
  b += '</tbody></table>';
  b += '<h3 style="margin-top:10px"><span>基本単位胞の原子（分率座標）</span><span class="crystal-save"></span></h3>';
  b += '<table class="data"><thead><tr><th class="l">#</th><th class="l"></th><th>x/a</th><th>y/b</th><th>z/c</th></tr></thead><tbody>';
  (s.frac || []).forEach((f, i) => {
    b += `<tr><td class="l">${i + 1}</td><td class="l"><b>${esc(s.symbols[i])}</b></td><td>${esc(fmt(f[0], 5))}</td><td>${esc(fmt(f[1], 5))}</td><td>${esc(fmt(f[2], 5))}</td></tr>`;
  });
  b += '</tbody></table>';
  el.bonds.innerHTML = b;
  switches = crystalSwitches('crystal-seg');
  el.bonds.querySelector('.crystal-switch-slot').append(h('span', { class: 'crystal-switches' }, ...switches.nodes));
  const cif = h('button', { class: 'btn btn-small', type: 'button', text: 'CIF で保存' });
  cif.addEventListener('click', () => exportFile({ what: 'crystal_cif' }));
  const pos = h('button', { class: 'btn btn-small', type: 'button', text: 'POSCAR で保存' });
  pos.addEventListener('click', () => exportFile({ what: 'crystal_poscar' }));
  el.bonds.querySelector('.crystal-save').append(h('span', { style: 'display:flex;gap:6px' }, cif, pos));
}

export function updateCrystalSwitches() {
  if (switches) switches.update();
}

export function isCrystal(st) {
  const s = (st || state).structure;
  return !!(s && s.kind === 'crystal');
}
