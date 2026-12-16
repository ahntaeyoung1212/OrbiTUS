// Tab 「ログ」: stage / log events with times, versions.
import { S } from './strings.js';
import { h, esc } from './format.js';
import { state, on, touch } from './store.js';
import { copyText, toast } from './ui.js';

let el = {};
let shown = 0;

export function initLog() {
  const page = document.getElementById('page-log');
  page.classList.add('fill');
  const versions = h('div', { class: 'versions' });
  const list = h('div', { class: 'log-list' });
  const clear = h('button', { class: 'btn btn-small', type: 'button', text: S.clearLog });
  clear.addEventListener('click', () => {
    state.log = [];
    shown = 0;
    list.innerHTML = '';
    touch('log');
  });
  // 0.2.4: the whole log as text (e.g. the report of a calculation process that died)
  const copy = h('button', { class: 'btn btn-small', type: 'button', text: S.copyLog });
  copy.addEventListener('click', async () => {
    const ok = await copyText(logAsText(state));
    toast(ok ? S.copied : S.unknownError, { kind: ok ? 'ok' : 'error' });
  });
  page.append(h('div', { class: 'diag-tools', style: 'justify-content:space-between' }, versions,
    h('div', { style: 'display:flex;gap:6px' }, copy, clear)), list);
  el = { versions, list };
  on(['meta'], renderVersions);
  on(['log'], renderLog);
  renderVersions(state);
  renderLog(state);
}

function renderVersions(st) {
  const m = st.meta;
  if (!m) return;
  const parts = [`<span><b>${esc(m.app ? m.app.name : 'OrbiTUS')}</b> ${esc(m.app ? m.app.version : '')}</span>`];
  for (const k of Object.keys(m.versions || {})) parts.push(`<span>${esc(k)} ${esc(m.versions[k])}</span>`);
  el.versions.innerHTML = `${esc(S.versions)}: ${parts.join('')}`;
}

function logAsText(st) {
  const m = st.meta || {};
  const head = [`${m.app ? m.app.name : 'OrbiTUS'} ${m.app ? m.app.version : ''}`.trim()];
  for (const k of Object.keys(m.versions || {})) head.push(`${k} ${m.versions[k]}`);
  if (m.platform) head.push(`platform ${m.platform}`);
  const lines = [head.join(', ')];
  for (const it of st.log) {
    const tt = it.t !== undefined && it.t !== null ? ` +${Number(it.t).toFixed(1)}s` : '';
    lines.push(`${it.time}${tt} [${it.type}] ${it.text}`);
  }
  return `${lines.join('\n')}\n`;
}

function renderLog(st) {
  const L = st.log;
  if (shown > L.length) {
    el.list.innerHTML = '';
    shown = 0;
  }
  const atBottom = el.list.scrollHeight - el.list.scrollTop - el.list.clientHeight < 30;
  const frag = document.createDocumentFragment();
  for (let i = shown; i < L.length; i++) {
    const it = L[i];
    const cls = it.type === 'stage' ? 'log-stage' : it.type === 'error' ? 'log-error' : it.type === 'detail' ? 'log-detail' : '';
    const tt = it.t !== undefined && it.t !== null ? ` +${Number(it.t).toFixed(1)}s` : '';
    frag.append(h('div', { class: `log-item ${cls}`, html: `<span class="lt">${esc(it.time)}${esc(tt)}</span>${esc(it.text)}` }));
  }
  shown = L.length;
  el.list.append(frag);
  while (el.list.children.length > 3000) el.list.removeChild(el.list.firstChild);
  if (atBottom) el.list.scrollTop = el.list.scrollHeight;
}
