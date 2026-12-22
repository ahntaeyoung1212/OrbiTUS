// GET helpers for the routes of stage SL (api.js has no generic GET with a query; same token and
// error format as api.js: an error has {code, message, detail, status}).
import { S } from './strings.js';

const meta = typeof document !== 'undefined' ? document.querySelector('meta[name="orbitus-token"]') : null;
const TOKEN = meta ? meta.getAttribute('content') : '';

async function get(path, text) {
  let res;
  try {
    res = await fetch(path, { method: 'GET', headers: { 'X-ORBITUS-Token': TOKEN }, cache: 'no-store' });
  } catch (e) {
    const err = new Error(S.networkError);
    err.code = 'network';
    err.detail = String(e);
    throw err;
  }
  if (!res.ok) {
    const err = new Error(S.unknownError);
    err.code = `http_${res.status}`;
    err.status = res.status;
    err.detail = `GET ${path}: HTTP ${res.status}`;
    try {
      const j = await res.json();
      if (j && j.error) {
        err.code = j.error.code || err.code;
        err.message = j.error.message || err.message;
        err.detail = j.error.detail || err.detail;
      }
    } catch (e) { /* not JSON */ }
    throw err;
  }
  return text ? res.text() : res.json();
}

export const lfGet = (path) => get(path, false);
export const lfText = (path) => get(path, true);
