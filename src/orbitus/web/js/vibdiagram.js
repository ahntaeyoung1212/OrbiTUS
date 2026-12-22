// SVG vibrational-level diagram and harmonic-potential panel.
import { S, t, L } from './strings.js';
import { fmt, esc, labelSvg } from './format.js';
import { niceTicks } from './plot.js';
import { vibLayout, minFigureHeight, modeName, freqText, NOTE_LINE } from './viblayout.js';

let measureCtx = null;
/** Text width (px) in the font of the page. */
function measure(text, px, bold) {
  if (!measureCtx) measureCtx = document.createElement('canvas').getContext('2d');
  measureCtx.font = `${bold ? '700 ' : ''}${px}px ${window.getComputedStyle(document.body).fontFamily || 'sans-serif'}`;
  return measureCtx.measureText(text).width;
}

function badge(x, y, w, text, state) {
  // state: true (filled), false (hollow), null/undefined (hidden)
  if (state === null || state === undefined) return '';
  return `<g class="${state ? 'badge badge-on' : 'badge badge-off'}"><rect x="${x}" y="${y - 11}" width="${w}" height="16" rx="8"/>` +
    `<text x="${x + w / 2}" y="${y + 1}" text-anchor="middle">${esc(text)}</text></g>`;
}

export class VibDiagram {
  constructor(container, callbacks) {
    this.box = container;
    this.cb = callbacks || {};
    this.vib = null;
    this.sel = null;
    this.stale = false;
    this.svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    this.svg.setAttribute('class', 'vib-svg');
    this.box.append(this.svg);
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => this.render()) : null;
    if (ro) ro.observe(this.box);
    this.svg.addEventListener('click', (e) => {
      const t = e.target.closest ? e.target.closest('[data-mode]') : null;
      if (t && this.cb.onSelect) this.cb.onSelect(Number(t.getAttribute('data-mode')));
    });
  }

  setData(vib, stale) {
    this.vib = vib;
    this.stale = !!stale;
    // a low window scrolls instead of squeezing the figure; + 2: the border of the box
    this.box.style.minHeight = `${minFigureHeight((vib && vib.levels) || []) + 2}px`;
    this.render();
  }

  setSelected(mode) {
    this.sel = mode;
    this.render();
  }

  render() {
    const vib = this.vib;
    if (!vib) {
      this.svg.innerHTML = '';
      return;
    }
    const W = Math.max(260, this.box.clientWidth);
    const H = Math.max(160, this.box.clientHeight);
    this.svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    this.svg.setAttribute('width', W);
    this.svg.setAttribute('height', H);
    const g = vibLayout({ levels: vib.levels || [], W, H, sel: this.sel, measure });
    const { col, top, ph, fmax } = g;
    const { axisW, barsX, barsW } = col;
    const Y = (f) => top + (1 - f / fmax) * ph;
    let s = '';
    // axis
    const ticks = niceTicks(0, fmax, Math.max(3, Math.round(ph / 55)));
    s += `<line x1="${axisW}" x2="${axisW}" y1="${top}" y2="${top + ph}" class="axis-line"/>`;
    for (const v of ticks.ticks) {
      const y = Y(v);
      s += `<line x1="${axisW}" x2="${W - 4}" y1="${y}" y2="${y}" class="grid"/>`;
      s += `<line x1="${axisW - 5}" x2="${axisW}" y1="${y}" y2="${y}" class="axis-line"/>`;
      s += `<text x="${axisW - 8}" y="${y + 4.5}" text-anchor="end" class="tick">${v}</text>`;
    }
    s += `<text transform="translate(16 ${top + ph / 2}) rotate(-90)" text-anchor="middle" class="axis-title">${esc(S.wavenumberAxis)}</text>`;
    s += `<g class="${this.stale ? 'lvl-stale' : ''}">`;
    for (const b of g.bars) s += this.bars(b.lv, barsX, barsW, b.y, false);
    for (const it of g.rows) s += this.label(it, col, W);
    // imaginary band
    if (g.imagRows.length) {
      s += `<rect x="${axisW}" y="${g.bandY}" width="${W - axisW - 4}" height="${g.bandH}" rx="6" class="imag-band"/>`;
      s += `<text x="${axisW + 10}" y="${g.bandY + 17}" class="imag-title">${esc(S.imaginary)}</text>`;
      for (const it of g.imagRows) {
        s += this.bars(it.lv, barsX, barsW, it.y, true);
        s += this.label(it, col, W);
      }
    }
    s += `</g>`;
    if (g.hidden) {
      // part of the SVG, so that the saved image says it too; one sentence per line
      const note = t('vibHidden', { n: g.hidden });
      const end = L('．', '. ');
      const k = note.indexOf(end) + end.length;
      [note.slice(0, k), note.slice(k)].forEach((x, i) => {
        s += `<text x="10" y="${g.noteY + i * NOTE_LINE}" class="vib-note">${esc(x)}</text>`;
      });
    }
    this.svg.innerHTML = s;
  }

  bars(lv, barsX, barsW, y, imag) {
    const deg = lv.modes.length;
    const gap = 6;
    const bw = Math.min(40, (barsW - (deg - 1) * gap) / deg);
    const total = deg * bw + (deg - 1) * gap;
    const x0 = barsX + (barsW - total) / 2;
    let s = '';
    lv.modes.forEach((m, j) => {
      const x = x0 + j * (bw + gap);
      const sel = this.sel === m;
      if (sel) s += `<rect x="${x - 4}" y="${y - 11}" width="${bw + 8}" height="22" rx="4" class="bar-sel-bg"/>`;
      s += `<line x1="${x}" x2="${x + bw}" y1="${y}" y2="${y}" class="bar ${imag ? 'bar-imag' : 'bar-occ'} ${sel ? 'bar-sel' : ''}"/>`;
      s += `<rect x="${x - 3}" y="${y - 9}" width="${bw + 6}" height="18" class="hit" data-mode="${m}"/>`;
    });
    return s;
  }

  /** One row: name | irrep | wavenumber (right aligned) | IR | Raman, at the columns of vibColumns. */
  label({ lv, y, ly, sel }, col, W) {
    const x = col.nameX;
    const fs = ` style="font-size:${col.font}px"`;
    const fsE = ` style="font-size:${Math.min(col.font, 12.5)}px"`;
    let s = '';
    if (Math.abs(ly - y) > 1.5) s += `<path d="M${col.barsX + col.barsW + 3},${y} L${x - 8},${y} L${x - 2},${ly}" class="leader"/>`;
    s += `<g class="vlab${sel ? ' lab-sel' : ''}" data-mode="${lv.modes[0]}">`;
    s += `<rect x="${x - 4}" y="${ly - 11}" width="${Math.max(10, W - x - 2)}" height="20" class="hit-lab"/>`;
    s += `<text x="${x}" y="${ly + 5}" class="lab"${fs}>${esc(modeName(lv, col.short))}</text>`;
    if (lv.irrep) s += `<text x="${col.irrepX}" y="${ly + 5}" class="lab lab-irrep"${fs}>${labelSvg(lv.irrep, col.font)}</text>`;
    s += `<text x="${col.freqR}" y="${ly + 5}" text-anchor="end" class="lab-e"${fsE}>${esc(freqText(lv, col.dec))}</text>`;
    s += badge(col.irX, ly, col.irW, 'IR', lv.ir_active);
    s += badge(col.ramanX, ly, col.ramanW, col.raman, lv.raman_active);
    s += `</g>`;
    return s;
  }
}

/** Harmonic potential with levels E_n = (n + 1/2) hν̃, n = 0..3. Returns SVG markup. */
export function harmonicSvg(mode, width) {
  const W = Math.max(240, width || 380);
  const H = 190;
  if (!mode) return '';
  const hv = mode.energy_ev;
  let s = `<svg class="harm-svg" viewBox="0 0 ${W} ${H}" width="100%" height="${H}">`;
  if (mode.imaginary) {
    // one line, or two (broken after the first comma) when the panel is too narrow
    const sep = L('，', ', ');
    const k = measure(S.imagPotential, 12.5, false) + 12 > W - 4 ? S.imagPotential.indexOf(sep) + sep.length : 0;
    const lines = k ? [S.imagPotential.slice(0, k), S.imagPotential.slice(k)] : [S.imagPotential];
    lines.forEach((x, i) => { s += `<text x="12" y="${30 + 18 * i}" class="harm-note">${esc(x)}</text>`; });
    return s + '</svg>';
  }
  const plotW = Math.min(W * 0.48, 200);
  const cx = 18 + plotW / 2;
  const top = 12;
  const base = H - 22;
  const Emax = 4.2 * hv;
  const Y = (E) => base - (E / Emax) * (base - top);
  let d = '';
  for (let k = 0; k <= 60; k++) {
    const x = -1 + (2 * k) / 60;
    const E = x * x * Emax;
    d += `${k ? 'L' : 'M'}${(cx + (x * plotW) / 2).toFixed(1)},${Y(E).toFixed(1)}`;
  }
  s += `<line x1="${cx - plotW / 2 - 4}" x2="${cx + plotW / 2 + 4}" y1="${base}" y2="${base}" class="axis-line"/>`;
  s += `<path d="${d}" class="harm-curve"/>`;
  const labX = cx + plotW / 2 + 14;
  // 「零点エネルギー ½hν̃」 stands behind the n = 0 value, or on the next line when the panel is too narrow
  const zpeBelow = labX + measure(`n = 0${fmt(0.5 * hv, 4)} eV`, 13.5, false) + 18 + measure(S.zpeShort, 12.5, false) > W - 4;
  for (let n = 0; n <= 3; n++) {
    const E = (n + 0.5) * hv;
    const half = Math.sqrt(E / Emax) * (plotW / 2);
    const y = Y(E);
    s += `<line x1="${cx - half}" x2="${cx + half}" y1="${y}" y2="${y}" class="harm-level${n === 0 ? ' harm-zpe' : ''}"/>`;
    s += `<text x="${labX}" y="${y + 5}" class="harm-lab">n = ${n}<tspan dx="10" class="num">${esc(fmt(E, 4))} eV</tspan>${n === 0 && !zpeBelow ? `<tspan dx="8" class="harm-zpe-text">${esc(S.zpeShort)}</tspan>` : ''}</text>`;
    if (n === 0 && zpeBelow) s += `<text x="${labX}" y="${y + 20}" class="harm-zpe-text">${esc(S.zpeShort)}</text>`;
  }
  // zero-point bracket
  const y0 = Y(0.5 * hv);
  s += `<line x1="${cx}" x2="${cx}" y1="${base}" y2="${y0 + 2}" class="harm-zpe-arrow"/>`;
  s += `<text x="${labX}" y="${H - 6}" class="harm-note">hν̃ = ${esc(fmt(hv, 4))} eV</text>`;
  s += '</svg>';
  return s;
}
