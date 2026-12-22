// Coordinate picker (stage SC, shared): choose a bond length, bond angle or dihedral of the
// working structure, from the atoms picked in the 3D viewer or from lists.
//
//   const p = coordPicker(container, { types: ['bond', 'angle', 'dihedral'], onChange(def) {} });
//   p.get()      -> {type, atoms: [i, j(, k(, l))], value, unit, label} | null (0-based atoms)
//   p.set(def)   -> choose {type, atoms}
//   p.destroy()
//
// The atoms picked in the 3D viewer before the dialog opened (2, 3 or 4 clicks) are taken as the
// start value; afterwards new clicks in the viewer (when it is reachable) update the picker, and
// the atoms chosen in the lists are marked in the viewer. The current value is measured on the
// working geometry (state.structure). Pure helpers are exported for the node checks.
import { L } from './strings.js';
import { state } from './store.js';
import { ctx } from './actions.js';
import { h, esc, fmt } from './format.js';
import { registerCss } from './registry.js';

registerCss('css/reaction.css');

import {
  COORD_TYPES, COORD_N, COORD_NAMES, COORD_UNITS, measureCoord, validCoord, coordLabel, defaultCoord, coordFromPicks, moveProblem,
} from './reaction-coords.js';

export {
  COORD_TYPES, COORD_N, COORD_NAMES, COORD_UNITS, measureCoord, validCoord, coordLabel, defaultCoord, coordFromPicks,
};

// ---------------- widget ----------------

/**
 * coordPicker(container, {types, onChange, value}) -> {get, set, destroy, el}.
 * value: optional start {type, atoms}; else the viewer picks; else defaultCoord.
 * rigid: true -> also check that a rigid move can change the coordinate (bonded chain, not in a ring,
 *   not linear; the rules of engine/geomove.py); get() then carries `problem` (a text or '').
 */
export function coordPicker(container, opts) {
  const o = opts || {};
  const types = (o.types && o.types.length ? o.types : COORD_TYPES).filter((x) => COORD_TYPES.includes(x));
  const s = state.structure;
  const atoms = s ? s.atoms : [];
  const n = atoms.length;
  const elements = atoms.map((a) => a.el);
  const coords = atoms.map((a) => [a.x, a.y, a.z]);
  const avail = types.filter((t) => n >= COORD_N[t]);
  let cur = null;

  const seg = h('div', { class: 'seg seg-small cp-types', role: 'group' });
  const typeBtns = {};
  for (const t of types) {
    const b = h('button', { type: 'button', text: COORD_NAMES[t], 'data-type': t });
    b.disabled = !avail.includes(t);
    b.addEventListener('click', () => {
      if (cur && cur.type === t) return;
      // keep the atoms already chosen where possible
      const keep = cur ? cur.atoms.slice(0, COORD_N[t]) : [];
      const d = defaultCoord(s, t);
      let at = keep.length === COORD_N[t] && new Set(keep).size === keep.length ? keep : (d ? d.atoms : null);
      if (!at) at = Array.from({ length: COORD_N[t] }, (_, k) => Math.min(k, n - 1));
      choose({ type: t, atoms: at }, true);
    });
    typeBtns[t] = b;
    seg.append(b);
  }
  const selRow = h('div', { class: 'cp-atoms' });
  const valueEl = h('div', { class: 'cp-value' });
  const errEl = h('div', { class: 'cp-error', hidden: true });
  const hint = h('div', { class: 'sub cp-hint', text: L('3D 表示で原子を順にクリックしてからこの画面を開くと，その原子が選ばれます（2 個: 結合長，3 個: 結合角，4 個: 二面角）．', 'If you click atoms one after another in the 3D view before you open this window, those atoms are chosen (2: bond length, 3: bond angle, 4: dihedral angle).') });
  const root = h('div', { class: 'coordpicker' }, seg, selRow, valueEl, errEl, hint);
  container.append(root);

  function optionsHtml(selected) {
    return atoms.map((a, i) => `<option value="${i}"${i === selected ? ' selected' : ''}>${esc(a.el)}${i + 1}</option>`).join('');
  }

  function renderSelects() {
    selRow.innerHTML = '';
    if (!cur) return;
    cur.atoms.forEach((ai, k) => {
      const sel = h('select', { 'aria-label': L(`原子 ${k + 1}`, `Atom ${k + 1}`), 'data-k': String(k) });
      sel.innerHTML = optionsHtml(ai);
      sel.addEventListener('change', () => {
        const at = cur.atoms.slice();
        at[k] = parseInt(sel.value, 10);
        choose({ type: cur.type, atoms: at }, true);
      });
      if (k) selRow.append(h('span', { class: 'cp-dash', text: '–' }));
      selRow.append(sel);
    });
  }

  function renderValue() {
    for (const t of types) typeBtns[t].classList.toggle('on', !!cur && cur.type === t);
    if (!cur) {
      valueEl.textContent = '';
      errEl.hidden = false;
      errEl.textContent = avail.length ? L('座標を選んでください．', 'Choose a coordinate.') : L('この分子には選べる座標がありません．', 'This molecule has no coordinate to choose.');
      return;
    }
    const ok = validCoord(cur, n);
    errEl.hidden = ok;
    if (!ok) {
      errEl.textContent = L('同じ原子を 2 回選んでいます．別々の原子を選んでください．', 'The same atom is chosen twice. Choose different atoms.');
      valueEl.textContent = '';
      return;
    }
    const pr = o.rigid ? moveProblem(s, cur) : '';
    errEl.hidden = !pr;
    errEl.textContent = pr;
    const v = measureCoord(coords, cur);
    const d = cur.type === 'bond' ? 4 : 2;
    valueEl.innerHTML = `${esc(COORD_NAMES[cur.type])} <b>${esc(coordLabel(elements, cur))}</b>: ${L('現在の値', 'current value')} <b class="num">${esc(fmt(v, d))} ${esc(COORD_UNITS[cur.type])}</b>`;
  }

  function current() {
    if (!cur || !validCoord(cur, n)) return null;
    return {
      type: cur.type, atoms: cur.atoms.slice(), value: measureCoord(coords, cur), unit: COORD_UNITS[cur.type],
      label: coordLabel(elements, cur), problem: o.rigid ? moveProblem(s, cur) : '',
    };
  }

  function choose(def, mark) {
    cur = def && COORD_N[def.type] && avail.includes(def.type) ? { type: def.type, atoms: def.atoms.map((x) => x | 0) } : null;
    renderSelects();
    renderValue();
    if (mark && ctx.viewer && cur && validCoord(cur, n) && typeof ctx.viewer.showPicks === 'function') {
      ignorePicks = true;
      try { ctx.viewer.showPicks(cur.atoms); } finally { ignorePicks = false; }
    }
    if (o.onChange) {
      try { o.onChange(current()); } catch (e) { console.error(e); }
    }
  }

  // start value: explicit value, the viewer picks, the default of the first available type
  let ignorePicks = false;
  const picks = ctx.viewer && typeof ctx.viewer.getPicks === 'function' ? ctx.viewer.getPicks() : [];
  const start = (o.value && validCoord(o.value, n) && avail.includes(o.value.type) ? o.value : null) ||
    coordFromPicks(picks, avail) ||
    (avail.length ? (avail.map((t) => defaultCoord(s, t)).find((x) => x) || null) : null);
  choose(start, false);

  let unsub = null;
  if (ctx.viewer && typeof ctx.viewer.addPickListener === 'function') {
    unsub = ctx.viewer.addPickListener((p) => {
      if (ignorePicks) return;
      const d = coordFromPicks(p, avail);
      if (d) choose(d, false);
    });
  }

  return {
    el: root,
    get: current,
    set: (def) => choose(def, true),
    destroy() {
      if (unsub) unsub();
      unsub = null;
      if (root.parentNode) root.parentNode.removeChild(root);
    },
  };
}
