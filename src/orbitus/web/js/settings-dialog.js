// 「設定」 dialog: the language (docs/API.md section 10.14) and the folder that receives the results
// (GET/POST /api/settings…, section 7).
import { api } from './api.js';
import { S, t, L, LANG } from './strings.js';
import { h } from './format.js';
import { state, touch } from './store.js';
import { modal, toast, addLog, showError } from './ui.js';
import { keepForReload } from './handover.js';

/** Show the folder in use where the page shows it (tooltip of 「結果フォルダを開く」). */
export function showWorkspace(path) {
  if (!path) return;
  if (state.meta) state.meta.workspace = path;
  const b = document.getElementById('btn-workspace');
  if (b) b.title = t('wsCurrentTitle', { path });
  touch('meta');
}

/** At start: show the folder, and once the warning about an unusable saved folder. */
export async function initSettings() {
  try {
    const s = await api.settings();
    showWorkspace(s.workspace);
    if (s.warning) {
      toast(s.warning, { ms: 15000 });
      addLog('warn', s.warning);
    }
  } catch (e) {
    showError(e);
  }
}

// The same in both languages, so that a reader of either one finds the control.
const LANGUAGE_LABEL = '言語 / Language'; // i18n-ok: both languages on purpose
const LANGUAGE_NAMES = { ja: '日本語', en: 'English' }; // i18n-ok: each language in its own name

/** The language field: a click saves the language and loads the page again (the structure and the
 * results live in the server).  onError(e): the setting could not be saved. */
function languageField(onError) {
  const seg = h('div', { class: 'seg', role: 'group', 'aria-label': LANGUAGE_LABEL, 'data-ja-ok': '1' });
  const buttons = Object.keys(LANGUAGE_NAMES).map((code) => {
    const on = code === LANG;
    const b = h('button', {
      type: 'button', class: on ? 'on' : '', lang: code, text: LANGUAGE_NAMES[code], 'data-lang': code, 'aria-pressed': on ? 'true' : 'false',
    });
    b.addEventListener('click', async () => {
      if (code === LANG) return;
      buttons.forEach((x) => { x.disabled = true; });
      try {
        await api.post('settings/language', { language: code });
        keepForReload(state);
        location.reload();
      } catch (e) {
        buttons.forEach((x) => { x.disabled = false; });
        onError(e);
      }
    });
    return b;
  });
  seg.append(...buttons);
  return h('div', { class: 'field lang-field' },
    h('div', { class: 'lbl', text: LANGUAGE_LABEL, 'data-ja-ok': '1' }), seg, h('div', { class: 'note', text: S.langNote }));
}

let open = false;

export async function openSettingsDialog() {
  if (open) return null;
  let s;
  try {
    s = await api.settings();
  } catch (e) {
    showError(e);
    return null;
  }
  open = true;
  const windows = /^[A-Za-z]:[\\/]|^\\\\/.test(s.workspace || '');
  const name = L('名前', 'name');
  const example = windows ? `C:\\Users\\${name}\\OrbiTUS` : `/Users/${name}/OrbiTUS`;

  const input = h('input', {
    type: 'text', id: 'settings-ws-path', class: 'ws-path', spellcheck: 'false', autocomplete: 'off',
    placeholder: t('wsPathPlaceholder', { example }), 'aria-describedby': 'settings-ws-note settings-ws-error',
  });
  input.value = s.workspace || '';
  const pickBtn = h('button', { type: 'button', class: 'btn btn-small ws-pick', text: S.wsPick });
  pickBtn.hidden = !s.can_pick;
  const defNote = h('div', { class: 'note ws-default' });
  const lockNote = h('div', { class: 'ws-locked', role: 'note', text: S.wsLocked });
  const err = h('div', { class: 'form-error', id: 'settings-ws-error', role: 'alert' });
  err.hidden = true;
  const body = h('div', null,
    languageField(showErr),
    h('p', { text: S.wsExplain }),
    h('p', { class: 'note-p', id: 'settings-ws-note', text: S.wsKeepOld }),
    h('div', { class: 'field' },
      h('label', { for: 'settings-ws-path', text: S.wsLabel }),
      h('div', { class: 'ws-row' }, input, pickBtn),
      defNote),
    lockNote,
    err,
    h('div', { class: 'note ws-file', text: t('wsSettingsFile', { path: s.settings_file || '' }) }));

  let busy = false;
  const m = modal({
    title: S.settingsDialogTitle,
    body,
    size: 'medium',
    className: 'settings-dialog',
    buttons: [
      { label: S.wsReset, onClick: () => apply({ reset: true }) },
      { label: S.wsApply, kind: 'primary', onClick: () => apply({ path: input.value }) },
    ],
    onClose: () => { open = false; },
  });
  const [resetBtn, applyBtn] = m.el.querySelectorAll('.modal-foot .btn');
  resetBtn.classList.add('ws-reset');
  applyBtn.classList.add('ws-apply');

  function render() {
    defNote.textContent = s.is_default ? S.wsIsDefault : t('wsDefaultIs', { path: s.default });
    lockNote.hidden = !s.locked;
    input.disabled = s.locked || busy;
    pickBtn.disabled = s.locked || busy;
    applyBtn.disabled = s.locked || busy;
    resetBtn.disabled = s.locked || busy || s.is_default;
  }
  function showErr(e) {
    err.textContent = (e && e.message) || S.unknownError;
    err.hidden = false;
    if (e && e.detail) addLog('detail', e.detail);
  }
  function clearErr() {
    err.textContent = '';
    err.hidden = true;
  }

  async function apply(body) {
    if (busy) return;
    clearErr();
    busy = true;
    render();
    try {
      const r = await api.setWorkspace(body);
      s = r;
      showWorkspace(r.workspace);
      toast(S.wsChanged, { kind: 'ok', path: r.workspace });
      addLog('info', t('wsChangedLog', { path: r.workspace }));
      busy = false;
      m.close(r);
    } catch (e) {
      busy = false;
      render();
      showErr(e);
      input.focus();
    }
  }

  pickBtn.addEventListener('click', async () => {
    if (busy) return;
    clearErr();
    busy = true;
    pickBtn.textContent = S.wsPicking;
    render();
    try {
      const r = await api.pickFolder();
      if (r && r.path) input.value = r.path;
    } catch (e) {
      showErr(e);
    } finally {
      busy = false;
      pickBtn.textContent = S.wsPick;
      render();
      input.focus();
    }
  });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.isComposing) {
      e.preventDefault();
      if (!applyBtn.disabled) apply({ path: input.value });
    }
  });
  input.addEventListener('input', clearErr);
  render();
  return m;
}
