// Pure helpers for showing other geometries of the working atoms (previewGeometry,
// playGeometries, showCustomCube in actions.js). No DOM, no state: tested by tests/frames_check.mjs.

/** A copy of coords as [[x,y,z]] numbers if it is an N×3 array of finite numbers with
 * n rows (n omitted: any length ≥ 1), else null. */
export function cleanFrame(coords, n) {
  if (!Array.isArray(coords) || !coords.length) return null;
  if (n !== undefined && n !== null && coords.length !== n) return null;
  const out = new Array(coords.length);
  for (let i = 0; i < coords.length; i++) {
    const c = coords[i];
    if (!c || c.length !== 3) return null;
    const p = [Number(c[0]), Number(c[1]), Number(c[2])];
    if (!isFinite(p[0]) || !isFinite(p[1]) || !isFinite(p[2])) return null;
    out[i] = p;
  }
  return out;
}

/** cleanFrame for every frame (all with n rows); null if there is none or any is bad. */
export function cleanFrames(frames, n) {
  if (!Array.isArray(frames) || !frames.length) return null;
  const out = [];
  for (const f of frames) {
    const c = cleanFrame(f, n);
    if (!c) return null;
    out.push(c);
  }
  return out;
}

/** Frames per second for playGeometries: default 10, clamped to 0.5–60. */
export function playFps(fps) {
  const f = Number(fps);
  if (!isFinite(f) || f <= 0) return 10;
  return Math.max(0.5, Math.min(60, f));
}

/**
 * Frame to show after `elapsedMs` of playback of `count` frames at `fps`.
 * Returns {index, done}: without loop the last frame is held and done becomes true once
 * the time of one full pass (count frames) has passed; with loop it wraps and is never done.
 */
export function frameAt(elapsedMs, count, fps, loop) {
  if (!(count > 0)) return { index: -1, done: true };
  const k = Math.max(0, Math.floor((Math.max(0, elapsedMs) * playFps(fps)) / 1000));
  if (loop) return { index: k % count, done: false };
  return { index: Math.min(k, count - 1), done: k >= count };
}

/** Cache key of a custom cube: per structure revision, so a changed structure never reuses it. */
export function customCubeKey(key, revision) {
  return `custom|${revision === undefined || revision === null ? '' : revision}|${key}`;
}
