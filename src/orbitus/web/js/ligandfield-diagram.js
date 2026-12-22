// SVG views of the 「配位子場」 tab (stage SL):
//  - FragDiagram: fragment A | molecule | fragment B on one energy axis, with lines from every
//    molecular level to the fragment levels it is made of (zoom with the wheel, pan by dragging,
//    hover = composition, click = orbital in 3D).
//  - splittingSvg(): the textbook d-orbital splitting diagram of one spin channel.
import { L } from './strings.js';
import { esc, fmt, labelSvg } from './format.js';
import { niceTicks, safeRange } from './plot.js';
import { thinLabels, spreadLabels } from './leveldiagram.js';
import {
  levelLinks, composition, whereGoes, foName, valenceWindow, fullWindow, dText, fragShift,
} from './ligandfield-math.js';

export const FRAG_COLORS = ['#2F6FB5', '#D9822B'];
const LABEL_GAP = 16;

function arrowPath(cx, cy, h, up) {
  const y0 = up ? cy + h / 2 : cy - h / 2;
  const y1 = up ? cy - h / 2 : cy + h / 2;
  const hd = Math.min(5, h * 0.35);
  const dir = up ? 1 : -1;
  return `<path d="M${cx},${y0} L${cx},${y1} M${cx - 3.4},${y1 + dir * hd} L${cx},${y1} L${cx + 3.4},${y1 + dir * hd}" class="e-arrow"/>`;
}

/** Electrons of one bar: arrows for 2 / 1, a small number for a fractional occupation. */
function electronMarks(x, bw, y, occ, ah) {
  if (occ < 0.01) return '';
  const cx = x + bw / 2;
  const frac = Math.abs(occ - Math.round(occ)) > 1e-3;
  if (frac) return `<text x="${cx}" y="${y - 4}" text-anchor="middle" class="lf-frac">${esc(fmt(occ, 2))}</text>`;
  if (ah < 7) return '';
  if (occ >= 1.5) return arrowPath(cx - 5, y, ah, true) + arrowPath(cx + 5, y, ah, false);
  return arrowPath(cx, y, ah, true);
}

/** <tspan>s of a fragment-orbital label: '3d' + subscripted irrep label, or the irrep label alone. */
function foLabelSvg(fo, size) {
  if (fo.atomic && fo.label) return `<tspan>${esc(fo.atomic)} </tspan>${labelSvg(fo.label, size)}`;
  if (fo.atomic) return `<tspan>${esc(fo.atomic)}</tspan>`;
  if (fo.label) return labelSvg(fo.label, size);
  return `<tspan>#${fo.index}</tspan>`;
}

export class FragDiagram {
  constructor(container, callbacks) {
    this.box = container;
    this.cb = callbacks || {};
    this.res = null;
    this.stale = false;
    this.threshold = 0.05;
    this.view = null;
    this.full = null;
    this.hover = null; // {col, level, index}
    this.shifted = true; // charged fragments drawn shifted by display_shift_ev (「絶対エネルギー」 off)
    this.svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    this.svg.setAttribute('class', 'lvl-svg lf-svg');
    this.tip = document.createElement('div');
    this.tip.className = 'tooltip';
    this.tip.hidden = true;
    this.box.append(this.svg, this.tip);
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => this.render()) : null;
    if (ro) ro.observe(this.box);
    this.bind();
  }

  setData(res, stale) {
    const changed = res !== this.res;
    this.res = res;
    this.stale = !!stale;
    if (!res) {
      this.svg.innerHTML = '';
      return;
    }
    if (changed) {
      this.full = fullWindow(res, this.shifted);
      this.setValence(true);
    }
    this.render();
  }

  setThreshold(t) {
    this.threshold = t;
    this.render();
  }

  /** Draw the fragment columns shifted (default) or at their absolute energies. */
  setShifted(on) {
    this.shifted = !!on;
    if (!this.res) return;
    this.full = fullWindow(this.res, this.shifted);
    this.setValence();
  }

  shiftOf(k) {
    return this.res ? fragShift(this.res, k, this.shifted) : 0;
  }

  setValence(silent) {
    if (!this.res) return;
    const w = valenceWindow(this.res, this.shifted);
    this.view = w ? [Math.max(w[0], this.full[0]), Math.min(w[1], this.full[1])] : this.full.slice();
    if (!silent) this.render();
  }

  setAll() {
    if (!this.full) return;
    this.view = this.full.slice();
    this.render();
  }

  cols() {
    const r = this.res;
    return [
      { key: 'A', k: 0, levels: r.fragments[0].levels, orbs: r.fragments[0].orbitals, side: 'left' },
      { key: 'M', k: -1, levels: r.molecule.levels, orbs: r.molecule.orbitals, side: 'mid' },
      { key: 'B', k: 1, levels: r.fragments[1].levels, orbs: r.fragments[1].orbitals, side: 'right' },
    ];
  }

  geometry() {
    const W = Math.max(300, this.box.clientWidth);
    const H = Math.max(220, this.box.clientHeight);
    const axisW = 58;
    const top = 54;
    const bottom = 12;
    const cw = W - axisW - 6;
    const f = [0.14, 0.12, 0.10, 0.14, 0.15, 0.07, 0.12, 0.14]; // labA barsA link barsM labM link barsB labB
    const xs = [axisW + 4];
    for (const v of f) xs.push(xs[xs.length - 1] + v * cw);
    return {
      W, H, top, bottom, axisW, ph: H - top - bottom,
      A: { labX0: xs[0], labX1: xs[1], barX: xs[1], barW: xs[2] - xs[1] },
      M: { barX: xs[3], barW: xs[4] - xs[3], labX0: xs[4] + 4, labX1: xs[5] },
      B: { barX: xs[6], barW: xs[7] - xs[6], labX0: xs[7] + 6, labX1: xs[8] },
    };
  }

  y(e, g) {
    const [a, b] = this.view;
    return g.top + (1 - (e - a) / (b - a)) * g.ph;
  }

  /** x positions of the bars of a level in a column (degenerate bars side by side). */
  barsOf(lv, colG) {
    const deg = lv.orbitals.length;
    const gap = 4;
    const bw = Math.max(5, Math.min(deg === 1 ? 40 : 26, (colG.barW - (deg - 1) * gap) / deg));
    const total = deg * bw + (deg - 1) * gap;
    const x0 = colG.barX + (colG.barW - total) / 2;
    return { bw, x0, x1: x0 + total, xs: lv.orbitals.map((_, j) => x0 + j * (bw + gap)) };
  }

  render() {
    if (!this.res || !this.view) return;
    this.view = safeRange(this.view[0], this.view[1], 0.5, this.full);
    const g = this.geometry();
    this.g = g;
    const { W, H } = g;
    this.svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    this.svg.classList.toggle('lf-narrow', W < 560); // smaller labels in a narrow panel
    this.svg.setAttribute('width', W);
    this.svg.setAttribute('height', H);
    const [eMin, eMax] = this.view;
    const res = this.res;
    let s = `<defs><clipPath id="lf-clip"><rect x="0" y="${g.top - 6}" width="${W}" height="${g.ph + 12}"/></clipPath></defs>`;
    // axis
    const ticks = niceTicks(eMin, eMax, Math.max(3, Math.round(g.ph / 55)));
    const dec = Math.max(0, Math.min(3, -Math.floor(Math.log10(ticks.step) + 1e-9)));
    s += `<g class="lvl-axis"><line x1="${g.axisW}" x2="${g.axisW}" y1="${g.top}" y2="${g.top + g.ph}" class="axis-line"/>`;
    for (const v of ticks.ticks) {
      const y = this.y(v, g);
      s += `<line x1="${g.axisW}" x2="${W - 4}" y1="${y}" y2="${y}" class="grid${Math.abs(v) < 1e-9 ? ' grid-zero' : ''}"/>`;
      s += `<line x1="${g.axisW - 5}" x2="${g.axisW}" y1="${y}" y2="${y}" class="axis-line"/>`;
      s += `<text x="${g.axisW - 8}" y="${y + 4.5}" text-anchor="end" class="tick">${esc(fmt(v, dec))}</text>`;
    }
    s += `<text transform="translate(14 ${g.top + g.ph / 2}) rotate(-90)" text-anchor="middle" class="axis-title">${L('エネルギー (eV)', 'Energy (eV)')}</text></g>`;
    // column titles
    const fa = res.fragments[0];
    const fb = res.fragments[1];
    const title = (x, t, sub, anchor, color) => `<text x="${x}" y="17" text-anchor="${anchor}" class="lf-col-title"${color ? ` fill="${color}"` : ''}>${esc(t)}</text>` +
      (sub ? `<text x="${x}" y="32" text-anchor="${anchor}" class="lf-col-sub">${esc(sub)}</text>` : '');
    s += title(g.A.barX + g.A.barW / 2, `A: ${fa.label}`, fa.d_count !== undefined && fa.d_count !== null ? dText(fa.d_count) : (fa.rough ? L('収束せず（目安）', 'not converged (guide only)') : ''), 'middle', FRAG_COLORS[0]);
    s += title(g.M.barX + g.M.barW / 2, res.molecule.name || L('分子', 'Molecule'), '', 'middle', null);
    s += title(g.B.barX + g.B.barW / 2, `B: ${fb.label}`, fb.rough ? L('収束せず（目安）', 'not converged (guide only)') : '', 'middle', FRAG_COLORS[1]);
    // the display shift of a charged fragment, written at its column
    [[g.A, 0], [g.B, 1]].forEach(([cg, k]) => {
      const sh = this.shiftOf(k);
      if (Math.abs(sh) >= 0.05) {
        const de = `${sh > 0 ? '+' : '−'}${fmt(Math.abs(sh), 1)} eV`;
        const t = L(`${de} ずらして表示`, `shifted by ${de}`);
        s += `<text x="${cg.barX + cg.barW / 2}" y="46" text-anchor="middle" class="lf-shift">${esc(t)}</text>`;
      }
    });
    s += `<g clip-path="url(#lf-clip)" class="${this.stale ? 'lvl-stale' : ''}">`;
    const cols = this.cols();
    const geo = { A: g.A, M: g.M, B: g.B };
    const vis = (e) => e >= eMin - 0.02 * (eMax - eMin) && e <= eMax + 0.02 * (eMax - eMin);
    // links (under the bars)
    const links = levelLinks(res, this.threshold);
    const hl = this.hover;
    let linkSvg = '';
    for (const L of links) {
      const mlv = res.molecule.levels[L.mol];
      const flv = res.fragments[L.fragment].levels[L.frag];
      const ef = flv.energy_ev + this.shiftOf(L.fragment);
      if (!vis(mlv.energy_ev) && !vis(ef)) continue;
      const mb = this.barsOf(mlv, g.M);
      const fg = L.fragment === 0 ? g.A : g.B;
      const fb2 = this.barsOf(flv, fg);
      const ym = this.y(mlv.energy_ev, g);
      const yf = this.y(ef, g);
      const x1 = L.fragment === 0 ? fb2.x1 + 3 : fb2.x0 - 3;
      const x2 = L.fragment === 0 ? mb.x0 - 3 : mb.x1 + 3;
      const on = hl && ((hl.col === 'M' && hl.level === L.mol) || (hl.col === 'AB'[L.fragment] && hl.level === L.frag));
      const dim = hl && !on;
      const w = 0.6 + 4.2 * Math.min(1, L.weight);
      const op = dim ? 0.12 : Math.min(0.95, 0.3 + 0.6 * L.weight + (on ? 0.2 : 0));
      linkSvg += `<line x1="${x1}" y1="${yf}" x2="${x2}" y2="${ym}" stroke="${FRAG_COLORS[L.fragment]}" stroke-width="${w.toFixed(2)}" stroke-opacity="${op.toFixed(2)}" stroke-linecap="round" class="lf-link"/>`;
    }
    s += linkSvg;
    // columns
    for (const col of cols) s += this.renderColumn(col, geo[col.key], g, vis);
    s += `</g>`;
    this.svg.innerHTML = s;
  }

  renderColumn(col, cg, g, vis) {
    const res = this.res;
    const sel = this.cb.isSelected || (() => false);
    let s = '';
    const sh = col.k >= 0 ? this.shiftOf(col.k) : 0;
    const levels = col.levels.map((lv, k) => ({ lv, k, e: lv.energy_ev + sh })).filter((o) => vis(o.e));
    const ys = levels.map((o) => this.y(o.e, g));
    const items = [];
    levels.forEach((o, n) => {
      const lv = o.lv;
      const y = ys[n];
      const nb = Math.min(n > 0 ? Math.abs(ys[n - 1] - y) : 99, n < levels.length - 1 ? Math.abs(ys[n + 1] - y) : 99);
      const ah = Math.max(0, Math.min(16, nb * 0.85 - 2));
      const b = this.barsOf(lv, cg);
      const isHomo = col.key === 'M' && res.homo && lv.orbitals.indexOf(res.homo.index) >= 0;
      const isLumo = col.key === 'M' && res.lumo && lv.orbitals.indexOf(res.lumo.index) >= 0;
      let anySel = false;
      lv.orbitals.forEach((idx, j) => {
        const orb = col.orbs[idx - 1] || { occupation: 0 };
        const x = b.xs[j];
        const isSel = sel(col.key, idx);
        anySel = anySel || isSel;
        const isHover = this.hover && this.hover.col === col.key && this.hover.level === o.k;
        const occ = Number(orb.occupation) || 0;
        const cls = ['bar', occ > 1e-6 ? 'bar-occ' : 'bar-virt', isSel ? 'bar-sel' : '', isHover ? 'bar-hover' : ''].join(' ');
        if (isSel) s += `<rect x="${x - 3}" y="${y - 11}" width="${b.bw + 6}" height="22" rx="4" class="bar-sel-bg"/>`;
        s += `<line x1="${x}" x2="${x + b.bw}" y1="${y}" y2="${y}" class="${cls}"/>`;
        s += electronMarks(x, b.bw, y, occ, ah);
        s += `<rect x="${x - 2}" y="${y - 8}" width="${b.bw + 4}" height="16" class="hit" data-col="${col.key}" data-idx="${idx}" data-level="${o.k}"/>`;
      });
      const fo = col.orbs[lv.orbitals[0] - 1] || {};
      items.push({ y, prio: (anySel ? 4 : 0) + (isHomo || isLumo ? 3 : 0), lv, fo, x0: b.x0, x1: b.x1, sel: anySel, tag: isHomo ? 'HOMO' : isLumo ? 'LUMO' : '' });
    });
    const shown = thinLabels(items, Math.max(1, Math.floor(g.ph / LABEL_GAP)));
    spreadLabels(shown, LABEL_GAP, g.top + 6, g.top + g.ph - 4);
    for (const it of shown) {
      const cls = it.sel ? 'lf-lab lab-sel' : 'lf-lab';
      const moved = Math.abs(it.ly - it.y) > 1.5;
      if (col.key === 'A') {
        const xr = cg.labX1 - 4;
        if (moved) s += `<path d="M${it.x0 - 2},${it.y} L${xr + 2},${it.ly}" class="leader"/>`;
        s += `<text x="${xr}" y="${it.ly + 4.5}" text-anchor="end" class="${cls}" paint-order="stroke">${foLabelSvg(it.fo, 12)}</text>`;
      } else if (col.key === 'B') {
        if (moved) s += `<path d="M${it.x1 + 2},${it.y} L${cg.labX0 - 2},${it.ly}" class="leader"/>`;
        s += `<text x="${cg.labX0}" y="${it.ly + 4.5}" class="${cls}" paint-order="stroke">${foLabelSvg(it.fo, 12)}</text>`;
      } else {
        if (moved) s += `<path d="M${it.x1 + 2},${it.y} L${cg.labX0 - 2},${it.ly}" class="leader"/>`;
        const lab = it.lv.label ? labelSvg(it.lv.label, 12) : `<tspan>MO ${it.lv.orbitals[0]}</tspan>`;
        s += `<text x="${cg.labX0}" y="${it.ly + 4.5}" class="${cls} lf-halo" paint-order="stroke">${lab}</text>`;
        if (it.tag) s += `<text x="${it.x0 - 4}" y="${it.y - 5}" text-anchor="end" class="tag ${it.tag === 'HOMO' ? 'tag-homo' : 'tag-lumo'}">${it.tag}</text>`;
      }
    }
    // levels above / below the window (charged fragments: tens of eV away)
    const [eMin, eMax] = this.view;
    const above = col.levels.filter((lv) => lv.energy_ev + sh > eMax).length;
    const below = col.levels.filter((lv) => lv.energy_ev + sh < eMin).length;
    const cx = cg.barX + cg.barW / 2;
    if (above) s += `<text x="${cx}" y="${g.top + 10}" text-anchor="middle" class="lf-off lf-halo" paint-order="stroke">▲ ${above}</text>`;
    if (below) s += `<text x="${cx}" y="${g.top + g.ph - 4}" text-anchor="middle" class="lf-off lf-halo" paint-order="stroke">▼ ${below}</text>`;
    return s;
  }

  bind() {
    const svg = this.svg;
    svg.addEventListener('wheel', (e) => {
      if (!this.view || !this.g) return;
      e.preventDefault();
      const rect = svg.getBoundingClientRect();
      const py = e.clientY - rect.top;
      const [a, b] = this.view;
      const em = a + (1 - (py - this.g.top) / this.g.ph) * (b - a);
      const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
      let f = Math.exp(dy * 0.0018);
      const span = (b - a) * f;
      if (span < 0.3 || span > (this.full[1] - this.full[0]) * 1.3) f = 1;
      this.view = [em - (em - a) * f, em + (b - em) * f];
      this.hideTip();
      this.render();
    }, { passive: false });
    svg.addEventListener('pointerdown', (e) => {
      if (!this.view || e.button !== 0) return;
      this.drag = { y: e.clientY, view: this.view.slice(), moved: false };
      try { svg.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
    });
    svg.addEventListener('pointermove', (e) => {
      if (this.drag) {
        const dy = e.clientY - this.drag.y;
        if (Math.abs(dy) > 4) this.drag.moved = true;
        if (this.drag.moved) {
          const [a, b] = this.drag.view;
          const dE = (dy / this.g.ph) * (b - a);
          this.view = [a + dE, b + dE];
          svg.classList.add('dragging');
          this.hideTip();
          this.render();
        }
        return;
      }
      const t = e.target;
      if (t && t.classList && t.classList.contains('hit')) {
        const col = t.getAttribute('data-col');
        const idx = Number(t.getAttribute('data-idx'));
        const level = Number(t.getAttribute('data-level'));
        if (!this.hover || this.hover.col !== col || this.hover.level !== level || this.hover.index !== idx) {
          this.hover = { col, level, index: idx };
          this.render();
        }
        this.showTip(col, idx, e);
      } else if (this.hover) {
        this.hover = null;
        this.hideTip();
        this.render();
      }
    });
    const end = (e) => {
      if (!this.drag) return;
      const d = this.drag;
      this.drag = null;
      svg.classList.remove('dragging');
      if (!d.moved && e.type === 'pointerup') {
        const t = document.elementFromPoint(e.clientX, e.clientY);
        if (t && t.classList && t.classList.contains('hit') && this.cb.onPick) {
          this.cb.onPick(t.getAttribute('data-col'), Number(t.getAttribute('data-idx')));
        }
      }
    };
    svg.addEventListener('pointerup', end);
    svg.addEventListener('pointercancel', end);
    svg.addEventListener('pointerleave', () => {
      if (this.hover && !this.drag) {
        this.hover = null;
        this.hideTip();
        this.render();
      }
    });
  }

  tipHtml(col, idx) {
    const res = this.res;
    const pct = (w) => `${Math.round(w * 100)} %`;
    if (col === 'M') {
      const o = res.molecule.orbitals[idx - 1];
      const c = composition(res, idx, 0.02);
      let h = `<div class="tip-title">${o.label ? esc(o.label) : `MO ${idx}`} <span class="tip-sub">${L(`(分子，MO ${idx})`, `(molecule, MO ${idx})`)}</span></div>`;
      h += `<div class="num">${esc(fmt(o.energy_ev, 3))} eV${L('，占有', ', occupation')} ${esc(fmt(o.occupation, o.occupation % 1 ? 2 : 0))}</div>`;
      h += c.parts.map((p) => `<div><span style="color:${FRAG_COLORS[p.fragment]}">■</span> ${esc(res.fragments[p.fragment].label)} ${esc(p.name)} <b>${pct(p.weight)}</b></div>`).join('');
      h += `<div class="tip-sub">${L('合計', 'Total')}: ${res.fragments.map((f, k) => `${esc(f.label)} ${pct(c.totals[k] || 0)}`).join(L('，', ', '))}</div>`;
      const sum = c.parts.reduce((a, p) => a + p.weight, 0);
      if (sum > 1.005) {
        h += `<div class="tip-sub">${L('重みは Mulliken 型の割合なので，足すと 100 % を超えることがあります（ほかの組み合わせに負の重みがあります）．',
          'The weights are Mulliken-type shares, so their sum here can exceed 100 % (other contributions have negative weights).')}</div>`;
      }
      return h;
    }
    const k = 'AB'.indexOf(col);
    const f = res.fragments[k];
    const fo = f.orbitals[idx - 1];
    let h = `<div class="tip-title">${esc(f.label)} ${esc(foName(fo))} <span class="tip-sub">${L(`(フラグメント ${col}，${idx} 番目)`, `(fragment ${col}, no. ${idx})`)}</span></div>`;
    h += `<div class="num">${esc(fmt(fo.energy_ev, 3))} eV${L('，占有', ', occupation')} ${esc(fmt(fo.occupation, Math.abs(fo.occupation - Math.round(fo.occupation)) > 1e-3 ? 2 : 0))}</div>`;
    const sh = this.shiftOf(k);
    if (Math.abs(sh) >= 0.05) {
      const de = `${sh > 0 ? '+' : '−'}${esc(fmt(Math.abs(sh), 1))} eV`;
      h += `<div class="tip-sub">${L(`図では ${de} ずらして表示`, `shifted by ${de} in the diagram`)}</div>`;
    }
    const w = whereGoes(res, k, idx, 0.05);
    if (w.length) h += `<div class="tip-sub">${L('この軌道が入っている分子軌道:', 'Molecular orbitals that contain this orbital:')}</div>` + w.slice(0, 5).map((x) => `<div>${esc(x.label || `MO ${x.mo}`)} <b>${pct(x.weight)}</b></div>`).join('');
    else h += `<div class="tip-sub">${L('5 % 以上入っている分子軌道はありません．', 'No molecular orbital contains 5 % or more of it.')}</div>`;
    return h;
  }

  showTip(col, idx, e) {
    this.tip.innerHTML = this.tipHtml(col, idx);
    this.tip.hidden = false;
    const rect = this.box.getBoundingClientRect();
    let x = e.clientX - rect.left + 14;
    let y = e.clientY - rect.top + 12;
    const tw = this.tip.offsetWidth;
    const th = this.tip.offsetHeight;
    if (x + tw > rect.width - 4) x = e.clientX - rect.left - tw - 14;
    if (y + th > rect.height - 4) y = e.clientY - rect.top - th - 12;
    this.tip.style.left = `${Math.max(2, x)}px`;
    this.tip.style.top = `${Math.max(2, y)}px`;
  }

  hideTip() { this.tip.hidden = true; }
}

// ------------------------------------------------------------------ d splitting

/**
 * SVG text of the splitting diagram of the channels of a GET /api/ligandfield object.
 * opts: {W, H, selected: {channel, index} | null}. Hit areas: rect.hit[data-ch][data-idx].
 */
export function splittingSvg(lf, opts) {
  const W = Math.max(300, opts.W);
  const H = Math.max(240, opts.H);
  const chans = lf.channels;
  // octahedral first shell in a molecule of another point group: the long text of the server is cut short
  const lowered = lf.octahedral_shell && ['Oh', 'O', 'Th'].indexOf(lf.point_group) < 0;
  // header rows: spin title, the shape, 「球対称」 (two rows: they overlapped in one)
  const named = chans.some((c) => c.channel !== 'restricted');
  const rowGeom = named ? 34 : 22;
  const rowBary = rowGeom + 16;
  const top = rowBary + 14;
  const bottom = 18;
  const axisW = 58;
  const ph = H - top - bottom;
  let lo = Infinity;
  let hi = -Infinity;
  for (const ch of chans) {
    for (const lv of ch.levels) {
      for (const e of [lv.energy_ev].concat(lv.partner ? [lv.partner.energy_ev] : [])) { lo = Math.min(lo, e); hi = Math.max(hi, e); }
    }
  }
  if (!isFinite(lo)) return '';
  const span = Math.max(hi - lo, 1.0);
  const a = lo - span * 0.22;
  const b = hi + span * 0.22;
  const y = (e) => top + (1 - (e - a) / (b - a)) * ph;
  let s = '';
  const ticks = niceTicks(a, b, Math.max(3, Math.round(ph / 55)));
  const dec = Math.max(0, Math.min(3, -Math.floor(Math.log10(ticks.step) + 1e-9)));
  s += `<line x1="${axisW}" x2="${axisW}" y1="${top}" y2="${top + ph}" class="axis-line"/>`;
  for (const v of ticks.ticks) {
    const yy = y(v);
    s += `<line x1="${axisW}" x2="${W - 4}" y1="${yy}" y2="${yy}" class="grid${Math.abs(v) < 1e-9 ? ' grid-zero' : ''}"/>`;
    s += `<line x1="${axisW - 5}" x2="${axisW}" y1="${yy}" y2="${yy}" class="axis-line"/>`;
    s += `<text x="${axisW - 8}" y="${yy + 4.5}" text-anchor="end" class="tick">${esc(fmt(v, dec))}</text>`;
  }
  s += `<text transform="translate(14 ${top + ph / 2}) rotate(-90)" text-anchor="middle" class="axis-title">${L('エネルギー (eV)', 'Energy (eV)')}</text>`;
  const pw = (W - axisW - 8) / chans.length;
  chans.forEach((ch, ci) => {
    const x0 = axisW + 6 + ci * pw;
    const name = ch.channel === 'alpha' ? L('α スピン', 'α spin') : ch.channel === 'beta' ? L('β スピン', 'β spin') : '';
    if (name) s += `<text x="${x0 + pw / 2}" y="16" text-anchor="middle" class="col-title">${name}</text>`;
    if (ci > 0) s += `<line x1="${x0 - 3}" x2="${x0 - 3}" y1="6" y2="${H - 6}" class="col-sep"/>`;
    // left: barycenter (spherical field); middle: Δ arrow; right: the split levels and their labels.
    // The label column is reserved first, so that 「22.86 eV，d 94 %」 is never cut at the edge; a narrow
    // channel (two spins in a narrow panel) drops the barycenter column and the d % of the labels.
    const compact = pw < 300;
    const labelW = compact ? 66 : Math.max(108, Math.min(130, pw * 0.36));
    const sW = Math.max(40, Math.min(130, pw * 0.27));
    const sx = x0 + pw - labelW - sW - 4;
    const ax = sx - 12;
    const bx = x0 + pw * 0.03;
    const bW = compact ? 0 : Math.max(30, Math.min(110, pw * 0.20, ax - 80 - bx));
    const yb = y(ch.barycenter_ev);
    s += `<text x="${sx + sW / 2}" y="${rowGeom}" text-anchor="middle" class="lf-col-sub">${esc(lowered ? L('八面体配位', 'octahedral coordination') : lf.geometry)}${L('（', ' (')}${esc(lf.point_group)}${L('）', ')')}</text>`;
    if (!compact) {
      s += `<text x="${bx}" y="${rowBary}" class="lf-col-sub">${pw < 360 ? L('球対称', 'Spherical') : L('球対称（重心）', 'Spherical (barycenter)')}</text>`;
      for (let k = 0; k < 5; k++) {
        const w = (bW - 4 * 3) / 5;
        const xx = bx + k * (w + 3);
        s += `<line x1="${xx}" x2="${xx + w}" y1="${yb}" y2="${yb}" class="bar bar-virt lf-bary"/>`;
      }
      s += `<text x="${bx + bW / 2}" y="${yb + 17}" text-anchor="middle" class="lf-small">${esc(fmt(ch.barycenter_ev, 2))} eV</text>`;
    } else {
      s += `<path d="M${x0 + 4},${yb} L${ax - 8},${yb}" class="lf-dash"/>`;
    }
    const restricted = ch.channel === 'restricted';
    const labels = [];
    ch.levels.forEach((lv) => {
      const yy = y(lv.energy_ev);
      if (!compact) {
        // the dashes stop before the Δ arrow (they were drawn through it)
        const xe = ax - 8;
        const ye = yb + (yy - yb) * ((xe - bx - bW - 2) / Math.max(1, sx - 4 - bx - bW - 2));
        s += `<path d="M${bx + bW + 2},${yb} L${xe},${ye}" class="lf-dash"/>`;
      }
      s += `<path d="M${ax + 6},${yy} L${sx - 4},${yy}" class="lf-dash"/>`;
      const deg = lv.degeneracy;
      const gap = 4;
      const bw = Math.min(30, (sW - (deg - 1) * gap) / deg);
      const tot = deg * bw + (deg - 1) * gap;
      const xs0 = sx + (sW - tot) / 2;
      lv.orbitals.forEach((idx, j) => {
        const xx = xs0 + j * (bw + gap);
        const occ = lv.electrons / deg;
        const isSel = opts.selected && opts.selected.channel === ch.channel && opts.selected.index === idx;
        if (isSel) s += `<rect x="${xx - 3}" y="${yy - 11}" width="${bw + 6}" height="22" rx="4" class="bar-sel-bg"/>`;
        s += `<line x1="${xx}" x2="${xx + bw}" y1="${yy}" y2="${yy}" class="bar ${occ > 1e-6 ? 'bar-occ' : 'bar-virt'}${isSel ? ' bar-sel' : ''}"/>`;
        if (occ > 1e-6) {
          const cx = xx + bw / 2;
          if (restricted && occ >= 1.5) s += arrowPath(cx - 5, yy, 14, true) + arrowPath(cx + 5, yy, 14, false);
          else s += arrowPath(cx, yy, 14, ch.channel !== 'beta');
        }
        s += `<rect x="${xx - 2}" y="${yy - 9}" width="${bw + 4}" height="18" class="hit" data-ch="${ch.channel}" data-idx="${idx}"/>`;
      });
      const lab = lv.irrep ? labelSvg(lv.irrep, 14) : `<tspan>${esc(String(lv.label_irrep || lv.label || '').split(/\uff08| \(/)[0])}</tspan>`;
      const small = compact ? `${fmt(lv.energy_ev, 2)} eV` : `${fmt(lv.energy_ev, 2)} eV${L('，', ', ')}d ${Math.round(lv.d_weight * 100)} %`;
      labels.push({ y: yy, ly: yy, lab, deg, small });
      const p = lv.partner;
      if (p) {
        // the level of the same irrep with more d (filled σ-bonding, inverted ligand field): drawn grey,
        // not used for Δ
        const yp = y(p.energy_ev);
        p.orbitals.forEach((idx, j) => {
          const xx = xs0 + j * (bw + gap);
          s += `<line x1="${xx}" x2="${xx + bw}" y1="${yp}" y2="${yp}" class="bar lf-partner-bar"/>`;
          s += `<rect x="${xx - 2}" y="${yp - 9}" width="${bw + 4}" height="18" class="hit" data-ch="${ch.channel}" data-idx="${idx}"/>`;
        });
        const plab = p.irrep ? labelSvg(p.irrep, 14) : `<tspan>${esc(p.label || '')}</tspan>`;
        // first line 「b1g 結合性」, second line as for the other levels (it was cut at the edge in a 390 px panel)
        const pk = p.energy_ev < lv.energy_ev ? L('結合性', 'bonding') : L('d 多', 'more d');
        const psmall = compact ? `d ${Math.round(p.d_weight * 100)} %` : `${fmt(p.energy_ev, 2)} eV${L('，', ', ')}d ${Math.round(p.d_weight * 100)} %`;
        labels.push({ y: yp, ly: yp, lab: plab, deg: p.degeneracy, small: psmall, partner: true, tag: pk });
      }
    });
    // labels (two lines each) pushed apart when levels are close (β of [CrF6]3−: 1.08 eV on a 27 eV axis)
    const GAP = 32;
    labels.sort((p, q) => p.y - q.y);
    for (let k = 1; k < labels.length; k++) labels[k].ly = Math.max(labels[k].y, labels[k - 1].ly + GAP);
    const over = labels.length ? labels[labels.length - 1].ly - (top + ph - 20) : 0;
    if (over > 0) {
      for (const it of labels) it.ly -= over;
      for (let k = labels.length - 2; k >= 0; k--) labels[k].ly = Math.min(labels[k].ly, labels[k + 1].ly - GAP);
    }
    const lx = sx + sW + 8;
    for (const it of labels) {
      if (Math.abs(it.ly - it.y) > 1.5) s += `<path d="M${sx + sW + 1},${it.y} L${lx - 2},${it.ly}" class="leader"/>`;
      s += `<text x="${lx}" y="${it.ly + 1}" class="lab lf-split-lab${it.partner ? ' lf-partner-lab' : ''}">${it.lab}<tspan class="lab-e" dx="6">${it.tag ? esc(it.tag) : `×${it.deg}`}</tspan></text>`;
      s += `<text x="${lx}" y="${it.ly + 18}" class="lf-small">${esc(it.small)}</text>`;
    }
    // Δ arrow; its value above the upper set when the two sets are close (it hid the barycenter value)
    const d = ch.delta;
    if (d) {
      const y1 = y(d.e_lower_ev);
      const y2 = y(d.e_upper_ev);
      if (Math.abs(y1 - y2) > 14) {
        const up = y2 < y1;
        const yt = up ? y2 : y1;
        const yo = up ? y1 : y2;
        s += `<line x1="${ax}" x2="${ax}" y1="${yo - 3}" y2="${yt + 3}" class="gap-line"/>`;
        s += `<path d="M${ax - 4},${yt + 9} L${ax},${yt + 2} L${ax + 4},${yt + 9}" class="gap-head"/>`;
        s += `<path d="M${ax - 4},${yo - 9} L${ax},${yo - 2} L${ax + 4},${yo - 9}" class="gap-head"/>`;
      }
      const ym = Math.abs(y1 - y2) < 48 ? Math.min(y1, y2) - 26 : (y1 + y2) / 2;
      const val = `${d.ev < 0 ? `−${fmt(-d.ev, 2)}` : fmt(d.ev, 2)} eV`;
      // never left of the column (it ran over the axis ticks in a narrow two-spin panel)
      const vx = Math.max(ax - 6, x0 + 52);
      s += `<text x="${vx}" y="${ym - 2}" text-anchor="end" class="gap-val lf-halo" paint-order="stroke">${esc(lfLabelText(d.label))}</text>`;
      s += `<text x="${vx}" y="${ym + 14}" text-anchor="end" class="gap-text lf-halo" paint-order="stroke">${esc(val)}</text>`;
    }
  });
  return { svg: s, W, H };
}

/** 'Δo' -> 'Δo' (the subscript is drawn by the CSS-free text; keep plain for SVG export). */
export function lfLabelText(label) {
  return String(label).replace('Δo', 'Δₒ').replace('Δt', 'Δₜ');
}
