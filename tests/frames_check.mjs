// Run by tests/test_chart_js.py under node: node frames_check.mjs <path of web/js>
// Checks the pure helpers of web/js/frames.js (geometry previews, playback timing, custom cube keys);
// prints {"failures": [...], "checks": n}.
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const F = await import(pathToFileURL(path.join(process.argv[2], 'frames.js')).href);

const failures = [];
let checks = 0;
function ok(cond, msg) {
  checks++;
  if (!cond) failures.push(msg);
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// cleanFrame
const water = [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]];
ok(same(F.cleanFrame(water, 3), water), 'valid N×3 frame kept');
ok(F.cleanFrame(water, 3) !== water && F.cleanFrame(water, 3)[0] !== water[0], 'cleanFrame copies');
ok(same(F.cleanFrame([['1', '2', '3']], 1), [[1, 2, 3]]), 'numeric strings become numbers');
ok(same(F.cleanFrame(water), water), 'n omitted: any length');
ok(F.cleanFrame(water, 2) === null, 'wrong atom count refused');
ok(F.cleanFrame([[0, 0]], 1) === null, 'row with two numbers refused');
ok(F.cleanFrame([[0, 0, NaN]], 1) === null, 'NaN refused');
ok(F.cleanFrame([[0, 0, Infinity]], 1) === null, 'Infinity refused');
ok(F.cleanFrame([[0, 0, 'x']], 1) === null, 'non-number refused');
ok(F.cleanFrame([], 0) === null && F.cleanFrame(null) === null && F.cleanFrame('abc') === null, 'empty / null / string refused');
ok(F.cleanFrame([null], 1) === null, 'null row refused');

// cleanFrames
const frames = Array.from({ length: 10 }, (_, k) => water.map((p) => [p[0] + 0.1 * k, p[1], p[2]]));
ok(F.cleanFrames(frames, 3).length === 10, 'ten frames kept');
ok(F.cleanFrames(frames.concat([[[0, 0, 0]]]), 3) === null, 'one bad frame refuses all');
ok(F.cleanFrames([], 3) === null && F.cleanFrames(null, 3) === null, 'no frames refused');

// playFps
ok(F.playFps(undefined) === 10 && F.playFps(0) === 10 && F.playFps(-3) === 10 && F.playFps('x') === 10, 'default fps 10');
ok(F.playFps(1000) === 60 && F.playFps(0.1) === 0.5 && F.playFps(24) === 24, 'fps clamped to 0.5–60');

// frameAt: 10 frames at 10 fps = 1 s per pass
ok(same(F.frameAt(0, 10, 10, false), { index: 0, done: false }), 'first frame at t = 0');
ok(same(F.frameAt(99, 10, 10, false), { index: 0, done: false }), 'frame 0 until 100 ms');
ok(same(F.frameAt(100, 10, 10, false), { index: 1, done: false }), 'frame 1 at 100 ms');
ok(same(F.frameAt(950, 10, 10, false), { index: 9, done: false }), 'last frame shown for its full time');
ok(same(F.frameAt(1000, 10, 10, false), { index: 9, done: true }), 'done after one pass, last frame held');
ok(same(F.frameAt(5000, 10, 10, false), { index: 9, done: true }), 'still the last frame later');
ok(same(F.frameAt(1000, 10, 10, true), { index: 0, done: false }), 'loop wraps to frame 0');
ok(same(F.frameAt(2350, 10, 10, true), { index: 3, done: false }), 'loop index modulo count');
ok(same(F.frameAt(-50, 10, 10, false), { index: 0, done: false }), 'negative time = frame 0');
ok(F.frameAt(100, 0, 10, false).done === true && F.frameAt(100, 0, 10, false).index === -1, 'no frames: done at once');
ok(same(F.frameAt(250, 4, 2, false), { index: 0, done: false }) && same(F.frameAt(500, 4, 2, false), { index: 1, done: false }), '2 fps timing');
ok(same(F.frameAt(0, 1, 10, false), { index: 0, done: false }) && F.frameAt(100, 1, 10, false).done, 'single frame shown once');

// customCubeKey
ok(F.customCubeKey('irc|5', 3) === 'custom|3|irc|5', 'key carries the structure revision');
ok(F.customCubeKey('a', 3) !== F.customCubeKey('a', 4), 'another revision, another key');
ok(F.customCubeKey('a', undefined) === 'custom||a', 'revision missing: empty');

console.log(JSON.stringify({ failures, checks }));
