// Dialog of the action 「配位子場と相互作用図」 (stage SL): choose the two fragments, their charges
// and spins. Presets: 「金属 + 配位子」 (one d-block atom; ligand charges from simple rules, from
// GET /api/fragdiagram/guess) and 「2 つに分ける」 (atoms of A from a list or from the 3D picks).
import { S, L } from './strings.js';
import { h, esc } from './format.js';
import { state, staleReason } from './store.js';
import { modal, toast } from './ui.js';
import { runJob, ctx, fmtDuration } from './actions.js';
import {
  dBlockAtoms, electronCount, dCount, hillFormula, ionLabel, dText, checkFragments,
} from './ligandfield-math.js';
import { lfGet } from './ligandfield-api.js';

const remembered = new Map(); // structure revision -> last inputs

function signed(q) {
  if (!Number.isFinite(q)) return '?';
  return q > 0 ? `+${q}` : q < 0 ? `−${-q}` : '0';
}

function intOf(input) {
  const v = String(input.value).trim().replace('−', '-').replace('\uff0b', '+');
  if (!/^[+-]?\d+$/.test(v)) return NaN;
  return parseInt(v, 10);
}

export async function openFragDialog(opts) {
  const st = state.structure;
  if (!st) return;
  const symbols = st.atoms.map((a) => a.el);
  const n = symbols.length;
  const molCharge = (state.settings && state.settings.charge) | 0;
  const molSpin = (state.settings && state.settings.spin) | 0;
  let guess;
  try {
    guess = await lfGet(`/api/fragdiagram/guess?charge=${molCharge}&spin=${molSpin}`);
  } catch (e) {
    toast(e.message, { kind: 'error' });
    return;
  }
  const metals = dBlockAtoms(symbols);
  const last = remembered.get(st.revision);
  // ---------------- state of the dialog
  const ui = {
    preset: last ? last.preset : guess.preset,
    inA: new Set(last ? last.inA : (guess.fragments ? guess.fragments[0].atoms : [0])),
    ligandQ: {}, // formula -> charge (metal preset)
    qA: null, qB: null, sA: null, sB: null, edited: { qA: false, qB: false },
  };
  for (const l of guess.ligands || []) {
    if (!(l.formula in ui.ligandQ)) ui.ligandQ[l.formula] = last && last.ligandQ && last.ligandQ[l.formula] !== undefined ? last.ligandQ[l.formula] : l.charge;
  }
  // ---------------- elements
  const segMetal = h('button', { type: 'button', text: L('金属 + 配位子', 'Metal + ligands') });
  const segSplit = h('button', { type: 'button', text: L('2 つに分ける', 'Split into two') });
  const seg = h('div', { class: 'seg lf-seg' }, segMetal, segSplit);
  if (metals.length !== 1) {
    segMetal.disabled = true;
    segMetal.title = metals.length ? L('遷移金属が 2 個以上あるので使えません．', 'Not available: the molecule has two or more transition-metal atoms.')
      : L('遷移金属（d ブロック）の原子がありません．', 'The molecule has no transition-metal (d-block) atom.');
  }
  // metal preset: ligand charges
  const ligBox = h('div', { class: 'lf-ligands' });
  const ligTypes = [];
  for (const l of guess.ligands || []) {
    let t = ligTypes.find((x) => x.formula === l.formula);
    if (!t) { t = { formula: l.formula, name: l.name, count: 0 }; ligTypes.push(t); }
    t.count++;
  }
  const ligInputs = {};
  for (const t of ligTypes) {
    const inp = h('input', { type: 'text', inputmode: 'numeric', class: 'lf-num', value: ui.ligandQ[t.formula] === null || ui.ligandQ[t.formula] === undefined ? '' : String(ui.ligandQ[t.formula]) });
    inp.addEventListener('input', () => {
      const v = intOf(inp);
      ui.ligandQ[t.formula] = Number.isFinite(v) ? v : null;
      ui.edited.qA = false;
      ui.edited.qB = false;
      ui.qA = null; ui.qB = null;
      update();
    });
    ligInputs[t.formula] = inp;
    ligBox.append(h('div', { class: 'lf-lig-row' },
      h('span', { class: 'lf-lig-f', html: `${esc(t.formula).replace(/(\d+)/g, '<sub>$1</sub>')} × ${t.count}` }),
      h('span', { class: 'lf-lig-n', text: t.name || L('（電荷を入力）', '(enter the charge)') }),
      h('label', { class: 'lf-lig-q' }, h('span', { text: L('1 個の電荷', 'Charge of one ligand') }), inp)));
  }
  const metalPanel = h('div', { class: 'lf-panel' },
    h('div', { class: 'note', text: L('A = 金属イオン，B = 配位子すべて．配位子 1 個の電荷から金属の電荷（酸化数）を決めます．',
      'A = metal ion, B = all ligands. The charge of the metal (oxidation state) follows from the charge of one ligand of each kind.') }), ligBox);
  // split preset: atom checklist
  const atomGrid = h('div', { class: 'lf-atoms' });
  const boxes = symbols.map((el, i) => {
    const cb = h('input', { type: 'checkbox' });
    cb.checked = ui.inA.has(i);
    cb.addEventListener('change', () => {
      if (cb.checked) ui.inA.add(i); else ui.inA.delete(i);
      ui.qA = null; ui.qB = null; ui.sA = null; ui.sB = null;
      update();
    });
    atomGrid.append(h('label', { class: 'check lf-atom' }, cb, h('span', { text: `${el}${i + 1}` })));
    return cb;
  });
  const picks = ctx.viewer && Array.isArray(ctx.viewer.picks) ? ctx.viewer.picks.slice() : [];
  const pickBtn = h('button', { type: 'button', class: 'btn btn-small', text: L('3D で選んだ原子を A にする', 'Put the atoms selected in 3D into A') });
  pickBtn.disabled = !picks.length;
  const picked = picks.map((i) => `${symbols[i]}${i + 1}`);
  pickBtn.title = picks.length ? L(`3D でクリックした原子（${picked.join('，')}）を A にします．`, `Makes the atoms clicked in 3D (${picked.join(', ')}) fragment A.`)
    : L('ダイアログを開く前に，3D の分子で原子をクリックしておくと使えます（3 個まで）．', 'To use this, click atoms of the molecule in 3D before you open the dialog (up to 3).');
  pickBtn.addEventListener('click', () => {
    ui.inA = new Set(picks);
    boxes.forEach((cb, i) => { cb.checked = ui.inA.has(i); });
    ui.qA = null; ui.qB = null; ui.sA = null; ui.sB = null;
    update();
  });
  const splitPanel = h('div', { class: 'lf-panel' },
    h('div', { class: 'note', text: L('フラグメント A に入れる原子にチェックをつけます（残りが B）．', 'Check the atoms that belong to fragment A (the rest is B).') }), atomGrid,
    h('div', { class: 'lf-pickrow' }, pickBtn));
  // fragment rows
  const mkRow = (tag) => {
    const name = h('span', { class: 'lf-fname' });
    const q = h('input', { type: 'text', inputmode: 'numeric', class: 'lf-num' });
    const s = h('input', { type: 'text', inputmode: 'numeric', class: 'lf-num' });
    const info = h('span', { class: 'lf-finfo' });
    return { tag, name, q, s, info, el: h('div', { class: 'lf-frow' }, h('span', { class: `lf-tag lf-tag-${tag}`, text: tag }), name,
      h('label', null, h('span', { text: L('電荷', 'Charge') }), q), h('label', null, h('span', { text: L('スピン 2S', 'Spin 2S') }), s), info) };
  };
  const rowA = mkRow('A');
  const rowB = mkRow('B');
  rowA.q.addEventListener('input', () => { ui.qA = intOf(rowA.q); ui.edited.qA = true; update(true); });
  rowB.q.addEventListener('input', () => { ui.qB = intOf(rowB.q); ui.edited.qB = true; update(true); });
  rowA.s.addEventListener('input', () => { ui.sA = intOf(rowA.s); update(true); });
  rowB.s.addEventListener('input', () => { ui.sB = intOf(rowB.s); update(true); });
  const sumLine = h('div', { class: 'lf-sum' });
  const problemsBox = h('div', { class: 'banner banner-bad', hidden: true });
  const warnBox = h('div', { class: 'banner banner-warn', hidden: true });
  const est = h('div', { class: 'estimate' });
  const molLine = h('div', { class: 'note', text: L(`分子全体: 電荷 ${signed(molCharge)}，スピン 2S = ${molSpin}（左の「電荷」「スピン」の設定）．フラグメントの電荷の合計は分子の電荷と同じにします．`,
    `Whole molecule: charge ${signed(molCharge)}, spin 2S = ${molSpin} ("Charge" and "Spin 2S" on the left). The charges of the fragments must add up to the charge of the molecule.`) });
  const body = h('div', { class: 'lf-dialog' }, seg, metalPanel, splitPanel,
    h('div', { class: 'lf-frows' }, rowA.el, rowB.el), sumLine, molLine, problemsBox, warnBox, est,
    h('div', { class: 'note', text: L('1 原子のフラグメント（金属イオンなど）は，球対称に平均した電子配置で計算します（p や d の軌道がそろって縮退したまま）．'
      + 'このときスピン 2S は電子の数の偶奇の確認にだけ使い，電子は同じ殻の軌道に均等に分けます（例: Cr³⁺ の 3 個の d 電子は 5 個の 3d に 0.6 個ずつ）．'
      + '何個かの原子からなるフラグメントでも，縮退した準位が一部だけ埋まるとき（NH₃ を N + H₃ に分けたときの H₃ など）は同じように均等に分けます．',
    'A fragment of one atom (such as a metal ion) is calculated with a spherically averaged configuration, so that its p or d orbitals stay degenerate. '
      + 'Spin 2S is then used only to check that the number of electrons is even or odd; the electrons are divided equally among the orbitals of the shell (e.g. the 3 d electrons of Cr³⁺: 0.6 in each of the five 3d orbitals). '
      + 'In a fragment of several atoms, a partly filled degenerate level (e.g. in H₃ when NH₃ is divided into N + H₃) is filled equally in the same way.') }));

  function frags() {
    let A;
    if (ui.preset === 'metal' && metals.length === 1) A = [metals[0]];
    else A = Array.from(ui.inA).sort((a, b) => a - b);
    const B = [];
    for (let i = 0; i < n; i++) if (A.indexOf(i) < 0) B.push(i);
    return [A, B];
  }

  function defaults(A, B) {
    let qA = 0;
    let qB = molCharge;
    let unknown = false;
    if (ui.preset === 'metal' && metals.length === 1) {
      qB = 0;
      for (const l of guess.ligands || []) {
        const v = ui.ligandQ[l.formula];
        if (v === null || v === undefined || !Number.isFinite(v)) unknown = true;
        else qB += v;
      }
      qA = molCharge - qB;
      if (unknown) { qA = NaN; qB = NaN; }
    }
    if (unknown) return { qA, qB, sA: NaN, sB: NaN, unknown };
    const nA = electronCount(symbols, A, qA);
    const nB = electronCount(symbols, B, qB);
    let sA = Math.max(nA, 0) % 2;
    if (ui.preset === 'metal' && (nA - molSpin) % 2 === 0 && molSpin <= nA) sA = molSpin;
    return { qA, qB, sA, sB: Math.max(nB, 0) % 2, unknown };
  }

  function name(atoms, q) {
    if (!atoms.length) return L('（なし）', '(none)');
    if (atoms.length === 1) return ionLabel(symbols[atoms[0]], q);
    if (ui.preset === 'metal' && guess.fragments && guess.fragments[1] && atoms.length === guess.fragments[1].atoms.length) {
      return ionLabel(guess.fragments[1].name, q);
    }
    return ionLabel(hillFormula(symbols, atoms), q);
  }

  let current = null;
  function update(fromFields) {
    segMetal.classList.toggle('on', ui.preset === 'metal');
    segSplit.classList.toggle('on', ui.preset !== 'metal');
    metalPanel.hidden = ui.preset !== 'metal';
    splitPanel.hidden = ui.preset === 'metal';
    const [A, B] = frags();
    const d = defaults(A, B);
    const qA = ui.qA !== null && ui.edited.qA ? ui.qA : d.qA;
    const qB = ui.qB !== null && ui.edited.qB ? ui.qB : d.qB;
    const sA = ui.sA !== null && Number.isFinite(ui.sA) ? ui.sA : d.sA;
    const sB = ui.sB !== null && Number.isFinite(ui.sB) ? ui.sB : d.sB;
    if (!fromFields) {
      rowA.q.value = Number.isFinite(qA) ? String(qA) : '';
      rowB.q.value = Number.isFinite(qB) ? String(qB) : '';
      rowA.s.value = Number.isFinite(sA) ? String(sA) : '';
      rowB.s.value = Number.isFinite(sB) ? String(sB) : '';
    }
    for (const t of ligTypes) ligInputs[t.formula].classList.toggle('lf-missing', ui.ligandQ[t.formula] === null || ui.ligandQ[t.formula] === undefined);
    const fA = { atoms: A, charge: qA, spin: sA };
    const fB = { atoms: B, charge: qB, spin: sB };
    rowA.name.textContent = name(A, qA);
    rowB.name.textContent = name(B, qB);
    const info = (f) => {
      if (!f.atoms.length || !Number.isInteger(f.charge)) return '';
      const ne = electronCount(symbols, f.atoms, f.charge);
      let t = L(`電子 ${ne} 個`, `${ne} ${ne === 1 ? 'electron' : 'electrons'}`);
      if (f.atoms.length === 1) {
        const dn = dCount(symbols[f.atoms[0]], f.charge);
        if (dn !== null) t = `${ionLabel(symbols[f.atoms[0]], f.charge)}${L('：', ': ')}${dText(dn)}${L('，', ', ')}${t}`;
      }
      return t;
    };
    // a d-block ion whose d count falls outside 0..10 (e.g. Ti⁶⁺ when the molecule's charge is 0)
    const oxWarn = (f) => {
      if (f.atoms.length !== 1 || !Number.isInteger(f.charge)) return null;
      const el = symbols[f.atoms[0]];
      if (metals.indexOf(f.atoms[0]) < 0 || dCount(el, f.charge) !== null) return null;
      const ion = ionLabel(el, f.charge);
      return L(`${ion} はありえない酸化数です（d 電子の数が 0〜10 になりません）．分子全体の電荷（左の「電荷」）と配位子の電荷を確かめてください．`,
        `${ion} is an impossible oxidation state (the number of d electrons is not between 0 and 10). Check the charge of the molecule ("Charge" on the left) and the charges of the ligands.`);
    };
    rowA.info.textContent = info(fA);
    rowB.info.textContent = info(fB);
    const chk = checkFragments(symbols, [fA, fB], molCharge);
    const probs = d.unknown && ui.preset === 'metal' && !ui.edited.qA && !ui.edited.qB
      ? [L('電荷がわからない配位子があります．「1 個の電荷」を入力してください．', 'The charge of some ligands is not known. Enter the "Charge of one ligand".')] : chk.problems.slice();
    const warns = [oxWarn(fA), oxWarn(fB)].filter((x) => x);
    sumLine.innerHTML = `${L('電荷の合計', 'Sum of the charges')} <b>${esc(signed(Number.isInteger(qA) && Number.isInteger(qB) ? qA + qB : NaN))}</b>${L(`（分子 ${esc(signed(molCharge))}）`, ` (molecule ${esc(signed(molCharge))})`)}`;
    sumLine.className = `lf-sum ${Number.isInteger(qA) && Number.isInteger(qB) && qA + qB === molCharge ? 'ok' : 'bad'}`;
    problemsBox.hidden = !probs.length;
    problemsBox.textContent = probs.join(' ');
    warnBox.hidden = !warns.length;
    warnBox.textContent = warns.join(' ');
    current = { frags: [fA, fB], ok: !probs.length, problems: probs };
  }

  segMetal.addEventListener('click', () => { if (!segMetal.disabled) { ui.preset = 'metal'; ui.qA = ui.qB = ui.sA = ui.sB = null; ui.edited = { qA: false, qB: false }; update(); } });
  segSplit.addEventListener('click', () => { ui.preset = 'split'; ui.qA = ui.qB = ui.sA = ui.sB = null; ui.edited = { qA: false, qB: false }; update(); });
  if (ui.preset === 'metal' && metals.length !== 1) ui.preset = 'split';
  update();
  // estimate: with ① reusable (same structure and settings) only the two fragment SCFs run
  const e = state.estimate;
  const scf = state.results.scf;
  const reuse = !!(scf && scf.revision === st.revision && !staleReason(scf));
  const key = reuse ? 'fragdiagram_reuse' : 'fragdiagram';
  const sec = e && e.seconds && typeof e.seconds[key] === 'number' ? e.seconds[key] : null;
  const how = reuse ? L('分子の軌道は ① のものを使い，フラグメント 2 つの SCF だけ', 'only the SCF of the two fragments; the orbitals of the molecule are taken from ①')
    : L('分子の SCF + フラグメント 2 つの SCF', 'SCF of the molecule + SCF of the two fragments');
  est.textContent = sec !== null ? L(`見積もり: ${fmtDuration(sec)}（${how}）`, `Estimated time: ${fmtDuration(sec)} (${how})`) : '';
  est.hidden = sec === null;

  const buttons = [];
  if (state.results.fragdiagram && opts && opts.onShowLast) {
    buttons.push({ label: L('前回の結果を表示', 'Show the previous result'), onClick: (close) => { close(null); opts.onShowLast(); } });
  }
  buttons.push({ label: S.cancel, value: null });
  buttons.push({
    label: L('実行', 'Run'), kind: 'primary',
    onClick: (close) => {
      update(true);
      if (!current.ok) {
        toast(current.problems[0], { kind: 'error' });
        return;
      }
      remembered.set(st.revision, { preset: ui.preset, inA: Array.from(ui.inA), ligandQ: Object.assign({}, ui.ligandQ) });
      close(true);
      runJob('fragdiagram', { fragments: current.frags });
    },
  });
  modal({ title: L('配位子場と相互作用図: フラグメントに分ける', 'Ligand field and interaction diagram: choose the fragments'), body, buttons, size: 'medium', className: 'lf-modal' });
}
