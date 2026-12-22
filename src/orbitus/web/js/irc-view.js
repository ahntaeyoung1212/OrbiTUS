// Stage SC: DOM-free parts of the IRC view (features/reaction.js): chart series, the banner and the end
// cards of a path with an incomplete side, and the rerun buttons that fit the reason. Tested under node
// (tests/reaction_check.mjs) with a fixture of a result that has one incomplete side.
import { esc, fmt } from './format.js';

/** Chart series of the energy profile (the points that were computed, the relaxation points in orange). */
export function ircSeries(irc) {
  const s = irc.points.map((p) => p.s);
  const e = irc.points.map((p) => p.e_rel_kjmol);
  const relax = irc.points.map((p, k) => (p.relax ? e[k] : NaN));
  const out = [
    { id: 'path', type: 'line', x: s, y: e, color: '#15202B', width: 1.8 },
    { id: 'pts', type: 'markers', x: s, y: e, color: '#1F6FD1', pickable: true },
  ];
  if (relax.some((v) => isFinite(v))) out.push({ id: 'relax', type: 'markers', x: s, y: relax, color: '#B7791F', pickable: true, label: '端の構造緩和' });
  return out;
}

/** Badge of an end card: 「途中まで」, 「片側のみ（取り消し）」 or '' for a complete end. */
export function endBadge(end) {
  if (!end || end.complete !== false) return '';
  return end.reason === 'cancelled' ? '片側のみ（取り消し）' : '途中まで';
}

/** The ends that are not complete. */
export function incompleteEnds(irc) {
  return (irc.ends || []).filter((e) => e.complete === false);
}

/** Warning banner (HTML) for a path with an incomplete side, or ''. */
export function partialBannerHtml(irc) {
  const bad = incompleteEnds(irc);
  if (!bad.length) return '';
  const parts = bad.map((e) => `${esc(e.label)} の側は<b>${esc(endBadge(e))}</b>です（${esc(e.reason_text || '')}）．`);
  return `<div class="banner banner-warn">${parts.join('')}その側の障壁と反応エネルギーは参考値です．</div>`;
}

/**
 * Rerun buttons that fit the reasons of the incomplete sides: [{label, options, title}].
 * stalled / error -> half the step; max_steps -> twice the steps (≤ 1000); cancelled -> run again.
 */
export function rerunButtons(irc) {
  const reasons = new Set(incompleteEnds(irc).map((e) => e.reason));
  const out = [];
  if (reasons.has('stalled') || reasons.has('error')) {
    const step = Math.max(0.01, Math.round(((irc.step || 0.1) / 2) * 1000) / 1000);
    if (step < (irc.step || 0.1)) {
      out.push({ label: `刻みを ${fmt(step, 2)} Å にしてたどり直す`, options: { step },
        title: '刻み（ステップの大きさ）を半分にして，IRC を最初からたどり直します．' });
    }
  }
  if (reasons.has('max_steps')) {
    const n = Math.min(1000, 2 * (irc.max_steps || 150));
    if (n > (irc.max_steps || 150)) {
      out.push({ label: `最大ステップ数を ${n} にしてたどり直す`, options: { max_steps: n, step: irc.step || 0.1 },
        title: '1 方向あたりの最大ステップ数を 2 倍にして，IRC を最初からたどり直します．' });
    }
  }
  if (reasons.has('cancelled')) {
    out.push({ label: 'もう一度両側をたどる', options: { step: irc.step || 0.1, max_steps: irc.max_steps || 150 },
      title: '取り消した IRC を，同じ条件で最初からたどり直します．' });
  }
  return out;
}

/** Inner HTML of an end card. */
export function endCardHtml(end) {
  const ch = (end.changes || []).map((c) => `${esc(c.label)} ${esc(fmt(c.r_ts, 3))} → <b>${esc(fmt(c.r_end, 3))}</b> Å`).join('<br>');
  const only = end.bonds_only_here && end.bonds_only_here.length ? `この端にだけある結合: <b>${esc(end.bonds_only_here.join('，'))}</b>` : 'もう一方の端と同じ結合のつながり';
  const badge = endBadge(end);
  const part = badge ? ` <span class="rx-verdict higher_order">${esc(badge)}</span>` : '';
  let why = '';
  if (badge) {
    why = end.reason === 'cancelled'
      ? `<div class="sub" style="margin-top:4px">${esc(end.reason_text || '')}．この端は遷移状態そのものです．</div>`
      : `<div class="sub" style="margin-top:4px">${esc(end.reason_text || '')}．ここは極小ではありません．</div>`;
  }
  return `<h3><span>${esc(end.label)}${part}</span><span class="num">${esc(fmt(end.e_rel_ts_kjmol, 1))} kJ/mol</span></h3>${why}
      <div class="sub">E − E(TS)．${only}</div><div class="sub" style="margin-top:4px">遷移状態からの変化:<br>${ch}</div>`;
}
